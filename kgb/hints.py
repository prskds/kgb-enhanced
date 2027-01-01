"""Hints: the port's own help for a player who is stuck (the H key, or "Ask for a hint" in the
settings menu), shown as red narration. They are not the original's: the texts are written for
the port, and the same table serves all three releases (Conspiracy, the floppy disks, the beta).

Every hint is one entry in HINTS below: to add one, add an entry; to remove one, delete it.
`py -3 -m kgb hints` lists them. An entry is a goal that is open while its test holds:

    id       a short name
    chapter  the chapter it belongs to
    about    the topic, as the list of topics names it ("the meat shop")
    kind     "now"   something that can't wait: given alone, before everything else
             "goal"  (the default) a step of the story still to do
             "last"  given only when nothing else is open, so that there is always an answer
    rooms    the rooms where it can be given (None: anywhere in the chapter)
    when     a test on the game as it stands (a View, below)
    texts    one to three texts, a nudge first and then plainer: asking again for the same
             hint gives the next one (the last one repeats)
    here     [(rooms, texts)]: other texts while the player is in those rooms. So `texts` can
             say where to go, and `here` what to do on arriving
    clock    a function of the View: a sentence about the time added to every text, or ""
    more     a function of the View: a sentence added from the second text on, or ""
    needs    (kind, number, name) the hint relies on, "room", "item" or "chr", with the name
             as the game spells it (without "the"): the hint is left out of a copy where that
             number has another name
    note     what the hint is about, and where a release differs (for the list)

When several goals are open the player picks one from a list of topics (Hints.topics), those to
do in this very room first; a small reminder so never hides the answer that was wanted. Every
room, item, character, flag, phrase number and time used here was checked in the chapter scripts
of all three releases (they agree unless the note says otherwise)."""
from . import vm as V
from .warnings import (_alarm_off, _cocaine_found, _distraction_ready, _has_bedroom_dollars,
                       _sytenko_done)

NOTHING = ("Nothing comes to mind right now. Look around, talk to people, and look closely at "
           "what you carry.")
TOPICS = 6                                          # the most topics offered at once


class View:
    """The script's state, read for the hint tests."""

    def __init__(self, vm):
        self.vm = vm

    @property
    def room(self):
        return self.vm.room

    def owner(self, i):
        return self.vm.field(3, i, V.ITEM_OWNER)

    def has(self, i):
        """The player carries item i."""
        return self.owner(i) == V.CARRIED

    def at(self, i, room, link=None):
        """Item i lies in `room` (in container `link`, if given), held by nobody."""
        return (not self.owner(i) and self.vm.field(3, i, V.ITEM_ROOM) == room
                and (link is None or self.vm.field(3, i, V.ITEM_LINK) == link))

    def item_word(self, i):
        """Item i's counter (money held, films left; the recorder: nonzero while it has no
        batteries)."""
        return self.vm.field(3, i, 14, True)

    def broken(self, i):
        """Item i is destroyed or broken (its bit 2)."""
        return bool(self.vm.field(3, i, 0) & 0x20)

    def chr_room(self, c):
        return self.vm.field(1, c, V.CHR_ROOM)

    def whereabouts(self, c):
        """The room c is in, also when it has been put into something there, like a closet (its
        room is 0 then, byte 5 the thing that holds it)."""
        inside = self.vm.field(1, c, 5)
        return self.chr_room(c) or (self.vm.field(4, inside, V.LINK_A) if inside else 0)

    def state(self, c):
        """How character c is: 0 up, 1 knocked out, 2 dead, 3 drugged or drunk (nib 2)."""
        return self.vm.field(1, c, 1) >> 4

    def came(self, c):
        """Character c has made their entrance (bit 2, where the script keeps it)."""
        return bool(self.vm.field(1, c, 0) & 0x20)

    def visited(self, room):
        """The player has been in `room` (room bit 0, set when a room is loaded)."""
        return bool(self.vm.field(2, room, 0) & 0x80)

    def in_talk(self):
        """A conversation is going on: replies are on offer (flag 0x40; not a script's choices)."""
        return any(self.vm.data[entry + 1] & 0x40 for entry, _, _, _ in self.vm.choices())

    def locked(self, link):
        """Link bit 5: a locked door or drawer."""
        return bool(self.vm.field(4, link, 0) & 0x04)

    def on(self, link):
        """Link bit 4: a lamp or a switch that is on."""
        return bool(self.vm.field(4, link, 0) & 0x08)

    def seen(self, link):
        """Link bit 7: looked at, or into, by the player."""
        return bool(self.vm.field(4, link, 0) & 0x01)

    def bit(self, byte, n):
        """cur.bit[byte].n of the listings."""
        return bool(self.vm.cur_byte(byte) & (0x80 >> n))

    def nib(self, byte, hi=True):
        """cur.nib[byte].hi / .lo of the listings."""
        b = self.vm.cur_byte(byte)
        return b >> 4 if hi else b & 0xF

    def byte(self, off):
        return self.vm.cur_byte(off)

    def word(self, off):
        """cur.w[off] of the listings."""
        return self.vm.cur_byte(off) | self.vm.cur_byte(off + 1) << 8

    def said(self, *phrases):
        """One of the phrases has been said at least once in this chapter (flag[n])."""
        return any(self.vm.said(p) for p in phrases)

    @property
    def hour(self):
        return self.vm.cur_byte(V.HOUR)

    @property
    def now(self):
        return moment(*self.vm.clock[:3])

    def before(self, day, hour, minute=0):
        return self.now < moment(day, hour, minute)


def moment(day, hour, minute=0):
    """A moment of the story, in minutes."""
    return (day * 24 + hour) * 60 + minute


def until(day, hour, minute, early, late="", near=30):
    """A `clock`: `early` while there is plenty of time, `late` in the last `near` minutes."""
    def clock(s):
        left = moment(day, hour, minute) - s.now
        return early if left > near else late if left >= 0 else ""
    return clock


# Chapter 1 -------------------------------------------------------------------------------
DEPT_P = (42, 43, 44, 45, 47)                       # Department P's rooms
VANYA = (37, 38, 39, 40, 41)                        # Uncle Vanya's apartment
GOLITSIN = (48, 49)                                 # 17 Red October Street, outside and in
STREETS = tuple(range(1, 13))                       # Kursk Street and the streets round it

ID_CARD, MATCHES, BATTERIES, RECORDER, BUG, CASSETTE, SMALL_KEY = 34, 28, 25, 29, 30, 31, 32
BOX_OF_MATCHES, CLIPBOARD, LOCK_PICK, CAMERA, VIDEOS = 52, 36, 7, 51, 43
WHITE_PAPER, BLUE_PAPER, ROOM_BUG, COCAINE = 40, 44, 48, 6
SISTER, MILITIAMAN, VOVLOV, LYONKA, VERTO = 1, 36, 30, 12, 58
DRAWER = 144                                        # Golitsin's desk drawer (locked: bit 5)
PHASE = 0x32                                        # 1 at the start, 2 once at Golitsin's office
ABOUT_NEIGHBOURS = 2650                              # Ryumin asked about his neighbours
CARCASSES = 162                                      # in the meat shop's cold room
CHEVCHENKOVA = 51                                    # the old woman of apartment 8
MICKEY, RITA = 59, 60                                # in the gang's cell
DOOR_7 = 57                                         # the door of apartment 7
ASKED_TAPE, ASKED_BUG = 0x5B, 0x5A                  # Vovlov has asked for the tape / the bug
TAPE_PLAYED = 490                                   # "On the micro-cassette, a man's voice speaks:"


def _office_searched(s):
    """Nothing useful is left in Golitsin's office."""
    return not any(s.at(i, 49) for i in (MATCHES, BOX_OF_MATCHES, BATTERIES, RECORDER))


def _shown_out_of_7(s):
    """The women have shown you out: their door is locked again."""
    return s.visited(26) and s.locked(DOOR_7) and s.room != 26


def _ryumin_named(s):
    return s.bit(0x3, 3) or s.bit(0x1, 4)


def _briefed(s):
    return s.bit(0x0, 4)                            # Vovlov has given you the case


def _kursk(s):
    return s.bit(0x1, 0)                            # Galushkin's assignment: Kursk Street


def _on_kursk(s):
    return _kursk(s) and any(s.visited(r) for r in STREETS)


def _photos_read(s):
    """Both photos of the gang's papers inspected (nib 0x13 white, nib 0xe blue)."""
    return s.nib(0x13) and s.nib(0x0E)


def _papers_back(s):
    return s.at(WHITE_PAPER, 29) and s.owner(BLUE_PAPER) == VERTO


def _free(s):
    return bool(s.nib(0x10, False))                 # Rita opened the door: out of the gang's cell


def _with_mickey(s):
    """In the cell with Mickey, Rita gone: what you need to get out is decided by now."""
    return s.chr_room(MICKEY) == 32 and s.chr_room(RITA) != 32 and not _free(s) and not s.in_talk()


def _report_clock(s):
    return ("He expects you at 6 p.m." if s.hour < 18 else
            "He has been waiting since 6 p.m.: hurry.")


CLUB_CLOSES = until(1, 23, 0, "The club closes at 11 p.m.", "The club closes at 11 p.m.: hurry.")
BY_MIDNIGHT = until(2, 0, 0, "Be done with this by midnight.", "Midnight is close: hurry.", 45)

# Chapter 2 -------------------------------------------------------------------------------
PARK = (20, 21)                                     # Ladoga Park
HOTEL = (1, 2, 3, 6, 8, 9)                          # Hotel Gostinitsa, inside
NEAR_HOTEL = (10, 11, 12)                           # the streets round it: watched
WALLACE = 45
BODY, SAVINKOV, CHAPKIN, CUT_THROAT, BIN = 4, 3, 15, 14, 185        # the corpse; Agabekov's wastepaper bin
CODE_SEEN = 382                                     # the keypad code, seen through the camera
HAVE_NAMES = (2695, 2702, 2759, 2763)               # Yakuchev's full name, overheard
HAVE_PLAN = 2736                                    # Viktor Matsnev, the crack, tomorrow
TOGETHER = 743                                      # Agabekov seen with the man you followed
CALLED = 2774                                       # the code number called: "Good work, Rukov."
BOOTH_CALLED = 900                                  # the dead man's partner called in the booth
TAKEN_IN = 960                                      # he walks in, and Savinkov knocks him out
GREENBERG_DONE = 1629                               # he proposes to meet again tomorrow
SATISFIED = 814                                     # Cut-throat has had all his answers
MIRROR = 1731                                       # the mirror of room 416 smashed


def _met(s):
    """The evening's talk with Cut-throat is over (bit 5: he has said his word; he stays until
    you have answered him or he has shot you)."""
    return (s.bit(0x1, 5) and not s.bit(0x1, 6)
            and (s.said(SATISFIED) or s.chr_room(CUT_THROAT) != 12))


def _missed_cut_throat(s):
    return s.bit(0x1, 6)


def _unknown(s):
    """What Cut-throat will ask about and the player can't answer yet: without the facts, the
    right replies are not even offered, and he shoots."""
    out = []
    if not s.seen(BIN):
        out.append("what lies in Agabekov's wastepaper bin")
    if not s.said(*HAVE_NAMES):
        out.append("who links the gang to Moscow")
    if not s.said(HAVE_PLAN):
        out.append("who takes the tapes out, and for what")
    if not s.said(TOGETHER):
        out.append("who from Department 7 meets the gang")
    return out


def _still_unknown(s):
    out = _unknown(s)
    if not out:
        return "You know everything he will ask."
    return "What you still don't know: " + "; ".join(out) + "."


def _body(s):
    """Where the corpse is, 0 once the canal has it (its record still names the closet then)."""
    return 0 if s.word(0xCE) else s.whereabouts(BODY)


def _dollars(s):
    """How many American dollars the player has."""
    return s.vm.field(3, 2, 14, True) if s.has(2) else 0


def _hitman_done(s):
    return bool(s.word(0xBC) or s.word(0xBE))       # questioned: the body is now yours to lose


def _night(s):
    return bool(s.word(0x6C))                       # Savinkov has sent you to the other hotel


PARK_AT_3 = until(1, 15, 0, "Whatever you do, be in Ladoga Park by 3 p.m.",
                  "It's nearly 3 p.m.: be in Ladoga Park by then, whatever else is undone.", 40)
ALLEY_AT_7 = until(1, 19, 0, "Be in the alley behind your hotel at 7 p.m.",
                   "It's nearly 7 p.m.: go to the alley behind your hotel.", 25)

# Chapter 3 -------------------------------------------------------------------------------
BOAT = (4, 5, 6, 7, 8, 9)
DECKS = (8, 9)
RUM, BELT, MECHANIC = 4, 6, 4
TALK_HEARD = (2621, 2622)                           # Wallace and the others, in the rest room
NEAR_PORT, IN_PORT = 2638, 2640

# Chapter 4 -------------------------------------------------------------------------------
INSTITUTE = (7, 14, 15, 16, 17, 18, 19, 29)
GALLERY = (24, 25, 26)
TSIBULENKO, PATIENT, GREENBERG, LAB_DOOR = 5, 12, 40, 86
GOLVBEV, CLUE, VISION, ADDRESS, MOTHERLAND = 965, 756, 920, 1053, 1110
WOMEN_GONE, LAMPS = 81, 152
SWORD, LETTER_OPENER, PISTOL = 7, 9, 10


