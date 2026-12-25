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


if __name__ == "__main__":
    unittest.main()
