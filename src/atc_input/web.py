"""Serve a RecordingDemo over HTTP on the loopback interface."""

import html
import json
import queue
import re
import threading
from collections.abc import Callable
from pathlib import Path
from urllib.error import HTTPError, URLError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from urllib.parse import parse_qs, urlsplit

from .app import RecordingDemo
from .chatgpt import ChatGPTPlan
from .flight import StandingData
from .live import REGION_BOXES, LiveChannel, OpenSkyFeed, event_bytes, tower_box
from .live_stream import LiveFeed

ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/map.js": ("map.js", "text/javascript; charset=utf-8"),
    "/result.js": ("result.js", "text/javascript; charset=utf-8"),
    "/live.js": ("live.js", "text/javascript; charset=utf-8"),
    "/icon.svg": ("icon.svg", "image/svg+xml"),
    "/world.json": ("world.json", "application/json"),
    "/fonts/AHNext.woff2": ("fonts/AHNext.woff2", "font/woff2"),
    "/fonts/AHMono.woff2": ("fonts/AHMono.woff2", "font/woff2"),
}


# The U.S. towers the Live page offers, shared with ATCCast so both list the same towers.
TOWERS_PATH = Path(__file__).resolve().parents[1] / "frontend" / "flightradar_test" / "src" / "data" / "towers.json"
# Areas made for tuned towers, besides the ones the demo started with. Each is polled only while a page asks.
MAX_TUNED_AREAS = 4


def load_towers(path: Path = TOWERS_PATH) -> dict[str, dict]:
    """U.S. towers by ICAO code (or FAA id when a tower has no ICAO code)."""
    if not path.is_file():
        return {}
    towers = json.loads(path.read_text(encoding="utf-8")).get("towers", [])
    return {(tower.get("icao") or tower["id"]).upper(): tower for tower in towers}


class DemoServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, demo: RecordingDemo, aircraft: dict[str, OpenSkyFeed] | OpenSkyFeed | None = None,
                 standing: StandingData | None = None, feeds: list[LiveFeed] = (), plan: ChatGPTPlan | None = None,
                 positions_factory: Callable[[str, tuple], OpenSkyFeed] | None = None,
                 towers: dict[str, dict] | None = None):
        self.demo = demo
        self.plan = plan or ChatGPTPlan()
        self.live = LiveChannel(demo)
        if isinstance(aircraft, OpenSkyFeed):
            aircraft = {aircraft.region: aircraft}
        self.aircraft = aircraft or {}
        self.started_regions = set(self.aircraft)
        self.boxes = dict(REGION_BOXES)
        self.positions_factory = positions_factory
        self.towers = load_towers() if towers is None else towers
        self.tune_lock = threading.Lock()
        self.standing = standing
        self.feeds = {feed.id: feed for feed in feeds}
        for feed in feeds:
            # Match heard callsigns against the aircraft of the feed's area as it is now, even after tuning.
            feed.context = lambda feed=feed: self.callsigns(feed.config["region"])
        super().__init__(address, DemoHandler)

    def callsigns(self, region: str) -> list[str]:
        """Callsigns OpenSky last reported in this area."""
        positions = self.aircraft.get(region)
        return [a["callsign"] for a in (positions.last.get("aircraft", []) if positions else []) if a.get("callsign")]

    def tune(self, feed_id: str, code: str) -> dict:
        """Point a device feed at the U.S. tower the operator is playing; its area, aircraft and matching follow.

        Raises KeyError for an unknown feed, LookupError for an unknown tower, PermissionError for a stream feed.
        """
        feed = self.feeds.get(feed_id)
        if feed is None:
            raise KeyError(feed_id)
        if not feed.config["source"].startswith("device:"):
            raise PermissionError("Only a feed captured from your device's audio follows the tower you choose.")
        tower = self.towers.get(code.strip().upper())
        if tower is None:
            raise LookupError("Choose a U.S. tower from the list.")
        code = (tower.get("icao") or tower["id"]).upper()
        latitude, longitude = tower["position"]
        with self.tune_lock:
            # A tower inside an area the demo already covers keeps that area (JFK, LGA, EWR: New York area).
            region = next((name for name, (south, west, north, east) in self.boxes.items()
                           if not name.startswith("Around ") and south <= latitude <= north and west <= longitude <= east),
                          None)
            if region is None:
                region = f"Around {code}"
                self.boxes[region] = tower_box(latitude, longitude)
            if region not in self.aircraft and self.positions_factory:
                self.aircraft[region] = self.positions_factory(region, self.boxes[region])
                tuned = [name for name in self.aircraft if name not in self.started_regions]
                for stale in tuned[:-MAX_TUNED_AREAS]:
                    del self.aircraft[stale]
            if region != feed.config.get("region") or [code] != feed.config.get("airports"):
                feed.config.pop("prompt", None)  # Station names for one tower would mislead another.
                feed.recent_callsigns = {}
            city = tower.get("city", "").title() or code
            feed.config.update({"region": region, "airport": code, "airports": [code],
                                "name": f"{city} {code} (LiveATC)"})
        return {**feed.describe(), "box": self.boxes.get(region)}

    def channel(self, feed_id: str):
        return self.live if feed_id == "simulated" else self.feeds.get(feed_id)

    def positions(self, region: str | None) -> OpenSkyFeed | None:
        if region is None:
            return next(iter(self.aircraft.values()), None)
        return self.aircraft.get(region)



