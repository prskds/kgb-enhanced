"""Hints: the port's own help for a player who is stuck (the H key, or "Ask for a hint" in the
settings menu), shown as red narration. They are not the original's: the texts are written for
the port, and the same table serves all three releases (Conspiracy, the floppy disks, the beta).

Every hint is one entry in HINTS below: to add one, add an entry; to remove one, delete it.
`py -3 -m kgb hints` lists them. An entry says:

    id       a short name
    chapter  the chapter it belongs to
    rooms    the rooms where it can be given (None: anywhere in the chapter)
    when     a test on the game as it stands (a View, below): the hint fits while it holds
    needs    (kind, number, name) the hint relies on, "room", "item" or "chr", with the name
             as the game spells it (without "the"): the hint is left out of a copy where that
             number has another name
    texts    one to three texts, a nudge first and then plainer: asking again for the same
             hint gives the next one (the last one repeats)
    note     what the hint is about, and where a release differs (for the list)

The first entry of the chapter whose rooms and test fit is the one given, so the table lists the
urgent and the specific before the general. Every room, item, character, flag and phrase number
used here was checked in the chapter scripts of all three releases (they agree unless the note
says otherwise)."""
from . import vm as V
from .warnings import _has_bedroom_dollars

NOTHING = ("Nothing comes to mind right now. Look around, talk to people, and look closely at "
           "what you carry.")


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

    def visited(self, room):
        """The player has been in `room` (room bit 0, set when a room is loaded)."""
        return bool(self.vm.field(2, room, 0) & 0x80)

    def locked(self, link):
        """Link bit 5: a locked door or drawer."""
        return bool(self.vm.field(4, link, 0) & 0x04)

    def bit(self, byte, n):
        """cur.bit[byte].n of the listings."""
        return bool(self.vm.cur_byte(byte) & (0x80 >> n))

    def nib(self, byte, hi=True):
        """cur.nib[byte].hi / .lo of the listings."""
        b = self.vm.cur_byte(byte)
        return b >> 4 if hi else b & 0xF

    def byte(self, off):
        return self.vm.cur_byte(off)

    def said(self, phrase):
        """Phrase n has been said at least once in this chapter (flag[n])."""
        return bool(self.vm.get(0xA000 | phrase) & 0x3F)

    @property
    def hour(self):
        return self.vm.cur_byte(V.HOUR)


# Chapter 1 -------------------------------------------------------------------------------
DEPT_P = (42, 43, 44, 45, 47)                       # Department P's rooms
VANYA = (37, 38, 39, 40, 41)                        # Uncle Vanya's apartment
GOLITSIN = (48, 49)                                 # 17 Red October Street, outside and in
KURSK = tuple(range(1, 37))                         # Kursk Street and its buildings

ID_CARD, MATCHES, BATTERIES, RECORDER, BUG, CASSETTE, SMALL_KEY = 34, 28, 25, 29, 30, 31, 32
BOX_OF_MATCHES, CLIPBOARD, LOCK_PICK, CAMERA, VIDEOS = 52, 36, 7, 51, 43
WHITE_PAPER, BLUE_PAPER, ROOM_BUG = 40, 44, 48
SISTER, MILITIAMAN, VOVLOV, LYONKA, VERTO = 1, 36, 30, 12, 58
DRAWER = 144                                        # Golitsin's desk drawer (locked: bit 5)
PHASE = 0x32                                        # 1 at the start, 2 once at Golitsin's office
ASKED_TAPE, ASKED_BUG = 0x5B, 0x5A                  # Vovlov has asked for the tape / the bug
TAPE_PLAYED = 490                                   # "On the micro-cassette, a man's voice speaks:"


def _briefed(s):
    return s.bit(0x0, 4)                            # Vovlov has given you the case


def _kursk(s):
    return s.bit(0x1, 0)                            # Galushkin's assignment: Kursk Street


def _photos_read(s):
    """Both photos of the gang's papers inspected (nib 0x13 white, nib 0xe blue)."""
    return s.nib(0x13) and s.nib(0x0E)


