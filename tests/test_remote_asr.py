"""The GPU worker path: the API's job broker, the worker routes, and the local fallback.

Fake recognizers and a local server only; no model is loaded and nothing leaves the machine.
"""

import json
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path
import tempfile

from atc_input.local_asr import Recognizer
from atc_input.remote_asr import BrokerFirst, JobBroker, broker_first, run_job, work
from atc_input.web import DemoServer, PublicPolicy

TOKEN = "t" * 40
HOST = "api.example.test"


def local(audio, prompt=None, decoding=None):
    return {"text": "local text", "segments": [], "language": "en"}


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class BrokerTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.audio = Path(self.temp.name) / "clip.wav"
        self.audio.write_bytes(b"RIFFdataWAVE")
        self.logs = []

    def test_without_a_worker_the_local_model_transcribes_at_once(self):
        broker = JobBroker(TOKEN)
        raw = BrokerFirst("m", local, broker, log=self.logs.append)(self.audio)
        self.assertEqual((raw["text"], raw["backend"]), ("local text", "local"))
        self.assertTrue(broker.jobs.empty(), "no job is queued when no worker is present")

    def test_a_present_worker_transcribes_and_the_record_names_it(self):
        broker = JobBroker(TOKEN)
        broker.last_poll, broker.models = broker.clock(), frozenset({"m"})

        def worker():
            job = broker.next(timeout=5)
            self.assertEqual(job["prompt"], "JBU594")
            self.assertEqual(job["decoding"]["temperature"], [0.0, 0.2])
            raw = run_job({"m": lambda path, prompt, decoding: {"text": Path(path).read_bytes().decode()[:4],
                                                                  "segments": [], "decoding": decoding}}, job)
            broker.complete(job["id"], raw)

        threading.Thread(target=worker, daemon=True).start()
        raw = BrokerFirst("m", local, broker, log=self.logs.append)(self.audio, "JBU594", {"temperature": (0.0, 0.2)})
        self.assertEqual((raw["text"], raw["backend"]), ("RIFF", "remote"))
        self.assertEqual(raw["decoding"]["temperature"], (0.0, 0.2), "the worker restores the tuple")

    def test_a_late_worker_loses_the_clip_to_the_local_model(self):
        broker = JobBroker(TOKEN, wait_s=0.05)
        broker.last_poll, broker.models = broker.clock(), frozenset({"m"})
        raw = BrokerFirst("m", local, broker, log=self.logs.append)(self.audio)
        self.assertEqual(raw["backend"], "local")
        job = broker.next(timeout=0.2)
        self.assertIsNone(job, "a clip the local model took is not handed to the worker")

    def test_a_worker_that_stopped_asking_is_not_waited_for(self):
        clock = Clock()
        broker = JobBroker(TOKEN, fresh_s=45, clock=clock)
        broker.last_poll = clock()
        clock.now += 46
        self.assertFalse(broker.present())

    def test_a_clip_for_a_model_the_worker_lacks_stays_local(self):
        broker = JobBroker(TOKEN)
        broker.last_poll, broker.models = broker.clock(), frozenset({"us-atc"})
        raw = BrokerFirst("uwb", local, broker, log=self.logs.append)(self.audio)
        self.assertEqual(raw["backend"], "local")
        self.assertTrue(broker.jobs.empty(), "the worker is never sent a model it does not have")

    def test_a_short_token_is_refused(self):
        with self.assertRaises(ValueError):
            JobBroker("short")

    def test_broker_first_keeps_the_recognizer_identity(self):
        recognizer = Recognizer("us-atc-v3-ct2-int8", "whisper-x", "rev-1", local, "label")
        wrapped = broker_first(recognizer, JobBroker(TOKEN))
        self.assertEqual((wrapped.name, wrapped.model, wrapped.revision), ("us-atc-v3-ct2-int8", "whisper-x", "rev-1"))


class WorkerRouteTest(unittest.TestCase):
    def setUp(self):
        self.broker = JobBroker(TOKEN, wait_s=5)
        policy = PublicPolicy(hosts=frozenset({HOST}), origins=frozenset({"https://site.test"}))
        self.server = DemoServer(("127.0.0.1", 0), None, feeds=[], towers={}, public=policy, asr_broker=self.broker)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.audio = Path(self.temp.name) / "clip.wav"
        self.audio.write_bytes(b"RIFFdataWAVE")

    def request(self, method, path, token=TOKEN, body=None, host=HOST):
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        self.addCleanup(connection.close)
        headers = {"Host": host}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if body is not None:
            headers["Content-Type"] = "application/json"
        connection.request(method, path, body=body, headers=headers)
        return connection.getresponse()

    def test_without_the_token_the_worker_routes_do_not_exist(self):
        self.assertEqual(self.request("GET", "/api/asr/next", token=None).status, 404)
        self.assertEqual(self.request("GET", "/api/asr/next", token="w" * 40).status, 404)
        self.assertEqual(self.request("GET", "/api/asr/next", host="127.0.0.1").status, 403)
        self.assertEqual(self.request("POST", f"/api/asr/result/{'a' * 32}", token=None, body="{}").status, 404)

    def test_a_worker_takes_a_clip_and_returns_its_transcript_over_http(self):
        result = {}

        def ask():
            result["raw"] = BrokerFirst("m", local, self.broker, log=lambda m: None)(self.audio, "DAL1")

        self.broker.last_poll, self.broker.models = self.broker.clock(), frozenset({"m"})
        asker = threading.Thread(target=ask)
        asker.start()
        response = self.request("GET", "/api/asr/next")
        self.assertEqual(response.status, 200)
        job = json.loads(response.read())
        self.assertEqual((job["model"], job["prompt"]), ("m", "DAL1"))
        answer = json.dumps({"text": "cleared to land", "segments": []})
        self.assertEqual(self.request("POST", f"/api/asr/result/{job['id']}", body=answer).status, 200)
        asker.join(5)
        self.assertEqual((result["raw"]["text"], result["raw"]["backend"]), ("cleared to land", "remote"))

    def test_an_answer_for_an_unknown_clip_is_gone(self):
        answer = json.dumps({"text": "x", "segments": []})
        self.assertEqual(self.request("POST", f"/api/asr/result/{'b' * 32}", body=answer).status, 410)

    def test_the_worker_loop_runs_against_the_api(self):
        self.broker.last_poll, self.broker.models = self.broker.clock(), frozenset({"m"})
        stop = threading.Event()
        recognizers = {"m": lambda path, prompt, decoding: {"text": "runway two two", "segments": []}}

        def opener(request, timeout):
            from urllib.request import urlopen
            request.full_url = request.full_url.replace("https://api", f"http://127.0.0.1:{self.server.server_port}")
            request.add_header("Host", HOST)
            return urlopen(request, timeout=timeout)

        threading.Thread(target=work, args=("https://api", TOKEN, recognizers, opener, lambda m: None, stop),
                         daemon=True).start()
        raw = BrokerFirst("m", local, self.broker, log=lambda m: None)(self.audio)
        stop.set()
        self.assertEqual((raw["text"], raw["backend"]), ("runway two two", "remote"))


if __name__ == "__main__":
    unittest.main()
