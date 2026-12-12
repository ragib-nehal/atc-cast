"""Put the pinned Recordings replay into the hosted site's build (web/dist).

The hosted Recordings page plays a saved replay: data/clips.json plus
audio/<clip_id>.wav, made by python -m atc_release.replay. Audio never goes into
Git, so the replay is published as one zip in the team's Hugging Face dataset and
pinned by data/manifests/releases/recordings-replay.json (repository, commit,
path, SHA-256). The Site workflow runs this before deploying:

    python -m atc_release.site_replay --dist web/dist

It downloads the zip at the pinned commit, checks its checksum, checks every
file against clips.json and the replay schema, and only then copies the files
into the build. Any mismatch stops the deploy. A lock file whose revision is
still null means nothing has been published yet: the build is left unchanged.
Standard library only, so the workflow needs no install.
"""

import argparse
import hashlib
import io
import json
import os
import re
import sys
import urllib.request
import zipfile
from pathlib import Path

from atc_contracts import REPO_ROOT
from atc_contracts.schema import errors, load

LOCK = REPO_ROOT / "data/manifests/releases/recordings-replay.json"
LOCK_FIELDS = {"schema_version", "repository", "repo_type", "revision", "path", "sha256", "audience", "note"}
AUDIENCES = {"team", "permitted_viewers", "public"}
AUDIO = re.compile(r"audio/([A-Za-z0-9_-]+)\.wav")
COMMIT = re.compile(r"[0-9a-f]{40}")
SHA256 = re.compile(r"[0-9a-f]{64}")
MAX_BYTES = 200 * 1024 * 1024


def read_lock(path: Path) -> dict | None:
    """The pinned replay, or None while nothing has been published."""
    lock = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(lock, dict) or set(lock) != LOCK_FIELDS or lock["schema_version"] != 1:
        raise ValueError(f"{path.name}: fields differ from the documented lock file")
    if lock["revision"] is None:
        return None
    if lock["repo_type"] != "dataset" or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", lock["repository"]):
        raise ValueError(f"{path.name}: repository must be a Hugging Face dataset name")
    if not COMMIT.fullmatch(str(lock["revision"])):
        raise ValueError(f"{path.name}: revision must be a full 40-character commit, not a branch")
    if not re.fullmatch(r"[A-Za-z0-9_./-]+\.zip", str(lock["path"])) or ".." in lock["path"]:
        raise ValueError(f"{path.name}: path must name a zip inside the dataset")
    if not SHA256.fullmatch(str(lock["sha256"])):
        raise ValueError(f"{path.name}: sha256 must be 64 lowercase hex characters")
    if lock["audience"] not in AUDIENCES:
        raise ValueError(f"{path.name}: unknown audience {lock['audience']!r}")
    return lock


def download(lock: dict, token: str | None = None) -> bytes:
    url = (f"https://huggingface.co/datasets/{lock['repository']}/resolve/{lock['revision']}/{lock['path']}")
    request = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"} if token else {})
    with urllib.request.urlopen(request, timeout=120) as response:
        body = response.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES:
        raise ValueError("the replay zip is larger than expected")
    return body


def read_replay(body: bytes, sha256: str) -> dict[str, bytes]:
    """Check the zip against its pin and its own catalog; return {served path: bytes}."""
    if hashlib.sha256(body).hexdigest() != sha256:
        raise ValueError("the replay zip's checksum differs from the lock file")
    files: dict[str, bytes] = {}
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            name = info.filename
            if name != "data/clips.json" and not AUDIO.fullmatch(name):
                raise ValueError(f"the replay zip holds {name}, which is not allowed in the site")
            files[name] = archive.read(info)
    if "data/clips.json" not in files:
        raise ValueError("the replay zip has no data/clips.json")
    catalog = json.loads(files["data/clips.json"])
    problems = errors(catalog, load("replay_catalog.schema.json"))
    if problems:
        raise ValueError(f"clips.json does not match replay_catalog.schema.json: {'; '.join(problems[:3])}")
    referenced = set()
    for clip in catalog["clips"]:
        audio = files.get(clip["audio_url"])
        if audio is None:
            raise ValueError(f"{clip['clip_id']}: {clip['audio_url']} is missing")
        if audio[:4] != b"RIFF" or audio[8:12] != b"WAVE":
            raise ValueError(f"{clip['clip_id']}: {clip['audio_url']} is not a WAV file")
        if hashlib.sha256(audio).hexdigest() != clip["audio_sha256"]:
            raise ValueError(f"{clip['clip_id']}: {clip['audio_url']} checksum differs from clips.json")
        referenced.add(clip["audio_url"])
    extra = sorted(name for name in files if name.startswith("audio/") and name not in referenced)
    if extra:
        raise ValueError(f"{extra[0]} is not referenced by clips.json")
    return files


def install(files: dict[str, bytes], dist: Path) -> None:
    dist = dist.resolve(strict=True)
    if not (dist / "index.html").is_file():
        raise ValueError(f"{dist} is not a site build; run npm run build first")
    for name in files:
        if (dist / name).exists():
            raise ValueError(f"the site build already has {name}")
    for name, contents in sorted(files.items()):
        target = dist / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(contents)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m atc_release.site_replay", description=__doc__.splitlines()[0])
    parser.add_argument("--dist", type=Path, required=True, help="the site build, e.g. web/dist")
    parser.add_argument("--lock", type=Path, default=LOCK)
    parser.add_argument("--zip", type=Path, help="use this local zip instead of downloading (for checking a release)")
    args = parser.parse_args(argv)
    try:
        lock = read_lock(args.lock)
        if lock is None:
            print("No Recordings replay is pinned yet; the site deploys without saved recordings.")
            return 0
        body = args.zip.read_bytes() if args.zip else download(lock, os.environ.get("HF_TOKEN") or None)
        files = read_replay(body, lock["sha256"])
        install(files, args.dist)
    except (ValueError, OSError, zipfile.BadZipFile, json.JSONDecodeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    clips = json.loads(files["data/clips.json"])["clips"]
    print(json.dumps({"revision": lock["revision"], "clips": len(clips),
                      "with_comparison": sum("comparison" in clip for clip in clips)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
