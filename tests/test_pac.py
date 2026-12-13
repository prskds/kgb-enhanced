"""Chapter/map packs and room composition, against the real game files (kgb_original or KGB_DIR)."""
import os
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from kgb.gamefiles import DEFAULT_GAME_DIR, GameDir, GameNotFound, project_game_dirs  # noqa: E402
from kgb.pac import Pack, Part, Zone, render_room  # noqa: E402

PATH = os.environ.get("KGB_DIR") or (DEFAULT_GAME_DIR if os.path.isdir(DEFAULT_GAME_DIR) else None)
try:
    GAME = GameDir(PATH) if PATH else None
except GameNotFound:
    GAME = None

# A Conspiracy (CD) copy in the project, if there is one: the only edition with chapter 4.
_csp = [p for p in project_game_dirs() if GameDir(p).edition == "Conspiracy"]
CSP = GameDir(_csp[0]) if _csp else None


class Records(unittest.TestCase):
    def test_part_fields(self):
        p = Part(struct.pack("<BBHH", 0xfe, 0xd5, 0x5000 | (3 << 7) | 0x22, 0x8000 | 0x200 | (2 << 3) | 1))
        self.assertEqual((p.x, p.y), (-4, -43))
        self.assertEqual((p.bank, p.frame, p.color), (3, 0x22, 0x50))
        self.assertEqual((p.rows, p.cols), (2, 6))      # columns doubled by bit 9
        self.assertTrue(p.hflip and p.alt_h and not p.vflip)

    def test_zone_codes(self):
        z = lambda a: Zone(struct.pack("<BBBBH", 0, 1, 0, 1, a))   # noqa: E731
        self.assertEqual((z(0xff6d).link, z(0xff6d).character), (0x6d, None))
        self.assertEqual((z(0x0016).link, z(0x0016).character), (None, None))   # the room
        self.assertEqual(z(0x0b18).character, (2, 0x318))

    def test_zone(self):
        z = Zone(bytes([0, 9, 0, 147, 4, 0xff]))
        self.assertEqual((z.x1, z.x2, z.link), (0, 18, 4))
        self.assertTrue(z.contains(5, 100))
        self.assertIsNone(Zone(bytes([0, 9, 0, 147, 0x8b, 0x6a])).link)


@unittest.skipUnless(GAME, "game files not found (kgb_original or KGB_DIR)")
class RealPacks(unittest.TestCase):
    game = GAME

    def test_every_room_resolves_its_sprites(self):
        for ch in self.game.chapter_numbers():
            pk = Pack(self.game.read("CHAP%d.PAC" % ch))
            self.assertGreater(pk.room_count, 0)
            for n in range(1, pk.room_count + 1):
                room = pk.room(n)
                for p in room.parts:
                    if not p.hidden:
                        self.assertIsNotNone(pk.sprite(p.bank, p.frame), "CHAP%d room %d" % (ch, n))

    def test_maps_load(self):
        for m in self.game.chapter_numbers():
            pk = Pack(self.game.read("MAP%d.PAC" % m))
            self.assertTrue(pk.banks)

    def test_room_draws_something(self):
        pk = Pack(self.game.read("CHAP1.PAC"))
        room, scr = render_room(pk, 1)
        self.assertEqual(room.clip, (0, 0, 320, 149))
        self.assertGreater(sum(1 for c in scr[:320 * 149] if c), 320 * 149 * 9 // 10)
        self.assertTrue(any(z.link for z in room.zones))

    def test_engine_screenshot(self):
        try:
            import pygame  # noqa: F401
        except ImportError:
            self.skipTest("pygame not installed")
        from kgb import engine
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "shot.png")
            self.assertEqual(engine.run(self.game.root, 1, 1, True, out), 0)
            self.assertGreater(os.path.getsize(out), 10000)

    def test_engine_walks_through_exit(self):
        from kgb.engine import Engine
        eng = Engine(self.game, 1, 1)
        eng.messages.clear()
        z = next(z for z in eng.room.zones if eng.exit_of(z))
        dest = eng.exit_of(z)
        self.assertTrue(eng.click(z.x1 + 1, z.y1 + 1))
        # the door's script either lets you through or says why not
        self.assertTrue(eng.room.number == dest or eng.messages, (eng.room.number, dest))


