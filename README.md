# ATCCast

ATCCast plays air traffic control radio and explains it in plain English. It
works on approved recordings and on a live U.S. tower that you play yourself.
Speech recognition runs on your computer. Each transmission is shown as a
transcript, its structured instructions, and a faithful explanation. When the
evidence is missing, the app says so instead of guessing. It is for learning
and research, never for operational aviation use.

## Run it

You need an Apple Silicon Mac (speech recognition uses MLX), Python 3.11+,
FFmpeg, and Node 20.19+ or 22.12+.

**1. Set up once**

```sh
python3 -m venv .venv
.venv/bin/pip install -e '.[local-asr]'
cp .env.example .env
(cd src/frontend/flightradar_test && npm ci)
```

In `.env`, set:
- `ATC_DATA_ROOT`: the team data folder, outside this checkout;
- `ATC_DEMO_PYTHON=.venv/bin/python`;
- `VITE_ATC_CONTEXT_API=http://127.0.0.1:8766`, for live notices and weather.

The demo recordings and models live under `ATC_DATA_ROOT`, never in Git. The
[demo guide](docs/DEMO.md#models) shows how to download the default model.

**2. Check it**

```sh
./scripts/dev doctor
```

It names the fix for anything missing.

**3. Start it**, one terminal each:

```sh
./scripts/dev demo                                    # recordings, transcription, live feeds (port 8770)
PYTHONPATH=src .venv/bin/python -m atc_api \
  --airports data/samples/app/airports.geojson        # notices and weather (port 8766, optional)
npm --prefix src/frontend/flightradar_test run dev    # the app
```

Open http://127.0.0.1:5173/. Add `ATC_OPENSKY=1` before `./scripts/dev demo` to
show live aircraft (read [OpenSky's terms](https://opensky-network.org/about/terms-of-use) first).

**4. Listen to a live tower (optional)**

1. Route your computer's audio output into a virtual input (on a Mac,
   BlackHole 2ch).
2. Play the tower on [LiveATC](https://www.liveatc.net/) in your browser.
3. In **Live**, set **Tower playing** to that tower and press **Listen live**. Or
   press **Listen live** on the tower's page in **U.S. towers**.

The feed list is private. The [demo guide](docs/DEMO.md#live-feeds) covers it.

**5. Test**

```sh
./scripts/dev test                                    # Python
npm --prefix src/frontend/flightradar_test test       # frontend
npm --prefix src/frontend/flightradar_test run build
```

### Models

| Model | Use | In this repo? |
| --- | --- | --- |
| `base-4bit`: untuned Whisper large-v3-turbo | The default | Downloaded into the local model cache |
| `us-atc-v3-fp16`: Whisper large-v3-turbo with a US ATC LoRA | Live U.S. towers | Merged locally from the published adapter |
| `uwb-lora-fp16` / `-q8` / `-q4`: **our fine-tune on Czech UWB-ATCC audio** | Recordings, model comparison | Registered and documented only |

The Czech model's registry entry is in `src/atc_input/local_asr.py`. Its
results, with adapter SHA-256 `91a112fe…`, are in
[the report](reports/whisper-turbo-uwb-v0.1.md). Two scripts rebuild it:
`scripts/merge_lora_mlx.py` and `scripts/quantize_mlx_whisper.py`.

Its weights are not in the repository, by policy. To use it, get the adapter
from private project storage or retrain it ([GPU training](docs/GPU_TRAINING.md)).
Then merge it into `$ATC_DATA_ROOT/05_model_cache` and set
`ATC_DEMO_MODEL=uwb-lora-fp16`.

## Repository map

| Path | Purpose |
| --- | --- |
| `src/frontend/flightradar_test/` | ATCCast, the React and Vite web app |
| `src/atc_input/` | The local recording and live service: transcription, explanation, live feeds, HTTP API |
| `src/atc_api/`, `src/atc_context/` | The optional notices and weather service and its sources |
| `src/atc_contracts/`, `atc_data/`, `atc_train/`, `atc_release/` | Manifests, data preparation, training, and replay releases |
| `scripts/` | `dev` (check, test, demo, doctor, train) and model and data tools |
| `tools/` | Native audio capture for macOS, and the optional Raspberry Pi relay |
| `data/` | Tracked manifests, schemas, and tiny approved samples. Large data stays outside Git |
| `docs/` | Product specification, plans, and how-to guides ([index](docs/README.md)) |
| `tests/` | Python tests. The frontend's tests are in its own `tests/` |
| `reports/` | Versioned findings tied to a manifest and run |

## Before you contribute

1. Read the [product context](PRODUCT.md), the [design system](DESIGN.md), and the
   [product requirements](docs/ATC_Plain_English_PRD.md).
2. Use the [delivery plan](docs/PROJECT_PLAN.md) for phase gates, and the
   [resource catalog](docs/RESOURCES.md) before adding a dataset, model, or API.
3. Follow the [data plan](docs/DATA_MANAGEMENT.md) before downloading or labelling
   audio.
4. Read [AGENTS.md](AGENTS.md) before using an AI coding agent.

Audio, corpora, model weights, and run outputs belong in the team shared drive
or an ignored local cache. Never commit credentials or restricted media.
`./scripts/dev check` verifies the frozen training release. `./scripts/dev train
--help` shows the training commands.
