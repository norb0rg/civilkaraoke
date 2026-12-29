"""
Live numbers for the dashboard: CPU load, memory, CPU and Hailo temperature, and frames per second of what is running.

Frames per second are measured from outside, so the effect scripts need no changes: each one hands raw pictures to an
ffmpeg encoder, so (bytes that ffmpeg has read) / (bytes per picture) = pictures made. The camera feed has no such
step, so its pictures are counted as they arrive on its stream (not decoded, ~3 % of one CPU core).

Only measures while somebody has the page open.
"""

import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path

RUN = Path("/home/norb0rg/vision/run")
STEPS = ("vhs",)                       # the separate steps after an effect, see vis
FEED = "rtsp://127.0.0.1:8554/aw-e600"
EVERY = 2.0                          # seconds between measurements
IDLE = 15.0                          # seconds without a page asking before it pauses


def cpu_times():
    """[(busy, total), ...] CPU time since boot: first all cores together, then each core (cpu0, cpu1, ...)."""
    out = []
    for line in Path("/proc/stat").read_text().splitlines():
        if not line.startswith("cpu"):
            break
        v = [int(x) for x in line.split()[1:9]]
        idle = v[3] + v[4]
        out.append((sum(v) - idle, sum(v)))
    return out


def memory():
    """(used, total) memory in GB. Used = what programs need; the disk cache is free for them, so it doesn't count."""
    kb = {line.split(":")[0]: int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()}
    return round((kb["MemTotal"] - kb["MemAvailable"]) / 2**20, 1), round(kb["MemTotal"] / 2**20)


def cpu_temp():
    return int(Path("/sys/class/thermal/thermal_zone0/temp").read_text()) / 1000


def fan_rpm():
    """The fan's measured speed, or None without a fan. Found by name, because the hwmon numbers can change at a restart."""
    try:
        for name in Path("/sys/class/hwmon").glob("hwmon*/name"):
            if name.read_text().strip() == "pwmfan":
                return int(name.with_name("fan1_input").read_text())
    except (OSError, ValueError):
        pass
    return None


def encoder_bytes(group):
    """The ffmpeg in this process group that takes raw pictures on stdin: (pid, bytes read, bytes per picture)."""
    for proc in Path("/proc").iterdir():
        if not proc.name.isdigit():
            continue
        try:
            if os.getpgid(int(proc.name)) != group:
                continue
            args = (proc / "cmdline").read_bytes().decode(errors="replace").split("\0")
            if os.path.basename(args[0]) != "ffmpeg" or "-s" not in args or "-" not in args:
                continue
            if any("/aw-preview" in a for a in args):      # the preview of changes, not the effect itself
                continue
            size = re.fullmatch(r"(\d+)x(\d+)", args[args.index("-s") + 1])
            read = re.search(r"^rchar: (\d+)", (proc / "io").read_text(), re.M)
            if size and read:
                return int(proc.name), int(read.group(1)), int(size.group(1)) * int(size.group(2)) * 3
        except (OSError, IndexError):      # the process ended meanwhile
            continue
    return None


def power_flags():
    """What the Pi says about its power supply and speed: bits 0-3 = now, 16-19 = at some time since it started."""
    out = subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True, timeout=5).stdout
    return int(out.strip().split("=")[1], 16)


def wifi_signal():
    """dBm (-50 = strong, -80 = very weak), or None when Wi-Fi isn't connected."""
    for line in Path("/proc/net/wireless").read_text().splitlines()[2:]:
        return float(line.split()[3])
    return None


