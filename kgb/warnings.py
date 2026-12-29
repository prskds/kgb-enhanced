"""Warnings: the port's own one-time nudges, so that a player who misses something easy to
overlook is not left in a game that can no longer be won. They are not in the original.

Every warning is one entry in WARNINGS below: to add one, add an entry; to remove one, delete
it. `py -3 -m kgb warnings` lists them. An entry says:

    id       a short name, kept in saved games once the warning has been given
    chapter  the chapter it belongs to
    when     ("enter", room): on arriving in the room
             ("leave", room): on trying to go through a door out of the room; the player
             stops (the move does not happen), and the next try goes through
             ("leave", room, link): the same, through that door only (or a tuple of doors)
             ("say", phrase, room, link): in place of the script's own line `phrase`, said
             in that room about that link (or in that room, or anywhere: leave them off);
             every time, as the line would be (not kept)
             ("after", phrases): following any of the script's own lines `phrases` (a tuple);
             every time too
    always   True: part of the story, not a nudge; the Warnings setting does not turn it off
    first    True: on arriving only if the player has not been in the room before
    only     names of conditions (CONDITIONS below) that must all hold for it to be given
    unless   names of conditions that make it unnecessary: while one holds, nothing is said
             and the warning stays unused
    needs    (kind, number, name) the warning relies on, "room", "item", "link" or "chr": it is left out of a
             copy where that number has another name
    text     what is shown, as narration
    note     why it is there (for the list)

Each warning is given at most once per game (restarting the chapter or a new game starts over;
saved games keep which were given). The numbers used here are the same in all three releases
(Conspiracy, the floppy disks, the beta)."""
from . import vm as V

FORGOT = "You stop, suddenly feeling as though you forgot something."

WARNINGS = [
    dict(id="golitsin-watched", chapter=1, when=("enter", 49), first=True,
         needs=[("room", 49, "Golitsin's office")],
         text="You feel distinctly as if someone is watching you.",
         note="Golitsin's window shows someone staring out, but few players look at it."),
    dict(id="golitsin-matches", chapter=1, when=("leave", 48, 137),
         only=["office-seen", "sister-gone"], unless=["has-office-things"],
         needs=[("room", 48, "17 red october street"), ("room", 49, "Golitsin's office"),
                ("item", 28, "the matches"), ("item", 29, "the recorder"),
                ("link", 137, "the exit"), ("link", 144, "the drawer"), ("chr", 1, "woman")],
         text=FORGOT,
         note="Leaving 17 Red October Street without the matches, or without the recorder from "
              "the locked drawer (opened with the guard's small key), once Golitsin's sister "
              "has come and gone (earlier, it would seem to be about her): the game cannot be "
              "won later."),
    dict(id="vanya-dollars", chapter=1, when=("leave", 37, 76), unless=["has-bedroom-dollars"],
         needs=[("room", 37, "living room"), ("room", 41, "bedroom"), ("link", 76, "the front door")],
         text=FORGOT,
         note="Leaving Uncle Vanya's apartment by the front door without the 60 dollars in "
              "your bedroom."),
    dict(id="kursk-cocaine-club", chapter=1, when=("leave", 24, 58), only=["cocaine-unflushed"],
         needs=[("room", 24, "landing"), ("room", 29, "living room"), ("item", 6, "the small clear plastic bag"),
                ("link", 58, "the door 8")],
         text="You hear a suspicious noise from the Enthusiastic Progress Club.",
         note="Going into apartment 8 while the cocaine from the club toilet is still around "
              "(carried, lying somewhere, left in the trash can, or found by the gang): once "
              "Verto has it, calling Rita later is fatal."),
    dict(id="kursk-cocaine-toilet", chapter=1, when=("leave", 33, 62), only=["cocaine-found"],
         needs=[("room", 33, "toilet"), ("item", 6, "the small clear plastic bag"),
                ("link", 62, "the door")],
         text="It would be irresponsible to leave drugs where anyone can find them!",
         note="Leaving the club toilet with the cocaine taken from the trash can but not "
              "flushed away."),
    dict(id="kursk-clipboard", chapter=1, when=("leave", 14, (35, 38)), unless=["has-clipboard"],
         needs=[("room", 14, "office"), ("room", 34, "office"), ("item", 36, "the clipboard"),
                ("link", 35, "the door"), ("link", 38, "the door"), ("link", 45, "the stairs")],
         text="You pause before exiting, distinctly feeling as though you have overlooked something.",
         note="Leaving the store room next to the beer bar (to the bar or the street, not up the "
              "stairs) while the clipboard is still in the bar office's cupboard upstairs."),
    dict(id="meatshop-alarm", chapter=1, when=("leave", 15, 46), unless=["alarm-off", "alarm-set-off"],
         needs=[("room", 15, "meatshop"), ("room", 16, "cold-room"), ("link", 46, "the door"),
                ("link", 161, "the cash desk")],
         text="You pause, noticing a red alarm diode flicker in the room.",
         note="Opening the meat shop's cold-room door (the carcasses) before the switch at the "
              "cash desk is turned on (its diode red): the alarm brings the gang a minute later."),
    dict(id="meatshop-alarm-set-off", chapter=1, when=("enter", 16), only=["alarm-set-off"],
         needs=[("room", 15, "meatshop"), ("room", 16, "cold-room")],
         text="You hear a faint beeping sound as the door closes.",
         note="In the cold room with the alarm set off (gone through the door anyway): the "
              "gang comes in a minute."),
    dict(id="meatshop-alarm-left-off", chapter=1, when=("leave", 17, 9), only=["alarm-off"],
         needs=[("room", 15, "meatshop"), ("room", 17, "room"), ("link", 9, "the door"),
                ("link", 161, "the cash desk")],
         text="Intuition tells you to leave the meatshop as you had found it",
         note="Leaving the meat shop (by the back door: the front one stays locked) with the "
              "cold-room door's alarm still switched off at the cash desk."),
    dict(id="rita-spared", chapter=1, when=("say", 2971, 32), only=["rita-spared"], always=True,
         needs=[("room", 32, "stuffy room"), ("chr", 59, "man in denim"), ("chr", 60, "young lady")],
         text="The American is trying to kill me!",
         note="In the cell, Rita shouting for Verto: \"Hey, Verto! They're going to kill me!\" "
              "only if you agreed to break her neck; if you said \"Let her go.\", she blames the "
              "American alone."),
    dict(id="sytenko-frightened", chapter=1, when=("say", 2840, 24, 56),
         only=["alarm-set-off"], unless=["sytenko-done"],
         needs=[("room", 24, "landing"), ("link", 56, "the door 6")],
         text="You hear frightened murmuring, but no one answers the door.",
         note="Knocking at Sytenko's door (apartment 6) after the meat shop's alarm went off: "
              "the script's \"No answer.\" (he no longer opens) says why."),
    dict(id="chapkin-distraction", chapter=2, when=("after", (1848, 1849, 1859)),
         unless=["distraction-ready"],
         needs=[("room", 1, "room 205"), ("room", 2, "bathroom"), ("chr", 15, "Chapkin"),
                ("item", 27, "the listening device"), ("item", 9, "the headphones")],
         text="Perhaps you should have set up a distraction ahead of time!",
         note="Killed by Chapkin in your hotel room with nothing ready to distract him: telling "
              "him you are ready to talk only starts the recorder if it was left in the bedroom, "
              "on voice-activated playback, without the headphones."),
]

