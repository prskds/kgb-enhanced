"""The opening, as the floppy release plays it (KGB.BAT, then KGBPRG, build/kgbdisk.asm), from
the player's own files:

0. LOGO.HNM, Cryo's logo, as LOGO.EXE plays it before the game starts (kgb/hnm.py); every
   release ships it;
1. LOGOV.SCR (the Virgin Games logo), held 400 ticks (loc_17c0);
2. KGB.SEK, the 1992 title: the star unfolds behind "KGB" (PSM.SQX overlay, kgb/sek.py;
   6 ticks a frame, the table at DS 0x6a6);
3. the first tune starts, BUROKRAT (sub_1f32, the table at DS 0x63c), and the title stays
   400 ticks;
4. the credits, GENEA.SQX in the POLCG.SQX font (sub_1fc1, sub_784e), over the finished title:
   each page blends in over it in 5 steps and is drawn solid, held 500 ticks (or `# P n`),
   blends back out to the title in 5 steps, then the title alone 50 ticks (see _Credits).
   The port's own: after the last page the credits start over, and go on (with the music)
   until a click or a key; a copy without credits holds its last picture.

Ticks are the game's timer: PIT divisor 0x1745, 200.3 a second. A click or a key fades the part
on screen out quickly and goes on with the next one, as the original's logo wait does (sub_53ab
ends on input, then the picture fades); Esc skips the rest. A release without a file skips that
part (the beta has no credits)."""

import math

import pygame

from . import ANDROID
from .cryo import decompress_a
from .display import ringed, tinted
from .pac import parse_bank
from .remaster import Redrawn

TICK_MS = 5957 * 1000 / 1193182
LOGO_TICKS = 400
SEK_FRAME_TICKS = 6
HOLD_TICKS = 400
PAGE_TICKS = 500
FADE_STEP_TICKS = 6
BLACK_TICKS = 50                       # after a page: the title alone
FADE_LEVELS = (10, 8, 6, 4, 2)         # sub_784e: dx from 10 down by 2
FADE_STEPS = len(FADE_LEVELS)
SHADOW = 2                             # the port's drop shadow under the credits, pixels
# Conspiracy's POLCG.SQX is the same font with other colour numbers, made for its own video's
# palette (its credits follow INTRO.BGF). Glyph by glyph, pixel by pixel, each of its colours
# sits where the floppy font has one colour of the title's palette (outline 254, a gradient
# 242 pale yellow ... 143 orange); over the title the port draws them with those.
CONSPIRACY_FONT = {25: 254, 196: 143, 220: 177, 232: 187, 245: 209, 252: 224, 255: 242}
TITLE_TUNE = "BUROKRAT"
SKIP_FADE_MS = 250                     # a click: the picture fades out this fast (a choice)
CRYO_END_MS = 700                      # LOGO.EXE's last picture until the game took over (a guess)


LOGO_COLOURS = 0xA0                    # LOGO.HNM: the rings' colours below, the logo's from here
RINGS_ONLY = bytes(i if i < LOGO_COLOURS else 0 for i in range(256))


def ms(ticks):
    return ticks * TICK_MS


def credit_pages(text):
    """The pages of GENEA.SQX: [(lines [(x, y, text)], ticks)]."""
    return [(lines, ticks) for lines, ticks, _ in cast_pages(text)]


def cast_pages(text):
    """GENEA.SQX, GENEZ.SQX: `# x y text` lines (x 0 = centred), `#` ends a page, `# P n` ends one
    held n ticks, `# T n` shows portrait n beside the next one (closing credits), `# X` stops; ';'
    lines are comments. [(lines [(x, y, text)], ticks, portrait or 0)]."""
    pages, lines, who = [], [], 0
    for raw in text.splitlines():
        s = raw.strip()
        if not s.startswith("#"):
            continue
        parts = s[1:].strip().split(None, 2)
        if not parts or parts[0].upper() == "P":
            if lines:
                pages.append((lines, int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else PAGE_TICKS, who))
                lines, who = [], 0
        elif parts[0].upper() == "X":
            break
        elif parts[0].upper() == "T":
            who = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
        elif len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
            lines.append((int(parts[0]), int(parts[1]), parts[2] if len(parts) > 2 else ""))
    if lines:
        pages.append((lines, PAGE_TICKS, who))
    return pages


def credit_font(game):
    """The credits' letters, POLCG.SQX, in the title's colours."""
    font = parse_bank(decompress_a(game.read("POLCG.SQX"), 2)[0])
    used = {c for gl in font if gl and gl.pixels for c in gl.pixels if c}
    if used <= set(CONSPIRACY_FONT):
        for gl in font:
            if gl and gl.pixels:
                gl.pixels = bytes(CONSPIRACY_FONT.get(c, c) for c in gl.pixels)
    return font


