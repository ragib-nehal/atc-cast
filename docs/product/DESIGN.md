# ATCCast design

ATCCast is the app, in [`web/`](../../web/README.md). Product rules come from
[PRODUCT.md](PRODUCT.md), and this file records how the interface applies them.

The sections from here to "ATCCast Recordings" describe the first,
Python-served UI. That UI was retired on December 8, 2026. They stay because
ATCCast carried their decisions forward: listening-first Recordings, the color
roles, copy and motion rules. Where they differ, the ATCCast sections below win.

## Views and the decision behind them (first UI)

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
| `--signal` / `--signal-ink` / `--signal-wash` | `#3d6e9e` / `#2f5f93` / `#e3eef8` | Signal blue (also the tab icon): selection, verified coverage, playhead, on air, evidence |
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

The [React prototype](../../web/README.md) keeps the player
and result first. The [recording player](../../web/src/recordings/RecordingPlayer.jsx)
uses **Play recording** as the filled action and drives its seek control from the
audio element. The [result](../../web/src/recordings/RecordingResult.jsx)
keeps the backend reason visible. **Read transcript** and **Run details** each
open in one action. Selecting a callsign or value opens the transcript and
highlights its source span. The world map and accessible clip list sit alongside
the player on desktop. On phones, **Change recording** jumps to them below the result.

December 8 refinement:

- **One filled action at a time.** **Play recording** is the filled steel pill.
  **Transcribe and explain** is filled navy only until a result exists. After
  that, **Transcribe again** becomes a quiet text button (`.button.quiet`) next to
  the outlined **Compare with untuned model**.
- **Player card.** A hairline separates playback from the transcribe actions. The
  seek bar is a 6 px track in `--coast` that fills with `--signal`, with a 16 px
  thumb in a white ring. Play, pause and stop are SVG icons from `shell/Icon.jsx`,
  not text glyphs. Live uses the same icons.
- **Result card.** The state chip sits left and the model and time sit right. The
  headline is 1.25 rem, `max-width: 52ch`, and balanced across lines.
- **Part by part.** One hairline list with no per-row boxes. Selection fills a
  row with `--signal-wash`, and flagged rows get the amber wash. When a clause's
  meaning would only repeat its kind label (Greeting, Thanks, Goodbye), the row
  shows the words heard, in mono (`clauseText` in `recordings/reading.js`).
- **Not understood, said once.** Unmatched parts form one sentence, as on Live:
  "Not understood:", then each quoted phrase as a selectable evidence token, then
  "Outside standard phraseology. Listen to the recording." once.
- **Order.** Reading, then the disclosures, then the ChatGPT second reading as
  the last quiet row.
