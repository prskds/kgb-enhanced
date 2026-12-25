"""kgb-enhanced: a clean-room Python reimplementation of Cryo's KGB / Conspiracy (1992).

Standard library only. You must supply your own copy of the original game files.
"""
import os
import sys

__version__ = "0.2.0b1"

# The folder the game works from: remaster/ and redrawn/ are found here. The project
# folder when run from source; the executable's folder when built (PyInstaller sets sys.frozen).
ROOT = os.path.dirname(os.path.abspath(sys.executable)) if getattr(sys, "frozen", False) \
    else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Where the player's things are: the game copies and saves/. The same folder, but on Android (see
# kgb/phone.py), where an update of the app replaces ROOT.
ANDROID = "ANDROID_ARGUMENT" in os.environ
HOME = os.path.join(os.environ["ANDROID_PRIVATE"], "kgb") if ANDROID else ROOT
if ANDROID:
    os.makedirs(HOME, exist_ok=True)
