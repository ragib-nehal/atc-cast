"""Simulated live channel, OpenSky adapter, and demo web routes. Synthetic files and fake HTTP only."""

import contextlib
import io
import json
import tempfile
from pathlib import Path
import threading
import unittest
import wave
from email.message import Message
from http.client import HTTPConnection
from urllib.error import HTTPError

from atc_input.app import RecordingDemo
from atc_input.flight import StandingData
from atc_input.live import LiveChannel, OpenSkyFeed, normalize_callsign, parse_states, tower_box
from atc_input.live_stream import LiveFeed
from atc_input.web import DemoHandler, DemoServer
from intake_fixture import IntakeCase

MANIFEST = "04_splits/v0.1/development.jsonl"


def state_row(**overrides):
    row = ["4b1801", "CSA827  ", "Czech Republic", 1000, 1001, 14.4, 50.1, 3657.6, False, 200.0,
           90.0, -5.0, None, 3700.0, "2345", False, 0, 4]
    fields = ["icao24", "callsign", "origin_country", "time_position", "last_contact", "longitude",
              "latitude", "baro_altitude", "on_ground", "velocity", "true_track", "vertical_rate"]
    for name, value in overrides.items():
        row[fields.index(name)] = value
    return row


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


class OpenSkyTests(unittest.TestCase):
    def setUp(self):
        self.now = 1000.0
        self.requests = []

    def opener(self, payload=None, error=None):
        def open_(request, timeout):
            self.requests.append(request)
            if error:
                raise error
            return FakeResponse(json.dumps(payload).encode())
        return open_

    def test_states_keep_reported_values_and_drop_rows_without_a_position(self):
        aircraft = parse_states([state_row(), state_row(longitude=None), state_row(callsign=None, velocity=None)])
        self.assertEqual(len(aircraft), 2)
        self.assertEqual(aircraft[0]["callsign"], "CSA827")
        self.assertEqual(aircraft[0]["position_source"], "ADS-B")
        self.assertIsNone(aircraft[1]["callsign"])
        self.assertIsNone(aircraft[1]["velocity_ms"])

    def test_spoken_and_broadcast_callsigns_match_only_when_identical(self):
        self.assertEqual(normalize_callsign("CSA 827"), normalize_callsign("CSA827  "))
        self.assertNotEqual(normalize_callsign("CSA 827"), normalize_callsign("CSI 827"))
        self.assertIsNone(normalize_callsign("   "))

    def test_anonymous_feed_polls_one_region_box_no_faster_than_its_interval(self):
        feed = OpenSkyFeed("Czech airspace", opener=self.opener({"time": 1, "states": [state_row()]}),
                           clock=lambda: self.now)
        first = feed.snapshot()
        self.now += 5
        second = feed.snapshot()
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(first["status"], "ok")
        self.assertEqual(second["aircraft"], first["aircraft"])
        self.assertNotIn("Authorization", self.requests[0].headers)
        self.assertIn("lamin=48.5", self.requests[0].full_url)
        self.assertEqual(feed.interval, 30.0)

    def test_rate_limit_waits_for_the_server_and_keeps_the_last_positions(self):
        feed = OpenSkyFeed("Czech airspace", opener=self.opener({"time": 1, "states": [state_row()]}),
                           clock=lambda: self.now)
        feed.snapshot()
        headers = Message()
        headers["X-Rate-Limit-Retry-After-Seconds"] = "600"
        feed.opener = self.opener(error=HTTPError("u", 429, "Too Many Requests", headers, None))
        self.now += 31
        limited = feed.snapshot()
        self.now += 60
        feed.snapshot()
        self.assertEqual(limited["status"], "rate_limited")
        self.assertEqual(len(limited["aircraft"]), 1)
        self.assertEqual(len(self.requests), 2)

    def test_track_is_fetched_on_request_cached_and_keeps_reported_points(self):
        payload = {"icao24": "4b1801", "callsign": "CSA827  ", "startTime": 900, "endTime": 1000,
                   "path": [[900, 50.1, 14.26, 0, 240, True], [960, 50.2, 14.0, None, 250, False], [990, None, 14.0, 900, 250, False]]}
        feed = OpenSkyFeed("Czech airspace", opener=self.opener(payload), clock=lambda: self.now)
        track = feed.track("4b1801")
        feed.track("4b1801")
        self.assertEqual(len(self.requests), 1)
        self.assertIn("icao24=4b1801", self.requests[0].full_url)
        self.assertEqual(track["callsign"], "CSA827")
        self.assertEqual(len(track["path"]), 2)
        self.assertIsNone(track["path"][1]["baro_altitude_m"])

    def test_missing_track_is_reported_not_invented(self):
        feed = OpenSkyFeed("Czech airspace", opener=self.opener(error=HTTPError("u", 404, "Not Found", Message(), None)),
                           clock=lambda: self.now)
        self.assertEqual(feed.track("4b1801"), {"status": "not_found"})

    def test_a_tower_box_holds_the_tower_and_costs_one_credit(self):
        south, west, north, east = tower_box(42.36, -71.01)
        self.assertTrue(south < 42.36 < north and west < -71.01 < east)
        self.assertLess((north - south) * (east - west), 25)

    def test_a_feed_can_poll_a_box_of_its_own(self):
        feed = OpenSkyFeed("Around KBOS", box=(42.0, -71.5, 42.8, -70.5),
                           opener=self.opener({"time": 1, "states": []}), clock=lambda: self.now)
        self.assertEqual(feed.snapshot()["box"], (42.0, -71.5, 42.8, -70.5))
        self.assertIn("lamin=42.0", self.requests[0].full_url)

    def test_unknown_region_is_refused(self):
        with self.assertRaises(ValueError):
            OpenSkyFeed("Somewhere unmapped")


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\ufeff" + text, encoding="utf-8")


