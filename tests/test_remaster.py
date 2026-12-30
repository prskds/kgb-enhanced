"""The remaster's patches (kgb/remaster.py): applying one gives back the redrawn picture."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame  # noqa: E402

from kgb.display import slanted  # noqa: E402
from kgb.gamefiles import CONSPIRACY, find_game  # noqa: E402

CSP = find_game(CONSPIRACY)       # Conspiracy, the CD release (not in the repo)
from kgb.remaster import Remaster, fingerprint, pictures  # noqa: E402
from kgb.title import clean_letters  # noqa: E402


def setUpModule():
    pygame.init()
    pygame.display.set_mode((1, 1))

    # the settings of a new player, not those saved here by whoever plays
    from kgb import engine
    tmp = tempfile.TemporaryDirectory()
    unittest.addModuleCleanup(tmp.cleanup)
    unittest.addModuleCleanup(setattr, engine, "SAVE_DIR", engine.SAVE_DIR)
    engine.SAVE_DIR = tmp.name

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

    def test_redrawn_look_picks_the_room_then_any_then_the_sharper_one(self):
        from kgb.remaster import Redrawn
        one, other = pygame.Surface((2, 2), pygame.SRCALPHA), pygame.Surface((2, 1))
        one.fill((100, 100, 100, 255))
        other.fill((60, 60, 60))

        def redraw(surf, v):
            big = pygame.Surface((surf.get_width() * 4, surf.get_height() * 4), pygame.SRCALPHA)
            big.fill((v, v, v, 255))
            return big
        with tempfile.TemporaryDirectory() as old, tempfile.TemporaryDirectory() as new:
            self._patch(one, redraw(one, 110), old, alpha=True)
            self._patch(other, redraw(other, 70), old)
            self._patch(one, redraw(one, 140), new, alpha=True)
            key = fingerprint(one)
            for ext in (".jpg", ".png"):                         # the one for room 44 moves aside
                os.replace(os.path.join(new, key + ext), os.path.join(new, key + "@44" + ext))
            self._patch(one, redraw(one, 120), new, alpha=True)
            rm = Redrawn(Remaster(old), new)
            got = [rm.hires(one, room=44), rm.hires(one, room=45), rm.hires(one), rm.hires(other)]
            self.assertEqual([g.get_at((1, 1))[0] for g in got], [140, 120, 120, 70])
            self._patch(one, redraw(one, 90), new, alpha=True)   # room 44 of chapter 4 is another
            for ext in (".jpg", ".png"):                         # place than chapter 2's
                os.replace(os.path.join(new, key + ext), os.path.join(new, key + "@4.44" + ext))
            rm = Redrawn(Remaster(old), new)
            got = [rm.hires(one, room=44, chapter=c) for c in (4, 2)]
            self.assertEqual([g.get_at((1, 1))[0] for g in got], [90, 140])
            self.assertTrue(Redrawn(Remaster(old), os.path.join(new, "none")))

    def test_a_change_too_big_for_one_patch_uses_a_second(self):
        """Black drawn white is 255 levels, a patch holds 127: <fingerprint>+.jpg has the rest."""
        one, white = pygame.Surface((2, 1)), pygame.Surface((8, 4))
        white.fill((255, 255, 255))
        with tempfile.TemporaryDirectory() as folder:
            self._patch(one, white, folder)
            key = fingerprint(one)
            self.assertEqual(Remaster(folder).hires(one).get_at((0, 0))[:3], (127, 127, 127))
            rest = pygame.Surface((8, 4))
            rest.fill((255, 255, 255))                           # 127 more
            pygame.image.save(rest, os.path.join(folder, "rest.png"))
            os.replace(os.path.join(folder, "rest.png"), os.path.join(folder, key + "+.jpg"))
            rm = Remaster(folder)
            self.assertEqual(rm.keys, {key})
            self.assertEqual(rm.hires(one).get_at((0, 0))[:3], (254, 254, 254))

    def test_a_fine_edge_to_what_stands_in_front(self):
        """Redrawn: beside a chair in front of him, a figure ends at the redrawn chair's own edge,
        not in steps of the original's pixels; further in, the original's shape still counts."""
        from kgb.display import SCREEN_H, SCREEN_W, Display
        things = bytearray(SCREEN_W * SCREEN_H)
        for y in range(SCREEN_H):                     # the original's chair: x 10 and on
            for x in range(10, SCREEN_W):
                things[y * SCREEN_W + x] = 1
        size = (20 * 4, 20 * 4)
        man, room, front = (pygame.Surface(size, pygame.SRCALPHA) for _ in range(3))
        man.fill((0, 0, 250, 255))
        room.fill((250, 0, 0, 255))
        front.fill((255, 255, 255, 255))
        front.fill((255, 255, 255, 0), (42, 0, 38, 80))   # the redrawn one: half a pixel on
        front.fill((255, 255, 255, 0), (0, 0, 8, 80))     # (far from it: does not count)
        big, near = Display._behind_things(man, front, room, things, 0, 0, 20, 20)
        self.assertEqual([near.get_at((x, 5)) for x in range(6, 14)], [0, 0, 1, 1, 1, 1, 0, 0])
        self.assertEqual([tuple(big.get_at((x, 20)))[:3] for x in (4, 41, 43)],
                         [(0, 0, 250), (0, 0, 250), (250, 0, 0)])

    def test_the_look_changes_while_playing(self):
        """Settings > Graphics > Mode: Redrawn's pictures, then Enhanced's again."""
        from kgb.display import Display
        from kgb.engine import Engine

        class Plain:
            def __init__(self, v):
                self.v = v

            def front(self, surf, room=None, chapter=None, x=None):
                return None

            def __bool__(self):
                return True

            def hires(self, surf, key=None, room=None, chapter=None):
                big = pygame.Surface((surf.get_width() * 4, surf.get_height() * 4))
                big.fill((self.v, 0, 0))
                return big
        eng = Engine(CSP, 1, 44)
        eng.messages, eng.tail_effects = [], []
        d = Display(eng.game, animate=False)
        d.hires_k = 4
        d._rm, d._rm_new, d._rm_cache = Plain(50), Plain(200), {}
        seen = []
        for look in ("enhanced", "redrawn", "enhanced", "classic"):
            eng.options["graphics"] = look
            win = pygame.Surface((1280, 800))
            img = d.compose(eng)
            win.blit(pygame.transform.scale(img, (1280, 800)), (0, 0))
            d.draw_remaster(win, img, 4, 0, 0)
            seen.append(win.get_at((640, 40))[:3])
        self.assertEqual(seen[:3], [(50, 0, 0), (200, 0, 0), (50, 0, 0)])
        self.assertNotIn(seen[3], seen[:3])

    def test_the_little_pictures_are_the_redrawn_ones(self):
        """Redrawn: the panel's slot and the map's rooms come from the redrawn pictures; the other
        looks keep the original's."""
        from kgb.display import Display
        from kgb.engine import SLOT, Engine

        class Green:
            def front(self, surf, room=None, chapter=None, x=None):
                return None

            def __bool__(self):
                return True

            def hires(self, surf, key=None, room=None, chapter=None):
                big = pygame.Surface((surf.get_width() * 4, surf.get_height() * 4), pygame.SRCALPHA)
                big.fill((0, 250, 0, 255))
                return big
        eng = Engine(CSP, 1, 21)
        eng.messages, eng.tail_effects = [], []
        eng.visited = {19, 21}
        m = eng.map_room()
        thumb = next(p for p in eng.map_pack.room(m).parts
                     if eng.map_pack.sprite(p.bank, p.frame, p.shrink).w > 60 and p.y > 60 and p.x < 100)
        for look in ("redrawn", "enhanced"):
            d = Display(eng.game, animate=False)
            d.hires_k = 4
            d._rm = d._rm_new = Green()
            d._rm_cache = {}
            eng.options["graphics"] = look
            for mode in (None, "map", "inventory"):
                eng.mode = mode
                win = pygame.Surface((1280, 800))
                img = d.compose(eng)
                win.blit(pygame.transform.scale(img, (1280, 800)), (0, 0))
                d.draw_remaster(win, img, 4, 0, 0)
                at = [(SLOT[0] + (30 if mode else 6), SLOT[1] + 12)]
                if mode == "map":
                    at.append((thumb.x + 20, thumb.y + 12))
                for x, y in at:
                    got = win.get_at((x * 4 + 1, y * 4 + 1))[:3]
                    self.assertEqual(got[1] > 230 and got[0] < 30, look == "redrawn", (look, mode, x, y, got))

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


