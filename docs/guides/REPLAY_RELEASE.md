# Replay release runbook

How to turn saved recording-demo runs into a static replay: a `data/clips.json`
catalog plus the approved audio, and optionally a whole static app bundle. A
static replay lets ATCCast's Recordings page play saved results without the
Python server. The hosted site at atccast.app serves Recordings this way: the
30 clips are transcribed once, ahead of time, with the fine-tuned model and the
untuned one, and the team's Pi runs Live only (section 6).

The exporter and bundler come from the `app-demo` branch (its APP1 and APP5
milestones). They were adapted to this branch's result record: a run carries the
clause-by-clause `understanding`, and an `explained` run may have no altitude or
heading command when every clause is understood (the December 3 scope decision
in [PROJECT_PLAN.md](../project/PROJECT_PLAN.md)).

Nothing in this runbook goes into Git. Runs, reviews, audio, exports, releases
and receipts stay in the protected data root (`ATC_DATA_ROOT`, for example
`~/atc-data`).

## 1. Make fresh runs

The exporter never transcribes. It only projects saved runs, and it refuses a
run saved before the clause-by-clause reading existed. Make one run per clip with
the current pipeline:

Set the local keys once in the repository's `.env` (gitignored; the keys are
listed in `.env.example`): `ATC_DATA_ROOT`, `ATC_DEMO_MANIFEST`
(`02_working/exports/uwb-v0.1/app/development.jsonl`), `ATC_DEMO_MODEL`
(`base-4bit`, the untuned model), `ATC_DEMO_MODEL_DIR` when the cached model
files sit directly in a folder rather than under `<cache>/<revision>/`, and
`ATC_DEMO_PYTHON` for an interpreter with the `local-asr` extra. Then:

```sh
./scripts/dev demo --port 8770
# then, for each clip ID in the manifest:
curl -s -X POST "http://127.0.0.1:8770/api/clips/<clip_id>/process"
```

Each run is saved as `06_pipeline_runs/recording-demo/<run_id>.json`. Speech
recognition runs on this computer. No external API is called.

**For the hosted site, make two runs per clip**: one with the fine-tuned model,
one with the untuned model it is compared with. Copy the two converted folders
`whisper-large-v3-turbo-uwb-v0.1-ct2-int8` and `whisper-large-v3-turbo-ct2-int8`
from the team drive's `pi-setup-models/` into `$ATC_DATA_ROOT/05_model_cache/`,
install the CPU recognizer (`pip install -e '.[server]'`), then:

```sh
python -m atc_release.prepare_runs --data-root "$ATC_DATA_ROOT" \
    --manifest 02_working/exports/uwb-v0.1/app/development.jsonl \
    --model uwb-ct2-int8 --compare-model base-ct2-int8 --audience public \
    --draft "$ATC_DATA_ROOT/00_governance/releases/replay-review.draft.json"
```

It transcribes every clip with both models, saves the runs as above, and
writes a draft release review that lists both run IDs per clip. The draft is
not a review: fill in `reviewed_by`, each source's `attribution` and
`license_url`, and, for a public audience, each clip's `public_clearance`;
check the runs, and save it under its final name (section 2). The exporter
refuses the draft until then.

## 2. Write the release review

The review is private and lists exactly what may be exported. It follows
`data/schemas/release_review.schema.json`; `data/samples/app/release_review.example.json`
is a synthetic example. Keep it in `$ATC_DATA_ROOT/00_governance/releases/`.

- **audience**: `team`, `permitted_viewers` or `public`. Choose it from the
  source's permission record in `00_governance/permissions/`. A `public`
  release needs the source's redistribution to be `approved` and a documented
  `public_clearance` for every clip.
- **model** and **model_revision**: the model that made the runs.
- **compare_model** and **compare_model_revision** (optional): the second model,
  for example the untuned one. With them, every clip also needs a
  **compare_run_id**, and the export carries that run as the clip's
  `comparison`, checked by the same rules. Take the model names and revisions
  from the saved runs (`model`, `model_revision`); for the hosted site they are
  `whisper-large-v3-turbo-uwb-v0.1-ct2-int8` / `adapter-91a112fe9250c7af-base-41f01f3f-int8`
  and `whisper-large-v3-turbo-ct2-int8` / `base-41f01f3f-int8`.
- **sources**: the attribution and licence URL for each source ID.
- **clips**: one `(clip_id, run_id)` per clip. Set `airport_id`, `airport_ident`
  and `airport_evidence` only when there is evidence for the airport. Otherwise
  leave all three null.

## 3. Export the replay

```sh
python -m atc_release.replay --data-root "$ATC_DATA_ROOT" \
    --manifest 02_working/exports/uwb-v0.1/app/development.jsonl \
    --run-dir "$ATC_DATA_ROOT/06_pipeline_runs/recording-demo" \
    --release-review "$ATC_DATA_ROOT/00_governance/releases/replay-review.json" \
    --output-dir "$ATC_DATA_ROOT/07_demo_release/replay/2026-12-07"
```

