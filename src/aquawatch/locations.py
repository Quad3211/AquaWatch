"""Where each area (zone / DMA) is on a map: load and check a zone-locations file.

Two kinds of file, both optional:

* **Points** (CSV, required for a map): one row per zone with ``zone``,
  ``latitude``, ``longitude`` (WGS84 decimal degrees) and an optional ``name``.
  Use the point where the area's inlet meter is, or the middle of the area.
* **Boundaries** (GeoJSON, optional): a ``FeatureCollection`` of Polygon or
  MultiPolygon features, each with a ``zone`` property, drawn as shaded areas.

The built-in simulated datasets use ``data/locations/illustrative_zones.csv``:
**made-up positions** near Kingston so the map has something to show. They are
not real NWC zones and not real meter sites.

A utility's real locations are critical-infrastructure data: keep them in the
gitignored ``data/external/`` folder (never commit them). Only zone-level
positions are needed; never customer addresses.
"""

from __future__ import annotations

import io
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from aquawatch.errors import DataError

REQUIRED = ("zone", "latitude", "longitude")


@dataclass(frozen=True)
class ZoneMap:
    """Checked zone positions, plus optional boundaries and any warnings."""

    points: pd.DataFrame  # zone, latitude, longitude, name
    boundaries: dict[str, Any] | None = None
    illustrative: bool = False
    notes: list[str] = field(default_factory=list)

    def for_zones(self, zones: list[str]) -> tuple[pd.DataFrame, list[str]]:
        """Points for the zones in the data, and the zones that have no position."""
        known = self.points[self.points["zone"].isin(zones)]
        missing = sorted(set(zones) - set(known["zone"]))
        return known, missing


def read_points(source: str | Path | bytes) -> pd.DataFrame:
    """Read and check a zone-locations CSV (path or uploaded bytes)."""
    try:
        if isinstance(source, bytes):
            frame = pd.read_csv(io.BytesIO(source), dtype={"zone": str})
        else:
            frame = pd.read_csv(source, dtype={"zone": str})
    except (OSError, ValueError, pd.errors.ParserError) as exc:
        raise DataError(f"Could not read the zone-locations file: {exc}") from exc
    frame.columns = [str(c).strip().lower() for c in frame.columns]
    frame = frame.rename(columns={"lat": "latitude", "lon": "longitude", "lng": "longitude"})
    missing = [c for c in REQUIRED if c not in frame.columns]
    if missing:
        raise DataError(f"Zone-locations file is missing column(s): {', '.join(missing)}")
    if frame.empty:
        raise DataError("Zone-locations file has no rows")
    frame["zone"] = frame["zone"].astype(str).str.strip()
    for col in ("latitude", "longitude"):
        frame[col] = pd.to_numeric(frame[col], errors="coerce")
    bad = frame[frame[["latitude", "longitude"]].isna().any(axis=1)]
    if len(bad):
        raise DataError(f"Latitude/longitude must be numbers (zones: {', '.join(bad['zone'].head(5))})")
    out_of_range = frame[(frame["latitude"].abs() > 90) | (frame["longitude"].abs() > 180)]
    if len(out_of_range):
        raise DataError(
            "Latitude must be between -90 and 90 and longitude between -180 and 180 "
            f"(zones: {', '.join(out_of_range['zone'].head(5))}). Are the columns swapped?"
        )
    dupes = frame.loc[frame["zone"].duplicated(), "zone"]
    if len(dupes):
        raise DataError(f"Each zone must appear once (repeated: {', '.join(sorted(set(dupes)))})")
    if "name" not in frame.columns:
        frame["name"] = frame["zone"]
    frame["name"] = frame["name"].fillna(frame["zone"]).astype(str)
    return frame[["zone", "latitude", "longitude", "name"]].reset_index(drop=True)


def read_boundaries(source: str | Path | bytes) -> dict[str, Any]:
    """Read and check a GeoJSON FeatureCollection whose features carry a ``zone`` property."""
    try:
        raw = source if isinstance(source, bytes) else Path(source).read_bytes()
        data = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError) as exc:
        raise DataError(f"Could not read the boundaries file: {exc}") from exc
    if not isinstance(data, dict) or data.get("type") != "FeatureCollection":
        raise DataError("Boundaries must be a GeoJSON FeatureCollection")
    features = data.get("features") or []
    if not features:
        raise DataError("Boundaries file has no features")
    for i, feature in enumerate(features):
        geometry = (feature or {}).get("geometry") or {}
        if geometry.get("type") not in {"Polygon", "MultiPolygon"}:
            raise DataError(f"Feature {i} must be a Polygon or MultiPolygon")
        zone = ((feature or {}).get("properties") or {}).get("zone")
        if zone in (None, ""):
            raise DataError(f"Feature {i} has no 'zone' property")
        feature["id"] = str(zone)  # plotly matches shapes to rows by id
    return data


def load_zone_map(
    points: str | Path | bytes,
    boundaries: str | Path | bytes | None = None,
    *,
    illustrative: bool = False,
) -> ZoneMap:
    """Points (required) and boundaries (optional), checked against each other."""
    frame = read_points(points)
    shapes = None if boundaries is None else read_boundaries(boundaries)
    notes: list[str] = []
    if shapes is not None:
        shaped = {str(f["id"]) for f in shapes["features"]}
        unshaped = sorted(set(frame["zone"]) - shaped)
        if unshaped:
            notes.append(f"No boundary for: {', '.join(unshaped)} (shown as points only).")
    return ZoneMap(points=frame, boundaries=shapes, illustrative=illustrative, notes=notes)


__all__ = ["REQUIRED", "ZoneMap", "load_zone_map", "read_boundaries", "read_points"]
