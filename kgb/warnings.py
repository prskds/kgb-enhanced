"""Warnings: the port's own one-time nudges, so that a player who misses something easy to
overlook is not left in a game that can no longer be won. They are not in the original.

Every warning is one entry in WARNINGS below: to add one, add an entry; to remove one, delete
it. `py -3 -m kgb warnings` lists them. An entry says:

    id       a short name, kept in saved games once the warning has been given
    chapter  the chapter it belongs to
    when     ("enter", room): on arriving in the room
             ("leave", room): on trying to go through a door out of the room; the player
             stops (the move does not happen), and the next try goes through
    unless   names of conditions (CONDITIONS below) that make it unnecessary: while one
             holds, nothing is said and the warning stays unused
    needs    (kind, number, name) the warning relies on, "room" or "item": it is left out of a
             copy where that number has another name
    text     what is shown, as narration
    note     why it is there (for the list)

Each warning is given at most once per game (restarting the chapter or a new game starts over;
saved games keep which were given). The numbers used here are the same in all three releases
(Conspiracy, the floppy disks, the beta)."""
from . import vm as V

FORGOT = "You stop, suddenly feeling as though you forgot something."

WARNINGS = [
    dict(id="golitsin-watched", chapter=1, when=("enter", 49),
         needs=[("room", 49, "Golitsin's office")],
         text="You feel distinctly as if someone is watching you.",
         note="Golitsin's window shows someone staring out, but few players look at it."),
    dict(id="golitsin-matches", chapter=1, when=("leave", 49), unless=["has-matches"],
         needs=[("room", 49, "Golitsin's office"), ("item", 28, "the matches")],
         text=FORGOT,
         note="Leaving Golitsin's office without the matches makes the game unwinnable later."),
    dict(id="vanya-dollars", chapter=1, when=("leave", 37), unless=["has-bedroom-dollars"],
         needs=[("room", 37, "living room"), ("room", 41, "bedroom")],
         text=FORGOT,
         note="Leaving Uncle Vanya's apartment without the 60 dollars in your bedroom."),
]

PASSAGES = (0x10, 0x3C)                 # link types one walks out through: doors and stairs
                                        # (not 0x39: Golitsin's window is one)
MATCHES = 28
BEDROOM, BEDROOM_DOLLARS = 41, 104      # the bedroom, and its container holding the 60 dollars
FOUND_MONEY = 3                         # the item that is money found, before it is taken


def _has_matches(vm):
    """The matches have left Golitsin's office (taken, or moved by the script)."""
    return vm.field(3, MATCHES, V.ITEM_OWNER) == V.CARRIED or vm.field(3, MATCHES, V.ITEM_ROOM) != 49


def _has_bedroom_dollars(vm):
    """The bedroom's container is empty and the money found there is not left lying."""
    if vm.field(4, BEDROOM_DOLLARS, 14, True):
        return False
    left = vm.field(3, FOUND_MONEY, 14, True) and not vm.field(3, FOUND_MONEY, V.ITEM_OWNER)
    return not (left and vm.field(3, FOUND_MONEY, V.ITEM_ROOM) == BEDROOM)


CONDITIONS = {"has-matches": _has_matches, "has-bedroom-dollars": _has_bedroom_dollars}


def describe(w):
    """One warning, as `py -3 -m kgb warnings` lists it."""
    kind, room = w["when"]
    where = "on entering" if kind == "enter" else "on leaving"
    name = next((n for k, r, n in w.get("needs", []) if k == "room" and r == room), "")
    unless = (", unless " + ", ".join(w["unless"])) if w.get("unless") else ""
    return "%s  (chapter %d, %s room %d%s%s)\n    \"%s\"\n    %s" % (
        w["id"], w["chapter"], where, room, " " + name if name else "", unless,
        w["text"], w.get("note", ""))


class Warnings:
    """The warnings of the chapter being played, and which have been given."""

    def __init__(self, eng):
        self.eng = eng
        self.given = set()
        self.active = []

    def start_chapter(self, chapter, given=()):
        self.given = set(given)
        self.active = [w for w in WARNINGS if w["chapter"] == chapter and self.fits(w)]

    def fits(self, w):
        """The rooms and items this warning relies on have the names it expects here."""
        for kind, n, name in w.get("needs", []):
            try:
                have = self.eng.room_name(n) if kind == "room" else self.eng.name(V.ITEM, n)
            except Exception:
                return False
            if have != name:
                return False
        return all(c in CONDITIONS for c in w.get("unless", []))

    def _due(self, w):
        return w["id"] not in self.given and not any(CONDITIONS[c](self.eng.vm) for c in w.get("unless", []))

    def entering(self, room):
        """Texts for arriving in `room`."""
        out = []
        for w in self.active:
            if w["when"] == ("enter", room) and self._due(w):
                self.given.add(w["id"])
                out.append(w["text"])
        return out

    def leaving(self, room, link):
        """The text that stops the player going out of `room` through `link`, or None."""
        a, b = self.eng.state.link_ends(link)
        if room not in (a, b) or (b if a == room else a) in (0, room) \
                or self.eng.vm.field(4, link, V.LINK_TYPE) not in PASSAGES:
            return None                                   # not a way out of this room
        for w in self.active:
            if w["when"] == ("leave", room) and self._due(w):
                self.given.add(w["id"])
                return w["text"]
        return None
