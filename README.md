# kgb-python

A clean-room Python reimplementation of **KGB**, the 1992 adventure game by Cryo Interactive, and its expanded
CD release **Conspiracy**, which adds a fourth chapter. You play Captain Rukov, newly transferred to
Department P of the KGB in Moscow in August 1991, investigating what first looks like a minor death.

The engine reads the original game's data files and runs the original chapter scripts in a Python
interpreter. It's written from what the files contain and from how the original program behaves: rooms,
characters, dialogue, the clock and its events, travel between places, the verb pointer, the inventory and
the map. The goal is to play the game on modern systems without DOSBox, the way it played in 1992.

> **Unofficial project.** This is an unofficial, non-commercial reimplementation made for preservation and
> study. It is not affiliated with, endorsed by or connected to Cryo Interactive, Virgin Games or any
> current owner of KGB or Conspiracy. **No game files are included:** to run it you need a legally
> obtained copy of KGB or Conspiracy. All rights to the game, its story, artwork, music and text belong
> to their owners.

| | |
|---|---|
| ![Chapter opening](docs/images/opening.png) | ![Rukov's office](docs/images/office.png) |
| The chapter opening, typed sentence and all | Rukov's first day at Department P |
| ![The verb square](docs/images/verbs.png) | ![Talking to Belov](docs/images/conversation.png) |
| Right click: choose what the pointer does | Talking to Belov: pick what Rukov says |
| ![The inventory](docs/images/inventory.png) | ![Travelling](docs/images/travel.png) |
| The inventory: take items in hand, use them on yourself or others | Travelling across Moscow |

![At Golitsin's](docs/images/militiaman.png)

## Status

Chapter 1 has been played from its opening to the briefing on the morning of the second day; the rest of
it, and the other chapters, load and run the same way but haven't been played through yet.

| Area | State |
|---|---|
| File formats: decompression, images, palettes, sprites, fonts, room packs, dialogue | done for both editions |
| Chapter scripts: variables, events, the clock, conversations, choices | runs the original scripts; chapter 1 played up to day 2 |
| Rooms, characters coming and going, door wipes, travel and chapter openings | done, timed against recordings of the original |
| Verb pointer and right-click verb square | done |
| Panel: settings menu (save, load, restart, quit), map, inventory screen, hourglass | done; saves use the port's own format |
| Rewind button | outlined, not working yet |
| Sound and music | not started |
| Conspiracy's full-motion video (`.BGF`) | out of scope |
| German and Spanish accented letters | not mapped yet |

Known gaps: characters don't walk across rooms, skin colours of some characters come out too red, and the
rooms' shade tables (translucent and dithered parts) are drawn opaque.

## Use

You need Python 3.8 or later (developed on 3.13). One-time setup, from this folder (installs `pygame` and
makes `py -3 -m kgb` work from any folder):

```
py -3 -m pip install -e .
```

Then:

```
py -3 -m kgb play                   # the game (or double-click run_game.bat)
py -3 -m kgb play --chapter 4 --room 3 --debug
```

**Where the game files go:** the game folder is the one containing `CSPPRG.EXE` (Conspiracy) or `KGBPRG.EXE`
(KGB 1992). Put a copy in a folder named `kgb_original` (or `kgb_original_2`, `_3`, …) next to this file, set
`KGB_DIR`, or use `C:\KGB`. `py -3 -m kgb info` shows which folder and edition were picked. The 1992 floppy
release has chapters 1-3; Conspiracy has all four.

**Playing:** the pointer shows what a left click does on the thing under it (Look, Talk, Go, Use, …), and the
red line above the panel spells it out ("Talk to Belov."). Right click opens the verb square to choose the
pointer's verb yourself; Smart Pointer goes back to the automatic one. The panel buttons, left to right:
settings (save, load, restart, quit), map, the inventory (click again to return to the room), the hourglass
(let five minutes pass) and the clock. In the inventory, take an item in hand and use it on Rukov, or go back
to the room and use it on someone; click the inventory again to put it away.

Keys: I or Tab opens the inventory, W waits, Esc goes back or quits, F1 outlines the clickable zones,
PgUp/PgDn step through rooms and 1-4 switch chapter (debugging aids).

## Tools

```
py -3 -m kgb view   C:\KGB          # the data viewer: backgrounds, sprites, dialogue search (Tk)
py -3 -m kgb check  C:\KGB          # decode everything and report problems (no window)
py -3 -m kgb export-images C:\KGB -o out   # all backgrounds and sprites as PNG
py -3 -m kgb export-text   C:\KGB -o out   # all dialogue as UTF-8
py -3 -m kgb script --chapter 4     # a readable listing of a chapter's script
```

## Tests

The tests use the game files in `kgb_original` (or `KGB_DIR`) and skip what they can't find. When a
Conspiracy copy is in a `kgb_original*` folder, chapter 4 checks run too.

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

## License

The code in this repository (the engine, the file-format readers, the tools and the tests) was written
from scratch for this project and is released under the MIT License (see `LICENSE`). It contains no code
copied or decompiled from the original program.

The MIT License covers only that code. It does not cover KGB or Conspiracy themselves, their files, or
anything made from them: artwork, text, music and the screenshots in `docs/images/`, which show the
original game's artwork and are included for illustration only. Those remain the property of their
owners.