@unittest.skipUnless(CSP, "no Conspiracy copy (CSPPRG.EXE) in a kgb_original* folder")
class ConspiracyPacks(RealPacks):
    """The same checks on the CD release, plus its fourth chapter."""
    game = CSP

    def test_has_four_chapters(self):
        self.assertEqual(CSP.edition, "Conspiracy")
        self.assertEqual(CSP.chapter_numbers(), [1, 2, 3, 4])
        self.assertEqual(Pack(CSP.read("CHAP4.PAC")).room_count, 41)

    def test_chapter4_rooms_draw(self):
        pk = Pack(CSP.read("CHAP4.PAC"))
        drawn = 0
        for n in range(1, pk.room_count + 1):
            room, scr = render_room(pk, n)
            drawn += any(scr[:320 * 149])
        self.assertGreaterEqual(drawn, 40)          # room 32 places one part that draws nothing

    def test_engine_opens_chapter4_and_walks(self):
        from kgb.engine import Engine
        eng = Engine(CSP, 4, 1)
        self.assertIn("Conspiracy  chapter 4", eng.caption())
        eng.messages.clear()
        z = next(z for z in eng.room.zones if eng.exit_of(z))
        dest = eng.exit_of(z)
        self.assertTrue(eng.click(z.x1 + 1, z.y1 + 1))
        self.assertTrue(eng.room.number == dest or eng.messages, (eng.room.number, dest))

    def test_chapter4_starts_on_quay_19(self):
        from kgb.engine import Engine
        eng = Engine(CSP, 4)
        self.assertEqual((eng.room.number, eng.room_name()), (22, "quay 19"))
        self.assertEqual(eng.state.clock, (5, 8, 0))
        dests = {eng.room_name(eng.exit_of(z)) for z in eng.room.zones if eng.exit_of(z)}
        self.assertIn("jetty", dests)

    def test_taxi_from_quay_19_to_department_7(self):
        """Walkthrough step 1: leave quay 19 and take a cab to Department 7 (KGB building)."""
        from kgb.engine import Engine
        eng = Engine(CSP, 4)
        self.assertEqual(eng.clock_text(), "day 5 08:00")
        street = next(z for z in eng.room.zones if eng.leaves(z))
        self.assertTrue(eng.click(street.x1 + 1, street.y1 + 1))
        header, items = eng.choice_list()
        self.assertEqual([(t, kids) for e, t, kids in items], [("You go to…", True)])
        eng.choose(items[0][0], True)
        header, items = eng.choice_list()
        self.assertIsNone(header)                          # no heading over the submenu
        texts = [t for e, t, kids in items]
        self.assertIn("Department 7.", texts)
        self.assertNotIn("Gorki street.", texts)          # not known yet at the start
        box = eng.choice_box()
        rect = next(r for e, t, k, r in box[5] if t == "Department 7.")
        self.assertTrue(eng.click(rect[0] + 2, rect[1] + 2))
        self.assertEqual((eng.room.number, eng.room_name()), (30, "KGB building"))
        self.assertEqual(eng.clock_text(), "day 5 08:30")

    def test_agabekov_drives_out_at_9_15(self):
        """Walkthrough: wait outside the KGB building until 9:15, when Agabekov drives out."""
        from kgb.engine import Engine
        eng = Engine(CSP, 4, 30)
        eng.messages.clear()
        while eng.vm.clock[:3] < (5, 9, 15):
            eng.pass_time()
        self.assertIn("A car drives out of the Department 7 garage.", eng.messages)
        self.assertIn("It looks like Agabekov at the wheel.", eng.messages)
    def test_door_links_match_rooms(self):
        """Nearly every door zone is one end of the link it names (the rest the game ignores)."""
        for ch in CSP.chapter_numbers():
            st, pk = CSP.chapter_state(ch), Pack(CSP.read("CHAP%d.PAC" % ch))
            doors = [(n, z.link) for n in range(1, pk.room_count + 1) for z in pk.room(n).zones
                     if z.link is not None]
            matched = sum(1 for n, link in doors if n in st.link_ends(link))
            self.assertGreater(matched, len(doors) * 0.95, "chapter %d" % ch)

    def test_conspiracy_text_decodes(self):
        b = CSP.phrases(4, "A")
        self.assertTrue(b.conspiracy)
        self.assertEqual(b.get(1), "Great Patriotic War street")
        self.assertEqual(b.get(571), "Progress of Mankind Street")
        self.assertEqual(CSP.phrases(1, "A").get(1), "What a superb office you have, comrade!")
        for ch, lang in CSP.chapters():
            if lang == "D" and ch >= 3:
                continue                            # German chapters 3-4: known decode gap
            bad = [i for i, t in CSP.phrases(ch, lang).all() if not t and i]
            self.assertLess(len(bad), 50, "CHAP%d%s" % (ch, lang))

    def test_engine_rejects_missing_chapter(self):
        from kgb.engine import Engine
        with self.assertRaises(ValueError):
            Engine(CSP, 5, 1)


