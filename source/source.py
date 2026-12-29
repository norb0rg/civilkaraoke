#!/usr/bin/env python3
"""
Source: a YouTube stream or a saved video, in its own shape, on MediaMTX /aw-source (the preview's copy; the projector plays
the sharp version itself, see docs/stage-plan.md).

  youtube link (yt-dlp finds the stream, 480p) or a file in ~/Videos -> at most 704x440, its own shape -> /aw-source
  its sound, if on: output=pi plays it on the Pi (through PipeWire), held back by DELAY ms, because the picture needs time to
  get to the projector. output=pc puts it in the stream (Opus), and the dashboard page plays it on the computer it is open on;
  the page holds it back (its own delay setting), so no sound work on the Pi.
  A saved video always plays from its stream-ready version in ~/Videos/streaming (streaming.py), sent as it is, with no decoding
  or encoding. Without one, it is made first, and the video plays when it is done.

Run (normally by vis):  vis source youtube <link> [sound=on|off] [output=pi|pc] [delay=300] [loop=30]      vis source video <file> [...]      vis source off
By hand:                ~/vision/.venv/bin/python ~/vision/source/source.py youtube <link> sound=off

A live stream that breaks off, or a video that ends, starts again by itself (a video loops).
"""

import os
import subprocess
import sys
import threading
import time

import streaming

OUT = "rtsp://127.0.0.1:8554/aw-source"
YT_DLP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".venv", "bin", "yt-dlp")
FORMAT = "bv*[height<=480][protocol^=m3u8]+ba[protocol^=m3u8]/b[height<=480][protocol^=m3u8]/b[height<=480]"
SOUND = "off"
OUTPUT = "pi"                     # where the sound plays: "pi", or "pc" = the dashboard page
DELAY = 300                       # ms
# The YouTube choices (the Source box shows them, dashboard/params.py reads this list): title, link, and a filter that
# hides a logo, applied after the picture is made 704x396 (16:9); "" = none. delogo fills the area from the pixels
# around it (about 0.1 % CPU on top of the encode that runs anyway). Loop (loop=30) goes through them in this order.
MEDVIEW = "delogo=x=638:y=8:w=63:h=57"          # the red "MED view" box, top right, in all MEDview streams
YOUTUBE = [
    ("MEDview: DN-Skrapan, Stockholm (live)", "https://www.youtube.com/watch?v=agY6ZaM1G_o", MEDVIEW),
    ("The Gävle Goat (live)", "https://www.youtube.com/watch?v=1Rx9toJqWNw", ""),
    ("MEDview: Liseberg, Göteborg (live)", "https://www.youtube.com/watch?v=AqkYfZl4vkA", MEDVIEW),
    ("MEDview: Brunnsparken, Varberg (live)", "https://www.youtube.com/watch?v=IEDF51akADs", MEDVIEW),
    ("MEDview: Varbergs torg (live)", "https://www.youtube.com/watch?v=BMTxMn6IYBQ", MEDVIEW),
    ("Stora torg, Kristianstad (live)", "https://www.youtube.com/watch?v=v7wWIO7brSM", ""),
]
LOOP_SIZE = (704, 396)            # loop: every stream is drawn in this size (its own shape inside, black bars if needed)
LOOP_AHEAD = 12                   # loop: seconds before its turn that the next stream is started (finding it takes a few)
LOOP_WAIT = 20                    # loop: seconds to keep the current one longer if the next is not there yet
CONTROL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "run", "source.control")
SOUND_FILE = CONTROL.replace("control", "sound")   # "on" or "off": Audio on/off, changed while it plays (vis source sound)
playing = {"pid": None}                            # the ffmpeg that plays now


def sound_wanted():
    try:
        return open(SOUND_FILE).read().strip() == "on"
    except OSError:
        return False


def pipewire_node(pid):
    """The PipeWire node of ffmpeg's sound (output=pi), found by its process id."""
    import json
    try:
        nodes = json.loads(subprocess.run(["pw-dump"], capture_output=True, text=True, timeout=3).stdout)
    except (subprocess.SubprocessError, ValueError):
        return None
    for n in nodes:
        props = n.get("info", {}).get("props", {}) if n.get("type") == "PipeWire:Interface:Node" else {}
        if str(props.get("application.process.id")) == str(pid) and props.get("media.class") == "Stream/Output/Audio":
            return n["id"]
    return None


