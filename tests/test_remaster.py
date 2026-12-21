"""The remaster's patches (kgb/remaster.py): applying one gives back the redrawn picture."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame  # noqa: E402

from kgb.gamefiles import CONSPIRACY, find_game  # noqa: E402

CSP = find_game(CONSPIRACY)       # Conspiracy, the CD release (not in the repo)
from kgb.remaster import Remaster, fingerprint, pictures  # noqa: E402


def setUpModule():
    pygame.init()
    pygame.display.set_mode((1, 1))


class Patches(unittest.TestCase):
    def _patch(self, one, redrawn, folder, alpha=False):
        """What `make` writes, done with pygame: (redrawn - one at 4x) + 128 for the colours (as
        a PNG named .jpg: pygame loads by content, and lossless keeps the test exact), and for
        transparency half the difference + 128 in a greyscale .png."""
        w, h = redrawn.get_size()
        rgb = pygame.Surface((w, h))
        grey = pygame.Surface((w, h), depth=8)
        grey.set_palette([(i, i, i) for i in range(256)])
        for y in range(h):
            for x in range(w):
                a = one.get_at((x // 4, y // 4))
                b = redrawn.get_at((x, y))
                rgb.set_at((x, y), tuple(max(0, min(255, b[i] - a[i] + 128)) for i in range(3)))
                grey.set_at((x, y), max(0, min(255, round((b[3] - a[3]) / 2) + 128)))
        key = fingerprint(one)
        pygame.image.save(rgb, os.path.join(folder, key + ".png"))
        os.replace(os.path.join(folder, key + ".png"), os.path.join(folder, key + ".jpg"))
        if alpha:
            pygame.image.save(grey, os.path.join(folder, key + ".png"))

    def test_patch_gives_back_the_redraw(self):
        one = pygame.Surface((3, 2))
        for i, c in enumerate([(10, 20, 30), (200, 100, 0), (255, 255, 255),
                               (0, 0, 0), (90, 90, 200), (128, 7, 250)]):
            one.set_at((i % 3, i // 3), c)
        redrawn = pygame.Surface((12, 8))
        for y in range(8):
            for x in range(12):
                redrawn.set_at((x, y), ((x * 23 + y * 5) % 256, (x * 7) % 256, (255 - y * 30) % 256))
        with tempfile.TemporaryDirectory() as tmp:
            self._patch(one, redrawn, tmp)
            out = Remaster(tmp).hires(one)
        for y in range(8):
            for x in range(12):
                a, b, o = redrawn.get_at((x, y)), out.get_at((x, y)), one.get_at((x // 4, y // 4))
                for i in range(3):                       # exact, but where the difference didn't fit
                    if abs(a[i] - o[i]) <= 127:
                        self.assertEqual(a[i], b[i], (x, y, i))

    def test_patch_with_transparency(self):
        one = pygame.Surface((2, 2), pygame.SRCALPHA)
        one.fill((0, 0, 0, 0))
        one.set_at((0, 0), (200, 50, 50, 255))
        one.set_at((1, 1), (20, 220, 90, 255))
        redrawn = pygame.Surface((8, 8), pygame.SRCALPHA)
        for y in range(8):
            for x in range(8):
                o = one.get_at((x // 4, y // 4))
                redrawn.set_at((x, y), (max(0, o[0] - x), min(255, o[1] + y), o[2], (x * 37 + y * 11) % 256))
        with tempfile.TemporaryDirectory() as tmp:
            self._patch(one, redrawn, tmp, alpha=True)
            out = Remaster(tmp).hires(one)
        self.assertTrue(out.get_flags() & pygame.SRCALPHA)
        for y in range(8):
            for x in range(8):
                a, b = redrawn.get_at((x, y)), out.get_at((x, y))
                self.assertLessEqual(abs(a[3] - b[3]), 1, (x, y))          # alpha: within one step
                if a[3]:
                    self.assertEqual(tuple(a)[:3], tuple(b)[:3], (x, y))

    def test_no_patch_no_picture(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(Remaster(tmp).hires(pygame.Surface((4, 4))))
            self.assertFalse(Remaster(tmp))

    def test_fingerprints_follow_the_pixels(self):
        a, b = pygame.Surface((4, 4)), pygame.Surface((4, 4))
        self.assertEqual(fingerprint(a), fingerprint(b))
        b.set_at((1, 1), (1, 0, 0))
        self.assertNotEqual(fingerprint(a), fingerprint(b))

    @unittest.skipUnless(CSP, "needs the Conspiracy copy (conspiracy/)")
    def test_pictures_cover_rooms_faces_and_screens(self):
        names = [n for n, _ in pictures(find_game(CONSPIRACY))]
        self.assertIn("room1_044", names)                 # your office
        self.assertTrue(any(n.startswith("face_GREE_") for n in names))
        self.assertTrue(any(n.startswith("scr_") for n in names))
        self.assertTrue(any(n.startswith("spr1_") for n in names))  # the characters


class Enlarge(Remaster):
    """Patches that only enlarge: the remaster must then give back the original frame."""
    def __init__(self):
        self.keys = {"x"}

    def hires(self, surf, key=None):
        return pygame.transform.scale(surf, (surf.get_width() * 4, surf.get_height() * 4))



class Marked(Enlarge):
    """Patches that enlarge and mark one sub-pixel of every block with a colour of the picture's
    own: whose redraw lands where shows."""
    def hires(self, surf, key=None):
        big = super().hires(surf)
        n = int(fingerprint(surf), 16)
        pa = pygame.PixelArray(big)
        pa[1::4, 1::4] = (n & 0xFF, (n >> 8) & 0xFF, (n >> 16) & 0xFF, 255)
        del pa
        return big


@unittest.skipUnless(CSP, "needs the Conspiracy copy (conspiracy/)")
class Drawing(unittest.TestCase):
    def test_redraw_layer_puts_everything_in_its_place(self):
        from kgb.display import Display
        from kgb.engine import Engine, SCREEN_W, SCREEN_H
        eng = Engine(find_game(CONSPIRACY), 1)
        eng.messages.clear()
        eng.tail_effects.clear()
        d = Display(eng.game, animate=False)
        d._rm, d._rm_cache = Enlarge(), {}
        d.hires_k = k = 4
        checked = 0
        for room in (44, 49, 2, 5):                   # rooms with people in front of furniture
            eng.vm.enter_room(room)
            eng._travel = [room]
            eng._settle()
            eng.messages.clear()
            eng.tail_effects.clear()
            frame = d.compose(eng, (0, 0), None)
            win = pygame.Surface((SCREEN_W * k, SCREEN_H * k))
            win.blit(pygame.transform.scale(frame, win.get_size()), (0, 0))
            before = pygame.image.tostring(win, "RGB")
            d.draw_remaster(win, frame, k, 0, 0)
            self.assertEqual(before, pygame.image.tostring(win, "RGB"), room)
            checked += len(d._underlays) - 2          # less the room and the panel
        self.assertGreater(checked, 0)                # some characters were drawn
        eng.mode = "inventory"                        # Rukov and his things, and the panel
        frame = d.compose(eng, (0, 0), None)
        self.assertGreater(len(d._underlays), 2)
        win = pygame.Surface((SCREEN_W * k, SCREEN_H * k))
        win.blit(pygame.transform.scale(frame, win.get_size()), (0, 0))
        before = pygame.image.tostring(win, "RGB")
        d.draw_remaster(win, frame, k, 0, 0)
        self.assertEqual(before, pygame.image.tostring(win, "RGB"))


    def test_no_frame_is_left_to_the_originals(self):
        """Through the chapter's opening and a journey to another place (the room fading out,
        the picture, the panel coming in, the clock-hand wipe into the new room) every frame
        has its redraw layer, and with patches that only enlarge it gives the frame back
        (1 off at most: fades round)."""
        from kgb.display import Display
        from kgb.engine import Effect, Engine, SCREEN_W, SCREEN_H, TRAVEL_PICTURES
        eng = Engine(find_game(CONSPIRACY), 1)
        d = Display(eng.game, animate=False)
        d._rm, d._rm_cache = Enlarge(), {}
        d.hires_k = k = 2
        parts, name, t = set(), None, 0

        def check(t):
            frame = d.compose(eng, None, t)
            win = pygame.Surface((SCREEN_W * k, SCREEN_H * k))
            win.blit(pygame.transform.scale(frame, win.get_size()), (0, 0))
            a = pygame.image.tostring(win, "RGB")
            d.draw_remaster(win, frame, k, 0, 0)
            b = pygame.image.tostring(win, "RGB")
            self.assertLessEqual(max(abs(x - y) for x, y in zip(a[::7], b[::7])), 1, t)

        for step in range(1, 400):                    # the opening
            t = step * 50
            if step % 30 == 0 and name in ("text", None):
                eng.back()                            # a click, where one waits for it
            check(t)
            eff, name = eng.playing(t), None
            if eff and eff.parts:
                left = t - eff.start
                for name, ms in eff.parts:
                    if left < ms:
                        break
                    left -= ms
                parts.add(name)
        eng.messages.clear()
        here = eng.live_scene()
        eng.tail_effects.append(Effect("travel", here, to=(48, {}), picture=TRAVEL_PICTURES[0]))
        start = t + 50
        while eng.playing(t + 50) or t < start + 100:  # a journey: office to the street
            t += 50
            check(t)
            eff = eng.playing(t)
            if eff and eff.parts:
                left = t - eff.start
                for name, ms in eff.parts:
                    if left < ms:
                        break
                    left -= ms
                parts.add(name)
        self.assertTrue({"pic", "type", "out", "tab_in", "tab", "clock"} <= parts, parts)

    def test_found_box_objects_are_redrawn(self):
        """The box of what a search turned up (the cards on the counter in room 35) and its
        copy during the take: each object has its redraw, and the frames come back exact."""
        from kgb import vm as V
        from kgb.display import Display
        from kgb.engine import Engine, SCREEN_W, SCREEN_H
        eng = Engine(find_game(CONSPIRACY), 1, 35)
        eng.messages.clear()
        d = Display(eng.game, animate=False)
        d._rm, d._rm_cache = Enlarge(), {}
        d.hires_k = k = 2
        z = next(z for z in eng.room.zones if z.link == 71)
        eng.click((z.x1 + z.x2) // 2, (z.y1 + z.y2) // 2)
        while eng.messages:
            eng.click(160, 70)
        self.assertTrue(eng.found_box())

        def check(t, mouse=None):
            frame = d.compose(eng, mouse, t)
            win = pygame.Surface((SCREEN_W * k, SCREEN_H * k))
            win.blit(pygame.transform.scale(frame, win.get_size()), (0, 0))
            a = pygame.image.tostring(win, "RGB")
            d.draw_remaster(win, frame, k, 0, 0)
            self.assertLessEqual(max(abs(x - y) for x, y in zip(a, pygame.image.tostring(win, "RGB"))), 1, t)
            spots = [box for _, _, box in eng.found_spots(f)] if (f := eng.found or getattr(eng.playing(t), "found", None)) else []
            return [u for u in d._underlays for (bx1, by1, bx2, by2) in spots
                    if u[0].get_width() < SCREEN_W and bx1 - 2 <= u[2][0] <= bx2 and by1 - 2 <= u[2][1] <= by2]

        t = 100000
        self.assertTrue(check(t))                     # the cards' picture has its redraw
        _, _, (x1, y1, x2, y2) = eng.found_spots()[0]
        eng.click((x1 + x2) // 2, (y1 + y2) // 2)
        for step in range(1, 40):
            if eng.playing(t + step * 20) and eng.playing(t + step * 20).kind == "take":
                self.assertTrue(check(t + step * 20))
                break
        else:
            self.fail("no take")


    def test_room_changes_keep_each_room_on_its_own_part(self):
        """A door wipe, the diagonal sweep and the blind: where two rooms happen to have the
        same colour, the other room's redraw must not show through (stray dots in the old
        room before the transition reached them); the blind's rows, mirrored and shifted,
        show the new room's redraw, not its original."""
        from kgb.display import Display
        from kgb.engine import Effect, Engine, SCREEN_W, SCREEN_H, VIEW_H
        k = 4
        for kind in ("wipe", "diag", "unroll"):
            eng = Engine(find_game(CONSPIRACY), 1)
            eng.messages.clear()
            eng.tail_effects.clear()
            d = Display(eng.game, animate=False)
            d._rm, d._rm_cache = Marked(), {}
            d.hires_k = k

            def draw(frame):
                win = pygame.Surface((SCREEN_W * k, SCREEN_H * k))
                win.blit(pygame.transform.scale(frame, win.get_size()), (0, 0))
                d.draw_remaster(win, frame, k, 0, 0)
                return win

            here, to = eng.live_scene(), (42, {})
            alone = {}
            for name, scene in (("old", here), ("new", to)):
                frame = d.rgb(eng, eng.screen_for(scene))
                d._underlays, d._shades, d._frame = [], [], frame
                d._rm_active = True
                d._under_scene(eng, scene)
                alone[name] = draw(frame)
            d.compose(eng, None, 500)
            eng.tail_effects.append(Effect(kind, here, to=to, side=1))
            t, frames = 1000, 0
            while True:
                t += 40
                frame = d.compose(eng, None, t)
                if not eng.playing(t):
                    break
                frames += 1
                win = draw(frame)
                for name, m in zip(("old", "new"), d._fx_where):
                    ref = alone[name]
                    for y in range(0, VIEW_H, 5):
                        for x in range(y % 5, SCREEN_W, 5):
                            if m.get_at((x, y)):
                                p = (x * k + 1, y * k + 1)
                                self.assertEqual(win.get_at(p), ref.get_at(p), (kind, name, t, x, y))
                if kind == "unroll":                  # the blind's rows: the new room's redraw
                    for y, src in enumerate(d._fx_rows):
                        if src is None or y % 3:
                            continue
                        for x in range(y % 7, SCREEN_W, 7):
                            self.assertEqual(win.get_at((x * k + 1, y * k + 1)),
                                             alone["new"].get_at((x * k + 1, src * k + 1)), (t, x, y, src))
            self.assertGreater(frames, 3, kind)


