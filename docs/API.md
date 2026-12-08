# Local HTTP API

ATCCast talks to two local Python services. Both bind to `127.0.0.1` only and
answer only their own loopback `Host`. In development, Vite proxies an
allowlist of these paths (`vite.config.js`), so the browser sees one origin.

## Recording and live service (`./scripts/dev demo`, port 8770)

Source: [`src/atc_input/web.py`](../src/atc_input/web.py). POST requests must
come from the same origin. Errors are JSON `{"error": "<message for the listener>"}`.

### Recordings

| Method | Path | Returns |
| --- | --- | --- |
| GET | `/api/clips` | The manifest's clips, in display order |
| GET | `/api/model` | The loaded recognizer(s) and their provenance labels |
| POST | `/api/clips/<clip_id>/process[?model=<name>]` | Transcribes and explains one clip, and saves a run record ([result contract](../data/schemas/demo_result.schema.json)) |
| GET | `/audio/<clip_id>` | The clip's WAV, checksum-verified against the manifest (supports `Range`) |

### Live

| Method | Path | Returns |
| --- | --- | --- |
| GET | `/api/live/feeds` | Feeds: the simulated channel plus the private feed list, with airports and map box |
| POST | `/api/live/feeds/<feed>/tower` | Body `{"icao": "KDEN"}`. Tunes a device feed to a U.S. tower and returns the feed |
| GET | `/api/live/events?feed=<feed>` | Server-sent events: partial transcripts, then each finished transmission |
| GET | `/api/live/feeds/<feed>/pcm` | Raw 16 kHz mono 16-bit PCM for low-latency playback |
| GET | `/api/live/feeds/<feed>/audio` | The same feed as a WAV stream (used only by the old UI; removal planned) |
| GET | `/api/live/clips/<feed>/<YYYY-MM-DD>/<run_id>.wav` | One saved live transmission, for Replay |
| GET | `/api/aircraft[?region=<name>]` | OpenSky aircraft in the area, or `{"status": "disabled"}` when OpenSky is off |
| GET | `/api/flight/<icao24>[?region=<name>]` | One aircraft's flown track, planned route, and airline |

### ChatGPT reading (opt-in, listener's own account)

| Method | Path | Returns |
| --- | --- | --- |
| GET | `/auth/chatgpt/start` | Redirect to ChatGPT sign-in |
| GET | `/auth/callback` | Sign-in return page (its query string is never logged) |
| GET | `/api/chatgpt/status` | Signed-in state and the chosen model |
| GET | `/api/chatgpt/models` | Models available to the account |
| POST | `/api/chatgpt/model` | Body `{"model": "<slug>"}`. Chooses the model |
| POST | `/api/chatgpt/signout` | Ends the session (no button calls it yet) |
| POST | `/api/clips/<clip_id>/interpret?run=<run_id>` | A second reading of a saved run's transcript text, if its source allows it |
| POST | `/api/live/feeds/<feed>/interpret?day=<date>&run=<run_id>` | The same for a live transmission, if the feed opts in |

Only transcript text and the rule-based reading are sent, never audio. Every
part of the reply is checked against the transcript before it is shown. The raw
reply is saved beside the run as `<run_id>.chatgpt.json`.

## Notices and weather (`python -m atc_api`, port 8766, optional)

Source: [`src/atc_api/main.py`](../src/atc_api/main.py).

| Method | Path | Returns |
| --- | --- | --- |
| GET | `/api/context?region=<id>` | FAA notices, weather, and airport layers for one region, cached locally |

Vite proxies `/api/context` only when `VITE_ATC_CONTEXT_API` is set. Otherwise
the app shows the saved snapshot. See [LIVE_DATA_INTEGRATION.md](LIVE_DATA_INTEGRATION.md).