class Overlap(unittest.TestCase):
    def test_wall_beside_a_figure_shows_who_stands_behind(self):
        """A figure redrawn for its room has the room's wall where the original was wider: over
        somebody behind it that strip shows them. The wall's colour inside it stays."""
        import pygame
        from kgb.display import Display
        wall = pygame.Surface((160, 160))
        wall.fill((150, 80, 80))
        behind = wall.copy()
        behind.fill((20, 120, 30), (80, 0, 80, 160))             # somebody, on the right
        big = pygame.Surface((80, 80), pygame.SRCALPHA)          # 20 x 20 at (10, 10)
        big.fill((150, 80, 80, 255))
        big.fill((40, 40, 60, 255), (12, 12, 56, 56))            # the figure, 3 pixels slimmer
        big.fill((150, 80, 80, 255), (52, 36, 6, 6))             # a button as red as the wall
        out = Display._over_people(big, pygame.mask.Mask((20, 20), True), wall, behind, 10, 10)
        self.assertEqual(out.get_at((76, 40))[:3], (20, 120, 30))      # beside it: who is behind
        self.assertEqual(out.get_at((4, 40))[:3], (150, 80, 80))       # nobody there: the wall
        self.assertEqual(out.get_at((50, 50))[:3], (40, 40, 60))
        self.assertEqual(out.get_at((54, 38))[:3], (150, 80, 80))      # the button is his
        self.assertEqual(behind.get_at((40 + 50, 40 + 50))[:3], (40, 40, 60))    # now he is there too
        self.assertEqual(behind.get_at((40 + 76, 40 + 40))[:3], (20, 120, 30))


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

    def test_a_narrower_redrawn_face_has_the_room_beside_it(self):
        """Where a redrawn face ends before the original's does, the redrawn room shows (dark and
        shaded as there), never the original's pixels."""
        from kgb.display import SHADE, Display
        d = Display(find_game(CONSPIRACY), animate=False)
        room = pygame.Surface((1280, 596))
        room.fill((200, 160, 80))
        face = pygame.Surface((80, 80), pygame.SRCALPHA)    # 20x20: only its left half is the face
        face.fill((250, 10, 10, 255), (0, 0, 40, 80))
        dim = 255 - SHADE[3]
        for dark, band, want in ((0, None, (200, 160, 80)),
                                 (3, None, (100, 80, 40)),
                                 (0, (15, 100, 40, 60), tuple(v * dim // 255 for v in (200, 160, 80)))):
            out = d._own_outline(face, room, (10, 120), band, dark)
            self.assertEqual(tuple(out.get_at((10, 40))), (250, 10, 10, 255))
            got = out.get_at((70, 40))
            self.assertEqual(got.a, 255)
            for g, w in zip(got, want):
                self.assertAlmostEqual(g, w, delta=2)


class OnGround(unittest.TestCase):
    """An object of the inventory in Redrawn: no steps of the original's outline round it."""

    def made(self, spot=None):
        from kgb.display import Display
        ref = pygame.Surface((8, 8), depth=24)
        ref.fill((178, 142, 109))
        shape, allow = pygame.mask.Mask((8, 8)), pygame.mask.Mask((8, 8), fill=True)
        for x in range(2, 6):
            for y in range(2, 6):
                shape.set_at((x, y))
                ref.set_at((x, y), (90, 20, 20))
        if spot:
            ref.set_at(spot, (0, 0, 0))
        big = pygame.Surface((32, 32), pygame.SRCALPHA)
        big.fill((20, 60, 200, 255), (12, 12, 8, 8))   # drawn anew: smaller than the original's
        return big, Display._on_ground(big, ref, shape, allow, 0, 0)

    def test_the_ground_shows_where_the_new_outline_is_inside(self):
        _, out = self.made()
        self.assertEqual(tuple(out.get_at((9, 9))), (178, 142, 109, 255))
        self.assertEqual(tuple(out.get_at((15, 15))), (20, 60, 200, 255))

    def test_on_a_picture_it_stays_as_it_was(self):
        big, out = self.made((0, 7))
        self.assertIs(out, big)


@unittest.skipUnless(CSP, "needs the Conspiracy copy (conspiracy/)")
class GroundShadow(unittest.TestCase):
    """In Redrawn everyone who touches the floor has a soft shadow there."""

    def view(self, look, ground=True):
        from kgb.display import Display
        from kgb.engine import Engine
        from kgb.remaster import fingerprint, people_parts, sprite_surface
        eng = Engine(CSP, 1)
        eng.options.update(graphics=look)
        eng.goto(45)
        eng.messages.clear()
        eng.tail_effects.clear()
        d = Display(eng.game, animate=False)
        d.hires_k = 4
        d.compose(eng, None, None)
        scene = (45, dict(eng.vm.characters_in(45)))
        self.assertTrue(scene[1])
        R = eng.pack.room(45)
        i, p = next(iter(people_parts(R, *eng.scene_sprites(scene))))
        tile = sprite_surface(eng.pack, p, eng.pal)
        d._patches().grounds = {fingerprint(tile): [(tile.get_width() / 2, 60.0, 10.0, 3.0)]} if ground else {}
        out = d._ground_shadow(eng, scene)
        return out, p, tile

    def test_a_shadow_lies_where_they_touch_the_floor(self):
        out, p, tile = self.view("redrawn")
        pic, box = out
        self.assertTrue(box.collidepoint((p.x + tile.get_width() / 2) * 4, (p.y + 60) * 4))
        r, g, b = pic.get_at((box.w // 2, box.h // 2))[:3]
        self.assertTrue(90 < r < 115 and r <= g <= b)
        self.assertGreater(min(pic.get_at((0, 0))[:3]), 245)

    def test_none_for_those_not_listed(self):
        self.assertIsNone(self.view("redrawn", ground=False)[0])

    def test_the_other_looks_have_none(self):
        self.assertIsNone(self.view("classic", ground=False)[0])
        from kgb.remaster import Remaster
        self.assertFalse(getattr(Remaster, "grounds", None))


@unittest.skipUnless(CSP, "needs the Conspiracy copy (conspiracy/)")
class NextRooms(unittest.TestCase):
    """The rooms next door are loaded while the pointer rests, not on the way there."""

    def setUp(self):
        from kgb.display import Display
        from kgb.engine import Engine
        self.eng = Engine(CSP, 3)
        self.eng.messages.clear()
        self.eng.goto(2)
        self.eng.messages.clear()
        self.eng.tail_effects.clear()
        self.eng.options.update(graphics="redrawn")
        self.d = Display(self.eng.game)
        self.d.hires_k = 4
        self.d.compose(self.eng, None, None)
        self.loaded = []
        self.d._load_scene = lambda eng, scene: self.loaded.append(scene[0])

    def test_only_when_the_pointer_rests(self):
        for now in range(0, 3000, 100):
            self.d.make_ready(self.eng, (now % 300, 50), now)
        self.assertEqual(self.loaded, [])

    def test_each_neighbour_once(self):
        for now in range(0, 6000, 100):
            self.d.make_ready(self.eng, (50, 50), now)
        self.assertEqual(sorted(self.loaded), sorted(set(self.loaded)))
        self.assertIn(8, self.loaded)                 # the boat, over the plank


class CleanLetters(unittest.TestCase):
    """The credits' letters with clean outlines (Redrawn)."""

    def draw(self, cells, px=6, kept=None):
        pal = [(0, 0, 0), (250, 230, 120)] + [(0, 0, 0)] * 254
        letters = {y * 320 + x: 1 for x, y in cells}
        return clean_letters(letters, pal, pygame.Rect(0, 0, 40, 30), px, {} if kept is None else kept)

    def test_a_letter_stays_where_it_is_and_its_hole_stays_open(self):
        ring = {(x, y) for x in range(10, 20) for y in range(8, 20)} - \
               {(x, y) for x in range(13, 17) for y in range(11, 17)}
        s = self.draw(ring)
        self.assertEqual(s.get_size(), (240, 180))
        gold = lambda x, y: s.get_at((x * 6 + 3, y * 6 + 3))[0] > 150 and s.get_at((x * 6 + 3, y * 6 + 3))[3] == 255
        self.assertTrue(gold(11, 13) and gold(18, 13) and gold(15, 9) and gold(15, 18))
        self.assertFalse(gold(15, 14))                 # the hole
        self.assertEqual(s.get_at((2, 2))[3], 0)       # far away: nothing

    def test_a_slope_has_no_steps(self):
        slope = {(x + y // 2, y) for y in range(4, 24) for x in range(8, 12)}
        s, left = self.draw(slope), []
        for y in range(9 * 6, 19 * 6):
            left.append(next(x for x in range(240) if s.get_at((x, y))[0] > 150))
        self.assertLessEqual(max(b - a for a, b in zip(left, left[1:])), 2)      # a step was 6

    def test_a_shape_is_made_once(self):
        kept = {}
        bar = {(x, y) for x in range(3) for y in range(8)}
        self.draw({(x + 5, y + 5) for x, y in bar} | {(x + 15, y + 9) for x, y in bar}, kept=kept)
        self.assertEqual(len(kept), 1)


@unittest.skipUnless(CSP, "needs the Conspiracy copy (conspiracy/)")
class TitleLanding(unittest.TestCase):
    """Redrawn: the title comes together in one movement (kgb/title.py Landing)."""

    def test_it_ends_as_the_finished_title(self):
        from kgb.display import Display
        from kgb.remaster import Redrawn
        from kgb.title import LANDING_MS, Opening, Sharp, lands
        patches = Redrawn(Remaster())
        if not lands(patches):
            self.skipTest("no title parts in redrawn/")
        o = Opening(CSP, Display(CSP), LANDING_MS)
        self.assertAlmostEqual(o.music_at - o.landing_at, LANDING_MS)
        s = Sharp(o, 4, 3, patches)
        pic = lambda ms: pygame.image.tobytes(s.frame(o.landing_at + ms), "RGB")
        self.assertEqual(pic(LANDING_MS - 1), pic(LANDING_MS + 1))
        gold = lambda ms: sum(1 for x in range(360, 1100, 12) for y in range(240, 480, 12)
                              for r, g, b, _ in [s.frame(o.landing_at + ms).get_at((x, y))]
                              if r > 150 and g > 110 and b < 140)
        self.assertLess(gold(150), 10)                # no letters yet
        self.assertGreater(gold(LANDING_MS - 1), 250)
        shots = [pic(ms) for ms in range(5, LANDING_MS, 50)]
        self.assertEqual(len(set(shots)), len(shots))       # it moves all the time

    def test_the_original_keeps_its_pace(self):
        from kgb.display import Display
        from kgb.title import SEK_FRAME_TICKS, Opening, lands, ms
        o = Opening(CSP, Display(CSP))
        self.assertAlmostEqual(o.music_at - o.landing_at, 9 * ms(SEK_FRAME_TICKS))
        self.assertFalse(lands(Remaster()))
        self.assertFalse(lands(None))


@unittest.skipUnless(CSP, "needs the Conspiracy copy (conspiracy/)")
class ClosingCredits(unittest.TestCase):
    """The credits once the game is won (kgb/title.py Ending, kgb/engine.py play_ending)."""

    def setUp(self):
        from kgb.engine import PORTRAITS
        self.names = [n for c in sorted(PORTRAITS) for n in PORTRAITS[c]]

    def test_the_cast_has_its_faces(self):
        from kgb.display import Display
        from kgb.title import Ending
        for k in (1, 3):
            e = Ending(CSP, Display(CSP), self.names, k, k)
            cast = [(p[3], p[2][-1][2].split()[-1]) for p in e.pages if p[3]]
            self.assertEqual(len(cast), 19)
            for pair in (("VOVL", "Vovlov"), ("VANY", "Vanya"), ("SAVI", "Savinkov"), ("PROF", "Tsibulenko")):
                self.assertIn(pair, cast)
            for name, right in (("VOVL", False), ("VANY", True)):         # he stands by the right edge
                start = next(p[0] for p in e.pages if p[3] == name)
                shot = e.frame(start + e.fade + 1, 0)                 # (before any picture behind it)
                self.assertEqual(shot.get_size(), (320 * k, 200 * k))
                sides = [sum(1 for x in range(a * k, b * k, 2 * k) for y in range(90 * k, 145 * k, 2 * k)
                             if sum(shot.get_at((x, y))[:3]) > 60) for a, b in ((0, 100), (220, 320))]
                self.assertEqual(sides[1] > sides[0], right, (k, name, sides))
                if k == 1:
                    self.assertEqual(pygame.transform.average_color(e.frame(start))[:3], (0, 0, 0))
            self.assertEqual(e.next_page(0), e.pages[1][0])
            self.assertEqual(e.next_page(e.length - 1), e.length)

    def test_pictures_pass_slowly_behind_the_text(self):
        """Black under the first page, then the pictures, each going over into the next; dark
        enough for the letters; all black at the end. The original's look keeps its black."""
        from kgb.display import Display
        from kgb.title import Ending
        light = lambda img: pygame.transform.average_color(img.subsurface((0, 0, 960, 60)))[:3]
        e = Ending(CSP, Display(CSP), self.names, 3, 3)
        self.assertEqual(len(e.back.names), 7)
        t, seen, was = 0, [], None
        while t < e.length:
            now = light(e.frame(t, t))
            if t < e.pages[1][0]:
                self.assertEqual(now, (0, 0, 0))
            if was:
                self.assertLess(max(abs(a - b) for a, b in zip(now, was)), 14, t)      # never a jump
            self.assertLess(max(now), 100)
            if e.back.at not in seen:
                seen.append(e.back.at)
            was, t = now, t + 100
        self.assertEqual(seen, [-1, 0, 1, 2, 3, 4, 5, 6])
        self.assertEqual(light(e.frame(e.length - 1, t)), (0, 0, 0))
        self.assertIsNone(Ending(CSP, Display(CSP), self.names).back)

    def test_the_last_choices_stand_on_black(self):
        from kgb.display import Display
        from kgb.engine import Engine
        for look in ("classic", "redrawn"):
            eng = Engine(CSP, 4)
            eng.options["graphics"] = look
            eng.messages.clear(), eng.tail_effects.clear(), eng._effects.clear()
            eng.choice_list = lambda: (None, [(1, "Restart game.", False), (2, "Quit", False)])
            d = Display(CSP)
            d.hires_k = 4 if look == "redrawn" else 0
            self.assertFalse(eng.on_black())
            eng.won = True
            self.assertTrue(eng.on_black())
            shot = d.compose(eng, (5, 195))
            x, y, w, h = eng.choice_box()[:4]
            self.assertTrue(abs(y + h / 2 - 100) <= 1)
            self.assertGreater(sum(shot.get_at((x + 3, y + h // 2))[:3]), 200)
            shot.fill((0, 0, 0), (x - 8, y - 8, w + 16, h + 16))
            shot.fill((0, 0, 0), (0, 180, 24, 20))                 # the pointer
            self.assertEqual(pygame.mask.from_threshold(shot, (0, 0, 0), (1, 1, 1)).count(), 64000)
            self.assertFalse(d._underlays)
            self.assertTrue(eng.click(20, 190))                    # the panel is not there
            self.assertIsNone(eng.menu)
            eng.load_chapter(4)
            self.assertFalse(eng.won)

    def test_they_play_with_the_title_tune(self):
        from kgb.display import Display
        from kgb.engine import Engine, play_ending

        class Box:
            def __init__(self, playing):
                self.playing, self.began = playing, []

            def start(self, name=None):
                self.began.append(name)

            def update(self):
                pass
        eng = Engine(CSP, 4)
        for on in (True, False):                       # (off stays off)
            eng.jukebox = Box(on)
            pygame.event.clear()
            pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, mod=0))
            shown = []
            self.assertTrue(play_ending(eng, Display(CSP), None, lambda w, img: shown.append(img)))
            self.assertTrue(shown)
            self.assertEqual(eng.jukebox.began, ["BUROKRAT"] if on else [])
        pygame.event.post(pygame.event.Event(pygame.QUIT))
        self.assertFalse(play_ending(eng, Display(CSP), None, lambda w, img: None))


@unittest.skipUnless(CSP, "needs the Conspiracy copy (conspiracy/)")
class TallerPortrait(unittest.TestCase):
    def test_guzenko_has_a_whole_head(self):
        """Redrawn: his picture is taller than the original, which cut his head off at the top."""
        from kgb.display import VIEW_H, Display
        from kgb.engine import Engine, Message
        from kgb.remaster import Redrawn
        eng, d = Engine(CSP, 1), Display(CSP)
        eng.options["graphics"], d.hires_k = "redrawn", 4
        faces = d.portrait("GUZE").talking
        patches = Redrawn(Remaster())
        patches.family(faces)
        big = [patches.hires(f) for f in faces]
        if big[0] is None or big[0].get_height() <= 4 * faces[0].get_height():
            self.skipTest("no such pictures here")
        self.assertEqual({b.get_size() for b in big}, {big[0].get_size()})
        who = next(c for c in range(1, eng.vm.count(1)) if eng.portrait_file(c) == "GUZE")
        room, zone = next((r, z) for r in range(1, eng.pack.room_count + 1) for z in eng.pack.room(r).zones
                          if z.character and z.character[0] == who)
        eng.messages.clear(), eng.tail_effects.clear(), eng._effects.clear()
        m = Message("Good.", who)
        m.scene, m.portrait = (room, {who: zone.character[1]}), "GUZE"
        eng.messages.append(m)
        f = d.compose(eng, (300, 190))
        s = pygame.transform.scale(f, (1280, 800)).convert()
        d.draw_remaster(s, f, 4, 0, 0, 1)
        top = 4 * (VIEW_H - faces[0].get_height())      # where the original's picture begins
        for y in (top - 20, top - 40):                  # his forehead, above that
            x = 270
            want = big[0].get_at((x, y - 4 * VIEW_H + big[0].get_height()))
            self.assertGreater(want[3], 250)
            self.assertTrue(all(abs(a - b) < 12 for a, b in zip(want[:3], s.get_at((x, y))[:3])), (want, s.get_at((x, y))))


class ChapterClothes(unittest.TestCase):
    """A portrait may wear other clothes in one chapter: "<fingerprint>@c<chapter>"."""

    def test_savinkov_wears_his_jacket_on_the_boat(self):
        from kgb.remaster import Redrawn
        patches = Redrawn(Remaster())
        if not CSP or not any(k.endswith("@c3") for k in patches.keys):
            self.skipTest("no such pictures here")
        from kgb.display import Display
        d = Display(CSP)
        faces = d.portrait("SAVI").talking
        patches.family(faces)
        for face in faces[:4]:
            suit, boat = patches.hires(face), patches.hires(face, room="c3")
            self.assertIs(patches.hires(face, room="c2"), suit)
            w, h = suit.get_size()
            for x, y in ((w // 2, h // 3), (w // 2, h // 2)):                                # his face
                self.assertTrue(all(abs(p - q) < 9 for p, q in zip(suit.get_at((x, y)), boat.get_at((x, y)))))
            r, g, b, _ = boat.get_at((90, 500))
            self.assertTrue(r > b + 20, (r, g, b))    # tan, where the suit is blue
            r, g, b, _ = suit.get_at((90, 560))
            self.assertTrue(b >= r, (r, g, b))


@unittest.skipUnless(CSP, "needs the Conspiracy copy (conspiracy/)")
class TalkingAhead(unittest.TestCase):
    def test_mouths_made_ahead_are_the_same(self):
        """The mouths made ready beside the game look as those made on demand, and none is left
        to be made while the line is shown."""
        import threading
        from unittest import mock
        from kgb.display import Display
        from kgb.engine import Engine, Message

        def play(ahead):
            eng = Engine(CSP, 1, 42)
            eng.options["graphics"] = "redrawn"
            line = Message("Good morning, captain.", 57)
            line.portrait = "GALU"
            eng.messages[:] = [line]
            d = Display(eng.game, animate=True)
            d.hires_k, d.soft = 4, True
            if not ahead:
                d._warm = lambda *a: None
            shown, late = [], 0
            for i in range(14):
                with mock.patch("pygame.time.get_ticks", return_value=5000 + 150 * i):
                    frame = d.compose(eng, None, 5000 + 150 * i)
                    w = pygame.Surface((1280, 800))
                    w.blit(pygame.transform.scale(frame, (1280, 800)), (0, 0))
                    before = len(d.__dict__.get("_rm_made", ()))
                    d.draw_remaster(w, frame, 4, 0, 0)
                late += (len(d._rm_made) - before) if i else 0
                shown.append(pygame.image.tobytes(w, "RGB"))
                if i == 0:
                    for t in threading.enumerate():
                        if t.daemon and t is not threading.main_thread():
                            t.join(30)
            return shown, late

        ahead, late = play(True)
        demand, _ = play(False)
        self.assertEqual(ahead, demand)
        self.assertEqual(late, 0)


class Slants(unittest.TestCase):
    """The doubled pixels of a thin letter's slants are left out, so that they are no steps."""

    def test_steps_become_slants(self):
        def rows(*r):
            return [[c == "#" for c in x] for x in r]
        y = rows("#...#", "##.##", ".###.", "..#..", "..#..")
        self.assertEqual(slanted(y), rows("#...#", ".#.#.", "..#..", "..#..", "..#.."))
        x = rows("#...#", "##.##", ".###.", "..#..", ".###.", "##.##", "#...#")
        self.assertEqual(slanted(x), slanted(x)[::-1])
        self.assertEqual(slanted(rows("...##", "..##.", ".##..", "##...")),
                         rows("...##", "..#..", ".#...", "##..."))
        for same in (rows("#...#", "#...#", "#####", "#...#"), rows("##", "##", "##")):
            self.assertEqual(slanted(same), same)


if __name__ == "__main__":
    unittest.main()
