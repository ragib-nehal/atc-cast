"""Live feed engine: transmission detection, role rule, feed permissions, saved records. Synthetic audio only."""

import array
import json
import math
import tempfile
import subprocess
import threading
import time
import unittest
import wave
from pathlib import Path

from atc_input.live_stream import RATE, LiveFeed, Segmenter, load_feeds, phrasing_role


def pcm(seconds: float, amplitude: float, frequency: float = 440.0) -> bytes:
    count = int(RATE * seconds)
    return array.array("h", (int(amplitude * math.sin(2 * math.pi * frequency * i / RATE)) for i in range(count))).tobytes()


class SegmenterTests(unittest.TestCase):
    def run_segmenter(self, audio: bytes):
        starts, ends = [], []
        segmenter = Segmenter(starts.append, lambda heard: None, ends.append)
        segmenter.feed(audio)
        return starts, ends

    def test_a_transmission_between_quiet_stretches_is_one_segment(self):
        starts, ends = self.run_segmenter(pcm(1.0, 60) + pcm(1.5, 6000) + pcm(1.5, 60))
        self.assertEqual(len(starts), 1)
        self.assertEqual(len(ends), 1)
        seconds = len(ends[0]) / 2 / RATE
        self.assertGreater(seconds, 1.5)
        self.assertLess(seconds, 2.2)

    def test_short_noise_bursts_are_dropped(self):
        starts, ends = self.run_segmenter(pcm(1.0, 60) + pcm(0.15, 6000) + pcm(1.5, 60))
        self.assertEqual(ends, [None])

    def test_transmissions_split_on_a_feed_with_continuous_hiss(self):
        hiss = lambda seconds: pcm(seconds, 350, 3100)  # Like LiveATC through BlackHole: never silent.
        audio = hiss(6.0) + pcm(1.5, 6000) + hiss(0.8) + pcm(1.2, 5500) + hiss(0.8) + pcm(1.0, 6000) + hiss(2.0)
        _, ends = self.run_segmenter(audio)
        lengths = [round(len(end) / 2 / RATE, 1) for end in ends if end]
        self.assertEqual(len(lengths), 3, lengths)
        self.assertTrue(all(length < 2.5 for length in lengths), lengths)

    def test_pauses_inside_a_sentence_do_not_split_but_speaker_changes_do(self):
        hiss = lambda seconds: pcm(seconds, 350, 3100)
        one_speaker = hiss(6.0) + pcm(1.0, 6000) + hiss(0.25) + pcm(1.0, 6000) + hiss(1.5)
        self.assertEqual(len([e for e in self.run_segmenter(one_speaker)[1] if e]), 1)
        exchange = hiss(6.0) + pcm(1.0, 6000) + hiss(0.5) + pcm(1.0, 5000) + hiss(1.5)
        self.assertEqual(len([e for e in self.run_segmenter(exchange)[1] if e]), 2)

    def test_a_dropped_carrier_ends_a_transmission_even_when_the_reply_follows_at_once(self):
        silence = lambda seconds: b"\0" * int(RATE * seconds) * 2
        exchange = silence(1.0) + pcm(1.2, 6000) + silence(0.1) + pcm(1.2, 5000) + silence(1.0)
        self.assertEqual(len([e for e in self.run_segmenter(exchange)[1] if e]), 2)

    def test_a_stuck_carrier_is_cut(self):
        _, ends = self.run_segmenter(pcm(1.0, 60) + pcm(40.0, 6000))
        self.assertTrue(ends)
        self.assertLessEqual(len(ends[0]) / 2 / RATE, Segmenter.MAX_SECONDS + 0.1)

    def test_two_transmissions_stay_separate(self):
        _, ends = self.run_segmenter(pcm(1.0, 60) + pcm(1.0, 6000) + pcm(1.2, 60) + pcm(1.0, 5000) + pcm(1.2, 60))
        self.assertEqual(len([end for end in ends if end]), 2)


class RoleRuleTests(unittest.TestCase):
    def test_only_transmissions_that_open_with_a_callsign_count_as_the_controller(self):
        self.assertEqual(phrasing_role("Delta 412, descend and maintain 4,000.", "faa"), "controller")
        self.assertEqual(phrasing_role(" DAL412 turn left heading 270.", "faa"), "controller")
        self.assertEqual(phrasing_role("Descend and maintain 4,000, Delta 412.", "faa"), "unknown")
        self.assertEqual(phrasing_role("New York approach, Delta 412 with you.", "faa"), "unknown")
        self.assertEqual(phrasing_role("Delta 412 descend.", "icao"), "unknown")
        # The fine-tuned recognizer's spoken form also counts as opening with a callsign.
        self.assertEqual(phrasing_role("csa eight two seven descend to flight level one two zero", "icao"), "controller")
        self.assertEqual(phrasing_role("descend flight level one two zero csa eight two seven", "icao"), "unknown")


class FeedTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "00_governance/permissions").mkdir(parents=True)
        (self.root / "00_governance/permissions/ok.txt").write_text("permission evidence")
        (self.root / "standin.wav").write_bytes(b"RIFF")
        self.feed = {"id": "standin", "kind": "standin", "name": "Stand-in", "airport": None,
                     "source": "standin.wav", "region": "New York area", "phraseology": "faa",
                     "permission": "00_governance/permissions/ok.txt", "credit": "Synthetic"}

    def tearDown(self):
        self.temp.cleanup()

    def load(self, *feeds):
        config = self.root / "feeds.json"
        config.write_text(json.dumps(list(feeds)))
        return load_feeds(self.root, config)

    def test_feeds_need_permission_evidence_and_a_matching_kind(self):
        self.assertEqual(self.load(self.feed)[0]["source"], str((self.root / "standin.wav").resolve()))
        with self.assertRaises((OSError, ValueError)):
            self.load({**self.feed, "permission": "00_governance/permissions/missing.txt"})
        with self.assertRaises(ValueError):
            self.load({**self.feed, "kind": "live"})
        with self.assertRaises(ValueError):
            self.load({**self.feed, "source": "https://example.invalid/stream", "kind": "standin"})
        with self.assertRaises(ValueError):
            self.load({key: value for key, value in self.feed.items() if key != "credit"})

    def test_chatgpt_reading_of_a_feed_needs_a_known_kind_and_retained_basis(self):
        self.assertFalse(LiveFeed(self.load(self.feed)[0], self.root, lambda p: {}, threading.Lock()).chatgpt_allowed())
        with self.assertRaises((OSError, ValueError)):
            self.load({**self.feed, "external_processing": "chatgpt_transcript_text",
                       "external_processing_basis": "00_governance/permissions/missing.txt"})
        with self.assertRaises(ValueError):
            self.load({**self.feed, "external_processing": "anything", "external_processing_basis": self.feed["permission"]})
        opted = self.load({**self.feed, "external_processing": "chatgpt_transcript_text",
                           "external_processing_basis": self.feed["permission"]})[0]
        self.assertTrue(LiveFeed(opted, self.root, lambda p: {}, threading.Lock()).chatgpt_allowed())

    def test_a_transmission_is_saved_privately_with_its_raw_output(self):
        def recognize(path, prompt=None, decoding=None):
            with wave.open(str(path), "rb") as audio:
                self.assertEqual(audio.getframerate(), RATE)
            return {"text": "Delta 412, descend and maintain 4,000.",
                    "segments": [{"avg_logprob": -0.2, "no_speech_prob": 0.01}]}

        feed = LiveFeed(self.load(self.feed)[0], self.root / "06_pipeline_runs/live", recognize, threading.Lock())
        result = feed.transcribe(pcm(1.0, 6000))
        self.assertEqual(result["status"], "explained")
        self.assertEqual(result["output_origin"], "standin")
        self.assertEqual(result["role_source"], "phrasing_rule_unverified")
        self.assertEqual(result["callsign"]["designator"], "DAL412")
        day = result["created_at"][:10]
        clip = feed.clip(day, result["run_id"])
        record = json.loads(clip.with_suffix(".json").read_text())
        self.assertEqual(record["raw_asr"]["text"], result["transcript_raw"])
        self.assertEqual(clip.stat().st_mode & 0o777, 0o600)
        self.assertIsNone(feed.clip(day, "../" + result["run_id"]))


if __name__ == "__main__":
    unittest.main()


class NearbyMatchTests(unittest.TestCase):
    def feed(self, nearby):
        from atc_input.live_stream import LiveFeed
        feed = LiveFeed.__new__(LiveFeed)
        feed.context = lambda: nearby
        return feed

    def test_heard_callsigns_are_linked_exactly_and_near_misses_are_only_suggested(self):
        heading = {"speaker": "controller", "aircraft": "DAL185"}
        self.assertEqual(self.feed(["DAL185 ", "UAL9"])._match_nearby(heading)["on_map"], "DAL185")
        near = self.feed(["DAL1685", "DAL186", "AAL185"])._match_nearby(heading)
        self.assertIsNone(near["on_map"])
        self.assertEqual(near["possible"], ["DAL186"])
        self.assertEqual(near["aircraft"], "DAL185")  # The heard callsign is never replaced.


