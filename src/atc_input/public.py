"""Serve approved live feeds and recordings to the hosted ATCCast site (public mode).

    python -m atc_input.public --data-root /data --feeds /data/00_governance/public_feeds.json \\
        --run-root /runs --allow-host api.atccast.app --allow-origin https://atccast.app \\
        [--manifest app/development.jsonl]

The data root holds the permission records, the model cache (05_model_cache) and, with
--manifest, the approved recordings, as on a team machine. Every feed must be approved by feed
id for server transcription and transcript delivery (see live_stream.public_approval). Live
clips and run records stay under --run-root; a live clip is served back only for a feed
approved for audio delivery. Live runs are deleted after --retain-days.
"""

import argparse
import os
import re
import shutil
import threading
import time
from datetime import date, datetime, time as clock_time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .app import RecordingDemo
from .flight import StandingData
from .live import REGION_BOXES, OpenSkyFeed, tower_box
from .live_stream import LiveFeed, load_feeds
from .local_asr import RECOGNIZERS, load_named_recognizer
from .remote_asr import JobBroker, broker_first
from .web import DemoServer, PublicPolicy, load_towers

DAY = re.compile(r"\d{4}-\d{2}-\d{2}")


def parse_hours(text: str | None) -> tuple[clock_time, clock_time] | None:
    """'08:00-20:00' → (08:00, 20:00); empty or 'always' → None (always on air)."""
    if not text or text == "always":
        return None
    match = re.fullmatch(r"(\d{2}):(\d{2})-(\d{2}):(\d{2})", text)
    if not match:
        raise ValueError("Write hours as HH:MM-HH:MM, for example 08:00-20:00")
    start, end = clock_time(int(match[1]), int(match[2])), clock_time(int(match[3]), int(match[4]))
    if start == end:
        raise ValueError("On-air hours must not start and end at the same time")
    return start, end


def prune_runs(run_root: Path, keep_days: int, today: date) -> list[Path]:
    """Delete <run_root>/<feed>/<YYYY-MM-DD> folders older than keep_days. Nothing else is touched."""
    removed = []
    if not run_root.is_dir():
        return removed
    cutoff = today - timedelta(days=keep_days)
    root = run_root.resolve()
    for feed_dir in root.iterdir():
        if not feed_dir.is_dir() or feed_dir.is_symlink():
            continue
        for day_dir in feed_dir.iterdir():
            if not (DAY.fullmatch(day_dir.name) and day_dir.is_dir()) or day_dir.is_symlink():
                continue
            try:
                day = date.fromisoformat(day_dir.name)
            except ValueError:
                continue
            if day < cutoff and day_dir.resolve().parent == feed_dir:
                shutil.rmtree(day_dir)
                removed.append(day_dir)
    return removed


