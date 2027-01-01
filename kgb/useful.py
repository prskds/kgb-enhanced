"""Which actions do something: the port's own, for the bar of actions a tap opens on a phone, and
for the lit buttons of the right-click square.

Each action is tried on a copy of the game's memory, where nobody sees it, and what came of it is
looked at: words, a talk, a way out, something found or changed. Left out are the script's stock
answers ("You'll have to try something else."), and what would come whatever one did (the punk
walks out), which says nothing about the action. What could be a danger is not left out and not
marked; doors can always be listened and knocked at, as hiding that would tell that nobody is in."""
import copy
import random

from . import vm as V

DOOR = 0x10                                           # a link's type (+5)
FOUND, HIDDEN = 0x45, 0x40                            # cur: a search turned something up; the link hidden behind
# The script's answers to what makes no sense, besides its lists of them (Hooks.say_at): phrases.
STOCK = {3943, 3944, 3243, 3244}                      # nobody answers; you hear nothing special; no one opens doors for you
STOCK_IN = {1: {120, 121, 2051, 2216, 2233}}          # touch nothing; no authorization; talking to a telephone or
PHONES = {3885, 3894}                                 # a portrait; no one on the line. The same in chapters 2 to 4
ORDER = (V.TALK, V.GO, V.USE, V.INSPECT, V.LISTEN, V.KNOCK, V.HIDE_BEHIND, V.MOVE, V.FIGHT)


def outcome(vm, chapter, verb, kind, n):
    """What doing it would bring, as a set; the game stays as it is."""
    vm._order()                                       # (made once, for all the copies)
    m = copy.copy(vm)
    m.data, m.carry, m.hooks, m.rng = bytearray(vm.data), dict(vm.carry), V.Hooks(), random.Random(1)
    try:
        m.act(verb, kind, n)
    except Exception:                                 # not to be told from here: as if it did something
        return {"?"}
    stock = STOCK | STOCK_IN.get(chapter, PHONES)
    out = set()
    for what in m.hooks.log:
        if what[0] == "say":
            if what[1] and what[1] not in stock:
                out.add(what[:2])
        elif what[0] not in ("say_at", "say_var"):
            out.add(what[:2])
    if m.choices():
        out.add("talk")
    if m.cur_byte(FOUND) and not vm.cur_byte(FOUND):
        out.add("found")
    if kind == V.LINK and m.field(4, n, 0) != vm.field(4, n, 0):
        out.add("changed")                            # a light switched, without a word
    if verb == V.HIDE_BEHIND:                         # out of sight, or not
        return {"hidden"} if m.cur_byte(HIDDEN) and m.cur_byte(HIDDEN) != vm.cur_byte(HIDDEN) else set()
    if verb == V.FIGHT and "talk" not in out and all(
            m.field(1, n, at) == vm.field(1, n, at) for at in (1, V.CHR_ROOM, V.CHR_SPRITE, V.CHR_SPRITE + 1)) \
            and not any(w[0] in ("wait", "travel") for w in out):
        return set()                                  # only told off for the idea
    return out


def useful(vm, chapter, kind, n, best):
    """The verbs worth offering on a target, `best` (the smart pointer's) first."""
    verbs = [v for v in vm.verbs_for(kind) if v in ORDER]
    came = {v: outcome(vm, chapter, v, kind, n) for v in verbs}
    anyway = {w for all_ in came.values() for w in all_
              if len(verbs) > 3 and sum(w in c for c in came.values()) * 2 > len(verbs)}
    good = {v for v, c in came.items() if c - anyway} | {V.INSPECT}
    if kind == V.LINK:                                # (one knocks at doors only)
        door = vm.field(4, n, V.LINK_TYPE) == DOOR
        good = good | {V.LISTEN, V.KNOCK} & set(verbs) if door else good - {V.KNOCK}
    if kind == V.CHR and vm.can_carry(n):
        good.add(V.MOVE)
    return [best] + [v for v in ORDER if v in good and v != best]
