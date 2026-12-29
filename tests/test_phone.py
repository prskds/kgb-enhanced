"""The game on a phone (kgb/phone.py): what can be checked without one."""
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
try:
    import pygame
except ImportError:
    pygame = None

from kgb import phone
from kgb.gamefiles import BETA, CONSPIRACY, find_game


@unittest.skipIf(pygame is None, "pygame is not installed")
class Fingers(unittest.TestCase):
    def setUp(self):
        self.touch = phone.Touch()

    def feed(self, now, *events):
        made = [pygame.event.Event(kind, **about) for kind, about in events]
        return [(e.type, getattr(e, "button", None)) for e in self.touch(made, now, 800)]

    down = (1025, dict(pos=(100, 100), button=1))
    up = (1026, dict(pos=(100, 100), button=1))

    def test_tap_clicks_when_the_finger_leaves(self):
        self.assertEqual(self.feed(0, self.down), [(pygame.MOUSEMOTION, None)])
        self.assertEqual(self.feed(100, self.up),
                         [(pygame.MOUSEBUTTONDOWN, 1), (pygame.MOUSEBUTTONUP, 1)])

    def test_holding_is_one_right_click(self):
        self.feed(0, self.down)
        self.assertEqual(self.feed(phone.HOLD_MS), [(pygame.MOUSEBUTTONDOWN, 3)])
        self.assertEqual(self.feed(phone.HOLD_MS + 50), [])
        self.assertEqual(self.feed(phone.HOLD_MS + 90, self.up), [])

    def test_dragging_moves_and_scrolls_but_does_not_click(self):
        self.feed(0, self.down)
        out = self.feed(50, (pygame.MOUSEMOTION, dict(pos=(100, 230), rel=(0, 130), buttons=(1, 0, 0))))
        self.assertEqual([t for t, _ in out], [pygame.MOUSEMOTION, pygame.MOUSEWHEEL, pygame.MOUSEWHEEL])
        self.assertEqual(self.feed(900), [])
        self.assertEqual(self.feed(950, self.up), [])


    def finger(self, n, kind=None):
        return (kind or pygame.FINGERDOWN, dict(finger_id=n, touch_id=0, x=0, y=0, dx=0, dy=0))

    def test_dragging_keeps_the_pointer_above_the_finger(self):
        self.touch([pygame.event.Event(self.down[0], **self.down[1])], 0, 800)
        move = pygame.event.Event(pygame.MOUSEMOTION, pos=(300, 400), rel=(1, 1), buttons=(1, 0, 0))
        out = self.touch([move], 50, 800)
        self.assertEqual(out[0].pos, (300, 400 - round(800 * phone.LIFT)))
        self.assertTrue(self.touch.pointing)
        self.feed(90, self.up)
        self.assertTrue(self.touch.pointing)                         # lit until the next touch
        self.feed(500, self.down)
        self.assertFalse(self.touch.pointing)

    def test_two_fingers_light_everything_and_click_nothing(self):
        self.feed(0, self.finger(0), self.down)
        out = self.touch([pygame.event.Event(self.finger(1)[0], **self.finger(1)[1])], 60, 800)
        self.assertEqual([(e.type, e.key) for e in out], [(pygame.KEYDOWN, pygame.K_F2)])
        self.assertEqual(self.feed(900), [])                         # nor a long press
        self.assertEqual(self.feed(950, self.finger(1, pygame.FINGERUP), self.up,
                                   self.finger(0, pygame.FINGERUP)), [])
        self.feed(1000, self.finger(0), self.down)                   # and the next tap is a tap
        self.assertEqual(self.feed(1050, self.up), [(pygame.MOUSEBUTTONDOWN, 1), (pygame.MOUSEBUTTONUP, 1)])


GAME = find_game(CONSPIRACY) or find_game(BETA)


