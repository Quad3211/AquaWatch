"""Demo precompute and safety-check helpers (guide reliability / offline demo).

Writes scored held-out tables under ``models/`` (gitignored) with a JSON sidecar
so the Streamlit app can skip live fitting when the data and settings match.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from aquawatch import config
from aquawatch.data_loader import chronological_split, load_sensor_csv
from aquawatch.domain import code_version
from aquawatch.pipeline import score_all_methods
from aquawatch.settings import get_settings

# Built-in datasets the app can serve without an upload.
BUILTIN: dict[str, dict[str, Any]] = {
    "simulated": {
        "path": config.SIM_CSV,
        "cutoff_key": "simulated",
        "events": config.SIM_EVENTS_CSV,
        "flow_unit": "m³/h",
        "pressure_unit": "m",
        # Long label for captions / logs; sidebar_label is the Streamlit radio option.
        "label": "Simulated network (WNTR, 120 days, 40 leaks)",
        "sidebar_label": "Simulated network",
    },
    "intermittent": {
        "path": config.SIM_INTERMITTENT_CSV,
        "cutoff_key": "intermittent",
        "events": config.SIM_INTERMITTENT_EVENTS_CSV,
        "flow_unit": "m³/h",
        "pressure_unit": "m",
        "label": "Simulated network with supply lock-offs (zones 04-05)",
        "sidebar_label": "Supply lock-offs",
    },
    "demo": {
        "path": config.DEMO_CSV,
        "cutoff_key": "demo",
        "events": None,
        "flow_unit": "units/h",
        "pressure_unit": "units",
        "label": "Original demo CSV (14 days)",
        "sidebar_label": "Original demo",
    },
}


@dataclass(frozen=True)
class PrecomputedMeta:
    dataset: str
    data_sha256: str
    cutoff: str
    settings_fingerprint: str
    code_version: str
    prepared_at: str
    rows: int
    source_sha256: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "dataset": self.dataset,
            "data_sha256": self.data_sha256,
            "cutoff": self.cutoff,
            "settings_fingerprint": self.settings_fingerprint,
            "code_version": self.code_version,
            "prepared_at": self.prepared_at,
            "rows": self.rows,
            "source_sha256": self.source_sha256,
        }

    @staticmethod
    def from_dict(data: dict[str, Any]) -> PrecomputedMeta:
        return PrecomputedMeta(
            dataset=str(data["dataset"]),
            data_sha256=str(data["data_sha256"]),
            cutoff=str(data["cutoff"]),
            settings_fingerprint=str(data["settings_fingerprint"]),
            code_version=str(data["code_version"]),
            prepared_at=str(data["prepared_at"]),
            rows=int(data["rows"]),
            source_sha256=str(data.get("source_sha256", "")),
        )


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


# Package modules that cannot change a scored table (CLI, store, workflow, checks).
# Every other module, including any new one, counts, so a change to detection
# code always invalidates the saved scores. Works without git (e.g. a zip download).
_NOT_SCORING = frozenset(
    {
        "__init__.py",
        "alerts.py",  # wording of incidents only; never changes the saved scores
        "assistant.py",  # the chat assistant; never changes the saved scores
        "api.py",  # the REST API serves the store; it never scores
        "api_client.py",  # the dashboard's API client; it never scores
        "locations.py",  # map positions only; never changes the saved scores
        "battledim_fetch.py",
        "cli.py",
        "demo.py",
        "demo_check.py",
        "ingest.py",
        "report.py",
        "repository.py",
        "scoring.py",
        "workflow.py",
    }
)


def source_fingerprint() -> str:
    """SHA-256 over the package source that produces the scored tables."""
    package = Path(__file__).resolve().parent
    digest = hashlib.sha256()
    for module in sorted(package.glob("*.py")):
        if module.name in _NOT_SCORING:
            continue
        digest.update(module.name.encode())
        # Normalise line endings so a Windows checkout and a Unix one agree.
        digest.update(module.read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()


def scored_csv_path(dataset: str) -> Path:
    return config.MODELS_DIR / f"demo_scored_{dataset}.csv"


def scored_meta_path(dataset: str) -> Path:
    return config.MODELS_DIR / f"demo_scored_{dataset}.json"


def expected_meta(dataset: str) -> PrecomputedMeta | None:
    """What the sidecar must match for the current data and settings (None if CSV missing)."""
    info = BUILTIN.get(dataset)
    if info is None:
        return None
    path = Path(info["path"])
    if not path.exists():
        return None
    settings = get_settings()
    cutoff = settings.dataset(info["cutoff_key"]).cutoff
    return PrecomputedMeta(
        dataset=dataset,
        data_sha256=file_sha256(path),
        cutoff=str(cutoff),
        settings_fingerprint=settings.fingerprint(),
        code_version=code_version(),
        prepared_at="",  # filled on write
        rows=0,
        source_sha256=source_fingerprint(),
    )


def precomputed_status(dataset: str) -> str:
    """ "ok", or why the saved scores cannot be used (shown in the app sidebar)."""
    meta_path, csv_path = scored_meta_path(dataset), scored_csv_path(dataset)
    if not meta_path.exists() or not csv_path.exists():
        return "no saved scores yet"
    want = expected_meta(dataset)
    if want is None:
        return "data file missing"
    stored = PrecomputedMeta.from_dict(json.loads(meta_path.read_text(encoding="utf-8")))
    if stored.data_sha256 != want.data_sha256:
        return "the data file changed"
    if stored.cutoff != want.cutoff or stored.settings_fingerprint != want.settings_fingerprint:
        return "the settings changed"
    if stored.source_sha256 != want.source_sha256:
        return "the detection code changed"
    return "ok"


def sidecar_matches(dataset: str) -> bool:
    return precomputed_status(dataset) == "ok"


def load_precomputed(dataset: str) -> tuple[pd.DataFrame, PrecomputedMeta] | None:
    if not sidecar_matches(dataset):
        return None
    meta = PrecomputedMeta.from_dict(json.loads(scored_meta_path(dataset).read_text(encoding="utf-8")))
    frame = pd.read_csv(scored_csv_path(dataset), parse_dates=["timestamp"])
    return frame, meta


def save_precomputed(dataset: str, scored: pd.DataFrame, *, cutoff: str, data_path: Path) -> PrecomputedMeta:
    config.MODELS_DIR.mkdir(parents=True, exist_ok=True)
    settings = get_settings()
    meta = PrecomputedMeta(
        dataset=dataset,
        data_sha256=file_sha256(data_path),
        cutoff=str(cutoff),
        settings_fingerprint=settings.fingerprint(),
        code_version=code_version(),
        prepared_at=datetime.now(UTC).isoformat(timespec="seconds"),
        rows=len(scored),
        source_sha256=source_fingerprint(),
    )
    scored.to_csv(scored_csv_path(dataset), index=False)
    scored_meta_path(dataset).write_text(json.dumps(meta.as_dict(), indent=2) + "\n", encoding="utf-8")
    return meta


def prepare_dataset(dataset: str) -> PrecomputedMeta:
    """Score the held-out window for one built-in dataset and write models/ artifacts."""
    if dataset not in BUILTIN:
        raise ValueError(f"Unknown dataset {dataset!r}; choose from {sorted(BUILTIN)}")
    info = BUILTIN[dataset]
    path = Path(info["path"])
    if not path.exists():
        raise FileNotFoundError(f"Missing data file: {path}")
    cutoff = str(get_settings().dataset(info["cutoff_key"]).cutoff)
    train, test = chronological_split(load_sensor_csv(path), cutoff)
    scored = score_all_methods(train, test)
    return save_precomputed(dataset, scored, cutoff=cutoff, data_path=path)


def prepare_all() -> list[PrecomputedMeta]:
    return [prepare_dataset(name) for name in BUILTIN]


__all__ = [
    "BUILTIN",
    "PrecomputedMeta",
    "expected_meta",
    "file_sha256",
    "load_precomputed",
    "precomputed_status",
    "prepare_all",
    "prepare_dataset",
    "save_precomputed",
    "scored_csv_path",
    "scored_meta_path",
    "sidecar_matches",
    "source_fingerprint",
]
