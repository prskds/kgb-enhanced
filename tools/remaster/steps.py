"""The picture steps of the redraw that need no AI model (numpy, Pillow, scipy)."""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage


# ---- transparency ----
def spread(rgba, steps=12):
    """The colours carried past the edge into the transparent area (so the upscalers draw no
    dark fringe); RGB."""
    a = np.asarray(rgba).astype(np.float32)
    col, have = a[..., :3].copy(), a[..., 3] > 0
    col[~have] = 0
    H, W = have.shape
    for _ in range(steps):
        p = np.pad(col, ((1, 1), (1, 1), (0, 0))); h = np.pad(have.astype(np.float32), 1)
        sh = [(dy, dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1)]
        s = sum(p[1 + dy:1 + dy + H, 1 + dx:1 + dx + W] * h[1 + dy:1 + dy + H, 1 + dx:1 + dx + W, None] for dy, dx in sh)
        n = sum(h[1 + dy:1 + dy + H, 1 + dx:1 + dx + W] for dy, dx in sh)
        new = ~have & (n > 0)
        col[new] = s[new] / n[new, None]
        have = have | new
    return Image.fromarray(col.clip(0, 255).astype(np.uint8))


def tighten(mask, k=3.0):
    """A smoothly enlarged outline made crisp again: about 2 pixels of soft edge at 4x."""
    m = np.asarray(mask).astype(np.float32) / 255
    return Image.fromarray((((m - 0.5) * k + 0.5).clip(0, 1) * 255).astype(np.uint8))


# ---- dithering ----
SIM = 40.0
UNDITHER_PARAMS = {"A": (1, 22.0, 1), "M": (1, 28.0, 2), "B": (2, 32.0, 2)}   # radius, range sigma, passes


def _shifts(a, r):
    h, w = a.shape[:2]
    p = np.pad(a, ((r, r), (r, r)) + ((0, 0),) * (a.ndim - 2), mode="edge")
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dy or dx:
                yield dy, dx, p[r + dy:r + dy + h, r + dx:r + dx + w]


def _specks(rgb, op):
    """Isolated pixels (at most one similar neighbour): dither noise, not lines."""
    cnt = np.zeros(rgb.shape[:2], np.int32)
    for _, _, x in _shifts(np.dstack([rgb, op[..., None] * 1.0]), 1):
        cnt += (np.linalg.norm(x[..., :3] - rgb, axis=2) < SIM) & (x[..., 3] > 0)
    return (cnt <= 1) & op


def _bilateral(rgb, op, r, sig, centre_w=1.0):
    num = rgb * centre_w
    den = np.full(rgb.shape[:2], centre_w)
    for dy, dx, x in _shifts(np.dstack([rgb, op[..., None] * 1.0]), r):
        n, o = x[..., :3], x[..., 3]
        w = np.exp(-np.sum((n - rgb) ** 2, axis=2) / (2 * sig * sig)) * np.exp(-(dy * dy + dx * dx) / (2.0 * r * r)) * o
        num = num + n * w[..., None]
        den = den + w
    return num / den[..., None]


def undither(img, strength="A"):
    """Random dithering calmed at 1x: specks take their neighbours' colour, then an
    edge-keeping (bilateral) mean evens out the tones. Same mode back."""
    a = np.asarray(img)
    rgb = a[..., :3].astype(np.float64)
    op = a[..., 3] > 0 if a.shape[2] == 4 else np.ones(a.shape[:2], bool)
    r, sig, passes = UNDITHER_PARAMS[strength]
    s = _specks(rgb, op)
    with np.errstate(invalid="ignore", divide="ignore"):
        sm = _bilateral(rgb, op & ~s, 1, 60.0, centre_w=0.0)
    ok = np.isfinite(sm).all(axis=2) & s
    rgb[ok] = sm[ok]
    for _ in range(passes):
        rgb = _bilateral(rgb, op, r, sig)
    out = a.copy()
    out[..., :3] = np.where(op[..., None], rgb.round().clip(0, 255), a[..., :3]).astype(np.uint8)
    return Image.fromarray(out, img.mode)


