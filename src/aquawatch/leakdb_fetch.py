"""Download the LeakDB Hanoi demo pack AquaWatch uses, and verify size.

Source: KIOS-Research/LeakDB ``CCWI-WDSA2018/Benchmarks/Hanoi_CMH.zip``
(~80 MB; not the full 14 GB Zenodo dump). Licence CC BY 4.0.
Vrachimis et al. (2018), LeakDB. Files go to ``data/external/leakdb/``
(gitignored, never committed).

    aquawatch leakdb fetch
"""

from __future__ import annotations

import urllib.request
from pathlib import Path

from aquawatch import config

OUT_DIR = config.LEAKDB_DIR
ZIP_NAME = "Hanoi_CMH.zip"
# GitHub raw URL for the demo zip (same file listed in the LeakDB repo).
URL = "https://github.com/KIOS-Research/LeakDB/raw/master/CCWI-WDSA2018/Benchmarks/Hanoi_CMH.zip"
# Size published by the GitHub contents API for that path.
EXPECTED_SIZE = 79_395_636
ATTEMPTS = 12


def download(partial: Path) -> None:
    """Fetch the zip into ``partial``, resuming when the server supports Range."""
    have = partial.stat().st_size if partial.exists() else 0
    headers = {"User-Agent": "aquawatch-fetch"}
    if have:
        headers["Range"] = f"bytes={have}-"
    request = urllib.request.Request(URL, headers=headers)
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
    target = config.LEAKDB_ZIP
    if target.exists() and target.stat().st_size == EXPECTED_SIZE:
        print(f"ok (cached)  {ZIP_NAME} ({target.stat().st_size / 1e6:.1f} MB)")
        print(f"\nVerified in {OUT_DIR}")
        return 0

    partial = target.with_suffix(target.suffix + ".part")
    for attempt in range(1, ATTEMPTS + 1):
        have = partial.stat().st_size if partial.exists() else 0
        print(
            f"downloading  {ZIP_NAME} (attempt {attempt}/{ATTEMPTS}, have {have:,} bytes) ...",
            flush=True,
        )
        try:
            download(partial)
        except OSError as exc:
            print(f"  network error: {exc}")
            continue
        size = partial.stat().st_size
        if size == EXPECTED_SIZE:
            partial.replace(target)
            print(f"ok           {ZIP_NAME} ({size / 1e6:.1f} MB)")
            print(f"\nVerified in {OUT_DIR}")
            return 0
        print(f"  size mismatch ({size:,} != {EXPECTED_SIZE:,}); starting again")
        partial.unlink(missing_ok=True)
    partial.unlink(missing_ok=True)
    print(f"FAILED       {ZIP_NAME}: not saved")
    return 1
