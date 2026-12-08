"""Simulated live channel and optional OpenSky aircraft positions for the local demo.

The channel replays approved manifest clips on a wall-clock timeline and transcribes
each one on this computer as it plays: partial transcripts from the audio heard so
far, then the normal recorded-clip result. Nothing here is a live radio feed. Results
are labeled `simulated_live` so the browser never links them to current aircraft.

OpenSky is an external source. It stays off unless the operator enables it, sends
only a bounding-box query, and keeps the latest response in memory.
"""

import json
import queue
import tempfile
import threading
import time
import wave
from pathlib import Path
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from atc_contracts import resolve_file

from .app import RecordingDemo

PARTIAL_STEP_S = 1.0
GAP_S = 4.0
OPENSKY_STATES = "https://opensky-network.org/api/states/all"
OPENSKY_TRACKS = "https://opensky-network.org/api/tracks/all"
TRACK_CACHE_S = 120.0
OPENSKY_TOKEN = "https://auth.opensky-network.org/auth/realms/opensky-network/protocol/openid-connect/token"
# Manifest context -> (south, west, north, east). Matches the basemap region key.
REGION_BOXES = {
    "Czech airspace": (48.5, 12.0, 51.1, 18.9),
    # JFK, LGA, and EWR with their approach and departure paths; about 1.3 sq°, one credit per request.
    "New York area": (40.3, -74.6, 41.2, -73.2),
}


def tower_box(latitude: float, longitude: float) -> tuple[float, float, float, float]:
    """The OpenSky box around one tower: its approach and departure paths, about 1.1 sq° (one credit)."""
    return (round(latitude - 0.45, 4), round(longitude - 0.6, 4), round(latitude + 0.45, 4), round(longitude + 0.6, 4))


class LiveChannel:
    """Broadcast one simulated transmission at a time to every subscriber."""

    def __init__(self, demo: RecordingDemo, clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep):
        self.demo = demo
        self.clock = clock
        self.sleep = sleep
        self.subscribers: set[queue.Queue] = set()
        self.lock = threading.Lock()
        self.thread: threading.Thread | None = None
        self.current: dict | None = None
        self.sequence = 0
        self.order = list(demo.clips)

    def subscribe(self) -> queue.Queue:
        inbox: queue.Queue = queue.Queue(maxsize=64)
        with self.lock:
            self.subscribers.add(inbox)
            if self.current:
                inbox.put(self.current)
            if not self.thread or not self.thread.is_alive():
                self.thread = threading.Thread(target=self._run, name="live-channel", daemon=True)
                self.thread.start()
        return inbox

    def unsubscribe(self, inbox: queue.Queue) -> None:
        with self.lock:
            self.subscribers.discard(inbox)

    def _publish(self, event: dict) -> None:
        with self.lock:
            if event["type"] == "start":
                self.current = event
            elif event["type"] in {"final", "error"}:
                self.current = None
            for inbox in list(self.subscribers):
                try:
                    inbox.put_nowait(event)
                except queue.Full:
                    self.subscribers.discard(inbox)

    def _active(self) -> bool:
        with self.lock:
            return bool(self.subscribers)

    def _run(self) -> None:
        index = 0
        while self._active():
            clip_id = self.order[index % len(self.order)]
            index += 1
            self.transmit(clip_id)
            self.sleep(GAP_S)

    def transmit(self, clip_id: str) -> None:
        """Play one clip on the timeline: start, partial transcripts, then the result."""
        row = self.demo.clips[clip_id]
        self.sequence += 1
        sequence = self.sequence
        duration = float(row["duration_s"])
        started = self.clock()
        self._publish({"type": "start", "sequence": sequence, "clip_id": clip_id, "duration_s": duration,
                       "context": row["context"], "origin": "simulated_live", "started_at": time.time()})
        heard = 0.0
        last_text = None
        while heard < duration:
            self.sleep(max(0.0, started + heard + PARTIAL_STEP_S - self.clock()))
            heard = min(duration, self.clock() - started)
            if heard >= duration:
                break
            try:
                text = self.partial(row, heard)
            except (OSError, RuntimeError, ValueError):
                continue
            if text != last_text:
                last_text = text
                self._publish({"type": "partial", "sequence": sequence, "clip_id": clip_id,
                               "heard_s": round(heard, 2), "text": text})
        try:
            result = self.demo.process(clip_id)
        except (OSError, RuntimeError, ValueError):
            self._publish({"type": "error", "sequence": sequence, "clip_id": clip_id,
                           "error": "Could not transcribe this transmission. The next one will follow."})
            return
        self._publish({"type": "final", "sequence": sequence, "clip_id": clip_id,
                       "origin": "simulated_live", "result": result})

    def partial(self, row: dict, heard_s: float) -> str:
        """Transcribe the first `heard_s` seconds of a clip, as a live listener would have heard it."""
        source = resolve_file(self.demo.root, row["audio_relpath"])
        scratch = self.demo.run_dir.parent / ".live-partials"
        scratch.mkdir(mode=0o700, parents=True, exist_ok=True)
        with wave.open(str(source), "rb") as reader, tempfile.TemporaryDirectory(dir=scratch) as temp:
            frames = reader.readframes(int(reader.getframerate() * heard_s))
            prefix = Path(temp) / "prefix.wav"
            with wave.open(str(prefix), "wb") as writer:
                writer.setparams(reader.getparams())
                writer.writeframes(frames)
            with self.demo.inference_lock:
                return self.demo.recognize(prefix)["text"]


