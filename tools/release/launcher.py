"""The built game's entry point: the same as `py -3 -m kgb` (no arguments: play)."""
import sys

from kgb.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
