"""Each JSON schema in data/schemas agrees with the records the code writes and reads."""

import copy
import json
import unittest

import schema_check
from atc_contracts import FIELDS, REPO_ROOT
from atc_data.review import REVIEW_FIELDS
from atc_input.demo import RecordingDemo
from intake_fixture import IntakeCase

SPEECH = [{"avg_logprob": -0.3, "no_speech_prob": 0.01}]
TRANSCRIPTS = {
    "explained": ["CSA 827 descend to flight level one two zero.",
                  "DAL412, turn left heading zero niner zero.",
                  "DAL 412 descend and maintain 4,000 feet.",
                  # Clause-level understanding (December 3 scope decision): contact instructions explain.
                  "DAL 412 contact tower.",
                  "csa two nine six climb flight level three three zero contact praha one two seven decimal one two five"],
    "uncertain": ["DAL 412 descend to 4000.", ""],
    "unsupported": ["DAL 412 negative, turn left heading 090.", "DAL 412 contact tower, expect delays, mayday."],
}


class SchemaCheckerTests(unittest.TestCase):
    def test_checker_rejects_violations_and_unknown_keywords(self):
        schema = schema_check.load("reference.schema.json")
        record = {"clip_id": "clip_1", "transcript_reference": None,
                  "annotation_status": "unreviewed", "manifest_version": "v0.1"}
        self.assertEqual(schema_check.errors(record, schema), [])
        for change in ({"annotation_status": "reviewed"}, {"clip_id": ""}, {"extra": 1},
                       {"transcript_reference": 3}):
            with self.subTest(change=change):
                self.assertTrue(schema_check.errors({**record, **change}, schema))
        with self.assertRaisesRegex(ValueError, "Unsupported schema keywords"):
            schema_check.errors({}, {"oneOf": []})

    def test_checker_applies_maximum_and_positional_items(self):
        schema = {"type": "array", "prefixItems": [{"type": "string"}, {"maximum": 10}],
                  "items": False}
        self.assertEqual(schema_check.errors(["a", 10], schema), [])
        for value in (["a", 11], [1, 5], ["a", 5, 6]):
            with self.subTest(value=value):
                self.assertTrue(schema_check.errors(value, schema))

    def test_checker_reports_an_unparseable_date_instead_of_raising(self):
        for kind, value in (("date-time", "yesterday"), ("date", "2026-02-30")):
            with self.subTest(kind=kind):
                self.assertEqual(schema_check.errors(value, {"type": "string", "format": kind}),
                                 [f"$: not a {kind}"])

class SchemaParityTests(IntakeCase):
    def assertValid(self, instance, schema):
        self.assertEqual(schema_check.errors(instance, schema), [])

    def test_manifest_schema_matches_the_reader(self):
        schema = json.loads((REPO_ROOT / "data/schemas/clip_manifest.schema.json").read_text())
        self.assertEqual(set(schema["required"]), FIELDS)
        self.assertEqual(set(schema["properties"]), FIELDS)
        self.assertFalse(schema["additionalProperties"])

    def test_prepared_manifest_rows_match_the_clip_schema(self):
        _, records = self.build(demo_sessions={"synthetic:session-0"})
        schema = schema_check.load("clip_manifest.schema.json")
        self.assertEqual({r["split"] for r in records}, {"demo", "development", "test", "validation"})
        for record in records:
            self.assertValid(record, schema)

    def test_prepared_references_match_the_reference_schema(self):
        self.rows[0]["transcript"] = ""
        self.write_catalog()
        self.build()
        schema = schema_check.load("reference.schema.json")
        references = [json.loads(line) for path in sorted((self.root / "03_annotations/v0.1").glob("*.jsonl"))
                      for line in path.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(references), 36)
        self.assertIn(None, [r["transcript_reference"] for r in references])
        for reference in references:
            self.assertValid(reference, schema)
        self.assertEqual(set(schema["properties"]) & FIELDS, {"clip_id", "manifest_version"})

    def test_source_review_schema_matches_the_review_check(self):
        schema = schema_check.load("source_review.schema.json")
        self.assertValid(self.review, schema)
        self.assertEqual(set(schema["required"]), REVIEW_FIELDS)
        self.assertEqual(set(schema["properties"]), REVIEW_FIELDS)
        self.assertFalse(schema["additionalProperties"])
        # Intake refuses a review missing a required field or carrying an extra one.
        original = copy.deepcopy(self.review)
        changes = [{k: v for k, v in original.items() if k != field} for field in schema["required"]]
        changes.append({**original, "unexpected_note": "not part of the review contract"})
        for index, review in enumerate(changes):
            self.review = review
            self.write_review()
            with self.subTest(fields=sorted(set(original) ^ set(review))):
                with self.assertRaisesRegex(ValueError, "review fields differ"):
                    self.build(f"v{index}")
                self.assertTrue(schema_check.errors(review, schema))
        self.review = original
        self.write_review()
        self.assertEqual(self.build()[0]["input_count"], 36)

    def test_demo_results_and_run_records_match_the_result_schema(self):
        self.build()
        schema = schema_check.load("demo_result.schema.json")
        clip = None
        for status, transcripts in TRANSCRIPTS.items():
            for transcript in transcripts:
                demo = RecordingDemo(self.root, "04_splits/v0.1/development.jsonl",
                                     lambda path, text=transcript: {"text": text, "segments": SPEECH})
                clip = clip or demo.list_clips()[0]["clip_id"]
                result = demo.process(clip)
                with self.subTest(transcript=transcript):
                    self.assertEqual(result["status"], status)
                    self.assertValid(result, schema)
                    saved = json.loads((demo.run_dir / f"{result['run_id']}.json").read_text())
                    self.assertValid(saved, schema)

    def test_result_schema_rejects_an_explanation_without_evidence(self):
        self.build()
        schema = schema_check.load("demo_result.schema.json")
        demo = RecordingDemo(self.root, "04_splits/v0.1/development.jsonl",
                             lambda path: {"text": TRANSCRIPTS["explained"][0], "segments": SPEECH})
        result = demo.process(demo.list_clips()[0]["clip_id"])
        incomplete = {**result["understanding"], "complete": False}
        for change in ({"commands": [], "understanding": incomplete}, {"callsign": None}, {"reason": "guess"},
                       {"status": "uncertain"}, {"clip": {**result["clip"], "split": "test"}}):
            with self.subTest(change=change):
                self.assertTrue(schema_check.errors({**result, **change}, schema))


