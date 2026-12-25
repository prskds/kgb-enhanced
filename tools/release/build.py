"""Build the release for the system this runs on (Windows, Mac or Linux): a KGB folder with the
program and the pictures' patches (remaster/, redrawn/), and one archive of it: a single download
with everything but the player's game. With --android: only put together the folder that
buildozer makes the APK from (dist/android). .github/workflows/release.yml runs it for all.

usage:  python tools/release/build.py [--out DIR] [--android]   (needs: pip install pygame pyinstaller)

The folder holds no game files: players copy their own KGB or Conspiracy folder into it, next
to the program. Saves go in saves/ there too."""
import argparse
import os
import platform
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, REPO)
from kgb import __version__  # noqa: E402

PLAYER_README = """KGB / Conspiracy, the Python port, version {version}
https://github.com/prskds/kgb-enhanced

This is an unofficial, non-commercial reimplementation. It contains no game files: you need
your own copy of KGB or Conspiracy (Cryo Interactive, 1992).

To play:
  1. Copy your game's folder (the one with KGBPRG.EXE or CSPPRG.EXE and CHAP1.PAC) into this
     folder, under any name.
  2. Start {program}.
{first}
Enhanced graphics show the upscaled pictures; Classic is the game as it looked in 1992; Redrawn
(not finished yet) has the pictures drawn anew. All are in this folder: there is nothing else to
download.

Recording (Ctrl+R) needs {ffmpeg} in a folder named ffmpeg here.

The first start asks how the game should look and sound; all of it can be changed later in the
settings (the button at the bottom left). Saved games and settings are kept in the saves folder.
The remaster and redrawn folders hold the pictures' patches; they are useless without your own
game copy.
"""


PATCHES = ("remaster", "redrawn")
MAC_FIRST = """
On a Mac: the program is not signed, so macOS blocks it the first time. Open Terminal, type
"xattr -cr " (with the space), drag this folder into the window and press Return. Then start KGB.
"""


def android(out):
    """What buildozer needs: the program, the patches, its settings and pygame's recipe."""
    here, there = os.path.join(HERE, "android"), os.path.join(out, "android")
    shutil.copytree(here, there, dirs_exist_ok=True)
    skip = shutil.ignore_patterns("__pycache__")
    for name in ("kgb",) + PATCHES:
        shutil.copytree(os.path.join(REPO, name), os.path.join(there, name), dirs_exist_ok=True, ignore=skip)
    # Android's own count of versions: 0.2.0b1 -> 20001, 0.2.0 -> 20099
    final, _, beta = __version__.partition("b")
    number = 0
    for part in final.split(".") + [beta or "99"]:
        number = number * 100 + int(part)
    spec = os.path.join(there, "buildozer.spec")
    with open(spec, encoding="utf-8") as f:
        text = f.read()
    with open(spec, "w", encoding="utf-8", newline="\n") as f:
        f.write(text.replace("{version}", __version__).replace("{number}", str(number)))
    print("ready for buildozer: " + there)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", default=os.path.join(REPO, "dist"))
    p.add_argument("--android", action="store_true")
    a = p.parse_args()
    if a.android:
        return android(a.out)
    system = {"win32": "windows", "darwin": "mac"}.get(sys.platform, "linux")
    if system == "mac":
        system += "-apple-silicon" if platform.machine() == "arm64" else "-intel"
    work = os.path.join(a.out, "_build")
    subprocess.check_call([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
                           # a Mac "app" could not see the folder it is in
                           "--console" if system.startswith("mac") else "--windowed",
                           "--name", "KGB", "--paths", REPO, "--distpath", a.out,
                           "--workpath", work, "--specpath", work,
                           # the data viewer's Tk and the web's SSL: not used by the game
                           "--exclude-module", "tkinter", "--exclude-module", "_tkinter",
                           "--exclude-module", "ssl", "--exclude-module", "_ssl",
                           os.path.join(HERE, "launcher.py")])
    game = os.path.join(a.out, "KGB")
    for name in PATCHES:
        shutil.copytree(os.path.join(REPO, name), os.path.join(game, name), dirs_exist_ok=True)
    for name in ("LICENSE", "README.md"):
        shutil.copy(os.path.join(REPO, name), os.path.join(game, name))
    with open(os.path.join(game, "HOW TO PLAY.txt"), "w", encoding="utf-8", newline="\r\n") as f:
        f.write(PLAYER_README.format(
            version=__version__, program="KGB.exe" if system == "windows" else "KGB",
            ffmpeg="ffmpeg.exe" if system == "windows" else "ffmpeg",
            first=MAC_FIRST if system.startswith("mac") else ""))
    if system != "windows":                       # tar keeps what makes the program startable
        import tarfile
        path = os.path.join(a.out, "KGB-enhanced-%s-%s.tar.gz" % (__version__, system))
        with tarfile.open(path, "w:gz") as t:
            t.add(game, "KGB")
        print("packed %s: %.1f MB" % (path, os.path.getsize(path) / 1e6))
        return
    import zipfile
    files = []
    for folder, _, names in os.walk(game):
        for f in names:
            full = os.path.join(folder, f)
            files.append((full, os.path.relpath(full, a.out)))
    path = os.path.join(a.out, "KGB-enhanced-%s-windows.zip" % __version__)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for full, rel in sorted(files, key=lambda x: x[1]):
            z.write(full, rel)
    print("zipped %s: %d files, %.1f MB" % (path, len(files), os.path.getsize(path) / 1e6))


if __name__ == "__main__":
    main()
