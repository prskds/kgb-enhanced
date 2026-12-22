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

import pygame

from .cryo import decompress_a
from .pac import parse_bank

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
    """GENEA.SQX: `# x y text` lines (x 0 = centred), `#` ends a page, `# P n` ends one held n
    ticks, `# X` stops; ';' lines are comments. [(lines [(x, y, text)], ticks)]."""
    pages, lines = [], []
    for raw in text.splitlines():
        s = raw.strip()
        if not s.startswith("#"):
            continue
        parts = s[1:].strip().split(None, 2)
        if not parts:
            pages.append((lines, PAGE_TICKS))
            lines = []
        elif parts[0].upper() == "P":
            pages.append((lines, int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else PAGE_TICKS))
            lines = []
        elif parts[0].upper() == "X":
            break
        elif parts[0].upper() == "T":
            continue                                  # a portrait (end credits only)
        elif len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
            lines.append((int(parts[0]), int(parts[1]), parts[2] if len(parts) > 2 else ""))
    if lines:
        pages.append((lines, PAGE_TICKS))
    return [p for p in pages if p[0]]


class Opening:
    def __init__(self, game, display):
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
            for img in imgs[:-1]:
                add("frame", SEK_FRAME_TICKS, img)
            self.title = imgs[-1]
            self.music_at = t
            add("frame", HOLD_TICKS, imgs[-1])
        else:
            self.music_at = t
        self.loop_from = None                         # where the credits start (they repeat)
        if game.has("GENEA.SQX") and game.has("POLCG.SQX") and game.has("KGB.SEK"):
            self.loop_from = t
            font = parse_bank(decompress_a(game.read("POLCG.SQX"), 2)[0])
            used = {c for gl in font if gl and gl.pixels for c in gl.pixels if c}
            if used <= set(CONSPIRACY_FONT):
                for gl in font:
                    if gl and gl.pixels:
                        gl.pixels = bytes(CONSPIRACY_FONT.get(c, c) for c in gl.pixels)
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


class Sharp:
    """The opening for Enhanced graphics, at k times: the redrawn logos and title (`patches`,
    None: the original pictures), the rings before Cryo's logo without steps, and the credits
    in the game's own letters, smaller at the big resolutions (as the rest of the text: letter
    pixels of `px` screen pixels), fading in and out smoothly."""

    def __init__(self, opening, k, px, patches=None):
        self.o, self.k, self.px, self.patches = opening, k, px, patches
        self.size = (320 * k, 200 * k)
        self._big = {}                                # id of a picture -> it at k times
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
                self._at_size(img)
                yield kind == "logo"

    def frame(self, t):
        """The picture at t ms, at k times; None: nothing to show (Opening.frame)."""
        part = self.o.part(t)
        if part is None:
            return None
        kind, start, length, img, t = part
        if kind == "hnm":
            return self._shot(*img)
        if kind == "credit":
            return self._credits(img[0], img[1], (t - start) / length if length else 1.0)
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
