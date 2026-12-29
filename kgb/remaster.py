"""The remaster: redrawn pictures (4x) applied as patches to the player's own game pictures.

A patch never holds a game picture. For each picture the game draws (a room's background, a
portrait's face in each talking frame, a full-screen picture) it holds the difference between
the redrawn picture and the original enlarged 4 times, filed under a fingerprint of the
original's pixels (`fingerprint`). Without the player's copy a patch is noise; with it, the game
adds the two back together at startup (Remaster.hires).

Patches live in `remaster/`, filed under the fingerprint:
  <fingerprint>.jpg   the colour difference + 128 (JPEG, quality 95, full colour resolution)
  <fingerprint>+.jpg  where a change is more than 127 levels: what the .jpg cannot hold, + 128
                      (pictures drawn anew; without it squares of the original show through)
  <fingerprint>.png   for pictures with transparency: half the difference in transparency + 128
                      (greyscale, lossless; differences up to 255 fit: a portrait's new soft
                      outline where the original was transparent)
  talking.txt         "<frame> <frame 00>" lines: a portrait's talking frame whose patch is
                      relative to its frame 00's redraw, moved by how the two originals differ
                      (the frames differ only around the mouth and eyes: much smaller patches)
Making and changing them (developers; numpy and Pillow; tools/remaster/README.md):

  py -3 -m kgb remaster export DIR      the pictures of every game copy found, at 1x, into DIR
  python tools/remaster/redraw.py DIR UP   redraw them (needs ComfyUI and its models)
  py -3 -m kgb remaster unpack UP       or: the redrawn pictures from the patches, to edit
  py -3 -m kgb remaster make DIR UP     the patches from those pairs, into remaster/
"""
import hashlib
import os

from . import ROOT
PATCH_DIR = os.path.join(ROOT, "remaster")
REDRAWN_DIR = os.path.join(ROOT, "redrawn")          # the Redrawn look (class Redrawn)
SCALE = 4


def have_patches(folder=PATCH_DIR):
    """The remaster's patches are here (a clone of the repo has none: the pictures stay the
    originals, and the settings do not offer them)."""
    try:
        return any(n.endswith(".jpg") for n in os.listdir(folder))
    except OSError:
        return False


def fingerprint(surf):
    """16 hex digits from the picture's size and RGBA pixels."""
    import pygame
    data = pygame.image.tostring(surf, "RGBA")
    h = hashlib.sha1(b"%dx%d:" % surf.get_size())
    h.update(data)
    return h.hexdigest()[:16]


_ABOVE = bytes(max(i - 128, 0) for i in range(256))
_BELOW = bytes(max(128 - i, 0) for i in range(256))


