# ATCCast

Run this standalone React and Vite prototype from this directory with Node
20.19+ or 22.12+.

```sh
npm ci
npm run dev
```

`npm run build` creates the static bundle. `npm test` checks the bundled
tower coverage and search, transcript evidence, the context contract and
fallback, navigation, the landing stats, and palette contrast.

## Home

ATCCast opens on **Home** (`#home`), a full-bleed landing page outside the app
shell: a photo hero (`public/img/`, Unsplash, see `docs/project/RESOURCES.md`), a stats
band, bands on listening, reading and the three result states, the tower globe,
and links into the three views. `home/stats.js` decides which figures show: the
tower count always, clip and live-feed counts only when their API answers. The
globe (`map/DotGlobe.jsx`) is MapLibre's globe projection over
`src/data/landDots.json`, Natural Earth land sampled by
`tools/build_land_dots.py`, so it needs no tiles. See
[DESIGN.md](../docs/product/DESIGN.md#atccast-redesign-december-7-design-pass).

## App shell

Every other view sits in the shell: `shell/Sidebar.jsx` (navy sidebar on wide
screens, a top bar with a menu sheet below 1000 px), `shell/PageHeader.jsx`
(serif title, subtitle, controls) and the card primitives in `ui/Card.jsx`
(`Card`, `Metric`). `shell/nav.js` maps the hash to a view. Colour tokens live in
`src/styles.css`; `npm test` checks their contrast.

## Recordings

Start the [local Python recording demo](../docs/guides/DEMO.md) with
`./scripts/dev demo --port 8770` from the repository root, then start Vite.
`ATC_RECORDING_PORT` can select a different Python server port. Vite forwards
the recorded clip list, WAV requests, and transcription requests on loopback.
It uses the Python demo's approved manifest and pinned local recognizer.

Vite also reads the `ATC_` keys and `VITE_ATC_CONTEXT_API` from the repository's
gitignored `.env` (see `.env.example`); a variable set in the shell wins. With
`ATC_APP_REPLAY_DIR` set to a replay export, Recordings and Home play that saved
replay when the Python demo is off ([replay runbook](../docs/guides/REPLAY_RELEASE.md)).

On **Recordings**, playback and results lead, with the world map
and recording list alongside on desktop and below on phones. This carries
forward the [listening-first comparison](../docs/product/DESIGN.md) from the first, Python-served UI.
The world map uses the demo's bundled Natural Earth asset and shows only regions
recognized from the returned clip contexts. The **U.S. towers** view remains
available in the top navigation.

For handoff review, use the three approved clips listed in the local demo guide.
Append `?layout=map-first` to the Vite dev URL to compare the same clips in
map-first order. The [design comparison](../docs/product/DESIGN.md#atccast-recordings) records
the choice and review measurements.
In the explained result, select the callsign and instruction value to check their
highlighted transcript spans. The uncertain and unsupported results should
show the backend's reason with the raw transcript available for inspection.
Check keyboard playback, seeking and recording selection at phone width.

## Live

**Live** shows OpenSky aircraft for the selected channel's area, moving between
updates by dead reckoning from their reported speed and track. Selecting an
aircraft opens its flight:
- the path flown since takeoff and a dashed line to the planned destination
- the airports, and whether the flown track starts at the planned origin
- an altitude profile and the reported values

**Listen live** plays the selected channel: a live feed, a stand-in feed, or the
simulated replay. Partial transcripts appear while each transmission is still being
heard. Each finished transmission becomes a strip in the log with **Replay**. A
transmission is linked to an aircraft only when it came from a real live feed and
its explained callsign exactly matches the aircraft's broadcast callsign.

The Live tab needs the Python demo running with `ATC_OPENSKY=1` (see the
[demo guide](../docs/guides/DEMO.md)). Vite forwards `/api/model`,
`/api/aircraft`, `/api/flight/*`, and `/api/live/*`.

## U.S. towers

The map is [MapLibre](https://maplibre.org/) with
[OpenFreeMap](https://openfreemap.org/)'s Positron style, tinted to the
palette when it loads. It needs internet access, and MapLibre adds the
attribution. Do not bundle or bulk-download tiles. If the style can't load, the
map says so and search and details keep working. The Live tab uses the dotted
globe (`map/DotGlobe.jsx`), which fades Positron in under the dots from zoom 6.

The map shows the 583 civil airports with an FAA control tower, one focusable
tower marker each, labelled by airport name. Airports without a tower are out
of scope: they have no controllers, so there is no ATC audio to explain.

### Notices and weather

Tower details show FAA notices (NAS Status, nationwide) and METAR/TAF weather.
On the hosted site the Worker in `worker/` serves `/api/context?station=<ICAO>`, so
every tower with an ICAO code gets its own weather. Locally the context service
covers KJFK, KLGA, and KEWR. Every layer says where it came from, when
it was fetched, and whether it is live, stale, or unavailable. With no live
service the panel shows the saved `data/context.json` and labels each section as saved.

To see live data, run the context service, then start Vite with live mode:

```sh
# terminal A, from the repository root: the context service (127.0.0.1:8766)
PYTHONPATH=src python3 -m atc_api --airports data/samples/app/airports.geojson

# terminal B: this app, in live mode
cd web
VITE_ATC_CONTEXT_API=http://127.0.0.1:8766 npm run dev
```

The service needs an airport catalog for `--airports`; the sample one is
enough, because the page matches notices by FAA code and weather by ICAO
station.

- `VITE_ATC_CONTEXT_API` turns live mode on and is the proxy target for
  `/api/context`. The service answers only its own loopback Host, so the proxy
  rewrites it. The page polls every 60 s. A failed poll falls back to the
  saved snapshot and gives the reason, and the next good poll recovers.
- `data/context.json` comes from `ATC_APP_DATA_DIR` when set, otherwise from
  the synthetic fixture in `data/samples/app/`, which the page labels
  illustrative.
- The hosted Worker (`worker/`) applies the same rules as the Python service:
  the refresh floors (FAA 2 min, weather 5 min per station), Retry-After, last-good
  data marked stale, and a generic User-Agent. Its parsers are a port of
  `src/atc_context/providers.py`; `tests/worker.test.js` checks they give the same
  items (regenerate the fixture with `PYTHONPATH=src python3 web/tools/provider_parity.py`).
  Try it with the hosted build: `VITE_ATC_API_BASE=https://api.atccast.app npm run build`
  then `npx wrangler@4 dev --local`. See
  [LIVE_DATA_INTEGRATION.md](../docs/guides/LIVE_DATA_INTEGRATION.md).

## Components

`App.jsx` owns the selected tower and the context poll
(`airport-context/useContextFeed.js`). `TowerDirectory` keeps the search state
while details are open. `TowerMap` owns the MapLibre viewport, the tower
markers; `map/mapStyle.js` holds the basemap tint and region bounds.
`TowerDetails` renders `airport-context/AirportContext.jsx`. `airport-context/client.js` validates the context
contract (`data/schemas/aviation_context.schema.json`) layer by layer.
`live/LiveMap.jsx` draws aircraft and routes on `DotGlobe`; Leaflet is no
longer a dependency.

## Data and coverage

The map uses the [FAA NASR cycle effective November 26, 2026](https://www.faa.gov/air_traffic/flight_info/aeronav/aero_data/NASR_Subscription/2026-11-26/).
It contains the 583 U.S. records classified as `ATCT` or a combined `ATCT-*`
facility in that cycle, minus military-only fields. The cycle lists 723 towers;
the importer drops the 140 whose airport is owned by the Air Force, Navy, Army
or Coast Guard (`OWNERSHIP_TYPE_CODE` `MA`, `MN`, `MR`, `CG`) and closed to the
public (`FACILITY_USE_CODE` not `PU`). Joint-use fields open to the public,
such as Charleston (CHS), stay. The U.S. records cover the 50 states,
D.C., Puerto Rico, the U.S. Virgin Islands, Guam, and the Northern Mariana
Islands. Tower sprites sit at the corresponding airport reference points.
The snapshot is intended for educational exploration.

To refresh the snapshot, download the FAA's ATC and APT CSV ZIPs from the
same cycle and run `python tools/import_towers.py <ATC ZIP> <APT ZIP>`.
The importer joins the base tables by FAA site number and site type, and
records both archive SHA-256 values. Keep the original downloads outside Git.
