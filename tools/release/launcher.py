"""The built game's entry point: the same as `py -3 -m kgb` (no arguments: play)."""
import multiprocessing
import sys

from kgb.__main__ import main

if __name__ == "__main__":
    multiprocessing.freeze_support()              # the music's process starts this program again
    sys.exit(main())
