# ATCCast local runtime on one Mac

How ATCCast's parts fit together, as of 2026-12-12. Page 1 is the overview; page 2 shows the steps inside `atc_input`.

For the hosted app at atccast.app, see [deployed.md](deployed.md).

![ATCCast overview: the browser app, Vite, BlackHole and the capture helper, atc_input and atc_api, the ChatGPT approval decision, ATC_DATA_ROOT, and LiveATC, OpenSky, ChatGPT and FAA/AWC. The live listening path is highlighted in blue.](system-design.png)

![Processing inside atc_input: a recording clip and a live transmission go through speech recognition to the evidence check, then to the parser and template or to abstention, and on to run records and the live event stream; the optional ChatGPT second reading passes an approval gate and a local check. The recording path is highlighted in blue.](processing.png)

Both diagrams are drawn from the Mermaid source at the end of this page ([Source](#source)). For legibility, page 1 leaves out OpenFreeMap map tiles and the tower catalog (`airports.geojson`), and page 2 folds the separate steps into a few boxes; the text below has the detail.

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
- **Solid arrows** are always used; **dashed** ones and dashed boxes are optional. Labels say what moves along each arrow.
- **Layers** are named boxes: client, edge, services, data stores, and outside services. Rectangles are services, cylinders are data stores, diamonds are decisions.
- **Blue** marks the critical path: live listening on page 1, a recording's path on page 2.
- **Gold transcripts never reach the app.** The gold reference transcripts sit outside the inference path and are used only for review.
- ATCCast runs only on Apple Silicon Macs for now. It is a retrospective learning and research tool, not for operational use.

## Source

After you change a diagram, render both again from this folder and commit the images with it:

```sh
npx -y @mermaid-js/mermaid-cli -i README.md -o README.png --size 4800 -b white
mv README-1.png system-design.png && mv README-2.png processing.png
```

### Page 1: overview

```mermaid
flowchart LR
  subgraph Client["Client: your browser"]
    Browser["ATCCast app<br/>React + MapLibre"]
  end

  subgraph Edge["Edge: on your Mac"]
    Vite["Vite dev server<br/>:5173, proxies /api"]
    BlackHole["BlackHole 2ch<br/>virtual audio device"]
    Helper["Capture helper<br/>macOS, 16 kHz PCM"]
  end

  subgraph Services["Services: on your Mac"]
    API["atc_input<br/>:8770, transcribe + explain"]
    Ctx["atc_api, optional<br/>:8766, notices + weather"]
    Gate{"Approved for<br/>outside processing?"}
  end

  subgraph Data["Data stores"]
    DataRoot[("ATC_DATA_ROOT<br/>clips, models, runs, replay")]
  end

  subgraph External
    LiveATC["LiveATC<br/>tower audio"]
    OpenSky["OpenSky<br/>aircraft positions"]
    GPT["ChatGPT<br/>second reading"]
    FAA["FAA NAS + AWC<br/>notices, METAR/TAF"]
  end

  Browser -->|plays feed| LiveATC
  Browser -->|plays to| BlackHole
  BlackHole -->|system audio| Helper
  Helper -->|16 kHz PCM| API
  Browser -->|app, /api, /audio| Vite
  Vite -->|recordings, live events| API
  API -->|clips, models in; runs out| DataRoot
  Vite -.->|replay when atc_input is off| DataRoot
  Vite -.->|/api/context| Ctx
  Ctx -.->|fetch| FAA
  API -.->|positions| OpenSky
  API -.->|second reading| Gate
  Gate -.->|yes: text only| GPT

  subgraph Legend
    direction TB
    LService["Service"]
    LStore[("Data store")]
    LDecision{"Decision"}
    LAccent["Live listening path"]
    LOptional["Dashed arrow: optional"]
  end

  classDef edgeNode fill:#e7ecef,stroke:#a9b6bf,color:#1d3354
  classDef serviceNode fill:#f6f9fb,stroke:#a9b6bf,color:#1d3354
  classDef storeNode fill:#f3f5f6,stroke:#a9b6bf,color:#1d3354
  classDef externalNode fill:#ffffff,stroke:#c9d3da,color:#4a4b48,stroke-dasharray:4 3
  classDef accentNode fill:#e3eef8,stroke:#3d6e9e,stroke-width:2px,color:#1d3354
  classDef noteNode fill:#ffffff,stroke:#ffffff,color:#4a4b48

  class Vite edgeNode
  class Ctx,Gate,LService,LDecision serviceNode
  class DataRoot,LStore storeNode
  class OpenSky,GPT,FAA externalNode
  class LiveATC,Browser,BlackHole,Helper,API,LAccent accentNode
  class LOptional noteNode

  style Client fill:#fbfcfd,stroke:#d3dbe0,color:#1d3354
  style Edge fill:#fbfcfd,stroke:#d3dbe0,color:#1d3354
  style Services fill:#fbfcfd,stroke:#d3dbe0,color:#1d3354
  style Data fill:#fbfcfd,stroke:#d3dbe0,color:#1d3354
  style External fill:#fbfcfd,stroke:#d3dbe0,color:#1d3354,stroke-dasharray:4 3
  style Legend fill:#ffffff,stroke:#d3dbe0,color:#4a4b48

  linkStyle default stroke:#a9b6bf,color:#4a4b48
  linkStyle 0,1,2,3 stroke:#3d6e9e,stroke-width:2.5px
```

### Page 2: processing

```mermaid
flowchart LR
  subgraph Input["Input"]
    Clip[("Approved clip<br/>manifest + checksum")]
    Feed["Live source<br/>ffmpeg, segmented"]
  end

  subgraph Recognition["Speech recognition, local"]
    MLX["MLX Whisper<br/>recording models"]
    USATC["US ATC model<br/>us-atc-v3"]
  end

  subgraph Reading["Reading: explain.py + understand.py"]
    Validate{"Evidence<br/>complete?"}
    Explain["Parser + template<br/>clauses to plain English"]
    Abstain["Abstain<br/>uncertain or unsupported"]
  end

  subgraph Outputs["Outputs"]
    Runs[("Run records<br/>06_pipeline_runs")]
    Events["Event stream<br/>/api/live/events"]
  end

  subgraph Optional["Optional: ChatGPT second reading"]
    Gate{"Approved for<br/>outside processing?"}
    GPT["ChatGPT<br/>text only, never audio"]
    Check["Local validate()<br/>keeps grounded parts"]
  end

  Clip -->|16 kHz audio| MLX
  MLX -->|transcript| Validate
  Validate -->|yes| Explain
  Explain -->|explained| Runs
  Feed -->|one transmission| USATC
  USATC -->|transcript| Validate
  Validate -->|no| Abstain
  Abstain -->|status + reason| Runs
  Explain -->|live result| Events
  Abstain -->|live result| Events
  Runs -.->|listener asks| Gate
  Gate -.->|yes| GPT
  GPT -.->|proposal| Check
  Check -.->|raw reply saved apart| Runs

  subgraph Legend
    direction TB
    LService["Step"]
    LStore[("Data store")]
    LDecision{"Decision"}
    LAccent["Recording critical path"]
    LOptional["Dashed arrow: optional"]
  end

  classDef serviceNode fill:#f6f9fb,stroke:#a9b6bf,color:#1d3354
  classDef storeNode fill:#f3f5f6,stroke:#a9b6bf,color:#1d3354
  classDef externalNode fill:#ffffff,stroke:#c9d3da,color:#4a4b48,stroke-dasharray:4 3
  classDef accentNode fill:#e3eef8,stroke:#3d6e9e,stroke-width:2px,color:#1d3354
  classDef noteNode fill:#ffffff,stroke:#ffffff,color:#4a4b48

  class Feed,USATC,Abstain,Events,Check,LService,LDecision serviceNode
  class LStore storeNode
  class GPT,Gate externalNode
  class Clip,MLX,Validate,Explain,Runs,LAccent accentNode
  class LOptional noteNode

  style Input fill:#fbfcfd,stroke:#d3dbe0,color:#1d3354
  style Recognition fill:#fbfcfd,stroke:#d3dbe0,color:#1d3354
  style Reading fill:#fbfcfd,stroke:#d3dbe0,color:#1d3354
  style Outputs fill:#fbfcfd,stroke:#d3dbe0,color:#1d3354
  style Optional fill:#fbfcfd,stroke:#d3dbe0,color:#1d3354,stroke-dasharray:4 3
  style Legend fill:#ffffff,stroke:#d3dbe0,color:#4a4b48

  linkStyle default stroke:#a9b6bf,color:#4a4b48
  linkStyle 0,1,2,3 stroke:#3d6e9e,stroke-width:2.5px
```
