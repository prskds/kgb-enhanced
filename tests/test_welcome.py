"""The first start (the port's own): graphics and music are chosen before anything plays."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame  # noqa: E402

from kgb import engine as E  # noqa: E402
from kgb.display import Display  # noqa: E402
from kgb.gamefiles import CONSPIRACY, find_game  # noqa: E402

CSP = find_game(CONSPIRACY)       # Conspiracy, the CD release (not in the repo)


@unittest.skipUnless(CSP, "needs the Conspiracy copy (conspiracy/)")
class Welcome(unittest.TestCase):
    def setUp(self):
        pygame.init()
        self.window = pygame.display.set_mode((960, 600))
        self.tmp = tempfile.TemporaryDirectory()
        self.old, E.SAVE_DIR = E.SAVE_DIR, self.tmp.name

    def tearDown(self):
        E.SAVE_DIR = self.old
        self.tmp.cleanup()

    def test_first_start_asks_once_and_keeps_the_choice(self):
        self.assertFalse(E.load_options()["welcomed"])           # no settings yet: it asks
        eng = E.Engine(find_game(CONSPIRACY), 1)
        d = Display(eng.game, animate=False)
        view = [3, 0, 0]
        boxes = d.welcome_layout()
        for key in (("graphics", "classic"), ("music", "original"), ("warnings", "toggle"),
                    ("hints", "toggle"), ("start", None)):
            x, y, w, h = boxes[key]
            at = ((x + w // 2) * 3, (y + h // 2) * 3)
            pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=at, rel=(0, 0), buttons=(0, 0, 0)))
            pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=at, button=1))
        shown = []
        ok = E.welcome_choice(eng, d, self.window, lambda w, img, after=None: shown.append(img), view)
        self.assertTrue(ok)
        o = E.load_options()
        self.assertEqual((o["graphics"], o["music"], o["warnings"], o["hints"], o["welcomed"]),
                         ("classic", "original", False, False, True))
        eng = E.Engine(find_game(CONSPIRACY), 1)                 # and the game obeys them
        eng.settings_menu()
        titles = [t for t, _, _ in eng.menu[1]]
        self.assertNotIn("Ask for a hint", titles)
        self.assertIn("Game settings", titles)
        eng._game_settings_menu()
        self.assertEqual([t for t, _, _ in eng.menu[1]][:2], ["Warnings\tOff", "Hints\tOff"])

    def test_buttons_fit_and_do_not_overlap(self):
        eng = E.Engine(find_game(CONSPIRACY), 1)
        d = Display(eng.game, animate=False)
        rects = [pygame.Rect(r) for r in d.welcome_layout().values()]
        for i, r in enumerate(rects):
            self.assertTrue(pygame.Rect(0, 0, E.SCREEN_W, E.SCREEN_H).contains(r))
            self.assertEqual(r.collidelist(rects[:i] + rects[i + 1:]), -1)
        img = d.welcome_screen(eng, {"graphics": "enhanced", "music": "enhanced", "warnings": True, "hints": True},
                               {("music", "mt32")}, (150, 100))
        self.assertEqual(img.get_size(), (E.SCREEN_W, E.SCREEN_H))


if __name__ == "__main__":
    unittest.main()