def event_bytes(event: dict) -> bytes:
    return f"event: {event['type']}\ndata: {json.dumps(event, ensure_ascii=False, allow_nan=False)}\n\n".encode()


STATE_FIELDS = ("icao24", "callsign", "origin_country", "time_position", "last_contact", "longitude",
                "latitude", "baro_altitude", "on_ground", "velocity", "true_track", "vertical_rate",
                "sensors", "geo_altitude", "squawk", "spi", "position_source")
POSITION_SOURCES = {0: "ADS-B", 1: "ASTERIX", 2: "MLAT", 3: "FLARM"}


class OpenSkyFeed:
    """Poll OpenSky's state vectors for one region, no faster than its tier allows."""

    def __init__(self, region: str, client_id: str | None = None, client_secret: str | None = None,
                 opener: Callable = urlopen, clock: Callable[[], float] = time.time,
                 box: tuple[float, float, float, float] | None = None):
        if box is None and region not in REGION_BOXES:
            raise ValueError(f"No OpenSky box for {region}")
        self.region = region
        self.box = tuple(box) if box is not None else REGION_BOXES[region]
        self.credentials = (client_id, client_secret) if client_id and client_secret else None
        # Anonymous: 400 credits/day at 10 s resolution; a box under 25 sq° costs 1 credit.
        self.interval = 10.0 if self.credentials else 30.0
        self.opener = opener
        self.clock = clock
        self.lock = threading.Lock()
        self.token: tuple[str, float] | None = None
        self.fetched_at = 0.0
        self.retry_after = 0.0
        self.last: dict = {"status": "waiting", "aircraft": []}
        self.tracks: dict[str, tuple[float, dict]] = {}
        self.track_retry_after = 0.0

    def snapshot(self) -> dict:
        with self.lock:
            now = self.clock()
            if now >= self.retry_after and now - self.fetched_at >= self.interval:
                self.fetched_at = now
                self._refresh(now)
            return {**self.last, "region": self.region, "box": self.box, "poll_s": self.interval,
                    "source": "OpenSky Network", "authenticated": bool(self.credentials)}

    def find(self, icao24: str) -> dict | None:
        with self.lock:
            return next((a for a in self.last.get("aircraft", []) if a["icao24"] == icao24), None)

    def track(self, icao24: str) -> dict:
        """The flown path of the aircraft's current flight. Fetched on request, cached briefly."""
        with self.lock:
            now = self.clock()
            cached = self.tracks.get(icao24)
            if cached and now - cached[0] < TRACK_CACHE_S:
                return cached[1]
            if now < self.track_retry_after:
                return {"status": "rate_limited", "retry_in_s": round(self.track_retry_after - now)}
            result = self._fetch_track(icao24, now)
            if result["status"] in {"ok", "not_found"}:
                self.tracks[icao24] = (now, result)
                if len(self.tracks) > 200:
                    self.tracks.pop(next(iter(self.tracks)))
            return result

    def _fetch_track(self, icao24: str, now: float) -> dict:
        headers = {"User-Agent": "atc-plain-english-local-demo"}
        try:
            if self.credentials:
                headers["Authorization"] = f"Bearer {self._bearer(now)}"
            url = f"{OPENSKY_TRACKS}?{urlencode({'icao24': icao24, 'time': 0})}"
            with self.opener(Request(url, headers=headers), timeout=15) as response:
                payload = json.load(response)
        except HTTPError as error:
            if error.code == 404:
                return {"status": "not_found"}
            if error.code == 429:
                wait = float(error.headers.get("X-Rate-Limit-Retry-After-Seconds") or 300)
                self.track_retry_after = now + wait
                return {"status": "rate_limited", "retry_in_s": round(wait)}
            return {"status": "unavailable"}
        except (URLError, OSError, ValueError):
            return {"status": "unavailable"}
        path = []
        for point in payload.get("path") or []:
            if isinstance(point, list) and len(point) >= 6 and point[1] is not None and point[2] is not None:
                path.append({"time": point[0], "latitude": point[1], "longitude": point[2],
                             "baro_altitude_m": point[3], "true_track_deg": point[4], "on_ground": bool(point[5])})
        return {"status": "ok", "start_time": payload.get("startTime"), "end_time": payload.get("endTime"),
                "callsign": (payload.get("callsign") or "").strip() or None, "path": path}

    def _refresh(self, now: float) -> None:
        south, west, north, east = self.box
        query = urlencode({"lamin": south, "lomin": west, "lamax": north, "lomax": east})
        headers = {"User-Agent": "atc-plain-english-local-demo"}
        try:
            if self.credentials:
                headers["Authorization"] = f"Bearer {self._bearer(now)}"
            with self.opener(Request(f"{OPENSKY_STATES}?{query}", headers=headers), timeout=10) as response:
                payload = json.load(response)
        except HTTPError as error:
            if error.code == 429:
                wait = float(error.headers.get("X-Rate-Limit-Retry-After-Seconds") or 300)
                self.retry_after = now + wait
                self.last = {**self.last, "status": "rate_limited", "retry_in_s": round(wait)}
            else:
                if error.code == 401:
                    self.token = None
                self.last = {**self.last, "status": "unavailable"}
            return
        except (URLError, OSError, ValueError):
            self.last = {**self.last, "status": "unavailable"}
            return
        self.last = {"status": "ok", "time": payload.get("time"), "aircraft": parse_states(payload.get("states"))}

    def _bearer(self, now: float) -> str:
        if self.token and self.token[1] > now:
            return self.token[0]
        body = urlencode({"grant_type": "client_credentials", "client_id": self.credentials[0],
                          "client_secret": self.credentials[1]}).encode()
        with self.opener(Request(OPENSKY_TOKEN, data=body, method="POST"), timeout=10) as response:
            token = json.load(response)
        self.token = (token["access_token"], now + float(token.get("expires_in", 1800)) - 60)
        return self.token[0]


