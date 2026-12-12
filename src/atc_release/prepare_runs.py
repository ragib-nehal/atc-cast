"""Transcribe every clip with a model and a comparison model, and draft the release review.

    python -m atc_release.prepare_runs --data-root "$ATC_DATA_ROOT" \\
        --manifest 02_working/exports/uwb-v0.1/app/development.jsonl \\
        --model uwb-ct2-int8 --compare-model base-ct2-int8 --audience public \\
        --draft "$ATC_DATA_ROOT/00_governance/releases/replay-review.draft.json"

Speech recognition runs on this computer; no external API is called. Each run is
saved under 06_pipeline_runs/recording-demo/ exactly as the local demo saves it.
The draft lists both runs per clip for the chosen audience, with no airport
mappings. It is not a review until a person fills in reviewed_by, each
source's attribution and licence URL and, for a public audience, each clip's
public_clearance (python -m atc_release.replay refuses it until then), checks
the runs, and saves it under its final name.
"""

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from atc_input.app import RecordingDemo
from atc_input.local_asr import RECOGNIZERS, load_named_recognizer

from .replay import AUDIENCES


def prepare(demo: RecordingDemo, compare: str, audience: str = "public", log=print) -> dict:
    """Run both models on every clip; return the draft review."""
    main_model = compare_model = None
    clips, sources = [], {}
    for clip_id, row in demo.clips.items():
        tuned = demo.process(clip_id)
        untuned = demo.process(clip_id, compare)
        main_model = main_model or (tuned["model"], tuned["model_revision"])
        compare_model = compare_model or (untuned["model"], untuned["model_revision"])
        log(f"{clip_id}: {tuned['status']} / untuned {untuned['status']}")
        sources.setdefault(row["source_id"], {"attribution": "", "license_url": ""})
        clips.append({"clip_id": clip_id, "run_id": tuned["run_id"], "compare_run_id": untuned["run_id"],
                      "airport_id": None, "airport_ident": None, "airport_evidence": None,
                      "public_clearance": None})
    if not clips:
        raise ValueError("The manifest has no development or demo clips")
    return {
        "schema_version": 1, "audience": audience, "reviewed_by": "", "reviewed_at": date.today().isoformat(),
        "model": main_model[0], "model_revision": main_model[1],
        "compare_model": compare_model[0], "compare_model_revision": compare_model[1],
        "sources": sources, "clips": clips,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m atc_release.prepare_runs", description=__doc__.splitlines()[0])
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--manifest", required=True, help="development or demo manifest, relative to the data root")
    parser.add_argument("--model", required=True, choices=sorted(RECOGNIZERS), help="the model the page shows first")
    parser.add_argument("--compare-model", required=True, choices=sorted(RECOGNIZERS),
                        help="the model listeners can compare with")
    parser.add_argument("--audience", choices=sorted(AUDIENCES), default="public",
                        help="who the replay is released to (default: public, the December 12 decision)")
    parser.add_argument("--draft", type=Path, required=True, help="where to write the draft review (a new file)")
    args = parser.parse_args(argv)
    try:
        if args.model == args.compare_model:
            raise ValueError("--model and --compare-model must differ")
        if args.draft.exists():
            raise ValueError(f"{args.draft} already exists")
        recognize = load_named_recognizer(args.data_root, args.model)
        alternates = {args.compare_model: load_named_recognizer(args.data_root, args.compare_model)}
        demo = RecordingDemo(args.data_root, args.manifest, recognize, alternates=alternates)
        draft = prepare(demo, args.compare_model, args.audience)
        args.draft.parent.mkdir(parents=True, exist_ok=True)
        args.draft.write_text(json.dumps(draft, indent=2) + "\n", encoding="utf-8")
    except (ValueError, OSError, RuntimeError, KeyError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(f"Draft review for {len(draft['clips'])} clips: {args.draft}")
    print(f"Runs saved in {demo.run_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
