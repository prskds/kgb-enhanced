"""Command line:  python -m kgb [view|check|info|export-images|export-text] [game_folder] ..."""
import argparse
import os
import sys

from . import ANDROID, image
from .cryo import DecodeError, decompress_a
from .gamefiles import GameDir, GameNotFound, project_game_dirs


def _message(title, text):
    """A message box (Windows), for the built game, which has no console."""
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, title, 0x40)
    except Exception:                     # Mac and Linux: a window with the text in it
        print(text)
        try:
            import pygame
            pygame.init()
            window = pygame.display.set_mode((900, 320))
            pygame.display.set_caption(title)
            font = pygame.font.Font(None, 26)
            for i, line in enumerate(text.split("\n")):
                window.blit(font.render(line, True, (230, 230, 230)), (24, 24 + 32 * i))
            pygame.display.flip()
            while not any(e.type in (pygame.QUIT, pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN)
                          for e in pygame.event.get()):
                pygame.time.wait(30)
            pygame.quit()
        except Exception:
            pass


def guess_game_dir():
    """KGB_DIR, then the copy chosen in the settings (Game settings), then the game copies in the
    project (Conspiracy, then the floppy disks, then the beta), then C:\\KGB, then cwd."""
    chosen = None
    try:
        from .engine import load_options
        from .gamefiles import PROJECT_DIR
        folder = load_options().get("copy")
        chosen = os.path.join(PROJECT_DIR, folder) if folder else None
    except Exception:
        pass
    for c in [os.environ.get("KGB_DIR"), chosen] + project_game_dirs() + [r"C:\KGB", os.getcwd()]:
        if c and os.path.isdir(c):
            try:
                return GameDir(c).root
            except GameNotFound:
                pass
    return None


def cmd_info(game, args):
    print("Game folder:", game.root)
    print("Edition:", game.edition, "- chapters", ", ".join(map(str, game.chapter_numbers())))
    print("Backgrounds:", ", ".join(game.backgrounds()))
    print("Sprite banks:", ", ".join(game.sprite_banks()))
    print("Dialogue:", ", ".join("CHAP%d%s" % c for c in game.chapters()))
    return 0


def cmd_check(game, args):
    """Decode everything and report. Useful to confirm the decoders work on *your* files."""
    bad = 0

    def report(label, ok, total):
        nonlocal bad
        flag = "OK  " if ok == total else "FAIL"
        bad += ok != total
        print("%s %-28s %d/%d" % (flag, label, ok, total))

    ok = 0
    names = game.names("SQX") + game.names("SCR")
    for n in names:
        ext = "SQX" if game.has(n + ".SQX") else "SCR"
        try:
            data = game.read(n + "." + ext)
            decompress_a(data, 2)
            ok += 1
        except DecodeError:
            print("  cannot decode", n)
    report("SQX/SCR decompress", ok, len(names))
    ok = 0
    bgs = game.backgrounds()
    for n in bgs:
        try:
            pix, pal = game.load_background(n)
            ok += len(pix) == 64000
        except DecodeError:
            pass
    report("background images (64000 B)", ok, len(bgs))
    good = total = 0
    for bank in game.sprite_banks():
        for f in game.load_bank(bank):
            if f.w > 2:
                total += 1
                good += f.pixels is not None
    report("sprite frames", good, total)
    for chap, lang in game.chapters():
        book = game.phrases(chap, lang)
        good = sum(1 for i, t in book.all() if t.strip())
        report("CHAP%d%s phrases" % (chap, lang), good, len(book) - 1)  # entry 0 is empty
    print("\nAll good." if not bad else "\n%d check(s) FAILED." % bad)
    return 1 if bad else 0