def feed_box(config: dict, towers: dict[str, dict]) -> tuple | None:
    """The OpenSky box for a feed's area: a named region, else a box around its tower."""
    if config["region"] in REGION_BOXES:
        return REGION_BOXES[config["region"]]
    tower = towers.get(str(config.get("airport") or "").upper())
    return tower_box(*tower["position"]) if tower else None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--feeds", type=Path, required=True, help="Private public-feed list (JSON)")
    parser.add_argument("--run-root", type=Path, required=True, help="Where live clips and records are kept (private)")
    parser.add_argument("--model", default="us-atc-v3-ct2-int8",
                        help=f"Recognizer for feeds that do not name one ({', '.join(sorted(RECOGNIZERS))})")
    parser.add_argument("--manifest", help="Recordings manifest, relative to the data root (omit for Live only)")
    parser.add_argument("--recordings-model", default="uwb-ct2-int8", help="Recognizer for the recordings")
    parser.add_argument("--compare-model", default="base-ct2-int8",
                        help="Second recognizer listeners may compare against ('' for none)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8770)
    parser.add_argument("--allow-host", action="append", required=True,
                        help="Host header the server answers (the tunnel hostname); repeat for more")
    parser.add_argument("--allow-origin", action="append", default=[],
                        help="Browser origin allowed by CORS (the hosted site); repeat for more")
    parser.add_argument("--max-active", type=int, default=2, help="Most feeds running at once")
    parser.add_argument("--sse-total", type=int, default=200)
    parser.add_argument("--sse-per-ip", type=int, default=4)
    parser.add_argument("--audio-total", type=int, default=20,
                        help="Most listeners of rebroadcast audio at once (about 256 kbit/s each)")
    parser.add_argument("--hours", default="08:00-00:00",
                        help="When Live can be started, HH:MM-HH:MM (00:00 is midnight), or 'always'")
    parser.add_argument("--tz", default="America/New_York")
    parser.add_argument("--retain-days", type=int, default=7)
    parser.add_argument("--opensky", action="store_true", help="Poll OpenSky for aircraft near each feed")
    parser.add_argument("--standing-data", type=Path, help="Virtual Radar Server standing-data checkout")
    args = parser.parse_args()
    try:
        if args.max_active < 1 or args.retain_days < 1:
            raise ValueError("--max-active and --retain-days must be at least 1")
        try:
            tz = ZoneInfo(args.tz)
        except ZoneInfoNotFoundError as error:
            raise ValueError(f"Unknown time zone {args.tz!r}") from error
        policy = PublicPolicy(hosts=frozenset(args.allow_host), origins=frozenset(args.allow_origin),
                              max_active=args.max_active, sse_total=args.sse_total, sse_per_ip=args.sse_per_ip, audio_total=args.audio_total,
                              hours=parse_hours(args.hours), tz=tz)
        root = args.data_root.resolve(strict=True)
        args.run_root.mkdir(mode=0o700, parents=True, exist_ok=True)
        lock = threading.Lock()  # One transcription at a time across feeds.
        # Optional team GPU worker: it asks for clips over HTTPS; without it, the local model transcribes.
        worker_token = os.environ.get("ATC_ASR_WORKER_TOKEN", "").strip()
        broker = JobBroker(worker_token) if worker_token else None

        def load(name: str):
            recognizer = load_named_recognizer(root, name)
            print(f"Model {name} loaded" + (" (GPU worker first)" if broker else ""), flush=True)
            return broker_first(recognizer, broker) if broker else recognizer

        recognizers = {}
        feeds = []
        for config in load_feeds(root, args.feeds, public=True):
            name = config.get("model") or args.model
            if name not in recognizers:
                recognizers[name] = load(name)
            feeds.append(LiveFeed(config, args.run_root, recognizers[name], lock))
            print(f"Feed {config['id']} approved for a {config['audience']} audience", flush=True)
        if not feeds:
            raise ValueError("The feed list is empty")
        demo = None
        if args.manifest:
            for name in filter(None, (args.recordings_model, args.compare_model)):
                if name not in recognizers:
                    recognizers[name] = load(name)
            alternates = {args.compare_model: recognizers[args.compare_model]} if args.compare_model else {}
            demo = RecordingDemo(root, args.manifest, recognizers[args.recordings_model], alternates=alternates,
                                 run_dir=args.run_root / "recording-demo", remember=True)
            demo.inference_lock = lock  # Recordings and live feeds share the processor.
            threading.Thread(target=demo.prepare_all, name="prepare", daemon=True).start()
        towers = load_towers()
        boxes, aircraft = {}, {}
        for feed in feeds:
            box = feed_box(feed.config, towers)
            if box:
                boxes[feed.config["region"]] = box
        if args.opensky:
            credentials = os.environ.get("OPENSKY_CLIENT_ID"), os.environ.get("OPENSKY_CLIENT_SECRET")
            aircraft = {region: OpenSkyFeed(region, *credentials, box=box) for region, box in boxes.items()}
        standing = StandingData(args.standing_data) if args.standing_data and args.standing_data.is_dir() else None

        def prune_daily() -> None:
            while True:
                for path in prune_runs(args.run_root, args.retain_days, datetime.now(tz).date()):
                    print(f"Removed old runs: {path}", flush=True)
                time.sleep(6 * 3600)

        threading.Thread(target=prune_daily, name="prune", daemon=True).start()
        with DemoServer((args.host, args.port), demo, aircraft, standing, feeds, towers=towers,
                        public=policy, asr_broker=broker) as server:
            server.boxes.update(boxes)
            print(f"Public ATCCast service on {args.host}:{server.server_port} for {', '.join(sorted(policy.hosts))}",
                  flush=True)
            server.serve_forever()
    except (OSError, ValueError) as error:
        parser.exit(2, f"Public service could not start: {error}\n")
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
