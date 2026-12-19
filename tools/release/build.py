"""Build the Windows release: a KGB folder with KGB.exe, ready to zip.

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

The first start asks how the game should look and sound; all of it can be changed later in the
settings (the button at the bottom left). Saved games and settings are kept in the saves folder.
The remaster folder holds the patches for the redrawn pictures (Enhanced graphics); they are
useless without your own game copy.
"""


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", default=os.path.join(REPO, "dist"))
    a = p.parse_args()
    work = os.path.join(a.out, "_build")
    subprocess.check_call([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed",
                           "--name", "KGB", "--paths", REPO, "--distpath", a.out,
                           "--workpath", work, "--specpath", work,
                           os.path.join(HERE, "launcher.py")])
    game = os.path.join(a.out, "KGB")
    shutil.copytree(os.path.join(REPO, "remaster"), os.path.join(game, "remaster"), dirs_exist_ok=True)
    for name in ("LICENSE", "README.md"):
        shutil.copy(os.path.join(REPO, name), os.path.join(game, name))
    with open(os.path.join(game, "HOW TO PLAY.txt"), "w", encoding="utf-8", newline="\r\n") as f:
        f.write(PLAYER_README.format(version=__version__))
    zip_path = shutil.make_archive(os.path.join(a.out, "KGB-python-%s-windows" % __version__), "zip", a.out, "KGB")
    print("built", game, "\nzipped", zip_path)


if __name__ == "__main__":
    main()