# ---- heads ----
def scale2x(a):
    """Scale2x (EPX) on an HxWxC array: corners and diagonals filled in, nothing invented."""
    p = np.pad(a, ((1, 1), (1, 1), (0, 0)), mode="edge")
    E = a
    B, H, D, F = p[:-2, 1:-1], p[2:, 1:-1], p[1:-1, :-2], p[1:-1, 2:]
    eq = lambda x, y: np.all(x == y, axis=2)[..., None]
    go = ~eq(B, H) & ~eq(D, F)
    e0 = np.where(go & eq(D, B), D, E); e1 = np.where(go & eq(B, F), F, E)
    e2 = np.where(go & eq(D, H), D, E); e3 = np.where(go & eq(H, F), F, E)
    h, w = a.shape[:2]
    out = np.empty((2 * h, 2 * w, a.shape[2]), a.dtype)
    out[0::2, 0::2], out[0::2, 1::2], out[1::2, 0::2], out[1::2, 1::2] = e0, e1, e2, e3
    return out


def heads(rgba, head=13, pad=3):
    """Boxes (1x) around the heads in a sprite: skin-coloured blobs, their top rows."""
    a = np.asarray(rgba).astype(int)
    r, g, b, al = a[..., 0], a[..., 1], a[..., 2], a[..., 3]
    skin = (al > 0) & (r >= 110) & (r - g >= 35) & (r - b >= 20)
    lab, n = ndimage.label(skin, structure=np.ones((3, 3)))
    boxes = []
    for k, sl in enumerate(ndimage.find_objects(lab), 1):
        area = int((lab[sl] == k).sum())
        if area < 20:                                            # hands, fingers, specks
            continue
        y0, y1, x0, x1 = sl[0].start, sl[0].stop, sl[1].start, sl[1].stop
        if y1 - y0 < 6:
            continue
        y1 = min(y1, y0 + head)                                  # the top of the blob
        cols = np.where((lab[y0:y1, x0:x1] == k).any(0))[0]
        x0, x1 = x0 + cols.min(), x0 + cols.max() + 1
        if x1 - x0 > 18:                                         # wide: shoulders/arms; keep the
            mid = x0 + int(np.argmax((lab[y0:y0 + 3, x0:x1] == k).sum(0)))   # topmost part
            x0, x1 = max(x0, mid - 8), min(x1, mid + 9)
        boxes.append([max(0, x0 - pad), max(0, y0 - pad), min(a.shape[1], x1 + pad), min(a.shape[0], y1 + pad), area])
    boxes.sort(key=lambda b: -b[4])
    keep = []
    for b in boxes:
        if not any(b[0] < k[2] and k[0] < b[2] and b[1] < k[3] and k[1] < b[3] for k in keep):
            keep.append(b)
    return [[int(v) for v in b[:4]] for b in keep[:4]]


def head_mask(size, boxes, feather=5):
    m = Image.new("L", size, 0)
    d = ImageDraw.Draw(m)
    for b in boxes:
        d.rounded_rectangle([v * 4 for v in b], radius=10, fill=255)
    return m.filter(ImageFilter.GaussianBlur(feather))


def fix_heads(src, up, boxes):
    """Inside the head boxes, the original's pixels (Scale2x twice) instead of the upscale."""
    fixed = Image.fromarray(scale2x(scale2x(np.asarray(src.convert("RGBA"))))).convert("RGBA")
    out = Image.composite(fixed, up, head_mask(up.size, boxes))
    out.putalpha(up.getchannel("A"))
    return out


# ---- title letters ----
def _smooth_mask(m1):
    """1x bool mask -> 4x float mask, stair-steps rounded, edge sharp."""
    m = scale2x(scale2x(m1[..., None].astype(np.uint8)))[..., 0].astype(np.float32)
    v = ndimage.gaussian_filter(m, 2.0)
    peak = np.maximum(ndimage.maximum_filter(v, size=9), 1e-3)
    t = np.clip(0.5 * peak, 0.3, 0.5)                       # thin lines: half their own peak
    k = 1.0 / (1.5 * np.maximum(np.abs(np.gradient(v)[0]) + np.abs(np.gradient(v)[1]), 0.05))
    return np.clip((v - t) * k + 0.5, 0, 1)


