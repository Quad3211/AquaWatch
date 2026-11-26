"""Precomputed demo scores under models/ (gitignored)."""

from __future__ import annotations

from pathlib import Path

from aquawatch.demo import (
    load_precomputed,
    prepare_dataset,
    scored_csv_path,
    scored_meta_path,
    sidecar_matches,
)


def test_prepare_demo_writes_matching_sidecar(tmp_path: Path, monkeypatch):
    from aquawatch import config
    from aquawatch import demo as demo_mod

    monkeypatch.setattr(config, "MODELS_DIR", tmp_path)
    monkeypatch.setattr(demo_mod.config, "MODELS_DIR", tmp_path)

    meta = prepare_dataset("demo")
    assert meta.rows > 0
    assert scored_csv_path("demo").exists()
    assert scored_meta_path("demo").exists()
    assert sidecar_matches("demo")
    loaded = load_precomputed("demo")
    assert loaded is not None
    frame, loaded_meta = loaded
    assert len(frame) == meta.rows
    assert loaded_meta.settings_fingerprint == meta.settings_fingerprint
