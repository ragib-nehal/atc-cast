"""Serve a RecordingDemo over HTTP on the loopback interface, or live feeds in public mode.

Loopback mode (the default) is the local demo: every route, loopback Host only.
Public mode (`PublicPolicy`, used by `atc_input.public`) serves a subset for the hosted site:
live feeds and, when the server has them, the approved recordings. Its only POST processes one
recording, from the site's own origin, one job at a time. No ChatGPT, interpretation, uploads or
tuning; no live audio unless a feed's permission record approves audio delivery; CORS for the
site's own origin; limits on live connections.
"""

import html
import hmac
import json
import queue
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, time as clock_time, timezone, tzinfo
from pathlib import Path
from urllib.error import HTTPError, URLError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from .app import RecordingDemo
from .chatgpt import ChatGPTPlan
from .flight import StandingData
from .live import REGION_BOXES, LiveChannel, OpenSkyFeed, event_bytes, tower_box
from .live_stream import LiveFeed

# This service has no UI of its own; ATCCast (web/) is the app.
ROOT_PAGE = ("<!doctype html><meta charset=utf-8><title>ATCCast service</title>"
             "<p>This is ATCCast's local service. Open the app at "
             "<a href=\"http://127.0.0.1:5173/\">http://127.0.0.1:5173/</a>.</p>").encode()


# The U.S. towers the Live page offers, shared with ATCCast so both list the same towers.
TOWERS_PATH = Path(__file__).resolve().parents[2] / "web" / "src" / "data" / "towers.json"
# Areas made for tuned towers, besides the ones the demo started with. Each is polled only while a page asks.
MAX_TUNED_AREAS = 4
# Feed states that hold an upstream connection (and transcription work).
ACTIVE_STATES = {"starting", "on", "reconnecting"}
# The GET routes the public server answers. Everything else is 404 there.
PUBLIC_PATHS = re.compile(r"/api/(?:health|model|clips|live/feeds|live/events|aircraft|flight/[0-9a-f]{6}"
                          r"|live/feeds/[a-z0-9_-]+/pcm|live/clips/[a-z0-9_-]+/\d{4}-\d{2}-\d{2}/[0-9a-f]{32}\.wav)"
                          r"|/audio/[A-Za-z0-9_-]+")
# The public server's only POST: process one approved recording.
PROCESS_PATH = re.compile(r"/api/clips/([A-Za-z0-9_-]+)/process")
# Recording runs one visitor may start per minute on the public server.
PROCESS_PER_MINUTE = 6


@dataclass
class PublicPolicy:
    """Limits for the hosted server. Times are wall-clock in `tz`; `hours` None means always on air."""

    hosts: frozenset[str]
    origins: frozenset[str] = frozenset()
    max_active: int = 2
    sse_total: int = 200
    sse_per_ip: int = 4
    audio_total: int = 20  # listeners of rebroadcast audio, about 256 kbit/s each from the server
    hours: tuple[clock_time, clock_time] | None = None
    tz: tzinfo = timezone.utc
    now: Callable[[], datetime] = field(default=lambda: datetime.now(timezone.utc))

    def on_air(self) -> bool:
        if self.hours is None:
            return True
        start, end = self.hours
        local = self.now().astimezone(self.tz).time()
        return start <= local < end if start < end else (local >= start or local < end)

    def hours_text(self) -> str:
        start, end = self.hours
        return f"Live runs {start:%H:%M} to {end:%H:%M} {getattr(self.tz, 'key', self.tz)}."


def load_towers(path: Path = TOWERS_PATH) -> dict[str, dict]:
    """U.S. towers by ICAO code (or FAA id when a tower has no ICAO code)."""
    if not path.is_file():
        return {}
    towers = json.loads(path.read_text(encoding="utf-8")).get("towers", [])
    return {(tower.get("icao") or tower["id"]).upper(): tower for tower in towers}


class DemoServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, demo: RecordingDemo | None, aircraft: dict[str, OpenSkyFeed] | OpenSkyFeed | None = None,
                 standing: StandingData | None = None, feeds: list[LiveFeed] = (), plan: ChatGPTPlan | None = None,
                 positions_factory: Callable[[str, tuple], OpenSkyFeed] | None = None,
                 towers: dict[str, dict] | None = None, public: PublicPolicy | None = None,
                 asr_broker=None):
        if demo is None and public is None:
            raise ValueError("The loopback demo needs its recordings")
        self.demo = demo
        self.public = public
        self.asr_broker = asr_broker  # remote_asr.JobBroker when a GPU worker may transcribe
        self.plan = plan or ChatGPTPlan()
        # The simulated channel replays recordings, which the public server never serves.
        self.live = LiveChannel(demo) if demo is not None and public is None else None
        self.admit_lock = threading.Lock()
        self.streams: dict[str, int] = {}  # open event and audio streams by client address
        self.audio_streams = 0
        self.job_lock = threading.Lock()  # one recording job at a time on the public server
        self.process_times: dict[str, list[float]] = {}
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
        # Each feed's own towers and station-name prompt, so tuning back to one of them restores the prompt.
        self.home = {}
        for feed in feeds:
            # Match heard callsigns against the aircraft of the feed's area as it is now, even after tuning.
            feed.context = lambda feed=feed: self.callsigns(feed.config["region"])
            airports = {str(a.get("code") if isinstance(a, dict) else a).upper() for a in feed.config.get("airports") or []}
            self.home[feed.id] = (airports, feed.config.get("prompt"))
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
                feed.recent_callsigns = {}
            # Station names for one tower would mislead another, but they fit every tower they were written for.
            home_airports, home_prompt = self.home.get(feed.id, (set(), None))
            if home_prompt and code in home_airports:
                feed.config["prompt"] = home_prompt
            else:
                feed.config.pop("prompt", None)
            city = tower.get("city", "").title() or code
            feed.config.update({"region": region, "airport": code, "airports": [code],
                                "name": f"{city} {code} (LiveATC)"})
        return {**feed.describe(), "box": self.boxes.get(region)}

    def channel(self, feed_id: str):
        return self.live if feed_id == "simulated" else self.feeds.get(feed_id)

    def live_now(self) -> list[str]:
        return [feed.id for feed in self.feeds.values() if feed.state in ACTIVE_STATES]

    def open_stream(self, client: str) -> bool:
        """Count one event stream for this client, or refuse it over the public limits."""
        with self.admit_lock:
            if sum(self.streams.values()) >= self.public.sse_total or self.streams.get(client, 0) >= self.public.sse_per_ip:
                return False
            self.streams[client] = self.streams.get(client, 0) + 1
            return True

    def open_audio(self) -> bool:
        with self.admit_lock:
            if self.audio_streams >= self.public.audio_total:
                return False
            self.audio_streams += 1
            return True

    def allow_process(self, client: str, now: float) -> bool:
        """Count one recording run for this client, or refuse it over the per-minute limit."""
        with self.admit_lock:
            recent = [at for at in self.process_times.get(client, []) if now - at < 60]
            if len(recent) >= PROCESS_PER_MINUTE:
                self.process_times[client] = recent
                return False
            self.process_times[client] = [*recent, now]
            if len(self.process_times) > 1000:  # forget idle visitors
                self.process_times = {key: value for key, value in self.process_times.items()
                                      if value and now - value[-1] < 60}
            return True

    def close_audio(self) -> None:
        with self.admit_lock:
            self.audio_streams = max(0, self.audio_streams - 1)

    def close_stream(self, client: str) -> None:
        with self.admit_lock:
            left = self.streams.get(client, 0) - 1
            if left > 0:
                self.streams[client] = left
            else:
                self.streams.pop(client, None)

    def model_info(self) -> dict:
        if self.demo is not None:
            return self.demo.model_info()
        models = {}
        for feed in self.feeds.values():
            recognize = feed.recognize
            models.setdefault(getattr(recognize, "name", None), {
                "name": getattr(recognize, "name", None), "model": getattr(recognize, "model", None),
                "revision": getattr(recognize, "revision", None), "label": getattr(recognize, "label", None)})
        first, *rest = list(models.values()) or [{"name": None, "model": None, "revision": None, "label": None}]
        return {**first, "alternates": rest}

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
        if self.server.public:
            return self.headers.get("Host") in self.server.public.hosts
        port = self.server.server_port
        return self.headers.get("Host") in {f"localhost:{port}", f"127.0.0.1:{port}"}

    def _cors(self) -> list[tuple[str, str]]:
        """CORS for the hosted site's own origin only; the loopback demo never sends it."""
        public, origin = self.server.public, self.headers.get("Origin")
        if public and origin and origin in public.origins:
            return [("Access-Control-Allow-Origin", origin), ("Vary", "Origin")]
        return [("Vary", "Origin")] if public else []

    def _client(self) -> str:
        # The public server's only ingress is the Cloudflare tunnel, which sets the visitor's address.
        return self.headers.get("CF-Connecting-IP") or self.client_address[0]

    def _send(self, status: int, payload: bytes, content_type: str, headers=()) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; base-uri 'none'; frame-ancestors 'none'")
        if self.server.public:
            self.send_header("X-Robots-Tag", "noindex, nofollow")
        for name, value in (*self._cors(), *headers):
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

    def _start_events(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if self.server.public:
            self.send_header("X-Robots-Tag", "noindex, nofollow")
        for name, value in self._cors():
            self.send_header(name, value)
        self.end_headers()

    def _events(self, channel) -> None:
        """Stream one channel's events as server-sent events until the browser leaves."""
        public = self.server.public
        if public is None:
            self._start_events()
            self._stream(channel, channel.subscribe())
            return
        client = self._client()
        if not self.server.open_stream(client):
            self._json(429, {"error": "Too many live connections right now. Try again in a minute."})
            return
        try:
            self._public_events(channel, public)
        finally:
            self.server.close_stream(client)

    def _public_events(self, channel, public: PublicPolicy) -> None:
        """Off air or over the feed cap, say so in one event and close; otherwise stream."""
        self._start_events()
        if not public.on_air():
            self._final_event({"type": "status", "feed": channel.id, "state": "off_air", "detail": public.hours_text()})
            return
        with self.server.admit_lock:
            running = self.server.live_now()
            if channel.state not in ACTIVE_STATES and len(running) >= public.max_active:
                inbox = None
            else:
                inbox = channel.subscribe()  # Starts the feed under the lock, so the cap holds.
        if inbox is None:
            self._final_event({"type": "status", "feed": channel.id, "state": "busy", "live_now": running,
                               "detail": "The most towers we run at once are live now."})
            return
        self._stream(channel, inbox, public.on_air)

    def _final_event(self, event: dict) -> None:
        try:
            self.wfile.write(event_bytes(event))
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass

    def _stream(self, channel, inbox, on_air: Callable[[], bool] | None = None) -> None:
        try:
            while True:
                try:
                    payload = event_bytes(inbox.get(timeout=15))
                except queue.Empty:
                    payload = b": keep-alive\n\n"
                if on_air and not on_air():
                    # Hours are over: close, and the feed stops after its idle minute.
                    payload = event_bytes({"type": "status", "feed": channel.id, "state": "off_air",
                                           "detail": self.server.public.hours_text()})
                    self.wfile.write(payload)
                    self.wfile.flush()
                    return
                self.wfile.write(payload)
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            channel.unsubscribe(inbox)

    def _relay(self, feed: LiveFeed) -> None:
        """The feed's audio for the operator's own browser, as raw 16 kHz mono 16-bit PCM for Web Audio.

        Public only for a feed approved for rebroadcast, and only while the feed is already running
        for someone watching it, so audio never starts a feed past the cap.
        """
        public = self.server.public
        client = self._client()
        if public:
            if feed.state not in ACTIVE_STATES or not public.on_air():
                self._json(409, {"error": "Start the feed's live transcript first."})
                return
            if not self.server.open_audio():
                self._json(429, {"error": "Too many people are listening right now. The transcript keeps working."})
                return
            if not self.server.open_stream(client):
                self.server.close_audio()
                self._json(429, {"error": "Too many live connections right now. Try again in a minute."})
                return
        try:
            self._send_pcm(feed)
        finally:
            if public:
                self.server.close_stream(client)
                self.server.close_audio()

    def _send_pcm(self, feed: LiveFeed) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for name, value in self._cors():
            self.send_header(name, value)
        self.end_headers()
        inbox = feed.listen_pcm()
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

    def _worker(self) -> bool:
        """A request from the team's GPU worker: the hosted API with a worker token, sent with that token."""
        broker = self.server.asr_broker
        if broker is None or not self._trusted_host():
            return False
        return hmac.compare_digest(self.headers.get("Authorization", "").encode(), f"Bearer {broker.token}".encode())

    def _worker_route(self, method: str, path: str) -> bool:
        """Serve /api/asr/next (GET) and /api/asr/result/<id> (POST). False when the path is not one of them."""
        result = re.fullmatch(r"/api/asr/result/([0-9a-f]{32})", path)
        if not (path == "/api/asr/next" and method == "GET") and not (result and method == "POST"):
            return False
        if not self._worker():
            self._json(404, {"error": "Not found."})
            return True
        broker = self.server.asr_broker
        if result is None:
            names = parse_qs(urlsplit(self.path).query).get("models", [""])[0]
            job = broker.next(models=frozenset(filter(None, names.split(","))))
            if job is None:
                self._send(204, b"", "application/json")
            else:
                self._json(200, job)
            return True
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 < length <= 1 << 20:
                raise ValueError("bad length")
            accepted = broker.complete(result[1], json.loads(self.rfile.read(length)))
        except (ValueError, TypeError):
            self._json(400, {"error": "Send the transcript as JSON."})
            return True
        self._json(200 if accepted else 410, {"accepted": accepted})
        return True

    def do_GET(self) -> None:
        if not self._trusted_host():
            self._json(403, {"error": "Open the demo from its loopback address."})
            return
        parts = urlsplit(self.path)
        path, query = parts.path, parse_qs(parts.query)
        public = self.server.public
        if self._worker_route("GET", path):
            return
        if public and not PUBLIC_PATHS.fullmatch(path):
            self._json(404, {"error": "Not found."})
            return
        if path == "/api/health":
            self._json(200, {"app": "atccast", "public": bool(public), "feeds": len(self.server.feeds),
                             "live_now": self.server.live_now(), "on_air": public.on_air() if public else True,
                             "recordings": len(self.server.demo.clips) if self.server.demo else 0})
        elif path == "/":
            self._send(200, ROOT_PAGE, "text/html; charset=utf-8")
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
            self._json(200, self.server.model_info())
        elif path == "/api/clips":
            if self.server.demo is None:
                self._json(404, {"error": "This service has no recordings."})
            else:
                self._json(200, self.server.demo.list_clips())
        elif path == "/api/live/feeds":
            channels = []
            if self.server.live is not None:
                regions = {row["context"].split(";")[0].strip() for row in self.server.demo.clips.values()}
                channels.append({"id": "simulated", "kind": "simulated", "name": "Simulated: approved recordings",
                                 "airport": None, "airports": [], "region": regions.pop() if len(regions) == 1 else None,
                                 "phraseology": "icao", "credit": "UWB-ATCC", "state": "ready"})
            listing = []
            for feed in [*channels, *(feed.describe() for feed in self.server.feeds.values())]:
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
        elif match := re.fullmatch(r"/api/live/feeds/([a-z0-9_-]+)/pcm", path):
            feed = self.server.feeds.get(match[1])
            # Public audio only for a feed whose permission record approves rebroadcast (load_feeds checked it).
            if feed is None or (public and not feed.config.get("rebroadcast")):
                self._json(404, {"error": "Feed unavailable."})
            else:
                self._relay(feed)
        elif match := re.fullmatch(r"/api/live/clips/([a-z0-9_-]+)/(\d{4}-\d{2}-\d{2})/([0-9a-f]{32})\.wav", path):
            feed = self.server.feeds.get(match[1])
            # Public replay only for a feed whose permission record approves audio delivery.
            if feed is not None and public and not feed.config.get("rebroadcast"):
                feed = None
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
            if self.server.demo is None:
                self._json(404, {"error": "Clip unavailable."})
                return
            try:
                self._audio(match[1])
            except KeyError:
                self._json(404, {"error": "Clip unavailable."})
            except (OSError, ValueError):
                self._json(409, {"error": "The recording no longer matches its manifest."})
        else:
            self._json(404, {"error": "Not found."})

    def do_OPTIONS(self) -> None:
        """CORS preflight, for the public server's one POST from the hosted site."""
        public, origin = self.server.public, self.headers.get("Origin")
        path = urlsplit(self.path).path
        if not public or not self._trusted_host() or origin not in public.origins:
            self._send(403, b"", "text/plain; charset=utf-8")
            return
        methods = "POST" if PROCESS_PATH.fullmatch(path) else "GET"
        self._send(204, b"", "text/plain; charset=utf-8", [
            ("Access-Control-Allow-Methods", methods), ("Access-Control-Allow-Headers", "Content-Type"),
            ("Access-Control-Max-Age", "600")])

    def _public_process(self) -> None:
        """Process one recording for the hosted site: allowed origin, loaded models, one job at a time."""
        parts = urlsplit(self.path)
        match = PROCESS_PATH.fullmatch(parts.path)
        if not match or self.server.demo is None:
            self._send(405, json.dumps({"error": "This service is read-only."}).encode(), "application/json",
                       [("Allow", "GET")])
            return
        if not self._trusted_host() or self.headers.get("Origin") not in self.server.public.origins:
            self._json(403, {"error": "Use ATCCast from its own site."})
            return
        demo = self.server.demo
        model = parse_qs(parts.query).get("model", [None])[0]
        if match[1] not in demo.clips:
            self._json(404, {"error": "Clip unavailable."})
            return
        try:
            demo.recognizer(model)
        except KeyError:
            self._json(404, {"error": "That model is not loaded on this server."})
            return
        if not self.server.allow_process(self._client(), time.monotonic()):
            self._json(429, {"error": "That's a lot of recordings in a minute. Try again shortly."})
            return
        remembered = demo.remembered_result(match[1], model)
        if not remembered and not self.server.job_lock.acquire(blocking=False):
            self._json(429, {"error": "Busy transcribing another recording, try again in a moment."})
            return
        try:
            result = demo.process(match[1], model)
        except (OSError, RuntimeError, ValueError):
            self._json(500, {"error": "Could not process this recording right now."})
        else:
            self._json(200, result)
        finally:
            if not remembered:
                self.server.job_lock.release()

    def do_POST(self) -> None:
        if self._worker_route("POST", urlsplit(self.path).path):
            return
        if self.server.public:
            self._public_process()
            return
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
