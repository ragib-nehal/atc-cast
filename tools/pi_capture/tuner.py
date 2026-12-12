#!/usr/bin/env python3
"""Play LiveATC towers in a headless browser on the team's server (the Pi) on demand and serve each one as a WAV stream to ATCCast.

The LAN relay (tools/pi_relay/atc_relay.py) records the one feed a person plays at the Pi's desktop.
On the hosted server nobody is at the keyboard, so this tuner opens a tower itself when ATCCast asks for it:

    GET /feed/<id>.wav?token=...  start (or join) that tower: a PulseAudio null sink feed_<id>,
                                  Chromium playing the tower's page into it, ffmpeg recording it
    GET /health?token=...         JSON: active feeds, listeners, recent level

Every listener of a tower shares one browser and one recording. A tower stops 60 s after its last
listener leaves. At most --max-active towers run at once; another request gets 503. Tower pages
come from a private JSON map, {"kjfk-twr": {"page": "https://www.liveatc.net/..."}}, so the server
plays only feeds the team listed. Reachable only inside the compose network, with a token.
Standard library only.
"""

import argparse
import hmac
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pi_relay"))
from atc_relay import Recorder, wav_header  # noqa: E402

IDLE_STOP_S = 60
FEED_ID = re.compile(r"[a-z0-9][a-z0-9_-]{1,40}")
PAGE = re.compile(r"https://www\.liveatc\.net/[A-Za-z0-9_./?=&%-]{1,200}")
CHROMIUM_FLAGS = ["--no-first-run", "--no-default-browser-check", "--autoplay-policy=no-user-gesture-required",
                  "--disable-features=Translate,MediaRouter", "--disable-background-media-suspend"]


def load_pages(path: Path) -> dict[str, str]:
    pages = json.loads(path.read_text(encoding="utf-8"))
    checked = {}
    for feed_id, entry in pages.items():
        page = entry.get("page", "") if isinstance(entry, dict) else ""
        if not FEED_ID.fullmatch(feed_id) or not PAGE.fullmatch(page):
            raise ValueError(f"Feed {feed_id!r}: needs a simple id and a LiveATC.net page")
        checked[feed_id] = page
    return checked


class Tower:
    """One tower: its sink module, its browser, and its recording."""

    def __init__(self, feed_id: str, module: str, browser: subprocess.Popen, recorder: Recorder):
        self.id, self.module, self.browser, self.recorder = feed_id, module, browser, recorder
        self.started = time.monotonic()


