"""IWA NRW / UARL / ILI planning metrics."""

from __future__ import annotations

import pytest

from aquawatch.nrw import NrwInputs, compute_nrw, demo_scenario, uarl_m3_per_year, world_bank_band


def test_uarl_hand_worked():
    # (18*10 + 0.8*1000 + 25*5) * 30 = (180+800+125)*30 = 1105*30 = 33150 L/day
    # *365/1000 = 12099.75 m³/year
    assert abs(uarl_m3_per_year(10.0, 1000, 5.0, 30.0) - 12_099.75) < 0.01


def test_ili_and_band():
    result = compute_nrw(
        NrwInputs(
            system_input_m3=1_000_000,
            billed_authorized_m3=700_000,
            unbilled_authorized_m3=0,
            apparent_losses_m3=50_000,
            Lm_km=10.0,
            Nc=1000,
            Lp_km=5.0,
            P_m=30.0,
        )
    )
    assert result.nrw_m3 == 300_000
    assert result.real_losses_m3 == 250_000
    assert abs(result.ili - 250_000 / 12_099.75) < 0.01
    assert result.world_bank_band.startswith("E")
    assert "investigate" in result.note.lower() or "not" in result.note.lower()


def test_world_bank_bands():
    assert world_bank_band(1.0).startswith("A")
    assert world_bank_band(1.7).startswith("B")
    assert world_bank_band(3.0).startswith("C")
    assert world_bank_band(5.0).startswith("D")
    assert world_bank_band(9.0).startswith("E")


def test_rejects_bad_volumes():
    with pytest.raises(ValueError):
        compute_nrw(NrwInputs(system_input_m3=0, billed_authorized_m3=0))
    with pytest.raises(ValueError):
        compute_nrw(NrwInputs(system_input_m3=100, billed_authorized_m3=200))


def test_demo_scenario_runs():
    demo = demo_scenario()
    assert demo.nrw_m3 > 0 and demo.ili > 0
