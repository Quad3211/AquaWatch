"""Same as `aquawatch halifax fetch`."""

import sys

from aquawatch.cli import main

if __name__ == "__main__":
    raise SystemExit(main(["halifax", "fetch", *sys.argv[1:]]))
