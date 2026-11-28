"""Serve the recorded-ATC demo on the local machine."""

import argparse
import os
from pathlib import Path

from .app import RecordingDemo
from .local_asr import DEMO_FILES, load_local_recognizer
from .flight import StandingData
from .live import REGION_BOXES, OpenSkyFeed
from .live_stream import LiveFeed, load_feeds
from .web import DemoHandler, DemoServer

__all__ = ["DemoHandler", "DemoServer", "RecordingDemo", "main"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--manifest", required=True, help="Development or demo manifest relative to ATC_DATA_ROOT")
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--clip-id", action="append", help="Limit the app to specific clip IDs, in this order")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--opensky", action="store_true",
                        help="Show live OpenSky aircraft positions for the recordings' region (external request)")
    parser.add_argument("--live-feeds", type=Path,
                        help="Private live-feed list; defaults to 00_governance/live_feeds.json in the data root")
    parser.add_argument("--standing-data", type=Path,
                        help="Local Virtual Radar Server standing-data checkout for routes and airframes; "
                             "defaults to 01_source_downloads/vrs_standing_data in the data root when present")
    args = parser.parse_args()
    try:
        recognize = load_local_recognizer(args.model_dir, DEMO_FILES)
        demo = RecordingDemo(args.data_root, args.manifest, recognize, args.clip_id)
        feeds_path = args.live_feeds or args.data_root / "00_governance" / "live_feeds.json"
        feeds = []
        if feeds_path.is_file():
            run_root = demo.run_dir.parent / "live"
            feeds = [LiveFeed(feed, run_root, demo.recognize, demo.inference_lock)
                     for feed in load_feeds(demo.root, feeds_path)]
        aircraft = {}
        if args.opensky:
            regions = {row["context"].split(";")[0].strip() for row in demo.clips.values()}
            regions |= {feed.config["region"] for feed in feeds}
            credentials = os.environ.get("OPENSKY_CLIENT_ID"), os.environ.get("OPENSKY_CLIENT_SECRET")
            aircraft = {region: OpenSkyFeed(region, *credentials) for region in regions if region in REGION_BOXES}
        standing_dir = args.standing_data or args.data_root / "01_source_downloads" / "vrs_standing_data"
        standing = StandingData(standing_dir) if standing_dir.is_dir() else None
        with DemoServer(("127.0.0.1", args.port), demo, aircraft, standing, feeds) as server:
            print(f"http://127.0.0.1:{server.server_port}", flush=True)
            server.serve_forever()
    except (OSError, ValueError) as error:
        parser.exit(2, f"Demo could not start: {error}\n")
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
