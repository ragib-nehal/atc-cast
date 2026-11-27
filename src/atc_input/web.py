"""Serve a RecordingDemo over HTTP on the loopback interface."""

import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from urllib.parse import urlsplit

from .app import RecordingDemo

ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}


class DemoServer(ThreadingHTTPServer):
    def __init__(self, address, demo: RecordingDemo):
        self.demo = demo
        super().__init__(address, DemoHandler)


class DemoHandler(BaseHTTPRequestHandler):
    def _trusted_host(self) -> bool:
        port = self.server.server_port
        return self.headers.get("Host") in {f"localhost:{port}", f"127.0.0.1:{port}"}

    def _send(self, status: int, payload: bytes, content_type: str, headers=()) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; base-uri 'none'; frame-ancestors 'none'")
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(payload)

    def _json(self, status: int, value: dict | list) -> None:
        self._send(status, json.dumps(value, ensure_ascii=False, allow_nan=False).encode(), "application/json")

    def _audio(self, clip_id: str) -> None:
        audio = self.server.demo.audio(clip_id)
        size = len(audio)
        headers = [("Accept-Ranges", "bytes")]
        partial = self.headers.get("Range")
        if not partial:
            self._send(200, audio, "audio/wav", headers)
            return
        match = re.fullmatch(r"bytes=([0-9]{0,16})-([0-9]{0,16})", partial)
        if not match or not (match[1] or match[2]):
            self._send(416, b"", "audio/wav", [("Content-Range", f"bytes */{size}")])
            return
        if match[1]:
            start = int(match[1])
            end = min(int(match[2]), size - 1) if match[2] else size - 1
        else:
            start, end = max(0, size - int(match[2])), size - 1
        if start > end:
            self._send(416, b"", "audio/wav", [("Content-Range", f"bytes */{size}")])
            return
        headers.append(("Content-Range", f"bytes {start}-{end}/{size}"))
        self._send(206, audio[start:end + 1], "audio/wav", headers)

    def do_GET(self) -> None:
        if not self._trusted_host():
            self._json(403, {"error": "Open the demo from its loopback address."})
            return
        path = urlsplit(self.path).path
        if path in ASSETS:
            filename, content_type = ASSETS[path]
            self._send(200, (files("atc_input") / "demo_assets" / filename).read_bytes(), content_type)
        elif path == "/api/clips":
            self._json(200, self.server.demo.list_clips())
        elif match := re.fullmatch(r"/audio/([A-Za-z0-9_-]+)", path):
            try:
                self._audio(match[1])
            except KeyError:
                self._json(404, {"error": "Clip unavailable."})
            except (OSError, ValueError):
                self._json(409, {"error": "The recording no longer matches its manifest."})
        else:
            self._json(404, {"error": "Not found."})

    def do_POST(self) -> None:
        origin = self.headers.get("Origin")
        if not self._trusted_host() or (origin and origin != f"http://{self.headers.get('Host')}"):
            self._json(403, {"error": "Run transcription from the local demo."})
            return
        match = re.fullmatch(r"/api/clips/([A-Za-z0-9_-]+)/process", urlsplit(self.path).path)
        if not match or match[1] not in self.server.demo.clips:
            self._json(404, {"error": "Clip unavailable."})
            return
        try:
            result = self.server.demo.process(match[1])
        except (OSError, RuntimeError, ValueError):
            self._json(500, {"error": "Could not process this recording. Check the model and audio files, then retry."})
        else:
            self._json(200, result)