def _fill_from(rgb, hole):
    w = (~hole).astype(np.float32)
    out = rgb.copy()
    for s in (3, 6, 12):                                     # widen until every hole pixel is reached
        num = ndimage.gaussian_filter(rgb * w[..., None], (s, s, 0))
        den = ndimage.gaussian_filter(w, s)[..., None]
        est = num / np.maximum(den, 1e-6)
        take = hole & (den[..., 0] > 1e-3) & (w == 0)
        out[take] = est[take]
        w = np.where(take, 1.0, w)
    return out


def smooth_outline(src, up, ink):
    """A title piece's dark outline redrawn as a smooth line over the upscaled colours, and its
    shape smoothed the same way."""
    s = np.asarray(src.convert("RGBA"))
    u = np.asarray(up.convert("RGBA")).astype(np.float32)
    ink_c = np.array(ink, np.float32)
    ink1 = np.all(s[..., :3] == np.array(ink, np.uint8), axis=2) & (s[..., 3] > 0)
    line, shape = _smooth_mask(ink1), _smooth_mask(s[..., 3] > 0)
    old = np.kron(ink1, np.ones((4, 4), bool))
    hole = ndimage.binary_dilation(old, iterations=2) | (u[..., 3] < 128)
    fill = _fill_from(u[..., :3], hole)
    rgb = fill * (1 - line[..., None]) + ink_c * line[..., None]
    return Image.fromarray(np.dstack([rgb, shape * 255]).round().clip(0, 255).astype(np.uint8), "RGBA")


# ---- Greenberg ----
def area_mask(size, box, radius=32, blur=4):
    """A soft rounded box (given at 1x) at the 4x size."""
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).rounded_rectangle([v * 4 for v in box], radius=radius, fill=255)
    return m.filter(ImageFilter.GaussianBlur(blur))


def lock_to_first(src0, up0, src, up, box):
    """A talking frame's redrawn area taken from frame 00 wherever its 1x pixels equal frame 00's
    (2 pixels of margin around any difference), so the area doesn't shimmer while he talks."""
    s0 = np.asarray(src0.convert("RGBA")).astype(int)
    s = np.asarray(src.convert("RGBA")).astype(int)
    area = Image.new("L", src.size, 0)
    ImageDraw.Draw(area).rounded_rectangle(box, radius=8, fill=255)
    diff = Image.fromarray((np.abs(s - s0).sum(2) > 0).astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(5))
    same = np.minimum(255 - np.asarray(diff), np.asarray(area)).astype(np.uint8)
    lock = Image.fromarray(same).resize(up0.size, Image.BICUBIC).filter(ImageFilter.GaussianBlur(2))
    return Image.composite(up0, up, lock)


def flat_logo(img, fine=16):
    """The Virgin Games logo (RGB) at 4x: the red box with its straight edges, the signature and
    the ring in white and the grey letters under the box, their outlines smoothed: each shape is
    blurred at `fine` times the size and cut again at half."""
    a = np.asarray(img).astype(int)
    h, w = a.shape[:2]
    size = (w * 4, h * 4)
    green = a[..., 1]                                  # white and grey have it, red and black none
    red = (a[..., 0] > 100) & (green < 40)
    ys, xs = np.where(red)
    base = np.zeros((h, w, 3), np.uint8)
    base[ys.min():ys.max() + 1, xs.min():xs.max() + 1] = a[red][0]
    out = Image.fromarray(base).resize(size, Image.NEAREST)
    under = np.arange(h)[:, None] > ys.max()

    def shape(mask, blur):
        big = Image.fromarray(mask.clip(0, 255).astype(np.uint8)).resize((w * fine, h * fine), Image.NEAREST)
        big = big.filter(ImageFilter.GaussianBlur(blur * fine)).point(lambda v: 255 if v > 127 else 0)
        return big.resize(size, Image.BOX)

    out.paste((255, 255, 255), (0, 0) + size, shape(np.where(under, 0, green), 0.95))
    letters = Image.fromarray(np.dstack([a, np.where(green > 150, 255, 0)]).astype(np.uint8), "RGBA")
    colour = spread(letters).convert("RGB").resize(size, Image.BICUBIC)
    out.paste(colour, (0, 0), shape(np.where(under & (green > 100), 255, 0), 0.6))
    return out