@unittest.skipUnless(CSP, "no Conspiracy copy (CSPPRG.EXE) in a kgb_original* folder")
class Verbs(unittest.TestCase):
    """Verbs on characters, room objects, the room and inventory items (script sections 1-4)."""

    def engine(self, chapter, room=None):
        from kgb.engine import Engine
        eng = Engine(CSP, chapter, room)
        eng.messages.clear()
        return eng

    def test_verbs_come_from_the_script(self):
        from kgb import vm as V
        m = self.engine(4).vm
        self.assertEqual(m.verbs_for(V.CHR)[:2], [V.INSPECT, V.TALK])
        self.assertEqual(m.verbs_for(V.ITEM), [V.INSPECT, V.USE, V.DESTROY])
        self.assertIn(V.GIVE, m.verbs_for(V.CHR, held=True))
        self.assertEqual(m.verbs_for(V.ROOM, held=True), [V.DROP])

    def test_quay_objects_are_inspected(self):
        """Quay 19's 'doors' 110-112 are the port, the guard cabin and the water."""
        from kgb import vm as V
        eng = self.engine(4)
        z = next(z for z in eng.room.zones if z.link == 111)
        x, y = (z.x1 + z.x2) // 2, (z.y1 + z.y2) // 2
        self.assertEqual(eng.status((x, y)), "Inspect the guard cabin.")
        eng.click(x, y)
        self.assertTrue(eng.messages[0].startswith("A weatherbeaten cabin."))
        self.assertEqual(eng.vm.default_verb(V.LINK, 109), V.GO)

    def test_say_after_select_says_one_line(self):
        from kgb import vm as V
        eng = self.engine(1)
        eng.do(V.USE, V.LINK, 126)
        self.assertEqual(eng.messages, ['Testing the keyboard, you notice that the uppercase "T" is weak.'])

    def test_take_from_a_container(self):
        """Inspecting the counter in room 35 finds the cards; Take puts them in the inventory."""
        from kgb import vm as V
        eng = self.engine(1, 35)
        eng.do(V.INSPECT, V.LINK, 71)
        self.assertIn("You find cards.", eng.messages[-1])
        self.assertEqual([t for t, _, _ in eng.menu[1]], ["Take the cards."])
        eng.choose(0, False)
        self.assertIn(11, eng.vm.inventory())

    def test_characters_stand_in_their_rooms(self):
        """The gallery (ch4 room 25) shows the western woman and the gallery woman."""
        from kgb import vm as V
        eng = self.engine(4, 25)
        self.assertEqual(sorted(eng._present()), [22, 23])
        z = next(z for z in eng.room.zones if z.character == (22, 0x38E))
        x, y = (z.x1 + z.x2) // 2, (z.y1 + z.y2) // 2
        self.assertEqual(eng.target_at(x, y), (V.CHR, 22))
        self.assertEqual(eng.status((x, y)), "Talk to the western woman.")

    def test_item_in_hand(self):
        from kgb import vm as V
        eng = self.engine(1)
        eng.inventory_menu()
        card = eng.vm.inventory().index(next(i for i in eng.vm.inventory() if eng.name(V.ITEM, i) == "the ID card"))
        eng.choose(card, True)
        eng.choose(0, False)                                    # Take the ID card.
        self.assertEqual(eng.verb_text(eng.default_verb((V.CHR, 31)), V.CHR, 31),
                         "Give the ID card to Belov.")
        self.assertTrue(eng.back())
        self.assertIsNone(eng.held)


