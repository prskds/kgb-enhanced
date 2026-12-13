"""Unpack an LZEXE 0.91 packed DOS executable (KGBPRG.EXE). Development aid only.

    py -3 tools/unlzexe.py kgb_original/KGBPRG.EXE out.bin

The output is the raw load image (no MZ header, relocations not applied: segment
constants in the code are relative to the load segment, e.g. DS = 0x705 -> offset 0x7050).
"""
import struct
import sys


def unlzexe_bytes(d, verbose=False):
    h = struct.unpack('<14H', d[:0x1c])
    if d[0x1c:0x20] != b'LZ91':
        raise ValueError("not an LZEXE 0.91 file")
    hdr = h[4]
    cs = h[0x0b]
    base = (cs + hdr) << 4
    inf = struct.unpack('<8H', d[base:base + 16])  # ip,cs,sp,ss,comprsize(paras),incr,?,reloc?
    if verbose:
        print('inf', [hex(x) for x in inf])
    pos = (hdr + cs - inf[4]) << 4
    bits = d[pos] | d[pos + 1] << 8
    pos += 2
    cnt = 16

    def getbit():
        nonlocal bits, cnt, pos
        b = bits & 1
        bits >>= 1
        cnt -= 1
        if cnt == 0:
            bits = d[pos] | d[pos + 1] << 8
            pos += 2
            cnt = 16
        return b

    o = bytearray()
    while True:
        if getbit():
            o.append(d[pos])
            pos += 1
            continue
        if not getbit():
            ln = (getbit() << 1) | getbit()
            ln += 2
            span = d[pos] | 0xff00
            pos += 1
        else:
            span = d[pos]
            ln = d[pos + 1]
            pos += 2
            span |= ((ln & ~7) << 5) | 0xe000
            ln = (ln & 7) + 2
            if ln == 2:
                ln = d[pos]
                pos += 1
                if ln == 0:
                    break
                if ln == 1:
                    continue
                ln += 1
        span -= 0x10000
        for _ in range(ln):
            o.append(o[span])
    if verbose:
        print('unpacked', len(o), 'bytes; stream ended at', pos, 'of', len(d))
    return bytes(o), inf


def unlzexe(path, out=None):
    with open(path, 'rb') as f:
        img, inf = unlzexe_bytes(f.read(), verbose=out is not None)
    if out:
        with open(out, 'wb') as f:
            f.write(img)
    return img, inf


if __name__ == '__main__':
    unlzexe(sys.argv[1], sys.argv[2])
