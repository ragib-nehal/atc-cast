"""Compare registered app recognizers on the reserved app clips, in the app's own MLX runtime.

    .venv/bin/python scripts/compare_app_models.py --data-root "$ATC_DATA_ROOT" \
        --manifest 04_splits/uwb-v0.1/development.jsonl --models base-4bit uwb-lora-fp16 --out report.json

The clips are the 32 reserved recording groups listed in
data/manifests/releases/uwb-v0.1.json, which training excluded. Corpus
transcripts are read here for evaluation only; the app never reads them.
Field rules follow scripts/compare_validation_fields.py on the validation
branch, with a dependency-free normalizer that turns spoken digits into numbers.
This is a qualitative development check on 32 clips, not a locked evaluation.
"""

import argparse
import json
import re
import statistics
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from atc_contracts import load_manifest, resolve_file  # noqa: E402
from atc_input.explain import explain  # noqa: E402
from atc_input.local_asr import RECOGNIZERS, load_named_recognizer  # noqa: E402

DIGITS = {w: str(i) for i, w in enumerate("zero one two three four five six seven eight nine".split())}
DIGITS.update({"niner": "9", "fife": "5", "fower": "4", "tree": "3"})
ALTITUDE = re.compile(
    r"\b(?P<action>climb|descend|maintain)(?: and maintain)?(?: to)? "
    r"(?:(?:flight level|fl) (?P<flight_level>\d{1,3})(?! \d)|(?P<feet>\d{1,5}) (?:feet|ft))\b"
)
HEADING = re.compile(r"\b(?:(?:turn )?(?P<direction>left|right)(?: to)? |(?P<fly>fly) )?heading (?P<heading>\d{1,3})\b(?! \d)")


def normalize(text: str) -> str:
    """Lowercase words; spoken digit runs become one number, and thousand or hundred scale it."""
    text = text.lower().replace(",", "")
    text = re.sub(r"(?<=[a-z])(?=\d)|(?<=\d)(?=[a-z])", " ", text)
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    out: list[str] = []
    spoken_run = False
    for word in text.split():
        if word in DIGITS:
            if spoken_run:
                out[-1] += DIGITS[word]
            else:
                out.append(DIGITS[word])
            spoken_run = True
            continue
        if word in {"thousand", "hundred"} and out and out[-1].isdigit():
            out[-1] = str(int(out[-1]) * (1000 if word == "thousand" else 100))
        elif word == "fl":
            out += ["flight", "level"]
        else:
            out.append(word)
        spoken_run = False
    return " ".join(out)


def command(text: str) -> dict:
    text = normalize(text)
    found = [(k, m) for k, p in (("altitude", ALTITUDE), ("heading", HEADING)) for m in p.finditer(text)]
    if len(found) != 1:
        return {}
    kind, match = found[0]
    f = match.groupdict()
    if kind == "heading":
        return {"kind": kind, "target": int(f["heading"]), "direction": f["direction"]}
    unit = "flight_level" if f["flight_level"] else "feet"
    return {"kind": kind, "target": int(f[unit]), "unit": unit}


def edits(ref: list[str], hyp: list[str]) -> int:
    row = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        prev, row[0] = row[0], i
        for j, h in enumerate(hyp, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (r != h))
    return row[-1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--models", nargs="+", default=list(RECOGNIZERS))
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    root = args.data_root.resolve()
    reserved = json.loads((REPO / "data/manifests/releases/uwb-v0.1.json").read_text())["reserved_clips"]
    rows = {r["clip_id"]: r for r in load_manifest(resolve_file(root, args.manifest), root,
                                                   allowed_splits={"development", "demo"})}
    references = {}
    for line in (root / "03_annotations/uwb-v0.1/development.jsonl").read_text().splitlines():
        item = json.loads(line)
        references[item["clip_id"]] = item["transcript_reference"]
    clips = [c for c in reserved if c in rows and c in references]
    audio_seconds = sum(float(rows[c]["duration_s"]) for c in clips)

    report = {"clips": len(clips), "audio_seconds": round(audio_seconds, 1), "models": {}}
    for name in args.models:
        started = time.perf_counter()
        recognize = load_named_recognizer(root, name)
        recognize(resolve_file(root, rows[clips[0]]["audio_relpath"]))  # Warm up: load and compile.
        warm = time.perf_counter() - started
        words = errors = 0
        timings, statuses, fields = [], {}, {"eligible": 0, "target": 0, "all": 0}
        outputs = {}
        for clip in clips:
            path = resolve_file(root, rows[clip]["audio_relpath"])
            began = time.perf_counter()
            raw = recognize(path)
            timings.append(time.perf_counter() - began)
            text = raw["text"]
            outputs[clip] = text
            ref = normalize(references[clip]).split()
            words += len(ref)
            errors += edits(ref, normalize(text).split())
            status = explain(text, rows[clip]["speaker_role"], raw.get("segments", []))["status"]
            statuses[status] = statuses.get(status, 0) + 1
            truth = command(references[clip])
            if truth and rows[clip]["speaker_role"] == "controller":
                got = command(text)
                fields["eligible"] += 1
                fields["target"] += got.get("kind") == truth["kind"] and got.get("target") == truth["target"]
                fields["all"] += got == truth
        report["models"][name] = {
            "label": RECOGNIZERS[name]["label"],
            "load_and_warm_s": round(warm, 1),
            "wer": round(errors / words, 4), "reference_words": words,
            "seconds_per_clip": {"median": round(statistics.median(timings), 3), "max": round(max(timings), 3)},
            "real_time_factor": round(sum(timings) / audio_seconds, 3),
            "app_status": statuses, "command_fields": fields,
        }
        print(name, json.dumps(report["models"][name]), flush=True)
        report["models"][name]["transcripts"] = outputs
        del recognize
    if args.out:
        args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