HINTS = [
    # -- Department P and Golitsin's office (day 1, afternoon) --
    dict(id="c1-give-tape", chapter=1, rooms=(43,),
         when=lambda s: s.byte(ASKED_TAPE) and s.has(CASSETTE),
         needs=[("room", 43, "Vovlov's office"), ("item", CASSETTE, "micro-cassette")],
         texts=["Vovlov is waiting for the tape. Don't make him ask twice.",
                "Give the micro-cassette to Vovlov now: take it from your inventory and use it "
                "on him."],
         note="Vovlov asked for the micro-cassette; without it within five minutes, he "
              "suspends you."),
    dict(id="c1-give-bug", chapter=1, rooms=(43,),
         when=lambda s: s.byte(ASKED_BUG) and s.has(BUG),
         needs=[("room", 43, "Vovlov's office"), ("item", BUG, "bug")],
         texts=["Vovlov wants to see that bug for himself.",
                "Give the bug to Vovlov now, from your inventory."],
         note="Vovlov asked for the bug from Golitsin's phone; without it, he suspends you."),
    dict(id="c1-briefing", chapter=1, rooms=None,
         when=lambda s: not _briefed(s),
         needs=[("room", 43, "Vovlov's office"), ("chr", VOVLOV, "Vovlov")],
         texts=["Your new boss, Major Vovlov, will want to see you. Don't keep him waiting.",
                "Go out into the corridor: Vovlov's office is one of its doors. "
                "Or let time pass with the hourglass until he sends for you."],
         note="Start of the game: Vovlov has not given you the case yet (flag cur.bit[0].4)."),
    dict(id="c1-show-id", chapter=1, rooms=(48,),
         when=lambda s: not s.nib(0x27),
         needs=[("room", 48, "17 red october street"), ("chr", MILITIAMAN, "militia man"),
                ("item", ID_CARD, "ID card")],
         texts=["The militiaman won't let just anyone through. Prove who you are.",
                "Open your inventory, take your ID card and use it on the militiaman."],
         note="Outside Golitsin's office before showing your ID (cur.nib[0x27].hi)."),
    dict(id="c1-sister", chapter=1, rooms=GOLITSIN,
         when=lambda s: s.chr_room(SISTER) in GOLITSIN and s.owner(CASSETTE) == SISTER,
         needs=[("room", 49, "Golitsin's office"), ("chr", SISTER, "woman"),
                ("item", CASSETTE, "micro-cassette")],
         texts=["Golitsin's sister came here for a reason. Be gentle with her.",
                "Talk to her politely and ask why she came: she has something her brother "
                "left for her, a micro-cassette."],
         note="She arrives once you have been inside the office, and holds the micro-cassette."),
    dict(id="c1-search-desk", chapter=1, rooms=(49,),
         when=lambda s: any(s.at(i, 49) for i in (MATCHES, BOX_OF_MATCHES, BATTERIES)),
         needs=[("room", 49, "Golitsin's office"), ("item", MATCHES, "matches"),
                ("item", BOX_OF_MATCHES, "box of matches"), ("item", BATTERIES, "set of batteries")],
         texts=["A dead man's office tells you a lot. Search it carefully.",
                "Take the matches and the box of matches from the desk, and the batteries from "
                "the transistor radio. Look in the raincoat too.",
                "Keep the matches and their box: you will need light later, on Kursk Street."],
         note="Golitsin's office, something useful still lying there. The matches are needed "
              "in a later part (see the golitsin-matches warning)."),
    dict(id="c1-drawer-key", chapter=1, rooms=GOLITSIN,
         when=lambda s: s.at(RECORDER, 49, DRAWER) and s.owner(SMALL_KEY) == MILITIAMAN,
         needs=[("room", 49, "Golitsin's office"), ("item", RECORDER, "recorder"),
                ("item", SMALL_KEY, "small key"), ("chr", MILITIAMAN, "militia man")],
         texts=["The desk drawer is locked. Someone close by keeps the key.",
                "Go out and ask the militiaman for the drawer key."],
         note="The recorder is in the locked drawer; the militiaman holds the small key."),
    dict(id="c1-open-drawer", chapter=1, rooms=GOLITSIN,
         when=lambda s: s.has(SMALL_KEY) and s.at(RECORDER, 49, DRAWER),
         needs=[("room", 49, "Golitsin's office"), ("item", RECORDER, "recorder"),
                ("item", SMALL_KEY, "small key")],
         texts=["You have the key. Now the drawer.",
                "Use the small key on the desk drawer, then take the recorder."],
         note="Small key in hand, the recorder still in the drawer."),
    dict(id="c1-batteries", chapter=1, rooms=None,
         when=lambda s: s.has(RECORDER) and s.item_word(RECORDER) and s.has(BATTERIES),
         needs=[("item", RECORDER, "recorder"), ("item", BATTERIES, "set of batteries")],
         texts=["That recorder won't do much as it is.",
                "Use the batteries on the recorder."],
         note="Recorder and batteries carried, the batteries not in yet (recorder's counter)."),
    dict(id="c1-play-tape", chapter=1, rooms=None,
         when=lambda s: (s.has(RECORDER) and s.has(CASSETTE) and not s.item_word(RECORDER)
                         and not s.said(TAPE_PLAYED)),
         needs=[("item", RECORDER, "recorder"), ("item", CASSETTE, "micro-cassette")],
         texts=["You have a tape, and something to play it on.",
                "Use the micro-cassette on the recorder and listen carefully: remember the "
                "names you hear."],
         note="Tape and working recorder carried, the tape not yet played (phrase 490)."),
    dict(id="c1-vanya-dollars", chapter=1, rooms=VANYA,
         when=lambda s: not _has_bedroom_dollars(s.vm),
         needs=[("room", 37, "living room"), ("room", 41, "bedroom")],
         texts=["While you're home, think about what you might need tonight.",
                "Your bedroom drawer holds 60 dollars. Take them: hard currency opens doors."],
         note="At Uncle Vanya's, the 60 dollars still in your bedroom (as the vanya-dollars "
              "warning)."),
    dict(id="c1-report", chapter=1, rooms=None,
         when=lambda s: (s.byte(PHASE) == 2 and not _kursk(s) and s.owner(CASSETTE) != VOVLOV
                         and s.visited(49)),
         needs=[("room", 43, "Vovlov's office"), ("chr", VOVLOV, "Vovlov"),
                ("item", CASSETTE, "micro-cassette")],
         texts=["Vovlov wants your report this evening, and he hates people who are late.",
                "Go back to Department P and see Vovlov in his office before 6 p.m. Bring the "
                "micro-cassette.",
                "Tell him what you found. The codename on the tape is \"Hollywood\". Give him "
                "the cassette when he asks for it."],
         note="After Golitsin's office (phase 2), the cassette not yet given to Vovlov."),
    dict(id="c1-galushkin", chapter=1, rooms=None,
         when=lambda s: s.owner(CASSETTE) == VOVLOV and not _kursk(s),
         needs=[("room", 42, "Galushkin's office"), ("chr", 57, "colonel Galushkin")],
         texts=["Your report is in, but someone else at Department P has plans for you.",
                "Talk to Colonel Galushkin: he gives you your next assignment."],
         note="Vovlov has the tape; Galushkin's assignment (cur.bit[1].0) not given yet."),
    dict(id="c1-return-key", chapter=1, rooms=GOLITSIN,
         when=lambda s: s.has(SMALL_KEY) and not s.at(RECORDER, 49, DRAWER),
         needs=[("item", SMALL_KEY, "small key"), ("chr", MILITIAMAN, "militia man")],
         texts=["You still have something that isn't yours.",
                "Give the small key back to the militiaman."],
         note="A courtesy: the drawer key is not needed again."),
    dict(id="c1-to-golitsin", chapter=1, rooms=None,
         when=lambda s: _briefed(s) and s.byte(PHASE) == 1,
         needs=[("room", 49, "Golitsin's office"), ("room", 45, "corridor")],
         texts=["Your case is Golitsin's death. Start where he worked.",
                "Leave Department P by the exit door in the corridor, the near right one, and "
                "choose Golitsin's office from the list of places."],
         note="Briefed, not yet at Golitsin's office (phase 1). Vovlov wants you back by 6 p.m."),
    # -- Kursk Street (night) --
    dict(id="c1-dollars", chapter=1, rooms=None,
         when=lambda s: _kursk(s) and not _has_bedroom_dollars(s.vm),
         needs=[("room", 41, "bedroom")],
         texts=["On Kursk Street, rubles won't get you far.",
                "Go home to Uncle Vanya's: the drawer in your bedroom holds 60 dollars."],
         note="On the Kursk Street assignment, the 60 dollars still at home."),
    dict(id="c1-to-kursk", chapter=1, rooms=None,
         when=lambda s: _kursk(s) and not s.visited(1),
         needs=[("room", 1, "Kursk street")],
         texts=["Your new assignment is on Kursk Street, out of uniform.",
                "Leave Department P by the exit door and choose Kursk Street from the list."],
         note="Galushkin's assignment given, Kursk Street not visited yet."),
    dict(id="c1-put-papers-back", chapter=1, rooms=None,
         when=lambda s: s.has(WHITE_PAPER) or s.has(BLUE_PAPER),
         needs=[("item", WHITE_PAPER, "piece of white paper"),
                ("item", BLUE_PAPER, "piece of blue paper"), ("room", 29, "living room")],
         texts=["The gang must not find out that you have read their papers.",
                "Photograph the papers with the polaroid camera, then put them back: the white "
                "paper in the living room drawer, the blue paper on Verto."],
         note="Carrying either paper: Galushkin fails you if they are missing from apartment 8."),
    dict(id="c1-captive-bug", chapter=1, rooms=(32,),
         when=lambda s: not s.broken(ROOM_BUG),
         needs=[("room", 32, "stuffy room"), ("item", ROOM_BUG, "bug")],
         texts=["Before you plan anything, make sure nobody is listening.",
                "There is a bug on the table. Take it, destroy it, and show it to Mickey."],
         note="Locked in the gang's room with Mickey, the bug intact."),
    dict(id="c1-captive-door", chapter=1, rooms=(32,),
         when=lambda s: s.broken(ROOM_BUG),
         needs=[("room", 32, "stuffy room"), ("item", ROOM_BUG, "bug")],
         texts=["Mickey is no friend of theirs. Together you can get that door open.",
                "Let Mickey tamper with the buzzer above the door, then call Rita.",
                "Tell Rita you took her cocaine and hid it, and she must open the door. When it "
                "opens, attack her, and tell Mickey you are staying."],
         note="Locked in the gang's room, the bug destroyed."),
    dict(id="c1-read-code", chapter=1, rooms=None,
         when=lambda s: s.visited(32) and not _photos_read(s),
         needs=[("room", 29, "living room"), ("item", CAMERA, "polaroid camera"),
                ("chr", VERTO, "Verto")],
         texts=["The gang's papers hide a message. Copy it without taking anything away.",
                "Your gear is in the living room drawer. Hide behind the blue door; when Verto "
                "comes in, fight him at once.",
                "Use the polaroid camera on the white paper and on Verto's blue paper, then "
                "inspect both photos: read the letters alternately."],
         note="After escaping from the gang's room, the photos of the papers not both read "
              "(cur.nib[0x13].hi white, cur.nib[0xe].hi blue)."),
    dict(id="c1-end", chapter=1, rooms=None,
         when=lambda s: _photos_read(s) and s.at(WHITE_PAPER, 29) and s.owner(BLUE_PAPER) == VERTO,
         needs=[("room", 43, "Vovlov's office"), ("item", WHITE_PAPER, "piece of white paper"),
                ("item", BLUE_PAPER, "piece of blue paper")],
         texts=["You have what Department P needs. Time to report.",
                "Go back to Department P and talk to Vovlov, then to Galushkin.",
                "Tell Galushkin the message: Leningrad, Ladoga Park, 3 p.m., August 16."],
         note="Both photos read and both papers back in place."),
    dict(id="c1-apartment-8", chapter=1, rooms=None,
         when=lambda s: s.visited(29) and not s.visited(32),
         needs=[("room", 29, "living room"), ("room", 31, "studio"),
                ("item", CAMERA, "polaroid camera"), ("item", VIDEOS, "video cassettes")],
         texts=["You are in the gang's apartment. Search it, and quickly.",
                "In the studio, the cupboard holds a polaroid camera and the drawer some video "
                "cassettes. Take both."],
         note="Inside apartment 8, before the gang catches you."),
    dict(id="c1-sytenko", chapter=1, rooms=None,
         when=lambda s: s.visited(16) and not s.visited(29),
         needs=[("room", 16, "cold-room"), ("room", 29, "living room")],
         texts=["Now you know what Sytenko's shop hides. Make him talk.",
                "Sytenko lives in apartment 6. Tell him you've seen his cold room and keep "
                "asking until he names the gang in apartment 8.",
                "Wait in the hall until Chevchenkova leaves apartment 8, then use the lock pick "
                "on its door and go in."],
         note="The meat shop's cold room seen, apartment 8 not entered yet."),
    dict(id="c1-meatshop", chapter=1, rooms=None,
         when=lambda s: s.has(LOCK_PICK) and not s.visited(16),
         needs=[("room", 15, "meatshop"), ("room", 16, "cold-room"), ("item", LOCK_PICK, "lock pick")],
         texts=["A meat shop that never has any meat? Have a look inside.",
                "Go round to the side street and use the lock pick on the back door of the "
                "meat shop.",
                "Inside, light a match, then switch the power on at the cash desk. Open the "
                "cold room and inspect the carcasses. Switch the power off again before you go."],
         note="Lock pick in hand, the meat shop's cold room not seen yet."),
    dict(id="c1-club", chapter=1, rooms=None,
         when=lambda s: s.visited(35) and s.owner(LOCK_PICK) == LYONKA,
         needs=[("room", 35, "club"), ("room", 33, "toilet"), ("item", LOCK_PICK, "lock pick"),
                ("chr", LYONKA, "Lyonka")],
         texts=["The club's regulars can take you further. Keep an eye on the young punk.",
                "When the punk has been in and out of the toilet, go in yourself: switch on the "
                "light, search the trash can, and flush what you find.",
                "Then talk to Lyonka or Petka and agree to go to their party. Outside, fight "
                "Lyonka and take the lock pick from his body."],
         note="Inside the club, Lyonka still holding the lock pick."),
    dict(id="c1-clipboard", chapter=1, rooms=KURSK,
         when=lambda s: _kursk(s) and s.at(CLIPBOARD, 34),
         needs=[("room", 34, "office"), ("item", CLIPBOARD, "clipboard"),
                ("item", BOX_OF_MATCHES, "box of matches")],
         texts=["People open their doors to someone with an official reason to knock.",
                "Look in the rooms behind the beer bar: through the side door, then up the "
                "stairs. If it's too dark, use the matches on the box of matches.",
                "Take the clipboard from the left cupboard of the upstairs office."],
         note="On Kursk Street, the clipboard still in the bar's upstairs office."),
    dict(id="c1-poll", chapter=1, rooms=KURSK,
         when=lambda s: _kursk(s) and not s.visited(35),
         needs=[("room", 22, "corridor"), ("room", 24, "landing"), ("room", 35, "club")],
         texts=["The apartment building on the back street is full of neighbours who notice "
                "things. With your clipboard, you're taking an opinion poll.",
                "Read the brass plate in the hall, then knock at apartment 7 upstairs. Be honest "
                "about hunting a killer, and follow the names you get: apartment 5, then 4.",
                "When two thugs go upstairs, follow them: drop the clipboard and take the "
                "nearest door on the right. Don't mention Hollywood, and pay to get in."],
         note="On Kursk Street, the club not reached yet."),

    # Chapter 2: Leningrad ------------------------------------------------------------------
    dict(id="c2-papers", chapter=2, rooms=None,
         when=lambda s: any(s.has(i) for i in (10, 21, 22, 23, 25)),
         needs=[("item", 10, "mission instructions"), ("item", 21, "file on Kusnetsov"),
                ("item", 22, "file on Agabekov")],
         texts=["Your briefing papers are for your eyes only.",
                "Read the mission instructions and every file, then destroy them all."],
         note="Any of the briefing papers still carried."),
    dict(id="c2-neon", chapter=2, rooms=(1, 2),
         when=lambda s: s.at(4, 2),
         needs=[("room", 2, "bathroom"), ("item", 4, "sheet of paper")],
         texts=["Your contact has left you a message somewhere in this room.",
                "Switch on the bathroom light and look at the neon light.",
                "Then flick your room's light switch six times and dial 37452 on the phone."],
         note="Room 205, the coded paper still in the bathroom's neon light."),
    dict(id="c2-microphone", chapter=2, rooms=(43, 54),
         when=lambda s: s.has(28) and not s.visited(53),
         needs=[("room", 54, "KGB building"), ("room", 53, "Kusnetsov's office"),
                ("item", 28, "microphone")],
         texts=["Department 7 searches its visitors. Don't walk in with spy gear.",
                "Drop the microphone in the street before you go in. Inside, show your ID and "
                "say Colonel Kusnetsov expects you."],
         note="At Department 7 with the microphone, Kusnetsov not met yet."),
    dict(id="c2-cigar", chapter=2, rooms=(43, 44, 46, 47, 48, 53),
         when=lambda s: s.visited(53) and s.at(7, 44),
         needs=[("room", 44, "office"), ("item", 7, "cigar butt"), ("chr", 13, "Agabekov")],
         texts=["Agabekov's office deserves a closer look, once he's out of it.",
                "From an empty office, phone Agabekov and ask him to meet a visitor from Moscow "
                "outside in three minutes.",
                "When he has gone, search the wastepaper bin in his office."],
         note="Department 7 after Kusnetsov, the cigar butt still in Agabekov's bin."),
    dict(id="c2-pick-up-microphone", chapter=2, rooms=(54,),
         when=lambda s: s.at(28, 54),
         needs=[("room", 54, "KGB building"), ("item", 28, "microphone")],
         texts=["Don't forget what you left out here.",
                "Pick up your microphone."],
         note="The microphone left in the street outside Department 7."),
    dict(id="c2-park", chapter=2, rooms=None,
         when=lambda s: s.has(7) and not s.visited(20),
         needs=[("room", 20, "park"), ("item", 27, "listening device"), ("item", 9, "headphones")],
         texts=["Remember the message from Moscow: Ladoga Park, 3 p.m.",
                "Go to Ladoga Park before 3 p.m. with your listening gear.",
                "There, use the headphones on the listening device, put the microphone on the "
                "bench, start recording and hide behind the statue."],
         note="Cigar butt found, Ladoga Park not visited yet."),
    dict(id="c2-warehouse", chapter=2, rooms=None,
         when=lambda s: s.visited(20) and not s.visited(23),
         needs=[("room", 28, "Hammer and Sickle street"), ("room", 23, "back storeroom"),
                ("item", 26, "camera")],
         texts=["The men from the park lead somewhere. Follow them.",
                "Follow Romeo's contact through the metro to a warehouse. Use your camera on the "
                "man at the keypad to learn the code.",
                "Inside, unlock the loft skylight and the toilet window: you'll want ways in "
                "and out that nobody watches."],
         note="Ladoga Park visited, the warehouse not entered yet."),
    dict(id="c2-body-out", chapter=2, rooms=None,
         when=lambda s: s.chr_room(4) in (1, 3, 8),
         needs=[("chr", 4, "body"), ("room", 8, "room"), ("item", 16, "bottle")],
         texts=["A body in a hotel room won't stay unnoticed for long.",
                "Take the body's raincoat and hat. Later, move it to the room at the far left of "
                "the corridor.",
                "Pour the alcohol from the bottle on that room's bed over the body, then throw "
                "the body out of the window."],
         note="The corpse Savinkov leaves is a character; it is still on your floor."),
    dict(id="c2-body-canal", chapter=2, rooms=None,
         when=lambda s: s.chr_room(4) in (10, 12),
         needs=[("chr", 4, "body"), ("item", 5, "wheelchair"), ("room", 10, "side-street")],
         texts=["The body is out of the hotel. Now it has to disappear.",
                "Get the wheelchair from the hotel lobby (distract the clerk first), put the "
                "body in it and push it along to the canal."],
         note="The corpse lies in the alley or the side street."),
    dict(id="c2-cut-throat", chapter=2, rooms=(11, 12),
         when=lambda s: s.visited(23) and s.hour < 20,
         needs=[("room", 12, "alley")],
         texts=["Your contact meets you in the alley this evening.",
                "Wait in the alley until 7 p.m. and show your ID to the man who comes. Tell him "
                "about Agabekov's Cuban cigar."],
         note="After the warehouse, at the hotel before 8 p.m."),

    # Chapter 3: the boat ---------------------------------------------------------------
    dict(id="c3-board", chapter=3, rooms=(1, 2, 3),
         when=lambda s: not s.visited(8),
         needs=[("room", 1, "quay 19"), ("room", 8, "forward deck")],
         texts=["The boat won't wait for an invitation.",
                "Dive into the water and climb aboard at the forward deck. Hide behind the fish "
                "boxes until the mechanic has passed."],
         note="Not yet aboard."),
    dict(id="c3-engine", chapter=3, rooms=None,
         when=lambda s: s.has(6) and s.bit(0x0, 5),
         needs=[("item", 6, "belt"), ("room", 6, "engine room")],
         texts=["That noise from the engine room is your chance to keep the boat going.",
                "Go to the engine room and use the leather belt on the engine."],
         note="The engine's belt has torn (cur.bit[0].5) and you carry the leather belt."),
    dict(id="c3-drawer", chapter=3, rooms=(4, 5, 6, 7, 8, 9),
         when=lambda s: s.at(4, 4, 15) or s.at(6, 4, 15),
         needs=[("room", 4, "rest room"), ("item", 4, "rum bottle"), ("item", 6, "belt")],
         texts=["The crew's rest room is worth searching.",
                "Downstairs, open the drawer under the bunk and take the rum bottle and the belt."],
         note="Aboard, the rum bottle or the belt still in the rest room drawer."),
    dict(id="c3-mechanic", chapter=3, rooms=None,
         when=lambda s: s.has(4) and s.chr_room(4) == 9,
         needs=[("item", 4, "rum bottle"), ("chr", 4, "mechanic"), ("room", 9, "stern deck")],
         texts=["The mechanic is fond of his drink. Use that.",
                "From the forward deck, throw the rum bottle into the water while the mechanic "
                "is on the stern deck: he'll dive in after it."],
         note="Rum bottle carried, the mechanic on the stern deck."),
    dict(id="c3-stay-hidden", chapter=3, rooms=(4, 5, 6, 7, 8, 9),
         when=lambda s: True,
         needs=[("room", 8, "forward deck")],
         texts=["Stay out of sight and let time pass in your hiding places.",
                "Hide in the engine room closet or behind the fish boxes and wait. Around "
                "midnight, listen at the radio room door. When the boat is back at quay 19, "
                "dive off at once."],
         note="Aboard, nothing more specific to do."),

    # Chapter 4: the conspiracy (Conspiracy and the floppy disks; the beta has no chapter 4) --
    dict(id="c4-quay", chapter=4, rooms=(22, 23),
         when=lambda s: True,
         needs=[("room", 22, "quay 19"), ("room", 30, "KGB building")],
         texts=["Don't hang around the quay: they'll be looking for you.",
                "Leave at once and take a cab to Department 7."],
         note="At quay 19."),
    dict(id="c4-follow", chapter=4, rooms=(30, 31),
         when=lambda s: not s.visited(14),
         needs=[("room", 30, "KGB building"), ("room", 14, "Progress of Mankind Street")],
         texts=["Someone important will drive out of that garage this morning.",
                "Wait outside until Agabekov's car leaves the garage (around 9:15), then hail a "
                "cab at once and follow him."],
         note="At Department 7, the institute not found yet (Agabekov leaves at 9:15)."),
    dict(id="c4-cell", chapter=4, rooms=(7,),
         when=lambda s: not s.visited(29),
         needs=[("room", 7, "green room"), ("chr", 5, "Tsibulenko")],
         texts=["Patience. The man behind the glass wants to talk to you.",
                "Cooperate with Tsibulenko and answer him until he unlocks the cell. Then go "
                "through the door on the right."],
         note="In the green padded cell, the laboratory not reached yet."),
    dict(id="c4-lab", chapter=4, rooms=(7, 29),
         when=lambda s: s.visited(29),
         needs=[("room", 29, "laboratory"), ("chr", 5, "Tsibulenko")],
         texts=["Turn the tables on Tsibulenko.",
                "Tell him you don't work with Agabekov. When he retreats into the green room, "
                "press the button on the right of the desk to lock him in.",
                "When he can't breathe, question him over the microphone. Then step into the "
                "green cabinet, and press the desk button again to open the doors."],
         note="In the laboratory, or the green room after it."),
    dict(id="c4-institute", chapter=4, rooms=(14, 15, 16, 17, 18, 19),
         when=lambda s: not s.visited(29),
         needs=[("room", 15, "corridor"), ("room", 19, "room 3"), ("chr", 13, "Litvinov")],
         texts=["Play along: here, you are Rukov and you work with Agabekov.",
                "Give your name and show your ID, and let Director Litvinov tell you everything "
                "from the beginning.",
                "Then take the furthest door on the right, room 3, and step into the green cell. "
                "Cooperate with Tsibulenko until he lets you out."],
         note="At the institute, the laboratory not reached yet."),
    dict(id="c4-golubev", chapter=4, rooms=(14, 15, 16, 17, 18, 19),
         when=lambda s: s.visited(29),
         needs=[("room", 19, "room 3"), ("chr", 12, "patient")],
         texts=["The first of Tsibulenko's patients has something to tell you.",
                "Go back to room 3, talk to the patient and say \"Saliva\". Then leave."],
         note="At the institute after the laboratory."),
    dict(id="c4-address", chapter=4, rooms=None,
         when=lambda s: s.visited(29) and not s.visited(4),
         needs=[("room", 11, "Hotel Gostinitsa"), ("room", 4, "Gorki street")],
         texts=["Someone at your old hotel has an address for you.",
                "Go to Hotel Gostinitsa: the man in the alley tells you where Yakuchev lives. "
                "Go to Gorki Street at once."],
         note="After the institute, Gorki Street not visited yet."),
    dict(id="c4-greenberg", chapter=4, rooms=(4, 5),
         when=lambda s: True,
         needs=[("room", 5, "apartment"), ("chr", 40, "Greenberg")],
         texts=["Greenberg knows more than he lets on. Use what your father told you.",
                "Ask him about \"Memory's bible\", then about \"the Motherland\"."],
         note="At Yakuchev's apartment on Gorki Street."),
    dict(id="c4-secret", chapter=4, rooms=(24, 25, 26),
         when=lambda s: s.has(9),
         needs=[("item", 9, "letter-opener"), ("room", 26, "back of gallery")],
         texts=["The statue's martyr is missing something sharp. And the gallery's lamps are part of it.",
                "Switch off the painting lights in the front room, take the sword out of the statue, "
                "then use the letter-opener on the statue."],
         note="At the gallery with the letter-opener."),
    dict(id="c4-gallery", chapter=4, rooms=(24, 25, 26),
         when=lambda s: s.at(9, 26, 128),
         needs=[("room", 25, "gallery"), ("item", 9, "letter-opener"), ("item", 7, "sword")],
         texts=["The gallery hides more than paintings. Get the staff out of the way first.",
                "Talk to the director; when she is called away, hide in the closet until the "
                "room is empty. Then switch off the painting lights.",
                "Round the corner, take the letter-opener from the desk and the sword from the "
                "statue."],
         note="At the gallery, the letter-opener still on the desk (link 128)."),
    dict(id="c4-end", chapter=4, rooms=(26, 27),
         when=lambda s: not s.at(9, 26, 128) and not s.has(9),
         needs=[("room", 27, "cell"), ("chr", 16, "Vovlov")],
         texts=["Whatever Vovlov orders, remember whose side you're on.",
                "Inspect the man in the cell. When Vovlov tells you to shoot him, refuse.",
                "When Uncle Vanya and Yegor knock Vovlov down, pick up the pistol and use it on "
                "Vovlov."],
         note="Through the secret door."),
]


