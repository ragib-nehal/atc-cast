"""Check that this Mac can run the demo, and say exactly what to fix when it cannot.

Run with `./scripts/dev doctor`. Every check prints ok, warn, or FAIL. The exit
status is non-zero only when a FAIL would stop the demo.
"""

import argparse
import platform
import shutil
import socket
import subprocess
import sys
from pathlib import Path

from atc_contracts import load_manifest, resolve_file, sha256_file

from .local_asr import RECOGNIZERS, override_problem

FAILS: list[str] = []


def report(level: str, message: str) -> None:
    print(f"{level:5} {message}", flush=True)
    if level == "FAIL":
        FAILS.append(message)


def check_python() -> None:
    if platform.machine() != "arm64":
        report("FAIL", f"Python runs as {platform.machine()}; MLX needs native arm64. Set ATC_DEMO_PYTHON to an arm64 Python.")
        return
    try:
        import mlx.core as mx
        import mlx_whisper  # noqa: F401
    except ImportError:
        report("FAIL", f"{sys.executable} lacks mlx-whisper. Run: {sys.executable} -m pip install -e '.[local-asr]'")
        return
    report("ok", f"Python {platform.python_version()} arm64 with MLX on {mx.default_device()}")


def check_models(root: Path, selected: str, model_dir: Path | None = None) -> None:
    if model_dir is not None:
        problem = override_problem(root, selected, model_dir)
        report("FAIL" if problem else "ok", problem or f"Model {selected}: ATC_DEMO_MODEL_DIR {model_dir} verified")
    for name, entry in RECOGNIZERS.items():
        folder = root / "05_model_cache" / entry["dir"]
        missing = [f for f in entry["files"] if not (folder / f).is_file()]
        level_missing = "FAIL" if name == selected else "warn"
        if missing:
            report(level_missing, f"Model {name}: missing {', '.join(missing)} in {folder}")
            continue
        changed = [f for f, digest in entry["files"].items() if sha256_file(folder / f) != digest]
        if changed:
            report(level_missing, f"Model {name}: checksum differs for {', '.join(changed)}")
        else:
            report("ok", f"Model {name}{' (selected)' if name == selected else ''}: files verified")


def check_data(root: Path, manifest: str, clips: list[str]) -> None:
    try:
        rows = {r["clip_id"]: r for r in load_manifest(resolve_file(root, manifest), root,
                                                     allowed_splits={"development", "demo"})}
    except (OSError, ValueError) as error:
        report("FAIL", f"Manifest {manifest}: {error}")
        return
    wanted = clips or list(rows)[:3]
    bad = [c for c in wanted if c not in rows or sha256_file(resolve_file(root, rows[c]["audio_relpath"])) != rows[c]["sha256"]]
    if bad:
        report("FAIL", f"Demo clips missing or changed: {', '.join(bad)}")
    else:
        report("ok", f"Manifest {manifest}: {len(wanted)} demo clips verified")


def check_optional(root: Path) -> None:
    report("ok" if shutil.which("ffmpeg") else "FAIL", "ffmpeg on PATH" if shutil.which("ffmpeg")
           else "ffmpeg not found; install it with `brew install ffmpeg`")
    report("ok" if shutil.which("swiftc") else "warn",
           "swiftc found; device feeds use the native capture helper" if shutil.which("swiftc")
           else "swiftc not found; device feeds fall back to ffmpeg capture, which drops audio (xcode-select --install)")
    feeds = root / "00_governance" / "live_feeds.json"
    if feeds.is_file():
        from .live_stream import load_feeds
        try:
            listed = load_feeds(root, feeds)
            report("ok", f"Live feeds: {', '.join(f['id'] + ' (' + f['kind'] + ')' for f in listed)}")
        except (OSError, ValueError) as error:
            report("FAIL", f"Live feed list is invalid: {error}")
    else:
        report("warn", "No live feed list; the Live tab offers only the simulated channel")
    standing = root / "01_source_downloads" / "vrs_standing_data"
    report("ok" if standing.is_dir() else "warn",
           "Route reference data present" if standing.is_dir() else "No route reference data; flight cards show the flown track only")


def check_ports(port: int) -> None:
    with socket.socket() as probe:
        busy = probe.connect_ex(("127.0.0.1", port)) == 0
    report("warn" if busy else "ok", f"Port {port} is {'already in use (a demo may be running)' if busy else 'free'}")


def check_frontend(repo: Path) -> None:
    app = repo / "web"
    node = shutil.which("node")
    if not node:
        report("FAIL", "Node is not installed; ATCCast needs Node 20.19+ or 22.12+")
        return
    version = subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip()
    major, minor = (int(x) for x in version.lstrip("v").split(".")[:2])
    ok = (major == 20 and minor >= 19) or (major == 22 and minor >= 12) or major >= 23
    report("ok" if ok else "FAIL", f"Node {version}" + ("" if ok else " is too old for Vite 7"))
    report("ok" if (app / "node_modules").is_dir() else "FAIL",
           "ATCCast dependencies installed" if (app / "node_modules").is_dir()
           else f"Run `npm ci` in {app}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--model", default="base-4bit")
    parser.add_argument("--clips", default="")
    parser.add_argument("--port", type=int, default=8770)
    parser.add_argument("--model-dir", type=Path, help="The demo's ATC_DEMO_MODEL_DIR override, if any")
    args = parser.parse_args()
    root = args.data_root.resolve()
    if not root.is_dir():
        report("FAIL", f"ATC_DATA_ROOT {root} does not exist")
    else:
        check_python()
        check_models(root, args.model, args.model_dir)
        check_data(root, args.manifest, args.clips.split())
        check_optional(root)
        check_ports(args.port)
        check_frontend(Path(__file__).resolve().parents[2])
    print("\nReady for the demo." if not FAILS else f"\n{len(FAILS)} problem(s) to fix before the demo.")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
