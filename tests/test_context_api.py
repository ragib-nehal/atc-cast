"""APP6 live context service: one shared refresh, last-good data, Retry-After, and a fixed region.

Every upstream here is a stand-in: a fake fetcher or a local HTTP server. No test reaches a provider.
"""

import json
import logging
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import schema_check
from atc_api.cache import LayerCache, UpstreamError
from atc_api.main import USER_AGENT, ContextService, http_get, serve
from atc_contracts import REPO_ROOT

PROVIDERS = REPO_ROOT / "data/samples/app/providers"
AIRPORTS = json.loads((REPO_ROOT / "data/samples/app/airports.geojson").read_text())
CONTEXT_SCHEMA = schema_check.load("aviation_context.schema.json")


class Clock:
    def __init__(self, now=1_795_788_000.0):
        self.now = now

    def __call__(self):
        return self.now


class Upstream:
    """A fake provider: returns its body, or raises the queued error, and counts calls."""

    def __init__(self, body, delay=0.0):
        self.body, self.delay, self.calls, self.errors = body, delay, 0, []
        self.lock = threading.Lock()

    def __call__(self, url):
        with self.lock:
            self.calls += 1
            error = self.errors.pop(0) if self.errors else None
        time.sleep(self.delay)
        if error:
            raise error
        return self.body(url) if callable(self.body) else self.body


def weather_body(url):
    """The fixture holds METAR and TAF rows; serve the half each AWC endpoint would."""
    rows = json.loads((PROVIDERS / "awc_weather.json").read_text())
    want_taf = "/taf?" in url
    return json.dumps([row for row in rows if ("rawTAF" in row) == want_taf])


def service(clock, delay=0.0):
    upstreams = {
        "advisories": Upstream((PROVIDERS / "nas_status.xml").read_text(), delay),
        "weather": Upstream(weather_body, delay),
    }
    return ContextService(AIRPORTS, fetchers=upstreams, clock=clock), upstreams


