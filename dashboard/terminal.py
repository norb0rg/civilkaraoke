"""
The dashboard's "Terminal": what the scripts print, as they print it, problems marked.

Follows ~/vision/logs/*.log and keeps every line (problems and whole Python tracebacks marked "bad"). What the
dashboard itself prints comes here too (Tee). Only what is new since the dashboard started.
"""

import re
import threading
import time
from pathlib import Path

RUN = Path("/home/norb0rg/vision/run")
LOGS = Path("/home/norb0rg/vision/logs")
PROBLEM = re.compile(r"error|exception|traceback|fail|fatal|critical|cannot|can't|could not|unable|invalid|no such|denied|"
                     r"not found|ignored:|timed? ?out|corrupt|non-existing|HAILO_[A-Z]|unexpectedly|Preview stopped:", re.I)
# ffmpeg says this whenever the program before or after it ends, so also at every normal stop.
STOPPING = re.compile(r"broken pipe|immediate exit requested|error (submitting|muxing|writing trailer|closing file)|"
                      r"task finished with error|terminating thread|last message repeated|keyboardinterrupt", re.I)
NORMAL = re.compile(r"^(Settings|Changed|Preview changed|Preview): ")     # may name a setting such as corrupt
HOLD = 5.0      # seconds a STOPPING line is held back: by then it is clear whether it was a normal stop


class Terminal:
    def __init__(self):
        self.lines, self.count, self.lock = [], 0, threading.Lock()
        self.files = {}        # inode -> (bytes read, the last bytes read)
        self.trace = {}        # source -> inside a traceback now
        self.held = []
        for file in LOGS.glob("*.log"):
            self._read(file, skip=True)
        threading.Thread(target=self._follow, daemon=True).start()

    def add(self, source, text, when=None, bad=True):
        with self.lock:
            last = self.lines[-1] if self.lines else None
            if last and (last["source"], last["text"]) == (source, text):
                last["times"] += 1
                return
            self.count += 1
            self.lines.append({"id": self.count, "time": when or time.time(), "source": source, "text": text[:400], "times": 1, "bad": bad})
            del self.lines[:-1000]

    def latest(self, n):
        with self.lock:
            return [dict(line) for line in self.lines[-n:]]

    def feed(self, source, line):
        """One printed line: kept, marked bad if it is a problem or part of a traceback."""
        line = re.sub(r"\x1b\[[0-9;]*m", "", line).rstrip()
        if not line:
            return
        if line.startswith("Traceback "):
            self.trace[source] = True
        elif self.trace.get(source):
            self.trace[source] = line.startswith(" ")        # the first line that isn't indented is the exception
        elif STOPPING.search(line):
            self.held.append((time.time(), source, line))
            return
        elif NORMAL.match(line) or not PROBLEM.search(line):
            return self.add(source, line, bad=False)
        self.add(source, line)

    def _read(self, file, skip=False):
        """The new text of a log. It starts over when the file was written anew."""
        try:
            with open(file, "rb") as f:
                stat = file.stat()
                done, tail = self.files.get(stat.st_ino, (0, b""))
                f.seek(max(0, done - len(tail)))
                if stat.st_size < done or f.read(len(tail)) != tail:
                    done, tail = 0, b""
                f.seek(stat.st_size if skip else done)
                data = f.read(200_000)
                whole = data[:data.rfind(b"\n") + 1]         # a half line waits for its end
                end = (stat.st_size if skip else done) + len(whole)
                f.seek(max(0, end - 64))
                self.files[stat.st_ino] = (end, f.read(end - max(0, end - 64)))
                return whole.decode(errors="replace")
        except OSError:
            return ""

    def _follow(self):
        while True:
            try:
                for file in LOGS.glob("*.log"):
                    for line in re.split(r"[\r\n]+", self._read(file)):
                        self.feed(file.stem, line)
                for item in [i for i in self.held if time.time() - i[0] > HOLD]:
                    self.held.remove(item)
                    when, source, line = item
                    if (RUN / f"{source}.pid").exists():     # vis stop removes it, so this was not a normal stop
                        self.add(source, line, when)
            except Exception as e:
                self.add("dashboard", f"terminal: {e!r}")
            time.sleep(1)


class Tee:
    """Takes the place of sys.stdout and sys.stderr: prints as before, and shows problems in the terminal as well."""

    def __init__(self, stream, terminal):
        self.stream, self.terminal, self.rest = stream, terminal, ""

    def write(self, text):
        self.stream.write(text)
        *lines, self.rest = (self.rest + text).split("\n")
        for line in lines:
            self.terminal.feed("dashboard", line)
        return len(text)

    def flush(self):
        self.stream.flush()