def keep_muted():
    """output=pi: the sound always plays into PipeWire, and Audio on/off mutes it there, so the video goes on. The sound
    starts DELAY ms late (adelay), which leaves time to mute a new ffmpeg before anything is heard."""
    done = (None, None)
    while True:
        time.sleep(0.1)
        state = (playing["pid"], sound_wanted())
        if state[0] is None or state == done:
            continue
        node = None
        for _ in range(30):
            node = pipewire_node(state[0])
            if node or playing["pid"] != state[0]:
                break
            time.sleep(0.1)
        if node:
            subprocess.run(["wpctl", "set-mute", str(node), "0" if state[1] else "1"])
            done = state
# A saved video can be paused and started again from the beginning: `vis source pause|play|restart` writes the word to
# CONTROL; this script and the projector's stage (stage/stage.py) both follow it.


def youtube(link):
    """(is it live, the stream addresses: [video, audio] or [both]). The addresses work for some hours."""
    found = subprocess.run([YT_DLP, "--no-warnings", "--no-playlist", "-f", FORMAT, "--print", "is_live", "--print", "urls", link],
                           capture_output=True, text=True, timeout=60)
    lines = found.stdout.split()
    if found.returncode or len(lines) < 2:
        raise RuntimeError((found.stderr.strip().splitlines() or ["yt-dlp found nothing"])[-1])
    return lines[0] == "True", lines[1:]


def cover_for(link):
    """The logo filter of a YouTube link in YOUTUBE, or ""."""
    return next((f for _t, url, f in YOUTUBE if url.split("v=")[-1] in link), "")


ERRORS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs", "source-errors.log")
LOOP_STALL = 6                    # loop: seconds without a new picture before a playing stream counts as broken


def title_of(link):
    return next((t for t, url, _f in YOUTUBE if url == link), link)


def report(text):
    """A problem with a stream: into source.log (vis log source) and, with date and time, into logs/source-errors.log."""
    print(f"Error: {text}", flush=True)
    try:
        with open(ERRORS, "a") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {text}\n")
    except OSError:
        pass


class Reader:
    """Loop: one YouTube stream, decoded to raw pictures of LOOP_SIZE in its own thread. frame = the newest picture.
    dead = it can't play (not found, ended, or no new picture for LOOP_STALL s); the reason goes to report()."""

    def __init__(self, link):
        self.link, self.frame, self.count, self.proc, self.dead, self.stopped = link, None, 0, None, False, False
        self.said = []                                     # ffmpeg's last error lines
        self.newest = time.monotonic()                     # when the last picture came
        threading.Thread(target=self.run, daemon=True).start()

    def fail(self, why):
        if not self.stopped and not self.dead:
            report(f"{title_of(self.link)}: {why}")
        self.dead = True

    def run(self):
        try:
            live, inputs = youtube(self.link)
        except subprocess.TimeoutExpired:
            return self.fail("YouTube did not answer within 60 s")
        except RuntimeError as e:
            return self.fail(str(e))
        if self.stopped:
            return
        w, h = LOOP_SIZE
        cover = cover_for(self.link)
        cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", *([] if live else ["-re"]),
               "-rw_timeout", "10000000", "-i", inputs[0],                       # a connection silent for 10 s is an error
               "-map", "0:v:0", "-vf", f"scale={w}:{h}:force_original_aspect_ratio=decrease:flags=bilinear,pad={w}:{h}:-1:-1,"
               f"setsar=1,fps=30,format=yuv420p" + ("," + cover if cover else ""), "-f", "rawvideo", "-"]
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)
        threading.Thread(target=self.listen, daemon=True).start()
        size = w * h * 3 // 2
        while not self.stopped:
            picture = self.proc.stdout.read(size)
            if len(picture) < size:
                break
            self.frame, self.count, self.newest = picture, self.count + 1, time.monotonic()
        self.proc.wait()
        self.fail("the stream ended" + (": " + " | ".join(self.said[-2:]) if self.said else f" (ffmpeg exit {self.proc.returncode})"))

    def listen(self):                                      # ffmpeg's error lines, kept for the report
        for line in self.proc.stderr:
            self.said = (self.said + [line.decode(errors="replace").strip()])[-5:]

    def ready(self):
        return self.count >= 15 and not self.dead          # half a second of pictures: it really plays

    def check(self):
        """Playing, but no new picture for LOOP_STALL s: broken."""
        if self.count and not self.dead and time.monotonic() - self.newest > LOOP_STALL:
            self.fail(f"no new picture for {LOOP_STALL} s")
            self.stop(quiet=False)

    def stop(self, quiet=True):
        self.stopped = self.stopped or quiet
        if self.proc:
            self.proc.kill()


