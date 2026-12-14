"""Films Chimera's singing head: its own drawing code (web/chimera) runs in a hidden browser, picture by picture, from the movements saved
while it sang (sung/*.tele). Black background. Kept in ~/.cache/karaoke."""
import hashlib
import mimetypes
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

WEB = Path(__file__).parent.parent / "web"
KEEP = Path.home() / ".cache/karaoke"
PAGE = """<!DOCTYPE html><canvas id="c" width="%d" height="%d"></canvas><script type="module">
const tell = (what, body) => fetch("/" + what, {method: "POST", body});
try {
  const view = await import("/karaoke/chimera-view.js"), tele = new view.TeleTrack(await (await fetch("/tele")).arrayBuffer());
  const c = document.getElementById("c"), draw = view.bareHead(c, "%s", tele), fps = %d, count = Math.floor(tele.duration * fps);
  for (let i = 0; i < count; i++) { draw(i / fps, 1 / fps); await tell("picture", await new Promise(r => c.toBlob(r, "image/jpeg", .95))); }
  await tell("done", "");
} catch (e) { await tell("failed", String(e.stack || e)); }
</script>"""


def film(tele, voice, width, height, fps):
    """The video file with the head; its first picture is at bar 1."""
    code = hashlib.sha1((WEB / "chimera-view.js").read_bytes() + f"{tele.name}{voice}{width}{height}{fps}".encode()).hexdigest()[:12]
    out = KEEP / f"head-{code}.mp4"
    if out.exists():
        return out
    KEEP.mkdir(parents=True, exist_ok=True)
    part = out.with_suffix(".part.mp4")
    write = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "mjpeg", "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "14",
                              "-pix_fmt", "yuv420p", part], stdin=subprocess.PIPE)
    over, state = threading.Event(), {"count": 0, "error": None}

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def answer(self, data=b"", kind="text/plain", code=200):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            path = urlsplit(self.path).path
            if path == "/":
                return self.answer((PAGE % (width, height, voice, fps)).encode(), "text/html")
            if path == "/tele":
                return self.answer(tele.read_bytes(), "application/octet-stream")
            file = (WEB / path.removeprefix("/karaoke/")).resolve()
            if not file.is_relative_to(WEB) or not file.is_file():
                return self.answer(code=404)
            self.answer(file.read_bytes(), {".js": "text/javascript", ".wasm": "application/wasm"}.get(file.suffix) or mimetypes.guess_type(file.name)[0] or "font/otf")

        def do_POST(self):
            data = self.rfile.read(int(self.headers["Content-Length"]))
            if self.path == "/picture":
                write.stdin.write(data)
                state["count"] += 1
                if state["count"] % (fps * 20) == 0:
                    print(f"head: {state['count'] // fps} seconds", flush=True)
            else:
                state["error"] = data.decode() if self.path == "/failed" else None
                state["end"] = True
                over.set()
            self.answer()

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        browser = subprocess.Popen(["chromium", "--headless", "--password-store=basic", f"--user-data-dir={profile}", "--disable-background-timer-throttling",
                                    f"http://127.0.0.1:{server.server_port}/"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        while not over.wait(5) and browser.poll() is None:
            pass
        browser.terminate()
        browser.wait()
    server.shutdown()
    write.stdin.close()
    if write.wait() or state["error"] or not state.get("end"):
        part.unlink(missing_ok=True)
        raise SystemExit(f"The head could not be filmed: {state['error'] or 'the browser or ffmpeg stopped'}")
    part.rename(out)
    return out
