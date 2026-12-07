"""APP3 context snapshots: provider parsers and the local snapshot command. Synthetic payloads only."""

import contextlib
import copy
import hashlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import schema_check
from atc_contracts import REPO_ROOT
from atc_context.__main__ import main
from atc_context.providers import parse_aircraft, parse_faa, parse_weather

SAMPLES = REPO_ROOT / "data/samples/app"
PROVIDERS = SAMPLES / "providers"


def airports():
    return json.loads((SAMPLES / "airports.geojson").read_text(encoding="utf-8"))


def by(items, field, value):
    return [item for item in items if item[field] == value]


class ProviderParserTests(unittest.TestCase):
    def setUp(self):
        self.nas = (PROVIDERS / "nas_status.xml").read_text(encoding="utf-8")
        self.weather = json.loads((PROVIDERS / "awc_weather.json").read_text(encoding="utf-8"))
        self.aircraft = json.loads((PROVIDERS / "adsb_point.json").read_text(encoding="utf-8"))

    def test_ground_stop_keeps_published_scope_and_unknown_cause(self):
        items, rejected = parse_faa(self.nas, airports())
        stops = {item["airport_code"]: item for item in by(items, "event_type", "ground_stop")}
        self.assertEqual(stops["ZZ01"]["reason"], "weather / thunderstorms")
        self.assertIsNone(stops["ZZB"]["reason"])
        for stop in stops.values():
            # The feed publishes no start and only a local end time without a date.
            self.assertIsNone(stop["starts_at"])
            self.assertIsNone(stop["ends_at"])
        closure = by(items, "airport_code", "HZC")[0]
        self.assertEqual(closure["event_type"], "airport_closure")
        self.assertEqual((closure["starts_at"], closure["ends_at"]), ("2026-11-26T12:48:00Z", "2027-12-29T18:00:00Z"))
        self.assertIn("AD AP CLSD TO NON SKED TRANSIENT GA ACFT", closure["scope"])
        self.assertIsNone(closure["reason"])
        unranged = by(items, "airport_code", "QQQ")[0]
        self.assertIsNone(unranged["starts_at"])
        gdp = by(items, "event_type", "ground_delay_program")[0]
        self.assertEqual((gdp["airport_code"], gdp["reason"]), ("ZZ02", "volume / volume"))
        self.assertEqual(gdp["scope"], "Average delay 45 minutes; maximum 1 hour")
        # Rejected and counted: the ZZ02 closure whose NOTAM range disagrees with its
        # published start, the general delay with an unknown direction, and the Deicing entry.
        self.assertEqual(rejected, 3)
        self.assertEqual(len(items), 7)
        self.assertEqual(len({item["event_id"] for item in items}), 7)

    def test_general_delays_keep_direction_range_trend_and_published_reason(self):
        items, _ = parse_faa(self.nas, airports())
        departure = by(items, "event_type", "departure_delay")[0]
        self.assertEqual((departure["airport_code"], departure["airport_id"]), ("ZZ01", "900001"))
        self.assertEqual(departure["scope"], "Departure delays of 16 minutes to 30 minutes, trend increasing")
        self.assertEqual(departure["reason"], "VOL:Multi-taxi")
        self.assertEqual((departure["starts_at"], departure["ends_at"]), (None, None))
        arrival = by(items, "event_type", "arrival_delay")[0]
        self.assertEqual(arrival["scope"], "Arrival delays of 31 minutes to 45 minutes, trend decreasing")
        self.assertFalse(by(items, "airport_code", "ZZB")[1:])  # the unknown direction is rejected

    def test_unknown_measurements_stay_null(self):
        aircraft, _ = parse_aircraft(self.aircraft)
        ground = by(aircraft, "aircraft_id", "a1b2c4")[0]
        self.assertIsNone(ground["altitude_ft"])
        self.assertIsNone(ground["ground_speed_kt"])
        self.assertIsNone(ground["callsign"])
        flying = by(aircraft, "aircraft_id", "a1b2c3")[0]
        self.assertEqual((flying["callsign"], flying["altitude_ft"], flying["ground_speed_kt"]), ("ZZZ123", 3000, 180.5))
        self.assertEqual(flying["observed_at"], "2026-11-27T13:59:58.500Z")
        weather, _ = parse_weather(self.weather, airports())
        taf = by(weather, "kind", "TAF")[0]
        self.assertEqual((taf["issued_at"], taf["valid_from"]), ("2026-11-27T11:40:00Z", "2026-11-27T12:00:00Z"))
        self.assertIsNone(taf["valid_until"])
        self.assertIsNone(taf["observed_at"])
        self.assertEqual(taf["summary"], "TAF PHZC 271140Z 2712/2812 06012KT P6SM FEW025")

    def test_aircraft_without_observation_time_is_rejected(self):
        aircraft, rejected = parse_aircraft(self.aircraft)
        self.assertEqual({item["aircraft_id"] for item in aircraft}, {"a1b2c3", "a1b2c4"})
        self.assertEqual(rejected, 2)  # no seen_pos, and a latitude of 95
        payload = copy.deepcopy(self.aircraft)
        del payload["now"]
        self.assertEqual(parse_aircraft(payload), ([], 4))

    def test_weather_rejects_an_observation_without_its_time(self):
        weather, rejected = parse_weather(self.weather, airports())
        self.assertEqual(rejected, 1)
        metar = by(weather, "station_or_area", "KZZA")[0]
        self.assertEqual((metar["kind"], metar["observed_at"], metar["issued_at"]), ("METAR", "2026-11-27T14:06:00Z", None))

    def test_airports_join_only_by_unique_identifier(self):
        catalog = airports()
        advisories, _ = parse_faa(self.nas, catalog)
        weather, _ = parse_weather(self.weather, catalog)
        self.assertEqual(by(advisories, "airport_code", "ZZ01")[0]["airport_id"], "900001")
        self.assertEqual(by(advisories, "airport_code", "HZC")[0]["airport_id"], "900004")
        self.assertIsNone(by(advisories, "airport_code", "QQQ")[0]["airport_id"])
        self.assertEqual(by(weather, "station_or_area", "PHZC")[0]["airport_id"], "900004")
        self.assertIsNone(by(weather, "station_or_area", "KQQQ")[0]["airport_id"])
        # A second airport with the same local code makes ZZ01 ambiguous: keep the event, unlinked.
        twin = copy.deepcopy(catalog["features"][1])
        twin["id"], twin["properties"]["local_code"] = "900005", "ZZ01"
        catalog["features"].append(twin)
        advisories, _ = parse_faa(self.nas, catalog)
        self.assertIsNone(by(advisories, "airport_code", "ZZ01")[0]["airport_id"])
        # IATA codes are never used for the FAA join, even when one matches.
        self.assertFalse(by(advisories, "airport_code", "ZZA"))

    def test_rejects_xml_with_entity_declarations(self):
        bomb = '<!DOCTYPE x [<!ENTITY a "aaaa">]><AIRPORT_STATUS_INFORMATION/>'
        with self.assertRaisesRegex(ValueError, "entity"):
            parse_faa(bomb, airports())


class SnapshotCommandTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        for path in PROVIDERS.iterdir():
            shutil.copy(path, self.tmp / path.name)
        self.output = self.tmp / "out/context.json"

    def run_snapshot(self, *arguments):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(["snapshot", "--airports", str(SAMPLES / "airports.geojson"),
                         "--output", str(self.output), *arguments])
        return code, stdout.getvalue(), stderr.getvalue()

    def snapshot(self, *arguments):
        code, _, stderr = self.run_snapshot(*arguments)
        self.assertEqual(code, 0, stderr)
        context = json.loads(self.output.read_text(encoding="utf-8"))
        self.assertEqual(schema_check.errors(context, schema_check.load("aviation_context.schema.json")), [])
        return context

    def test_snapshot_builds_every_layer_from_local_files(self):
        context = self.snapshot("--faa", str(self.tmp / "nas_status.xml"),
                                "--weather", str(self.tmp / "awc_weather.json"),
                                "--aircraft", str(self.tmp / "adsb_point.json"))
        for name, rejected in (("advisories", 3), ("weather", 1), ("aircraft", 2)):
            layer = context[name]
            with self.subTest(layer=name):
                self.assertEqual(layer["state"], "available")
                self.assertEqual(layer["rejected_count"], rejected)
                self.assertTrue(layer["items"])
                self.assertTrue(layer["is_illustrative"])
        self.assertEqual(context["aircraft"]["source_url"], "https://api.adsb.lol/v2/point/40.70/-73.90/25")
        self.assertEqual(context["weather"]["data_as_of"], "2026-11-27T14:06:00Z")

    def test_empty_advisories_differ_from_provider_failure(self):
        empty = self.snapshot("--faa", str(self.tmp / "nas_status.empty.xml"))
        self.assertEqual((empty["advisories"]["state"], empty["advisories"]["items"]), ("available", []))
        for name in ("weather", "aircraft"):
            self.assertEqual(empty[name]["state"], "unavailable")
            self.assertIsNone(empty[name]["retrieved_at"])
        broken = self.tmp / "nas_status.xml"
        broken.write_text("<AIRPORT_STATUS_INFORMATION><Delay_type>", encoding="utf-8")
        meta = json.loads((self.tmp / "nas_status.xml.meta.json").read_text())
        meta["input_sha256"] = hashlib.sha256(broken.read_bytes()).hexdigest()
        (self.tmp / "nas_status.xml.meta.json").write_text(json.dumps(meta))
        failed = self.snapshot("--faa", str(broken))
        self.assertEqual((failed["advisories"]["state"], failed["advisories"]["items"]), ("unavailable", []))

    def test_faa_archive_replaces_the_feed(self):
        archive = self.tmp / "faa_archive.json"
        item = {"event_id": "archive-1", "airport_id": "900001", "airport_code": "ZZ01", "event_type": "ground_stop",
                "reason": None, "starts_at": "2026-11-27T13:30:00Z", "ends_at": None,
                "scope": "Departures to ZZ01 from the synthetic center", "advisory_url": "https://example.org/advisory"}
        archive.write_text(json.dumps([item, {**item, "event_id": "archive-2", "starts_at": "yesterday"}]))
        meta = json.loads((self.tmp / "nas_status.xml.meta.json").read_text())
        meta["input_sha256"] = hashlib.sha256(archive.read_bytes()).hexdigest()
        (self.tmp / "faa_archive.json.meta.json").write_text(json.dumps(meta))
        context = self.snapshot("--faa-archive", str(archive))
        self.assertEqual(context["advisories"]["items"], [item])
        self.assertEqual(context["advisories"]["rejected_count"], 1)
        code, _, stderr = self.run_snapshot("--faa-archive", str(archive), "--faa", str(self.tmp / "nas_status.xml"))
        self.assertNotEqual(code, 0)

    def test_requires_a_matching_meta_file(self):
        (self.tmp / "adsb_point.json").write_text('{"now": 1, "ac": []}')
        code, _, stderr = self.run_snapshot("--aircraft", str(self.tmp / "adsb_point.json"))
        self.assertEqual(code, 1)
        self.assertIn("SHA-256", stderr)
        (self.tmp / "awc_weather.json.meta.json").unlink()
        code, _, stderr = self.run_snapshot("--weather", str(self.tmp / "awc_weather.json"))
        self.assertEqual(code, 1)
        self.assertIn("meta.json", stderr)
        self.assertFalse(self.output.exists())

    def test_never_calls_a_provider(self):
        import socket
        original = socket.socket

        def refuse(*args, **kwargs):
            raise AssertionError("the snapshot command opened a network socket")

        socket.socket = refuse
        try:
            self.snapshot("--faa", str(self.tmp / "nas_status.xml"), "--weather", str(self.tmp / "awc_weather.json"),
                          "--aircraft", str(self.tmp / "adsb_point.json"))
        finally:
            socket.socket = original


if __name__ == "__main__":
    unittest.main()
