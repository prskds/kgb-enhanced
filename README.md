# kgb-enhanced

**A clean-room Python port with upscaled graphics, which supports a classic mode.**

It plays **KGB**, the 1992 adventure game by Cryo Interactive, and **Conspiracy**, its later CD release,
from your own copy of the game. Both have all four chapters. You play Captain Rukov, newly transferred to
Department P of the KGB in Moscow in August 1991, investigating what first looks like a minor death.

The engine reads the original game's data files and runs the original chapter scripts in a Python
interpreter. It's written from what the files contain and from how the original program behaves: rooms,
characters, dialogue, the clock and its events, travel between places, the verb pointer, the inventory and
the map. The goal is to play the game on modern systems without DOSBox.

You choose how it looks, at any whole-number size your screen holds (960x600 and up):

- **Classic** is the game as it played in 1992: the original pictures and text, pixel for pixel, only
  larger.
- **Enhanced** keeps the same game with upscaled graphics: every picture redrawn at four times the
  detail, sharper and cleaner, the text drawn at your screen's resolution, and smooth transitions
  between rooms, portraits and people coming and going.
- **Redrawn** has the pictures drawn anew, with the originals as the guide. It isn't finished: some rooms
  and people still look rough or show their Enhanced picture.

All three are in the one download, and you can switch between them in the settings (or with Ctrl+G) at any time.

The music can be the original AdLib sound, an enhanced AdLib in stereo, or the Roland MT-32 version through
a MIDI device. The very first start asks which you want; all of it can be changed later in the settings.

> **Unofficial project.** This is an unofficial, non-commercial reimplementation made for preservation and
> study. It is not affiliated with, endorsed by or connected to Cryo Interactive, Virgin Games or any
> current owner of KGB or Conspiracy. **No game files are included:** to run it you need a legally
> obtained copy of KGB or Conspiracy. All rights to the game, its story, artwork, music and text belong
> to their owners.

Each picture shows the same moment twice: **Classic** on the left, **Enhanced** on the right. On a big
screen, Enhanced also draws its text, menus and icons smaller, so they cover less of the picture.

![The title and credits](docs/images/title.png)
The title, with the credits over it

![Chapter opening](docs/images/opening.png)
The chapter opening, typed sentence and all

![Talking to Belov](docs/images/conversation.png)
Rukov's first day at Department P: choosing what to say to Belov

![The landing](docs/images/landing.png)
A landing in a building on Kursk street

![Travelling](docs/images/travel.png)
Travelling across Moscow

## How to play

You need your own copy of KGB or Conspiracy: the folder with `KGBPRG.EXE` or `CSPPRG.EXE` in it. Any of
the three releases works: Conspiracy (CD), KGB on floppy disks, or the KGB beta.

### The game (Windows)

