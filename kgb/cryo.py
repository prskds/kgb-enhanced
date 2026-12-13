"""The two LZ-style decompressors used by KGB (1992).

Both were reconstructed from the game's own routines in KGBPRG.EXE
(variant A @0x619f, variant B @0x625d). See docs/FORMATS.md.
"""


class DecodeError(Exception):
    pass


class _Reader:
    """Bit/byte reader: flag bits come LSB-first from little-endian 16-bit words."""

    def __init__(self, data, pos):
        self.d = data
        self.pos = pos
        self.bp = 1

    def byte(self):
        try:
            v = self.d[self.pos]
        except IndexError:
            raise DecodeError("read past end of data")
        self.pos += 1
        return v

    def word(self):
        try:
            v = self.d[self.pos] | (self.d[self.pos + 1] << 8)
        except IndexError:
            raise DecodeError("read past end of data")
        self.pos += 2
        return v

    def bit(self):
        cf = self.bp & 1
        self.bp >>= 1
        if self.bp == 0:  # sentinel consumed: refill, shifting the carry in at the top
            w = self.word()
            self.bp = (cf << 15) | (w >> 1)
            cf = w & 1
        return cf


def _copy(out, dist, count):
    if dist <= 0 or dist > len(out):
        raise DecodeError("back-reference outside output")
    if dist >= count:
        start = len(out) - dist
        out += out[start:start + count]
    else:  # overlapping copy
        for _ in range(count):
            out.append(out[-dist])


def decompress_a(data, start=2):
    """Variant A (.SQX, .SCR, .WRQ ...). Header at `start`: b0 b1 b2 n, then the stream.

    The 2 bytes before the header are an unexplained word and are skipped.
    Returns (decoded_bytes, end_position).
    """
    if len(data) < start + 4:
        raise DecodeError("too short")
    b0, b1, b2, n = data[start:start + 4]
    if sorted((b0, b1, b2)) != [0, 1, 2] or not 3 <= n <= 7:
        raise DecodeError("bad variant-A header %r" % (bytes(data[start:start + 4]),))
    r = _Reader(data, start + 4)
    out = bytearray()
    lowmask = (1 << n) - 1
    while True:
        if r.bit() == 0:
            act = b0
        else:
            act = b1 if r.bit() == 0 else b2
        if act == 0:  # literal
            out.append(r.byte())
        elif act == 1:  # short match: 2 flag bits = count-2, 1 byte = 256-distance
            c = r.bit() << 1
            c |= r.bit()
            _copy(out, 0x100 - r.byte(), c + 2)
        else:  # long match: low n bits = count, high bits = distance
            w = r.word()
            off = (w >> n) | ((0xFFFF << (16 - n)) & 0xFFFF)
            c = w & lowmask
            if c == 0:
                c = r.byte()
                if c == 0:
                    break  # end marker
            _copy(out, 0x10000 - off, c + 2)
    return bytes(out), r.pos


def decompress_b(data, start=0):
    """Variant B (compressed sprite blocks in .ANC). No header. Returns (bytes, end_position)."""
    r = _Reader(data, start)
    out = bytearray()
    while True:
        if r.bit():
            out.append(r.byte())
            continue
        if r.bit():  # long match
            w = r.word()
            rot = ((w << 2) | (w >> 14)) & 0xFFFF
            ax = (((rot & 0xFF) << 8) | (rot >> 8)) | 0xFC00
            c = w & 0x3F
            if c == 0:
                c = r.byte()
                if c == 0:
                    break
            dist = 0x10000 - ax
        else:  # short match
            c = (r.bit() << 2) | (r.bit() << 1) | r.bit()
            dist = 0x100 - r.byte()
        _copy(out, dist, c + 2)
    return bytes(out), r.pos
