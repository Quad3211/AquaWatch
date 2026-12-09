"""Convert LeakDB Hanoi pack to AquaWatch format. Same as `aquawatch leakdb prepare`."""

import sys

from aquawatch.cli import main

if __name__ == "__main__":
    raise SystemExit(main(["leakdb", "prepare", *sys.argv[1:]]))
