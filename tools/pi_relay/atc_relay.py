#!/usr/bin/env python3
"""Serve what a Raspberry Pi's browser is playing as a WAV stream on the local network.

The Pi's desktop browser plays a feed (for example LiveATC JFK) as a normal listener into a
PipeWire virtual speaker named "atc_feed". This server records that speaker's monitor with ffmpeg
and serves it as one endless 16 kHz mono 16-bit WAV stream to ATCCast on the same network.
Nothing is relayed beyond the team's own devices.

    GET /feed.wav?token=...   endless WAV stream (any number of listeners share one recording)
    GET /health?token=...     JSON: running, listeners, recent level

Standard library only. The recording starts with the first listener and stops 60 s after the last.
A slow listener loses its own oldest audio; it never stalls the others or the recording.
"""

import argparse
import hmac
import json
import math
import queue
import struct
import subprocess
import threading
import time
from array import array
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

RATE = 16000
CHUNK = 3200  # 0.1 s of 16-bit mono
IDLE_STOP_S = 60
TOKEN_FILE = Path.home() / ".config" / "atc-relay" / "token"


def wav_header() -> bytes:
    """A WAV header with the largest sizes, as streaming servers use for audio of unknown length."""
    return (b"RIFF" + struct.pack("<I", 0xFFFFFFFF) + b"WAVE" + b"fmt " +
            struct.pack("<IHHIIHH", 16, 1, 1, RATE, RATE * 2, 2, 16) + b"data" + struct.pack("<I", 0xFFFFFFFF))


class Recorder:
    def __init__(self, source: str):
        self.source = source
        self.lock = threading.Lock()
        self.listeners: set[queue.Queue] = set()
        self.process: subprocess.Popen | None = None
        self.idle_since: float | None = None
        self.level = 0.0

    def join(self) -> queue.Queue:
        inbox: queue.Queue = queue.Queue(maxsize=100)  # 10 s
        with self.lock:
            self.listeners.add(inbox)
            self.idle_since = None
            if not self.process or self.process.poll() is not None:
                self.process = subprocess.Popen(
                    ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-f", "pulse", "-i", self.source,
                     "-ac", "1", "-ar", str(RATE), "-f", "s16le", "pipe:1"],
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
                threading.Thread(target=self._pump, args=(self.process,), daemon=True).start()
        return inbox

    def leave(self, inbox: queue.Queue) -> None:
        with self.lock:
            self.listeners.discard(inbox)
            if not self.listeners:
                self.idle_since = time.monotonic()

    def _pump(self, process: subprocess.Popen) -> None:
        while chunk := process.stdout.read(CHUNK):
            samples = array("h", chunk[: len(chunk) - len(chunk) % 2])
            if samples:
                self.level = math.sqrt(sum(s * s for s in samples) / len(samples))
            with self.lock:
                for inbox in list(self.listeners):
                    if inbox.full():
                        try:
                            inbox.get_nowait()  # Drop this listener's oldest audio, not everyone's.
                        except queue.Empty:
                            pass
                    inbox.put_nowait(chunk)
                idle = self.idle_since is not None and time.monotonic() - self.idle_since > IDLE_STOP_S
            if idle:
                process.terminate()
                break
        process.wait()


class Handler(BaseHTTPRequestHandler):
    server_version = "atc-relay/1"

    def log_message(self, fmt, *args):  # Quiet; systemd keeps errors only.
        pass

    def _authorised(self, query: dict) -> bool:
        given = query.get("token", [""])[0]
        return bool(given) and hmac.compare_digest(given, self.server.token)

    def do_GET(self) -> None:
        parts = urlsplit(self.path)
        query = parse_qs(parts.query)
        if not self._authorised(query):
            self.send_error(403)
            return
        recorder: Recorder = self.server.recorder
        if parts.path == "/health":
            body = json.dumps({"running": bool(recorder.process and recorder.process.poll() is None),
                               "listeners": len(recorder.listeners), "level": round(recorder.level)}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if parts.path != "/feed.wav":
            self.send_error(404)
            return
        inbox = recorder.join()
        try:
            self.send_response(200)
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(wav_header())
            while True:
                self.wfile.write(inbox.get(timeout=30))
        except (BrokenPipeError, ConnectionResetError, queue.Empty, OSError):
            pass
        finally:
            recorder.leave(inbox)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8790)
    parser.add_argument("--source", default="atc_feed.monitor", help="PulseAudio/PipeWire source to record")
    args = parser.parse_args()
    token = TOKEN_FILE.read_text().strip()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    server.daemon_threads = True
    server.token, server.recorder = token, Recorder(args.source)
    print(f"atc-relay on {args.host}:{args.port}, recording {args.source}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