PASSAGES =(0x10, 0x3C)                 # link types one walks out through: doors and stairs
                                        # (not 0x39: Golitsin's window is one)
MATCHES = 28
RECORDER = 29                           # the micro-cassette recorder, in the office's locked drawer
GOLITSIN_OFFICE = 49
SISTER = 1                              # Golitsin's sister
COCAINE, VERTO, TRASHCAN, TOILET = 6, 58, 65, 33
DEAL_DONE = 0x1E                   # cur + this, low nibble: the punk has brought it (L439e)
CLIPBOARD, BAR_OFFICE = 36, 34          # the clipboard, in the bar office's left cupboard
BEDROOM, BEDROOM_DOLLARS = 41, 104      # the bedroom, and its container holding the 60 dollars
FOUND_MONEY = 3                         # the item that is money found, before it is taken
RECEIVER, HEADPHONES, HOTEL_ROOM = 27, 9, 1     # chapter 2: the recorder-receiver, what plugs into it
PLUGGED_IN = 255                        # the headphones' owner while they are in the receiver


def _has_matches(vm):
    """The matches have left Golitsin's office (taken, or moved by the script)."""
    return vm.field(3, MATCHES, V.ITEM_OWNER) == V.CARRIED or vm.field(3, MATCHES, V.ITEM_ROOM) != 49


def _has_recorder(vm):
    """The recorder has left Golitsin's office (taken from the drawer, or moved by the script)."""
    return vm.field(3, RECORDER, V.ITEM_OWNER) == V.CARRIED or \
        vm.field(3, RECORDER, V.ITEM_ROOM) != GOLITSIN_OFFICE


def _has_office_things(vm):
    """Both the matches and the recorder have left Golitsin's office."""
    return _has_matches(vm) and _has_recorder(vm)


