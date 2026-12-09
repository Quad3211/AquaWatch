"""LeakDB fetch — no network; only the cached-size short circuit."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from aquawatch import leakdb_fetch


def test_fetch_skips_when_cached_size_matches(tmp_path: Path, monkeypatch, capsys):
    zip_path = tmp_path / "Hanoi_CMH.zip"
    zip_path.write_text("placeholder", encoding="utf-8")

    real_stat = Path.stat

    def fake_stat(self: Path, *args, **kwargs):
        if self == zip_path:
            return SimpleNamespace(st_size=leakdb_fetch.EXPECTED_SIZE)
        return real_stat(self, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", fake_stat)
    monkeypatch.setattr(leakdb_fetch, "OUT_DIR", tmp_path)
    monkeypatch.setattr(leakdb_fetch.config, "LEAKDB_DIR", tmp_path)
    monkeypatch.setattr(leakdb_fetch.config, "LEAKDB_ZIP", zip_path)
    assert leakdb_fetch.fetch() == 0
    assert "cached" in capsys.readouterr().out.lower()


def test_leakdb_settings_section_exists():
    from aquawatch.settings import get_settings

    ds = get_settings().dataset("leakdb")
    assert ds.cutoff.startswith("2017-")
    assert ds.detect_within_hours == 168
