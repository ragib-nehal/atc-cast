# Audio capture tools

Small standalone programs that get live tower audio into ATCCast. None of them is imported by
the app; each runs where the audio is.

| Folder | Runs on | What it does |
|---|---|---|
| [`macos_capture/`](macos_capture/capture.swift) | your Mac (local app) | Records a macOS input such as BlackHole 2ch and writes PCM to stdout. `live_stream.py` uses it for `device:` feeds. Setup: [docs/guides/DEMO.md](../docs/guides/DEMO.md). |
| [`pi_relay/`](pi_relay/atc_relay.py) | a Pi on your network, at its desktop | Serves the one feed someone plays in the Pi's browser as a WAV stream to the local app. Setup: [docs/guides/DEMO.md](../docs/guides/DEMO.md). |
| [`pi_capture/`](pi_capture/tuner.py) | the team's Pi, in Docker (hosted site) | Opens each requested LiveATC tower in a headless browser, records it, and stops it when idle. Built into the `capture` service by [`deploy/`](../deploy/README.md); reuses the relay's recorder. |

All three use only the standard library (Swift's AVFoundation for the Mac helper). Tests:
`tests/test_pi_capture.py` and the live-stream tests.
