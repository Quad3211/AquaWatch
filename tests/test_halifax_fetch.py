"""Halifax fetch — no network; only the cached-file short circuit."""

from __future__ import annotations

from pathlib import Path

from aquawatch import halifax_fetch


def test_fetch_skips_when_cached_files_match(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.setattr(halifax_fetch, "OUT_DIR", tmp_path)

    def fake_md5(path: Path) -> str:
        return halifax_fetch.FILES[path.name][2]

    for name, (_url, size, _md5) in halifax_fetch.FILES.items():
        target = tmp_path / name
        target.write_bytes(b"x" * size)

    monkeypatch.setattr(halifax_fetch, "md5", fake_md5)
    assert halifax_fetch.fetch() == 0
    assert "cached" in capsys.readouterr().out.lower()


def test_halifax_settings_section_exists():
    from aquawatch.settings import get_settings

    ds = get_settings().dataset("halifax")
    assert ds.cutoff == "2016-01-01"
