"""Serve the recorded-ATC demo on the local machine."""

import argparse
import os
import time
from pathlib import Path

from .app import RecordingDemo
from .local_asr import RECOGNIZERS, load_named_recognizer
from .flight import StandingData
from .live import REGION_BOXES, OpenSkyFeed
from .live_stream import LiveFeed, load_feeds
from .web import DemoHandler, DemoServer

__all__ = ["DemoHandler", "DemoServer", "RecordingDemo", "main"]

# The frontend's Vite proxy forwards to this port (vite.config.js, ATC_RECORDING_PORT || 8770).
DEFAULT_PORT = 8770


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--manifest", required=True, help="Development or demo manifest relative to ATC_DATA_ROOT")
    parser.add_argument("--model", default="base-4bit", choices=sorted(RECOGNIZERS),
                        help="Registered recognizer to load from 05_model_cache (default: base-4bit)")
    parser.add_argument("--model-dir", type=Path, help="Override the registered model's directory")
    parser.add_argument("--compare-model", choices=sorted(RECOGNIZERS),
                        help="Also load this recognizer so listeners can compare it on the same clip")
    parser.add_argument("--no-warmup", action="store_true", help="Skip the warm-up transcription at startup")
    parser.add_argument("--clip-id", action="append", help="Limit the app to specific clip IDs, in this order")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--opensky", action="store_true",
                        help="Show live OpenSky aircraft positions for the recordings' region (external request)")
    parser.add_argument("--live-feeds", type=Path,
                        help="Private live-feed list; defaults to 00_governance/live_feeds.json in the data root")
    parser.add_argument("--standing-data", type=Path,
                        help="Local Virtual Radar Server standing-data checkout for routes and airframes; "
                             "defaults to 01_source_downloads/vrs_standing_data in the data root when present")
    args = parser.parse_args()
    try:
        recognize = load_named_recognizer(args.data_root, args.model, args.model_dir)
        alternates = {}
        if args.compare_model and args.compare_model != args.model:
            alternates[args.compare_model] = load_named_recognizer(args.data_root, args.compare_model)
        demo = RecordingDemo(args.data_root, args.manifest, recognize, args.clip_id, alternates)
        if not args.no_warmup:
            # The first MLX call compiles kernels; do it before an audience presses a button.
            started = time.perf_counter()
            demo.warm_up()
            print(f"Model {args.model} ready in {time.perf_counter() - started:.1f} s", flush=True)
        aircraft = {}
        positions_factory = None
        feeds_path = args.live_feeds or args.data_root / "00_governance" / "live_feeds.json"
        feeds = []
        if feeds_path.is_file():
            run_root = demo.run_dir.parent / "live"
            feeds = []
            for feed in load_feeds(demo.root, feeds_path):
                # A feed may name its recognizer, e.g. the untuned model for US English feeds.
                try:
                    recognize = demo.recognizer(feed.get("model"))
                except KeyError:
                    try:  # Load a registered recognizer the feed names (checksums verified on load).
                        demo.alternates[feed["model"]] = load_named_recognizer(args.data_root, feed["model"])
                        recognize = demo.alternates[feed["model"]]
                        print(f"Feed {feed['id']}: loaded model {feed['model']}", flush=True)
                    except (KeyError, OSError, ValueError) as error:
                        print(f"Feed {feed['id']}: model {feed['model']!r} unavailable ({error}); using {args.model}", flush=True)
                        recognize = demo.recognize
                # The server matches heard callsigns against the feed's current area (it follows tower tuning).
                feeds.append(LiveFeed(feed, run_root, recognize, demo.inference_lock))
        if args.opensky:
            regions = {row["context"].split(";")[0].strip() for row in demo.clips.values()}
            regions |= {feed.config["region"] for feed in feeds}
            credentials = os.environ.get("OPENSKY_CLIENT_ID"), os.environ.get("OPENSKY_CLIENT_SECRET")
            aircraft = {region: OpenSkyFeed(region, *credentials) for region in regions if region in REGION_BOXES}

            def positions_factory(region, box):
                return OpenSkyFeed(region, *credentials, box=box)
        standing_dir = args.standing_data or args.data_root / "01_source_downloads" / "vrs_standing_data"
        standing = StandingData(standing_dir) if standing_dir.is_dir() else None
        with DemoServer(("127.0.0.1", args.port), demo, aircraft, standing, feeds,
                        positions_factory=positions_factory) as server:
            print(f"http://127.0.0.1:{server.server_port}", flush=True)
            server.serve_forever()
    except (OSError, ValueError) as error:
        parser.exit(2, f"Demo could not start: {error}\n")
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