def parse_states(states) -> list[dict]:
    """Keep airborne or ground aircraft with a reported position; never invent missing values."""
    aircraft = []
    for row in states or []:
        if not isinstance(row, list) or len(row) < len(STATE_FIELDS):
            continue
        state = dict(zip(STATE_FIELDS, row))
        if state["longitude"] is None or state["latitude"] is None or state["time_position"] is None:
            continue
        callsign = (state["callsign"] or "").strip() or None
        aircraft.append({
            "icao24": state["icao24"], "callsign": callsign, "origin_country": state["origin_country"],
            "time_position": state["time_position"], "last_contact": state["last_contact"],
            "longitude": state["longitude"], "latitude": state["latitude"],
            "baro_altitude_m": state["baro_altitude"], "geo_altitude_m": state["geo_altitude"],
            "on_ground": bool(state["on_ground"]), "velocity_ms": state["velocity"],
            "true_track_deg": state["true_track"], "vertical_rate_ms": state["vertical_rate"],
            "squawk": state["squawk"], "position_source": POSITION_SOURCES.get(state["position_source"]),
        })
    return aircraft


def normalize_callsign(value: str | None) -> str | None:
    """Spoken 'CSA 827' and ADS-B 'CSA827  ' compare equal; anything else stays distinct."""
    if not value:
        return None
    return "".join(value.split()).upper() or None
