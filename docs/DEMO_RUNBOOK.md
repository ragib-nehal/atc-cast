# Demo runbook

Use this on the demo Mac. It assumes the ignored `.env` from
[`.env.example`](../.env.example), including `ATC_DEMO_MODEL=uwb-lora-fp16` and
`ATC_DEMO_COMPARE_MODEL=base-4bit`.

## 15 minutes before

```sh
./scripts/dev doctor          # every line should be ok; fix any FAIL it names
```

Terminal 1, the backend (it loads and warms both models in about 2 s):

```sh
ATC_OPENSKY=1 ./scripts/dev demo --port 8770
```

Terminal 2, ATCCast:

```sh
cd src/frontend/flightradar_test && npm run dev
```

Optional, for live FAA notices and NYC weather in **U.S. towers** (local only).
See the
[frontend README](../src/frontend/flightradar_test/README.md#notices-and-weather-local-only).
Use terminal 3 for the context service and start terminal 2 with live mode:

```sh
PYTHONPATH=src python3 -m atc_api --airports data/samples/app/airports.geojson
# terminal 2 instead of the plain npm run dev:
cd src/frontend/flightradar_test && \
  VITE_ATC_CONTEXT_API=http://127.0.0.1:8766 npm run dev
```

Tower details label notices and weather as live, or as saved when the service is off.

Open http://127.0.0.1:5173/. Close every other copy of the app. Each open Live
tab polls OpenSky, and anonymous access allows 400 requests a day, about three
hours of one open Live tab.

## Internet

| Needs internet | Works offline |
| --- | --- |
| Live aircraft (OpenSky), map tiles (OpenStreetMap on Live, OpenFreeMap on U.S. towers), live FAA notices and weather | Recordings, transcription, explanations, model comparison, stand-in feed audio |

If the venue network fails, stay on **Recordings**. Everything there runs on the Mac.

## Demo script (about 6 minutes)

1. **Recordings, Recording 1.** Press **Play recording**. Press **Transcribe and
   explain**. "The controller tells CSA 827 to descend to flight level 120." Select
   **CSA 827**, then **120**, and open **Read transcript**: the highlighted words are
   the exact evidence.
2. **Recording 2, the model story.** Transcribe it. The fine-tuned model explains
   "turn right to heading 260°". Press **Compare with untuned model**: the original
   Whisper heard "time wide" and the app withheld the explanation as **Uncertain**.
   The numbers: on 32 recordings the training never saw, word error fell from 70.7%
   to 12.2%, and altitude and heading values went from 2 to 13 of 13 correct. Each
   clip takes under a second on this Mac.
3. **Recording 3, the whole transmission.** "Lufthansa 09H, proceed direct BUMIL"
   is explained part by part: aircraft, then route. Select a part to see its exact
   words. Words outside standard phraseology appear as **Not understood** instead of
   being guessed, and problems (mayday, emergency squawks, "unable") are flagged in
   their own words.
4. **Live.** About 50 real aircraft over Czech airspace from OpenSky. Click one: the
   path it flew since takeoff, the planned destination, whether the flown track
   matches the planned origin, and an altitude profile.
5. **Live New York, from the Raspberry Pi.** Choose "New York (LiveATC, via the
   Raspberry Pi)" and press **Listen live**. Real JFK traffic plays in the page and
   becomes a conversation: **Tower → JetBlue 58** or the reverse, what was said
   (taxiways as letters), and what it means. A plane named on the radio pulses on
   the map; **Show on map** opens its route. Open **Details** for the exact transcript.
6. **JFK tower.** In **U.S. towers**, search "JFK", open it, and press **Listen live**
   in "Live from this tower": the same conversation, in the tower's panel.
7. **Optional: ChatGPT.** Under **Details**, **Read with ChatGPT** gives a second
   reading and possible mishearings, checked against the transcript. Internal
   testing only for LiveATC text; skip it if time is short.

## Before the live part

- The Pi's Chromium is playing a LiveATC JFK feed (Screen Sharing to
  `vnc://192.168.12.213`). Its sound goes to ATCCast, not the Pi's speaker.
- The Mac's own output can be anything (AirPods, Zoom); BlackHole is not used.
- Wait for live traffic: quiet stretches of a minute or two are normal at JFK.

## If something goes wrong

| Symptom | Do this |
| --- | --- |
| "The recording service is unavailable" | The backend is not running. Start terminal 1 and reload the page. |
| Transcription error | Run `./scripts/dev doctor`. A model checksum or the Python environment is the usual cause. |
| No aircraft, "request limit was reached" | OpenSky quota. Talk through Recordings, or add OpenSky client credentials to `.env` and restart. |
| Grey map with no tiles | No internet. Use Recordings. |
| Towers panel says "Live data isn’t reachable" | Terminal 3 (`atc_api`) is not running. The saved snapshot still shows; start it and the page recovers within a minute. |
| No sound | Check the Mac's output device. Audio plays only in this browser, from this Mac. |
| Live NYC says "Quiet" for minutes | Check the Pi tab is still playing (it can pause or ask for a human check). Otherwise talk through Recordings. |
| Live audio silent but text appears | Press Stop listening, then Listen live (the browser needs a click to start audio). |

## Claims to avoid

- Don't say the model "understands ATC" in general. It was adapted to one corpus, UWB-ATCC in Czech airspace, and checked on 32 development clips.
- Don't present the stand-in or simulated channel as live radio.
- Don't present the New York transcription as our model. It is an open-source US ATC
  model (Thomas Eibner, MIT licence) inside our pipeline; our fine-tuned model is the
  Czech one. Our work on the live side: turn splitting, who is speaking, the
  understanding, aircraft linking, the Pi relay, and the interface.
- Who is speaking is a rule, not a measured result: say "the app's best reading".
- Don't present measured numbers as final results. The locked test set has not been opened.
