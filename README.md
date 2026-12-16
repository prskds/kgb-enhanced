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
  screen's resolution, bolder and easier to read, and the pictures redrawn at four times the detail,
  sharper and cleaner (the redrawn pictures are still being tested and are not in the repo yet; see
  below).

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

## Status

Chapter 1 has been played from its opening to the briefing on the morning of the second day; the rest of
it, and the other chapters, load and run the same way but haven't been played through yet.

| Area | State |
|---|---|
| File formats: decompression, images, palettes, sprites, fonts, room packs, dialogue | done for all three releases |
| Chapter scripts: variables, events, the clock, conversations, choices | runs the original scripts; chapter 1 played up to day 2 |
| Rooms, characters coming and going, door wipes, travel and chapter openings | done, timed against recordings of the original |
| Verb pointer and right-click verb square | done |
| Panel: settings menu (save, load, restart, quit), map, inventory screen, hourglass | done; saves use the port's own format |
| Rewind button | done, plus the port's own "Continue from here" |
| Music | Settings menu > Music > Sound: **Enhanced**, the default (the AdLib tunes, emulated: the game's driver and an OPL2 model, in the game's jukebox order; mixed in stereo with each voice in its own place and doubled by a second chip tuned slightly sharp), **Original** (the same tunes as the card played them, in mono), **MIDI** (the game's four MT-32 tunes sent to a MIDI device: a real MT-32 or an emulator's MIDI driver such as Munt gets them as they are, any other synth such as Windows' own gets them mapped to General MIDI sounds; not in the beta), or **Off** |
| Sound effects | not started |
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
py -3 -m kgb play --no-music
py -3 -m kgb play --window          # in a window instead of full screen (this run only)
py -3 -m kgb play --no-title        # skip the logo, the KGB title and the credits
```

The very first start asks a few things before anything plays: the graphics (Enhanced or Classic),
the music (Enhanced, Original or MIDI; each tune plays as you pick it), and whether you want the port's
warnings and hints (both on unless you say otherwise). All can be changed later in the settings.

A new game opens as the original does: Cryo's animated logo (LOGO.HNM, which the original's `logo`
program played first), the Virgin logo, the 1992 KGB title (KGB.SEK) to BUROKRAT, and the credits. The
credits then start over and keep going, with the music, until you click or press a key. A
click or a key fades quickly to the next part (the title and its credits are one part); Esc fades out and skips the rest. The game then fades in, full
screen, the picture 960x600 and centred on a dimmed backdrop of the game's own faces (or black: settings >
Graphics > Background). Esc when nothing is open asks you to press Esc again to quit.

The settings button (bottom left) opens the port's own menu: ask for a hint, save and load (a full-screen
list, no limit on the number of saved games; each shows its number, the place, the chapter and the game's
clock, when it was saved, and a small picture of the room; "New save" makes a new one, a click on a save
saves over it), **Game settings** (warnings and hints, each on or off; the release playing and its folder;
with more than one copy, picking another restarts the game with it), **Graphics** (display: windowed or full screen; resolution: 960x600 up to the
largest whole multiple of 320x200 your screen holds; mode: Enhanced, the default, adds the port's own
touches: at 960x600 and up the menu text is drawn at your screen's resolution, bolder and engraved,
the narration with a thinner dark edge, and the red line above the panel has a block shadow; or Classic, the original look; background: textured
or black; kept in
`saves/options.json`), music, backtrack, restart, quit. The mouse wheel scrolls menus; a click
outside a menu closes it. **Hints** (also the H key; they can be turned off) are the port's own, written for it and the same in
all three releases: the port looks at where you are, what you carry and how far the chapter has got, and
shows the hint that fits as red narration. Asking again for the same hint says more, up to a plain
answer. They are listed by `py -3 -m kgb hints` and kept in one table in `kgb/hints.py`; chapter 1 is
covered step by step, chapters 2 to 4 at their main turning points.

**Warnings** are the port's own one-time nudges, so that missing something easy to overlook does not leave
you in a game that can no longer be won: for example "You stop, suddenly feeling as though you forgot
something." when you leave Golitsin's building without the matches, after his sister's visit (you stop;
the next try goes through). They can be turned off in settings > Game settings.
They are listed by `py -3 -m kgb warnings` and kept in one table in `kgb/warnings.py`, where each is an
entry to add or remove. Saved games remember which were given.

**Redrawn pictures** (Enhanced graphics, 640x400 and up; settings > Graphics > Redrawn pictures):
the rooms, the portraits (every talking frame) and the full-screen pictures are shown redrawn at four
times the detail, sharper and cleaner. This is still being tested and adjusted: the patches are not in
the repo yet, and without them the option is not offered (Enhanced graphics then means sharper text).
The repo will never hold pictures for this, only patches in `remaster/`: each is the difference between
a redrawn picture and the original enlarged, filed under a fingerprint of the original, so it is useless
without your own game copy. The game adds the two at startup; characters, text and menus are drawn over
them as before. Making patches needs the upscaling
tools (not shipped): `py -3 -m kgb remaster export DIR` writes every picture as the game draws it,
and `py -3 -m kgb remaster make SRC UP` turns the redrawn versions into patches.

**Rewind** (the button under the clock, or Backspace) looks back over the chapter, as in the original:
the button splits into back and forward halves (also the arrow keys or the mouse wheel) that step through
the lines said and the rooms seen, with the clock as it was; any other click, a right click or Esc comes
back to the present. The port adds **Continue from here**: on a moment where the game was waiting for
you, it plays on from there after you confirm, and everything after it is undone. The history starts
with each chapter and is kept in saved games, but you can only continue from moments since the game
was loaded (`kgb/rewind.py`).

**Where the game files go:** copy your game folder (the one with `KGBPRG.EXE` or `CSPPRG.EXE` and
`CHAP1.PAC`) into this folder, under any name; `conspiracy`, `kgb_disk` and `kgb_beta` are the usual ones
and git ignores them. You don't need to know which release you have: the game works it out from the files.
Three releases are supported:

| Release | Recognised by | Chapters |
|---|---|---|
| Conspiracy, the CD release | `CSPPRG.EXE` | 1-4, several languages |
| KGB on floppy disks | `KGBPRG.EXE` and `CHAP4.PAC` | 1-4, English |
| KGB, the beta | `KGBPRG.EXE` without chapter 4 | 1-3, English and French |

With more than one copy present, Conspiracy is played first, then the floppy release, then the beta; settings >
Game settings shows which one is playing and switches. A saved game loads only in the
release that made it: each release lays out the game's memory its own way. You can
also pass a folder (`py -3 -m kgb play D:\games\KGB`), set `KGB_DIR`, or use `C:\KGB`. `py -3 -m kgb info`
shows which folder and release were picked.

**Playing:** the pointer shows what a left click does on the thing under it (Look, Talk, Go, Use, …), and the
red line above the panel spells it out ("Talk to Belov."). Right click opens the verb square to choose the
pointer's verb yourself; Smart Pointer goes back to the automatic one. The panel buttons, left to right:
settings (save, load, restart, quit), map, the inventory (click again to return to the room), the hourglass
(the clock runs, about a game minute a second, until you click or something happens; W does the same) and the clock, whose
colon blinks. In the inventory, take an item in hand and use it on Rukov, or go back
to the room and use it on someone; click the inventory again to put it away.

Keys: I or Tab opens the inventory, W waits, Esc goes back (twice to quit), F1 outlines the clickable zones,
PgUp/PgDn step through rooms and C held with 1-4 starts that chapter from its beginning (debugging aids).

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

## License

The code in this repository (the engine, the file-format readers, the tools and the tests) was written
from scratch for this project and is released under the MIT License (see `LICENSE`). It contains no code
copied or decompiled from the original program.

The MIT License covers only that code. It does not cover KGB or Conspiracy themselves, their files, or
anything made from them: artwork, text, music and the screenshots in `docs/images/`, which show the
original game's artwork and are included for illustration only. Those remain the property of their
owners.