class Errors:
    """The error log: problems with the time they began and ended. One that comes back within AGAIN seconds goes on
    as the same one, so a flickering problem doesn't fill the log."""
    AGAIN = 60
    FILE = RUN / "errors.json"           # so the list survives a restart

    def __init__(self):
        self.lock = threading.Lock()
        try:
            self.items = json.loads(self.FILE.read_text())
        except (OSError, ValueError):
            self.items = []
        for i in self.items:
            if i["active"]:              # goes on if it is still wrong
                i.update(active=False, end=time.time())
        self.count = max((i["id"] for i in self.items), default=0)

    def _save(self):
        self.FILE.write_text(json.dumps(self.items))

    def _new(self, kind, text, active, since=None):
        self.count += 1
        self.items.append({"id": self.count, "kind": kind, "text": text, "active": active, "end": None,
                           "since": since or time.time()})
        del self.items[:-20]
        self._save()

    def note(self, text, kind="action", since=None):
        """Something that went wrong once."""
        with self.lock:
            self._new(kind, text, False, since)

    def set(self, kind, on, text):
        """Something that is wrong for a while: call again and again with on = is it wrong now."""
        with self.lock:
            last = next((i for i in reversed(self.items) if i["kind"] == kind), None)
            if on and last and (last["active"] or time.time() - last["end"] < self.AGAIN):
                if not last["active"]:
                    last.update(active=True, end=None)
                    self._save()
                last["text"] = text
            elif on:
                self._new(kind, text, True)
            elif last and last["active"]:
                last.update(active=False, end=time.time())
                self._save()

    def latest(self, n):
        """Newest first; what is wrong now always comes first."""
        with self.lock:
            return [dict(i) for i in sorted(self.items, key=lambda i: (i["active"], i["id"]), reverse=True)[:n]]


