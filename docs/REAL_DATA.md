# Using AquaWatch with a utility's own data

AquaWatch has only ever run on simulated data and public benchmarks. This page is the set-up for the day a utility shares real zone data, so that step is a data export, not a rewrite. Nothing here connects to a utility's systems: AquaWatch reads **exported files** only.

## What data is needed

Hourly readings **per metered zone (DMA)**, from the zone's inlet meter(s): total flow in and pressure at a reference point. **Zone totals only: no customer, account or address data.**

| Column | Required | Meaning |
|---|---|---|
| `timestamp` | yes | Start of the hour, local time, e.g. `2027-03-01 14:00:00` |
| `zone` | yes | Zone (DMA) name or code; any text, same spelling every time |
| `flow_index` | yes | Flow into the zone in that hour (any consistent unit, e.g. m³/h); 0 or more |
| `pressure_index` | yes | Pressure at the zone's reference point (any consistent unit, e.g. metres head); 0 or more |
| `supply_on` | no, but strongly advised for zones on schedules | 1 = supply on, 0 = supply cut (lock-off). Without it, AquaWatch infers cuts from near-zero flow. |

A template with the right columns is in [`data/templates/utility_export_template.csv`](../data/templates/utility_export_template.csv) (made-up example values).

Rules the loader enforces (`src/aquawatch/schema.py`): every required column present, readable timestamps, no negative flow or pressure, and one row per zone and hour. Missing hours are allowed and are recorded as data-quality gaps; flat-lined meters are recorded as data problems, never as leaks.

**How much history:** at least 4 weeks before the first period to check, ideally 8 or more (`[scoring] training_days`). A full year lets the optional learned forecast use season ([FORECAST.md](FORECAST.md)).

**Field outcomes (the real labels):** for evaluation, a list of repairs or confirmed leaks per zone with dates. These are never used for training; they are only used to score results, like the simulated labels today.

## Steps

1. **Check the export.** `aquawatch ingest path\to\export.csv --db data\pilot.db` validates the file and stops with a clear list of problems if anything is wrong.
2. **Add a dataset section** with a train/test cutoff chosen *before* looking at results, in `configs/default.toml`:
   ```toml
   [datasets.pilot]
   cutoff = "2027-03-01"     # train before, check after; fixed in advance
   ```
3. **Back-test offline** on the export (`aquawatch evaluate`) and compare warnings with the utility's repair log.
4. **Run the operational loop** on new exports: `aquawatch ingest` each new file, `aquawatch score` hourly or daily, `aquawatch status`, and the API (`aquawatch serve`) or `aquawatch incidents` for crews.
5. **Record every outcome** as incidents close. Those outcomes become the real-world evaluation set.

## Putting the areas on a map (optional)

The overview's **Which areas need a visit?** card can draw each area on a real map. It needs one small file, and a second one if you have it:

| File | Columns / format | Needed? |
|---|---|---|
| Zone locations (CSV) | `zone`, `latitude`, `longitude` (WGS84 decimal degrees, e.g. 18.01, -76.80), optional `name` | Yes, for a map |
| Zone boundaries (GeoJSON) | `FeatureCollection` of Polygon / MultiPolygon features, each with a `zone` property | No; without it, areas show as circles |

- Start from `data/templates/zone_locations_template.csv`. The `zone` values must match the `zone` column in the readings exactly.
- Use the inlet meter's position or the middle of the area. Zone-level positions only: **never customer addresses**.
- Most GIS tools (QGIS, ArcGIS) can export DMA polygons as GeoJSON in WGS84 (EPSG:4326); add or rename the attribute to `zone`.
- Load them in the app sidebar under **Map positions (optional)**. They are checked first (missing columns, numbers out of range, swapped latitude/longitude, repeated zones, shapes without a `zone`), and any area without a position is listed under the map.
- Locations of water infrastructure are sensitive: keep the files in the gitignored `data/external/` folder and never commit them.
- The background map tiles load from the internet (CARTO, based on OpenStreetMap). Offline, the areas still draw on a plain background, and the **Network diagram** view needs no positions at all.

The built-in simulated data uses `data/locations/illustrative_zones.csv` and `.geojson`: **made-up positions and shapes near Kingston**, labelled as such in the app. They are not NWC zones.

## What must not change when real data arrives

- **No training on labels** (repair logs, outcomes): scoring only.
- **No threshold tuning on the test period.** Tune on a validation window, and say so.
- **Warnings mean "investigate this pattern"**, until field outcomes show otherwise.
- **Read-only:** AquaWatch reads exports. It never writes to, controls or connects to SCADA or any operational system.

See [PILOT_RUNBOOK.md](PILOT_RUNBOOK.md) for how a pilot would be run.
