# Live data integration brief

> **Status (December 12, 2026):** implemented with Option A in ATCCast
> (`web`) for local use, and on the hosted site through a Worker port (section 4a).
> See its README, "Notices and weather", and the December 7 and December 12
> decisions in [PROJECT_PLAN.md](../project/PROJECT_PLAN.md).
> The paths below under `frontend/` are on the `app-demo` branch (its reference app); this branch has no `frontend/` folder.

Instructions for bringing the ATC Plain English live data (FAA notices and
weather) and its supporting data into another version of
the app. Plan first, get the plan approved, then implement.

The reference implementation is on branch `app-demo` of this repository. Read
the files named below before planning; this brief summarizes them but the code
and schemas are the source of truth.

## 1. Goal

The other app shows, for U.S. airports:

- FAA airport status notices (ground stops, delay programs, closures, general
  arrival/departure delays), nationwide;
- current weather reports (METAR observations and TAF forecasts) for
  New York area airports;
- an airport map and catalog.

Every layer must say where it came from, when it was fetched, and whether it is
current, stale, or unavailable. The app is a retrospective educational tool,
never an operational aviation aid.

Aircraft are not part of this service. Context schema version 2 (December 12, 2026)
removed the adsb.lol aircraft layer: it covered only New York, refreshed every five
minutes, and repeated the Live tab, which shows OpenSky aircraft for every tower.

## 2. Ground rules (do not break these)

1. **Team-only hosting.** The project owner approved both sources for the hosted,
   team-only site on 2026-12-12 (see the December 12 decision in
   [PROJECT_PLAN.md](../project/PROJECT_PLAN.md)). Locally the service stays on
   loopback; on atccast.app the site's Worker serves it (section 4a). Credit each
   source and never present the data as official.
2. **One caching server, never the browser.** Browsers must not call the
   upstream APIs directly. One server process fetches, caches, and serves all
   clients. On the hosted site that server is the Worker, caching in each
   Cloudflare data center.
3. **Respect the refresh floors.** At most one upstream call per layer per
   interval: FAA 120 s, weather 300 s, however many clients ask.
   Honor `Retry-After` on HTTP 429 and 503 (seconds or HTTP date).
4. **Generic identity.** Send `User-Agent: atc-plain-english-context/0.1`.
   Never put a person's name, email, or project details in requests.
5. **Never invent data.** A failed refresh keeps the last good data and marks the
   layer `stale`; with no good data yet the layer is `unavailable` with no
   items. Malformed upstream data fails the refresh; it never becomes items.
   An empty list means "the source listed nothing," and the UI must not present
   it as "normal operations."
6. **No secrets, audio, corpora, or captured upstream responses in Git.**
   Keep captures in a scratch folder.

## 3. Recommended approach

**Option A (recommended): run the existing service and consume its one
endpoint.** The other app only needs an HTTP client for one JSON document. All
upstream handling, parsing, caching, and rate limits stay in tested code.

**Option B: port the service** into the other app's backend (for example
Node). Only choose this if the other app cannot run a Python process. The port
must reproduce sections 4–6 exactly and pass equivalent tests (section 8).

Calling the upstream APIs from the frontend is not an option (rule 2).

## 4. Our API contract

```
GET http://127.0.0.1:8766/api/context?region=nyc
```

- Start: `PYTHONPATH=src python3 -m atc_api --airports <airports.geojson> [--port 8766] [--allow-origin <origin>]`
- Code: `src/atc_api/main.py` (server, upstream URLs), `src/atc_api/cache.py`
  (per-layer cache), `src/atc_context/providers.py` (parsers).
- Tests: `tests/test_context_api.py`.
- Binds `127.0.0.1` only and returns 403 unless the `Host` header is
  `127.0.0.1:<port>` or `localhost:<port>`. A dev proxy must rewrite Host
  (Vite: `changeOrigin: true`; see `frontend/vite.config.ts`).