class DemoHandler(BaseHTTPRequestHandler):
    def log_request(self, code="-", size="-") -> None:
        # Query strings can carry the sign-in code and state; log the path only.
        method, _, rest = self.requestline.partition(" ")
        target, _, version = rest.partition(" ")
        line = " ".join(part for part in (method, target.split("?", 1)[0], version) if part)
        self.log_message('"%s" %s %s', line, str(getattr(code, "value", code)), str(size))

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

    def _events(self, channel) -> None:
        """Stream one channel's events as server-sent events until the browser leaves."""
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        inbox = channel.subscribe()
        try:
            while True:
                try:
                    payload = event_bytes(inbox.get(timeout=15))
                except queue.Empty:
                    payload = b": keep-alive\n\n"
                self.wfile.write(payload)
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            channel.unsubscribe(inbox)

    def _relay(self, feed: LiveFeed, pcm: bool = False) -> None:
        """The feed's audio for the operator's own browser. Loopback only; never public.

        MP3 for a plain <audio> element, or raw 16 kHz mono 16-bit PCM for low-latency Web Audio playback.
        """
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream" if pcm else "audio/mpeg")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        inbox = feed.listen_pcm() if pcm else feed.listen()
        try:
            while True:
                try:
                    self.wfile.write(inbox.get(timeout=30))
                except queue.Empty:
                    return
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            feed.unsubscribe(inbox)

    def _flight(self, icao24: str, region: str | None) -> None:
        """Track and reference data for one aircraft currently in the position feed."""
        feed, standing = self.server.positions(region), self.server.standing
        current = feed.find(icao24) if feed else None
        if not current:
            self._json(404, {"error": "This aircraft is not in the current position feed."})
            return
        callsign = current["callsign"]
        self._json(200, {
            "icao24": icao24, "callsign": callsign,
            "track": feed.track(icao24),
            "reference": standing.lookup(icao24, callsign) if standing else {"status": "missing"},
        })

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length > 4096:
            raise ValueError("Request too large")
        return json.loads(self.rfile.read(length) or b"{}") if length else {}

    def _chatgpt_post(self, parts) -> None:
        plan, demo = self.server.plan, self.server.demo
        if parts.path == "/api/chatgpt/signout":
            plan.sign_out()
            self._json(200, plan.status())
            return
        if parts.path == "/api/chatgpt/model":
            slug = str(self._body().get("model", ""))
            if not re.fullmatch(r"[A-Za-z0-9._:-]{1,80}", slug):
                self._json(400, {"error": "Choose a model from the list."})
                return
            plan.choose_model(slug)
            self._json(200, plan.status())
            return
        live = re.fullmatch(r"/api/live/feeds/([a-z0-9_-]+)/interpret", parts.path)
        if live:
            self._interpret_live(plan, live[1], parse_qs(parts.query))
            return
        match = re.fullmatch(r"/api/clips/([A-Za-z0-9_-]+)/interpret", parts.path)
        run = parse_qs(parts.query).get("run", [""])[0]
        if not match or match[1] not in demo.clips or not re.fullmatch(r"[0-9a-f]{32}", run):
            self._json(404, {"error": "Transcribe the recording first."})
            return
        if not demo.external_processing_approved(match[1]):
            # Fail closed: the source's review must approve sending its content to an outside service.
            self._json(403, {"error": "This recording's source is not approved for processing outside this computer. "
                                      "Record the approval in its source review first."})
            return
        record_path = demo.run_dir / f"{run}.json"
        try:
            record = json.loads(record_path.read_text())
        except (OSError, ValueError):
            self._json(404, {"error": "Transcribe the recording first."})
            return
        if record.get("clip", {}).get("clip_id") != match[1]:
            self._json(404, {"error": "Transcribe the recording first."})
            return
        try:
            reading = plan.interpret(record["transcript_raw"], record.get("understanding") or {},
                                     record["clip"]["speaker_role"])
        except PermissionError as error:
            self._json(401, {"error": str(error)})
            return
        except (RuntimeError, ValueError) as error:
            self._json(502, {"error": str(error)})
            return
        except (HTTPError, URLError, OSError):
            self._json(502, {"error": "ChatGPT could not be reached. Check the connection and try again."})
            return
        saved = demo.run_dir / f"{run}.chatgpt.json"  # Raw model output, kept apart from the run record.
        saved.write_text(json.dumps({"run_id": run, **reading}, ensure_ascii=False, indent=2) + "\n")
        saved.chmod(0o600)
        self._json(200, {key: reading[key] for key in ("model", "seconds", "parts", "mishearings", "dropped")})

    def _interpret_live(self, plan, feed_id: str, query: dict) -> None:
        """Send one live transcript's text (never audio) to the listener's ChatGPT plan, if the feed opts in."""
        feed = self.server.feeds.get(feed_id)
        if not feed or not feed.chatgpt_allowed():
            self._json(403, {"error": "This feed is not approved for reading with ChatGPT."})
            return
        day, run = query.get("day", [""])[0], query.get("run", [""])[0]
        record = feed.record(day, run)
        if not record:
            self._json(404, {"error": "That transmission is no longer available."})
            return
        role = (record.get("direction") or {}).get("speaker", "unknown")
        nearby = feed.context() if feed.context else []
        try:
            reading = plan.interpret(record["transcript_raw"], record.get("understanding") or {}, role, nearby[:40])
        except PermissionError as error:
            self._json(401, {"error": str(error)})
            return
        except (RuntimeError, ValueError) as error:
            self._json(502, {"error": str(error)})
            return
        except (HTTPError, URLError, OSError):
            self._json(502, {"error": "ChatGPT could not be reached. Check the connection and try again."})
            return
        saved = feed.run_root / day / f"{run}.chatgpt.json"
        saved.write_text(json.dumps({"run_id": run, **reading}, ensure_ascii=False, indent=2) + "\n")
        saved.chmod(0o600)
        self._json(200, {key: reading[key] for key in ("model", "seconds", "parts", "mishearings", "dropped")})

    def do_GET(self) -> None:
        if not self._trusted_host():
            self._json(403, {"error": "Open the demo from its loopback address."})
            return
        parts = urlsplit(self.path)
        path, query = parts.path, parse_qs(parts.query)
        if path in ASSETS:
            filename, content_type = ASSETS[path]
            asset = files("atc_input").joinpath("demo_assets", *filename.split("/"))
            self._send(200, asset.read_bytes(), content_type)
        elif path == "/auth/chatgpt/start":
            # OpenAI requires the exact loopback address; never substitute localhost.
            url = self.server.plan.start(f"http://127.0.0.1:{self.server.server_port}/auth/callback")
            self._send(302, b"", "text/plain; charset=utf-8", [("Location", url)])
        elif path == "/auth/callback":
            try:
                self.server.plan.finish({key: values[0] for key, values in query.items()})
                message = "Signed in with ChatGPT. You can close this tab and return to ATCCast."
            except (ValueError, HTTPError, URLError, OSError, KeyError) as error:
                message = str(error) if isinstance(error, ValueError) else "Sign-in failed. Close this tab and try again."
            page = f"<!doctype html><meta charset=utf-8><title>ATC Cast</title><p>{html.escape(message)}</p>"
            self._send(200, page.encode(), "text/html; charset=utf-8")
        elif path == "/api/chatgpt/status":
            self._json(200, self.server.plan.status())
        elif path == "/api/chatgpt/models":
            try:
                self._json(200, self.server.plan.models())
            except PermissionError as error:
                self._json(401, {"error": str(error)})
            except (HTTPError, URLError, OSError, ValueError):
                self._json(502, {"error": "ChatGPT models could not be listed."})
        elif path == "/api/model":
            self._json(200, self.server.demo.model_info())
        elif path == "/api/clips":
            self._json(200, self.server.demo.list_clips())
        elif path == "/api/live/feeds":
            regions = {row["context"].split(";")[0].strip() for row in self.server.demo.clips.values()}
            simulated = {"id": "simulated", "kind": "simulated", "name": "Simulated: approved recordings",
                         "airport": None, "airports": [], "region": regions.pop() if len(regions) == 1 else None,
                         "phraseology": "icao", "credit": "UWB-ATCC", "state": "ready"}
            listing = []
            for feed in [simulated, *(feed.describe() for feed in self.server.feeds.values())]:
                standing = self.server.standing
                airports = [standing.airport(code) for code in feed.get("airports") or []] if standing else []
                listing.append({**feed, "airports": [a for a in airports if a],
                                "box": self.server.boxes.get(feed["region"])})
            self._json(200, listing)
        elif path == "/api/live/events":
            channel = self.server.channel(query.get("feed", ["simulated"])[0])
            if channel is None:
                self._json(404, {"error": "Feed unavailable."})
            else:
                self._events(channel)
        elif match := re.fullmatch(r"/api/live/feeds/([a-z0-9_-]+)/(audio|pcm)", path):
            feed = self.server.feeds.get(match[1])
            if feed is None:
                self._json(404, {"error": "Feed unavailable."})
            else:
                self._relay(feed, pcm=match[2] == "pcm")
        elif match := re.fullmatch(r"/api/live/clips/([a-z0-9_-]+)/(\d{4}-\d{2}-\d{2})/([0-9a-f]{32})\.wav", path):
            feed = self.server.feeds.get(match[1])
            clip = feed.clip(match[2], match[3]) if feed else None
            if clip is None:
                self._json(404, {"error": "Clip unavailable."})
            else:
                self._send(200, clip.read_bytes(), "audio/wav")
        elif path == "/api/aircraft":
            feed = self.server.positions(query.get("region", [None])[0])
            self._json(200, feed.snapshot() if feed else {"status": "disabled", "aircraft": []})
        elif match := re.fullmatch(r"/api/flight/([0-9a-f]{6})", path):
            self._flight(match[1], query.get("region", [None])[0])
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
        parts = urlsplit(self.path)
        tower = re.fullmatch(r"/api/live/feeds/([a-z0-9_-]+)/tower", parts.path)
        if tower:
            try:
                code = str(self._body().get("icao", ""))
                self._json(200, self.server.tune(tower[1], code))
            except KeyError:
                self._json(404, {"error": "Feed unavailable."})
            except PermissionError as error:
                self._json(409, {"error": str(error)})
            except (LookupError, ValueError) as error:
                self._json(400, {"error": str(error) or "Choose a U.S. tower from the list."})
            return
        if parts.path.startswith("/api/chatgpt/") or parts.path.endswith("/interpret"):
            self._chatgpt_post(parts)
            return
        match = re.fullmatch(r"/api/clips/([A-Za-z0-9_-]+)/process", parts.path)
        model = parse_qs(parts.query).get("model", [None])[0]
        if not match or match[1] not in self.server.demo.clips:
            self._json(404, {"error": "Clip unavailable."})
            return
        try:
            result = self.server.demo.process(match[1], model)
        except KeyError:
            self._json(404, {"error": "That model is not loaded in this demo."})
            return
        except (OSError, RuntimeError, ValueError):
            self._json(500, {"error": "Could not process this recording. Check the model and audio files, then retry."})
        else:
            self._json(200, result)
