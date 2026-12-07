# Synthetic application fixtures

These files are the application contract fixtures. Everything in them is
invented: no recording, airport, advisory, weather report, or aircraft is
real.

- **Creator:** the project team, generated for APP0 on November 27, 2026
  (from the `app-demo` branch). This branch carries only the airport and
  context fixtures; the replay clips and release review stay on `app-demo`.
- **License:** project fixtures, free to reuse within the repository.
- **Kind:** synthetic. Airport IDs `900001` and
  `900002` are made up and are not OurAirports rows. Every context layer has
  `is_illustrative: true` and points at `example.org`.
- **Intended test:** `tests/test_schemas.py` (`AppContractTests`). Each
  fixture must validate, and each must fail when its invariant is broken.
  ATCCast's dev server serves them as the default `data/` folder; the page
  labels the context as illustrative and never draws the synthetic airports.

| File | Contents and expected behavior |
| --- | --- |
| `airports.geojson` | Four invented airports (two in New York, one each in Alaska and Hawaii) with `[longitude, latitude]` points; swapping the pair fails validation. |
| `context.json` | Advisories `available` with one ground stop, weather `stale` with one METAR and one TAF, and aircraft `available` with one position and `rejected_count: 1`. |

## Provider payloads (`providers/`)

Invented payloads in the real response shapes, for `tests/test_context_snapshots.py`
(APP3). The shapes were checked against one live response from each provider
on November 27, 2026; the values and codes are invented and match the airport
fixture above. Each payload has a sibling `.meta.json` with its source, times,
coverage, `is_illustrative: true`, and SHA-256.

| File | Contents and expected behavior |
| --- | --- |
| `nas_status.xml` | FAA NAS Status XML: two ground stops (one without a reason), a ground delay program, three closures (one with a NOTAM range, one without, one whose NOTAM range disagrees with its published start and is rejected), a departure delay and an arrival delay in the general delay list plus one with an unknown direction that is rejected, and an unrecognized Deicing entry that is rejected. |
| `nas_status.empty.xml` | A feed with no active events: an `available` layer with no items. |
| `awc_weather.json` | A METAR, a TAF without `validTimeTo` (stays null), a SPECI without an observation time (rejected), and a station that is not in the catalog (unlinked). |
| `adsb_point.json` | Four aircraft: one complete, one on the ground with no speed or callsign (nulls), one without `seen_pos` (rejected), and one with latitude 95 (rejected). |

## Checksums (SHA-256)

```text
3f8652aa60d5ce9bd519a4cc2533b2311d18347cbf95627cea1dc78390ffde1b  airports.geojson
f27bdec32980d0526eaddd2872b71aed43e1f36f8a9bd2ee7d779e7b7eadc2fe  context.json
d1d485ee181d409d28f9df560f934de4e31fb1205f20cbd06e253bd33edb0c2c  providers/nas_status.xml
0b3008b9ae69828889720b511f66b5952f37aac3fdf97ecc4f3f312982db538f  providers/nas_status.empty.xml
e37e845f6aa84311ed701e6f100eb9fcfc0fd6c0957ee5ed4b4e1a6a623de1cc  providers/awc_weather.json
820ee4ec271797d6144a0bd9174b5c7d7131b3a42d02494e07b6da8de0521a45  providers/adsb_point.json
```

Update this table and the checksums whenever a fixture changes.