class CaptureHelperTests(unittest.TestCase):
    def test_the_native_helper_is_built_once_per_source_revision_or_skipped(self):
        from unittest import mock
        from atc_input.live_stream import capture_helper
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "capture.swift"
            source.write_text("print(1)\n")
            with mock.patch("shutil.which", return_value=None):
                self.assertIsNone(capture_helper(source, Path(temp) / "cache"))
            calls = []
            def build(argv, **kwargs):
                calls.append(argv)
                Path(argv[-1]).write_text("binary")
                return subprocess.CompletedProcess(argv, 0, "", "")
            with mock.patch("shutil.which", return_value="/usr/bin/swiftc"), mock.patch("subprocess.run", side_effect=build):
                first = capture_helper(source, Path(temp) / "cache")
                self.assertEqual(capture_helper(source, Path(temp) / "cache"), first)
            self.assertEqual(len(calls), 1)


class MonitorTests(unittest.TestCase):
    def test_a_frozen_player_never_blocks_the_capture(self):
        from unittest import mock
        from atc_input.live_stream import Monitor
        with tempfile.TemporaryDirectory() as temp:
            frozen = Path(temp) / "frozen-ffmpeg"
            frozen.write_text("#!/bin/sh\nsleep 30\n")  # Never reads its input, like a hung audio device.
            frozen.chmod(0o755)
            with mock.patch("atc_input.live_stream.audio_output", return_value=(0, "Test output")):
                player = Monitor(str(frozen), None)
                started = time.monotonic()
                for _ in range(2000):  # about 4 minutes of audio
                    player.feed(b"\0" * 4096)
                self.assertLess(time.monotonic() - started, 2.0)
                player.stop()


class FeedModelTests(unittest.TestCase):
    def test_a_feed_says_which_model_transcribes_it(self):
        def recognize(path, *prompt):
            return {"text": ""}
        recognize.name = "us-atc-v3-fp16"
        recognize.label = "Whisper large-v3-turbo + US ATC LoRA v3 (Eibner, MIT)"
        recognize.model = "whisper-large-v3-turbo-us-atc-v3-mlx-fp16"
        config = {"id": "dev", "kind": "live", "source": "device:BlackHole 2ch", "phraseology": "faa"}
        feed = LiveFeed(config, Path("/tmp"), recognize, threading.Lock(), ffmpeg="ffmpeg")
        self.assertEqual(feed.describe()["model"], {"name": "us-atc-v3-fp16", "label": recognize.label,
                                                    "model": "whisper-large-v3-turbo-us-atc-v3-mlx-fp16"})
        plain = LiveFeed({**config, "id": "plain"}, Path("/tmp"), lambda *a: {"text": ""}, threading.Lock(), ffmpeg="ffmpeg")
        self.assertEqual(plain.describe()["model"], {"name": None, "label": None, "model": None})


class MonitorTapTests(unittest.TestCase):
    def test_a_device_feed_plays_the_unleveled_audio_and_transcribes_the_leveled(self):
        from atc_input.live_stream import DEVICE_GAIN
        config = {"id": "dev", "kind": "live", "source": "device:BlackHole 2ch", "phraseology": "faa"}
        feed = LiveFeed(config, Path("/tmp"), lambda *a: {"text": ""}, threading.Lock(), ffmpeg="ffmpeg")
        feed.capture = Path("/bin/true")
        command = feed._command(5, monitor_fd=6)
        self.assertEqual(command[command.index("-af") + 1], DEVICE_GAIN)
        self.assertEqual(command.count("-af"), 1)
        self.assertLess(command.index("-af"), command.index("pipe:1"))
        self.assertEqual(command[-1], "pipe:6")
        self.assertNotIn("pipe:6", feed._command(5))


class ShortCallsignTests(unittest.TestCase):
    def feed(self):
        feed = LiveFeed.__new__(LiveFeed)
        feed.context = None
        return feed

    def test_a_shortened_callsign_resolves_only_against_one_heard_in_full(self):
        from atc_input.understand import direction, understand
        feed = self.feed()
        def heading(text):
            return feed._from_context(text, direction(understand(text, "unknown", "faa")))
        self.assertEqual(heading("Tower, Singapore 24 heavy, ILS 22 left.")["aircraft"], "SIA24")
        reply = heading("24 heavy, Kennedy Tower, number 2, runway 22 left, cleared to land.")
        self.assertEqual((reply["speaker"], reply["aircraft"], reply["from_context"]), ("controller", "SIA24", True))
        readback = heading("22 left, cleared to land, 24 heavy.")
        self.assertEqual((readback["speaker"], readback["aircraft"]), ("pilot", "SIA24"))
        self.assertIsNone(heading("1536, exit via hotel.")["aircraft"])  # Never heard in full.
