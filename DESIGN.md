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

- **Palette and type.** Light chart palette and chart magenta from the tables above
  (replaced for ATCCast by the aviation palette in the December 7 pass below).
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

## ATCCast redesign (December 7 design pass)

ATCCast was redesigned from two references the team chose: Shopify's admin
"Live view" for the app, and the Aerive aviation landing page for **Home**.
This pass replaces the December 3 palette and surfaces for ATCCast. The Python
demo keeps the tables above.

### Palette: aviation colours

Drawn from sectional charts and glass-cockpit displays. `tests/palette.test.js`
checks every text pair for WCAG AA and every indicator for 3:1.

| Token | Hex | Role |
| --- | --- | --- |
| `--page` / `--surface` / `--line` | `#eef1f4` / `#ffffff` / `#dde3e8` | Haze-grey canvas, white cards, hairlines |
| `--ink` / `--ink-2` | `#0f1d2e` / `#4b5a6a` | Night-navy text hierarchy |
| `--nav` / `--nav-ink` | `#0f1d2e` / `#c9d4df` | Sidebar, and the globe band on Home |
| `--primary` | `#0f1d2e` | Filled primary buttons (**Transcribe and explain**, **Play a recording**) |
| `--signal` family | `#a01a5f` … | Sectional-chart magenta, only for on air, live, playback, selection and evidence |
| `--focus` | `#00788f` | Instrument cyan, keyboard focus only (a lighter cyan on navy) |
| `--explained` / `--uncertain` (+ `-edge`) / `--unsupported` | `#1c6644` / `#7a4f00` (`#b07d00`) / `#44515c` | Result states, always an icon and a word. Uncertain borrows taxiway-sign amber |
| `--water` / `--land` | `#cfe3f1` / `#e4efe8` | Sky-blue water and muted mint-teal land on every map (globe, Positron, coverage map), so the maps carry colour |
| `--shore` / `--land-dot` / `--map-ink` | `#9fb8b0` / `#6f9a8c` / `#56636e` | Map borders, globe land dots, and place names (4.5:1 on land and water). `--coast` stays the UI hairline |

### Layout: sidebar and cards

- **Shell** (`src/shell/`). A 240 px navy sidebar with the serif wordmark,
  Home, Recordings, Live and U.S. towers, and the learning-and-research note.
  Below 1000 px it becomes a top bar whose menu button opens the same links in a
  sheet. Escape closes it and returns focus to the button. A tab bar was ruled
  out because it would fight the map gestures.
- **Page header.** Each view opens with its name in Atkinson Hyperlegible Next
  (700, 1.75 rem), one plain line under it, and its main controls on the right.
- **Cards** (`src/ui/`). White, 12 px radius, and a hairline shadow
  (`--shadow-card`) in place of borders. Metrics run across the top of Live
  (Channel, Aircraft nearby, Transmissions heard, Last transmission) and U.S.
  towers (Towered airports, States and territories, FAA data cycle). A metric
  shows only values the page already holds.
- **Live.** The map card (the dotted globe, with Positron from zoom 6) sits beside
  the flight, channel and conversation cards. It stacks below 1100 px.
- **Recordings.** Player, result and comparison cards on the left, and the browse
  card (coverage map and strips) on the right. The coverage map stays rather than
  the globe, because it shows the shaded recording regions.
- **U.S. towers.** The directory card and the map card. A selected tower swaps the
  directory for its details card. Cards replace the old gradient fades.
- **Flight strips stay** the signature element: buff paper and a coloured edge,
  slimmer and inside cards.

### App type

One family does the work in the app; size and weight carry the roles.

