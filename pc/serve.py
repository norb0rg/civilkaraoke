#!/usr/bin/env python3
"""Serve this folder on http://localhost:8070 — the PC/Mac side of Chimera.

A local page needs a real http origin: from file:// Chrome blocks part of what the page does.
Windows and macOS both: python3 pc/serve.py
"""
import functools
import http.server
import os
import socketserver
import webbrowser

PORT = int(os.environ.get("PC_PORT", "8070"))
HERE = os.path.dirname(os.path.abspath(__file__))


class Handler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store")       # always the page as it is on disk
        super().end_headers()

    def log_message(self, fmt, *args):                       # quiet: one line per start is enough
        pass


def main():
    socketserver.TCPServer.allow_reuse_address = True
    handler = functools.partial(Handler, directory=HERE)
    with socketserver.TCPServer(("127.0.0.1", PORT), handler) as httpd:
        url = f"http://localhost:{PORT}/"
        print(f"PC page on {url}  (Ctrl-C stops it)")
        webbrowser.open(url)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nstopped")


if __name__ == "__main__":
    main()