- **Browse strips.** Each strip is one 44 px line: number, region and duration.
  Hover lightens the paper and keeps the edge. The edge is steel when the strip is
  selected. Otherwise, once a clip has a result this session, it takes that
  result's colour (`--explained`, `--uncertain-edge`, `--unsupported`), and the
  state is added to the button's accessible name. On desktop the list scrolls
  inside the sticky card. At 760 px and below it flows with the page.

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
- **Model honesty.** Every result names the model that produced it ("US ATC model
  (fine-tuned)", "Fine-tuned for ATC (Czech UWB)" or "Untuned Whisper") and its
  transcription time. The full provenance label shows as a tooltip. **Compare with untuned
  model** runs the same clip on the base model and shows both results together.

## ATCCast redesign (December 7 design pass)

ATCCast was redesigned from two references the team chose: Shopify's admin
"Live view" for the app, and the Aerive aviation landing page for **Home**.
This pass replaces the December 3 palette and surfaces for ATCCast. The Python
demo keeps the tables above.

**Going pass (later on December 7).** The team asked for the look of Going's web
app: a cream page, deep-teal ink, mint bands, pill buttons, soft rounded cards
and one geometric sans for headings. ATCCast takes those elements, not Going's
brand: no logo, copy or illustration. The tables below describe the result.

**Violet and the globe (later still).** Chart magenta stood out against cream,
teal and mint, so the one accent became electric violet (`--signal`). It keeps
every role magenta had: live, playback, selection, evidence, the controller's
turns, and the towers on the globe. The globe took its look from Shopify's Live
View: a lit pale sphere with a soft glow and a mint-teal honeycomb of land.

**Blue palette (still later on December 7).** The team tried the Coolors palette
`e7ecef` platinum, `274c77` navy, `6096ba` steel, `a3cef1` sky and `8b8c89` gray, and it
replaced cream, teal, mint and violet. Steel took over violet's roles. `#6096ba` under
white text is 3.2:1, below AA, so wherever the accent carries text or a filled button it
is deepened to `#3d6e9e`. `#6096ba` itself marks edges, the globe's hexagons and the panel
icons. The gray is likewise deepened to `#4a4b48` for secondary text. The token names
`--mint` and `--mint-strong` keep their role (bands, the active nav item, hovers) but now
hold sky.

**Deeper navy (December 8).** The set's navy `#274c77` became `#1d3354` everywhere it was
used: text, the sidebar, the Home globe panel, primary pills and the globe's route lines.
At the old value, navy text and the gray secondary text had the same lightness, so
hierarchy rested on hue alone. They now separate, the steel accent reads as an accent
rather than another navy, and every navy text pair gains about 45% contrast (10.7:1 on
the page). On navy, hover lightens to `#2b4670`, since a darker hover would barely show.

### Palette: platinum, navy, steel and sky, with aviation signals

`tests/palette.test.js` checks every text pair for WCAG AA and every indicator for 3:1.

| Token | Hex | Role |
| --- | --- | --- |
| `--page` / `--surface` / `--line` | `#e7ecef` / `#ffffff` / `#d3dbe0` | Platinum canvas, white cards, hairlines |
| `--ink` / `--ink-2` | `#1d3354` / `#4a4b48` | Navy text; gray deepened for secondary text |
| `--nav` / `--nav-ink` / `--nav-hover` | `#1d3354` / `#e7ecef` / `#2b4670` | Sidebar, phone bar, and the globe panel on Home |
| `--primary` / `--primary-hover` | `#1d3354` / `#2b4670` | Filled primary pills (**Transcribe and explain**, **Play a recording**) |
| `--mint` / `--mint-strong` | `#a3cef1` / `#8dc2ec` | Sky: Home's bands, the active nav item, control hovers |
| `--signal` / `-ink` / `-wash` / `-line` | `#3d6e9e` / `#2f5f93` / `#e3eef8` / `#6096ba` | Steel, only for on air, live, playback, selection and evidence |
| `--focus` | `#00788f` | Instrument cyan, keyboard focus only (a lighter cyan on navy) |
| `--explained` / `--uncertain` (+ `-edge`) / `--unsupported` | `#1c6644` / `#7a4f00` (`#b07d00`) / `#44515c` | Result states, always an icon and a word. Uncertain borrows taxiway-sign amber |
| `--water` / `--land` | `#d6e8f7` / `#f3f5f6` | Pale sky water and near-white land on every map |
| `--shore` / `--land-dot` / `--map-ink` | `#a9b6bf` / `#6096ba` / `#5a5b58` | Map borders, the globe's steel hexagons, and place names (4.5:1 on land and water). `--coast` (`#c3ccd2`) stays the UI hairline |
| `--beacon` | `#1f9d55` | Home globe's tower points only, always with a white ring. A civil airport's rotating beacon flashes green and white. Brighter than `--explained` and never paired with a word, so it does not read as a result state |
| `--strip` / `--strip-line` | `#f6f9fb` / `#c9d3da` | Flight strips, now blue-white paper |

**Shape.** Controls are pills (`--radius-control: 999px`): buttons, search,
selects, the region switch, zoom and replay controls. Cards take 20 px
(`--radius-card`) and a 1 px `--line` edge, because white on platinum is too close
to stand alone. Flight strips keep their near-square paper corners, and list
rows, transcripts and map frames keep small radii; a list of pills would read as
chips.

### Layout: sidebar and cards

- **Shell** (`src/shell/`). A 240 px navy sidebar with the Figtree wordmark
  and a sky pill for the current view,
  Home, Recordings, Live and U.S. towers, and the learning-and-research note.
  Below 1000 px it becomes a top bar whose menu button opens the same links in a
  sheet. Escape closes it and returns focus to the button. A tab bar was ruled
  out because it would fight the map gestures.
- **Page header.** Each view opens with its name in Figtree (600, 2 rem), one
  plain line under it, and its main controls on the right.
- **Cards** (`src/ui/`). White, 20 px radius, and a 1 px hairline ring
  (`--shadow-card`) in place of a border. Metrics run across the top of Live
  (Channel, Aircraft nearby, Transmissions heard, Last transmission) and U.S.
  towers (Towered airports, States and territories, FAA data cycle). A metric
  shows only values the page already holds. On Live, Transmissions heard and its
  outcome bar count the whole session, while the Conversation card lists only the
  last 30.
- **Live.** The map card (the dotted globe, with Positron from zoom 6) sits beside
  the flight, channel and conversation cards. It stacks below 1100 px.
- **Recordings.** Player, result and comparison cards on the left, and the browse
  card (coverage map and strips) on the right. The coverage map stays rather than
  the globe, because it shows the shaded recording regions.
- **U.S. towers.** The directory card and the map card. A selected tower swaps the
  directory for its details card. Cards replace the old gradient fades.
- **Tower details panel.**
  - The FAA and ICAO identifiers sit side by side, with the reference point across the
    full width.
  - Below them, one heading, "Notices and weather", carries a single origin chip,
    **Saved snapshot** or **Live** (always Live on the hosted site). Aircraft are on Live only.
  - Each layer is a block with a steel line icon (notice, cloud) and its title.
    Only chips that set that layer apart are shown: older snapshot, last good update or
    illustrative sample. Hairlines separate the blocks.
  - The source and its fetch time stay in view. The data time, the coverage and any
    rejected items open from **About this source**.
  - A weather card leads with the decoded report as label and value rows (Wind,
    Visibility, Weather, Clouds, Temperature, Pressure); a forecast as dated periods.
    The coded report sits under **Original report**.
  - Empty and unavailable messages keep their exact wording.
- **Flight strips stay** the signature element: buff paper and a coloured edge,
  slimmer and inside cards.

### Live: towers, channel card and map key (December 8 pass)

- **Tower picker.** "Tower playing" sits next to the feed picker and **Listen live**
  for a feed captured from the device's audio. It is a searchable combobox: a click
  opens the major towers, and typing searches all 583. Choosing a tower moves the map and
  retitles the feed ("Denver KDEN (LiveATC)"). The listener plays that tower's stream;
  the app cannot tell which stream is playing.
- **Listen live from a tower.** The U.S. towers details panel shows "Live from this
  tower" with a **Listen live** pill. It opens Live tuned to that tower (`#live?tower=KDEN`,
  replaced by `#live` once read) and waits. Nothing plays until the listener presses
  Listen live there.
