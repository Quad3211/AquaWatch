"""The utility export template in docs/REAL_DATA.md must stay loadable."""

from __future__ import annotations

from aquawatch import config
from aquawatch.data_loader import load_sensor_csv

TEMPLATE = config.PROJECT_ROOT / "data" / "templates" / "utility_export_template.csv"


def test_template_passes_the_data_contract():
    frame = load_sensor_csv(TEMPLATE)
    assert {"timestamp", "zone", "flow_index", "pressure_index", "supply_on"} <= set(frame.columns)
    assert (frame["simulated_leak_label"] == 0).all()  # real exports carry no labels