def describe(h):
    """One hint, as `py -3 -m kgb hints` lists it."""
    rooms = h.get("rooms")
    where = "anywhere" if rooms is None else "rooms " + ", ".join(str(r) for r in rooms)
    if rooms is not None and len(rooms) > 8:
        where = "rooms %d-%d" % (min(rooms), max(rooms))
    lines = ["%s  (chapter %d, %s)" % (h["id"], h["chapter"], where), "    " + h.get("note", "")]
    lines += ["    %d. \"%s\"" % (k + 1, t) for k, t in enumerate(h["texts"])]
    return "\n".join(lines)


class Hints:
    """The hints of the chapter being played, and how far each has been given."""

    def __init__(self, eng):
        self.eng = eng
        self.chapter = eng.chapter
        self.level = {}                              # id -> index of the last text given
        self.active = [h for h in HINTS if h["chapter"] == self.chapter and self.fits(h)]

    def fits(self, h):
        """The rooms, items and characters this hint relies on have the names it expects."""
        for kind, n, name in h.get("needs", []):
            try:
                if kind == "room":
                    have = self.eng.room_name(n)
                else:
                    have = self.eng.name(V.ITEM if kind == "item" else V.CHR, n, article=False)
            except Exception:
                return False
            if have != name:
                return False
        return True

    def pick(self):
        """The hint that fits the game as it stands, or None."""
        s = View(self.eng.vm)
        for h in self.active:
            rooms = h.get("rooms")
            if rooms is not None and s.room not in rooms:
                continue
            try:
                if h["when"](s):
                    return h
            except Exception:
                continue
        return None

    def ask(self):
        """The text to show now: the next level of the hint that fits."""
        h = self.pick()
        if h is None:
            return NOTHING
        k = self.level.get(h["id"], -1) + 1
        k = min(k, len(h["texts"]) - 1)
        self.level[h["id"]] = k
        return h["texts"][k]
