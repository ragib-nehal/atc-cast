# Run the recorded ATC demo

The local app plays approved recordings, generates a fresh machine transcript,
and explains one supported instruction. The demo reads its audio manifest and
WAV files. The separate reference transcripts are used for review outside the app.

## Setup

Use an Apple Silicon Mac with Python 3.11 or later and FFmpeg on the path.
Extract `uwb-v0.1-recording-demo.zip` from the restricted team dataset folder
into its own directory outside the Git checkout.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -e '.[local-asr]'

export ATC_DATA_ROOT="/path/to/extracted/demo"
model_dir="$ATC_DATA_ROOT/05_model_cache/whisper-large-v3-turbo-4bit"
hf download mlx-community/whisper-large-v3-turbo-4bit config.json model.safetensors \
  --revision 0f058d38170d183f9fdee07908f5b515d91793a8 --local-dir "$model_dir"
mv "$model_dir/model.safetensors" "$model_dir/weights.safetensors"

atc-demo --data-root "$ATC_DATA_ROOT" --manifest app/development.jsonl \
  --model-dir "$model_dir"
```

Download and rename the weights once. The server verifies their SHA-256 before
loading the pinned [Whisper checkpoint](https://huggingface.co/mlx-community/whisper-large-v3-turbo-4bit/tree/0f058d38170d183f9fdee07908f5b515d91793a8).
Open `http://127.0.0.1:8765/`, choose a clip, press play, and choose **Transcribe
and explain**. Transcription runs locally. Pick a different `--port` if necessary.

The full local import also works with `--manifest 04_splits/uwb-v0.1/development.jsonl`.
Pass `--clip-id` for each recording to show, in display order. The demo bundle
selects the three clips below. Their selection is qualitative, so it cannot
measure model accuracy.

| Clip | Verified behavior |
| --- | --- |
| `clip_91b57634da687edecab1bdd1` | Explained. The recognized callsign, descent, and flight level agree with the source transcript. |
| `clip_995d08393022b98d172e43ff` | Uncertain. The machine transcription of the heading instruction is incomplete. |
| `clip_c8d562e45a8b9657b6d6f273` | Unsupported. The clip contains a direct-to instruction outside the demo grammar. |

## Views

The app opens on **Live** with the world map and a simulated channel.
**Listen live** focuses the recording region and replays the approved clips on a
timeline. While each clip plays, the local model transcribes the audio heard
so far and the page shows the partial transcript. Each transmission then ends
with the normal saved result. Partial transcripts are not saved or explained.
**Recordings** has the single-clip player described above. The design rules
are in [DESIGN.md](../DESIGN.md).

Aircraft positions are off by default. To show OpenSky Network positions for
the region, set `ATC_OPENSKY=1` in `.env`, or pass `--opensky` to `atc-demo`.
The server then requests one bounding box from OpenSky and keeps the result in
memory only. It polls every 30 s anonymously, or every 10 s when
`OPENSKY_CLIENT_ID` and `OPENSKY_CLIENT_SECRET` hold OAuth2 client credentials.
Read and keep OpenSky's terms before you enable this. A transmission is linked
to an aircraft only when it was heard live and its verified callsign exactly
matches. Replayed recordings are never linked.