- CORS: off by default. `--allow-origin` allows exactly one browser origin.
  Prefer a same-origin proxy at `/api`.
- `region` must appear exactly once; only `nyc` exists. Errors: 400 bad region,
  403 bad host, 404 other paths. Body `{"error": "..."}`.
- Responses: `Content-Type: application/json`, `Cache-Control: no-store`.

### Response shape

Schema: `data/schemas/aviation_context.schema.json`. The same shape as the
saved `data/context.json`, so one reader handles both.

```json
{
  "schema_version": 2,
  "advisories": Layer<Advisory>,
  "weather": Layer<WeatherReport>
}
```

Every layer:

| Field | Type | Meaning |
|---|---|---|
| `state` | `available` \| `stale` \| `unavailable` | `unavailable` always has `items: []` |
| `items` | array | Records below |
| `source`, `source_url` | string | Provider name and URL |
| `coverage` | string | What the layer covers, e.g. "NYC area: KJFK, KLGA, KEWR" |
| `retrieved_at` | UTC string or null | When we last fetched successfully; null only when unavailable |
| `data_as_of` | UTC string or null | Newest timestamp in the data |
| `is_illustrative` | boolean | false for live data |
| `rejected_count` | integer | Upstream entries dropped by validation |

Records (all timestamps UTC ISO 8601 ending in `Z`; `airport_id` is the
OurAirports numeric id as a string, or null if no catalog match):

