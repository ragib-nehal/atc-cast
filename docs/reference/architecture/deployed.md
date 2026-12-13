# ATCCast hosted at atccast.app

How the hosted ATCCast fits together, as of 2026-12-12. The local runtime on one Mac is in
[README.md](README.md). Running the server is in the [Pi runbook](../../../deploy/README.md).

![ATCCast hosted: the team browser, Cloudflare static assets, context Worker and tunnel, the Pi's API, capture tuner and GPU worker decision, the data root and runs volume, and LiveATC, OpenSky and FAA/AWC. The Live path is highlighted in blue.](deployed.png)

The site, the saved Recordings replay and the notices and weather Worker run on Cloudflare
without the Pi. Only Live goes through the tunnel to the Pi. The Pi makes no inbound connections:
the tunnel dials out. The Pi transcribes on its CPU unless a GPU worker has asked for clips in the
last 45 seconds. ChatGPT reading is not offered here. Gold transcripts never enter this path.

Left out for legibility: the GitHub Actions deploy (`.github/workflows/site.yml`), which pulls the
pinned replay from Hugging Face at build time; the tower limits and on-air hours; the startup check
of each feed's permission record; and the person who passes LiveATC's human check over VNC.

## Source

The diagram is drawn from this Mermaid source. After you change it, render it again from this folder and commit both:

```sh
npx -y @mermaid-js/mermaid-cli -i deployed.md -o deployed.png --size 4800 -b white
```

Given a Markdown file, mermaid-cli names the image `deployed-1.png`; rename it to `deployed.png`.

```mermaid
flowchart LR
  subgraph Client
    Browser["Team browser<br/>ATCCast app"]
  end

  subgraph Edge["Edge: Cloudflare"]
    Assets["Static assets<br/>app + saved replay"]
    Ctx["Context Worker<br/>notices + weather"]
    Tunnel["Cloudflare Tunnel<br/>api.atccast.app"]
  end

  subgraph Services["Services: Raspberry Pi, Docker Compose"]
    API["atc_input API<br/>transcribe, explain, events"]
    Capture["Capture tuner<br/>Chromium to WAV"]
    Gate{"GPU worker<br/>active?"}
    GPU["GPU worker<br/>CUDA Whisper"]
  end

  subgraph Data["Data stores"]
    DataRoot[("Data root, read-only<br/>models, feeds, permissions")]
    Runs[("Runs volume<br/>7-day retention")]
  end

  subgraph External
    LiveATC["LiveATC<br/>tower audio"]
    OpenSky["OpenSky<br/>aircraft positions"]
    FAA["FAA NAS + AWC<br/>notices, METAR/TAF"]
  end

  Browser -->|Live events + audio| Tunnel
  Tunnel -->|proxy to :8770| API
  API -->|request tower WAV| Capture
  Capture -->|play tower page| LiveATC
  Browser -->|page + clips| Assets
  Browser -->|station lookup| Ctx
  Ctx -->|fetch, cached| FAA
  API -->|transmission clip| Gate
  Gate -->|yes: /api/asr/next| GPU
  Gate -->|no: transcribe on Pi| API
  API -->|positions| OpenSky
  DataRoot -->|checksum-checked models| API
  API -->|run records| Runs

  subgraph Legend
    direction TB
    LService["Service"]
    LStore[("Data store")]
    LDecision{"Decision"}
    LAccent["Live critical path"]
  end

  classDef edgeNode fill:#e7ecef,stroke:#a9b6bf,color:#1d3354
  classDef serviceNode fill:#f6f9fb,stroke:#a9b6bf,color:#1d3354
  classDef storeNode fill:#f3f5f6,stroke:#a9b6bf,color:#1d3354
  classDef externalNode fill:#ffffff,stroke:#c9d3da,color:#4a4b48,stroke-dasharray:4 3
  classDef accentNode fill:#e3eef8,stroke:#3d6e9e,stroke-width:2px,color:#1d3354

  class Ctx,Assets edgeNode
  class GPU,Gate,LService,LDecision serviceNode
  class DataRoot,Runs,LStore storeNode
  class OpenSky,FAA externalNode
  class Browser,Tunnel,API,Capture,LiveATC,LAccent accentNode

  style Client fill:#fbfcfd,stroke:#d3dbe0,color:#1d3354
  style Edge fill:#fbfcfd,stroke:#d3dbe0,color:#1d3354
  style Services fill:#fbfcfd,stroke:#d3dbe0,color:#1d3354
  style Data fill:#fbfcfd,stroke:#d3dbe0,color:#1d3354
  style External fill:#fbfcfd,stroke:#d3dbe0,color:#1d3354,stroke-dasharray:4 3
  style Legend fill:#ffffff,stroke:#d3dbe0,color:#4a4b48

  linkStyle default stroke:#a9b6bf,color:#4a4b48
  linkStyle 0,1,2,3 stroke:#3d6e9e,stroke-width:2.5px
```
