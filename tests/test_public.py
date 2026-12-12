"""Public (hosted) server mode, per-feed approval, run retention and the CTranslate2 recognizer.

Fake feeds, fake models and temporary folders only; no audio is captured and no model is measured.
"""

import json
import queue
import tempfile
import threading
import unittest
from datetime import date, datetime, time, timezone
from http.client import HTTPConnection
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from atc_contracts import sha256_file
from atc_input import local_asr
from atc_input.live_stream import load_feeds
from atc_input.public import parse_hours, prune_runs
from atc_input.web import DemoServer, PublicPolicy

HOST = "api.example.test"
SITE = "https://atccast.example.test"


class FakeFeed:
    """Stands in for LiveFeed: state, subscribe and describe, without ffmpeg."""

    def __init__(self, feed_id: str, state: str = "stopped", rebroadcast: bool = False):
        self.id, self.state = feed_id, state
        self.config = {"id": feed_id, "region": "New York area", "source": "http://capture:8790/x.wav",
                       "rebroadcast": rebroadcast}
        self.recognize = SimpleNamespace(name="us-atc-v3-ct2-int8", model="m", revision="r", label="US ATC")
        self.subscribers = 0

    def describe(self) -> dict:
        return {"id": self.id, "name": self.id, "kind": "live", "airport": "KJFK", "airports": ["KJFK"],
                "region": "New York area", "phraseology": "faa", "credit": "LiveATC.net", "state": self.state}

    def subscribe(self) -> queue.Queue:
        self.state, self.subscribers = "on", self.subscribers + 1
        inbox = queue.Queue()
        inbox.put({"type": "status", "feed": self.id, "state": "on"})
        return inbox

    def unsubscribe(self, inbox) -> None:
        self.subscribers -= 1


class PublicServerCase(unittest.TestCase):
    def start(self, feeds, **policy):
        policy = PublicPolicy(hosts=frozenset({HOST}), origins=frozenset({SITE}), **policy)
        self.server = DemoServer(("127.0.0.1", 0), None, feeds=feeds, towers={}, public=policy)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def request(self, method, path, host=HOST, origin=None, ip=None):
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        headers = {"Host": host}
        if origin:
            headers["Origin"] = origin
        if ip:
            headers["CF-Connecting-IP"] = ip
        connection.request(method, path, headers=headers)
        response = connection.getresponse()
        self.addCleanup(connection.close)
        return response

    def events(self, response) -> list[dict]:
        return [json.loads(line[6:]) for line in response.read().decode().splitlines() if line.startswith("data: ")]


class PublicRouteTests(PublicServerCase):
    def setUp(self):
        self.start([FakeFeed("kjfk-twr")])

    def test_only_the_configured_host_is_answered(self):
        self.assertEqual(self.request("GET", "/api/health", host="127.0.0.1").status, 403)
        response = self.request("GET", "/api/health")
        self.assertEqual(response.status, 200)
        self.assertEqual(json.loads(response.read())["public"], True)

    def test_recordings_audio_sign_in_and_saved_clips_are_not_served(self):
        for path in ("/", "/api/clips", "/audio/clip1", "/api/chatgpt/status", "/auth/chatgpt/start",
                     f"/api/live/clips/kjfk-twr/2026-12-11/{'a' * 32}.wav", "/api/live/feeds/kjfk-twr/pcm"):
            self.assertEqual(self.request("GET", path).status, 404, path)

    def test_every_post_is_refused(self):
        for path in ("/api/live/feeds/kjfk-twr/tower", "/api/clips/clip1/process", "/api/chatgpt/signout"):
            response = self.request("POST", path)
            self.assertEqual(response.status, 405, path)
            self.assertEqual(response.getheader("Allow"), "GET")

    def test_cors_is_sent_only_to_the_hosted_site(self):
        allowed = self.request("GET", "/api/live/feeds", origin=SITE)
        self.assertEqual(allowed.getheader("Access-Control-Allow-Origin"), SITE)
        other = self.request("GET", "/api/live/feeds", origin="https://elsewhere.example")
        self.assertIsNone(other.getheader("Access-Control-Allow-Origin"))

    def test_the_feed_list_has_no_simulated_recordings_channel(self):
        listing = json.loads(self.request("GET", "/api/live/feeds").read())
        self.assertEqual([feed["id"] for feed in listing], ["kjfk-twr"])

    def test_model_info_names_the_feeds_recognizer(self):
        self.assertEqual(json.loads(self.request("GET", "/api/model").read())["name"], "us-atc-v3-ct2-int8")


