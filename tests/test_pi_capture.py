"""The Pi capture tuner: one sink, browser and recording per tower, shared, capped, stopped when idle.

Fake processes only; nothing is played or recorded.
"""

import importlib.util
import json
import queue
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

TUNER = Path(__file__).resolve().parents[1] / "tools" / "pi_capture" / "tuner.py"
spec = importlib.util.spec_from_file_location("tuner", TUNER)
tuner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tuner)

PAGES = {"kjfk-twr": "https://www.liveatc.net/hlisten.php?mount=kjfk_twr&icao=kjfk",
         "klga-twr": "https://www.liveatc.net/hlisten.php?mount=klga_twr&icao=klga",
         "kewr-twr": "https://www.liveatc.net/hlisten.php?mount=kewr_twr&icao=kewr"}


class FakeProcess:
    def __init__(self, args, env=None, **kwargs):
        self.args, self.env, self.running = args, env, True

    def poll(self):
        return None if self.running else 0

    def terminate(self):
        self.running = False

    def wait(self, timeout=None):
        return 0

    def kill(self):
        self.running = False


class FakeRecorder:
    def __init__(self, source):
        self.source, self.listeners, self.idle_since, self.level, self.process = source, set(), None, 0.0, None

    def join(self):
        inbox = queue.Queue()
        self.listeners.add(inbox)
        self.idle_since = None
        return inbox

    def leave(self, inbox):
        self.listeners.discard(inbox)
        if not self.listeners:
            self.idle_since = 0.0


class TunerTests(unittest.TestCase):
    def setUp(self):
        self.commands, self.browsers, self.now = [], [], 0.0
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        def run(command, **kwargs):
            self.commands.append(command)
            return SimpleNamespace(stdout=f"{len(self.commands)}\n")

        def popen(args, **kwargs):
            self.browsers.append(FakeProcess(args, **kwargs))
            return self.browsers[-1]

        self.tuner = tuner.Tuner(PAGES, max_active=2, run=run, popen=popen, recorder=FakeRecorder,
                                 clock=lambda: self.now, profiles=Path(temp.name))

    def test_a_tower_gets_its_own_sink_and_browser_and_listeners_share_them(self):
        tower, first = self.tuner.join("kjfk-twr")
        same, second = self.tuner.join("kjfk-twr")
        self.assertIs(tower, same)
        self.assertEqual(len(self.browsers), 1)
        self.assertIn("sink_name=feed_kjfk_twr", self.commands[0])
        self.assertEqual(self.browsers[0].env["PULSE_SINK"], "feed_kjfk_twr")
        self.assertEqual(self.browsers[0].args[-1], PAGES["kjfk-twr"])
        self.assertEqual(tower.recorder.source, "feed_kjfk_twr.monitor")
        self.assertEqual(len(tower.recorder.listeners), 2)

    def test_past_the_cap_a_new_tower_is_refused_but_unknown_ones_never_start(self):
        self.tuner.join("kjfk-twr")
        self.tuner.join("klga-twr")
        with self.assertRaises(OverflowError):
            self.tuner.join("kewr-twr")
        with self.assertRaises(KeyError):
            self.tuner.join("kbos-twr")
        self.assertEqual(len(self.browsers), 2)

    def test_an_idle_tower_is_torn_down_after_a_minute(self):
        tower, inbox = self.tuner.join("kjfk-twr")
        self.tuner.leave(tower, inbox)
        self.now = 30.0
        self.assertEqual(self.tuner.reap(), [])
        self.now = 61.0
        self.assertEqual(self.tuner.reap(), ["kjfk-twr"])
        self.assertFalse(self.browsers[0].running)
        self.assertEqual(self.commands[-1], ["pactl", "unload-module", "1"])
        self.tuner.join("klga-twr")
        self.tuner.join("kewr-twr")  # The freed slot can be used.

    def test_pages_must_be_liveatc(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "pages.json"
            path.write_text(json.dumps({"kjfk-twr": {"page": "https://example.com/jfk"}}))
            with self.assertRaises(ValueError):
                tuner.load_pages(path)
            path.write_text(json.dumps({"kjfk-twr": {"page": PAGES["kjfk-twr"]}}))
            self.assertEqual(tuner.load_pages(path), {"kjfk-twr": PAGES["kjfk-twr"]})


if __name__ == "__main__":
    unittest.main()