def loop(first, every):
    """Go through YOUTUBE every `every` seconds, starting at `first`, as one unbroken stream on /aw-source: one encoder
    sends whichever stream is on; the next one is started LOOP_AHEAD s early, so it already plays at its turn (two run
    at the same time for those seconds). No sound. Returns when the encoder stops (then main starts it again).
    Failsafe: a stream that can't be found or doesn't start within its turn + LOOP_WAIT s is skipped; one that breaks
    while it plays is replaced at once by the next (the last picture stays meanwhile). All go to logs/source-errors.log."""
    links = [url for _t, url, _f in YOUTUBE]
    at = next((i for i, url in enumerate(links) if url.split("v=")[-1] in first), 0)
    w, h = LOOP_SIZE
    enc = subprocess.Popen(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "yuv420p",
                            "-s", f"{w}x{h}", "-r", "30", "-i", "-", "-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency",
                            "-b:v", "3M", "-g", "30", "-f", "rtsp", "-rtsp_transport", "tcp", OUT], stdin=subprocess.PIPE)
    black = bytes([16]) * (w * h) + bytes([128]) * (w * h // 2)
    now, nxt = Reader(links[at]), None
    turn = time.monotonic() + every                       # when the next one takes over
    last, tick, failed = black, time.monotonic(), 0
    print(f"Loop: {title_of(links[at])}", flush=True)
    try:
        while enc.poll() is None:
            t = time.monotonic()
            now.check()
            if nxt is None and (t >= turn - LOOP_AHEAD or now.dead):
                nxt = Reader(links[(at + 1) % len(links)])
            if nxt is not None and nxt.dead:              # that one does not play now: skip it, try the one after it
                print(f"Loop: skipping {title_of(nxt.link)}", flush=True)
                failed += 1
                if failed >= len(links):                  # none of them plays: wait a little before the next round
                    report("no YouTube stream in the loop plays; trying again in 30 s")
                    failed, turn = 0, t + 30
                at = (at + 1) % len(links)
                nxt = None if failed == 0 else Reader(links[(at + 1) % len(links)])
            if nxt is not None and nxt.ready() and (t >= turn or now.dead):
                now.stop()
                now, nxt, at, failed = nxt, None, (at + 1) % len(links), 0
                turn = t + every
                print(f"Loop: {title_of(now.link)}", flush=True)
            elif nxt is not None and t >= turn + LOOP_WAIT:   # the next one takes too long: give it up, try the one after
                report(f"{title_of(nxt.link)}: did not start within {LOOP_AHEAD + LOOP_WAIT} s; skipped")
                nxt.stop()
                at = (at + 1) % len(links)
                nxt, turn = None, t + LOOP_AHEAD
            if now.frame is not None and not now.dead:
                last = now.frame
            enc.stdin.write(last)
            tick += 1 / 30
            time.sleep(max(0.0, tick - time.monotonic()))
            if time.monotonic() - tick > 1:               # fell far behind (busy Pi): don't rush to catch up
                tick = time.monotonic()
    except (BrokenPipeError, KeyboardInterrupt):
        pass
    finally:
        for r in (now, nxt):
            if r:
                r.stop()
        enc.kill()
    if enc.returncode not in (0, -9, None):
        report(f"loop: the stream to /aw-source stopped (ffmpeg exit {enc.returncode}); starting again")


def command(inputs, sound, output, delay, loop, live=False, start=0.0, cover=""):
    """start: seconds into a saved video; from there it plays to the end once (then it loops from the beginning).
    cover: an extra ffmpeg filter (COVER), for a stream that is encoded here."""
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error"]
    for url in inputs:
        # A file or a recorded YouTube video at its own speed. A live stream comes at its own speed anyway: not held back,
        # so it can catch up after a hiccup (held back, a hiccup of 10 s made MediaMTX drop it).
        pace = (["-re", "-ss", f"{start:.2f}"] if start else ["-re", "-stream_loop", "-1"]) if loop else [] if live else ["-re"]
        cmd += [*pace, "-i", url]
    if loop and streaming.is_ready(inputs[0]):          # a stream-ready saved video: sent as it is
        cmd += ["-map", "0:v:0", "-c:v", "copy"]
    else:
        cmd += ["-map", "0:v:0", "-vf", streaming.fit(streaming.PREVIEW_BOX) + ",fps=30" + ("," + cover if cover else ""),   # its own shape, like a saved video
                "-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency", "-b:v", "3M", "-g", "30"]
    audio = f"{len(inputs) - 1}:a:0?"
    if sound == "on" and output == "pc":                # in the stream, for the browser (WebRTC carries Opus)
        cmd += ["-map", audio, "-c:a", "libopus", "-b:a", "128k", "-ar", "48000", "-ac", "2"]
    cmd += ["-f", "rtsp", "-rtsp_transport", "tcp", OUT]
    if sound == "on" and output == "pi":
        cmd += ["-map", audio, "-af", f"adelay={delay}:all=1", "-f", "pulse", "-buffer_duration", "100", "-name", "vis source", "default"]
    return cmd


STILL = CONTROL.replace("control", "still.png")


def still(video, at):
    """While paused: the picture at `at` seconds, sent again and again (5 a second), so the preview shows it."""
    return ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{at:.2f}", "-i", video, "-frames:v", "1", STILL], \
           ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-re", "-loop", "1", "-framerate", "5",
            "-i", STILL, "-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency", "-pix_fmt", "yuv420p",
            "-g", "5", "-f", "rtsp", "-rtsp_transport", "tcp", OUT]


