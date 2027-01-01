"""Chapter/map packs and room composition, against the real game files: each release found in the
project (Conspiracy, the floppy disks, the beta), whatever its folder is called."""
import os
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from kgb.gamefiles import BETA, CONSPIRACY, DISK, find_game  # noqa: E402
from kgb.pac import Pack, Part, Zone, render_room  # noqa: E402

GAME = find_game(BETA)            # KGB, the beta: chapters 1-3
DSK = find_game(DISK)             # KGB on floppy disks: chapters 1-4
CSP = find_game(CONSPIRACY)       # Conspiracy, the CD release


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


@unittest.skipUnless(GAME, "needs the beta copy (kgb_beta)")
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
        # (the floppy opens in Kusnetsov's office, its door shut by the script until the
        # briefing is over: try the rooms in turn for one with a way out)
        for room in range(1, eng.pack.room_count + 1):
            if any(eng.exit_of(z) for z in eng.room.zones):
                break
            eng.enter(room)
            eng.messages.clear()
        z = next(z for z in eng.room.zones if eng.exit_of(z))
        dest = eng.exit_of(z)
        self.assertTrue(eng.click(z.x1 + 1, z.y1 + 1))
        # the door's script either lets you through or says why not
        self.assertTrue(eng.room.number == dest or eng.messages, (eng.room.number, dest))


@unittest.skipUnless(DSK, "needs the floppy disk copy (kgb_disk)")
class DiskPacks(RealPacks):
    """The same checks on the floppy release, plus its fourth chapter."""
    game = DSK

    def test_edition_and_chapters(self):
        self.assertEqual(DSK.edition, DISK)
        self.assertEqual(DSK.chapter_numbers(), [1, 2, 3, 4])

    def test_every_chapter_starts(self):
        from kgb.engine import Engine
        for ch in DSK.chapter_numbers():
            eng = Engine(DSK, ch)
            self.assertTrue(eng.room_name(), ch)
            intro = (eng.messages[0].effects if eng.messages else eng.tail_effects)[0]
            self.assertEqual(intro.kind, "intro")
            self.assertTrue(intro.text, ch)


@unittest.skipUnless(CSP, "needs the Conspiracy copy (conspiracy)")
class ConspiracyPacks(RealPacks):
    """The same checks on the CD release, plus its fourth chapter."""
    game = CSP

    def test_has_four_chapters(self):
        self.assertEqual(CSP.edition, CONSPIRACY)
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
        self.assertIn("Conspiracy (CD)  chapter 4", eng.caption())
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
        self.assertTrue(eng.click(5, 5))                   # the opening text (the port's own) is read
        self.assertFalse(eng.messages)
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


