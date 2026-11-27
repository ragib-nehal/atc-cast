"""Serve the recorded-ATC demo on the local machine."""

import argparse
from pathlib import Path

from .app import RecordingDemo
from .local_asr import DEMO_FILES, load_local_recognizer
from .web import DemoHandler, DemoServer

__all__ = ["DemoHandler", "DemoServer", "RecordingDemo", "main"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--manifest", required=True, help="Development or demo manifest relative to ATC_DATA_ROOT")
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--clip-id", action="append", help="Limit the app to specific clip IDs, in this order")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    try:
        recognize = load_local_recognizer(args.model_dir, DEMO_FILES)
        demo = RecordingDemo(args.data_root, args.manifest, recognize, args.clip_id)
        with DemoServer(("127.0.0.1", args.port), demo) as server:
            print(f"http://127.0.0.1:{server.server_port}", flush=True)
            server.serve_forever()
    except (OSError, ValueError) as error:
        parser.exit(2, f"Demo could not start: {error}\n")
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
