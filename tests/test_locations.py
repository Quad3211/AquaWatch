"""Tests for zone locations (src/aquawatch/locations.py): the files behind the dashboard map."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from aquawatch import config
from aquawatch.errors import DataError
from aquawatch.locations import load_zone_map, read_boundaries, read_points

ROOT = Path(__file__).resolve().parents[1]


def _csv(text: str) -> bytes:
    return text.strip().encode("utf-8")


def test_illustrative_positions_cover_every_builtin_zone():
    zone_map = load_zone_map(config.ZONE_LOCATIONS_CSV, config.ZONE_BOUNDARIES_GEOJSON, illustrative=True)
    zones = sorted(pd.read_csv(config.SIM_CSV, usecols=["zone"])["zone"].unique())
    placed, missing = zone_map.for_zones(zones)
    assert missing == [] and len(placed) == len(zones)
    assert zone_map.illustrative and zone_map.notes == []
    assert all("illustrative" in name for name in placed["name"])


def test_template_is_valid():
    points = read_points(ROOT / "data" / "templates" / "zone_locations_template.csv")
    assert list(points.columns) == ["zone", "latitude", "longitude", "name"] and len(points) == 2


def test_short_column_names_and_missing_name_are_accepted():
    points = read_points(_csv("Zone,Lat,Lng\nA, 18.0, -76.8\nB,18.1,-76.7"))
    assert points["name"].tolist() == ["A", "B"]
    assert points["latitude"].tolist() == [18.0, 18.1]


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("zone,latitude\nA,18", "missing column"),
        ("zone,latitude,longitude\n", "no rows"),
        ("zone,latitude,longitude\nA,north,-76.8", "must be numbers"),
        ("zone,latitude,longitude\nA,-76.8,18.0\nB,200,10", "Are the columns swapped"),
        ("zone,latitude,longitude\nA,18,-76.8\nA,18.1,-76.7", "repeated: A"),
    ],
)
def test_bad_points_are_refused(text: str, message: str):
    with pytest.raises(DataError, match=message):
        read_points(_csv(text))


def _shape(zone: str | None, kind: str = "Polygon") -> dict:
    ring = [[-76.8, 18.0], [-76.79, 18.0], [-76.79, 18.01], [-76.8, 18.0]]
    return {
        "type": "Feature",
        "properties": {} if zone is None else {"zone": zone},
        "geometry": {"type": kind, "coordinates": [ring] if kind == "Polygon" else ring[0]},
    }


def test_boundaries_get_ids_and_missing_shapes_are_noted():
    shapes = json.dumps({"type": "FeatureCollection", "features": [_shape("A")]}).encode()
    zone_map = load_zone_map(_csv("zone,latitude,longitude\nA,18,-76.8\nB,18.1,-76.7"), shapes)
    assert zone_map.boundaries is not None and zone_map.boundaries["features"][0]["id"] == "A"
    assert zone_map.notes == ["No boundary for: B (shown as points only)."]
    assert not zone_map.illustrative


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        (b"not json", "Could not read"),
        (json.dumps({"type": "Feature"}).encode(), "FeatureCollection"),
        (json.dumps({"type": "FeatureCollection", "features": []}).encode(), "no features"),
        (json.dumps({"type": "FeatureCollection", "features": [_shape("A", "Point")]}).encode(), "Polygon"),
        (json.dumps({"type": "FeatureCollection", "features": [_shape(None)]}).encode(), "no 'zone'"),
    ],
)
def test_bad_boundaries_are_refused(payload: bytes, message: str):
    with pytest.raises(DataError, match=message):
        read_boundaries(payload)


def test_zones_without_a_position_are_reported():
    zone_map = load_zone_map(_csv("zone,latitude,longitude\nA,18,-76.8"))
    placed, missing = zone_map.for_zones(["A", "C"])
    assert placed["zone"].tolist() == ["A"] and missing == ["C"]
