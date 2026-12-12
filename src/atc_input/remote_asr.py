"""Let a team GPU server transcribe for the hosted API, with the local model as the fallback.

The hosted API (on the Pi) is slow at Whisper large-v3-turbo on its CPU. A team GPU server that
can make outbound HTTPS requests runs a worker that asks the API for clips, transcribes them and
posts the transcripts back. Nothing connects to the GPU server, and the API needs no new ingress:
the worker reaches it through the same hostname as the site.

When no worker has asked for work recently, or the worker does not answer in time, the API uses
its own model. Both sides load the same registered model files, checked by checksum, so the
recognizer named in every record is the one that ran; each raw output also says which backend ran.

Worker, on the GPU machine:

    python -m atc_input.remote_asr --api https://api.atccast.app --data-root <dir with 05_model_cache> \\
        --model us-atc-v3-ct2-int8 --device cuda --device-index 2 --compute-type float32 --token-file <file>

API: set ATC_ASR_WORKER_TOKEN (at least 32 characters) to accept a worker.
"""

from __future__ import annotations

import argparse
import base64
import json
import queue
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .local_asr import RECOGNIZERS, Recognizer, load_named_recognizer

WAIT_S = 15.0         # how long a clip waits for the worker before the local model takes it
POLL_S = 20.0         # how long the worker's request for work is held open
FRESH_S = 45.0        # a worker that asked within this long counts as present
MAX_RESULT = 1 << 20  # a transcript with its segments is a few kB


class JobBroker:
    """Clips waiting for the GPU worker, and the transcripts it sends back."""

    def __init__(self, token: str, wait_s: float = WAIT_S, fresh_s: float = FRESH_S,
                 clock: Callable[[], float] = time.monotonic):
        if len(token) < 32:
            raise ValueError("The worker token must be at least 32 characters")
        self.token, self.wait_s, self.fresh_s, self.clock = token, wait_s, fresh_s, clock
        self.jobs: queue.Queue = queue.Queue()
        self.pending: dict[str, list] = {}  # id → [event, raw or None]
        self.lock = threading.Lock()
        self.last_poll = float("-inf")
        self.models: frozenset[str] = frozenset()  # the models the worker said it has loaded

    def present(self, model: str | None = None) -> bool:
        fresh = self.clock() - self.last_poll < self.fresh_s
        return fresh and (model is None or model in self.models)

    def submit(self, model: str, audio: bytes, prompt: str | None, decoding: dict | None) -> dict | None:
        """The worker's transcript, or None when no worker has this model or it does not answer in time."""
        if not self.present(model):
            return None
        job_id = uuid.uuid4().hex
        slot = [threading.Event(), None]
        with self.lock:
            self.pending[job_id] = slot
        self.jobs.put({"id": job_id, "model": model, "audio_b64": base64.b64encode(audio).decode(),
                       "prompt": prompt, "decoding": _jsonable(decoding)})
        slot[0].wait(self.wait_s)
        with self.lock:
            self.pending.pop(job_id, None)
        return slot[1]

    def next(self, timeout: float = POLL_S, models: frozenset[str] | None = None) -> dict | None:
        """The next clip still waiting for an answer, held open up to timeout seconds."""
        if models is not None:
            self.models = frozenset(models)
        deadline = self.clock() + timeout
        while True:
            self.last_poll = self.clock()
            remaining = deadline - self.clock()
            if remaining <= 0:
                return None
            try:
                job = self.jobs.get(timeout=min(remaining, 5.0))
            except queue.Empty:
                continue
            with self.lock:
                if job["id"] in self.pending:  # skip clips the local model already took
                    return job

    def complete(self, job_id: str, raw: dict) -> bool:
        if not isinstance(raw, dict) or not isinstance(raw.get("text"), str):
            raise ValueError("A transcript needs its text")
        with self.lock:
            slot = self.pending.get(job_id)
            if slot is None:
                return False
            slot[1] = raw
            slot[0].set()
            return True


class BrokerFirst:
    """Transcribe through the worker when one is present; otherwise, or when it is late, locally."""

    def __init__(self, name: str, local: Callable, broker: JobBroker, log: Callable[[str], None] = print):
        self.name, self.local, self.broker, self.log = name, local, broker, log
        self.worker_was_present = False

    def __call__(self, audio: Path, prompt: str | None = None, decoding: dict | None = None) -> dict:
        present = self.broker.present(self.name)
        if present != self.worker_was_present:
            self.log(f"GPU worker has {self.name}" if present else f"No GPU worker for {self.name}; transcribing locally")
            self.worker_was_present = present
        if present:
            raw = self.broker.submit(self.name, Path(audio).read_bytes(), prompt, decoding)
            if raw is not None:
                return {**raw, "backend": "remote"}
            self.log("GPU worker did not answer in time; transcribing this clip locally")
        raw = self.local(audio, prompt, decoding) if decoding else (self.local(audio, prompt) if prompt else self.local(audio))
        return {**raw, "backend": "local"}


