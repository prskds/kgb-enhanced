"""Chapter script interpreter: runs CHAPnX.SQX the way KGBPRG.EXE does (see docs/FORMATS.md).

The machine owns the script file as a bytearray: bytecode and the whole mutable game state.
Things the engine must show or do (dialogue, room changes, music, character moves) come out
through `Machine.hooks`; nothing here draws.

Traced: script_run_blocks @0x306d (blocks, IF/ELSE/ENDIF), script_eval_cond @0x3580,
op handlers @0x317f-0x3534, get_var @0x375c / set_var @0x385a, choices @0x2710/op_05,
the event scheduler @0x2fa8, the cursor's choice of verb @0x2c9b.

Verbs (cur[0x46]) are numbered like their names in the phrase book (phrase 0xd34 + verb:
"Inspect", "Talk to", "Go through", ...). Each script section handles the verbs on one kind of
target: section 1 characters, 2 the room itself, 3 inventory items, 4 links (doors and room
objects); section 0 runs on room entry. The target goes in cur_chr / cur_t3 / cur_link (0x28,
0x2a, 0x2b); with an item in hand the item goes in cur_t3 and the target in the second set
(cur_chr2 0x2c, cur_t32 0x2e, cur_link2 0x2f). Still unknown: the exact effect of op 16 (move),
23 (wait), 24/25, and how end code 1 after `say speaker=n` starts a conversation.
"""
import random
import struct

from .script import ELSE, ENDIF, IF, Script

# Current-state record (header [0x10]) byte offsets.
CUR_CHR, CUR_ROOM, CUR_T3, CUR_LINK = 0x28, 0x29, 0x2A, 0x2B
CUR_CHR2, CUR_T32, CUR_LINK2 = 0x2C, 0x2E, 0x2F
TRAVEL_ROOM = 0x2D        # writing it moves the player there (set_var @0x3928 -> 0x4a79)
DAY, HOUR, MINUTE, SECOND = 0x35, 0x36, 0x37, 0x38
END_CODE = 0x39
NEXT_CHAPTER = 0x3A       # set to leave the chapter: a chapter number, or 252 new game,
                          # 253 restore, 254 restart this chapter, 255 quit (main loop @0x002b)
CARRY = 0x67              # the byte one chapter hands the next (with next_chapter)
BACKTRACK = 0x34          # writing it keeps the game as it is now in memory (@0x3a50 -> sub_1e51);
                          # next_chapter 253 goes back there (sub_1f8f)
SOUND = 0x52              # bit 0 music on, bit 4 sound on (the settings menu); writing it
                          # starts the next tune or stops the music (set_var @0x395d)
VERB = 0x46               # the verb being performed; sections 1-4 dispatch on it
TALK_FLAG = 0x44          # set by the Talk handler: the program then opens the talk menu

# Verbs: phrase 0xd34 + n is the verb's name.
INSPECT, TALK, GO, USE, MOVE, FIGHT, LISTEN, KNOCK, HIDE_BEHIND, TAKE = range(10)
WAIT = 11                 # the hourglass (section 0)
DESTROY, DROP, PUT_IN, PUT_ON, USE_ON, GIVE, POCKET = 10, 14, 15, 16, 17, 18, 19
THROW_IN = 36
BODY_INTO, BODY_ONTO, BODY_THROUGH, BODY_UP, BODY_DOWN, BODY_ALONG, BODY_AROUND, LEAVE_BODY = range(24, 32)
HELD_VERBS = {DROP, PUT_IN, PUT_ON, USE_ON, GIVE, POCKET, 34, THROW_IN}   # names with <1ffa>: the item
VERB_GO = GO
VERB_PHRASE = 0xD34

# Kinds of target, with the script section that handles them and the target's cur slot.
CHR, ROOM, ITEM, LINK = "chr", "room", "item", "link"
SECTION = {CHR: 1, ROOM: 2, ITEM: 3, LINK: 4}
SLOT = {CHR: CUR_CHR, ROOM: CUR_ROOM, ITEM: CUR_T3, LINK: CUR_LINK}

CARRIED = 250             # item record byte 5: the player has it (else: the character holding it)

# Record fields (16-byte records; k = 1 characters, 3 items, 4 links).
CHR_ROOM, CHR_SPRITE = 4, 12                    # byte, word
ITEM_ROOM, ITEM_LINK, ITEM_OWNER, ITEM_TYPE, ITEM_NAME = 3, 4, 5, 6, 8
LINK_A, LINK_B, LINK_TYPE = 3, 4, 5

CHOICE_BASE = 0x220       # 6-byte choice entries: level, flags (bit 7 offered), text offset, handler


def cur_ref(off):
    """Variable reference of a byte in the current-state record."""
    return off + 0x58


class Hooks:
    """Override in the engine. Defaults record what happened (useful in tests)."""

    def __init__(self):
        self.log = []

    # `more`: the sentence goes on (say flag 0xa2); the next piece is appended to it.
    # `narration`: phrase ref bit 12 (red box at the top); otherwise speech by cur_chr (@0x424d).
    def say(self, phrase, speaker, more=False, narration=False):
        self.log.append(("say", phrase, speaker))

    def say_at(self, offset, speaker, more=False, narration=False):
        self.log.append(("say_at", offset, speaker))

    def say_var(self, value, more=False):
        self.log.append(("say_var", value))

    def travel(self, room):
        self.log.append(("travel", room))

    def music(self, flags):
        """cur[0x52] was written (the settings menu): bit 0 music on."""
        self.log.append(("music", flags))

    def backtrack_point(self):
        """cur[0x34] was written: keep the game as it is now, to come back to after a failure."""
        self.log.append(("backtrack_point",))

    def move(self, *args):
        self.log.append(("move", args))

    def moved(self, who, old, room):
        """Character `who` went from room `old` to `room` (0 = nowhere), by op 16 or by writing
        his room: the original draws it there and then (@0x48bf)."""

    def place(self, *args):
        self.log.append(("place", args))

    def remove(self, *args):
        self.log.append(("remove", args))

    def wait(self, n):
        self.log.append(("wait", n))

    def reply(self, phrase):
        """The player picked conversation reply / topic `phrase`."""
        self.log.append(("reply", phrase))