def cmd_export_images(game, args):
    out = args.out
    os.makedirs(out, exist_ok=True)
    for n in game.backgrounds():
        pix, pal = game.load_background(n)
        image.write_png(os.path.join(out, n + ".png"), 320, 200, pix, pal)
    pal = game.ui_palette()
    count = 0
    for bank in game.sprite_banks():
        frames = game.load_bank(bank)
        d = os.path.join(out, bank)
        os.makedirs(d, exist_ok=True)
        for f in frames:
            if f.pixels and f.w > 0:
                rows = b"".join(f.pixels[y * f.stride:y * f.stride + f.w] for y in range(f.h))
                image.write_png(os.path.join(d, "%03d.png" % f.index), f.w, f.h, rows, pal, transparent=0)
                count += 1
        pix, w, h = image.atlas(frames, max_width=480)
        image.write_png(os.path.join(out, bank + "_atlas.png"), w, h, pix, pal, transparent=0)
    print("Wrote %d backgrounds and %d sprite frames to %s" % (len(game.backgrounds()), count, out))
    return 0


def cmd_export_text(game, args):
    os.makedirs(args.out, exist_ok=True)
    for chap, lang in game.chapters():
        book = game.phrases(chap, lang)
        path = os.path.join(args.out, "CHAP%d%s.txt" % (chap, lang))
        with open(path, "w", encoding="utf-8") as f:
            for i, t in book.all():
                if t.strip():
                    f.write("%d\t%s\n" % (i, t.replace("\n", "\\n")))
        print("wrote", path)
    return 0