def _distraction_ready(vm):
    """The recorder will play in the bedroom at the word "talk", as the script tests it when you
    tell Chapkin you are ready to (condition 4 of his talk): it is there, not recording (bit 4),
    on voice-activated playback (word 7), with no headphones plugged in."""
    return vm.field(3, RECEIVER, V.ITEM_ROOM) == HOTEL_ROOM and \
        not vm.field(3, RECEIVER, 0) & 0x08 and bool(vm.field(3, RECEIVER, 14, True)) and \
        vm.field(3, HEADPHONES, V.ITEM_OWNER) != PLUGGED_IN


def _alarm_off(vm):
    """The switch at the meat shop's cash desk is on, its diode red (cur.nib[0x17].lo: choice
    203): the cold-room door's alarm is off."""
    return bool(vm.cur_byte(0x17) & 0x0F)


def _alarm_set_off(vm):
    """The cold-room door's alarm has already gone (cur.nib[0x12].hi, set with event 33)."""
    return bool(vm.cur_byte(0x12) >> 4)


def _rita_spared(vm):
    """In the cell you answered "Let her go." (phrase 2969, marked as said when chosen; the
    script only records it, as cur.bit[0x5].4, after Rita's shout)."""
    return bool(vm.get(0xA000 | 2969))


def _sytenko_done(vm):
    """You left Sytenko a broken man (cur.bit[0x5].3): his door is silent for that."""
    return bool(vm.cur_byte(0x05) & 0x10)


def _has_clipboard(vm):
    """The clipboard has left the bar office (taken, or moved by the script)."""
    return vm.field(3, CLIPBOARD, V.ITEM_OWNER) == V.CARRIED or \
        vm.field(3, CLIPBOARD, V.ITEM_ROOM) != BAR_OFFICE


def _has_bedroom_dollars(vm):
    """The bedroom's container is empty and the money found there is not left lying."""
    if vm.field(4, BEDROOM_DOLLARS, 14, True):
        return False
    left = vm.field(3, FOUND_MONEY, 14, True) and not vm.field(3, FOUND_MONEY, V.ITEM_OWNER)
    return not (left and vm.field(3, FOUND_MONEY, V.ITEM_ROOM) == BEDROOM)


def _office_seen(vm):
    """The player has been in Golitsin's office (room bit 0, set when a room is loaded)."""
    return bool(vm.field(2, GOLITSIN_OFFICE, 0) & 0x80)


def _sister_gone(vm):
    """Golitsin's sister has come (her bit 2, set as she arrives: @0x3861) and gone (her room
    0, as she leaves with her goodbye: @0x5504)."""
    return bool(vm.field(1, SISTER, 0) & 0x20) and not vm.field(1, SISTER, V.CHR_ROOM)


def _cocaine_unflushed(vm):
    """The cocaine (item 6) is still in the world: carried, lying in a room (the trash can
    included), or taken by the gang (owner Verto: the twin found it, or it was recovered from
    you). Flushing the toilet takes it out of the game (room 0, nobody's). Before the punk's
    visit it is nowhere either, but he comes without you too, and Verto will have it."""
    if not vm.data[vm.cur + DEAL_DONE] & 0xF:
        return True
    owner = vm.field(3, COCAINE, V.ITEM_OWNER)
    return owner in (V.CARRIED, VERTO) or (not owner and vm.field(3, COCAINE, V.ITEM_ROOM) != 0)


def _cocaine_found(vm):
    """The player has the cocaine, or has taken it out of the trash can and left it in the
    toilet (dropped, or put in the bowl without flushing)."""
    owner = vm.field(3, COCAINE, V.ITEM_OWNER)
    if owner == V.CARRIED:
        return True
    return (not owner and vm.field(3, COCAINE, V.ITEM_ROOM) == TOILET
            and vm.field(3, COCAINE, V.ITEM_LINK) != TRASHCAN)


CONDITIONS = {"has-matches": _has_matches, "has-recorder": _has_recorder,
              "has-office-things": _has_office_things,
              "alarm-off": _alarm_off, "alarm-set-off": _alarm_set_off,
              "sytenko-done": _sytenko_done, "rita-spared": _rita_spared,
              "has-clipboard": _has_clipboard, "has-bedroom-dollars": _has_bedroom_dollars,
              "office-seen": _office_seen, "sister-gone": _sister_gone,
              "cocaine-unflushed": _cocaine_unflushed,
              "cocaine-found": _cocaine_found, "distraction-ready": _distraction_ready}


