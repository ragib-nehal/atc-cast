# Run and present the ATCCast demo

ATCCast plays approved recordings, transcribes them on this computer, and
explains what was said. It can also listen to a live U.S. tower that you play
yourself. The quick start is in the [README](../../README.md#run-it). This guide
covers the parts behind it: models, live feeds, demo day, and scope.

Transcription uses MLX, so the backend needs an Apple Silicon Mac with macOS
26 or later for the pinned packages, Python 3.11 or later, and FFmpeg on the
path. The web app runs in any current browser.

## Recordings

Download the [30-clip Hugging Face dataset](https://huggingface.co/datasets/ragib0/atccast-uwb-demo-recordings).
In your shell, set `ATC_DATA_ROOT` to the same absolute path you put in `.env`.
The commands below pin the dataset revision and extract it into that folder.

```sh
mkdir -p "$ATC_DATA_ROOT"
hf download ragib0/atccast-uwb-demo-recordings uwb-v0.1-recording-demo.zip \
  --type dataset --revision 02dabdf1b36aee75680784405e631994a45fd584 \
  --local-dir "$ATC_DATA_ROOT"
unzip "$ATC_DATA_ROOT/uwb-v0.1-recording-demo.zip" -d "$ATC_DATA_ROOT"
```

Use `ATC_DEMO_MANIFEST=app/development.jsonl` with this download. The backend
reads the manifest and WAV files. Reference transcripts stay separate for
review outside the app.

`ATC_DEMO_MANIFEST` picks the manifest, relative to `ATC_DATA_ROOT`. The full
local import also works with `04_splits/uwb-v0.1/development.jsonl`. List clip
IDs in `ATC_DEMO_CLIPS` (or pass `--clip-id` for each) to show them in that
order. The demo bundle selects these three. The selection is qualitative and
cannot measure accuracy.

| Clip | Verified behavior |
| --- | --- |
| `clip_91b57634da687edecab1bdd1` | Explained. The recognized callsign, descent, and flight level agree with the source transcript. |
| `clip_995d08393022b98d172e43ff` | Uncertain. The machine transcription of the heading instruction is incomplete. |
| `clip_c8d562e45a8b9657b6d6f273` | Unsupported. The clip contains a direct-to instruction outside the demo grammar. |

Each transcription saves a private JSON run record under
`06_pipeline_runs/recording-demo/`. The record holds the raw model output, clip
and manifest hashes, evidence spans, and status. The browser receives the
[result contract](../../data/schemas/demo_result.schema.json) without the raw
recognizer diagnostics. To play saved results without the backend, see
[REPLAY_RELEASE.md](REPLAY_RELEASE.md).

## Models

Models live in `$ATC_DATA_ROOT/05_model_cache/<dir>`, and the backend checks
each file's SHA-256 before loading it. The registry is `RECOGNIZERS` in
[`src/atc_input/local_asr.py`](../../src/atc_input/local_asr.py).
`ATC_DEMO_MODEL` picks the default. `ATC_DEMO_COMPARE_MODEL` keeps a second
model loaded, so a listener can run the same clip on both. A feed may set its
own `"model"`.

| Name | What it is | How to get it |
| --- | --- | --- |
| `base-4bit` | Untuned Whisper large-v3-turbo, 4-bit | Download (below) |
| `us-atc-v3-fp16` | Whisper large-v3-turbo with the US ATC LoRA v3 (Thomas Eibner, MIT) merged in. Used for U.S. towers | `scripts/merge_lora_mlx.py` on the published adapter |
| `uwb-lora-fp16`, `-q8`, `-q4` | Our fine-tune on English speech from Czech airspace ([report](../reports/whisper-turbo-uwb-v0.1.md)) | Download the merged `fp16` model [below](#the-czech-fine-tune). Use `scripts/quantize_mlx_whisper.py` to build `q8` or `q4` locally. |

Download the untuned model once:

```sh
model_revision=0f058d38170d183f9fdee07908f5b515d91793a8
model_dir="$ATC_DATA_ROOT/05_model_cache/whisper-large-v3-turbo-4bit/$model_revision"
hf download mlx-community/whisper-large-v3-turbo-4bit config.json model.safetensors \
  --revision "$model_revision" --local-dir "$model_dir"
mv "$model_dir/model.safetensors" "$model_dir/weights.safetensors"
```

Use `ATC_DEMO_COMPARE_MODEL=base-4bit` to load it alongside the fine-tune.
Measurements are in [the app model comparison](../reports/app-model-comparison-2026-12-03.md).

The Czech model is the project's own fine-tune. On U.S. audio it invented
words, because it only ever heard Czech airspace. U.S. feeds therefore use the
US ATC model, or the untuned one.

### The Czech fine-tune

The team Drive's `ATC-Plain-English / 05_model_cache` folder holds two things:

| Folder | Files | Use |
| --- | --- | --- |
| `whisper-large-v3-turbo-uwb-v0.1-lora-mlx-fp16/` | `config.json`, `weights.safetensors` (1.6 GB), `receipt.json` | The merged model the app loads |
| `uwb-v0.1-lora-adapter/` | `adapter_model.safetensors`, `adapter_config.json` | Optional. Shows where the model came from; the app doesn't load it |

The merged model was built with PyTorch and PEFT on
`openai/whisper-large-v3-turbo@41f01f3`, then converted to MLX. `receipt.json`
records the adapter hash, the software versions and the file checksums. Copy
the folder as it is. Don't merge the adapter again with
`scripts/merge_lora_mlx.py`: a fresh MLX merge gives different bytes, and the
checksum check refuses to load it.

1. Download the published checkpoint and conversion receipt into the app's
   model cache. The command pins the release revision.

   ```sh
   model_dir="$ATC_DATA_ROOT/05_model_cache/whisper-large-v3-turbo-uwb-v0.1-lora-mlx-fp16"
   hf download ragib0/atccast-whisper-large-v3-turbo-uwb-mlx-fp16 \
     config.json weights.safetensors receipt.json \
     --revision 87ad72841043dee3920af2e9dc12287d0fb8c10e --local-dir "$model_dir"
   ```

2. Check the download:

   ```sh
   cd "$ATC_DATA_ROOT/05_model_cache/whisper-large-v3-turbo-uwb-v0.1-lora-mlx-fp16"
   shasum -a 256 config.json weights.safetensors
   # b34fc29e4e11e0a25e812775dd67f4dd16fc2c8eb43d28ae25ff7d660ecb6379  config.json
   # 084198c6da2885317d0d5b67abb9f406763db73db9204d2944480c0c39130ebb  weights.safetensors
   ```

   If you also download the adapter, its `adapter_model.safetensors` should
   match the SHA-256 in [the report](../reports/whisper-turbo-uwb-v0.1.md)
   (`91a112fe…`).

3. In `.env`, set `ATC_DEMO_MODEL=uwb-lora-fp16` and
   `ATC_DEMO_COMPARE_MODEL=base-4bit`, and leave `ATC_DEMO_MODEL_DIR` empty.
   A path in `ATC_DEMO_MODEL_DIR` replaces the model's folder, and the checksum
   check then fails.

4. Run `./scripts/dev doctor`. It should report
   `Model uwb-lora-fp16 (selected): files verified`. Until `q8` and `q4` are
   made, it also warns that their files are missing.

The [published model card](https://huggingface.co/ragib0/atccast-whisper-large-v3-turbo-uwb-mlx-fp16)
documents the ATCCast fine-tune's CC BY-NC-SA 4.0 license and includes
OpenAI's MIT notice for the base model. The
[release decision](../project/PROJECT_PLAN.md#december-10-decision-on-the-czech-model-release)
lists the approved files.

### The US ATC model

Live U.S. feeds use `us-atc-v3-fp16`: Thomas Eibner's MIT-licensed
[US ATC LoRA v3](https://huggingface.co/thomaseibner/whisper-large-v3-turbo-us-atc-v3)
merged into Whisper large-v3-turbo. The project doesn't redistribute the merged
weights, so build them once on your Mac. You need about 3.3 GB free, and the
merge takes a few minutes.

1. Download the base model and the adapter at their pinned revisions:

   ```sh
   work="$ATC_DATA_ROOT/01_source_downloads/us-atc-v3"
   hf download mlx-community/whisper-large-v3-turbo config.json weights.safetensors \
     --revision a4aaeec0636e6fef84abdcbe3544cb2bf7e9f6fb --local-dir "$work/base"
   hf download thomaseibner/whisper-large-v3-turbo-us-atc-v3 \
     adapter_config.json adapter_model.safetensors \
     --revision d1ec48290647ea6daf0602c48ef77c7d288d5983 --local-dir "$work/adapter"
   ```

2. Merge them into the app's model cache:

   ```sh
   .venv/bin/python scripts/merge_lora_mlx.py --base "$work/base" --adapter "$work/adapter" \
     --out "$ATC_DATA_ROOT/05_model_cache/whisper-large-v3-turbo-us-atc-v3-mlx-fp16"
   ```

   It should print `merged 232 tensors at scale 2.0; weights 0b2cc87d29a3`. The
   script merges on the CPU on purpose: a GPU merge rounds differently, and the
   checksum check refuses it.

3. Run `./scripts/dev doctor`. It should report
   `Model us-atc-v3-fp16: files verified`. You can then delete `$work`.

A feed uses this model when its entry in the feed list sets
`"model": "us-atc-v3-fp16"`.

## Aircraft and routes

Aircraft positions are off by default. To show OpenSky Network positions, set
`ATC_OPENSKY=1` in `.env`, or pass `--opensky`. Read and keep
[OpenSky's terms](https://opensky-network.org/about/terms-of-use) first. The
server requests one bounding box per area and keeps the result in memory only.
It polls every 30 s anonymously (400 credits a day, about three hours of one
open Live tab). With `OPENSKY_CLIENT_ID` and `OPENSKY_CLIENT_SECRET` it polls
every 10 s.

Select an aircraft on the map to open its flight. The map shows:
- the path flown since takeoff;
- a dashed line to its listed destination (not the path it will fly);
- the planned airports;
- an altitude profile.

Planned routes come from a local, pinned clone of
[Virtual Radar Server standing data](https://github.com/vradarserver/standing-data)
(CC0) in `$ATC_DATA_ROOT/01_source_downloads/vrs_standing_data`, or
`--standing-data`. Without it, only the flown track shows.

A transmission is linked to an aircraft only when it was heard live and its
callsign exactly matches one OpenSky reports near the feed. That aircraft then
pulses for 15 s, and its route is drawn for 5 minutes, for up to six heard
aircraft. A one-digit near miss is shown only as "possibly", and the heard
callsign is never replaced. Replayed recordings are never linked.

## Live feeds

Feeds are listed in a private file, `$ATC_DATA_ROOT/00_governance/live_feeds.json`
(or `--live-feeds`), which is never committed.
[`data/samples/live_feeds.example.json`](../../data/samples/live_feeds.example.json)
shows the format. Each feed must name its permission evidence, and a feed
without it is refused.

`kind` is `live` for a stream URL and `standin` for a local file. Only `live`
transmissions can be linked to aircraft. U.S. feeds use `"phraseology": "faa"`.

Each feed has one ffmpeg connection to its source. The server splits the audio
into transmissions and transcribes and explains each one on this computer. Each
transmission's clip and record, including raw model output, are saved under
`06_pipeline_runs/live/<feed>/<date>/`. Audio goes only to the browser on this
computer. The connection closes 60 s after the last listener leaves.

### Listening to an approved LiveATC feed

A feed whose `source` is `device:<audio input name>` records an audio input on
this computer instead of a stream. This is how ATCCast hears LiveATC. There is
one ordinary listener connection. LiveATC's November 27 permission covers
on-device playback and transcription for JFK, LGA, and EWR. Credit LiveATC.net,
use it for noncommercial testing, and avoid excessive connections. The
permission excludes rebroadcast and public redistribution of the audio.

1. Route your system's audio output into a virtual input device. On a Mac,
   install BlackHole and set the sound output to **BlackHole 2ch**. The app plays
   the feed back on your headphones or speakers itself (set `ATC_MONITOR_OUTPUT`
   to choose the device).
2. Play the tower's stream on liveatc.net in your browser, as a normal listener.
3. In ATCCast **Live**, choose the device feed. Set **Tower playing** to the
   approved tower you're playing, then press **Listen live**. You can
   also start from **U.S. towers**: a tower's **Listen live** opens Live already
   tuned and waits for you. The Channel card links to that tower on LiveATC.

The capture device hears whatever stream is playing, so the app can't tell which
tower it is. That is why you choose it. The map moves to the tower, OpenSky polls a
box of about 1.1 square degrees around it, and heard callsigns are matched against
those aircraft. A tower inside an existing area (KJFK, KLGA, KEWR) keeps that area.
The server keeps at most four tuned areas, and polls an area only while a page
shows it.

Some notes on audio:
- You hear a device feed only while listening, because the system output goes
  to the virtual device.
- Your volume keys change what you hear. Transcription uses a separately
  normalised copy.
- Don't mute the virtual device, or transcription gets silence.
- If playback is quiet even at full volume, raise the speakers' own level. On a
  Mac this is in Audio MIDI Setup.

On a Mac, device feeds are captured by a small native helper,
[`tools/macos_capture/capture.swift`](../../tools/macos_capture/capture.swift),
built once with `swiftc` into `~/.cache/atc-cast/`. ffmpeg's own avfoundation
input lost 16% of the audio in small chunks, and the helper lost none. Without
`swiftc` the app falls back to ffmpeg, and `./scripts/dev doctor` warns.

### Raspberry Pi relay (optional)

A Raspberry Pi on the same network can play a stand-in feed, so your
computer's audio stays free. Audio crosses from the Pi to the Mac. Use this
prototype with staged audio or a source cleared for that transfer.

```
Pi: Chromium plays stand-in audio -> PipeWire virtual speaker "atc_feed" -> atc_relay.py
                                                           | 16 kHz mono WAV, LAN only, token
Computer: ATCCast feed "nyc-pi" (an ordinary stream feed) -> transcribe, explain, map
```

[`tools/pi_relay/`](../../tools/pi_relay/) holds three files:
- `atc-feed.conf`: the virtual speaker, set as the Pi's default output;
- `atc_relay.py`: one recording shared by all listeners. The first listener starts it, and it stops 60 s after the last one leaves;
- `atc-relay.service`: a systemd user service that restarts itself.

The relay requires a token, kept in `~/.config/atc-relay/token` on the Pi with
mode 0600. The private `live_feeds.json` holds the URL with the token, and the
app never sends a feed's source to the browser.

To listen:
1. Open the Pi's desktop through screen sharing.
2. Play the stand-in audio in Chromium.
3. In ATCCast, choose the Pi feed.

### How a live clip becomes a conversation

- **Model.** U.S. feeds use `us-atc-v3-fp16`. A feed may set `"prompt"` with fixed
  station and runway names as decode-time context. Callsigns and flight numbers are
  never passed, because Whisper recombined them into callsigns nobody said. Output is
  capped at 10 tokens per second of audio, so a loop is cut short.
- **Where one speaker stops.** A transmission ends after 0.4 s of quiet or 60 ms of
  digital silence (the squelch closing). Inside a clip, a sentence that opens with a
  callsign or station call starts a new turn.
- **Who is speaking.** This is a disclosed rule (`phrasing_rule_unverified`), not a
  measured result.
  - It reads first where the callsign sits. Controllers open with it. Pilots end a
    readback with it, or call a station first.
  - Otherwise it reads content cues: clearances and instructions mean the
    controller; requests and reports mean the pilot.
  - A shortened callsign ("24 heavy") is matched to one heard in full on the channel
    in the last 5 minutes, only when exactly one matches.
- **What it means.** Ground phrases are understood: hold short, cross, taxi via,
  give way, expedite, wind, partial frequencies, and more. Taxiways show as letters
  (Hotel → H). The exact transcript stays under Details.
- **Hearing it.** Pages play raw PCM through Web Audio with a 0.25 s buffer, so the
  audio arrives before the text.

### ChatGPT reading (internal testing)

A feed with `"external_processing": "chatgpt_transcript_text"` and an
`external_processing_basis` file shows **Read with ChatGPT**. Only the transcript
text, the rule-based reading, and nearby callsigns are sent, to the listener's own
ChatGPT account. Audio is never sent. Remove the two keys to turn it off.

## Demo day

### 15 minutes before

```sh
./scripts/dev doctor          # every line should be ok; fix any FAIL it names
```

`doctor` checks:
- the Python environment and MLX;
- every registered model's checksums;
- the demo clips and the feed list;
- ffmpeg, route data, the port, and Node.

Start the three terminals from the [README](../../README.md#run-it), with
`ATC_OPENSKY=1` for aircraft, then open http://127.0.0.1:5173/.

Close every other copy of the app, because each open Live tab polls OpenSky.
Before the live part, start the LiveATC stream and wait for traffic. Quiet
stretches of a minute or two are normal.

| Needs internet | Works offline |
| --- | --- |
| Live aircraft (OpenSky), map tiles, LiveATC, live FAA notices and weather | Recordings, transcription, explanations, model comparison, stand-in feed audio |

If the venue network fails, stay on **Recordings**. Everything there runs locally.

### Script (about 6 minutes)

1. **Recordings, Recording 1.** Press **Play recording**, then **Transcribe and
   explain**: "The controller tells CSA 827 to descend to flight level 120." Select
   **CSA 827**, then **120**. Open **Read transcript** to show that the highlighted
   words are the exact evidence.
2. **Recording 2, the model story.** Transcribe it. The fine-tuned model explains
   "turn right to heading 260°". Press **Compare with untuned model**: the original
   Whisper heard "time wide", and the app withheld the explanation as **Uncertain**.
   - Word error rate on 32 recordings the training never saw fell from 70.7% to 12.2%.
   - Altitude and heading values went from 2 to 13 of 13 correct.
3. **Recording 3, the whole transmission.** "Lufthansa 09H, proceed direct BUMIL" is
   explained part by part.
   - Words outside standard phraseology appear as **Not understood** instead of
     being guessed.
   - Problems such as mayday, emergency squawks and "unable" are flagged in their
     own words.
4. **Live, a U.S. tower.** With the tower's LiveATC stream playing, press **Listen
   live**.
   - Real traffic becomes a conversation, such as **Tower → JetBlue 58**: what was
     said, then what it means.
   - A plane named on the radio pulses on the map.
   - **Show on map** opens its route.
5. **U.S. towers.** Search for the same tower, open it, and show the same
   conversation in its panel. Show its notices and weather.
6. **Optional: ChatGPT.** Under **Details**, **Read with ChatGPT** gives a second
   reading, checked against the transcript. It is for internal testing only, so skip
   it if time is short.

### If something goes wrong

| Symptom | Do this |
| --- | --- |
| "The recording service is unavailable" | The backend is not running. Start it and reload the page. |
| Transcription error | Run `./scripts/dev doctor`. A model checksum or the Python environment is the usual cause. |
| No aircraft, "request limit was reached" | OpenSky quota. Talk through Recordings, or add OpenSky client credentials to `.env` and restart. |
| Grey map with no tiles | No internet. Use Recordings. |
| Towers panel says "Live data isn’t reachable" | `atc_api` is not running. The saved snapshot still shows. Start it, and the page recovers within a minute. |
| No sound | Check the output device. Audio plays only in this browser. |
| Live says "Quiet" for minutes | Check the LiveATC stream is still playing (it can pause or ask for a human check). |
| Live text appears but no audio | Press Stop listening, then Listen live. The browser needs a click to start audio. |

### Claims to avoid

- Don't say the model "understands ATC" in general. It was adapted to one corpus,
  UWB-ATCC in Czech airspace, and checked on 32 development clips.
- Don't present the stand-in or simulated channel as live radio.
- Don't present U.S. transcription as our model. It is Thomas Eibner's open-source
  US ATC model inside our pipeline. Our fine-tuned model is the Czech one.
- Who is speaking comes from a rule, not a measured result. Say "the app's best
  reading".
- Don't present measured numbers as final results. The locked test set has not been
  opened.

## Scope

The rules explain controller instructions with an explicit value:
- climb, descend, or maintain, with a flight level or feet;
- fly or turn a heading, with an exact value in degrees;
- the ground phrases listed above.

Missing details, garbled transcripts, competing instructions, and unsupported
clauses can withhold the explanation. The speech thresholds are screening
heuristics, and a plausible-looking transcript can still contain a wrong callsign
or value. This is a qualitative educational prototype. It is not an operational
aid.

To rebuild the basemap, download the two Natural Earth files listed in
`scripts/build_basemap.py` and run `python3 scripts/build_basemap.py <dir>`.