def control():
    """(word, when) from CONTROL, or (None, 0)."""
    try:
        return open(CONTROL).read().split()[0], os.path.getmtime(CONTROL)
    except (OSError, IndexError):
        return None, 0.0


def duration(video):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video],
                         capture_output=True, text=True).stdout.strip()
    try:
        return float(out)
    except ValueError:
        return 0.0


def tell_stage(proc):
    """Once ffmpeg's first second of picture and sound is on its way, CONTROL says "playing": the stage, which held the
    projector's copy of the video at the same moment, lets it go on then, so the projector, the preview and the sound start
    together (not the stage at once and the stream a moment later)."""
    told = False
    for line in proc.stdout:
        if not told and line.startswith("out_time_us=") and line.strip().split("=")[1].lstrip("-").isdigit() and int(line.strip().split("=")[1]) > 0:
            with open(CONTROL, "w") as f:
                f.write("playing\n")
            told = True


def play_video(video, sound, output, delay, paused=False):
    """A saved video in a loop, which can be paused and restarted (CONTROL). paused: it waits at its first picture for Play."""
    length, at, seen = duration(video), 0.0, control()[1]
    try:
        os.remove(CONTROL)                      # a new video
    except OSError:
        pass
    if paused:                                  # the stage and the dashboard read this too
        with open(CONTROL, "w") as f:
            f.write("pause\n")
        seen = control()[1]
    while True:
        if paused:                              # loaded, waiting: straight to the still picture below
            paused, word, played = False, "pause", 0.0
        else:
            cmd = command([video], sound, output, delay, True, start=at)
            cmd[1:1] = ["-progress", "pipe:1", "-nostats"]      # tells when it really sends: then the projector goes too
            began, proc = time.monotonic(), subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True)
            playing["pid"] = proc.pid
            threading.Thread(target=tell_stage, args=(proc,), daemon=True).start()
            word = None
            while proc.poll() is None:
                time.sleep(0.2)
                word, when = control()
                if when > seen:
                    seen = when
                    if word in ("pause", "restart"):
                        break
                word = None
            played = time.monotonic() - began
            if proc.poll() is None:
                proc.terminate()
                proc.wait()
        if word == "restart":
            at = 0.0
            continue
        if word != "pause":                     # it ended: the run from `at` was once to the end, or it stopped
            at = 0.0
            time.sleep(0 if played > 5 else 2)
            continue
        at = (at + played) % length if length else 0.0
        print(f"Paused at {at:.1f} s", flush=True)
        grab, show = still(video, at)
        subprocess.run(grab)
        frozen = subprocess.Popen(show)
        while True:
            time.sleep(0.2)
            if frozen.poll() is not None:               # the paused picture's stream dropped (e.g. MediaMTX busy): again
                time.sleep(1)
                frozen = subprocess.Popen(show)
            word, when = control()
            if when > seen:
                seen = when
                if word in ("play", "restart"):
                    break
        frozen.terminate()
        frozen.wait()
        if word == "restart":
            at = 0.0
        print("Playing", flush=True)