- **Channel card.** The state word (Not listening, On air…), then "Transcribed by: US ATC
  model (fine-tuned)" with the full label as a tooltip. For device feeds it adds "Use your
  device's volume to adjust it" and a **Find KDEN on LiveATC** link. The feed name is
  not repeated: the page subtitle and the feed picker already show it.
- **Routes.** The flown path is solid steel (`--signal`). The way to the listed
  destination is a dashed `--ink-2` great circle: a direction, not the path.
  Planes heard in the last 5 minutes get thinner, fainter lines than a clicked plane.
- **Map key** (top left, clear of zoom and attribution). "Map key" opens to the two
  line samples. **All symbols** adds in the air, on the ground, no report for over
  60 s, heard just now, control tower, origin and other route airport. Samples reuse
  the map's own marker classes and the shared line paint, so they cannot drift. Open
  by default on desktop, closed on phones.
- **Wording.** UI text says "your device", never a specific computer. Platform setup
  tips belong in `docs/guides/DEMO.md`.

### App type

Atkinson does the reading; Figtree, a geometric sans, sets only the page title,
the metric values and the wordmark.

| Role | Setting |
| --- | --- |
| Page title | Figtree 600, 2 rem, -0.025 em |
| Metric value | Figtree 600, 1.625 rem (1.125 rem on phones), -0.02 em. Words and numbers the same size |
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
  `docs/project/RESOURCES.md`, credited in the footer), lightened at the top for the nav
  and faded to the platinum page at the bottom. The Figtree headline ("Air traffic control,
  in plain English.") sits low over the clouds, with **Play a recording**
  (navy pill) and **Listen live** (outlined pill).
- **Stats band.** A full-width sky band of large Figtree figures from `home/stats.js`: the tower count
  always, the clip count and live channels only when their API answers. Nothing
  is shown as zero or guessed.
- **Bands.** Listen (the real clip list as strips), Read (a drawn sketch of
  evidence highlighting, not a quoted transcript), the three result states, then
  the 3D globe of 583 towers in an inset navy panel with a sky call to
  action, three ways in (white cards on a full-width sky band), what this is
  not, and a closing line. The listen and read panels are sky.
- **What this is not** borrows an FAQ layout (heading left, statements between
  rules on the right) but never collapses: these are safety statements and stay
  visible.
- **Display type.** Figtree (OFL, self-hosted, weights 500-700) at 600 sets
  Home's headings, stats and card titles, the app's page titles and metric
  values, and the ATCCast wordmark (700). Tracking: -0.035em on the display and
  stats, -0.025em on headings and page titles, -0.02em on card titles. It is the
  closest free match to the geometric sans Going uses, and it replaced Source
  Serif 4, which had itself replaced the hairline Instrument Serif. Body and
  interface text stay Atkinson Hyperlegible, whose 0/O and 1/l/I shapes keep
  callsigns and numbers exact.
- **Motion.** One entrance on load: the hero copy rises and the photo settles,
  both off with `prefers-reduced-motion`. No scroll reveals. The globe's idle turn
  follows the rules below.
  On the globe, four example flights (KJFK–KLAX, KSEA–KMIA, KORD–KDFW, KBOS–KDEN,
  positions from the FAA snapshot) fly great circles out and back, 18 s a leg with a
  short rest, easing in and out. Each draws the Live map's line language, a solid trail
  flown and a dashed line ahead, in navy ink, because steel would vanish into the
  hexagons. Planes are navy with a white edge and hide on the far side of the globe. The
  key says "Example route, not a live flight". They pause on hover, in a hidden tab and
  while the globe is off screen. With reduced motion each plane is drawn still, part
  way along its route, with both lines. With a mouse, the three ways in lift 2 px and links
  draw a heavier underline.
- **Dotted globe** (`map/DotGlobe.jsx`). MapLibre's globe projection draws
  Natural Earth land as a honeycomb of steel hexagons (rows offset half a
  column, 1.2 degrees apart, sized with zoom and the centre's latitude so they
  nearly touch). Home's 583 tower points are airport-beacon green (`--beacon`) with a white ring, so they stand apart from the steel hexagons; a key line under the copy names them. The sphere is a CSS disc behind the
  canvas, kept the globe's size on every frame (MapLibre's own sphere radius,
  scaled for latitude and seen through its perspective camera): lit from the top
  left, soft blue at the limb, with a faint sky and steel glow. It fades out as
  Live's street map takes over from zoom 4.5. Because the disc is flat, the globe
  stays upright: no tilt or rotation by mouse, touch or keyboard, and it never
  zooms out below half its box.
  It needs no tiles. While idle it turns once in about four minutes; the turn
  stops on hover or drag, while the tab is hidden, and always with reduced motion.
- **Copy.** It states plainly that the app is for learning and research, that
  machine transcripts can be wrong, and that it does not guess a controller's
  reasons.
