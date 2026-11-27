"""Serve the recorded-ATC demo on the local machine."""

import argparse
import hashlib
import json
import math
import re
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path
from time import perf_counter
from typing import Callable
from urllib.parse import urlsplit

from .explain import explain
from .local_asr import DECODING, DEMO_FILES, DEMO_MODEL, DEMO_REVISION, load_local_recognizer
from atc_contracts import load_manifest, resolve_file, sha256_file


ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}
UI_FIELDS = ("clip_id", "duration_s", "sample_rate_hz", "context", "speaker_role",
             "role_source", "source_id", "source_version", "manifest_version")


def _valid_json(value):
    if isinstance(value, dict):
        return {key: _valid_json(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_valid_json(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


class RecordingDemo:
    def __init__(self, root: Path, manifest: str, recognize: Callable[[Path], dict],
                 clip_ids: list[str] | None = None):
        self.root = root.resolve(strict=True)
        path = resolve_file(self.root, manifest)
        records = load_manifest(path, self.root, allowed_splits={"development", "demo"})
        all_clips = {row["clip_id"]: row for row in records}
        if clip_ids and any(clip_id not in all_clips for clip_id in clip_ids):
            raise ValueError("A requested clip is missing from the manifest")
        self.clips = {clip_id: all_clips[clip_id] for clip_id in (clip_ids or list(all_clips))}
        if not self.clips:
            raise ValueError("The manifest contains no playable clips")
        self.manifest_sha256 = sha256_file(path)
        self.recognize = recognize
        self.inference_lock = threading.Lock()
        self.run_dir = self.root / "06_pipeline_runs" / "recording-demo"
        if not self.run_dir.resolve().is_relative_to(self.root):
            raise ValueError("Run output must stay inside the data root")

    def list_clips(self) -> list[dict]:
        return [{key: row[key] for key in UI_FIELDS} for row in self.clips.values()]

    def audio(self, clip_id: str) -> bytes:
        row = self.clips[clip_id]
        path = resolve_file(self.root, row["audio_relpath"])
        contents = path.read_bytes()
        if hashlib.sha256(contents).hexdigest() != row["sha256"]:
            raise ValueError("Audio checksum changed")
        return contents

    def process(self, clip_id: str) -> dict:
        row = self.clips[clip_id]
        with self.inference_lock:
            path = resolve_file(self.root, row["audio_relpath"])
            if sha256_file(path) != row["sha256"]:
                raise ValueError("Audio checksum changed")
            started = perf_counter()
            raw = self.recognize(path)
            asr_seconds = round(perf_counter() - started, 3)
            if sha256_file(path) != row["sha256"]:
                raise ValueError("Audio changed during transcription")

        started = perf_counter()
        analysis = explain(raw["text"], row["speaker_role"], raw.get("segments", []))
        result = {
            "pipeline_revision": "recording-demo-v1",
            "run_id": uuid.uuid4().hex,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "output_origin": "fresh",
            "clip": {key: row[key] for key in (*UI_FIELDS, "source_item_id", "session_id", "split", "source_review_sha256")},
            "audio_sha256": row["sha256"],
            "manifest_sha256": self.manifest_sha256,
            "transcript_raw": raw["text"],
            "model": DEMO_MODEL,
            "model_revision": DEMO_REVISION,
            "decoding": DECODING,
            "timings_s": {"transcription": asr_seconds, "explanation": round(perf_counter() - started, 3)},
            **analysis,
        }
        self.run_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".recording-", dir=self.run_dir) as tmp:
            staged = Path(tmp) / "result.json"
            staged.write_text(json.dumps({**result, "raw_asr": _valid_json(raw)}, ensure_ascii=False,
                                         allow_nan=False, indent=2) + "\n", encoding="utf-8")
            staged.chmod(0o600)
            staged.rename(self.run_dir / f"{result['run_id']}.json")
        return result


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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--manifest", required=True, help="Development or demo manifest relative to ATC_DATA_ROOT")
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--clip-id", action="append", help="Limit the app to specific clip IDs, in this order")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    try:
        recognize = load_local_recognizer(args.model_dir, DEMO_FILES)
        demo = RecordingDemo(args.data_root, args.manifest, recognize, args.clip_id)
        with DemoServer(("127.0.0.1", args.port), demo) as server:
            print(f"http://127.0.0.1:{server.server_port}", flush=True)
            server.serve_forever()
    except (OSError, ValueError) as error:
        parser.exit(2, f"Demo could not start: {error}\n")
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
