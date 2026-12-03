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

Open http://127.0.0.1:5173/. Close every other copy of the app. Each open Live
tab polls OpenSky, and anonymous access allows 400 requests a day, about three
hours of one open Live tab.

## Internet

| Needs internet | Works offline |
| --- | --- |
| Live aircraft (OpenSky), map tiles (OpenStreetMap) | Recordings, transcription, explanations, model comparison, stand-in feed audio |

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
5. **Listen live.** The stand-in feed runs approved recordings through the real
   live engine. Transmissions are detected automatically, partial text appears while
   they're spoken, and each one becomes a flight strip with **Replay**. Point out the
   label: stand-ins are never linked to aircraft flying now.
6. **U.S. towers.** Search "JFK". Live NYC audio is the next step: LiveATC has given
   written permission for JFK, LGA, and EWR, and the engine is ready once they
   provide server access (see [the plan](DEMO_PLAN.md)).

## If something goes wrong

| Symptom | Do this |
| --- | --- |
| "The recording service is unavailable" | The backend is not running. Start terminal 1 and reload the page. |
| Transcription error | Run `./scripts/dev doctor`. A model checksum or the Python environment is the usual cause. |
| No aircraft, "request limit was reached" | OpenSky quota. Talk through Recordings, or add OpenSky client credentials to `.env` and restart. |
| Grey map with no tiles | No internet. Use Recordings. |
| No sound | Check the Mac's output device. Audio plays only in this browser, from this Mac. |

## Claims to avoid

- Don't say the model "understands ATC" in general. It was adapted to one corpus, UWB-ATCC in Czech airspace, and checked on 32 development clips.
- Don't present the stand-in or simulated channel as live radio.
- Don't present measured numbers as final results. The locked test set has not been opened.
