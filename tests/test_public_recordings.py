"""Recordings on the public (hosted) server. Synthetic tones and fake recognizers only."""

import json
import threading
from http.client import HTTPConnection

from atc_input.app import RecordingDemo
from atc_input.local_asr import Recognizer
from atc_input.web import PROCESS_PER_MINUTE, DemoServer, PublicPolicy
from intake_fixture import IntakeCase
from test_public import HOST, SITE, FakeFeed

MANIFEST = "04_splits/v0.1/development.jsonl"
SEGMENTS = [{"avg_logprob": -0.2, "no_speech_prob": 0.01}]


class PublicRecordingTests(IntakeCase):
    def setUp(self):
        super().setUp()
        self.build()
        self.calls = []
        self.gate = threading.Event()
        self.gate.set()

        def tuned(path):
            self.calls.append(("tuned", path))
            self.gate.wait(5)
            return {"text": "DAL 412 descend to 4,000 feet.", "segments": SEGMENTS}

        def base(path):
            self.calls.append(("base", path))
            return {"text": "to see a two seven", "segments": SEGMENTS}

        self.runs = self.root.parent / f"{self.root.name}-runs"
        self.demo = RecordingDemo(self.root, MANIFEST, Recognizer("uwb-ct2-int8", "m", "r", tuned),
                                  alternates={"base-ct2-int8": Recognizer("base-ct2-int8", "b", "r", base)},
                                  run_dir=self.runs / "recording-demo", remember=True)
        self.clip = self.demo.list_clips()[0]["clip_id"]
        policy = PublicPolicy(hosts=frozenset({HOST}), origins=frozenset({SITE}))
        self.feed = FakeFeed("kjfk-twr")
        self.server = DemoServer(("127.0.0.1", 0), self.demo, feeds=[self.feed], towers={}, public=policy)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def request(self, method, path, origin=SITE, ip="203.0.113.1"):
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        headers = {"Host": HOST, "CF-Connecting-IP": ip}
        if origin:
            headers["Origin"] = origin
        connection.request(method, path, headers=headers)
        response = connection.getresponse()
        self.addCleanup(connection.close)
        return response

    def process(self, model=None, **kwargs):
        query = f"?model={model}" if model else ""
        return self.request("POST", f"/api/clips/{self.clip}/process{query}", **kwargs)

    def test_recordings_list_and_play_with_noindex(self):
        listing = self.request("GET", "/api/clips")
        self.assertEqual(listing.status, 200)
        self.assertEqual(listing.getheader("X-Robots-Tag"), "noindex, nofollow")
        self.assertIn(self.clip, [row["clip_id"] for row in json.loads(listing.read())])
        audio = self.request("GET", f"/audio/{self.clip}")
        self.assertEqual(audio.status, 200)
        self.assertTrue(audio.read().startswith(b"RIFF"))
        self.assertEqual(json.loads(self.request("GET", "/api/health").read())["recordings"], len(self.demo.clips))

    def test_a_repeat_request_is_answered_from_memory_without_transcribing_again(self):
        first = self.process()
        self.assertEqual(first.status, 200)
        self.assertEqual(json.loads(first.read())["output_origin"], "fresh")
        again = json.loads(self.process().read())
        self.assertEqual(again["output_origin"], "cached")
        self.assertEqual(len(self.calls), 1)
        compared = json.loads(self.process("base-ct2-int8").read())
        self.assertEqual(compared["model"], "b")
        self.assertEqual(len(list((self.runs / "recording-demo").glob("*.json"))), 2)

    def test_prepare_all_processes_every_clip_once(self):
        self.demo.prepare_all(log=lambda message: None)
        self.assertEqual(len(self.calls), len(self.demo.clips))
        self.assertTrue(self.demo.remembered_result(self.clip))
        self.assertFalse(self.demo.remembered_result(self.clip, "base-ct2-int8"))

    def test_the_process_post_needs_the_site_origin_and_a_loaded_model(self):
        self.assertEqual(self.process(origin=None).status, 403)
        self.assertEqual(self.process(origin="https://elsewhere.example").status, 403)
        self.assertEqual(self.process("uwb-lora-fp16").status, 404)
        self.assertEqual(self.request("POST", "/api/clips/nope/process").status, 404)
        self.assertEqual(self.calls, [])

    def test_other_posts_and_private_routes_stay_closed(self):
        for path in ("/api/live/feeds/kjfk-twr/tower", f"/api/clips/{self.clip}/interpret", "/api/chatgpt/signout"):
            self.assertEqual(self.request("POST", path).status, 405, path)
        for path in ("/api/chatgpt/status", "/auth/chatgpt/start", "/"):
            self.assertEqual(self.request("GET", path).status, 404, path)

    def test_live_replay_is_refused_for_a_feed_without_audio_delivery(self):
        self.feed.clip = lambda day, run: self.fail("must not look up the clip")
        response = self.request("GET", f"/api/live/clips/kjfk-twr/2026-12-11/{'a' * 32}.wav")
        self.assertEqual(response.status, 404)

    def test_a_second_job_is_told_the_server_is_busy(self):
        self.gate.clear()
        results = []
        worker = threading.Thread(target=lambda: results.append(self.process(ip="203.0.113.2").status))
        worker.start()
        for _ in range(100):
            if self.calls:
                break
            threading.Event().wait(0.02)
        busy = self.process("base-ct2-int8", ip="203.0.113.3")
        self.assertEqual(busy.status, 429)
        self.assertIn("Busy", json.loads(busy.read())["error"])
        self.gate.set()
        worker.join(5)
        self.assertEqual(results, [200])

    def test_one_visitor_is_limited_per_minute(self):
        for _ in range(PROCESS_PER_MINUTE):
            self.assertEqual(self.process().status, 200)
        self.assertEqual(self.process().status, 429)
        self.assertEqual(self.process(ip="203.0.113.99").status, 200)

    def test_preflight_answers_only_the_site(self):
        allowed = self.request("OPTIONS", f"/api/clips/{self.clip}/process")
        self.assertEqual(allowed.status, 204)
        self.assertEqual(allowed.getheader("Access-Control-Allow-Origin"), SITE)
        self.assertEqual(allowed.getheader("Access-Control-Allow-Methods"), "POST")
        self.assertEqual(self.request("OPTIONS", "/api/clips", origin="https://elsewhere.example").status, 403)