class Opening:
    def __init__(self, game, display, landing=None):
        """`landing`: how long the title takes to come together, ms (Redrawn: see Landing)."""
        self.game = game
        self.parts = []                     # (kind, start ms, length ms, payload)
        self.sections = []                  # where each part a click skips begins, ms
        self._shot = (None, None)
        t = 0.0

        def add(kind, ticks, payload=None, length=None):
            nonlocal t
            n = ms(ticks) if length is None else length
            self.parts.append((kind, t, n, payload))
            t += n

        if game.has("LOGO.HNM"):
            from . import hnm
            self.sections.append(t)
            shots = hnm.decode(game.read("LOGO.HNM"))
            for pixels, pal, n in shots:
                add("hnm", 0, (pixels, pal), n)
            pixels, pal, _ = shots[-1]
            add("hnm", 0, (bytes(p if p >= LOGO_COLOURS else 0 for p in pixels), pal), CRYO_END_MS)  # 0xa51
        if game.has("LOGOV.SCR"):
            self.sections.append(t)
            add("logo", LOGO_TICKS, display.picture("LOGOV")[0])
        self.title = None
        if game.has("KGB.SEK"):
            self.sections.append(t)
            pal, frames, imgs = title_frames(game)
            self.pal = pal
            self.landing_at = t
            for img in imgs[:-1]:
                add("frame", SEK_FRAME_TICKS, img, landing and landing / (len(imgs) - 1))
            self.title = imgs[-1]
            self.music_at = t
            add("frame", HOLD_TICKS, imgs[-1])
        else:
            self.music_at = t
        self.loop_from = None                         # where the credits start (they repeat)
        if game.has("GENEA.SQX") and game.has("POLCG.SQX") and game.has("KGB.SEK"):
            self.loop_from = t
            font = credit_font(game)
            text = decompress_a(game.read("GENEA.SQX"), 2)[0].decode("latin1")
            # The credits belong to the title: a click in either ends the opening.
            self.credits = _Credits(frames[-1], game.read("KGB.SEK")[:0x300], pal)
            for p, (lines, hold) in enumerate(credit_pages(text)):
                self.credits.add(self._page(lines, font))
                for k in range(FADE_STEPS):                       # in: blends 10, 8 ... 2
                    add("credit", FADE_STEP_TICKS, (p, k))
                add("credit", hold, (p, FADE_STEPS))              # the page, solid
                for k in range(FADE_STEPS):                       # out: back to the title
                    add("credit", FADE_STEP_TICKS, (p, FADE_STEPS + 1 + k))
                add("frame", BLACK_TICKS, self.title)             # the title alone
        self.length = t

    @staticmethod
    def _page(lines, font):
        """The letters of a page: {screen offset: colour} (sub_784e: x 0 = centred). Each letter
        moves the pen one pixel less than its width (@0x7922: width - 1, and the dec di after
        each letter @0x794d), and the line is centred on that (@0x7928, sar @0x792d)."""
        page = {}
        for x, y, text in lines:
            glyphs = [font[ord(c) - 32] if 0 <= ord(c) - 32 < len(font) else None for c in text]
            steps = [g.w - 1 if g else 5 for g in glyphs]
            cx = (x or 160) - sum(steps) // 2
            for g, step in zip(glyphs, steps):
                if g and g.pixels:
                    for yy in range(g.h):
                        for xx in range(g.w):
                            c = g.pixels[yy * g.stride + xx]
                            if c and 0 <= cx + xx < 320 and 0 <= y + yy < 200:
                                page[(y + yy) * 320 + cx + xx] = c
                cx += step
        return page

    def next_section(self, t):
        """Where the part after the one on screen at t ms begins; None after the last."""
        return next((s for s in self.sections if s > t), None)

    def part(self, t):
        """(kind, start, length, payload, t) of what is on screen at t ms. It never ends by
        itself: past the end the credits start over (or the last picture stays); None only for
        an opening with nothing in it."""
        if t >= self.length and self.parts:
            if self.loop_from is not None and self.length > self.loop_from:
                t = self.loop_from + (t - self.loop_from) % (self.length - self.loop_from)
            else:
                t = self.parts[-1][1]
        return next((p + (t,) for p in self.parts if p[1] <= t < p[1] + p[2]), None)

    def frame(self, t):
        """The original's picture at t ms (see part); None: nothing to show."""
        part = self.part(t)
        if part:
            kind, _, _, img, _ = part
            if kind == "hnm":
                if self._shot[0] is not img:
                    self._shot = (img, _indexed(*img))
                return self._shot[1]
            if kind == "credit":
                return self.credits.shot(*img)
            return img
        return None


