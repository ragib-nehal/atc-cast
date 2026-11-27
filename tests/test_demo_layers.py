import subprocess
import sys
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "src"


class DemoLayerTests(unittest.TestCase):
    def test_application_layer_loads_without_the_web_server(self):
        loaded = subprocess.run(
            [sys.executable, "-c", "import sys, atc_input.app; print(sorted(sys.modules))"],
            capture_output=True, text=True, check=True, env={"PYTHONPATH": str(SOURCE)},
        ).stdout
        for name in ("'http.server'", "'atc_input.web'", "'atc_input.demo'", "'atc_data"):
            self.assertNotIn(name, loaded)
