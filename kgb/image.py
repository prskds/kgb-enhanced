"""Tiny image helpers (stdlib only): palettes, PPM for Tk, PNG export, sprite atlases."""
import struct
import zlib


def vga6_to_rgb(raw768):
    """256-colour VGA palette with 6-bit components -> list of (r, g, b) 8-bit tuples."""
    out = []
    for i in range(256):
        r, g, b = raw768[i * 3:i * 3 + 3]
        out.append((((r << 2) | (r >> 4)) & 255, ((g << 2) | (g >> 4)) & 255, ((b << 2) | (b >> 4)) & 255))
    return out


def indexed_to_rgb(pixels, palette, transparent=None, key=(255, 0, 255)):
    """Indexed bytes -> packed RGB bytes. If `transparent` is an index it is drawn as `key`."""
    table = [bytes(c) for c in palette]
    if transparent is not None:
        table[transparent] = bytes(key)
    return b"".join([table[p] for p in pixels])


def rgb_to_ppm(rgb, w, h):
    """Binary PPM (P6): Tk 8.6 PhotoImage(data=...) reads this natively, no Pillow needed."""
    return b"P6 %d %d 255\n" % (w, h) + rgb


def write_png(path, w, h, pixels, palette, transparent=None):
    """Write an 8-bit indexed PNG (with optional transparent colour index)."""
    def chunk(tag, body):
        c = struct.pack(">I", len(body)) + tag + body
        return c + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF)
    plte = b"".join(bytes(c) for c in palette)
    rows = b"".join(b"\x00" + bytes(pixels[y * w:(y + 1) * w]) for y in range(h))
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 3, 0, 0, 0))
    png += chunk(b"PLTE", plte)
    if transparent is not None:
        png += chunk(b"tRNS", bytes(255 if i != transparent else 0 for i in range(256)))
    png += chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)


def atlas(frames, max_width=640, gap=2, fill=0):
    """Pack frames (objects with .w .h .stride .pixels) into one indexed sheet.

    Returns (pixels, width, height). Unused area is colour index `fill`.
    """
    placed = []
    x = y = row_h = 0
    for f in frames:
        if not f.pixels:
            continue
        if x + f.w > max_width and x:
            x, y, row_h = 0, y + row_h + gap, 0
        placed.append((x, y, f))
        x += f.w + gap
        row_h = max(row_h, f.h)
    width = max_width if placed else 1
    height = y + row_h if placed else 1
    sheet = bytearray([fill]) * (width * height)
    for px, py, f in placed:
        for ry in range(f.h):
            src = f.pixels[ry * f.stride:ry * f.stride + f.w]
            o = (py + ry) * width + px
            sheet[o:o + f.w] = src
    return bytes(sheet), width, height