1. Download `KGB-enhanced-...-windows.zip` from the [Releases page](https://github.com/prskds/kgb-enhanced/releases)
   and unzip it. You get a folder named `KGB`. This one file holds everything, the redrawn pictures too.
2. Copy your game's folder into that `KGB` folder, under any name.
3. Start `KGB.exe`.

The first start asks how the game should look and sound: choose **Enhanced** for the upscaled graphics or
**Classic** for the game as it was in 1992. To change it later, open the settings (the button at the bottom
left) > Graphics.

If you have the older version with its separate redrawn-pictures download, you only need this one now.

### Android, Mac and Linux (test versions)

These are new, built automatically and not played through yet. They are with the test releases on the same
[Releases page](https://github.com/prskds/kgb-enhanced/releases).

- **Android** (`...-android.apk`; a 64-bit phone with Android 7 or later): put your unzipped game folder on the
  phone, open the `.apk` there and allow the install. The first start asks for the game's folder and copies it into
  the app. Tap to click, hold for a right click, drag to move the pointer or scroll a list; the back button is Esc.
- **Mac** (`...-mac-apple-silicon.tar.gz` or `...-mac-intel.tar.gz`) and **Linux** (`...-linux.tar.gz`): as on
  Windows, with the program named `KGB`. The Mac program isn't signed; `HOW TO PLAY.txt` in it says how to open it.

### From the source code (any system with Python)

The repo already holds the redrawn pictures' patches, so nothing else is needed for them. See [Use](#use)
below: in short, `py -3 -m pip install -e .`, copy your game's folder into this folder, then
`py -3 -m kgb play`.

## Status

Chapter 1 has been played through to its end, and chapter 2 is being played; chapters 3 and 4 load and
run the same way but haven't been played through yet.

| Area | State |
|---|---|
| File formats: decompression, images, palettes, sprites, fonts, room packs, dialogue | done for all three releases |
| Chapter scripts: variables, events, the clock, conversations, choices | runs the original scripts; chapter 1 played through, chapter 2 under way |
| Rooms, characters coming and going, door wipes, travel and chapter openings | done, timed against recordings of the original |
| Verb pointer and right-click verb square | done |
| Panel: settings menu (save, load, restart, quit), map, inventory screen, hourglass | done; saves use the port's own format |
| Rewind button | done, plus the port's own "Continue from here" |
| Shadows and dark rooms (the rooms' shade tables) | done, with the game's own darkening tables |
| Sharper pictures (Enhanced) | every chapter: rooms, characters in each talking frame, portraits, full-screen pictures, inventory objects, the panel |
| Music | Settings menu > Music > Sound: **Enhanced**, the default (the AdLib tunes, emulated: the game's driver and an OPL2 model, in the game's jukebox order; mixed in stereo with each voice in its own place and doubled by a second chip tuned slightly sharp), **Original** (the same tunes as the card played them, in mono), **MIDI** (the game's four MT-32 tunes sent to a MIDI device: a real MT-32 or an emulator's MIDI driver such as Munt gets them as they are, any other synth such as Windows' own gets them mapped to General MIDI sounds; not in the beta), or **Off** |
| Sound effects | none found in KGB: its files and program only play music (Conspiracy's own program not checked) |
| Conspiracy's full-motion video (`.BGF`) | out of scope |
| German and Spanish accented letters | not mapped yet |

Known gaps: characters don't walk across rooms (they appear and disappear), and the skin of some
characters comes out too red, in Classic and Enhanced alike.

## Use

Running from the source code. Needs Python 3.8 or later (developed on 3.13). Once, from this folder:

```
py -3 -m pip install -e .
```

**Game files:** copy your game folder (the one with `KGBPRG.EXE` or `CSPPRG.EXE`) into this folder under
any name; `conspiracy`, `kgb_disk` and `kgb_beta` are ignored by git. The release is detected from the files:

| Release | Recognised by | Chapters |
|---|---|---|
| Conspiracy, the CD release | `CSPPRG.EXE` | 1-4, several languages |
| KGB on floppy disks | `KGBPRG.EXE` and `SPRA.ANC` | 1-4, English |
| KGB, the beta | `KGBPRG.EXE` and `SPRITES.ANC` alone | 1-3 only, English and French |

With several copies, Conspiracy is played first, then the floppy release, then the beta; settings > Game
settings switches. A saved game loads only in the release that made it. You can also pass a folder
(`py -3 -m kgb play D:\games\KGB`), set `KGB_DIR`, or use `C:\KGB`; `py -3 -m kgb info` shows what was picked.

**Run:**

```
py -3 -m kgb play                   # or double-click run_game.bat
py -3 -m kgb play --window          # in a window (this run only)
py -3 -m kgb play --no-title        # skip the logos, the title and the credits
py -3 -m kgb play --no-music
py -3 -m kgb play --record          # record from the very start (needs ffmpeg)
py -3 -m kgb play --chapter 4 --room 3 --debug
```

The first start asks for the graphics, the music, and the warnings and hints. In the opening, a click or
a key skips to the next part; Esc skips all of it.

**Playing:** the pointer shows what a left click does, and the red line above the panel spells it out
("Talk to Belov."). Right click opens the verb square. The panel, left to right: settings, map,
inventory, hourglass (let time pass) and the clock, with Rewind under it.

Keys: I or Tab inventory, W wait, H hint, Backspace rewind, Esc back (twice to quit), F1 shows the
clickable zones, Ctrl+G switches between the graphics modes. Ctrl+R starts and stops a recording of the picture and the music, saved as an MP4
in `recordings/` (needs `ffmpeg.exe` in an `ffmpeg/` folder or on the PATH; MIDI music is not
recorded). For debugging: PgUp/PgDn step through rooms, C held with 1-4 starts that chapter.

**Settings:** save, load and delete (any number of saves, each with a picture of the room), Game settings
(warnings, hints, release), Graphics (window or full screen; size from 960x600 up to what your screen
holds, or Automatic: the largest for Enhanced, 960x600 for Classic; ratio: widescreen, the
default, stretched to fill the screen, or normal; Classic or Enhanced; black or textured background), music, backtrack (when
the game offers it), restart the chapter, a new game, quit. They are kept in `saves/options.json`.

**The port's own additions**, each optional:

- **Hints:** ask in the settings or press H; asking again says more, up to a plain answer. Written for
  the port, the same in all three releases (`kgb/hints.py`; `py -3 -m kgb hints` lists them).
- **Warnings:** a one-time nudge before a mistake that would leave the game unwinnable, such as leaving
  Golitsin's building without the matches (`kgb/warnings.py`; `py -3 -m kgb warnings` lists them).
- **Continue from here:** Rewind steps back through the chapter's lines and rooms, as in the original;
  the port can also play on from an earlier moment, undoing what came after (`kgb/rewind.py`).
- **Sharper pictures** (Enhanced): rooms, characters, portraits and full-screen pictures at four times
  the detail. The repo holds no pictures, only patches in `remaster/` (the difference from the original,
  filed under its fingerprint), useless without your own copy. The tools that make them, and how to
  change a picture, are in [`tools/remaster`](tools/remaster/README.md).

## Tools

```
py -3 -m kgb view   C:\KGB          # the data viewer: backgrounds, sprites, dialogue search (Tk)
py -3 -m kgb check  C:\KGB          # decode everything and report problems (no window)
py -3 -m kgb export-images C:\KGB -o out   # all backgrounds and sprites as PNG
py -3 -m kgb export-text   C:\KGB -o out   # all dialogue as UTF-8
py -3 -m kgb script --chapter 4     # a readable listing of a chapter's script
```

## Tests

The tests run against every release found in the project (or `KGB_DIR`) and skip the checks for a
release that isn't there.

```
py -3 -m unittest discover -s tests -v
```

## Layout

- `kgb/cryo.py`: the two Cryo decompressors
- `kgb/gamefiles.py`: finds and loads backgrounds, sprite banks, dialogue
- `kgb/text.py`: the word dictionary and phrase decoder
- `kgb/image.py`: palettes and image writers
- `kgb/pac.py`: room packs, zones, the room renderer
- `kgb/script.py`: the chapter script decoder
- `kgb/vm.py`: the chapter script interpreter
- `kgb/state.py`: chapter state from the script (starting room, room names, doors)
- `kgb/engine.py`, `kgb/display.py`: the game (pygame)
- `kgb/viewer.py`, `kgb/__main__.py`: the data viewer and the command line
- `docs/FORMATS.md`: everything learned about the file formats and the original program's behaviour
- `tools/`: development aids for studying the original program (`unlzexe.py` unpacks it, `disasm.py`
  disassembles it into `build/`, which is kept out of version control and must not be shared)
- `tools/release/`: the builds for every platform (run by `.github/workflows/release.yml`)
- `tools/remaster/`: the redraw behind the redrawn pictures; `remaster/`: its patches

## License

The code in this repository (the engine, the file-format readers, the tools and the tests) was written
from scratch for this project and is released under the MIT License (see `LICENSE`). It contains no code
copied or decompiled from the original program.

The MIT License covers only that code. It does not cover KGB or Conspiracy themselves, their files, or
anything made from them: artwork, text, music and the screenshots in `docs/images/`, which show the
original game's artwork and are included for illustration only. Those remain the property of their
owners.
