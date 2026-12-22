"""kgb-enhanced: a clean-room Python reimplementation of Cryo's KGB / Conspiracy (1992).

Standard library only. You must supply your own copy of the original game files.
"""
import os
import sys

__version__ = "0.1.3"

# The folder the game works from: game copies, saves/ and remaster/ are found here. The project
# folder when run from source; the executable's folder when built (PyInstaller sets sys.frozen).
ROOT = os.path.dirname(os.path.abspath(sys.executable)) if getattr(sys, "frozen", False) \
    else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
