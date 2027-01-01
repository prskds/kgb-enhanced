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


def hint(hint_id):
    return next(h for h in H.HINTS if h["id"] == hint_id)


def texts(hint_id):
    return hint(hint_id)["texts"]


def topics(eng):
    return [h["id"] for h in H.Hints(eng).topics()]


def ask(eng, hint_id=None):
    """Ask for a hint, from the list of topics if there is one (`hint_id`, else the first); the
    text shown."""
    eng.hint()
    if eng.menu:
        about = [t for t, _, _ in eng.menu[1]]
        want = hint(hint_id)["about"] if hint_id else about[0]
        k = [t.lower() for t in about].index(want.lower())
        eng.menu[1][k][2]()
    text = str(eng.messages[-1])
    clear(eng)
    return text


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


def on_kursk_street(eng, room):
    """Galushkin's assignment given, arrived on Kursk Street, now in `room`."""
    m = eng.vm
    put(eng, room=room, x00=m.cur_byte(0x00) | 0x08, x01=m.cur_byte(0x01) | 0x80, x32=5)
    m.data[m.record(2, 1)] |= 0x80


class Table(unittest.TestCase):
    def test_entries(self):
        ids = [h["id"] for h in H.HINTS]
        self.assertEqual(len(ids), len(set(ids)))
        for h in H.HINTS:
            self.assertIn(h["chapter"], (1, 2, 3, 4), h["id"])
            self.assertTrue(h["about"], h["id"])
            self.assertIn(h.get("kind", "goal"), ("goal", "now", "last"), h["id"])
            for rooms, said in [(None, h["texts"])] + list(h.get("here", ())):
                self.assertTrue(1 <= len(said) <= 3, h["id"])
                self.assertTrue(rooms is None or isinstance(rooms, tuple), h["id"])
            self.assertTrue(h.get("note"), h["id"])
            self.assertTrue(callable(h["when"]), h["id"])
            self.assertIsInstance(h.get("rooms", ()), tuple, h["id"])
        self.assertEqual([h["chapter"] for h in H.HINTS if h.get("kind") == "last"], [1, 2, 3, 4])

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
            said = [str(eng.messages[-1])]
            clear(eng)
            want = texts("c1-briefing")
            said += [ask(eng) for _ in range(len(want))]
            for one, text in zip(said, want + want[-1:]):          # the last one repeats
                self.assertTrue(one.startswith(text), (one, text))
            self.assertEqual((bytes(eng.vm.data), eng.clock_text()), (data, clock))

    def test_golitsins_office(self):
        for eng in self.each():
            put(eng, room=48, x00=eng.vm.cur_byte(0x00) | 0x08, x32=2)       # briefed, phase 2
            self.assertEqual(topics(eng)[0], "c1-show-id")
            put(eng, x27=0x10)                                               # ID shown
            put(eng, room=49)
            self.assertEqual(topics(eng)[0], "c1-search-desk")
            self.assertTrue(ask(eng, "c1-search-desk").startswith(texts("c1-search-desk")[0]))
            self.assertTrue(ask(eng, "c1-search-desk").startswith(texts("c1-search-desk")[1]))
            put(eng, carried=(H.MATCHES, H.BOX_OF_MATCHES, H.BATTERIES))
            self.assertIn("c1-drawer-key", topics(eng))
            put(eng, carried=(H.SMALL_KEY,))
            self.assertIn("c1-open-drawer", topics(eng))
            put(eng, carried=(H.RECORDER, H.CASSETTE))
            self.assertIn("c1-play-tape", topics(eng))

    def test_gone_without_looking_round(self):
        """Whoever leaves Golitsin's before having been inside is sent back there."""
        for eng in self.each():
            put(eng, room=37, x00=eng.vm.cur_byte(0x00) | 0x08, x32=2)
            self.assertIn("c1-to-golitsin", topics(eng))

    def test_locked_up_with_mickey(self):
        """What can't wait stands alone, and follows what has been done."""
        for eng in self.each():
            put(eng, x00=eng.vm.cur_byte(0x00) | 0x08, x32=5, room=32)
            self.assertEqual(topics(eng), ["c1-captive-bug"])
            m = eng.vm
            m.data[m.record(3, H.ROOM_BUG)] |= 0x20                          # destroyed
            for who in (H.VERTO, H.RITA):
                m.data[m.record(1, who) + V.CHR_ROOM] = 29
            self.assertEqual(topics(eng), ["c1-captive-listen"])
            put(eng, x16=0x10)                                               # overheard them
            self.assertEqual(topics(eng), ["c1-captive-door"])
            m.data[m.record(1, H.VERTO) + V.CHR_ROOM] = 0                    # he goes to look
            self.assertEqual(topics(eng), ["c1-captive-call"])
            self.assertEqual(ask(eng), texts("c1-captive-call")[0] + " " +
                             hint("c1-captive-call")["clock"](None))

    def test_a_list_of_topics(self):
        for eng in self.each():
            on_kursk_street(eng, 1)
            self.assertEqual(topics(eng), ["c1-dollars", "c1-clipboard", "c1-into-club"])
            eng.hint()
            heading, rows = eng.menu
            self.assertEqual(heading, "A hint about...")
            self.assertEqual([t for t, _, _ in rows], ["Money", "Getting people to talk", "The club"])
            rows[2][2]()
            self.assertIsNone(eng.menu)
            self.assertTrue(str(eng.messages[-1]).startswith(texts("c1-into-club")[0]))
            clear(eng)
            self.assertEqual(eng._new_lines, [])                             # not in the story

    def test_the_room_you_are_in(self):
        """A hint with something to say about this room says that, and comes first."""
        for eng in self.each():
            on_kursk_street(eng, 36)
            self.assertEqual(topics(eng)[0], "c1-into-club")
            self.assertTrue(ask(eng).startswith(hint("c1-into-club")["here"][0][1][0]))

    def test_last_resort(self):
        """With no goal left there is still an answer."""
        for eng in self.each():
            hints = H.Hints(eng)
            hints.active = [h for h in hints.active if h.get("kind") == "last"]
            self.assertEqual([h["id"] for h in hints.topics()], ["c1-last"])
            self.assertEqual(hints.ask(), texts("c1-last")[0])

    def test_later_chapters_start(self):
        for chapter, first in ((2, "c2-papers"), (3, "c3-board"), (4, "c4-quay")):
            for eng in self.each(chapter):
                for text in texts(first)[:2]:
                    self.assertTrue(ask(eng, first).startswith(text), first)

    def test_renamed_people(self):
        """People the story gives another name later don't take their hints with them."""
        for eng in self.each(2):
            before = {h["id"] for h in H.Hints(eng).active}
            m = eng.vm
            for who in range(1, 50):
                at = m.record(1, who) + 8
                m.data[at:at + 2] = m.data[m.record(1, 1) + 8:m.record(1, 1) + 10]
            self.assertEqual({h["id"] for h in H.Hints(eng).active}, before)

    def test_new_chapter_new_hints(self):
        for eng in self.each():
            ask(eng)
            eng.chapter = 2                              # as after the chapter changes
            eng.hint()
            self.assertEqual(eng.hints.chapter, 2)


if __name__ == "__main__":
    unittest.main()