class FeedCapTests(PublicServerCase):
    def test_a_new_tower_waits_while_the_cap_is_reached_and_a_running_one_takes_viewers(self):
        running, idle = FakeFeed("kjfk-twr", state="on"), FakeFeed("klga-twr")
        self.start([running, idle], max_active=1)
        busy = self.events(self.request("GET", "/api/live/events?feed=klga-twr"))
        self.assertEqual(busy, [{"type": "status", "feed": "klga-twr", "state": "busy", "live_now": ["kjfk-twr"],
                                 "detail": "The most towers we run at once are live now."}])
        self.assertEqual(idle.state, "stopped")
        joined = self.request("GET", "/api/live/events?feed=kjfk-twr")
        self.assertEqual(joined.status, 200)
        self.assertEqual(joined.fp.readline(), b"event: status\n")
        self.assertIn(b'"state": "on"', joined.fp.readline())

    def test_one_visitor_cannot_hold_more_than_their_share_of_streams(self):
        self.start([FakeFeed("kjfk-twr")], sse_per_ip=1)
        first = self.request("GET", "/api/live/events?feed=kjfk-twr", ip="203.0.113.5")
        first.fp.readline()
        self.assertEqual(self.request("GET", "/api/live/events?feed=kjfk-twr", ip="203.0.113.5").status, 429)
        self.assertEqual(self.request("GET", "/api/live/events?feed=kjfk-twr", ip="203.0.113.6").status, 200)

    def test_outside_on_air_hours_the_feed_is_not_started(self):
        feed = FakeFeed("kjfk-twr")
        night = datetime(2026, 12, 11, 3, 0, tzinfo=timezone.utc)  # 22:00 in New York
        self.start([feed], hours=(time(8), time(20)), tz=ZoneInfo("America/New_York"), now=lambda: night)
        events = self.events(self.request("GET", "/api/live/events?feed=kjfk-twr"))
        self.assertEqual(events[0]["state"], "off_air")
        self.assertIn("08:00 to 20:00 America/New_York", events[0]["detail"])
        self.assertEqual(feed.subscribers, 0)

    def test_audio_only_for_a_feed_approved_for_rebroadcast_that_is_already_running(self):
        approved = FakeFeed("kjfk-twr", rebroadcast=True)
        self.start([approved], audio_total=1)
        self.assertEqual(self.request("GET", "/api/live/feeds/kjfk-twr/pcm").status, 409)
        approved.state = "on"
        chunks = queue.Queue()
        chunks.put(b"\x01\x00" * 8)
        approved.listen_pcm = lambda: chunks
        listening = self.request("GET", "/api/live/feeds/kjfk-twr/pcm", origin=SITE)
        self.assertEqual(listening.status, 200)
        self.assertEqual(listening.getheader("Access-Control-Allow-Origin"), SITE)
        self.assertEqual(listening.fp.read(16), b"\x01\x00" * 8)
        # The listener cap protects the server's upload; the transcript keeps working.
        self.assertEqual(self.request("GET", "/api/live/feeds/kjfk-twr/pcm", ip="203.0.113.9").status, 429)


class HoursTests(unittest.TestCase):
    def test_hours_parse_and_always_means_no_limit(self):
        self.assertEqual(parse_hours("08:00-20:00"), (time(8), time(20)))
        self.assertIsNone(parse_hours("always"))
        for bad in ("8-20", "08:00-08:00"):
            with self.assertRaises(ValueError):
                parse_hours(bad)

    def test_overnight_hours_wrap_midnight(self):
        policy = PublicPolicy(hosts=frozenset(), hours=(time(22), time(2)),
                              now=lambda: datetime(2026, 12, 11, 23, 30, tzinfo=timezone.utc))
        self.assertTrue(policy.on_air())

    def test_hours_until_midnight_cover_the_rest_of_the_day(self):
        hours = parse_hours("08:00-00:00")
        for hour, minute, expected in ((0, 0, False), (7, 59, False), (8, 0, True), (20, 0, True), (23, 59, True)):
            at = datetime(2026, 12, 12, hour, minute, tzinfo=timezone.utc)
            policy = PublicPolicy(hosts=frozenset(), hours=hours, now=lambda at=at: at)
            self.assertEqual(policy.on_air(), expected, f"{hour:02d}:{minute:02d}")


class PublicApprovalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "00_governance/permissions").mkdir(parents=True)
        self.feeds = self.root / "feeds.json"

    def write(self, record: dict, **feed) -> None:
        (self.root / "00_governance/permissions/liveatc.json").write_text(json.dumps(record))
        self.feeds.write_text(json.dumps([{
            "id": "kjfk-twr", "kind": "live", "name": "JFK Tower", "airport": "KJFK", "source": "http://capture/x.wav",
            "region": "New York area", "phraseology": "faa", "credit": "LiveATC.net",
            "permission": "00_governance/permissions/liveatc.json", **feed}]))

    GRANT = {"feeds": ["kjfk-twr"], "audience": "team", "server_transcription": "approved",
             "transcript_delivery": "approved"}

    def test_a_feed_approved_by_id_loads(self):
        self.write(self.GRANT)
        feed = load_feeds(self.root, self.feeds, public=True)[0]
        self.assertEqual((feed["rebroadcast"], feed["audience"]), (False, "team"))

    def test_a_feed_the_record_does_not_list_or_approve_is_refused(self):
        for record in ({**self.GRANT, "feeds": ["klga-twr"]}, {**self.GRANT, "transcript_delivery": "pending"},
                       {k: v for k, v in self.GRANT.items() if k != "server_transcription"},
                       {k: v for k, v in self.GRANT.items() if k != "audience"}, {**self.GRANT, "audience": "anyone"}):
            self.write(record)
            with self.assertRaises(ValueError):
                load_feeds(self.root, self.feeds, public=True)

    def test_rebroadcast_needs_its_own_approval(self):
        self.write(self.GRANT, rebroadcast=True)
        with self.assertRaisesRegex(ValueError, "audio_delivery"):
            load_feeds(self.root, self.feeds, public=True)
        self.write({**self.GRANT, "audio_delivery": "approved"}, rebroadcast=True)
        self.assertTrue(load_feeds(self.root, self.feeds, public=True)[0]["rebroadcast"])

    def test_the_deploy_examples_load_as_the_five_demo_towers(self):
        repo = Path(__file__).resolve().parents[1]
        feeds = json.loads((repo / "deploy/public_feeds.example.json").read_text())
        pages = json.loads((repo / "deploy/pages.example.json").read_text())
        ids = [feed["id"] for feed in feeds]
        self.assertEqual(ids, ["kjfk-twr", "katl-twr", "kord-twr", "klax-twr", "ksfo-twr"])
        self.assertEqual(sorted(pages), sorted(ids))
        record = feeds[0]["permission"]
        (self.root / record).parent.mkdir(parents=True, exist_ok=True)
        (self.root / record).write_text(json.dumps({**self.GRANT, "feeds": ids, "audio_delivery": "approved"}))
        self.feeds.write_text(json.dumps(feeds))
        loaded = load_feeds(self.root, self.feeds, public=True)
        self.assertEqual([feed["airport"] for feed in loaded], ["KJFK", "KATL", "KORD", "KLAX", "KSFO"])
        self.assertTrue(all(feed["rebroadcast"] and feed["audience"] == "team" for feed in loaded))

    def test_device_feeds_and_foreign_listen_links_are_refused(self):
        self.write(self.GRANT, source="device:BlackHole 2ch")
        with self.assertRaises(ValueError):
            load_feeds(self.root, self.feeds, public=True)
        self.write(self.GRANT, listen_url="https://example.com/jfk")
        with self.assertRaises(ValueError):
            load_feeds(self.root, self.feeds, public=True)

    def test_the_local_demo_still_accepts_a_plain_permission_file(self):
        (self.root / "00_governance/permissions/liveatc.json").write_text("written permission on file\n")
        self.feeds.write_text(json.dumps([{
            "id": "nyc", "kind": "live", "name": "NYC", "airport": None, "source": "device:BlackHole 2ch",
            "region": "New York area", "phraseology": "faa", "credit": "LiveATC.net",
            "permission": "00_governance/permissions/liveatc.json"}]))
        self.assertEqual(len(load_feeds(self.root, self.feeds)), 1)