class _Credits:
    """The credits over the finished title, as the video driver draws them (floppy KGBMCGA
    0x204c, 0x219c, called by sub_784e). Fading in, each pass blends every letter pixel with
    the colour on screen, (screen x (L - 1) + letter) / L for L = 10, 8, 6, 4, 2 in 6-bit RGB,
    taking the nearest palette colour; then L = 0 draws the letters as they are. Fading out
    blends the screen the same way towards the title saved before, then puts the title back."""

    def __init__(self, title, pal6, pal):
        self.title = bytes(title)
        self.six = [tuple(pal6[3 * k:3 * k + 3]) for k in range(256)]
        self.pal = pal
        self.pages = []
        self.letters = []
        self._near = {}
        self._cache = (None, None)

    def add(self, letters):
        """A page: its letters, and (the port's own, for reading over the gold "KGB") a shadow
        SHADOW pixels down and right of them: the title there at a quarter of its brightness
        (the driver's half-brightness table twice). It fades in and out with the letters."""
        from .pac import shade_tables
        half = shade_tables(self.pal)[3]
        page = dict(letters)
        for o in letters:
            x, y = o % 320, o // 320
            for dy in range(SHADOW + 1):
                for dx in range(SHADOW + 1):
                    if (dx or dy) and x + dx < 320 and y + dy < 200:
                        s = o + dy * 320 + dx
                        if s not in letters:
                            page[s] = half[half[self.title[s]]]
        self.letters.append(letters)
        self.pages.append(page)

    def layer(self, p):
        """The page's letters (their own colours) and shadow, on nothing: for Sharp."""
        s = pygame.Surface((320, 200), pygame.SRCALPHA)
        letters = self.letters[p]
        for o in self.pages[p]:
            s.set_at((o % 320, o // 320), tuple(self.pal[letters[o]]) + (255,) if o in letters
                     else (0, 0, 0, 191))
        return s

    def _nearest(self, rgb):
        if rgb not in self._near:
            best, at = 0x100, 0
            for i, (r, g, b) in enumerate(self.six):
                d = abs(r - rgb[0]) + abs(g - rgb[1]) + abs(b - rgb[2])
                if d <= best:
                    best, at = d, i
                    if not d:
                        break
            self._near[rgb] = at
        return self._near[rgb]

    def _blend(self, under, over, level):
        if under == over:
            return under
        a, b = self.six[under], self.six[over]
        return self._nearest(tuple((a[k] * (level - 1) + b[k]) // level for k in range(3)))

    def _steps(self, p):
        """The page's pictures: FADE_STEPS blends in, the page, FADE_STEPS blends out, then
        the title. Each is {offset: colour} over the title."""
        page = self.pages[p]
        screen = {o: self.title[o] for o in page}
        out = []
        for level in FADE_LEVELS:
            screen = {o: self._blend(screen[o], c, level) for o, c in page.items()}
            out.append(screen)
        out.append(dict(page))
        screen = dict(page)
        for level in FADE_LEVELS:
            screen = {o: self._blend(screen[o], self.title[o], level) for o in page}
            out.append(screen)
        return out

    def shot(self, p, k):
        key = (p, k)
        if self._cache[0] != key:
            steps = self._steps(p) if not self._cache[0] or self._cache[0][0] != p \
                else self._cache_steps
            self._cache_steps = steps
            buf = bytearray(self.title)
            for o, c in steps[k].items():
                buf[o] = c
            s = pygame.image.frombuffer(bytes(buf), (320, 200), "P")
            s.set_palette(self.pal)
            self._cache = (key, s.convert(24) if pygame.display.get_surface() else s)
        return self._cache[1]


LANDING_MS = 1000                      # Redrawn: the title comes together this long
LANDING_STEP = 1000 / 60
PHONE_LANDING = .625, 1000 / 30        # on a phone: how large while it moves, and the step


def lands(patches):
    """Whether these pictures have the title's parts, for Landing."""
    return isinstance(patches, Redrawn) and any(k.endswith("@star") for k in patches.keys)


def _between(values, u):
    """A row of values (numbers or tuples) at u, between two of them."""
    i = max(0, min(len(values) - 2, int(u)))
    f = max(0.0, min(1.0, u - i))
    a, b = values[i], values[i + 1]
    if isinstance(a, tuple):
        return tuple(p + (q - p) * f for p, q in zip(a, b))
    return a + (b - a) * f


class Landing:
    """The port's own (Redrawn): the title's star unfolds and "KGB" comes down on it in one smooth
    movement. The original has ten pictures for all of it, the letters in the last three. The parts
    are patches of the last of them ("<fingerprint>@star" ...); each moves as in the ten, the
    letters slowing down to where they stay. Made at 1280x800, each moment once."""
    SIZE = (1280, 800)
    # In the ten pictures (320x200): the star's size; the hammer and sickle, where and how large;
    # how far the sword shows; the letters' shadow on the wall (left, right, top, bottom).
    STAR = (.05, .21, .38, .54, .705, .85, .96, 1, 1, 1)
    HAMMER = ((166, 45, .75), (167, 45, .85), (167, 45, .86), (167, 44, .87), (167, 43, .92),
              (167.5, 41, .96), (168, 40, .98), (169, 38, .99), (170, 36, 1), (170.5, 35.1, 1))
    SWORD = (0, 0, 0, .6, .8, .92, 1, 1, 1, 1)
    SHADOW = ((0, 253, 89, 175), (0, 253, 89, 175), (0, 247, 90, 174), (0, 240, 91, 173),
              (3, 234, 93, 171), (10, 225, 95, 169), (20, 217, 97, 166), (34, 212, 101, 163),
              (36, 208, 104, 160), (36, 208, 104, 160))
    CENTRE, EMBLEM = (175.9, 78.3), (170.5, 35.1)     # the star's and the emblem's own middle
    FROM, NEAR = (430, -700), 1.5                     # where the letters come from; how much larger

    def __init__(self, title, patches):
        self.z, self.step = PHONE_LANDING if ANDROID else (1, LANDING_STEP)
        self.steps = round(LANDING_MS / self.step)
        self.made = {}
        self.parts, self.dark = {}, {}
        for name in ("wall", "star", "sword", "hammer", "letters"):
            big = self._sized(patches.hires(title, room=name))
            if name == "wall":
                self.wall = big.convert(24)
                continue
            box = big.get_bounding_rect()
            piece = big.subsurface(box).copy()
            shade = piece.copy()
            shade.fill((0, 0, 0, 255), special_flags=pygame.BLEND_RGBA_MULT)
            self.parts[name], self.dark[name] = (piece, box), shade
        self.end = self._sized(patches.hires(title)).convert(24)

    def _sized(self, img):
        return img if self.z == 1 else pygame.transform.smoothscale(img, [round(n * self.z) for n in self.SIZE])

    def _lay(self, out, name, size, own, at, fall, dark, level=1.0):
        """A part `size` as large, its point `own` at `at` (pixels of the picture made), over its
        shadow, `fall` (of 1280x800) away."""
        piece, box = self.parts[name]
        shade = self.dark[name]
        if size != 1:
            to = max(1, round(box.w * size)), max(1, round(box.h * size))
            piece = pygame.transform.smoothscale(piece, to)
            shade = pygame.transform.smoothscale(shade, to)
        x, y = round(at[0] + (box.x - own[0]) * size), round(at[1] + (box.y - own[1]) * size)
        shade.set_alpha(round(255 * dark * level))
        out.blit(shade, (x + round(fall[0] * self.z), y + round(fall[1] * self.z)))
        if level < 1:
            piece = piece.copy()
            piece.set_alpha(round(255 * level))
        out.blit(piece, (x, y))

    def at(self, ms):
        """The title `ms` after it began to come together."""
        i = max(0, min(self.steps, round(ms / self.step)))
        if i not in self.made:
            self.made[i] = self._make(i / self.steps)
        return self.made[i]

    def _make(self, t):
        out = self.wall.copy()
        f = min(1.0, t / 0.62)                        # the star, first
        u = 9 * f * f * (3 - 2 * f)
        v = max(0.0, (t - 0.36) / 0.64)               # then the letters, slowing down
        far = (1 - v) ** 3
        px = 4 * self.z                               # a pixel of 320x200
        x1, x2, y1, y2 = (px * n for n in _between(self.SHADOW, u))
        shade = pygame.transform.smoothscale(self.dark["letters"], (round(x2 - x1), round(y2 - y1)))
        shade.set_alpha(224)
        out.blit(shade, (x1, y1))
        size = _between(self.STAR, u)
        q = max(size, .25)
        c, e = tuple(px * n for n in self.CENTRE), tuple(px * n for n in self.EMBLEM)
        self._lay(out, "star", size, c, (px * (168 + 7.9 * size), px * (85 - 6.7 * size)), (-13 * q, 15 * q), .8)
        level = _between(self.SWORD, u)
        if level:
            self._lay(out, "sword", 1, (0, 0), (0, 0), (-5, 8), .45, level)
        x, y, size = _between(self.HAMMER, u)
        self._lay(out, "hammer", size, e, (px * x, px * y), (-5, 6), .6)
        if v:
            mid = self.parts["letters"][1].center
            self._lay(out, "letters", 1 + self.NEAR * far, mid,
                      (mid[0] + self.FROM[0] * far * self.z, mid[1] + self.FROM[1] * far * self.z),
                      (-8 - 60 * far, 13 + 90 * far), .35)
        if t > 0.86:                                  # into the finished picture
            end = self.end.copy()
            end.set_alpha(round(255 * min(1.0, (t - 0.86) / 0.12)))
            out.blit(end, (0, 0))
        return out


class Sharp:
    """The opening for Enhanced graphics, at k times: the redrawn logos and title (`patches`,
    None: the original pictures), the rings before Cryo's logo without steps, and the credits
    in the game's own letters, smaller at the big resolutions (as the rest of the text: letter
    pixels of `px` screen pixels), fading in and out smoothly. For Redrawn (`clean`) the same
    letters have clean outlines."""

    def __init__(self, opening, k, px, patches=None):
        self.o, self.k, self.px, self.patches = opening, k, px, patches
        self.size = (320 * k, 200 * k)
        self.clean = isinstance(patches, Redrawn)
        self._shapes = {}                             # a letter's pixels -> it with clean outlines
        self._big = {}                                # id of a picture -> it at k times
        self._landing = None                          # the title coming together (Redrawn)
        self._lands = lands(patches) and opening.title is not None
        self._logos = {}                              # a shot's pixels -> its logo, where
        self._page = (None, None, None)               # the page's letters, where, over the title
        self._last = (None, None)

    def _at_size(self, img):
        if id(img) not in self._big:
            hi = self.patches.take(img) if self.patches else None
            big = pygame.transform.smoothscale(hi, self.size) if hi is not None else \
                pygame.transform.scale(img, self.size)
            self._big[id(img)] = big.convert() if pygame.display.get_surface() else big
        return self._big[id(img)]

    def _logo(self, pixels, pal):
        """The logo of a shot, at k times, and its corner; None while there is only the rings."""
        if pixels not in self._logos:
            img = _logo_only(pixels, pal)
            box = pygame.mask.from_threshold(img, (0, 0, 0), (1, 1, 1))
            box.invert()
            rects = box.get_bounding_rects()
            got = None
            if rects:
                k = self.k
                r = rects[0].unionall(rects[1:]).inflate(4, 4).clip(img.get_rect())
                got = (self._at_size(img).subsurface((r.x * k, r.y * k, r.w * k, r.h * k)).copy(),
                       (r.x * k, r.y * k))
                self._big.pop(id(img))
            self._logos[pixels] = got
        return self._logos[pixels]

    def prepare(self):
        """Makes the pictures before they are needed, one at each step: first the logos (True
        while there are more), then the title's (False)."""
        for kind, _, _, img in self.o.parts:
            if kind == "hnm" and img[0] not in self._logos:
                self._logo(*img)
                yield True
            elif kind in ("logo", "frame") and id(img) not in self._big:
                if kind == "frame" and self._lands and img is not self.o.title:
                    continue
                self._at_size(img)
                yield kind == "logo"
        if self._lands:
            land = self._land()
            yield False
            for i in range(land.steps + 1):
                land.at(i * land.step)
                yield False

    def _land(self):
        if self._landing is None:
            self._landing = Landing(self.o.title, self.patches)
        return self._landing

    def frame(self, t):
        """The picture at t ms, at k times; None: nothing to show (Opening.frame)."""
        part = self.o.part(t)
        if part is None:
            return None
        kind, start, length, img, t = part
        if kind == "hnm":
            return self._shot(*img)
        if kind == "credit":
            self._landing = None                      # (it comes once; its pictures are large)
            return self._credits(img[0], img[1], (t - start) / length if length else 1.0)
        if kind == "frame" and self._lands and img is not self.o.title:
            return pygame.transform.smoothscale(self._land().at(t - self.o.landing_at), self.size)
        return self._at_size(img)

    def _shot(self, pixels, pal):
        if self._last[0] is not pal:
            if self.patches is None:
                s = _indexed(pixels, pal)
                out = pygame.transform.scale(s, self.size)
            else:
                rings = _indexed(pixels.translate(RINGS_ONLY), pal)
                out = pygame.transform.smoothscale(pygame.transform.smoothscale(rings, (160, 100)), self.size)
                logo = self._logo(pixels, pal)
                if logo:
                    out.blit(logo[0], logo[1], special_flags=pygame.BLEND_RGB_MAX)
            self._last = (pal, out)
        return self._last[1]

    def _credits(self, p, step, f):
        title = self._at_size(self.o.title)
        if self._page[0] != p:
            k, px = self.k, self.px
            one = self.o.credits.layer(p)
            box = one.get_bounding_rect()
            if self.clean:
                box = box.inflate(4, 4).clip(one.get_rect())
                layer = clean_letters(self.o.credits.letters[p], self.o.credits.pal, box, px, self._shapes)
            else:
                layer = pygame.transform.scale(one.subsurface(box), (box.w * px, box.h * px))
            cy = box.y + box.h / 2                    # smaller about the page's middle
            at = (round(160 * k + (box.x - 160) * px), round(cy * k - box.h * px / 2))
            full = title.copy()
            full.blit(layer, at)
            self._page = (p, (layer, at), full)
        if step == FADE_STEPS:
            return self._page[2]
        level = (step + f) / FADE_STEPS if step < FADE_STEPS else 1 - (step - FADE_STEPS - 1 + f) / FADE_STEPS
        (layer, at), out = self._page[1], title.copy()
        layer.set_alpha(round(255 * max(0.0, min(1.0, level))))
        out.blit(layer, at)
        layer.set_alpha(255)
        return out


class Backdrop:
    """The port's own, behind the closing credits (Enhanced, Redrawn): the pictures of the chapters
    and of the travels, darkened, each going slowly over into the next. It keeps its own time: a
    click takes the text to the next page, not the picture."""
    PICTURES = ("PLACROUG", "MOSC128", "MOSCOU1", "TRAIN", "LENIN128", "MERPETER", "TABANG")
    LEVEL = 0.36                                      # the brightest snow stays well below the letters
    FADE_MS, STEPS = 4000, 90

    def __init__(self, display, k, patches, stay):
        self.display, self.k, self.patches, self.stay = display, k, patches, stay
        self.names = [n for n in self.PICTURES if display.game.has(n + ".SCR")]
        self.at, self.since, self.next = -1, None, None    # the picture shown (-1: black), since when
        self.now, self._mix = None, None

    def make_ready(self):
        """The next picture, made while nothing on the screen moves."""
        if self.next is None and self.names:
            pic, _ = self.display.picture(self.names[(self.at + 1) % len(self.names)])
            hi = self.patches.hires(pic) if self.patches else None
            size = (320 * self.k, 200 * self.k)
            img = pygame.transform.smoothscale((hi or pic).convert(24), size)
            v = round(255 * self.LEVEL)
            img.fill((v, v, v), special_flags=pygame.BLEND_RGB_MULT)
            self.next = img.convert()

    def moving(self, now):
        return self.since is not None and now >= self.since

    def frame(self, now):
        """The picture at `now` (ms on any clock), None for black."""
        if self.since is None or now < self.since or not self.names:
            return self.now
        self.make_ready()
        step = int((now - self.since) * self.STEPS / self.FADE_MS)
        if step >= self.STEPS:
            self.now, self.next, self._mix = self.next, None, None
            self.at, self.since = self.at + 1, now + self.stay
            return self.now
        if self._mix is None or self._mix[0] != step:
            out = self._mix[1] if self._mix else self.next.copy()
            if self.now is None:
                out.fill((0, 0, 0))
            else:
                out.blit(self.now, (0, 0))
            self.next.set_alpha(round(255 * step / self.STEPS))
            out.blit(self.next, (0, 0))
            self.next.set_alpha(None)
            self._mix = step, out
        return self._mix[1]


class Ending:
    """The closing credits, GENEZ.SQX in the POLCG.SQX font, once the game is won (KGBPRG @0x3fa9,
    sub_7850): on black, each page 5 steps in, held, 5 steps out, then black for 50 ticks. The cast
    has its portraits: `# T n` is the n-th of `names`, the chapters' lists one after the other.
    With k > 1 (Enhanced, Redrawn) they stand on the bottom of the screen, and fade evenly, over
    pictures of the game (Backdrop), which come up after the first page."""
    DOWN, TEXT_DOWN = 51, 25                          # portraits and text, lower than there
    FADE_MS = 350

    def __init__(self, game, display, names, k=1, px=1, patches=None):
        self.game, self.display, self.names = game, display, names
        self.k, self.px, self.patches = k, px, patches
        self.pages, self.length = [], 0.0             # (start ms, held ms, lines, portrait's file)
        self._made, self._coming, self._shapes = (None, None), (None, None), {}
        if not all(game.has(n) for n in ("GENEZ.SQX", "POLCG.SQX", "KGB.SEK")):
            return
        self.font = credit_font(game)
        self.pal = title_frames(game)[0]
        self.fade = self.FADE_MS if k > 1 else ms(FADE_STEPS * FADE_STEP_TICKS)
        for lines, ticks, who in cast_pages(decompress_a(game.read("GENEZ.SQX"), 2)[0].decode("latin1")):
            self.pages.append((self.length, ms(ticks), lines, names[who - 1] if 0 < who <= len(names) else None))
            self.length += 2 * self.fade + ms(ticks) + ms(BLACK_TICKS)
        self.back = None
        if k > 1 and len(self.pages) > 1:
            stay = (self.length - self.pages[1][0]) / len(Backdrop.PICTURES) - Backdrop.FADE_MS
            self.back = Backdrop(display, k, patches, max(4000, stay))

    def next_page(self, t):
        """When the page after the one at t ms begins; the end after the last."""
        return next((p[0] for p in self.pages if p[0] > t), self.length)

    def frame(self, t, now=None, left=1.0):
        """The picture at t ms, at k times. `now`: the time for what is behind the text (as t if
        it is not given); `left`: how much of the page is left as a click takes it away."""
        n = max((i for i, p in enumerate(self.pages) if p[0] <= t), default=0)
        start, held = self.pages[n][:2]
        t -= start
        level = t / self.fade if t < self.fade else 1 - (t - self.fade - held) / self.fade
        level = max(0.0, min(1.0, level))
        if self.k == 1:                               # in steps, as there
            level = math.ceil(level * FADE_STEPS) / FADE_STEPS
        if self._made[0] != n:
            self._made = self._coming if self._coming[0] == n else (n, self._page(*self.pages[n][2:]))
        page = self._made[1]
        if self.k == 1:
            level *= left
            return page if level == 1 else _dim(page, level)
        now, back = t + start if now is None else now, None
        if self.back:
            if n and self.back.since is None:
                self.back.since = now
            if level == left == 1 and not self.back.moving(now):    # nothing moves: what comes next is made
                if self.back.next is None:
                    self.back.make_ready()
                elif self._coming[0] != n + 1 < len(self.pages):
                    self._coming = n + 1, self._page(*self.pages[n + 1][2:])
            back = self.back.frame(now)
        out = pygame.Surface((320 * self.k, 200 * self.k)) if back is None else back.copy()
        if n == len(self.pages) - 1:                  # with the last page all goes out
            if t > self.fade and level < 1:
                out = _dim(out, level)
            if left < 1:
                out = _dim(out, left)
        layer, at = page
        layer.set_alpha(round(255 * level * left))
        out.blit(layer, at)
        return out

    def _page(self, lines, name):
        k, px = self.k, self.px
        out = pygame.Surface((320 * k, 200 * k), depth=24) if k == 1 else \
            pygame.Surface((320 * k, 200 * k), pygame.SRCALPHA)
        pic = self.display.portrait(name) if name else None
        if pic is not None:
            hi = self.patches.hires(pic.face, room="c4") if self.patches else None
            w, h = pic.face.get_size()
            if hi is not None:
                h = hi.get_height() // 4              # (some are redrawn taller)
            face = pygame.transform.scale(pic.face, (w * k, h * k)) if hi is None else \
                pygame.transform.smoothscale(hi, (w * k, h * k))
            out.blit(face, (pic.left * k, (149 + (self.DOWN if k > 1 else 0) - h) * k))
        letters = Opening._page(lines, self.font)
        one = pygame.Surface((320, 200), pygame.SRCALPHA)
        for o, c in letters.items():
            one.set_at((o % 320, o // 320), tuple(self.pal[c]) + (255,))
        box = one.get_bounding_rect()
        if isinstance(self.patches, Redrawn):
            box = box.inflate(4, 4).clip(one.get_rect())
            layer = clean_letters(letters, self.pal, box, px, self._shapes)
        else:
            layer = pygame.transform.scale(one.subsurface(box), (box.w * px, box.h * px))
        x, y = box.x + box.w / 2, box.y + box.h / 2 + (self.TEXT_DOWN if k > 1 else 0)
        out.blit(layer, (round(x * k - layer.get_width() / 2), round(y * k - layer.get_height() / 2)))
        if k == 1:
            return out
        box = out.get_bounding_rect()                 # (only what there is: it is laid on in every frame)
        return out.subsurface(box).copy(), box.topleft


# ---- the port's own: the credits' letters with clean outlines (Redrawn) ----
FACE = 315                             # a letter's face: red + green + blue above this; the rest is its edge
FACE_TOP, FACE_FOOT = (255, 240, 200), (238, 170, 98)    # a line's gold, from its top to its foot
FACE_EDGE = (30, 10, 6)
CORNER = math.radians(58)              # a sharper turn of an outline stays a corner


def _outline(cells):
    """The borders of a set of cells (x, y), each a ring of corner points, the inside on the right."""
    ways = {}
    for x, y in cells:
        for free, a, b in (((x, y - 1), (x, y), (x + 1, y)), ((x + 1, y), (x + 1, y), (x + 1, y + 1)),
                           ((x, y + 1), (x + 1, y + 1), (x, y + 1)), ((x - 1, y), (x, y + 1), (x, y))):
            if free not in cells:
                ways.setdefault(a, []).append(b)
    rings = []
    while ways:
        first = p = next(iter(ways))
        ring, d = [], None
        while True:
            to = ways[p]
            n = to[0] if len(to) == 1 or d is None else \
                max(to, key=lambda q: d[1] * (q[0] - p[0]) - d[0] * (q[1] - p[1]))   # stay with the letter
            to.remove(n)
            if not to:
                del ways[p]
            ring.append(p)
            d, p = (n[0] - p[0], n[1] - p[1]), n
            if p == first:
                break
        rings.append(ring)
    return rings


def _soften(points, sigma, closed):
    """The points along a line, each the weighted mean of its neighbours (Gaussian)."""
    r, n = max(1, math.ceil(3 * sigma)), len(points)
    w = [math.exp(-0.5 * (i / sigma) ** 2) for i in range(-r, r + 1)]
    total = sum(w)
    if closed:
        at = lambda i: points[i % n]
    else:                                              # past an end: the line turned about it
        def at(i):
            if i < 0:
                a, b = points[0], points[min(-i, n - 1)]
            elif i >= n:
                a, b = points[-1], points[max(0, 2 * n - 2 - i)]
            else:
                return points[i]
            return 2 * a[0] - b[0], 2 * a[1] - b[1]
    out = []
    for i in range(n):
        q = [at(i + j) for j in range(-r, r + 1)]
        out.append((sum(a * b[0] for a, b in zip(w, q)) / total, sum(a * b[1] for a, b in zip(w, q)) / total))
    return out


def _smooth_ring(ring, sigma=4.0, reach=4):
    """A border without its steps: its corners stay, what lies between them is evened out."""
    n = len(ring)
    mid = [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(ring, ring[1:] + ring[:1])]
    if n < 14:
        return mid
    soft, turn = _soften(mid, 1.0, True), []
    for i in range(n):
        a, b, c = soft[i - reach], soft[i], soft[(i + reach) % n]
        u, v = (b[0] - a[0], b[1] - a[1]), (c[0] - b[0], c[1] - b[1])
        turn.append(abs(math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1])))
    corners = []
    for i in range(n):
        if turn[i] > CORNER and turn[i] == max(turn[(i + j) % n] for j in range(-3, 4)) and \
                (not corners or i - corners[-1] > 2):
            corners.append(i)
    if not corners:
        return _soften(mid, sigma, True)
    out = []
    for i, j in zip(corners, corners[1:] + corners[:1]):
        line = [mid[q % n] for q in range(i, j + (n if j <= i else 0) + 1)]
        for end, c in ((0, i), (-1, j)):
            q = ring[(c + 1) % n]
            line[end] = ((q[0] + soft[c][0]) / 2, (q[1] + soft[c][1]) / 2)
        out += _soften(line, min(sigma, len(line) / 5), False)[:-1]
    return out


def _clean_shape(cells, px):
    """Joined pixels {(x, y)} (from 0, 0) as a white picture on clear, px screen pixels each, with
    a pixel of room round it."""
    fine = {(3 * x + i, 3 * y + j) for x, y in cells for i in range(3) for j in range(3)}
    for x, y in cells:                                 # pixels that touch at a corner: joined there
        for d in (1, -1):
            if (x + d, y + 1) in cells and (x + d, y) not in cells and (x, y + 1) not in cells:
                a = 3 * x + (3 if d > 0 else -1)
                fine |= {(a, 3 * y + 2), (a - d, 3 * y + 3)}
    n = 4                                              # drawn this much bigger, then brought down
    z = px * n / 3
    w, h = max(x for x, _ in cells) + 3, max(y for _, y in cells) + 3
    s = pygame.Surface((w * px * n, h * px * n), pygame.SRCALPHA)
    s.fill((255, 255, 255, 0))
    rings = [[((x + 3) * z, (y + 3) * z) for x, y in _smooth_ring(r)] for r in _outline(fine)]
    area = lambda r: sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(r, r[1:] + r[:1]))
    for r in sorted(rings, key=area, reverse=True):    # the letter, then what is open in it
        if len(r) > 2:
            pygame.draw.polygon(s, (255, 255, 255, 255 if area(r) > 0 else 0), r)
    return pygame.transform.smoothscale(s, (w * px, h * px))


def clean_letters(letters, pal, box, px, kept):
    """A page of the credits ({offset: colour}) at px screen pixels a pixel, only `box` of it: the
    letters' faces with clean outlines in gold, a dark edge and a soft shadow. `kept`: shapes made
    before."""
    face = {(o % 320, o // 320) for o, c in letters.items() if sum(pal[c][:3]) > FACE}
    size = (box.w * px, box.h * px)
    white = pygame.Surface(size, pygame.SRCALPHA)
    white.fill((255, 255, 255, 0))
    left = set(face)
    while left:                                        # one joined shape after the other
        todo, shape = [left.pop()], set()
        while todo:
            x, y = todo.pop()
            shape.add((x, y))
            for q in ((x + i, y + j) for i in (-1, 0, 1) for j in (-1, 0, 1)):
                if q in left:
                    left.remove(q)
                    todo.append(q)
        x0, y0 = min(x for x, _ in shape), min(y for _, y in shape)
        key = frozenset((x - x0, y - y0) for x, y in shape)
        if key not in kept:
            kept[key] = _clean_shape(key, px)
        white.blit(kept[key], ((x0 - 1 - box.x) * px, (y0 - 1 - box.y) * px))
    gold, rows = pygame.Surface(size, pygame.SRCALPHA), sorted({o // 320 for o in letters})
    gold.fill((*FACE_FOOT, 255))
    while rows:                                        # each line of text: its gold from top to foot
        n = next((i for i in range(1, len(rows)) if rows[i] > rows[i - 1] + 1), len(rows))
        top, high = (rows[0] - box.y) * px, n * px
        for y in range(high):
            f = y / high
            gold.fill([round(a + (b - a) * f) for a, b in zip(FACE_TOP, FACE_FOOT)] + [255], (0, top + y, size[0], 1))
        rows = rows[n:]
    dark = tinted(white, FACE_EDGE)
    edge = pygame.Surface(size, pygame.SRCALPHA)
    edge.fill((*FACE_EDGE, 0))
    ringed(edge, dark, (0, 0), max(1, round(0.62 * px)))
    small = (max(1, size[0] // max(2, px)), max(1, size[1] // max(2, px)))
    shadow = pygame.transform.smoothscale(pygame.transform.smoothscale(edge, small), size)
    shadow.fill((255, 255, 255, 190), special_flags=pygame.BLEND_RGBA_MULT)
    out = pygame.Surface(size, pygame.SRCALPHA)
    out.fill((*FACE_EDGE, 0))
    out.blit(shadow, (px, px))
    out.blit(edge, (0, 0))
    gold.blit(white, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    out.blit(gold, (0, 0))
    return out


def _indexed(pixels, pal):
    s = pygame.image.frombuffer(pixels, (320, 200), "P")
    s.set_palette(pal)
    return s.convert(24)


def _logo_only(pixels, pal):
    """A shot of LOGO.HNM without the rings: black but for the logo's own colours."""
    black = [(0, 0, 0)] * LOGO_COLOURS + [tuple(c) for c in pal[LOGO_COLOURS:]]
    return _indexed(pixels, black)


def cryo_logos(game):
    """Cryo's logo at each step of its building up, on black."""
    if not game.has("LOGO.HNM"):
        return []
    from . import hnm
    seen, out = set(), []
    for pixels, pal, _ in hnm.decode(game.read("LOGO.HNM")):
        if pixels not in seen and max(pixels) >= LOGO_COLOURS:
            seen.add(pixels)
            out.append(_logo_only(pixels, pal))
    return out


def title_frames(game):
    """KGB.SEK's palette, its frames' pixels, and its frames as pictures."""
    if not game.has("KGB.SEK"):
        return None, [], []
    from . import sek
    pal, frames = sek.decode(game.read("KGB.SEK"))
    return pal, frames, [_indexed(f, pal) for f in frames]


def _black():
    s = pygame.Surface((320, 200))
    s.fill((0, 0, 0))
    return s


def _dim(img, level):
    s = img.copy()
    v = int(255 * level)
    s.fill((v, v, v), special_flags=pygame.BLEND_RGB_MULT)
    return s