class Tuner:
    def __init__(self, pages: dict[str, str], max_active: int = 2, chromium: str = "chromium",
                 run=subprocess.run, popen=subprocess.Popen, recorder=Recorder, clock=time.monotonic,
                 profiles: Path = Path("/tmp/atc-tuner"), extra_flags: tuple[str, ...] = ()):
        self.pages, self.max_active, self.chromium = pages, max_active, chromium
        self.extra_flags = list(extra_flags)
        self.run, self.popen, self.make_recorder, self.clock = run, popen, recorder, clock
        self.profiles = profiles
        self.lock = threading.Lock()
        self.towers: dict[str, Tower] = {}

    def join(self, feed_id: str) -> tuple[Tower, queue.Queue]:
        """The tower's recording for one more listener. KeyError: unknown feed; OverflowError: at the cap."""
        if feed_id not in self.pages:
            raise KeyError(feed_id)
        with self.lock:
            tower = self.towers.get(feed_id)
            if tower and tower.browser.poll() is not None:  # The browser died: start over.
                self._stop(tower)
                tower = None
            if tower is None:
                if len(self.towers) >= self.max_active:
                    raise OverflowError(feed_id)
                tower = self._start(feed_id)
                self.towers[feed_id] = tower
            return tower, tower.recorder.join()

    def leave(self, tower: Tower, inbox: queue.Queue) -> None:
        tower.recorder.leave(inbox)

    def reap(self) -> list[str]:
        """Stop towers nobody has listened to for IDLE_STOP_S. Returns their ids."""
        stopped = []
        with self.lock:
            for tower in list(self.towers.values()):
                idle = tower.recorder.idle_since
                if not tower.recorder.listeners and idle is not None and self.clock() - idle > IDLE_STOP_S:
                    self._stop(tower)
                    stopped.append(tower.id)
        return stopped

    def _start(self, feed_id: str) -> Tower:
        sink = f"feed_{feed_id.replace('-', '_')}"
        loaded = self.run(["pactl", "load-module", "module-null-sink", f"sink_name={sink}",
                           f"sink_properties=device.description={sink}"],
                          capture_output=True, text=True, check=True)
        module = loaded.stdout.strip()
        profile = self.profiles / feed_id
        profile.mkdir(parents=True, exist_ok=True)
        try:
            browser = self.popen([self.chromium, f"--user-data-dir={profile}", *CHROMIUM_FLAGS, *self.extra_flags,
                                  "--new-window", self.pages[feed_id]],
                                 env={**os.environ, "PULSE_SINK": sink},
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            self.run(["pactl", "unload-module", module], capture_output=True, text=True)
            raise
        return Tower(feed_id, module, browser, self.make_recorder(f"{sink}.monitor"))

    def _stop(self, tower: Tower) -> None:
        if tower.recorder.process and tower.recorder.process.poll() is None:
            tower.recorder.process.terminate()
        if tower.browser.poll() is None:
            tower.browser.terminate()
            try:
                tower.browser.wait(timeout=10)
            except subprocess.TimeoutExpired:
                tower.browser.kill()
        self.run(["pactl", "unload-module", tower.module], capture_output=True, text=True)
        self.towers.pop(tower.id, None)

    def health(self) -> dict:
        with self.lock:
            return {"max_active": self.max_active, "towers": [
                {"id": t.id, "listeners": len(t.recorder.listeners), "level": round(t.recorder.level),
                 "browser": t.browser.poll() is None, "seconds": round(self.clock() - t.started)}
                for t in self.towers.values()]}


class Handler(BaseHTTPRequestHandler):
    server_version = "atc-tuner/1"

    def log_message(self, fmt, *args):
        pass

    def _reply(self, status: int, body: dict) -> None:
        payload = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self) -> None:
        parts = urlsplit(self.path)
        given = parse_qs(parts.query).get("token", [""])[0]
        if not (given and hmac.compare_digest(given, self.server.token)):
            self._reply(403, {"error": "forbidden"})
            return
        tuner: Tuner = self.server.tuner
        if parts.path == "/health":
            self._reply(200, tuner.health())
            return
        match = re.fullmatch(r"/feed/([a-z0-9_-]+)\.wav", parts.path)
        if not match:
            self._reply(404, {"error": "not found"})
            return
        try:
            tower, inbox = tuner.join(match[1])
        except KeyError:
            self._reply(404, {"error": "unknown feed"})
            return
        except OverflowError:
            self._reply(503, {"error": "the most towers are already playing"})
            return
        except (OSError, subprocess.CalledProcessError):
            self._reply(502, {"error": "the tower could not be started"})
            return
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
            tuner.leave(tower, inbox)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8790)
    parser.add_argument("--pages", type=Path, required=True, help="Private JSON map of feed id to LiveATC page")
    parser.add_argument("--token-file", type=Path, required=True)
    parser.add_argument("--max-active", type=int, default=2)
    parser.add_argument("--chromium", default="chromium")
    parser.add_argument("--chromium-flag", action="append", default=[],
                        help="Extra Chromium flag, e.g. --no-sandbox inside a container; repeat for more")
    args = parser.parse_args()
    tuner = Tuner(load_pages(args.pages), args.max_active, args.chromium, extra_flags=tuple(args.chromium_flag))
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    server.daemon_threads = True
    server.token, server.tuner = args.token_file.read_text().strip(), tuner

    def reap_forever() -> None:
        while True:
            time.sleep(5)
            for feed_id in tuner.reap():
                print(f"Stopped {feed_id} (idle)", flush=True)

    threading.Thread(target=reap_forever, daemon=True).start()
    print(f"atc-tuner on {args.host}:{args.port}: {len(tuner.pages)} feeds, at most {args.max_active} at once",
          flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