def _locked_in(s):
    """Tsibulenko sits in the green room and its door is locked."""
    return s.chr_room(TSIBULENKO) == 7 and s.locked(LAB_DOOR)


INSTITUTE_SHUTS = until(5, 11, 30, "You have until about 11:30 a.m. in here.",
                        "The guards grow suspicious towards noon: hurry.", 40)


HINTS = [
    # -- Department P and Golitsin's office (day 1, afternoon) --
    dict(id="c1-give-tape", chapter=1, kind="now", about="Vovlov and the tape",
         when=lambda s: s.byte(ASKED_TAPE) and s.owner(CASSETTE) != VOVLOV and not _kursk(s),
         needs=[("room", 43, "Vovlov's office"), ("item", CASSETTE, "micro-cassette")],
         texts=["Vovlov wants that tape, and you have given him an excuse instead.",
                "Fetch the micro-cassette from where you left it and go back to Vovlov's office "
                "with it."],
         clock=lambda s: "You have five minutes.",
         note="You told Vovlov that the tape is in your office (cur[0x5b], event 11): he waits five "
              "minutes. Whoever comes in with it hands it over at once."),
    dict(id="c1-give-bug", chapter=1, kind="now", about="Vovlov and the bug",
         when=lambda s: s.byte(ASKED_BUG) and s.owner(BUG) != VOVLOV and not _kursk(s),
         needs=[("room", 43, "Vovlov's office"), ("item", BUG, "bug")],
         texts=["Vovlov wants to see that bug for himself.",
                "Fetch the bug from where you left it and go back to Vovlov's office with it."],
         clock=lambda s: "You have five minutes.",
         note="As for the tape, with the bug from Golitsin's phone (cur[0x5a], event 12)."),
    dict(id="c1-briefing", chapter=1, about="Vovlov's orders",
         when=lambda s: not _briefed(s),
         needs=[("room", 43, "Vovlov's office"), ("chr", VOVLOV, "Vovlov")],
         texts=["Your new boss, Major Vovlov, will want to see you. Don't keep him waiting.",
                "Go out into the corridor: Vovlov's office is one of its doors. "
                "Or let time pass with the hourglass until he sends for you."],
         note="Start of the game: Vovlov has not given you the case yet (flag cur.bit[0].4)."),
    dict(id="c1-to-golitsin", chapter=1, about="Golitsin's death",
         when=lambda s: (_briefed(s) and s.byte(PHASE) == 1
                         or s.byte(PHASE) == 2 and not s.visited(49) and s.room not in GOLITSIN
                         and not _kursk(s)),
         needs=[("room", 49, "Golitsin's office"), ("room", 45, "corridor")],
         texts=["Your case is Golitsin's death. Start where he worked.",
                "Leave Department P by the exit door in the corridor, the near right one, and "
                "choose Golitsin's office from the list of places."],
         clock=until(1, 18, 0, "Vovlov wants you back by 6 p.m.",
                     "It's nearly 6 p.m. and you haven't begun: go there now."),
         note="Briefed, not yet in Golitsin's office (phase 1, or gone again without having been in). Vovlov wants you back by 6 p.m."),
    dict(id="c1-show-id", chapter=1, about="the militiaman", rooms=(48,),
         when=lambda s: not s.nib(0x27),
         needs=[("room", 48, "17 red october street"), ("chr", MILITIAMAN, "militia man"),
                ("item", ID_CARD, "ID card")],
         texts=["The militiaman won't let just anyone through. Prove who you are.",
                "Open your inventory, take your ID card and use it on the militiaman."],
         note="Outside Golitsin's office before showing your ID (cur.nib[0x27].hi)."),
    dict(id="c1-sister", chapter=1, about="the woman", rooms=GOLITSIN,
         when=lambda s: s.chr_room(SISTER) in GOLITSIN and s.owner(CASSETTE) == SISTER,
         needs=[("room", 49, "Golitsin's office"), ("chr", SISTER, "woman"),
                ("item", CASSETTE, "micro-cassette")],
         texts=["Golitsin's sister came here for a reason. Be gentle with her.",
                "Say that you have a few questions, talk to her politely and ask why she has come.",
                "When you have asked why she came here this afternoon, thank her and tell her that "
                "she may leave. Only then does she hand you what her brother left her: a "
                "micro-cassette."],
         note="She arrives once you have been inside the office, and holds the micro-cassette."),
    dict(id="c1-search-desk", chapter=1, about="searching the office", rooms=(49,),
         when=lambda s: any(s.at(i, 49) for i in (MATCHES, BOX_OF_MATCHES, BATTERIES)),
         needs=[("room", 49, "Golitsin's office"), ("item", MATCHES, "matches"),
                ("item", BOX_OF_MATCHES, "box of matches"), ("item", BATTERIES, "set of batteries")],
         texts=["A dead man's office tells you a lot. Search it carefully.",
                "Take the matches and the box of matches from the desk, and the batteries from "
                "the transistor radio. Look in the raincoat too.",
                "Keep the matches and their box: you will need light later, on Kursk Street."],
         note="Golitsin's office, something useful still lying there. The matches are needed "
              "in a later part (see the golitsin-matches warning)."),
    dict(id="c1-drawer-key", chapter=1, about="the locked drawer", rooms=GOLITSIN,
         when=lambda s: (s.nib(0x27) and s.at(RECORDER, 49, DRAWER)
                         and s.owner(SMALL_KEY) == MILITIAMAN),
         needs=[("room", 49, "Golitsin's office"), ("item", RECORDER, "recorder"),
                ("item", SMALL_KEY, "small key"), ("chr", MILITIAMAN, "militia man")],
         texts=["The desk drawer is locked. Someone close by keeps the key.",
                "Try the desk drawer, so that you know it is locked. Then go out and ask the "
                "militiaman for its key."],
         here=[((48,), ["The militiaman looks after more than the door.",
                        "Ask him for the key to the desk drawer, then go back inside and use it. "
                        "If you can't ask for it, inspect the drawer first."])],
         note="The recorder is in the locked drawer; the militiaman holds the small key."),
    dict(id="c1-open-drawer", chapter=1, about="the locked drawer", rooms=GOLITSIN,
         when=lambda s: s.has(SMALL_KEY) and s.at(RECORDER, 49, DRAWER),
         needs=[("room", 49, "Golitsin's office"), ("item", RECORDER, "recorder"),
                ("item", SMALL_KEY, "small key")],
         texts=["You have the key. Now the drawer.",
                "Use the small key on the desk drawer, then take the recorder."],
         note="Small key in hand, the recorder still in the drawer."),
    dict(id="c1-wait-sister", chapter=1, about="Golitsin's family", rooms=GOLITSIN,
         when=lambda s: (not s.came(SISTER) and s.owner(CASSETTE) == SISTER
                         and _office_searched(s)),
         needs=[("room", 49, "Golitsin's office"), ("chr", SISTER, "woman")],
         texts=["Golitsin did not live for his work alone. Someone may come asking about him.",
                "When you have finished searching, go out and make for the street: his sister arrives "
                "at that very moment. She brings something worth having."],
         note="The sister has not come yet; she comes as you take the exit in front of the office."),
    dict(id="c1-play-tape", chapter=1, about="the micro-cassette",
         when=lambda s: s.has(CASSETTE) and not s.said(TAPE_PLAYED),
         needs=[("item", RECORDER, "recorder"), ("item", CASSETTE, "micro-cassette"),
                ("item", BATTERIES, "set of batteries")],
         texts=["A tape is of no use until you have heard it.",
                "You need a recorder with batteries: the recorder is in Golitsin's desk drawer, "
                "the batteries are in his radio. Use the batteries on the recorder, then the "
                "micro-cassette on it.",
                "Listen carefully and remember the names you hear."],
         note="The sister's tape not yet played (phrase 490)."),
    dict(id="c1-vanya-dollars", chapter=1, about="your bedroom", rooms=VANYA,
         when=lambda s: not _has_bedroom_dollars(s.vm),
         needs=[("room", 37, "living room"), ("room", 41, "bedroom")],
         texts=["While you're home, think about what you might need tonight.",
                "Your bedroom drawer holds 60 dollars. Take them: hard currency opens doors."],
         note="At Uncle Vanya's, the 60 dollars still in your bedroom (as the vanya-dollars "
              "warning)."),
    dict(id="c1-report", chapter=1, about="your report to Vovlov",
         when=lambda s: (s.byte(PHASE) == 2 and not _kursk(s) and s.owner(CASSETTE) != VOVLOV
                         and s.visited(49) and (s.room not in GOLITSIN or not s.before(1, 17, 45)
                                                or _office_searched(s) and s.has(CASSETTE))),
         needs=[("room", 43, "Vovlov's office"), ("chr", VOVLOV, "Vovlov"),
                ("item", CASSETTE, "micro-cassette")],
         texts=["Vovlov wants your report this evening, and he hates people who are late.",
                "When you are done at Golitsin's office, go back to Department P and see Vovlov "
                "in his office. Bring the micro-cassette Golitsin's sister has.",
                "Tell him about Golitsin's sister and what she gave you. The codename on the tape is "
                "\"Hollywood\"."],
         here=[((43,), ["Vovlov is listening. Leave nothing out.",
                        "Tell him that you have questioned Golitsin's sister, and what she gave you. "
                        "When he wants it, say \"Yes, sir\".",
                        "The codename on the tape is \"Hollywood\"."])],
         clock=_report_clock,
         note="After Golitsin's office (phase 2), the cassette not yet given to Vovlov."),
    dict(id="c1-codename", chapter=1, kind="now", about="Vovlov's questions", rooms=(43,),
         when=lambda s: s.owner(CASSETTE) == VOVLOV and not _kursk(s) and s.in_talk(),
         needs=[("room", 43, "Vovlov's office"), ("item", CASSETTE, "micro-cassette")],
         texts=["Vovlov doesn't like to hear that you do your own thinking, and even less that you "
                "don't.",
                "Admit that you have listened to the tape. The codename on it is \"Hollywood\"."],
         note="Vovlov has the tape and asks whether you heard it, then for the codename."),
    dict(id="c1-galushkin", chapter=1, about="Colonel Galushkin",
         when=lambda s: s.owner(CASSETTE) == VOVLOV and not _kursk(s),
         needs=[("room", 42, "Galushkin's office"), ("chr", 57, "colonel Galushkin")],
         texts=["Your report is in, but someone else at Department P has plans for you.",
                "Talk to Colonel Galushkin: he gives you your next assignment."],
         note="Vovlov has the tape; Galushkin's assignment (cur.bit[1].0) not given yet."),
    dict(id="c1-return-key", chapter=1, about="the small key", rooms=GOLITSIN,
         when=lambda s: s.has(SMALL_KEY) and not s.at(RECORDER, 49, DRAWER),
         needs=[("item", SMALL_KEY, "small key"), ("chr", MILITIAMAN, "militia man")],
         texts=["You still have something that isn't yours.",
                "Give the small key back to the militiaman. He won't let you go with it."],
         note="The militiaman asks for the drawer key when you take the exit."),

    # -- Kursk Street (the evening and the night) --
    dict(id="c1-to-kursk", chapter=1, about="your assignment",
         when=lambda s: _kursk(s) and not _on_kursk(s),
         needs=[("room", 1, "Kursk street")],
         texts=["Your new assignment is on Kursk Street, out of uniform.",
                "Leave Department P by the exit door in the corridor and choose Kursk Street "
                "from the list."],
         note="Galushkin's assignment given, Kursk Street not visited yet."),
    dict(id="c1-dollars", chapter=1, about="money",
         when=lambda s: (_kursk(s) and not _has_bedroom_dollars(s.vm) and not s.visited(35)
                         and s.room not in VANYA),
         needs=[("room", 41, "bedroom")],
         texts=["On Kursk Street, rubles won't get you far.",
                "Go home to Uncle Vanya's: the drawer in your bedroom holds 60 dollars. The club "
                "wants to see some of them."],
         note="On the Kursk Street assignment, the 60 dollars still at home."),
    dict(id="c1-clipboard", chapter=1, about="getting people to talk",
         when=lambda s: _on_kursk(s) and s.at(CLIPBOARD, 34) and not s.visited(35),
         needs=[("room", 34, "office"), ("item", CLIPBOARD, "clipboard"),
                ("item", BOX_OF_MATCHES, "box of matches"), ("room", 13, "beer bar")],
         texts=["People open their doors to someone with an official reason to knock.",
                "The building of the beer bar has another way in, from the side street. Upstairs "
                "is an office nobody watches.",
                "In the dark, use the matches on the box of matches. The left cupboard holds a "
                "clipboard: with it, you are taking an opinion poll."],
         here=[((34,), ["You need an official reason to knock on doors. This office has one.",
                        "Use the matches on the box of matches if it's dark, and take the "
                        "clipboard from the left cupboard."])],
         note="On Kursk Street, the clipboard still in the bar's upstairs office."),
    dict(id="c1-poll-7", chapter=1, about="the neighbours",
         when=lambda s: (_on_kursk(s) and not s.visited(35) and not s.bit(0x3, 6)
                         and not _shown_out_of_7(s) and not s.visited(27) and not s.visited(18)
                         and (s.visited(26) or not s.at(CLIPBOARD, 34))),
         needs=[("room", 22, "corridor"), ("room", 24, "landing"), ("room", 26, "apartment")],
         texts=["The apartment building is full of neighbours who notice things.",
                "Its double doors are on the back street. Read the brass plate in the hall, then go "
                "upstairs and knock at apartment 7 with your opinion poll.",
                "Say that it is about the opposite sex. Once inside, be honest: it isn't really a "
                "poll, you are hunting murderers, and you need their help."],
         here=[((26,), ["A poll gets you in. It doesn't get you answers.",
                        "Tell the young woman that you are investigating a criminal organization in "
                        "this building.",
                        "After that, admit that it isn't really an opinion poll: you are on the "
                        "trail of murderers, and you need her help. Then she gives you a name."]),
               ((22,), ["Names and numbers: the plate on the wall has them all.",
                        "Go upstairs and knock at apartment 7: you're taking an opinion poll on "
                        "the opposite sex."]),
               ((24,), ["Four doors, and behind each a different temper.",
                        "Knock at apartment 7: you're taking an opinion poll on the opposite "
                        "sex."])],
         clock=CLUB_CLOSES,
         note="On Kursk Street with the clipboard; apartment 7 has not named Belussov yet "
              "(cur.bit[3].6)."),
    dict(id="c1-poll-5", chapter=1, about="the neighbours",
         when=lambda s: (_on_kursk(s) and not s.visited(35) and (s.bit(0x3, 6) or _shown_out_of_7(s))
                         and not _ryumin_named(s) and not s.visited(18)),
         needs=[("room", 26, "apartment"), ("room", 27, "apartment"), ("room", 24, "landing")],
         texts=["One neighbour always leads to another.",
                "Try Belussov, in apartment 5. Knock again if he only shouts through the door. "
                "Threats and insults shut it.",
                "Tell him that you know everything, then be nice to him: he has a name for you."],
         more=lambda s: ("Ask him what Lefortovo means to him." if s.bit(0x3, 6) else
                         "Say that you are a private detective on the trail of a criminal "
                         "organization, and that you need a mature opinion."),
         clock=CLUB_CLOSES,
         note="Apartment 7 has named Belussov, or shown you out for good; he has not named Ryumin."),
    dict(id="c1-poll-4", chapter=1, about="the neighbours",
         when=lambda s: (_on_kursk(s) and not s.visited(35) and _ryumin_named(s)
                         and not (s.said(ABOUT_NEIGHBOURS) or s.visited(18) and s.room != 18)),
         needs=[("room", 27, "apartment"), ("room", 18, "apartment"), ("room", 22, "corridor")],
         texts=["Belussov isn't the only one here who has seen too much.",
                "He named Ryumin, in apartment 4 downstairs. Knock there, and say that you are not "
                "from the club.",
                "Once inside, ask him about untrustworthy people and about the neighbours: he tells "
                "you about Sytenko's empty meat shop."],
         more=lambda s: ("The words that open his door are \"Wrangel island\"." if s.bit(0x3, 3) else
                         "Call him by his name: one of his neighbours gave it to you, and it is "
                         "delicate.") if s.room != 18 else "",
         here=[((18,), ["He has nothing to hide any more, and he sees everything.",
                        "Ask him about untrustworthy people in the building, then about his "
                        "neighbours. Listen for a shop that never sells anything."])],
         clock=CLUB_CLOSES,
         note="Belussov has named Ryumin (cur.bit[3].3 with his past, cur.bit[1].4 only the name); "
              "apartment 4 not entered."),
    dict(id="c1-into-club", chapter=1, about="the club",
         when=lambda s: _on_kursk(s) and not s.visited(35) and s.before(1, 23),
         needs=[("room", 35, "club"), ("room", 36, "backroom"), ("room", 24, "landing")],
         texts=["There is a private club behind all this, and it likes dollars.",
                "Upstairs in the apartment building, the nearest door on the right is the club's "
                "back room. Two toughs go in there: follow them.",
                "Leave the clipboard outside: it was stolen from the club. Say nothing about "
                "Hollywood or a second buyer, and offer the manager 30 dollars."],
         here=[((36,), ["The manager decides who gets in. He has his price.",
                        "Say nothing about Hollywood or a second buyer. Offer him 30 dollars.",
                        "If the clipboard is still on you, drop it before he sees it."])],
         clock=CLUB_CLOSES,
         note="The club not reached yet. The clipboard in your pocket gets you killed there."),
    dict(id="c1-punk", chapter=1, about="the young punk",
         when=lambda s: (s.visited(35) and not s.nib(0x1F, False)
                         and (not s.nib(0x1E, False) or s.at(COCAINE, 33)
                              or _cocaine_found(s.vm))),
         needs=[("room", 35, "club"), ("room", 33, "toilet"), ("chr", 15, "punk")],
         texts=["Keep an eye on the young punk in the club. He is waiting for something.",
                "When he has been in and out of the toilet, go in at once: switch on the light and "
                "search the trash can.",
                "Flush what you find. It must not be on you, and the twins must not get it: later, "
                "your life depends on it."],
         here=[((33,), ["Someone hid something in here a moment ago.",
                        "Switch on the light and search the trash can. What you find goes into "
                        "the toilet bowl: then flush it."])],
         clock=CLUB_CLOSES,
         note="The cocaine deal in the club's toilet: the punk goes ten minutes after you first "
              "come in, one of the twins five minutes later."),
    dict(id="c1-club", chapter=1, about="a way through locked doors",
         when=lambda s: (s.visited(35) and s.owner(LOCK_PICK) == LYONKA
                         and not s.visited(32)),
         needs=[("room", 35, "club"), ("item", LOCK_PICK, "lock pick"),
                ("chr", LYONKA, "Lyonka")],
         texts=["Some of the club's guests earn their living behind other people's doors.",
                "Talk to Lyonka or Petka in the club and agree to go to their party.",
                "Outside they want to empty your pockets. Attack Lyonka, not Petka. Search him, "
                "and take the lock pick."],
         here=[(STREETS, ["If they want what is in your pockets, want what is in theirs.",
                          "Attack Lyonka, not Petka, and take the lock pick from his body.",
                          "If you haven't met him yet: he is in the club. Agree to go to his "
                          "party."])],
         clock=CLUB_CLOSES,
         note="Inside the club, Lyonka still holding the lock pick."),
    dict(id="c1-hide-body", chapter=1, kind="now", about="the body in the street", rooms=STREETS,
         when=lambda s: (s.vm.carrying == LYONKA or s.state(LYONKA) and s.owner(LOCK_PICK) != LYONKA
                         and s.chr_room(LYONKA) == s.room),
         needs=[("room", 9, "backstreet"), ("link", 180, "garbage can"), ("chr", LYONKA, "Lyonka")],
         texts=["People use this street. He can't stay here.",
                "Move the body one street to the right, to the garbage can, and put it in there."],
         note="Lyonka down and searched, still lying in the street: a passer-by finds him (event 47)."),
    dict(id="c1-meatshop", chapter=1, about="the meat shop",
         when=lambda s: s.has(LOCK_PICK) and not s.seen(CARCASSES) and not s.visited(29),
         needs=[("room", 15, "meatshop"), ("room", 16, "cold-room"), ("item", LOCK_PICK, "lock pick")],
         texts=["A meat shop that never has any meat? Have a look inside.",
                "Go round to the side street and use the lock pick on the back door of the "
                "meat shop.",
                "Inside, light a match, and find the hidden switch at the cash desk: the red "
                "light means the alarm is off. Only then open the cold room."],
         here=[((15, 17), ["Sytenko protects his cold room better than his money.",
                           "Light a match and inspect the cash desk: there is a switch under it. "
                           "Flick it. When its light is red, the cold-room door is safe.",
                           "Then open the cold room, switch on its light and inspect what hangs "
                           "there."]),
               ((16,), ["Something hangs here after all.",
                        "Switch on the light and inspect the carcasses."])],
         clock=BY_MIDNIGHT,
         note="Lock pick in hand, the meat shop's cold room not seen yet."),
    dict(id="c1-cold-room", chapter=1, kind="now", about="the cold", rooms=(16,),
         when=lambda s: bool(s.nib(0x0A)) and bool(s.nib(0x15)),
         needs=[("room", 16, "cold-room")],
         texts=["It's getting very cold, and the door is shut. This was a trap.",
                "The alarm gave you away. Go back to a moment before you opened the cold room "
                "(rewind), and use the switch at the cash desk first."],
         note="Locked in the cold room by the twins (event 33): there is no way out."),
    dict(id="c1-alarm-on", chapter=1, about="the alarm", rooms=(15, 17),
         when=lambda s: s.visited(16) and _alarm_off(s.vm),
         needs=[("room", 15, "meatshop")],
         texts=["Leave everything as you found it.",
                "Switch the alarm on again at the cash desk before you go, and leave its wires whole. "
                "You may be glad of it later, when you need a distraction."],
         note="The cold room seen, the alarm still off (cur.nib[0x17].lo). In the cell Mickey can "
              "only set it off if it is on and its wires are whole."),
    dict(id="c1-sytenko", chapter=1, about="Sytenko",
         when=lambda s: s.seen(CARCASSES) and not _sytenko_done(s.vm) and not s.visited(29),
         needs=[("room", 16, "cold-room"), ("room", 28, "apartment")],
         texts=["Now you know what Sytenko's shop hides. Make him talk.",
                "Sytenko lives in apartment 6, upstairs. Tell him that you have inspected his cold "
                "room: that opens his door.",
                "Keep asking until there is nothing left to ask: he names the gang in apartment 8."],
         here=[((28,), ["He is afraid. Use it.",
                        "Talk about his meat shop and his cold room, and go on until every subject "
                        "is used up. He names the gang in apartment 8."])],
         clock=BY_MIDNIGHT,
         note="The carcasses seen, Sytenko not broken yet (cur.bit[5].3): that has to happen by "
              "midnight."),
    dict(id="c1-to-8", chapter=1, kind="now", about="apartment 8",
         when=lambda s: (_sytenko_done(s.vm) and not s.visited(29)
                         and s.chr_room(CHEVCHENKOVA) != 29),
         needs=[("room", 24, "landing"), ("room", 29, "living room"),
                ("item", LOCK_PICK, "lock pick"), ("chr", CHEVCHENKOVA, "old woman")],
         texts=["The gang lives in apartment 8, and its old tenant has just gone out to feed the "
                "cats.",
                "Use the lock pick on the door of apartment 8, upstairs, and go straight through "
                "to the studio, the door on the right."],
         clock=lambda s: "Be quick: she is back in five minutes, and then the chance is gone.",
         note="Sytenko has talked and Chevchenkova went out; she is home again five minutes later "
              "(event 56), which ends the chapter."),
    dict(id="c1-8-bolted", chapter=1, about="apartment 8",
         when=lambda s: (_sytenko_done(s.vm) and not s.visited(29)
                         and s.chr_room(CHEVCHENKOVA) == 29),
         needs=[("room", 29, "living room"), ("chr", CHEVCHENKOVA, "old woman")],
         texts=["Old Chevchenkova is at home, and she bolts her door from the inside.",
                "You had your chance while she was out. Rewind to the moment Sytenko finished "
                "talking, and go into apartment 8 with the lock pick at once."],
         note="She is back, or was frightened into staying in: the door is bolted."),
    dict(id="c1-apartment-8", chapter=1, about="the gang's apartment",
         when=lambda s: s.visited(29) and not s.visited(32),
         needs=[("room", 29, "living room"), ("room", 31, "studio"),
                ("item", CAMERA, "polaroid camera"), ("item", VIDEOS, "video cassettes")],
         texts=["You are in the gang's apartment. Search it, and quickly.",
                "In the studio, the cupboard holds a polaroid camera and the drawer some video "
                "cassettes. Take both.",
                "You will be caught here: that is part of the story. Don't say \"Hollywood\" when "
                "they question you."],
         note="Inside apartment 8, before the gang catches you."),
    dict(id="c1-captive-rita", chapter=1, kind="now", about="Rita", rooms=(32,),
         when=lambda s: (s.in_talk() and s.chr_room(RITA) == 32 and s.chr_room(MICKEY) != 32),
         needs=[("room", 32, "stuffy room"), ("chr", RITA, "young lady"), ("chr", MICKEY, "man in denim")],
         texts=["She asks a lot of questions for someone who is just as much a prisoner as you.",
                "Give nothing away: no KGB, no Hollywood, and don't tell her that you see through "
                "her.",
                "Use the name on your false papers, say that it isn't important now, and then "
                "\"Forget it\"."],
         note="Alone with Rita in the cell: many of the replies to her end the game."),
    dict(id="c1-captive-mickey", chapter=1, kind="now", about="the man in denim", rooms=(32,),
         when=lambda s: (s.in_talk() and s.chr_room(RITA) == 32 and s.chr_room(MICKEY) == 32),
         needs=[("room", 32, "stuffy room"), ("chr", RITA, "young lady"), ("chr", MICKEY, "man in denim")],
         texts=["He knows who she works for, and now you do too.",
                "You don't want her blood on your hands: tell him to let her go."],
         note="The man in denim offers to break Rita's neck. Only if you let her go will she listen to "
              "you later (cur.bit[5].4)."),
    dict(id="c1-captive-no-coke", chapter=1, kind="now", about="the cell", rooms=(32,),
         when=lambda s: _with_mickey(s) and s.owner(COCAINE) == VERTO,
         needs=[("room", 32, "stuffy room"), ("item", COCAINE, "small clear plastic bag"), ("chr", VERTO, "Verto")],
         texts=["Rita would open that door for cocaine, but Verto already has it. You have nothing "
                "to offer her.",
                "Rewind to the club, before the twins fetched it. When the young punk has been in "
                "the toilet, go in, search the trash can and flush what you find. Don't come here "
                "with it in your pockets."],
         note="The gang has its cocaine: calling Rita is fatal, and there is no other way out."),
    dict(id="c1-captive-no-alarm", chapter=1, kind="now", about="the cell", rooms=(32,),
         when=lambda s: _with_mickey(s) and (s.nib(0x17) or s.nib(0x17, False)),
         needs=[("room", 32, "stuffy room"), ("link", 147, "buzzer")],
         texts=["Only a false alarm would lure Verto away, and that alarm can't ring any more.",
                "Rewind: to the meat shop if you left its alarm switched off at the cash desk, or to "
                "just before you pulled at the wires of the buzzer in here."],
         note="The cold room's alarm is off (cur.nib[0x17].lo) or the buzzer's wires are torn out "
              "(.hi): Mickey can't set it off."),
    dict(id="c1-captive-rita-angry", chapter=1, kind="now", about="Rita", rooms=(32,),
         when=lambda s: _with_mickey(s) and not s.bit(0x5, 4),
         needs=[("room", 32, "stuffy room"), ("chr", RITA, "young lady")],
         texts=["You wanted to kill her. She won't forget that, and you are going to need her.",
                "Rewind to the moment the man in denim offered to break her neck, and tell him to "
                "let her go."],
         note="You agreed to kill Rita (cur.bit[5].4 is only set by letting her go): she won't "
              "open the door."),
    dict(id="c1-captive-bug", chapter=1, kind="now", about="the cell", rooms=(32,),
         when=lambda s: not s.broken(ROOM_BUG) and not _free(s),
         needs=[("room", 32, "stuffy room"), ("item", ROOM_BUG, "bug")],
         texts=["Before you plan anything, make sure nobody is listening.",
                "Tell Rita nothing. There is a bug on the table: take it, destroy it, and show it "
                "to Mickey, the man in denim."],
         note="Locked in the gang's room with Mickey, the bug intact."),
    dict(id="c1-captive-listen", chapter=1, kind="now", about="the cell", rooms=(32,),
         when=lambda s: (s.broken(ROOM_BUG) and not _free(s) and not s.nib(0x16)
                         and s.chr_room(RITA) != 32 and s.chr_room(VERTO) == 29),
         needs=[("room", 32, "stuffy room"), ("room", 29, "living room"), ("link", 61, "door")],
         texts=["Voices on the other side of the door. What keeps those two together?",
                "Listen at the door: you learn what Rita needs, and what Verto refuses her."],
         note="Verto and Rita in the next room, not overheard yet (cur.nib[0x16].hi). Without it "
              "the words that open the door are not on offer."),
    dict(id="c1-captive-door", chapter=1, kind="now", about="the cell", rooms=(32,),
         when=lambda s: (s.broken(ROOM_BUG) and not _free(s) and s.chr_room(VERTO) == 29
                         and (s.nib(0x16) or s.chr_room(RITA) == 32)),
         needs=[("room", 32, "stuffy room"), ("item", ROOM_BUG, "bug"), ("link", 147, "buzzer")],
         texts=["Now your cell-mate and you can talk. What you need is a distraction for Verto.",
                "Show him the broken bug, so that he trusts you, and look at the buzzer above the "
                "door. Leave its wires to him.",
                "It is the alarm of the cold room in the meat shop. Let him set it off: then Verto "
                "has to go and look."],
         note="Bug destroyed, Verto still in the next room. Mickey only talks about the buzzer when "
              "he has seen the broken bug (cur.nib[0x11].lo)."),
    dict(id="c1-captive-call", chapter=1, kind="now", about="Rita", rooms=(29, 32),
         when=lambda s: s.broken(ROOM_BUG) and not _free(s) and s.chr_room(VERTO) != 29,
         needs=[("room", 32, "stuffy room"), ("chr", RITA, "young lady"), ("chr", VERTO, "Verto")],
         texts=["Verto is out. Only Rita stands between you and the door, and you know her weak "
                "spot.",
                "Call Rita. You can help her: she needs coke, now. You took it from the toilet and "
                "hid it, and she gets it when the door is open.",
                "When it opens, attack her before she does anything. Then tell your cell-mate that "
                "you are staying."],
         here=[((29,), ["Her hands are shaking, and every word makes it worse.",
                        "Attack her, now. Then tell your cell-mate that you are staying: your "
                        "mission isn't over."])],
         clock=lambda s: "Verto is back in five minutes.",
         note="Verto on his way to the meat shop. If the gang got its cocaine, calling Rita is "
              "fatal; doing nothing is too."),
    dict(id="c1-verto", chapter=1, kind="now", about="Verto",
         when=lambda s: _free(s) and not s.state(VERTO) and not s.nib(0x0E, False),
         needs=[("room", 31, "studio"), ("chr", VERTO, "Verto"), ("room", 29, "living room")],
         texts=["Verto will be back any minute, and he shoots first.",
                "Take your things from the living room drawer, with the white paper. Then hide "
                "behind the blue door at the far right.",
                "The moment he comes in, attack him. Don't wait, don't talk."],
         note="Out of the cell: Verto comes back five minutes later (event 37)."),
    dict(id="c1-read-code", chapter=1, about="the hidden message",
         when=lambda s: _free(s) and s.state(VERTO) and not _photos_read(s),
         needs=[("room", 29, "living room"), ("item", CAMERA, "polaroid camera"),
                ("chr", VERTO, "Verto")],
         texts=["The gang's papers hide a message. Copy it without taking anything away.",
                "The white paper was in the living room drawer, the blue one is on Verto. The "
                "polaroid camera comes from the studio's cupboard.",
                "Use the camera on each paper, then inspect both photos: read the letters "
                "alternately, one from each."],
         clock=lambda s: ("Verto won't sleep for long: seven minutes." if s.state(VERTO) == 1
                          and not s.nib(0x0E, False) else ""),
         note="Verto down, the photos of the papers not both read (cur.nib[0x13].hi white, "
              "cur.nib[0xe].hi blue). Knocked out he wakes after seven minutes (event 38)."),
    dict(id="c1-put-papers-back", chapter=1, about="the gang's papers",
         when=lambda s: _free(s) and _photos_read(s) and not _papers_back(s),
         needs=[("item", WHITE_PAPER, "piece of white paper"),
                ("item", BLUE_PAPER, "piece of blue paper"), ("room", 29, "living room")],
         texts=["The gang must not find out that you have read their papers.",
                "When you have photographed them, put them back: the white paper in the living "
                "room drawer, the blue paper on Verto."],
         note="Either paper not in its place: Galushkin fails you if the gang can notice."),
    dict(id="c1-end", chapter=1, about="your report",
         when=lambda s: _photos_read(s) and _papers_back(s),
         needs=[("room", 43, "Vovlov's office"), ("item", WHITE_PAPER, "piece of white paper"),
                ("item", BLUE_PAPER, "piece of blue paper")],
         texts=["You have what Department P needs. Time to report.",
                "Leave Kursk Street, go back to Department P and talk to Vovlov, then to "
                "Galushkin.",
                "Tell Galushkin the message: Leningrad, Ladoga Park, 3 p.m., August 16."],
         note="Both photos read and both papers back in place."),
    dict(id="c1-last", chapter=1, kind="last", about="the case",
         when=lambda s: True,
         needs=[("room", 1, "Kursk street")],
         texts=["Go back to what you know: the people you have met, and what you carry.",
                "On Kursk Street the trail runs from the neighbours to the club, from the club to "
                "the meat shop, and from Sytenko to apartment 8.",
                "If a door has closed for good, rewind to a moment before it did."],
         note="Nothing else fits."),

    # Chapter 2: Leningrad, day 1 (from 1 p.m.) ---------------------------------------------
    dict(id="c2-papers", chapter=2, about="your briefing papers",
         when=lambda s: any(s.has(i) for i in (10, 21, 22, 23, 25)),
         needs=[("item", 10, "mission instructions"), ("item", 21, "file on Kusnetsov"),
                ("item", 22, "file on Agabekov")],
         texts=["Your briefing papers are for your eyes only.",
                "Read the mission instructions and every file, then destroy them all."],
         note="Any of the briefing papers still carried."),
    dict(id="c2-neon", chapter=2, about="the message in your room", rooms=HOTEL,
         when=lambda s: s.at(4, 2) and not s.said(CALLED) and s.before(1, 18),
         needs=[("room", 2, "bathroom"), ("item", 4, "sheet of paper"), ("room", 1, "room 205")],
         texts=["Your contact has left you a message somewhere in your room. Don't leave the hotel "
                "without it.",
                "The caller asks about the light when you brush your teeth. Switch on the bathroom "
                "light and look at the neon.",
                "Then signal with your room's light, switching it six times, and dial 37452: the "
                "number the caller gives you."],
         note="Room 205, the coded paper still in the bathroom's neon light. Whoever goes out "
              "without having made the call is shot in the street."),
    dict(id="c2-dial", chapter=2, about="the coded message", rooms=HOTEL,
         when=lambda s: not s.at(4, 2) and not s.said(CALLED) and s.before(1, 18),
         needs=[("room", 1, "room 205"), ("item", 4, "sheet of paper")],
         texts=["Your contact is watching your window. Show that you understood the message.",
                "In your room, flick the light switch six times: on and off, three times over.",
                "Then dial 37452 on the phone in your room."],
         note="The paper found, the signal not given or the number not called (phrase 2774)."),
    dict(id="c2-microphone", chapter=2, about="your microphone", rooms=(43, 54),
         when=lambda s: s.has(28) and not s.visited(48),
         needs=[("room", 54, "KGB building"), ("item", 28, "microphone")],
         texts=["Department 7 searches its visitors. Don't walk in with spy gear.",
                "Drop the microphone in the street before you go in. You can pick it up "
                "afterwards."],
         note="At Department 7 with the microphone."),
    dict(id="c2-dept-7", chapter=2, about="Department 7",
         when=lambda s: s.said(CALLED) and not s.visited(53) and s.before(1, 19, 15),
         needs=[("room", 53, "Kusnetsov's office"), ("room", 54, "KGB building")],
         texts=["Present yourself to your hosts before you start to investigate them.",
                "Go to the KGB building. Show your ID at the desk: Colonel Kusnetsov expects you. "
                "The pass you get is for the guard.",
                "Be polite to Kusnetsov, then look in on his officers."],
         here=[((43, 54), ["The man at the inquiries desk decides who goes up.",
                           "Show him your ID and say that Colonel Kusnetsov expects you. Show the "
                           "pass to the next guard, and agree with whatever the officer says."])],
         clock=PARK_AT_3,
         note="Kusnetsov not met yet. The building closes at 7:30 p.m."),
    dict(id="c2-cigar", chapter=2, about="Agabekov's office",
         when=lambda s: s.visited(53) and not s.seen(BIN) and s.before(1, 19, 15),
         needs=[("room", 44, "office"), ("room", 46, "office"), ("item", 7, "cigar butt"),
                ("chr", 13, "Agabekov")],
         texts=["Agabekov's office deserves a closer look, once he's out of it.",
                "Read the number on his phone. Then call him from Chapkin's empty office, the "
                "furthest door on the left: you have news of a visitor from Moscow, and will be in "
                "front of the building in three minutes.",
                "When he has gone out, go into his office and search the wastepaper bin."],
         here=[((44,), ["He won't leave this room without a good reason.",
                        "If he is here, look at his left phone for its number, and leave. If he is "
                        "out, search the wastepaper bin at once."]),
               ((46,), ["An empty office, and a phone that works.",
                        "Call Agabekov: a visitor from Moscow, in front of the building, in three "
                        "minutes. Then go to his office as soon as he has left."])],
         clock=PARK_AT_3,
         note="Department 7 after Kusnetsov, Agabekov's bin not looked into yet (link 185). "
              "Without it, Cut-throat kills you in the evening."),
    dict(id="c2-pick-up-microphone", chapter=2, about="your microphone", rooms=(43, 54),
         when=lambda s: s.at(28, 54) and s.visited(48),
         needs=[("room", 54, "KGB building"), ("item", 28, "microphone")],
         texts=["Don't forget what you left outside.",
                "Pick up your microphone in the street before you go on."],
         note="The microphone left in the street outside Department 7."),
    dict(id="c2-park", chapter=2, about="Ladoga Park",
         when=lambda s: s.said(CALLED) and s.before(1, 15, 25) and not s.bit(0x0, 4),
         needs=[("room", 20, "park"), ("item", 27, "listening device"), ("item", 9, "headphones")],
         texts=["Remember the message from Moscow: Ladoga Park, 3 p.m.",
                "Be there early, with your listening gear, and don't be seen: two men will meet "
                "at the bench.",
                "Put the microphone on the bench, start the listening device, and hide behind the "
                "statue or the tree until both have gone."],
         here=[(PARK, ["A bench, a statue, a tree: someone will sit, and someone should hide.",
                       "Use the headphones on the listening device. Put the microphone on the bench "
                       "and start recording.",
                       "Then hide behind the statue or the tree and wait. Don't come out before "
                       "both men have left."])],
         clock=until(1, 15, 0, "Be hidden there before 2:55 p.m.",
                     "It's nearly time: be hidden there before 3 p.m."),
         note="Before the meeting of 3:05 p.m. Not in the park at 3 p.m.: the mission fails."),
    dict(id="c2-follow", chapter=2, about="the man from the park",
         when=lambda s: (s.bit(0x0, 4) and not any(s.visited(r) for r in (27, 28))
                         and s.before(1, 16, 30)),
         needs=[("room", 42, "Metro station"), ("room", 28, "Hammer and Sickle street"),
                ("item", 28, "microphone")],
         texts=["The man who got the briefcase is the one who matters. Follow him.",
                "Take your microphone back and follow Romeo's contact into the metro. Let Romeo go.",
                "In the metro another man speaks to him, and leaves. Stay with the contact: he "
                "leads you to a warehouse."],
         here=[((42,), ["Two men, and you can only follow one.",
                        "Stay with the contact. The other one is a visitor: you will meet him "
                        "again."])],
         clock=lambda s: "Don't let him out of your sight for long.",
         note="Romeo has been and gone (cur.bit[0].4), the warehouse not found yet."),
    dict(id="c2-code", chapter=2, about="the keypad",
         when=lambda s: (any(s.visited(r) for r in (27, 28)) and not s.visited(23)
                         and not s.said(CODE_SEEN) and s.before(1, 16, 25)),
         needs=[("room", 28, "Hammer and Sickle street"), ("item", 26, "camera")],
         texts=["The warehouse door wants a code. The men who belong there type it in.",
                "Use your camera on the keypad while the man types: it sees more than your "
                "eyes.",
                "If you missed him at 3:51 p.m., he does it again at 4:10 p.m."],
         clock=until(1, 16, 12, "", "He comes back at 4:10 p.m.: be in the street, camera ready.", 20),
         note="The keypad code (14C9A) not seen yet (phrase 382)."),
    dict(id="c2-get-in", chapter=2, about="the warehouse",
         when=lambda s: s.said(CODE_SEEN) and not s.visited(23) and s.before(1, 18, 40),
         needs=[("room", 23, "back storeroom"), ("room", 39, "toilet"), ("room", 26, "loft")],
         texts=["You have the code. While nobody is home, make the place your own.",
                "Type 14C9A at the door and go in.",
                "Unlock the skylights and the bar's toilet window by looking at them: you will want "
                "ways in and out that nobody watches."],
         clock=until(1, 16, 11, "The gang comes back at 4:11 p.m.",
                     "The gang comes back at 4:11 p.m.: be hidden by then."),
         note="Code known, the back storeroom not entered yet."),
    dict(id="c2-listen", chapter=2, about="what the gang is saying",
         when=lambda s: s.visited(23) and not s.said(*HAVE_NAMES) and s.before(1, 16, 40),
         needs=[("room", 23, "back storeroom"), ("room", 25, "office"), ("item", 28, "microphone"),
                ("item", 27, "listening device")],
         texts=["The men of this place talk freely when they think they are alone.",
                "Leave the microphone on the desk in the office. Hide behind the packing cases in "
                "the back storeroom, with the listening device recording.",
                "Stay hidden until the visitor, Obukov, has been and gone: about 4:40 p.m. Listen "
                "for every name."],
         here=[((23,), ["Plenty of cases here, and nobody counts them.",
                        "Microphone in the office, listening device recording, and you behind the "
                        "packing cases. Then let time pass."]),
               ((25,), ["A desk like this hears everything.",
                        "Leave the microphone on the desk, go back to the storeroom and hide behind "
                        "the packing cases."])],
         clock=until(1, 16, 11, "They are back at 4:11 p.m.", "They are back at 4:11 p.m.: hide now."),
         note="Inside, the first conversations (4:16 to 4:40 p.m.) not heard yet."),
    dict(id="c2-obukov", chapter=2, about="the gang's visitor",
         when=lambda s: (s.visited(23) and not s.said(TOGETHER) and not s.before(1, 16, 39)
                         and s.before(1, 18, 12) and (s.visited(13) or s.before(1, 16, 56))),
         needs=[("room", 14, "lobby"), ("room", 15, "cocktail bar"),
                ("room", 13, "Hotel Syevyernaya Zvyezda")],
         texts=["Obukov didn't come here only to see the gang. Find out who else he meets.",
                "Leave unseen, over the roof or through the toilet window of the bar, and follow "
                "him into the metro at once: you only get one chance to tail him.",
                "Watch the cocktail bar, then the lobby, without speaking to him or to the man he "
                "meets. You know that man."],
         here=[((13, 14, 15), ["Sit back and watch who talks to whom.",
                               "Around 6 p.m. Obukov and Agabekov talk in the lobby. Be there, and "
                               "speak to neither."])],
         clock=until(1, 18, 5, "They meet at about 6 p.m.", "They meet about now."),
         note="Obukov has left the warehouse; Agabekov not yet seen with him (phrase 743). Lost "
              "in the metro, he can't be found again: his hotel isn't among the places to go to."),
    dict(id="c2-second-talk", chapter=2, about="the gang's plan",
         when=lambda s: (s.visited(23) and not s.said(HAVE_PLAN) and not s.before(1, 16, 40)
                         and s.before(1, 18, 45)),
         needs=[("room", 23, "back storeroom"), ("room", 25, "office"), ("item", 27, "listening device")],
         texts=["Obukov goes back to the warehouse with an answer, and it is given behind a closed door.",
                "With the microphone in the office and the listening device recording on the packing "
                "cases, you needn't be there in time to hear it all.",
                "When he has gone for the night, take the listening device and play every recording: "
                "only what you have heard counts."],
         here=[((23,), ["A machine can wait here for you while you follow someone.",
                        "Leave the listening device recording on the packing cases, and take it when "
                        "Obukov has been here for the second time."])],
         clock=until(1, 18, 26, "He is back at about 6:25 p.m.",
                     "He is back at about 6:25 p.m.: be hidden by then.", 30),
         note="The second conversation (Viktor Matsnev, the crack: phrase 2736) not heard yet. It is "
              "only on the tape: behind the cases it can't be made out."),
    dict(id="c2-recordings", chapter=2, about="your recordings",
         when=lambda s: (s.visited(23) and s.has(27) and not _met(s) and not s.before(1, 16, 40)
                         and s.before(1, 19, 30)
                         and not (s.said(*HAVE_NAMES) and s.said(HAVE_PLAN))),
         needs=[("item", 27, "listening device")],
         texts=["A machine may have heard what you did not.",
                "Rewind the listening device and play every recording to the end. Only what you "
                "have heard yourself counts when you are questioned."],
         note="Carrying the listening device, facts still missing."),
    dict(id="c2-cut-throat", chapter=2, about="Cut-throat",
         when=lambda s: (s.said(CALLED) and not _met(s) and not _missed_cut_throat(s)
                         and not s.before(1, 16, 40) and s.before(1, 19, 35)),
         needs=[("room", 12, "alley"), ("item", 17, "ID card")],
         texts=["The voice on the phone meets you in the alley this evening, and tests what you "
                "have learned.",
                "Wait in the alley until the man comes, and show him your ID. Your listening device "
                "must not be recording.",
                "Tell him: a Cuban cigar; Mechulaiev and Savchenko; Yakuchev; Viktor Matsnev takes "
                "the tapes, for crack; and Mr X is Agabekov."],
         clock=ALLEY_AT_7, more=_still_unknown,
         note="The meeting of 7 p.m. (he leaves at 7:30). The right replies are only offered to "
              "someone who has learned the facts; every wrong one is fatal."),
    dict(id="c2-missed-him", chapter=2, kind="now", about="Cut-throat",
         when=lambda s: _missed_cut_throat(s) and s.before(2, 0),
         needs=[("room", 12, "alley")],
         texts=["You let Cut-throat wait for nothing, and he is not a forgiving man.",
                "The streets round your hotel are no longer safe for you. Rewind to before 7:30 "
                "p.m. and meet him in the alley."],
         note="Cut-throat missed (cur.bit[1].6): shot as soon as you walk near the hotel."),
    dict(id="c2-savinkov", chapter=2, about="your controller",
         when=lambda s: (_met(s) and s.nib(0x09, False) < 2 and not s.before(1, 19)
                         and s.before(1, 20, 15)),
         needs=[("room", 1, "room 205"), ("chr", SAVINKOV, "Savinkov")],
         texts=["Moscow sends someone to hear what you have found.",
                "Go up to room 205 and wait there for Major Savinkov.",
                "Report to him, but say nothing about Cut-throat."],
         clock=until(1, 20, 0, "He is there from 7:30 p.m. and won't wait long.",
                     "He won't wait much longer: go up at once."),
         note="Savinkov's first visit, 7:30 p.m.; not at the hotel within half an hour, the "
              "mission fails."),
    dict(id="c2-body-search", chapter=2, about="the dead man",
         when=lambda s: (_body(s) in (1, 2, 3) and not s.said(BOOTH_CALLED)
                         and not _hitman_done(s)),
         needs=[("chr", BODY, "body"), ("room", 1, "room 205"), ("item", 14, "raincoat"),
                ("item", 13, "hat")],
         texts=["The dead man in your room can still tell you something.",
                "Search the body: take its raincoat and hat, and look at its hand. There is a phone "
                "number on it.",
                "It is the number of the phone booth outside the hotel. Look at the booth if you "
                "haven't yet, then call it from your room, and be the dead man: \"Yes\", then "
                "\"Come up\"."],
         note="Savinkov's corpse in room 205, the number on its hand not called yet. The booth is "
              "only among the numbers to phone once it has been looked at (link[68].bit7)."),
    dict(id="c2-hitman", chapter=2, kind="now", about="the second killer",
         when=lambda s: (_body(s) in (1, 2, 3) and s.said(BOOTH_CALLED)
                         and not s.said(TAKEN_IN) and not _hitman_done(s)),
         needs=[("chr", BODY, "body"), ("room", 1, "room 205"), ("item", 14, "raincoat")],
         texts=["His partner is on the way up, and expects to find him alive.",
                "Get the body out of sight, into the closet. Put on the dead man's raincoat and "
                "hat (use them on yourself), and switch off the light.",
                "When he knocks, tell him to come in."],
         note="The hitman has been called (phrase 900)."),
    dict(id="c2-prisoner", chapter=2, about="your prisoner",
         when=lambda s: s.said(TAKEN_IN) and not _hitman_done(s) and s.before(2, 0),
         needs=[("chr", SAVINKOV, "Savinkov"), ("room", 1, "room 205")],
         texts=["While your guest sleeps, the major would like to hear about your day.",
                "Tell him everything except the Cut-throat affair: that is better kept to yourself.",
                "When you have no more questions, tell the major that your mission is clear. Then hear "
                "what the man has to say."],
         note="The second killer knocked out, not questioned yet."),
    dict(id="c2-body-out", chapter=2, about="the body",
         when=lambda s: _body(s) in (1, 2, 3, 9) and _hitman_done(s),
         needs=[("chr", BODY, "body"), ("room", 8, "room"), ("item", 16, "bottle")],
         texts=["A body in a hotel room won't stay unnoticed for long. There's a better place for "
                "it than yours.",
                "Move it out of your room to the room at the far left of the corridor, where drunks "
                "sleep it off.",
                "There is a bottle on the bed in that room. Pour some of it on him, and he will smell "
                "like one of them."],
         clock=lambda s: "You have about an hour.",
         note="After the hitman: the corpse must be gone within the hour (event 98)."),
    dict(id="c2-body-window", chapter=2, about="the body",
         when=lambda s: _body(s) == 8 and _hitman_done(s),
         needs=[("chr", BODY, "body"), ("room", 8, "room"), ("item", 16, "bottle"),
                ("room", 12, "alley")],
         texts=["From this room the quickest way down is not the stairs.",
                "The left window looks out on the alley. The bums down there see everything: make "
                "friends with them first.",
                "Pour some of the bottle on the body, give the bottle to the bums in the alley, "
                "come back and throw the body out of the window."],
         clock=lambda s: "You have about an hour, all told.",
         note="The corpse in the drunks' room (8)."),
    dict(id="c2-body-canal", chapter=2, about="the body",
         when=lambda s: _body(s) in (10, 11, 12) and _hitman_done(s),
         needs=[("chr", BODY, "body"), ("item", 5, "wheelchair"), ("room", 10, "side-street")],
         texts=["The body is out of the hotel. Now it has to disappear.",
                "There is a wheelchair in the hotel lobby. Send the night clerk upstairs: somebody "
                "is making a noise there.",
                "Use the wheelchair on the body, push it along to the side street, and tip it into "
                "the canal."],
         here=[((9,), ["That wheelchair would do nicely, if the clerk looked away.",
                       "Tell the clerk that someone is making a noise upstairs. When he has gone, "
                       "the wheelchair stands at the reception desk."]),
               ((10,), ["The water is deep enough here.",
                        "Bring the body here in the wheelchair from the hotel lobby, and push it "
                        "into the canal."])],
         clock=lambda s: "You have about an hour, all told.",
         note="The corpse lies in the alley or the side street."),
    dict(id="c2-orders", chapter=2, about="Savinkov's orders",
         when=lambda s: (_hitman_done(s) and not _night(s) and s.word(0xCE)
                         and s.before(2, 6)),
         needs=[("room", 1, "room 205"), ("chr", SAVINKOV, "Savinkov")],
         texts=["Your controller wants to know that the matter is settled.",
                "Go back to room 205, wait for Savinkov, and tell him that his instructions have "
                "been obeyed."],
         note="The corpse gone, Savinkov's next orders not given yet (cur.w[0x6c])."),
    dict(id="c2-room-304", chapter=2, about="room 304",
         when=lambda s: (_night(s) and not s.visited(18) and not s.said(MIRROR) and s.before(2, 1)
                         and (not s.word(0xDC) or s.visited(17) or _dollars(s) >= 50)),
         needs=[("room", 15, "cocktail bar"), ("room", 17, "room"), ("room", 18, "room"),
                ("room", 50, "landing"), ("chr", 44, "brunette")],
         texts=["Whoever sent the two killers met them in room 304 of Hotel Syevyernaya Zvyezda.",
                "The girls in the cocktail bar know the hotel's rooms better than its staff. Ask "
                "about room 304, above all Tamara, the brunette: it is hers.",
                "Ask Tamara which room she uses, and how much. Without dollars you can't go with "
                "her, but talk to her all the same: somebody notices."],
         here=[((17,), ["She has more to sell than her time.",
                        "Pay her 50 dollars and say you only want to talk; don't say you are KGB. "
                        "For another 50 she tells you about her other room, 416."]),
               ((50,), ["This landing lady can be persuaded, like everyone here.",
                        "Ask for room 416 and give her 10 dollars."]),
               ((16, 49, 51), ["This is the wrong floor: room 416 is on the fourth."])],
         more=lambda s: ("You have the dollars now: show them to Tamara, and go upstairs with her."
                         if s.word(0xDC) and not s.visited(17) else
                         "Room 416 is on the fourth floor: take the elevator. The landing lady "
                         "wants 10 dollars." if s.visited(17) else ""),
         clock=until(2, 0, 0, "The bar closes at midnight.", "The bar closes at midnight: hurry."),
         note="Tamara's other room (416) not entered yet. Talking to her (cur.w[0xdc]) brings "
              "the two Americans into the bar."),
    dict(id="c2-dollars", chapter=2, about="American money",
         when=lambda s: (_night(s) and bool(s.word(0xDC)) and not s.said(1561) and not s.said(MIRROR)
                         and s.chr_room(WALLACE) in (14, 15) and s.before(2, 0)),
         needs=[("room", 15, "cocktail bar"), ("room", 14, "lobby"), ("chr", 45, "elegant woman")],
         texts=["Nothing at Hotel Syevyernaya Zvyezda is paid for in rubles.",
                "An elegant woman has come into the cocktail bar. Talk to her, follow her to the "
                "lobby and hear her out.",
                "Ask her for American money: she gives you 150 dollars. Ask about everything else "
                "as well."],
         clock=until(2, 0, 0, "The bar closes at midnight.", "The bar closes at midnight: hurry."),
         note="Wallace's 150 dollars (phrase 1561), needed for the way to room 416."),
    dict(id="c2-greenberg", chapter=2, about="the American",
         when=lambda s: (_night(s) and bool(s.word(0xDC)) and not s.said(GREENBERG_DONE)
                         and s.chr_room(46) in (14, 15) and s.before(1, 23, 30)),
         needs=[("room", 15, "cocktail bar"), ("chr", 46, "Greenberg")],
         texts=["Greenberg is in Leningrad too, and he may have something for you.",
                "Talk to him at the left of the cocktail bar before you leave the hotel. Be friendly "
                "and offer to share what you know.",
                "Your controller is Savinkov, you went to Ladoga Park, and you have never heard of "
                "Protopopov. Ask until he proposes to meet again."],
         clock=until(1, 23, 30, "He leaves at 11:30 p.m.", "He leaves at 11:30 p.m.: hurry."),
         note="Greenberg's talk not finished: it arranges tomorrow's meeting in the park. Who "
              "leaves the hotel when he has gone without it (phrase 1629) is shot."),
    dict(id="c2-mirror", chapter=2, about="room 416",
         when=lambda s: _night(s) and s.visited(18) and not s.said(MIRROR),
         needs=[("room", 18, "room"), ("item", 30, "ashtray")],
         texts=["That mirror is not there for combing your hair.",
                "Look closely at the mirror in room 416. Then find something heavy.",
                "Use the ashtray from the table on the mirror, and go through the hole. There is a "
                "framed snapshot on the side table: inspect it."],
         note="In or after room 416, the mirror still whole (phrase 1731)."),
    dict(id="c2-to-bed", chapter=2, about="the night",
         when=lambda s: (s.said(MIRROR) and not s.state(CHAPKIN) and not s.word(0x86)
                         and s.chr_room(CHAPKIN) not in (1, 2) and s.before(2, 7)),
         needs=[("room", 1, "room 205"), ("item", 27, "listening device"), ("item", 32, "framed snapshot")],
         texts=["You have seen enough for one day. But someone won't like what you have seen.",
                "Before you leave the hidden room, inspect the framed snapshot. Then go home to room "
                "205.",
                "Leave the listening device in your room, without headphones, set to play back when "
                "it hears a voice. Then go to bed."],
         here=[((18, 19), ["Somebody watches the guests from behind that mirror. Who?",
                           "Look at the framed snapshot on the side table of the hidden room. Then "
                           "go home and get some sleep."]),
               ((1,), ["Expect a visitor tonight, and prepare a surprise.",
                       "Leave the listening device here, without its headphones, on voice-activated "
                       "playback. Then sleep."])],
         more=lambda s: ("The listening device is ready." if _distraction_ready(s.vm) else ""),
         note="After the mirror, before Chapkin's visit: the listening device must be able to "
              "distract him."),
    dict(id="c2-chapkin", chapter=2, kind="now", about="Chapkin", rooms=(1, 2, 3),
         when=lambda s: s.chr_room(CHAPKIN) in (1, 2) and not s.state(CHAPKIN),
         needs=[("chr", CHAPKIN, "Chapkin"), ("room", 1, "room 205")],
         texts=["A man with a gun likes to be obeyed. For the moment.",
                "Do as he says, and tell him that you are ready to talk.",
                "When your own voice comes from across the room, he turns round: attack him."],
         note="Chapkin in your room with his gun."),
    dict(id="c2-syringe", chapter=2, about="Chapkin", rooms=HOTEL,
         when=lambda s: (s.chr_room(CHAPKIN) in (1, 2, 3) and s.state(CHAPKIN) in (1, 3)
                         and not s.word(0x86)),
         needs=[("chr", CHAPKIN, "Chapkin"), ("item", 33, "syringe"), ("room", 1, "room 205")],
         texts=["He came to make you talk. Turn that round.",
                "Search him: he carries a syringe. Use it on him.",
                "Ask about everything, above all about Kusnetsov's plans, the crack and Viktor "
                "Matsnev. What he says answers tomorrow's questions."],
         clock=until(2, 7, 0, "Savinkov comes at 7 a.m.", "Savinkov comes at 7 a.m.: hurry."),
         note="Chapkin knocked out, or talking under his own truth drug. Phrase 1918 (Matsnev is "
              "a boat) is needed on the phone the next morning."),
    dict(id="c2-morning", chapter=2, about="Savinkov's morning visit",
         when=lambda s: (s.chr_room(SAVINKOV) in HOTEL and s.before(2, 13) if s.word(0x86) else
                         s.before(2, 7, 45) and
                         (s.state(CHAPKIN) not in (0, 1, 3) or s.room not in (1, 2, 3)
                          and not s.before(2, 1)
                          or not s.said(MIRROR) and not s.before(2, 1))),
         needs=[("chr", SAVINKOV, "Savinkov"), ("room", 1, "room 205")],
         texts=["Savinkov comes to your room at 7 a.m., and he wants results.",
                "Be in room 205 then. Wait there for him.",
                "Tell him everything that you have found out, above all what Kusnetsov intends to do "
                "tonight."],
         note="Before and during Savinkov's visit at 7 a.m. on day 2 (cur.w[0x86]: he has come)."),
    dict(id="c2-chapkin-body", chapter=2, about="Chapkin's body", rooms=(1, 2, 3, 9, 11, 12),
         when=lambda s: (bool(s.word(0x86)) and s.state(CHAPKIN) == 2 and s.before(2, 13)
                         and s.chr_room(SAVINKOV) not in HOTEL and s.chr_room(CHAPKIN) in (1, 2)),
         needs=[("chr", CHAPKIN, "Chapkin"), ("room", 1, "room 205"), ("link", 24, "closet")],
         texts=["A dead KGB officer is lying in your room, and hotels have chambermaids.",
                "Put him where nobody looks before you leave.",
                "Carry him to the closet in room 205 and hide him there. If he is found, don't walk "
                "back into the hotel: they wait for you in the lobby."],
         note="Chapkin's body in sight after Savinkov's visit: whoever comes back to the lobby is "
              "arrested (cur.w[0xa0])."),
    dict(id="c2-newspaper", chapter=2, about="the man in the alley",
         when=lambda s: (not s.before(2, 7) and s.before(2, 11, 10) and not s.said(2136)
                         and (s.chr_room(SAVINKOV) not in HOTEL or not s.before(2, 10, 15))),
         needs=[("room", 12, "alley"), ("item", 35, "camera"), ("item", 36, "Pravda")],
         texts=["Nobody will look for you this morning. Sleep, but not too long.",
                "From 10:30 a.m. one of the bums is in the alley again. He has something for you, "
                "and wants something for it.",
                "Ask him for the newspaper, then give him your new camera for it. Inspect the paper: "
                "there is a message in it."],
         here=[((12,), ["He is holding that newspaper as if it were worth money.",
                        "Ask him for the newspaper first, then give him your new camera for it. "
                        "Inspect the paper: there is a message in it.",
                        "If nobody is here, wait until 10:30 a.m. The camera is the one Savinkov "
                        "left in your room this morning."])],
         clock=until(2, 11, 5, "He leaves at about 11 a.m.", "He leaves at about 11 a.m.: hurry."),
         note="Day 2, the bum's newspaper (phrase 2136), 10:30 to 11:05 a.m."),
    dict(id="c2-phone-booth", chapter=2, about="the phone booth",
         when=lambda s: s.said(2136) and s.before(2, 11, 21) and not s.said(2162),
         needs=[("room", 11, "Hotel Gostinitsa")],
         texts=["Cut-throat prefers to talk from a distance now.",
                "Be at the phone booth in front of your hotel at 11:15 a.m., and answer when it "
                "rings.",
                "You are \"Cut-throat\". You know nothing about New Birth yet. Matsnev is a boat: it "
                "leaves quay 19 at about 2 p.m. Then ask your questions."],
         here=[((11,), ["That booth will ring before long.",
                        "Wait here until 11:15 a.m. and answer the phone. Say \"Cut-throat\"; you "
                        "know nothing about New Birth; Matsnev is a boat, and leaves quay 19 at "
                        "about 2 p.m."])],
         clock=until(2, 11, 15, "It rings at 11:15 a.m.", "It rings at 11:15 a.m.: be there.", 20),
         note="Day 2, 11:15 to 11:20 a.m., once you have the newspaper; missed, you are shot. That Matsnev is a boat can only "
              "be said after Chapkin has told you."),
    dict(id="c2-phone-call", chapter=2, kind="now", about="the phone call", rooms=(11,),
         when=lambda s: s.said(2162) and s.before(2, 11, 30) and s.in_talk(),
         needs=[("room", 11, "Hotel Gostinitsa"), ("chr", CUT_THROAT, "Drobnitsa")],
         texts=["On the phone, a name is the only identification. Use the one he knows.",
                "You are \"Cut-throat\". You know nothing about New Birth. What Chapkin told you about "
                "Matsnev is worth a few answers.",
                "Matsnev is a boat: it leaves quay 19 at about 2 p.m. Then ask him everything."],
         note="The booth's phone has been answered (phrase 2162)."),
    dict(id="c2-noon", chapter=2, about="Greenberg in the park",
         when=lambda s: not s.before(2, 11, 15) and s.before(2, 12, 45) and not s.said(2306),
         needs=[("room", 20, "park"), ("chr", 46, "Greenberg")],
         texts=["The American wanted to see you again, in the fresh air.",
                "Go to Ladoga Park for noon and talk to Greenberg.",
                "You know nothing about Protopopov. He has something for you about Yakuchev."],
         clock=until(2, 12, 30, "He is there from noon.", "He won't stay much longer.", 25),
         note="Day 2, noon to 12:40 p.m. in Ladoga Park."),
    dict(id="c2-last", chapter=2, kind="last", about="the case",
         when=lambda s: True,
         needs=[("room", 1, "room 205")],
         texts=["Nothing calls for you at this very moment. Keep an eye on the clock.",
                "Day one: Ladoga Park at 3 p.m., the warehouse until 7 p.m., the alley at 7 p.m., "
                "your room at 7:30 p.m., then Hotel Syevyernaya Zvyezda until midnight.",
                "Day two: the alley at 10:30 a.m., the phone booth at 11:15 a.m., Ladoga Park at "
                "noon. If you have missed one of them, rewind to before it."],
         note="Nothing else fits: the timetable."),

    # Chapter 3: the boat (day 4, from 1:45 p.m.) ---------------------------------------------
    dict(id="c3-board", chapter=3, about="getting aboard", rooms=(1, 2, 3),
         when=lambda s: not any(s.visited(r) for r in BOAT),
         needs=[("room", 1, "quay 19"), ("room", 8, "forward deck")],
         texts=["The boat won't wait for an invitation.",
                "The jetty is watched, the water is not. Dive in and climb aboard at the forward "
                "deck.",
                "Hide behind the fish boxes there until the mechanic has passed."],
         here=[((3,), ["Cold, isn't it? The boat is right there.",
                       "Climb up to the forward deck and hide behind the fish boxes."])],
         clock=until(4, 14, 20, "She sails at 2:20 p.m.", "She sails at 2:20 p.m.: go now.", 20),
         note="Not yet aboard; the boat sails at 2:20 p.m."),
    dict(id="c3-belt", chapter=3, kind="now", about="the engine", rooms=BOAT,
         when=lambda s: s.bit(0x0, 5) and s.has(BELT),
         needs=[("item", BELT, "belt"), ("room", 6, "engine room")],
         texts=["The engine has stopped, and the crew will come to see why. Be quicker.",
                "Go to the engine room and use the leather belt on the engine.",
                "Then back into the closet at once."],
         clock=lambda s: "You have ten minutes.",
         note="The engine's belt has torn (cur.bit[0].5) and you carry the leather belt."),
    dict(id="c3-no-belt", chapter=3, kind="now", about="the engine", rooms=BOAT,
         when=lambda s: s.bit(0x0, 5) and not s.has(BELT),
         needs=[("item", BELT, "belt"), ("room", 4, "rest room"), ("room", 6, "engine room")],
         texts=["The engine has stopped. Anything strong and round would do.",
                "There is a leather belt in the drawer under the bunk in the rest room. Use it on "
                "the engine."],
         clock=lambda s: "You have ten minutes.",
         note="The belt has torn and the leather belt is still somewhere else."),
    dict(id="c3-drawer", chapter=3, about="the crew's drawer", rooms=BOAT,
         when=lambda s: (s.at(RUM, 4, 15) or s.at(BELT, 4, 15)) and s.before(4, 20),
         needs=[("room", 4, "rest room"), ("item", RUM, "rum bottle"), ("item", BELT, "belt")],
         texts=["The crew's rest room is worth searching, while it is empty.",
                "Go down from the forward deck, through the door, and open the drawer under the "
                "bunk.",
                "Take the rum bottle and the leather belt. You will need both."],
         clock=until(4, 14, 0, "Be out of there by 2 p.m.: the others come aboard.",
                     "The others come aboard at 2 p.m.: be quick.", 8),
         note="Aboard, the rum bottle or the belt still in the rest room drawer."),
    dict(id="c3-mechanic", chapter=3, about="the mechanic", rooms=BOAT,
         when=lambda s: (s.has(RUM) and not s.state(MECHANIC) and s.chr_room(MECHANIC) in DECKS
                         and s.before(4, 18)),
         needs=[("item", RUM, "rum bottle"), ("chr", MECHANIC, "mechanic"), ("room", 9, "stern deck")],
         texts=["The mechanic stands between you and the engine room. He is fond of his drink.",
                "From the forward deck, throw the rum bottle into the water on the left: he dives "
                "in after it.",
                "While he is busy, go to the stern deck, down to the engine room, and into the "
                "closet."],
         note="Rum bottle carried, the mechanic on deck."),
    dict(id="c3-first-hide", chapter=3, about="staying out of sight", rooms=BOAT,
         when=lambda s: s.before(4, 19),
         needs=[("room", 6, "engine room"), ("room", 8, "forward deck")],
         texts=["A full boat has few empty corners. Find one, and stay in it.",
                "The best is the closet in the engine room. Get there by way of the stern deck, and "
                "let time pass.",
                "Stay until the evening: at about 7 p.m. the engine will need you."],
         here=[((6,), ["Warm, loud, and nobody looks into the closet.",
                       "Hide in the closet and wait until about 7 p.m."])],
         clock=until(4, 14, 0, "The others come aboard from 2 p.m. on.",
                     "The others come aboard at 2 p.m.: hide.", 10),
         note="Aboard on the first day: the closet (link 40) in the engine room until 7 p.m."),
    dict(id="c3-evening", chapter=3, about="the evening", rooms=BOAT,
         when=lambda s: not s.before(4, 19) and not s.bit(0x0, 2) and s.before(5, 0),
         needs=[("room", 6, "engine room"), ("room", 8, "forward deck")],
         texts=["Patience. Darkness is your friend.",
                "Stay in the closet of the engine room until night falls, at about 9:30 p.m. Then "
                "the decks can be crossed unseen."],
         note="After the belt, before night (cur.bit[0].2, 9:30 p.m.)."),
    dict(id="c3-midnight", chapter=3, about="the meeting at sea", rooms=BOAT,
         when=lambda s: s.bit(0x0, 2) and not s.said(*TALK_HEARD) and s.before(5, 4),
         needs=[("room", 5, "radio room"), ("room", 4, "rest room"), ("room", 8, "forward deck")],
         texts=["Another ship comes alongside tonight. Hear what they have to say to each other.",
                "Wait behind the fish boxes on the forward deck until they have all come up, and "
                "gone down again: a little after midnight.",
                "Then go down to the radio room and listen at the door of the rest room."],
         here=[((5,), ["Voices. Don't go in.",
                       "Listen at the door of the rest room. Leave the cases and the crate where "
                       "they are.",
                       "If there is nobody yet, go back up and hide behind the fish boxes until "
                       "after midnight."])],
         clock=until(5, 0, 0, "The boat stops at midnight.", "The boat stops at midnight: hide on deck.",
                     40),
         note="Wallace comes aboard after midnight; their talk in the rest room (phrases 2621, "
              "2622) not heard yet."),
    dict(id="c3-second-stop", chapter=3, about="the rest of the night", rooms=BOAT,
         when=lambda s: (s.bit(0x0, 2) and not s.said(NEAR_PORT)
                         and (s.said(*TALK_HEARD) or not s.before(5, 4))),
         needs=[("room", 8, "forward deck"), ("room", 9, "stern deck")],
         texts=["The night isn't over. Don't be found now.",
                "Go back behind the fish boxes on the forward deck. At about 4 a.m. the crate is "
                "handed over there.",
                "When they have gone below, go to the stern deck while it is still dark and hide "
                "behind the boxes there."],
         clock=until(5, 6, 30, "It gets light at about 6:30 a.m.",
                     "It gets light at about 6:30 a.m.: be hidden on the stern deck.", 60),
         note="After the talk: the hand-over at about 4 a.m. and the stern deck before daylight."),
    dict(id="c3-morning", chapter=3, about="the way off", rooms=BOAT,
         when=lambda s: not s.before(5, 4) and not s.bit(0x0, 2) and not s.said(NEAR_PORT),
         needs=[("room", 9, "stern deck")],
         texts=["Land is near. Don't stand up to look at it.",
                "Stay behind the boxes on the stern deck until about 7:30 a.m., when the port is "
                "close. Then dive."],
         clock=lambda s: "The open sea would drown you: not yet.",
         note="Daylight, the port not in reach yet."),
    dict(id="c3-dive", chapter=3, kind="now", about="the way off", rooms=BOAT,
         when=lambda s: s.said(NEAR_PORT) and not s.said(IN_PORT),
         needs=[("room", 9, "stern deck")],
         texts=["The port is close enough now. Don't wait for the boat to tie up.",
                "Go to the stern deck and dive into the water."],
         clock=lambda s: "She ties up at 7:45 a.m.",
         note="Nearing the port (phrase 2638): dive before the boat stops (2640)."),
    dict(id="c3-last", chapter=3, kind="last", about="the boat",
         when=lambda s: True,
         needs=[("room", 8, "forward deck")],
         texts=["Stay out of sight and let time pass in your hiding places.",
                "The engine room's closet by day, the fish boxes on deck by night, and off the "
                "stern as soon as the port is near.",
                "If you were seen, or stayed in the water too long, rewind to your last safe "
                "place."],
         note="Nothing else fits."),

    # Chapter 4: the conspiracy, day 5 from 8 a.m. (Conspiracy and the floppy disks; the beta has
    # no chapter 4) ---------------------------------------------------------------------------
    dict(id="c4-quay", chapter=4, about="where to go",
         when=lambda s: not s.visited(14) and s.room not in (30, 31) and not s.said(CLUE),
         needs=[("room", 22, "quay 19"), ("room", 30, "KGB building")],
         texts=["Agabekov is the man to watch this morning.",
                "Don't waste time at the quay or the hotel: take a cab to the KGB building."],
         clock=until(5, 9, 15, "He drives off at 9:15 a.m.", "He drives off at 9:15 a.m.: hurry."),
         more=lambda s: ("" if s.before(5, 9, 20) else
                         "He has driven off by now: rewind to before 9:15 a.m."),
         note="Not at Department 7 yet; Agabekov leaves at 9:15 a.m."),
    dict(id="c4-taxi", chapter=4, kind="now", about="Agabekov's car", rooms=(30,),
         when=lambda s: s.bit(0x0, 0) and not s.visited(14),
         needs=[("room", 30, "KGB building"), ("room", 14, "Progress of Mankind Street")],
         texts=["There he goes. Don't lose him!",
                "Leave at once, hail a taxi, and have it follow Agabekov's car."],
         note="Agabekov has just driven off: four minutes (cur.bit[0].0)."),
    dict(id="c4-follow", chapter=4, about="Agabekov", rooms=(30, 31),
         when=lambda s: not s.visited(14) and not s.bit(0x0, 0),
         needs=[("room", 30, "KGB building"), ("room", 14, "Progress of Mankind Street")],
         texts=["Someone important will drive out of that garage this morning.",
                "Wait in the street, not inside. When Agabekov's car leaves, hail a taxi at once "
                "and follow him."],
         clock=until(5, 9, 15, "He leaves at 9:15 a.m.", "He leaves at 9:15 a.m.: stay in the street."),
         more=lambda s: ("" if s.before(5, 9, 20) else
                         "If he has already gone, rewind to before 9:15 a.m."),
         note="At Department 7, the institute not found yet."),
    dict(id="c4-guards", chapter=4, about="the institute", rooms=(14, 15, 16, 19),
         when=lambda s: not s.said(614) and not s.visited(29),
         needs=[("room", 15, "corridor"), ("room", 16, "office"), ("chr", 13, "Litvinov")],
         texts=["Play along: here, Department 7 is known and feared.",
                "Give your real name and show the guards your ID. They take you to Director "
                "Litvinov.",
                "It is a routine visit: let him tell you the facts from the beginning. Never say that "
                "you are not working with Agabekov."],
         clock=INSTITUTE_SHUTS,
         note="At the institute, Litvinov's account (phrase 614) not heard yet."),
    dict(id="c4-room-3", chapter=4, about="the patients", rooms=(14, 15, 16, 17, 18, 19),
         when=lambda s: s.said(614) and not s.visited(29) and not s.visited(7),
         needs=[("room", 19, "room 3"), ("room", 7, "green room")],
         texts=["Litvinov doesn't know everything that goes on in his institute.",
                "Leave his office and take the furthest door on the right: room 3.",
                "The patient says nothing yet. Step into the green padded room on the right."],
         here=[((19,), ["The patient isn't the only thing in this room.",
                        "Step into the green padded room on the right."])],
         clock=INSTITUTE_SHUTS,
         note="Litvinov heard, the green room not entered yet."),
    dict(id="c4-cell", chapter=4, about="the locked room", rooms=(7,),
         when=lambda s: not s.visited(29),
         needs=[("room", 7, "green room"), ("chr", TSIBULENKO, "Tsibulenko")],
         texts=["Patience. The voice behind the grating wants to know who you are.",
                "Cooperate: answer Tsibulenko truthfully, and wait while he checks.",
                "When he lets you out, go through the door on the right."],
         note="In the green padded room, the laboratory not reached yet."),
    dict(id="c4-tell-him", chapter=4, about="Professor Tsibulenko", rooms=(29,),
         when=lambda s: s.chr_room(TSIBULENKO) == 29 and not s.state(TSIBULENKO),
         needs=[("room", 29, "laboratory"), ("chr", TSIBULENKO, "Tsibulenko")],
         texts=["The professor is afraid of somebody. Use the right name.",
                "Tell him that you don't work with Agabekov.",
                "He will run into the green room. Press the button on the right of his desk at "
                "once: that locks him in."],
         clock=INSTITUTE_SHUTS,
         note="Tsibulenko still in his laboratory."),
    dict(id="c4-button", chapter=4, kind="now", about="the desk button", rooms=(29,),
         when=lambda s: (s.chr_room(TSIBULENKO) == 7 and not s.locked(LAB_DOOR)
                         and not s.state(TSIBULENKO) and not s.said(GOLVBEV)),
         needs=[("room", 29, "laboratory"), ("chr", TSIBULENKO, "Tsibulenko")],
         texts=["He is in there, and the door is not locked. Quick!",
                "Press the button on the right of the desk."],
         note="Tsibulenko in the green room, its door not locked yet: two minutes."),
    dict(id="c4-question", chapter=4, about="questioning Tsibulenko", rooms=INSTITUTE,
         when=lambda s: _locked_in(s) and not s.state(TSIBULENKO) and not s.said(GOLVBEV),
         needs=[("room", 29, "laboratory"), ("chr", TSIBULENKO, "Tsibulenko")],
         texts=["The professor can't stand closed rooms. Now he knows how it feels.",
                "Speak to him over the microphone. Let him suffer until he says that he can't "
                "breathe, then speak again.",
                "Ask about his patients first, the one in room 3 above all, then about Protopopov."],
         clock=INSTITUTE_SHUTS,
         note="Tsibulenko locked in; what he says of the patient in room 3 (phrase 965) not heard "
              "yet."),
    dict(id="c4-too-soon", chapter=4, about="Professor Tsibulenko", rooms=INSTITUTE,
         when=lambda s: (s.visited(29) and not s.said(GOLVBEV) and not s.state(TSIBULENKO)
                         and s.chr_room(TSIBULENKO) not in (7, 29)),
         needs=[("room", 29, "laboratory"), ("chr", TSIBULENKO, "Tsibulenko")],
         texts=["The professor is gone, and with him what he knows about his patients.",
                "Rewind to when he was locked in the green room, and question him over the "
                "microphone before you open that door again: first about his patients."],
         note="Tsibulenko let go (or never locked in) before he gave away the password (965)."),
    dict(id="c4-cabinet", chapter=4, about="the green cabinet", rooms=INSTITUTE,
         when=lambda s: s.visited(29) and s.said(907) and not s.said(VISION),
         needs=[("room", 29, "laboratory")],
         texts=["The professor's machine was built for other minds than his.",
                "Hide in the green cabinet in the laboratory, as you would in a closet.",
                "Remember what you are told in there: Memory's bible, the martyr, the falsehood "
                "behind the illusion."],
         clock=INSTITUTE_SHUTS,
         note="The vision of your father (phrase 920) not seen yet. You can't leave the institute "
              "without it."),
    dict(id="c4-unlock", chapter=4, about="the locked doors", rooms=(29,),
         when=lambda s: s.said(VISION) and s.said(GOLVBEV) and s.locked(LAB_DOOR),
         needs=[("room", 29, "laboratory")],
         texts=["The same button that closed the doors opens them.",
                "Press the button on the right of the desk again, and go back to room 3."],
         note="Questioned, and after the vision: the laboratory's door still locked."),
    dict(id="c4-saliva", chapter=4, about="the patient in room 3", rooms=INSTITUTE,
         when=lambda s: s.said(GOLVBEV) and not s.said(CLUE),
         needs=[("room", 19, "room 3"), ("chr", PATIENT, "patient")],
         texts=["The first of Tsibulenko's patients has something to tell, if you find the word.",
                "Go back to room 3 and talk to the patient. What makes a dog's mouth water?",
                "Say \"Saliva\"."],
         clock=INSTITUTE_SHUTS,
         note="The password known (965), the patient's clue (756) not heard yet."),
    dict(id="c4-leave", chapter=4, about="the way out", rooms=INSTITUTE,
         when=lambda s: s.said(CLUE) and s.said(VISION),
         needs=[("room", 15, "corridor")],
         texts=["You have what you came for. Don't wait for the guards to think it over.",
                "Leave the institute and go to your old hotel, the Gostinitsa."],
         clock=until(5, 12, 0, "Be out before noon.", "Be out before noon: go now."),
         note="Both clues heard: nothing more to do at the institute."),
    dict(id="c4-address", chapter=4, about="an address",
         when=lambda s: (s.said(CLUE) and s.said(VISION) and not s.said(ADDRESS)
                         and not s.said(MOTHERLAND) and s.room not in INSTITUTE),
         needs=[("room", 11, "Hotel Gostinitsa")],
         texts=["An old acquaintance has kept his ears open for you.",
                "Go to Hotel Gostinitsa and stay in the street in front of it.",
                "Within a few minutes your down-and-out informer comes by and tells you where "
                "Yakuchev lives."],
         note="After the institute: the address of Yakuchev (phrase 1053) not given yet."),
    dict(id="c4-gorki", chapter=4, about="Yakuchev",
         when=lambda s: s.said(ADDRESS) and not s.visited(5) and not s.said(MOTHERLAND),
         needs=[("room", 4, "Gorki street"), ("room", 5, "apartment")],
         texts=["Yakuchev is the link you have been looking for since you came to Leningrad.",
                "Go to Gorki Street at once, and straight into his apartment."],
         clock=lambda s: "Don't go anywhere else first: there is little time.",
         note="Address known; 30 minutes to get to Gorki Street, then a few more to go in."),
    dict(id="c4-greenberg", chapter=4, about="Greenberg", rooms=(4, 5),
         when=lambda s: s.visited(5) and not s.said(MOTHERLAND),
         needs=[("room", 5, "apartment"), ("chr", GREENBERG, "Greenberg")],
         texts=["Greenberg got here first. Put together what you both know.",
                "Repeat to him what you heard at the institute: your father's words, and the "
                "patient's.",
                "Ask him about \"Memory's bible\", then about \"the Motherland\". Look at what he "
                "gives you, and don't leave without it."],
         note="At Yakuchev's apartment, the bookmark (phrase 1110) not received yet."),
    dict(id="c4-to-gallery", chapter=4, about="the Motherland",
         when=lambda s: s.said(MOTHERLAND) and not s.visited(25),
         needs=[("room", 24, "Great Patriotic War street"), ("room", 25, "gallery"),
                ("item", 5, "book-mark")],
         texts=["A bookmark says more than it seems.",
                "Inspect it: the Motherland is a gallery, in Great Patriotic War Street.",
                "Go there straight away and walk in."],
         clock=lambda s: "Go nowhere else first.",
         note="Bookmark received, the gallery not entered yet."),
    dict(id="c4-hide", chapter=4, about="the gallery", rooms=GALLERY,
         when=lambda s: s.visited(25) and not s.said(WOMEN_GONE),
         needs=[("room", 25, "gallery"), ("room", 26, "back of gallery"), ("chr", 23, "gallery woman")],
         texts=["The gallery hides more than paintings. Be the last one in it.",
                "Talk to the artistic director and say that you are just looking around. Wait until "
                "she goes to the back with her visitor.",
                "Then hide in the closet at once, and stay until both women have left. Don't touch "
                "the closet while she is watching."],
         note="The gallery before closing: the closet (link 127) when the women are in the back "
              "room."),
    dict(id="c4-lamps", chapter=4, about="the lamps", rooms=GALLERY,
         when=lambda s: s.said(WOMEN_GONE) and s.on(LAMPS) and not s.visited(27),
         needs=[("room", 25, "gallery")],
         texts=["Beyond the illusion there is falsehood. Take away the light of the illusion.",
                "Switch off the painting lights: the switch is on the left, in the front room."],
         clock=lambda s: "You have three minutes before you have company.",
         note="Alone in the gallery, the lamps above the paintings (link 152) still on."),
    dict(id="c4-secret", chapter=4, about="the martyr", rooms=GALLERY,
         when=lambda s: s.said(WOMEN_GONE) and not s.visited(27),
         needs=[("item", LETTER_OPENER, "letter-opener"), ("item", SWORD, "sword"),
                ("room", 26, "back of gallery")],
         texts=["The martyr's fate is in the back room. Look at his wound.",
                "In the back room, take the letter-opener from the desk (it can't be reached from "
                "the front), and the sword out of the statue.",
                "With the painting lights off, use the letter-opener on the statue, and go through "
                "the door that opens."],
         clock=lambda s: "You have three minutes before you have company.",
         note="The secret door: lamps off, sword out, letter-opener into the statue."),
    dict(id="c4-shoot", chapter=4, kind="now", about="Vovlov", rooms=(26, 27),
         when=lambda s: s.said(1283) and s.state(16) != 2,
         needs=[("room", 27, "cell"), ("chr", 16, "Vovlov"), ("item", PISTOL, "pistol")],
         texts=["Vovlov is down, but not for long.",
                "Pick up the pistol from the floor and use it on Vovlov. Now."],
         note="Uncle Vanya and Yegor have knocked Vovlov down."),
    dict(id="c4-end", chapter=4, about="the cell", rooms=(26, 27),
         when=lambda s: s.visited(27),
         needs=[("room", 27, "cell"), ("chr", 16, "Vovlov")],
         texts=["Whatever you are ordered to do, remember whose side you're on.",
                "Inspect the dazed man and talk to him. When Vovlov tells you to kill him, refuse, "
                "every time.",
                "Help comes from somebody you know. Then pick up the pistol and use it on Vovlov."],
         note="Through the secret door."),
    dict(id="c4-last", chapter=4, kind="last", about="the case",
         when=lambda s: True,
         needs=[("room", 30, "KGB building")],
         texts=["Today every hour counts, and every place has its time.",
                "First Agabekov at the KGB building at 9:15 a.m., then the institute he leads you "
                "to until noon, your hotel, Gorki Street, and the gallery.",
                "If you have missed one of them, rewind to before it."],
         note="Nothing else fits: the day's order."),
]