def describe(w):
    """One warning, as `py -3 -m kgb warnings` lists it."""
    kind, room = w["when"][:2]
    if kind == "after":
        unless = (", unless " + ", ".join(w["unless"])) if w.get("unless") else ""
        return "%s  (chapter %d, after line %s%s)\n    \"%s\"\n    %s" % (
            w["id"], w["chapter"], " or ".join("%d" % p for p in room), unless,
            w["text"], w.get("note", ""))
    where = ("on first entering" if w.get("first") else "on entering") if kind == "enter" \
        else "on leaving"
    doors = w["when"][2] if len(w["when"]) > 2 else ()
    if kind == "say":
        where = "instead of line %d, in" % room
        room = w["when"][2] if len(w["when"]) > 2 else 0
        doors = w["when"][3] if len(w["when"]) > 3 else ()
    name = next((n for k, r, n in w.get("needs", []) if k == "room" and r == room), "")
    doors = doors if isinstance(doors, tuple) else (doors,)
    door = (" by link " + " or ".join("%d" % d for d in doors)) if doors else ""
    only = (", only if " + ", ".join(w["only"])) if w.get("only") else ""
    unless = (", unless " + ", ".join(w["unless"])) if w.get("unless") else ""
    return "%s  (chapter %d, %s room %d%s%s%s%s)\n    \"%s\"\n    %s" % (
        w["id"], w["chapter"], where, room, " " + name if name else "", door, only, unless,
        w["text"], w.get("note", ""))


class Warnings:
    """The warnings of the chapter being played, and which have been given."""

    def __init__(self, eng):
        self.eng = eng
        self.given = set()
        self.active = []
        self._here = None          # the room arrived in, and whether it was a first visit
        self._first = False

    def start_chapter(self, chapter, given=()):
        self.given = set(given)
        self._here = None
        self.active = [w for w in WARNINGS if w["chapter"] == chapter and self.fits(w)]

    def fits(self, w):
        """The rooms, items, links and characters this warning relies on have the names it
        expects here."""
        for kind, n, name in w.get("needs", []):
            try:
                if kind == "room":
                    have = self.eng.room_name(n)
                elif kind == "chr":
                    have = self.eng.name(V.CHR, n, article=False)
                else:
                    have = self.eng.name(V.ITEM if kind == "item" else V.LINK, n)
            except Exception:
                return False
            if have != name:
                return False
        return all(c in CONDITIONS for c in w.get("unless", []) + w.get("only", []))

    def _due(self, w):
        vm = self.eng.vm
        return w["id"] not in self.given and all(CONDITIONS[c](vm) for c in w.get("only", [])) \
            and not any(CONDITIONS[c](vm) for c in w.get("unless", []))

    def arrived(self, room, seen):
        """Called whenever the game settles (menus open or not): notes a change of room, and
        whether it was the first time there (`seen`: the rooms visited before)."""
        if room != self._here:
            self._here, self._first = room, room not in seen

    def entering(self, room):
        """Texts for arriving in `room`."""
        out = []
        for w in self.active:
            if w["when"] == ("enter", room) and self._due(w) \
                    and (not w.get("first") or (self._here == room and self._first)):
                self.given.add(w["id"])
                out.append(w["text"])
        return out

    def instead(self, phrase, warnings=True):
        """The port's own text in place of the script's line `phrase` here, or None. With
        `warnings` off, only the entries that are part of the story (always=True)."""
        vm = self.eng.vm
        here = (phrase, vm.room, vm.cur_byte(V.CUR_LINK))
        for w in self.active:
            when = w["when"]
            if when[0] == "say" and when[1:] == here[:len(when) - 1] and \
                    (warnings or w.get("always")) and self._due(w):
                return w["text"]
        return None

    def after(self, phrase):
        """The port's own text to follow the script's line `phrase`, or None."""
        return next((w["text"] for w in self.active if w["when"][0] == "after" and
                     phrase in w["when"][1] and self._due(w)), None)

    def leaving(self, room, link):
        """The text that stops the player going out of `room` through `link`, or None."""
        a, b = self.eng.state.link_ends(link)
        if room not in (a, b) or (b if a == room else a) in (0, room) \
                or self.eng.vm.field(4, link, V.LINK_TYPE) not in PASSAGES:
            return None                                   # not a way out of this room
        if self.eng.vm.field(4, link, 0) & 0x04:
            return None                                   # locked: the player goes nowhere
        for w in self.active:
            when = w["when"]
            doors = when[2] if len(when) > 2 else None
            if when[:2] == ("leave", room) and (doors is None or link in
                                                (doors if isinstance(doors, tuple) else (doors,))) \
                    and self._due(w):
                self.given.add(w["id"])
                return w["text"]
        return None