The output holds `data/clips.json`, valid against
`data/schemas/replay_catalog.schema.json`, and `audio/<clip_id>.wav`, copied
byte for byte from the manifest audio. Each clip is a public projection: an
allowlist of fields that leaves out raw ASR output, decoding settings, timings,
session IDs and file paths.

The exporter refuses, and writes nothing, when:

- a run is missing, is listed twice, or belongs to another clip;
- a run's audio checksum, manifest, source review or model differs from the
  manifest or the review;
- a run breaks the withholding rules, for example an `explained` run without a
  complete reading;
- a run has no clause-by-clause reading;
- the output folder already exists.

To see the replay in the app, set `ATC_APP_REPLAY_DIR=<export folder>` in `.env`
and run `npm --prefix web run dev`. With
`./scripts/dev demo --port 8770` running, Recordings lists the clips live and can transcribe
them again; without it, Recordings and Home play the saved replay.

## 4. Bundle a static app (optional)

```sh
npm --prefix web run build
python -m atc_release.bundle \
    --web-dist web/dist \
    --replay-dir "$ATC_DATA_ROOT/07_demo_release/replay/2026-12-07" \
    --airports data/samples/app/airports.geojson \
    --context data/samples/app/context.json \
    --release-review "$ATC_DATA_ROOT/00_governance/releases/replay-review.json" \
    --output-dir "$ATC_DATA_ROOT/07_demo_release/bundle/2026-12-07" \
    --receipt "$ATC_DATA_ROOT/07_demo_release/receipts/2026-12-07.json"
```

The bundler copies only allowlisted files:

- the web build (`index.html`, `favicon.svg`, `assets/`, `img/`, and `fonts/` with their
  OFL licence texts);
- the three data files, each checked against its schema;
- one WAV per clip.

It refuses a source map, a `.env`, a saved run, or any other file. The receipt
sits beside the bundle, never inside it, and records the source of every file.
Rebuilding from the same inputs gives the same release ID.

Play it with `python3 -m http.server 8765 --bind 127.0.0.1 --directory <bundle>`.

## 5. Sharing

Share or host a bundle only for the audience its review names. Live notices,
weather and aircraft are never part of a bundle. They stay local, as
[LIVE_DATA_INTEGRATION.md](LIVE_DATA_INTEGRATION.md) requires.

## 6. Publish the replay for atccast.app

The hosted site never transcribes recordings. Its **Transcribe and explain** button shows a clip's saved
result; nothing is transcribed in the browser or on the Pi. The Site workflow copies a pinned
replay into the build before it deploys
([`python -m atc_release.site_replay`](../../src/atc_release/site_replay.py)).
Audio never goes into Git, so the replay lives in the team's Hugging Face
dataset and Git holds only its pin,
[`data/manifests/releases/recordings-replay.json`](../../data/manifests/releases/recordings-replay.json).

1. Export the replay (section 3) from a review that names the untuned
   `compare_model` and sets the intended audience. For the public dataset, set
   the audience to `public` and document `public_clearance` for each clip.
2. Zip it with the two folders at the top level:

   ```sh
   cd "$ATC_DATA_ROOT/07_demo_release/replay/<date>"
   zip -X -r ../recordings-replay.zip data audio
   shasum -a 256 ../recordings-replay.zip
   ```

3. Check the zip as the workflow will, against a local build:

   ```sh
   npm --prefix web run build
   # put the checksum from step 2 and any 40-character revision in a scratch copy of the lock file
   PYTHONPATH=src python -m atc_release.site_replay --dist web/dist --lock <scratch lock> \
       --zip "$ATC_DATA_ROOT/07_demo_release/replay/recordings-replay.zip"
   ```

4. Upload it to the dataset (needs write access). The team approved public,
   noncommercial release of the saved replay. Upload to the public dataset
   after recording the replay release review required by the
   [December 12 decision](../project/PROJECT_PLAN.md#december-12-decision-recordings-served-as-a-saved-replay-the-pi-runs-live-only).
   Until then use a private dataset, name it in the lock file's `repository`,
   and add a read-only `HF_TOKEN` repository secret.

   ```sh
   hf upload ragib0/atccast-uwb-demo-recordings \
       "$ATC_DATA_ROOT/07_demo_release/replay/recordings-replay.zip" replay/recordings-replay.zip \
       --repo-type dataset --commit-message "Recordings replay <date>"
   ```

   The command prints the new commit. Use its full 40-character ID.

5. In `recordings-replay.json`, set `revision` to that commit and `sha256` to
   the zip's checksum, and merge the change. The next deploy serves it. The
   workflow stops the deploy if the zip, its checksum, the catalog's schema, or
   any WAV differs from what the pin and `clips.json` say.

While `revision` is `null`, the site deploys without saved recordings and the
Recordings page says they didn't load. A private dataset also needs a read-only
`HF_TOKEN` repository secret.
