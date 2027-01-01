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

    def test_shift_lights_up_as_long_as_it_is_held(self):
        from kgb.engine import REVEAL_FADE_MS, REVEAL_MS
        eng, frame = self.eng, lambda down, now: (self.eng.look(down, now), self.d.compose(self.eng, (1, 1), now))
        eng.goto(44)
        frame(True, 1000)
        self.assertEqual(eng.revealed[1], eng.spots())
        frame(False, 1100)                                           # a short press: for a moment
        self.assertTrue(eng.lit(None))
        frame(False, 1000 + REVEAL_MS)
        self.assertEqual(eng.lit(None), [])
        frame(True, 9000)
        frame(True, 9000 + 3 * REVEAL_MS)                            # held: for as long
        self.assertTrue(eng.lit(None))
        eng.goto(45)                                                 # and from room to room
        frame(True, 9100 + 3 * REVEAL_MS)
        self.assertEqual(eng.lit(None), eng.spots())
        eng.messages.append("A text lies over the room.")
        self.assertEqual(eng.lit(None), [])
        eng.messages.clear()
        frame(True, 9200 + 3 * REVEAL_MS)
        self.assertEqual(eng.lit(None), eng.spots())
        frame(False, 9300 + 3 * REVEAL_MS)                           # let go: it fades at once
        frame(False, 9300 + 3 * REVEAL_MS + REVEAL_FADE_MS)
        self.assertEqual(eng.lit(None), [])

    def test_the_eye_lights_up_and_a_tap_beside_a_thing_is_on_it(self):
        x1, y1, x2, y2 = self.eng.eye_button()
        self.eng.click((x1 + x2) // 2, (y1 + y2) // 2)
        self.assertTrue(self.eng.revealed and self.eng.lit(None))
        self.d.compose(self.eng, (1, 1), 1000)
        self.d.draw_hires(self.window, 4, 0, 0)
        from kgb.engine import REVEAL_MS
        self.d.compose(self.eng, (1, 1), 1000 + REVEAL_MS)
        self.assertIsNone(self.eng.revealed)                         # it goes by itself
        from kgb import vm as V
        beside = [(x, y) for y in range(3, 146, 4) for x in range(3, 290, 4)
                  if (self.eng.target_at(x, y) or (V.ROOM,))[0] == V.ROOM and self.eng.near(x, y) != (x, y)]
        self.assertTrue(beside)
        for at in beside[:40]:
            self.assertNotEqual(self.eng.target_at(*self.eng.near(*at))[0], V.ROOM)
        self.eng.options["eye"] = False
        self.assertIsNone(self.eng.eye_button())

    def test_a_double_tap_on_the_eye_keeps_it_all_lit(self):
        import kgb.engine as E
        eng, d = self.eng, self.d
        x1, y1, x2, y2 = eng.eye_button()
        eye, clock = ((x1 + x2) // 2, (y1 + y2) // 2), [100.0]
        ticks = mock.patch.object(E.time, "monotonic", lambda: clock[0])
        with mock.patch.object(E, "ANDROID", True), ticks:
            eng.click(*eye)
            clock[0] += 5                             # two single taps
            eng.click(*eye)
            self.assertFalse(eng.eye_open)
            clock[0] += 0.2
            eng.click(*eye)
            self.assertTrue(eng.eye_open)
            for now in (1000, 60000):
                d.compose(eng, (1, 1), now)
                self.assertEqual(eng.lit(None), eng.spots())
            here = eng.lit(None)
            eng.messages = [E.Message("Something is said.")]
            self.assertEqual(eng.lit(None), [])       # not over a text; back after it
            eng.messages = []
            self.assertEqual(eng.lit(None), here)
            eng.goto(8)                               # and in the next room
            eng.messages, eng._effects, eng.tail_effects, eng.menu = [], [], [], None
            self.assertTrue(eng.lit(None))
            self.assertNotEqual(eng.lit(None), here)
            clock[0] += 5
            eng.click(*eye)
            self.assertEqual((eng.eye_open, eng.lit(None)), (False, []))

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
        pygame.display.quit()                         # (another test's window)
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
class LongTexts(unittest.TestCase):
    def test_a_long_text_goes_on_in_the_next_box(self):
        """At a phone's sizes: everything said, and a cupboard with all you had with you, keep
        their letters and stay in their box; nothing is lost between two boxes."""
        from kgb import display as D
        from kgb.engine import SCREEN_W, VIEW_H, Engine, Message
        eng = Engine(find_game(CONSPIRACY), 1)
        things = "You find " + ", ".join("the piece of white paper" for _ in range(30)) + "."
        said = {page.strip() for t in map(eng.text.get, range(1, 1500)) if t for page in t.splitlines()}
        said.discard("")
        long = sorted(said, key=len)[-40:] + [things]
        long += sorted(said, key=lambda t: max(map(len, t.split(" "))))[-20:]     # the longest words
        for k in (3, 4, 5, 6):
            d = D.Display(eng.game, animate=False)
            d.hires_k = k
            with mock.patch.object(D, "BIGGER", True):
                d.big.defer = True
                for text in long:
                    for widths, room in (((200, SCREEN_W - 32), VIEW_H - 30), ((200,), VIEW_H - 54)):
                        msg, shown = Message(text), []
                        while msg.part < msg.parts:
                            font, lines = d.fitted(msg, widths, room)
                            self.assertLessEqual(len(lines) * font.h, room, text[:40])
                            self.assertLessEqual(max(map(font.width, lines)), widths[-1], text[:40])
                            shown += " ".join(lines).split()
                            msg.part += 1
                        self.assertEqual(shown, text.replace(chr(0x2026), "...").split())
                msg = Message(things)
                self.assertEqual(d.fitted(msg, (200, SCREEN_W - 32), VIEW_H - 30)[0], d.speech_font())
                self.assertGreater(msg.parts, 1)
                eng.messages = [msg, Message("Next.")]
                for part in range(1, msg.parts):
                    eng._dismiss()
                    self.assertEqual((eng.messages[0], msg.part), (msg, part))
                eng._dismiss()
                self.assertEqual(eng.messages, ["Next."])
            msg = Message(things)                     # with a mouse: one box, as ever
            self.assertEqual(d.fitted(msg, (200, 288), 119)[1], d.speech_font().wrap(things, 200))
            self.assertEqual(msg.parts, 1)


@unittest.skipIf(pygame is None or not find_game(CONSPIRACY), "needs pygame and the Conspiracy copy")
class Actions(unittest.TestCase):
    """What does something where (kgb/useful.py): the lit buttons of the square, which a right
    click opens, or holding a finger down."""

    def setUp(self):
        import kgb.engine as E
        import kgb.vm as V
        self.E, self.V = E, V
        self.eng = E.Engine(find_game(CONSPIRACY), 1)
        self.go(44)

    def go(self, room):
        self.eng.enter(room)
        self.eng.messages, self.eng._effects, self.eng.tail_effects = [], [], []

    def spot(self, name):
        """(target, a point on it) of the first thing here called that."""
        t, _, _, points = next(s for s in self.eng.spots() if name in (self.eng.name(*s[0]) or ""))
        return t, points[len(points) // 2]

    def verbs(self, name):
        return self.eng.useful_verbs(self.spot(name)[0])

    def test_only_what_does_something(self):
        V = self.V
        before = bytes(self.eng.vm.data)
        self.assertEqual(self.verbs("Belov"), [V.TALK, V.INSPECT])
        self.assertEqual(self.verbs("phone")[0], V.INSPECT)
        self.assertIn(V.USE, self.verbs("phone"))
        self.assertEqual(self.verbs("window"), [V.INSPECT])
        self.assertEqual(bytes(self.eng.vm.data), before)     # tried on a copy only
        self.assertEqual(self.eng.messages, [])
        self.go(45)                                           # a door can always be listened at
        self.assertEqual(self.verbs("door"), [V.GO, V.INSPECT, V.LISTEN, V.KNOCK])
        self.go(16)                                           # a switch says nothing, but does it
        self.assertEqual(self.verbs("light switch"), [V.USE, V.INSPECT])

    def press(self, verb):
        x1, x2, y1, y2 = self.E.SQUARE_BUTTONS[verb]
        sx, sy = self.eng.square
        self.eng.click(sx + (x1 + x2) // 2, sy + (y1 + y2) // 2)

    def test_tap_and_hold_on_a_phone(self):
        eng, V = self.eng, self.V
        belov, at = self.spot("Belov")
        with mock.patch.object(self.E, "ANDROID", True), mock.patch.object(eng, "do") as do:
            eng.click(*at)                                    # a tap: what fits best, at once
            do.assert_called_once_with(V.TALK, *belov)
            for look in ("redrawn", "classic"):
                do.reset_mock()
                eng.options["graphics"] = look
                eng.right_click(*at)                          # held: all there is, the useful lit
                self.assertEqual((eng.square_for, eng.square_lit), (belov, (V.TALK, V.INSPECT)))
                self.assertEqual(eng.status(at), "Belov")
                do.assert_not_called()
                self.press(V.INSPECT)                         # done to him, and then forgotten
                do.assert_called_once_with(V.INSPECT, *belov)
                self.assertEqual((eng.square, eng.square_for, eng.verb_mode), (None, None, None))
            do.reset_mock()
            eng.right_click(*at)
            self.press(self.E.SMART)                          # the smart pointer's own choice
            do.assert_called_once_with(V.TALK, *belov)
            do.reset_mock()
            eng.right_click(*at)
            eng.click(5, 140)                                 # beside it: only closed
            self.assertIsNone(eng.square)
            eng.right_click(*at)
            eng.back()
            self.assertIsNone(eng.square)
            do.assert_not_called()

    def test_the_square_has_room_to_be_big(self):
        eng = self.eng
        f = eng.cursors[self.E.SQUARE_FRAME]
        with mock.patch.object(self.E, "ANDROID", True):
            for x, y in ((0, 0), (319, 0), (0, 148), (319, 148), (160, 70)):
                eng.right_click(x, y)
                sx, sy = eng.square
                self.assertTrue(f.w / 6 <= sx <= 320 - f.w * 7 / 6 and f.h / 6 <= sy <= 149 - f.h * 7 / 6, (x, y))
                eng.back()

    def test_a_mouse_keeps_the_verb_it_chose(self):
        V = self.V
        belov, at = self.spot("Belov")
        with mock.patch.object(self.eng, "do") as do:
            self.eng.click(*at)
            do.assert_called_once_with(V.TALK, *belov)
            self.eng.right_click(*at)
            self.assertIsNone(self.eng.square_for)
            self.press(V.INSPECT)
            do.assert_called_once()
        self.assertEqual(self.eng.verb_mode, V.INSPECT)

    def test_the_square_is_lit_where_it_helps(self):
        eng, V = self.eng, self.V
        _, at = self.spot("Belov")
        for look, lit in (("redrawn", (V.TALK, V.INSPECT)), ("enhanced", (V.TALK, V.INSPECT)), ("classic", ())):
            eng.options["graphics"] = look
            eng.right_click(*at)
            self.assertEqual(eng.square_lit, lit)
            eng.square = None


@unittest.skipIf(pygame is None or not find_game(CONSPIRACY), "needs pygame and the Conspiracy copy")
class Pockets(unittest.TestCase):
    """The inventory by finger: a tap on an item asks what to do with it; what is in hand shows
    in the panel's slot. With a mouse nothing of this changes."""

    def setUp(self):
        import kgb.engine as E
        import kgb.vm as V
        self.E, self.V = E, V
        self.eng = E.Engine(find_game(CONSPIRACY), 1)
        self.eng.enter(44)
        self.eng.messages, self.eng._effects, self.eng.tail_effects = [], [], []
        self.eng.mode = "inventory"
        self.item, (x1, y1, x2, y2) = next((t[1], r) for t, r in self.eng.inventory_spots() if t[0] == V.ITEM)
        self.at = (x1 + x2) // 2, (y1 + y2) // 2

    def press(self, verb):
        x1, x2, y1, y2 = self.E.SMALL_SQUARE_BUTTONS[self.E.SMALL_SQUARE_VERBS.index(verb)]
        sx, sy = self.eng.square
        self.eng.click(sx + (x1 + x2) // 2, sy + (y1 + y2) // 2)

    def test_a_tap_on_an_item_opens_the_square_for_it(self):
        eng, V = self.eng, self.V
        with mock.patch.object(self.E, "ANDROID", True):
            eng.click(*self.at)
            self.assertEqual((eng.square_item, eng.held), (self.item, None))
            with mock.patch.object(eng, "do") as do:
                self.press(V.USE)
                do.assert_called_once_with(V.USE, V.ITEM, self.item)
            self.assertEqual((eng.square, eng.square_item, eng.verb_mode), (None, None, None))
            eng.click(*self.at)
            eng.back()                                # the phone's back button
            self.assertIsNone(eng.square)
            eng.click(*self.at)
            self.press(V.TAKE)
            self.assertEqual(eng.held, self.item)
            self.assertIsNotNone(eng.slot_item())
            from kgb.engine import SLOT               # on top of the slot's own picture
            x1, y1, x2, y2 = SLOT
            box = lambda: [bytes(eng.frame()[y * 320 + x1:y * 320 + x2]) for y in range(y1, y2)]
            with mock.patch.object(eng, "slot_item", lambda: None):
                usual = box()
            now = box()
            self.assertNotEqual(now, usual)
            self.assertEqual([r[:8] for r in now], [r[:8] for r in usual])
            eng.click(170, 180)                       # to the room, the item still in hand
            self.assertEqual((eng.mode, eng.held), (None, self.item))
            eng.click(170, 180)                       # and put away
            self.assertIsNone(eng.held)
            self.assertIsNone(eng.slot_item())

    def test_the_square_is_on_the_screen_for_every_place(self):
        eng = self.eng
        f = eng.cursors[self.E.SMALL_SQUARE_FRAME]
        for i in range(4, 40):
            eng.vm.data[eng.vm.record(3, i) + self.V.ITEM_OWNER] = self.V.CARRIED
        for (kind, n), _ in eng.inventory_spots():
            if kind == self.V.ITEM:
                eng.item_square(n)
                (cx, cy), r = eng.square_centre(), 4 / 3
                self.assertTrue(cx - f.w * r / 2 >= 0 and cx + f.w * r / 2 <= 320 and cy - f.h * r / 2 >= 0, n)

    def test_the_red_line_says_what_a_tap_did(self):
        eng, V = self.eng, self.V
        eng.mode = None
        zone = next(s for s in eng.spots() if s[0][0] == V.LINK and eng.default_verb(s[0]) == V.INSPECT)
        at, says = zone[3][0], eng.verb_text(V.INSPECT, *zone[0])
        for phone in (True, False):
            with mock.patch.object(self.E, "ANDROID", phone):
                eng.did = None
                self.assertEqual(eng.status(at), "" if phone else says)
                eng.click(*at)
                self.assertTrue(eng.messages)
                self.assertEqual(eng.status(at), says if phone else "")     # while it is read
                eng.messages, eng.found, eng._effects, eng.tail_effects = [], None, [], []
                self.assertEqual(eng.status(at), says)
        with mock.patch.object(self.E, "ANDROID", True):
            eng.did = [says, 0]                       # long ago
            self.assertEqual(eng.status(at), "")
            eng.hold(self.item)
            self.assertIn(eng.name(V.ITEM, self.item, article=False), eng.status(at))
            eng.pocket()
            self.assertEqual(eng.status(at), eng.did[0])

    def test_with_a_mouse_a_click_takes_it_in_hand(self):
        with mock.patch.object(self.E, "ANDROID", False):
            self.eng.click(*self.at)
            self.assertEqual((self.eng.held, self.eng.square), (self.item, None))
            self.assertIsNone(self.eng.slot_item())


class HowToPlay(unittest.TestCase):
    def test_the_page_fits(self):
        from kgb import display as D
        from kgb.engine import Engine
        eng = Engine(find_game(CONSPIRACY), 1)
        for on_phone in (True, False):
            with mock.patch.object(D, "ANDROID", on_phone):
                d = D.Display(eng.game, animate=False)
                self.assertEqual(d.how_to_screen(eng).get_size(), (320, 200))
                for _, does in d.HOW_MOUSE + d.HOW_PANEL:
                    self.assertLessEqual(d.small.width(does), 238)
                self.assertEqual(d.touch_screen(eng).get_size(), (320, 200))
                for line in (line for _, lines in d.HOW_TAP for line in lines):
                    self.assertLessEqual(d.small.width(line), 240)
        eng._game_settings_menu()
        next(action for text, _, action in eng.menu[1] if text == "How to play")()
        self.assertTrue(eng.teach and eng.menu is None)

    def test_a_phone_has_its_own_page(self):
        from kgb import engine as E
        shown = []
        display = mock.Mock(touch_screen="touch", how_to_screen="more")
        with mock.patch.object(E, "beta_notice", lambda *a: shown.append(a[-1]) or True):
            E.how_to_play(None, display, None, None, None)
            with mock.patch.object(E, "ANDROID", True):
                E.how_to_play(None, display, None, None, None)
        self.assertEqual(shown, ["more", "touch"])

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
