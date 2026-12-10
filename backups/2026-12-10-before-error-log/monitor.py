"""
Live numbers for the dashboard: CPU load, CPU and Hailo temperature, and frames per second of what is running.

Frames per second are measured from outside, so the effect scripts need no changes: each one hands raw pictures to an
ffmpeg encoder, so (bytes that ffmpeg has read) / (bytes per picture) = pictures made. The camera feed has no such
step, so its pictures are counted as they arrive on its stream (not decoded, ~3 % of one CPU core).

Only measures while somebody has the page open.
"""

import os
import re
import subprocess
import threading
import time
from pathlib import Path

RUN = Path("/home/norb0rg/vision/run")
STEPS = ("karaoke", "vhs")           # the separate steps after an effect, see vis
FEED = "rtsp://127.0.0.1:8554/aw-e600"
EVERY = 2.0                          # seconds between measurements
IDLE = 15.0                          # seconds without a page asking before it pauses


def cpu_times():
    """(busy, total) CPU time since boot, all cores together."""
    v = [int(x) for x in Path("/proc/stat").read_text().splitlines()[0].split()[1:9]]
    idle = v[3] + v[4]
    return sum(v) - idle, sum(v)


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


class Monitor:
    def __init__(self, tasks):
        self.names = [t for t in tasks if t != "feed"] + list(STEPS)
        self.now = {"cpu": None, "cpuTemp": None, "fanRpm": None, "hailoTemp": None, "fps": {}, "feedFps": None}
        self.asked = 0.0
        self.wake = threading.Event()
        self.hailo = None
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

    def _run(self):
        last_cpu, last = None, {}
        while True:
            if self._idle():
                last_cpu, last = None, {}
                self.now.update({"cpu": None, "fps": {}})
                self.wake.clear()
                self.wake.wait()
            try:
                busy, total = cpu_times()
                cpu = None
                if last_cpu and total > last_cpu[1]:
                    cpu = round(100 * (busy - last_cpu[0]) / (total - last_cpu[1]))
                last_cpu = (busy, total)
                seen, fps = {}, {}
                for name, pid in self._running():
                    found = encoder_bytes(pid)
                    if found:
                        seen[name] = (*found, time.monotonic())
                        old = last.get(name)
                        if old and old[0] == found[0]:
                            fps[name] = round((found[1] - old[1]) / found[2] / (seen[name][3] - old[3]), 1)
                last = seen
                self.now.update({"cpu": cpu, "cpuTemp": round(cpu_temp()), "fanRpm": fan_rpm(), "fps": fps})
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