class ContextServiceTests(unittest.TestCase):
    def setUp(self):
        logging.disable(logging.WARNING)
        self.addCleanup(logging.disable, logging.NOTSET)

    def test_returns_the_saved_context_contract_with_live_layers(self):
        context = service(Clock())[0].context("nyc")
        self.assertEqual(schema_check.errors(context, CONTEXT_SCHEMA), [])
        self.assertEqual(context["schema_version"], 2)
        self.assertNotIn("aircraft", context)
        for name in ("advisories", "weather"):
            with self.subTest(layer=name):
                layer = context[name]
                self.assertEqual(layer["state"], "available")
                self.assertIs(layer["is_illustrative"], False)
                self.assertEqual(layer["retrieved_at"], "2026-11-27T14:00:00Z")
                self.assertTrue(layer["items"])
        self.assertEqual(context["weather"]["coverage"], "NYC area: KJFK, KLGA, KEWR")
        self.assertEqual(context["weather"]["data_as_of"], "2026-11-27T14:06:00Z")

    def test_concurrent_requests_share_one_refresh(self):
        svc, upstreams = service(Clock(), delay=0.2)
        results = []
        threads = [threading.Thread(target=lambda: results.append(svc.context("nyc"))) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(len(results), 8)
        # Weather makes two requests per refresh (METAR and TAF).
        self.assertEqual({name: u.calls for name, u in upstreams.items()},
                         {"advisories": 1, "weather": 2})

    def test_refreshes_no_more_often_than_each_provider_allows(self):
        clock = Clock()
        svc, upstreams = service(clock)
        svc.context("nyc")
        clock.now += 119
        svc.context("nyc")
        self.assertEqual(upstreams["advisories"].calls, 1)
        clock.now += 2  # FAA: two minutes
        svc.context("nyc")
        self.assertEqual((upstreams["advisories"].calls, upstreams["weather"].calls), (2, 2))
        clock.now += 180  # weather: five minutes, two requests (METAR and TAF) each time
        svc.context("nyc")
        self.assertEqual(upstreams["weather"].calls, 4)

    def test_429_keeps_last_good_snapshot_and_honors_retry_after(self):
        clock = Clock()
        svc, upstreams = service(clock)
        good = svc.context("nyc")["advisories"]
        faa = upstreams["advisories"]
        faa.errors.append(UpstreamError("nasstatus.faa.gov returned HTTP 429", retry_after=900))
        clock.now += 121
        stale = svc.context("nyc")["advisories"]
        self.assertEqual(stale["state"], "stale")
        self.assertEqual((stale["items"], stale["retrieved_at"]), (good["items"], good["retrieved_at"]))
        self.assertEqual(faa.calls, 2)
        clock.now += 121  # past the two-minute interval, still inside Retry-After
        self.assertEqual(svc.context("nyc")["advisories"]["state"], "stale")
        self.assertEqual(faa.calls, 2)
        clock.now += 800
        fresh = svc.context("nyc")["advisories"]
        self.assertEqual((fresh["state"], faa.calls), ("available", 3))
        self.assertEqual(fresh["retrieved_at"], "2026-11-27T14:17:22Z")

    def test_layers_fail_independently_and_never_invent_items(self):
        clock = Clock()
        svc, upstreams = service(clock)
        upstreams["weather"].errors.append(UpstreamError("timed out"))
        context = svc.context("nyc")
        self.assertEqual(schema_check.errors(context, CONTEXT_SCHEMA), [])
        self.assertEqual((context["weather"]["state"], context["weather"]["items"]), ("unavailable", []))
        self.assertEqual(context["advisories"]["state"], "available")

        svc, upstreams = service(clock)
        upstreams["advisories"].body = "<AIRPORT_STATUS_INFORMATION><Delay_type>"
        context = svc.context("nyc")
        self.assertEqual(schema_check.errors(context, CONTEXT_SCHEMA), [])
        self.assertEqual((context["advisories"]["state"], context["advisories"]["items"]), ("unavailable", []))
        self.assertEqual(context["weather"]["state"], "available")

    def test_region_allowlist(self):
        svc = service(Clock())[0]
        for region in ("la", "", "NYC", "nyc;rm"):
            with self.subTest(region=region), self.assertRaisesRegex(ValueError, "nyc"):
                svc.context(region)


class LayerCacheTests(unittest.TestCase):
    def setUp(self):
        logging.disable(logging.WARNING)
        self.addCleanup(logging.disable, logging.NOTSET)

    def test_concurrent_visitors_wait_for_one_upstream_call(self):
        calls = []

        def fetch():
            calls.append(1)
            time.sleep(0.2)
            return "[]"

        cache = LayerCache("weather", "AWC", "https://aviationweather.gov/", "NYC", fetch,
                           lambda body: (json.loads(body), 0), min_interval_s=300, clock=Clock())
        layers = []
        threads = [threading.Thread(target=lambda: layers.append(cache.layer())) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(len(calls), 1)
        self.assertEqual({layer["state"] for layer in layers}, {"available"})

    def test_a_first_failure_is_unavailable_and_waits_for_the_interval(self):
        clock = Clock()
        calls = []

        def fetch():
            calls.append(clock.now)
            raise UpstreamError("HTTP 503")

        cache = LayerCache("advisories", "FAA NAS Status", "https://nasstatus.faa.gov/", "All airports", fetch,
                           lambda body: ([], 0), min_interval_s=300, clock=clock)
        self.assertEqual(cache.layer()["state"], "unavailable")
        self.assertIsNone(cache.layer()["retrieved_at"])
        self.assertEqual(len(calls), 1)


class FakeProvider(BaseHTTPRequestHandler):
    seen = []

    def do_GET(self):
        FakeProvider.seen.append(dict(self.headers))
        if self.path == "/busy":
            self.send_response(429)
            self.send_header("Retry-After", "120")
            self.end_headers()
            return
        if self.path == "/busy-date":
            self.send_response(503)
            self.send_header("Retry-After", "Fri, 27 Nov 2026 14:05:00 GMT")
            self.end_headers()
            return
        body = b'{"ok": true}'
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def start(server):
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return f"http://127.0.0.1:{server.server_port}"


class HttpTests(unittest.TestCase):
    def setUp(self):
        self.provider = ThreadingHTTPServer(("127.0.0.1", 0), FakeProvider)
        self.addCleanup(self.provider.server_close)
        self.addCleanup(self.provider.shutdown)
        self.provider_url = start(self.provider)

    def test_upstream_requests_send_a_generic_user_agent_and_read_retry_after(self):
        self.assertEqual(http_get(f"{self.provider_url}/ok", now=Clock()), '{"ok": true}')
        self.assertEqual(FakeProvider.seen[-1]["User-Agent"], USER_AGENT)
        self.assertNotRegex(USER_AGENT, r"@|ragib|nehal")
        with self.assertRaises(UpstreamError) as caught:
            http_get(f"{self.provider_url}/busy", now=Clock())
        self.assertEqual(caught.exception.retry_after, 120)
        with self.assertRaises(UpstreamError) as caught:
            http_get(f"{self.provider_url}/busy-date", now=Clock())
        self.assertEqual(caught.exception.retry_after, 300)

    def test_api_serves_one_region_to_loopback_hosts_and_one_allowed_origin(self):
        svc = service(Clock())[0]
        api = serve(svc, "127.0.0.1", 0, allow_origin="http://127.0.0.1:5173")
        self.addCleanup(api.server_close)
        self.addCleanup(api.shutdown)
        base = start(api)

        def get(path, headers=None):
            request = urllib.request.Request(base + path, headers=headers or {})
            try:
                with urllib.request.urlopen(request, timeout=5) as response:
                    return response.status, dict(response.headers), response.read()
            except urllib.error.HTTPError as error:
                with error:
                    return error.code, dict(error.headers), error.read()

        status, headers, body = get("/api/context?region=nyc", {"Origin": "http://127.0.0.1:5173"})
        self.assertEqual(status, 200)
        self.assertEqual(schema_check.errors(json.loads(body), CONTEXT_SCHEMA), [])
        self.assertEqual(headers["Access-Control-Allow-Origin"], "http://127.0.0.1:5173")
        self.assertEqual(headers["Cache-Control"], "no-store")
        status, headers, _ = get("/api/context?region=nyc", {"Origin": "https://evil.example"})
        self.assertNotIn("Access-Control-Allow-Origin", headers)
        self.assertEqual(get("/api/context?region=la")[0], 400)
        self.assertEqual(get("/api/context")[0], 400)
        self.assertEqual(get("/api/other")[0], 404)
        # A page on another host name cannot reach the service by rebinding DNS.
        self.assertEqual(get("/api/context?region=nyc", {"Host": "evil.example"})[0], 403)


if __name__ == "__main__":
    unittest.main()
