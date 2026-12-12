# ATCCast local runtime on one Mac

How ATCCast's parts fit together, as of 2026-12-08. Page 1 is the overview; page 2 shows the steps inside `atc_input`.

![ATCCast overview: the browser app and Vite, the BlackHole audio path, atc_input and atc_api, local data, and the external providers each service calls](system-design.png)

![Processing inside atc_input: the recording steps, the live steps, and the optional ChatGPT second reading with its approval gate and local check](processing.png)

The editable source is the [Lucid document "ATCCast local runtime on one Mac"](https://lucid.app/lucidchart/867f4335-9881-45f8-a809-efad3ca31b15/edit), with two pages. It is private to its owner until shared. After you change it, export page 1 as `system-design.png` and page 2 as `processing.png`.

## Page 1: overview

Everything except the external providers runs inside one boundary, your Mac.

- **Frontend.** The ATCCast web app (React and MapLibre) runs in your browser with four views: Home, Recordings, Live and U.S. towers. The Vite dev server on port 5173 serves it and proxies `/api` and `/audio`.
- **Audio capture.** When you play a LiveATC feed, the browser outputs to BlackHole 2ch, a virtual audio device on your Mac. The native capture helper reads it as 16 kHz PCM and streams it to `atc_input`.
- **Backend services.**
  - `atc_input` on port 8770 handles recordings and live feeds. It transcribes and explains on your Mac. Page 2 shows its steps.
  - `atc_api` on port 8766 is optional. It serves `GET /api/context?region=nyc` with FAA notices and weather. Vite proxies `/api/context` to it only when `VITE_ATC_CONTEXT_API` is set; otherwise the page uses its saved copy.
- **Local data.** `ATC_DATA_ROOT`, outside Git, holds approved audio and manifests, the model cache (`05_model_cache`), the run records (`06_pipeline_runs`, the one place runs are written) and the replay export (`07_demo_release`). The tower catalog (`airports.geojson`, 583 towers) is in Git.

## Page 2: processing

- **Recording:** the manifest catalog checks the audio checksum, MLX Whisper transcribes locally, then validation and abstention (`explain.py`) checks the speaker role, clear speech, one supported clause and valid values. The parser (`understand.py`) reads commands and clauses, a template writes the explanation, and the status is explained, uncertain or unsupported. The run record goes to `06_pipeline_runs`.
- **Live:** the source is an approved feed URL, BlackHole through the helper, or a stand-in file. ffmpeg converts it to 16 kHz mono PCM, segmentation splits transmissions, and the US ATC model transcribes them. The same validation, parser, explanation and status steps follow. Results go to the browser through `/api/live/events` and to a run record.
- **ChatGPT second reading (optional):** the listener starts it from a saved run. It passes an approval gate first: the source must be approved for outside processing, or the feed must opt in. Only text is sent. The reply is checked locally by `validate()`, which keeps only parts whose words and numbers are in the transcript and that state no motive. The raw reply is saved as `{run}.chatgpt.json`, apart from the run record. The deterministic clause reading stays the reference.

## Connections

| Caller | Uses | What travels |
| --- | --- | --- |
| Browser | Vite | Loads the app; calls `/api` and `/audio` |
| Vite | `atc_input` | Proxies recordings, audio and live events |
| Vite | `atc_api` (optional) | Proxies `GET /api/context?region=nyc` |
| Vite | Replay export (optional) | Serves saved results when `atc_input` is off |
| Browser | OpenFreeMap | Loads map tiles |
| Browser | LiveATC | Plays feed audio, output to BlackHole 2ch |
| BlackHole 2ch | Native capture helper | System audio |
| Native capture helper | `atc_input` | 16 kHz PCM |
| `atc_input` | Approved stream source (optional) | Opens a separately configured feed URL |
| `atc_input` | OpenSky (optional) | Fetches aircraft positions for the Live view |
| `atc_input` | ChatGPT (optional) | Sends transcript, speaker role, rule-based parts, nearby callsigns; gets back a proposal that is checked locally |
| `atc_input` | `ATC_DATA_ROOT` | Reads clips and models; writes run records |
| `atc_api` | FAA NAS Status | Fetches notices |
| `atc_api` | Aviation Weather Center | Fetches METAR/TAF |
| `atc_api` | Tower catalog | Reads the tower list |
| Tower catalog | FAA NASR | Built offline from the cycle effective 2026-11-26 |

## Network traffic and deployment

- The Mac receives LiveATC feed audio, OpenFreeMap tiles, and OpenSky aircraft positions. Captured LiveATC audio stays on the listening device, where the app transcribes it.
- With `atc_api` running: FAA NAS Status notices and Aviation Weather Center weather.
- On the hosted site, atccast.app's Cloudflare Worker (`web/worker/`) calls those two sources instead and serves `/api/context?station=<ICAO>`.
- ChatGPT requests: text only, never audio, and only for approved sources or feeds that opt in.
- The approved hosted ATCCast app can link to LiveATC for browser playback. The listener's device handles capture and transcription, and the host serves ATCCast and cleared release assets. See the [deployment decision](../../project/PROJECT_PLAN.md#december-8-decision-liveatc-on-device-and-deployment).

## Key

- **Ports:** Vite 5173, `atc_input` 8770, `atc_api` 8766.
- **Solid arrows** are always used; **dashed** ones and dashed boxes are optional. Arrows point from the caller to what it uses.
- **Zones** are named in text as well as colored: blue frontend, teal backend, lavender local data, gray outside your Mac.
- **Gold transcripts never reach the app.** The gold reference transcripts sit outside the inference path and are used only for review.
- ATCCast runs only on Apple Silicon Macs for now. It is a retrospective learning and research tool, not for operational use.
