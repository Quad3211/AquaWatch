"""Same as `aquawatch leakdb fetch`."""

import sys

from aquawatch.cli import main

if __name__ == "__main__":
    raise SystemExit(main(["leakdb", "fetch", *sys.argv[1:]]))
