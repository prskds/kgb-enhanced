"""Chapter / map packs (CHAPn.PAC, MAPn.PAC) and room composition.

Layout (from the loader at KGBPRG 0x195e):
    u16 N, u16 size[N + 2], then the blocks back to back:
    block 0  raw    - per-room hotspot (zone) lists          -> Room.zones
    block 1  LZ "A" - per-room sprite placement lists        -> Room.parts
    block 2.. N+1   - sprite banks (.ANC layout, up to 128 frames)

Room placement list (drawn by KGBPRG 0x69e0):
    table of u16 offsets at 0x100 (room r at 0x100 + 2r; byte 0 = room count)
    room: u8 count (bit 7 = no clip rect), 3 bytes ?, x1/2, y1, x2/2, y2 (clip), then
    count x 6-byte parts: u8 x/2 (>= 0xc0 negative), u8 y (>= 0xd0 negative),
    u16 sprite: frame bits 0-6, bank bits 7-9, bit 11 hidden, bits 12-15 colour offset (x16),
    u16 attr:   bits 0-2 rows-1, bits 3-5 columns-1, bits 6-7 shade table,
                bit 8 double rows (alternate v-flip), bit 9 double columns (alternate h-flip),
                bits 10-13 shrink s (the frame is drawn at (16 - s) / 16 size, KGBPRG 0x6bbd),
                bit 14 v-flip, bit 15 h-flip.

Zone list: 6-byte records x1/2, x2/2, y1, y2, u16 action; ends at the next room's offset.
    action 0xff00 | n = link n (a door or a room object; see kgb/state.py),
    action 0x00nn     = the room itself (usually last, covering the whole view),
    otherwise           character (action >> 10) when shown with sprite (action & 0x3ff).
"""
import struct

from .cryo import decompress_a, decompress_b, DecodeError


class Sprite:
    __slots__ = ("w", "h", "stride", "pixels")

    def __init__(self, w, h, pixels):
        self.w, self.h = w, h
        self.stride = (w + 1) & ~1
        self.pixels = pixels


def parse_bank(b):
    """An .ANC-style bank: u16 offset table (first entry = table size), then frames."""
    if len(b) < 2:
        return []
    first = struct.unpack_from("<H", b)[0]
    n = first // 2
    offs = list(struct.unpack_from("<%dH" % n, b)) + [len(b)]
    out = []
    for i in range(n):
        f = b[offs[i]:offs[i + 1]]
        if len(f) < 4:
            out.append(None)
            continue
        hdr, h = struct.unpack_from("<HH", f)
        w = hdr & 0x1ff
        try:
            px = decompress_b(f, 4)[0] if hdr & 0x0c00 else f[4:]
        except DecodeError:
            out.append(None)
            continue
        if len(px) < ((w + 1) & ~1) * h:
            out.append(None)
            continue
        out.append(Sprite(w, h, px))
    return out


def _kept(n, step):
    """Which of n source pixels (or rows) KGBPRG 0x6bbd keeps when it shrinks a frame: a running
    total starts at 0x100; a pixel is kept when the total has reached 0x100 (which is then taken
    off), and every pixel adds `step`."""
    acc, out = 0x100, []
    for i in range(n):
        if acc >= 0x100:
            acc &= 0xff
            out.append(i)
        acc += step
    return out


def shrink(spr, s):
    """The frame as the room renderer draws it with shrink s (layout attr bits 10-13): step
    256 - 16 s, new size ((n - 1) * step >> 8) + 1."""
    step = 256 - 16 * s
    w = ((spr.w - 1) * step >> 8) + 1
    h = ((spr.h - 1) * step >> 8) + 1
    xs = _kept(spr.stride, step)[:w]
    ys = _kept(spr.h, step)[:h]
    st, px = spr.stride, spr.pixels
    stride = (w + 1) & ~1
    out = bytearray(stride * h)
    for k, y in enumerate(ys):
        row = y * st
        o = k * stride
        for j, x in enumerate(xs):
            out[o + j] = px[row + x]
    return Sprite(w, h, bytes(out))


