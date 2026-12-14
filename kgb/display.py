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
import random
import struct

import pygame

from .cryo import decompress_a
from .pac import parse_bank

SCREEN_W, SCREEN_H, VIEW_H = 320, 200, 149
STRIP_Y = 149                      # the black strip of TAB (rows 149-158)

RED = (230, 32, 24)
INTRO_TEXT = (203, 154, 97)        # the sentence under the chapter title (video)
KEY = (255, 0, 255)
WHITE = (250, 250, 250)
EDGE = (16, 12, 12)
SHADE = (0, 0, 0, 120)             # darkened boxes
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
SAVES_BG = (44, 32, 24)
CLOCK_TICK_MS = 65536 * 1000 / 1193182      # the BIOS tick                  # behind the list of saved games
BUTTON_RED = (227, 0, 52)              # the outline of the panel button under the pointer
ARROW_RED = (214, 24, 32)              # the scroll arrow (recording of the original)

ROW_H = 12                         # reply panel rows
PANEL_X, PANEL_W, PANEL_BOTTOM = 41, 224, 137


def shadow_of(colour):
    """Enhanced graphics' text shadow: a deep shade of the letter's colour."""
    r, g, b = colour[:3]
    return (r * 27 // 100, g * 27 // 100, b * 27 // 100)


class Font:
    """POLB / POLS: 96 glyphs from ' ', colour 1 = the letter, 16 = its dark edge (POLB only).
    Glyphs are top-aligned; descenders hang below."""

    def __init__(self, frames, advance_pad):
        self.frames, self.pad = frames, advance_pad
        self.h = max(f.h for f in frames) + 1          # line spacing
        self._cache = {}
        self.defer = None       # Enhanced: f(font, text, x, y, colour) -> True when it draws later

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


class Display:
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
            except Exception:
                self._portraits[name] = None          # e.g. FANT (chapter 4) has no file
        return self._portraits[name]

    # ---- the frame ----
    def rgb(self, eng, buf):
        surf8 = pygame.Surface((SCREEN_W, SCREEN_H), depth=8)
        surf8.set_palette([tuple(c) for c in eng.pal])
        surf8.get_buffer().write(bytes(buf), 0)
        return surf8.convert(24)

    def saves_screen(self, eng, mouse=None):
        """The list of saved games, full screen (Engine.saves_rows): each row a beige strip,
        the save's number, place, chapter and game clock, and when it was saved, on the left;
        the room as it was, on the right."""
        from .engine import (SAVES_X, SAVES_Y, SAVES_W, SAVES_ROW_H, SAVES_BACK, SAVES_NEW,
                             THUMB_W, THUMB_H)
        out = pygame.Surface((SCREEN_W, SCREEN_H))
        out.fill(SAVES_BG)
        kind = eng.saves_view["kind"]
        self.title_bar(out, "Save game" if kind == "save" else "Load game", SAVES_X, 3,
                       SAVES_W + 18, 15)
        bx, by, bw, bh = SAVES_BACK                   # the way back: an arrow pointing left
        cy = by + bh // 2
        pygame.draw.polygon(out, TITLE_TEXT, [(bx + 3, cy), (bx + 10, cy - 5), (bx + 10, cy + 5)])
        if kind == "save":                            # "New save": a beige button in the bar
            nx, ny, nw, nh = SAVES_NEW
            over = mouse is not None and nx <= mouse[0] < nx + nw and ny <= mouse[1] < ny + nh
            pygame.draw.rect(out, PANEL_HOT if over else PANEL, SAVES_NEW)
            pygame.draw.line(out, PANEL_LIGHT, (nx, ny), (nx + nw - 1, ny))
            pygame.draw.line(out, PANEL_LINE, (nx, ny + nh - 1), (nx + nw - 1, ny + nh - 1))
            pygame.draw.rect(out, BUTTON_RED if over else PANEL_EDGE, SAVES_NEW, 1)
            label = "New save"
            for dx in (0, 1):
                self.small.draw(out, label, nx + (nw - self.small.width(label)) // 2 + dx, ny + 2,
                                BUTTON_RED if over else PANEL_TEXT)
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
            colour = BUTTON_RED if hot == (x, y, w, h) else PANEL_TEXT
            if kind == "load" and not eng.save_fits(eng.save_info.get(slot, {})):
                colour = PANEL_LINE                   # another release's save: greyed
            for dx in (0, 1):                         # the save's number, in bold
                self.small.draw(out, head, x + 6 + dx, y + 3, colour)
            self.small.draw(out, place, x + 6, y + 13, colour)
            self.small.draw(out, chapter, x + 6, y + 22, colour)
            self.small.draw(out, when, x + 6, y + 31, PANEL_LINE if colour == PANEL_TEXT else colour)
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
                pygame.draw.polygon(out, ARROW_RED, pts)
        if mouse is not None:
            self.cursor(out, eng, mouse)
        return out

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

    def compose(self, eng, mouse=None, now=None):
        """The frame at time `now` (ms; None for a still: effects are not played), with the
        port's notices over it."""
        self._clock_now = now
        self._ops, self._cursor_layer = [], None
        hires = getattr(self, "hires_k", 0) >= 2
        self.small.defer = self.big.defer = self._defer if hires else None
        if hires:
            self._cursor_layer = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        # Enhanced: the red line in the black strip gets a block shadow (status_line).
        self._shadow = eng.options.get("graphics") == "enhanced"
        out = self.saves_screen(eng, mouse) if eng.saves_view else self._compose(eng, mouse, now)
        if now is not None and now < eng.quit_prompt:
            self.notice(out, "Quit", "Press Esc again to quit.", None)
        return out

    # ---- Enhanced: text drawn after the picture is scaled up ----
    def _defer(self, font, text, x, y, colour):
        """Which text waits for the screen: the narration's big letters (a 2-pixel edge) and
        the dark letters of the beige panels (bold, no shadow)."""
        if font is self.big:
            style = "edge"
        elif font is self.small and tuple(colour[:3]) in (PANEL_TEXT, PANEL_LINE, BUTTON_RED):
            style = "bold"
        else:
            return False
        self._ops.append((font, text, x, y, tuple(colour[:3]), style))
        return True

    def hires_text(self, font, text, colour, style, k):
        """The text at k times, the letters still blocky. bold: strokes k//4 screen pixels
        wider (at least one), the panel's dark brown deepened, no shadow; edge: the letters
        ringed by a dark edge 2k/3 screen pixels thick. Returns (surface, margin)."""
        key = (id(font), text, colour, style, k)
        cache = self.__dict__.setdefault("_hires", {})
        if key in cache:
            return cache[key]
        if len(cache) > 400:
            cache.clear()
        if style == "bold" and colour == PANEL_TEXT:
            colour = PANEL_TEXT_DEEP
        one = font.letters(text, colour)
        w, h = one.get_width() * k, one.get_height() * k
        big = pygame.transform.scale(one, (w, h))
        m = k + 4
        out = pygame.Surface((w + 2 * m, h + 2 * m), pygame.SRCALPHA)
        if style == "bold":
            for dx in range(max(1, k // 4) + 1):
                out.blit(big, (m + dx, m))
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

    def draw_hires(self, window, k, ox, oy, level=1.0):
        """After the picture is on the screen at k times: the text kept back, then the pointer.
        `level` < 1 while the picture fades."""
        alpha = max(0, min(255, round(255 * level)))
        for font, text, x, y, colour, style in getattr(self, "_ops", ()):
            img, m = self.hires_text(font, text, colour, style, k)
            if alpha < 255:
                img = img.copy()
                img.set_alpha(alpha)
            window.blit(img, (ox + x * k - m, oy + y * k - m))
        layer = getattr(self, "_cursor_layer", None)
        if layer is not None:
            box = layer.get_bounding_rect()
            if box.w:
                part = pygame.transform.scale(layer.subsurface(box), (box.w * k, box.h * k))
                if alpha < 255:
                    part.set_alpha(alpha)
                window.blit(part, (ox + box.x * k, oy + box.y * k))

    def status_line(self, surf, text):
        """The red line in the black strip above the panel (Enhanced: with a block shadow)."""
        self.small.draw(surf, text, (SCREEN_W - self.small.width(text)) // 2, STRIP_Y + 1, RED,
                        getattr(self, "_shadow", False))

    def notice(self, surf, title, text, where):
        """A small box in the settings menu's style: a title bar over one beige row. Centred
        in the view, or in the top right corner."""
        from .engine import MENU_HEADER_H, CHOICE_ROW_H, VIEW_H
        w = max(self.small.width(text), self.small.width(title)) + 24
        h = CHOICE_ROW_H + 4
        if where == "top right":
            x, y = SCREEN_W - w - 4, MENU_HEADER_H + 4
        else:
            x, y = (SCREEN_W - w) // 2, (VIEW_H - h + MENU_HEADER_H) // 2
        self.title_bar(surf, title, x, y - MENU_HEADER_H, w, MENU_HEADER_H + 1)
        pygame.draw.rect(surf, PANEL, (x, y, w, h))
        pygame.draw.rect(surf, PANEL_EDGE, (x, y, w, h), 1)
        pygame.draw.line(surf, PANEL_LIGHT, (x + 1, y + 1), (x + w - 2, y + 1))
        self.small.draw(surf, text, x + (w - self.small.width(text)) // 2, y + 4, PANEL_TEXT)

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
            if key and key != self._key and self._last is not None:
                self._zoom = {"start": now, "base": self._last.copy(), "who": key[0], "step": -1}
            elif not key:
                self._zoom = None
                if self._key and self._last is not None:
                    # The portrait goes: the room comes back through the same mesh.
                    self._unzoom = {"start": now, "base": self._last.copy(), "who": self._key[0],
                                    "step": -1, "out": True}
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
            out, panel = self.sequence(eng, eff, now - eff.start)
            if not panel:                             # a full-screen picture: nothing over it
                self._last = out.copy()
                return out
            self.clock(out, eng)
            self._last = out.copy()
            return out
        if eff:
            out = self.effect(eng, eff, now - eff.start)
            self._slot(out, eng)
            if eff.kind == "take":
                self._take_rect(out, eff, now - eff.start)
        elif self._zoom:
            out = self.zoom(eng, now - self._zoom["start"])
        else:
            out = self.rgb(eng, eng.frame())
            if self._key and not (eng.messages and self._portrait_key(eng, eng.messages[0])):
                self.portrait_screen(out, eng, self._key[0])   # replies or narration over it
            if eng.messages:
                self.message(out, eng, eng.messages[0])
            elif eng.rewind is not None:
                self.rewind_overlay(out, eng, mouse)
        if self._zoom:
            out.fill((0, 0, 0), (0, STRIP_Y, SCREEN_W, 9))    # the old room's name
        self.clock(out, eng)
        st = eng.status(mouse) or eng.room_name(eng.view_scene()[0])
        if st:
            self.status_line(out, st)
        if not eff and not self._zoom and not eng.messages:
            self.choices(out, eng, mouse)             # the panel covers the status line
            self.found_box(out, eng, mouse=mouse)
        r = eng.button_at(*mouse) if mouse is not None and not eff else None
        if r:
            pygame.draw.rect(out, BUTTON_RED, (r[0], r[1], r[2] - r[0] + 1, r[3] - r[1] + 1), 1)
        if mouse is not None:
            self.cursor(out, eng, mouse)
        if now is not None:
            self._last = out.copy()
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
        key = (eng.mode, tuple(eng.vm.inventory()), eng.outfit_frame())
        if getattr(self, "_slot_key", None) != key:
            from .engine import SCREEN_W, VIEW_H
            buf = bytearray(eng.panel)
            room = eng.screen_for(eng.live_scene())[:SCREEN_W * VIEW_H] if eng.mode else b""
            eng._draw_slot(buf, room)
            full = self.rgb(eng, buf)
            self._slot_img = full.subsurface((SLOT[0], SLOT[1], SLOT[2] - SLOT[0], SLOT[3] - SLOT[1])).copy()
            self._slot_key = key
        out.blit(self._slot_img, SLOT[:2])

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
        name = eng.portrait_of(who) if who > 0 else None
        return (who, eng.view_scene()[0]) if name and self.portrait(name) else None

    def _still_talking(self, eng):
        """The portrait on screen while its character is still being talked to (their replies
        offered, or a line of narration or of the player's in between): the original zooms in
        once and stays (recording of the original); there is no zoom out between lines."""
        if not self._key:
            return None
        who = eng.talk_with or eng.vm.talking
        if who != self._key[0] or eng.view_scene()[0] != self._key[1]:
            return None
        if eng.messages or eng.vm.choices():
            return self._key
        return None

    def zoom(self, eng, t, z=None):
        """Into a portrait: the portrait screen comes in over the previous picture through a
        square growing in the middle of every 8x8 cell (MESH_AT). With z["out"], the way back:
        the room comes in the same way."""
        z = z or self._zoom
        if "target" not in z:
            if z.get("out"):
                q = eng._queue()
                src = self.rgb(eng, eng.screen_for(q[0].scene) if q and q[0].scene else eng.frame())
                if eng.messages and not q:
                    self.message(src, eng, eng.messages[0])
            else:
                src = self.rgb(eng, eng.frame())
                self.message(src, eng, eng.messages[0])
            z["target"] = src
        step = sum(1 for s in MESH_AT if t >= s) - 1
        if step != z["step"]:
            z["step"] = step
            lo, hi = 3 - step, 5 + step            # the square in the middle of each 8x8 cell
            pa, pb = pygame.PixelArray(z["base"]), pygame.PixelArray(z["target"])
            for cy in range(lo, hi):
                for cx in range(lo, hi):
                    pa[cx::8, cy:VIEW_H:8] = pb[cx::8, cy:VIEW_H:8]
            del pa, pb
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
            frames = self.game.title_bank()
            wide = frames[0].w > 200                  # CSPPRG: 'CONSPIRACY' at x 1
            pieces = [(0, 1 if wide else 104, 25), (1, 48, 86), (eng.chapter + 1, 246, 86)]
            out = []
            for i, x, y in pieces:
                if i >= len(frames) or not frames[i].pixels:
                    continue
                f = frames[i]
                img = pygame.Surface((f.w, f.h), pygame.SRCALPHA)
                shadow = pygame.Surface((f.w, f.h), pygame.SRCALPHA)
                for yy in range(f.h):
                    for xx in range(f.w):
                        c = f.pixels[yy * f.stride + xx]
                        if c:
                            img.set_at((xx, yy), pal[c])
                            shadow.set_at((xx, yy), (0, 0, 0, 255))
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
            return self._faded(room, 1 - f), True
        if name == "black":
            return black, False
        if name in ("tab_in", "tab"):
            return self._faded(tab, f if name == "tab_in" else 1), True
        if name == "clock":
            return self._clock_wipe(tab, self.rgb(eng, eng.screen_for(e.to)), f), True
        out = pic.copy()
        if e.kind == "intro" and "pic" in done:
            self._intro_text(eng, e, out, pal, name, f, done, t)
        if name == "pic_in":
            return self._faded(out, f), False
        if name == "pic_out":
            return self._faded(out, 1 - f), False
        return out, False

    def _intro_text(self, eng, e, out, pal, name, f, done, t):
        pieces = self.title(eng, pal)
        if name == "title":                           # dark shadows coming up, then the title
            for img, shadow, x, y in pieces:
                s = shadow.copy()
                s.fill((255, 255, 255, round(255 * min(1.0, f * 1.25))), special_flags=pygame.BLEND_RGBA_MULT)
                out.blit(s, (x + 2, y + 4))
            return
        for img, shadow, x, y in pieces:
            out.blit(shadow, (x + 2, y + 4))
            out.blit(img, (x, y))
        text = e.text.replace("…", "...")
        w = self.big.width(text)
        x = max(0, (SCREEN_W - w) // 2)
        box = (max(0, x - 4), 177, min(SCREEN_W - 1, x + w + 4) - max(0, x - 4) + 1, 16)
        level = f if name == "box" else 1.0
        dark = pygame.Surface(box[2:], pygame.SRCALPHA)
        dark.fill((0, 0, 0, round(170 * level)))
        out.blit(dark, box[:2])
        if name == "box":
            return
        n = len(text) if "type" in done else int(len(text) * e.typed(t))
        self.big.draw(out, text[:n], x, 180, INTRO_TEXT)

    def _clock_wipe(self, a, b, f):
        """Reveal b over a with a hand sweeping clockwise from 12 o'clock around (160, 74)."""
        out = a.copy()
        if f >= 1:
            out.blit(b, (0, 0), (0, 0, SCREEN_W, VIEW_H))
            return out
        cx, cy, r = 160, 74, 400
        import math
        rest = [(cx, cy)] + [(cx + r * math.sin(math.radians(d)), cy - r * math.cos(math.radians(d)))
                             for d in range(int(360 * f), 361, 4)] + [(cx, cy - r)]
        top = b.copy()
        pygame.draw.polygon(top, KEY, rest)
        top.set_colorkey(KEY)
        out.blit(top, (0, 0), (0, 0, SCREEN_W, VIEW_H))
        return out

    # ---- the box of what was found (KGBPRG 0x0947, frame 0x2a0c, columns 0x2a7b) ----
    def found_box(self, surf, eng, found=None, mouse=None):
        """The box with the items' pictures; `found` draws a copy (during the take). The item
        under the pointer is outlined, as the panel buttons are."""
        from .engine import FOUND_W, FOUND_H, FOUND_Y, CHOICE_ARROW_W
        f = found or eng.found
        if not f or (found is None and not eng.found_box()):
            return
        x, y, w, h = f["x"], FOUND_Y, FOUND_W + 1, FOUND_H + 1
        pygame.draw.rect(surf, PANEL, (x, y, w, h))
        pygame.draw.rect(surf, PANEL_EDGE, (x, y, w, h), 1)
        pygame.draw.line(surf, PANEL_LINE, (x + CHOICE_ARROW_W - 1, y + 1), (x + CHOICE_ARROW_W - 1, y + h - 2))
        pygame.draw.line(surf, PANEL_LINE, (x + w - CHOICE_ARROW_W - 1, y + 1), (x + w - CHOICE_ARROW_W - 1, y + h - 2))
        cy = y + h // 2
        pygame.draw.rect(surf, PANEL_EDGE, (x + 3, cy - 4, 8, 8))     # the square that closes it
        for i, (cx, cyy), _ in eng.found_spots(f):
            n = eng.vm.get((0x7E << 8) | i)
            if eng.ob(n):
                img = self.sprite(eng, eng.objects, n - 1)
                surf.blit(img, (cx - img.get_width() // 2, cyy - img.get_height() // 2))
        if found is None:
            hit = eng.found_at(*mouse) if mouse is not None else None
            if hit:
                x1, y1, x2, y2 = hit[1]
                pygame.draw.rect(surf, BUTTON_RED, (x1, y1, x2 - x1 + 1, y2 - y1 + 1), 1)
            b = eng.found_buttons()
            if b.get("up"):
                ax, ay = b["up"][0], b["up"][1]
                pygame.draw.polygon(surf, ARROW_RED, [(ax + 5, ay + 2), (ax + 1, ay + 8), (ax + 4, ay + 8), (ax + 4, ay + 12),
                                                      (ax + 7, ay + 12), (ax + 7, ay + 8), (ax + 10, ay + 8)])
            if b.get("down"):
                ax, ay = b["down"][0], b["down"][1]
                pygame.draw.polygon(surf, ARROW_RED, [(ax + 5, ay + 12), (ax + 1, ay + 6), (ax + 4, ay + 6), (ax + 4, ay + 2),
                                                      (ax + 7, ay + 2), (ax + 7, ay + 6), (ax + 10, ay + 6)])

    def _take_rect(self, surf, e, t):
        """0x6f5d: an XOR outline from the item's box to a 2 x 2 point in the slot, centre and
        size moving in a straight line, 16 steps (step 16, the point itself, is not drawn)."""
        from .engine import TAKE_TO
        x1, y1, x2, y2 = e.box
        k = min(15, int(16 * t / e.duration))
        sx, sy, sw, sh = (x1 + x2) / 2, (y1 + y2) / 2, x2 - x1 + 1, y2 - y1 + 1
        cx = sx + (TAKE_TO[0] - sx) * k / 16
        cy = sy + (TAKE_TO[1] - sy) * k / 16
        w = sw + (2 - sw) * k / 16
        h = sh + (2 - sh) * k / 16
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
                e.cache["new"] = self.rgb(eng, eng.screen_for(e.to))
            n = min(VIEW_H, int(VIEW_H * t / e.duration))
            rows = [None] * VIEW_H                    # screen row -> row of the new picture
            for k in range(1, n + 1):
                r, left = k - 1, VIEW_H + 1 - k
                band = min(k, 32, left)
                for j in range(band):
                    if 0 <= r - j < VIEW_H:
                        rows[r - j] = r + j
                if left < 0x75:
                    for y in (r - band - 1, r - band):
                        if 0 <= y < VIEW_H:
                            rows[y] = y
            out, new = e.cache["old"].copy(), e.cache["new"]
            for y, src in enumerate(rows):
                if src is not None:
                    out.blit(new, (0, y), (0, src, SCREEN_W, 1))
            return out
        if e.kind == "diag":
            # The new room spreads from the top-left corner along a ragged front
            # x + 4.5 y = c (measured on a recording of the original), in 5-pixel steps.
            a = self.rgb(eng, eng.screen_for(e.scene))
            b = self.rgb(eng, eng.screen_for(e.to))
            c = (SCREEN_W + 4.5 * VIEW_H + 12) * min(1.0, t / e.duration)
            out = a.copy()
            for y in range(VIEW_H):
                jag = ((y * 37) % 11) - 5             # a fixed ragged edge
                w = int(c - 4.5 * y + jag) // 5 * 5
                if w > 0:
                    out.blit(b, (0, y), (0, y, min(SCREEN_W, w), 1))
            return out
        if e.kind == "wipe":
            a = self.rgb(eng, eng.screen_for(e.scene))
            b = self.rgb(eng, eng.screen_for(e.to))
            w = min(SCREEN_W, 16 * (1 + int(t * 20 / e.duration)))
            x = 0 if e.side == 0 else SCREEN_W - w
            a.blit(b, (x, 0), (x, 0, w, VIEW_H))
            return a
        if "pixels" not in e.cache:
            room, here = e.scene
            rest = dict(here)
            rest.pop(e.who, None)
            full, empty = eng.screen_for(e.scene), eng.screen_for((room, rest))
            pts = [i for i in range(SCREEN_W * VIEW_H) if full[i] != empty[i]]
            random.Random(e.who).shuffle(pts)
            e.cache.update(pixels=pts, full=full, empty=empty)
            if pts:
                xs, ys = [i % SCREEN_W for i in pts], [i // SCREEN_W for i in pts]
                e.cache["box"] = (min(xs), min(ys), max(xs), max(ys))
        pts, full, box = e.cache["pixels"], e.cache["full"], e.cache.get("box")
        rect = RECT_MS if e.door and box else 0
        if e.kind == "in":
            shown = 0.0 if t < rect else (t - rect) / DISSOLVE_MS
            grow = t / rect if t < rect else None
        else:
            shown = 1.0 - min(1.0, t / DISSOLVE_MS)
            grow = 1.0 - (t - DISSOLVE_MS) / rect if t >= DISSOLVE_MS and rect else None
        buf = bytearray(e.cache["empty"])
        for i in pts[:int(len(pts) * min(1.0, shown))]:
            buf[i] = full[i]
        out = self.rgb(eng, buf)
        if grow is not None and box:
            dx, dy = e.door
            f = max(0.0, min(1.0, grow))
            r = [round(dx + (box[0] - dx) * f), round(dy + (box[1] - dy) * f),
                 round(dx + (box[2] - dx) * f), round(dy + (box[3] - dy) * f)]
            _invert_rect(out, *r)
        return out

    def _shade(self, surf, rect):
        s = pygame.Surface(rect[2:], pygame.SRCALPHA)
        s.fill(SHADE)
        surf.blit(s, rect[:2])

    def _lines(self, surf, lines, cx, y, colour):
        for line in lines:
            self.big.draw(surf, line, cx - self.big.width(line) // 2, y, colour)
            y += self.big.h

    def message(self, surf, eng, msg):
        who = getattr(msg, "speaker", 0)
        if who == 0:                                  # narration: red, around y 51
            lines = self.big.wrap(msg, 200)
            w = max(self.big.width(l) for l in lines) + 20
            h = len(lines) * self.big.h + 22
            x, y = (SCREEN_W - w) // 2, max(4, 51 - h // 2)
            self._shade(surf, (x, y, w, h))
            self._lines(surf, lines, SCREEN_W // 2, y + 11, RED)
            return
        pic = self.portrait(eng.portrait_of(who)) if who > 0 and eng.portrait_of(who) else None
        if pic:                                       # portrait left, text right, dark band
            lines = self.big.wrap(msg, 200)
            h = len(lines) * self.big.h + 34                  # x 105-320 from y 20 (video)
            self.portrait_screen(surf, eng, who, band=(105, 20, SCREEN_W - 105, h))
            self._lines(surf, lines, (105 + SCREEN_W) // 2, 20 + 17, WHITE)
            return
        # No portrait: a dark band from the speaker's side across the view (y 21-99 for one
        # line), the text a little away from them (measured on the video and screenshots).
        lines = self.big.wrap(msg, 190)
        h = max(78, len(lines) * self.big.h + 40)
        y = max(4, 60 - h // 2)
        z = eng.speaker_zone(who) if who > 0 else None
        if z is None:
            x1, x2, cx = 38, 283, SCREEN_W // 2
        elif (z.x1 + z.x2) // 2 < SCREEN_W // 2:
            x1, x2 = max(4, z.x1 - 6), 315
            cx = (x1 + x2) // 2 + 16
        else:
            x1, x2 = 38, min(316, z.x2 + 3)
            cx = (x1 + x2) // 2 - 16
        self._shade(surf, (x1, y, x2 - x1, h))
        self._lines(surf, lines, cx, y + (h - len(lines) * self.big.h) // 2, WHITE)

    def portrait_screen(self, surf, eng, who, band=None):
        """The character's portrait over the empty room behind them (4x); with `band`, the dark
        box for their line goes in under the face, and the lips move."""
        pic = self.portrait(eng.portrait_of(who))
        buf, (bx, by, bw, bh) = eng.portrait_backdrop(who)
        room = self.rgb(eng, buf).subsurface((bx, by, bw, bh))
        surf.blit(pygame.transform.scale(room, (bw * 4, bh * 4)), (0, 0), (0, 0, SCREEN_W, VIEW_H))
        if band:
            self._shade(surf, band)
        face = pic.face
        if band and self.animate:                     # lip movement while the line is shown
            face = pic.talking[(pygame.time.get_ticks() // 150) % len(pic.talking)]
        surf.blit(face, (0, VIEW_H - pic.size[1]))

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
                self.clock_font.draw_frame(surf, f, x, 166 + (7 - f.h if g in (13, 14) else 0), WHITE)
            x += w

    def title_bar(self, surf, text, x, y, w, h):
        """A heading: dark red bar, edged like the panel, the text in bold (drawn twice)."""
        pygame.draw.rect(surf, TITLE_BAR, (x, y, w, h))
        pygame.draw.rect(surf, PANEL_EDGE, (x, y, w, h), 1)
        pygame.draw.line(surf, TITLE_BAR_LIGHT, (x + 1, y + 1), (x + w - 2, y + 1))
        tw = self.small.width(text) + 1
        tx, ty = x + (w - tw) // 2, y + (h - 7) // 2
        for dx in (0, 1):
            self.small.draw(surf, text, tx + dx, ty, TITLE_TEXT)

    def choices(self, surf, eng, mouse):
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
                    pygame.draw.polygon(surf, colour, [(ax, ty), (ax, ty + 6), (ax + 3, ty + 3)])
                continue
            if line.startswith("\x01"):               # the value in use: a mark before it
                line = line[1:]
                tw = self.small.width(line)
                mx, my = rx + (rw - tw) // 2 - 9, ry + 5
                pygame.draw.polygon(surf, colour, [(mx, my - 3), (mx + 3, my), (mx, my + 3), (mx - 3, my)])
            parts = line.split("\n")                  # a long reply wraps inside its one bar
            for k, part in enumerate(parts):
                mark = kids and k == len(parts) - 1
                tw = self.small.width(part) + (8 if mark else 0)
                tx = rx + (rw - tw) // 2
                ty = ry + 2 + k * CHOICE_ROW_H
                self.small.draw(surf, part, tx, ty, colour)   # the reply under the pointer: red
                if mark:                              # the submenu mark
                    ax = tx + tw - 4
                    pygame.draw.polygon(surf, colour, [(ax, ty), (ax, ty + 6), (ax + 3, ty + 3)])
        from .engine import CHOICE_ARROW_W
        pygame.draw.line(surf, PANEL_LINE, (x + w - CHOICE_ARROW_W - 1, y + 1),
                         (x + w - CHOICE_ARROW_W - 1, y + h - 2))
        pygame.draw.line(surf, PANEL_LINE, (x + CHOICE_ARROW_W - 1, y + 1), (x + CHOICE_ARROW_W - 1, y + h - 2))
        left = eng.choice_back()
        cy = y + h // 2
        if left and left[1]:                          # the way back to the parent menu
            pygame.draw.polygon(surf, PANEL_EDGE, [(x + 3, cy), (x + 10, cy - 7), (x + 10, cy + 7)])
        elif left:                                    # top level: the square that closes it
            pygame.draw.rect(surf, PANEL_EDGE, (x + 3, cy - 4, 8, 8))
        up, down = eng.choice_arrows()
        for rect, pts in ((up, lambda ax, ay: [(ax + 5, ay + 2), (ax + 1, ay + 8), (ax + 4, ay + 8), (ax + 4, ay + 12), (ax + 7, ay + 12), (ax + 7, ay + 8), (ax + 10, ay + 8)]),
                          (down, lambda ax, ay: [(ax + 5, ay + 12), (ax + 1, ay + 6), (ax + 4, ay + 6), (ax + 4, ay + 2), (ax + 7, ay + 2), (ax + 7, ay + 6), (ax + 10, ay + 6)])):
            if rect:
                pygame.draw.polygon(surf, ARROW_RED, pts(rect[0] + 1, rect[1]))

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

    def cursor(self, surf, eng, mouse):
        """The pointer: a verb word, an item, or the arrow (Engine.pointer). With text drawn at
        screen resolution, on a layer of its own that goes over that text."""
        if getattr(self, "_cursor_layer", None) is not None:
            surf = self._cursor_layer
        if eng.square:
            surf.blit(self.sprite(eng, eng.cursors, eng.square_frame()), eng.square)
            r = eng.square_button_at(*mouse)           # the button under the pointer (recording of the original)
            if r:
                pygame.draw.rect(surf, BUTTON_RED, (r[0], r[1], r[2] - r[0] + 1, r[3] - r[1] + 1), 1)
        bank, idx, shift, centred = eng.pointer(mouse)
        img = self.sprite(eng, bank, idx, shift)
        x, y = mouse
        if centred:
            x, y = x - img.get_width() // 2, y - img.get_height() // 2
        surf.blit(img, (x, y))