@unittest.skipUnless(CSP, "needs the Conspiracy CD copy")
class Conversations(unittest.TestCase):
    """Talking, played through chapter 1's opening (the Golitsin mission)."""

    def engine(self, chapter=1, room=None):
        from kgb.engine import Engine
        eng = Engine(CSP, chapter, room)
        eng.messages.clear()
        return eng

    def topics(self, eng):
        return {eng._choice_text(off): [eng._choice_text(o) for _, o, _, _ in eng.vm.choices(e)]
                for e, off, _, kids in eng.vm.choices() if kids}

    def pick(self, eng, text):
        for e, off, _, kids in eng.vm.choices():
            for e2, o2, _, k2 in eng.vm.choices(e):
                if eng._choice_text(o2) == text:
                    eng.menu_parent = e
                    return eng.choose(e2, k2)
            if eng._choice_text(off) == text:
                return eng.choose(e, kids)
        self.fail("no choice %r in %r" % (text, self.topics(eng) or eng.choice_list()))

    def test_belov_topics(self):
        from kgb import vm as V
        eng = self.engine()
        eng.do(V.TALK, V.CHR, 31)
        topics = self.topics(eng)
        self.assertEqual(list(topics), ["You say", "You ask about", "You talk about", "You ask for"])
        self.assertEqual(topics["You ask about"], ["Belov.", "your other colleagues.", "Vovlov.", "Galushkin."])
        self.pick(eng, "Vovlov.")
        self.assertEqual(eng.messages, ["Comrade major Vovlov is an exemplary officer and new-thinking toiler!"])
        self.assertEqual([m.speaker for m in eng.messages], [31])       # your line isn't repeated
        self.assertIsNone(eng.talk_with)                       # no replies: the talk is over
        eng.do(V.TALK, V.CHR, 31)
        self.assertNotIn("Vovlov.", self.topics(eng)["You ask about"])    # asked once only

    def test_replies_and_repeats(self):
        from kgb import vm as V
        eng = self.engine()
        eng.do(V.TALK, V.CHR, 31)
        self.pick(eng, "A pity we have no female colleagues here.")
        self.assertEqual(eng.messages[-1], "Obsessed with such matters, Rukov?")
        self.assertEqual(eng.messages[-1].speaker, 31)                 # spoken by Belov, not narration
        self.assertEqual([t for _, t, _ in eng.choice_list()[1]],
                         ["Naturally!", "Of course not! Just diligently anti-sexist, as current thinking exhorts."])
        self.pick(eng, "Naturally!")
        self.assertEqual(eng.messages[-1], "Have yourself examined.")
        eng.do(V.TALK, V.CHR, 31)
        self.pick(eng, "A pity we have no female colleagues here.")
        self.assertIn("We have already discussed this", eng.messages[-1])
        eng.do(V.TALK, V.CHR, 31)
        eng.messages.clear()
        self.assertTrue(eng.back())                            # Esc leaves the conversation
        self.assertIsNone(eng.talk_with)
        self.assertEqual(eng.vm.choices(), [])

    def test_narration_pages_and_portraits(self):
        """Phrase bit 12 = narration; '^' starts a new box; Vovlov speaks with his portrait."""
        from kgb.engine import Engine
        from kgb.display import Display
        import pygame
        eng = Engine(CSP, 1)
        self.assertEqual([m.speaker for m in eng.messages], [0, 0])
        self.assertTrue(eng.messages[0].endswith("hates your guts!"))
        eng.goto(eng.room.number)
        self.assertIsNone(eng.portrait_of(31))                 # Belov has none
        pygame.init()
        pic = Display(CSP).portrait("VOVL")
        self.assertEqual(pic.size, (149, 133))
        self.assertEqual(len(pic.sequences), 6)
        self.assertEqual(pic.sequences[0][0], [3, 4])          # eyes, mouth

    def test_vovlov_fetches_you(self):
        """Straight to Vovlov's door: he comes out (rectangle from door 109, then he fades in),
        speaks in the corridor, goes back in, and the view wipes from the left to his office."""
        from kgb import vm as V
        eng = self.engine()
        eng.do(V.GO, V.LINK, 106)
        self.assertEqual([(e.kind, e.side) for e in eng.tail_effects], [("wipe", 1)])   # door on the right
        eng.tail_effects.clear()                                # (it would have played by now)
        eng.do(V.GO, V.LINK, 109)
        first, second = eng.messages[:2]
        self.assertEqual(first, "Ah, Rukov. Come with me!")
        self.assertEqual(first.scene[0], 45)                    # said in the corridor
        self.assertEqual([(e.kind, e.who, e.door) for e in first.effects], [("in", 30, (62, 72))])
        self.assertEqual([(e.kind, e.who) for e in second.effects], [("out", 30), ("wipe", 0)])
        self.assertEqual((second.effects[1].side, second.scene[0]), (0, 43))

    def test_phone_conversation(self):
        """Using the phone and calling Belov plays numbered conversation 1 of his record."""
        from kgb import vm as V
        eng = self.engine()
        eng.do(V.USE, V.LINK, 129)
        self.pick(eng, "Belov.")
        self.assertEqual(eng.messages[-1], "Belov.")
        self.assertEqual(eng.messages[-1].speaker, 31)
        self.pick(eng, "Guess who!")
        self.assertEqual(eng.messages[-1], "Rukov! Beware antisocial pranksterism!")

    def test_golitsin_mission_opening(self):
        """Vovlov's briefing, the militiaman, the key to Golitsin's drawer."""
        from kgb import vm as V
        eng = self.engine()
        eng.pass_time()
        self.assertIn("Your phone rings.", eng.messages[-1])
        for link in (106, 109):
            eng.do(V.GO, V.LINK, link)
        self.assertEqual(eng.room.number, 43)
        self.assertTrue(any("Golitsin" in m for m in eng.messages))
        eng.do(V.GO, V.LINK, 109)
        eng.do(V.GO, V.LINK, 111)
        self.pick(eng, "Golitsin's office.")
        self.assertEqual(eng.room.number, 48)
        trips = [e for m in eng.messages for e in m.effects if e.kind == "travel"]
        trips += [e for e in eng.tail_effects if e.kind == "travel"]
        self.assertEqual([(e.picture, e.to[0]) for e in trips], [("MOSC128", 48)])
        eng.do(V.GO, V.LINK, 136)                              # no papers shown: he stops you
        self.assertEqual(eng.room.number, 48)
        card = next(i for i in eng.vm.inventory() if eng.name(V.ITEM, i) == "the ID card")
        eng.hold(card)
        eng.do(V.GIVE, V.CHR, 36)
        eng.do(V.GO, V.LINK, 136)
        self.assertEqual(eng.room.number, 49)
        eng.do(V.INSPECT, V.LINK, 144)
        self.assertIsNone(eng.menu)                            # the drawer is locked
        eng.do(V.GO, V.LINK, 136)
        eng.do(V.TALK, V.CHR, 36)
        self.pick(eng, "the key to Golitsin's drawer.")
        self.assertEqual(eng.messages[-1], "He hands you a small key.")
        eng.back()
        eng.do(V.GO, V.LINK, 136)
        key = next(i for i in eng.vm.inventory() if eng.name(V.ITEM, i) == "the small key")
        eng.hold(key)
        self.assertEqual(eng.default_verb((V.LINK, 144)), V.USE_ON)
        eng.do(V.USE_ON, V.LINK, 144)
        self.assertIn("You've opened the drawer.", eng.messages[-1])
        self.assertEqual([t for t, _, _ in eng.menu[1]], ["Take the newspaper cutting.", "Take the recorder."])


