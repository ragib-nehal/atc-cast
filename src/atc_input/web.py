"""Serve a RecordingDemo over HTTP on the loopback interface."""

import json
import queue
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from urllib.parse import parse_qs, urlsplit

from .app import RecordingDemo
from .flight import StandingData
from .live import REGION_BOXES, LiveChannel, OpenSkyFeed, event_bytes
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


class DemoServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, demo: RecordingDemo, aircraft: dict[str, OpenSkyFeed] | OpenSkyFeed | None = None,
                 standing: StandingData | None = None, feeds: list[LiveFeed] = ()):
        self.demo = demo
        self.live = LiveChannel(demo)
        if isinstance(aircraft, OpenSkyFeed):
            aircraft = {aircraft.region: aircraft}
        self.aircraft = aircraft or {}
        self.standing = standing
        self.feeds = {feed.id: feed for feed in feeds}
        super().__init__(address, DemoHandler)

    def channel(self, feed_id: str):
        return self.live if feed_id == "simulated" else self.feeds.get(feed_id)

    def positions(self, region: str | None) -> OpenSkyFeed | None:
        if region is None:
            return next(iter(self.aircraft.values()), None)
        return self.aircraft.get(region)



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

    def _relay(self, feed: LiveFeed) -> None:
        """The feed's audio for the operator's own browser. Loopback only; never public."""
        self.send_response(200)
        self.send_header("Content-Type", "audio/mpeg")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        inbox = feed.listen()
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
                                "box": REGION_BOXES.get(feed["region"])})
            self._json(200, listing)
        elif path == "/api/live/events":
            channel = self.server.channel(query.get("feed", ["simulated"])[0])
            if channel is None:
                self._json(404, {"error": "Feed unavailable."})
            else:
                self._events(channel)
        elif match := re.fullmatch(r"/api/live/feeds/([a-z0-9_-]+)/audio", path):
            feed = self.server.feeds.get(match[1])
            if feed is None:
                self._json(404, {"error": "Feed unavailable."})
            else:
                self._relay(feed)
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