- **Advisory:** `event_id`, `airport_id`, `airport_code` (FAA code),
  `event_type` (`ground_stop`, `ground_delay_program`, `airport_closure`,
  `arrival_delay`, `departure_delay`), `reason` (as published, or null),
  `starts_at`, `ends_at` (null when the feed doesn't give a reliable time),
  `scope` (or null), `advisory_url`.
- **WeatherReport:** `report_id`, `airport_id`, `station_or_area` (ICAO),
  `kind` (`METAR` or `TAF` today; schema also allows `PIREP`, `SIGMET`),
  `issued_at`, `observed_at`, `valid_from`, `valid_until`, `summary` (raw
  report text), `report_url`.
  The page decodes METAR and TAF text into plain English
  (`web/src/airport-context/weather.js`): numbers and units as reported, any
  group it doesn't know listed as "Not decoded", remarks after `RMK` left alone,
  and the raw report kept one press away. Text that isn't a coded report is shown as is.

## 4a. The hosted Worker

```
GET https://atccast.app/api/context?station=KJFK
```

- Code: `web/worker/` (`index.js` entry, `context.js` endpoint, `cache.js` layer
  cache, `providers.js` parsers, `xml.js` a small strict XML reader). It runs only for
  `/api/*` (`run_worker_first` in `web/wrangler.jsonc`); everything else is the static site.
- `station` is optional, 3–4 letters or digits. Advisories are nationwide; weather is the
  station's METAR and TAF (`ids=<station>`). With no station the weather layer is
  available with no items. An empty AWC reply (HTTP 204, no report) counts as an empty
  list; a station with a METAR but no TAF shows its METAR.
- The same response shape (schema version 2). `airport_id` is always null (no catalog);
  the page matches on the FAA code and ICAO station.
- Caching: a fresh copy for the refresh floor, the last good copy for 24 h (served as
  `stale` after a failed refresh), a Retry-After marker, and an attempt marker so a
  failed refresh also waits out the floor. A cache failure never fails the request.
- Errors: 400 bad station, 404 other paths, 405 other methods. Headers:
  `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, `X-Robots-Tag: noindex, nofollow`.
- Tests: `web/tests/worker.test.js`, including parity with the Python parsers on the
  saved samples (`web/tests/fixtures/providers.expected.json`, regenerated by
  `PYTHONPATH=src python3 web/tools/provider_parity.py`).

## 5. Upstream sources (what the service calls)

| Layer | URL | Format | Parser |
|---|---|---|---|
| FAA notices | `https://nasstatus.faa.gov/api/airport-status-information` | XML | `parse_faa` — reject XML with entity declarations; join FAA code to catalog `local_code` |
| Weather | `https://aviationweather.gov/api/data/metar?ids=KJFK,KLGA,KEWR&format=json` and `.../taf?...` | JSON arrays | `parse_weather` — both requests must succeed or the refresh fails; join ICAO to catalog `icao_code` |

Request limits: 10 s timeout, 8 MB maximum body.

## 6. Bundled (non-live) data

| File | Contents | Schema |
|---|---|---|
| `data/airports.geojson` | U.S. airport catalog from OurAirports (pinned revision `a9426f7711df70678dfb745ceaa3d8891bf98328`), built by `python -m atc_release.airports` (see `frontend/README.md`) | `data/schemas/airport_catalog.schema.json` |
| `data/context.json` | Saved snapshot in the live shape; the fallback when live data fails | `aviation_context.schema.json` |
| `data/clips.json` + `audio/<clip_id>.wav` | Recorded ATC clips with transcripts and plain-English results | `replay_catalog.schema.json` |

Synthetic fixtures for development are in `data/samples/app/` and are labeled
as invented in the UI. Audio and real catalogs stay out of Git.

Map basemap: OpenFreeMap Positron style
`https://tiles.openfreemap.org/styles/positron`, rendered with MapLibre. No
key needed.

## 7. Client behavior to reproduce

Reference: `frontend/src/data/client.ts` (`loadContext`, `readContext`) and
`frontend/src/App.tsx` (`usePanel`).

1. Live mode is opt-in by configuration (ours: `VITE_ATC_CONTEXT_API`).
2. With live mode on, fetch `api/context?region=nyc` same-origin. On any
   failure (network, HTTP error, schema check), load `data/context.json` instead
   and show why: "Live data isn't reachable (reason). Showing the saved
   snapshot."
3. Validate the response against the schema before rendering. Reject the whole
   document on a contract violation rather than rendering partial fields.
4. Poll every 60 s. A failed poll keeps what is on screen.
5. Render each layer independently: one failing layer must not blank the
   others. Show `stale` and `unavailable` distinctly, with `retrieved_at` and
   `source`.
6. Label empty lists honestly ("The current FAA list has no notice for this
   airport. That doesn't confirm normal operations.").
7. Show a visible live/saved indicator.

## 8. Acceptance checks

The plan must include tests for each, with fake upstreams (no network in tests):

- Ten concurrent requests inside one interval produce one upstream call per layer.
- A layer is not re-fetched before its interval; it is after.
- HTTP 429 with `Retry-After` (seconds and HTTP date) delays the next fetch.
- Upstream failure after success → `stale` with the old items; failure with no
  prior success → `unavailable`, empty items.
- Malformed upstream body → refresh fails; no partial items.
- One weather half failing fails the weather layer.
- Wrong Host → 403; unknown path → 404; missing or repeated region → 400.
- Response validates against `aviation_context.schema.json`.
- Client: service down → saved snapshot shown with the reason; recovers on the
  next successful poll.
- Requests carry the generic User-Agent and nothing identifying.

## 9. Out of scope

- Regions other than `nyc` (add only with a recorded request-budget check).
- Public deployment, user accounts, API keys.
- Live audio or live transcription.
- Any claim about how a specific flight is affected.

## 10. Deliverables

1. **Plan** (before code): chosen option and why, the other app's stack and
   where each piece lives, the test list mapped to section 8, and any open
   questions. Wait for approval.
2. **Implementation** in small, reviewable commits, each with its tests.
3. **Docs**: how to start the service and the app in live mode, and a note in
   the other app's planning docs recording the hosting decision.
4. **Report**: test results with output, anything skipped, and any deviation
   from this brief.

Commit only when the user asks, and do not push without permission.
