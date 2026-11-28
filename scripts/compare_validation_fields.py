"""Screen transcript pairs for exact fields on simple UWB controller commands."""

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from transformers.models.whisper.english_normalizer import EnglishTextNormalizer

ALTITUDE = re.compile(
    r"\b(?P<action>climb|descend|maintain)(?: and maintain)?(?: to)? "
    r"(?:(?:flight level|fl) (?P<flight_level>\d{1,3})(?! \d)|(?P<feet>\d{1,5}) (?:feet|ft))\b"
)
HEADING = re.compile(
    r"\b(?:(?:turn )?(?P<direction>left|right)(?: to)? |(?P<fly>fly) )?"
    r"heading (?P<heading>\d{1,3})\b(?! \d)"
)
CALLSIGN = re.compile(
    r"(?P<carrier>[a-z]+(?: [a-z]+){0,2}) (?P<digits>\d{1,4})(?: (?P<suffix>[a-z]))?$"
)
PHONETIC = {
    **dict(zip("alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima mike november "
               "oscar papa quebec romeo sierra tango uniform victor whiskey xray yankee zulu".split(),
               "abcdefghijklmnopqrstuvwxyz", strict=True)),
    "alfa": "a", "juliett": "j", "x ray": "x",
}
RADIO_DIGITS = {"niner": "nine", "fife": "five", "fower": "four"}


def command(text, normalize):
    text = re.sub(r"\b(?:niner|fife|fower)\b", lambda match: RADIO_DIGITS[match.group()], text.lower())
    text = normalize(text)
    matches = [(name, match) for name, pattern in (("altitude", ALTITUDE), ("heading", HEADING))
               for match in pattern.finditer(text)]
    if len(matches) != 1:
        return {}
    kind, match = matches[0]
    fields = match.groupdict()
    prefix = text[:match.start()].removesuffix("radar contact ").strip()
    for word, letter in PHONETIC.items():
        if prefix.endswith(" " + word):
            prefix = prefix[:-(len(word))] + letter
            break
    identity = CALLSIGN.fullmatch(prefix)
    callsign = tuple(identity.groups()) if identity else None
    if kind == "heading":
        target = int(fields["heading"])
        if not 1 <= target <= 360:
            return {}
        action = "turn" if fields["direction"] else fields["fly"]
        return {"kind": kind, "target": target, "unit": "degrees", "direction": fields["direction"],
                "action": action,
                "callsign_text": callsign}
    unit = "flight_level" if fields["flight_level"] else "feet"
    target = int(fields[unit])
    if not 0 < target <= (999 if unit == "flight_level" else 60000):
        return {}
    return {"kind": kind, "target": target, "unit": unit, "direction": None,
            "action": fields["action"], "callsign_text": callsign}


def read_rows(path):
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    by_id = {row["clip_id"]: row for row in rows}
    if len(rows) != len(by_id):
        raise ValueError(f"Duplicate clip ID in {path.name}")
    return by_id


def compare(references, baseline, tuned, normalize):
    if references.keys() != baseline.keys() or references.keys() != tuned.keys():
        raise ValueError("Reference and prediction clip IDs differ")
    eligible, base_ok, tuned_ok, gains, losses = (Counter() for _ in range(5))
    controllers = 0
    for clip, row in references.items():
        if row["speaker_role"] != "controller":
            continue
        controllers += 1
        truth = command(row["text"], normalize)
        if not truth:
            continue
        fields = {key: value for key, value in truth.items() if value is not None and key != "kind"}
        before = command(baseline[clip]["transcript"], normalize)
        after = command(tuned[clip]["transcript"], normalize)
        base_hits = {key: before.get("kind") == truth["kind"] and before.get(key) == value
                     for key, value in fields.items()}
        tuned_hits = {key: after.get("kind") == truth["kind"] and after.get(key) == value
                      for key, value in fields.items()}
        base_hits["all_eligible_fields"] = all(base_hits.values())
        tuned_hits["all_eligible_fields"] = all(tuned_hits.values())
        for key, before_hit in base_hits.items():
            name = f"{truth['kind']}.{key}"
            after_hit = tuned_hits[key]
            eligible[name] += 1
            base_ok[name] += before_hit
            tuned_ok[name] += after_hit
            gains[name] += after_hit and not before_hit
            losses[name] += before_hit and not after_hit
    return {"clips": len(references), "controller_clips": controllers,
            "fields": {key: {"eligible": eligible[key], "baseline_matches": base_ok[key],
                             "tuned_matches": tuned_ok[key], "gains": gains[key], "losses": losses[key]}
                       for key in sorted(eligible)}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("validation", type=Path)
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    receipt = json.loads((args.run / "run.json").read_text())
    validation_hash = hashlib.sha256(args.validation.read_bytes()).hexdigest()
    if validation_hash != receipt["dataset"]["manifest_sha256"]["validation"]:
        raise ValueError("Validation data differs from the recorded split")
    normalize = EnglishTextNormalizer({})
    report = compare(read_rows(args.validation), read_rows(args.run / "baseline_predictions.jsonl"),
                     read_rows(args.run / "validation_predictions.jsonl"), normalize)
    print(json.dumps({"validation_sha256": validation_hash, "run_id": args.run.name,
                      "method": "Corpus transcript screen, human audio review pending", **report}, indent=2))


if __name__ == "__main__":
    main()