def cmd_script(game, args):
    """Write a readable listing of a chapter script (CHAPnX.SQX), with dialogue text inlined."""
    from .script import Script, listing
    lang = args.lang or game.default_lang(args.chapter)
    if args.chapter not in game.chapter_numbers() or not lang:
        print("%s has no chapter %d" % (game.edition, args.chapter))
        return 2
    script = Script.from_file(game.read("CHAP%d%s.SQX" % (args.chapter, lang)))
    text = game.phrases(args.chapter, lang)
    out = args.out or "CHAP%d%s_script.txt" % (args.chapter, lang)
    with open(out, "w", encoding="utf-8") as f:
        f.write("; %s chapter %d, language %s\n" % (game.edition, args.chapter, lang))
        f.write("; events: %s\n" % ", ".join("%d@%04x" % e for e in sorted(script.events().items())))
        listing(script, text, f)
    errs = script.errors()
    print("wrote %s (%d blocks%s)" % (out, len(script.blocks),
                                      ", %d undecoded" % len(errs) if errs else ""))
    return 1 if errs else 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m kgb", description="KGB / Conspiracy tools")
    sub = p.add_subparsers(dest="cmd")
    for name, helptext in (("play", "run the game engine (default; work in progress)"),
                           ("view", "open the data viewer"),
                           ("info", "list what was found"),
                           ("check", "decode every file and report problems"),
                           ("export-images", "write all images as PNG"),
                           ("export-text", "write all dialogue as UTF-8 text"),
                           ("script", "write a readable listing of a chapter's script"),
                           ("warnings", "list the port's one-time warnings (kgb/warnings.py)"),
                           ("hints", "list the port's hints (kgb/hints.py)"),
                           ("remaster", "make the redrawn pictures' patches (developers; tools/remaster)")):
        sp = sub.add_parser(name, help=helptext)
        if name == "remaster":
            sp.add_argument("action", choices=("export", "unpack", "make"))
            sp.add_argument("folders", nargs="+",
                            help="export: the folder for the 1x pictures; unpack: the folder for "
                                 "the redrawn pictures, from the patches; make: SRC UP [OUT]")
            continue
        sp.add_argument("game", nargs="?", help="game folder (containing CSPPRG.EXE or KGBPRG.EXE)")
        if name.startswith("export"):
            sp.add_argument("-o", "--out", default="kgb_export")
        if name == "script":
            sp.add_argument("--chapter", type=int, default=1)
            sp.add_argument("--lang", help="language letter (default: English)")
            sp.add_argument("-o", "--out", help="output file (default: CHAPnX_script.txt)")
        if name == "play":
            sp.add_argument("--chapter", type=int, default=1, help="1-3 (KGB 1992) or 1-4 (Conspiracy)")
            sp.add_argument("--room", type=int, default=None,
                            help="start in this room (default: where the chapter starts)")
            sp.add_argument("--debug", action="store_true", help="outline zones (toggle with F1)")
            sp.add_argument("--screenshot", help="render one frame to this PNG and exit")
            sp.add_argument("--no-music", action="store_true", help="play without music")
            sp.add_argument("--window", action="store_true", help="play in a window, not full screen")
            sp.add_argument("--no-title", action="store_true",
                            help="start without the logo, the title and the credits")
            sp.add_argument("--record", action="store_true",
                            help="record from the very start into recordings/ (Ctrl+R or quitting "
                                 "stops it; needs ffmpeg)")
    args = p.parse_args(argv)
    cmd = args.cmd or "play"
    if cmd == "warnings":
        from .warnings import WARNINGS, describe
        print("%d warnings (add or remove them in kgb/warnings.py):\n" % len(WARNINGS))
        for w in WARNINGS:
            print(describe(w) + "\n")
        return 0
    if cmd == "hints":
        from .hints import HINTS, describe
        print("%d hints (add or remove them in kgb/hints.py):\n" % len(HINTS))
        for h in HINTS:
            print(describe(h) + "\n")
        return 0
    if cmd == "remaster":
        from . import remaster
        if args.action in ("export", "unpack"):
            import os
            os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
            import pygame
            pygame.init()
            pygame.display.set_mode((1, 1))
            from . import gamefiles
            games = [gamefiles.GameDir(d) for d in gamefiles.project_game_dirs()]
            if args.action == "export":
                n = remaster.export(args.folders[0], games)
            else:
                n = remaster.unpack(args.folders[0], games)
            print("%d pictures from %d copies into %s" % (n, len(games), args.folders[0]))
        else:
            out = args.folders[2] if len(args.folders) > 2 else remaster.PATCH_DIR
            made, clipped = remaster.make(args.folders[0], args.folders[1], out)
            print("%d patches into %s (%d values clipped)" % (made, out, clipped))
        return 0
    path = getattr(args, "game", None) or guess_game_dir()
    if cmd == "play":
        if not path and ANDROID:                      # the first start on a phone: ask for it
            from .phone import choose_copy
            path = choose_copy()
            if not path:
                return 0
        if not path:
            if getattr(sys, "frozen", False):         # the built game: no console to print to
                from . import ROOT
                _message("KGB", "No copy of KGB or Conspiracy was found.\n\nCopy your game's folder "
                         "(the one with KGBPRG.EXE or CSPPRG.EXE) into this folder:\n\n" + ROOT)
            else:
                print("Game folder not found. Pass it as an argument, e.g.  python -m kgb play C:\\KGB")
            return 2
        try:
            from . import engine
        except ImportError as e:
            print("The game needs pygame:  py -3 -m pip install pygame-ce\n(%s)" % e)
            return 2
        return engine.run(path, getattr(args, "chapter", 1), getattr(args, "room", None),
                          getattr(args, "debug", False), getattr(args, "screenshot", None),
                          music=not getattr(args, "no_music", False),
                          fullscreen=False if getattr(args, "window", False) else None,
                          title=not getattr(args, "no_title", False),
                          record=getattr(args, "record", False))
    if cmd == "view":
        try:
            from . import viewer
        except ImportError as e:
            print("The viewer needs tkinter, which is part of the standard Windows Python installer.\n"
                  "(%s)" % e)
            return 2
        return viewer.run(path)
    if not path:
        print("Game folder not found. Pass it as an argument, e.g.  python -m kgb %s C:\\KGB" % cmd)
        return 2
    try:
        game = GameDir(path)
    except GameNotFound as e:
        print(e)
        return 2
    return {"info": cmd_info, "check": cmd_check, "export-images": cmd_export_images,
            "export-text": cmd_export_text, "script": cmd_script}[cmd](game, args)


if __name__ == "__main__":
    sys.exit(main())