class Stop(Exception):
    pass


class Machine:
    MAX_STEPS = 200000

    def __init__(self, script, hooks=None, rng=None, texts=None):
        """`texts`: the chapter's PhraseBook, for the menu texts of conversation choices (PHZ
        offsets of phrases); without it they hold phrase numbers."""
        if not isinstance(script, Script):
            script = Script(script)
        self.script = script
        self.texts = texts
        self.room_zones = None    # room -> zone action words (from the .PAC), for op 16
        self.talking, self.conv_rec, self.conv_level = None, None, 0
        self.carrying = 0         # the body being dragged (KGBPRG [0x295])
        self.carry = {}           # chapter -> byte handed to it (KGBPRG [0x8b7 + chapter])
        self._conversations = 0
        self.data = bytearray(script.data)
        self.h = script.header
        self.cur = self.h[8]
        self.hooks = hooks or Hooks()
        self.rng = rng or random.Random()
        self._select = None

    # ---- raw state ----
    def cur_byte(self, off):
        return self.data[self.cur + off]

    @property
    def room(self):
        """The room the player is in: cur+0x2d, which only moving writes (@0x4ab1 sets both).
        A script may borrow cur+0x29 (cur_room) as an index for a while and put it back from
        cur+0x2d (playing the recorder, chapter 2, L7f33: recording n's record is room[n])."""
        return self.cur_byte(TRAVEL_ROOM) or self.cur_byte(CUR_ROOM)

    @property
    def clock(self):
        return tuple(self.data[self.cur + DAY:self.cur + SECOND + 1])

    # ---- variables (get_var @0x375c) ----
    def _record(self, k, lo):
        if lo >= 0xFE:
            lo = self.data[self.cur + 0x27 + k + (lo - 0xFE) * 4]
        return self.h[8 + k] + lo * 16

    def get(self, ref):
        k = ref >> 13
        d = self.data
        if k >= 6:
            return ref & 0x1FFF
        if k == 5:
            v = d[self.h[13] + (ref & 0xFFF)]
            return v & (0x80 if ref & 0x1000 else 0x7F)
        lo, hi = ref & 0xFF, ref >> 8
        if k == 0:
            if lo < 0x40:
                return 1 if d[self.cur + (lo >> 3)] & (0x80 >> (lo & 7)) else 0
            if lo < 0x80:
                n = lo - 0x30
                b = d[self.cur + (n >> 1)]
                return b & 0xF if n & 1 else b >> 4
            if lo < 0xC0:
                return d[self.cur + lo - 0x58]
            return struct.unpack_from("<H", d, self.cur + (lo - 0xC0) * 2 + 0x68)[0]
        base = self._record(k, lo)
        kind, f = (hi >> 3) & 3, hi & 7
        if kind == 0:
            return 1 if d[base] & (0x80 >> f) else 0
        if kind == 1:
            b = d[base + (f >> 1)]
            return b & 0xF if f & 1 else b >> 4
        if kind == 2:
            return d[base + f]
        return struct.unpack_from("<H", d, base + f * 2)[0]

    def set(self, ref, value):
        k = ref >> 13
        d = self.data
        value &= 0xFFFF
        if k >= 6:
            return
        if k == 5:
            d[self.h[13] + (ref & 0xFFF)] = value & 0xFF
            return
        lo, hi = ref & 0xFF, ref >> 8
        if k == 0:
            if lo < 0x40:
                self._set_bit(self.cur + (lo >> 3), lo & 7, value)
            elif lo < 0x80:
                n = lo - 0x30
                self._set_nibble(self.cur + (n >> 1), n & 1, min(value, 0xF))
            elif lo < 0xC0:
                self._set_cur_byte(lo - 0x58, 0xFF if value > 0xFF else value)
            else:
                struct.pack_into("<H", d, self.cur + (lo - 0xC0) * 2 + 0x68, value)
            return
        base = self._record(k, lo)
        kind, f = (hi >> 3) & 3, hi & 7
        if kind == 0:
            self._set_bit(base, f, value)
        elif kind == 1:
            self._set_nibble(base + (f >> 1), f & 1, min(value, 0xF))
        elif kind == 2:
            if k == 1 and f == CHR_ROOM and value <= 0xFF:
                self.move(lo, value)                 # @0x3ad4 -> 0x479c: as op 16 does
            else:
                d[base + f] = 0xFF if value > 0xFF else value
        else:
            struct.pack_into("<H", d, base + f * 2, value)

    def _set_bit(self, at, bit, value):
        if value:
            self.data[at] |= 0x80 >> bit
        else:
            self.data[at] &= ~(0x80 >> bit) & 0xFF

    def _set_nibble(self, at, low, value):
        b = self.data[at]
        self.data[at] = (b & 0xF0) | value if low else (b & 0x0F) | (value << 4)

    def _set_cur_byte(self, off, value):
        d, c = self.data, self.cur
        # clock fields carry over (@0x39dc): seconds and minutes wrap at 60, hours at 24
        while off in (SECOND, MINUTE, HOUR):
            limit = 24 if off == HOUR else 60
            if value < limit:
                break
            d[c + off] = value - limit
            off -= 1
            value = d[c + off] + 1
        d[c + off] = value
        if off == TRAVEL_ROOM and value:
            # @0x3928 -> @0x4a79: the player is in the new room at once (later lines of the same
            # script test room[cur]); the engine draws it and runs its room script afterwards
            d[c + CUR_ROOM] = value
            self._load_room()
            self.hooks.travel(value)
        elif off == SOUND:
            self.hooks.music(value)
        elif off == BACKTRACK:
            self.hooks.backtrack_point()
        elif off == NEXT_CHAPTER and value <= 200:
            # @0x3a30: cur[0x67] is handed to chapter `value` (start_chapter puts it back, @0x16ad)
            self.carry[value] = d[c + CARRY]

    # ---- conditions (@0x3580) ----
    def _test(self, c):
        kind = c.t & 7
        a = self.get(c.a)
        if kind == 0:
            return a == 0
        if kind == 1:
            return a != 0
        b = c.b if c.t & 8 else self.get(c.b)
        if kind == 2:
            return a == b
        if kind == 3:
            return a != b
        if kind == 4:
            return a > b
        if kind == 5:
            return a < b
        if kind == 6:
            return self._random(a) <= b
        return False

    def eval_conds(self, conds):
        i, n = 0, len(conds)
        while i < n:
            c = conds[i]
            if c.t & 0x20:                      # bracketed group
                is_or = bool(c.t & 0x10)
                res = self._test(c)
                while conds[i].t & 0x20 and i + 1 < n:
                    i += 1
                    r = self._test(conds[i])
                    res = (res or r) if is_or else (res and r)
                last = conds[i]
            else:
                res, last = self._test(c), c
            i += 1
            if res:
                if last.t & 0x10:
                    return True
            elif not (last.t & 0x10 and i < n):
                return False
        return True

    def _random(self, n):
        return self.rng.randrange(n) if n else 0

    # ---- running ----
    def _skip_false(self, idx, blocks):
        """From an IF that failed: the next ELSE at this level (run it), or ENDIF (run it)."""
        depth = 0
        for j in range(idx + 1, len(blocks)):
            hdr = blocks[j].header
            if hdr & ENDIF:
                if depth == 0:
                    return j, True
                depth -= 1
            if hdr & ELSE and depth == 0:
                return j, False
            if hdr & IF:
                depth += 1
        return len(blocks), True

    def _skip_else(self, idx, blocks):
        """Reaching an ELSE from the true branch: skip to its ENDIF (script_prefix @0x369f)."""
        depth = 1 if blocks[idx].header & IF else 0
        for j in range(idx + 1, len(blocks)):
            hdr = blocks[j].header
            if hdr & ENDIF:
                if depth == 0:
                    return j
                depth -= 1
            if hdr & IF:
                depth += 1
        return len(blocks)

    identified = False      # see _identify

    def _identify(self):
        """The floppy release's chapter 1: the program asked for numbers out of the printed manual
        (KGBDISK sub_1740) and the script compares them with its links' +6: cur+0x47 with link
        cur[0x31], cur+0x43 with link cur[0x3d]; a wrong one is "You are not Rukov!" and the end.
        The port doesn't ask: both are always right. (The script also uses cur+0x43 for
        something else, so this is done before every run.)"""
        for question, answer, link in ((0x31, 0x47, 2), (0x3D, 0x43, 1)):
            self.data[self.cur + question] = link
            self.data[self.cur + answer] = self.field(4, link, 6)

    def run(self, addr, reset_choices=True):
        """Run the script from `addr` until it ends. Returns the end code (cur+0x39) or None."""
        if reset_choices:
            self.reset_choices()
        if self.identified:
            self._identify()
        order = self._order()
        stack = []
        idx, op_i, check_else = order[addr], 0, True
        blocks = self._blocks
        steps = 0
        try:
            while idx < len(blocks):
                b = blocks[idx]
                if op_i == 0:
                    if check_else and b.header & ELSE:
                        idx, check_else = self._skip_else(idx, blocks), True
                        continue
                    check_else = True
                    if b.header & IF and not self.eval_conds(b.conds):
                        idx, full = self._skip_false(idx, blocks)
                        check_else = full
                        continue
                while op_i < len(b.ops):
                    steps += 1
                    if steps > self.MAX_STEPS:
                        raise RuntimeError("script ran too long (loop?) at %04x" % b.offset)
                    op = b.ops[op_i]
                    op_i += 1
                    jump = self._exec(op, stack, (idx, op_i))
                    if jump is not None:
                        idx, op_i = jump
                        check_else = True
                        break
                else:
                    idx, op_i = idx + 1, 0
        except Stop:
            pass
        return self._after_run()

    def _after_run(self):
        """@0x30b9: an end code with a speaker set starts conversation number <code> with that
        character. Returns the end code (cleared, as the program does) or None."""
        code = self.cur_byte(END_CODE)
        if not code:
            return None
        self.data[self.cur + END_CODE] = 0
        self.data[self.cur + 0x40] = 0
        who = self.cur_byte(CUR_CHR)
        if who:
            self.converse(who, code)
        return code

    def _order(self):
        if not hasattr(self, "_index"):
            self._blocks = [b for _, _, bl in self.script.sections for b in bl]
            self._index = {b.offset: i for i, b in enumerate(self._blocks)}
        return self._index

    def _operands(self, args):
        """Operands read through sub_316c: after a select, only the chosen one."""
        if self._select is None:
            return list(args)
        n, self._select = self._select, None
        return [args[n - 1]] if 1 <= n <= len(args) else []

    def _exec(self, op, stack, here):
        c, a = op.code, op.args
        sel_pending = self._select is not None
        if c in (0, 1):
            for r in self._operands(a):
                self.set(r, 0xFFFF if c == 0 else 0)
        elif c in (17, 18):
            for r in self._operands(a):
                v = self.get(r)
                self.set(r, min(v + 1, 0xFFFF) if c == 17 else max(v - 1, 0))
        elif c in (3, 4):
            v = self.get(a[0])
            for r in self._operands(a[1:]):
                v = min(v + self.get(r), 0xFFFF) if c == 3 else max(v - self.get(r), 0)
            self.set(a[0], v)
        elif c == 7:
            src = self._operands(a[1:])
            if src:
                self.set(a[0], self.get(src[0]))
        elif c == 19:
            v = self.get(a[0])
            for r in a[1:]:
                self.set(r, v)
        elif c in (20, 21, 22):
            v = self.get(a[0])
            v = {20: min(v + a[1], 0xFFFF), 21: max(v - a[1], 0), 22: a[1]}[c]
            self.set(a[0], v)
        elif c == 2:
            self.schedule(*a)
        elif c in (5, 6):
            if c == 6:
                self.reset_choices()
            self.offer(a)
        elif c in (8, 9):
            self._spoke = True
            more, speaker = False, None
            if self._select is not None:              # after a select: only the chosen phrase
                n, self._select = self._select, None
                at = [i for i, x in enumerate(a) if not isinstance(x, tuple)]
                keep = at[n - 1] if 1 <= n <= len(at) else -1
                a = [x for i, x in enumerate(a) if isinstance(x, tuple) or i == keep]
            for x in a:
                if isinstance(x, tuple):
                    if x[0] == "speaker":
                        self.set(cur_ref(CUR_CHR), x[1])
                        speaker = x[1] or None
                    elif x[1] == 0xA2:
                        more = True
                    continue
                if c == 9:
                    off = self.message_line(self.get(x))
                    if off is not None:              # (narration here is a guess, not traced)
                        self.hooks.say_at(off, speaker, more, narration=speaker is None)
                elif x >> 13 == 6:
                    self.mark_said(x)
                    self.hooks.say(x & 0xFFF, speaker, more, narration=bool(x & 0x1000))
                elif x >> 13 and (x >> 8) & 0x18 == 0x18:      # a variable holding a phrase ref
                    v = self.get(x)
                    # The value is the phrase (low 12 bits) and the narration bit, without the
                    # 0xC000 of a phrase reference: it is still marked as said (chapter 2: the
                    # coded note's description, phrase 3558, is what lets Guzenko take the call).
                    self.mark_said(0xC000 | (v & 0xFFF))
                    self.hooks.say(v & 0xFFF, speaker, more, narration=bool(v & 0x1000))
                else:
                    self.hooks.say_var(self.get(x), more)
                more = False
        elif c in (10, 11):
            targets = self._operands(a)
            if targets:
                if c == 11:
                    stack.append(here)
                return self._order()[targets[0]], 0
        elif c == 12:
            v = self.get(a[0])
            pick = next((i for i, r in enumerate(a[1:], 1) if self.get(r) == v), len(a))
            self._select = pick
            return None
        elif c == 13:
            if a:
                self._set_cur_byte(END_CODE, a[0])
            if not stack:
                raise Stop
            return stack.pop()
        elif c == 14:
            if a:
                self._set_cur_byte(END_CODE, a[0])
            raise Stop
        elif c == 15:
            self.set(a[1], self._random(self.get(a[0])))
        elif c == 16:
            args = [self.get(r) for r in a]
            self.move(*args)
            self.hooks.move(*args)
        elif c == 23:
            self.hooks.wait(a[0] if a else 0)
        elif c == 24:
            self.hooks.place(*[self.get(r) for r in a])
        elif c == 25:
            self.hooks.remove(*[self.get(r) for r in a])
        if sel_pending:
            self._select = None
        return None

    def message_lists(self):
        """Stock-reply lists for op 9 (@0x3dad): at [0x1e], `id, count, count x u16 PHZ offset`,
        up to the current-state record."""
        d, p, out = self.data, self.h[15], {}
        while p < self.cur:
            n, count = d[p], d[p + 1]
            out[n] = list(struct.unpack_from("<%dH" % count, d, p + 2))
            p += 2 + 2 * count
        return out

    def message_line(self, n):
        lines = self.message_lists().get(n & 0xFF)
        return lines[self._random(len(lines))] if lines else None

    # ---- the clock and scheduled events (@0x2fa8, op_02 @0x31be) ----
    def _sched_slots(self):
        """96 four-byte slots (the save game stores 0x180 bytes); 0xff would end the list early."""
        p = self.h[6] + 0x180
        for _ in range(96):
            if self.data[p] == 0xFF:
                return
            yield p
            p += 4

    def schedule(self, day, *rest):
        d, c = self.data, self.cur
        ev = rest[-1]
        slots = list(self._sched_slots())
        if day == 0:
            for p in slots:
                if d[p] and d[p + 3] == ev:
                    d[p] = 0
                    break
            return
        hour, minute = rest[0], rest[1]
        if minute & 0x80:
            minute = (minute & 0x7F) + d[c + MINUTE]
            if minute >= 60:
                minute -= 60
                hour = (hour + 1) & 0xFF
        if hour & 0x80:
            hour = (hour & 0x7F) + d[c + HOUR]
            if hour >= 24:
                hour -= 24
                day = (day + 1) & 0xFF
        if day & 0x80:
            day = (day & 0x7F) + d[c + DAY]
        target = next((p for p in slots if d[p] and d[p + 3] == ev), None)
        if target is None:
            target = next((p for p in slots if not d[p]), None)
        if target is None:
            return                                # table full (the game drops it too)
        d[target:target + 4] = bytes([day, hour, minute, ev])

    def scheduled(self):
        d = self.data
        return [tuple(d[p:p + 4]) for p in self._sched_slots() if d[p]]

    def due_events(self):
        now = self.clock[:3]
        return [tuple(self.data[p:p + 4]) for p in self._sched_slots()
                if self.data[p] and tuple(self.data[p:p + 3]) <= now]

    def fire_events(self):
        """Run the events whose time has come, in table order, like sub_2fa8: against the clock
        as it was on entry, stopping after an event that leaves a menu open (each run clears
        choices, so a later one would wipe it). Each handler cancels or reschedules its own."""
        now = self.clock[:3]
        fired = []
        for p in list(self._sched_slots()):
            d = self.data
            if d[p] and tuple(d[p:p + 3]) <= now:
                ev = d[p + 3]
                fired.append(ev)
                rel = struct.unpack_from("<H", d, self.h[6] + 2 * ev)[0]
                self.run(self.h[0] + rel)
                if self.choices():
                    break
        return fired

    def advance(self, minutes=0, seconds=0):
        """Let time pass, then fire due events."""
        if seconds:
            self.set(cur_ref(SECOND), self.cur_byte(SECOND) + seconds)
        if minutes:
            self.set(cur_ref(MINUTE), self.cur_byte(MINUTE) + minutes)
        return self.fire_events()

    # ---- choices (op_05 @0x3342, reset @0x2710, menu @0x272b) ----
    def _entry(self, n):
        return struct.unpack_from("<H", self.data, 0x20 + 2 * n)[0]

    def reset_choices(self):
        d = self.data
        for p in range(CHOICE_BASE, self.h[15], 6):
            d[p + 1] &= 0x7F
            d[p + 4] = d[p + 5] = 0

    def offer(self, args):
        d = self.data
        for i in range(0, len(args) - 1, 2):
            v = self.get(args[i])
            p = self._entry(v & 0xFFF)
            if not p:
                continue
            level = d[p]
            if v & 0x1000:                       # withdraw the choice and its sub-choices
                d[p + 1] &= 0x7F
                p += 6
                while p < self.h[15] and d[p] > level:
                    d[p + 1] &= 0x7F
                    p += 6
                continue
            struct.pack_into("<H", d, p + 4, args[i + 1])
            d[p + 1] = (d[p + 1] | 0x80) & ~0x40 & 0xFF        # a script choice, not a conversation one
            want = level                          # make the parents visible too
            q = p
            while want > 0:
                want -= 1
                q -= 6
                while q >= CHOICE_BASE and d[q] > want:
                    q -= 6
                if q < CHOICE_BASE:
                    break
                d[q + 1] |= 0x80

    def choices(self, parent=None):
        """Offered choices under `parent` (an entry address; None = top level):
        [(entry, text_offset, handler, has_children)]."""
        d = self.data
        end = self.h[15]
        if parent is None:
            p, level = CHOICE_BASE, 0
        else:
            p, level = parent + 6, d[parent] + 1
        out = []
        while p < end:
            lv = d[p]
            if parent is not None and lv < level:
                break
            if lv == level and d[p + 1] & 0x80:
                q = p + 6
                kids = False
                while q < end and d[q] > lv:
                    if d[q + 1] & 0x80:
                        kids = True
                        break
                    q += 6
                out.append((p, struct.unpack_from("<H", d, p + 2)[0],
                            struct.unpack_from("<H", d, p + 4)[0], kids))
            p += 6
        return out

    def must_answer(self):
        """True while an offered choice has flag 0x10 (sub_26d0): the panel cannot be closed,
        by right click or by its square, until one is picked (Vovlov asking for the codename)."""
        d = self.data
        return any(d[p + 1] & 0x80 and d[p + 1] & 0x10 for p in range(CHOICE_BASE, self.h[15], 6))

    def choose(self, entry):
        """Pick an offered choice: runs its handler (after clearing the list, like every script run).
        Conversation choices (flag 0x40) continue the conversation instead (@0x24cc)."""
        handler = struct.unpack_from("<H", self.data, entry + 4)[0]
        if not handler:
            return None
        # cur.w[0x68] (var 0xc0) = number of the choice picked: scripts select on it (ch1: the
        # $10..$70 offers are choices 171-177; save slots are 65+). Inferred from the scripts;
        # the program's write was not found.
        n = next((i for i in range(256) if self._entry(i) == entry), None)
        if n is not None:
            struct.pack_into("<H", self.data, self.cur + 0x68, n)
        if self.data[entry + 1] & 0x40:
            self.reset_choices()
            return self.resume(handler)
        return self.run(handler)

    # ---- conversations ([0x0a] records; @0x22ac topics, @0x2468 numbered, @0x253b play) ----
    # A record per character (0x14 bytes, list ends with 0): byte 0 the character, byte 1 a
    # condition number (0 = always) that must hold for this record to be used for topics, then
    # u16s: +2 script base (for "script" items), +4 condition list, +6..+0xe five topic areas
    # (you say / ask about / talk about / ask for / instruct to; +6 is also the jump base), each
    # ending where the next starts, +0x10..+0x12 the numbered conversations (u16 length & 0x7ff,
    # then items). A topic: u16 header (length & 0x7ff, bit 11 sub-topic of the one before, bits
    # 12-13 times asked, bits 14-15 how many times it may be asked, 0 = always) then items.
    # Items are 2 bytes: bit 7 level - 1, bit 6 level + 1 (relative to the item before), bits 4-5
    # kind (0 say phrase, 1 reply, 2 call script base + n, 3 jump to +6 base + n), 12-bit n.
    # Control bytes: Cn sets the level (CF ends), E0|k "if condition k" for the next item
    # (E0 = else).
    TALK_AREAS = 5

    def _conv_records(self):
        p = self.h[5]
        while self.data[p]:
            yield p
            p += 0x14

    def _w(self, p):
        return struct.unpack_from("<H", self.data, p)[0]

    def conv_condition(self, rec, n):
        """Condition n of a record's list (@0x2646): u16-length-prefixed script conditions."""
        from .script import parse_conds
        p = self._w(rec + 4)
        for _ in range(n - 1):
            p += self._w(p)
        body = bytes(self.data[p + 2:p + self._w(p)])
        return self.eval_conds(parse_conds(body)[0]) if body else True

    def mark_said(self, ref):
        """Saying phrase n counts in flag[n] (low 6 bits, saturating) and sets bit 7 (@0x2627)."""
        if ref & 0xE000 != 0xC000:
            return
        p = self.h[13] + (ref & 0xFFF)
        b = self.data[p]
        if b & 0x3F != 0x3F:
            self.data[p] = ((b + 1) | 0x80) & 0xFF

    def said(self, n):
        """Has phrase n ever been said? (The count: bit 7 is taken back in the next room.)"""
        return bool(self.data[self.h[13] + n] & 0x3F)

    def _talk_slot(self, k):
        return self._entry(250) + 6 * (k + 1)

    def _offer_talk(self, k, phrase, handler, level):
        """@0x2403: put a reply or topic in talk slot k, offered, with its parents."""
        d, p = self.data, self._talk_slot(k)
        d[p] = level
        d[p + 1] |= 0xC0
        struct.pack_into("<HH", d, p + 2, self.texts.table[phrase] if self.texts else phrase, handler)
        q = p
        while level > 0:
            q -= 6
            if q < CHOICE_BASE:
                break
            if d[q] == level - 1:
                d[q + 1] |= 0x80
                struct.pack_into("<H", d, q + 4, 0)
                level -= 1

    def talk_menu(self, who):
        """'Talk to' someone (@0x22ac): offer their topics under the five headings."""
        d = self.data
        rec = next((r for r in self._conv_records() if d[r] == who and
                    (not d[r + 1] or self.conv_condition(r, d[r + 1]))), None)
        self.talking, self.conv_rec, self.conv_level = who, rec, 0
        if rec is None:
            return False
        for area in range(self.TALK_AREAS):
            self._offer_topics(rec, self._w(rec + 6 + 2 * area), self._w(rec + 8 + 2 * area), area * 32)
        # a topic whose reply is followed by "else" is not offered (@0x2308)
        for p in range(CHOICE_BASE, self.h[15], 6):
            h = self._w(p + 4)
            if d[p + 1] & 0x80 and h and d[p + 1] & 0x40 and h < self._w(rec + 0x10):
                q = h + 2
                while d[q] & 0xC0 == 0xC0:
                    q += 1
                if d[q + 2] == 0xE0:
                    d[p + 1] &= 0x7F
        # headings with nothing under them are not offered (@0x2341)
        for p in range(CHOICE_BASE, self.h[15], 6):
            if d[p] == 0 and d[p + 1] & 0x80 and not self._w(p + 4) and \
                    not (p + 6 < self.h[15] and d[p + 6] > 0 and d[p + 7] & 0x80):
                d[p + 1] &= 0x7F
        return True

    def _offer_topics(self, rec, p, end, k):
        d = self.data
        while p < end:
            hdr = self._w(p)
            start, length = p, hdr & 0x7FF
            if not length:
                return
            hi = hdr >> 8
            nxt = p + length
            take = not (hi & 0xC0 and hi & 0x30 >= (hi & 0xC0) >> 2)
            q, met = p + 2, False
            while take:
                b = d[q]
                if b & 0xC0 != 0xC0:
                    self._offer_talk(k, ((b & 0xF) << 8) | d[q + 1], start, 2 if hdr & 0x800 else 1)
                    k += 1
                    break
                if not b & 0x20:
                    if b == 0xCF:
                        return
                elif b & 0x1F:
                    if not self.conv_condition(rec, b & 0x1F):
                        take = False
                        break
                    met = True
                elif met:
                    take = False
                    break
                q += 1
            p = nxt
            if not take:                                     # its sub-topics go with it
                while p < end and self._w(p) & 0x800:
                    p += self._w(p) & 0x7FF

    def converse(self, who, n):
        """Conversation number n with `who` (@0x2468: a script ended with code n, speaker set).
        The count runs on through all of the character's records (@0x24c5), whatever their
        conditions: Savinkov's 9 in chapter 2 is the first of his second record."""
        for rec in self._conv_records():
            if self.data[rec] != who:
                continue
            p, end = self._w(rec + 0x10), self._w(rec + 0x12)
            while p < end and self._w(p) & 0x7FF:
                n -= 1
                if n == 0:
                    self.talking, self.conv_rec, self.conv_level = who, rec, 0
                    self._conversations += 1
                    self.play(p + 2, 0, 0)
                    return True
                p += self._w(p) & 0x7FF
        return False

    def resume(self, handler):
        """After a conversation choice (@0x24cc): a topic counts as asked; then play on from
        the item after the chosen reply, one level deeper."""
        d, rec = self.data, self.conv_rec
        if rec is None:
            return None
        level, p = self.conv_level, handler
        if level == 0 and p < self._w(rec + 0x10):          # a topic: count it
            hi = d[p + 1]
            d[self.cur + 0x33] = (hi & 0x30) >> 4
            if hi & 0x30 != 0x30:
                d[p + 1] = (hi & 0xCF) | ((hi + 0x10) & 0x30)
            p += 2
            while d[p] & 0xC0 == 0xC0:
                p += 1
            p += 2
        if level == 0:
            self.set(0x23FE, 1)                              # chr[cur].bit3: talked to
        self.mark_said(0xC000 | ((d[p - 2] & 0xF) << 8) | d[p - 1])
        self.hooks.reply(((d[p - 2] & 0xF) << 8) | d[p - 1])
        self.play(p, level + 1, level)
        return None

    def _conv_items(self, p, end):
        """The items between p and end of a conversation, as (level, address, kind, n)."""
        d, level = self.data, 0
        while p < end:
            b = d[p]
            if b & 0xC0 == 0xC0:
                if not b & 0x20:
                    level = b & 0xF
                p += 1
                continue
            level += (-1 if b & 0x80 else 0) + (1 if b & 0x40 else 0)
            yield level, p, (b >> 4) & 3, ((b & 0xF) << 8) | d[p + 1]
            p += 2

    def conv_say(self, rec, phrase):
        """What play() needs to go on from where phrase is said in a numbered conversation:
        (address, its level, the level before it)."""
        p, end = self._w(rec + 0x10), self._w(rec + 0x12)
        while p < end and self._w(p) & 0x7FF:
            nxt = p + (self._w(p) & 0x7FF)
            for level, at, kind, n in self._conv_items(p + 2, nxt):
                if (kind, n) == (0, phrase):
                    b = self.data[at]                     # play() takes its step up or down itself
                    return at, level, level + (1 if b & 0x80 else 0) - (1 if b & 0x40 else 0)
            p = nxt
        return None

    def topic_asked(self, rec, phrase):
        """Count the topic with this phrase as asked, as if the player had picked it."""
        p, end = self._w(rec + 6), self._w(rec + 0x10)
        while p < end and self._w(p) & 0x7FF:
            nxt = p + (self._w(p) & 0x7FF)
            first = next(self._conv_items(p + 2, nxt), None)
            if first and first[2:] == (1, phrase) and self.data[p + 1] & 0x30 != 0x30:
                self.data[p + 1] += 0x10
            p = nxt

    def play(self, p, cl, ch):
        """Play conversation items from p (@0x253b) until the level drops below cl; replies at
        level cl are offered as choices. Returns True if a script it called took over."""
        d, rec = self.data, self.conv_rec
        k, met = 0xA0, False
        for _ in range(5000):
            b = d[p]
            if b & 0xC0 == 0xC0:
                if not b & 0x20:                              # Cn: set the level
                    ch = b & 0xF
                    if ch == 0xF:
                        break
                    p += 1
                    continue
                saved, nb = ch, d[p + 1]
                ch += (-1 if nb & 0x80 else 0) + (1 if nb & 0x40 else 0)
                if ch < cl:
                    break
                if ch > cl:
                    p += 3
                    continue
                if b & 0x1F == 0:
                    ok = not met
                else:
                    ok = self.conv_condition(rec, b & 0x1F)
                    met = met or ok
                if ok:
                    ch, p = saved, p + 1
                else:
                    p += 3
                continue
            ch += (-1 if b & 0x80 else 0) + (1 if b & 0x40 else 0)
            if ch < cl:
                break
            if ch > cl:
                p += 2
                continue
            kind, n = (b >> 4) & 3, ((b & 0xF) << 8) | d[p + 1]
            if kind == 0:
                self.mark_said(0xC000 | n)
                self.hooks.say(n, self.cur_byte(CUR_CHR) or None)
                p += 2
            elif kind == 1:
                self._offer_talk(k, n, p + 2, 0)
                k += 1
                p += 2
            elif kind == 2:
                self.reset_choices()
                started = self._conversations
                self.run(self._w(rec + 2) + n)
                if self._conversations != started:
                    return True                               # it started another conversation
                p += 2
            else:
                p = self._w(rec + 6) + n
                met = False
                ch = cl = d[p] & 0xF
        self.conv_level = cl
        return False

    # ---- entry points ----
    def move(self, who, room, link=0, sprite=0):
        """Op 16 (@0x34d0 -> @0x479c): character `who` (0xfe/0xff: the current first/second
        character) goes to `room` (0 = nowhere), walking through `link` when you can see it
        (the animation is the hook's business). Without a sprite it takes the room's zone for
        that character with its current sprite, else the character's first zone there."""
        if who >= 0xFE:
            who = self.cur_byte(CUR_CHR if who == 0xFE else CUR_CHR2)
        if not who or self.field(1, who, CHR_ROOM) == room:
            return
        rec = self.record(1, who)
        cur = self._w(rec + CHR_SPRITE) & 0x3FF
        if not sprite:
            sprite = cur
            if room and self.room_zones:
                mine = [a & 0x3FF for a in self.room_zones(room) if a >> 10 == who and a >> 8 not in (0, 0xFF)]
                if mine:
                    sprite = cur if cur in mine else mine[0]
        old, self.data[rec + CHR_ROOM] = self.data[rec + CHR_ROOM], room
        struct.pack_into("<H", self.data, rec + CHR_SPRITE, sprite)
        self.hooks.moved(who, old, room)

    def start(self):
        """Start the chapter: section 0 runs once (script_run_main, called only from @0x14fd).
        Its first run sets the clock and plays the opening; later runs handle waiting (verb 11)
        and the city map (cur[0x3f])."""
        return self.run(self.h[0])

    def enter_room(self, room):
        """Put the player in `room` without any script (what writing cur[0x2d] does, @0x4a79).
        Arriving somewhere is handled by the script that moved you (the 'Go through' handlers
        test cur_room right after setting it). Loading a room (@0x4b08) clears bit 7 ("said
        here") of every phrase flag and sets room[cur].bit0, "visited" (Golitsin's sister waits
        for room 49 to have been seen)."""
        self.data[self.cur + TRAVEL_ROOM] = room      # (written directly: no script moved you)
        self._set_cur_byte(CUR_ROOM, room)
        self._load_room()

    def _load_room(self):
        p = self.h[13]
        for i in range(p, min(p + 0xFA0, len(self.data))):
            self.data[i] &= 0x7F
        self.set(0x40FE, 1)

    def use_door(self, link):
        """Verb 'go' on a door zone: section 4 dispatches on cur[0x46] (@0x42c5)."""
        return self.act(GO, LINK, link)

    def act(self, verb, kind, target, held=None):
        """Perform `verb` on a target of `kind` (CHR, ROOM, ITEM, LINK). With `held` (an item in
        hand) the item goes in cur_t3 and the target in the second slot."""
        if kind != ROOM:
            slot = SLOT[kind] + (4 if held else 0)
            self._set_cur_byte(slot, target)
            if kind == LINK:                          # a place is in both slots, item or not
                self._set_cur_byte(CUR_LINK, target)  # (@0x080f: the water must be, to throw into)
        if held:
            self._set_cur_byte(CUR_T3, held)
        self._set_cur_byte(VERB, verb)
        code = self.run(self.h[SECTION[kind]])
        if self.data[self.cur + TALK_FLAG]:                  # "Talk to": open the talk menu (@0x0787)
            self.data[self.cur + TALK_FLAG] = 0
            self.talk_menu(self.cur_byte(CUR_CHR))
        return code

    def take(self, item, link):
        """Take an item found in a container (link): verb Take on the link (section 4); the
        script's take routine (@L4222 in chapter 4) reads the item from cur_t32."""
        self._set_cur_byte(CUR_T3, item)
        self._set_cur_byte(CUR_T32, item)
        return self.act(TAKE, LINK, link)

    def wait(self):
        """The hourglass: verb 11 through section 0 (@0x043b). True if time should now pass."""
        self.reset_choices()
        self._set_cur_byte(VERB, WAIT)
        self.run(self.h[0])
        return self.cur_byte(VERB) == WAIT

    # ---- carrying a body (KGBPRG @0x0700-0x0866, verb choice @0x2cb7) ----
    def can_carry(self, who):
        """Move (verb 4) on someone knocked out or dead (chr nib2, var 0x2a) picks them up."""
        return bool(self.get(0x2A00 | who))

    def drag_verb(self, kind, target):
        """The verb a click performs while carrying a body."""
        if kind != LINK:
            return LEAVE_BODY
        t = self.field(4, target, LINK_TYPE)
        if t in (0x10, 0x39):
            return BODY_THROUGH
        if t == 0x3C:                                 # stairs: up if the other side is higher
            here = self.get(0x54FE)
            there = self.get(0x5400 | self.field(4, target, LINK_A))
            if there == here:
                there = self.get(0x5400 | self.field(4, target, LINK_B))
            return BODY_UP if here < there else BODY_DOWN
        if t == 0x43:
            return BODY_INTO
        if t == 0x18:
            return BODY_ALONG
        if t == 0x19:
            return BODY_AROUND
        return BODY_INTO if self.field(4, target, 0) & 0x10 else BODY_ONTO

    def drag(self, kind, target, verb=None):
        """Click while carrying: section 4 with the body in cur_chr and the link in cur_link2;
        the body is put down when that leaves it elsewhere (or knocked out no longer)."""
        body = self.carrying
        verb = verb or self.drag_verb(kind, target)
        if verb == LEAVE_BODY:
            self.carrying = 0
            return None
        self.reset_choices()
        self._set_cur_byte(VERB, verb)
        self._set_cur_byte(CUR_LINK2, target)
        self._set_cur_byte(CUR_CHR, body)
        code = self.run(self.h[SECTION[LINK]])
        if not self.can_carry(body) or self.field(1, body, CHR_ROOM) != self.room:
            self.carrying = 0
        return code

    def searched(self, who):
        """Items you can take from a character you searched: Inspect on someone knocked out or
        dead lists what they carry (L4e81 in chapter 1 sets chr.bit7 and says "You find …")."""
        if not self.field(1, who, 0) & 0x01:
            return []
        return [i for i in range(1, self.count(3))
                if self.field(3, i, ITEM_OWNER) == who and self.field(3, i, ITEM_NAME, True)]

    def take_from(self, item, who):
        """Take an item off a searched character: the script's own Take, as from the floor (it
        undresses the body in chapter 2 when his hat or raincoat goes, L8694). Should it end
        with the item still theirs and nothing said, the player simply gets it."""
        self._spoke = False
        self.take(item, 0)
        if self._spoke or self.field(3, item, ITEM_OWNER) != who:
            return
        p = self.record(3, item)
        self.data[p + ITEM_ROOM] = self.data[p + ITEM_LINK] = 0
        self.data[p + ITEM_OWNER] = CARRIED

    # ---- records ----
    def record(self, k, i):
        """Address of record i in table k (1 characters, 2 rooms, 3 items, 4 links)."""
        return self.h[8 + k] + i * 16

    def count(self, k):
        end = self.h[13] if k == 4 else self.h[9 + k]
        return (end - self.h[8 + k]) // 16

    def field(self, k, i, off, word=False):
        p = self.record(k, i) + off
        return struct.unpack_from("<H", self.data, p)[0] if word else self.data[p]

    def characters_in(self, room):
        """{character: sprite} for the characters now in `room`."""
        return {c: self.field(1, c, CHR_SPRITE, True) & 0x3FF for c in range(1, self.count(1))
                if self.field(1, c, CHR_ROOM) == room}

    def inventory(self):
        return [i for i in range(1, self.count(3))
                if self.field(3, i, ITEM_OWNER) == CARRIED and self.field(3, i, ITEM_NAME, True)]

    def items_at(self, room, link):
        """Items lying in a container (link) of a room, not held by anyone."""
        return [i for i in range(1, self.count(3))
                if self.field(3, i, ITEM_ROOM) == room and self.field(3, i, ITEM_LINK) == link
                and not self.field(3, i, ITEM_OWNER) and self.field(3, i, ITEM_NAME, True)]

    def item_name(self, i):
        return self.field(3, i, ITEM_NAME, True) & 0xFFF

    def verbs_for(self, kind, held=False):
        """Verbs the script handles for this kind of target (its section's `select by cur[0x46]`
        lists), split into verbs with and without an item in hand. Verbs for carrying a body
        (20-31) are left out."""
        start, end = self._section_span(SECTION[kind])
        out = []
        for _, _, blocks in self.script.sections:
            for b in blocks:
                if not start <= b.offset < end:
                    continue
                for op in b.ops:
                    if op.code == 12 and op.args and op.args[0] >> 13 == 0 and \
                            op.args[0] & 0xFF == cur_ref(VERB):
                        out += [r & 0x1FFF for r in op.args[1:] if r >> 13 >= 6]
        seen = []
        for v in out:
            if v not in seen and v < 38 and not 20 <= v <= 31 and (v in HELD_VERBS) == bool(held):
                seen.append(v)
        return seen

    def _section_span(self, n):
        starts = sorted(self.h[:5])
        s = self.h[n]
        later = [x for x in starts if x > s]
        return s, (later[0] if later else len(self.data))

    def default_verb(self, kind, target, held=None):
        """The verb a left click performs, as the cursor shows it (@0x2c9b)."""
        if held:
            if kind == ROOM:
                return DROP
            if kind == CHR:                           # @0x2d25
                it = self.field(3, held, ITEM_TYPE)
                if target == 0x29 and 0x1C <= it <= 0x2A:
                    return 34                         # "Put X on": wearing it
                if not self.can_carry(target):
                    return GIVE
                return USE_ON if it == 4 else PUT_ON  # someone knocked out or dead
            if kind == ITEM:
                return USE_ON
            it = self.field(3, held, ITEM_TYPE)
            if 0 < it < 4 or it == 0x3E:
                return USE_ON
            t, flags = self.field(4, target, LINK_TYPE), self.field(4, target, 0)
            container, opened = flags & 0x10, flags & 0x08        # bits 3 and 4
            if it == 4:                               # e.g. a knife: on doors, and shut non-containers
                if t == 0x10 or not (container or opened):
                    return USE_ON
            elif it == 0x33 and t == 0x34 or it == 0x37 and container or it == 0x13 and t == 0x10:
                return USE_ON                         # 0x37 keys on containers, 0x13 on doors
            if t == 0x43:                             # the water
                return THROW_IN
            if t not in (0x10, 0x39) and container:
                return PUT_IN
            return PUT_ON
        if kind == CHR:                               # the port's own: a body is searched, not
            return INSPECT if self.can_carry(target) else TALK   # talked to (@0x2c9b: Talk)
        if kind != LINK:
            return INSPECT
        t = self.field(4, target, LINK_TYPE)
        flags = self.field(4, target, 0)
        if t == 0x39:                                 # 57: opens (bit 4) into a passage
            return GO if flags & 0x08 else INSPECT
        if t in (0x10, 0x18, 0x19, 0x3C, 0x43, 0x44):  # doors and passages: knock if locked (bit 5)
            return KNOCK if flags & 0x04 else GO
        if t == 0x2C:                                 # telephone: use once inspected (bit 7)
            return USE if flags & 0x01 else INSPECT
        if t in (0x2D, 0x2F, 0x3B, 0x3D, 0x3F):
            return USE
        return INSPECT
