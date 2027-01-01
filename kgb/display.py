"""How text, portraits and menus are drawn over the room (pygame, RGB).

The engine gives an 8-bit frame (room, panel, characters); this module composes the rest in
320x200 RGB like the original (see docs/FORMATS.md, "How text is shown"):
  - narration: red POLB text in a darkened box at the top;
  - speech: white POLB text, with the speaker's portrait (bottom left) and a dark band, or in a
    darkened box near the speaker when there is no portrait to show;
  - the reply panel: beige with ruled rows, dark POLS text;
  - the status line: red POLS text in the black strip under the view;
  - the cursor, with the verb's word beside it.
Colours and box sizes are read off screenshots of the original, not traced in the program.
"""
import math
import random
import struct
import threading
import zlib

import pygame

from . import ANDROID
from .cryo import decompress_a
from .pac import parse_bank
from .smooth import LEAVE_MS, FRAME_MS, ROOMS, Smooth, ease, enhanced

SCREEN_W, SCREEN_H, VIEW_H = 320, 200, 149
STRIP_Y = 149                      # the black strip of TAB (rows 149-158)

RED = (230, 32, 24)
INTRO_TEXT = (203, 154, 97)        # the sentence under the chapter title (video)
KEY = (255, 0, 255)
WHITE = (250, 250, 250)
EDGE = (16, 12, 12)
SHADE = (0, 0, 0, 120)             # darkened boxes
SHADE_REDRAWN = (0, 0, 0, 165)     # in Redrawn, whose brighter rooms made the text hard to read
PANEL = (214, 196, 166)
PANEL_LINE = (150, 128, 100)
PANEL_EDGE = (90, 72, 56)
PANEL_TEXT = (40, 28, 20)
PANEL_TEXT_DEEP = (24, 16, 10)      # Enhanced: the panel's text, a shade darker
PANEL_HOT = (186, 164, 130)
PANEL_LIGHT = (236, 222, 196)
TITLE_BAR = (120, 22, 18)                # the port's menu headings
TITLE_BAR_LIGHT = (160, 52, 40)
TITLE_TEXT = (246, 232, 196)
NOTE_TEXT = (92, 68, 46)                 # a line saying what a choice is (beige panels)
SAVES_BG = (44, 32, 24)
CLOCK_TICK_MS = 65536 * 1000 / 1193182      # the BIOS tick                  # behind the list of saved games
BUTTON_RED = (227, 0, 52)              # the outline of the panel button under the pointer
ARROW_RED = (214, 24, 32)              # the scroll arrow (recording of the original)

ROW_H = 12                         # reply panel rows
SPEECH_MARGIN = 8                  # the port's: text kept this far inside a speech band
PANEL_X, PANEL_W, PANEL_BOTTOM = 41, 224, 137


