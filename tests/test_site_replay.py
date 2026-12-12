"""The hosted site's Recordings replay: pinned, checked, and only then copied into the build. Synthetic files only."""

import contextlib
import hashlib
import io
import json
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path

from atc_contracts import REPO_ROOT
from atc_release.site_replay import LOCK, install, main, read_lock, read_replay
from test_release_bundle import SAMPLES, wav


def zipped(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, contents in files.items():
            archive.writestr(name, contents)
    return buffer.getvalue()


class SiteReplayTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.dist = self.tmp / "dist"
        self.dist.mkdir()
        (self.dist / "index.html").write_text("<!doctype html>")
        catalog = json.loads((SAMPLES / "clips.json").read_text())
        self.files = {}
        for seed, clip in enumerate(catalog["clips"], start=1):
            audio = wav(seed)
            clip["audio_sha256"] = hashlib.sha256(audio).hexdigest()
            self.files[clip["audio_url"]] = audio
        self.files["data/clips.json"] = json.dumps(catalog).encode()

    def lock(self, body: bytes, **changes) -> Path:
        lock = {"schema_version": 1, "repository": "team/recordings", "repo_type": "dataset",
                "revision": "a" * 40, "path": "replay/recordings-replay.zip",
                "sha256": hashlib.sha256(body).hexdigest(), "audience": "team", "note": "test"}
        lock.update(changes)
        path = self.tmp / "lock.json"
        path.write_text(json.dumps(lock))
        return path

    def run_main(self, body: bytes, lock: Path) -> tuple[int, str]:
        archive = self.tmp / "replay.zip"
        archive.write_bytes(body)
        stderr = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(stderr):
            code = main(["--dist", str(self.dist), "--lock", str(lock), "--zip", str(archive)])
        return code, stderr.getvalue()

    def test_installs_the_catalog_and_every_wav(self):
        body = zipped(self.files)
        code, stderr = self.run_main(body, self.lock(body))
        self.assertEqual((code, stderr), (0, ""))
        for name, contents in self.files.items():
            self.assertEqual((self.dist / name).read_bytes(), contents)

    def test_refuses_a_zip_that_differs_from_its_pin(self):
        body = zipped(self.files)
        code, stderr = self.run_main(body, self.lock(body, sha256="0" * 64))
        self.assertEqual(code, 1)
        self.assertIn("checksum differs from the lock file", stderr)
        self.assertFalse((self.dist / "data").exists())

    def test_refuses_extra_missing_or_altered_files(self):
        audio = next(name for name in self.files if name.startswith("audio/"))
        cases = {
            "not allowed": {**self.files, ".env": b"SECRET=1"},
            "not referenced": {**self.files, "audio/extra.wav": wav(99)},
            "is missing": {name: body for name, body in self.files.items() if name != audio},
            "checksum differs from clips.json": {**self.files, audio: wav(42)},
            "no data/clips.json": {name: body for name, body in self.files.items() if name != "data/clips.json"},
        }
        for message, files in cases.items():
            with self.subTest(message=message):
                body = zipped(files)
                with self.assertRaisesRegex(ValueError, message):
                    read_replay(body, hashlib.sha256(body).hexdigest())

    def test_refuses_a_catalog_that_breaks_the_schema(self):
        catalog = json.loads(self.files["data/clips.json"])
        uncertain = next(clip for clip in catalog["clips"] if clip["status"] == "uncertain")
        uncertain["explanation"] = "Invented explanation"
        body = zipped({**self.files, "data/clips.json": json.dumps(catalog).encode()})
        with self.assertRaisesRegex(ValueError, "replay_catalog.schema.json"):
            read_replay(body, hashlib.sha256(body).hexdigest())

    def test_never_overwrites_files_in_the_build(self):
        (self.dist / "data").mkdir()
        (self.dist / "data/clips.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "already has"):
            install(self.files, self.dist)
        self.assertEqual((self.dist / "data/clips.json").read_text(), "{}")

    def test_an_unpublished_lock_leaves_the_build_alone(self):
        body = zipped(self.files)
        code, _ = self.run_main(body, self.lock(body, revision=None, sha256=None))
        self.assertEqual(code, 0)
        self.assertEqual([p.name for p in self.dist.iterdir()], ["index.html"])

    def test_lock_needs_a_commit_and_a_safe_path(self):
        body = zipped(self.files)
        for changes in ({"revision": "main"}, {"path": "../secret.zip"}, {"repository": "https://x"},
                        {"audience": "everyone"}):
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    read_lock(self.lock(body, **changes))

    def test_the_committed_lock_is_valid(self):
        self.assertEqual(LOCK, REPO_ROOT / "data/manifests/releases/recordings-replay.json")
        lock = json.loads(LOCK.read_text())
        if lock["revision"] is None:
            self.assertIsNone(read_lock(LOCK))
        else:
            self.assertEqual(read_lock(LOCK)["revision"], lock["revision"])


if __name__ == "__main__":
    unittest.main()
