"""Locate and load the original game files (case-insensitive, Windows or Linux).

Two editions are recognised: KGB (1992 floppy, KGBPRG.EXE, chapters 1-3) and the expanded CD release
Conspiracy (CSPPRG.EXE, chapters 1-4). Their data files share the same formats."""
import os
import re
import struct

from .cryo import decompress_a, decompress_b, DecodeError
from .image import vga6_to_rgb
from .text import PhraseBook

SCREEN_W, SCREEN_H = 320, 200

# The original game files shipped alongside this project (kgb-py/kgb_original).
PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_GAME_DIR = os.path.join(PROJECT_DIR, "kgb_original")

PROGRAMS = ("CSPPRG.EXE", "KGBPRG.EXE")   # Conspiracy first: it is the complete game


def project_game_dirs():
    """Game folders inside the project (kgb_original*), Conspiracy copies first."""
    found = []
    for name in sorted(os.listdir(PROJECT_DIR)):
        full = os.path.join(PROJECT_DIR, name)
        if name.lower().startswith("kgb_original") and os.path.isdir(full):
            try:
                upper = {n.upper() for n in os.listdir(full)}
            except OSError:
                continue
            if "CHAP1.PAC" in upper and upper & set(PROGRAMS):
                found.append((0 if "CSPPRG.EXE" in upper else 1, full))
    return [p for _, p in sorted(found)]


class GameNotFound(Exception):
    pass


class Frame:
    __slots__ = ("index", "w", "h", "stride", "flag", "pixels")

    def __init__(self, index, w, h, flag, pixels):
        self.index, self.w, self.h, self.flag = index, w, h, flag
        self.stride = (w + 1) & ~1          # rows are padded to an even width
        self.pixels = pixels                 # None if the block could not be decoded


def find_root(path):
    """Accept the game folder itself, or a folder that contains it (e.g. a 'KGB' subfolder)."""
    path = os.path.abspath(os.path.expanduser(path))
    candidates = [path]
    if os.path.isdir(path):
        for name in sorted(os.listdir(path)):
            full = os.path.join(path, name)
            if os.path.isdir(full):
                candidates.append(full)
    for c in candidates:
        try:
            names = {n.upper() for n in os.listdir(c)}
        except OSError:
            continue
        if names & set(PROGRAMS) and "CHAP1.PAC" in names:
            return c
    raise GameNotFound(
        "No KGB / Conspiracy game files found in %r (looking for CSPPRG.EXE or KGBPRG.EXE "
        "next to CHAP1.PAC). Point this at the game folder." % path)