def shadow_of(colour):
    """Enhanced graphics' text shadow: a deep shade of the letter's colour."""
    r, g, b = colour[:3]
    return (r * 27 // 100, g * 27 // 100, b * 27 // 100)


def _runs(row):
    """[(first, one past the last)] of the set pixels in a row."""
    out, start = [], None
    for x, on in enumerate([*row, False]):
        if on and start is None:
            start = x
        elif not on and start is not None:
            out.append((start, x))
            start = None
    return out


def slanted(rows):
    """A thin letter's rows without the doubled pixels of its slants (Y, V, X, K, 7): where a
    stroke goes sideways and down at once only one pixel is kept, in a letter with two mirrored
    slants the one nearer the middle."""
    on = {(y, x) for y, row in enumerate(rows) for x, p in enumerate(row) if p}
    gone = set()
    for y, row in enumerate(rows):
        runs, n = _runs(row), len(row)
        mirrored = len(runs) == 2 and [*row] == [*row][::-1]
        for a, b in runs:
            up, down = ([(v, x) in on for x in range(a, b)] for v in (y - 1, y + 1))
            ends = [True] + [False] * (b - a - 2) + [True]
            if b - a in (3, 4) and ends in (up, down) and [not e for e in ends] in (up, down):
                gone |= {(y, a), (y, b - 1)}           # two strokes meet
            elif b - a == 2 and sorted((up, down)) == [[False, True], [True, False]]:
                if mirrored:
                    gone.add((y, a if a + b < n else b - 1))
                else:
                    gone.add((y, a if up[0] else b - 1))
    return [[bool(p) and (y, x) not in gone for x, p in enumerate(row)] for y, row in enumerate(rows)]


def strokes(rows, px, stem=1):
    """A letter of the game's (rows of set pixels) as clean strokes at px screen pixels a letter
    pixel, white on clear: a bar keeps its height, its corners a little cut, and a stroke up to
    `stem` pixels wide goes from row to row in a straight line instead of steps."""
    if stem == 1:
        rows = slanted(rows)
    n = 6                                              # drawn this much bigger, then brought down
    z, half, white = px * n, px * n / 2, (255, 255, 255)
    s = pygame.Surface((len(rows[0]) * z, len(rows) * z), pygame.SRCALPHA)
    s.fill((255, 255, 255, 0))
    runs = [[]] + [_runs(row) for row in rows] + [[]]
    for y in range(len(rows)):
        for a, b in runs[y + 1]:
            up, down = ([r for r in runs[i] if r[0] <= b and r[1] >= a] for i in (y, y + 2))
            if b - a > stem or not (up or down):       # a bar or a dot
                pygame.draw.rect(s, white, (a * z, y * z, (b - a) * z, z), border_radius=int(0.28 * z))
            elif not (up and down):                    # the end of a stroke: its outer half
                pygame.draw.rect(s, white, (a * z, y * z + (half if up else 0), (b - a) * z, half + 1))
            for c, d in down:                          # on to the row below, from middle to middle
                wide = min(b - a, d - c, stem)
                top, low = a, c
                if b - a > stem and d - c > stem:
                    top = low = max(a, c)
                    wide = min(b, d) - top
                elif d - c > stem:
                    low = max(c, min(a, d - wide))
                elif b - a > stem:
                    top = max(a, min(c, b - wide))
                if wide > 0:
                    y1, y2 = y * z + half, y * z + half + z
                    pygame.draw.polygon(s, white, [(top * z, y1), ((top + wide) * z, y1),
                                                   ((low + wide) * z, y2), (low * z, y2)])
    return pygame.transform.smoothscale(s, (len(rows[0]) * px, len(rows) * px))


def tinted(white, colour):
    """A white picture (strokes) in a colour."""
    s = white.copy()
    s.fill((*colour[:3], 255), special_flags=pygame.BLEND_RGBA_MULT)
    return s


def ringed(out, dark, at, t):
    """The edge round letters: `dark` laid t pixels out to every side, round at the corners."""
    for dx in range(-t, t + 1):
        for dy in range(-t, t + 1):
            if dx * dx + dy * dy <= t * t + 1:
                out.blit(dark, (at[0] + dx, at[1] + dy))


class Clean:
    """Redrawn: a font's letters as clean strokes at the screen's own resolution, each in the
    place and of the width of the game's 7-pixel one."""

    def __init__(self, font, stem):
        self.font, self.stem, self._glyphs = font, stem, {}

    def glyph(self, i, px):
        if (i, px) not in self._glyphs:
            if len(self._glyphs) > 1000:
                self._glyphs.clear()
            f = self.font.frames[i]
            self._glyphs[(i, px)] = strokes([[f.pixels[y * f.stride + x] == 1 for x in range(f.w)]
                                             for y in range(f.h)], px, self.stem) if f.pixels else None
        return self._glyphs[(i, px)]

    def letters(self, text, px):
        """The text in white at px screen pixels a letter pixel."""
        font = self.font
        text = text.replace("\u2026", "...")
        s = pygame.Surface(((font.width(text) + 2) * px, (font.h + 2) * px), pygame.SRCALPHA)
        s.fill((255, 255, 255, 0))
        x = 0
        for ch in text:
            i = ord(ch) - 32
            i = i if 0 <= i < len(font.frames) else ord("?") - 32
            g = self.glyph(i, px)
            if g:
                s.blit(g, (x * px, 0))
            x += font.frames[i].w + font.pad
        return s


class ClockGlyph:
    """Redrawn: a digit, the colon, AM or PM of the clock, kept for the screen."""

    def __init__(self, frame):
        self.frame, self.h, self._made = frame, frame.h, {}

    def picture(self, colour, px):
        if px not in self._made:
            f = self.frame
            self._made[px] = tinted(strokes([[bool(f.pixels[y * f.stride + x]) for x in range(f.w)]
                                             for y in range(f.h)], px), colour)
        return self._made[px]


class Shape(tuple):
    """Redrawn: a mark (a menu's arrow) kept for the screen: its corners in letter pixels."""

    @property
    def h(self):
        return max(y for _, y in self)


def smooth_polygon(size, shapes):
    """A clear surface of `size` with [(colour, corners in its pixels)], the slants clean."""
    n = 4
    s = pygame.Surface((size[0] * n, size[1] * n), pygame.SRCALPHA)
    s.fill((*shapes[0][0][:3], 0))
    for colour, points in shapes:
        pygame.draw.polygon(s, colour, [(x * n, y * n) for x, y in points])
    return pygame.transform.smoothscale(s, size)


class Font:
    """POLB / POLS: 96 glyphs from ' ', colour 1 = the letter, 16 = its dark edge (POLB only).
    Glyphs are top-aligned; descenders hang below."""

    def __init__(self, frames, advance_pad):
        self.frames, self.pad = frames, advance_pad
        self.h = max(f.h for f in frames) + 1          # line spacing
        self._cache = {}
        self.defer = None       # Enhanced: f(font, text, x, y, colour) -> True when it draws later
        self.clean = None       # Redrawn: these letters as clean strokes (Clean)

    def _glyph(self, ch, colour, solid=False):
        key = (ch, colour, solid)
        if key not in self._cache:
            i = ord(ch) - 32
            f = self.frames[i] if 0 <= i < len(self.frames) else self.frames[ord("?") - 32]
            s = pygame.Surface((f.w, f.h), pygame.SRCALPHA)
            if f.pixels:
                for y in range(f.h):
                    for x in range(f.w):
                        c = f.pixels[y * f.stride + x]
                        if c == 1 or (solid and c):
                            s.set_at((x, y), colour)
                        elif c:
                            s.set_at((x, y), EDGE)
            self._cache[key] = (s, f.w)
        return self._cache[key]

    def draw_frame(self, surf, f, x, y, colour):
        if f.pixels:
            for yy in range(f.h):
                for xx in range(f.w):
                    if f.pixels[yy * f.stride + xx]:
                        surf.set_at((x + xx, y + yy), colour)

    def width(self, text):
        text = text.replace("\u2026", "...")         # the fonts have no ellipsis glyph
        return sum(self._glyph(c, WHITE)[1] + self.pad for c in text) - (self.pad if text else 0)

    def draw(self, surf, text, x, y, colour, shadow=False):
        if self.defer and self.defer(self, text, x, y, colour):
            return x + self.width(text) + self.pad
        if shadow:                                     # one game pixel down and right
            sx, dark = x, shadow_of(colour)
            for c in text.replace("\u2026", "..."):
                g, w = self._glyph(c, dark, True)
                surf.blit(g, (sx + 1, y + 1))
                sx += w + self.pad
        for c in text.replace("\u2026", "..."):
            g, w = self._glyph(c, colour)
            surf.blit(g, (x, y))
            x += w + self.pad
        return x

    def letters(self, text, colour):
        """The text's letter pixels only (no edge) on a clear surface, 1 game pixel each."""
        text = text.replace("\u2026", "...")
        s = pygame.Surface((max(1, self.width(text) + 2), self.h + 2), pygame.SRCALPHA)
        x = 0
        for ch in text:
            i = ord(ch) - 32
            f = self.frames[i] if 0 <= i < len(self.frames) else self.frames[ord("?") - 32]
            if f.pixels:
                for yy in range(f.h):
                    for xx in range(f.w):
                        if f.pixels[yy * f.stride + xx] == 1:
                            s.set_at((x + xx, yy), colour)
            x += f.w + self.pad
        return s

    def wrap(self, text, width):
        out = []
        for para in text.replace("…", "...").split("\n"):
            line = ""
            for word in para.split(" "):
                t = (line + " " + word) if line else word
                if line and self.width(t) > width:
                    out.append(line)
                    line = word
                else:
                    line = t
            out.append(line)
        return out


def letter_px(k):
    """Enhanced: how many screen pixels a letter pixel of speech and narration takes when the
    picture's take `k`. The bigger the picture, the bigger the step down, always a whole number
    so the letters stay sharp: as the picture up to 4x, one less at 5x and 6x, then about 2/3."""
    return k if k < 5 else k - 1 if k < 7 else round(k * 0.69)


BIGGER = ANDROID                          # a phone is small in the hand: speech and menus a step up


def speech_px(k):
    """letter_px for speech, narration and menus: on a phone one more than the picture's pixels."""
    return k + 1 if BIGGER and k >= 3 else letter_px(k)


class SmallerFont:
    """`font` with letter pixels of `px` screen pixels in a picture of `k`: measured in game
    pixels (fractions), and always drawn once the picture is on the screen (Display._ops)."""

    def __init__(self, font, px, k, later):
        self.font, self.px, self.ratio, self.later = font, px, px / k, later
        self.h = font.h * self.ratio

    @property
    def clean(self):
        return self.font.clean

    def width(self, text):
        return self.font.width(text) * self.ratio

    def wrap(self, text, width):
        return self.font.wrap(text, width / self.ratio)

    def letters(self, text, colour):
        return self.font.letters(text, colour)

    def draw(self, surf, text, x, y, colour):
        self.later((self, text, x, y, tuple(colour[:3]), "edge"))


class Portrait:
    """XXXX.SQX: word 0 = paragraph offset of the sprite bank; at +0x14 word offsets (relative to
    +0x14) of pictures, each a list of (frame+1, x, y) ending in 0. Picture 0 = the whole face."""

    def __init__(self, data, pal):
        d, _ = decompress_a(data, 2)
        frames = parse_bank(d[struct.unpack_from("<H", d, 0)[0] * 16:])
        table = 0x14
        first = struct.unpack_from("<H", d, table)[0]
        self.pictures, end = [], table + first
        for k in range(first // 2):
            p = table + struct.unpack_from("<H", d, table + 2 * k)[0]
            pic = []
            while p + 2 < len(d) and d[p]:
                pic.append((d[p] - 1, d[p + 1], d[p + 2]))
                p += 3
            self.pictures.append(pic)
            end = max(end, p + 1)
        # Then word offsets (relative to `end`) of animation sequences: steps of
        # (count, count picture numbers, 0), ending in 0xff. A step redraws only those pieces
        # (eyes, mouth) over the face as it was. Sequence 0 is used for talking (a guess).
        self.sequences = []
        first = struct.unpack_from("<H", d, end)[0]
        for k in range(first // 2):
            p = end + struct.unpack_from("<H", d, end + 2 * k)[0]
            steps = []
            while p < len(d) and d[p] != 0xFF and len(steps) < 64:
                n = d[p]
                steps.append(list(d[p + 1:p + 1 + n]))
                p += n + 2
            self.sequences.append(steps)
        self.frames = frames
        self.pal = pal
        self.left = struct.unpack_from("<H", d, 0x0A)[0]    # where it stands: 0, or by the right edge
        w = max(frames[f].stride + x for f, x, y in self.pictures[0])
        h = max(frames[f].h + y for f, x, y in self.pictures[0])
        self.size = (w, h)
        face = pygame.Surface((w, h), pygame.SRCALPHA)
        # The face at rest: picture 0 leaves the eyes and the mouth out; pictures 1 (eyes) and
        # 2 (mouth) fill them (GALU, VANY: a talking step may redraw only the mouth, and the
        # eyes were missing until a step drew them).
        for pic in (0, 1, 2):
            self.paint(face, pic)
        self.talking = []                             # the face after each step of sequence 0
        for step in (self.sequences[0] if self.sequences else [[]]):
            face = face.copy()
            for pic in step:
                self.paint(face, pic)
            self.talking.append(face)
        self.face = self.talking[0]

    def paint(self, surf, picture):
        if not 0 <= picture < len(self.pictures):
            return
        for f, x0, y0 in self.pictures[picture]:
            fr = self.frames[f] if 0 <= f < len(self.frames) else None
            if not fr or not fr.pixels:
                continue
            for y in range(fr.h):
                # Every column of the row, the padding one of an odd width too: in portraits it
                # holds pixels (Vanya's halves meet there; without it, a line down his face).
                for x in range(fr.stride):
                    c = fr.pixels[y * fr.stride + x]
                    if c:
                        surf.set_at((x0 + x, y0 + y), self.pal[c])


RECT_MS, DISSOLVE_MS = 215, 430      # as engine.RECT_MS / DISSOLVE_MS
# Into a portrait and back out (recording of the original, 70 fps): the new picture shows
# through a square growing in the middle of every 8x8 cell, 2, 4, 6 then 8 pixels wide, at
# about frames 1, 2, 4 and 6; no zoom.
ZOOM_MS = 100
MESH_AT = (0, 15, 45, 85)             # ms: when each square size comes in


def _invert_rect(surf, x1, y1, x2, y2):
    """A one-pixel outline in inverted colours (the original XORs it onto the screen)."""
    pts = [(x, y) for x in range(x1, x2 + 1) for y in (y1, y2)] + \
          [(x, y) for y in range(y1 + 1, y2) for x in (x1, x2)]
    for p in pts:
        if 0 <= p[0] < SCREEN_W and 0 <= p[1] < VIEW_H:
            r, g, b = surf.get_at(p)[:3]
            surf.set_at(p, (255 - r, 255 - g, 255 - b))



def _over(mouse, rect):
    """The pointer inside an (x, y, w, h) rectangle."""
    return mouse is not None and rect[0] <= mouse[0] < rect[0] + rect[2] and \
        rect[1] <= mouse[1] < rect[1] + rect[3]


class Display(Smooth):
    def __init__(self, game, animate=False):
        self.game = game
        self.animate = animate
        self.big = Font(game.load_bank("POLB"), -1)     # edges overlap
        self.small = Font(game.load_bank("POLS"), 1)
        self.clock_font = Font(game.load_bank("POLH"), 1)
        self._portraits = {}
        self._cursor = {}
        self._last = None          # the previous frame (the zoom starts from it)
        self._key = None           # (speaker, room) of the portrait on screen
        self._zoom = None
        self._unzoom = None

    def portrait(self, name):
        if name not in self._portraits:
            try:
                self._portraits[name] = Portrait(self.game.read(name + ".SQX"), self.game.ui_palette())
                self._patches()
                self.__dict__.get("_rm_new", self._rm).family(self._portraits[name].talking)   # frames relative to 00
            except Exception:
                self._portraits[name] = None          # e.g. FANT (chapter 4) has no file
        return self._portraits[name]

    # ---- the frame ----
    def rgb(self, eng, buf):
        surf8 = pygame.Surface((SCREEN_W, SCREEN_H), depth=8)
        surf8.set_palette([tuple(c) for c in eng.pal])
        surf8.get_buffer().write(bytes(buf), 0)
        return surf8.convert(24)

    # ---- the port's own: a burning match lights the room around it (Enhanced) ----
    GLOW_CENTRE = (160, 124)           # the flame, held low in front of you
    GLOW_RADII = (112, 117, 108, 120, 114)   # flicker: the pool of light breathes

    def _glow_masks(self):
        """For each flicker radius: (alpha mask, warm light), both the size of the view."""
        if getattr(self, "_glows", None) is None:
            self._glows = []
            cx, cy = self.GLOW_CENTRE
            for r in self.GLOW_RADII:
                mask = pygame.Surface((SCREEN_W, VIEW_H), pygame.SRCALPHA)
                mask.fill((255, 255, 255, 0))
                warm = pygame.Surface((SCREEN_W, VIEW_H))
                warm.fill((0, 0, 0))
                steps = 40
                for k in range(steps, 0, -1):          # outside in: each ring brighter
                    f = k / steps                      # 1 at the edge, near 0 at the flame
                    rx, ry = r * f, r * 0.78 * f
                    rect = pygame.Rect(0, 0, round(2 * rx), round(2 * ry))
                    rect.center = (cx, cy)
                    a = 1 - f
                    pygame.draw.ellipse(mask, (255, 255, 255, round(255 * min(1, a * 1.4))), rect)
                    pygame.draw.ellipse(warm, (round(60 * a * a), round(30 * a * a), round(4 * a * a)), rect)
                self._glows.append((mask, warm))
        return self._glows

    def _in_front_of(self, eng, scene, at, size, scale):
        """The people of a scene as they cover a spot of the view (white, their alpha), at 1x or
        4x; None if nobody does. Not where something of the room stands before them: that is
        what you hide behind."""
        from .pac import _shown, draw_part
        from .remaster import people_parts, sprite_surface
        room, here = scene[:2]
        pack, R = eng.pack, eng.pack.room(room)
        spot, got = pygame.Rect(at, size), None
        hide, show = eng.scene_sprites((room, here))
        people = people_parts(R, hide, show)
        for i, p in people:
            spr = pack.sprite(p.bank, p.frame, p.shrink)
            if spr is None or not spr.pixels or not spot.colliderect((p.x, p.y), (spr.w, spr.h)):
                continue
            tile = sprite_surface(pack, p, eng.pal)
            if tile is None:
                continue
            pic = None
            if scale > 1:
                where = {"room": room, "chapter": eng.chapter} if self.__dict__.get("_look_new") else {}
                pic = self._patches().hires(tile, **where)
            if pic is None:
                pic = pygame.transform.scale(tile, (tile.get_width() * scale, tile.get_height() * scale))
            alpha = pygame.Surface(pic.get_size(), pygame.SRCALPHA)
            alpha.blit(pygame.transform.flip(pic, p.hflip, p.vflip), (0, 0))
            pic = alpha
            pic.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGBA_MAX)
            things = bytearray(SCREEN_W * SCREEN_H)
            for j, q in enumerate(R.parts[i + 1:], i + 1):
                sid = q.sprite_word & 0x3FF
                if sid not in hide and all(j != n for n, _ in people):
                    draw_part(things, pack, _shown(q) if sid in show else q, R.clip)
            before = self._mask8(things, p.x, p.y, *tile.get_size()).to_surface(
                setcolor=(0, 0, 0, 255), unsetcolor=(0, 0, 0, 0))
            pic.blit(pygame.transform.scale(before, pic.get_size()), (0, 0), special_flags=pygame.BLEND_RGBA_SUB)
            if got is None:
                got = pygame.Surface((size[0] * scale, size[1] * scale), pygame.SRCALPHA)
                got.fill((255, 255, 255, 0))
            got.blit(pic, ((p.x - at[0]) * scale, (p.y - at[1]) * scale))
        return got

    def hiding_sign(self, out, eng, scene=None):
        """You are hidden: a sign over the place (SPRITES frame 21), also while people come
        and go in the room (`scene`), who pass in front of it."""
        if eng.mode or not eng.hiding():
            return
        from .engine import HIDING_FRAME
        if len(eng.cursors) > HIDING_FRAME:
            sign = self.sprite(eng, eng.cursors, HIDING_FRAME)
            at = eng.hiding_spot(*sign.get_size())
            if at:
                hires = self._patches().hires(sign) if self._remaster_on(eng) else None
                scene = scene or eng.view_scene()
                key = (scene[0], tuple(sorted(scene[1].items())), at, id(sign), id(hires))
                cut = self.__dict__.setdefault("_sign_cut", {})
                if key not in cut:
                    if len(cut) > 40:
                        cut.clear()
                    made = []
                    for pic, scale in ((sign, 1), (hires, 4)):
                        over = pic and self._in_front_of(eng, scene, at, sign.get_size(), scale)
                        if over:                      # (white where they are: taken off its alpha)
                            over.fill((0, 0, 0, 255), special_flags=pygame.BLEND_RGBA_MULT)
                            rest = pygame.Surface(pic.get_size(), pygame.SRCALPHA)
                            rest.blit(pic, (0, 0))
                            rest.blit(over, (0, 0), special_flags=pygame.BLEND_RGBA_SUB)
                            pic = rest
                        made.append(pic)
                    cut[key] = made, (sign, hires)    # (kept with it: the key has their ids)
                sign, hires = cut[key][0]
                if hires is None:
                    out.blit(sign, at)
                else:                                 # its redrawn picture over the room's; the
                    here = out.subsurface((at, sign.get_size())).copy()   # original stays off, its
                    raw = pygame.image.tobytes(here, "RGB")   # stepped edge would show round it
                    kept = self.__dict__.get("_sign_here")
                    if not kept or kept[0] != raw:    # (the same copy while nothing changes: the
                        kept = self._sign_here = raw, here    # drawn piece is kept by it)
                    self._under(kept[1], hires, *at)

    def match_glow(self, out, eng, now=None):
        """A burning match in a dark room (Enhanced graphics): the room as lit shows in a pool
        around the flame, warm at its heart and flickering; outside it the room stays as dim as
        the original draws it."""
        if not enhanced(eng.options):
            return
        lit = eng.match_light()
        if lit is None:
            return
        t = pygame.time.get_ticks() if now is None else now
        masks = self._glow_masks()
        mask, warm = masks[(t // 110 * 7919) % len(masks)]
        room = self.rgb(eng, lit).subsurface((0, 0, SCREEN_W, VIEW_H)).convert_alpha()
        room.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        out.blit(room, (0, 0))
        self._glow = (mask, warm)                     # the redrawn pictures get it too
        out.blit(warm, (0, 0), special_flags=pygame.BLEND_RGB_ADD)

    def saves_screen(self, eng, mouse=None):
        """The list of saved games, full screen (Engine.saves_rows): each row a beige strip,
        the save's number, place, chapter and game clock, and when it was saved, on the left;
        the room as it was, on the right."""
        out = pygame.Surface((SCREEN_W, SCREEN_H))
        out.fill(SAVES_BG)
        if eng.menu_ratio == 1:
            self._saves_list(out, eng, mouse)
        else:                                         # smaller at the big resolutions, so longer
            layer = pygame.Surface((SCREEN_W, eng.saves_height()))
            layer.fill(SAVES_BG)
            before, self._ops = self._ops, []
            self._saves_list(layer, eng, eng.menu_point(*mouse) if mouse else None)
            text, self._ops = self._ops, before
            self._put_layer(layer, text, letter_px(self.hires_k),
                            (SCREEN_W / 2, eng.saves_height() / 2), (SCREEN_W / 2, SCREEN_H / 2))
        if mouse is not None:
            self.cursor(out, eng, mouse)
        return out

    def _saves_list(self, out, eng, mouse):
        from .engine import (SAVES_X, SAVES_Y, SAVES_W, SAVES_ROW_H, SAVES_BACK, SAVES_NEW,
                             THUMB_W, THUMB_H)
        kind = eng.saves_view["kind"]
        self.title_bar(out, "Save game" if kind == "save" else "Load game", SAVES_X, 3,
                       SAVES_W + 18, 15)
        bx, by, bw, bh = SAVES_BACK                   # the way back: an arrow pointing left
        cy = by + bh // 2
        self._mark(out, TITLE_TEXT, [(bx + 3, cy), (bx + 10, cy - 5), (bx + 10, cy + 5)])
        if kind == "save":                            # "New save": a beige button in the bar
            self._small_button(out, SAVES_NEW, "New save", mouse)
        hot = eng.saves_at(*mouse) if mouse else None
        rows = eng.saves_rows()
        if not rows:
            msg = "No saved games yet."
            self.small.draw(out, msg, (SCREEN_W - self.small.width(msg)) // 2, 90, TITLE_TEXT)
        for slot, (x, y, w, h) in rows:
            pygame.draw.rect(out, PANEL, (x, y, w, h))
            pygame.draw.line(out, PANEL_LIGHT, (x, y), (x + w - 1, y))
            pygame.draw.line(out, PANEL_LIGHT, (x, y), (x, y + h - 1))
            pygame.draw.line(out, PANEL_LINE, (x, y + h - 1), (x + w - 1, y + h - 1))
            pygame.draw.line(out, PANEL_LINE, (x + w - 1, y), (x + w - 1, y + h - 1))
            head, place, chapter, when = eng.saves_text(slot)
            buttons = eng.saves_buttons(slot, (x, y, w, h))
            on_button = mouse is not None and any(bx <= mouse[0] < bx + bw and by <= mouse[1] < by + bh
                                                  for _, _, (bx, by, bw, bh) in buttons)
            colour = BUTTON_RED if hot == (x, y, w, h) and not on_button else PANEL_TEXT
            if kind == "load" and not eng.save_fits(eng.save_info.get(slot, {})):
                colour = PANEL_LINE                   # another release's save: greyed
            for dx in self._bold_steps():             # the save's number, in bold
                self.small.draw(out, head, x + 6 + dx, y + 3, colour)
            self.small.draw(out, place, x + 6, y + 13, colour)
            self.small.draw(out, chapter, x + 6, y + 22, colour)
            if eng.saves_view.get("confirm") == slot:     # the question, over the date
                when = "Delete %s?" % head
            self.small.draw(out, when, x + 6, y + 31, PANEL_LINE if colour == PANEL_TEXT and not
                            eng.saves_view.get("confirm") == slot else BUTTON_RED)
            for _, label, rect in buttons:
                self._small_button(out, rect, label, mouse)
            tx, ty = x + w - THUMB_W - 3, y + (h - THUMB_H) // 2
            pygame.draw.rect(out, PANEL_EDGE, (tx - 1, ty - 1, THUMB_W + 2, THUMB_H + 2), 1)
            thumb = self._thumb(eng, slot)
            if thumb:
                out.blit(thumb, (tx, ty))
            if hot == (x, y, w, h):
                pygame.draw.rect(out, BUTTON_RED, (x, y, w, h), 1)
        for rect, up in zip(eng.saves_arrows(), (True, False)):
            if rect:
                ax, ay = rect[0], rect[1]
                pts = [(ax + 7, ay + 2), (ax + 1, ay + 10), (ax + 13, ay + 10)] if up else \
                      [(ax + 7, ay + 12), (ax + 1, ay + 4), (ax + 13, ay + 4)]
                self._mark(out, ARROW_RED, pts)

    def _small_button(self, out, rect, label, mouse):
        """A small beige button (New save, a row's Delete), red under the pointer."""
        nx, ny, nw, nh = rect
        over = mouse is not None and nx <= mouse[0] < nx + nw and ny <= mouse[1] < ny + nh
        pygame.draw.rect(out, PANEL_HOT if over else PANEL, rect)
        pygame.draw.line(out, PANEL_LIGHT, (nx, ny), (nx + nw - 1, ny))
        pygame.draw.line(out, PANEL_LINE, (nx, ny + nh - 1), (nx + nw - 1, ny + nh - 1))
        pygame.draw.rect(out, BUTTON_RED if over else PANEL_EDGE, rect, 1)
        for dx in self._bold_steps():
            self.small.draw(out, label, nx + (nw - self.small.width(label)) // 2 + dx, ny + 2,
                            BUTTON_RED if over else PANEL_TEXT)

    def _thumb(self, eng, slot):
        if slot is None:
            key = ("now", eng.live_scene()[0], tuple(sorted(eng.live_scene()[1].items())))
            make = eng.thumbnail
        else:
            info = eng.save_info.get(slot, {})
            key = ("slot", slot, info.get("time"))
            make = lambda: info.get("thumb")
        cache = self.__dict__.setdefault("_thumbs", {})
        if key not in cache:
            t = make()
            cache[key] = pygame.image.frombuffer(t[2], (t[0], t[1]), "RGB").copy() if t else None
        return cache[key]

    def _menu_ratio(self, eng):
        """The size of menus, replies and the verbs' square against the picture's. On a phone they
        are bigger than it, but not the lists that fill the screen, nor what would not fit."""
        k = self.hires_k
        ratio, eng.menu_fixed = speech_px(k) / k, None
        if ratio <= 1:
            return ratio
        box = None
        if eng.square:
            f, (x, y) = eng.cursors[eng.square_frame()], eng.square
            box = (x, y, f.w, f.h)
        elif not eng.saves_view and eng.choice_box():
            from .engine import MENU_HEADER_H
            x, y, w, h, header = eng.choice_box()[:5]
            box = (x, y - MENU_HEADER_H, w, h + MENU_HEADER_H) if header else (x, y, w, h)
        if not box:
            return 1
        if box[2] * ratio > SCREEN_W or box[3] * ratio > STRIP_Y:
            return 1
        fixed = []                                    # the point it grows about: its middle, or as far
        for at, size, room in ((box[0], box[2], SCREEN_W), (box[1], box[3], STRIP_Y)):   # off as keeps
            c = at + size / 2                         # it on the screen
            low, high = c - size * ratio / 2, c + size * ratio / 2
            to = -low if low < 0 else room - high if high > room else 0
            fixed.append(c - to / (ratio - 1))
        if eng.square:                                # (that one stays about its middle)
            return ratio if fixed == [box[0] + box[2] / 2, box[1] + box[3] / 2] else 1
        eng.menu_fixed = tuple(fixed)
        return ratio

    def compose(self, eng, mouse=None, now=None):
        """The frame at time `now` (ms; None for a still: effects are not played), with the
        port's notices over it."""
        self._clock_now = now
        self._prev_ops = [op for op in self.__dict__.get("_ops") or [] if op[5] not in ("spots", "eye", "bar")]
        self._ops, self._cursor_layer, self._pointers = [], None, []
        self._underlays, self._shades, self._frame, self._glow = [], [], None, None
        self._row_layer = None                     # the blind's new rows, redrawn (_under_unroll)
        self._rm_active = self._remaster_on(eng)
        self._blend, self._outline, self._dim = None, None, 1.0
        self._softly = self._soft_on(eng, now)     # Enhanced: smooth.py's transitions
        hires = getattr(self, "hires_k", 0) >= 2
        eng.menu_ratio = self._menu_ratio(eng) if hires else 1
        self._text_mode(eng, hires)
        if hires:
            self._cursor_layer = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        # Enhanced: the red line in the black strip gets a block shadow (status_line).
        self._shadow = enhanced(eng.options)
        self._from_list = self.__dict__.get("_list_shown", False)   # (the unroll)
        self._list_shown = bool(eng.saves_view)
        if eng.saves_view:
            out = self.saves_screen(eng, mouse)
            self._last = out.copy()                   # a game loaded from it rolls down over it
        else:
            out = self._compose(eng, mouse, now)
            self._show_spots(out, eng, mouse, now)
        if now is not None:
            self._prev_rm = self._rm_snapshot()       # for a mesh from this frame to the next
        if now is not None and now < eng.quit_prompt:
            self.notice(out, "Quit", "Press Esc again to quit.", None, small=True)
        elif now is not None and getattr(eng, "port_notice", None) and now < eng.port_notice[2]:
            self.notice(out, eng.port_notice[0], eng.port_notice[1], None)
        return out

    # ---- the remaster (kgb/remaster.py): redrawn pictures in place of the originals ----
    # The frame is still made at 320 x 200. Each picture drawn into it that has a redrawn
    # version is noted (an underlay: the 1x pixels expected there and the 4x redraw). Once the
    # frame is scaled up, the redraw replaces exactly the pixels that still match: characters,
    # text, menus and effects drawn over a picture stay as they are. Darkened boxes and fades
    # are applied to both.
    DARK_MULT = {2: 160, 3: 128}       # shade tables 2 (5/8) and 3 (half), as RGB multipliers

    def _patches(self):
        """The pictures of the look in use: Enhanced's, or Redrawn's (which has them too)."""
        if self.__dict__.get("_rm") is None:
            from .remaster import Redrawn, Remaster
            self._rm = Remaster()
            self._rm_new = Redrawn(self._rm)
            self._rm_cache = {}
        return self._rm_new if self.__dict__.get("_look_new") else self._rm

    def _look(self, new):
        """Redrawn or not: what was made from the other look's pictures goes."""
        if new != bool(self.__dict__.get("_look_new")):
            self._look_new = new
            for name in ("_rm_cache", "_rm_made", "_behind", "_icons", "_title_big", "_hires"):
                if name in self.__dict__:
                    setattr(self, name, {})

    def _remaster_on(self, eng):
        new = eng.options.get("graphics") == "redrawn"
        self._look(new)
        return getattr(self, "hires_k", 0) >= 2 and enhanced(eng.options) \
            and (new or eng.options.get("remaster", True)) and bool(self._patches())

    def _room_hires(self, eng, room):
        """The redrawn background of a room (4x, no characters, lit), or None."""
        key = ("room", id(eng.pack), room)
        cache = self._rm_cache
        if key not in cache:
            hires = None
            if 1 <= room <= eng.pack.room_count:
                base = self.rgb(eng, eng.screen_for((room, {}), 0)).subsurface((0, 0, SCREEN_W, VIEW_H))
                hires = self._patches().hires(base.copy())
            cache[key] = hires
        return cache[key]

    def _under_scene(self, eng, scene, dark=None):
        """Note the redrawn room of a scene and its characters for this frame."""
        room = scene[0]
        if not self._rm_active or not 1 <= room <= eng.pack.room_count:
            return
        dark = eng.scene_dark(scene) if dark is None else dark
        here = tuple(sorted(scene[1].items()))
        key = ("scene", id(eng.pack), room, here, dark, self.__dict__.get("_floating"))
        cache = self._rm_cache
        if key not in cache:
            if len(cache) > 300:
                self._rm_cache = cache = {k: v for k, v in cache.items() if k[0] == "room"}
            cache[key] = self._scene_underlays(eng, room, dict(here), dark)
        for ref, hires, at, d, allow, lit in cache[key]:
            self._underlays.append((ref, hires, at, d, len(self._shades), allow, lit))

    def _scene_underlays(self, eng, room, here, dark):
        """[(expected 1x, redraw 4x, (x, y), dark, which pixels, expected 1x when lit)]: the room
        (with the shadows its characters cast), then each character in drawing order, each
        showing only where nothing in front of it is drawn."""
        from .engine import WOUNDED
        from .pac import _shown, darken, draw_part, shade_tables
        from .remaster import people_parts, sprite_surface
        pack, R = eng.pack, eng.pack.room(room)
        hide, show = eng.scene_sprites((room, here))
        out = []

        def alone(part):                              # its pixels (non-zero), nothing else
            q = _shown(part)
            q.shade = 0
            buf = bytearray(SCREEN_W * SCREEN_H)
            draw_part(buf, pack, q, R.clip)
            return buf

        hires = self._room_hires(eng, room)
        if hires is not None:
            tables = shade_tables(eng.pal)
            shadows = [p for p in R.parts if p.sprite_word & 0x3FF in show and p.shade]
            lit8 = bytearray(eng.screen_for((room, {}), 0))
            if shadows:
                hires = hires.copy()
                for p in shadows:
                    draw_part(lit8, pack, _shown(p), R.clip, shades=tables)
                    v = round(255 * (8 - p.shade) / 8)
                    shape = self._mask8(alone(p), 0, 0, SCREEN_W, VIEW_H)
                    m = shape.scale((SCREEN_W * 4, VIEW_H * 4)).to_surface(
                        setcolor=(v, v, v, 255), unsetcolor=(255, 255, 255, 255))
                    hires.blit(m, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
            ref8 = bytearray(lit8)
            if dark:
                x1, y1, x2, y2 = R.clip
                darken(ref8, (x1, y1, x2, min(y2, VIEW_H)), tables[dark])
            view = (0, 0, SCREEN_W, VIEW_H)
            out.append((self.rgb(eng, ref8).subsurface(view).copy(), hires, (0, 0), dark, None,
                        self.rgb(eng, lit8).subsurface(view).copy()))
        people = people_parts(R, hide, show)
        if not people:
            return out
        exp = self.rgb(eng, eng.screen_for((room, here), dark))
        lit = self.rgb(eng, eng.screen_for((room, here), 0)) if dark else exp
        if self.__dict__.get("_look_new") and hires is not None:
            shadow = self._ground_shadow(eng, (room, here), skip=self.__dict__.get("_floating"))
            if shadow:                                # (the room is out[0], what is behind people too)
                hires = hires.copy()
                hires.blit(shadow[0], shadow[1], special_flags=pygame.BLEND_RGB_MULT)
                out[0] = (out[0][0], hires) + out[0][2:]
        cx1, cy1, cx2, cy2 = R.clip
        mans = {i for i, _ in people}
        behind = None                                 # Redrawn: the room and who is drawn so far
        if self.__dict__.get("_look_new") and hires is not None:
            behind, wall = hires.copy(), hires
        for i, p in people:
            tile = sprite_surface(pack, p, eng.pal)
            where = {}
            if self.__dict__.get("_look_new"):        # drawn for this room
                where = {"room": room, "chapter": eng.chapter}
                if any(s & WOUNDED and s & 0x3FF == p.sprite_word & 0x3FF for s in here.values()):
                    where = {"room": "wound"}
            big = self._patches().hires(tile, **where) if tile is not None else None
            if big is None:
                continue
            tw, th = tile.get_size()
            x1, y1 = max(p.x, cx1, 0), max(p.y, cy1, 0)
            x2, y2 = min(p.x + tw, cx2, SCREEN_W), min(p.y + th, cy2, VIEW_H)
            if x2 <= x1 or y2 <= y1:
                continue
            w, h = x2 - x1, y2 - y1
            cover = bytearray(SCREEN_W * SCREEN_H)    # what is drawn after it, in front
            things = bytearray(SCREEN_W * SCREEN_H)   # (of that, all but the people,
            others = bytearray(SCREEN_W * SCREEN_H)   # and the people)
            for j, q in enumerate(R.parts[i + 1:], i + 1):
                sid = q.sprite_word & 0x3FF
                if sid in show:
                    q = _shown(q)
                elif sid in hide:
                    continue
                draw_part(cover, pack, q, R.clip)
                draw_part(others if j in mans else things, pack, q, R.clip)
            mine = alone(p)
            big = pygame.transform.flip(big, p.hflip, p.vflip)
            big = big.subsurface(((x1 - p.x) * 4, (y1 - p.y) * 4, w * 4, h * 4))
            drawn = self._drawn_on(big, w, h) if where else None
            solid = None
            if behind is not None:                    # its soft edge on what is really behind it
                solid = pygame.mask.from_surface(big.convert_alpha(), 127)
                on = behind.subsurface((x1 * 4, y1 * 4, w * 4, h * 4)).convert_alpha()
                on.blit(big, (0, 0))
                big = on
            front = self._patches().front(tile, x=p.x, **where) if where and hires is not None else None
            edge = None
            if front is not None:                     # a fine edge to what stands in front
                front = pygame.transform.flip(front, p.hflip, p.vflip)
                front = front.subsurface(((x1 - p.x) * 4, (y1 - p.y) * 4, w * 4, h * 4))
                big, edge = self._behind_things(big, front, hires, things, x1, y1, w, h)
            allow, whole = pygame.mask.Mask((w, h)), pygame.mask.Mask((w, h))
            for yy in range(h):                       # its pixels and the ring around them
                for xx in range(w):
                    o = (y1 + yy) * SCREEN_W + x1 + xx
                    if edge and things[o] and edge.get_at((xx, yy)):
                        if drawn.get_at((xx, yy)):
                            whole.set_at((xx, yy))
                            if not others[o]:
                                allow.set_at((xx, yy))
                        continue
                    if cover[o] and (behind is None or things[o]):
                        continue
                    if mine[o] or drawn and drawn.get_at((xx, yy)) or any(mine[(y1 + yy + dy) * SCREEN_W + x1 + xx + dx]
                                      for dy in (-1, 0, 1) for dx in (-1, 0, 1)
                                      if 0 <= y1 + yy + dy < VIEW_H and 0 <= x1 + xx + dx < SCREEN_W):
                        whole.set_at((xx, yy))
                        if not cover[o]:
                            allow.set_at((xx, yy))
            rect = (x1, y1, w, h)
            if behind is not None:
                big = self._over_people(big, whole, wall, behind, x1, y1, solid)
            out.append((exp.subsurface(rect).copy(), big, (x1, y1), dark, allow,
                        lit.subsurface(rect).copy()))
        return out

    GROUND = 0.6                                      # how dark the shadow under someone is

    def _ground_shadow(self, eng, scene, only=None, skip=None):
        """Redrawn, the port's own: the soft shadow on the floor under the people of a scene
        (`only` one of them, all but `skip`): (picture to multiply the view at 4x with, where),
        or None. A foot behind something of the room throws none."""
        from .pac import _shown, draw_part
        from .remaster import people_parts, sprite_surface
        room, here = scene
        patches = self._patches()
        if not getattr(patches, "grounds", None):
            return None
        pack, R = eng.pack, eng.pack.room(room)
        hide, show = eng.scene_sprites((room, here))
        people = dict(people_parts(R, hide, show))
        sprite = lambda who: here[who] & 0x3FF if who in here else None
        ovals, things = [], bytearray(SCREEN_W * SCREEN_H)
        for i in range(len(R.parts) - 1, min(people, default=0) - 1, -1):
            p = R.parts[i]
            sid = p.sprite_word & 0x3FF
            if i not in people:
                if sid in show or sid not in hide:    # drawn after them: in front
                    draw_part(things, pack, _shown(p) if sid in show else p, R.clip)
                continue
            if only is not None and sid != sprite(only) or skip is not None and sid == sprite(skip):
                continue
            tile = sprite_surface(pack, p, eng.pal)
            for x, y, rx, ry in patches.ground(tile) if tile is not None else ():
                x = p.x + (tile.get_width() - x if p.hflip else x)
                y += p.y
                at = min(VIEW_H - 1, max(0, int(y) - 1)) * SCREEN_W + min(SCREEN_W - 1, max(0, int(x)))
                if not things[at]:
                    ovals.append((x, y, rx, ry))
        view = pygame.Rect(0, 0, SCREEN_W * 4, VIEW_H * 4)
        rects = [pygame.Rect(round((x - rx) * 4), round((y - ry) * 4), max(2, round(rx * 8)),
                             max(2, round(ry * 8))) for x, y, rx, ry in ovals]
        box = rects[0].unionall(rects[1:]).clip(view) if rects else None
        if not box:
            return None
        if "_oval" not in self.__dict__:
            n = 64
            px = bytearray()
            for yy in range(n):
                for xx in range(n):
                    r = ((xx + .5) / n * 2 - 1) ** 2 + ((yy + .5) / n * 2 - 1) ** 2
                    f = self.GROUND * min(1, max(0, 1.25 * (1 - r))) ** 0.8
                    px += bytes((round(255 * (1 - f)), round(255 * (1 - .97 * f)), round(255 * (1 - .9 * f))))
            self._oval = pygame.image.frombuffer(bytes(px), (n, n), "RGB").copy()
        out = pygame.Surface(box.size, 0, 24)
        out.fill((255, 255, 255))
        for r in rects:
            out.blit(pygame.transform.smoothscale(self._oval, r.size), (r.x - box.x, r.y - box.y),
                     special_flags=pygame.BLEND_RGB_MIN)
        return out, box

    @staticmethod
    def _drawn_on(big, w, h):
        """The game pixels a figure drawn anew is on: it may be wider than the original's (held to
        that one's pixels, its edge there was cut off in steps)."""
        return pygame.mask.from_surface(pygame.transform.smoothscale(big.convert_alpha(), (w, h)), 8)

    @staticmethod
    def _behind_things(big, front, room, things, x, y, w, h):
        """Redrawn: someone behind a chair or a table was cut off along the original's pixels,
        in steps. `front` (clear where the thing is) has the edge of the redrawn thing; it counts
        within two game pixels of the edge of the original's (`things`), so whatever is not there
        at the moment leaves no hole. The thing itself, from the redrawn `room`, is laid over the
        figure there. Returns the picture and those game pixels."""
        there = pygame.mask.Mask((w + 4, h + 4))      # with two pixels around the figure's box
        gone = pygame.mask.Mask((w + 4, h + 4))
        for yy in range(max(0, y - 2), min(VIEW_H, y + h + 2)):
            for xx in range(max(0, x - 2), min(SCREEN_W, x + w + 2)):
                m = there if things[yy * SCREEN_W + xx] else gone
                m.set_at((xx - x + 2, yy - y + 2))
        if not there.count() or not gone.count():
            return big, None
        near = pygame.mask.Mask((w, h), fill=True)
        for m in (there, gone):                       # both within two pixels
            wide = pygame.mask.Mask((w, h))
            for dy in range(-4, 1):
                for dx in range(-4, 1):
                    wide.draw(m, (dx, dy))
            near = near.overlap_mask(wide, (0, 0))
        size = (w * 4, h * 4)
        big, show = big.convert_alpha(), front.convert_alpha()
        full = pygame.Surface(size, pygame.SRCALPHA)
        full.fill((255, 255, 255, 255))
        full.blit(show, (0, 0), special_flags=pygame.BLEND_RGBA_SUB)      # its alpha: the thing
        full.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGBA_ADD)
        full.blit(near.scale(size).to_surface(setcolor=(255, 255, 255, 255),
                                              unsetcolor=(255, 255, 255, 0)),
                  (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        full.blit(room.subsurface((x * 4, y * 4) + size).convert_alpha(), (0, 0),
                  special_flags=pygame.BLEND_RGBA_MULT)
        big.blit(full, (0, 0))
        return big, near

    @staticmethod
    def _over_people(big, whole, wall, behind, x, y, solid=None):
        """A figure redrawn for its room has the room's wall in the strip where the original was
        wider. Where somebody stands behind it, that strip shows them, not the wall. (One that
        leaves some of its game pixels clear, see `solid`, has an edge of its own and no strip.)
        Returns the picture and adds it to `behind` (the room at 4x with the people drawn so far)."""
        w, h = big.get_size()
        at = (x * 4, y * 4)
        ours, back = wall.subsurface(at + (w, h)).convert(24), behind.subsurface(at + (w, h))
        full = whole.scale((w, h))
        same = pygame.mask.from_threshold(ours, (0, 0, 0), (2, 2, 2, 255), back.convert(24))
        someone = full.copy()
        someone.erase(same, (0, 0))                   # where the people so far have changed it
        if solid and full.count() - full.overlap_area(solid, (0, 0)) > .04 * full.count():
            someone.clear()
        if someone.count():
            flat = ours.copy()
            flat.blit(big, (0, 0))
            deep = full                               # not further in than 5 original pixels
            for _ in range(5):
                for d in ((-4, 0), (4, 0), (0, -4), (0, 4)):
                    deep = deep.overlap_mask(deep, d)
            strip = pygame.mask.Mask((w + 2, h + 2), True)      # wall that the outside runs into;
            strip.erase(full, (1, 1))                 # a spot of its colour inside is the figure's
            strip.draw(pygame.mask.from_threshold(flat, (0, 0, 0), (14, 14, 14, 255), ours), (1, 1))
            strip.erase(deep, (1, 1))
            strip = strip.connected_component((0, 0))
            wide = pygame.mask.Mask((w, h))           # and the blended edge beside it
            for d in ((0, 0), (-1, 0), (1, 0), (0, -1), (0, 1), (-2, 0), (2, 0)):
                wide.draw(strip, (d[0] - 1, d[1] - 1))
            wide = wide.overlap_mask(someone, (0, 0))
            big = big.convert_alpha()
            wide.to_surface(big, setsurface=back.convert_alpha(), unsetcolor=None)
        piece = big.convert_alpha()
        piece.blit(full.to_surface(setcolor=(255, 255, 255, 255), unsetcolor=(0, 0, 0, 0)), (0, 0),
                   special_flags=pygame.BLEND_RGBA_MULT)
        behind.blit(piece, at)
        return big

    def _under_panel(self, eng):
        """The redrawn panel; the slot, the clock and the line of text stay as drawn."""
        if not self._rm_active:
            return
        key = ("panel", id(eng.panel))
        if key not in self._rm_cache:
            from .remaster import panel_surface
            ref = panel_surface(eng.panel, eng.pal)
            self._rm_cache[key] = (ref, self._patches().hires(ref))
        ref, hires = self._rm_cache[key]
        if hires is not None:
            self._under(ref, hires, 0, VIEW_H)
        if self.__dict__.get("_look_new"):
            self._under_slot(eng)
            if eng.rewind is not None:
                self._under_rewind(eng)

    def _under_rewind(self, eng):
        """Rewinding: the button's two halves, back and forward."""
        from .engine import REWIND_AT, REWIND_FRAME
        if REWIND_FRAME >= len(eng.cursors):
            return
        key = ("rewind", id(eng.cursors))
        if key not in self._rm_cache:
            from .remaster import frame_surface
            ref = frame_surface(eng.cursors[REWIND_FRAME], eng.pal)
            self._rm_cache[key] = (ref, self._patches().hires(ref))
        ref, hires = self._rm_cache[key]
        if hires is not None:
            self._under(ref, hires, *REWIND_AT)

    # Redrawn: the little pictures (the panel's slot, the map's rooms) are the redrawn ones made
    # small, not the original's every fifth pixel.
    SMALL = 8                                         # their detail: pixels for each original one

    def _small_room(self, eng, scene, w, h, dark):
        """A room redrawn, with who is in it, as a little picture of w x h original pixels."""
        big = self._room_hires(eng, scene[0])
        if big is None:
            return None
        big = big.copy()
        for _, hires, (x, y), _, allow, _ in self._scene_underlays(eng, scene[0], dict(scene[1]), dark)[1:]:
            piece = hires.convert_alpha()
            piece.blit(allow.scale(hires.get_size()).to_surface(setcolor=(255, 255, 255, 255),
                                                                unsetcolor=(0, 0, 0, 0)),
                       (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
            big.blit(piece, (x * 4, y * 4))
        if dark in self.DARK_MULT:
            big.fill((self.DARK_MULT[dark],) * 3, special_flags=pygame.BLEND_RGB_MULT)
        return pygame.transform.smoothscale(big, (w * self.SMALL, h * self.SMALL))

    def _under_slot(self, eng):
        """The panel's middle slot: the room, or Rukov small with his things."""
        from .engine import BEIGE, SLOT
        from .remaster import frame_surface
        ref, cache, m = self._slot_picture(eng), self._rm_cache, self.SMALL
        key = ("slot", self._slot_key)
        if key not in cache:
            w, h = ref.get_size()
            if eng.mode:
                steps = eng._shrink_steps
                scene = eng.live_scene()
                big = self._small_room(eng, scene, len(steps(SCREEN_W)), len(steps(VIEW_H)),
                                       eng.scene_dark(scene))
                pic = big and big.subsurface((0, 0, w * m, h * m)).copy()
            else:
                pic = pygame.Surface((w * m, h * m))
                pic.fill(eng.pal[BEIGE])
                for f, x, y, centred in eng.slot_pictures():
                    tile = frame_surface(f, eng.pal)
                    big = self._patches().hires(tile) if tile is not None else None
                    if big is None:
                        pic = None
                        break
                    tw, th = len(eng._shrink_steps(f.w)), len(eng._shrink_steps(f.h))
                    if centred:
                        x, y = x - tw // 2, y - th // 2
                    pic.blit(pygame.transform.smoothscale(big, (tw * m, th * m)), (x * m, y * m))
            item = pic and eng.slot_item()
            if item:                                  # the thing in hand, on a phone: on top of it
                f, x, y = item
                big = self._patches().hires(frame_surface(f, eng.pal))
                if big is None:
                    pic = None
                else:
                    big = pygame.transform.smoothscale(big, (f.w * m, f.h * m))
                    if eng.mode:                      # a light edge, or it is lost in the small room
                        edge = pygame.mask.from_surface(big).to_surface(
                            setcolor=eng.pal[BEIGE], unsetcolor=(0, 0, 0, 0))
                        for dx in range(-m, m + 1):
                            for dy in range(-m, m + 1):
                                if dx * dx + dy * dy <= m * m:
                                    pic.blit(edge, (x * m + dx, y * m + dy))
                    pic.blit(big, (x * m, y * m))
            cache[key] = (ref, pic)
        ref, pic = cache[key]
        if pic is not None:
            self._under(ref, pic, SLOT[0], SLOT[1])

    def _under_map(self, eng, out):
        """The map's little rooms."""
        m, pack = eng.map_room(), eng.map_pack
        if not m or not self._rm_active or not self.__dict__.get("_look_new"):
            return
        zones = tuple(z for z in pack.zones(m) if z.action in eng.visited)
        key = ("map", id(pack), m, tuple(z.action for z in zones))
        if key not in self._rm_cache:
            made = []
            for p in pack.room(m).parts:
                spr = pack.sprite(p.bank, p.frame, p.shrink)
                if spr is None or spr.w < 30 or abs(spr.w / max(1, spr.h) - SCREEN_W / VIEW_H) > .25:
                    continue                          # a door, the stairs, a wall: not a room
                for z in zones:
                    if z.x1 <= p.x + spr.w // 2 < z.x2 and z.y1 <= p.y + spr.h // 2 < z.y2:
                        pic = self._small_room(eng, (z.action, {}), spr.w, spr.h, 0)
                        if pic is not None:
                            made.append((out.subsurface((p.x, p.y, spr.w, spr.h)).copy(), pic, p.x, p.y))
                        break
            self._rm_cache[key] = made
        for u in self._rm_cache[key]:
            self._under(*u)

    def _under_inventory(self, eng, out, later=False):
        """The redrawn objects of the inventory screen (and Rukov in his outfit)."""
        pics = eng.inventory_pictures()
        if later:
            items = eng.inventory_items()
            self._put_icons(eng, items)
            pics = pics[:len(pics) - len(items)]
        self._under_objects(eng, out, pics, VIEW_H)

    def _under_objects(self, eng, out, pics, bottom=SCREEN_H):
        """Redrawn object pictures [(OB frame, x, y)] just drawn into `out`, clipped above
        row `bottom`."""
        if not self.__dict__.get("_rm_active") or not pics:
            return
        key = ("objects", id(eng.objects), bottom, tuple((id(f), x, y) for f, x, y in pics))
        if key not in self._rm_cache:
            from .remaster import frame_surface
            made = []
            for f, x, y in pics:
                tile = frame_surface(f, eng.pal)
                big = self._patches().hires(tile) if tile is not None else None
                if big is None:
                    continue
                tw, th = tile.get_size()
                x1, y1 = max(x, 0), max(y, 0)
                x2, y2 = min(x + tw, SCREEN_W), min(y + th, bottom)
                if x2 <= x1 or y2 <= y1:
                    continue
                w, h = x2 - x1, y2 - y1
                shape = pygame.mask.from_surface(tile, 127)
                ring = pygame.mask.Mask((tw, th))
                for dy in (-1, 0, 1):                 # its pixels and the ring around them
                    for dx in (-1, 0, 1):
                        ring.draw(shape, (dx, dy))
                allow = pygame.mask.Mask((w, h))
                allow.draw(ring, (x - x1, y - y1))
                big = big.subsurface(((x1 - x) * 4, (y1 - y) * 4, w * 4, h * 4))
                ref = out.subsurface((x1, y1, w, h)).copy()
                if self.__dict__.get("_look_new"):
                    big = self._on_ground(big, ref, shape, allow, x - x1, y - y1)
                made.append((ref, big, x1, y1, allow))
            self._rm_cache[key] = made
        for ref, big, x, y, allow in self._rm_cache[key]:
            self._under(ref, big, x, y, 0, allow)

    @staticmethod
    def _on_ground(big, ref, shape, allow, x, y):
        """An object drawn anew, on the plain colour round it (the inventory's, a box's): where
        its outline is inside the original's, that one's pixels showed in steps. On anything but
        one plain colour it stays as it is."""
        ground = allow.copy()
        ground.erase(shape, (x, y))
        seen = {tuple(ref.get_at((xx, yy))) for xx in range(ref.get_width()) for yy in range(ref.get_height())
                if ground.get_at((xx, yy))}
        if len(seen) != 1 or next(iter(seen))[3] < 255:
            return big
        flat = pygame.Surface(big.get_size())
        flat.fill(seen.pop())
        flat.blit(big, (0, 0))
        return flat.convert_alpha()

    @staticmethod
    def _mask8(buf, x, y, w, h):
        """A mask of the non-zero bytes of an 8-bit frame in a rectangle."""
        m = pygame.mask.Mask((w, h))
        for yy in range(h):
            row = buf[(y + yy) * SCREEN_W + x:(y + yy) * SCREEN_W + x + w]
            for xx, c in enumerate(row):
                if c:
                    m.set_at((xx, yy))
        return m

    def _rm_snapshot(self):
        """This frame's redraw layer, kept: (underlays, each with its own range of shades, shades)."""
        n = len(self._shades)
        return ([u[:4] + (u[4] if isinstance(u[4], tuple) else (u[4], n),) + u[5:]
                 for u in self._underlays], list(self._shades))

    def _rm_use(self, *snaps):
        """The redraw layers of several frames at once (a mesh between two pictures): each
        (snapshot, where) with `where` a full-frame mask of the pixels that frame shows there,
        or None for everywhere."""
        unders, shades = [], []
        for snap, where in snaps:
            if not snap:
                continue
            us, sh = snap
            off = len(shades)
            for u in us:
                allow = u[5]
                if where is not None:
                    (x, y), (w, h) = u[2], u[0].get_size()
                    mine = pygame.mask.Mask((w, h))
                    mine.draw(where, (-x, -y))
                    allow = mine if allow is None else mine.overlap_mask(allow, (0, 0))
                unders.append(u[:4] + ((u[4][0] + off, u[4][1] + off), allow) + u[6:])
            shades += sh
        self._underlays, self._shades = unders, shades

    def _under_rooms(self, eng, parts):
        """The redraws of rooms [(scene, mask of the pixels showing it in place)] sharing the
        screen in a transition: each only on its own part (where two rooms happen to have the
        same colour, the other one's redraw must not show through)."""
        snaps = []
        for scene, where in parts:
            kept = self._underlays, self._shades
            self._underlays, self._shades = [], []
            if scene and where is not None and where.count():
                self._under_scene(eng, scene)
            snaps.append((self._rm_snapshot(), where))
            self._underlays, self._shades = kept
        self._rm_use((self._rm_snapshot(), None), *snaps)

    def _fx_pictures(self, eng, e):
        """The two rooms of a wipe or a sweep (1x, RGB), made once per effect."""
        if "pictures" not in e.cache:
            e.cache["pictures"] = (self.rgb(eng, eng.screen_for(e.scene)),
                                   self.rgb(eng, eng.screen_for(e.to)))
        return e.cache["pictures"]

    def _under_sweep(self, eng, e):
        """The redraws of the two rooms of a wipe or a sweep. Each is matched against its own
        room as still (which does not change while the front moves, so the redraw made for it
        is kept), then shown only on the row pieces where that room is (_fx_spans)."""
        pictures = self._fx_pictures(eng, e)
        mine = []
        for scene, still, spans in zip((e.scene, e.to), pictures, self._fx_spans):
            kept, self._underlays = self._underlays, []
            if scene and any(w > 0 for _, _, w in spans):
                self._under_scene(eng, scene)
            mine += [u + ((still, spans),) for u in self._underlays]
            self._underlays = kept
        self._underlays += mine

    @staticmethod
    def _span_rects(spans, x, y, w, h):
        """Row pieces [(y, x, w)] cut to the box (x, y, w, h), as rectangles relative to it
        (rows with the same piece merged)."""
        out = []
        for sy, sx, sw in spans:
            if not y <= sy < y + h:
                continue
            x0, x1 = max(x, sx), min(x + w, sx + sw)
            if x1 <= x0:
                continue
            r = (x0 - x, sy - y, x1 - x0, 1)
            if out and out[-1][0] == r[0] and out[-1][2] == r[2] and out[-1][1] + out[-1][3] == r[1]:
                out[-1] = (r[0], out[-1][1], r[2], out[-1][3] + 1)
            else:
                out.append(r)
        return out

    def _whole_screen(self, eng, e):
        """The blind's new picture with its panel as it will stand: slot, clock and red line
        (its text kept apart when it is drawn at screen size)."""
        new = e.cache["new"]
        kept, self._ops = self._ops, []
        self._slot(new, eng)
        self.clock(new, eng)
        name = eng.room_name(e.to[0])
        if name:
            self.status_line(new, name)
        e.cache["new_text"], self._ops = self._ops, kept

    def _new_room_rows(self, eng, e, k):
        """The blind's new room, redrawn at k times, as rows (k screen rows each): the blind
        shows them mirrored and shifted, not in place. Made once per effect and size."""
        key = "rm_rows%d" % k
        if key not in e.cache:
            new = e.cache["new"]
            kept = self._underlays, self._shades, self._frame, self.__dict__.get("_row_layer")
            self._underlays, self._shades, self._frame, self._row_layer = [], [], new, None
            self._under_scene(eng, e.to)
            if e.cache["height"] == SCREEN_H:
                self._under_panel(eng)
            big = pygame.transform.scale(new, (SCREEN_W * k, SCREEN_H * k))
            self.draw_remaster(big, new, k, 0, 0)
            self._draw_text(big, e.cache.get("new_text", ()), k, 0, 0, 255)
            self._underlays, self._shades, self._frame, self._row_layer = kept
            e.cache[key] = [big.subsurface((0, r * k, SCREEN_W * k, k)).copy() for r in range(e.cache["height"])]
        return e.cache[key]

    def _under_unroll(self, eng, e, rows):
        """The blind's redraws. Rows still showing the old screen: the old screen's redraws
        (as last drawn), matched against the old screen as it was (which does not change while
        the blind comes down, so they are kept), shown on those rows only. Rows of the new room:
        its rows redrawn once, copied where they land (_row_layer)."""
        old = e.cache["old"]
        spans = [(y, 0, SCREEN_W) for y, src in enumerate(rows) if src is None]
        snap = e.cache.get("rm_old")
        if snap and spans:
            us, sh = snap
            off = len(self._shades)
            self._shades = list(self._shades) + list(sh)
            for u in us:
                lo, hi = u[4] if isinstance(u[4], tuple) else (u[4], None)
                first = (lo + off, None if hi is None else hi + off)
                self._underlays.append(u[:4] + (first,) + tuple(u[5:7]) + ((old, spans),))
        k = getattr(self, "hires_k", 0)
        self._row_layer = (self._new_room_rows(eng, e, k),
                           [(y, src) for y, src in enumerate(rows) if src is not None and src < len(rows)])

    @staticmethod
    def _spans_mask(spans):
        """A full-screen mask of row pieces [(y, x, w)]."""
        m = pygame.mask.Mask((SCREEN_W, SCREEN_H))
        for y, x, w in spans:
            x0, x1 = max(0, x), min(SCREEN_W, x + w)
            if x1 > x0:
                m.draw(pygame.mask.Mask((x1 - x0, 1), fill=True), (x0, y))
        return m

    @staticmethod
    def _mesh_mask(step):
        """The pixels a zoom's mesh shows of the new picture at this step (MESH_AT)."""
        m = pygame.mask.Mask((SCREEN_W, SCREEN_H))
        lo, hi = 3 - step, 5 + step
        for cy in range(lo, hi):
            for y in range(cy, VIEW_H, 8):
                for cx in range(lo, hi):
                    for x in range(cx, SCREEN_W, 8):
                        m.set_at((x, y))
        return m

    def _under(self, ref, hires, x, y, dark=0, allow=None, lit=None):
        self._underlays.append((ref, hires, (x, y), dark, len(self._shades), allow, lit))

    def draw_remaster(self, window, frame, k, ox, oy, level=1.0):
        """After `frame` (the composed 1x frame) is on the window at k times: the redrawn
        pictures over the pixels that still show their original."""
        rows = self.__dict__.get("_row_layer")
        if (not self.__dict__.get("_underlays") and not rows) or frame is None:
            return
        made = self.__dict__.setdefault("_rm_made", {})
        if len(made) > 96:
            made.clear()
        fw, fh = frame.get_size()
        glow = self.__dict__.get("_glow")
        talk, below = self.__dict__.get("_talk"), []   # someone speaks (_warm); what lies behind
        if talk and (talk[2] or not self.soft or level < 1):
            talk = None
        for u in self._underlays:
            ref, hires, (x, y), dark, first, allow, lit = u[:7]
            sweep = u[7] if len(u) > 7 else None      # (the room as still, its row pieces)
            w, h = ref.get_size()
            w, h = min(w, fw - x), min(h, fh - y)
            if w <= 0 or h <= 0:
                continue
            rects = None
            if sweep:
                rects = self._span_rects(sweep[1], x, y, w, h)
                if not rects:
                    continue
            lo, hi = first if isinstance(first, tuple) else (first, None)
            shades = tuple(s for s in self._shades[lo:hi]
                           if s[0][0] < x + w and s[0][1] < y + h and
                           s[0][0] + s[0][2] > x and s[0][1] + s[0][3] > y)
            region = (sweep[0] if sweep else frame).subsurface((x, y, w, h))
            g = glow if dark == 2 and lit is not None else None
            key = (id(ref), id(hires), id(allow), id(lit), k, dark, shades, id(g[0]) if g else 0,
                   zlib.crc32(pygame.image.tostring(region, "RGB")))
            got = made.get(key)
            if got is None:
                comp = self._shown_piece(ref, hires, region, x, y, w, h, k, dark, shades,
                                         allow, lit, g)
                # the key goes by id(), the which-pixels mask included (a transition narrows it
                # frame by frame: without it, someone coming in kept the near-empty piece of
                # the first frame, left in their original pixels); the entry keeps what it
                # names alive, so no new object can take a freed one's id
                made[key] = (comp, ref, hires, allow, lit, g)
            else:
                comp = got[0]
            if talk and talk[0] is ref and (w, h) == ref.get_size():
                self._warm(talk, below, (x, y, w, h), k, dark, shades, key[-1])
            elif talk and not sweep and g is None:
                below.append((ref, hires, region.copy(), x, y, w, h, dark, shades, allow, lit))
            comp, shows = comp
            if comp is None:
                continue
            if level < 1:
                comp = comp.copy()
                v = round(255 * max(0.0, level))
                comp.fill((v, v, v, 255), special_flags=pygame.BLEND_RGBA_MULT)
            if rects is None:
                window.blit(comp, (ox + x * k + shows.x, oy + y * k + shows.y))
            else:
                for rx, ry, rw, rh in rects:
                    part = pygame.Rect(rx * k, ry * k, rw * k, rh * k).clip(shows)
                    window.blit(comp, (ox + x * k + part.x, oy + y * k + part.y),
                                part.move(-shows.x, -shows.y))
        if rows and rows[0] and rows[0][0].get_width() == SCREEN_W * k:
            big, where = rows
            v = round(255 * max(0.0, level))
            for y, src in where:
                piece = big[src]
                if level < 1:
                    piece = piece.copy()
                    piece.fill((v, v, v, 255), special_flags=pygame.BLEND_RGBA_MULT)
                window.blit(piece, (ox, oy + y * k))

    def _shown_piece(self, *args):
        """_remaster_piece, only the part of it that shows, and where that is: a room behind a
        portrait is nearly all clear, and laying a clear picture of the screen's size over it
        every frame takes long."""
        comp, shows = self._remaster_piece(*args)
        if not shows.w:
            return None, shows
        part = comp.subsurface(shows)                 # (a copy only where it saves much room)
        return part if shows.w * shows.h * 2 > comp.get_width() * comp.get_height() else part.copy(), shows

    def _warm(self, talk, below, box, k, dark, shades, seen):
        """Someone speaks: their other mouths are made ready beside the game (each took several
        frames' time when it first came up, and the pointer stood still meanwhile). `talk`: the
        face shown, what makes the others, whether it has begun; `below`: the pictures behind the
        face, which show round it; `seen`: the checksum of what the frame shows there. Whatever is
        not ready in time is made as before."""
        ref, faces, begun = talk
        if begun:
            return
        talk[2] = True
        if seen != zlib.crc32(pygame.image.tostring(ref, "RGB")):
            return                                    # something lies over the face
        self._warming = faces                         # (a new line ends the work for the last)
        made = self._rm_made
        # Pygame lets other threads run while it scales a picture, and refuses to draw from that
        # picture meanwhile: what the game goes on using is copied for the work.
        mine = {id(b[1]): b[1].copy() for b in below}

        def work():
            try:
                for make in faces:
                    if self._warming is not faces or self.__dict__.get("_rm_made") is not made:
                        return
                    entry = make(mine)
                    if entry is None:
                        continue
                    todo = [(*entry, entry[0], *box, dark, shades, None, None)]
                    for ref, hires, region, x, y, *more in below:
                        region = region.copy()
                        region.blit(entry[0], (box[0] - x, box[1] - y))
                        todo.append((ref, hires, region, x, y, *more))
                    for ref, hires, region, x, y, w, h, dim, boxes, allow, lit in todo:
                        key = (id(ref), id(hires), id(allow), id(lit), k, dim, boxes, 0,
                               zlib.crc32(pygame.image.tostring(region, "RGB")))
                        if key not in made:
                            comp = self._shown_piece(ref, mine.get(id(hires), hires), region,
                                                     x, y, w, h, k, dim, boxes, allow, lit)
                            made[key] = (comp, ref, hires, allow, lit, None)
            except (pygame.error, ValueError):
                pass                                  # (the window closed)
        threading.Thread(target=work, daemon=True).start()

    def _remaster_piece(self, ref, hires, region, x, y, w, h, k, dark, shades,
                        allow=None, lit=None, glow=None):
        """The redraw at k times, with the darkening, match light and boxes of the frame,
        showing only where the frame still has the original's pixels (and, for a character,
        only on them and the ring around them)."""
        want = ref.subsurface((0, 0, w, h)).copy()
        if glow:                                      # the match's pool of light, as match_glow
            mask, warm = glow
            l = lit.subsurface((0, 0, w, h)).convert_alpha()
            l.blit(mask.subsurface((x, y, w, h)), (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
            want.blit(l, (0, 0))
            want.blit(warm.subsurface((x, y, w, h)), (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        for (sx, sy, sw, sh), colour in shades:       # the same boxes over the expected pixels
            s = pygame.Surface((sw, sh), pygame.SRCALPHA)
            s.fill(colour)
            want.blit(s, (sx - x, sy - y))
        a = region.copy()
        a.blit(want, (0, 0), special_flags=pygame.BLEND_RGB_SUB)
        b = want.copy()
        b.blit(region, (0, 0), special_flags=pygame.BLEND_RGB_SUB)
        a.blit(b, (0, 0), special_flags=pygame.BLEND_RGB_ADD)          # |frame - expected|
        same = pygame.mask.from_threshold(a, (0, 0, 0, 255), (1, 1, 1, 255))
        if allow is not None:
            if allow.get_size() != (w, h):
                cut = pygame.mask.Mask((w, h))
                cut.draw(allow, (0, 0))
                allow = cut
            same = same.overlap_mask(allow, (0, 0))
        hw, hh = hires.get_size()
        fine = max(4, hw // ref.get_width())          # (a little picture has more than 4)
        sub = hires.subsurface((0, 0, min(hw, w * fine), min(hh, h * fine)))
        size = (w * k, h * k)
        # A large picture is kept as enlarged and darkened: a line of text coming up over the room
        # had every one of them made again in one frame. (Not from the thread of _warm.)
        big = None if glow or w * h < 8000 or threading.current_thread() is not threading.main_thread() \
            else self.__dict__.setdefault("_big_ones", {})
        name = id(hires), w, h, k, dark
        got = big.pop(name, None) if big is not None else None
        if got is None:
            full = sub if sub.get_size() == size else pygame.transform.smoothscale(sub, size)
            full = full.convert_alpha()
            plain = full.copy()
            if dark in self.DARK_MULT:
                v = self.DARK_MULT[dark]
                plain.fill((v, v, v, 255), special_flags=pygame.BLEND_RGBA_MULT)
            got = plain, hires                        # (kept with it: the name has its id)
        if big is not None:
            big[name] = got                           # the last used, at the end
            while len(big) > 8:
                del big[next(iter(big))]
        pic = got[0].copy() if big is not None else got[0]
        if glow:
            m = pygame.transform.smoothscale(mask.subsurface((x, y, w, h)), size)
            full.blit(m, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
            pic.blit(full, (0, 0))
            pic.blit(pygame.transform.smoothscale(warm.subsurface((x, y, w, h)), size), (0, 0),
                     special_flags=pygame.BLEND_RGB_ADD)
        for (sx, sy, sw, sh), colour in shades:       # darkened boxes: colours only, so a
            box = ((sx - x) * k, (sy - y) * k, sw * k, sh * k)   # sprite's clear edge stays clear
            if colour[:3] == (0, 0, 0):
                v = 255 - colour[3]                   # (a blended fill does not clip a box
                box = pygame.Rect(box).clip(pic.get_rect())   # left of 0 itself)
                pic.fill((v, v, v, 255), box, special_flags=pygame.BLEND_RGBA_MULT)
            else:
                s = pygame.Surface(box[2:], pygame.SRCALPHA)
                s.fill(colour)
                pic.blit(s, box[:2])
        # (made small and enlarged: a mask of the screen's size takes long to turn into a picture)
        keep = same.to_surface(setcolor=(255, 255, 255, 255), unsetcolor=(0, 0, 0, 0))
        pic.blit(pygame.transform.scale(keep, size), (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        rects = same.get_bounding_rects()
        box = rects[0].unionall(rects[1:]) if rects else pygame.Rect(0, 0, 0, 0)
        return pic, pygame.Rect(box.x * k, box.y * k, box.w * k, box.h * k)

    # ---- Enhanced: text drawn after the picture is scaled up ----
    def _text_mode(self, eng, hires, look=None):
        """How this frame's letters are drawn: as the game's pixels, or in Redrawn as clean
        strokes (`look`: the graphics mode, unless it is the game's)."""
        self.small.defer = self.big.defer = self._defer if hires else None
        on = hires and (look or eng.options.get("graphics")) == "redrawn"
        if on and "_cleans" not in self.__dict__:
            self._cleans = Clean(self.small, 1), Clean(self.big, 2)
        cleans = self._cleans if on else (None, None)
        if cleans[0] is not self.small.clean:          # menus kept from before are in the other letters
            self.__dict__.pop("_layers", None)
        self.small.clean, self.big.clean = cleans

    def _mark(self, surf, colour, points):
        """A small arrow or mark; in Redrawn at the screen's resolution, as the text."""
        if not self.small.clean:
            pygame.draw.polygon(surf, colour, points)
            return
        left, top = min(x for x, _ in points), min(y for _, y in points)
        self._ops.append((Shape((x - left, y - top) for x, y in points), "", left, top,
                          tuple(colour[:3]), "shape"))

    def _defer(self, font, text, x, y, colour):
        """Which text waits for the screen: the narration's big letters (a 2-pixel edge), the
        letters of the beige panels and of the menus' title bars (bold, no shadow)."""
        if font is self.big:
            style = "edge"
        elif font is self.small and tuple(colour[:3]) in (PANEL_TEXT, PANEL_LINE, BUTTON_RED,
                                                          TITLE_TEXT, TITLE_BAR, NOTE_TEXT):
            style = "bold"
        elif font.clean:
            style = "plain"
        else:
            return False
        self._ops.append((font, text, x, y, tuple(colour[:3]), style))
        return True

    def speech_font(self, px=None):
        """The letters of speech and narration: smaller than the picture's pixels at the big
        resolutions (Enhanced; letter_px), bigger on a phone, else the game's own. `px`: with
        letter pixels of so many screen pixels."""
        k = getattr(self, "hires_k", 0)
        px = px or speech_px(k)
        if not self.big.defer or px == k:
            return self.big
        fonts = self.__dict__.setdefault("_smaller", {})
        if (k, px) not in fonts:
            fonts[k, px] = SmallerFont(self.big, px, k, lambda op: self._ops.append(op))
        return fonts[k, px]

    def fitted(self, msg, widths, room):
        """(font, lines) for a line of speech, wrapped at the first of `widths` that leaves it at
        most `room` high. On a phone, whose letters are bigger, a text too long for that (all you
        had with you, found again in one cupboard) goes on in the next box: a tap turns to it
        (Message.part, Engine._dismiss)."""
        font = self.speech_font()
        if not BIGGER or not self.big.defer:
            return font, font.wrap(msg, widths[0])
        k = self.hires_k
        for px in range(speech_px(k), max(1, k // 2) - 1, -1):   # (smaller only for a word too wide)
            font = self.speech_font(px)
            if max(map(font.width, font.wrap(msg, widths[0]))) <= widths[0]:
                break
        for width in widths:
            lines = font.wrap(msg, width)
            if len(lines) * font.h <= room:
                break
        else:
            key = (font, str(msg), widths[0], room)
            if self.__dict__.get("_boxes_key") != key:
                self._boxes_key, self._boxes = key, self.boxes(font, msg, widths[0], int(room // font.h))
            lines = self._boxes[min(getattr(msg, "part", 0), len(self._boxes) - 1)]
            msg.parts = len(self._boxes)
        return font, lines

    @staticmethod
    def boxes(font, text, width, most):
        """The text in boxes of at most `most` lines, about as full as each other, each ending
        with a sentence where one ends near there, else at a comma, else between two words."""
        out, words = [], text.split()
        while words:
            left = -(-len(font.wrap(" ".join(words), width)) // most)
            if left <= 1:
                out.append(font.wrap(" ".join(words), width))
                break
            aim, best = len(words) / left, None
            for n in range(1, len(words)):
                if len(font.wrap(" ".join(words[:n]), width)) > most:
                    break
                end = words[n - 1].strip("'" + '"')[-1:] or " "
                score = abs(n - aim) / aim - (0.5 if end in ".!?" else 0.2 if end in ",;:" else 0)
                if best is None or score <= best[0]:
                    best = score, n
            out.append(font.wrap(" ".join(words[:best[1]]), width))
            words = words[best[1]:]
        return out

    def hires_text(self, font, text, colour, style, k):
        """The text at k times, the letters still blocky. bold: strokes k//4 screen pixels
        wider (at least one), the panel's dark brown deepened, no shadow; edge: the letters
        ringed by a dark edge 2k/3 screen pixels thick. Returns (surface, margin)."""
        k = getattr(font, "px", k)
        clean = font.clean
        key = (id(font), text, colour, style, k, clean is not None)
        cache = self.__dict__.setdefault("_hires", {})
        if key in cache:
            return cache[key]
        if len(cache) > 400:
            cache.clear()
        if style == "bold" and colour == PANEL_TEXT:
            colour = PANEL_TEXT_DEEP
        if clean:
            cache[key] = self._clean_text(clean.letters(text, k), colour, style, k)
            return cache[key]
        one = font.letters(text, colour)
        w, h = one.get_width() * k, one.get_height() * k
        big = pygame.transform.scale(one, (w, h))
        m = k + 4
        out = pygame.Surface((w + 2 * m, h + 2 * m), pygame.SRCALPHA)
        if style == "bold":
            for dx in range(max(1, k // 4) + 1):
                out.blit(big, (m + dx, m))
        elif style == "status":                       # its shadow: one letter pixel down and right
            out.blit(pygame.transform.scale(font.letters(text, shadow_of(colour)), (w, h)), (m + k, m + k))
            out.blit(big, (m, m))
        else:
            t = max(1, round(2 * k / 3))
            dark = pygame.transform.scale(font.letters(text, EDGE), (w, h))
            for dx in range(-t, t + 1):
                for dy in range(-t, t + 1):
                    if dx or dy:
                        out.blit(dark, (m + dx, m + dy))
            out.blit(big, (m, m))
        cache[key] = (out, m)
        return cache[key]

    @staticmethod
    def _clean_text(white, colour, style, k):
        """hires_text from the letters as clean strokes (Clean.letters): bold, edge and shadow
        as the blocky ones have them."""
        img, m = tinted(white, colour), k + 4
        out = pygame.Surface((img.get_width() + 2 * m, img.get_height() + 2 * m), pygame.SRCALPHA)
        if style == "edge":
            ringed(out, tinted(white, EDGE), (m, m), max(1, round(2 * k / 3)))
        elif style == "status":
            d = max(1, round(k * 0.6))
            out.blit(tinted(white, shadow_of(colour)), (m + d, m + d))
        for dx in range(max(1, k // 4) + 1 if style == "bold" else 1):
            out.blit(img, (m + dx, m))
        return out, m

    def draw_hires(self, window, k, ox, oy, level=1.0):
        """After the picture is on the screen at k times: the text kept back, then the pointer.
        `level` < 1 while the picture fades."""
        alpha = max(0, min(255, round(255 * level)))
        self._draw_text(window, getattr(self, "_ops", ()), k, ox, oy, alpha)
        self._finish_soft(window, k, ox, oy)
        self._draw_pointer(window, k, ox, oy, alpha)

    # The mouse moves in the screen's pixels, the game's pointer in the picture's, up to 9 times
    # as big: where in its game pixel the mouse is, so that the pointer glides (the game's window
    # sets it; what is under the pointer goes by the whole game pixels as ever).
    pointer_fine = (0, 0)

    def picture_key(self, frame, window, k, ox, oy, level):
        """What the picture just composed is made of but for the pointer, to tell whether the one
        on the window will do again; None while something plays or lies over it. The surfaces in
        it compare as objects, and stay alive in it."""
        ops = self.__dict__.get("_ops") or ()
        if (not self.soft or self._cursor_layer is None or self._fade or self._blend or self._outline or
                self._dim < 1 or level < 1 or self.__dict__.get("_row_layer") or
                any(isinstance(op[0], dict) and not (ANDROID and op[0].get("level") == 1) for op in ops) or any(len(u) > 7 for u in self._underlays)):
            return None
        return (window, k, ox, oy, frame.get_buffer().raw, tuple(self._underlays), tuple(self._shades),
                self._glow, tuple(ops))

    def move_pointer(self, window, k, ox, oy):
        """Only the pointer moved: what it covered comes back, and it goes where it is now."""
        if self._beneath:
            window.blit(*self._beneath)
        self._draw_pointer(window, k, ox, oy, 255)

    def _draw_pointer(self, window, k, ox, oy, alpha):
        layer, self._beneath = getattr(self, "_cursor_layer", None), None
        if layer is not None:
            box = layer.get_bounding_rect()
            if box.w:
                part = pygame.transform.scale(layer.subsurface(box), (box.w * k, box.h * k))
                ox, oy = (ox, oy) if self._pinned else self._finely(ox, oy, k)
                if alpha < 255:
                    part.set_alpha(alpha)
                under = pygame.Rect(ox + box.x * k, oy + box.y * k, *part.get_size()).clip(window.get_rect())
                if self.soft and under.w and under.h:   # what the pointer covers (keep_shown)
                    self._beneath = window.subsurface(under).copy(), under.topleft
                window.blit(part, (ox + box.x * k, oy + box.y * k))
        if self.__dict__.get("_pointers"):
            self._draw_pointers(window, k, ox, oy, alpha)

    def _finely(self, x, y, k):
        return x + min(k - 1, self.pointer_fine[0]), y + min(k - 1, self.pointer_fine[1])

    def _draw_text(self, window, ops, k, ox, oy, alpha):
        for font, text, x, y, colour, style in ops:
            if style == "layer":                      # a menu, smaller than the picture
                self._draw_layer(window, font, x, y, k, ox, oy, alpha, colour)
                continue
            if style == "title":
                self._draw_title(window, font, x, y, k, ox, oy, colour * alpha / 255)
                continue
            if style == "icon":
                self._draw_icon(window, font, x, y, k, ox, oy, alpha)
                continue
            if style == "spots":
                self._draw_spots(window, font["spots"], k, ox, oy, alpha * font["level"])
                continue
            if style == "bar":
                self._draw_bar(window, font["bar"], k, ox, oy, alpha)
                continue
            if style == "eye":
                self._draw_eye(window, font, k, ox, oy, alpha, bool(text))
                continue
            if style == "shape":                      # (its corners are the middles of pixels)
                size = [math.ceil((max(p[i] for p in font) + 1) * k) for i in (0, 1)]
                img, m = smooth_polygon(size, [(colour, [((x1 + 0.5) * k, (y1 + 0.5) * k) for x1, y1 in font])]), 0
            elif style == "clock":
                img, m = font.picture(colour, k), 0
            else:
                img, m = self.hires_text(font, text, colour, style, k)
            if alpha < 255:
                img = img.copy()
                img.set_alpha(alpha)
            window.blit(img, (round(ox + x * k) - m, round(oy + y * k) - m))

    # ---- for fingers: what can be used, lit up with its name (Engine.lit), and the eye ----
    REVEAL_MS, REVEAL_FADE_MS = 2600, 350
    SPOT = (255, 214, 120)

    def _show_spots(self, out, eng, mouse, now):
        """Over the finished frame, or kept for the screen where the text is."""
        busy = now is not None and eng.playing(now) or self._zoom
        lit, level = ([], 0) if busy else (eng.lit(mouse), 1.0)
        if eng.revealed and lit and now is not None:
            if eng.revealed[0] is None:
                eng.revealed[0] = now
            left = eng.revealed[0] + self.REVEAL_MS - now
            level = max(0.0, min(1.0, (now - eng.revealed[0]) / 120 + 0.2, left / self.REVEAL_FADE_MS))
            if left <= 0:
                eng.revealed, lit = None, []
        eye = None if busy else eng.eye_button()
        if self._cursor_layer is not None:
            if eye:
                self._ops.append((eye, "open" if eng.eye_open else "", 0, 0, None, "eye"))
            if lit:
                self._ops.append(({"spots": lit, "level": level}, "", 0, 0, None, "spots"))
            if eng.bar and not busy:
                self._ops.append(({"bar": eng.bar["buttons"], "level": 1}, "", 0, 0, None, "bar"))
            return
        if eye:
            self._draw_eye(out, eye, 1, 0, 0, 255, eng.eye_open)
        if lit:
            self._draw_spots(out, lit, 1, 0, 0, 255 * level)
        if eng.bar and not busy:
            self._draw_bar(out, eng.bar["buttons"], 1, 0, 0, 255)

    def _draw_spots(self, window, spots, k, ox, oy, alpha):
        from .engine import VIEW_H
        for _, (x1, y1, x2, y2), _, _ in spots:
            w, h, line = (x2 - x1) * k, (y2 - y1) * k, max(1, k // 2)
            box = pygame.Surface((w, h), pygame.SRCALPHA)
            pygame.draw.rect(box, self.SPOT + (round(alpha * 0.16),), (0, 0, w, h), border_radius=3 * k)
            for i, part in ((0, 0.35), (line, 0.9)):     # a soft edge, then the line
                pygame.draw.rect(box, self.SPOT + (round(alpha * part),), (i, i, w - 2 * i, h - 2 * i), line,
                                 border_radius=3 * k)
            window.blit(box, (ox + x1 * k, oy + y1 * k))
        taken = []
        for _, (x1, y1, x2, y2), name, _ in sorted(spots, key=lambda s: s[1][1]):
            if not name:
                continue
            img, m = self.hires_text(self.small, name, (255, 240, 200), "edge", k)
            w, h = img.get_width() - 2 * m, img.get_height() - 2 * m
            x = max(k, min(SCREEN_W * k - w - k, (x1 + x2) * k // 2 - w // 2))
            y = (y1 + y2) * k // 2 - h // 2
            if len(spots) == 1:                       # the pointer is on it: beside it, then
                y = y1 * k - h - 2 * k if y1 * k > h + 3 * k else y2 * k + 2 * k
            y = max(k, min((VIEW_H - 1) * k - h, y))
            here = pygame.Rect(x - k, y - k, w + 2 * k, h + 2 * k)
            for step in (0, 1, -1, 2, -2, 3, -3, 4, -4, 5, -5):    # not over another name
                there = here.move(0, step * (h + 2 * k))
                if there.collidelist(taken) < 0 and there.top >= 0 and there.bottom <= VIEW_H * k:
                    here = there
                    break
            taken.append(here)
            if alpha < 255:
                img = img.copy()
                img.set_alpha(round(alpha))
            window.blit(img, (ox + here.x + k - m, oy + here.y + k - m))

    def _draw_bar(self, window, buttons, k, ox, oy, alpha):
        """A tap's actions (Engine.open_bar): buttons as the panel's on a dark plate, the first,
        which a second tap on the thing does, ringed in the colour of what is lit."""
        from .engine import BAR_LETTERS
        n, m = 3, 3                                    # drawn 3 times as big, then made smooth; the plate's edge
        x0, y0 = buttons[0][2][0] - m, buttons[0][2][1] - m
        w, h = buttons[-1][2][2] + m - x0, buttons[0][2][3] + m - y0
        key = (tuple((word, r[0] - x0, r[2] - x0) for _, word, r in buttons), k)
        made = self.__dict__.setdefault("_bars", {})
        if key not in made:
            if len(made) > 40:
                made.clear()
            u = k * n
            big = pygame.Surface((w * u, h * u), pygame.SRCALPHA)
            big.fill((16, 12, 12, 0))
            pygame.draw.rect(big, (16, 12, 12, 215), big.get_rect(), border_radius=5 * u)
            for i, (_, _, (x1, y1, x2, y2)) in enumerate(buttons):
                r = pygame.Rect((x1 - x0) * u, (y1 - y0) * u, (x2 - x1) * u, (y2 - y1) * u)
                pygame.draw.rect(big, self.SPOT if i == 0 else (92, 66, 46), r, border_radius=3 * u)
                r = r.inflate(-2 * u, -2 * u)
                pygame.draw.rect(big, (112, 82, 58), r, border_radius=2 * u)                      # its lower edge
                pygame.draw.rect(big, (238, 208, 160), r.move(0, 0).inflate(-u // 2, -u).move(0, -u // 2), border_radius=2 * u)
                pygame.draw.rect(big, (203, 168, 122), r.inflate(-u, -2 * u), border_radius=2 * u)
            img = pygame.transform.smoothscale(big, (w * k, h * k))
            px = max(1, round(k * BAR_LETTERS))
            middle = self.bar_word("H", px, k).get_bounding_rect().centery   # (all on one line, whatever hangs below)
            for _, word, (x1, y1, x2, y2) in buttons:
                t = self.bar_word(word, px, k)
                box = t.get_bounding_rect()
                img.blit(t, (((x1 + x2) / 2 - x0) * k - box.centerx, ((y1 + y2) / 2 - y0) * k - middle))
            made[key] = img
        img = made[key]
        if alpha < 255:
            img = img.copy()
            img.set_alpha(alpha)
        window.blit(img, (ox + x0 * k, oy + y0 * k))

    def bar_word(self, word, px, k):
        """A button's word, in letters of `px` screen pixels a pixel: clean strokes in Redrawn."""
        ink = (44, 26, 18)
        if self.small.clean:
            return tinted(self.small.clean.letters(word, px), ink)
        t = pygame.Surface((self.small.width(word) + 2, self.small.h + 2), pygame.SRCALPHA)
        self.small.draw(t, word, 0, 0, ink)
        return pygame.transform.scale(t, (t.get_width() * px, t.get_height() * px))

    def _draw_eye(self, window, rect, k, ox, oy, alpha, kept=False):
        """The eye: a round-cornered dark plate, half seen through, with an eye on it; `kept`:
        ringed in the colour of what is lit, while a double tap keeps it so."""
        w, h = (rect[2] - rect[0]) * k, (rect[3] - rect[1]) * k
        made = self.__dict__.setdefault("_eyes", {})
        if (w, h, kept) not in made:
            n = 4                                     # drawn 4 times as big, then made smooth
            big = pygame.Surface((w * n, h * n), pygame.SRCALPHA)
            big.fill(PANEL_LIGHT + (0,))
            pygame.draw.rect(big, (16, 12, 12, 150), big.get_rect(), border_radius=h * n // 4)
            cx, cy, r = w * n // 2, h * n // 2, w * n * 11 // 20
            lid = pygame.Surface(big.get_size(), pygame.SRCALPHA)
            up, low = lid.copy(), lid.copy()           # where two circles meet
            pygame.draw.circle(up, (255, 255, 255, 255), (cx, cy + r * 3 // 5), r)
            pygame.draw.circle(low, (255, 255, 255, 255), (cx, cy - r * 3 // 5), r)
            up.blit(low, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
            white = pygame.mask.from_surface(up).to_surface(setcolor=PANEL_LIGHT + (235,), unsetcolor=(0, 0, 0, 0))
            big.blit(white, (0, 0))
            pygame.draw.circle(big, (40, 26, 22, 255), (cx, cy), h * n // 6)
            pygame.draw.circle(big, self.SPOT + (255,), (cx, cy), h * n // 6, h * n // 24)
            if kept:
                pygame.draw.rect(big, self.SPOT + (255,), big.get_rect(), h * n // 12, border_radius=h * n // 4)
            made[w, h, kept] = pygame.transform.smoothscale(big, (w, h))
        img = made[w, h, kept]
        if alpha < 255:
            img = img.copy()
            img.set_alpha(alpha)
        window.blit(img, (ox + rect[0] * k, oy + rect[1] * k))

    # ---- the port's first start: the music and the look, chosen before anything plays ----
    WELCOME_TOGGLE = "toggle"                          # a button that turns its setting on and off
    WELCOME_ROWS = (
        ("Graphics", (("Enhanced", "graphics", "enhanced", "sharper text and pictures"),
                      ("Redrawn", "graphics", "redrawn", "every picture drawn anew"),
                      ("Classic", "graphics", "classic", "the look of the original"))),
        ("Music", (("Enhanced", "music", "enhanced", "the AdLib music in stereo, fuller"),
                   ("Original", "music", "original", "the AdLib card as it sounded"),
                   ("MIDI", "music", "mt32", "the Roland MT-32 music, to a MIDI device"))),
        ("Help", (("Warnings", "warnings", WELCOME_TOGGLE, None),
                  ("Hints", "hints", WELCOME_TOGGLE, None))))
    WELCOME_ROW_Y, WELCOME_ROW_STEP = 62, 39          # the first row's buttons, and row to row
    WELCOME_START = (130, 178, 60, 14)

    def welcome_rows(self):
        """The rows of buttons: Redrawn only where its pictures are (the redrawn/ folder)."""
        from .remaster import REDRAWN_DIR, have_patches
        have = have_patches(REDRAWN_DIR)
        return [(label, [b for b in buttons if have or b[2] != "redrawn"]) for label, buttons in self.WELCOME_ROWS]

    def welcome_layout(self):
        """{(key, value): (x, y, w, h)} of the first start's buttons, and ("start", None)."""
        out = {("start", None): self.WELCOME_START}
        y = self.WELCOME_ROW_Y
        for _, buttons in self.welcome_rows():
            w = 62
            x = (SCREEN_W - len(buttons) * w - (len(buttons) - 1) * 6) // 2
            for _, key, value, _ in buttons:
                out[(key, value)] = (x, y, w, 14)
                x += w + 6
            y += self.WELCOME_ROW_STEP
        return out

    def welcome_about(self, buttons, chosen):
        """The line under a row: what its choice means."""
        if buttons[0][2] == self.WELCOME_TOGGLE:      # Help: warnings and hints, each on or off
            warn, hints = chosen.get("warnings"), chosen.get("hints")
            if warn and hints:
                return "a nudge before a fatal mistake; hints on H"
            if warn:
                return "a nudge before a fatal mistake; no hints"
            if hints:
                return "hints on H; no warnings"
            return "as in the original: you are on your own"
        about = next((a for _, k, v, a in buttons if chosen.get(k) == v), "")
        if buttons[0][1] == "graphics" and about == buttons[0][3] and not self._patches():
            about = "sharper text, a few touches of its own"   # no redraws in this copy
        return about

    def welcome_screen(self, eng, chosen, disabled, mouse):
        """The first start: Graphics, Music and Help (warnings, hints: each button on or off),
        each a row of buttons (the one chosen in red,
        a line saying what it is under them), then Start. `chosen` {key: value}; `disabled`:
        (key, value) that cannot be picked here (MIDI with no MIDI device)."""
        from .engine import CURSOR_ARROW
        self._ops, self._cursor_layer, self._pointers = [], None, []
        hires = getattr(self, "hires_k", 0) >= 2
        self._text_mode(eng, hires, chosen.get("graphics"))
        if hires:
            self._cursor_layer = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        out = pygame.Surface((SCREEN_W, SCREEN_H))
        out.fill(SAVES_BG)
        bx, by, bw, bh = 34, 20, SCREEN_W - 68, 178
        self.title_bar(out, "Welcome", bx, by - 15, bw, 16)
        pygame.draw.rect(out, PANEL, (bx, by, bw, bh))
        pygame.draw.rect(out, PANEL_EDGE, (bx, by, bw, bh), 1)
        pygame.draw.line(out, PANEL_LIGHT, (bx + 1, by + 1), (bx + bw - 2, by + 1))

        def centred(text, y, colour=PANEL_TEXT):
            self.small.draw(out, text, (SCREEN_W - self.small.width(text)) // 2, y, colour)
        centred("Choose how the game looks, sounds and helps you.", by + 5)
        centred("All of it can be changed later in the settings.", by + 14)
        boxes = self.welcome_layout()
        over = next((k for k, (x, y, w, h) in boxes.items()
                     if mouse and x <= mouse[0] < x + w and y <= mouse[1] < y + h), None)
        y = self.WELCOME_ROW_Y
        for label, buttons in self.welcome_rows():
            centred(label, y - 10, TITLE_BAR)
            for text, key, value, _ in buttons:
                x, yy, w, h = boxes[(key, value)]
                on = bool(chosen.get(key)) if value == self.WELCOME_TOGGLE else chosen.get(key) == value
                off = (key, value) in disabled
                pygame.draw.rect(out, TITLE_BAR if on else PANEL_HOT if over == (key, value) and not off
                                 else PANEL_LIGHT, (x, yy, w, h))
                pygame.draw.rect(out, BUTTON_RED if over == (key, value) and not off else PANEL_EDGE,
                                 (x, yy, w, h), 1)
                colour = TITLE_TEXT if on else PANEL_LINE if off else PANEL_TEXT
                for dx in (self._bold_steps() if on else (0,)):
                    self.small.draw(out, text, x + (w - self.small.width(text)) // 2 + dx, yy + 4, colour)
            centred(self.welcome_about(buttons, chosen), y + 17, NOTE_TEXT)
            y += self.WELCOME_ROW_STEP
        x, yy, w, h = boxes[("start", None)]
        pygame.draw.rect(out, PANEL_HOT if over == ("start", None) else PANEL_LIGHT, (x, yy, w, h))
        pygame.draw.rect(out, BUTTON_RED if over == ("start", None) else PANEL_EDGE, (x, yy, w, h), 1)
        for dx in self._bold_steps():
            self.small.draw(out, "Start", x + (w - self.small.width("Start")) // 2 + dx, yy + 4, BUTTON_RED)
        if mouse is not None:
            layer = self._cursor_layer if self._cursor_layer is not None else out
            big = None
            if self._cursor_layer is not None:
                big = self._pointer_clean(eng, CURSOR_ARROW, 0, self._point_px or letter_px(self.hires_k))
            self._point(layer, self.sprite(eng, eng.cursors, CURSOR_ARROW), mouse, mouse, big=big)
        return out

    def status_line(self, surf, text):
        """The red line in the black strip above the panel (Enhanced: with a block shadow, and
        smaller at the big resolutions, by the same steps as the speech)."""
        k = getattr(self, "hires_k", 0)
        if self.small.defer and (letter_px(k) != k or self.small.clean):
            f = SmallerFont(self.small, letter_px(k), k, None)
            y = STRIP_Y + 1 + 3.5 * (1 - f.ratio)     # the letters' 7 rows stay centred
            self._ops.append((self._status_font(f), text, (SCREEN_W - f.width(text)) / 2, y, RED, "status"))
            return
        self.small.draw(surf, text, (SCREEN_W - self.small.width(text)) // 2, STRIP_Y + 1, RED,
                        getattr(self, "_shadow", False))

    def _status_font(self, font):
        """One font object a size: the drawn texts are kept by it (hires_text)."""
        return self.__dict__.setdefault("_status_fonts", {}).setdefault((font.px, font.ratio), font)

    def notice(self, surf, title, text, where, small=False):
        """A small box in the settings menu's style: a title bar over beige rows (one for each
        line of `text`). Centred in the view, or in the top right corner. `small`: smaller at
        the big resolutions, as the menus are (letter_px)."""
        k = getattr(self, "hires_k", 0)
        small = small and k >= 2 and letter_px(k) != k
        from .engine import MENU_HEADER_H, CHOICE_ROW_H, VIEW_H
        if small or any(op[5] in ("layer", "icon") for op in self._ops):  # over a menu on a layer: one too
            layer = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
            before, self._ops = self._ops, []
            self.notice(layer, title, text, where)
            ops, self._ops = self._ops, before
            if small:
                self._put_layer(layer, ops, letter_px(k), (SCREEN_W / 2, VIEW_H / 2))
            else:
                self._put_layer(layer, ops, k, (0, 0))
            return
        lines = text.split("\n")
        w = max([self.small.width(t) for t in lines] + [self.small.width(title)]) + 24
        h = CHOICE_ROW_H * len(lines) + 4
        if where == "top right":
            x, y = SCREEN_W - w - 4, MENU_HEADER_H + 4
        else:
            x, y = (SCREEN_W - w) // 2, (VIEW_H - h + MENU_HEADER_H) // 2
        self.title_bar(surf, title, x, y - MENU_HEADER_H, w, MENU_HEADER_H + 1)
        pygame.draw.rect(surf, PANEL, (x, y, w, h))
        pygame.draw.rect(surf, PANEL_EDGE, (x, y, w, h), 1)
        pygame.draw.line(surf, PANEL_LIGHT, (x + 1, y + 1), (x + w - 2, y + 1))
        for i, t in enumerate(lines):
            self.small.draw(surf, t, x + (w - self.small.width(t)) // 2, y + 4 + i * CHOICE_ROW_H,
                            PANEL_TEXT)

    LOOK_NOTE_FADE_MS = 300

    def look_note(self, window, k, ox, oy, text, left, dot=False):
        """The look just switched to (Ctrl+G), small in the top right corner of the picture on
        the screen; `left`: ms until it goes. `dot`: beside the recording's red dot."""
        if left <= 0:
            return
        px = max(1, round(k * 0.5))                   # letters half the size of the picture's
        img, m = self.hires_text(self.small, text, (255, 240, 200), "edge", px)
        if left < self.LOOK_NOTE_FADE_MS:
            img = img.copy()
            img.set_alpha(round(255 * left / self.LOOK_NOTE_FADE_MS))
        right = ox + (SCREEN_W - (14 if dot else 4)) * k
        window.blit(img, (right - img.get_width() + m, oy + 3 * k - m))

    BETA_TITLE = "KGB beta"
    BETA_TEXT = "The copy of KGB you are using is a beta\nand only contains chapters 1 to 3."

    # What to do, and what it does: with fingers (a phone), or a mouse and keys.
    HOW_TOUCH = (("Tap", "see what you can do there; tap twice: the first"),
                 ("Hold", "every action there is, useful or not"),
                 ("Drag", "move the pointer, or scroll a list"),
                 ("The eye", "light up all you can use; tap twice: it stays"),
                 ("Back", "close a menu, or skip"))
    HOW_MOUSE = (("Left click", "do what the pointer shows (look, talk, enter)"),
                 ("Right click", "all you can do; what is useful there is lit"),
                 ("F2", "light up all you can use"),
                 ("H", "a hint, if hints are on"),
                 ("Esc", "close a menu, or skip"))
    HOW_PANEL = (("Wrench", "save, load, hints and settings"),
                 ("Boxes", "the map: the rooms you have been in"),
                 ("Figure", "what you carry; what is in hand shows here") if ANDROID else
                 ("Figure", "what you carry; take it in hand to use it"),
                 ("Hourglass", "wait: people come and go by the clock"),
                 ("Arrows", "rewind to an earlier moment"))

    def how_to_screen(self, eng):
        """The port's own page on how to play: the controls, then the buttons of the panel."""
        self._ops, self._cursor_layer, self._pointers = [], None, []   # may be the first screen
        self._text_mode(eng, getattr(self, "hires_k", 0) >= 2)
        out = pygame.Surface((SCREEN_W, SCREEN_H))
        out.fill(SAVES_BG)
        bx, by, bw, bh = 8, 20, SCREEN_W - 16, 174
        self.title_bar(out, "How to play", bx, by - 15, bw, 16)
        pygame.draw.rect(out, PANEL, (bx, by, bw, bh))
        pygame.draw.rect(out, PANEL_EDGE, (bx, by, bw, bh), 1)
        pygame.draw.line(out, PANEL_LIGHT, (bx + 1, by + 1), (bx + bw - 2, by + 1))
        y = by + 8
        for rows in (self.HOW_TOUCH if ANDROID else self.HOW_MOUSE, self.HOW_PANEL):
            for what, does in rows:
                for dx in self._bold_steps():
                    self.small.draw(out, what, bx + 8 + dx, y, TITLE_BAR)
                self.small.draw(out, does, bx + 67, y, PANEL_TEXT)
                y += 14
            y += 6
        go = "Tap to go on" if ANDROID else "Click to go on"
        for dx in self._bold_steps():
            self.small.draw(out, go, (SCREEN_W - self.small.width(go)) // 2 + dx, by + bh - 14, BUTTON_RED)
        return out

    def beta_screen(self, eng):
        """The port's own notice at each start with the beta: what it holds."""
        self._ops, self._cursor_layer, self._pointers = [], None, []   # may be the first screen
        hires = getattr(self, "hires_k", 0) >= 2
        self._text_mode(eng, hires)
        out = pygame.Surface((SCREEN_W, SCREEN_H))
        out.fill((0, 0, 0))
        self.notice(out, self.BETA_TITLE, self.BETA_TEXT, None)
        return out

    def _compose(self, eng, mouse=None, now=None):
        u = self._unzoom
        if u and now is not None and now - u["start"] < ZOOM_MS:
            out = self.zoom(eng, now - u["start"], u)    # back out of a portrait: nothing else runs
            self._finish(out, eng, mouse)
            return out
        self._unzoom = None
        eff = eng.playing(now)
        key = self._portrait_key(eng, eng.messages[0]) if eng.messages and not eff else None
        if key is None and not eff:
            key = self._still_talking(eng)            # the portrait stays for the whole talk
        if now is not None:
            if self._softly:
                if key != self._key and self._last is not None:
                    self._start_fade()
                if eff and eff.kind == "intro" and "led" not in eff.cache:
                    eff.cache["led"] = True           # a chapter ends: its last picture darkens
                    if self._last is not None:        # into the next one's opening
                        self._start_fade(LEAVE_MS)
                    self._ready_picture(eng, eff)
                self._zoom = None
                if eff and self._fade:
                    eff.start = now                   # the effect waits for the portrait to go
            elif key and key != self._key and self._last is not None:
                base = self._last.copy()
                if self.__dict__.get("_last_had_box"):    # a reply picked: the squares come in
                    room = self.rgb(eng, eng.frame())       # over the room, not the menu clicked
                    base.blit(room, (0, 0), (0, 0, SCREEN_W, VIEW_H))
                self._zoom = {"start": now, "base": base, "who": key[0], "step": -1,
                              "rm_base": self.__dict__.get("_prev_rm")}
            elif not key:
                self._zoom = None
                if self._key and self._last is not None:
                    # The portrait goes: the room comes back through the same mesh.
                    self._unzoom = {"start": now, "base": self._last.copy(), "who": self._key[0],
                                    "step": -1, "out": True, "rm_base": self.__dict__.get("_prev_rm")}
                    if eff and eff.start == now:
                        eff.start = now + ZOOM_MS     # the effect waits for it
                    self._key = key
                    out = self.zoom(eng, 0, self._unzoom)
                    self._finish(out, eng, mouse)
                    return out
            self._key = key
        if self._zoom and now - self._zoom["start"] >= ZOOM_MS:
            self._zoom = None
        if eff and eff.parts:
            self._seq, self._title_unders = None, []
            out, panel = self.sequence(eng, eff, now - eff.start)
            if self._seq and self._rm_active:          # the picture, redrawn (with its fade)
                pic, fade = self._seq
                hires = self._patches().hires(pic)
                self._frame = out
                if hires is not None:
                    self._under(pic, hires, 0, 0)
                for ref, comp, x, y in self._title_unders:   # the chapter title over it
                    self._under(ref, comp, x, y)
                if fade:
                    self._shades.append(((0, 0, SCREEN_W, SCREEN_H), (0, 0, 0, fade)))
            if not panel:                             # a full-screen picture: nothing over it
                self._last = out.copy()
                return out
            self.clock(out, eng)
            self._last = out.copy()
            return out
        whole = False
        if eff:
            self._fx_where = self._fx_spans = self._fx_scenes = self._fx_unroll = None
            smooth = self._softly and eff.kind in ROOMS
            out = self._soft_effect(eng, eff, now) if smooth else self.effect(eng, eff, now - eff.start)
            self._frame = out
            whole = eff.cache.get("height") == SCREEN_H   # the panel is part of what comes down
            if self._fx_unroll:                       # the blind coming down
                self._under_unroll(eng, *self._fx_unroll)
            elif self._fx_spans and self._rm_active:  # a wipe or a sweep: each room's redraw, as
                self._under_sweep(eng, eff)           # still, shown on its own part
            elif self._fx_where and self._rm_active:  # two rooms (or with and without someone):
                a, b = self._fx_scenes or (eff.scene, eff.to)     # each on its own part
                self._under_rooms(eng, ((a, self._fx_where[0]), (b, self._fx_where[1])))
            elif not smooth:
                for scene in (eff.scene, eff.to):     # rooms showing through the effect
                    if scene:
                        self._under_scene(eng, scene)
            if not whole:
                self._under_panel(eng)
                self._slot(out, eng)
            if eff.kind in ("in", "out", "swap"):    # someone comes or goes: you stay hidden
                self.hiding_sign(out, eng)
            if eff.kind == "take":
                self._take_rect(out, eng, eff, now - eff.start)
        elif self._zoom:
            out = self.zoom(eng, now - self._zoom["start"])
        elif eng.on_black():                          # the game is won: only the menu
            whole = True
            self._frame = out = pygame.Surface((SCREEN_W, SCREEN_H))
        else:
            # The inventory's items wait for the screen where they are drawn smaller (not
            # behind a portrait, which covers the screen).
            eng.items_later = eng.menu_ratio != 1 and eng.mode == "inventory" and not self._key and \
                not (eng.messages and self._portrait_key(eng, eng.messages[0]))
            later, buf = eng.items_later, eng.frame()
            eng.items_later = False
            out = self.rgb(eng, buf)
            self._frame = out
            if not eng.mode:
                m = eng.rewind_moment()
                self._under_scene(eng, eng.view_scene(), m.dark if m else None)
            elif eng.mode == "inventory":
                self._under_inventory(eng, out, later)
            else:
                self._under_map(eng, out)
            self._under_panel(eng)
            self.match_glow(out, eng, now)
            self.hiding_sign(out, eng)
            if self._key and not (eng.messages and self._portrait_key(eng, eng.messages[0])):
                self.portrait_screen(out, eng, self._key[0], name=self._key[2])   # replies or narration
            if eng.messages:
                self.message(out, eng, eng.messages[0])
            elif eng.rewind is not None:
                self.rewind_overlay(out, eng, mouse)
        if self._zoom:
            out.fill((0, 0, 0), (0, STRIP_Y, SCREEN_W, 9))    # the old room's name
        if not whole:
            self.clock(out, eng)
        st = eng.status(mouse) or eng.room_name(eng.view_scene()[0])
        if st and not whole:
            self.status_line(out, st)
        if not eff and not self._zoom and not eng.messages:
            self.choices(out, eng, mouse)             # the panel covers the status line
            self.found_box(out, eng, mouse=mouse)
        r = eng.button_at(*mouse) if mouse is not None and not eff and not whole else None
        if r:
            pygame.draw.rect(out, BUTTON_RED, (r[0], r[1], r[2] - r[0] + 1, r[3] - r[1] + 1), 1)
        if mouse is not None:
            self.cursor(out, eng, mouse)
        if now is not None:
            self._last = out.copy()
            self._last_had_box = bool(eng.choice_box())
        return out

    def rewind_overlay(self, out, eng, mouse):
        """Rewinding: the moment's line as it was shown, and on a moment play can go on from,
        the port's "Continue from here" button (beige, like the menus)."""
        line = eng.rewind_line()
        if line:
            self.message(out, eng, line)
        if eng.rewind_continues() and not eng.menu:
            from .engine import CONTINUE_BUTTON
            x1, y1, x2, y2 = CONTINUE_BUTTON
            w, h = x2 - x1 + 1, y2 - y1 + 1
            pygame.draw.rect(out, PANEL, (x1, y1, w, h))
            pygame.draw.rect(out, PANEL_EDGE, (x1, y1, w, h), 1)
            pygame.draw.line(out, PANEL_LIGHT, (x1 + 1, y1 + 1), (x2 - 1, y1 + 1))
            text = "Continue from here"
            self.small.draw(out, text, x1 + (w - self.small.width(text)) // 2, y1 + 3, PANEL_TEXT)

    def _slot(self, out, eng):
        """The panel's middle slot as it is now (effects draw rooms without it)."""
        from .engine import SLOT
        out.blit(self._slot_picture(eng), SLOT[:2])

    def _slot_picture(self, eng):
        from .engine import SLOT
        key = (id(eng.pack), eng.mode, tuple(eng.vm.inventory()), eng.outfit_frame(), eng.slot_item() and eng.held)
        if eng.mode:                                  # the room, small
            scene = eng.live_scene()
            key += (scene[0], tuple(sorted(scene[1].items())), eng.scene_dark(scene))
        if getattr(self, "_slot_key", None) != key:
            from .engine import SCREEN_W, VIEW_H
            buf = bytearray(eng.panel)
            room = eng.screen_for(eng.live_scene())[:SCREEN_W * VIEW_H] if eng.mode else b""
            eng._draw_slot(buf, room)
            full = self.rgb(eng, buf)
            self._slot_img = full.subsurface((SLOT[0], SLOT[1], SLOT[2] - SLOT[0], SLOT[3] - SLOT[1])).copy()
            self._slot_key = key
        return self._slot_img

    def _finish(self, out, eng, mouse):
        out.fill((0, 0, 0), (0, STRIP_Y, SCREEN_W, 9))
        self.clock(out, eng)
        st = eng.room_name(eng.live_scene()[0])
        if st:
            self.status_line(out, st)
        if mouse is not None:
            self.cursor(out, eng, mouse)
        self._last = out.copy()

    def _portrait_key(self, eng, msg):
        who = getattr(msg, "speaker", 0)
        name = eng.line_portrait(msg) if who > 0 else None
        return (who, eng.view_scene()[0], name) if name and self.portrait(name) else None

    def _still_talking(self, eng):
        """The portrait on screen while its character is still being talked to (their replies
        offered, or a line of narration or of the player's in between): the original zooms in
        once and stays (recording of the original); there is no zoom out between lines."""
        if not self._key:
            return None
        who = eng.talk_with or eng.vm.talking
        if who != self._key[0] or eng.view_scene()[0] != self._key[1]:
            return None
        if eng.messages and getattr(eng.messages[0], "speaker", 0) not in (0, None, -1, who):
            return None                               # someone else speaks, or shouts at the door
        if eng.messages or eng.vm.choices():
            return self._key
        return None

    def zoom(self, eng, t, z=None):
        """Into a portrait: the portrait screen comes in over the previous picture through a
        square growing in the middle of every 8x8 cell (MESH_AT). With z["out"], the way back:
        the room comes in the same way."""
        z = z or self._zoom
        if "target" not in z:
            kept = self._underlays, self._shades, self._frame
            ops = len(self.__dict__.get("_ops") or [])   # the target's text at screen size
                                                         # (Enhanced) is not shown in the mesh:
                                                         # it would flash for one frame only
            self._underlays, self._shades = [], []    # the target's own redraw layer
            if z.get("out"):
                q = eng._queue()
                scene = q[0].scene if q and q[0].scene else eng.view_scene()
                src = self.rgb(eng, eng.screen_for(q[0].scene) if q and q[0].scene else eng.frame())
                self._frame = src
                self._under_scene(eng, scene)
                if eng.messages and not q:
                    self.message(src, eng, eng.messages[0])
            else:
                src = self.rgb(eng, eng.frame())
                self._frame = src
                self._under_scene(eng, eng.view_scene())
                self.message(src, eng, eng.messages[0])
            z["target"] = src
            z["rm_target"] = self._rm_snapshot()
            self._underlays, self._shades, self._frame = kept
            if self.__dict__.get("_ops"):
                del self._ops[ops:]
        step = sum(1 for s in MESH_AT if t >= s) - 1
        if step != z["step"]:
            z["step"] = step
            lo, hi = 3 - step, 5 + step            # the square in the middle of each 8x8 cell
            pa, pb = pygame.PixelArray(z["base"]), pygame.PixelArray(z["target"])
            for cy in range(lo, hi):
                for cx in range(lo, hi):
                    pa[cx::8, cy:VIEW_H:8] = pb[cx::8, cy:VIEW_H:8]
            del pa, pb
        if self.__dict__.get("_rm_active"):           # each cell's redraw, old or new picture
            masks = self.__dict__.setdefault("_mesh_masks", {})
            if step not in masks:
                new = self._mesh_mask(step)
                old_ = new.copy()
                old_.invert()
                masks[step] = (old_, new)
            old_, new = masks[step]
            self._rm_use((z.get("rm_base"), old_), (z.get("rm_target"), new))
        return z["base"].copy()

    # ---- travelling to another place, the chapter's opening ----
    def picture(self, name):
        """A full-screen .SCR picture with its own palette, as RGB (cached)."""
        key = ("scr", name)
        if key not in self._portraits:
            pix, pal = self.game.load_background(name)
            s = pygame.Surface((SCREEN_W, SCREEN_H), depth=8)
            s.set_palette([tuple(c) for c in pal])
            s.get_buffer().write(bytes(pix[:SCREEN_W * SCREEN_H]).ljust(SCREEN_W * SCREEN_H, b"\0"), 0)
            self._portraits[key] = (s.convert(24), pal)
        return self._portraits[key]

    def title(self, eng, pal):
        """'KGB' (the 1992 title, see GameDir.title_bank), 'Chapter' and the digit from POLTIT.ANC, in the picture's
        palette, with their boxes (sub_16e1's table at DS 0x894; frame of the digit =
        chapter + 2, counted from 1)."""
        key = ("title", eng.chapter, id(pal))
        if key not in self._portraits:
            from .remaster import title_pieces
            out = []
            for img, x, y in title_pieces(self.game.title_bank(), eng.chapter, pal):
                shadow = img.copy()
                shadow.fill((0, 0, 0, 255), special_flags=pygame.BLEND_RGB_MULT)
                out.append((img, shadow, x, y))
            self._portraits[key] = out
        return self._portraits[key]

    def _faded(self, surf, f):
        """`surf` at brightness f (0 black .. 1), like the palette fades of the original."""
        out = surf.copy()
        if f < 1:
            dark = pygame.Surface(out.get_size(), pygame.SRCALPHA)
            dark.fill((0, 0, 0, round(255 * (1 - max(0.0, f)))))
            out.blit(dark, (0, 0))
        return out

    def sequence(self, eng, e, t):
        """(frame, panel shown) at time t of a travel or chapter-opening sequence."""
        if self._softly:
            self._arrive_softly(e, t)
        name, f, k = e.parts[-1][0], 1.0, len(e.parts) - 1
        for k, (name, ms) in enumerate(e.parts):
            if t < ms or k == len(e.parts) - 1:
                f = min(1.0, t / ms) if ms else 1.0
                break
            t -= ms
        done = [n for n, _ in e.parts[:k]]
        pic, pal = self.picture(e.picture)
        black = pygame.Surface((SCREEN_W, SCREEN_H))
        tab = self.rgb(eng, eng.panel)
        self._slot(tab, eng)
        if name == "out":
            room = self.rgb(eng, eng.screen_for(e.scene))
            self._slot(room, eng)
            level = self._level(1 - f)
            self._seq_redraws(eng, e.scene, level)
            return self._faded(room, level), True
        if name == "black":
            return black, False
        if name in ("tab_in", "tab"):
            level = self._level(f if name == "tab_in" else 1)
            self._seq_redraws(eng, None, level)
            return self._faded(tab, level), True
        if name == "arrive":                          # Enhanced: the new place, straight from black
            if "arrived" not in e.cache:              # making it takes a while: from the start,
                e.cache["arrived"], f = False, 0.0    # nothing skipped
            elif not e.cache["arrived"]:
                e.cache["arrived"], late = True, t - FRAME_MS
                e.start, f = e.start + late, FRAME_MS / ms
            room = self.rgb(eng, eng.screen_for(e.to))
            self._slot(room, eng)
            level = self._level(ease(f))
            self._seq_redraws(eng, e.to, level)
            return self._faded(room, level), True
        if name == "clock":
            out = self._clock_wipe(tab, self.rgb(eng, eng.screen_for(e.to)), f)
            self._seq_redraws(eng, None, 1)
            if self.__dict__.get("_rm_active"):       # the new room, only where revealed
                self._under_rooms(eng, ((e.to, self._clock_shown),))
            return out, True
        out = pic.copy()
        if e.kind == "intro" and "pic" in done:
            self._intro_text(eng, e, out, pal, name, f, done, t)
        level = self._level(f if name == "pic_in" else 1 - f if name == "pic_out" else 1.0)
        self._seq = (pic, 0 if level >= 1 else round(255 * (1 - max(0.0, level))))
        if level < 1:
            v = max(0.0, level)                       # the title and sentence fade with the picture
            self._ops = [op[:4] + (v if op[5] == "title" else tuple(round(c * v) for c in op[4]), op[5])
                         if op[4] is not None else op for op in self._ops]
            return self._faded(out, level), False
        return out, False

    def _seq_redraws(self, eng, scene, level):
        """The redrawn room (if any) and panel under a travel's own frames, at brightness
        `level` as _faded draws them."""
        if not self.__dict__.get("_rm_active"):
            return
        if scene:
            self._under_scene(eng, scene)
        self._under_panel(eng)
        if level < 1:
            self._shades.append(((0, 0, SCREEN_W, SCREEN_H), (0, 0, 0, round(255 * (1 - max(0.0, level))))))

    def _intro_text(self, eng, e, out, pal, name, f, done, t):
        pieces = self.title(eng, pal)
        later = eng.menu_ratio != 1                   # smaller at the big resolutions
        if later:
            if pieces:
                level = min(1.0, f * 1.25) if name == "title" else 1.0
                self._put_title(pieces, level, name != "title")
            if name == "title":
                return
            pieces = []
        if name == "title":                           # dark shadows coming up, then the title
            level = min(1.0, f * 1.25)
            for img, shadow, x, y in pieces:
                s = shadow.copy()
                s.fill((255, 255, 255, round(255 * level)), special_flags=pygame.BLEND_RGBA_MULT)
                out.blit(s, (x + 2, y + 4))
                self._title_redraw(e, out, img, x, y, level, False)
            return
        for img, shadow, x, y in pieces:
            out.blit(shadow, (x + 2, y + 4))
            out.blit(img, (x, y))
            self._title_redraw(e, out, img, x, y, 1.0, True)
        text = e.text.replace("…", "...")
        k = self.hires_k                              # (a long one in the bigger letters of a phone
        big = next((f for f in map(self.speech_font, range(speech_px(k), k // 2, -1))    # crossed the edge)
                    if f.width(text) <= SCREEN_W - 4), self.big) if BIGGER else self.speech_font()
        w = big.width(text)
        x = max(0, (SCREEN_W - w) // 2 if big is self.big else (SCREEN_W - w) / 2)
        left, right = int(max(0, x - 4)), math.ceil(min(SCREEN_W - 1, x + w + 4))
        high = 16 if big is self.big else math.ceil(10 * big.ratio) + 6   # letters 10 rows high
        y = 180 if big is self.big else 185 - 5 * big.ratio
        box = (left, 185 - high // 2, right - left + 1, high)
        level = f if name == "box" else 1.0
        dark = pygame.Surface(box[2:], pygame.SRCALPHA)
        dark.fill((0, 0, 0, round(170 * level)))
        out.blit(dark, box[:2])
        if name == "box":
            return
        n = len(text) if "type" in done else int(len(text) * e.typed(t))
        big.draw(out, text[:n], x, y, INTRO_TEXT)

    def _put_title(self, pieces, shadow, letters):
        """The chapter's title for the screen, smaller by the steps the text takes, about its
        own middle. `shadow` 0..1: how dark its shadow is yet."""
        k = self.hires_k
        px = letter_px(k)
        area = pieces[0][0].get_rect(topleft=pieces[0][2:])
        area = area.unionall([img.get_rect(topleft=(x, y)) for img, _, x, y in pieces])
        cx, cy = area.x + area.w / 2, area.y + area.h / 2
        redrawn = bool(self.__dict__.get("_rm_active"))
        cache, made = self.__dict__.setdefault("_title_big", {}), []
        for img, _, x, y in pieces:
            key = (id(img), k, redrawn)
            if key not in cache:
                big = self._patches().hires(img) if redrawn else None
                if big is None:                       # the original's pixels, kept square
                    big = pygame.transform.scale(img, (img.get_width() * 2 * k, img.get_height() * 2 * k))
                size = (round(img.get_width() * px), round(img.get_height() * px))
                big = pygame.transform.smoothscale(big.convert_alpha(), size)
                dark = big.copy()
                dark.fill((0, 0, 0, 255), special_flags=pygame.BLEND_RGBA_MULT)
                cache[key] = (big, dark, img)
            made.append(cache[key][:2] + ((x - cx) * px, (y - cy) * px))
        self._ops.append(((made, px, shadow, letters), "", cx, cy, 1.0, "title"))

    def _draw_title(self, window, part, cx, cy, k, ox, oy, level):
        made, px, shadow, letters = part
        for big, dark, x, y in made:
            at = ox + round(cx * k + x), oy + round(cy * k + y)
            dark.set_alpha(round(255 * shadow))
            window.blit(dark, (at[0] + round(2 * px), at[1] + round(4 * px)))
            if letters:
                if level < 1:
                    v = round(255 * max(0.0, level))
                    big = big.copy()
                    big.fill((v, v, v, 255), special_flags=pygame.BLEND_RGBA_MULT)
                window.blit(big, at)

    def _title_redraw(self, e, out, img, x, y, shadow, letters):
        """The remaster: a piece of the chapter title redrawn, its shadow cast by the redrawn
        letters (`shadow` 0..1), over the redrawn picture; noted for after the picture's own."""
        if not self.__dict__.get("_rm_active"):
            return
        big = self._patches().hires(img)
        if big is None:
            return
        w, h = img.get_size()
        x2, y2 = min(SCREEN_W, x + w + 2), min(SCREEN_H, y + h + 4)
        x1, y1 = max(0, x), max(0, y)
        if x2 <= x1 or y2 <= y1:
            return
        key = ("title", id(img), e.picture, round(shadow * 32), letters)
        if key not in self._rm_cache:
            pic, _ = self.picture(e.picture)
            back = self._patches().hires(pic)
            area = (x1 * 4, y1 * 4, (x2 - x1) * 4, (y2 - y1) * 4)
            comp = back.subsurface(area).copy() if back is not None else \
                pygame.transform.scale(pic.subsurface((x1, y1, x2 - x1, y2 - y1)), area[2:])
            dark = big.copy()
            dark.fill((0, 0, 0, round(255 * shadow)), special_flags=pygame.BLEND_RGBA_MULT)
            comp.blit(dark, ((x - x1) * 4 + 8, (y - y1) * 4 + 16))
            if letters:
                comp.blit(big, ((x - x1) * 4, (y - y1) * 4))
            self._rm_cache[key] = comp
        self._title_unders.append((out.subsurface((x1, y1, x2 - x1, y2 - y1)).copy(),
                                   self._rm_cache[key], x1, y1))

    def _clock_wipe(self, a, b, f):
        """Reveal b over a with a hand sweeping clockwise from 12 o'clock around (160, 74)."""
        out = a.copy()
        shown = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)   # the part revealed
        shown.fill((255, 255, 255, 255), (0, 0, SCREEN_W, VIEW_H))
        if f >= 1:
            out.blit(b, (0, 0), (0, 0, SCREEN_W, VIEW_H))
            self._clock_shown = pygame.mask.from_surface(shown)
            return out
        cx, cy, r = 160, 74, 400
        import math
        rest = [(cx, cy)] + [(cx + r * math.sin(math.radians(d)), cy - r * math.cos(math.radians(d)))
                             for d in range(int(360 * f), 361, 4)] + [(cx, cy - r)]
        top = b.copy()
        pygame.draw.polygon(top, KEY, rest)
        top.set_colorkey(KEY)
        out.blit(top, (0, 0), (0, 0, SCREEN_W, VIEW_H))
        pygame.draw.polygon(shown, (0, 0, 0, 0), rest)
        self._clock_shown = pygame.mask.from_surface(shown)
        return out

    # ---- the box of what was found (KGBPRG 0x0947, frame 0x2a0c, columns 0x2a7b) ----
    def found_box(self, surf, eng, found=None, mouse=None):
        """The box with the items' pictures; `found` draws a copy (during the take). The item
        under the pointer is outlined, as the panel buttons are."""
        from .engine import FOUND_W, FOUND_H, FOUND_Y, CHOICE_ARROW_W
        f = found or eng.found
        if not f or (found is None and not eng.found_box()):
            return
        small = eng.menu_ratio != 1
        if small:                                     # smaller at the big resolutions: a layer
            surf = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
            if mouse is not None:
                mouse = eng.found_point(*mouse)
        icons = []
        x, y, w, h = f["x"], FOUND_Y, FOUND_W + 1, FOUND_H + 1
        pygame.draw.rect(surf, PANEL, (x, y, w, h))
        pygame.draw.rect(surf, PANEL_EDGE, (x, y, w, h), 1)
        pygame.draw.line(surf, PANEL_LINE, (x + CHOICE_ARROW_W - 1, y + 1), (x + CHOICE_ARROW_W - 1, y + h - 2))
        pygame.draw.line(surf, PANEL_LINE, (x + w - CHOICE_ARROW_W - 1, y + 1), (x + w - CHOICE_ARROW_W - 1, y + h - 2))
        cy = y + h // 2
        b = eng.found_buttons() if found is None else {}
        hot = {k: r for k, r in b.items() if r and mouse is not None and
               r[0] <= mouse[0] <= r[2] and r[1] <= mouse[1] <= r[3]}
        pygame.draw.rect(surf, BUTTON_RED if "close" in hot else PANEL_EDGE,
                         (x + 3, cy - 4, 8, 8))                        # the square that closes it
        for r in hot.values():                        # the button under the pointer, outlined
            pygame.draw.rect(surf, BUTTON_RED, (r[0], r[1], r[2] - r[0] + 1, r[3] - r[1] + 1), 1)
        pics = []
        for i, (cx, cyy), _ in eng.found_spots(f):
            n = eng.vm.get((0x7E << 8) | i)
            g = eng.ob(n)
            if g:
                img = self.sprite(eng, eng.objects, n - 1)
                at = (cx - img.get_width() // 2, cyy - img.get_height() // 2)
                if small:
                    icons.append((self._icon(eng, g, letter_px(self.hires_k)),) + at)
                    continue
                surf.blit(img, at)
                pics.append((g,) + at)
        self._under_objects(eng, surf, pics)          # and their redrawn pictures
        if small:
            self._put_layer(surf, [], letter_px(self.hires_k), eng.found_centre(f), icons=icons)
        if found is None:
            hit = eng.found_at(*mouse) if mouse is not None else None
            if hit:
                x1, y1, x2, y2 = hit[1]
                pygame.draw.rect(surf, BUTTON_RED, (x1, y1, x2 - x1 + 1, y2 - y1 + 1), 1)
            b = eng.found_buttons()
            if b.get("up"):
                ax, ay = b["up"][0], b["up"][1]
                self._mark(surf, ARROW_RED, [(ax + 5, ay + 2), (ax + 1, ay + 8), (ax + 4, ay + 8), (ax + 4, ay + 12),
                                                      (ax + 7, ay + 12), (ax + 7, ay + 8), (ax + 10, ay + 8)])
            if b.get("down"):
                ax, ay = b["down"][0], b["down"][1]
                self._mark(surf, ARROW_RED, [(ax + 5, ay + 12), (ax + 1, ay + 6), (ax + 4, ay + 6), (ax + 4, ay + 2),
                                                      (ax + 7, ay + 2), (ax + 7, ay + 6), (ax + 10, ay + 6)])

    def _take_rect(self, surf, eng, e, t):
        """0x6f5d: an XOR outline from the item's box to a 2 x 2 point in the slot, centre and
        size moving in a straight line, 16 steps (step 16, the point itself, is not drawn)."""
        from .engine import TAKE_TO
        x1, y1, x2, y2 = e.box
        r = eng.menu_ratio
        if r != 1:                                    # from where the smaller box shows it
            fx, fy = eng.found_centre(e.found)
            x1, x2, y1, y2 = fx + (x1 - fx) * r, fx + (x2 - fx) * r, fy + (y1 - fy) * r, fy + (y2 - fy) * r
        k = min(15, int(16 * t / e.duration))
        if self._softly:
            k = 16 * t / e.duration
        sx, sy, sw, sh = (x1 + x2) / 2, (y1 + y2) / 2, x2 - x1 + 1, y2 - y1 + 1
        cx = sx + (TAKE_TO[0] - sx) * k / 16
        cy = sy + (TAKE_TO[1] - sy) * k / 16
        w = sw + (2 - sw) * k / 16
        h = sh + (2 - sh) * k / 16
        if self._softly:
            self._outline = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
            return
        a, b = round(cx - w / 2), round(cy - h / 2)
        c, d = round(cx + w / 2) - 1, round(cy + h / 2) - 1
        pts = [(x, y) for x in range(a, c + 1) for y in (b, d)] + \
              [(x, y) for y in range(b + 1, d) for x in (a, c)]
        for p in pts:
            if 0 <= p[0] < SCREEN_W and 0 <= p[1] < SCREEN_H:
                r, g, bl = surf.get_at(p)[:3]
                surf.set_at(p, (255 - r, 255 - g, 255 - bl))

    # ---- characters coming and going, the wipe ----
    def effect(self, eng, e, t):
        if e.kind == "take":
            out = self.rgb(eng, eng.screen_for(e.scene))
            self.found_box(out, eng, e.found)
            return out
        if e.kind == "unroll":
            # KGBMCGA 0x1d91: step k (1..149) copies the new picture's rows r = k - 1 and up
            # into the screen mirrored (screen row r - j gets row r + j) for a band of
            # min(k, 32, 150 - k) rows, the curl of a blind coming down; from step 34 the two
            # rows above the band get their own rows back. A retrace every other step.
            if "old" not in e.cache:
                old = self._last.copy() if self._last is not None else pygame.Surface((SCREEN_W, SCREEN_H))
                e.cache["old"] = old
                e.cache["old_ops"] = list(self.__dict__.get("_prev_ops") or [])
                e.cache["new"] = self.rgb(eng, eng.screen_for(e.to))
                # The port's own: over the full-screen list of saves the panel comes down with
                # the room (the original has no such screen: its panel never leaves).
                e.cache["height"] = SCREEN_H if self.__dict__.get("_from_list") else VIEW_H
                if e.cache["height"] == SCREEN_H:
                    self._whole_screen(eng, e)
            height = e.cache["height"]
            n = min(height, int(height * t / e.duration))
            rows = [None] * height                    # screen row -> row of the new picture
            for k in range(1, n + 1):
                r, left = k - 1, height + 1 - k
                band = min(k, 32, left)
                for j in range(band):
                    if 0 <= r - j < height:
                        rows[r - j] = r + j
                if left < height - 32:                # 0x75 for the view's 149 rows
                    for y in (r - band - 1, r - band):
                        if 0 <= y < height:
                            rows[y] = y
            out, new = e.cache["old"].copy(), e.cache["new"]
            if height == VIEW_H:
                out.blit(new, (0, VIEW_H), (0, VIEW_H, SCREEN_W, SCREEN_H - VIEW_H))   # the panel
            for y, src in enumerate(rows):
                if src is not None:
                    out.blit(new, (0, y), (0, src, SCREEN_W, 1))
            self._fx_rows = rows                      # (for the tests)
            # Enhanced: the old screen's text, drawn at screen size (the load screen's names
            # and buttons), stays on the old screen until the blind reaches it; else its boxes
            # stood there empty.
            for op in e.cache.get("old_ops", ()):
                if op[5] == "layer":                  # a menu or the load screen: its rows left
                    left = [y for y in range(height) if rows[y] is None]
                    starts = [y for y in left if y - 1 not in left]
                    ends = [y + 1 for y in left if y + 1 not in left]
                    self._ops.append(op[:4] + (list(zip(starts, ends)), "layer"))
                    continue
                if op[5] in ("icon", "title"):
                    continue
                top, h = int(op[3]), int(op[0].h) - 1       # the letters' height
                if top + h <= height + 1 and \
                        all(rows[y] is None for y in range(max(0, top - 1), min(height, top + h + 1))):
                    self._ops.append(op)
            if self.__dict__.get("_rm_active") or (height == SCREEN_H and getattr(self, "hires_k", 0) >= 2):
                # see _under_unroll
                e.cache.setdefault("rm_old", self.__dict__.get("_prev_rm"))
                self._fx_unroll = (e, rows)
            self._fx_where = (self._spans_mask((y, 0, SCREEN_W) for y, src in enumerate(rows) if src is None),
                              pygame.mask.Mask((SCREEN_W, SCREEN_H)))
            return out
        if e.kind == "diag":
            # The new room spreads from the top-left corner along a ragged front
            # x + 4.5 y = c (measured on a recording of the original), in 5-pixel steps.
            a, b = self._fx_pictures(eng, e)
            c = (SCREEN_W + 4.5 * VIEW_H + 12) * min(1.0, t / e.duration)
            out = a.copy()
            spans = []
            for y in range(VIEW_H):
                jag = ((y * 37) % 11) - 5             # a fixed ragged edge
                w = max(0, min(SCREEN_W, int(c - 4.5 * y + jag) // 5 * 5))
                if w > 0:
                    out.blit(b, (0, y), (0, y, w, 1))
                spans.append((y, w))
            self._fx_spans = ([(y, w, SCREEN_W - w) for y, w in spans], [(y, 0, w) for y, w in spans])
            self._fx_where = tuple(self._spans_mask(s) for s in self._fx_spans)
            return out
        if e.kind == "wipe":
            a, b = self._fx_pictures(eng, e)
            a = a.copy()
            w = min(SCREEN_W, 16 * (1 + int(t * 20 / e.duration)))
            x = 0 if e.side == 0 else SCREEN_W - w
            a.blit(b, (x, 0), (x, 0, w, VIEW_H))
            ox = w if e.side == 0 else 0
            self._fx_spans = ([(y, ox, SCREEN_W - w) for y in range(VIEW_H)],
                              [(y, x, w) for y in range(VIEW_H)])
            self._fx_where = tuple(self._spans_mask(s) for s in self._fx_spans)
            return a
        if "pixels" not in e.cache:
            room, here = e.scene
            rest = dict(here)
            rest.pop(e.who, None)
            if e.kind == "swap":                      # from the old picture to the new one
                full, empty = eng.screen_for(e.to), eng.screen_for(e.scene)
            else:
                full, empty = eng.screen_for(e.scene), eng.screen_for((room, rest), eng.scene_dark(e.scene))
            pts = [i for i in range(SCREEN_W * VIEW_H) if full[i] != empty[i]]
            random.Random(e.who).shuffle(pts)
            e.cache.update(pixels=pts, full=full, empty=empty)
            if pts:
                xs, ys = [i % SCREEN_W for i in pts], [i // SCREEN_W for i in pts]
                e.cache["box"] = (min(xs), min(ys), max(xs), max(ys))
        pts, full, box = e.cache["pixels"], e.cache["full"], e.cache.get("box")
        rect = RECT_MS if e.door and box else 0
        if e.kind == "swap":
            shown, grow = t / DISSOLVE_MS, None
        elif e.kind == "in":
            shown = 0.0 if t < rect else (t - rect) / DISSOLVE_MS
            grow = t / rect if t < rect else None
        else:
            shown = 1.0 - min(1.0, t / DISSOLVE_MS)
            grow = 1.0 - (t - DISSOLVE_MS) / rect if t >= DISSOLVE_MS and rect else None
        buf = bytearray(e.cache["empty"])
        n = int(len(pts) * max(0.0, min(1.0, shown)))
        for i in pts[:n]:
            buf[i] = full[i]
        out = self.rgb(eng, buf)
        # The redraws, each on the pixels showing its scene: the character's (and the ring
        # its redraw covers) only where it has dissolved in, the room without them elsewhere.
        # (Matched against the scene with the character everywhere, the room's redraw left
        # that ring out before the character was there: their outline showed.)
        room, here = e.scene
        rest = {c: s for c, s in here.items() if c != e.who}
        with_who, without = (e.to, e.scene) if e.kind == "swap" else \
            (e.scene, eng.like(e.scene, rest))
        m, done = e.cache.setdefault("shown_mask", [pygame.mask.Mask((SCREEN_W, SCREEN_H)), 0])
        if n < done:
            m.clear()
            done = 0
        for i in pts[done:n]:
            m.set_at((i % SCREEN_W, i // SCREEN_W))
        e.cache["shown_mask"][1] = n
        other = m.copy()
        other.invert()
        self._fx_where = (other, m)
        self._fx_scenes = (without, with_who)
        if grow is not None and box:
            dx, dy = e.door
            f = max(0.0, min(1.0, grow))
            r = [round(dx + (box[0] - dx) * f), round(dy + (box[1] - dy) * f),
                 round(dx + (box[2] - dx) * f), round(dy + (box[3] - dy) * f)]
            _invert_rect(out, *r)
        return out

    def _speech_shade(self):
        return SHADE_REDRAWN if self.small.clean else SHADE

    def _shade(self, surf, rect):
        s, shade = pygame.Surface(rect[2:], pygame.SRCALPHA), self._speech_shade()
        s.fill(shade)
        surf.blit(s, rect[:2])
        if surf is self.__dict__.get("_frame"):
            self._shades.append((tuple(rect), shade))   # the redrawn pictures get it too

    def _lines(self, surf, lines, cx, y, colour, big):
        for line in lines:
            w = big.width(line)
            big.draw(surf, line, cx - (w // 2 if big is self.big else w / 2), y, colour)
            y += big.h

    def message(self, surf, eng, msg):
        from .engine import WOUNDED
        who = getattr(msg, "speaker", 0)
        if who == 0:                                  # narration: red, around y 51
            big, lines = self.fitted(msg, (200, SCREEN_W - 32), VIEW_H - 8 - 22)
            w = math.ceil(max(big.width(l) for l in lines)) + 20
            h = math.ceil(len(lines) * big.h) + 22
            x, y = (SCREEN_W - w) // 2, max(4, 51 - h // 2)
            self._shade(surf, (x, y, w, h))
            self._lines(surf, lines, SCREEN_W // 2, y + 11, RED, big)
            return
        name = eng.line_portrait(msg) if who > 0 else None
        pic = self.portrait(name) if name else None
        if pic:                                       # portrait left, text right, dark band
            big, lines = self.fitted(msg, (200,), VIEW_H - 20 - 34)
            h = math.ceil(len(lines) * big.h) + 34       # x 105-320 from y 20 (video)
            self.portrait_screen(surf, eng, who, band=(105, 20, SCREEN_W - 105, h), name=name)
            right = 5 if self.small.clean else 0         # Redrawn: clear of the widest faces
            self._lines(surf, lines, (105 + SCREEN_W) // 2 + right, 20 + 17, WHITE, big)
            return
        # No portrait: a dark band from the speaker's side across the view (y 21-99 for one
        # line), the text a little away from them (measured on the video and screenshots).
        z = eng.speaker_zone(who) if who > 0 else None
        if z is None:
            x1, x2, cx = 38, 283, SCREEN_W // 2
        elif (z.x1 + z.x2) // 2 < SCREEN_W // 2:
            x1, x2 = max(4, z.x1 - 6), 315
            cx = (x1 + x2) // 2 + 16
        else:
            x1, x2 = 38, min(316, z.x2 + 3)
            cx = (x1 + x2) // 2 - 16
        # The text stays inside the band: wrapped to its width (a speaker standing nearer the
        # middle makes it narrower than 190), and moved in from an edge it would cross.
        big, lines = self.fitted(msg, (min(190, x2 - x1 - 2 * SPEECH_MARGIN),), VIEW_H - 8 - 40)
        half = math.ceil(max(big.width(l) for l in lines)) // 2 if lines else 0
        cx = max(x1 + SPEECH_MARGIN + half, min(x2 - SPEECH_MARGIN - half, cx))
        h = max(78, math.ceil(len(lines) * big.h) + 40)
        y = max(4, 60 - h // 2)
        here = msg.scene[1] if getattr(msg, "scene", None) else {}
        if here.get(who, 0) & WOUNDED:                # Vovlov, shot: his face stays free
            y = max(4, min(y, 90 - h))
        self._shade(surf, (x1, y, x2 - x1, h))
        self._lines(surf, lines, cx, y + (h - math.ceil(len(lines) * big.h)) // 2, WHITE, big)

    def portrait_screen(self, surf, eng, who, band=None, name=None):
        """The character's portrait over the empty room behind them (4x); with `band`, the dark
        box for their line goes in under the face, and the lips move. `name`: the portrait
        decided when the line was said (the character's data may have changed since: telling
        Golitsin's sister to sit down does); otherwise the one they have now."""
        pic = self.portrait(name or eng.portrait_file(who))
        if pic is None:
            return
        buf, (bx, by, bw, bh) = eng.portrait_backdrop(who)
        mine = self._rm_active and surf is self.__dict__.get("_frame")
        # The enlarged room is kept while it stays the same: the redraws made for it then are too.
        kept = self.__dict__.setdefault("_behind", {})
        behind = (id(eng.pack), eng.view_scene()[0], bx, by, zlib.crc32(bytes(buf)), zlib.crc32(bytes(sum(map(list, eng.pal), []))))
        if behind not in kept:
            if len(kept) > 60:
                kept.clear()
            room = self.rgb(eng, buf).subsurface((bx, by, bw, bh))
            full = pygame.Surface((SCREEN_W, VIEW_H), depth=24)
            full.blit(pygame.transform.scale(room, (bw * 4, bh * 4)), (0, 0))
            kept[behind] = [full, None]
        full = kept[behind][0]
        surf.blit(full, (0, 0))
        if mine:                                      # the redrawn room behind them, enlarged
            if kept[behind][1] is None:
                hires = self._room_hires(eng, eng.view_scene()[0])
                if hires is not None:
                    piece = hires.subsurface((bx * 4, by * 4, bw * 4, bh * 4))
                    big = pygame.transform.smoothscale(piece, (bw * 16, bh * 16))
                    kept[behind][1] = big.subsurface((0, 0, SCREEN_W * 4, VIEW_H * 4))
            if kept[behind][1] is not None:
                self._under(full, kept[behind][1], 0, 0, eng.scene_dark(eng.view_scene()))
        if band:
            self._shade(surf, band)
        face, step = pic.face, 0
        if band and self.animate and not self._fade:  # lip movement while the line is shown
            step = (pygame.time.get_ticks() // 150) % len(pic.talking)
            face = pic.talking[step]
        at = (0, VIEW_H - pic.size[1])
        under = surf.subsurface((0, 0, SCREEN_W, VIEW_H)).copy() if mine else None
        surf.blit(face, at)
        if mine:                                      # the redrawn face (each talking frame has its own)
            patches, room = self._patches(), kept[behind][1]
            own = eng.options.get("graphics") == "redrawn"
            dark, shade = eng.scene_dark(eng.view_scene()), self._speech_shade()
            if own and room is None:                  # (the Phantom's black room: as it is)
                room, dark = pygame.transform.scale(full, (SCREEN_W * 4, VIEW_H * 4)), 0

            def entry(face, copies={}):
                """(the face over what is behind it, its redraw), made once."""
                key = behind + (band, id(face), shade)
                have = kept.get(key)
                if have is None:
                    hires = patches.hires(face, room="c%d" % eng.chapter)    # (its clothes there)
                    if hires is None:
                        return None
                    w, h = face.get_size()
                    high = max(h, hires.get_height() // 4)       # (some are redrawn taller)
                    top = VIEW_H - high
                    if own and hires.get_size() == (w * 4, high * 4):
                        hires = self._own_outline(hires, copies.get(id(room), room), (0, top), band, dark)
                    else:
                        hires = hires.copy()          # (not the patches' own: see _warm)
                    ref = under.subsurface((0, top, w, high)).copy()
                    ref.blit(face, (0, high - h))
                    have = kept.setdefault(key, (ref, hires))
                return have

            now = entry(face)
            if now is not None:
                self._under(*now, 0, VIEW_H - now[0].get_height())
                talk = behind + (band, shade)
                if band and self.animate and self.__dict__.get("_talk_key") != talk:
                    self._talk_key = talk             # a new line: the mouths to come, in order
                    faces = pic.talking[step + 1:] + pic.talking[:step]
                    self._talk = [now[0], [lambda own, f=f: entry(f, own) for f in faces], False]

    def _own_outline(self, hires, room, at, band, dark):
        """A redrawn face with an outline of its own: laid on the redrawn room (darkened as there,
        with the line's band), which shows where the original's outline reaches further."""
        size, (x, y) = hires.get_size(), at
        back = pygame.Surface(size, pygame.SRCALPHA)
        back.blit(room, (-x * 4, -y * 4))
        v = self.DARK_MULT.get(dark, 255)
        back.fill((v, v, v, 255), special_flags=pygame.BLEND_RGBA_MULT)
        if band:
            bx, by, bw, bh = band
            v = 255 - self._speech_shade()[3]
            box = pygame.Rect((bx - x) * 4, (by - y) * 4, bw * 4, bh * 4).clip(back.get_rect())
            back.fill((v, v, v, 255), box, special_flags=pygame.BLEND_RGBA_MULT)
        back.blit(hires, (0, 0))
        return back

    def clock(self, surf, eng):
        """'4:04 PM' in POLH in the panel's black display (x 261-310, y 164-175): glyph 15 is the
        colon, 16-25 the digits, 13 'PM', 14 'AM'."""
        _, hour, minute, _ = eng.shown_clock()            # while rewinding: the moment's time
        # The colon blinks: shown while bit 3 of the BIOS tick count is clear (KGBPRG 0x57e7),
        # about 0.44 s on, 0.44 s off. A still (no time) shows it.
        now = getattr(self, "_clock_now", None)
        colon_at = len(str((hour + 11) % 12 + 1))
        colon = 15 if now is None or not int(now / CLOCK_TICK_MS) & 8 else None
        glyphs = [16 + int(c) for c in str((hour + 11) % 12 + 1)] + [colon] + \
                 [16 + int(c) for c in "%02d" % minute] + [None, 13 if hour >= 12 else 14]
        widths = [self.clock_font.frames[15].w + 1 if g is None and k == colon_at else
                  3 if g is None else self.clock_font.frames[g].w + 1
                  for k, g in enumerate(glyphs)]
        x = 261 + (50 - sum(widths)) // 2
        for g, w in zip(glyphs, widths):
            if g is not None:
                f = self.clock_font.frames[g]
                y = 166 + (7 - f.h if g in (13, 14) else 0)
                if self.small.clean:                  # Redrawn: as clean strokes, on the screen
                    kept = self.__dict__.setdefault("_clock_glyphs", {})
                    if g not in kept:
                        kept[g] = ClockGlyph(f)
                    self._ops.append((kept[g], "", x, y, WHITE, "clock"))
                else:
                    self.clock_font.draw_frame(surf, f, x, y, WHITE)
            x += w

    def title_bar(self, surf, text, x, y, w, h):
        """A heading: dark red bar, edged like the panel, the text in bold (drawn twice)."""
        pygame.draw.rect(surf, TITLE_BAR, (x, y, w, h))
        pygame.draw.rect(surf, PANEL_EDGE, (x, y, w, h), 1)
        pygame.draw.line(surf, TITLE_BAR_LIGHT, (x + 1, y + 1), (x + w - 2, y + 1))
        tw = self.small.width(text) + 1
        tx, ty = x + (w - tw) // 2, y + (h - 7) // 2
        for dx in self._bold_steps():                 # bold: twice at 1x, or once, sharp, at k
            self.small.draw(surf, text, tx + dx, ty, TITLE_TEXT)

    def _bold_steps(self):
        return (0,) if self.small.defer else (0, 1)

    def choices(self, surf, eng, mouse):
        """The reply panel, or the port's own menus. At the big resolutions (Enhanced) they are
        smaller, by the same steps as the speech (letter_px): drawn on a layer of their own."""
        if mouse:
            mouse = eng.menu_point(*mouse)
        if eng.menu_ratio == 1 or not eng.menu_centre():
            self._choices(surf, eng, mouse)
            return
        layer = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        before, self._ops = self._ops, []
        try:
            self._choices(layer, eng, mouse)
        finally:
            text, self._ops = self._ops, before
        self._put_layer(layer, text, round(self.hires_k * eng.menu_ratio), eng.menu_centre())

    def _icon(self, eng, frame, px):
        """An object's picture for the screen, px screen pixels a pixel: the redrawn one when
        there is one (and they are on)."""
        redrawn = bool(self.__dict__.get("_rm_active"))
        key = (id(frame), id(eng.pal), px, redrawn)
        cache = self.__dict__.setdefault("_icons", {})
        if key not in cache:
            from .remaster import frame_surface
            tile = frame_surface(frame, eng.pal)
            big = self._patches().hires(tile) if redrawn and tile is not None else None
            size = (frame.w * px, frame.h * px)
            img = None if tile is None else pygame.transform.smoothscale(big.convert_alpha(), size) \
                if big is not None else pygame.transform.scale(tile, size)
            cache[key] = (img, frame)                 # (the frame kept: the key is its id)
        return cache[key][0]

    def _put_icons(self, eng, pics):
        """The inventory's items, each smaller about its own middle."""
        # (on a phone they keep their size: opening the square over them made all of them jump)
        px = self.hires_k if BIGGER else round(self.hires_k * eng.menu_ratio)
        for f, x, y in pics:
            img = self._icon(eng, f, px)
            if img is not None:
                self._ops.append((img, "", x + f.w / 2, y + f.h / 2, None, "icon"))

    def _draw_icon(self, window, img, x, y, k, ox, oy, alpha):
        w, h = img.get_size()
        at = pygame.Rect(ox + round(x * k - w / 2), oy + round(y * k - h / 2), w, h)
        shades = [(pygame.Rect(ox + r[0] * k, oy + r[1] * k, r[2] * k, r[3] * k).clip(at), c[3])
                  for r, c in self._shades]
        shades = [(r.move(-at.x, -at.y), a) for r, a in shades if r.w and r.h]
        if shades or alpha < 255:
            img = img.copy()
            for r, a in shades:                       # under a line's dark box
                v = 255 - a
                img.fill((v, v, v, 255), r, special_flags=pygame.BLEND_RGBA_MULT)
            img.set_alpha(alpha)
        window.blit(img, at)

    def _put_layer(self, layer, text, px, centre, at=None, icons=()):
        """Keep `layer` and its text for the screen, at px screen pixels a pixel, its point
        `centre` on the picture's point `at` (the same one unless given)."""
        self._ops.append(({"layer": layer, "text": text, "px": px, "centre": centre, "icons": icons}, "",
                          *(at or centre), None, "layer"))

    # Making a menu or the list of saves at the screen's size takes long (40 ms and more), and
    # from one frame to the next mostly only the pointer moves: the last ones made are kept.
    LAYERS_KEPT = 4

    @staticmethod
    def _layer_key(part):
        layer = part["layer"]
        return (part["px"], layer.get_size(), tuple(part["text"]), tuple(part["icons"]),
                layer.get_buffer().raw)

    def _kept_layer(self, part):
        part["key"] = self._layer_key(part)
        return next((image for key, image in self.__dict__.get("_layers", ()) if key == part["key"]), None)

    def _keep_layer(self, part):
        kept = self.__dict__.setdefault("_layers", [])
        kept.insert(0, (part.pop("key"), part["image"]))
        del kept[self.LAYERS_KEPT:]

    def _draw_layer(self, window, part, x, y, k, ox, oy, alpha, spans=None):
        """`spans`: only these rows of the picture, [(first, after the last)]."""
        px, (cx, cy) = part["px"], part["centre"]
        if "image" not in part:                       # once: a loaded game rolls down over it
            part["image"] = self._kept_layer(part)
        if part["image"] is None:
            box = part["layer"].get_bounding_rect()
            img = pygame.transform.scale(part["layer"].subsurface(box), (box.w * px, box.h * px))
            for icon, x1, y1 in part["icons"]:        # its objects' pictures
                img.blit(icon, ((x1 - box.x) * px, (y1 - box.y) * px))
            self._draw_text(img, part["text"], px, -box.x * px, -box.y * px, 255)
            part["image"] = img, box
            self._keep_layer(part)
        img, box = part["image"]
        if not box.w:
            return
        img.set_alpha(alpha if alpha < 255 else None)     # (blending a whole screen takes long)
        spot = ox + round(x * k - cx * px) + box.x * px, oy + round(y * k - cy * px) + box.y * px
        if spans is None:
            window.blit(img, spot)
            return
        before = window.get_clip()
        for a, b in spans:
            window.set_clip(pygame.Rect(ox, oy + a * k, SCREEN_W * k, (b - a) * k).clip(before))
            window.blit(img, spot)
        window.set_clip(before)

    def _choices(self, surf, eng, mouse):
        from .engine import CHOICE_ROW_H
        box = eng.choice_box()
        if not box:
            return
        x, y, w, h, header, rows = box
        if header:                                    # the port's menus: a title bar on top
            from .engine import MENU_HEADER_H
            self.title_bar(surf, header, x, y - MENU_HEADER_H, w, MENU_HEADER_H + 1)
        pygame.draw.rect(surf, PANEL, (x, y, w, h))
        pygame.draw.rect(surf, PANEL_EDGE, (x, y, w, h), 1)
        hot = eng.choice_at(*mouse) if mouse else None
        for e, line, kids, (rx, ry, rw, rh) in rows:
            # each row a raised strip: light top/left, dark bottom/right (recording of the original)
            pygame.draw.line(surf, PANEL_LIGHT, (rx, ry + 1), (rx + rw - 1, ry + 1))
            pygame.draw.line(surf, PANEL_LIGHT, (rx, ry + 1), (rx, ry + rh - 2))
            pygame.draw.line(surf, PANEL_LINE, (rx, ry + rh - 1), (rx + rw - 1, ry + rh - 1))
            pygame.draw.line(surf, PANEL_LINE, (rx + rw - 1, ry + 1), (rx + rw - 1, ry + rh - 1))
            colour = BUTTON_RED if hot and e is not None and hot[0] == e else PANEL_TEXT
            if "\t" in line:                          # a setting: its name left, its value right
                key, value = line.split("\t", 1)
                ty = ry + 2
                self.small.draw(surf, key, rx + 6, ty, colour)
                vw = self.small.width(value) + (8 if kids else 0)
                self.small.draw(surf, value, rx + rw - 6 - vw, ty, colour)
                if kids:
                    ax = rx + rw - 10
                    self._mark(surf, colour, [(ax, ty), (ax, ty + 6), (ax + 3, ty + 3)])
                continue
            if line.startswith("\x01"):               # the value in use: a mark before it
                line = line[1:]
                tw = self.small.width(line)
                mx, my = rx + (rw - tw) // 2 - 9, ry + 5
                self._mark(surf, colour, [(mx, my - 3), (mx + 3, my), (mx, my + 3), (mx - 3, my)])
            parts = line.split("\n")                  # a long reply wraps inside its one bar
            for k, part in enumerate(parts):
                mark = kids and k == len(parts) - 1
                tw = self.small.width(part) + (8 if mark else 0)
                tx = rx + (rw - tw) // 2
                ty = ry + 2 + k * CHOICE_ROW_H
                self.small.draw(surf, part, tx, ty, colour)   # the reply under the pointer: red
                if mark:                              # the submenu mark
                    ax = tx + tw - 4
                    self._mark(surf, colour, [(ax, ty), (ax, ty + 6), (ax + 3, ty + 3)])
        from .engine import CHOICE_ARROW_W
        pygame.draw.line(surf, PANEL_LINE, (x + w - CHOICE_ARROW_W - 1, y + 1),
                         (x + w - CHOICE_ARROW_W - 1, y + h - 2))
        pygame.draw.line(surf, PANEL_LINE, (x + CHOICE_ARROW_W - 1, y + 1), (x + CHOICE_ARROW_W - 1, y + h - 2))
        left = eng.choice_back()
        cy = y + h // 2
        over = _over(mouse, left[0]) if left else False
        mark = BUTTON_RED if over else PANEL_EDGE
        if left and left[1]:                          # the way back to the parent menu
            self._mark(surf, mark, [(x + 3, cy), (x + 10, cy - 7), (x + 10, cy + 7)])
        elif left:                                    # top level: the square that closes it
            pygame.draw.rect(surf, mark, (x + 3, cy - 4, 8, 8))
        if over:
            pygame.draw.rect(surf, BUTTON_RED, left[0], 1)
        up, down = eng.choice_arrows()
        for rect, pts in ((up, lambda ax, ay: [(ax + 5, ay + 2), (ax + 1, ay + 8), (ax + 4, ay + 8), (ax + 4, ay + 12), (ax + 7, ay + 12), (ax + 7, ay + 8), (ax + 10, ay + 8)]),
                          (down, lambda ax, ay: [(ax + 5, ay + 12), (ax + 1, ay + 6), (ax + 4, ay + 6), (ax + 4, ay + 2), (ax + 7, ay + 2), (ax + 7, ay + 6), (ax + 10, ay + 6)])):
            if rect:
                self._mark(surf, ARROW_RED, pts(rect[0] + 1, rect[1]))
                if _over(mouse, rect):
                    pygame.draw.rect(surf, BUTTON_RED, rect, 1)

    def sprite(self, eng, bank, idx, shift=0):
        """A sprite-bank frame as an RGBA surface; `shift` moves its colours up the palette."""
        key = (id(bank), idx, shift)
        if key not in self._cursor:
            f = bank[idx]
            s = pygame.Surface((f.w, f.h), pygame.SRCALPHA)
            for y in range(f.h):
                for x in range(f.w):
                    c = f.pixels[y * f.stride + x] if f.pixels else 0
                    if c:
                        s.set_at((x, y), eng.pal[(c + shift) & 0xFF])
            self._cursor[key] = s
        return self._cursor[key]

    def _square_lit(self, img, verbs, px=1):
        """The buttons of the right-click square that do something to what it was opened over; the
        others go dim (Engine.square_lit)."""
        from .engine import SMART, SQUARE_BUTTONS
        for verb, (x1, x2, y1, y2) in enumerate(SQUARE_BUTTONS):
            box = pygame.Rect((x1 + 1) * px, (y1 + 1) * px, (x2 - x1 - 1) * px, (y2 - y1 - 1) * px)
            box = box.clip(img.get_rect())
            if verb in verbs:
                img.fill((34, 24, 0), box, pygame.BLEND_RGB_ADD)
                pygame.draw.rect(img, self.SPOT, box, max(1, px * 3 // 4))
            elif verb != SMART:
                img.fill((150, 146, 146), box, pygame.BLEND_RGB_MULT)

    def _pointer_clean(self, eng, idx, shift, px, over=None, lit=()):
        """Redrawn: the pointer's word, the arrow or the action square in clean strokes and
        lines, or None. `over`: the square's button under the pointer."""
        from .engine import CURSOR_ARROW, SMALL_SQUARE_BUTTONS, SMALL_SQUARE_FRAME, SQUARE_BUTTONS, SQUARE_FRAME
        square = idx in (SQUARE_FRAME, SMALL_SQUARE_FRAME)
        if not self.small.clean or not (square or idx <= CURSOR_ARROW):
            return None
        kept = self.__dict__.setdefault("_pointers_clean", {})
        old = self.sprite(eng, eng.cursors, idx, shift)
        key = (id(old), px, over, lit)
        if key in kept:
            return kept[key][0]
        if over:                                       # the square, and the button's red edge
            img = self._pointer_clean(eng, idx, shift, px, lit=lit).copy()
            pygame.draw.rect(img, BUTTON_RED, (over[0] * px, over[1] * px, (over[2] + 1) * px, (over[3] + 1) * px), px)
            kept[key] = (img, old)
            return img
        if lit:
            img = self._pointer_clean(eng, idx, shift, px).copy()
            self._square_lit(img, lit, px)
            kept[key] = (img, old)
            return img
        if len(kept) > 200:
            kept.clear()
        w, h = old.get_size()
        tones = {}
        for y in range(h):
            for x in range(w):
                c = tuple(old.get_at((x, y)))
                if c[3]:
                    tones[c[:3]] = tones.get(c[:3], 0) + 1
        dark = min(tones, key=sum)
        if idx == CURSOR_ARROW:
            light = max(tones, key=lambda c: (tones[c] > 8) * sum(c))
            shape = [(0.2, 0.2), (0.2, 10.4), (2.6, 8.3), (4.2, 11.8), (6.3, 10.8), (4.8, 7.5), (8.2, 7.5)]
            cx, cy = 2.9, 6.6
            inner = [(cx + (x - cx) * 0.68, cy + (y - cy) * 0.74) for x, y in shape]
            img = smooth_polygon((math.ceil(8.6 * px), math.ceil(12.2 * px)),
                                 [(c, [(x * px, y * px) for x, y in p]) for c, p in ((dark, shape), (light, inner))])
        elif not square:
            light = max(tones, key=lambda c: (tones[c] > 8) * sum(c))
            word = strokes([[tuple(old.get_at((x, y)))[:3] == light for x in range(w)] for y in range(h)], px)
            img = pygame.Surface(word.get_size(), pygame.SRCALPHA)
            ringed(img, tinted(word, dark), (0, 0), max(1, round(2 * px / 3)))
            img.blit(tinted(word, light), (0, 0))
        else:
            base = max(tones, key=lambda c: tones[c] * (sum(c) > 300))
            mix = lambda a, b, v: tuple(round(p * (1 - v) + q * v) for p, q in zip(a, b))
            light, low, ink = mix(base, (255, 240, 205), 0.6), mix(base, dark, 0.35), mix(base, dark, 0.85)
            small = idx == SMALL_SQUARE_FRAME
            img = pygame.Surface((w * px, h * px))
            img.fill(dark)
            f = eng.cursors[idx]
            for x1, x2, y1, y2 in SMALL_SQUARE_BUTTONS if small else SQUARE_BUTTONS:
                r = pygame.Rect((x1 + 1) * px, (y1 + 1) * px, min(x2, w - 1) * px - (x1 + 1) * px, min(y2, h - 1) * px - (y1 + 1) * px)
                for a, b, d in ((light, low, 0), (low, light, 2 * px)):   # raised, and its face sunk
                    q = r.inflate(-2 * d, -2 * d)
                    t = max(1, px // 2)
                    pygame.draw.rect(img, b, q)
                    pygame.draw.polygon(img, a, [q.topleft, (q.right - 1, q.top), (q.right - 1 - t, q.top + t),
                                                 (q.left + t, q.top + t), (q.left + t, q.bottom - 1 - t), (q.left, q.bottom - 1)])
                    pygame.draw.rect(img, base, q.inflate(-2 * t, -2 * t))
                # Its word: the pixels darker than the button's own lines (those are 0x48 and up).
                # Where a word crosses such a line it is 0x48 there itself, on the light lines
                # (the last row and column inside, and the row above them).
                word = [[f.pixels[y * f.stride + x] < 0x48 or
                         f.pixels[y * f.stride + x] == 0x48 and x > x1 + 4 and y > y1 + 4
                         for x in range(x1 + 3, x2 - 1)] for y in range(y1 + 3, y2 - 1)]
                img.blit(tinted(strokes(word, px), ink), ((x1 + 3) * px, (y1 + 3) * px))
        kept[key] = (img, old)                         # (the frame kept: the key is its id)
        return img

    def cursor(self, surf, eng, mouse):
        """The pointer: a verb word, an item, or the arrow (Engine.pointer). With text drawn at
        screen resolution, on a layer of its own that goes over that text."""
        if getattr(self, "_cursor_layer", None) is not None:
            surf = self._cursor_layer
        self._point_px = self._pointer_px(eng) if self._cursor_layer is not None else None
        self._pinned = bool(eng.square)               # its middle stays where it was opened
        if eng.square:
            img, (sx, sy) = self.sprite(eng, eng.cursors, eng.square_frame()).copy(), eng.square
            lit = eng.square_lit if not eng.square_item and not eng.mode else ()
            if lit:
                self._square_lit(img, lit)
            r = eng.square_button_at(*eng.square_point(*mouse))   # the button under the pointer (recording of the original)
            if r:
                pygame.draw.rect(img, BUTTON_RED, (r[0] - sx, r[1] - sy, r[2] - r[0] + 1, r[3] - r[1] + 1), 1)
            big = None
            if self._cursor_layer is not None:
                big = self._pointer_clean(eng, eng.square_frame(), 0, self._pointer_px(eng),
                                          r and (r[0] - sx, r[1] - sy, r[2] - r[0], r[3] - r[1]), lit)
            self._point(surf, img, (sx, sy), eng.square_centre(), moves=False, big=big)
            if eng.square_item:                       # (a finger has no word to choose with)
                return
        if eng.bar:                                   # (nor its word over the bar)
            return
        if mouse[1] >= VIEW_H and eng.slot_item():    # (nor an arrow, on the item in the slot)
            return
        eye = eng.eye_button()
        if ANDROID and (eng.messages or eye and eye[0] <= mouse[0] < eye[2] and eye[1] <= mouse[1] < eye[3]):
            return                                    # (nor its word over the text being read, or the eye)
        bank, idx, shift, centred = eng.pointer(mouse)
        img = self.sprite(eng, bank, idx, shift)
        x, y = mouse
        if centred:
            x, y = x - img.get_width() // 2, y - img.get_height() // 2
        big = None
        if bank is eng.objects and self._cursor_layer is not None and self.__dict__.get("_rm_active"):
            big = self._icon(eng, bank[idx], self._pointer_px(eng))   # the item in hand, redrawn
        elif bank is eng.cursors and self._cursor_layer is not None:
            big = self._pointer_clean(eng, idx, shift, self._pointer_px(eng))
        self._point(surf, img, (x, y), mouse, big=big)

    _pinned, _point_px = False, None

    def _pointer_px(self, eng):
        k = self.hires_k
        return round(k * eng.menu_ratio) if eng.square else speech_px(k)

    def _point(self, surf, img, at, anchor, moves=True, big=None):
        """A piece of the pointer at `at`; at the big resolutions it is kept for the screen, drawn
        smaller about `anchor`, by the same steps as the text (letter_px). `moves`: with the
        mouse, in the screen's pixels. `big`: the piece as the screen gets it (a redrawn item)."""
        k = getattr(self, "hires_k", 0)
        if self._cursor_layer is None or (self._point_px or letter_px(k)) == k and big is None:
            surf.blit(img, at)
        else:
            self._pointers.append((img, at, anchor, moves, big))

    def _draw_pointers(self, window, k, ox, oy, alpha):
        px, parts = self._point_px or letter_px(k), []
        for img, (x, y), (ax, ay), moves, big in self._pointers:
            if big is None:
                big = pygame.transform.scale(img, (img.get_width() * px, img.get_height() * px))
            elif alpha < 255:
                big = big.copy()                      # (kept for the next frame)
            if alpha < 255:
                big.set_alpha(alpha)
            left, top = self._finely(ox, oy, k) if moves else (ox, oy)
            parts.append((big, (left + round(ax * k + (x - ax) * px), top + round(ay * k + (y - ay) * px))))
        under = parts[0][0].get_rect(topleft=parts[0][1])
        under = under.unionall([big.get_rect(topleft=at) for big, at in parts]).clip(window.get_rect())
        if self.soft and under.w and under.h:         # what they cover (keep_shown)
            self._beneath = window.subsurface(under).copy(), under.topleft
        for big, at in parts:
            window.blit(big, at)
