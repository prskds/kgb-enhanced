""".SEK animations (KGB.SEK: the 1992 title; CROC.SEK), as the floppy release's PSM.SQX code
overlay plays them (entry 0x446).

File: 0x300 bytes of palette (6-bit VGA), a u16 size N and N bytes holding the first full
picture (320 x 200) packed with the LZ at 0x802; then frames to the end of the file. A frame
is a u16 count of records (0xffff: the end) and the records; each is [x1|mode<<14, y1, x2, y2,
len] (u16 each) and len bytes of data for the rectangle x1..x2, y1..y2 (0x6d7):
  mode 0: LZ data, XORed into the picture       mode 1: LZ data, copied in
  mode 2: run-length data, as it is             mode 3: run-length data, LZ packed
Run-length codes (0x724), across the rectangle row by row: 0 ends; 0x80 | 0x40 | n: the next
byte n times; 0x80 | n: the next n bytes; n < 0x80: skip n pixels.
After each frame the overlay waits for its timer (the frame's delay, `delay` ticks of the
game's clock) and shows the picture."""

import struct

W, H = 320, 200


def lz(data, pos=0):
    """PSM 0x802: a bit stream in words read low bit first (a 1 above the last bit marks the
    end of a word). 1: a literal byte. 01: a long copy, word w: offset (w >> 3) - 0x2000,
    count (w & 7) + 2 or, when that is 0, the next byte + 2 (byte 0 ends). 00 b b: a short
    copy, count bb + 2, offset next byte - 0x100. Returns (output, position after)."""
    out = bytearray()
    bp = 0
    n = len(data)

    def bit():
        nonlocal bp, pos
        cf = bp & 1
        bp >>= 1
        if bp == 0:
            ax = data[pos] | data[pos + 1] << 8
            pos += 2
            cf = ax & 1
            bp = (ax >> 1) | 0x8000
        return cf

    while pos < n:
        if bit():
            out.append(data[pos])
            pos += 1
            continue
        if bit():
            w = data[pos] | data[pos + 1] << 8
            pos += 2
            off = (w >> 3) - 0x2000
            count = w & 7
            if not count:
                count = data[pos]
                pos += 1
                if not count:
                    break
        else:
            count = bit() << 1
            count |= bit()
            off = data[pos] - 0x100
            pos += 1
        src = len(out) + off
        for k in range(count + 2):
            out.append(out[src + k])
    return bytes(out), pos


def _rle(screen, src, x1, y1, width):
    """0x71b: run-length codes into the rectangle that starts at (x1, y1), `width` wide."""
    di = y1 * W + x1
    cx = width
    i = 0
    while i < len(src):
        a = src[i]
        i += 1
        if not a:
            return
        if a & 0x80:
            n = a & 0x3F
            if a & 0x40:
                val = src[i]
                i += 1
                for _ in range(n):
                    if 0 <= di < W * H:
                        screen[di] = val
                    di += 1
                    cx -= 1
                    if not cx:
                        cx = width
                        di += W - width
            else:
                for _ in range(n):
                    if 0 <= di < W * H:
                        screen[di] = src[i]
                    i += 1
                    di += 1
                    cx -= 1
                    if not cx:
                        cx = width
                        di += W - width
        else:
            while a >= width:
                di += W
                a -= width
            if a >= cx:
                di += W + cx - width
                a -= cx
                cx = width
            cx -= a
            di += a


def _record(screen, d, p):
    w0, y1, x2, y2, size = struct.unpack_from("<5H", d, p)
    mode, x1 = w0 >> 14, w0 & 0x3FFF
    data = d[p + 10:p + 10 + size]
    width, rows = x2 + 1 - x1, y2 + 1 - y1
    if mode == 2:
        _rle(screen, data, x1, y1, width)
    elif mode == 3:
        _rle(screen, lz(data)[0], x1, y1, width)
    else:
        block = lz(data)[0]
        for r in range(rows):
            o = (y1 + r) * W + x1
            row = block[r * width:(r + 1) * width]
            if mode == 1:
                screen[o:o + len(row)] = row
            else:
                for k, b in enumerate(row):
                    screen[o + k] ^= b
    return p + 10 + size


def decode(data):
    """(palette as 256 (r, g, b) 8-bit, [frames: 64000 bytes each]); frame 0 is the first
    picture."""
    pal = [tuple(min(255, c * 255 // 63) for c in data[3 * k:3 * k + 3]) for k in range(256)]
    n = struct.unpack_from("<H", data, 0x300)[0]
    first, _ = lz(data[0x302:0x302 + n])
    screen = bytearray(first[:W * H].ljust(W * H, b"\0"))
    frames = [bytes(screen)]
    p = 0x302 + n
    while p + 2 <= len(data):
        count = struct.unpack_from("<H", data, p)[0]
        p += 2
        if count == 0xFFFF:
            break
        for _ in range(count):
            p = _record(screen, data, p)
        frames.append(bytes(screen))
    return pal, frames
