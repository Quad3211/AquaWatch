"""Convert Halifax DMA1 pack to AquaWatch format. Same as `aquawatch halifax prepare`."""

import sys

from aquawatch.cli import main

if __name__ == "__main__":
    raise SystemExit(main(["halifax", "prepare", *sys.argv[1:]]))
