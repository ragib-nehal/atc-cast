# ATC Plain English design

The demo frontend has two views over the same components. Code lives in
[`src/atc_input/demo_assets/`](src/atc_input/demo_assets/). Product rules come from
[PRODUCT.md](PRODUCT.md). This file records how the interface applies them.

## Views and the decision behind them

| View | Job | Leads with |
| --- | --- | --- |
| **Live** (default, `#live`) | What is flying here, and what is being said now | The airspace map, then the channel |
| **Recordings** (`#recordings`) | Study one recording until you understand it | The player, then the result. The map sits beside it as a locator and browser |

Map-first and listening-first layouts were compared on the same DOM with the
same three real clips. On a 1440×900 screen, map-first pushed **Play recording**
to 945 px, below the fold. On a 390×844 phone it sat at the bottom edge, and
the explanation was 840–890 px down the page. Listening-first kept Play on the
first screen at both sizes and the explanation within one screen of scrolling.
With one verified region and three clips, the map adds a click before every
listen. **Recordings is therefore listening-first.** **Live is map-first**: there
the map is the content, since it shows where aircraft are while the channel plays.

## Color roles

| Token | Hex | Role |
| --- | --- | --- |
| `--water` / `--land` / `--coast` / `--border` | `#e2e9ed` / `#fbfbf8` / `#b8c4cb` / `#c5ced3` | Basemap only. Quiet at world scale |
| `--ink` / `--ink-2` | `#15212b` / `#4a5864` | Text hierarchy. Aircraft glyphs use `--ink` |
| `--signal` / `--signal-ink` / `--signal-wash` | `#a01a5f` / `#7d1149` / `#f7e4ee` | Aeronautical-chart magenta: selection, verified coverage, playhead, on air, evidence |
| `--focus` | `#1b58c9` | Keyboard focus only. Never used for selection |
| `--explained`, `--uncertain`, `--unsupported` (+ `-wash`) | `#1c6644`, `#7a4f00`, `#44515c` | Result states. Always shown with an icon and the word |
| `--error` | `#a3271b` | Failures that need an action |

## Type

- **Atkinson Hyperlegible Next** for all interface text. Scale `.875 / 1 / 1.1875 / 1.5 / 2 rem`.
- **Atkinson Hyperlegible Mono** only for raw machine text, callsigns, numeric
  values in explanations, ICAO addresses, squawks, and changing times. Use
  tabular numerals there. Mono marks text as machine output or an exact value.
  Do not use it for decoration.
- Sentence case everywhere. No all-caps labels or eyebrow text.

## Components

| Component | Where | Rule |
| --- | --- | --- |
| Pill play button `.play` | Recordings player, Listen live | The one filled magenta control per view. Labels: **Play recording**, **Pause**, **Resume**, **Play again** / **Listen live**, **Stop listening** |
| Waveform scrubber `#scrub` | Recordings | `role="slider"`. The real audio position drives the playhead. Arrows ±0.5 s, Page ±1 s, Home/End |
| **Transcribe and explain** | Recordings | Outlined. It becomes the filled primary action after the clip has been played once |
| State badge (`fillState`) | Both | Icon, word, and wash. The backend `reason` is shown verbatim under Uncertain and Unsupported |
| Evidence tokens (`explanationNodes`) | Both | Only the validated callsign and the instruction are tokens. Selecting one highlights its exact `span`s in the transcript |
| Machine transcript `.transcript` | Both | Raw text, never edited. Only leading and trailing spaces are hidden |
| Map (`createMap`) | Both | Equal Earth projection. Starts at world view. Detail borders fade in when zoomed. Drag, wheel, pinch, + / −, **World**. Regions come only from clip `context` values that have a basemap region |
| Aircraft glyph | Live | 20 px at every zoom, rotated to track. Hidden at world scale. Labels show when zoomed in or selected. Faded after 60 s without contact |
| Feed picker and channel | Live | One feed at a time. The note under the title says what the feed is: live radio (with the LiveATC.net credit), a stand-in, or simulated. On air, Transcribing, and Connecting are always shown as words. Partial text shows a caret; the final result replaces it. Every saved transmission in the log has **Replay** |
| Flight card | Live | Opens on a map click or from **Find an aircraft**. It sits above the channel. Contents: callsign, airline, then the route as ICAO codes and places joined by "to". Then the check of planned against flown, the altitude profile, reported values (missing ones show **Not reported** or **Not in reference data**), and Live ATC for this flight. Escape closes it |
| Route on map | Live | Flown path: solid magenta. Planned remainder: dashed `--ink-2` great circle. Origin: filled magenta dot. Destination: hollow dot. Other aircraft fade to 30% while a flight is open, and the map zooms to fit the route |

## Copy

Direct and literal. Examples in use:

- "This comes from the machine transcript below. Replay the recording to check it."
- "No explanation is shown. Replay the recording and compare it with the transcript."
- "Simulated live. Approved recordings are replayed on a timeline and transcribed on this computer as they play. This is not a radio feed."
- "None linked. A transmission is linked only when it was heard live and its verified callsign exactly matches. Replayed recordings are never linked to aircraft flying now."
- Errors say what failed and what to do next, and never apologise.

## Motion

Every movement answers a user action or shows real data:

- **World to region zoom** (750 ms, ease-out cubic, interpolated in log space).
  Happens on Play or when a feed or region is selected. It shows
  where the audio comes from.