APP_SAMPLES = REPO_ROOT / "data/samples/app"
APP_CONTRACTS = {"clips.json": "replay_catalog.schema.json",
                 "airports.geojson": "airport_catalog.schema.json",
                 "context.json": "aviation_context.schema.json"}


def app_sample(name: str):
    return json.loads((APP_SAMPLES / name).read_text(encoding="utf-8"))


class AppContractTests(unittest.TestCase):
    """The APP0 release contracts: each fixture is valid, and breaking an invariant fails it."""

    def assertValid(self, instance, schema):
        self.assertEqual(schema_check.errors(instance, schema), [])

    def assertBroken(self, instance, schema):
        self.assertTrue(schema_check.errors(instance, schema))

    def test_app_fixtures_match_their_schemas_and_version(self):
        for fixture, name in APP_CONTRACTS.items():
            schema, data = schema_check.load(name), app_sample(fixture)
            with self.subTest(fixture=fixture):
                self.assertValid(data, schema)
                self.assertBroken({**data, "schema_version": 2}, schema)
                self.assertBroken({k: v for k, v in data.items() if k != "schema_version"}, schema)

    def test_replay_withheld_has_no_explanation(self):
        schema, catalog = schema_check.load("replay_catalog.schema.json"), app_sample("clips.json")
        by_status = {clip["status"]: clip for clip in catalog["clips"]}
        self.assertEqual(set(by_status), {"explained", "uncertain", "unsupported"})
        for status in ("uncertain", "unsupported"):
            clip = by_status[status]
            with self.subTest(status=status):
                self.assertIsNone(clip["explanation"])
                self.assertTrue(clip["transcript_raw"])
                for change in ({"explanation": "Descend to 4,000 feet."}, {"reason": None},
                               {"reason_code": None}):
                    self.assertBroken({**catalog, "clips": [{**clip, **change}]}, schema)
        explained = by_status["explained"]
        # No commands is allowed only when every clause is understood (December 3 scope decision).
        incomplete = {**explained["understanding"], "complete": False}
        for change in ({"explanation": None}, {"commands": [], "understanding": incomplete},
                       {"callsign": None}, {"reason": "guess"}):
            with self.subTest(change=change):
                self.assertBroken({**catalog, "clips": [{**explained, **change}]}, schema)

    def test_replay_projection_is_public_and_bundle_relative(self):
        schema, catalog = schema_check.load("replay_catalog.schema.json"), app_sample("clips.json")
        clip = catalog["clips"][0]
        for clip_ in catalog["clips"]:
            self.assertEqual(clip_["audio_url"], f"audio/{clip_['clip_id']}.wav")
            self.assertEqual(clip_["output_origin"], "cached")
        changes = [{"audio_url": url} for url in
                   ("../audio/x.wav", "/audio/x.wav", "https://example.org/x.wav", "audio/x.mp3")]
        changes += [{field: {}} for field in ("decoding", "raw_asr", "timings_s", "clip")]
        changes += [{"split": "development"}, {"output_origin": "fresh"}, {"airport_id": 3622}]
        for change in changes:
            with self.subTest(change=change):
                self.assertBroken({**catalog, "clips": [{**clip, **change}]}, schema)

    def test_replay_reuses_the_result_schema_shapes(self):
        replay, result = schema_check.load("replay_catalog.schema.json"), schema_check.load("demo_result.schema.json")
        clip = replay["$defs"]["clip"]
        for name in ("status", "reason_code", "reason", "callsign", "commands", "explanation", "glossary",
                     "understanding"):
            with self.subTest(field=name):
                self.assertEqual(clip["properties"][name], result["properties"][name])
        for keyword in ("if", "then", "else"):
            self.assertEqual(clip[keyword], result[keyword])
        for name in ("span", "sha256"):
            self.assertEqual(replay["$defs"][name], result["$defs"][name])

    def test_airport_point_has_longitude_then_latitude(self):
        schema, catalog = schema_check.load("airport_catalog.schema.json"), app_sample("airports.geojson")
        feature = catalog["features"][0]
        longitude, latitude = feature["geometry"]["coordinates"]
        self.assertLess(longitude, 0)
        self.assertGreater(latitude, 0)
        for coordinates in ([latitude, longitude], [longitude, latitude, 0], [longitude]):
            with self.subTest(coordinates=coordinates):
                moved = {**feature, "geometry": {"type": "Point", "coordinates": coordinates}}
                self.assertBroken({**catalog, "features": [moved]}, schema)
        for change in ({"id": 3622}, {"id": "JFK"}):
            with self.subTest(change=change):
                self.assertBroken({**catalog, "features": [{**feature, **change}]}, schema)

    def test_unavailable_context_carries_no_items(self):
        schema, context = schema_check.load("aviation_context.schema.json"), app_sample("context.json")
        for name in ("advisories", "weather", "aircraft"):
            layer = context[name]
            self.assertTrue(layer["items"], name)
            unavailable = {**layer, "state": "unavailable", "retrieved_at": None, "data_as_of": None}
            with self.subTest(layer=name):
                self.assertBroken({**context, name: unavailable}, schema)
                self.assertValid({**context, name: {**unavailable, "items": []}}, schema)
                self.assertValid({**context, name: {**layer, "items": []}}, schema)
                self.assertBroken({**context, name: {**layer, "retrieved_at": None}}, schema)
                self.assertBroken({**context, name: {**layer, "rejected_count": -1}}, schema)
                self.assertBroken({**context, name: {**layer, "retrieved_at": "2026-11-27T09:00:00-05:00"}},
                                  schema)

    def test_advisory_start_may_be_unknown_but_never_local_time(self):
        schema, context = schema_check.load("aviation_context.schema.json"), app_sample("context.json")
        item = context["advisories"]["items"][0]
        for starts_at, valid in ((None, True), ("2026-11-27T13:30:00Z", True), ("2026-11-27T08:30:00-05:00", False)):
            with self.subTest(starts_at=starts_at):
                layer = {**context["advisories"], "items": [{**item, "starts_at": starts_at}]}
                self.assertEqual(not schema_check.errors({**context, "advisories": layer}, schema), valid)

    def test_weather_items_carry_the_matching_time(self):
        schema, context = schema_check.load("aviation_context.schema.json"), app_sample("context.json")
        items = {item["kind"]: item for item in context["weather"]["items"]}
        self.assertEqual(set(items), {"METAR", "TAF"})
        for kind, field in (("METAR", "observed_at"), ("TAF", "issued_at")):
            with self.subTest(kind=kind):
                weather = {**context["weather"], "items": [{**items[kind], field: None}]}
                self.assertBroken({**context, "weather": weather}, schema)

    def test_aircraft_without_observation_time_is_rejected(self):
        schema, context = schema_check.load("aviation_context.schema.json"), app_sample("context.json")
        layer = context["aircraft"]
        self.assertGreater(layer["rejected_count"], 0)
        item = layer["items"][0]
        changes = [{k: v for k, v in item.items() if k != "observed_at"}, {**item, "observed_at": None},
                   {**item, "observed_at": "2026-11-27 14:00"}, {**item, "latitude": 91}]
        for changed in changes:
            with self.subTest(item=changed):
                self.assertBroken({**context, "aircraft": {**layer, "items": [changed]}}, schema)


if __name__ == "__main__":
    unittest.main()