def broker_first(recognizer: Recognizer, broker: JobBroker, **options) -> Recognizer:
    """The same recognizer (name, model, revision), transcribing through the worker first."""
    wrapped = BrokerFirst(recognizer.name, recognizer._transcribe, broker, **options)
    return Recognizer(recognizer.name, recognizer.model, recognizer.revision, wrapped, recognizer.label)


def _jsonable(decoding: dict | None) -> dict | None:
    if decoding is None:
        return None
    return {key: list(value) if isinstance(value, tuple) else value for key, value in decoding.items()}


def _decoding(value: dict | None) -> dict | None:
    """Temperatures travel as a JSON list; the recognizer expects the tuple the pipeline uses."""
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValueError("decoding must be an object")
    return {key: tuple(item) if key == "temperature" and isinstance(item, list) else item for key, item in value.items()}


def run_job(recognizers: dict[str, Callable], job: dict) -> dict:
    """Transcribe one job from the API with the named, loaded recognizer."""
    recognize = recognizers[job["model"]]
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "clip.wav"
        path.write_bytes(base64.b64decode(job["audio_b64"], validate=True))
        began = time.perf_counter()
        raw = recognize(path, job.get("prompt"), _decoding(job.get("decoding")))
    return {**raw, "remote_seconds": round(time.perf_counter() - began, 3)}


def work(api: str, token: str, recognizers: dict[str, Callable], opener: Callable = urlopen,
         log: Callable[[str], None] = print, stop: threading.Event | None = None) -> None:
    """Ask the API for clips until stopped; back off while it cannot be reached."""
    headers = {"Authorization": f"Bearer {token}", "User-Agent": "atccast-asr-worker"}
    models = ",".join(sorted(recognizers))
    delay = 0.0
    while not (stop and stop.is_set()):
        if delay:
            time.sleep(delay)
        try:
            with opener(Request(f"{api}/api/asr/next?models={models}", headers=headers), timeout=POLL_S + 15) as response:
                if response.status == 204:
                    delay = 0.0
                    continue
                job = json.load(response)
            try:
                raw = run_job(recognizers, job)
            except (KeyError, ValueError, OSError, RuntimeError) as error:
                log(f"Job failed: {type(error).__name__}")
                delay = 0.0
                continue
            body = json.dumps(raw, ensure_ascii=False).encode()
            request = Request(f"{api}/api/asr/result/{job['id']}", data=body, method="POST",
                              headers={**headers, "Content-Type": "application/json"})
            with opener(request, timeout=30):
                pass
            log(f"Transcribed a {job['model']} clip in {raw['remote_seconds']} s")
            delay = 0.0
        except HTTPError as error:
            log(f"API answered {error.code}; retrying")
            delay = min(60.0, max(5.0, delay * 2))
        except (URLError, OSError, ValueError) as error:
            log(f"API unreachable ({type(error).__name__}); retrying")
            delay = min(60.0, max(5.0, delay * 2))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--api", required=True, help="The hosted API, e.g. https://api.atccast.app")
    parser.add_argument("--data-root", type=Path, required=True, help="Folder holding 05_model_cache/")
    parser.add_argument("--model", action="append", required=True, choices=sorted(RECOGNIZERS),
                        help="Registered model to serve; repeat for more")
    parser.add_argument("--device", default="cuda")
    parser.add_argument("--device-index", type=int, default=0)
    parser.add_argument("--compute-type", default="float32", help="CTranslate2 compute type the GPU supports")
    parser.add_argument("--token-file", type=Path, required=True)
    args = parser.parse_args()
    token = args.token_file.read_text(encoding="utf-8").strip()
    if len(token) < 32:
        raise SystemExit("The token file must hold at least 32 characters")
    recognizers = {}
    for name in args.model:
        recognizers[name] = load_named_recognizer(args.data_root, name, device=args.device,
                                                  device_index=args.device_index, compute_type=args.compute_type)
        print(f"Model {name} loaded on {args.device}:{args.device_index} ({args.compute_type})", flush=True)
    work(args.api.rstrip("/"), token, recognizers, log=lambda line: print(line, flush=True))


if __name__ == "__main__":
    main()