class PieceCache(unittest.TestCase):
    def test_a_narrower_mask_is_not_served_its_piece(self):
        """The same redraw over the same pixels, first allowed on none of them (someone's first
        frame coming in), then on all: the second draw shows the redraw, not the empty piece
        made for the first (Rita, coming out of the cell into Verto's flat)."""
        from kgb.display import Display
        d = Display(find_game(CONSPIRACY), animate=False)
        k = 4
        frame = pygame.Surface((320, 200))
        frame.fill((10, 20, 30))
        ref = frame.subsurface((40, 40, 8, 8)).copy()
        hires = pygame.Surface((32, 32))
        hires.fill((200, 100, 50))
        none, every = pygame.mask.Mask((8, 8)), pygame.mask.Mask((8, 8), fill=True)
        for allow, want in ((none, (10, 20, 30)), (every, (200, 100, 50))):
            win = pygame.Surface((320 * k, 200 * k))
            win.blit(pygame.transform.scale(frame, win.get_size()), (0, 0))
            d._shades = []
            d._underlays = [(ref, hires, (40, 40), 0, 0, allow, ref)]
            d.draw_remaster(win, frame, k, 0, 0)
            self.assertEqual(tuple(win.get_at((40 * k + 5, 40 * k + 5)))[:3], want)

if __name__ == "__main__":
    unittest.main()