@unittest.skipUnless(CSP, "needs the Conspiracy CD copy")
class Sequences(unittest.TestCase):
    def test_reply_panel_fits_its_text(self):
        from kgb.engine import Engine, SCREEN_W
        from kgb import vm as V
        eng = Engine(CSP, 1)
        eng.skip_effects()
        while eng.messages:
            eng.click(0, 0)
        eng.do(V.TALK, V.CHR, 31)
        while eng.messages:
            eng.click(0, 0)
        first = eng.choice_box()[5][0]
        eng.choose(first[0], first[2])                 # "You say"
        x, y, w, h, header, rows = eng.choice_box()
        self.assertIsNone(header)
        self.assertTrue(0 <= x and x + w <= SCREEN_W)
        for e, line, kids, (rx, ry, rw, rh) in rows:
            self.assertLessEqual(eng.small_width(line), rw)

    def test_inventory_screen_and_map(self):
        from kgb.engine import Engine, SLOT, MAP_BUTTON
        from kgb import vm as V
        eng = Engine(CSP, 1)
        eng.skip_effects()
        while eng.messages:
            eng.click(0, 0)
        slot = ((SLOT[0] + SLOT[2]) // 2, (SLOT[1] + SLOT[3]) // 2)
        eng.click(*slot)
        self.assertEqual(eng.mode, "inventory")
        spots = dict(eng.inventory_spots())
        self.assertIn((V.CHR, 0x29), spots)           # Rukov's figure: "Talk to yourself."
        r = spots[(V.ITEM, 1)]
        eng.click((r[0] + r[2]) // 2, (r[1] + r[3]) // 2)
        self.assertEqual(eng.held, 1)                  # "Take the rubles."
        eng.click(*slot)                               # back to the room, still holding them
        self.assertIsNone(eng.mode)
        self.assertEqual(eng.held, 1)
        eng.click(*slot)                               # put them away
        self.assertIsNone(eng.held)
        eng.click(MAP_BUTTON[0] + 5, MAP_BUTTON[1] + 5)
        self.assertEqual(eng.mode, "map")
        self.assertIsNotNone(eng.map_room())
        eng.frame()

    def test_pointer_and_verb_square(self):
        from kgb.engine import Engine, CURSOR_ARROW
        from kgb import vm as V
        eng = Engine(CSP, 1)
        while eng.messages:
            eng.click(0, 0)
        belov = (275, 80)
        bank, idx, shift, centred = eng.pointer(belov)
        self.assertEqual((idx, shift, centred), (V.TALK, 0, True))     # the word TALK
        self.assertEqual(eng.pointer((100, 180))[1], CURSOR_ARROW)     # the panel: the arrow
        eng.right_click(160, 70)
        sx, sy = eng.square
        self.assertEqual((sx, sy), (160 - 48, 70 - 24))
        eng.click(sx + 10, sy + 40)                                    # LISTEN
        self.assertIsNone(eng.square)
        self.assertEqual(eng.default_verb((V.CHR, 31)), V.LISTEN)
        self.assertEqual(eng.pointer(belov)[1], V.LISTEN)
        eng.right_click(160, 70)
        eng.click(sx + 40, sy + 20)                                    # SMART POINTER
        self.assertEqual(eng.default_verb((V.CHR, 31)), V.TALK)

    def test_chapter_sentences(self):
        self.assertEqual(CSP.chapter_sentence(1, "A"), "Moscow, August 14, 1991. KGB Department P…")
        self.assertEqual(CSP.chapter_sentence(3, "D"), "Leningrad, den 17. August 1991. Die Hafenanlagen…")

    def test_title_is_318_wide(self):
        frames = CSP.load_bank("POLTIT")
        self.assertEqual((frames[0].w, frames[0].h), (318, 36))     # 9-bit width
        self.assertIsNotNone(frames[0].pixels)
        if any(GameDir(p).edition == "KGB (1992)" for p in project_game_dirs()):
            self.assertEqual(CSP.title_bank()[0].w, 112)          # the port shows "KGB"

    def test_chapter_opens_with_its_picture(self):
        from kgb.engine import Engine
        eng = Engine(CSP, 1)
        intro = eng.messages[0].effects[0]
        self.assertEqual((intro.kind, intro.picture), ("intro", "PLACROUG"))
        self.assertTrue(intro.text.startswith("Moscow"))

    def test_clicks_during_the_opening(self):
        from kgb.engine import Engine
        eng = Engine(CSP, 1)
        intro = eng.messages[0].effects[0]
        eng.playing(0)
        eng.playing(3000)
        eng.click(10, 10)                         # typing: the rest types fast
        self.assertIs(eng.playing(3600), intro)
        self.assertEqual(intro.typed(3600 - intro.part_start("type")), 1.0)
        self.assertIs(eng.playing(60000), intro)  # waits on the sentence
        self.assertEqual(len(eng.messages[0]) > 0, True)
        eng.click(10, 10)                         # then fades out at its own pace
        self.assertIs(eng.playing(60500), intro)
        self.assertIsNone(eng.playing(70000))


@unittest.skipUnless(GAME and GAME.edition == "KGB (1992)", "needs the 1992 copy")
class Edition1992(unittest.TestCase):
    def test_chapter_sentence(self):
        self.assertEqual(GAME.chapter_sentence(1), "Moscow, Wednesday August 14, 1991. KGB offices…")

    def test_three_chapters(self):
        self.assertEqual(GAME.chapter_numbers(), [1, 2, 3])

    def test_chapter1_starts_in_room_44(self):
        from kgb.engine import Engine
        self.assertEqual(Engine(GAME, 1).room.number, 44)


if __name__ == "__main__":
    unittest.main()