@unittest.skipUnless(CSP, "needs the Conspiracy copy (conspiracy)")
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
        """Inspecting the counter in room 35 finds the cards; the box shows them (the script
        set cur[0x45]); clicking them takes them, with the rectangle to the slot."""
        from kgb import vm as V
        eng = self.engine(1, 35)
        z = next(z for z in eng.room.zones if z.link == 71)
        self.assertEqual(eng.found_items(V.LINK, 71), [11])      # the pointer blinks over it
        eng.click((z.x1 + z.x2) // 2, (z.y1 + z.y2) // 2)
        self.assertIn("You find cards.", eng.messages[-1])
        while eng.messages:
            eng.click(160, 70)
        self.assertEqual(eng.found["items"], [11])
        item, _, (x1, y1, x2, y2) = eng.found_spots()[0]
        self.assertEqual(eng.status(((x1 + x2) // 2, (y1 + y2) // 2)), "Take the cards.")
        eng.click((x1 + x2) // 2, (y1 + y2) // 2)
        self.assertIn(11, eng.vm.inventory())
        self.assertIsNone(eng.found)                             # nothing left: the box closes
        queued = eng.messages[0].effects if eng.messages else eng.tail_effects
        self.assertEqual([e.kind for e in queued], ["take"])
        self.assertEqual(eng.found_items(V.LINK, 71), [])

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

    def test_click_outside_the_replies_ends_the_talk(self):
        """The port's own: a click outside the reply panel closes it, as the square does."""
        from kgb import vm as V
        eng = self.engine()
        eng.do(V.TALK, V.CHR, 31)
        self.assertTrue(eng.vm.choices())
        eng.click(5, 5)                                        # outside: the talk is over
        self.assertEqual(eng.vm.choices(), [])
        self.assertIsNone(eng.talk_with)
        eng.vm.must_answer = lambda: True                      # a reply must be picked: it stays
        eng.do(V.TALK, V.CHR, 31)
        eng.click(5, 5)
        self.assertTrue(eng.vm.choices())

    def test_drop_anywhere_on_the_floor(self):
        """The landing's own floor zone is 12x9 pixels: the port drops a held item on any spot
        that is no zone, where the room has a floor zone, and such a spot looks at the floor
        while something lies on it, to take it back."""
        from kgb import vm as V
        eng = self.engine(1, 24)
        r = eng.vm.record(3, 36)                               # the clipboard
        eng.vm.data[r + V.ITEM_OWNER], eng.vm.data[r + V.ITEM_ROOM] = V.CARRIED, 0
        self.assertIsNone(eng.target_at(125, 140))             # nothing there with empty hands
        eng.hold(36)
        self.assertEqual(eng.target_at(125, 140), (V.ROOM, 24))
        eng.click(125, 140)
        self.assertEqual((eng.vm.field(3, 36, V.ITEM_OWNER), eng.vm.field(3, 36, V.ITEM_ROOM)), (0, 24))
        self.assertEqual(eng.target_at(125, 140), (V.ROOM, 24))  # empty-handed: the floor, as
        eng.messages.clear()                                     # something lies on it
        eng.click(125, 140)
        self.assertIn("You find a clipboard.", eng.messages[0])
        self.assertEqual(eng.found["items"], [36])
        eng.messages.clear()
        x1, y1, x2, y2 = eng.found_box()
        from kgb.engine import CURSOR_ARROW
        c = eng.found_buttons()["close"]
        self.assertEqual(eng.pointer(((c[0] + c[2]) // 2, (c[1] + c[3]) // 2))[1], CURSOR_ARROW)
        eng.click(x1 + 1, y1 + 1)                                # inside, on no item: stays up
        self.assertIsNotNone(eng.found)
        eng.click(x2 + 5, y1)                                    # outside the box: it closes
        self.assertIsNone(eng.found)
        self.assertEqual(eng.vm.field(3, 36, V.ITEM_ROOM), 24)   # the clipboard still there
        eng.click(125, 140)
        eng.messages.clear()
        (item, (cx, cy), _), = eng.found_spots()
        eng.click(cx, cy)                                        # taken back
        self.assertEqual(eng.vm.field(3, 36, V.ITEM_OWNER), V.CARRIED)
        self.assertIsNone(eng.target_at(125, 140))               # nothing on the floor again

    def test_a_body_is_searched_not_talked_to(self):
        from kgb import vm as V
        eng = self.engine(1, 9)
        eng.vm.data[eng.vm.record(1, 12) + V.CHR_ROOM] = 9
        self.assertEqual(eng.default_verb((V.CHR, 12)), V.TALK)   # Lyonka standing
        eng.vm.set(0x2A00 | 12, 2)                             # knocked down (choice 222)
        self.assertEqual(eng.default_verb((V.CHR, 12)), V.INSPECT)

    def test_the_guard_does_not_break_the_microphone(self):
        """The port's own (chapter 2): the Department 7 guard hands back the microphone left
        with him unbroken, and says nothing about breaking it."""
        from kgb import vm as V
        eng = self.engine(2, 43)
        vm = eng.vm
        vm.data[vm.record(3, 28) + V.ITEM_OWNER] = 11          # left with the guard
        vm.run(0x5b86)                                         # L5b86: your belongings back
        eng._settle()
        self.assertEqual(eng.messages, ["The guard hands you back your belongings."])
        self.assertEqual(vm.field(3, 28, V.ITEM_OWNER), V.CARRIED)
        self.assertFalse(vm.data[vm.record(3, 28)] & 0x20)     # t3[28].bit2: not broken

    def test_no_line_flashes_as_a_portrait_comes_in(self):
        """Enhanced: the reply is not drawn over the squares while the portrait comes in (it
        showed for one frame, went, then came back); they fill in over the room, not the menu."""
        import pygame
        from kgb import vm as V
        from kgb.display import Display
        pygame.init()
        pygame.display.set_mode((320, 200))
        eng = self.engine(1, 37)
        eng.tail_effects.clear()
        eng.options["graphics"] = "enhanced"
        d = Display(eng.game, animate=False)
        eng.display, d.hires_k = d, 3
        eng.do(V.TALK, V.CHR, 38)                              # uncle Vanya
        t = 1000
        for _ in range(60):
            d.compose(eng, (5, 190), t)
            t += 16
        while eng.messages and not eng.vm.choices():
            eng.back()
            for _ in range(40):
                d.compose(eng, (5, 190), t)
                t += 16
        entry, off, _, kids = next(c for c in eng.vm.choices(next(c for c in eng.vm.choices())[0]))
        eng.choose(entry, kids)
        reply = str(eng.messages[0])
        first = reply.split()[0]
        d.compose(eng, (5, 190), t)
        self.assertIsNotNone(d._zoom)
        while d._zoom:
            self.assertFalse(any(first in op[1] for op in d._ops), t)
            t += 16
            d.compose(eng, (5, 190), t)

    def test_the_guard_has_his_own_line(self):
        """The port's own (chapter 2): the corridor guard, finding you at the phone in an empty
        office, no longer says Agabekov's greeting; Agabekov still does."""
        from kgb import vm as V
        eng = self.engine(2, 46)
        vm = eng.vm
        eng.messages.clear()
        vm.data[vm.record(1, 10) + V.CHR_ROOM] = 46            # the guard has come in
        eng.do(V.USE, V.LINK, 196)
        self.assertEqual([str(m) for m in eng.messages],
                         ["What are you doing in here, comrade? Out!",
                          "You are escorted down to the street."])
        eng = self.engine(2, 44)
        vm = eng.vm
        eng.messages.clear()
        vm.data[vm.record(1, 13) + V.CHR_ROOM] = 0
        vm.run(0x5e9f)                                         # event37: Agabekov comes back
        self.assertTrue(str(eng.messages[0]).startswith("You must be Rukov!"))

    def test_an_item_left_on_the_car_stays_reachable(self):
        """Chapter 2: something put on the car outside the KGB building is found on the street
        once the car has gone, and the car's spot takes it again when it is back."""
        from kgb import vm as V
        eng = self.engine(2, 54)
        vm = eng.vm
        car = vm.record(4, 46) + 3                             # LINK_A
        vm.data[car] = 54                                      # parked outside
        r = vm.record(3, 10)                                   # the mission instructions
        vm.data[r + V.ITEM_OWNER], vm.data[r + V.ITEM_ROOM] = V.CARRIED, 0
        eng.hold(10)
        self.assertEqual(eng.target_at(290, 140), (V.LINK, 46))
        eng.click(290, 140)
        self.assertEqual((vm.field(3, 10, V.ITEM_ROOM), vm.field(3, 10, V.ITEM_LINK)), (54, 46))
        self.assertEqual(eng.found_items(V.ROOM, 54), [])      # on the car, not the street
        vm.data[car] = 0                                       # the car drives off
        self.assertEqual(eng.found_items(V.ROOM, 54), [10])
        self.assertEqual(eng.target_at(290, 140), (V.ROOM, 54))
        eng.messages.clear()
        eng.click(290, 140)
        self.assertEqual(eng.found["items"], [10])
        eng.messages.clear()
        (item, (cx, cy), _), = eng.found_spots()
        eng.click(cx, cy)                                      # taken back
        self.assertEqual(vm.field(3, 10, V.ITEM_OWNER), V.CARRIED)

    def test_savinkov_hears_what_chapkin_told_you(self):
        """Chapter 2: with Chapkin questioned, "Yes, indeed" leads to conversation 9, which is in
        Savinkov's second record; the talk ended there with him in the room and nothing to say."""
        from kgb import vm as V
        for tell in (True, False):
            eng = self.engine(2, 1)
            vm = eng.vm
            for k in [*range(1731, 1890), *range(1896, 1936)]:
                vm.mark_said(0xC000 | k)
            vm.data[vm.cur + 2] |= 0x08                          # Chapkin has talked (L607e)
            vm.data[vm.record(1, 15) + V.CHR_ROOM] = 1
            vm.set(0x2A00 | 15, 3)
            vm.run(0x611A)                                       # Savinkov comes in
            said = []
            for _ in range(40):
                shown = eng.choice_list()[1]
                texts = [t for _, t, _ in shown]
                if not shown or any("Restart" in t for t in texts):
                    break
                self.assertTrue(vm.must_answer(), texts)         # he waits for an answer
                want = [i for i, t in enumerate(texts) if t.startswith("Yes, indeed")] or \
                    [i for i, t in enumerate(texts) if ("nothing more" in t) != tell] or [0]
                said.append(texts[want[0]])
                eng.choose(shown[want[0]][0], shown[want[0]][2])
            self.assertIn("I learned nothing more, comrade major.", said)
            if tell:
                self.assertGreater(len(said), 15)
                self.assertEqual(vm.field(1, 3, V.CHR_ROOM), 0)  # satisfied, he has gone
                self.assertFalse(eng.choice_list()[1])
            else:
                self.assertTrue(any("Restart" in t for t in texts))

    def test_numbered_conversations_run_on_through_the_records(self):
        """@0x24c5: the count goes on into the character's next records."""
        eng = self.engine(2, 1)
        vm = eng.vm
        for who, first, total in ((3, 8, 9), (14, 5, 6), (46, 1, 2)):
            for n in range(1, total + 2):
                before = bytes(vm.data)
                self.assertEqual(vm.converse(who, n), n <= total, (who, n))
                vm.data[:] = before
                eng.messages.clear()

    def test_chapkin_is_talked_to_once_injected(self):
        """Chapter 2: knocked out, a click looks at Chapkin; the syringe wakes him, and a click
        talks to him; dead, it looks at him again."""
        from kgb import vm as V
        eng = self.engine(2, 2)
        vm = eng.vm
        vm.data[vm.record(1, 15) + V.CHR_ROOM] = 2
        vm.set(0x2A00 | 15, 1)
        self.assertEqual(eng.default_verb((V.CHR, 15)), V.INSPECT)
        at = vm.record(3, 33)
        vm.data[at + V.ITEM_OWNER] = V.CARRIED
        vm.data[at + 14] = 1                                     # the syringe is full
        eng.held = 33
        eng.messages.clear()
        eng.do(V.USE_ON, V.CHR, 15)
        self.assertTrue(any("eyelids flutter" in str(m) for m in eng.messages), eng.messages)
        eng.held = None
        self.assertEqual(vm.get(0x2A00 | 15), 3)
        self.assertEqual(eng.default_verb((V.CHR, 15)), V.TALK)
        vm.set(0x2A00 | 15, 2)
        self.assertEqual(eng.default_verb((V.CHR, 15)), V.INSPECT)
        eng = self.engine(3, 6)                                  # Kapiton, snoring, is also a 3
        eng.vm.set(0x2A00 | 4, 3)
        self.assertEqual(eng.default_verb((V.CHR, 4)), V.INSPECT)

    def test_chapkin_questioned_until_you_leave(self):
        """Chapter 2: the talk with the injected Chapkin goes on after each answer (his portrait
        stays), until you leave it or the drug has run its course."""
        from kgb import vm as V
        eng = self.engine(2, 2)
        vm = eng.vm
        vm.data[vm.record(1, 15) + V.CHR_ROOM] = 2
        vm.set(0x2A00 | 15, 3)
        eng.messages.clear()

        def ask():
            while eng.choice_list()[1][0][2]:                    # "You say"
                eng.choose(*eng.choice_list()[1][0][::2])
            eng.choose(*eng.choice_list()[1][0][::2])
            self.assertTrue(all(m.speaker == 15 for m in eng.messages), eng.messages)
            eng.messages.clear()

        eng.do(V.TALK, V.CHR, 15)
        ask()
        self.assertTrue(vm.choices())
        self.assertEqual(eng.talking_to(), 15)
        self.assertTrue(eng.back())                              # Esc: out of the talk
        self.assertFalse(vm.choices())
        self.assertIsNone(eng.talk_with)
        eng.do(V.TALK, V.CHR, 15)
        for _ in range(40):
            if not vm.choices():
                break
            ask()
        self.assertFalse(vm.choices())                           # it ends by itself
        self.assertIsNone(eng.talk_with)

    def test_waking_from_the_bed_drops_the_use_pointer(self):
        """Chapter 2: the bed used with the pointer set to USE puts you to sleep; you wake with
        the smart pointer, so that Chapkin's body is looked at. Any other bed leaves it."""
        from kgb import vm as V
        eng = self.engine(2, 1)
        eng.vm.mark_said(0xC000 | 1731)
        eng.messages.clear()
        eng.verb_mode = V.USE
        eng.do(V.USE, V.LINK, 37)
        self.assertEqual(eng.verb_mode, V.USE)
        eng.messages.clear()
        eng.do(V.USE, V.LINK, 22)
        self.assertIsNone(eng.verb_mode)
        eng.vm.set(0x2A00 | 15, 1)
        self.assertEqual(eng.default_verb((V.CHR, 15)), V.INSPECT)

    def test_the_quit_box_shrinks_and_layers_are_kept(self):
        """Enhanced, big resolutions: "Press Esc again to quit." by the menus' steps; the picture
        made of a menu is used again while nothing in it changes."""
        import pygame
        from kgb.display import Display, letter_px
        pygame.display.init()
        pygame.display.set_mode((320, 200))
        eng = self.engine(1, 44)
        eng.messages.clear()
        eng.tail_effects.clear()
        d = Display(eng.game, animate=True)
        eng.quit_prompt = 10 ** 6
        for k in (4, 8):
            d.hires_k = k
            d.compose(eng, None, 1000)
            layers = [op[0] for op in d._ops if op[5] == "layer"]
            self.assertEqual([part["px"] for part in layers], [] if k == 4 else [letter_px(8)])
        window = pygame.Surface((320 * 8, 200 * 8))
        made = []
        for now in (1000, 1016):
            d.compose(eng, None, now)
            d._draw_text(window, d._ops, 8, 0, 0, 255)
            made += [op[0]["image"][0] for op in d._ops if op[5] == "layer"]
        self.assertEqual(len(made), 2)
        self.assertIs(made[0], made[1])

    def test_the_bed_is_for_sleeping_when_tired(self):
        """Chapter 2: a click on the bed in your hotel room uses it when that puts you to sleep
        (the spy-hole found, Chapkin not come yet), and looks at it at any other time."""
        from kgb import vm as V
        bed = (V.LINK, 22)
        for found, dead, in_bathroom, seen, sleeps in ((True, 0, 0, 0, True), (False, 0, 0, 0, False),
                                                       (True, 3, 1, 0, False), (True, 0, 2, 0, False),
                                                       (True, 0, 0, 1, False)):
            eng = self.engine(2, 1)
            vm = eng.vm
            if found:
                vm.mark_said(0xC000 | 1731)
            r = vm.record(1, 15)
            vm.data[r + 1] = vm.data[r + 1] & 0x0F | dead << 4
            vm.data[r + V.CHR_ROOM] = in_bathroom
            vm.data[vm.cur + 0x86] = seen
            eng.messages.clear()
            case = (found, dead, in_bathroom, seen)
            self.assertEqual(eng.default_verb(bed), V.USE if sleeps else V.INSPECT, case)
            self.assertEqual(eng.default_verb((V.LINK, 37)), V.INSPECT)      # another bed
            eng.do(V.USE, *bed)
            self.assertEqual(any("fast asleep" in str(m) for m in eng.messages), sleeps, case)

    def test_chapkin_kills_you_without_a_distraction(self):
        """Chapkin in the hotel bathroom: killed with nothing ready to distract him, a last line
        says so; not when the recorder was ready in the bedroom, nor with warnings off."""
        import struct
        from kgb import vm as V
        hint = "Perhaps you should have set up a distraction ahead of time!"
        ready, talk, hard = (1, 0, 0, 1), "I'm ready to talk, comrade.", "I'd rather do it the hard way."
        plays = "Your recorder starts to play in the bedroom."
        wall = "Nobody. I noticed the two-way mirror."
        # (room, owner, recording, on voice playback), headphones in, answers, warnings, hint?
        for (room, owner, rec, voice), phones, answers, warnings, want in (
                (ready, False, [talk], True, False),                       # it plays: not dead yet
                (ready, False, [hard], True, False),                       # ready, but unused
                (ready, True, [talk, wall], True, True),                   # headphones left in
                ((1, 0, 0, 0), False, [talk, wall], True, True),           # on manual
                ((1, 0, 1, 1), False, [talk, wall], True, True),           # recording
                ((20, 0, 0, 1), False, [talk, wall], True, True),          # left at the park
                ((0, 250, 0, 1), False, [talk], True, True),               # carried: plays on you
                ((20, 0, 0, 1), False, [hard], True, True),
                ((20, 0, 0, 1), False, [talk, wall], False, False)):       # warnings off
            eng = self.engine(2, 2)
            eng.options["warnings"] = warnings
            vm, d = eng.vm, eng.vm.data
            r = vm.record(3, 27)
            d[r + V.ITEM_ROOM], d[r + V.ITEM_OWNER] = room, owner
            d[r] = d[r] & ~0x08 | (0x08 if rec else 0)
            struct.pack_into("<H", d, r + 14, voice)
            d[vm.record(3, 9) + V.ITEM_OWNER] = 255 if phones else V.CARRIED
            d[vm.record(1, 15) + V.CHR_ROOM] = 2
            d[vm.cur + V.CUR_CHR] = 15
            eng.messages.clear()
            vm.converse(15, 1)
            eng._settle()
            case, said = (room, owner, rec, voice, phones, answers, warnings), []
            for answer in answers:
                eng.messages.clear()
                entry, _, _, kids = next(c for c in vm.choices() if eng._choice_text(c[1]) == answer)
                eng.choose(entry, kids)
                said += [str(m) for m in eng.messages]
            self.assertEqual(any(s.startswith(plays) for s in said), case[:5] == (*ready, False) and talk in answers, case)
            died = [i for i, s in enumerate(said) if s.startswith("Chapkin clubs you")]
            self.assertEqual(len(died), 0 if any(s.startswith(plays) for s in said) else 1, (case, said))
            self.assertEqual(said.count(hint), int(want), (case, said))
            if want:
                self.assertEqual(said[died[0] + 1], hint)
                self.assertEqual(next(m for m in eng.messages if str(m) == hint).speaker, 0)

    def test_chapkin_is_named_at_the_park(self):
        """The port's own (chapter 2): at Ladoga Park a line of narration says the man meeting
        Romeo's contact looks like Chapkin, between the contact's line and his."""
        eng = self.engine(2, 42)
        eng.messages.clear()
        eng.vm.run(0x35e4)                                     # event16
        said = [str(m) for m in eng.messages]
        self.assertTrue(said[0].startswith("I'd better get going"))
        self.assertEqual(said[1], "A figure emerges, resembling Chapkin from his photographs "
                                  "at Department 7.")
        self.assertTrue(said[2].startswith("Me too."))
        self.assertEqual(eng.messages[1].speaker, 0)           # narration
        self.assertEqual(eng.messages[2].speaker, 15)

    def test_the_camera_reaches_the_keypad(self):
        """Chapter 2, the warehouse: with the camera in hand, Romeo's contact takes no clicks,
        the keypad and the buzzer beside it both read the code; empty-handed he is talked to."""
        from kgb import vm as V
        eng = self.engine(2, 28)
        vm = eng.vm
        vm.data[vm.record(1, 5) + V.CHR_ROOM] = 28             # Romeo's contact at the door
        vm.data[vm.record(3, 26) + V.ITEM_OWNER] = V.CARRIED   # the camera
        vm.data[vm.cur + 0x13] = (vm.cur_byte(0x13) & 0x0F) | 0x20   # cur.nib[0x13].hi = 2
        eng.messages.clear()
        self.assertEqual(eng.target_at(166, 74), (V.CHR, 5))
        eng.hold(26)
        self.assertEqual(eng.target_at(166, 74), (V.LINK, 134))
        self.assertEqual(eng.target_at(157, 66), (V.LINK, 134))  # the buzzer: the keypad
        self.assertNotEqual(eng.target_at(157, 110), (V.CHR, 5))  # never him
        eng.click(157, 66)
        self.assertIn("14C9A", str(eng.messages[0]))

    def test_a_link_counts_only_in_its_rooms(self):
        """KGBPRG 0x0681: a link's zone counts only while the current room is one of the link's
        two rooms, as the script sets them. Outside the KGB building (chapter 2) the car is link
        46 only while the script parks it there; the elevator answers on the floor it was sent
        to (link[74].b)."""
        from kgb import vm as V
        eng = self.engine(2, 54)
        vm = eng.vm
        self.assertIsNone(eng.target_at(290, 140))             # no car: the basement window
        vm.data[vm.record(4, 46) + V.LINK_A] = 54              # link[46].a = 54 (L45fe)
        vm.data[vm.record(1, 54) + V.CHR_ROOM] = 54
        self.assertEqual(eng.target_at(290, 140), (V.LINK, 46))
        eng = self.engine(2, 16)
        vm = eng.vm
        vm.data[vm.record(4, 74) + V.LINK_B] = 51              # the elevator sent to another floor
        self.assertNotEqual(eng.target_at(270, 80), (V.LINK, 74))
        vm.data[vm.record(4, 74) + V.LINK_B] = 16              # choice156: here
        self.assertEqual(eng.target_at(270, 80), (V.LINK, 74))

    def test_a_carried_body_can_be_put_down(self):
        """The port's own: carrying a body, a click on the floor (no door, no one) puts it down,
        and so does Esc; it stays in the room."""
        from kgb import vm as V
        from kgb.engine import SCREEN_W, VIEW_H
        eng = self.engine(1, 9)
        vm = eng.vm
        vm.data[vm.record(1, 12) + V.CHR_ROOM] = 9
        vm.set(0x2A00 | 12, 2)                                 # Lyonka knocked down
        floor = next((x, y) for y in range(10, VIEW_H, 4) for x in range(4, SCREEN_W, 4)
                     if eng.zone_at(x, y) is None)
        for put_down in (lambda: eng.click(*floor), eng.back):
            eng.do(V.MOVE, V.CHR, 12)
            self.assertEqual(vm.carrying, 12)
            self.assertEqual(eng.target_at(*floor), (V.ROOM, 9))
            self.assertEqual(eng.verb_text(eng.default_verb((V.ROOM, 9)), V.ROOM, 9),
                             "Leave the body where it is.")
            self.assertTrue(put_down())
            self.assertEqual(vm.carrying, 0)
            self.assertEqual(vm.field(1, 12, V.CHR_ROOM), 9)

    def test_a_passerby_who_sees_the_body_calls_the_militia(self):
        """The port's own: Lyonka's body dragged into a street where a passer-by stands. They
        run off, and the script's own sirens (event 46) come a minute later."""
        from kgb import vm as V
        eng = self.engine(1, 9)
        vm = eng.vm
        vm._random = lambda n: n                               # no passer-by of the script's own
        vm.data[vm.record(1, 12) + V.CHR_ROOM] = 9
        eng._settle()
        self.assertEqual(eng.messages, [])                     # Lyonka standing, nobody about
        vm.set(0x2A00 | 12, 2)                                 # knocked down
        eng._settle()
        self.assertEqual(eng.messages, [])                     # still nobody to see him
        vm.data[vm.record(1, 24) + V.CHR_ROOM] = 9             # a passer-by
        eng._settle()
        self.assertEqual(eng.messages[-1], "The woman stares at the body, then backs away and "
                                           "runs off, shouting for the militia.")
        self.assertEqual(vm.field(1, 24, V.CHR_ROOM), 0)
        self.assertTrue(vm.cur_byte(4) & 0x02)                 # cur.bit[0x4].6: body noticed
        self.assertIn(46, [e[3] for e in vm.scheduled()])
        for ev in [e[3] for e in vm.scheduled() if e[3] != 46]:
            vm.schedule(0, 0, 0, ev)                           # the chapter's opening: away
        eng.messages.clear()
        eng.pass_time()
        self.assertIn("You hear the wail of approaching militia sirens!", eng.messages)

    def test_striking_a_match_shows_the_room(self):
        """Matches on the box of matches in the inventory: the room comes back, lit by the
        flame, while "And there was light!" is shown."""
        from kgb import vm as V
        eng = self.engine(1, 34)
        eng.vm.data[eng.vm.record(2, 34)] |= 0x20              # the light is off
        for i in (28, 52):
            r = eng.vm.record(3, i)
            eng.vm.data[r + V.ITEM_OWNER], eng.vm.data[r + V.ITEM_ROOM] = V.CARRIED, 0
        eng.mode = "inventory"
        self.assertIsNone(eng.match_light())
        eng.hold(28)
        eng.do(V.USE_ON, V.ITEM, 52)
        self.assertIn("And there was light!", eng.messages)
        self.assertIsNone(eng.mode)
        self.assertEqual(eng.darkness(34), 2)
        self.assertIsNotNone(eng.match_light())

    def test_the_letters_of_redrawn(self):
        """Redrawn at the screen's resolution: the game's letters as clean strokes, as wide;
        Enhanced and Classic, and a 1x frame, keep the game's letters. Switching goes both ways."""
        import pygame
        from kgb import display as D
        pygame.init()
        pygame.display.set_mode((960, 600))
        eng = self.engine(1, 44)
        eng.messages.clear()
        eng.settings_menu()
        d = D.Display(CSP, animate=False)
        for look, k, new in (("redrawn", 3, True), ("enhanced", 3, False), ("redrawn", 0, False),
                             ("redrawn", 8, True), ("classic", 0, False)):
            eng.options["graphics"], d.hires_k = look, k
            d.compose(eng, (100, 70), None)
            self.assertEqual(d.small.clean is not None, new, (look, k))
            self.assertEqual(d.big.clean is not None, new, (look, k))
            if k:
                window = pygame.Surface((320 * k, 200 * k))
                d.draw_hires(window, k, 0, 0)
                clock = [op for op in d._ops if op[5] == "clock"]
                self.assertEqual(bool(clock), new)
        eng.options["graphics"], d.hires_k = "redrawn", 8
        d.compose(eng, (100, 70), None)
        font = d.speech_font()
        for line in font.wrap("Whoever arranged your transfer either has a strange sense of "
                              "humour or hates your guts!", 200):
            self.assertLessEqual(font.width(line), 200)
            img, m = d.hires_text(font, line, D.WHITE, "edge", 8)
            self.assertLessEqual(img.get_width() - 2 * m, font.width(line) * 8 + 2 * font.px)

    def test_speech_stays_inside_its_band(self):
        """A speaker right of the middle but not at the edge (the twins at the landing doors):
        the text is wrapped to the band and kept inside it."""
        import pygame
        from kgb import vm as V
        from kgb import display as D
        pygame.init()
        eng = self.engine(1, 24)
        eng.vm.data[eng.vm.record(1, 55) + V.CHR_ROOM] = 24
        eng._observe()
        eng._piece("Are you trying to be funny? I put your money in there myself, and nobody "
                   "else has been near it all evening.", False, 55)
        d = D.Display(CSP)
        boxes, texts = [], []
        d._shade = lambda surf, rect: boxes.append(rect)
        d._lines = lambda surf, lines, cx, y, colour, font: texts.append((lines, cx))
        d.message(pygame.Surface((320, 200)), eng, eng.messages[-1])
        (x, y, w, h), (lines, cx) = boxes[0], texts[0]
        for line in lines:
            half = d.big.width(line) // 2
            self.assertGreaterEqual(cx - half, x)
            self.assertLessEqual(cx + half, x + w)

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

    def _arrive(self, eng, room):
        eng.messages.clear()
        eng.tail_effects.clear()
        eng.vm.enter_room(room)
        eng._travel = [room]
        eng._settle()

    def test_the_sign_lies_behind_who_comes(self):
        """The hiding sign lies behind someone who walks past it, and in front of someone who
        stands behind the thing you hide in (chapter 3, on deck: the tub, link 19)."""
        from kgb.display import Display
        from kgb.engine import HIDING_FRAME, HIDING_LINK
        import pygame
        pygame.init()
        eng = self.engine(3)
        self._arrive(eng, 8)
        eng.messages.clear()
        d = Display(eng.game, animate=False)
        sign = d.sprite(eng, eng.cursors, HIDING_FRAME)
        shown = [(i, j) for i in range(sign.get_width()) for j in range(sign.get_height())
                 if sign.get_at((i, j)).a]

        def left(link, who):
            """How much of the sign is seen, and what of the person is not."""
            eng.vm.data[eng.vm.cur + HIDING_LINK] = link
            eng.vm.characters_in = lambda r: dict(who) if r == eng.room.number else {}
            x, y = eng.hiding_spot(*sign.get_size())
            frame = d.compose(eng, None, None)
            eng.vm.data[eng.vm.cur + HIDING_LINK] = 0
            bare = d.compose(eng, None, None)
            eng.vm.characters_in = lambda r: {}
            empty = d.compose(eng, None, None)
            seen = [(i, j) for i, j in shown if frame.get_at((x + i, y + j)) == sign.get_at((i, j))]
            person = [(i, j) for i, j in shown if bare.get_at((x + i, y + j)) != empty.get_at((x + i, y + j))]
            hidden = [p for p in person if frame.get_at((x + p[0], y + p[1])) != bare.get_at((x + p[0], y + p[1]))]
            return len(seen), len(person), len(hidden)

        links = {z.link for z in eng.pack.room(8).zones if getattr(z, "link", 0)}
        passed = 0
        for link in sorted(links):
            eng.vm.data[eng.vm.cur + HIDING_LINK] = link
            if not eng.hiding() or not eng.hiding_spot(*sign.get_size()):
                continue
            for who in ({1: 310}, {2: 653}, {4: 659}):
                seen, person, hidden = left(link, who)
                self.assertEqual(hidden, 0, (link, who))
                self.assertGreaterEqual(seen + person, len(shown), (link, who))
                passed += person > 0
        self.assertGreater(passed, 2)

    def test_the_boat_tells_the_hour_and_the_dark(self):
        """Chapter 3, below decks: after "The hours slip by" a line says what time it is now (the
        script goes from 14:40 to 19:00), and the line about the dark decks says what it is good
        for; in every copy."""
        from kgb.engine import Engine
        for game in (CSP, DSK, GAME):
            eng = Engine(game, 3, 1)
            self._arrive(eng, 6)
            said = []
            for _ in range(110):
                eng.messages.clear()
                eng.pass_time(5)
                said += [(str(m), eng.vm.clock[1]) for m in eng.messages]
                eng.tail_effects.clear()
                eng.menu = None
            lines = [s for s, _ in said]
            at = next(i for i, s in enumerate(lines) if "The hours slip by" in s)
            self.assertEqual(said[at + 1], ("You check your watch and realize hours have passed - it is now 7pm.", 19))
            self.assertEqual(sum("check your watch" in s for s in lines), 1)
            self.assertTrue(any(s.endswith("The decks are not lit up. It may be safe to move unseen above ground.")
                                for s in lines))

    def test_hiding_shows_a_sign(self):
        """Chapter 3, on deck: hiding behind the fish boxes (link 33) sets cur[0x40] (@0x464b);
        the port shows SPRITES frame 21 over the place (centred on its zone) while it lasts,
        in that room only."""
        from kgb import vm as V
        from kgb.engine import HIDING_FRAME
        from kgb.display import Display
        import pygame
        eng = self.engine(3)
        self._arrive(eng, 8)
        self.assertEqual(eng.hiding(), 0)
        eng.do(V.HIDE_BEHIND, V.LINK, 33)
        self.assertEqual(eng.messages, ["You are now concealed from view."])
        self.assertEqual(eng.hiding(), 33)
        eng.messages.clear()
        pygame.init()
        d = Display(eng.game, animate=False)
        frame = d.compose(eng, None, 1000)
        sign = d.sprite(eng, eng.cursors, HIDING_FRAME)
        x, y = eng.hiding_spot(*sign.get_size())
        self.assertEqual((x, y), (280, 103))                     # the boxes: zone 266-320 x 92-139
        shown = [(i, j) for i in range(sign.get_width()) for j in range(sign.get_height())
                 if sign.get_at((i, j)).a]
        self.assertTrue(shown)
        self.assertTrue(all(frame.get_at((x + i, y + j)) == sign.get_at((i, j)) for i, j in shown))
        big = pygame.Surface((104, 100), pygame.SRCALPHA)        # with a redrawn sign: that one
        big.fill((9, 8, 7, 255))                                 # alone, the original's left off
        new = Display(eng.game, animate=False)
        new.hires_k, was = 4, eng.options.get("graphics")
        eng.options["graphics"] = "redrawn"
        new._look(True)
        rm = new._patches()
        real = rm.hires
        rm.hires = lambda s, *a, **k: big if s.get_size() == sign.get_size() else real(s, *a, **k)
        if new._remaster_on(eng):
            seen = []
            for now in (1000, 1100):
                bare = new.compose(eng, None, now)
                seen.append([u for u in new._underlays if u[1] is big])
            self.assertEqual([len(s) for s in seen], [1, 1])
            self.assertEqual(seen[0][0][2], (x, y))
            self.assertIs(seen[0][0][0], seen[1][0][0])          # kept, not made for every frame
            self.assertFalse(all(bare.get_at((x + i, y + j)) == sign.get_at((i, j)) for i, j in shown))
        eng.options["graphics"] = was
        here = eng.vm.characters_in(8)
        who = next(c for c in range(2, eng.vm.count(1)) if c not in here and eng.vm.field(1, c, 12, True))
        eng.vm.data[eng.vm.record(1, who) + V.CHR_ROOM] = 8      # someone comes in: still hidden
        eng.tail_effects.clear()
        eng._observe()
        eng.tail_effects += eng._effects
        eng._effects = []
        eff = eng.playing(2000)
        self.assertIsNotNone(eff)
        self.assertEqual(eff.kind, "in")
        frame = d.compose(eng, None, eff.start + eff.duration // 2)
        self.assertTrue(all(frame.get_at((x + i, y + j)) == sign.get_at((i, j)) for i, j in shown))
        self._arrive(eng, 9)                                     # somewhere else: no sign
        self.assertEqual(eng.hiding(), 0)

    def test_portrait_decided_as_the_line_is_said(self):
        """Chapter 3, on deck (event 3): Savinkov scolds Obukov with Obukov there, so no
        portrait; the script sets his byte +6 bit 7 only later, when he catches you (@0x2878),
        and from then on his lines have it even with others around."""
        import struct
        from kgb import vm as V
        eng = self.engine(3)
        vm = eng.vm
        vm.data[vm.record(1, 3) + V.CHR_ROOM] = 8
        self._arrive(eng, 8)
        eng.messages.clear()
        vm.run(vm.h[0] + struct.unpack_from("<H", vm.data, vm.h[6] + 2 * 3)[0])
        eng._settle()
        said = [(m[:20], eng.line_portrait(m)) for m in eng.messages if m.speaker == 3]
        self.assertEqual(said[0], ("You're somewhat late", None))
        self.assertEqual(said[1], ("Very well. Go below.", None))
        self.assertTrue(any(name == "SAVI" for _, name in said[2:]), said)

    def test_portrait_kept_when_the_speaker_changes(self):
        """Golitsin's sister: her line is decided with her portrait, then the script changes
        her before it is drawn (telling her to sit down). The line keeps the portrait it was
        said with, and drawing it (also in the zoom to the portrait) must not fail."""
        import os
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        import pygame
        from kgb.engine import Message
        from kgb.display import Display
        from kgb.vm import CHR_ROOM
        pygame.init()
        pygame.display.set_mode((1, 1))
        eng = self.engine()
        vm = eng.vm
        vm.data[vm.record(1, 1) + CHR_ROOM] = 49
        self._arrive(eng, 49)
        eng.messages.clear()
        eng.tail_effects.clear()
        eng._add(Message("Please, sit down.", 1))
        name = eng.line_portrait(eng.messages[0])
        self.assertIsNotNone(name)
        vm.data[vm.record(1, 1) + 6] = 0                         # her portrait byte, changed
        self.assertIsNone(eng.portrait_file(1))
        d = Display(eng.game, animate=False)
        for t in (0, 100, 400, 2000):                            # the zoom in, then the line
            d.compose(eng, None, t)
        self.assertEqual(eng.line_portrait(eng.messages[0]), name)

    def test_someone_changing_dissolves(self):
        """Golitsin's sister sitting down (@0x54a8: her sprite becomes 672) in front of the
        player: the standing picture dissolves into the sitting one."""
        import struct
        from kgb.engine import DISSOLVE_MS
        from kgb.vm import CHR_ROOM, CHR_SPRITE
        eng = self.engine()
        vm = eng.vm
        vm.data[vm.record(1, 1) + CHR_ROOM] = 49
        self._arrive(eng, 49)
        before = vm.characters_in(49)[1]
        struct.pack_into("<H", vm.data, vm.record(1, 1) + CHR_SPRITE, 672)
        eng._observe()
        swaps = [e for e in eng._effects if e.kind == "swap"]
        self.assertEqual(len(swaps), 1)
        e = swaps[0]
        self.assertEqual((e.who, e.scene[1][1], e.to[1][1]), (1, before, 672))
        self.assertEqual(e.duration, DISSOLVE_MS)
        eng._effects.clear()
        eng._observe()                                           # no change: nothing more
        self.assertEqual(eng._effects, [])

    def test_a_turn_on_the_spot_dissolves_too(self):
        """Chapter 3, on deck: Savinkov turning between lines (@0x2462: sprite 304 -> 313) stays
        where he is, and dissolves all the same (KGBPRG @0x3ac8: every change of picture does)."""
        import struct
        from kgb.vm import CHR_ROOM, CHR_SPRITE
        eng = self.engine(3)
        vm = eng.vm
        vm.data[vm.record(1, 3) + CHR_ROOM] = 8
        struct.pack_into("<H", vm.data, vm.record(1, 3) + CHR_SPRITE, 304)
        self._arrive(eng, 8)
        eng._effects.clear()
        struct.pack_into("<H", vm.data, vm.record(1, 3) + CHR_SPRITE, 313)
        eng._observe()
        self.assertEqual([(e.kind, e.who) for e in eng._effects], [("swap", 3)])

    def test_warnings_in_golitsins_office(self):
        """Arriving the first time: someone is watching. Leaving 17 Red October Street (not
        the office door) without the matches, once Golitsin's sister has come and gone: you
        stop, once. Before her visit, nothing (it would seem to be about her)."""
        eng = self.engine()
        self._arrive(eng, 49)
        self.assertIn("You feel distinctly as if someone is watching you.", eng.messages)
        self._arrive(eng, 49)
        self.assertNotIn("You feel distinctly as if someone is watching you.", eng.messages)
        eng.messages.clear()
        eng.go_through(136)                                      # the office door: no warning
        self.assertNotIn("You stop, suddenly feeling as though you forgot something.", eng.messages)
        self.assertEqual(eng.vm.room, 48)
        self.assertIsNone(eng.warnings.leaving(48, 137))         # the sister is still to come
        vm = eng.vm
        vm.data[vm.record(1, 1)] |= 0x20                          # she came (@0x3861)
        vm.data[vm.record(1, 1) + 4] = 48
        self.assertIsNone(eng.warnings.leaving(48, 137))         # and is still here
        vm.data[vm.record(1, 1) + 4] = 0                          # gone (@0x5504)
        eng.messages.clear()
        eng.go_through(137)                                      # out of the whole place
        self.assertEqual(eng.messages, ["You stop, suddenly feeling as though you forgot something."])
        self.assertEqual(eng.vm.room, 48)                        # still there
        saved = eng._state()
        self.assertEqual(saved["warned"], ["golitsin-matches", "golitsin-watched"])
        eng._restore(saved)
        self.assertEqual(eng.warnings.given, {"golitsin-matches", "golitsin-watched"})

    def test_warnings_can_be_turned_off(self):
        """Settings > Game settings > Warnings Off: arriving and leaving say nothing, and the
        player goes through."""
        eng = self.engine()
        eng.options["warnings"] = False
        self._arrive(eng, 49)
        self.assertNotIn("You feel distinctly as if someone is watching you.", eng.messages)
        self.assertEqual(eng.warnings.given, set())

    def test_watched_only_on_the_first_visit(self):
        """A game where the office was seen before the warning existed (an older save): no
        warning on going back in."""
        eng = self.engine()
        eng.visited.add(49)
        self._arrive(eng, 49)
        self.assertNotIn("You feel distinctly as if someone is watching you.", eng.messages)

    def test_no_warning_with_the_matches(self):
        from kgb import vm as V
        eng = self.engine()
        self._arrive(eng, 49)
        eng.vm.data[eng.vm.record(3, 28) + V.ITEM_OWNER] = V.CARRIED
        eng.go_through(136)
        eng.messages.clear()
        eng.go_through(137)
        self.assertNotIn("golitsin-matches", eng.warnings.given)

    def test_no_matches_warning_before_the_office(self):
        eng = self.engine()
        self._arrive(eng, 48)
        self.assertFalse(eng.warnings._due(next(w for w in eng.warnings.active
                                                if w["id"] == "golitsin-matches")))

    def test_matches_warning_also_wants_the_recorder(self):
        """With the matches but not the recorder (still in the locked drawer): the same stop.
        With both: nothing."""
        from kgb import vm as V
        for carried, warned in (((28,), True), ((28, 29), False)):
            eng = self.engine()
            self._arrive(eng, 49)
            vm = eng.vm
            for item in carried:
                vm.data[vm.record(3, item) + V.ITEM_OWNER] = V.CARRIED
            vm.data[vm.record(1, 1)] |= 0x20                      # the sister came
            vm.data[vm.record(1, 1) + 4] = 0                      # and went
            eng.go_through(136)
            eng.messages.clear()
            eng.go_through(137)
            self.assertEqual("golitsin-matches" in eng.warnings.given, warned, carried)
            self.assertEqual("You stop, suddenly feeling as though you forgot something." in eng.messages,
                             warned, carried)

    def test_warning_at_the_cold_room_door_with_the_alarm_on(self):
        """The meat shop's cold-room door (link 46) with the cash desk's switch off: you stop,
        once, and the alarm has not gone; the next try goes through and sets it off (event 33),
        and inside a beep says so. With the switch on (its diode red): neither."""
        text = "You pause, noticing a red alarm diode flicker in the room."
        beep = "You hear a faint beeping sound as the door closes."
        eng = self.engine(1, 15)
        eng.go_through(46)
        self.assertIn(text, eng.messages)
        self.assertEqual(eng.vm.room, 15)
        self.assertFalse(eng.vm.cur_byte(0x12) >> 4)              # cur.nib[0x12].hi: not set off
        eng.messages.clear()
        eng.go_through(46)
        self.assertNotIn(text, eng.messages)
        self.assertEqual(eng.vm.room, 16)
        self.assertTrue(eng.vm.cur_byte(0x12) >> 4)               # the alarm went
        self.assertIn(beep, eng.messages)
        eng = self.engine(1, 15)
        eng.vm.data[eng.vm.cur + 0x17] |= 0x01                   # cur.nib[0x17].lo: switched on
        eng.go_through(46)
        self.assertNotIn(text, eng.messages)
        self.assertNotIn(beep, eng.messages)
        self.assertEqual(eng.vm.room, 16)
        self.assertFalse({"meatshop-alarm", "meatshop-alarm-set-off"} & eng.warnings.given)

    def test_warning_leaving_the_meatshop_with_the_alarm_off(self):
        """Out of the meat shop's back door with the cash desk's switch on (the alarm off):
        you stop, once. With it switched back: no warning."""
        text = "Intuition tells you to leave the meatshop as you had found it"
        for on, warned in ((True, True), (False, False)):
            eng = self.engine(1, 17)
            eng.vm.data[eng.vm.record(4, 9)] &= ~0x04                # picked open (link[9].bit5)
            if on:
                eng.vm.data[eng.vm.cur + 0x17] |= 0x01           # cur.nib[0x17].lo: switched on
            eng.go_through(9)
            self.assertEqual(text in eng.messages, warned, on)
            self.assertEqual(eng.vm.room == 17, warned, on)
        eng = self.engine(1, 17)
        eng.vm.data[eng.vm.record(4, 9)] &= ~0x04
        eng.vm.data[eng.vm.cur + 0x17] |= 0x01
        eng.go_through(9)
        eng.messages.clear()
        eng.go_through(9)                                        # the next try goes through
        self.assertNotIn(text, eng.messages)
        self.assertEqual(eng.vm.room, 4)

    def test_sytenko_frightened_after_the_alarm(self):
        """Knocking at Sytenko's door (apartment 6): before the meat shop's alarm, the script's
        own answer; once it went off and he no longer opens, the port's words instead of "No
        answer.", every time; with warnings off, the script's line."""
        from kgb import vm as V
        own = "You hear frightened murmuring, but no one answers the door."
        eng = self.engine(1, 24)
        vm = eng.vm
        vm.data[vm.cur + V.HOUR] = 14
        eng.do(V.KNOCK, V.LINK, 56)
        self.assertNotIn(own, eng.messages)
        vm.data[vm.cur + 0x12] |= 0x10                           # cur.nib[0x12].hi: the alarm went
        vm.data[vm.cur + 0x07] |= 0x20                           # cur.bit[0x7].2: he is scared
        for _ in range(2):
            eng.messages.clear()
            eng.do(V.KNOCK, V.LINK, 56)
            self.assertEqual(eng.messages, [own])
        eng.options["warnings"] = False
        eng.messages.clear()
        eng.do(V.KNOCK, V.LINK, 56)
        self.assertEqual(eng.messages, ["No answer."])

    def test_guzenko_takes_the_call_once_the_note_is_read(self):
        """Chapter 2: phoning KGB Moscow for Guzenko. Until the coded note has been read, the
        operator cannot put the call through; reading it says its text (phrase 3558, the
        item's description held in a variable), which counts as said (flag[3558]), and then
        Guzenko answers."""
        from kgb import vm as V
        eng = self.engine(2)
        vm = eng.vm
        r = vm.record(3, 4)                                     # the sheet of paper
        vm.data[r + V.ITEM_OWNER], vm.data[r + V.ITEM_ROOM] = V.CARRIED, 0

        def pick_any(text):
            def find(entry=None):
                for e, off, _, kids in vm.choices(entry):
                    if eng._choice_text(off).startswith(text):
                        return e, kids
                    if kids:
                        got = find(e)
                        if got:
                            return got
            eng.choose(*find())

        def call():
            eng.messages.clear()
            eng.do(V.USE, V.LINK, 4)                            # the phone in room 205
            for text in ("KGB Moscow", "Comrade Guzenko"):
                eng.messages.clear()
                pick_any(text)
            return [str(m) for m in eng.messages]
        said = call()
        self.assertNotIn("Guzenko here.", said)
        pick_any("Captain Rukov")
        self.assertIn("Comrade? Your call cannot be put through at this time.",
                      [str(m) for m in eng.messages])
        eng.mode = "inventory"
        eng.do(V.INSPECT, V.ITEM, 4)                            # read the note
        eng.mode = None
        self.assertTrue(vm.get(0xA000 | 3558))
        self.assertIn("Guzenko here.", call())

    def test_the_room_can_be_drawn_while_a_chapter_intro_plays(self):
        """A chapter's intro has no scene of its own: while it plays the view is the room it
        leads to (talking to Guzenko at the end of chapter 1, the way back from his portrait
        drew the room over chapter 2's intro and crashed)."""
        from kgb.engine import Engine
        eng = Engine(CSP, 2)
        self.assertEqual(eng.playing(50).kind, "intro")
        self.assertIsNotNone(eng.view_scene())
        eng.frame()

    def test_the_rum_bottle_thrown_in_the_water(self):
        """Chapter 3: the bottle thrown into the water off the forward deck, with the mechanic on
        the stern deck: he dives in after it. The script looks for the water in cur_link, which
        the original sets with an item in hand too (KGBPRG @0x080f); the bottle was "dropped"."""
        from kgb import vm as V
        from kgb.engine import Engine
        bottle, water, mechanic = 4, 47, 4
        for game in (CSP, DSK, GAME):
            eng = Engine(game, 3)
            vm = eng.vm
            eng.messages.clear()
            eng.goto(8)
            eng.messages.clear()
            vm.data[vm.record(3, bottle) + V.ITEM_OWNER] = V.CARRIED
            vm.data[vm.record(1, mechanic) + V.CHR_ROOM] = 9
            self.assertEqual(eng.target_at(8, 66), (V.LINK, water))
            eng.hold(bottle)
            eng.do(vm.default_verb(V.LINK, water, bottle), V.LINK, water)
            self.assertIn("Plop!", [str(m) for m in eng.messages])
            self.assertEqual(vm.field(1, mechanic, V.CHR_ROOM), 0)       # overboard
            self.assertNotIn(bottle, vm.inventory())

    def test_rita_asks_who_you_are_at_once(self):
        """In the cell, talking to Rita opens "My name's Rita. Who are you?" at once (in the
        original only after five minutes or her four brush-offs), once, in every copy; the
        timed event then says nothing more."""
        from kgb import vm as V
        from kgb.engine import Engine
        for game in (CSP, DSK, GAME):
            eng = Engine(game, 1, 32)
            vm = eng.vm
            eng.messages.clear()
            vm.data[vm.record(1, 60) + V.CHR_ROOM] = 32
            for slot in vm._sched_slots():                       # not Vovlov's office's events
                vm.data[slot] = 0
            eng.enter(32)                                        # (the floppy starts in his office)
            asked = vm.data[vm.cur + 0x31]                       # (and asks for a codename: right)
            vm.data[vm.cur + 0x47] = vm.field(4, asked, 6)
            eng.messages.clear()
            day, hour, minute = vm.clock[:3]
            vm.schedule(day, hour, minute + 5, 36)
            eng.do(V.TALK, V.CHR, 60)
            said = [str(m) for m in eng.messages]
            asks = "My name's Rita. Who are you? What's happening here?"
            self.assertIn(asks, said)
            entry, _, _, kids = next(c for c in vm.choices()
                                     if eng._choice_text(c[1]) == "How did you get here?")
            eng.messages.clear()
            eng.choose(entry, kids)
            self.assertIn("That nice-looking boy, Romeo, invited me.", " ".join(map(str, eng.messages)))
            eng.messages.clear()
            vm.advance(minutes=6)
            eng._settle()
            self.assertNotIn(asks, [str(m) for m in eng.messages])
            self.assertFalse([e for e in vm.scheduled() if e[3] == 36])

    def test_rita_blames_the_american_when_spared(self):
        """In the cell, the man in denim asks whether to break Rita's neck. "Good idea!": she
        shouts the script's "Hey, Verto! They're going to kill me!". "Let her go." (also after
        "What for?"): "The American is trying to kill me!" instead, warnings on or off."""
        from kgb import vm as V
        both = "Hey, Verto! They're going to kill me!"
        alone = "The American is trying to kill me!"
        for answers, warnings, line in ((["Good idea!"], True, both),
                                        (["Let her go."], True, alone),
                                        (["What for?", "Let her go."], True, alone),
                                        (["Let her go."], False, alone)):
            eng = self.engine(1, 32)
            eng.options["warnings"] = warnings
            vm = eng.vm
            vm.data[vm.record(1, 59) + V.CHR_ROOM] = 32
            vm.data[vm.cur + V.CUR_CHR] = 59
            vm.converse(59, 1)
            eng._settle()
            said = []
            for answer in answers:
                eng.messages.clear()
                entry, _, _, kids = next(c for c in vm.choices() if eng._choice_text(c[1]) == answer)
                eng.choose(entry, kids)
                said += [str(m) for m in eng.messages]
            self.assertIn(line, said, answers)
            self.assertNotIn(both if line == alone else alone, said, answers)

    def test_warning_leaving_vanyas_without_the_dollars(self):
        import struct
        eng = self.engine()
        self._arrive(eng, 37)
        eng.go_through(72)                                       # the kitchen: no warning
        self.assertNotIn("vanya-dollars", eng.warnings.given)
        self._arrive(eng, 37)
        eng.go_through(76)                                       # the front door
        self.assertEqual(eng.messages[-1], "You stop, suddenly feeling as though you forgot something.")
        self.assertEqual(eng.vm.room, 37)
        eng2 = self.engine()                                     # with the bedroom's money taken
        self._arrive(eng2, 37)
        struct.pack_into("<H", eng2.vm.data, eng2.vm.record(4, 104) + 14, 0)
        eng2.go_through(76)
        self.assertNotIn("vanya-dollars", eng2.warnings.given)

    def test_warning_leaving_the_store_room_without_the_clipboard(self):
        from kgb import vm as V
        text = "You pause before exiting, distinctly feeling as though you have overlooked something."
        eng = self.engine()
        self._arrive(eng, 14)
        eng.go_through(45)                                       # up the stairs: no warning
        self.assertNotIn("kursk-clipboard", eng.warnings.given)
        self._arrive(eng, 14)
        eng.go_through(38)                                       # out to the bar
        self.assertEqual(eng.messages[-1], text)
        self.assertEqual(eng.vm.room, 14)                        # stopped once
        eng.messages.clear()
        eng.go_through(38)                                       # the next try goes through
        self.assertNotIn(text, eng.messages)
        eng2 = self.engine()                                     # with the clipboard taken
        self._arrive(eng2, 14)
        eng2.vm.data[eng2.vm.record(3, 36) + V.ITEM_OWNER] = V.CARRIED
        eng2.go_through(35)
        self.assertNotIn("kursk-clipboard", eng2.warnings.given)

    def _cocaine(self, eng, room=0, link=0, owner=0):
        from kgb import vm as V
        r = eng.vm.record(3, 6)
        eng.vm.data[r + V.ITEM_ROOM], eng.vm.data[r + V.ITEM_LINK] = room, link
        eng.vm.data[r + V.ITEM_OWNER] = owner

    def test_cocaine_warnings(self):
        from kgb import vm as V
        from kgb.warnings import CONDITIONS
        eng = self.engine()
        unflushed, found = CONDITIONS["cocaine-unflushed"], CONDITIONS["cocaine-found"]
        self.assertTrue(unflushed(eng.vm))                       # not there yet: he comes without you
        self.assertFalse(found(eng.vm))
        eng.vm.data[eng.vm.cur + 0x1E] |= 1                      # the deal has been done
        self._cocaine(eng, 33, 65)                               # in the trash can
        self.assertTrue(unflushed(eng.vm))
        self.assertFalse(found(eng.vm))
        self._cocaine(eng, owner=V.CARRIED)                      # taken
        self.assertTrue(unflushed(eng.vm) and found(eng.vm))
        self._cocaine(eng, 33, 63)                               # in the bowl, not flushed
        self.assertTrue(found(eng.vm))
        self._cocaine(eng, owner=58)                             # the gang has it
        self.assertTrue(unflushed(eng.vm))
        self.assertFalse(found(eng.vm))
        self._cocaine(eng)                                       # flushed away
        self.assertFalse(unflushed(eng.vm) or found(eng.vm))
        self._cocaine(eng, owner=V.CARRIED)
        self._arrive(eng, 33)
        eng.go_through(62)
        self.assertEqual(eng.messages[-1],
                         "It would be irresponsible to leave drugs where anyone can find them!")
        self.assertEqual(eng.vm.room, 33)

    def test_the_deal_goes_through_without_you(self):
        """Verto has his cocaine in the cell unless you saw the deal and took it."""
        from kgb import vm as V
        for seen, owner in ((False, 58), (True, 0)):
            eng = self.engine()
            if seen:
                eng.vm.data[eng.vm.cur + 0x1E] |= 1              # ... and it was flushed away
            eng.say(2884, 0)
            self.assertEqual(eng.vm.field(3, 6, V.ITEM_OWNER), owner)

    def test_the_punk_is_pointed_out(self):
        """In the club for the first time: once, when the manager is paid; not when he throws you
        out, nor when the deal starts at once ("I'm Buyer 2")."""
        from kgb import engine as E, vm as V
        joke = ("barman downstairs", "contribute to club")
        for copy, replies, lines in [(c, r, n) for c in (CSP, DSK, GAME) if c for r, n in (
                (joke + ("some money:", "60"), 1), (joke + ("can't pay",), 0), (("Buyer 2",), 0))]:
            eng = E.Engine(copy, 1, 36)
            eng.options["warnings"] = False
            vm = eng.vm
            vm.data[vm.record(3, 2) + 14] = 250              # dollars
            eng.enter(36)                                    # (the floppy starts in Vovlov's office)
            if copy is DSK:                                  # he has had his codename
                vm.data[vm.cur + 0x3D] = 1                   # the question, and his answer
                vm.data[vm.cur + 0x43] = vm.field(4, 1, 6)
                vm.data[vm.cur + 0x25] &= 0xF0
            vm.data[vm.cur + 0x47] = vm.field(4, vm.data[vm.cur + 0x31], 6)    # (his codename)
            for slot in vm._sched_slots():
                vm.data[slot] = 0

            def told():
                text = " ".join(str(m) for m in eng.messages)
                eng.messages.clear()
                return text.count("glancing from the clock")
            eng.enter(36)
            eng.messages.clear()
            eng.go_through(next(z.link for z in eng.room.zones if z.link is not None
                                and eng.state.through(z.link, 36) == E.CLUB))
            self.assertEqual((eng.vm.room, told()), (E.CLUB, 0))      # the manager is asking
            for reply in replies:
                entry, _, kids = next(c for c in eng.choice_list()[1] if reply in c[1])
                eng.choose(entry, kids)
            self.assertEqual((eng.vm.room, told()), (E.CLUB, lines))
            eng.do(V.INSPECT, V.CHR, E.PUNK)
            self.assertEqual(told(), 0)

    def test_verto_has_his_portrait(self):
        from kgb import vm as V
        for look, name in (("redrawn", "VERT"), ("enhanced", "VERT"), ("classic", None)):
            eng = self.engine()
            eng.options["graphics"] = look
            for who in (55, 56, 58):                             # with the twins
                eng.vm.data[eng.vm.record(1, who) + V.CHR_ROOM] = 32
            eng.enter(32)
            self.assertEqual(eng.portrait_of(58), name)

    def test_a_shout_at_the_door_shows_the_room(self):
        from kgb.display import Display
        eng = self.engine()
        d = Display(eng.game, animate=False)
        eng.enter(32)
        d._key = (59, 32, "GREE")
        eng.vm.talking = 59
        for speaker, stays in ((0, True), (58, False)):
            eng.messages.clear()
            eng._piece("Just do what I say, mother!", False, speaker)
            self.assertEqual(bool(d._still_talking(eng)), stays)

    def _belussov(self, knows=False):
        """At Belussov's door; `knows`: Klara has told about Lefortovo."""
        from kgb import vm as V
        eng = self.engine()
        eng.options["warnings"] = False
        eng.enter(24)
        c = eng.vm.cur
        eng.vm.data[c + 53:c + 57] = bytes((1, 17, 0, 0))
        for p in eng.vm._sched_slots():
            eng.vm.data[p] = 0
        if knows:
            eng.vm._set_bit(c + 3, 6, 1)
        return eng, V

    def _answers(self, eng, V, *replies):
        door = next(z.link for z in eng.room.zones
                    if z.link is not None and eng.state.through(z.link, 24) == 27)
        while not eng.vm.choices():
            eng.do(V.KNOCK, V.LINK, door)
            eng.messages.clear()
        for reply in replies:
            entry = next(e for e, off, _, _ in eng.vm.choices() if reply in eng._choice_text(off))
            eng.choose(entry, False)
        return eng.vm.room

    def test_more_ways_into_belussovs_apartment(self):
        flatter, check = "a mature opinion", "something I want to check"
        inside, landing = 27, 24
        eng, V = self._belussov()
        self.assertEqual(self._answers(eng, V, "private detective", "the grammar", "big mouth", flatter), inside)
        for first in ("called Hollywood", "Buyer 2"):            # he went in: knock again
            eng, V = self._belussov()
            self.assertEqual(self._answers(eng, V, first), landing)
            then = (check,) if first != "Buyer 2" else (check, "called Hollywood", "who might know")
            self.assertEqual(self._answers(eng, V, *then, flatter), inside)
        eng, V = self._belussov(knows=True)
        self.assertEqual(self._answers(eng, V, "Lefortovo", "Too late", "be nice"), inside)
        self.assertTrue(eng.vm.data[eng.vm.cur + 3] & 0x10)      # he has named Ryumin there
        eng, V = self._belussov(knows=True)
        self.assertEqual(self._answers(eng, V, "Lefortovo", "Too late", "Start talking"), landing)
        eng, V = self._belussov()                                # insulted, he stays that way
        self._answers(eng, V, "private detective", "the grammar", "Guilty")
        self._answers(eng, V, check)
        self.assertFalse(any(flatter in eng._choice_text(off) for _, off, _, _ in eng.vm.choices()))

    def test_warnings_list(self):
        from kgb.warnings import WARNINGS, describe
        ids = [w["id"] for w in WARNINGS]
        self.assertEqual(len(ids), len(set(ids)))                # ids are kept in saves: unique
        self.assertTrue(all(describe(w) for w in WARNINGS))
        eng = self.engine()
        self.assertEqual({w["id"] for w in eng.warnings.active},
                         {w["id"] for w in WARNINGS if w["chapter"] == 1})   # all fit this copy

    def _played_to_the_street(self):
        """Into Golitsin's office (the warning on arriving), then out to the street."""
        eng = self.engine()
        self._arrive(eng, 49)
        eng.messages.clear()
        eng.tail_effects.clear()
        eng.go_through(136)
        eng.messages.clear()
        eng.tail_effects.clear()
        return eng

    def test_rewind_shows_what_happened_then_comes_back(self):
        """The rewind button sets the present aside: the back and forward halves step through
        the lines and rooms seen, any other click comes back to the present (@0x5c28)."""
        from kgb.engine import REWIND_BACK, REWIND_BUTTON, REWIND_FORWARD
        eng = self._played_to_the_street()
        self.assertEqual(eng.vm.room, 48)
        lines = [m.line for m in eng.journal if m.line]
        self.assertIn("You feel distinctly as if someone is watching you.", lines)
        eng.click(REWIND_BUTTON[0] + 5, REWIND_BUTTON[1] + 5)
        last = len(eng.journal) - 1
        self.assertEqual(eng.rewind, last)
        self.assertEqual(eng.view_scene()[0], 48)
        eng.click(REWIND_BACK[0] + 2, REWIND_BACK[1] + 2)
        self.assertEqual(eng.rewind, last - 1)                   # waiting in the office
        self.assertIsNone(eng.rewind_line())
        self.assertEqual(eng.view_scene()[0], 49)                # the office, as it was then
        eng.click(REWIND_BACK[0] + 2, REWIND_BACK[1] + 2)
        self.assertEqual(str(eng.rewind_line()),                 # the line said before that
                         "You feel distinctly as if someone is watching you.")
        eng.click(REWIND_FORWARD[0] + 2, REWIND_FORWARD[1] + 2)
        self.assertEqual(eng.rewind, last - 1)
        eng.scroll(1)                                            # the wheel steps too
        self.assertEqual(eng.rewind, last)
        eng.click(160, 60)                                       # anywhere else: the present
        self.assertIsNone(eng.rewind)
        self.assertEqual((eng.vm.room, eng.view_scene()[0]), (48, 48))
        eng.start_rewind()
        eng.right_click(160, 60)                                 # right click / Esc: the same
        self.assertIsNone(eng.rewind)

    def test_rewind_continue_from_an_earlier_turn(self):
        """The port's own: on a moment where the game waited for the player, "Continue from
        here" (after a yes) plays on from there; what came after is gone."""
        from kgb.engine import CONTINUE_BUTTON
        eng = self._played_to_the_street()
        eng.start_rewind()
        self.assertFalse(eng.rewind_continues())                 # the present itself
        while not (eng.rewind_continues() and eng.view_scene()[0] == 49):
            eng.rewind_step(-1)
        at = eng.rewind
        eng.click(CONTINUE_BUTTON[0] + 5, CONTINUE_BUTTON[1] + 5)
        self.assertEqual(eng.menu[0], "Continue from here?")
        eng.choose(1, False)                                     # no: still looking
        self.assertEqual(eng.rewind, at)
        eng.click(CONTINUE_BUTTON[0] + 5, CONTINUE_BUTTON[1] + 5)
        eng.choose(0, False)                                     # yes
        self.assertIsNone(eng.rewind)
        self.assertEqual((eng.vm.room, eng.room.number), (49, 49))   # back in the office
        self.assertEqual(len(eng.journal), at + 1)
        self.assertIn("golitsin-watched", eng.warnings.given)    # as it was then: already warned
        eng.messages.clear()
        eng.tail_effects.clear()
        eng.go_through(136)                                      # and play goes on from there
        self.assertEqual(eng.vm.room, 48)

    def test_rewind_journal_kept_in_saves(self):
        import kgb.engine as E
        eng = self._played_to_the_street()
        with tempfile.TemporaryDirectory() as tmp:
            old, E.SAVE_DIR = E.SAVE_DIR, tmp
            try:
                eng.save_game(1)
                other = self.engine()
                other.load_game(1)
            finally:
                E.SAVE_DIR = old
        self.assertEqual([m.line for m in other.journal if m.line],
                         [m.line for m in eng.journal if m.line])
        self.assertTrue(other.journal[-1].resumable)             # the game as loaded
        self.assertFalse(any(m.resumable for m in other.journal.moments[:-1]))

    def test_a_loaded_game_rolls_down_over_the_load_screen(self):
        """The blind comes down over the list of saves as it was shown, its text drawn at
        screen size (Enhanced) kept on the part not yet covered, the panel coming down with it;
        it rolled down over an older frame (the settings menu) whose text was gone."""
        import kgb.engine as E
        import pygame
        from kgb.display import Display
        pygame.init()
        pygame.display.set_mode((320, 200))
        eng = self.engine(1, 37)
        eng.tail_effects.clear()
        eng.options["graphics"] = "enhanced"
        d = Display(eng.game, animate=False)
        eng.display, d.hires_k = d, 3
        with tempfile.TemporaryDirectory() as tmp:
            old, E.SAVE_DIR = E.SAVE_DIR, tmp
            try:
                eng.save_game(1)
                eng._open_saves("load")
                shown = d.compose(eng, (5, 5), 1000)
                names = [op[1] for op in d._ops]
                self.assertTrue(names)
                eng.saves_view = None
                eng.load_game(1)
            finally:
                E.SAVE_DIR = old
        d.compose(eng, (5, 5), 1016)
        eff = eng.playing(1016)
        self.assertEqual(eff.kind, "unroll")
        old_pic = eff.cache["old"]
        self.assertTrue(all(old_pic.get_at((x, y)) == shown.get_at((x, y))
                            for x in range(0, 320, 7) for y in range(0, 149, 7)))
        d.compose(eng, (5, 5), eff.start + eff.duration // 6)
        self.assertTrue(any(op[1] in names for op in d._ops))    # the lower saves' text
        out = d.compose(eng, (5, 5), eff.start + eff.duration // 3)
        def rows(pic, a, b):
            return pygame.image.tostring(pic.subsurface((0, a, 320, b - a)), "RGB")
        self.assertEqual(rows(out, 149, 200), rows(shown, 149, 200))   # the list still, no panel
        self.assertEqual(len(d._fx_rows), 200)
        last = d.compose(eng, (5, 5), eff.start + eff.duration - 1)
        self.assertEqual(rows(last, 0, 190), rows(eff.cache["new"], 0, 190))
        after = d.compose(eng, (5, 5), eff.start + eff.duration + 50)
        self.assertIsNone(eng.playing(eff.start + eff.duration + 50))
        self.assertEqual(rows(after, 149, 160), rows(eff.cache["new"], 149, 160))   # no jump: the line
        self.assertEqual(rows(after, 177, 200), rows(eff.cache["new"], 177, 200))   # and the panel
        # Not from the list (a chapter's own backtrack): the panel stays, as in the original.
        again = E.Effect("unroll", eff.to, to=eff.to)
        eng.tail_effects = [again]
        d.compose(eng, (5, 5), 9000)
        out = d.compose(eng, (5, 5), 9100)
        self.assertEqual(len(d._fx_rows), 149)
        self.assertEqual(rows(out, 177, 200), rows(after, 177, 200))

    def test_the_garage_door_is_closed_until_it_opens(self):
        """Chapter 2: the open door is the picture of "character" 57 (58 from the street), who
        has none (0) until the script opens it; the port drew his first one, so it stood open.
        The car the script puts in the garage gets its picture as it arrives (@0x479c)."""
        eng = self.engine(2, 24)
        eng.vm.enter_room(24)
        self.assertEqual(eng._present(), {57: 0})
        self.assertNotIn(516, eng.scene_sprites(eng.live_scene())[1])
        eng.vm.set(0x3E39, 516)                                  # chr[57].sprite
        self.assertIn(516, eng.scene_sprites(eng.live_scene())[1])
        eng.vm.set(0x3E39, 0)
        eng.vm.set(0x3435, 24)                                   # chr[53].room
        self.assertEqual(eng.scene_sprites(eng.live_scene())[1], {799})
        eng.vm.enter_room(27)
        eng.goto(27)
        self.assertFalse(eng.scene_sprites(eng.live_scene())[1] & {289, 386})

    def test_playing_the_recorder_leaves_you_where_you_are(self):
        """Chapter 2, L7f33: recording n is kept in room[n], so the script borrows cur_room
        while it plays; the port took it for a move (recording 1: your hotel room)."""
        eng = self.engine(2, 13)
        vm = eng.vm
        vm.enter_room(13)
        eng._seen = eng.live_scene()
        eng.messages.clear()
        eng.tail_effects.clear()
        struct.pack_into("<H", vm.data, vm.record(2, 1) + 12, 4747)
        vm._set_cur_byte(0x2A, 27)
        vm._set_cur_byte(0x64, 1)
        vm._set_cur_byte(0x65, 2)
        vm.run(0x7F33)
        self.assertTrue(eng.messages)
        self.assertEqual({m.scene[0] for m in eng.messages}, {13})
        self.assertFalse([e for m in eng.messages for e in m.effects])
        self.assertEqual((vm.room, vm.cur_byte(0x29)), (13, 13))

    def test_someone_crossing_your_room_is_seen(self):
        """Chapter 2: hidden in the back storeroom you see Obukov cross it, to the office and
        back; the script moves him in and out in one go (L4135, L4219), with no line between."""
        eng = self.engine(2, 23)
        vm = eng.vm
        vm.enter_room(23)
        vm._set_cur_byte(0x40, 114)                              # behind the packing cases
        for start, other in ((0x4135, 22), (0x4219, 25)):
            vm.data[vm.record(1, 1) + 4] = other
            eng._observe()
            eng._effects.clear()
            eng.messages.clear()
            eng.tail_effects.clear()
            vm.run(start)
            seen = eng.messages[0].effects
            self.assertEqual([(e.kind, e.who) for e in seen], [("in", 1), ("out", 1)])
            self.assertNotEqual(seen[0].door, seen[1].door)      # in by one door, out by the other
            self.assertEqual(seen[0].scene[1][1], 797)           # his picture, walking

    def test_dialogue_letters_step_down_at_big_resolutions(self):
        """Enhanced: speech and narration take fewer screen pixels per letter pixel than the
        picture from 5x up, stay inside their dark box, and Classic is left as it was."""
        import pygame
        from kgb.display import Display, letter_px
        from kgb.engine import Message
        pygame.init()
        pygame.display.set_mode((320, 200))
        self.assertEqual([letter_px(k) for k in range(1, 11)], [1, 2, 3, 4, 4, 5, 5, 6, 6, 7])
        eng = self.engine(2, 14)
        eng.vm.enter_room(14)
        eng.vm.data[eng.vm.record(1, 1) + 4] = 14                # Obukov, in the lobby
        eng.tail_effects.clear()
        d = Display(eng.game, animate=False)
        eng.display = d
        text = "The crack will arrive, and the video tapes will leave with Viktor in the afternoon."
        for who in (0, 1):
            for k in (0, 4, 5, 6, 7, 10):
                eng.options["graphics"] = "enhanced" if k else "classic"
                d.hires_k = k
                line = Message(text, who)
                line.scene = eng.live_scene()
                eng.messages[:] = [line]
                boxes = []
                shade = Display._shade.__get__(d)
                d._shade = lambda surf, rect: (boxes.append(rect), shade(surf, rect))
                d.compose(eng, None, None)
                ops = [op for op in d._ops if op[5] == "edge"]
                if not k:
                    self.assertEqual(ops, [])                    # drawn in the picture itself
                    continue
                self.assertEqual(" ".join(op[1] for op in ops), text)
                x, y, w, h = boxes[-1]
                for font, words, tx, ty, _, _ in ops:
                    self.assertEqual(getattr(font, "px", k), letter_px(k))
                    self.assertTrue(x <= tx and tx + font.width(words) <= x + w, (who, k, words))
                    self.assertTrue(y <= ty and ty + font.h <= y + h, (who, k, words))
                window = pygame.Surface((320 * k, 200 * k))
                d.draw_hires(window, k, 0, 0)                    # and it draws

    def test_a_body_loses_the_clothes_you_take(self):
        """Chapter 2: the script's Take undresses the body in the hotel (L8694), one picture for
        each of hat and raincoat gone; a save made before that is put right when loaded."""
        from kgb import vm as V
        eng = self.engine(2, 1)
        vm = eng.vm
        vm.enter_room(1)
        vm.move(4, 1)
        look = lambda: vm.field(1, 4, V.CHR_SPRITE, True) & 0x3FF
        eng.do(V.INSPECT, V.CHR, 4)
        self.assertEqual(look(), 924)
        for item, picture in ((14, 926), (13, 927)):
            eng._take_found(item, (10, 10, 20, 20))
            self.assertEqual(vm.field(3, item, V.ITEM_OWNER), V.CARRIED)
            self.assertEqual(look(), picture)
        at = vm.record(1, 4) + V.CHR_SPRITE
        vm.data[at:at + 2] = (924).to_bytes(2, "little")
        eng._undress_body()
        self.assertEqual(look(), 927)

    def test_the_light_goes_on_when_it_does(self):
        """Chapter 2: Viktor's friend comes into the dark room; the light goes on only after he
        is knocked out (choice148), though the script has run to its end by the first line."""
        from kgb import vm as V
        eng = self.engine(2, 1)
        vm = eng.vm
        vm.enter_room(1)
        vm.data[vm.record(2, 1)] |= 0x20                         # the light is off
        vm._set_cur_byte(0x3B, 24)                               # in his hat and raincoat
        eng._observe()
        eng._effects.clear()
        eng.messages.clear()
        eng.tail_effects.clear()
        vm.run(0x4C45)
        eng._settle()
        lines = list(eng.messages)
        friend = next(i for i, m in enumerate(lines) if str(m).startswith("Completely taken in"))
        thanks = next(i for i, m in enumerate(lines) if str(m).startswith("I'm impressed"))
        self.assertTrue(all(eng.scene_dark(m.scene) == 3 for m in lines[:thanks]))
        self.assertEqual(eng.scene_dark(lines[friend].effects[0].scene), 3)
        self.assertEqual(eng.scene_dark(lines[thanks].scene), 0)
        self.assertNotEqual(eng.screen_for(lines[friend].scene), eng.screen_for(lines[friend].scene, 0))

    def test_every_varying_line_can_be_read(self):
        """The last one of some files lacks its final byte: the sleeper in the hotel (chapter 2,
        event128) crashed the game one time in four."""
        for game, chapters in ((GAME, (1, 2, 3)), (DSK, (1, 2, 3, 4)), (CSP, (1, 2, 3, 4))):
            if not game:
                continue
            for ch in chapters:
                from kgb.engine import Engine
                eng = Engine(game, ch)
                for lines in eng.vm.message_lists().values():
                    for at in lines:
                        self.assertTrue(eng.text.at(at).strip(), (ch, hex(at)))

    def test_the_canal_takes_the_body_with_a_line(self):
        """The port's own (chapter 2): the script says nothing when the body goes in the canal."""
        from kgb import vm as V
        eng = self.engine(2, 10)
        vm = eng.vm
        vm.enter_room(10)
        vm.move(4, 10)
        eng._observe()
        eng._effects.clear()
        eng.messages.clear()
        eng.tail_effects.clear()
        vm.carrying = 4
        eng.do(V.BODY_INTO, V.LINK, 31)                          # along the path: not in the water
        self.assertFalse(any("splash" in m for m in eng.messages))
        eng.messages.clear()
        vm.carrying = 4
        eng.do(vm.drag_verb(V.LINK, 32), V.LINK, 32)
        self.assertEqual([str(m) for m in eng.messages], ["The body slips into the canal with a dull "
                                                          "splash and sinks out of sight."])
        self.assertEqual(eng.messages[0].speaker, 0)
        self.assertEqual([e.kind for e in eng.messages[0].effects], ["out"])   # it goes, then the line
        self.assertEqual(vm.field(1, 4, V.CHR_ROOM), 0)

    def test_the_smart_pointer_puts_a_body_down(self):
        """The port's own: carrying a body, the square's smart pointer lets go of it there."""
        from kgb import vm as V
        from kgb.engine import SQUARE_BUTTONS, SMART
        eng = self.engine(2, 1)
        vm = eng.vm
        vm.enter_room(1)
        vm.move(4, 1)
        eng.do(V.MOVE, V.CHR, 4)
        self.assertEqual(vm.carrying, 4)
        eng.messages.clear()
        eng.tail_effects.clear()
        for k, carrying in ((0, 4), (SMART, 0)):
            eng.square = (0, 0)
            x1, x2, y1, y2 = SQUARE_BUTTONS[k]
            eng.square_click((x1 + x2) // 2, (y1 + y2) // 2)
            self.assertEqual(vm.carrying, carrying)
        self.assertEqual(vm.field(1, 4, V.CHR_ROOM), 1)
        self.assertIsNone(eng.verb_mode)

    def test_a_new_place_fades_in(self):
        """Enhanced: after a journey's picture the new place comes up from black, panel and all,
        with no empty panel or clock wipe, ending as the room is; Classic keeps the original's."""
        import pygame
        from kgb.display import Display
        from kgb.engine import Effect, TRAVEL_PICTURES
        pygame.init()
        k = 3
        win = pygame.display.set_mode((320 * k, 200 * k))
        for enhanced in (True, False):
            eng = self.engine(1)
            eng.messages.clear()
            eng.tail_effects.clear()
            eng._effects.clear()
            eng.options["graphics"] = "enhanced" if enhanced else "classic"
            d = Display(eng.game, animate=False)
            eng.display, d.hires_k, d.soft = d, k if enhanced else 0, True
            here = eng.live_scene()
            e = Effect("travel", here, to=here, picture=TRAVEL_PICTURES[0])
            eng.tail_effects.append(e)

            def show(t):
                f = d.compose(eng, None, t)
                win.blit(pygame.transform.scale(f, win.get_size()), (0, 0))
                if enhanced:
                    d._draw_rooms(win, k, 0, 0)
                    d.draw_remaster(win, f, k, 0, 0)
                    d.draw_hires(win, k, 0, 0)
                return sum(pygame.transform.average_color(win.subsurface((0, 0, 320 * k, 149 * k)))[:3])

            show(1000)
            names = [n for n, _ in e.parts]
            self.assertEqual("arrive" in names, enhanced)
            self.assertEqual("clock" in names or "tab" in names, not enhanced)
            if not enhanced:
                continue
            at = e.start + e.part_start("arrive")
            self.assertEqual(show(at - 20), 0)
            levels = [show(at + 200)]                  # a slow first frame skips nothing
            at = at + 400
            levels += [show(at + 16 * i) for i in range(48)]
            self.assertLess(levels[1], 6)
            self.assertEqual(levels, sorted(levels))
            self.assertLess(max(b - a for a, b in zip(levels, levels[1:])), 14)
            after = show(at + 2000)
            self.assertIsNone(eng.playing(at + 2000))
            self.assertLess(abs(after - levels[-1]), 6)

    def test_smooth_transitions(self):
        """Enhanced: each transition starts on the old picture, ends on the new one, and changes
        a little in between at every frame; Classic keeps the original's steps."""
        import pygame
        from kgb.display import Display
        from kgb.engine import Effect
        pygame.init()
        k = 3
        win = pygame.display.set_mode((320 * k, 200 * k))
        eng = self.engine(2, 23)
        eng.vm.enter_room(23)
        eng.vm.data[eng.vm.record(1, 1) + 4] = 23                # Obukov, in the storeroom
        eng._observe()
        eng.options["graphics"] = "enhanced"
        d = Display(eng.game, animate=False)
        eng.display, d.hires_k, d.soft = d, k, True
        d.compose(eng, None, None)

        def show(t):
            f = d.compose(eng, None, t)
            d.keep_shown(win, k, 0, 0)
            win.blit(pygame.transform.scale(f, win.get_size()), (0, 0))
            d._draw_rooms(win, k, 0, 0)
            d.draw_remaster(win, f, k, 0, 0)
            d.draw_hires(win, k, 0, 0)
            return pygame.transform.smoothscale(win.subsurface((0, 0, 320 * k, 149 * k)), (32, 15))

        def far(a, b):
            return sum(abs(x - y) for x, y in zip(pygame.image.tostring(a, "RGB"), pygame.image.tostring(b, "RGB")))

        with_him = (23, {1: 797})
        for kind, a, b in (("in", (23, {}), with_him), ("out", with_him, (23, {})),
                           ("wipe", with_him, (22, {})), ("diag", (22, {}), with_him)):
            eng.messages.clear()
            stills = []
            for scene in (a, b):
                eng.tail_effects.clear()
                d._underlays, d._shades = [], []
                stills.append(pygame.transform.smoothscale(d._big_scene(eng, scene, False)[0], (32, 15)))
            e = Effect(kind, with_him if kind in ("in", "out") else a, 1, to=None if kind in ("in", "out") else b)
            eng.tail_effects[:] = [e]
            t, shots = 5000, []
            while eng.playing(t):
                shots.append(show(t))
                t += 16
            whole = far(*stills)
            self.assertGreater(whole, 0, kind)
            self.assertLess(far(shots[0], stills[0]), whole * 0.1 + 200, kind)
            self.assertLess(far(shots[-1], stills[1]), whole * 0.1 + 200, kind)
            steps = [far(p, q) for p, q in zip(shots[1:], shots[2:])]
            self.assertLess(max(steps), whole * 0.25 + 200, kind)
        eng.options["graphics"] = "classic"
        d.hires_k = 0
        eng.tail_effects[:] = [Effect("wipe", with_him, to=(22, {}))]
        d.compose(eng, None, 9000)
        self.assertIsNone(d._blend)

    def test_chapter_cheat_needs_c_held(self):
        import pygame
        from kgb.engine import chapter_cheat
        chapters = CSP.chapter_numbers()
        self.assertEqual(chapter_cheat(pygame.K_3, True, chapters), 3)
        self.assertEqual(chapter_cheat(pygame.K_KP4, True, chapters), 4)
        self.assertIsNone(chapter_cheat(pygame.K_3, False, chapters))   # a plain 3: nothing
        self.assertIsNone(chapter_cheat(pygame.K_5, True, chapters))    # no chapter 5
        self.assertIsNone(chapter_cheat(pygame.K_4, True, GAME.chapter_numbers()))  # beta: 1-3
        self.assertIsNone(chapter_cheat(pygame.K_a, True, chapters))

    def test_rewind_waits_for_text_to_be_read(self):
        from kgb.engine import REWIND_BUTTON
        eng = self.engine()
        eng._message("A line still to be read.")
        self.assertFalse(eng.start_rewind())
        self.assertIsNone(eng.button_at(REWIND_BUTTON[0] + 5, REWIND_BUTTON[1] + 5))

    def test_shevkova_leaves_without_being_cut_short(self):
        """Galushkin sends Shevkova home: she goes out (rectangle to the door) before his next
        line, and a click cannot cut that short (the original draws it inside the move)."""
        eng = self.engine()
        eng.messages.clear()
        eng.tail_effects.clear()
        eng.vm.enter_room(44)
        eng._observe()
        eng.vm.run(0x55DE)                                       # summoned to Galushkin's office
        eng._settle()
        while not eng.messages[0].startswith("Yes well, thank you, Shevkova"):
            eng.click(0, 0)
        eng.click(0, 0)
        e = eng.playing(1000)
        self.assertEqual((e.kind, e.who), ("out", 61))
        self.assertTrue(eng.click(0, 0))                         # taken, but nothing happens
        self.assertIs(eng.playing(1000 + e.duration - 1), e)     # still going
        self.assertIsNone(eng.playing(1000 + e.duration))        # then it is over
        self.assertTrue(eng.messages[0].startswith("Excellent officer!"))

    def test_only_the_figure_slides(self):
        """Someone going to a door slides alone: the strip of room painted around a redrawn figure
        stays where it is (it went along, as blocks of wall beside them)."""
        import pygame
        from kgb.smooth import Smooth
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        pygame.display.init()
        pygame.display.set_mode((320, 200))
        k = 4
        fa, fb = pygame.Surface((320, 200)), pygame.Surface((320, 200))
        for f in (fa, fb):
            f.fill((90, 90, 90))
        fb.fill((200, 40, 40), (100, 40, 20, 60))                 # the figure
        fb.fill((90, 90, 90), (105, 60, 4, 4))                    # a piece of it in the wall's colour
        a = pygame.transform.scale(fa, (320 * k, 200 * k)).subsurface((0, 0, 320 * k, 149 * k)).copy()
        b = a.copy()
        b.fill((60, 120, 60), (96 * k, 36 * k, 28 * k, 68 * k))   # the painted strip
        b.fill((200, 40, 40), (100 * k, 40 * k, 20 * k, 60 * k))
        s = {"fa": fa, "fb": fb}
        Smooth._cut_figure(s, a, b, k)
        x, y = s["box"].topleft
        self.assertEqual(s["cut"].get_at((97 * k - x, 50 * k - y)).a, 0)       # the strip is not in it
        self.assertEqual(s["cut"].get_at((110 * k - x, 50 * k - y)).a, 255)
        self.assertEqual(s["cut"].get_at((107 * k - x, 62 * k - y)).a, 255)    # no hole
        ring = Smooth._around(s, k)
        self.assertEqual(ring.get_at((97 * k - x, 50 * k - y)).a, 255)
        self.assertEqual(ring.get_at((110 * k - x, 50 * k - y)).a, 0)
        self.assertEqual(s["ring"].get_at((110 * k - x, 50 * k - y)).a, 255)   # as they stand: all of it

    def test_a_figure_drawn_anew_keeps_its_own_outline(self):
        """Redrawn: a figure wider than the original's is shown whole, standing (its edge was cut
        off in steps) and going to a door (only the original's silhouette moved)."""
        import pygame
        from kgb.display import Display
        from kgb.smooth import Smooth
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        pygame.display.init()
        pygame.display.set_mode((320, 200))
        big = pygame.Surface((80, 40), pygame.SRCALPHA)
        big.fill((200, 40, 40, 255), (16, 0, 37, 40))             # to a quarter of pixel 13
        on = Display._drawn_on(big, 20, 10)
        self.assertEqual([x for x in range(20) if on.get_at((x, 5))], list(range(4, 14)))
        k = 4
        fa = pygame.Surface((320, 200))
        fa.fill((90, 90, 90))
        fb = fa.copy()
        fb.fill((200, 40, 40), (100, 40, 20, 60))                 # the original's figure
        a = pygame.transform.scale(fa, (320 * k, 200 * k)).subsurface((0, 0, 320 * k, 149 * k)).copy()
        b = a.copy()
        b.fill((96, 86, 92), (92 * k, 36 * k, 40 * k, 68 * k))    # the strip: nearly the room's colour
        b.fill((200, 40, 40), (100 * k, 40 * k, 24 * k, 60 * k))  # the new one, 4 pixels wider
        b.fill((90, 90, 90), (108 * k, 60 * k, 4 * k, 4 * k))     # a piece in the wall's colour
        for anew, there in ((True, 255), (False, 0)):
            s = {"fa": fa, "fb": fb}
            Smooth._cut_figure(s, a, b, k, anew)
            x, y = s["box"].topleft
            alpha = lambda gx, gy: s["cut"].get_at((gx * k - x, gy * k - y)).a
            self.assertEqual(alpha(122, 70), there, anew)
            self.assertEqual(alpha(110, 62), 255)
            self.assertEqual(alpha(127, 70), 0)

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
        eng.do(V.GO, V.LINK, 136)                              # no matches, but only the office door
        self.assertNotIn("forgot something", eng.messages[-1])
        self.assertEqual(eng.room.number, 48)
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
        self.assertEqual([eng._take_text(i) for i in eng.found["items"]],      # the box (cur[0x45])
                         ["Take the newspaper cutting.", "Take the recorder."])
        # the item under the pointer is outlined
        while eng.messages:
            eng.back()
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        import pygame
        pygame.init()
        pygame.display.set_mode((320, 200))
        from kgb.display import Display, BUTTON_RED
        _, _, (x1, y1, x2, y2) = eng.found_spots()[1]
        img = Display(eng.game).compose(eng, ((x1 + x2) // 2, (y1 + y2) // 2))
        self.assertEqual(tuple(img.get_at((x1, (y1 + y2) // 2)))[:3], BUTTON_RED)
        self.assertEqual(tuple(img.get_at((x2, y1 + 1)))[:3], BUTTON_RED)
        img = Display(eng.game).compose(eng, (5, 5))
        self.assertNotEqual(tuple(img.get_at((x1, (y1 + y2) // 2)))[:3], BUTTON_RED)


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
            parts = line.split("\n")                   # a long reply wraps inside one bar
            self.assertEqual(rh, len(parts) * 11)
            for part in parts:
                self.assertLessEqual(eng.small_width(part), rw)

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
        if GAME or DSK:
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


@unittest.skipUnless(CSP or DSK or GAME, "needs a game copy")
class SettingsMenu(unittest.TestCase):
    """The port's settings menu: graphics, saves without a slot limit, the wheel, click outside."""

    def setUp(self):
        from kgb import engine
        self.tmp = tempfile.TemporaryDirectory()
        self.old = engine.SAVE_DIR
        engine.SAVE_DIR = self.tmp.name
        self.eng = engine.Engine(CSP or DSK or GAME, 1)
        while self.eng.messages:
            self.eng.back()
        self.eng.tail_effects = []

    def tearDown(self):
        from kgb import engine
        engine.SAVE_DIR = self.old
        self.tmp.cleanup()

    def texts(self):
        return [t for t, _, _ in self.eng.menu[1]]

    def pick(self, text):
        k = next(i for i, t in enumerate(self.texts()) if t.startswith(text))
        self.eng.choose(k, self.eng.menu[1][k][1])

    def test_only_the_pointer_is_drawn_when_only_it_moved(self):
        """The frame before with the pointer put elsewhere is the whole frame, pixel for pixel;
        the pointer lands on the mouse's own screen pixel."""
        import pygame
        from kgb.display import Display
        from kgb.engine import View, mouse_at, mouse_fine
        if not pygame.display.get_init():
            pygame.display.init()
        pygame.display.set_mode((320, 200))
        d, k = Display(self.eng.game), 5
        self.eng.options["graphics"] = "enhanced"
        d.hires_k, d.soft = k, True

        def whole(at, now):
            d.pointer_fine = mouse_fine([k, 0, 0], at)
            frame = d.compose(self.eng, mouse_at([k, 0, 0], at), now)
            window = pygame.transform.scale(frame, (320 * k, 200 * k)).convert(24)
            d.draw_remaster(window, frame, k, 0, 0)
            d.draw_hires(window, k, 0, 0)
            return frame, window
        frame, window = whole((400, 300), 5000)
        key = d.picture_key(frame, window, k, 0, 0, 1.0)
        self.assertIsNotNone(key)
        beneath = d._beneath
        frame, wanted = whole((413, 307), 5016)
        self.assertEqual(d.picture_key(frame, window, k, 0, 0, 1.0), key)
        d._beneath = beneath
        d.move_pointer(window, k, 0, 0)
        self.assertEqual(pygame.image.tobytes(window, "RGB"), pygame.image.tobytes(wanted, "RGB"))
        self.assertIsNone(d.picture_key(frame, window, k, 0, 0, 0.5))    # fading: always whole
        view = View([8, 0, 0])
        view.shown = (2560, 1440)
        for at in ((0, 0), (1234, 777), (2559, 1439)):
            x, y = (a * 8 + b for a, b in zip(mouse_at(view, at), mouse_fine(view, at)))
            self.assertEqual((x, y), (at[0], at[1] * 1600 // 1440))

    def test_a_chapter_darkens_into_the_next(self):
        """The opening waits, black, until the last picture has faded out over it."""
        from kgb.display import Display
        import pygame
        from kgb.smooth import LEAVE_MS
        if not pygame.display.get_init():
            pygame.display.init()
        pygame.display.set_mode((320, 200))
        d = Display(self.eng.game)
        self.eng.options["graphics"] = "enhanced"
        d.hires_k, d.soft = 3, True
        window = pygame.Surface((960, 600))

        def frame(now):
            f = d.compose(self.eng, (10, 10), now)
            d.keep_shown(window, 3, 0, 0)
            d.draw_hires(window, 3, 0, 0)
            return f
        frame(1000)
        self.eng.load_chapter(2)
        intro = self.eng._queue()[0]
        self.assertEqual(intro.kind, "intro")
        frame(1100)
        self.assertEqual(d._fade["ms"], LEAVE_MS)
        for now in range(1300, 1300 + LEAVE_MS - 50, 16):      # (the first frame took long)
            self.assertEqual(frame(now).get_at((160, 100))[:3], (0, 0, 0))
            self.assertEqual(intro.start, now)
        frame(1300 + LEAVE_MS)
        self.assertIsNone(d._fade)

    def test_ctrl_g_goes_round_the_graphics_modes(self):
        """Each press: the next mode, saved, named in the corner; Redrawn only where it is."""
        from unittest import mock
        from kgb import engine
        for have, order in ((True, ["redrawn", "classic", "enhanced"]), (False, ["classic", "enhanced"])):
            self.eng.options["graphics"] = "enhanced"
            with mock.patch("kgb.remaster.have_patches", lambda *a: have):
                for i, look in enumerate(order):
                    self.eng.next_look(1000 * i)
                    self.assertEqual(self.eng.options["graphics"], look)
                    self.assertEqual(self.eng.look_note, ("Graphics: " + look.capitalize(),
                                                          1000 * i + engine.LOOK_NOTE_MS))
        self.eng._graphics_menu()                     # open: the menu follows
        with mock.patch("kgb.remaster.have_patches", lambda *a: True):
            self.eng.next_look(0)
        self.assertIn("Mode\tRedrawn", self.texts())

    def test_opens_from_the_panel_and_closes_on_a_click_outside(self):
        from kgb.engine import SETTINGS_BUTTON
        eng = self.eng
        eng.click(SETTINGS_BUTTON[0] + 5, SETTINGS_BUTTON[1] + 5)
        self.assertEqual(eng.menu[0], "Settings")
        self.assertIn("Graphics", self.texts())
        x, y, w, h = eng.choice_box()[:4]
        eng.click(5, 5)                                          # outside the panel
        self.assertIsNone(eng.menu)

    def test_graphics_settings_and_back_up_a_level(self):
        eng = self.eng
        eng.settings_menu()
        self.pick("Graphics")
        self.assertEqual(eng.menu[0], "Graphics")
        from kgb.remaster import have_patches
        self.assertEqual(self.texts()[1:3], ["Resolution\t1920 x 1080", "Ratio\tWidescreen"])
        self.pick("Ratio")
        self.pick("Normal")
        self.assertEqual(self.texts(), ["Display\tFull screen", "Resolution\tAutomatic (1600 x 1000)",
                                       "Ratio\tNormal", "Mode\tEnhanced", "Background\tBlack"] +
                         (["Sharper pictures\tOn"] if have_patches() else []))   # none in a clone
        self.pick("Display")
        self.assertEqual(self.texts(), ["Windowed", "\x01Full screen"])
        self.pick("Windowed")
        self.assertEqual((eng.options["fullscreen"], eng.options_changed), (False, True))
        self.assertEqual(self.texts()[0], "Display\tWindowed")
        eng.screen_size = (1920, 1080)                           # a window: 1280 x 800 at most
        self.pick("Resolution")
        self.assertEqual(self.texts(), ["\x01Automatic (1280 x 800) (default)", "960 x 600", "1280 x 800"])
        self.pick("1280")
        self.assertEqual(eng.options["scale"], 4)
        self.assertEqual(self.texts()[1], "Resolution\t1280 x 800")
        self.pick("Display")
        self.pick("Full screen")                                 # 1920 x 1080 holds 5 x
        self.pick("Resolution")
        self.assertEqual(self.texts()[-1], "1600 x 1000")
        eng.back()
        self.pick("Mode")
        self.pick("Classic")
        self.assertEqual(eng.options["graphics"], "classic")
        self.pick("Background")
        self.pick("Textured")
        self.assertEqual(eng.options["background"], "textured")
        x, y, w = eng.choice_box()[:3]                           # wide enough for name and value
        self.assertGreater(w, eng.small_width("Resolution") + eng.small_width("1280 x 800") + 30)
        from kgb.engine import load_options
        self.assertEqual(load_options(), eng.options)            # kept for the next run
        eng.back()
        self.assertEqual(eng.menu[0], "Settings")                # up a level
        eng.back()
        self.assertIsNone(eng.menu)

    def test_widescreen_stretches_to_the_screen(self):
        """Ratio > Widescreen: the whole screen in full screen, the screen's shape in a window;
        a click lands on the same thing."""
        from kgb.engine import View, load_options, mouse_at, stretch_scale
        eng = self.eng
        eng.screen_size = (2560, 1440)
        eng.settings_menu()
        self.pick("Graphics")
        self.assertEqual(eng.options["ratio"], "wide")           # the default
        self.pick("Ratio")
        self.pick("Normal")
        self.pick("Ratio")
        self.assertEqual(self.texts(), ["Widescreen (default)", "\x01Normal"])
        eng.options_changed = False
        self.pick("Widescreen")
        self.assertTrue(eng.options_changed)
        self.assertEqual(self.texts()[1:3], ["Resolution\t2560 x 1440", "Ratio\tWidescreen"])
        self.pick("Resolution")                                  # nothing to choose: it fills it
        self.assertEqual(eng.menu[0], "Graphics")
        self.assertEqual(load_options()["ratio"], "wide")
        self.pick("Display")
        self.pick("Windowed")
        self.assertTrue(self.texts()[1].startswith("Resolution\tAutomatic"))
        w, h = eng.wide_window()
        self.assertEqual(h, 200 * eng.scale())
        self.assertAlmostEqual(w / h, 2560 / 1440, places=2)
        for size, k in (((1920, 1080), 6), ((2560, 1440), 8), ((3840, 2160), 12), ((1280, 800), 4),
                        ((3440, 1440), 8), ((1366, 768), 4)):
            self.assertEqual(stretch_scale(*size), k, size)
            view = View([k, 0, 0])
            view.shown = size
            for x, y in ((0, 0), (205, 95), (319, 199)):         # the middle of a game pixel
                at = int((x + .5) * size[0] / 320), int((y + .5) * size[1] / 200)
                self.assertEqual(mouse_at(view, at), (x, y))
        self.assertEqual(mouse_at([3, 10, 20], (10 + 3 * 7, 20 + 3 * 9)), (7, 9))
        self.assertEqual(mouse_at([3, 10, 20], (0, 5000)), (0, 199))

    def test_music_enhanced_original_midi_or_off(self):
        from kgb import vm as V
        eng = self.eng

        class Jukebox:
            available, playing, device, mt32 = True, True, "enhanced", True

            def start(self):
                self.playing = True

            def stop(self):
                self.playing = False

            def set_device(self, d):
                self.device = d

            def mt32_available(self):
                return self.mt32

        eng.jukebox = Jukebox()
        eng.options["music"] = "enhanced"
        eng.settings_menu()
        self.assertIn("Music", self.texts())
        self.assertFalse([t for t in self.texts() if "\t" in t])   # no values on the top level
        self.pick("Music")
        self.assertEqual((eng.menu[0], self.texts()), ("Music", ["Sound\tEnhanced"]))
        self.pick("Sound")
        self.assertEqual(eng.menu[0], "Sound")
        self.assertEqual(self.texts(), ["\x01Enhanced (default)", "Original", "MIDI", "Off"])
        self.pick("MIDI")
        self.assertEqual((eng.jukebox.device, eng.options["music"]), ("mt32", "mt32"))
        self.assertEqual(eng.menu[0], "Music")                   # back up, showing the choice
        self.assertEqual(self.texts(), ["Sound\tMIDI"])
        self.pick("Sound")
        self.pick("Original")
        self.assertEqual(eng.jukebox.device, "original")
        self.assertEqual(self.texts(), ["Sound\tOriginal"])
        self.pick("Sound")
        self.pick("Off")
        self.assertFalse(eng.jukebox.playing)
        self.assertEqual(eng.vm.cur_byte(V.SOUND) & 1, 0)        # the script's music bit
        self.assertEqual(self.texts(), ["Sound\tOff"])
        self.pick("Sound")
        self.pick("MIDI")
        self.assertTrue(eng.jukebox.playing)
        from kgb.engine import load_options
        self.assertEqual(load_options()["music"], "mt32")        # kept for the next run
        eng.jukebox.mt32 = False                                 # no .M32 files or MIDI output
        self.pick("Sound")
        self.assertEqual(self.texts()[2], "MIDI (not available)")

    def test_hourglass_runs_the_clock_until_a_click_or_an_event(self):
        eng = self.eng
        start = eng.vm.clock[1:]
        eng.pass_time(run=True)
        for _ in range(30):                                      # half a second
            eng.tick(16.7)
        self.assertTrue(eng.waiting)
        self.assertGreater(eng.vm.clock[1:3], start[:2])         # minutes seen to pass
        eng.click(160, 100)                                      # a click stops it there
        self.assertFalse(eng.waiting)
        stopped = eng.vm.clock
        eng.tick(500)
        self.assertEqual(eng.vm.clock, stopped)
        while eng.messages:
            eng.back()
        eng.pass_time(run=True)                                  # on until something happens
        for _ in range(20000):
            if not eng.waiting:
                break
            eng.tick(16.7)
        self.assertFalse(eng.waiting)
        self.assertTrue(eng.messages)

    def test_enhanced_text_is_drawn_at_screen_resolution(self):
        """Enhanced at 3x: the menu's text and the narration wait for the scaled picture."""
        import pygame
        from kgb.display import Display
        if not pygame.display.get_init():
            pygame.display.init()
        pygame.display.set_mode((320, 200))
        eng, d = self.eng, Display(self.eng.game)
        eng.settings_menu()
        d.hires_k = 3
        img = d.compose(eng, (150, 60))
        styles = {style for _, _, _, _, _, style in d._ops}
        self.assertIn("bold", styles)
        win = pygame.Surface((960, 600))
        win.blit(pygame.transform.scale(img, (960, 600)), (0, 0))
        d.draw_hires(win, 3, 0, 0)
        d.hires_k = 0                                            # classic: drawn as before
        d.compose(eng, (150, 60))
        self.assertEqual(d._ops, [])

    def test_the_replies_are_smaller_at_big_resolutions(self):
        """The reply panel too: each reply is clicked where it is seen."""
        import pygame
        from kgb.display import Display
        if not pygame.display.get_init():
            pygame.display.init()
        pygame.display.set_mode((320, 200))
        eng, d = self.eng, Display(self.eng.game)
        eng.choice_list = lambda: (None, [(1, "Yes.", False), (2, "A longer reply, to the point.", True),
                                          (3, "No.", False)])
        picked = []
        eng.choose = lambda e, kids=False: picked.append(e)
        for k, ratio in ((3, 1), (5, 0.8), (7, 5 / 7)):
            eng.messages.clear()
            eng.tail_effects.clear()
            eng._effects.clear()
            d.hires_k = k
            d.compose(eng, (0, 0))
            self.assertEqual(eng.menu_ratio, ratio)
            self.assertEqual(sum(op[5] == "layer" for op in d._ops), int(ratio != 1))
            cx, cy = eng.menu_centre()
            self.assertEqual(cy, 128.5)                          # 33 rows from 112
            picked.clear()
            for _, _, _, (x, y, w, h) in eng.choice_box()[5]:
                eng.click(int(cx + (x + w / 2 - cx) * ratio), int(cy + (y + h / 2 - cy) * ratio))
            self.assertEqual(picked, [1, 2, 3])

    def test_the_red_line_is_smaller_at_big_resolutions(self):
        """The line above the panel: the same steps, centred, inside its black strip."""
        import pygame
        from kgb.display import Display, STRIP_Y, letter_px
        if not pygame.display.get_init():
            pygame.display.init()
        pygame.display.set_mode((320, 200))
        eng, d = self.eng, Display(self.eng.game)
        eng.messages.clear()
        eng.tail_effects.clear()
        eng._effects.clear()
        for k in (3, 5, 7, 10):
            d.hires_k = k
            img = d.compose(eng, (160, 60))
            lines = [op for op in d._ops if op[5] == "status"]
            self.assertEqual(len(lines), int(letter_px(k) != k))
            if not lines:
                continue
            strip = img.subsurface((0, STRIP_Y, 320, 9))
            self.assertEqual({tuple(strip.get_at((x, y)))[:3] for x in range(320) for y in range(9)}, {(0, 0, 0)})
            win = pygame.Surface((320 * k, 200 * k))
            d.draw_hires(win, k, 0, 0)
            red = [(x, y) for y in range(200 * k) for x in range(0, 320 * k)
                   if win.get_at((x, y))[:3] == lines[0][4]] if k == 5 else []
            if red:
                self.assertGreaterEqual(min(y for _, y in red), STRIP_Y * k)
                self.assertLessEqual(max(y for _, y in red), (STRIP_Y + 9) * k)
                self.assertLess(abs(min(x for x, _ in red) + max(x for x, _ in red) - 320 * k), 4 * k)

    def test_the_save_list_is_smaller_at_big_resolutions(self):
        """The save and load screens: smaller, so more saves fit; clicks land where they are
        seen, and a loaded game rolls down over the list as it was."""
        import pygame
        from kgb.display import Display, SAVES_BG
        from kgb.engine import SAVES_BACK
        if not pygame.display.get_init():
            pygame.display.init()
        pygame.display.set_mode((320, 200))
        eng, d = self.eng, Display(self.eng.game, animate=False)
        eng.display = d
        for n in range(1, 8):
            eng.save_game(n)
        for k, shown in ((0, 4), (3, 4), (5, 5), (7, 5), (10, 5)):
            d.hires_k = k
            eng._open_saves("load")
            d.compose(eng, (0, 0))
            self.assertEqual(len(eng.saves_rows()), shown)
            r, mid = eng.menu_ratio, eng.saves_height() / 2
            def seen(x, y):
                return int(160 + (x - 160) * r), int(100 + (y - mid) * r)
            for _, (x, y, w, h) in eng.saves_rows():
                self.assertLess(seen(x, y + h)[1], 200)          # all of it on the screen
                self.assertEqual(eng.saves_at(*eng.menu_point(*seen(x + 40, y + h / 2))), (x, y, w, h))
            slot, rect = eng.saves_rows()[-1]
            _, _, (bx, by, bw, bh) = eng.saves_buttons(slot, rect)[0]
            eng.click(*seen(bx + bw / 2, by + bh / 2))
            self.assertEqual(eng.saves_view["confirm"], slot)
            eng.click(*seen(SAVES_BACK[0] + 8, SAVES_BACK[1] + 8))
            self.assertIsNone(eng.saves_view)
        d.hires_k = k = 5
        eng._open_saves("load")
        frame = d.compose(eng, (0, 0), 1000)
        before = pygame.transform.scale(frame, (1600, 1000))
        d.draw_hires(before, k, 0, 0)
        eng.saves_view = None
        eng.load_game(1)
        for now in (1010, 1200):
            frame = d.compose(eng, (0, 0), now)
        layer = [op for op in d._ops if op[5] == "layer"]
        self.assertEqual(len(layer), 1)
        spans = layer[0][4]
        self.assertTrue(spans and spans[0][0] > 0)               # the top is the new room's
        after = pygame.transform.scale(frame, (1600, 1000))
        d.draw_hires(after, k, 0, 0)
        a, b = spans[-1]
        same = pygame.Rect(0, a * k + 5, 1600, (b - a) * k - 10)
        self.assertEqual(pygame.image.tostring(after.subsurface(same), "RGB"),
                         pygame.image.tostring(before.subsurface(same), "RGB"))
        self.assertNotEqual(set(before.get_at((800, y))[:3] for y in range(1000)), {SAVES_BG})

    def test_the_pointer_and_square_are_smaller_at_big_resolutions(self):
        """The pointer about the spot it points at, the square about its middle; a click picks
        the button that is seen there."""
        import pygame
        from kgb.display import Display, letter_px
        from kgb.engine import SQUARE_BUTTONS, SMART
        if not pygame.display.get_init():
            pygame.display.init()
        pygame.display.set_mode((320, 200))
        eng, d = self.eng, Display(self.eng.game, animate=False)
        eng.messages.clear()
        eng.tail_effects.clear()
        eng._effects.clear()
        for k in (3, 5, 7, 10):
            d.hires_k, px = k, letter_px(k)
            eng.square = None
            d.compose(eng, (160, 80))
            self.assertEqual(len(d._pointers), int(px != k))
            self.assertEqual(bool(d._cursor_layer.get_bounding_rect().w), px == k)
            blank = pygame.Surface((320 * k, 200 * k))
            d._ops = []
            d.draw_hires(blank, k, 0, 0)                         # the pointer alone
            word = eng.cursors[eng.pointer((160, 80))[1]]
            seen = pygame.mask.from_threshold(blank, (0, 0, 0), (1, 1, 1))
            seen.invert()
            box = seen.get_bounding_rects()
            all_ = box[0].unionall(box[1:])
            self.assertLessEqual(all_.w, word.w * px)
            self.assertTrue(all_.collidepoint(160 * k, 80 * k))
            for n, (x1, x2, y1, y2) in enumerate(SQUARE_BUTTONS):
                eng.right_click(160, 80)
                d.compose(eng, (160, 80))
                self.assertEqual(len(d._pointers), 2 * int(px != k))
                (cx, cy), (sx, sy) = eng.square_centre(), eng.square
                at = (int(cx + (sx + (x1 + x2 + 1) / 2 - cx) * eng.menu_ratio),
                      int(cy + (sy + (y1 + y2 + 1) / 2 - cy) * eng.menu_ratio))
                self.assertEqual(eng.square_button_at(*eng.square_point(*at)),
                                 (sx + x1, sy + y1, sx + x2, sy + y2))
                eng.click(*at)
                self.assertIsNone(eng.square)
                self.assertEqual(eng.verb_mode, None if n == SMART else n)

    def test_the_item_in_hand_is_the_redrawn_one(self):
        """At the pointer the item has the same picture as in the inventory; Classic keeps the
        original's."""
        import pygame
        from kgb import vm as V
        from kgb.display import Display, letter_px
        if not pygame.display.get_init():
            pygame.display.init()
        pygame.display.set_mode((320, 200))
        eng, d = self.eng, Display(self.eng.game, animate=False)
        eng.messages.clear()
        eng.tail_effects.clear()
        eng._effects.clear()
        eng.square = None
        eng.held = next(i for i in eng.vm.inventory() if eng.name(V.ITEM, i) == "the ID card")
        self.addCleanup(setattr, eng, "held", None)
        self.addCleanup(eng.options.update, graphics=eng.options.get("graphics"))
        frame = eng.objects[eng.pointer((160, 80))[1]]
        for k in (3, 7):
            eng.options["graphics"], d.hires_k = "enhanced", k
            d.compose(eng, (160, 80))
            self.assertTrue(d._rm_active)
            self.assertEqual(len(d._pointers), 1)
            big = d._pointers[0][4]
            self.assertIs(big, d._icon(eng, frame, letter_px(k)))
            self.assertEqual(big.get_size(), (frame.w * letter_px(k), frame.h * letter_px(k)))
            before = big.get_alpha()
            d._draw_pointers(pygame.Surface((320 * k, 200 * k)), k, 0, 0, 100)
            self.assertEqual(big.get_alpha(), before)            # a fade leaves the kept one alone
            eng.options["graphics"] = "classic"
            d.compose(eng, (160, 80))
            self.assertFalse(any(p[4] for p in d._pointers))

    def test_the_take_box_and_items_are_smaller_at_big_resolutions(self):
        """The box of things found, about its middle, clicked where it is seen; the inventory's
        items, each about its own, dark under a line's box."""
        import pygame
        from kgb import vm as V
        from kgb.display import Display, letter_px
        if not pygame.display.get_init():
            pygame.display.init()
        pygame.display.set_mode((320, 200))
        eng, d = self.eng, Display(self.eng.game, animate=False)
        def quiet():
            eng.messages.clear()
            eng.tail_effects.clear()
            eng._effects.clear()
        quiet()
        items = eng.vm.inventory()[:3]
        took = []
        eng._take_found = lambda item, rect: took.append(item)
        for k in (3, 5, 7, 10):
            d.hires_k, px = k, letter_px(k)
            eng.mode, eng.found = None, {"target": (V.ROOM, 1), "items": items, "scroll": 0, "x": 90}
            d.compose(eng, (0, 0))
            layers = [op for op in d._ops if op[5] == "layer"]
            self.assertEqual(len(layers), int(px != k))
            cx, cy = eng.found_centre()
            took.clear()
            for i, (x, y), _ in eng.found_spots():
                at = int(cx + (x - cx) * eng.menu_ratio), int(cy + (y - cy) * eng.menu_ratio)
                self.assertIn(eng.name(V.ITEM, i).split()[-1], eng.status(at))
                eng.click(*at)
            self.assertEqual(took, items)
            eng.click(2, 2)                                      # outside: closed
            self.assertIsNone(eng.found)
            eng.mode = "inventory"
            d.compose(eng, (0, 0))
            icons = [op for op in d._ops if op[5] == "icon"]
            self.assertEqual(len(icons), len(eng.inventory_items()) if px != k else 0)
            self.assertFalse(eng.items_later)
            for (img, _, x, y, _, _), (f, fx, fy) in zip(icons, eng.inventory_items()):
                self.assertEqual(img.get_size(), (f.w * px, f.h * px))
                self.assertEqual((x, y), (fx + f.w / 2, fy + f.h / 2))
            if icons:
                img, _, x, y = icons[0][:4]
                lit, dark = (pygame.Surface((320 * k, 200 * k)) for _ in range(2))
                d._draw_icon(lit, img, x, y, k, 0, 0, 255)
                d._shades = [((0, 0, 320, 149), (0, 0, 0, 128))]
                d._draw_icon(dark, img, x, y, k, 0, 0, 255)
                self.assertLess(sum(pygame.transform.average_color(dark)[:3]) +
                                sum(dark.get_at((int(x * k), int(y * k)))[:3]),
                                1 + sum(pygame.transform.average_color(lit)[:3]) +
                                sum(lit.get_at((int(x * k), int(y * k)))[:3]))

    def test_the_chapter_opening_is_smaller_at_big_resolutions(self):
        """The opening's title and its sentence, by the speech's steps; both fade out with the
        picture."""
        import pygame
        from kgb.display import Display, INTRO_TEXT, letter_px
        from kgb.engine import Engine
        if not pygame.display.get_init():
            pygame.display.init()
        pygame.display.set_mode((320, 200))
        for chapter in (1, 2):
            eng = Engine(CSP, chapter)
            eng.options["graphics"] = "enhanced"
            d = Display(eng.game, animate=False)
            intro = (eng.messages[0].effects if eng.messages else eng.tail_effects)[0]
            for k in (3, 5, 7, 10):
                d.hires_k, px = k, letter_px(k)
                out = pygame.Surface((320, 200))
                pic, pal = d.picture(intro.picture)
                def at(part, more=0):
                    d._ops = []
                    d.compose(eng, None, None)
                    d._ops, d._title_unders = [], []
                    d.sequence(eng, intro, intro.part_start(part) + more)
                    return [op for op in d._ops if op[5] == "title"], [op for op in d._ops if op[5] == "edge"]
                title, text = at("text")
                self.assertEqual(len(title), int(px != k))
                self.assertEqual(len(text), 1)
                font, words, x, y = text[0][:4]
                self.assertEqual(getattr(font, "px", k), px)
                self.assertAlmostEqual(x * 2 + font.width(words), 320, delta=2)
                for made, tpx, _, letters in (op[0] for op in title):
                    self.assertTrue(tpx == px and letters)
                    self.assertTrue(all(abs(b.get_width() - i.get_width() * tpx) <= 1
                                        for (b, *_), (i, *_) in zip(made, d.title(eng, pal))))
                title, text = at("pic_out", 1000)
                self.assertLess(sum(text[0][4]), sum(INTRO_TEXT) / 2)
                self.assertTrue(all(op[4] < 0.5 for op in title))

    def test_the_menus_are_smaller_at_big_resolutions(self):
        """Enhanced: the same steps as the speech; a click lands on the row that is seen there."""
        import pygame
        from kgb.display import Display, letter_px
        if not pygame.display.get_init():
            pygame.display.init()
        pygame.display.set_mode((320, 200))
        eng, d = self.eng, Display(self.eng.game)
        for k in (0, 3, 4, 5, 7, 10):
            eng.settings_menu()
            d.hires_k = k
            d.compose(eng, (0, 0))
            px = letter_px(k) if k else 0
            layers = [op for op in d._ops if op[5] == "layer"]
            self.assertEqual(len(layers), int(px != k))
            self.assertEqual(eng.menu_ratio, px / k if k else 1)
            cx, cy = eng.menu_centre()
            for e, _, kids, (x, y, w, h) in eng.choice_box()[5]:
                if px != k:                                      # as drawn: about the middle
                    self.assertEqual(layers[0][0]["px"], px)
                spot = (int(cx + (x + w / 2 - cx) * eng.menu_ratio), int(cy + (y + h / 2 - cy) * eng.menu_ratio))
                self.assertEqual(eng.choice_at(*eng.menu_point(*spot)), (e, kids))
            box = eng.choice_box()
            eng.click(int(cx), int(cy + (box[1] - 6 - cy) * eng.menu_ratio))
            self.assertEqual(eng.menu[0], "Settings")            # the title bar: nothing
            if px != k:
                eng.click(int(cx), int(box[1] + box[3] - 1))     # below the smaller menu: outside
                self.assertIsNone(eng.menu)

    def test_header_is_a_title_bar_not_a_row(self):
        eng = self.eng
        eng.settings_menu()
        box = eng.choice_box()
        self.assertEqual(box[4], "Settings")
        self.assertNotIn(None, [e for e, _, _, _ in box[5]])     # every row is a choice
        self.assertEqual(len(box[5]), len(eng.menu[1]))          # all of them shown (9 at most)
        self.assertTrue(eng.click(box[0] + 40, box[1] - 6))      # on the title bar: nothing
        self.assertEqual(eng.menu[0], "Settings")

    def test_saves_screen_no_slot_limit_thumbnails_and_the_wheel(self):
        from kgb.engine import THUMB_W, THUMB_H, SAVES_NEW
        eng = self.eng
        for _ in range(7):
            eng.settings_menu()
            self.pick("Save game")
            self.assertIsNone(eng.menu)
            self.assertEqual(eng.saves_view["kind"], "save")
            self.assertNotIn(None, [s for s, _ in eng.saves_rows()])   # only saves in the list
            eng.click(SAVES_NEW[0] + 5, SAVES_NEW[1] + 5)        # its own button makes a new one
            self.assertIsNone(eng.saves_view)
        self.assertEqual(eng.save_slots(), list(range(1, 8)))
        self.assertEqual(eng.save_info[1]["thumb"][:2], (THUMB_W, THUMB_H))
        eng.settings_menu()
        self.pick("Load game")
        head, place, chapter, when = eng.saves_text(7)
        self.assertEqual((head, chapter[:9]), ("Save 7", "Chapter 1"))
        self.assertEqual(place, "Your office")
        first = eng.saves_rows()[0][0]
        self.assertEqual(first, 7)                               # newest first
        eng.scroll(2)
        self.assertNotEqual(eng.saves_rows()[0][0], first)
        eng.scroll(-10)
        self.assertEqual(eng.saves_rows()[0][0], first)
        eng.back()                                               # Esc: back to the settings
        self.assertEqual((eng.saves_view, eng.menu[0]), (None, "Settings"))

    @unittest.skipUnless(CSP, "needs Conspiracy")
    def test_backtrack_after_loading_a_save(self):
        """Frozen in the meat shop's cold room after loading a game saved there: "Backtrack to
        meatshop." goes back to the meat shop, not to the start of the chapter. A save without
        the backtrack point (made before it was kept) goes back to the game as loaded."""
        from kgb import vm as V
        from kgb.engine import Engine
        eng = Engine(CSP, 1, 17)
        eng.options["warnings"] = False
        eng.go_through(47)                                       # the meat shop: kept there
        eng.go_through(46)                                       # the cold room, alarm on
        eng.save_game(1)
        state = eng._state()
        state["journal"] = eng.journal.kept()                    # as a save from before
        import pickle
        with open(eng.save_path(2), "wb") as f:
            pickle.dump(state, f)
        for slot, room in ((1, 15), (2, 16)):
            eng = Engine(CSP, 1)
            eng.options["warnings"] = False
            self.assertTrue(eng.load_game(slot))
            for _ in range(12):
                eng.messages.clear()
                eng.pass_time()
                if eng.vm.choices():
                    break
            entry, _, _, kids = next(c for c in eng.vm.choices()
                                     if eng._choice_text(c[1]) == "Backtrack to meatshop.")
            eng.choose(entry, kids)
            eng.messages.clear()
            eng._next_chapter()
            self.assertEqual((eng.chapter, eng.vm.room), (1, room), slot)

    @unittest.skipUnless(CSP, "needs Conspiracy")
    def test_load_game_after_dying_opens_the_saves_screen(self):
        """Frozen in the cold room, the script offers "Load game..." with the original's four
        slots under it: the port opens its own saves screen instead, and a save loads."""
        from kgb.engine import Engine
        eng = Engine(CSP, 1, 17)
        eng.options["warnings"] = False
        eng.go_through(47)                                       # the meat shop
        eng.save_game(1)
        eng.go_through(46)                                       # the cold room, alarm on
        for _ in range(12):
            eng.messages.clear()
            eng.pass_time()
            if eng.vm.choices():
                break
        entry, _, _, kids = next(c for c in eng.vm.choices()
                                 if eng._choice_text(c[1]).startswith("Load game"))
        eng.messages.clear()
        eng.choose(entry, kids)
        self.assertEqual(eng.saves_view["kind"], "load")
        self.assertIsNone(eng.menu_parent)
        slot, (x, y, w, h) = eng.saves_rows()[0]
        eng.saves_click(x + w // 2, y + h // 2)
        self.assertIsNone(eng.saves_view)
        self.assertEqual(eng.vm.room, 15)

    @unittest.skipUnless(CSP, "needs Conspiracy")
    def test_someone_coming_in_shows_no_outline_first(self):
        """Enhanced: while the rectangle grows from the door, the room's redraw is the one of
        the room without them (matched against the room with them, it left their outline)."""
        import pygame
        from kgb.engine import Engine, SCREEN_W, SCREEN_H
        from kgb.display import Display
        from kgb.remaster import have_patches
        from kgb import vm as V
        if not have_patches():
            self.skipTest("no redrawn pictures")
        k = 4
        win = pygame.display.set_mode((SCREEN_W * k, SCREEN_H * k))
        eng = Engine(CSP, 1, 31)
        eng.options["graphics"] = "enhanced"
        d = Display(eng.game)
        d.hires_k = k
        while eng.messages:
            eng.back()
        eng.tail_effects = []

        def frame(now):
            img = d.compose(eng, None, now)
            win.blit(pygame.transform.scale(img, (SCREEN_W * k, SCREEN_H * k)), (0, 0))
            d.draw_remaster(win, img, k, 0, 0, 1.0)
            return pygame.image.tostring(win, "RGB")

        before = frame(100)
        eng.vm.data[eng.vm.record(1, 58) + V.CHR_ROOM] = 31     # Verto comes in
        eng._rooms[58] = 29
        eng._settle()
        self.assertEqual([e.kind for e in eng._queue()], ["in"])
        self.assertEqual(frame(1000), before)                    # nothing of him yet

    def test_a_save_is_deleted_after_asking(self):
        from kgb.engine import SAVES_NEW
        eng = self.eng
        for _ in range(2):
            eng.settings_menu()
            self.pick("Save game")
            eng.click(SAVES_NEW[0] + 5, SAVES_NEW[1] + 5)
        eng.settings_menu()
        self.pick("Load game")
        slot, rect = eng.saves_rows()[0]
        self.assertEqual(slot, 2)

        def press(name):
            bx, by, bw, bh = next(r for n, _, r in eng.saves_buttons(slot, rect) if n == name)
            eng.click(bx + 2, by + 2)
        press("delete")                                          # it asks first
        self.assertEqual(eng.saves_view["confirm"], 2)
        press("no")                                              # Keep
        self.assertNotIn("confirm", eng.saves_view)
        self.assertEqual(eng.save_slots(), [1, 2])
        press("delete")
        eng.click(rect[0] + 5, rect[1] + 5)                      # elsewhere on the row: no, too
        self.assertNotIn("confirm", eng.saves_view)
        self.assertIsNotNone(eng.saves_view)                     # and nothing was loaded
        press("delete")
        press("yes")
        self.assertEqual(eng.save_slots(), [1])
        self.assertEqual([s for s, _ in eng.saves_rows()], [1])
        gone = os.listdir(os.path.join(self.tmp.name, "deleted"))   # kept aside, not erased
        self.assertTrue(len(gone) == 1 and gone[0].endswith("KGBPY2.SAV"))

    def test_saves_stay_with_their_release(self):
        eng = self.eng
        eng.save_game(1)
        import pickle
        with open(eng.save_path(1), "rb") as f:
            state = pickle.load(f)
        self.assertEqual(state["edition"], eng.game.edition)
        state["edition"] = "another release"
        with open(eng.save_path(1), "wb") as f:
            pickle.dump(state, f)
        eng._mark_saves()
        self.assertFalse(eng.load_game(1))
        self.assertTrue(eng.saves_text(1)[3].startswith("Made with another"))

    def test_backtrack_rolls_back_to_the_last_room(self):
        """Entering a room writes cur[0x34] (the game is kept); the script's "Backtrack to ..."
        sets next_chapter 253, which brings it back and rolls the room down (sub_1f8f)."""
        from kgb import vm as V
        from kgb.engine import SETTINGS_VERB
        eng = self.eng
        eng.do(V.GO, V.LINK, 106)
        while eng.messages:
            eng.back()
        room, clock = eng.room.number, eng.clock_text()
        eng.pass_time()
        eng.pass_time()
        while eng.messages:
            eng.back()
        self.assertNotEqual(eng.clock_text(), clock)
        eng.tail_effects = []
        eng.do(SETTINGS_VERB, V.ROOM, eng.room.number)         # the script's own menu
        entries = eng.choice_list()[1]
        e, text, kids = next(x for x in entries if x[1].startswith("Backtrack"))
        self.assertEqual(text, "Backtrack to " + eng.room_name(room) + ".")
        eng.choose(e, kids)
        self.assertEqual((eng.room.number, eng.clock_text()), (room, clock))
        self.assertEqual([x.kind for x in eng.tail_effects], ["unroll"])
        eng.pass_time()                                          # and the port's menu offers it too
        while eng.messages:
            eng.back()
        eng.tail_effects = []
        eng.settings_menu()
        self.pick("Backtrack to")
        self.assertEqual((eng.room.number, eng.clock_text()), (room, clock))
        self.assertEqual([x.kind for x in eng.tail_effects], ["unroll"])


class DarkRooms(unittest.TestCase):
    """The bar's back office (14) and the office above it (34) start unlit: drawn at half
    brightness until the script switches the light on (KGBPRG 0x698b); a match lifts it."""

    def test_back_office_starts_dark(self):
        copies = [g for g in (CSP, DSK, GAME) if g]
        if not copies:
            self.skipTest("needs a game copy")
        from kgb.engine import Engine
        from kgb.pac import shade_tables
        for g in copies:
            eng = Engine(g, 1)
            self.assertEqual((eng.darkness(14), eng.darkness(34), eng.darkness(12)), (3, 3, 0),
                             g.edition)
            dark = eng.screen_for((14, {}))
            eng.vm.data[eng.vm.cur + 0x48] = 1                      # a match burns
            self.assertEqual(eng.darkness(14), 2)
            eng.vm.data[eng.vm.cur + 0x48] = 0
            eng.vm.data[eng.vm.record(2, 14)] &= ~0x20               # the light goes on
            lit = eng.screen_for((14, {}))
            self.assertEqual(eng.darkness(14), 0)
            view = 320 * 149
            table = shade_tables(eng.pal)[3]
            x1, y1, x2, y2 = eng.pack.room(14).clip
            inside = [i for i in range(view) if x1 <= i % 320 < x2 and y1 <= i // 320 < min(y2, 149)]
            self.assertTrue(all(dark[i] == table[lit[i]] for i in inside))
            self.assertEqual(dark[view:], lit[view:])                # the panel is untouched


class OpeningTitle(unittest.TestCase):
    """KGB.SEK (the title) decodes in every release; the opening runs logo, title, credits."""

    def setUp(self):
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        import pygame
        pygame.init()
        pygame.display.set_mode((320, 200))

    def test_title_animation_in_every_copy(self):
        from kgb import sek
        copies = [g for g in (CSP, DSK, GAME) if g]
        if not copies:
            self.skipTest("needs a game copy")
        for g in copies:
            pal, frames = sek.decode(g.read("KGB.SEK"))
            self.assertEqual(len(frames), 10, g.edition)
            self.assertEqual(len(set(frames)), 10)               # every frame changes something
            self.assertTrue(all(len(f) == 64000 for f in frames))
            self.assertGreater(len(set(frames[-1])), 100)       # the finished title, many colours

    def test_credits_pages(self):
        from kgb.title import credit_pages
        pages = credit_pages("\t; comment\r\n# 0 88 VIRGIN  GAMES  Presents\r\n#\r\n"
                             "# 0 73 Produced  by\r\n# 200 103 Somebody\r\n# P 300\r\n# X\r\n# 0 1 gone")
        self.assertEqual(pages, [([(0, 88, "VIRGIN  GAMES  Presents")], 500),
                                 ([(0, 73, "Produced  by"), (200, 103, "Somebody")], 300)])

    def test_opening_order(self):
        from kgb.display import Display
        import pygame
        from kgb.title import Opening
        for g, credits in ((DSK, True), (GAME, False)):
            if not g:
                continue
            o = Opening(g, Display(g))
            kinds = [p[0] for p in o.parts]
            cryo = kinds.count("hnm")
            self.assertEqual(kinds[:cryo + 11], ["hnm"] * cryo + ["logo"] + ["frame"] * 10)
            self.assertEqual("credit" in kinds, credits, g.edition)
            self.assertNotIn("black", kinds)                   # credits go over the title
            if credits:
                start = next(s for k, s, n, p in o.parts if k == "credit" and p[1] == 5)
                page, title = o.frame(start + 1), o.title
                diff = sum(page.get_at((x, y)) != title.get_at((x, y))
                           for x in range(0, 320, 4) for y in range(0, 200, 4))
                self.assertTrue(0 < diff < 800)                 # letters, the title around them
            # it never ends by itself: the credits start over, or the title stays
            again = o.frame(o.length + (start + 1 - o.loop_from)) if credits else o.frame(o.length + 1)
            self.assertIsNotNone(again)
            if credits:
                self.assertEqual(pygame.image.tostring(again, "RGB"), pygame.image.tostring(page, "RGB"))
            cryo_ms = o.sections[1]
            self.assertAlmostEqual(o.music_at - cryo_ms, (400 + 9 * 6) * 5957 * 1000 / 1193182,
                                   places=3)
            # a click skips to the next part: Cryo -> Virgin -> title (-> credits)
            self.assertEqual(o.next_section(100), cryo_ms)
            self.assertEqual(o.next_section(cryo_ms + 100), o.sections[2])
            self.assertEqual(len(o.sections), 3)          # cryo, virgin, title with its credits
            self.assertIsNone(o.next_section(o.sections[2] + 100))   # a click there: the end

    def test_the_opening_at_the_screens_size(self):
        """Enhanced: the logos, title and credits made at the size of the screen (Sharp): the
        redrawn pictures where there are patches, the credits' letters whole pixels of their own
        size, coming and going smoothly; without patches the originals."""
        import pygame
        from kgb.display import Display, letter_px
        from kgb.remaster import Remaster
        from kgb.title import FADE_STEPS, Opening, Sharp
        g = CSP or DSK
        if not g:
            self.skipTest("needs a game copy")
        if not pygame.display.get_init():
            pygame.display.init()
        pygame.display.set_mode((320, 200))
        o = Opening(g, Display(g))
        rm = Remaster()

        def mean(img):
            return pygame.transform.average_color(img)[:3]

        def when(kind, n=0):
            return [p for p in o.parts if p[0] == kind][n][1] + 0.01

        for k, patches in ((3, None), (4, rm), (7, rm)):
            s, px = Sharp(o, k, letter_px(k), patches), letter_px(k)
            for t in (when("hnm", 100), when("hnm", 262), when("hnm", -1), when("logo"),
                      when("frame", 4), o.music_at + 1):
                big, one = s.frame(t), o.frame(t)
                self.assertEqual(big.get_size(), (320 * k, 200 * k))
                self.assertLess(max(abs(a - b) for a, b in zip(mean(big), mean(one))), 5, (k, t))
                same = pygame.transform.scale(one, big.get_size())
                differs = pygame.image.tostring(big, "RGB") != pygame.image.tostring(same, "RGB")
                self.assertEqual(differs, bool(patches), (k, t))
            title, page = s.frame(o.music_at + 1), o.credits.layer(0)
            box = page.get_bounding_rect()
            _, start, length, _ = next(p for p in o.parts if p[0] == "credit" and p[3] == (0, FADE_STEPS))
            full = s.frame(start + 1)
            m = pygame.mask.from_threshold(full, (0, 0, 0), (1, 1, 1, 255), title)
            m.invert()
            rects = m.get_bounding_rects()
            where = rects[0].unionall(rects[1:])
            self.assertLessEqual(abs(where.w - box.w * px), 2 * px, k)
            self.assertLessEqual(abs(where.h - box.h * px), 2 * px, k)
            self.assertAlmostEqual(where.centery, (box.y + box.h / 2) * k, delta=2 * px)

            def far(t):
                return sum(abs(a - b) for a, b in zip(
                    pygame.image.tostring(pygame.transform.smoothscale(s.frame(t), (64, 40)), "RGB"),
                    pygame.image.tostring(pygame.transform.smoothscale(title, (64, 40)), "RGB")))
            fade = [far(start - ms) for ms in (145, 110, 75, 40, 5)]
            self.assertEqual(fade, sorted(fade))
            self.assertGreater(far(start + 1), fade[0] * 3)
            gone = [far(start + length + ms) for ms in (5, 40, 75, 110, 145)]
            self.assertEqual(gone, sorted(gone, reverse=True))

    def test_credit_letters_in_the_title_colours(self):
        """Conspiracy's font has other colour numbers; over the title they are the floppy's."""
        from kgb.display import Display
        from kgb.title import Opening
        if not CSP:
            self.skipTest("needs the Conspiracy copy")
        o = Opening(CSP, Display(CSP))
        letters = o.credits.letters[0]
        self.assertTrue(letters)
        self.assertLessEqual(set(letters.values()), {254, 143, 177, 187, 209, 224, 242, 129})
        shadow = set(o.credits.pages[0]) - set(letters)        # the port's drop shadow
        self.assertTrue(shadow)
        self.assertTrue(all(o.credits.pages[0][s] != o.credits.title[s] or
                            o.credits.title[s] == 0 for s in list(shadow)[:200]))

    def test_cryo_logo(self):
        from kgb import hnm
        g = CSP or DSK or GAME
        if not g:
            self.skipTest("needs a game copy")
        shots = hnm.decode(g.read("LOGO.HNM"))
        self.assertEqual(len(shots), hnm.FIRST_STEPS + 37)
        first = {s[0] for s in shots[:hnm.FIRST_STEPS]}
        self.assertEqual(len(first), 1)                     # one picture, its colours cycling
        self.assertEqual(len({tuple(s[1]) for s in shots[:hnm.FIRST_STEPS]}), hnm.FIRST_STEPS)
        px = shots[0][0]
        self.assertEqual(px[0:160], px[320 - 1:160 - 1:-1])  # mirrored left-right
        self.assertEqual(px[0:320], px[199 * 320:200 * 320])  # and top-bottom
        self.assertNotEqual(shots[-1][0], shots[hnm.FIRST_STEPS][0])   # the logo is drawn in


@unittest.skipUnless(GAME, "needs the beta copy (kgb_beta)")
class EditionBeta(unittest.TestCase):
    def test_chapter_sentence(self):
        self.assertEqual(GAME.chapter_sentence(1), "Moscow, Wednesday August 14, 1991. KGB offices…")

    def test_three_chapters(self):
        self.assertEqual(GAME.chapter_numbers(), [1, 2, 3])

    def test_chapter1_starts_in_room_44(self):
        from kgb.engine import Engine
        self.assertEqual(Engine(GAME, 1).room.number, 44)


@unittest.skipUnless(DSK, "needs KGB on floppy disks")
class ManualQuestion(unittest.TestCase):
    """The floppy release asked for a number out of the manual; the port takes it as answered."""

    def test_chapter_1_starts(self):
        from kgb import engine as E, vm as V
        eng = E.Engine(DSK, 1)
        vm = eng.vm
        self.assertEqual((vm.room, vm.cur_byte(V.NEXT_CHAPTER)), (44, 1))
        self.assertFalse(any("not Rukov" in str(m) for m in eng.messages))
        vm.data[vm.cur + 0x43] = 255                     # as when Verto takes your picture
        eng.messages.clear()
        eng.go_through(106)
        self.assertEqual((vm.room, vm.cur_byte(V.NEXT_CHAPTER)), (45, 1))

    def test_only_there(self):
        from kgb import engine as E
        self.assertFalse(E.Engine(DSK, 2).vm.identified)
        for copy in filter(None, (CSP, GAME)):
            if copy.edition != DISK:
                self.assertFalse(E.Engine(copy, 1).vm.identified)


class ParkMeeting(unittest.TestCase):
    """Chapter 2, seen from the entrance of Ladoga Park: Romeo's contact comes first."""

    def test_the_contact_is_told_of_as_he_comes_and_as_he_leaves(self):
        from kgb import vm as V
        from kgb.engine import CONTACT, CONTACT_ARRIVES, CONTACT_COMES_OUT, Engine, PARK_BENCH, PARK_GATE
        for game in (GAME, DSK, CSP):
            if not game:
                continue
            for room in (PARK_GATE, PARK_BENCH):
                eng = Engine(game, 2, 1)
                eng.options["hints"] = False
                Conversations._arrive(self, eng, room)
                said = []

                def quiet():
                    while eng.messages:
                        said.append(str(eng.messages[0]))
                        eng._dismiss()

                for _ in range(200):
                    quiet()
                    if eng.vm.clock[:3] >= (1, 15, 12) or CONTACT_COMES_OUT in said:
                        break
                    choices = eng.choice_list()[1]
                    if choices and eng.vm.clock[:2] < (1, 14):       # the telephone: let it ring
                        eng.choose(choices[-1][0], choices[-1][2])
                        eng.enter(room)
                    else:
                        eng.vm.advance(minutes=1)
                        eng._settle()
                came = said.count(CONTACT_ARRIVES)
                self.assertEqual(came, 1 if room == PARK_GATE else 0, (room, said[-4:]))
                if room == PARK_GATE:
                    romeo = [i for i, x in enumerate(said) if x.startswith("Romeo strolls into the park")]
                    self.assertTrue(romeo and said.index(CONTACT_ARRIVES) < romeo[0])
                    self.assertIn(CONTACT_COMES_OUT, said)


class NightOnDeck(unittest.TestCase):
    """Chapter 3's second night, in every copy at hand."""

    def scenes(self, room):
        """(engine) per copy: at night in `room`, the crew on both decks, no event waiting."""
        from kgb import vm as V
        from kgb.engine import Engine
        for game in (GAME, DSK, CSP):
            if not game:
                continue
            eng = Engine(game, 3, 1)
            eng.options["hints"] = False
            Conversations._arrive(self, eng, room)
            vm = eng.vm
            for *_, event in vm.scheduled():
                vm.schedule(0, 0, 0, event)
            vm.data[vm.cur + V.DAY:vm.cur + V.DAY + 4] = bytes((5, 0, 30, 0))
            for who in (1, 2, 3, 4):
                vm.move(who, 8)
            for who in (7, 8, 9, 10):
                vm.move(who, 9)
            self.quiet(eng)
            yield eng, vm

    def quiet(self, eng):
        eng._observe()
        eng.messages.clear()
        eng.tail_effects.clear()
        eng._effects.clear()

    def fire(self, vm, event):
        day, hour, minute = vm.clock[:3]
        vm.schedule(day, hour, minute, event)
        vm.fire_events()

    def test_no_match_burns_on_the_night_decks(self):
        for eng, vm in self.scenes(8):
            vm.data[vm.cur + 0x48] = 1                # the script's own flag, set at nightfall
            self.assertIsNone(eng.match_light())

    def test_wallace_comes_over_the_rail_and_the_cases_go_down_the_stairs(self):
        from kgb.engine import ON_DECK
        for room, event, wallace, men in ((8, 36, 5, (1, 4)), (9, 37, 11, (7, 10))):
            for eng, vm in self.scenes(room):
                vm.data[vm.cur + 0x40] = 33 if room == 8 else 40       # hidden, as one is there
                self.fire(vm, event)
                moves = [(x.kind, x.who, x.door) for m in eng.messages for x in m.effects]
                self.assertIn(("in", wallace, ON_DECK[room, wallace]), moves)
                for who in men:
                    self.assertIn(("out", who, ON_DECK[room, who]), moves)
                    self.assertIn(("in", who, ON_DECK[room, who]), moves)

    def test_savinkov_is_there_when_he_finds_you(self):
        from kgb import vm as V
        for room in (6, 8):
            for eng, vm in self.scenes(room):
                vm.data[vm.record(1, 1) + V.CHR_ROOM] = 5              # Obukov, put in the radio room
                self.quiet(eng)
                self.fire(vm, 21)
                found = [m for m in eng.messages if str(m).startswith("Savinkov, looking determined")]
                self.assertTrue(found)
                here, people = found[0].scene[:2]
                self.assertEqual(here, room)
                self.assertTrue({3, 9} & set(people))

    def test_waiting_with_the_cases_lets_the_hours_pass(self):
        from kgb import vm as V
        from kgb.engine import LONG_WAIT
        for taken in (True, False):
            for eng, vm in self.scenes(8):
                for who in (1, 3, 4):
                    vm.move(who, 5)
                vm.schedule(5, 4, 0, 41)
                for case in (vm.record(3, 16), vm.record(3, 18)):      # where the boarding leaves them
                    vm.data[case + V.ITEM_OWNER], vm.data[case + V.ITEM_ROOM] = 0, 5
                if taken:
                    vm.data[case + V.ITEM_OWNER], vm.data[case + V.ITEM_ROOM] = V.CARRIED, 0
                self.quiet(eng)
                eng.pass_time(5)
                said = [str(m) for m in eng.messages]
                self.assertEqual(any(x.startswith(LONG_WAIT) for x in said), taken)
                self.assertEqual(vm.clock[1], 4 if taken else 0)
                self.assertEqual(any("it is now 4am" in x for x in said), taken)

    def test_waiting_after_the_cargo_says_what_there_is_to_do(self):
        from kgb import vm as V
        from kgb.engine import CABIN_TALK, HIDE_FIRST, LISTEN_BELOW, LONG_WAIT
        for heard, hidden in ((False, False), (False, True), (True, False), (True, True)):
            for eng, vm in self.scenes(8):
                for who in (1, 3, 4):
                    vm.move(who, 5)
                vm.schedule(5, 4, 0, 41)
                for case in (vm.record(3, 16), vm.record(3, 18)):
                    vm.data[case + V.ITEM_OWNER], vm.data[case + V.ITEM_ROOM] = 0, 5
                vm.data[vm.h[13] + CABIN_TALK] = 1 if heard else 0            # said, but in another room
                vm.data[vm.cur + 0x40] = 33 if hidden else 0
                for line in ([] if heard else [LISTEN_BELOW]) + ([] if hidden else [HIDE_FIRST]):
                    self.quiet(eng)
                    eng.pass_time(5)
                    self.assertEqual([str(m) for m in eng.messages], [line])
                    self.assertEqual(tuple(vm.clock[:3]), (5, 0, 30))
                self.quiet(eng)
                eng.pass_time(5)
                said = [str(m) for m in eng.messages]
                self.assertEqual(any(x.startswith(LONG_WAIT) for x in said), hidden)
                self.assertEqual(vm.clock[1], 4 if hidden else 0)

class FourthCollaborator(unittest.TestCase):
    """Chapter 4: the opening says where to look, and nobody misses Agabekov outside Department 7."""

    def games(self):
        from kgb.engine import Engine
        for edition in (CONSPIRACY, DISK, BETA):
            game = find_game(edition)
            if game and 4 in game.chapter_numbers():
                yield Engine(game, 4)

    def street_door(self, eng, room, to):
        return next(z.link for z in eng.room.zones if z.link is not None and
                    eng.state.through(z.link, room) == to)

    def test_the_opening_recalls_the_fourth_collaborator(self):
        from kgb.engine import QUAY_PLAN
        for eng in self.games():
            self.assertEqual([str(m) for m in eng.messages], [QUAY_PLAN])
            self.assertEqual(eng.messages[0].effects[0].kind, "intro")

    def test_leaving_department_7_early_agabekov_drives_off_first(self):
        from kgb.engine import GARAGE_WATCHED, LEAVE
        for inside in (False, True):
            for hour, minute in ((8, 20), (8, 59), (9, 14)):
                for eng in self.games():
                    vm = eng.vm
                    eng.messages.clear()
                    eng.enter(31 if inside else 30)
                    vm.data[vm.cur + 53:vm.cur + 57] = bytes((5, hour, minute, 0))
                    eng.messages.clear()
                    eng.go_through(self.street_door(eng, 31, 30) if inside else self.street_door(eng, 30, LEAVE))
                    said = [str(m) for m in eng.messages]
                    self.assertTrue(any("Agabekov at the wheel" in x for x in said), said)
                    self.assertEqual(GARAGE_WATCHED in said, minute != 14)
                    self.assertEqual((vm.room, tuple(vm.clock[:3])), (30, (5, 9, 15)))
                    eng.messages.clear()
                    eng.go_through(self.street_door(eng, 30, LEAVE))     # now the cab is offered
                    self.assertIn("You hail a cab.", [t for _, t, _ in eng.choice_list()[1]])

    def test_the_manageress_minds_her_letter_opener(self):
        """Chapter 4: while she is about she takes it back, as she does the sword; with her gone
        it is yours."""
        import kgb.engine as E
        import kgb.vm as V
        for where, taken in ((25, False), (26, False), (24, False), (0, True)):
            for eng in self.games():
                vm = eng.vm
                eng.enter(26)
                eng.messages.clear()
                vm.data[vm.record(1, E.MANAGERESS) + V.CHR_ROOM] = where
                eng.do(V.INSPECT, V.LINK, E.HER_DESK)
                eng.messages.clear()
                self.assertIsNotNone(eng.found)
                eng._take_found(E.LETTER_OPENER, (0, 0, 9, 9))
                self.assertEqual(vm.field(3, E.LETTER_OPENER, V.ITEM_OWNER) == V.CARRIED, taken)
                self.assertEqual(E.OPENER_HERS in eng.messages, not taken)
                if not taken:
                    self.assertEqual([m.speaker for m in eng.messages], [0, E.MANAGERESS])
                    self.assertEqual(vm.field(3, E.LETTER_OPENER, V.ITEM_LINK), E.HER_DESK)

    def test_vovlov_clutches_his_chest_before_he_dies(self):
        """Redrawn: from the shot to his last word he is the wounded picture, then the dead one;
        he dissolves into each. The other looks keep the original's pictures."""
        import struct
        import kgb.engine as E
        import kgb.vm as V
        for look in ("redrawn", "enhanced", "classic"):
            for armed in (False, True):
                for eng in self.games():
                    with self.subTest(game=eng.game.root, look=look, armed=armed):
                        eng.options["graphics"] = look
                        vm = eng.vm
                        eng.enter(27)
                        him = vm.record(1, E.VOVLOV)
                        vm.data[him + V.CHR_ROOM] = 27
                        struct.pack_into("<H", vm.data, him + V.CHR_SPRITE, 933 if armed else 932)
                        vm.data[vm.record(3, E.PISTOL) + V.ITEM_OWNER] = V.CARRIED
                        vm.mark_said(0xC000 | E.VOVLOV_DOWN)
                        if armed:
                            vm.mark_said(0xC000 | E.VOVLOV_ARMED)
                        eng._observe()
                        eng.messages, eng._effects, eng.tail_effects = [], [], []
                        eng.held = E.PISTOL
                        eng.do(V.USE_ON, V.CHR, E.VOVLOV)
                        shown = [m.scene[1].get(E.VOVLOV) for m in eng.messages]
                        dies = next(i for i, m in enumerate(eng.messages) if "Vovlov dies" in m)
                        self.assertGreaterEqual(dies, 2)
                        if look == "redrawn":
                            self.assertEqual(set(shown[:dies]), {E.VOVLOV_WOUNDED})
                            self.assertEqual(set(shown[dies:]), {932})
                            for i in (0, dies):
                                self.assertIn("swap", [e.kind for e in eng.messages[i].effects])
                        else:
                            self.assertNotIn(E.VOVLOV_WOUNDED, shown)
                        self.assertIsNone(eng._dying)
                        self.assertEqual(eng.live_scene()[1].get(E.VOVLOV), 932)

    def test_the_pistol_is_not_offered_to_vovlov(self):
        """The end: with him down, the pointer's own verb shoots him; before, it is a gift."""
        import kgb.engine as E
        import kgb.vm as V
        for down in (False, True):
            for eng in self.games():
                vm = eng.vm
                eng.enter(27)
                eng.messages.clear()
                vm.data[vm.record(1, E.VOVLOV) + V.CHR_ROOM] = 27
                vm.data[vm.record(3, E.PISTOL) + V.ITEM_OWNER] = V.CARRIED
                if down:
                    vm.mark_said(0xC000 | E.VOVLOV_DOWN)
                eng.held = E.PISTOL
                verb = eng.default_verb((V.CHR, E.VOVLOV))
                self.assertEqual(verb, V.USE_ON if down else V.GIVE)
                eng.do(V.GIVE, V.CHR, E.VOVLOV)
                self.assertEqual(any("fatal wound" in str(m) for m in eng.messages), down)

    def test_the_end_goes_on_to_the_credits(self):
        """Shot before he has his own gun back, Vovlov has none to drop; then the credits are due
        once, and the chapter's last choices stay."""
        import kgb.engine as E
        import kgb.vm as V
        for armed in (False, True):
            for eng in self.games():
                vm = eng.vm
                eng.enter(27)
                eng.messages.clear()
                vm.data[vm.record(1, E.VOVLOV) + V.CHR_ROOM] = 27
                vm.data[vm.record(3, E.PISTOL) + V.ITEM_OWNER] = V.CARRIED
                vm.mark_said(0xC000 | E.VOVLOV_DOWN)
                if armed:
                    vm.mark_said(0xC000 | E.VOVLOV_ARMED)
                eng.held = E.PISTOL
                eng.do(V.USE_ON, V.CHR, E.VOVLOV)
                said = " ".join(str(m) for m in eng.messages)
                self.assertIn("clutches at the fatal wound", said)
                self.assertEqual("drops his gun" in said, armed)
                self.assertFalse(eng.ending)
                for _ in range(60):
                    if eng.messages:
                        eng._dismiss()
                        eng._next_chapter()
                self.assertTrue(eng.ending)
                eng.ending = False
                eng._next_chapter()
                self.assertFalse(eng.ending)
                self.assertEqual((eng.chapter, vm.room), (4, 27))
                self.assertTrue(eng.choice_list()[1])

    def test_the_letter_opener_in_the_statue(self):
        """It says what is still missing; then the painting slides aside."""
        from kgb import engine as E, vm as V
        for copy in (CSP, DSK):
            if not copy:
                continue
            eng = E.Engine(copy, 4)
            vm = eng.vm
            for who in (22, 23):                             # the two women have gone
                vm.data[vm.record(1, who) + V.CHR_ROOM] = 0
            eng.enter(26)
            r = vm.record(3, E.LETTER_OPENER)
            vm.data[r + V.ITEM_LINK], vm.data[r + V.ITEM_OWNER] = 0, V.CARRIED

            def use():
                eng.messages.clear()
                eng.held = E.LETTER_OPENER
                eng.do(V.USE_ON, V.LINK, E.STATUE)
                return " ".join(str(m) for m in eng.messages)
            self.assertIn("only one wound", use())
            vm.take(E.SWORD, E.STATUE)
            self.assertIn(E.SWORD, vm.inventory())
            self.assertIn("lamps", use())
            eng.enter(25)
            eng.do(V.USE, V.LINK, E.PAINTING_LAMPS)
            eng.enter(26)
            self.assertIn("plunges into the martyr", use())
            self.assertEqual(vm.characters_in(26)[36], 780)

    def test_greenberg_goes_on_answering(self):
        """His questions stay open until they run out."""
        from kgb import vm as V
        from kgb.engine import Engine
        eng = Engine(CSP, 4)
        eng.enter(eng.vm.field(1, 40, V.CHR_ROOM))
        eng.messages.clear()
        eng.do(V.TALK, V.CHR, 40)
        asked = 0
        while eng.choice_list()[1]:
            entry, _, kids = eng.choice_list()[1][0]
            eng.choose(entry, kids)
            asked += not kids
            eng.messages.clear()
        self.assertEqual(asked, 9)

    def test_the_dead_father_speaks_in_the_cabinet(self):
        """On the CD a film stood there: his words are said instead, once, and before Rukov steps back."""
        for eng in self.games():
            eng.vm.move(5, 0)                         # (Tsibulenko keeps you from his equipment)
            for visit in (1, 2):
                eng.enter(29)
                eng.messages.clear()
                eng.go_through(self.street_door(eng, 29, 32))
                said = [str(m) for m in eng.messages]
                father = [i for i, x in enumerate(said) if x.startswith("Maks, my son.")]
                over = [i for i, x in enumerate(said) if "vision of your dead father" in x]
                self.assertEqual((len(father), len(over)), (1, 1) if visit == 1 else (0, 0), said)
                if visit == 1:
                    self.assertTrue(said[0].startswith("You close the door"), said)
                    self.assertLess(father[0], over[0])
                    self.assertTrue(any("bathed in Heaven's light" in x for x in said), said)
                self.assertEqual(eng.vm.room, 29)

    def test_the_voice_in_the_green_room_always_returns(self):
        from kgb import vm as V
        for reply in ("Call Litvinov!", "Department P, KGB."):
            for eng in self.games():
                vm = eng.vm
                eng.enter(19)
                vm.data[vm.cur + 53:vm.cur + 57] = bytes((5, 8, 20, 0))
                self.assertEqual(vm.field(1, 5, V.CHR_ROOM), 29)
                eng.go_through(self.street_door(eng, 19, 7))
                eng.pass_time(1)
                pick = lambda part: next((p, kids) for p, t, kids in eng.choice_list()[1] if part in t)
                for part in ("Who the hell are you?", "If anyone's psychotic"):
                    eng.choose(*pick(part))
                eng.pass_time(2)
                for _ in range(2):                                  # and again after the second time
                    eng.messages.clear()
                    eng.choose(*pick(reply))
                    self.assertIn(10, [e[3] for e in vm.scheduled()])
                    eng.messages.clear()
                    eng.pass_time(2)
                    self.assertTrue(any("Are you ready now?" in str(m) for m in eng.messages))
                vm.reset_choices()                                  # a game saved in that silence
                vm.schedule(0, 10)
                eng.messages.clear()
                eng.pass_time(2)
                self.assertTrue(any("Are you ready now?" in str(m) for m in eng.messages))


if __name__ == "__main__":
    unittest.main()

