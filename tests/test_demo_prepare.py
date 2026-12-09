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


def test_saved_scores_go_stale_when_detection_code_changes(tmp_path: Path, monkeypatch):
    from aquawatch import config
    from aquawatch import demo as demo_mod

    monkeypatch.setattr(config, "MODELS_DIR", tmp_path)
    monkeypatch.setattr(demo_mod.config, "MODELS_DIR", tmp_path)
    assert demo_mod.precomputed_status("demo") == "no saved scores yet"

    prepare_dataset("demo")
    assert demo_mod.precomputed_status("demo") == "ok"

    # Simulate an edit to a detector module after the scores were saved.
    monkeypatch.setattr(demo_mod, "source_fingerprint", lambda: "edited")
    assert demo_mod.precomputed_status("demo") == "the detection code changed"
    assert load_precomputed("demo") is None


def test_source_fingerprint_covers_detectors_but_not_the_cli():
    from aquawatch import demo as demo_mod

    assert "detectors.py" not in demo_mod._NOT_SCORING
    assert "cli.py" in demo_mod._NOT_SCORING
    assert len(demo_mod.source_fingerprint()) == 64
