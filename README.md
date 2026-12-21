# kgb-python

A clean-room Python reimplementation of **KGB**, the 1992 adventure game by Cryo Interactive, and its expanded
CD release **Conspiracy**, which adds a fourth chapter. You play Captain Rukov, newly transferred to
Department P of the KGB in Moscow in August 1991, investigating what first looks like a minor death.

The engine reads the original game's data files and runs the original chapter scripts in a Python
interpreter. It's written from what the files contain and from how the original program behaves: rooms,
characters, dialogue, the clock and its events, travel between places, the verb pointer, the inventory and
the map. The goal is to play the game on modern systems without DOSBox.

You choose how it looks, at any whole-number size your screen holds (960x600 and up):

- **Classic** is the game as it played in 1992: the original pictures and text, pixel for pixel, only
  larger.
- **Enhanced** keeps the same game and adds the port's own touches: the menus' text drawn at your
  screen's resolution, bolder and easier to read, and (with the redrawn pictures, a separate download)
  the pictures redrawn at four times the detail, sharper and cleaner.

The music can be the original AdLib sound, an enhanced AdLib in stereo, or the Roland MT-32 version through
a MIDI device. The very first start asks which you want; all of it can be changed later in the settings.

> **Unofficial project.** This is an unofficial, non-commercial reimplementation made for preservation and
> study. It is not affiliated with, endorsed by or connected to Cryo Interactive, Virgin Games or any
> current owner of KGB or Conspiracy. **No game files are included:** to run it you need a legally
> obtained copy of KGB or Conspiracy. All rights to the game, its story, artwork, music and text belong
> to their owners.

In each picture, left of the white line is **Classic**, right of it **Enhanced**.

| | |
|---|---|
| ![Chapter opening](docs/images/opening.png) | ![Rukov's office](docs/images/office.png) |
| The chapter opening, typed sentence and all | Rukov's first day at Department P |
| ![The verb square](docs/images/verbs.png) | ![Talking to Belov](docs/images/conversation.png) |
| Right click: choose what the pointer does | Talking to Belov: pick what Rukov says |
| ![The inventory](docs/images/inventory.png) | ![Travelling](docs/images/travel.png) |
| The inventory: take items in hand, use them on yourself or others | Travelling across Moscow |

![At Golitsin's](docs/images/militiaman.png)

At Golitsin's building: a portrait, the original on the left, redrawn on the right

## How to play

You need your own copy of KGB or Conspiracy: the folder with `KGBPRG.EXE` or `CSPPRG.EXE` in it. Any of
the three releases works: Conspiracy (CD), KGB on floppy disks, or the KGB beta.

### The game (Windows)

1. Download `KGB-python-...-windows.zip` from the [Releases page](https://github.com/prskds/kgb-python/releases)
   and unzip it. You get a folder named `KGB`.
2. Copy your game's folder into that `KGB` folder, under any name.
3. Start `KGB.exe`.

The first start asks how the game should look and sound. Both **Classic** and **Enhanced** work with just
this download; Enhanced then means sharper menu text.

### Add the redrawn pictures (optional)

4. Also download `KGB-python-...-redrawn-pictures.zip` from the same page, and unzip it in the same place,
   so that a `remaster` folder appears inside `KGB`, next to `KGB.exe`.
5. Choose **Enhanced** on the first start, or later in the settings (the button at the bottom left):
   Graphics > Mode: Enhanced. Graphics > Redrawn pictures is then On.

| You want | Download | Choose |
|---|---|---|
| The game as it was in 1992 | the game zip | Classic |
| The game with sharper text | the game zip | Enhanced |
| The game with the redrawn pictures too | both zips, unzipped in the same place | Enhanced |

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
| Redrawn pictures (Enhanced) | every chapter: rooms, characters in each talking frame, portraits, full-screen pictures, inventory objects, the panel |
| Music | Settings menu > Music > Sound: **Enhanced**, the default (the AdLib tunes, emulated: the game's driver and an OPL2 model, in the game's jukebox order; mixed in stereo with each voice in its own place and doubled by a second chip tuned slightly sharp), **Original** (the same tunes as the card played them, in mono), **MIDI** (the game's four MT-32 tunes sent to a MIDI device: a real MT-32 or an emulator's MIDI driver such as Munt gets them as they are, any other synth such as Windows' own gets them mapped to General MIDI sounds; not in the beta), or **Off** |
| Sound effects | not started |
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
| KGB, the beta | `KGBPRG.EXE` and `SPRITES.ANC` alone | 1-3 (or 1-4), English and French |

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
clickable zones. Ctrl+R starts and stops a recording of the picture and the music, saved as an MP4
in `recordings/` (needs `ffmpeg.exe` in an `ffmpeg/` folder or on the PATH; MIDI music is not
recorded). For debugging: PgUp/PgDn step through rooms, C held with 1-4 starts that chapter.

**Settings:** save, load and delete (any number of saves, each with a picture of the room), Game settings
(warnings, hints, release), Graphics (window or full screen; size from 960x600 up to what your screen
holds, or Automatic: the largest for Enhanced, 960x600 for Classic; Classic or Enhanced; textured or black background), music, backtrack (when the game offers
it), restart the chapter, a new game, quit. They are kept in `saves/options.json`.

**The port's own additions**, each optional:

- **Hints:** ask in the settings or press H; asking again says more, up to a plain answer. Written for
  the port, the same in all three releases (`kgb/hints.py`; `py -3 -m kgb hints` lists them).
- **Warnings:** a one-time nudge before a mistake that would leave the game unwinnable, such as leaving
  Golitsin's building without the matches (`kgb/warnings.py`; `py -3 -m kgb warnings` lists them).
- **Continue from here:** Rewind steps back through the chapter's lines and rooms, as in the original;
  the port can also play on from an earlier moment, undoing what came after (`kgb/rewind.py`).
- **Redrawn pictures** (Enhanced): rooms, characters, portraits and full-screen pictures at four times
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
- `tools/remaster/`: the redraw behind the redrawn pictures; `remaster/`: its patches

## License

The code in this repository (the engine, the file-format readers, the tools and the tests) was written
from scratch for this project and is released under the MIT License (see `LICENSE`). It contains no code
copied or decompiled from the original program.

The MIT License covers only that code. It does not cover KGB or Conspiracy themselves, their files, or
anything made from them: artwork, text, music and the screenshots in `docs/images/`, which show the
original game's artwork and are included for illustration only. Those remain the property of their
owners.
