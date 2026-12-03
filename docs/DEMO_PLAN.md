# Demo readiness plan

**Branch:** `mohamed/demo-ready`, from `main` at `75ec6cd`. **Demo app:** ATCCast
(`src/frontend/flightradar_test`), backed by the Python demo server. One commit
per feature. Each feature ends with tests and a browser check.

## Starting point (December 3, 2026)

- `main` has two frontends: the Python-served app (Live and Recordings) and
  ATCCast (Recordings and U.S. towers). The team chose ATCCast for the demo.
- The Whisper Turbo LoRA run finished. Validation WER fell from 80.62% to 24.95%
  ([report](../reports/whisper-turbo-uwb-v0.1.md)). An MLX fp16 conversion with
  a receipt is in the local model cache, but the app cannot select it.
- The demo could not start: the Python environments named in `.env` no longer
  existed. A native arm64 `.venv` now replaces the demo environment.
- LiveATC permission for NYC feeds is on file. Its stream servers block
  automated clients, so there is no live NYC audio yet.

## Status

Features 1 to 5 and 7 are done on this branch. Feature 6 is the options list below. The run order for the day is in [the demo runbook](DEMO_RUNBOOK.md).

## Features, in order

| # | Feature | Done when |
| --- | --- | --- |
| 1 | **Demo preflight and runbook.** `./scripts/dev doctor` checks Python, MLX, ffmpeg, model checksums, manifest, clips, ports, and Node. Warm the model at startup. | One command reports ready or names what to fix. Written run order for the day. |
| 2 | **Fine-tuned model in the app.** Select the recognizer by name; verify the receipt checksums; record the model in every result; show it in the UI. | The three demo clips run on the tuned model. Base and tuned are compared on the 30 app development clips, which training excluded. |
| 3 | **Faster transcription.** Measure the 4-bit base and the fp16, 8-bit, and 4-bit tuned models on the same clips, then pick the default from speed and field agreement. Reuse results for the same audio, model, and decoding. | Measured latency table. The default is justified by numbers. |
| 4 | **ATCCast design pass.** Remove generic dark-dashboard defaults: middle-dot meta strings, tracked all-caps mono labels, collapsed display tracking, the logo chip, and the bright OSM basemap against a dark UI. Apply the DESIGN.md roles. | Desktop and phone screenshots reviewed. DESIGN.md updated. |
| 5 | **Live tab in ATCCast.** OpenSky aircraft on the Leaflet map, flight route and details on click, and the live channel (feed picker, partial and final transcripts, Replay), all from the existing Python API. | The stand-in feed runs end to end in ATCCast. Aircraft and routes show in the browser. |
| 6 | **Live ATC workaround plan.** Written options only; to be discussed with the team. | Plan section below. |
| 7 | **Final QA.** Demo script run in the browser at both sizes, all tests, PR. | Green tests and CI, a recorded walkthrough of the demo script. |

## Live ATC workaround options (for discussion, not built)

1. **Ask LiveATC for server access.** Their permission already covers
   connecting, transcribing, and keeping short clips. They need to allowlist
   our IP address or give us a token. With that, it's a config change.
2. **Listener's own audio.** Play the NYC feed in a normal browser and route
   the Mac's output into the engine through BlackHole (open source). There is
   one ordinary connection and nothing is bypassed. Permission covers
   transcription and local processing.
3. **Short NYC clips saved by a person.** The permission includes retaining
   short clips for demonstration. Clips a team member saves by hand can run
   through the live engine as a `standin` feed using US phraseology. They
   appear in the log but are never linked to aircraft flying now.
4. **Team receiver.** An RTL-SDR running RTLSDR-Airband near a US airport.
   This needs no third party, but only covers one area.

Each option is subject to the conditions recorded with the permission:
credit LiveATC.net, no public redistribution, non-commercial use, and no
excessive connections.
