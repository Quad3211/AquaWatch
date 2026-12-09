"""Halifax DMA convert path — synthetic raw matrices (no network download)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from aquawatch import config
from aquawatch.halifax import (
    PSI_TO_METRES_HEAD,
    ZONE,
    convert,
    load_raw_matrices,
    recommended_cutoff,
)


@pytest.fixture()
def tiny_halifax_raw(tmp_path: Path) -> Path:
    """Two days × 24 hours of flow (m³/h) and pressure (psi)."""
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "dates.txt").write_text('"Date"\n2015-06-01\n2015-06-02\n', encoding="utf-8")
    hours = " ".join(f'"{h}"' for h in range(24))
    flow_day1 = " ".join(str(200.0 + h) for h in range(24))
    flow_day2 = " ".join(str(210.0 + h) for h in range(24))
    press_day1 = " ".join(str(50.0) for _ in range(24))
    press_day2 = " ".join(str(51.0) for _ in range(24))
    (raw / "dma1_flow.txt").write_text(f"{hours}\n{flow_day1}\n{flow_day2}\n", encoding="utf-8")
    (raw / "dma1_pressure.txt").write_text(f"{hours}\n{press_day1}\n{press_day2}\n", encoding="utf-8")
    return raw


def test_load_raw_matrices_shapes(tiny_halifax_raw: Path):
    dates, flow, press = load_raw_matrices(tiny_halifax_raw)
    assert list(dates) == [pd.Timestamp("2015-06-01"), pd.Timestamp("2015-06-02")]
    assert flow.shape == (2, 24)
    assert press.shape == (2, 24)
    assert flow.iloc[0, 0] == pytest.approx(200.0)


def test_convert_hourly_schema_and_psi_to_metres(tiny_halifax_raw: Path):
    readings = convert(tiny_halifax_raw)
    assert len(readings) == 48
    assert (readings["zone"] == ZONE).all()
    assert set(readings["simulated_leak_label"]) == {0}
    assert (readings["simulated_event_id"] == "").all()
    assert readings["flow_index"].iloc[0] == pytest.approx(200.0)
    assert readings["pressure_index"].iloc[0] == pytest.approx(round(50.0 * PSI_TO_METRES_HEAD, 3))
    assert readings["timestamp"].is_monotonic_increasing
    assert recommended_cutoff(readings).startswith("2015-06-")


def test_halifax_paths_configured():
    assert "halifax" in str(config.HALIFAX_DIR).lower()
    assert config.HALIFAX_CSV.name.endswith(".csv")
