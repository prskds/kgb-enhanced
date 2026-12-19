"""Build the Windows release: a KGB folder with KGB.exe, and two zips of it: the game, and the
redrawn pictures' patches (remaster/), which unzip into the same KGB folder.

usage:  python tools/release/build.py [--out DIR]      (needs: pip install pygame pyinstaller)

The folder holds the program and the redrawn pictures' patches (remaster/), and no game files:
players copy their own KGB or Conspiracy folder into it, next to KGB.exe. Saves go in saves/
there too."""
import argparse
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, REPO)
from kgb import __version__  # noqa: E402

PLAYER_README = """KGB / Conspiracy, the Python port, version {version}
https://github.com/prskds/kgb-python

This is an unofficial, non-commercial reimplementation. It contains no game files: you need
your own copy of KGB or Conspiracy (Cryo Interactive, 1992).

To play:
  1. Copy your game's folder (the one with KGBPRG.EXE or CSPPRG.EXE and CHAP1.PAC) into this
     folder, under any name.
  2. Start KGB.exe.

The redrawn pictures (Enhanced graphics) are a separate download: unzip it into the same place,
so that its remaster folder ends up in this folder.

Recording (Ctrl+R) needs ffmpeg.exe in a folder named ffmpeg here.

The first start asks how the game should look and sound; all of it can be changed later in the
settings (the button at the bottom left). Saved games and settings are kept in the saves folder.
The remaster folder holds the patches for the redrawn pictures; they are useless without your
own game copy.
"""


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", default=os.path.join(REPO, "dist"))
    a = p.parse_args()
    work = os.path.join(a.out, "_build")
    subprocess.check_call([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed",
                           "--name", "KGB", "--paths", REPO, "--distpath", a.out,
                           "--workpath", work, "--specpath", work,
                           # the data viewer's Tk and the web's SSL: not used by the game
                           "--exclude-module", "tkinter", "--exclude-module", "_tkinter",
                           "--exclude-module", "ssl", "--exclude-module", "_ssl",
                           os.path.join(HERE, "launcher.py")])
    game = os.path.join(a.out, "KGB")
    shutil.copytree(os.path.join(REPO, "remaster"), os.path.join(game, "remaster"), dirs_exist_ok=True)
    for name in ("LICENSE", "README.md"):
        shutil.copy(os.path.join(REPO, name), os.path.join(game, name))
    with open(os.path.join(game, "HOW TO PLAY.txt"), "w", encoding="utf-8", newline="\r\n") as f:
        f.write(PLAYER_README.format(version=__version__))
    import zipfile
    zips = {"windows": [], "redrawn-pictures": []}
    for folder, _, files in os.walk(game):
        for f in files:
            full = os.path.join(folder, f)
            rel = os.path.relpath(full, a.out)
            zips["redrawn-pictures" if rel.split(os.sep)[1] == "remaster" else "windows"].append((full, rel))
    for kind, files in zips.items():
        path = os.path.join(a.out, "KGB-python-%s-%s.zip" % (__version__, kind))
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for full, rel in sorted(files, key=lambda x: x[1]):
                z.write(full, rel)
        print("zipped %s: %d files, %.1f MB" % (path, len(files), os.path.getsize(path) / 1e6))


if __name__ == "__main__":
    main()