class Monitor:
    def __init__(self, tasks):
        self.names = [t for t in tasks if t != "feed"] + list(STEPS)
        self.now = {"cpu": None, "cores": [], "ram": None, "cpuTemp": None, "fanRpm": None, "hailoTemp": None, "fps": {}, "feedFps": None, "wifi": None}
        self.asked = 0.0
        self.wake = threading.Event()
        self.hailo = None
        self.errors = Errors()
        threading.Thread(target=self._run_health, daemon=True).start()
        threading.Thread(target=self._run, daemon=True).start()
        threading.Thread(target=self._run_hailo, daemon=True).start()
        threading.Thread(target=self._run_feed, daemon=True).start()

    def get(self):
        self.asked = time.monotonic()
        self.wake.set()
        return dict(self.now)

    def _idle(self):
        return time.monotonic() - self.asked > IDLE

    def _running(self):
        for name in self.names:
            try:
                pid = int((RUN / f"{name}.pid").read_text())
                os.kill(pid, 0)
                yield name, pid
            except (OSError, ValueError):
                pass

    def _alive(self, name):
        try:
            pid = int((RUN / f"{name}.pid").read_text())
            return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
        except (OSError, ValueError, IndexError):
            return False

    def _run_health(self):
        """Power, speed and Wi-Fi, also while no page is open, so the error log shows what happened meanwhile."""
        said, weak, had_wifi, alive = None, False, False, set()
        source_errors = RUN.parent / "logs/source-errors.log"   # written by source/source.py (YouTube streams)
        read_to = source_errors.stat().st_size if source_errors.exists() else 0
        lately = {}                                          # error text -> when it was last put in the list
        while True:
            try:
                if source_errors.exists() and source_errors.stat().st_size != read_to:
                    with open(source_errors, errors="replace") as f:
                        f.seek(read_to if source_errors.stat().st_size > read_to else 0)
                        lines = f.read().splitlines()
                        read_to = f.tell()
                    for line in lines:
                        text = "Source: " + line[21:].strip() if len(line) > 21 else line
                        if time.time() - lately.get(text, 0) > 600:     # the same one again within 10 min: once
                            lately[text] = time.time()
                            self.errors.note(text, "source")
                flags = power_flags()
                if said is None and flags >> 16:
                    earlier = [t for bit, t in ((16, "low voltage"), (18, "slowdown"), (19, "overheating")) if flags >> bit & 1]
                    # The Pi doesn't say when. Shown with its start time, unless it is in the list already.
                    boot = time.time() - time.clock_gettime(time.CLOCK_BOOTTIME)
                    known = any(i["kind"] in ("power", "slow", "earlier") and i["since"] > boot - 60 for i in self.errors.items)
                    if earlier and not flags & 0xF and not known:
                        self.errors.note(f"{' and '.join(earlier).capitalize()} at some time after the Pi started", "earlier", boot)
                said = flags
                self.errors.set("power", flags & 1, "Low voltage: check the power supply")
                self.errors.set("slow", flags & 0b1110, "The Pi is slowing itself down")
                hailo = self.now["hailoTemp"]
                self.errors.set("hailo", hailo is not None and hailo >= 104, f"The Hailo is slowing itself down ({hailo} °C)")
                signal = wifi_signal()
                self.now["wifi"] = signal
                weak = signal is not None and signal < (-67 if weak else -70)
                self.errors.set("wifi", weak, f"Weak Wi-Fi ({signal:.0f} dBm)" if weak else "Weak Wi-Fi")
                self.errors.set("nowifi", had_wifi and signal is None, "No Wi-Fi connection")
                had_wifi = had_wifi or signal is not None
                # vis removes the process id file when it stops something; if it is still there, the program died.
                for name in [*self.names, "feed"]:
                    if self._alive(name):
                        alive.add(name)
                    elif name in alive:
                        alive.discard(name)
                        time.sleep(1)                        # vis may be stopping it right now
                        if (RUN / f"{name}.pid").exists() and not self._alive(name):
                            self.errors.note(f"{name} stopped unexpectedly", "crash")
                            print(f"{name} stopped unexpectedly, see: vis log {name}", flush=True)
            except Exception as e:
                print(f"monitor: health: {e}", flush=True)
            time.sleep(5)

    def _run(self):
        last_cpu, last = None, {}
        while True:
            if self._idle():
                last_cpu, last = None, {}
                self.now.update({"cpu": None, "cores": [], "fps": {}})
                self.wake.clear()
                self.wake.wait()
            try:
                times = cpu_times()
                load = [round(100 * (b - ob) / (t - ot)) if t > ot else 0 for (b, t), (ob, ot) in zip(times, last_cpu)] \
                    if last_cpu and len(last_cpu) == len(times) else []
                cpu, cores = (load[0], load[1:]) if load else (None, [])
                last_cpu = times
                seen, fps = {}, {}
                for name, pid in self._running():
                    found = encoder_bytes(pid)
                    if found:
                        seen[name] = (*found, time.monotonic())
                        old = last.get(name)
                        if old and old[0] == found[0]:
                            fps[name] = round((found[1] - old[1]) / found[2] / (seen[name][3] - old[3]), 1)
                last = seen
                self.now.update({"cpu": cpu, "cores": cores, "ram": memory(), "cpuTemp": round(cpu_temp()), "fanRpm": fan_rpm(), "fps": fps})
            except Exception as e:
                print(f"monitor: {e}", flush=True)
            time.sleep(EVERY)

    def _feed_on(self):
        try:
            os.kill(int((RUN / "feed.pid").read_text()), 0)
            return True
        except (OSError, ValueError):
            return False

    def _run_feed(self):
        """Counts the camera's pictures with an ffmpeg that only copies the stream, while the page is open."""
        while True:
            if self._idle() or not self._feed_on():
                time.sleep(1)
                continue
            # setpriv: the counter ends together with the dashboard, however that ends.
            counter = subprocess.Popen(
                ["setpriv", "--pdeathsig", "TERM", "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "quiet",
                 "-rtsp_transport", "tcp", "-timeout", "5000000", "-i", FEED, "-map", "0:v", "-c", "copy",
                 "-stats_period", str(EVERY), "-progress", "pipe:1", "-f", "null", "-"],
                stdout=subprocess.PIPE, text=True)
            last = None
            for line in counter.stdout:
                if self._idle():
                    break
                if line.startswith("frame="):
                    frames, now = int(line[6:]), time.monotonic()
                    if last and now - last[1] > 1:
                        self.now["feedFps"] = round((frames - last[0]) / (now - last[1]), 1)
                    last = (frames, now)
            counter.terminate()
            counter.wait()
            self.now["feedFps"] = None
            time.sleep(1)

    def _run_hailo(self):
        """Its own thread, so a busy or missing Hailo never holds up the other numbers."""
        said = None
        while True:
            if self._idle():
                self.hailo = None                 # let go of the Hailo while nobody is looking
                self.now.update({"hailoTemp": None})
                time.sleep(1)
                continue
            try:
                if self.hailo is None:
                    from hailo_platform import Device
                    self.hailo = Device()
                t = self.hailo.control.get_chip_temperature()
                self.now.update({"hailoTemp": round(max(t.ts0_temperature, t.ts1_temperature))})
                said = None
            except Exception as e:
                self.hailo = None
                self.now.update({"hailoTemp": None})
                if str(e) != said:
                    said = str(e)
                    print(f"monitor: no Hailo temperature: {e}", flush=True)
                time.sleep(10)
            time.sleep(EVERY)
