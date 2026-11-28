# U.S. control tower map

Run this standalone React and Vite prototype from this directory with Node
20.19+ or 22.12+.

```sh
npm ci
npm run dev
```

`npm run build` creates the static bundle. `npm test` checks the bundled
tower coverage and search. The map uses bundled boundaries and facility
data, so it does not make requests to a map tile provider.

## Components

`App.jsx` owns tower selection. `TowerDirectory` renders the searchable list,
and `TowerMap` owns the Leaflet viewport and controls. `TowerLayer` renders
markers and calls `onSelect(tower)` on activation. A future menu can consume
the selected tower in `App.jsx`. Add other overlays, such as planes, as sibling
layers through `TowerMap`'s render child, which receives the Leaflet map.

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

The basemap bundles Natural Earth boundaries from [world-atlas](https://github.com/topojson/world-atlas)
and U.S. Census Bureau boundaries from [us-atlas](https://github.com/topojson/us-atlas).