def describe(h):
    """One hint, as `py -3 -m kgb hints` lists it."""
    rooms = h.get("rooms")
    where = "anywhere" if rooms is None else "rooms " + ", ".join(str(r) for r in rooms)
    if rooms is not None and len(rooms) > 8:
        where = "rooms %d-%d" % (min(rooms), max(rooms))
    lines = ["%s  (chapter %d, %s)" % (h["id"], h["chapter"], where), "    " + h.get("note", "")]
    lines += ["    %d. \"%s\"" % (k + 1, t) for k, t in enumerate(h["texts"])]
    for here, texts in h.get("here", ()):
        there = ("rooms %d-%d" % (here[0], here[-1]) if len(here) > 8 else
                 "room%s %s" % ("s" * (len(here) > 1), ", ".join(str(r) for r in here)))
        lines += ["    in %s: %d. \"%s\"" % (there, k + 1, t) for k, t in enumerate(texts)]
    return "\n".join(lines)


class Hints:
    """The hints of the chapter being played, and how far each has been given."""

    def __init__(self, eng):
        self.eng = eng
        self.chapter = eng.chapter
        self.level = {}                              # (id, which texts) -> the last one given
        self.active = [h for h in HINTS if h["chapter"] == self.chapter and self.fits(h)]

    def fits(self, h):
        """The rooms, items and characters this hint relies on have the names it expects, as the
        chapter begins (later on the brunette becomes Tamara)."""
        for kind, n, name in h.get("needs", []):
            try:
                have = self.eng.room_name(n) if kind == "room" else self._first_name(kind, n)
            except Exception:
                return False
            if have != name:
                return False
        return True

    def _first_name(self, kind, n):
        vm = self.eng.vm
        at = vm.record({"chr": 1, "item": 3, "link": 4}[kind], n) + 8
        return self.eng.text.get(int.from_bytes(vm.script.data[at:at + 2], "little") & 0xFFF).strip()

    @staticmethod
    def _texts(h, room):
        """(which, texts) for an open hint in `room`: its own texts there, or the general ones."""
        for k, (rooms, texts) in enumerate(h.get("here", ())):
            if room in rooms:
                return k + 1, texts
        return 0, h["texts"]

    def topics(self):
        """The open hints, the most useful first: one that can't wait stands alone; else the
        goals, those with something to do in this room first; else the chapter's last resort."""
        s = View(self.eng.vm)
        urgent, goals, last = [], [], []
        for h in self.active:
            rooms = h.get("rooms")
            if (rooms is None or s.room in rooms) and h["when"](s):
                {"now": urgent, "last": last}.get(h.get("kind"), goals).append(h)
        if urgent:
            return urgent[:1]
        goals.sort(key=lambda h: not (self._texts(h, s.room)[0] or h.get("rooms")))
        return goals[:TOPICS] or last[:1]

    def ask(self, h=None):
        """The text to show now: the next level of hint h (None: of the first open one)."""
        if h is None:
            h = next(iter(self.topics()), None)
        if h is None:
            return NOTHING
        s = View(self.eng.vm)
        which, texts = self._texts(h, s.room)
        k = min(self.level.get((h["id"], which), -1) + 1, len(texts) - 1)
        self.level[h["id"], which] = k
        out = [texts[k]]
        for name, first in (("more", 1), ("clock", 0)):
            if h.get(name) and k >= first:
                out.append(h[name](s))
        return " ".join(t for t in out if t)