Select an aircraft on the map, or in **Find an aircraft**, to open its flight.
The map zooms to fit the route. It shows the path flown since takeoff from
OpenSky's track endpoint, a dashed line from the aircraft to its planned
destination, and the planned airports. The card shows the airline and
aircraft type when known, an altitude profile, and whether the flown track
starts at the planned origin. Planned routes come from a local, pinned clone
of [Virtual Radar Server standing data](https://github.com/vradarserver/standing-data)
(CC0). Clone it into `$ATC_DATA_ROOT/01_source_downloads/vrs_standing_data`,
or pass `--standing-data`. Without it, the card shows only the flown track.

### Live feeds

Live feeds are listed in a private file,
`$ATC_DATA_ROOT/00_governance/live_feeds.json` (or pass `--live-feeds`). It is
never committed. [`data/samples/live_feeds.example.json`](../data/samples/live_feeds.example.json)
shows the format. Each feed must name its permission evidence; a feed without
it is refused. `kind` is `live` for a stream URL and `standin` for a local
file. Only `live` transmissions can be linked to aircraft. NYC feeds use
`"phraseology": "faa"` and `"region": "New York area"`.

Choose the feed in the Live view and press **Listen live**. The server opens
one ffmpeg connection to the source, splits the audio into transmissions, and
transcribes and explains each one on this computer. Each transmission's clip
and record, including the raw model output, are saved under
`06_pipeline_runs/live/<feed>/<date>/`. The audio is relayed only to the
browser on this machine. The connection closes 60 s after the last listener
leaves.

#### Live audio from this Mac (BlackHole)

A feed whose `source` is `device:<audio input name>` (for example
`device:BlackHole 2ch`) records a macOS audio input instead of a stream. Use it
for LiveATC NYC (the chosen route; server access is not being pursued):

1. Set the Mac's sound output to BlackHole 2ch. The app plays the feed back
   on your headphones or speakers itself.
2. Play the JFK, LGA, or EWR feed on liveatc.net in your browser as a normal listener.
3. In ATCCast **Live**, choose "New York (LiveATC)" and press
   **Listen live**.

Each live transmission is labelled with who is talking to whom, from where the
callsign sits: controllers open with it, pilots end a readback with it or call a
station first ("Kennedy tower, Delta 405"). This is a disclosed phrasing rule
(`phrasing_rule_unverified`); anything else stays "speaker unclear". A heard
callsign that exactly matches an aircraft OpenSky reports near the feed links to
it on the map, and that aircraft pulses for 15 s. Its flown path and planned route
are drawn for 5 minutes without a click, for up to six heard aircraft at a time. A one-digit near miss is shown
only as "possibly", and the heard callsign is never replaced. The map key (top left) explains
the lines: solid is the path flown so far; dashed points to the flight's listed destination
and is not the path it will fly. "All symbols" lists the rest.

The capture device hears whatever LiveATC stream is playing, so the app cannot tell
which tower it is. To listen to another U.S. tower, play its LiveATC stream and set
**Tower playing** next to Listen live (any of the 583 FAA towers in
`src/data/towers.json`). The map moves there, OpenSky positions come from a box of
about 1.1 square degrees around the tower (one credit per request, like New York), and
heard callsigns are matched against those aircraft. A tower inside an existing area
(KJFK, KLGA, KEWR) keeps that area. The server keeps at most four tuned areas, and an
area is polled only while a page shows it. Another open tab sees the change after a
reload. Known limit: the shortened-callsign rule recognizes the station words
"Kennedy" and "New York" only; elsewhere it falls back to tower, ground and approach.

From **U.S. towers**, a tower's panel has **Listen live**. It opens Live already tuned
to that tower (the same as choosing it in Tower playing) and waits. Nothing is heard
until you press Listen live there. The Channel card links to that tower on LiveATC
so you can start its stream.

Device feeds are captured by a small native helper,
[`tools/macos_capture/capture.swift`](../tools/macos_capture/capture.swift),
built once with `swiftc` into `~/.cache/atc-cast/`. ffmpeg's avfoundation input
lost 16% of BlackHole audio in small chunks (25.3 s of audio in 30 s), which
sounded choppy and sped up and pushed Whisper into repetition loops; the helper
lost none over the same 30 s. Without `swiftc` the app falls back to ffmpeg, and
`./scripts/dev doctor` warns.

Device feeds are played by the app itself on headphones or speakers (never
BlackHole); set `ATC_MONITOR_OUTPUT` to a device name to choose. Capture uses
dynamic normalisation instead of a fixed gain, which clipped LiveATC audio.

You hear a device feed only while listening: the Mac's output goes to BlackHole,
so nothing reaches the speakers until the app captures it and plays it back. The
app plays a separate ffmpeg output taken before the normaliser, so the Mac's volume
keys (which set BlackHole's level) change what you hear, and voices keep their
natural loudness. Transcription uses the normalised output, so its level stays
steady; don't mute BlackHole or turn it nearly to zero, or transcription gets
silence. The speakers' own level stays where it was before the output was switched
to BlackHole: if playback is quiet even at full volume, raise it in Audio MIDI Setup.
The Channel card names the model transcribing the feed (its full provenance label
on hover). The US ATC model is one model: Whisper large-v3-turbo with the US ATC
LoRA merged into its weights.

A feed may set `"prompt"`: fixed station and runway names passed to Whisper as
context. Nearby callsigns are not passed, because Whisper recombined them into
callsigns nobody said.

A feed may set `"model"` to a loaded recognizer. The NYC feed uses `base-4bit`:
on real JFK audio the untuned model gave correct US callsigns and plain English,
while the UWB-tuned model, trained only on Czech airspace, invented words. Load
it with `ATC_DEMO_COMPARE_MODEL=base-4bit`.

There is one ordinary connection to LiveATC, and no audio leaves this Mac.
LiveATC's November 27 permission covers transcription and local processing.
The device is found by name each time.

A feed with `"external_processing": "chatgpt_transcript_text"` and an
`external_processing_basis` file shows **Read with ChatGPT** on its live
strips. Only the transcript text, the rule-based reading, and nearby callsigns
are sent, to the listener's own ChatGPT account. The NYC feed is opted in for
internal testing only, not for the demo. Remove the two keys to turn it off.

To rebuild the basemap, download the two Natural Earth files listed in
`scripts/build_basemap.py` and run `python3 scripts/build_basemap.py <dir>`.

## Demo day

Run `./scripts/dev doctor` first. It checks the Python environment, MLX, every
registered model's checksums, the demo clips, ffmpeg, the feed list, route data,
the port, and Node, and names the fix for anything that fails.

`ATC_DEMO_MODEL` selects the recognizer (default `base-4bit`; the demo uses the
fine-tuned `uwb-lora-fp16`). `ATC_DEMO_COMPARE_MODEL` keeps a second recognizer
loaded so a listener can run the same clip on both. The server loads and warms
both at startup. Measurements are in
[the app model comparison](../reports/app-model-comparison-2026-12-03.md).

## Scope and outputs

The first rules cover one controller instruction using a compact, uppercase
three-letter callsign designator followed by a number, or that designator
with a final letter. Supported instructions are climb, descend, or maintain
with an explicit flight level or feet, and a fly or turn heading with an
exact value in degrees. Missing details, garbled transcripts, competing
instructions, and unsupported clauses can withhold the explanation. The
prototype's speech thresholds are screening heuristics. A plausible-looking
transcript can still contain a wrong callsign or value.

Each click saves a private JSON run record under `06_pipeline_runs/recording-demo/`,
including the raw model output, clip and manifest hashes, evidence spans, and
status. The browser receives the [result contract](../data/schemas/demo_result.schema.json)
without the additional raw recognizer diagnostics from the stored record.
This is a qualitative educational prototype using recorded clips.

## Raspberry Pi relay (preferred for NYC)

A Raspberry Pi on the same network plays the feed instead of the Mac, so the
Mac's audio stays free (Zoom, headphones) and nothing depends on BlackHole.

```
Pi: Chromium plays LiveATC -> PipeWire virtual speaker "atc_feed" -> atc_relay.py
                                                           | 16 kHz mono WAV, LAN only, token
Mac: ATCCast feed "nyc-pi" (an ordinary stream feed) -> transcribe, explain, map
```

Files in [`tools/pi_relay/`](../tools/pi_relay/): `atc-feed.conf` (the virtual
speaker, made the Pi's default output), `atc_relay.py` (standard library; one
recording shared by all listeners, started by the first and stopped 60 s after
the last), and `atc-relay.service` (systemd user service, restarts itself).
The relay requires a token kept in `~/.config/atc-relay/token` on the Pi (0600);
the private `live_feeds.json` holds the URL with it, and the app never sends a
feed's source to the browser.

Measured on a tone: 19.5 s of audio over 20.2 s of wall time (startup only),
no dropouts. To start listening, open the Pi's desktop (Screen Sharing to
`vnc://<pi address>`), press play on the LiveATC JFK feed in Chromium, then
choose "New York (LiveATC, via the Raspberry Pi)" in ATCCast. If LiveATC asks
for a human check, a person answers it; nothing automates or bypasses it.
There is still one ordinary listener connection to LiveATC, and the audio
travels only between the team's own devices.

## How a live clip becomes a conversation (December 3)

- **Model.** NYC feeds use `us-atc-v3-fp16` (see [RESOURCES](RESOURCES.md)) with station
  and airline names, never flight numbers, as decode-time context. Decoding uses
  Whisper's temperature fallback and caps output at 10 tokens per second of audio, so
  a loop is cut short.
- **Where one speaker stops.** A transmission ends after 0.4 s of quiet or 60 ms of
  digital silence (the squelch closing on LiveATC audio). Inside a clip, the US model's
  "!" marks and sentences that open with a callsign or station call, or follow one
  that ended with a callsign, start a new turn.
- **Who is speaking.** First from where the callsign sits; otherwise from content cues
  (clearances and instructions: controller; requests, reports, first person: pilot).
  A shortened callsign ("24 heavy") is matched to one heard in full on the channel in
  the last 5 minutes, only when exactly one matches, and is marked as such. All of this
  is disclosed as unverified.
- **What it means.** Ground phrases are understood: hold short, cross, taxi via,
  turn onto, stay on, give way, follow, remain clear, expedite, number in sequence,
  wind, caution, partial frequencies ("monitor ground point niner"). Taxiways are
  shown as letters (Hotel → H, Alpha 8 → A8); the exact transcript stays under Details.
- **Hearing it.** Pages play raw PCM through Web Audio with a 0.25 s buffer, so the
  audio comes before the text; the MP3 relay lagged several seconds.
- **Where.** Live tab (conversation view) and the JFK tower's details panel.