def black():
    """A black screen as the source: 16:9, a few pictures a second, next to nothing to encode."""
    while True:
        try:
            subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-re", "-f", "lavfi", "-i",
                            "color=c=black:s=704x396:r=10", "-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency",
                            "-pix_fmt", "yuv420p", "-g", "10", "-f", "rtsp", "-rtsp_transport", "tcp", OUT])
        except KeyboardInterrupt:
            return
        print("The black stream stopped; starting again", flush=True)
        time.sleep(2)


def main():
    if sys.argv[1:2] == ["black"]:
        print("Source: a black screen -> http://192.168.1.18:8889/aw-source", flush=True)
        return black()
    if len(sys.argv) < 3 or sys.argv[1] not in ("youtube", "video"):
        sys.exit("Use: source.py youtube <link> | video <file> [sound=on|off] [output=pi|pc] [delay=300]")
    kind, what, sound, output, delay, every = sys.argv[1], sys.argv[2], SOUND, OUTPUT, DELAY, 0
    start_paused = False                          # start=paused: a saved video loads and waits for Play
    for word in sys.argv[3:]:
        name, _, value = word.partition("=")
        if name == "sound" and value in ("on", "off"):
            sound = value
        elif name == "output" and value in ("pi", "pc"):
            output = value
        elif name == "delay" and value.isdigit():
            delay = int(value)
        elif name == "start" and value == "paused":
            start_paused = True
        elif name == "loop" and value.isdigit():
            every = int(value)
        else:
            sys.exit(f"Unknown setting '{word}'. Use sound=on|off, output=pi|pc, delay=300 or loop=30 (YouTube)")
    if kind == "video":
        what = os.path.join(os.path.expanduser("~/Videos"), what)
        if not os.path.isfile(what):
            sys.exit(f"No video {what}")
    print(f"Source: {kind} {sys.argv[2]}, sound {("on the Pi" if output == "pi" else "on this computer") if sound == "on" else "off"} -> http://192.168.1.18:8889/aw-source", flush=True)
    if kind == "youtube" and every > 0:
        print(f"Loop: every {every} s through {len(YOUTUBE)} YouTube streams, no sound", flush=True)
        while True:
            try:
                loop(what, every)
            except KeyboardInterrupt:
                return
            print("The loop's stream stopped; starting again", flush=True)
            time.sleep(5)
    # A single video or stream always carries its sound; sound=off only mutes it (see keep_muted, and the page for output=pc),
    # so Audio can be switched while it plays.
    with open(SOUND_FILE, "w") as f:
        f.write(sound)
    sound = "on"
    if output == "pi":
        threading.Thread(target=keep_muted, daemon=True).start()
    if kind == "video":
        video = streaming.ensure(what, lambda text: print(text, flush=True)) or sys.exit("Could not make the stream-ready version")
        try:
            play_video(video, sound, output, delay, start_paused)
        except KeyboardInterrupt:
            pass
        return
    while True:
        try:
            live, inputs = youtube(what) if kind == "youtube" else (False, [streaming.ensure(what, lambda text: print(text, flush=True)) or sys.exit("Could not make the stream-ready version")])
        except (RuntimeError, subprocess.TimeoutExpired) as e:
            report(f"{title_of(what)}: {e}; trying again in 10 s")
            time.sleep(10)
            continue
        began = time.monotonic()
        try:
            proc = subprocess.Popen(command(inputs, sound, output, delay, kind == "video", live, cover=cover_for(what)))
            playing["pid"] = proc.pid
            proc.wait()
        except KeyboardInterrupt:
            return
        print("The stream stopped; starting again", flush=True)
        time.sleep(2 if time.monotonic() - began > 30 else 10)


if __name__ == "__main__":
    main()