class Part:
    __slots__ = ("x", "y", "bank", "frame", "hidden", "color", "rows", "cols", "shade",
                 "alt_v", "alt_h", "vflip", "hflip", "sprite_word", "attr", "shrink")

    def __init__(self, rec):
        x, y, s, a = struct.unpack("<BBHH", rec)
        self.x = (x - 256 if x >= 0xc0 else x) * 2
        self.y = y - 256 if y >= 0xd0 else y
        self.sprite_word, self.attr = s, a
        self.frame = s & 0x7f
        self.bank = (s >> 7) & 7
        self.hidden = bool(s & 0x0800)
        self.color = (s >> 12) << 4
        self.rows = (a & 7) + 1
        self.cols = ((a >> 3) & 7) + 1
        self.shade = (a >> 6) & 3
        self.alt_v = bool(a & 0x100)
        self.alt_h = bool(a & 0x200)
        self.shrink = (a >> 10) & 0xf
        self.vflip = bool(a & 0x4000)
        self.hflip = bool(a & 0x8000)
        if self.alt_v:
            self.rows *= 2
        if self.alt_h:
            self.cols *= 2


class Zone:
    __slots__ = ("x1", "x2", "y1", "y2", "action")

    def __init__(self, rec):
        x1, x2, y1, y2, self.action = struct.unpack("<BBBBH", rec)
        self.x1, self.x2, self.y1, self.y2 = x1 * 2, x2 * 2, y1, y2

    @property
    def link(self):
        """For a door zone (action 0xffNN): the link number NN, not a room. The chapter script's link
        table says which two rooms it joins (see kgb/state.py); None for other zones."""
        return self.action & 0xff if self.action & 0xff00 == 0xff00 else None

    @property
    def character(self):
        """(character, sprite) for a zone where a character can stand, else None."""
        if self.action >> 8 in (0, 0xFF):
            return None
        return self.action >> 10, self.action & 0x3FF

    def contains(self, x, y):
        return self.x1 <= x < self.x2 and self.y1 <= y < self.y2


class Room:
    def __init__(self, number, clip, parts, zones):
        self.number, self.clip, self.parts, self.zones = number, clip, parts, zones