class RetentionTests(unittest.TestCase):
    def test_only_old_day_folders_are_removed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ("kjfk-twr/2026-12-01", "kjfk-twr/2026-12-10", "kjfk-twr/notes", "klga-twr/2026-11-30"):
                (root / name).mkdir(parents=True)
            (root / "kjfk-twr/2026-12-01/a.json").write_text("{}")
            removed = prune_runs(root, 7, date(2026, 12, 11))
            self.assertEqual(sorted(p.name for p in removed), ["2026-11-30", "2026-12-01"])
            self.assertTrue((root / "kjfk-twr/2026-12-10").is_dir())
            self.assertTrue((root / "kjfk-twr/notes").is_dir())


class FakeWhisper:
    def __init__(self, path, device, compute_type):
        self.loaded = (path, device, compute_type)
        self.calls = []

    def transcribe(self, audio, **options):
        self.calls.append(options)
        segment = SimpleNamespace(id=0, start=0.0, end=2.0, text=" Delta 412, descend and maintain 4,000.",
                                  avg_logprob=-0.2, no_speech_prob=0.01, compression_ratio=1.1, temperature=0.0,
                                  tokens=[1, 2])
        return iter([segment]), SimpleNamespace(language="en")


class CTranslate2Tests(unittest.TestCase):
    def test_live_decoding_maps_to_greedy_faster_whisper_options(self):
        options = local_asr.ct2_options({**local_asr.LIVE_DECODING, "sample_len": 40}, "Kennedy Tower")
        self.assertEqual(options["temperature"], [0.0, 0.2, 0.4, 0.6])
        self.assertEqual(options["log_prob_threshold"], -1.0)
        self.assertEqual(options["max_new_tokens"], 40)
        self.assertEqual((options["beam_size"], options["best_of"], options["vad_filter"]), (1, 1, False))
        self.assertEqual(options["initial_prompt"], "Kennedy Tower")
        self.assertNotIn("fp16", options)
        with self.assertRaises(ValueError):
            local_asr.ct2_options({"beam_size": 5}, None)

    def test_the_recognizer_checks_files_and_returns_the_fields_explain_reads(self):
        with tempfile.TemporaryDirectory() as temp:
            model = Path(temp) / "model.bin"
            model.write_bytes(b"weights")
            made = []

            def factory(*args, **kwargs):
                made.append(FakeWhisper(*args, **kwargs))
                return made[-1]

            recognize = local_asr.load_ct2_recognizer(Path(temp), {"model.bin": sha256_file(model)}, factory=factory)
            result = recognize(Path(temp) / "clip.wav")
            self.assertEqual(result["text"], " Delta 412, descend and maintain 4,000.")
            self.assertEqual(result["segments"][0]["avg_logprob"], -0.2)
            self.assertEqual(result["segments"][0]["no_speech_prob"], 0.01)
            self.assertEqual(made[0].loaded[1:], ("cpu", "int8"))
            self.assertEqual(made[0].calls[0]["temperature"], 0.0)
            with self.assertRaisesRegex(ValueError, "checksum"):
                local_asr.load_ct2_recognizer(Path(temp), {"model.bin": "0" * 64}, factory=factory)

    def test_an_entry_without_pinned_files_refuses_to_load(self):
        local_asr.RECOGNIZERS["unpinned-test"] = {"backend": "ctranslate2", "label": "x", "model": "x",
                                                  "revision": "x", "dir": "x", "files": {}}
        self.addCleanup(local_asr.RECOGNIZERS.pop, "unpinned-test")
        with self.assertRaisesRegex(ValueError, "no pinned files"):
            local_asr.load_named_recognizer(Path("."), "unpinned-test")



class PartialsTests(unittest.TestCase):
    def test_a_feed_can_skip_running_transcripts_on_a_slow_cpu(self):
        from atc_input.live_stream import LiveFeed
        config = {"id": "kjfk-twr", "kind": "live", "source": "http://capture/x.wav", "partials": False}
        feed = LiveFeed(config, Path(tempfile.gettempdir()), lambda *a: {"text": ""}, threading.Lock())
        feed.last_partial = -1e9
        feed._on_audio(lambda: b"\x00" * 3200)
        self.assertTrue(feed.jobs.empty())
        feed.config["partials"] = True
        feed._on_audio(lambda: b"\x00" * 3200)
        self.assertEqual(feed.jobs.get_nowait()[0], "partial")


if __name__ == "__main__":
    unittest.main()
