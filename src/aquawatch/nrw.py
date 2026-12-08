"""IWA Non-Revenue Water, UARL and Infrastructure Leakage Index (planning metrics).

Public Lambert / IWA formulas for **scenario and sizing language** on simulated or
illustrative inputs. Not a claim of real NWC water savings. An AquaWatch alert
still means investigate, not leak confirmed.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class NrwInputs:
    """Annual volumes in m³; network descriptors for UARL.

    ``Lm_km``: mains length (km). ``Nc``: number of service connections.
    ``Lp_km``: total length of private pipes to the customer meter (km); often
    approximated as ``Nc * average_length_km``. ``P_m``: average operating
    pressure (metres of head).
    """

    system_input_m3: float
    billed_authorized_m3: float
    unbilled_authorized_m3: float = 0.0
    apparent_losses_m3: float = 0.0
    Lm_km: float = 50.0
    Nc: int = 2000
    Lp_km: float = 20.0
    P_m: float = 40.0


@dataclass(frozen=True)
class NrwResult:
    system_input_m3: float
    authorized_consumption_m3: float
    nrw_m3: float
    nrw_share: float
    real_losses_m3: float
    apparent_losses_m3: float
    uarl_m3_per_year: float
    ili: float
    world_bank_band: str
    note: str


def uarl_m3_per_year(Lm_km: float, Nc: int, Lp_km: float, P_m: float) -> float:
    """Lambert et al. Unavoidable Annual Real Losses (m³/year).

    ``UARL (L/day) = (18 * Lm + 0.80 * Nc + 25 * Lp) * P``, then × 365 / 1000
    for m³/year. Lengths in km, ``P`` in metres of pressure.
    """
    litres_per_day = (18.0 * Lm_km + 0.80 * Nc + 25.0 * Lp_km) * P_m
    return litres_per_day * 365.0 / 1000.0


def world_bank_band(ili: float) -> str:
    """World Bank ILI performance band (illustrative labels A–D)."""
    if ili < 1.5:
        return "A (ILI < 1.5: excellent physical loss control)"
    if ili < 2.0:
        return "B (1.5 ≤ ILI < 2: good)"
    if ili < 4.0:
        return "C (2 ≤ ILI < 4: average; improvement justified)"
    if ili < 8.0:
        return "D (4 ≤ ILI < 8: poor)"
    return "E (ILI ≥ 8: very poor physical loss control)"


def compute_nrw(inputs: NrwInputs) -> NrwResult:
    """NRW, real losses, UARL and ILI from annual volumes and network size."""
    if inputs.system_input_m3 <= 0:
        raise ValueError("system_input_m3 must be positive")
    authorized = inputs.billed_authorized_m3 + inputs.unbilled_authorized_m3
    nrw = inputs.system_input_m3 - authorized
    if nrw < 0:
        raise ValueError("authorized consumption exceeds system input")
    real = max(0.0, nrw - inputs.apparent_losses_m3)
    uarl = uarl_m3_per_year(inputs.Lm_km, inputs.Nc, inputs.Lp_km, inputs.P_m)
    ili = real / uarl if uarl > 0 else float("nan")
    return NrwResult(
        system_input_m3=inputs.system_input_m3,
        authorized_consumption_m3=authorized,
        nrw_m3=nrw,
        nrw_share=nrw / inputs.system_input_m3,
        real_losses_m3=real,
        apparent_losses_m3=inputs.apparent_losses_m3,
        uarl_m3_per_year=uarl,
        ili=ili,
        world_bank_band=world_bank_band(ili) if ili == ili else "n/a",
        note=(
            "Illustrative IWA / Lambert planning metrics on the volumes you supplied. "
            "Not a measurement of real NWC savings. AquaWatch alerts mean investigate, "
            "not leak confirmed."
        ),
    )


def demo_scenario() -> NrwResult:
    """Documented demo defaults for ``aquawatch nrw`` (not Jamaica utility data)."""
    # Rough 5-zone simulated network scale: ~50 km mains, ~2k connections, 40 m head.
    # Annual input ~ year of ~45e3 m³/week from the Insights tab caption order of magnitude.
    return compute_nrw(
        NrwInputs(
            system_input_m3=2_300_000.0,
            billed_authorized_m3=1_600_000.0,
            unbilled_authorized_m3=50_000.0,
            apparent_losses_m3=80_000.0,
            Lm_km=50.0,
            Nc=2000,
            Lp_km=20.0,
            P_m=40.0,
        )
    )


def result_as_dict(result: NrwResult) -> dict[str, float | str]:
    return asdict(result)


__all__ = [
    "NrwInputs",
    "NrwResult",
    "compute_nrw",
    "demo_scenario",
    "result_as_dict",
    "uarl_m3_per_year",
    "world_bank_band",
]
