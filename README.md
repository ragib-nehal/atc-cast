# ATCCast

ATCCast plays air traffic control radio and explains it in plain English. It
works on approved recordings and on a live U.S. tower that you play yourself.
Speech recognition runs on your computer. Each transmission is shown as a
transcript, its structured instructions, and a faithful explanation. When the
evidence is missing, the app says so instead of guessing. It is for learning
and research, never for operational aviation use.

## Live at: https://atccast.app/#home

## Local setup

**For now, ATCCast runs only on Apple Silicon Macs** (M1 or later). Speech
recognition uses Apple's MLX, and live listening uses a macOS audio helper.

## Run it

You need an Apple Silicon Mac running macOS 26 or later for the pinned MLX
packages, Python 3.11+, FFmpeg, and
Node 20.19+ or 22.12+. With [Homebrew](https://brew.sh/):
`brew install python@3.11 ffmpeg node hf`. Live listening also needs Apple's
command line tools, for its audio helper: `xcode-select --install`.

**1. Set up once**

```sh
git clone https://github.com/ragib-nehal/atc-cast.git && cd atc-cast
python3.11 -m venv .venv
.venv/bin/pip install -e '.[local-asr]'
cp .env.example .env
(cd web && npm ci)
```

In `.env`, set:
- `ATC_DATA_ROOT`: an absolute path to a folder outside this checkout, such as `/Users/your-name/atc-data`;
- `ATC_DEMO_PYTHON=.venv/bin/python` and `ATC_TEST_PYTHON=.venv/bin/python`;
- `VITE_ATC_CONTEXT_API=http://127.0.0.1:8766`, for live notices and weather.

**2. Download the recordings and models**

In your shell, set `ATC_DATA_ROOT` to the same path as in `.env`. These commands
pin each release, so the app's checksum checks pass.

- The [30 approved recordings](https://huggingface.co/datasets/ragib0/atccast-uwb-demo-recordings):

  ```sh
  mkdir -p "$ATC_DATA_ROOT"
  hf download ragib0/atccast-uwb-demo-recordings uwb-v0.1-recording-demo.zip \
    --type dataset --revision 02dabdf1b36aee75680784405e631994a45fd584 \
    --local-dir "$ATC_DATA_ROOT"
  unzip "$ATC_DATA_ROOT/uwb-v0.1-recording-demo.zip" -d "$ATC_DATA_ROOT"
  ```

- [Our fine-tuned model](https://huggingface.co/ragib0/atccast-whisper-large-v3-turbo-uwb-mlx-fp16), the default for Recordings:

  ```sh
  hf download ragib0/atccast-whisper-large-v3-turbo-uwb-mlx-fp16 \
    config.json weights.safetensors receipt.json \
    --revision 87ad72841043dee3920af2e9dc12287d0fb8c10e \
    --local-dir "$ATC_DATA_ROOT/05_model_cache/whisper-large-v3-turbo-uwb-v0.1-lora-mlx-fp16"
  ```

- The untuned [Whisper large-v3-turbo, 4-bit](https://huggingface.co/mlx-community/whisper-large-v3-turbo-4bit), for comparison:

  ```sh
  model_dir="$ATC_DATA_ROOT/05_model_cache/whisper-large-v3-turbo-4bit/0f058d38170d183f9fdee07908f5b515d91793a8"
  hf download mlx-community/whisper-large-v3-turbo-4bit config.json model.safetensors \
    --revision 0f058d38170d183f9fdee07908f5b515d91793a8 --local-dir "$model_dir"
  mv "$model_dir/model.safetensors" "$model_dir/weights.safetensors"
  ```

For live U.S. towers, also build the US ATC model once
([demo guide](docs/guides/DEMO.md#the-us-atc-model)).

**3. Check it**

```sh
./scripts/dev doctor
```

It names the fix for anything missing.

**4. Start it**, one terminal each:

```sh
./scripts/dev demo                                    # recordings, transcription, live feeds (port 8770)
PYTHONPATH=src .venv/bin/python -m atc_api \
  --airports data/samples/app/airports.geojson        # notices and weather (port 8766, optional)
npm --prefix web run dev    # the app
```

Open http://127.0.0.1:5173/. Add `ATC_OPENSKY=1` before `./scripts/dev demo` to
show live aircraft (read [OpenSky's terms](https://opensky-network.org/about/terms-of-use) first).

**5. Listen to an approved LiveATC feed (optional)**

1. Install [BlackHole 2ch](https://existential.audio/blackhole/) and set your
   Mac's sound output to **BlackHole 2ch**, so the app can hear what your browser
   plays.
2. Play a JFK, LGA, or EWR feed on [LiveATC](https://www.liveatc.net/) in your
   browser on the same Mac. The project uses these feeds for noncommercial testing.
3. In **Live**, set **Tower playing** to that tower and press **Listen live**. Or
   press **Listen live** on the tower's page in **U.S. towers**.

Feeds come from a private list, `$ATC_DATA_ROOT/00_governance/live_feeds.json`,
which is never committed. Copy the format from
[`data/samples/live_feeds.example.json`](data/samples/live_feeds.example.json); the
[demo guide](docs/guides/DEMO.md#live-feeds) explains each field.

**6. Optional settings** in `.env`

- `ATC_DEMO_COMPARE_MODEL=base-4bit` shows **Compare with untuned model** on
  Recordings. It is useful once `ATC_DEMO_MODEL` is a fine-tuned model.
- `ATC_OPENSKY=1` shows live aircraft on Live.

**7. Test**

```sh
./scripts/dev test                                    # Python
npm --prefix web test       # frontend
npm --prefix web run build
```

## Use it

The sidebar has four views.

- **Home** introduces the app and links to each view.
- **Recordings** is for studying one approved clip at a time.
  1. Pick a clip from the list or the map, then press **Play recording**.
  2. Press **Transcribe and explain**. The result is one of three states:
     - **Explained**: the instruction was understood, with its evidence;
     - **Uncertain**: the transcript is unclear or incomplete;
     - **Unsupported**: the phrase is outside what the app can explain.
     The app never fills in missing words.
  3. Under **Part by part**, click a row or a quoted phrase to highlight its
     words in **Read transcript**. **Not understood** lists phrases outside
     standard phraseology. Listen to the recording for those.
  4. **Run details** shows the model, revisions and checksums behind the result.
     A transcribed clip's strip in the list takes its result colour.
- **Live** follows an approved tower as you listen. Choose the tower you are
  playing on LiveATC under **Tower playing**, then press **Listen live**. Each
  transmission appears in **Conversation** with its explanation, and the map
  shows nearby aircraft and towers.
- **U.S. towers** lists every civil airport with an FAA-listed control tower.
  Search or pick one on the map to see its notices and weather where available, then press
  **Listen live** to open it in Live.

**Continue with ChatGPT** asks for an optional second reading through your own
ChatGPT account. It sends transcript text only, never audio. See the
[demo guide](docs/guides/DEMO.md#chatgpt-reading-internal-testing).

Without the recording service, Recordings shows saved results from a replay
export instead ([replay release](docs/guides/REPLAY_RELEASE.md)).

### The hosted app

[atccast.app](https://atccast.app) is ATCCast for the project team, in any
browser; share the link only within the team. Cloudflare serves the app, the
Recordings replay (transcribed ahead of time; **Transcribe and explain** reveals
the saved result) and notices and weather for U.S. towers. Live comes from the
team's Raspberry Pi through a Cloudflare Tunnel: it plays the tower, transcribes
each transmission and streams the results. A CUDA GPU worker takes over
transcription when it is running. ChatGPT reading is not offered there. See the
[hosted system design](docs/reference/architecture/deployed.md) and the
[server runbook](deploy/README.md).

### Models

| Model | Use | In this repo? |
| --- | --- | --- |
| `base-4bit`: untuned Whisper large-v3-turbo | Side-by-side comparison in Recordings | Downloaded into the local model cache |
| `us-atc-v3-fp16`: Whisper large-v3-turbo with a US ATC LoRA | Live U.S. towers | Merged locally from the published adapter |
| `uwb-lora-fp16` / `-q8` / `-q4`: **our fine-tune on English speech from Czech airspace** | Default recognizer in Recordings (`fp16`) | The merged `fp16` checkpoint is on [Hugging Face](https://huggingface.co/ragib0/atccast-whisper-large-v3-turbo-uwb-mlx-fp16) |

The Czech model's registry entry is in `src/atc_input/local_asr.py`. Its
results, with adapter SHA-256 `91a112fe…`, are in
[the report](docs/reports/whisper-turbo-uwb-v0.1.md).

The [demo guide](docs/guides/DEMO.md#the-czech-fine-tune) pins the Hugging Face
revision and shows where to download the checkpoint. Use
`ATC_DEMO_MODEL=uwb-lora-fp16` with `ATC_DEMO_MODEL_DIR` empty.

## Repository map

| Path | Purpose |
| --- | --- |
| `web/` | ATCCast, the React and Vite web app |
| `src/atc_input/` | The local recording and live service: transcription, explanation, live feeds, HTTP API |
| `src/atc_api/`, `src/atc_context/` | The optional notices and weather service and its sources |
| `src/atc_contracts/`, `atc_data/`, `atc_train/`, `atc_release/` | Manifests, data preparation, training, and replay releases |
| `scripts/` | `dev` (check, test, demo, doctor, train) and model and data tools |
| `tools/` | Audio capture: the macOS helper, the Raspberry Pi relay, and the hosted Pi's tower player |
| `deploy/` | The Docker setup for the team's Pi behind atccast.app ([runbook](deploy/README.md)) |
| `data/` | Tracked manifests, schemas, and tiny approved samples. Large data stays outside Git |
| `docs/` | Product, project plans, how-to guides, reference, and reports ([index](docs/README.md), [system design](docs/reference/architecture/README.md)) |
| `tests/` | Python tests. The frontend's tests are in its own `tests/` |

## Before you contribute

1. Read the [product context](docs/product/PRODUCT.md), the [design system](docs/product/DESIGN.md), and the
   [product requirements](docs/product/ATC_Plain_English_PRD.md).
2. Use the [delivery plan](docs/project/PROJECT_PLAN.md) for phase gates, and the
   [resource catalog](docs/project/RESOURCES.md) before adding a dataset, model, or API.
3. Follow the [data plan](docs/project/DATA_MANAGEMENT.md) before downloading or labelling
   audio.
4. Read [AGENTS.md](AGENTS.md) before using an AI coding agent.

Audio, corpora, model weights, and run outputs belong in the team shared drive
or an ignored local cache. Never commit credentials or restricted media.
`./scripts/dev check` verifies the frozen training release. `./scripts/dev train
--help` shows the training commands.
