"""Incident workflow state machine (build guide D1).

Allowed path:

    NEW -> ACKNOWLEDGED -> FIELD_CHECK -> CLOSED(outcome)

Scoring opens incidents as NEW and may extend their hours/volume, but never
moves status. Only this module (and the CLI/API that call it) changes status,
and every change is written to ``incident_events``.
"""

from __future__ import annotations

from aquawatch.domain import Incident, IncidentStatus, Outcome
from aquawatch.errors import DataError
from aquawatch.repository import Database, IncidentRepo

TRANSITIONS: dict[IncidentStatus, frozenset[IncidentStatus]] = {
    IncidentStatus.NEW: frozenset({IncidentStatus.ACKNOWLEDGED}),
    IncidentStatus.ACKNOWLEDGED: frozenset({IncidentStatus.FIELD_CHECK}),
    IncidentStatus.FIELD_CHECK: frozenset({IncidentStatus.CLOSED}),
    IncidentStatus.CLOSED: frozenset(),
}


def transition(
    db: Database,
    incident_id: str,
    to_status: IncidentStatus,
    *,
    actor: str = "ops",
    note: str = "",
    outcome: Outcome | None = None,
) -> Incident:
    """Move an incident to ``to_status`` if the transition is allowed.

    Closing requires an ``outcome``. Illegal moves raise ``DataError`` and leave
    the store unchanged.
    """
    if to_status is IncidentStatus.CLOSED and outcome is None:
        raise DataError("Closing an incident requires an outcome")
    if to_status is not IncidentStatus.CLOSED and outcome is not None:
        raise DataError("Outcome is only set when closing an incident")

    repo = IncidentRepo(db)
    current = repo.get(incident_id)
    allowed = TRANSITIONS[current.status]
    if to_status not in allowed:
        raise DataError(
            f"Incident {incident_id} is {current.status.value}; "
            f"cannot move to {to_status.value} "
            f"(allowed: {', '.join(s.value for s in sorted(allowed)) or 'none'})"
        )
    return repo.apply_transition(
        incident_id,
        from_status=current.status,
        to_status=to_status,
        actor=actor,
        note=note,
        outcome=outcome,
    )


def acknowledge(db: Database, incident_id: str, *, actor: str = "ops", note: str = "") -> Incident:
    return transition(db, incident_id, IncidentStatus.ACKNOWLEDGED, actor=actor, note=note)


def field_check(db: Database, incident_id: str, *, actor: str = "ops", note: str = "") -> Incident:
    return transition(db, incident_id, IncidentStatus.FIELD_CHECK, actor=actor, note=note)


def close(
    db: Database,
    incident_id: str,
    *,
    outcome: Outcome,
    actor: str = "ops",
    note: str = "",
) -> Incident:
    return transition(
        db,
        incident_id,
        IncidentStatus.CLOSED,
        actor=actor,
        note=note,
        outcome=outcome,
    )


__all__ = [
    "TRANSITIONS",
    "acknowledge",
    "close",
    "field_check",
    "transition",
]
