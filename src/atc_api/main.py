"""Serve GET /api/context?region=nyc: the AviationContext contract, refreshed from providers.

Provider requests run here, never in the browser: the Aviation Weather Center
API does not allow cross-origin requests, and any future key stays server-side.
The service binds to the loopback interface and answers only loopback host names.
"""

import argparse
import json
import logging
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from atc_context.providers import parse_aircraft, parse_faa, parse_weather

from .cache import LayerCache, UpstreamError

# Identifies the client without personal details, as the Aviation Weather Center asks.
USER_AGENT = "atc-plain-english-context/0.1"
MAX_BYTES = 8 * 1024 * 1024
TIMEOUT_S = 10

FAA_URL = "https://nasstatus.faa.gov/api/airport-status-information"
AWC_URL = "https://aviationweather.gov/api/data/{kind}?ids={ids}&format=json"
ADSB_URL = "https://api.adsb.lol/v2/point/{lat}/{lon}/{radius}"

# The only region served. Aircraft every five minutes is at most 288 requests a
# day, under adsb.lol's stated 500 a day per IP without a key (checked Nov 27, 2026).
REGIONS = {
    "nyc": {"stations": ("KJFK", "KLGA", "KEWR"), "point": (40.7, -73.9, 25)},
}
INTERVALS_S = {"advisories": 120, "weather": 300, "aircraft": 300}


def _retry_after(value: str | None, now: float) -> float | None:
    """Retry-After is either seconds or an HTTP date."""
    if not value:
        return None
    if value.strip().isdigit():
        return float(value.strip())
    try:
        return max(0.0, parsedate_to_datetime(value).timestamp() - now)
    except (TypeError, ValueError):
        return None


def http_get(url: str, now: Callable[[], float] = time.time, timeout: float = TIMEOUT_S) -> str:
    """GET a provider URL with the generic User-Agent; any failure raises UpstreamError."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as error:
        retry = _retry_after(error.headers.get("Retry-After"), now()) if error.code in (429, 503) else None
        error.close()
        raise UpstreamError(f"{urlsplit(url).hostname} returned HTTP {error.code}", retry_after=retry) from None
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise UpstreamError(f"{urlsplit(url).hostname} could not be reached: {error}") from None
    if len(body) > MAX_BYTES:
        raise UpstreamError(f"{urlsplit(url).hostname} sent more than {MAX_BYTES} bytes")
    return body.decode("utf-8")


def _latest(fields: tuple[str, ...]) -> Callable[[list[dict]], str | None]:
    def latest(items):
        times = [item[f] for item in items for f in fields if item.get(f)]
        return max(times) if times else None
    return latest


class ContextService:
    """The three layers for each allowed region, each with its own cache and interval."""

    def __init__(self, airports: dict, fetchers: dict[str, Callable[[str], str]] | None = None,
                 clock: Callable[[], float] = time.time):
        def default(url):
            return http_get(url, now=clock)
        fetchers = fetchers or {}
        get = {name: fetchers.get(name, default) for name in ("advisories", "weather", "aircraft")}
        self._regions = {}
        for region, config in REGIONS.items():
            ids = ",".join(config["stations"])
            lat, lon, radius = config["point"]
            aircraft_url = ADSB_URL.format(lat=lat, lon=lon, radius=radius)
            metar_url = AWC_URL.format(kind="metar", ids=ids)
            taf_url = AWC_URL.format(kind="taf", ids=ids)

            def weather(metar_url=metar_url, taf_url=taf_url):
                # Both halves must succeed; a partial weather layer would hide a missing product.
                rows = json.loads(get["weather"](metar_url)) + json.loads(get["weather"](taf_url))
                return json.dumps(rows)

            self._regions[region] = {
                "advisories": LayerCache(
                    "advisories", "FAA NAS Status", FAA_URL, "All airports in the FAA NAS Status feed",
                    lambda: get["advisories"](FAA_URL), lambda text: parse_faa(text, airports),
                    INTERVALS_S["advisories"], clock),
                "weather": LayerCache(
                    "weather", "Aviation Weather Center Data API", metar_url, f"NYC area: {', '.join(config['stations'])}",
                    weather, lambda text: parse_weather(json.loads(text), airports), INTERVALS_S["weather"], clock,
                    data_as_of=_latest(("observed_at", "issued_at"))),
                "aircraft": LayerCache(
                    "aircraft", "adsb.lol", aircraft_url, f"Within {radius} nautical miles of New York City",
                    lambda url=aircraft_url: get["aircraft"](url), lambda text: parse_aircraft(json.loads(text)),
                    INTERVALS_S["aircraft"], clock, data_as_of=_latest(("observed_at",))),
            }
        self._pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="context")

    def context(self, region: str) -> dict:
        if region not in self._regions:
            raise ValueError(f"region must be one of: {', '.join(sorted(self._regions))}")
        caches = self._regions[region]
        # Layers refresh in parallel, so one slow provider does not hold up the others.
        futures = {name: self._pool.submit(cache.layer) for name, cache in caches.items()}
        return {"schema_version": 1, **{name: future.result() for name, future in futures.items()}}


class ContextServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, service: ContextService, allow_origin: str | None):
        self.service, self.allow_origin = service, allow_origin
        super().__init__(address, ContextHandler)


class ContextHandler(BaseHTTPRequestHandler):
    def _send(self, status: int, value: dict) -> None:
        body = json.dumps(value, ensure_ascii=False, allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        origin = self.headers.get("Origin")
        if origin and origin == self.server.allow_origin:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        port = self.server.server_port
        if self.headers.get("Host") not in {f"127.0.0.1:{port}", f"localhost:{port}"}:
            return self._send(403, {"error": "unexpected host"})
        url = urlsplit(self.path)
        if url.path != "/api/context":
            return self._send(404, {"error": "not found"})
        regions = parse_qs(url.query).get("region", [])
        try:
            if len(regions) != 1:
                raise ValueError("pass exactly one region, for example region=nyc")
            context = self.server.service.context(regions[0])
        except ValueError as error:
            return self._send(400, {"error": str(error)})
        self._send(200, context)

    def log_message(self, format, *args):
        sys.stderr.write(f"atc_api: {format % args}\n")


def serve(service: ContextService, host: str, port: int, allow_origin: str | None = None) -> ContextServer:
    return ContextServer((host, port), service, allow_origin)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m atc_api", description=__doc__.splitlines()[0])
    parser.add_argument("--airports", type=Path, required=True, help="the APP2 airports.geojson, for airport links")
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--allow-origin", help="one browser origin allowed to call the API directly")
    args = parser.parse_args(argv)
    logging.basicConfig(format="atc_api: %(message)s", level=logging.INFO)
    airports = json.loads(args.airports.read_text(encoding="utf-8"))
    if airports.get("type") != "FeatureCollection" or airports.get("schema_version") != 1:
        print("error: --airports must be an airports.geojson catalog", file=sys.stderr)
        return 1
    server = serve(ContextService(airports), "127.0.0.1", args.port, args.allow_origin)
    print(f"Serving http://127.0.0.1:{server.server_port}/api/context?region=nyc (Ctrl-C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0