- **Playhead and level meter** follow the real audio element.
- **Aircraft** move by dead reckoning from reported speed and track, capped at
  45 s. When a new position arrives, a glyph blends to it over 1.5 s.
- **Partial transcript caret** blinks while the channel is on air.
- With `prefers-reduced-motion`, zooms jump, aircraft stay at their reported
  positions (and the status line says so), and pulses become static rings. The
  information shown is the same.

## Layout

- The content column is at most 82 rem wide, with 1–2.5 rem side gutters. The phone breakpoint is 760 px.
- Phone, Recordings: a world locator strip with **Change recording**, then the player, then the result.
- Phone, Live: a 46 vh map with controls inside it, then the channel, aircraft card, and log.
- Surfaces are plain white panels with a 0.75 rem radius and no shadows. Lines separate related items. Space alone groups everything else.

## ATCCast Recordings

The [React prototype](src/frontend/flightradar_test/README.md) keeps the player
and result first. The [recording player](src/frontend/flightradar_test/src/recordings/RecordingPlayer.jsx)
uses **Play recording** as the filled action and drives its seek control from the
audio element. The [result](src/frontend/flightradar_test/src/recordings/RecordingResult.jsx)
keeps the backend reason visible. **Read transcript** and **Run details** each
open in one action. Selecting a callsign or value opens the transcript and
highlights its source span. The world map and accessible clip list sit alongside
the player on desktop. On phones, **Change recording** jumps to them below the result.

| Role | ATCCast treatment |
| --- | --- |
| Basemap | Slate water and land. Borders become visible on zoom. Regions come from supported manifest contexts |
| Text, values, and time | System sans for interface labels, monospace for raw transcript and identifiers, tabular numerals for playback time |
| Selection and focus | Blue for selection and evidence. Amber for keyboard focus |
| Result state | Green, amber, and slate pair with explicit Explained, Uncertain, and Unsupported labels |
| Spacing and motion | A divider separates results from playback. The responsive column gap is 24–64 px. Map zoom replaces animation with a direct view change when reduced motion is requested |

Both React layouts used the same synthetic test clips and Python endpoints.
Measurements are pixels from the top of the page after the explained result
was shown, rounded to the nearest pixel.

| Viewport | Layout | Play recording | Explained result |
| --- | --- | ---: | ---: |
| 1440 × 900 | Listening first | 305 | 483 |
| 1440 × 900 | Map first | 1062 | 1240 |
| 390 × 844 | Listening first | 228 | 406 |
| 390 × 844 | Map first | 804 | 982 |

Listening first keeps playback and the result within the first screen at both sizes.
The React comparison used synthetic recordings. The real-clip comparison above
was done in the Python frontend.

## ATCCast visual system (December 3 design pass)

ATCCast follows the same roles as the Python demo. The pass removed generic
dark-dashboard defaults and replaced them with choices tied to air traffic control:

- **Palette and type.** Light chart palette and chart magenta from the tables above.
  Atkinson Hyperlegible Next and Mono are bundled in `public/fonts`, so it looks the
  same offline and on any Mac.
- **Labels.** Sentence case only. Mono is used only for exact values (codes,
  callsigns, times, coordinates, raw transcripts). Metadata reads as plain sentences
  ("Czech airspace. Controller, as labeled in the dataset.") instead of dot-joined
  fragments. FAA city names are shown in title case.
- **Basemap.** OpenFreeMap's Positron, tinted to the palette, so towers, aircraft,
  and routes carry the only colour. The Live map opens on the dotted globe and
  fades Positron in from zoom 6. No API key is required.
- **One bold element: flight progress strips.** Recordings and transmissions appear
  as buff paper strips with a coloured left edge, like the strips controllers keep
  for each flight. The selected strip's edge is magenta.
- **Model honesty.** Every result names the model that produced it ("Fine-tuned for
  ATC" or "Untuned Whisper") and its transcription time. **Compare with untuned
  model** runs the same clip on the base model and shows both results together.

## ATCCast landing page (December 7 design pass)

ATCCast opens on **Home** (`#home`), a short page that says what the app does
and links to the three views. It takes cues from two references: a light
aviation landing page with large serif headlines, and a live dashboard with
a dotted globe.

- **Hero.** The headline sits beside a dotted globe of the 583 towered U.S.
  airports. No stock photo is used: the globe shows real data. The calls to action
  are **Play a recording** (the one filled magenta pill) and **Listen live**.
  A card with the approved recording count appears only when the recording
  service answers.
- **Serif exception.** Instrument Serif (SIL OFL, bundled in `public/fonts`) sets
  the landing page's `h1` and `h2` only. Everything else, including the rest of
  the app, stays in Atkinson Hyperlegible Next. Sentence case still applies.
- **One shadow.** The floating hero card has a soft shadow so it reads above the
  globe. All other landing surfaces follow the no-shadow rule.
- **Dotted globe** (`map/DotGlobe.jsx`). MapLibre's globe projection draws
  Natural Earth land as an even grid of slate dots, with points in chart magenta.
  It needs no tiles, so it works offline. While idle it turns once in about four
  minutes, eastward like the Earth. The turn stops on hover or drag, while the
  tab is hidden, and always with `prefers-reduced-motion`. A move to a new area
  uses the 750 ms ease-out from Motion.
- **Copy.** It states plainly that the app is for learning and research, that
  machine transcripts can be wrong, and that it does not guess a controller's
  reasons.