| Role | Setting |
| --- | --- |
| Page title | Atkinson Hyperlegible Next 700, 1.75 rem, -0.01 em |
| Metric value | Next 700, 1.5 rem (1.375 rem on phones). Words and numbers the same size |
| Card title | Next 700, 0.9375 rem |
| Labels, nav, buttons | Next 600. 600 and 700 are the only bold steps, so a label never looks like a title |
| Body and notes | Next 400, 1 rem; dense notes 0.8125 rem |
| Machine text and codes | Atkinson Hyperlegible Mono: transcripts, callsigns, airport and ICAO codes, squawks, raw reports |

Counts, durations, dates and clock times are figures, not machine text: they use
tabular numerals in Next (`.figure`) rather than the mono face, so a metric row
or a strip's duration does not read as terminal output.

### App motion

Motion answers an action or shows something arriving; nothing moves for style.
Tokens: `--ease-out` `cubic-bezier(0.23, 1, 0.32, 1)` and `--ease-drawer`
`cubic-bezier(0.32, 0.72, 0, 1)`.

| What | Motion | Why |
| --- | --- | --- |
| Buttons (`.button`, Listen live, landing calls to action) | Scale to 0.97 on press, 140 ms | Feedback |
| A new transmission, a new result, an opened flight card | Enters from 6 px above (the flight card from 0.97 scale) with a fade, 200–240 ms, via `@starting-style` | Shows what just arrived |
| Phone menu sheet | Slides down from the bar in 240 ms (`--ease-drawer`), leaves in 160 ms; closed it is `inert` | Shows where the links came from |

Left still on purpose: switching views, metric values, filtering the tower list,
and tower markers on hover. Under `prefers-reduced-motion`, arrivals and the
sheet only fade (120 ms) and presses do not scale.

### Keyboard

- The tower directory list is the keyboard route to every tower: one tab stop,
  then the arrow keys, Home, End and Page keys. The 583 map markers stay
  clickable but are out of the tab order.
- Each recording result (main and comparison) has its own transcript id, so
  the evidence controls highlight their own transcript.
- On phones, Live puts the channel straight after Listen live and Towers puts
  search above the map; the metrics move below and drop their notes.

### Home: the landing page

- **Hero.** A full-bleed photo, a wing over a cloud deck (Unsplash, recorded in
  `docs/RESOURCES.md`, credited in the footer), lightened at the top for the nav
  and faded to white at the bottom. The serif headline ("Air traffic control,
  in plain English.") sits low over the clouds, with **Play a recording**
  (navy filled) and **Listen live**.
- **Stats band.** Large serif figures from `home/stats.js`: the tower count
  always, the clip count and live channels only when their API answers. Nothing
  is shown as zero or guessed.
- **Bands.** Listen (the real clip list as strips), Read (a drawn sketch of
  evidence highlighting, not a quoted transcript), the three result states, then
  the globe of 583 towers on navy, three ways in, what this is not, and a closing
  line.
- **Serif.** Source Serif 4 at weight 600 (self-hosted as "ATCCast Serif")
  sets Home's headings, stats and card titles and the ATCCast wordmark, and
  nothing else. Tracking tightens with size: -0.03em on the display, headings
  and stats, -0.02em on card titles and the wordmark. It replaced Instrument
  Serif, whose single hairline weight read as noticeably skinny beside
  Atkinson. Inside the app a display serif reads as a magazine headline over a
  tool, so the app's own type is Atkinson only (see "App type" below).
- **Motion.** One entrance on load: the hero copy rises and the photo settles,
  both off with `prefers-reduced-motion`. No scroll reveals. The globe's idle turn
  follows the rules below. With a mouse, the three ways in lift 2 px and links
  draw a heavier underline.
- **Dotted globe** (`map/DotGlobe.jsx`). MapLibre's globe projection draws
  Natural Earth land as an even grid of slate dots, with points in chart magenta.
  It needs no tiles. While idle it turns once in about four minutes; the turn
  stops on hover or drag, while the tab is hidden, and always with reduced motion.
- **Copy.** It states plainly that the app is for learning and research, that
  machine transcripts can be wrong, and that it does not guess a controller's
  reasons.
