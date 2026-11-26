"""Thin wrapper: aquawatch demo check."""

from __future__ import annotations

import sys

from aquawatch.cli import main

if __name__ == "__main__":
    raise SystemExit(main(["demo", "check", *sys.argv[1:]]))
