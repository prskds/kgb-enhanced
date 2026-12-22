"""The port's own hints (kgb/hints.py), against each release found in the project (Conspiracy,
the floppy disks, the beta). The game state is set by hand where playing there would take long."""
import contextlib
import io
import os
import sys
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from kgb import hints as H  # noqa: E402
from kgb import vm as V  # noqa: E402
from kgb.gamefiles import BETA, CONSPIRACY, DISK, find_game  # noqa: E402

RELEASES = [g for g in (find_game(CONSPIRACY), find_game(DISK), find_game(BETA)) if g]


def engine(game, chapter):
    from kgb.engine import Engine
    eng = Engine(game, chapter)
    clear(eng)
    return eng


def clear(eng):
    for _ in range(100):
        if not eng.messages:
            break
        eng.back()


def ask(eng):
    """Ask for a hint; the text shown."""
    eng.hint()
    text = str(eng.messages[-1])
    clear(eng)
    return text


def texts(hint_id):
    return next(h for h in H.HINTS if h["id"] == hint_id)["texts"]


def put(eng, room=None, carried=(), **cur):
    """Set the state: the room, items carried, bytes of the current-state record."""
    m = eng.vm
    if room is not None:
        m.data[m.cur + V.CUR_ROOM] = room
        m.data[m.cur + V.TRAVEL_ROOM] = room         # moving sets both (@0x4ab1)
    for i in carried:
        m.data[m.record(3, i) + V.ITEM_OWNER] = V.CARRIED
    for off, value in cur.items():
        m.data[m.cur + int(off[1:], 16)] = value


class Table(unittest.TestCase):
    def test_entries(self):
        ids = [h["id"] for h in H.HINTS]
        self.assertEqual(len(ids), len(set(ids)))
        for h in H.HINTS:
            self.assertIn(h["chapter"], (1, 2, 3, 4), h["id"])
            self.assertTrue(1 <= len(h["texts"]) <= 3, h["id"])
            self.assertTrue(h.get("note"), h["id"])
            self.assertTrue(callable(h["when"]), h["id"])
            self.assertTrue(h["rooms"] is None or isinstance(h["rooms"], tuple), h["id"])
        self.assertEqual({h["chapter"] for h in H.HINTS}, {1, 2, 3, 4})

    def test_list_command(self):
        from kgb.__main__ import main
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(main(["hints"]), 0)
        text = out.getvalue()
        self.assertTrue(text.startswith("%d hints" % len(H.HINTS)))
        self.assertIn("c1-show-id  (chapter 1, rooms 48)", text)
        self.assertIn(texts("c1-show-id")[1], text)

    def test_no_files_from_the_game(self):
        """The hints come from the table only: nothing is read from a release's own files."""
        self.assertFalse(hasattr(H, "parse_texts"))
        with open(H.__file__, encoding="utf-8") as f:
            self.assertNotIn("SQX", f.read())


@unittest.skipUnless(RELEASES, "needs a game copy")
class InEachRelease(unittest.TestCase):
    def each(self, chapter=1):
        for game in RELEASES:
            if chapter in game.chapter_numbers():
                with self.subTest(release=game.edition, chapter=chapter):
                    yield engine(game, chapter)

    def test_every_hint_fits_every_release(self):
        for game in RELEASES:
            for chapter in game.chapter_numbers():
                eng = engine(game, chapter)
                active = {h["id"] for h in H.Hints(eng).active}
                want = {h["id"] for h in H.HINTS if h["chapter"] == chapter}
                self.assertEqual(active, want, (game.edition, chapter))

    def test_start_escalates_and_changes_nothing(self):
        for eng in self.each():
            data, clock = bytes(eng.vm.data), eng.clock_text()
            eng.hint()
            self.assertEqual(eng.messages[-1].speaker, 0)          # narration: red
            clear(eng)
            said = [texts("c1-briefing")[0]] + [ask(eng) for _ in range(2)]
            want = texts("c1-briefing")
            self.assertEqual(said, [want[0], want[1], want[1]])   # the last one repeats
            self.assertEqual((bytes(eng.vm.data), eng.clock_text()), (data, clock))

    def test_golitsins_office(self):
        for eng in self.each():
            put(eng, room=48, x00=eng.vm.cur_byte(0x00) | 0x08, x32=2)       # briefed, phase 2
            self.assertEqual(ask(eng), texts("c1-show-id")[0])
            put(eng, x27=0x10)                                               # ID shown
            put(eng, room=49)
            self.assertEqual(ask(eng), texts("c1-search-desk")[0])
            self.assertEqual(ask(eng), texts("c1-search-desk")[1])
            put(eng, carried=(H.MATCHES, H.BOX_OF_MATCHES, H.BATTERIES))
            self.assertEqual(ask(eng), texts("c1-drawer-key")[0])
            put(eng, carried=(H.SMALL_KEY,))
            self.assertEqual(ask(eng), texts("c1-open-drawer")[0])
            put(eng, carried=(H.RECORDER,))
            self.assertEqual(ask(eng), texts("c1-batteries")[0])

    def test_locked_up_with_mickey(self):
        for eng in self.each():
            put(eng, x00=eng.vm.cur_byte(0x00) | 0x08, x32=5, room=32)
            self.assertEqual(ask(eng), texts("c1-captive-bug")[0])
            eng.vm.data[eng.vm.record(3, H.ROOM_BUG)] |= 0x20                # destroyed
            self.assertEqual(ask(eng), texts("c1-captive-door")[0])
            self.assertEqual(ask(eng), texts("c1-captive-door")[1])

    def test_nothing_fits(self):
        for eng in self.each():
            put(eng, x00=eng.vm.cur_byte(0x00) | 0x08, x32=5, room=44)
            self.assertEqual(ask(eng), H.NOTHING)

    def test_later_chapters_start(self):
        for chapter, first in ((2, "c2-papers"), (3, "c3-board"), (4, "c4-quay")):
            for eng in self.each(chapter):
                self.assertEqual(ask(eng), texts(first)[0])
                self.assertEqual(ask(eng), texts(first)[1])

    def test_new_chapter_new_hints(self):
        for eng in self.each():
            ask(eng)
            eng.chapter = 2                              # as after the chapter changes
            eng.hint()
            self.assertEqual(eng.hints.chapter, 2)


if __name__ == "__main__":
    unittest.main()
