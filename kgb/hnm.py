"""LOGO.HNM, Cryo's animated logo, as LOGO.EXE plays it before the game (KGB.BAT runs `logo`,
then `kgbprg`). LOGO.EXE is LZEXE-packed; addresses below are in its unpacked image.

The file is a list of chunks, each a u16 size (itself included) and data; size 0 ends it.
- Chunk 0, the palette (0xfa4): records [first colour, count] and count 6-bit RGB triples,
  until a first colour of 0xff.
- Every other chunk is a picture (0xe59): u16 w (width in bits 0-8; 0x200: the rest is packed
  with the same LZ as the .SEK files, after 6 more header bytes; 0x8000: run-length rows;
  0x4000 mirrored left-right; 0x2000 upside down), u16 c (low byte rows, 0 = nothing to draw;
  high byte 0xff: colour 0 is transparent, 0xfe: opaque), then u16 x, u16 y and the pixels.
  Run-length codes per row (0xa74, 0xb32): n < 0x80, n + 1 bytes as they are; else the next
  byte 0x101 - n times.
After the first picture (a 160 x 100 quarter) LOGO.EXE mirrors it into all four quarters
(0xc72), then cycles colours 0x50-0x9f 251 times, each at the screen's refresh (0xcf4): every
step shifts them down by one and adds a new colour at 0x9f, from a table of gradients at
0xcbc (0xd5f). Then each further picture is drawn with one more step of colours, one BIOS
tick (18.2 a second) apart (0xe12, 0xfea)."""

import struct

from .sek import lz

W, H = 320, 200
CYCLE_FIRST, CYCLE_COUNT = 0x50, 0x50
FIRST_STEPS = 251                      # 0xd14
REFRESH_MS = 1000 / 70                 # VGA mode 13h
TICK_MS = 65536 * 1000 / 1193182       # a BIOS tick
# LOGO.EXE 0xcbc: [count, dr, dg, db] (8.8 fixed point, 6-bit colour); a count of -1 ends
GRADIENTS = [(40, 0x100, 0x34, 0x89), (31, -0x100, 0x80, 0x91), (45, 0x100, 0xC5, 0x22),
             (57, -0x40, -0x100, 0), (44, -0xDC, 0, -0x100), (80, 0, 0, 0), (-1, 0, 0, 0)]


class _Cycle:
    """0xd22/0xd5f: the colour gradients that scroll through colours 0x50-0x9f."""

    def __init__(self, pal6):
        self.pal = [list(c) for c in pal6]
        self.entry = 0
        self.left = GRADIENTS[0][0]
        self.acc = [0, 0, 0]

    def step(self):
        if self.left < 0 or self.left >= 0x8000:
            return
        self.left -= 1
        if self.left == 0:
            self.entry += 1
            self.left = GRADIENTS[self.entry][0]
        d = GRADIENTS[self.entry][1:]
        new = []
        for k in range(3):
            self.acc[k] = (self.acc[k] + d[k]) & 0xFFFF
            new.append((((self.acc[k] & 0xFF) >= 0x80) + (self.acc[k] >> 8)) & 0x3F)
        block = self.pal[CYCLE_FIRST:CYCLE_FIRST + CYCLE_COUNT]
        self.pal[CYCLE_FIRST:CYCLE_FIRST + CYCLE_COUNT] = block[1:] + [new]

    def rgb(self):
        return [tuple(min(255, v * 255 // 63) for v in c) for c in self.pal]


def _palette(data, p):
    pal = [[0, 0, 0] for _ in range(256)]
    while True:
        first, count = data[p], data[p + 1]
        p += 2
        if first == 0xFF:
            return pal
        for k in range(count):
            if first + k < 256:
                pal[first + k] = list(data[p + 3 * k:p + 3 * k + 3])
        p += 3 * count


def _draw(screen, chunk):
    w, c = struct.unpack_from("<HH", chunk, 0)
    rows = c & 0xFF
    if not rows:
        return
    data = chunk[4:]
    if w & 0x200:
        data = lz(chunk, 10)[0]
        w &= ~0x200
    x, y = struct.unpack_from("<HH", data, 0)
    y = min(y, H - 1)
    px = data[4:]
    width = w & 0x1FF
    clear = (c >> 8) == 0xFF
    hflip, vflip = w & 0x8000 and w & 0x4000, w & 0x8000 and w & 0x2000
    i = 0
    for r in range(rows):
        row = bytearray()
        if w & 0x8000:
            while len(row) < width:
                n = px[i]
                i += 1
                if n < 0x80:
                    row += px[i:i + n + 1]
                    i += n + 1
                else:
                    row += bytes([px[i]]) * (0x101 - n)
                    i += 1
        else:
            row = px[i:i + width]
            i += width
        row = row[:width]
        if hflip:
            row = row[::-1]
        sy = y + (rows - 1 - r if vflip else r)
        if not 0 <= sy < H:
            continue
        base = sy * W
        for k, v in enumerate(row):              # mirrored: drawn from x + width - 1 leftwards
            sx = x + k
            if 0 <= sx < W and (v or not clear):
                screen[base + sx] = v


def decode(data):
    """[(pixels: 64000 bytes, palette: 256 (r, g, b) 8-bit, milliseconds)], in order."""
    size = struct.unpack_from("<H", data, 0)[0]
    cycle = _Cycle(_palette(data, 2))
    p = size
    screen = bytearray(W * H)
    shots = []
    first = True
    while p + 2 <= len(data):
        size = struct.unpack_from("<H", data, p)[0]
        if size < 2:
            break
        _draw(screen, data[p + 2:p + size])
        p += size
        if first:
            for y in range(100):                     # 0xc72: mirror the quarter
                row = screen[y * W:y * W + 160]
                screen[y * W + 160:y * W + 320] = row[::-1]
            for y in range(100):
                screen[(199 - y) * W:(200 - y) * W] = screen[y * W:(y + 1) * W]
            pixels = bytes(screen)
            for _ in range(FIRST_STEPS):
                cycle.step()
                shots.append((pixels, cycle.rgb(), REFRESH_MS))
            first = False
        else:
            cycle.step()
            shots.append((bytes(screen), cycle.rgb(), TICK_MS))
    return shots
