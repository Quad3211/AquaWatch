"""Download the Halifax DMA flow/pressure pack AquaWatch uses, and verify it.

Source: 4TU.ResearchData DOI 10.4121/17169383.v3 (CC BY 4.0) —
Henriques da Silva, Schmidt, Duchesne, Fortin St-Gelais (2022), data underlying
"On-line warning system for pipe burst using Bayesian dynamic linear models".
Files go to ``data/external/halifax/raw/`` (gitignored, never committed).

AquaWatch fetches only DMA1 flow, DMA1 pressure, and the shared dates file
(enough for zone-level hourly readings). Temperature and the authors' R script
are not required.

    aquawatch halifax fetch
"""

from __future__ import annotations

import hashlib
import urllib.request
from pathlib import Path

from aquawatch import config

OUT_DIR = config.HALIFAX_RAW_DIR
# filename -> (URL, expected byte size, MD5)
FILES: dict[str, tuple[str, int, str]] = {
    "dma1_flow.txt": (
        "https://data.4tu.nl/file/b07b9b7a-2065-4607-9d72-8885414c2854/fce6633e-1385-4a9b-b34d-3a4e410ed7ab",
        296_323,
        "313577aa074569505cc20dd4c271a5ca",
    ),
    "dma1_pressure.txt": (
        "https://data.4tu.nl/file/b07b9b7a-2065-4607-9d72-8885414c2854/6a994c5e-790d-482e-ba98-cea55ed5e885",
        296_265,
        "23a92a14003049f836af0faadd36692b",
    ),
    "dates.txt": (
        "https://data.4tu.nl/file/b07b9b7a-2065-4607-9d72-8885414c2854/ce684a43-0be0-4df9-81bb-4642dbb9f827",
        8_048,
        "dc3001a9f138523e8c5b11952e5a0386",
    ),
}

ATTEMPTS = 12


def md5(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(url: str, partial: Path) -> None:
    """Fetch one file into ``partial``, resuming when the server supports Range."""
    have = partial.stat().st_size if partial.exists() else 0
    headers = {"User-Agent": "aquawatch-fetch"}
    if have:
        headers["Range"] = f"bytes={have}-"
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=120) as response:
        resumed = getattr(response, "status", None) == 206
        mode = "ab" if resumed else "wb"
        remaining = int(response.headers.get("Content-Length") or 0)
        total = (have if resumed else 0) + remaining
        with partial.open(mode) as fh:
            while chunk := response.read(1 << 20):
                fh.write(chunk)
    got = partial.stat().st_size
    if total and got != total:
        raise OSError(f"connection closed after {got:,} of {total:,} bytes")


def fetch() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    failed: list[str] = []
    for name, (url, expected_size, expected_md5) in FILES.items():
        target = OUT_DIR / name
        if target.exists() and target.stat().st_size == expected_size and md5(target) == expected_md5:
            print(f"ok (cached)  {name}")
            continue
        partial = target.with_suffix(target.suffix + ".part")
        for attempt in range(1, ATTEMPTS + 1):
            have = partial.stat().st_size if partial.exists() else 0
            print(
                f"downloading  {name} (attempt {attempt}/{ATTEMPTS}, have {have:,} bytes) ...",
                flush=True,
            )
            try:
                download(url, partial)
            except OSError as exc:
                print(f"  network error: {exc}")
                continue
            size = partial.stat().st_size
            digest = md5(partial)
            if size == expected_size and digest == expected_md5:
                partial.replace(target)
                print(f"ok           {name} ({size / 1e3:.1f} KB)")
                break
            print(f"  mismatch (size {size:,} md5 {digest}); starting this file again")
            partial.unlink(missing_ok=True)
        else:
            partial.unlink(missing_ok=True)
            failed.append(name)
            print(f"FAILED       {name}: not saved")
    if failed:
        print(f"\n{len(failed)} file(s) failed verification: {failed}")
        return 1
    print(f"\nAll {len(FILES)} files verified in {OUT_DIR}")
    return 0