def apply_patch(big, rgb, alpha=None):
    """big (the original at 4x) + (rgb - 128), and for a picture with transparency, its alpha
    + 2 (alpha - 128) (alpha: the greyscale patch's bytes). Saturating blends: subtract where the
    patch is below 128, add where above."""
    import pygame
    out = big.copy()
    up = rgb.copy()
    up.fill((128, 128, 128), special_flags=pygame.BLEND_RGB_SUB)      # max(rgb - 128, 0)
    down = pygame.Surface(rgb.get_size(), 0, rgb)
    down.fill((128, 128, 128))
    down.blit(rgb, (0, 0), special_flags=pygame.BLEND_RGB_SUB)        # max(128 - rgb, 0)
    out.blit(down, (0, 0), special_flags=pygame.BLEND_RGB_SUB)
    out.blit(up, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
    if alpha is not None:
        n = len(alpha)
        for table, flag in ((_BELOW, pygame.BLEND_RGBA_SUB), (_ABOVE, pygame.BLEND_RGBA_ADD)):
            px = bytearray(4 * n)                                       # colour 0, alpha only
            px[3::4] = alpha.translate(table)
            a = pygame.image.frombuffer(bytes(px), rgb.get_size(), "RGBA")
            for _ in range(2):
                out.blit(a, (0, 0), special_flags=flag)
    return out


def moved(h0, big0, big):
    """Frame 00's redraw h0 moved by how a frame differs from frame 00 (both originals at 4x,
    RGBA): h0 - max(big0 - big, 0) + max(big - big0, 0), saturating (as `make` expects)."""
    import pygame
    up = big.copy()
    up.blit(big0, (0, 0), special_flags=pygame.BLEND_RGBA_SUB)
    down = big0.copy()
    down.blit(big, (0, 0), special_flags=pygame.BLEND_RGBA_SUB)
    out = h0.copy()
    out.blit(down, (0, 0), special_flags=pygame.BLEND_RGBA_SUB)
    out.blit(up, (0, 0), special_flags=pygame.BLEND_RGBA_ADD)
    return out


def taller(surf, size):
    """A picture (RGBA) with clear rows above it, up to `size`: a portrait may be redrawn taller
    than the original, which cut Guzenko's head off at the top."""
    import pygame
    w, h = surf.get_size()
    if size[0] != w or size[1] <= h or not surf.get_flags() & pygame.SRCALPHA:
        return surf
    out = pygame.Surface(size, pygame.SRCALPHA)
    out.blit(surf, (0, size[1] - h), special_flags=pygame.BLEND_RGBA_ADD)
    return out


class Remaster:
    """The patches found in remaster/, applied on demand and kept."""

    def __init__(self, folder=PATCH_DIR):
        self.folder = folder
        try:
            self.keys = {n[:-4] for n in os.listdir(folder) if n.endswith(".jpg")}
        except OSError:
            self.keys = set()
        self.rest = {k[:-1] for k in self.keys if k.endswith("+")}       # a second difference
        self.keys = {k for k in self.keys if not k.endswith("+")}
        self.bases = {}                               # talking frame -> its frame 00
        try:
            with open(os.path.join(folder, "talking.txt"), encoding="ascii") as f:
                for line in f:
                    k = line.split()
                    if len(k) == 2:
                        self.bases[k[0]] = k[1]
        except OSError:
            pass
        self._first = {}                              # frame's key -> (frame 00, its key)
        self._done = {}

    def family(self, frames):
        """A portrait's talking frames (1x, frame 00 first): their patches may need frame 00."""
        if self.bases and frames:
            k0 = fingerprint(frames[0])
            for f in frames[1:]:
                self._first[fingerprint(f)] = (frames[0], k0)

    def __bool__(self):
        return bool(self.keys)

    def take(self, surf):
        """hires(surf), not kept here: for pictures shown once, which their user keeps."""
        key = fingerprint(surf)
        out = self.hires(surf, key)
        self._done.pop(key, None)
        return out

    def hires(self, surf, key=None, room=None):
        """The redrawn picture (4x) for a 1x picture, or None when there is no patch for it.
        `room`: where a character stands (for Redrawn)."""
        import pygame
        key = key or fingerprint(surf)
        if key in self._done:
            return self._done[key]
        out = None
        if key in self.keys:
            try:
                rgb = pygame.image.load(os.path.join(self.folder, key + ".jpg"))
                apath = os.path.join(self.folder, key + ".png")
                alpha = None
                if os.path.exists(apath):
                    a = pygame.image.load(apath)
                    alpha = pygame.image.tobytes(a, "RGB")[0::3]
                src = surf.convert_alpha() if alpha is not None else surf.convert()
                big = pygame.transform.scale(src, (surf.get_width() * SCALE, surf.get_height() * SCALE))
                small, big = big.get_size(), taller(big, rgb.get_size())
                if key in self.bases:                 # relative to frame 00's redraw
                    first, k0 = self._first.get(key.partition("@")[0], (None, None))
                    h0 = self.hires(first, self.bases[key]) if k0 == self.bases[key].partition("@")[0] else None
                    if h0 is None or first.get_size() != surf.get_size():
                        raise OSError("no frame 00")
                    big = moved(h0, taller(pygame.transform.scale(first.convert_alpha(), small), big.get_size()),
                                taller(pygame.transform.scale(surf.convert_alpha(), small), big.get_size()))
                if rgb.get_size() == big.get_size() and (alpha is None or len(alpha) == big.get_width() * big.get_height()):
                    out = apply_patch(big, rgb.convert(), alpha)
                    if key in self.rest:
                        rest = pygame.image.load(os.path.join(self.folder, key + "+.jpg"))
                        if rest.get_size() == out.get_size():
                            out = apply_patch(out, rest.convert())
            except (pygame.error, OSError):
                out = None
        self._done[key] = out
        return out


class Redrawn(Remaster):
    """The Redrawn look: pictures drawn anew, as patches of the same kind in redrawn/. A character
    drawn for one room has "<fingerprint>@<room>" ("@<chapter>.<room>" where two chapters use the
    same figure and room number for different places), a portrait with other clothes in one chapter
    "<fingerprint>@c<chapter>" (Savinkov on the boat); whatever is not drawn anew yet comes from
    `base`, the sharper pictures of remaster/."""

    def __init__(self, base, folder=REDRAWN_DIR):
        super().__init__(folder)
        self.base = base
        self.fronts = {}                              # what stands in front of a figure (front)
        self.grounds = {}                             # where a figure touches the floor (ground)
        try:
            with open(os.path.join(folder, "ground.txt"), encoding="ascii") as f:
                for line in f:
                    k = line.split()
                    n = [float(v) for v in k[1:]]
                    if n and len(n) % 4 == 0:
                        self.grounds[k[0]] = [tuple(n[i:i + 4]) for i in range(0, len(n), 4)]
        except (OSError, ValueError):
            pass

    def __bool__(self):
        return bool(self.keys) or bool(self.base)

    def family(self, frames):
        super().family(frames)
        self.base.family(frames)

    def take(self, surf):
        out = super().take(surf)
        self.base._done.pop(fingerprint(surf), None)
        return out

    def hires(self, surf, key=None, room=None, chapter=None):
        key = key or fingerprint(surf)
        for k in ("%s@%s.%s" % (key, chapter, room), "%s@%s" % (key, room), key):
            out = super().hires(surf, k) if k in self.keys else None
            if out is not None:
                return out
        return self.base.hires(surf, key)

    def ground(self, surf):
        """Where a figure touches the floor, for its shadow there (ground.txt: "<fingerprint>
        x y rx ry ...", ovals in the figure's own pixels). Empty for one behind a table, in bed."""
        return self.grounds.get(fingerprint(surf), ()) if self.grounds else ()

    def front(self, surf, room=None, chapter=None, x=None):
        """For a figure that stands behind things of its room: white, its alpha what shows of the
        figure beside them ("<fingerprint>@<room>.front.png", grey), at 4x. None without one. What
        slides (the painting, chapter 4) has one for each place `x`: "...@<room>,<x>.front.png"."""
        import pygame
        key, (w, h) = fingerprint(surf), surf.get_size()
        for k in ("%s@%s,%s" % (key, room, x), "%s@%s.%s" % (key, chapter, room), "%s@%s" % (key, room)):
            if k not in self.fronts:
                name, out = os.path.join(self.folder, k + ".front.png"), None
                if os.path.exists(name):
                    grey = pygame.image.load(name)
                    if grey.get_size() == (w * SCALE, h * SCALE):
                        px = bytearray([255]) * (4 * grey.get_width() * grey.get_height())
                        px[3::4] = pygame.image.tostring(grey, "RGB")[::3]
                        out = pygame.image.frombuffer(bytes(px), grey.get_size(), "RGBA")
                self.fronts[k] = out
            if self.fronts[k] is not None:
                return self.fronts[k]
        return None


# ---- making patches (developers) ----
def frame_surface(spr, pal, color=0):
    """A bank frame (w, h, stride, pixels; index 0 clear) as RGBA, its colours moved by
    `color`. None for an empty frame."""
    import pygame
    if spr is None or not spr.pixels or spr.w <= 0 or spr.h <= 0:
        return None
    out = bytearray(spr.w * spr.h * 4)
    px, st = spr.pixels, spr.stride
    for y in range(spr.h):
        for x in range(spr.w):
            c = px[y * st + x]
            if c:
                r, g, b = pal[(c + color) & 0xff]
                o = (y * spr.w + x) * 4
                out[o:o + 4] = bytes((r, g, b, 255))
    return pygame.image.frombuffer(bytes(out), (spr.w, spr.h), "RGBA").copy()


def sprite_surface(pack, part, pal):
    """A layout part's frame as the room draws it (shrunk, its colours moved), before any
    mirroring: RGBA, clear where the frame is. None for an empty frame."""
    return frame_surface(pack.sprite(part.bank, part.frame, part.shrink), pal, part.color)


def panel_surface(panel, pal):
    """The panel under the view (TAB.SCR's rows from VIEW_H down), as the game shows it."""
    import pygame
    from .engine import SCREEN_H, SCREEN_W, VIEW_H
    s = pygame.Surface((SCREEN_W, SCREEN_H - VIEW_H), depth=8)
    s.set_palette([tuple(c) for c in pal])
    s.get_buffer().write(bytes(panel[SCREEN_W * VIEW_H:SCREEN_W * SCREEN_H]), 0)
    return s.convert(24)


def title_pieces(frames, chapter, pal):
    """[(RGBA surface, x, y)] of a chapter's title in the intro picture's palette: 'KGB' (or the
    CD's 'CONSPIRACY'), 'Chapter' and the digit, from POLTIT.ANC frames (sub_16e1, DS 0x894)."""
    if not frames:
        return []
    wide = frames[0].w > 200                          # CSPPRG: 'CONSPIRACY' at x 1
    out = []
    for i, x, y in ((0, 1 if wide else 104, 25), (1, 48, 86), (chapter + 1, 246, 86)):
        if i < len(frames):
            img = frame_surface(frames[i], pal)
            if img is not None:
                out.append((img, x, y))
    return out


def people_parts(room, hide, show):
    """[(index, part)] the characters a room draws with these hide and show sets (as
    pac.render_room picks them), in drawing order; shadow parts left out."""
    out = []
    for i, p in enumerate(room.parts):
        if p.sprite_word & 0x3FF in show and not p.shade:
            out.append((i, p))
    return out


def pictures(game):
    """(name, 1x surface) of every picture the remaster covers in one game copy: each room's
    background without characters, every character's sprite in each room, the panel, every
    object of the inventory, every talking frame of every portrait, the full-screen pictures, the
    opening's (Cryo's logo as it builds up, the title's frames). Drawn exactly as the game draws them, so the fingerprints match."""
    import pygame
    from .display import Portrait
    from .engine import PORTRAITS, SCREEN_W, VIEW_H
    from .pac import Pack, render_room
    pal = game.ui_palette()
    panel, _ = game.load_background("TAB")
    for ch in game.chapter_numbers():
        pack = Pack(game.read("CHAP%d.PAC" % ch))
        for room in range(1, pack.room_count + 1):
            try:
                buf = bytearray(panel)
                zones = pack.room(room).zones
                hide = {z.character[1] for z in zones if z.character}
                render_room(pack, room, buf, hide=hide, show=set(), palette=pal, dark=0, bottom=VIEW_H)
            except Exception:
                continue
            s8 = pygame.Surface((SCREEN_W, VIEW_H), depth=8)
            s8.set_palette([tuple(c) for c in pal])
            s8.get_buffer().write(bytes(buf[:SCREEN_W * VIEW_H]), 0)
            if len(set(bytes(buf[:SCREEN_W * VIEW_H]))) < 4:
                continue                              # an empty slot in the pack
            yield "room%d_%03d" % (ch, room), s8.convert(24)
            for i, part in enumerate(pack.room(room).parts):
                if part.sprite_word & 0x3FF in hide and not part.shade:
                    tile = sprite_surface(pack, part, pal)
                    if tile is not None:
                        yield "spr%d_%03d_%02d" % (ch, room, i), tile
    yield "panel", panel_surface(panel, pal)
    from .engine import CHAPTER_PICTURES
    banks = [game.title_bank()]
    try:
        own = game.load_bank("POLTIT")                # the CD's own 'CONSPIRACY' too
        if own and own[0].w > 200:
            banks.append(own)
    except Exception:
        pass
    for ch in game.chapter_numbers():
        try:
            _, ppal = game.load_background(CHAPTER_PICTURES[(ch - 1) % 4])
        except Exception:
            continue
        ppal = [tuple(c) for c in ppal]
        for b, frames in enumerate(banks):
            for i, (img, _, _) in enumerate(title_pieces(frames, ch, ppal)):
                yield "title%d_%d%s" % (ch, i, "c" if b else ""), img
    for ch in game.chapter_numbers():
        try:
            bank = game.load_bank("OB%d" % ch)
        except Exception:
            continue
        for n, f in enumerate(bank, 1):
            obj = frame_surface(f, pal)
            if obj is not None:
                yield "obj%d_%03d" % (ch, n), obj
    seen = set()
    for ch in game.chapter_numbers():
        for name in PORTRAITS.get(ch, ()):
            if name in seen:
                continue
            seen.add(name)
            try:
                p = Portrait(game.read(name + ".SQX"), pal)
            except Exception:
                continue
            for k, face in enumerate(p.talking):
                yield "face_%s_%02d" % (name, k), face
    for n in sorted(os.listdir(game.root)):
        if n.upper().endswith(".SCR") and n.upper() != "TAB.SCR":
            try:
                pix, ppal = game.load_background(n[:-4])
            except Exception:
                continue
            s = pygame.Surface((SCREEN_W, 200), depth=8)
            s.set_palette([tuple(c) for c in ppal])
            s.get_buffer().write(bytes(pix[:SCREEN_W * 200]).ljust(SCREEN_W * 200, b"\0"), 0)
            yield "scr_%s" % n[:-4].upper(), s.convert(24)
    from .title import cryo_logos, title_frames
    for n, img in enumerate(cryo_logos(game)):
        yield "cryo_%02d" % n, img
    for n, img in enumerate(title_frames(game)[2]):
        yield "sek_%02d" % n, img


def export(folder, games):
    """Every picture of these copies into folder as <name>__<fingerprint>.png, once each."""
    import pygame
    os.makedirs(folder, exist_ok=True)
    done, count = set(), 0
    for game in games:
        for name, surf in pictures(game):
            key = fingerprint(surf)
            if key in done:
                continue
            done.add(key)
            pygame.image.save(surf, os.path.join(folder, "%s__%s.png" % (name, key)))
            count += 1
    return count


def unpack(folder, games, patches=PATCH_DIR):
    """The redrawn picture of every picture that has a patch, as the game shows it, into folder
    as <name>__<fingerprint>.png: the starting point for changing a few of them (then `make`)."""
    import pygame
    os.makedirs(folder, exist_ok=True)
    rm = Remaster(patches)
    done, count = set(), 0
    for game in games:
        pics = list(pictures(game))
        faces = {}
        for name, surf in pics:
            if name.startswith("face_"):
                faces.setdefault(name.rsplit("_", 1)[0], []).append(surf)
        for frames in faces.values():
            rm.family(frames)
        for name, surf in pics:
            key = fingerprint(surf)
            if key in done:
                continue
            done.add(key)
            hi = rm.hires(surf, key)
            if hi is not None:
                pygame.image.save(hi, os.path.join(folder, "%s__%s.png" % (name, key)))
                count += 1
    return count


def make(src, up, out=PATCH_DIR, quality=95, rest=False):
    """A patch for every picture in src that has its redrawn version (same file name) in up.
    JPEG with full colour resolution (4:4:4): lossy WebP halves the colour resolution, which
    broke the noisy pictures into blocks and smeared their colours. The same pictures give the
    same files again, so remaking all of them changes only the patches of changed pictures.
    `rest`: what goes past 127 levels into a second patch (pictures drawn anew need it)."""
    import numpy as np
    from PIL import Image
    os.makedirs(out, exist_ok=True)
    made, clipped = 0, 0
    names = [n for n in sorted(os.listdir(src)) if "__" in n and os.path.exists(os.path.join(up, n))]
    firsts, bases = {}, {}                 # portrait -> (frame 00's 1x, its redraw as the game
    for name in names:                     # rebuilds it); frame -> frame 00
        key = name.rsplit("__", 1)[1][:-4]
        one = Image.open(os.path.join(src, name))
        alpha = one.mode == "RGBA"
        mode = "RGBA" if alpha else "RGB"
        a = np.asarray(one.convert(mode)).astype(np.int16)
        b = np.asarray(Image.open(os.path.join(up, name)).convert(mode)).astype(np.int16)
        big = a.repeat(SCALE, 0).repeat(SCALE, 1)
        more = b.shape[0] - big.shape[0]
        if alpha and more > 0 and more % SCALE == 0:   # drawn taller (see taller)
            big = np.pad(big, ((more, 0), (0, 0), (0, 0)))
        if b.shape != big.shape:
            print("size differs, skipped:", name, b.shape, big.shape)
            continue
        family = name.split("__")[0].rsplit("_", 1)[0] if name.startswith("face_") and alpha else None
        first = firsts.get(family)
        if first is not None and first[0].shape == big.shape:
            big0, h0, k0 = first
            big = np.clip(np.clip(h0 - np.maximum(big0 - big, 0), 0, 255) + np.maximum(big - big0, 0), 0, 255)
            bases[key] = k0
        d = b[..., :3] - big[..., :3] + 128
        clipped += int(((d < 0) | (d > 255)).sum())
        jpg = os.path.join(out, key + ".jpg")
        Image.fromarray(d.clip(0, 255).astype(np.uint8), "RGB").save(
            jpg, quality=quality, subsampling=0, optimize=True)
        more = d - d.clip(0, 255) + 128
        rpath = os.path.join(out, key + "+.jpg")
        if rest and int((abs(more - 128).max(-1) > 6).sum()) > 8:
            Image.fromarray(more.clip(0, 255).astype(np.uint8), "RGB").save(
                rpath, quality=quality, subsampling=0, optimize=True)
        else:
            rpath = None
        apath = os.path.join(out, key + ".png")
        if alpha:
            da = (np.round((b[..., 3] - big[..., 3]) / 2) + 128).clip(0, 255)
            Image.fromarray(da.astype(np.uint8), "L").save(apath, optimize=True)
        elif os.path.exists(apath):
            os.remove(apath)
        if family and first is None:       # frame 00: its redraw as apply_patch rebuilds it
            got = np.asarray(Image.open(jpg).convert("RGB")).astype(np.int16)
            h0 = big.copy()
            h0[..., :3] = np.clip(np.clip(big[..., :3] - np.maximum(128 - got, 0), 0, 255) + np.maximum(got - 128, 0), 0, 255)
            if rpath:
                got = np.asarray(Image.open(rpath).convert("RGB")).astype(np.int16)
                h0[..., :3] = np.clip(np.clip(h0[..., :3] - np.maximum(128 - got, 0), 0, 255) + np.maximum(got - 128, 0), 0, 255)
            ga = da.astype(np.int16)
            for step in (-np.maximum(128 - ga, 0),) * 2 + (np.maximum(ga - 128, 0),) * 2:
                h0[..., 3] = np.clip(h0[..., 3] + step, 0, 255)
            firsts[family] = (big, h0, key)
        made += 1
    with open(os.path.join(out, "talking.txt"), "w", encoding="ascii", newline="\n") as f:
        f.writelines("%s %s\n" % kv for kv in sorted(bases.items()))
    return made, clipped