class StandingDataTests(unittest.TestCase):
    """Synthetic rows in the Virtual Radar Server standing-data layout."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        write(root / "routes/schema-01/W/WZZ-all.csv",
              "Callsign,Code,Number,AirlineCode,AirportCodes\nWZZ86JJ,WZZ,86JJ,WZZ,LPPR-EPKT\nWZZ7,WZZ,7,WZZ,LKPR-XXXX\n")
        write(root / "airports/schema-01/L/LP.csv",
              "Code,Name,ICAO,IATA,Location,CountryISO2,Latitude,Longitude,AltitudeFeet\n"
              "LPPR,Porto Airport,LPPR,OPO,Porto,PT,41.2481,-8.68139,228\n")
        write(root / "airports/schema-01/E/EP.csv",
              "Code,Name,ICAO,IATA,Location,CountryISO2,Latitude,Longitude,AltitudeFeet\n"
              "EPKT,Katowice Airport,EPKT,KTW,Katowice,PL,50.4743,19.08,995\n")
        write(root / "airlines/schema-01/W.csv",
              "Code,Name,ICAO,IATA,PositioningFlightPattern,CharterFlightPattern\nWZZ,Wizz Air,WZZ,W6,,\n")
        write(root / "aircraft/schema-01/4/47/471.csv",
              "ICAO,Registration,ModelICAO,Manufacturer,Model,ManufacturerAndModel,IsPrivateOperator,Operator,"
              "AirlineCode,SerialNumber,YearBuilt\n471F5C,HA-TST,A320,Airbus,A320,Airbus A320,0,Wizz Air,WZZ,1,2019\n")
        self.data = StandingData(root)

    def tearDown(self):
        self.temp.cleanup()

    def test_callsigns_normalise_as_the_repository_documents(self):
        self.assertEqual(self.data.normalize("WZZ86JJ  "), "WZZ86JJ")
        self.assertEqual(self.data.normalize("W686JJ"), "WZZ86JJ")
        self.assertEqual(self.data.normalize("WZZ007"), "WZZ7")
        self.assertIsNone(self.data.normalize("00000000"))
        self.assertIsNone(self.data.normalize(None))

    def test_route_airline_and_airframe_come_only_from_matching_rows(self):
        found = self.data.lookup("471f5c", "WZZ86JJ")
        self.assertEqual([stop["code"] for stop in found["route"]["airports"]], ["LPPR", "EPKT"])
        self.assertEqual(found["route"]["airports"][0]["location"], "Porto")
        self.assertEqual(found["route"]["airline"]["name"], "Wizz Air")
        self.assertEqual(found["aircraft"]["registration"], "HA-TST")
        self.assertIsNone(self.data.route("WZZ999"))
        self.assertIsNone(self.data.aircraft("abcdef"))

    def test_unknown_airports_keep_their_code_without_a_position(self):
        stops = self.data.route("WZZ7")["airports"]
        self.assertEqual(stops[1], {"code": "XXXX"})


class LiveChannelTests(IntakeCase):
    def setUp(self):
        super().setUp()
        self.build()
        self.heard_frames = []

        def recognize(path):
            with wave.open(str(path), "rb") as audio:
                self.heard_frames.append(audio.getnframes())
            return {"text": "DAL 412 descend to 4,000 feet.",
                    "segments": [{"avg_logprob": -0.2, "no_speech_prob": 0.01}]}

        self.demo = RecordingDemo(self.root, MANIFEST, recognize)
        self.clock = 0.0

    def sleep(self, seconds):
        self.clock += seconds

    def test_partial_transcribes_only_the_audio_heard_so_far(self):
        channel = LiveChannel(self.demo)
        row = next(iter(self.demo.clips.values()))
        self.assertEqual(channel.partial(row, 0.05), "DAL 412 descend to 4,000 feet.")
        self.assertEqual(self.heard_frames, [400])

    def test_transmission_is_labeled_simulated_and_ends_with_the_saved_result(self):
        channel = LiveChannel(self.demo, clock=lambda: self.clock, sleep=self.sleep)
        events = []
        channel._publish = events.append
        clip_id = next(iter(self.demo.clips))
        channel.transmit(clip_id)
        self.assertEqual([event["type"] for event in events], ["start", "final"])
        self.assertEqual(events[0]["origin"], "simulated_live")
        final = events[-1]
        self.assertEqual(final["origin"], "simulated_live")
        self.assertEqual(final["result"]["status"], "explained")
        self.assertTrue((self.demo.run_dir / f"{final['result']['run_id']}.json").exists())


class WebRouteTests(IntakeCase):
    def setUp(self):
        super().setUp()
        self.build()
        demo = RecordingDemo(self.root, MANIFEST, lambda path: {"text": "", "segments": []})
        from atc_input.chatgpt import ChatGPTPlan
        self.plan_dir = tempfile.TemporaryDirectory()
        self.server = DemoServer(("127.0.0.1", 0), demo, plan=ChatGPTPlan(Path(self.plan_dir.name) / "c.json"))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.port = self.server.server_port

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.plan_dir.cleanup()
        super().tearDown()

    def get(self, path):
        connection = HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request("GET", path, headers={"Host": f"127.0.0.1:{self.port}"})
        response = connection.getresponse()
        body = response.read()
        connection.close()
        return response, body

    def test_root_points_to_the_app_with_the_content_policy(self):
        response, body = self.get("/")
        self.assertEqual(response.status, 200)
        self.assertIn(b"http://127.0.0.1:5173/", body)
        self.assertEqual(response.getheader("Content-Security-Policy"),
                         "default-src 'self'; base-uri 'none'; frame-ancestors 'none'")

    def test_the_retired_ui_and_its_audio_route_are_gone(self):
        for path in ("/app.js", "/live.js", "/style.css", "/world.json", "/fonts/AHNext.woff2",
                     "/api/live/feeds/simulated/audio"):
            self.assertEqual(self.get(path)[0].status, 404, path)

    def test_aircraft_positions_are_off_unless_enabled(self):
        response, body = self.get("/api/aircraft")
        self.assertEqual(response.status, 200)
        self.assertEqual(json.loads(body), {"status": "disabled", "aircraft": []})

    def test_flight_details_need_an_aircraft_in_the_position_feed(self):
        self.assertEqual(self.get("/api/flight/4b1801")[0].status, 404)
        self.assertEqual(self.get("/api/flight/NOT-HEX")[0].status, 404)

    def test_chatgpt_reading_fails_closed_without_external_processing_approval(self):
        clip = next(iter(self.server.demo.clips))
        connection = HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request("POST", f"/api/clips/{clip}/interpret?run={'a' * 32}",
                           headers={"Host": f"127.0.0.1:{self.port}"})
        response = connection.getresponse()
        body = json.loads(response.read())
        connection.close()
        self.assertEqual(response.status, 403)
        self.assertIn("not approved", body["error"])

    def test_live_chatgpt_reading_is_refused_for_feeds_that_did_not_opt_in(self):
        connection = HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request("POST", f"/api/live/feeds/standin/interpret?day=2026-12-03&run={'a' * 32}",
                           headers={"Host": f"127.0.0.1:{self.port}"})
        response = connection.getresponse()
        response.read()
        connection.close()
        self.assertEqual(response.status, 403)

    def test_unknown_paths_stay_closed(self):
        for path in ("/fonts/OFL.txt", "/demo_assets/app.js", "/../pyproject.toml"):
            self.assertEqual(self.get(path)[0].status, 404, path)



class TowerTuningTests(IntakeCase):
    """Pointing the BlackHole feed at the U.S. tower the operator is playing."""

    def setUp(self):
        super().setUp()
        self.build()
        demo = RecordingDemo(self.root, MANIFEST, lambda path: {"text": "", "segments": []})
        self.made = []

        def factory(region, box):
            feed = OpenSkyFeed(region, box=box, opener=lambda *a, **k: None, clock=lambda: 0.0)
            self.made.append(region)
            return feed

        config = {"id": "nyc-liveatc", "kind": "live", "name": "New York (LiveATC)",
                  "airport": None, "airports": ["KJFK"], "source": "device:BlackHole 2ch", "region": "New York area",
                  "phraseology": "faa", "permission": "p", "credit": "LiveATC.net", "prompt": "Kennedy tower."}
        stream = {**config, "id": "stream", "source": "https://example.invalid/feed"}
        self.device = LiveFeed(config, self.root, lambda *a: {"text": ""}, threading.Lock(), ffmpeg="ffmpeg")
        self.stream = LiveFeed(stream, self.root, lambda *a: {"text": ""}, threading.Lock(), ffmpeg="ffmpeg")
        nyc = OpenSkyFeed("New York area", opener=lambda *a, **k: None, clock=lambda: 0.0)
        self.server = DemoServer(("127.0.0.1", 0), demo, {"New York area": nyc}, feeds=[self.device, self.stream],
                                 positions_factory=factory)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.port = self.server.server_port

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        super().tearDown()

    def post(self, path, body, origin=None):
        headers = {"Host": f"127.0.0.1:{self.port}", "Content-Type": "application/json"}
        if origin:
            headers["Origin"] = origin
        connection = HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request("POST", path, body=json.dumps(body), headers=headers)
        response = connection.getresponse()
        payload = json.loads(response.read())
        connection.close()
        return response.status, payload

    def test_a_tower_in_new_york_keeps_the_new_york_area(self):
        status, feed = self.post("/api/live/feeds/nyc-liveatc/tower", {"icao": "KLGA"})
        self.assertEqual(status, 200)
        self.assertEqual(feed["region"], "New York area")
        self.assertEqual(feed["airports"], ["KLGA"])
        self.assertEqual(self.made, [])

    def test_another_tower_gets_its_own_area_aircraft_and_matching(self):
        status, feed = self.post("/api/live/feeds/nyc-liveatc/tower", {"icao": "kbos"})
        self.assertEqual(status, 200)
        self.assertEqual(feed["region"], "Around KBOS")
        self.assertEqual(feed["airport"], "KBOS")
        self.assertEqual(feed["name"], "Boston KBOS (LiveATC)")
        south, west, north, east = feed["box"]
        self.assertTrue(south < 42.36 < north and west < -71.0 < east)
        self.assertEqual(self.made, ["Around KBOS"])
        self.assertIs(self.server.positions("Around KBOS").box, self.server.positions("Around KBOS").box)
        self.assertNotIn("prompt", self.device.config)
        boston = self.server.positions("Around KBOS")
        boston.last = {"status": "ok", "aircraft": [{"callsign": "JBU1234"}]}
        self.assertEqual(self.device.context(), ["JBU1234"])

    def test_tuning_back_to_a_home_tower_restores_its_station_names(self):
        self.assertEqual(self.post("/api/live/feeds/nyc-liveatc/tower", {"icao": "KBOS"})[0], 200)
        self.assertNotIn("prompt", self.device.config)
        self.assertEqual(self.post("/api/live/feeds/nyc-liveatc/tower", {"icao": "KJFK"})[0], 200)
        self.assertEqual(self.device.config["prompt"], "Kennedy tower.")

    def test_a_tower_outside_the_feed_list_gets_no_station_names(self):
        self.assertEqual(self.post("/api/live/feeds/nyc-liveatc/tower", {"icao": "KLGA"})[0], 200)
        self.assertNotIn("prompt", self.device.config)

    def test_only_the_device_feed_can_be_tuned_and_only_to_known_towers(self):
        self.assertEqual(self.post("/api/live/feeds/nyc-liveatc/tower", {"icao": "ZZZZ"})[0], 400)
        self.assertEqual(self.post("/api/live/feeds/stream/tower", {"icao": "KBOS"})[0], 409)
        self.assertEqual(self.post("/api/live/feeds/missing/tower", {"icao": "KBOS"})[0], 404)
        self.assertEqual(self.post("/api/live/feeds/nyc-liveatc/tower", {"icao": "KBOS"}, origin="http://evil.test")[0], 403)

    def test_only_a_few_tuned_areas_are_kept(self):
        for icao in ("KBOS", "KORD", "KATL", "KDEN", "KSFO", "KLAX"):
            self.assertEqual(self.post("/api/live/feeds/nyc-liveatc/tower", {"icao": icao})[0], 200)
        tuned = [region for region in self.server.aircraft if region.startswith("Around ")]
        self.assertEqual(tuned, ["Around KATL", "Around KDEN", "Around KSFO", "Around KLAX"])
        self.assertIn("New York area", self.server.aircraft)


class RequestLogTests(unittest.TestCase):
    def test_request_log_omits_query_strings(self):
        handler = DemoHandler.__new__(DemoHandler)
        handler.client_address = ("127.0.0.1", 0)
        handler.requestline = "GET /auth/callback?code=SECRETCODE&state=SECRETSTATE HTTP/1.1"
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            handler.log_request(200)
        logged = stderr.getvalue()
        self.assertIn("/auth/callback", logged)
        self.assertNotIn("SECRETCODE", logged)
        self.assertNotIn("SECRETSTATE", logged)


class DemoPortTests(unittest.TestCase):
    def test_demo_default_port_matches_the_frontend_proxy(self):
        from atc_input import demo
        vite = (Path(__file__).parents[1] / "web/vite.config.js").read_text()
        self.assertIn(f"|| {demo.DEFAULT_PORT})", vite)


if __name__ == "__main__":
    unittest.main()