class Pack:
    def __init__(self, data):
        n = struct.unpack_from("<H", data)[0]
        sizes = struct.unpack_from("<%dH" % (n + 2), data, 2)
        p = 2 + 2 * (n + 2)
        blocks = []
        for sz in sizes:
            blocks.append(data[p:p + sz])
            p += sz
        if p != len(data):
            raise DecodeError("pack size mismatch")
        self.zone_block = blocks[0]
        self.layout = decompress_a(blocks[1], 2)[0] if len(blocks[1]) > 6 else b""
        self.banks = [parse_bank(b) for b in blocks[2:]]

    @property
    def room_count(self):
        return self.layout[0] if self.layout else 0

    def sprite(self, bank, frame, shrunk=0):
        try:
            spr = self.banks[bank][frame]
        except IndexError:
            return None
        if not shrunk or spr is None:
            return spr
        key = (bank, frame, shrunk)
        cache = self.__dict__.setdefault("_shrunk", {})
        if key not in cache:
            cache[key] = shrink(spr, shrunk)
        return cache[key]

    def zones(self, number):
        b = self.zone_block
        if len(b) < 2:
            return []
        first = struct.unpack_from("<H", b)[0]
        offs = list(struct.unpack_from("<%dH" % (first // 2), b)) + [len(b)]
        if not 0 <= number < first // 2:
            return []
        start, end = offs[number], offs[number + 1]
        return [Zone(b[k:k + 6]) for k in range(start, end - 5, 6)]

    def room(self, number):
        """number is 1-based, as in the game."""
        u = self.layout
        o = struct.unpack_from("<H", u, 0x100 + 2 * number)[0]
        count = u[o]
        clip = (0, 0, 320, 200)
        if not count & 0x80:
            clip = (u[o + 4] * 2, u[o + 5], u[o + 6] * 2, u[o + 7])
        count &= 0x7f
        parts = [Part(u[o + 8 + 6 * k:o + 14 + 6 * k]) for k in range(count)]
        return Room(number, clip, parts, self.zones(number))


_SHADES = {}


def shade_tables(palette):
    """The graphics driver's darkening tables (KGBMCGA 0x13d2), built from the game palette
    ((r, g, b) 8-bit, made from 6-bit VGA values): table s - 1 maps each colour to the palette
    entry nearest to it at (8 - s) / 8 brightness, s = 1..4 (shadow parts use the first three,
    a dark room the last two). Nearest = least |dr| + |dg| + |db| over the 6-bit values; on a
    tie the later entry wins, an exact match ends the search (0x155e)."""
    key = tuple(tuple(c) for c in palette)
    if key not in _SHADES:
        six = [(r >> 2, g >> 2, b >> 2) for r, g, b in key]

        def nearest(r, g, b):
            best, at = 0x100, 0
            for i, (pr, pg, pb) in enumerate(six):
                d = abs(pr - r) + abs(pg - g) + abs(pb - b)
                if d <= best:
                    best, at = d, i
                    if not d:
                        break
            return at

        _SHADES[key] = [bytes(nearest(r * k >> 3, g * k >> 3, b * k >> 3) for r, g, b in six)
                        for k in (7, 6, 5, 4)]
    return _SHADES[key]


def draw_part(screen, pack, part, clip, stride=320, shades=None):
    """Composite one placement onto an 8-bit screen buffer (index 0 transparent). A part with a
    shade table darkens what is under its opaque pixels instead of drawing them (KGBMCGA 0xe78);
    without `shades` such a part is left out."""
    if part.hidden:
        return
    spr = pack.sprite(part.bank, part.frame, part.shrink)
    if spr is None:
        return
    table = None
    if part.shade:
        if shades is None:
            return
        table = shades[part.shade - 1]
    cx1, cy1, cx2, cy2 = clip
    hflip, vflip = part.hflip, part.vflip
    y = part.y
    for r in range(part.rows):
        x = part.x
        hf = hflip
        for c in range(part.cols):
            # KGBPRG 0x6b5a steps a mirrored odd-width tile 1 left; the driver draws a mirrored
            # sprite over its even stride, 1 right: the tile stays, the ones after it move left
            odd = hf and spr.w & 1
            x -= odd
            _blit(screen, stride, spr, x + odd, y, hf, vflip, part.color, clip, table)
            x += spr.w
            if part.alt_h:
                hf = not hf
        y += spr.h
        if part.alt_v:
            vflip = not vflip


def _blit(screen, stride, spr, x0, y0, hflip, vflip, color, clip, table=None):
    cx1, cy1, cx2, cy2 = clip
    w, h, st, px = spr.w, spr.h, spr.stride, spr.pixels
    for yy in range(h):
        sy = y0 + yy
        if sy < cy1 or sy >= cy2:
            continue
        row = (h - 1 - yy if vflip else yy) * st
        base = sy * stride
        for xx in range(w):
            sx = x0 + xx
            if sx < cx1 or sx >= cx2:
                continue
            c = px[row + (w - 1 - xx if hflip else xx)]
            if c:
                if table is None:
                    screen[base + sx] = (c + color) & 0xff
                else:
                    screen[base + sx] = table[screen[base + sx]]


def render_room(pack, number, screen=None, hide=(), show=(), palette=None, dark=0, bottom=200):
    """Draw a room. Characters are parts of the room's layout that the game hides or shows by
    sprite number (bank << 7 | frame, the low 10 bits of the part's sprite word; KGBPRG 0x45c2
    shows, 0x45c7 hides): `hide` and `show` are sets of those numbers. `palette` (the game
    palette, 8-bit RGB) is needed for shadow parts; without it they are left out.
    `dark` (needs the palette): 0, or the shade table that dims the whole room afterwards, as
    KGBPRG 0x698b does for an unlit room (3 = half brightness, 2 = 5/8 while a match burns);
    `bottom` keeps that off the rows below the room's view."""
    room = pack.room(number)
    if screen is None:
        screen = bytearray(320 * 200)
    shades = shade_tables(palette) if palette is not None else None
    for p in room.parts:
        sid = p.sprite_word & 0x3FF
        if sid in show:
            if p.hidden:
                p = _shown(p)
        elif sid in hide:
            continue
        draw_part(screen, pack, p, room.clip, shades=shades)
    if dark and shades:
        x1, y1, x2, y2 = room.clip
        darken(screen, (x1, y1, x2, min(y2, bottom)), shades[dark])
    return room, screen


def darken(screen, rect, table, stride=320):
    """Pass every pixel of a rectangle (x2, y2 exclusive) through a shade table (KGBMCGA entry
    29 @0x133b)."""
    x1, y1, x2, y2 = rect
    for y in range(max(0, y1), y2):
        row = y * stride
        screen[row + x1:row + x2] = bytes(screen[row + x1:row + x2]).translate(table)


def _shown(part):
    q = Part.__new__(Part)
    for k in Part.__slots__:
        setattr(q, k, getattr(part, k))
    q.hidden = False
    return q