@unittest.skipUnless(GAME and pygame, "needs a copy of the game")
class WhatCanBeUsed(unittest.TestCase):
    def setUp(self):
        from kgb import display
        from kgb.engine import Engine
        pygame.init()
        self.window = pygame.display.set_mode((1280, 800))
        self.eng = Engine(GAME, 1)
        self.eng.messages.clear()
        self.eng.options.update(graphics="enhanced", eye=True)
        self.d = display.Display(self.eng.game, animate=False)
        self.d.hires_k = 4

    def test_every_lit_thing_answers_where_it_is_lit(self):
        rooms = 0
        for n in range(1, self.eng.pack.room_count + 1):
            try:
                self.eng.enter(n)
            except Exception:
                continue
            self.eng.messages.clear()
            self.eng.menu = None
            for t, (x1, y1, x2, y2), name, points in self.eng.spots():
                for p in points:
                    self.assertEqual(self.eng.target_at(*p), t)
                    self.assertTrue(x1 <= p[0] < x2 and y1 <= p[1] < y2)
            rooms += bool(self.eng.spots())
        self.assertGreater(rooms, 30)

    def test_the_eye_lights_up_and_a_tap_beside_a_thing_is_on_it(self):
        x1, y1, x2, y2 = self.eng.eye_button()
        self.eng.click((x1 + x2) // 2, (y1 + y2) // 2)
        self.assertTrue(self.eng.revealed and self.eng.lit(None))
        self.d.compose(self.eng, (1, 1), 1000)
        self.d.draw_hires(self.window, 4, 0, 0)
        self.d.compose(self.eng, (1, 1), 1000 + self.d.REVEAL_MS)
        self.assertIsNone(self.eng.revealed)                         # it goes by itself
        from kgb import vm as V
        beside = [(x, y) for y in range(3, 146, 4) for x in range(3, 290, 4)
                  if (self.eng.target_at(x, y) or (V.ROOM,))[0] == V.ROOM and self.eng.near(x, y) != (x, y)]
        self.assertTrue(beside)
        for at in beside[:40]:
            self.assertNotEqual(self.eng.target_at(*self.eng.near(*at))[0], V.ROOM)
        self.eng.options["eye"] = False
        self.assertIsNone(self.eng.eye_button())

    def test_bigger_menus_stay_on_the_screen_and_answer_where_they_are_drawn(self):
        from kgb import display
        with mock.patch.object(display, "BIGGER", True):
            for open_menu in (self.eng.settings_menu, self.eng._game_settings_menu, self.eng._graphics_menu):
                open_menu()
                self.d.compose(self.eng, (1, 1), None)
                r, (cx, cy) = self.eng.menu_ratio, self.eng.menu_centre()
                self.assertGreater(r, 1)
                for entry, _, _, (x, y, w, h) in self.eng.choice_box()[5]:
                    sx, sy = cx + (x + w / 2 - cx) * r, cy + (y + h / 2 - cy) * r
                    self.assertTrue(0 <= sx < 320 and 0 <= sy < 159)
                    self.assertEqual(self.eng.choice_at(*self.eng.menu_point(int(sx), int(sy)))[0], entry)
                self.eng.menu = None

    def test_replies_stay_above_the_line_of_text(self):
        from kgb import display
        for big in (False, True):
            for long in (False, True):                # a long reply: too wide to be drawn bigger
                items = [(n, "A reply" + " that goes on and on and on" * (long and n == 1), False) for n in range(6)]
                with mock.patch.object(display, "BIGGER", big), \
                        mock.patch.object(self.eng, "choice_list", lambda: (None, items)):
                    self.eng.messages.clear()
                    self.d.compose(self.eng, (1, 1), None)
                    x, y, w, h = self.eng.choice_box()[:4]
                    r, (_, cy) = self.eng.menu_ratio, self.eng.menu_centre()
                    self.assertGreater(len(self.eng.choice_box()[5]), 3)
                    self.assertLessEqual(cy + (y + h - cy) * r, display.STRIP_Y + 0.01, (big, long, r))


@unittest.skipIf(pygame is None, "pygame is not installed")
class Screen(unittest.TestCase):
    def test_the_game_goes_on_with_the_screen_the_folder_was_chosen_on(self):
        pygame.display.init()
        self.addCleanup(pygame.display.quit)
        with mock.patch.object(pygame.display, "get_desktop_sizes", lambda: [(1080, 2340)]), \
                mock.patch.dict(os.environ):
            first = phone.open_screen()
            self.assertEqual(first.get_height(), phone.HIGH)
            self.assertIs(phone.open_screen(), first)


class Cursor:
    def __init__(self, rows):
        self.rows, self.at = rows, -1

    def moveToNext(self):
        self.at += 1
        return self.at < len(self.rows)

    def getString(self, n):
        return self.rows[self.at][n]

    def close(self):
        pass


class ChoosingTheFolder(unittest.TestCase):
    """Android's documents, played by folders on this computer."""

    def copy(self, files):
        src, home = tempfile.mkdtemp(), tempfile.mkdtemp()
        for name, data in files.items():
            os.makedirs(os.path.dirname(os.path.join(src, name)), exist_ok=True)
            with open(os.path.join(src, name), "wb") as f:
                f.write(data)

        class Contract:
            getTreeDocumentId = staticmethod(lambda tree: src)
            buildChildDocumentsUriUsingTree = staticmethod(lambda tree, doc: doc)
            buildDocumentUriUsingTree = staticmethod(lambda tree, doc: doc)

        class Resolver:
            def query(self, doc, *_):
                return Cursor([(os.path.join(doc, n), n, "vnd.android.document/directory"
                                if os.path.isdir(os.path.join(doc, n)) else "x/y") for n in os.listdir(doc)])

            def openFileDescriptor(self, doc, _):
                flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
                return types.SimpleNamespace(detachFd=lambda: os.open(doc, flags))
        activity = types.SimpleNamespace(mActivity=types.SimpleNamespace(getContentResolver=Resolver))
        jnius = types.SimpleNamespace(autoclass=lambda n: Contract if "Contract" in n else activity)
        target, said = os.path.join(home, "game"), []
        with mock.patch.dict(sys.modules, jnius=jnius):
            steps = list(phone.copy_chosen("tree", target, said.append))
        return target, said, steps

    def test_the_game_is_found_in_a_folder_inside_and_copied_without_the_video(self):
        target, said, steps = self.copy({"KGB/chap1.pac": b"one", "KGB/CSPPRG.EXE": b"two",
                                         "KGB/INTRO.BGF": b"video", "notes.txt": b"no"})
        self.assertEqual((sorted(os.listdir(target)), said, len(steps)), (["CSPPRG.EXE", "chap1.pac"], [], 2))
        with open(os.path.join(target, "chap1.pac"), "rb") as f:
            self.assertEqual(f.read(), b"one")

    def test_a_folder_without_a_game_says_so(self):
        target, said, _ = self.copy({"photos/a.jpg": b"no"})
        self.assertFalse(os.path.exists(target))
        self.assertIn("No game in that folder", said[0])


@unittest.skipUnless(hasattr(os, "fork"), "no fork on Windows")
class MusicProcess(unittest.TestCase):
    def test_chunks_come_through_and_the_process_stops(self):
        def render(a, chunks, sound):
            chunks.put(b"x" * 300000)
            chunks.put(None)
        pipe, process = phone.forked(render, 1, "original")
        self.assertEqual(len(pipe.get(5)), 300000)
        self.assertIsNone(pipe.get(5))
        process.terminate()


@unittest.skipIf(pygame is None or not find_game(CONSPIRACY), "needs pygame and the Conspiracy copy")
class HowToPlay(unittest.TestCase):
    def test_the_page_fits(self):
        from kgb import display as D
        from kgb.engine import Engine
        eng = Engine(find_game(CONSPIRACY), 1)
        for on_phone in (True, False):
            with mock.patch.object(D, "ANDROID", on_phone):
                d = D.Display(eng.game, animate=False)
                self.assertEqual(d.how_to_screen(eng).get_size(), (320, 200))
                for _, does in d.HOW_TOUCH + d.HOW_MOUSE + d.HOW_PANEL:
                    self.assertLessEqual(d.small.width(does), 238)
        eng._game_settings_menu()
        next(action for text, _, action in eng.menu[1] if text == "How to play")()
        self.assertTrue(eng.teach and eng.menu is None)

    def test_the_title_lands_with_less_work(self):
        from kgb import title as T
        from kgb.display import Display
        from kgb.remaster import Redrawn, Remaster
        patches = Redrawn(Remaster())
        if not T.lands(patches):
            self.skipTest("no title parts in redrawn/")
        game = find_game(CONSPIRACY)
        pygame.display.set_mode((320, 200))
        with mock.patch.object(T, "ANDROID", True):
            o = T.Opening(game, Display(game), T.LANDING_MS)
            s = T.Sharp(o, 4, 3, patches)
            self.assertEqual(s.frame(o.landing_at + 500).get_size(), (1280, 800))
            self.assertLess(s._land().steps, 32)


if __name__ == "__main__":
    unittest.main()
