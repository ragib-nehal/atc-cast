# ATCCast

Run this standalone React and Vite prototype from this directory with Node
20.19+ or 22.12+.

```sh
npm ci
npm run dev
```

`npm run build` creates the static bundle. `npm test` checks the bundled
tower coverage, search, and transcript evidence.

## Recordings

Start the [local Python recording demo](../../../docs/RECORDING_DEMO.md) with
`./scripts/dev demo --port 8770` from the repository root, then start Vite.
`ATC_RECORDING_PORT` can select a different Python server port. Vite forwards
the recorded clip list, WAV requests, and transcription requests on loopback.
It uses the Python demo's approved manifest and pinned local recognizer.

ATCCast opens on **Recordings**. Playback and results lead, with the world map
and recording list alongside on desktop and below on phones. This carries
forward the [listening-first comparison](../../../DESIGN.md) from the Python demo.
The world map uses the demo's bundled Natural Earth asset and shows only regions
recognized from the returned clip contexts. The **U.S. towers** view remains
available in the top navigation.

For handoff review, use the three approved clips listed in the local demo guide.
Append `?layout=map-first` to the Vite dev URL to compare the same clips in
map-first order. The [design comparison](../../../DESIGN.md#atccast-recordings) records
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
[demo guide](../../../docs/RECORDING_DEMO.md)). Vite forwards `/api/model`,
`/api/aircraft`, `/api/flight/*`, and `/api/live/*`.

## U.S. towers

The app bundles the FAA tower data and loads
[OpenStreetMap tiles](https://operations.osmfoundation.org/policies/tiles/)
in the browser, so the basemap requires internet access.

## Components

`App.jsx` owns tower selection. `TowerDirectory` keeps the search state while
`TowerDetails` is open. `TowerMap` owns the Leaflet viewport and controls.
`TowerLayer` renders the sprites and reports activation to `App.jsx`.
Add other overlays, such as planes, as sibling layers through `TowerMap`'s
render child, which receives the Leaflet map.

## Data and coverage

The map uses the [FAA NASR cycle effective November 26, 2026](https://www.faa.gov/air_traffic/flight_info/aeronav/aero_data/NASR_Subscription/2026-11-26/).
It contains all 723 U.S. records classified as `ATCT` or a combined
`ATCT-*` facility in that cycle. The U.S. records cover the 50 states,
D.C., Puerto Rico, the U.S. Virgin Islands, Guam, and the Northern Mariana
Islands. Tower sprites sit at the corresponding airport reference points.
The snapshot is intended for educational exploration.

To refresh the snapshot, download the FAA's ATC and APT CSV ZIPs from the
same cycle and run `python tools/import_towers.py <ATC ZIP> <APT ZIP>`.
The importer joins the base tables by FAA site number and site type, and
records both archive SHA-256 values. Keep the original downloads outside Git.
