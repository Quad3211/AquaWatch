# Zone locations (for the map)

`illustrative_zones.csv` and `illustrative_zones.geojson` give the five simulated areas
**made-up positions and shapes near Kingston**, only so the dashboard map has something to
show. They are not real NWC zones, meter sites or boundaries.

For a utility's own areas, start from `data/templates/zone_locations_template.csv` and put the
real files in the gitignored `data/external/` folder (locations of water infrastructure should
not be committed). See `docs/REAL_DATA.md`.