class GameDir:
    def __init__(self, path):
        self.root = find_root(path)
        self._files = {n.upper(): os.path.join(self.root, n) for n in os.listdir(self.root)}
        self._cache = {}
        self.edition = "Conspiracy" if self.has("CSPPRG.EXE") else "KGB (1992)"

    def chapter_numbers(self):
        """Chapters whose room pack (CHAPn.PAC) is present: 1-3 for KGB 1992, 1-4 for Conspiracy."""
        return [n for n in range(1, 10) if self.has("CHAP%d.PAC" % n)]

    # ---- raw access ----
    def has(self, name):
        return name.upper() in self._files

    def read(self, name):
        key = name.upper()
        if key not in self._cache:
            try:
                with open(self._files[key], "rb") as f:
                    self._cache[key] = f.read()
            except KeyError:
                raise FileNotFoundError(name)
        return self._cache[key]

    def names(self, ext):
        ext = ext.upper()
        return sorted(n[:-len(ext) - 1] for n in self._files if n.endswith("." + ext))

    # ---- palettes & images ----
    def ui_palette(self):
        return vga6_to_rgb(self.read("TAB.PAL"))

    def backgrounds(self):
        names = self.names("SCR")
        if self.has("TAB.SQX"):
            names.append("TAB")
        return names

    def load_background(self, name):
        """Return (pixels[64000], rgb_palette) for an .SCR (embedded palette) or TAB (TAB.PAL)."""
        if name.upper() == "TAB":
            pix, _ = decompress_a(self.read("TAB.SQX"), 2)
            return pix, self.ui_palette()
        data = self.read(name + ".SCR")
        pix, end = decompress_a(data, 2)
        if len(pix) != SCREEN_W * SCREEN_H:
            raise DecodeError("%s: unexpected image size %d" % (name, len(pix)))
        pal = self.ui_palette()
        if end < len(data):
            raw, _ = decompress_a(data[end:], 2)
            if len(raw) == 768:
                pal = vga6_to_rgb(raw)
        return pix, pal

    # ---- sprite banks ----
    def sprite_banks(self):
        return self.names("ANC")

    def load_bank(self, name):
        d = self.read(name + ".ANC")
        first = struct.unpack("<H", d[:2])[0]
        n = first // 2
        offs = list(struct.unpack("<%dH" % n, d[:first])) + [len(d)]
        frames = []
        for i in range(n):
            b = d[offs[i]:offs[i + 1]]
            if len(b) < 4:
                frames.append(Frame(i, 0, 0, 0, None))
                continue
            hdr, h = struct.unpack_from("<HH", b)
            w, flag = hdr & 0x1FF, b[1] & 0xFE       # 9-bit width (POLTIT's 318-pixel title)
            stride = (w + 1) & ~1
            try:
                px = decompress_b(b, 4)[0] if hdr & 0x0C00 else b[4:]
            except DecodeError:
                px = None
            if px is None or len(px) != stride * h:
                px = None
            frames.append(Frame(i, w, h, flag, px))
        return frames

    # ---- dialogue ----
    def chapters(self):
        """[(chapter_number, language_letter)] for which both .PHZ and .WRQ exist."""
        out = []
        for n in self.names("PHZ"):
            m = re.fullmatch(r"CHAP(\d)([A-Z])", n)
            if m and self.has(n + ".WRQ"):
                out.append((int(m.group(1)), m.group(2)))
        return sorted(out)

    def default_lang(self, chapter):
        """English if present (A, then U), else the first language with this chapter's dialogue."""
        langs = [l for c, l in self.chapters() if c == chapter and self.has("CHAP%d%s.SQX" % (c, l))]
        for pref in ("A", "U"):
            if pref in langs:
                return pref
        return langs[0] if langs else None

    def chapter_state(self, chapter, lang=None):
        from .state import ChapterState
        lang = lang or self.default_lang(chapter)
        return ChapterState(self.read("CHAP%d%s.SQX" % (chapter, lang)))

    def title_bank(self):
        """POLTIT.ANC with KGB's own title: frame 0 reads "KGB" (112 wide) in the 1992 copies and
        "CONSPIRACY" (318 wide) on the CD. The port shows KGB's, so a CD copy borrows the frames
        from a 1992 copy in the project when there is one."""
        frames = self.load_bank("POLTIT")
        if frames and frames[0].w > 200:
            for other in project_game_dirs():
                try:
                    alt = GameDir(other).load_bank("POLTIT")
                except Exception:
                    continue
                if alt and alt[0].w <= 200 and alt[0].pixels:
                    return alt
        return frames

    def chapter_sentence(self, chapter, lang="A"):
        """The line typed under the chapter title ('Moscow, Wednesday August 14, 1991. KGB
        offices...'): the language module LANGn.SQX (A U F D S = 0-4; KGBPRG has 0 and 1),
        whose function at vector [0x3f0] returns it from a table of four word offsets (the
        module is loaded at offset 0x100) that sits right before the first sentence."""
        n = "AUFDS".find(lang or "A")
        name = "LANG%d.SQX" % n if n >= 0 and self.has("LANG%d.SQX" % n) else "LANG0.SQX"
        if not self.has(name):
            return ""
        d, _ = decompress_a(self.read(name), 2)
        for p in range(0, len(d) - 8):
            offs = [o - 0x100 for o in struct.unpack_from("<4H", d, p)]
            if offs[0] != p + 8 or not all(0 < a < b < len(d) for a, b in zip(offs, offs[1:])):
                continue
            texts = [d[o:d.find(b"\0", o)] for o in offs]
            if all(t.endswith(b"...") for t in texts):
                k = max(1, min(4, chapter)) - 1
                return texts[k].decode("latin-1").replace("...", "…")
        return ""

    def phrases(self, chapter, lang):
        key = "CHAP%d%s" % (chapter, lang)
        return PhraseBook(self.read(key + ".WRQ"), self.read(key + ".PHZ"), lang)
