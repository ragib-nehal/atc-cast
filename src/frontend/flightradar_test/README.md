# ATCCast

Run this standalone React and Vite prototype from this directory with Node
20.19+ or 22.12+.

```sh
npm ci
npm run dev
```

`npm run build` creates the static bundle. `npm test` checks the bundled
tower coverage and search. The app bundles the FAA tower data and loads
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
