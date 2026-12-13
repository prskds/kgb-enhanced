"""The game engine (pygame). Work in progress.

Runs the chapter script (kgb/vm.py): room scripts, verbs on characters, room objects, doors and
inventory items, the clock and its events, dialogue lines and the script's choice lists, and
shows the characters who are in the room. Text, portraits, the reply panel and the clock are drawn
by kgb/display.py. Not yet: characters walking or entering/leaving (op 16 is drawn as a jump),
the player figure in the panel, sound. See docs/FORMATS.md.

Mouse: left click = the verb the pointer shows (Talk to a person, Go through a door, Inspect most
things; with an item in hand Give / Use on / Put in); right click = the verb square (choose the
pointer's verb). Panel: settings (the script's menu: restart, save, load, options, quit), map,
the middle slot = inventory screen (and back), hourglass. I or Tab = inventory screen.
"""
import os
import pickle
import re

from . import vm as V
from .gamefiles import GameDir
from .pac import Pack, render_room
from .script import Script
from .state import LEAVE
from .vm import Hooks, Machine

SCREEN_W, SCREEN_H = 320, 200
VIEW_H = 149                      # room viewport; the TAB panel fills the rest
SCALE = 3

# The pointer (sub_571e @0x571e): SPRITES.ANC frames 0-10 are the verb words LOOK TALK GO USE
# MOVE FIGHT LISTEN KNOCK HIDE TAKE DESTROY (frame = verb), centred on the mouse; frame 11 is
# the arrow (tip at the mouse) over the panel and the reply list. An item in hand shows its
# picture from the chapter's OBn.ANC (item variable 0x7e, 1-based; carrying a body: frame 18).
# Over nothing the word is drawn with its colours moved up by 0x53 ([0x4a3b]).
CURSOR_ARROW = 11
NO_TARGET_SHIFT = 0x53
# The right-click square (sub_0179 @0x0179): SPRITES frame 15, centred on the mouse and kept on
# the screen; its buttons (DS 0x90: x1 x2 y1 y2 within the square) choose the pointer's verb
# ([0x28e]); SMART POINTER (9) lets the target choose it again ([0x28f] = 0xff).
CHOICE_ROW_H, CHOICE_ROWS_MAX, CHOICE_MAX_W, CHOICE_ARROW_W = 11, 5, 284, 14   # side columns 14 wide
SQUARE_FRAME = 15
SQUARE_BUTTONS = [(24, 71, 33, 48), (24, 47, 0, 15), (48, 71, 0, 15), (72, 95, 0, 15),
                  (0, 23, 16, 32), (72, 95, 16, 32), (0, 23, 33, 48), (72, 95, 33, 48),
                  (0, 23, 0, 15), (24, 71, 16, 32)]          # verbs 0-8, then 9 = smart pointer
SMART = 9

from .display import ROW_H, PANEL_X, PANEL_W, PANEL_BOTTOM, Display

# Portrait files per chapter (KGBPRG DS 0x5ae, CSPPRG DS 0x7ae); character byte +6 indexes them.
PORTRAITS = {
    1: ("VANY", "IRIN", "GUZE", "VOVL", "LOGI", "SYTE", "GALU", "YASA", "VERT", "GREE"),
    2: ("SAVI", "KUTS", "DROB", "GREE", "AGAB", "CHAP", "NATA", "TAMA"),
    3: ("SAVI",),
    4: ("SAVI", "GREE", "PROF", "FANT", "GERA", "GORB", "VOVL", "VANY"),
}
# Panel buttons (hit table DS 0x4, handler @0x03aa): settings (verb 32 on the room: the script's
# menu), map, the middle slot (inventory / back to the room / put the item away), hourglass.
SAVE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "saves")
# The red outline under the pointer (recording of the original): the hit table's rectangles, edges inclusive.
# The last is rewind (entry 4, @0x5b4b: snapshots the player and chapter state into a buffer and
# opens its own screen); the port outlines it but does not rewind yet.
BUTTON_OUTLINES = [(5, 161, 62, 197), (69, 161, 126, 197), (138, 164, 203, 194), (215, 161, 251, 197),
                   (258, 178, 313, 197)]
SETTINGS_BUTTON = (5, 161, 63, 198)
MAP_BUTTON = (69, 161, 127, 198)
SLOT = (139, 165, 203, 194)        # DS 0x274: the middle slot (x 139-202, y 165-193)
HOURGLASS = (215, 161, 252, 198)   # panel button: let time pass
PLAYER = 0x29                      # Rukov's character number
SETTINGS_VERB, MAP_VERB = 32, 40
SHRINK = 0x34                      # sub_6bbd: pictures in the slot at 52/256 of their size
BEIGE = 0x4A                       # fill of the slot, the map and the inventory (sub_0b1a, sub_6106)
# The inventory screen (sub_0a7c): the worn outfit's figure at (20, 11) (OB frame = byte 7 of the
# item in cur[0x3b]); the items 7 to a row, centred from (106, 136), 30 apart, rows 24 higher.
FIGURE_AT = (20, 11)
ITEMS_AT, ITEMS_DX, ITEMS_DY, ITEMS_PER_ROW = (106, 136), 30, 24, 7
# The small square on the inventory screen: SPRITES frame 14, buttons DS 0x12a, verbs DS 0x170.
SMALL_SQUARE_FRAME = 14
SMALL_SQUARE_BUTTONS = [(0, 30, 0, 15), (31, 61, 0, 15), (0, 30, 16, 31), (31, 61, 16, 31)]
SMALL_SQUARE_VERBS = [0, 3, 10, 9]                 # LOOK USE DESTROY TAKE
WAIT_MINUTES = 5                   # per click (the walkthrough: 4:00 -> 4:05); not traced yet

_PLACEHOLDER = re.compile(r"<[0-9a-f]{3,4}>")
_TARGET = re.compile(r"<1ff[ce]>")
_HELD = re.compile(r"<1ffa>")


YOU = -1          # Message.speaker for the player's own lines


class Message(str):
    """A line to show: `speaker` 0 = narration (red, top), else the character who speaks
    (white, with their portrait or near them), YOU = the player. `scene` is what was on screen
    when it was said, `effects` what plays before it (characters coming and going, the wipe)."""

    def __new__(cls, text, speaker=0):
        s = str.__new__(cls, text)
        s.speaker = speaker
        s.scene = None
        s.effects = []
        return s


# Timings from DOSBox captures of the original (70 frames a second).
RECT_MS, DISSOLVE_MS, WIPE_MS = 215, 430, 285
DIAG_MS = 1890                    # room change with no door: a ragged diagonal sweep (132 frames)
TYPE_MS = 123                     # per letter of the chapter's sentence (a 24-tick pause)
FAST_TYPE_MS = 15                 # per letter once the player clicks
# Arriving at another place (@0x4ac4: room byte 1 differs): fade out, the travel picture
# (table DS 0x5e6 by cur[0x3e]: MOSC128 MOSCOU1 MERPETER LENIN128), fade out, TAB's pattern
# fades in, then a clock wipe reveals the room.
TRAVEL_PARTS = [("out", 915), ("black", 200), ("pic_in", 430), ("pic", 1200), ("pic_out", 915),
                ("black", 115), ("tab_in", 460), ("tab", 360), ("clock", 485)]
# The chapter's opening (start_chapter @0x1656, sub_16e1): its picture (DS 0x596), the title
# from POLTIT.ANC, the language module's sentence typed under it, then into the first room.
INTRO_PARTS = [("black", 150), ("pic_in", 460), ("pic", 1000), ("title", 300), ("box", 150),
               ("type", 0), ("text", 0), ("pic_out", 1150), ("black", 150), ("tab_in", 460),
               ("tab", 300), ("clock", 470)]
TRAVEL_PICTURES = ("MOSC128", "MOSCOU1", "MERPETER", "LENIN128")
CHAPTER_PICTURES = ("PLACROUG", "TRAIN", "MERPETER", "TABANG")


class Effect:
    """A character coming in ('in': a rectangle grows from the door to the sprite, then the
    sprite dissolves in) or going out ('out': the reverse), or the wipe to another room."""

    def __init__(self, kind, scene, who=0, door=None, to=None, side=0, picture=None, text=""):
        self.kind, self.scene, self.who, self.door, self.to, self.side = kind, scene, who, door, to, side
        self.picture, self.text = picture, text
        self.parts = None
        if kind in ("travel", "intro"):
            parts = TRAVEL_PARTS if kind == "travel" else INTRO_PARTS
            self.parts = [(n, len(text) * TYPE_MS if n == "type" else ms) for n, ms in parts]
            self.duration = sum(ms for _, ms in self.parts)
            self.fast = None              # (time into the typing, part typed) at the click
            self.released = kind != "intro"   # the intro waits on its sentence for a click
        elif kind == "wipe":
            self.duration = WIPE_MS
        elif kind == "diag":
            self.duration = DIAG_MS
        else:
            self.duration = DISSOLVE_MS + (RECT_MS if door else 0)
        self.start = None
        self.cache = {}

    def part_start(self, name):
        t = 0
        for n, ms in self.parts:
            if n == name:
                return t
            t += ms
        return t

    @property
    def hold_at(self):
        """Where the intro stops until the player clicks: its sentence fully typed."""
        return None if self.released else self.part_start("text")

    def typed(self, t):
        """The part of the sentence shown `t` ms into the typing."""
        n = max(1, len(self.text))
        if self.fast is None:
            return min(1.0, t / (n * TYPE_MS))
        t0, f0 = self.fast
        return min(1.0, f0 + (t - t0) / (n * FAST_TYPE_MS))

    def _set(self, name, ms):
        self.parts = [(n, ms if n == name else m) for n, m in self.parts]
        self.duration = sum(m for _, m in self.parts)

    def click(self, now):
        """A click during the chapter's opening: before the sentence is typed it types
        faster; once typed, the opening goes on (fading out at its own pace)."""
        t = now - self.start
        typing, n = self.part_start("type"), max(1, len(self.text))
        if t < typing:                                 # the picture or title coming up
            self.start = now - typing
            t = typing
        if self.fast is None and t < typing + dict(self.parts)["type"]:
            tl = t - typing
            f0 = self.typed(tl)
            self.fast = (tl, f0)
            self._set("type", tl + round((1 - f0) * n * FAST_TYPE_MS))
        elif not self.released and t >= self.hold_at:
            self.released = True
        return True


def _proper(name):
    """Names that take no "the": 'Belov', 'uncle Vanya', "uncle Vanya's bedroom door", 'your
    bedroom door' (but 'ID card' does: all-capital abbreviations don't count, and nor does a
    leading adjective: 'the American passport')."""
    words = name.split()
    if words[0].lower() in ("your", "his", "her", "my", "yourself", "himself", "herself"):
        return True
    for k, w in enumerate(words):
        if w[0].isupper() and not w.rstrip("'s.").isupper():
            if k or len(words) == 1 or w.endswith("'s"):
                return True
    return False


class Engine(Hooks):
    def __init__(self, game, chapter=1, room=None, debug=False):
        Hooks.__init__(self)
        self.game = game
        self.chapter = chapter
        self.debug = debug
        self.pal = game.ui_palette()
        self.panel, _ = game.load_background("TAB")
        self.cursors = game.load_bank("SPRITES")
        self.pack = None
        self.carry = {}           # chapter -> the byte the previous chapter handed it
        self.finished = False     # the script asked to quit (next_chapter 255)
        self.load_chapter(chapter, room)

    # ---- chapter and rooms ----
    def load_chapter(self, chapter, room=None):
        """Load a chapter and start its script; without `room`, start where the script starts."""
        if chapter not in self.game.chapter_numbers():
            raise ValueError("%s has no chapter %d (it has %s)" % (
                self.game.edition, chapter, ", ".join(map(str, self.game.chapter_numbers()))))
        self.chapter = chapter
        self.pack = Pack(self.game.read("CHAP%d.PAC" % chapter))
        self.lang = self.game.default_lang(chapter)
        self.state = self.game.chapter_state(chapter, self.lang)
        self.text = self.game.phrases(chapter, self.lang)
        self.vm = Machine(Script.from_file(self.game.read("CHAP%d%s.SQX" % (chapter, self.lang))), self,
                          texts=self.text)
        self.vm.room_zones = self._zone_actions
        self.vm.carry = self.carry                    # kept across chapters, like KGBPRG [0x8b7]
        self.vm.data[self.vm.cur + V.CARRY] = self.carry.get(chapter, 0)   # start_chapter @0x16ad
        self.messages, self.menu_parent, self._travel = [], None, []
        self.talk_with = None     # the character whose topics stay offered while you talk
        self.last_line = None     # the last line a character said (shown with the replies)
        self.menu = None          # the engine's own menu: (header, [(text, has_children, action)])
        self.held = None          # inventory item in hand (the cursor)
        self.verb_mode = None     # a verb chosen from the right-click square; None = smart pointer
        self.mode = None          # None (the room), "map" or "inventory"
        self.visited = set()      # rooms seen: the map shows only these
        self.choice_scroll = 0
        try:
            self.map_pack = Pack(self.game.read("MAP%d.PAC" % chapter))
        except Exception:
            self.map_pack = None
        self._mark_saves()
        self.square = None        # top-left of the right-click square while it is open
        try:
            self.objects = self.game.load_bank("OB%d" % chapter)
        except Exception:
            self.objects = []
        self.subject = None       # (kind, n): what <1ffe>/<1ffc> in the text name
        self._sentence, self._sentence_who = "", 0
        self._seen = None         # (room, {character: sprite}) the player last saw
        self._effects = []        # effects waiting for the next message
        self.tail_effects = []    # effects to play once every message has been read
        self._action_link = None  # the door or object the player last used
        self._screens = {}
        self.vm.start()                              # the opening, in the script's start room
        if room and room != self.vm.room:
            self._travel = []
            self.vm.enter_room(room)                  # --room: just put the player there
        self.goto(self.vm.room)
        self._settle()
        intro = Effect("intro", None, to=self.live_scene(),
                       picture=CHAPTER_PICTURES[(chapter - 1) % 4],
                       text=self.game.chapter_sentence(chapter, self.lang))
        if self.messages:
            self.messages[0].effects.insert(0, intro)
            intro.to = self.messages[0].scene or intro.to
        else:
            self.tail_effects.insert(0, intro)

    def room_name(self, room=None):
        room = self.room.number if room is None else room
        try:
            return self.text.get(self.state.room_name_phrase(room))
        except Exception:
            return ""

    def goto(self, room):
        """Show a room without running anything (used by PgUp/PgDn browsing)."""
        room = max(1, min(self.pack.room_count, room))
        self.room = self.pack.room(room)
        self.redraw()

    def redraw(self):
        """Draw the current room with the characters who are in it."""
        self._screens = {}
        self.screen = self.screen_for(self.live_scene())

    def live_scene(self):
        return self.room.number, dict(self._present())

    def screen_for(self, scene):
        """The 8-bit frame of a room with these characters (room and panel, no overlays)."""
        room, here = scene
        key = (room, tuple(sorted(here.items())))
        if key not in self._screens:
            if len(self._screens) > 32:
                self._screens = {}
            buf = bytearray(self.panel)
            zones = self.pack.room(room).zones
            hide = {z.character[1] for z in zones if z.character}
            show = set()
            for c, spr in here.items():               # a sprite this room lacks: the first zone (@0x47e0)
                mine = [z.character[1] for z in zones if z.character and z.character[0] == c]
                show.add(spr if spr in mine or not mine else mine[0])
            render_room(self.pack, room, buf, hide=hide, show=show)
            self._screens[key] = buf
        return self._screens[key]

    def view_scene(self):
        """What the view shows now: the scene of the message on screen, else the room as it is."""
        e = self.playing()
        if e:
            return e.scene
        if self.messages and self.messages[0].scene:
            return self.messages[0].scene
        return self.live_scene()

    # ---- characters coming and going ----
    def _observe(self):
        """Compare who is in the player's room with what was last seen there and queue the
        effects: someone appeared, someone left (also: left with the player), another room."""
        room = self.vm.room
        here = dict(self.vm.characters_in(room)) if 1 <= room <= self.pack.room_count else {}
        seen, self._seen = self._seen, (room, here)
        if seen is None or not 1 <= room <= self.pack.room_count:
            return self._seen
        old, before = seen
        if old == room:
            now = dict(before)
            for c in [c for c in before if c not in here]:
                self._effects.append(Effect("out", (room, dict(now)), c, self._door(room, c, now[c])))
                del now[c]
            for c in [c for c in here if c not in before]:
                now[c] = here[c]
                self._effects.append(Effect("in", (room, dict(now)), c, self._door(room, c, here[c])))
        elif 1 <= old <= self.pack.room_count:
            still = self.vm.characters_in(old)
            now = dict(before)
            for c in [c for c in before if c not in still]:       # gone, e.g. with the player
                self._effects.append(Effect("out", (old, dict(now)), c, self._door(old, c, now[c])))
                del now[c]
            if self.vm.field(2, old, 1) != self.vm.field(2, room, 1):      # another place
                pic = TRAVEL_PICTURES[self.vm.cur_byte(0x3E) & 3]
                self._effects.append(Effect("travel", (old, now), to=(room, dict(here)), picture=pic))
            else:
                door = self._door_zone(old, self._action_link)
                if door is None:            # moved by the script, no door used (Vovlov's escort):
                    self._effects.append(Effect("diag", (old, now), to=(room, dict(here))))
                else:                       # the slow diagonal sweep of the original, else the wipe
                    side = 0 if (door.x1 + door.x2) // 2 < SCREEN_W // 2 else 1
                    self._effects.append(Effect("wipe", (old, now), to=(room, dict(here)), side=side))
        return self._seen

    def _door_zone(self, room, link):
        if link is None:
            return None
        return next((z for z in self.pack.room(room).zones if z.link == link), None)

    def _door(self, room, who, sprite):
        """Where the rectangle starts or ends: the door the player used, if it is in this room,
        else the door nearest the character (None: no door, the sprite only dissolves)."""
        zones = self.pack.room(room).zones
        z = self._door_zone(room, self._action_link)
        if z is None or not (self.state.through(z.link, room) or 0):
            me = next((q for q in zones if q.character and q.character == (who, sprite)), None)
            mx = (me.x1 + me.x2) // 2 if me else SCREEN_W // 2
            doors = [q for q in zones if q.link is not None and self.state.through(q.link, room)]
            z = min(doors, key=lambda q: abs((q.x1 + q.x2) // 2 - mx), default=None)
        return ((z.x1 + z.x2) // 2, (z.y1 + z.y2) // 2) if z else None

    def _queue(self):
        return self.messages[0].effects if self.messages else self.tail_effects

    def playing(self, now=None):
        """The effect playing at time `now` (ms), starting the next one when it is due; None
        when nothing is playing. Without `now` (screenshots) only one already started counts."""
        q = self._queue()
        if now is not None:
            self._now = now
        while q:
            e = q[0]
            if e.start is None:
                if now is None:
                    return None
                e.start = now
            if now is not None and e.parts and e.hold_at is not None and now - e.start > e.hold_at:
                e.start = now - e.hold_at                     # waiting for a click
            if now is None or now - e.start < e.duration:
                return e
            q.pop(0)
        return None

    def skip_effects(self):
        """A click during an effect finishes it and the ones queued with it."""
        q = self._queue()
        if q and q[0].start is not None and q[0].kind == "intro":
            return q[0].click(getattr(self, "_now", q[0].start))
        if q and q[0].start is not None and q[0].kind == "travel":
            return True                   # the palette fades of a journey run to the end
        if q and q[0].start is not None:
            q.clear()
            return True
        return False

    def _zone_actions(self, room):
        try:
            return [z.action for z in self.pack.room(room).zones]
        except Exception:
            return []

    def _present(self):
        return self.vm.characters_in(self.room.number) if self.vm.room == self.room.number else {}

    def enter(self, room):
        """Put the player in a room (the stand-in travel menu, debugging) and draw it."""
        self.goto(room)
        self.vm.enter_room(self.room.number)
        self._settle()

    def pass_time(self, minutes=WAIT_MINUTES):
        """The hourglass (@0x043b): verb 11 through section 0 ("You wait…"); time passes only if
        the script left the verb alone (a pending cur[0x3f] situation takes the click instead)."""
        self.menu = None
        self._action_link = None                      # no door used while waiting
        if self.vm.wait():
            self.vm.advance(minutes=minutes)
        self._settle()

    def _settle(self):
        """Follow travel requests and due events until nothing more happens."""
        for _ in range(50):
            if self._travel:
                dest = self._travel[-1]
                self._travel = []
                if 1 <= dest <= self.pack.room_count:
                    self.room = self.pack.room(dest)  # the script already put the player there
                continue
            if self.vm.choices():
                break           # a menu is open: the game waits for it before checking events
            if not self.vm.fire_events():
                break
        self._end_sentence()
        self._observe()
        if self._effects:
            self.tail_effects += self._effects
            self._effects = []
        self.menu_parent = None
        self._save_or_load()
        if self.held and self.held not in self.vm.inventory():
            self.held = None
        if self.talk_with and (not self.vm.choices() or self.talk_with not in self._present()):
            self.talk_with = None     # the answer is over (@0x0fdb shows only the replies offered)
        if not self._next_chapter():
            self.redraw()

    # ---- saved games ----
    def save_path(self, slot):
        return os.path.join(SAVE_DIR, "KGBPY%d.SAV" % slot)

    def _mark_saves(self):
        """cur[0x49..0x4c]: which slots hold a game (the script offers Load for those)."""
        for k in range(4):
            self.vm.data[self.vm.cur + 0x49 + k] = 1 if os.path.exists(self.save_path(k + 1)) else 0

    def _save_or_load(self):
        """The settings menu's slots set cur[0x4d]: 128 + n saves in slot n, n loads it. The
        port keeps its own save files (the original's KGBn.SAV is only partly understood)."""
        v = self.vm.cur_byte(0x4D)
        if not v:
            return
        self.vm.data[self.vm.cur + 0x4D] = 0
        if v > 128:
            self.save_game(v - 128)
        elif v <= 4:
            self.load_game(v)

    def save_game(self, slot):
        os.makedirs(SAVE_DIR, exist_ok=True)
        state = {"version": 1, "chapter": self.chapter, "lang": self.lang, "data": bytes(self.vm.data),
                 "carrying": self.vm.carrying, "carry": dict(self.vm.carry), "carry_engine": dict(self.carry),
                 "room": self.room.number, "visited": sorted(self.visited), "held": self.held,
                 "verb_mode": self.verb_mode}
        with open(self.save_path(slot), "wb") as f:
            pickle.dump(state, f)
        self._mark_saves()

    def load_game(self, slot):
        try:
            with open(self.save_path(slot), "rb") as f:
                state = pickle.load(f)
        except (OSError, pickle.UnpicklingError, EOFError):
            return False
        self.carry = dict(state.get("carry_engine", {}))
        self.load_chapter(state["chapter"])
        self.vm.data[:] = state["data"]
        self.vm.carrying = state.get("carrying", 0)
        self.vm.carry = dict(state.get("carry", {}))
        self.messages, self._effects, self.tail_effects = [], [], []
        self.visited = set(state.get("visited", ()))
        self.held, self.verb_mode, self.mode = state.get("held"), state.get("verb_mode"), None
        self.goto(state["room"])
        self._seen = self.live_scene()
        self._mark_saves()
        return True

    def _next_chapter(self):
        """Leave the chapter when the script set next_chapter (main loop @0x002b), once the
        last message has been read: another chapter, 252 a new game, 254 this chapter again,
        255 quit. 253 (restore a saved game) does nothing yet."""
        v = self.vm.cur_byte(V.NEXT_CHAPTER)
        if self.messages or v == self.chapter:
            return False
        if v == 255:
            self.finished = True
            return False
        if v == 252:
            v = 1
        elif v == 254:
            v = self.chapter
        if v not in self.game.chapter_numbers():
            return False
        self.load_chapter(v)
        return True

    def stop_talking(self):
        self.talk_with = None
        self.vm.reset_choices()
        self.menu_parent = None

    # ---- hooks called by the script ----
    def say(self, phrase, speaker, more=False, narration=False):
        self._piece(self.text.get(phrase), more, self._who(narration))

    def say_at(self, offset, speaker, more=False, narration=False):
        self._piece(self.text.at(offset), more, self._who(narration))

    def _who(self, narration):
        """0 for narration, else the speaker: the character in cur+0x28 when the line is shown
        (set by `A1 nn` and kept across ops), or YOU when there is none."""
        if narration:
            return 0
        return self.vm.cur_byte(V.CUR_CHR) or YOU

    def speaker_name(self, who):
        try:
            s = self.text.get(self.vm.field(1, who, 8, True) & 0xFFF).strip()
        except Exception:
            s = ""
        return s[:1].upper() + s[1:]

    def reply(self, phrase):
        pass                                          # shown by choose(), which knows the heading

    def say_var(self, value, more=False):
        self._piece(str(value), more, None)

    def _piece(self, text, more, who):
        """The script builds sentences from pieces ("You find", "a", "pack of cards", "."); the
        first piece decides how the sentence is shown."""
        text = self._fill(text).strip()
        if text:
            if not self._sentence and who is not None:
                self._sentence_who = who
            if self._sentence and text[0] not in ".,;:!?":
                self._sentence += " "
            self._sentence += text
        if not more:
            self._end_sentence()

    def _end_sentence(self):
        for page in self._sentence.split("\n"):       # '^' starts a new box (as in the original)
            if page.strip():
                self._add(Message(page.strip(), self._sentence_who))
        self._sentence, self._sentence_who = "", 0

    def _add(self, m):
        m.scene = self._observe()
        m.effects, self._effects = self._effects, []
        if self.tail_effects and not self.messages:   # not played yet: they come first
            m.effects[:0], self.tail_effects = self.tail_effects, []
        self.messages.append(m)

    def _fill(self, text):
        if self.subject:
            text = _TARGET.sub(" " + self.name(*self.subject), text)
        if self.held:
            text = _HELD.sub(" " + self.name(V.ITEM, self.held), text)
        return _PLACEHOLDER.sub("", text)

    def _message(self, text):
        self._piece(text, False, 0)

    def travel(self, room):
        self._travel.append(room)
        self._observe()

    # ---- names ----
    def name(self, kind, n, article=True):
        """'the guard', 'Tsibulenko', 'the ID card'."""
        if kind == V.ROOM:
            return self.room_name(n) or "the room"
        k = {V.CHR: 1, V.ITEM: 3, V.LINK: 4}[kind]
        try:
            s = self.text.get(self.vm.field(k, n, 8, True) & 0xFFF).strip()
        except Exception:
            s = ""
        if not s:
            return "it"
        if article and not _proper(s):
            s = self.text.get(V.VERB_PHRASE + 40) + " " + s     # "the"
        return s

    def verb_text(self, verb, kind=None, n=None):
        """'Inspect the port.', 'Give the ID card to the guard.'"""
        saved = self.subject
        if kind is not None:
            self.subject = (kind, n)
        try:
            return self._fill(self.text.get(V.VERB_PHRASE + verb)).strip()
        finally:
            self.subject = saved

    # ---- what is under the mouse ----
    def zone_at(self, x, y):
        """The front-most zone at (x, y); character zones count only while that character stands
        there (KGBPRG 0x47e0: the zone matching the character's sprite, else its first zone)."""
        here = self._present()
        for z in self.room.zones:
            if not z.contains(x, y):
                continue
            ch = z.character
            if ch is None or self._standing(z, here):
                return z
        return None

    def _standing(self, z, here):
        c, spr = z.character
        if c not in here:
            return False
        if here[c] == spr:
            return True
        mine = [q for q in self.room.zones if q.character and q.character[0] == c]
        return not any(q.character[1] == here[c] for q in mine) and mine[0] is z

    def target_of(self, z):
        """(kind, n) of a zone: a character, a link (door or object) or the room."""
        if z is None:
            return None
        if z.character:
            return V.CHR, z.character[0]
        if z.link is not None:
            return V.LINK, z.link
        return V.ROOM, self.room.number

    def target_at(self, x, y):
        if y >= VIEW_H:
            return None
        if self.mode == "map":
            return None
        if self.mode == "inventory":
            for (kind, n), (x1, y1, x2, y2) in self.inventory_spots():
                if x1 <= x < x2 and y1 <= y < y2:
                    return kind, n
            return None
        return self.target_of(self.zone_at(x, y))

    # ---- the inventory screen, the map, the middle slot ----
    def ob(self, n):
        """OB bank frame n (1-based), or None."""
        return self.objects[n - 1] if 1 <= n <= len(self.objects) and self.objects[n - 1].pixels else None

    def outfit_frame(self):
        o = self.vm.cur_byte(0x3B)
        return self.vm.field(3, o, 7) if o else 0

    def inventory_spots(self):
        """[((kind, n), rect)]: Rukov's figure, then each item where sub_0a7c draws it."""
        out = []
        f = self.ob(self.outfit_frame())
        if f:
            fx, fy = FIGURE_AT
            out.append(((V.CHR, PLAYER), (fx, fy, fx + f.w, fy + f.h)))
        for k, i in enumerate(self.vm.inventory()):
            f = self.ob(self.vm.get((0x7E << 8) | i))
            if not f:
                continue
            cx = ITEMS_AT[0] + ITEMS_DX * (k % ITEMS_PER_ROW)
            cy = ITEMS_AT[1] - ITEMS_DY * (k // ITEMS_PER_ROW)
            x1, y1 = cx - f.w // 2, cy - f.h // 2
            out.append(((V.ITEM, i), (x1, y1, x1 + f.w, y1 + f.h)))
        return out

    def map_room(self):
        """The MAPn.PAC room (a floor plan) that holds the current room, or None."""
        if not self.map_pack:
            return None
        for m in range(1, self.map_pack.room_count + 1):
            if any(z.action == self.room.number for z in self.map_pack.zones(m)):
                return m
        return None

    def default_verb(self, target):
        if self.vm.carrying:
            return self.vm.drag_verb(*target)
        if self.verb_mode is not None and not self.held:
            return self.verb_mode
        if self.mode == "inventory" and target[0] == V.ITEM and not self.held:
            return V.TAKE                             # "Take the rubles." (recording of the original)
        return self.vm.default_verb(target[0], target[1], self.held)

    def exit_of(self, z):
        """Room a door zone leads to from the current room (via the script's link table), or None."""
        if z is None or z.link is None:
            return None
        dest = self.state.through(z.link, self.room.number)
        return dest if dest and 1 <= dest <= self.pack.room_count else None

    def leaves(self, z):
        """True for a street door: it leaves the location (the script then offers destinations)."""
        return z is not None and z.link is not None and \
            self.state.through(z.link, self.room.number) == LEAVE

    # ---- actions ----
    def do(self, verb, kind, n):
        """Perform a verb on a target and show what follows."""
        if self.mode == "inventory" and verb == V.TAKE and kind == V.ITEM and n in self.vm.inventory():
            self.hold(n)                              # taken in hand, the pointer shows it
            return
        self.subject = (kind, n)
        self.menu = None
        self._action_link = n if kind == V.LINK else None
        if self.vm.carrying:
            self.vm.drag(kind, n, verb if V.BODY_INTO <= verb <= V.LEAVE_BODY else None)   # every click drags the body (or leaves it)
            self._settle()
            return
        if verb == V.MOVE and kind == V.CHR and self.vm.can_carry(n):
            self.vm.carrying = n                      # pick the body up: no script runs
            return
        if verb == V.GO and kind == V.LINK:
            self.go_through(n)
            return
        held = self.held if verb in V.HELD_VERBS else None
        if held and kind == V.CHR:
            self.subject = (V.ITEM, held)             # @0x0765: <1ffc> names the item ("doesn't want the …")
        self.talk_with = self.vm.talking = None
        self.last_line = None                         # a new talk starts without the old blue line
        self.vm.act(verb, kind, n, held)
        if kind == V.CHR and self.vm.talking == n and self.vm.choices():
            self.talk_with = n                        # the talk menu is open
        if held:
            self._end_sentence()
            self.held = None                          # back in the pocket after use
        if verb in (V.INSPECT, V.USE_ON) and kind == V.LINK:
            self._offer_found(n)
        if verb == V.INSPECT and kind == V.CHR:
            self._offer_searched(n)
        self._settle()

    def _offer_searched(self, who):
        items = self.vm.searched(who)
        if items and not self.vm.choices():
            take = [(self._take_text(i), False, (lambda i=i: self._take_from(i, who))) for i in items]
            self.menu = (self.name(V.CHR, who) + ":", take)

    def _take_from(self, item, who):
        self.vm.take_from(item, who)
        self._offer_searched(who)

    def go_through(self, link):
        said = len(self.messages)
        self.vm.use_door(link)
        if not self._travel and len(self.messages) == said and not self._sentence \
                and not self.vm.choices():
            dest = self.state.through(link, self.room.number)   # the script had nothing to say
            if dest and dest != LEAVE and 1 <= dest <= self.pack.room_count:
                self._travel.append(dest)
        self._settle()

    def use_door(self, z):
        self.go_through(z.link)

    def _offer_found(self, link):
        if self.vm.field(4, link, 0) & 0x04:          # locked (bit 5): you found nothing
            return
        items = self.vm.items_at(self.room.number, link)
        if items:
            take = [(self._take_text(i), False, (lambda i=i: self._take(i, link))) for i in items]
            self.menu = (self.name(V.LINK, link)[:1].upper() + self.name(V.LINK, link)[1:] + ":", take)

    def _take_text(self, i):
        kind = self.vm.field(3, i, V.ITEM_TYPE)
        if kind in (25, 26):                          # money: the amount is the item's word 7
            return "Take the %d %s." % (self.vm.field(3, i, 14, True), "rubles" if kind == 25 else "dollars")
        return self.verb_text(V.TAKE, V.ITEM, i)

    def _take(self, item, link):
        self.subject = (V.ITEM, item)
        self.vm.take(item, link)
        self._settle()
        if not self.vm.choices():
            self._offer_found(link)                   # the rest of what is there

    def verb_menu(self, target):
        kind, n = target
        verbs = [v for v in self.vm.verbs_for(kind, bool(self.held)) if not (kind == V.LINK and v == V.TAKE)]
        if self.vm.carrying:
            verbs = sorted({self.vm.drag_verb(kind, n), V.LEAVE_BODY})
        elif kind == V.CHR and not self.held and self.vm.can_carry(n):
            verbs.append(V.MOVE)
        if self.held:
            verbs.append(V.POCKET)
        items = []
        for v in verbs:
            if v == V.POCKET:
                items.append((self.verb_text(v), False, self.pocket))
            else:
                items.append((self.verb_text(v, kind, n), False, (lambda v=v: self.do(v, kind, n))))
        name = self.name(kind, n)
        self.menu = (name[:1].upper() + name[1:] + ":", items)

    def inventory_menu(self):
        items = []
        for i in self.vm.inventory():
            items.append((self.name(V.ITEM, i, article=False), True, (lambda i=i: self._item_menu(i))))
        self.menu = ("You are carrying:" if items else "You aren't carrying anything.", items)

    def _item_menu(self, i):
        items = [(self.verb_text(V.TAKE, V.ITEM, i), False, (lambda: self.hold(i)))]
        for v in self.vm.verbs_for(V.ITEM):
            items.append((self.verb_text(v, V.ITEM, i), False, (lambda v=v: self.do(v, V.ITEM, i))))
        if self.held and self.held != i:
            items.append((self.verb_text(V.USE_ON, V.ITEM, i), False,
                          (lambda: self.do(V.USE_ON, V.ITEM, i))))
        name = self.name(V.ITEM, i, article=False)
        self.menu = (name[:1].upper() + name[1:] + ":", items)

    def hold(self, item):
        """Take an inventory item in hand: the next click uses it."""
        self.held = item
        self.menu = None

    def pocket(self):
        self.held = None
        self.menu = None

    # ---- choices: the engine's own menu, else the script's ----
    def choice_list(self):
        """(header, [(entry, text, has_children)]) for the menu being shown."""
        if self.menu:
            header, items = self.menu
            return header, [(i, t, kids) for i, (t, kids, _) in enumerate(items)]
        if self.menu_parent is not None and not any(
                e == self.menu_parent for e, _, _, _ in self.vm.choices()) and \
                not self.vm.choices(self.menu_parent):
            self.menu_parent = None
        items = [(e, self._choice_text(off), kids) for e, off, h, kids in self.vm.choices(self.menu_parent)]
        return None, items          # no "You say" heading over a topic's replies (as in the original)

    def _entry_text(self, entry):
        return self._choice_text(int.from_bytes(self.vm.data[entry + 2:entry + 4], "little"))

    def _choice_text(self, offset):
        saved = self.subject
        who = self.talk_with or self.vm.talking
        if who:                                       # <1ffe> = the conversation partner (@0x30d2)
            self.subject = (V.CHR, who)
        try:
            return self._fill(self.text.at(offset)).strip()
        except Exception:
            return "?"
        finally:
            self.subject = saved

    def choose(self, entry, has_children):
        if self.menu:
            action = self.menu[1][entry][2]
            self.menu = None
            action()
            return
        if has_children:
            self.menu_parent = entry
            self.choice_scroll = 0
            return
        # The reply chosen is not shown again (as in the original): only the answer follows.
        self.choice_scroll = 0
        self.vm.choose(entry)
        self._settle()

    # ---- layout of the overlays, in 320x200 coordinates ----
    def portrait_of(self, who):
        """The speaker's portrait file (@0x62e5): character byte +6, low 7 bits = 1-based index in
        the chapter's list; shown if the speaker is here and nobody else visible is, or bit 7."""
        if who <= 0:
            return None
        n = self.vm.field(1, who, 6)
        names = PORTRAITS.get(self.chapter, ())
        if not 1 <= (n & 0x7F) <= len(names):
            return None
        here = self.view_scene()[1]
        if who not in here:
            return None
        others = [c for c in here if c != who and not self.vm.field(1, c, 1) & 0xF0]
        if others and not n & 0x80:
            return None
        return names[(n & 0x7F) - 1]

    def speaker_zone(self, who, scene=None):
        """The zone of the speaker as they stand in the scene (as @0x4997 finds it)."""
        room, here = scene or self.view_scene()
        if who not in here:
            return None
        zones = self.pack.room(room).zones
        mine = [z for z in zones if z.character and z.character[0] == who]
        return next((z for z in mine if z.character[1] == here[who]), mine[0] if mine else None)

    def speaker_place(self, who):
        """(centre x, top y) of the speaker's zone in this room, for the box near them."""
        z = self.speaker_zone(who)
        return ((z.x1 + z.x2) // 2, z.y1) if z else (SCREEN_W // 2, 60)

    def portrait_backdrop(self, who):
        """The 80x38 piece of the empty room around the speaker that @0x62e5 enlarges 4x behind
        the portrait: centre of their zone less 20 (less 60 on the right half), top of the zone."""
        room, _ = self.view_scene()
        z = self.speaker_zone(who)
        cx = max(20, min(300, ((z.x1 + z.x2) // 2) & ~1 if z else 160))
        x = cx - 20 if cx < 160 else cx - 60
        y = max(0, min(0x6E, z.y1 if z else 40))
        return self.screen_for((room, {})), (x, y, 80, 38)

    def small_width(self, text):
        """Width of a text in the small font POLS (glyph widths + 1 pixel between letters)."""
        if not hasattr(self, "_pols"):
            self._pols = [f.w for f in self.game.load_bank("POLS")]
        text = text.replace("\u2026", "...")
        ws = [self._pols[ord(c) - 32] if 32 <= ord(c) < 32 + len(self._pols) else 5 for c in text]
        return sum(ws) + len(ws) - 1 if ws else 0

    def _wrap_small(self, text, limit):
        lines, cur = [], ""
        for word in text.split():
            trial = (cur + " " + word).strip()
            if cur and self.small_width(trial) > limit:
                lines.append(cur)
                cur = word
            else:
                cur = trial
        return lines + [cur] if cur else lines or [""]

    def choice_box(self):
        """(x, y, w, h, header, [(entry, lines, kids, rect)]) or None: the beige reply panel, laid
        out like @0x2740: each reply is its text width + 12 (at most 284; a longer one takes two
        rows), the panel is the widest + 30, centred; 11-pixel rows, 3 to 5 shown, centred on
        y 128; more rows scroll with the arrows in the right-hand column."""
        if self.messages:
            return None
        header, items = self.choice_list()
        if not items and not (self.menu and header):
            return None
        rows = []                                     # (entry, line, kids, first row of the entry)
        if header:
            rows.append((None, header, False, True))
        widest = self.small_width(header) + 12 if header else 0
        for e, text, kids in items:
            w = self.small_width(text) + 12 + (8 if kids else 0)
            lines = [text] if w <= CHOICE_MAX_W else self._wrap_small(text, CHOICE_MAX_W - 12)
            widest = max(widest, min(w, CHOICE_MAX_W))
            for k, line in enumerate(lines):
                rows.append((e, line, kids and k == len(lines) - 1, k == 0))
        shown = max(3, min(CHOICE_ROWS_MAX, len(rows)))
        self.choice_scroll = max(0, min(getattr(self, "choice_scroll", 0), len(rows) - shown))
        w = widest + 30
        x = (SCREEN_W - w) // 2
        h = shown * CHOICE_ROW_H
        y = 128 - h // 2
        out, by_entry = [], {}
        for r, (e, line, kids, first) in enumerate(rows[self.choice_scroll:self.choice_scroll + shown]):
            rect = (x + CHOICE_ARROW_W, y + r * CHOICE_ROW_H, w - 2 * CHOICE_ARROW_W - 1, CHOICE_ROW_H)
            out.append((e, line, kids, rect))
        self._choice_more = (self.choice_scroll > 0, self.choice_scroll + shown < len(rows))
        return x, y, w, h, None, out

    def choice_arrows(self):
        """((up rect or None), (down rect or None)) in the panel's right-hand column."""
        box = self.choice_box()
        if not box:
            return None, None
        x, y, w, h = box[:4]
        up, down = self._choice_more
        ax = x + w - CHOICE_ARROW_W
        return ((ax, y + 1, CHOICE_ARROW_W - 1, 14) if up else None,
                (ax, y + h - 15, CHOICE_ARROW_W - 1, 14) if down else None)

    def choice_back(self):
        """The left column: (rect, True when it leads back to the parent menu)."""
        box = self.choice_box()
        if not box:
            return None
        x, y, w, h = box[:4]
        return (x + 1, y + 1, CHOICE_ARROW_W - 2, h - 2), self.menu_parent is not None

    def pointer(self, mouse):
        """(bank, frame, colour shift, centred) of the mouse pointer (sub_571e)."""
        if mouse[1] >= VIEW_H or self.choice_box() or self.menu:
            return self.cursors, CURSOR_ARROW, 0, False
        if self.vm.carrying or self.held:
            n = 18 if self.vm.carrying else self.vm.get((0x7E << 8) | self.held)
            if 1 <= n <= len(self.objects) and self.objects[n - 1].pixels:
                return self.objects, n - 1, 0, True
        if self.square:
            verb = self.verb_mode or 0
            return self.cursors, verb, 0, True
        t = None if self.messages else self.target_at(*mouse)
        if t is None:
            return self.cursors, self.verb_mode or 0, NO_TARGET_SHIFT, True
        verb = self.default_verb(t)
        if not 0 <= verb <= 10:
            verb = self.verb_mode or 0
        return self.cursors, verb, 0, True

    def cursor_word(self, mouse):
        """The verb's word beside the cursor ('TALK', 'INSPECT')."""
        if self.messages or self.choice_box():
            return ""
        t = self.target_at(*mouse)
        if t is None:
            return ""
        s = self.verb_text(self.default_verb(t), *t).split()
        return s[0].rstrip(".").upper() if s else ""

    def choice_at(self, mx, my):
        box = self.choice_box()
        if box and box[5] and box[5][0][0] is None and len(box[5]) == 1:
            return None
        if box:
            for e, t, kids, (x, y, w, h) in box[5]:
                if x <= mx < x + w and y <= my < y + h:
                    return e, kids
        return None

    def talking_to(self):
        """The conversation partner while their replies are offered, else None."""
        if self.messages or not self.vm.choices():
            return None
        return self.talk_with or self.vm.talking or None

    def _dismiss(self):
        """Click a message away; a character's line is kept to show (in blue) with the replies."""
        m = self.messages.pop(0)
        if getattr(m, "speaker", 0) > 0:
            self.last_line = m

    def status(self, mouse):
        """What a left click would do, like the game's status line: 'Inspect the port.'
        ('Talk to the young woman.' while the replies are shown)."""
        if self.choice_box() and self.talking_to() and not self.menu:
            return self.verb_text(V.TALK, V.CHR, self.talking_to())
        if not mouse or self.messages or self.choice_box():
            return ""
        t = self.target_at(*mouse)
        if t is None:
            return self.verb_text(V.POCKET) if self.held else ""
        return self.verb_text(self.default_verb(t), *t)

    # ---- input ----
    def click(self, x, y):
        if self.skip_effects():
            return True
        if self.square:
            return self.square_click(x, y)
        if self.messages:
            self._dismiss()
            self._next_chapter()
            return True
        back = self.choice_back()
        if back and back[1]:
            r = back[0]
            if r[0] <= x < r[0] + r[2] and r[1] <= y < r[1] + r[3]:
                self.back()
                return True
        up, down = self.choice_arrows()
        for rect, step in ((up, -1), (down, 1)):
            if rect and rect[0] <= x < rect[0] + rect[2] and rect[1] <= y < rect[1] + rect[3]:
                self.choice_scroll += step
                return True
        hit = self.choice_at(x, y)
        if hit:
            self.choose(*hit)
            return True
        if self.menu:                 # a click outside the engine's menu closes it
            self.menu = None
            return True
        def inside(r):
            return r[0] <= x < r[2] and r[1] <= y < r[3]
        if inside(HOURGLASS):
            self.mode = None
            self.pass_time()
            return True
        if inside(SETTINGS_BUTTON):
            self.mode = None
            self.do(SETTINGS_VERB, V.ROOM, self.room.number)
            return True
        if inside(MAP_BUTTON):
            self.mode = None if self.mode == "map" else "map"
            return True
        if inside(SLOT):
            if self.mode:
                self.mode = None                      # back to the room (the item stays in hand)
            elif self.held:
                self.pocket()
            else:
                self.mode = "inventory"
            return True
        t = self.target_at(x, y)
        if t is not None:
            self.do(self.default_verb(t), *t)
            return True
        if self.mode == "inventory" and self.held and y < VIEW_H:
            self.pocket()                             # "Put the rubles back in your pocket."
            return True
        return False

    def right_click(self, x, y):
        """Open the verb square around the mouse (closing it if open); while text or a menu
        is up, the same as back()."""
        if self.square:
            self.square = None
            return True
        if self.messages or self.menu or self.choice_box() or y >= VIEW_H:
            return self.back()
        f = self.cursors[self.square_frame()]
        self.square = (max(0, min(SCREEN_W - f.w, x - f.w // 2)),
                       max(0, min(SCREEN_H - f.h, y - f.h // 2)))
        return True

    def button_at(self, x, y):
        """The panel button under the pointer (its outline rectangle), or None."""
        if self.messages or self.square:
            return None
        return next((r for r in BUTTON_OUTLINES if r[0] <= x <= r[2] and r[1] <= y <= r[3]), None)

    def square_button_at(self, x, y):
        """The square's button under the pointer as an outline rectangle (edges inclusive)."""
        if not self.square:
            return None
        sx, sy = self.square
        buttons = SMALL_SQUARE_BUTTONS if self.mode == "inventory" else SQUARE_BUTTONS
        for x1, x2, y1, y2 in buttons:
            if sx + x1 <= x <= sx + x2 and sy + y1 <= y <= sy + y2:
                return sx + x1, sy + y1, sx + x2, sy + y2
        return None

    def square_frame(self):
        return SMALL_SQUARE_FRAME if self.mode == "inventory" else SQUARE_FRAME

    def square_click(self, x, y):
        """A click while the square is open: a button chooses the pointer's verb (and puts the
        item in hand away, @0x0c93); anywhere else closes the square."""
        sx, sy = self.square
        self.square = None
        small = self.mode == "inventory"
        buttons = SMALL_SQUARE_BUTTONS if small else SQUARE_BUTTONS
        for k, (x1, x2, y1, y2) in enumerate(buttons):
            verb = SMALL_SQUARE_VERBS[k] if small else k
            if sx + x1 <= x <= sx + x2 and sy + y1 <= y <= sy + y2:
                self.verb_mode = None if verb == SMART else verb
                self.held = None
                return True
        return True

    def back(self):
        """Esc: dismiss a message, close a menu, put the item in hand away. False if nothing to do."""
        if self.messages:
            self._dismiss()
            return True
        if self.menu:
            self.menu = None
            return True
        if self.menu_parent is not None:
            self.menu_parent = None
            return True
        if self.talk_with:
            self.stop_talking()
            return True
        if self.held:
            self.pocket()
            return True
        return False

    # ---- drawing (8-bit buffer -> pygame) ----
    def frame(self):
        """The 320x200 8-bit frame: room, panel, characters (and zone outlines when debugging).
        Text, menus and the cursor go on top in RGB (kgb/display.py)."""
        if self.vm.room == self.room.number:
            self.visited.add(self.room.number)
        buf = bytearray(self.screen_for(self.view_scene()))
        room_view = bytes(buf[:SCREEN_W * VIEW_H])
        if self.mode:
            buf[:SCREEN_W * VIEW_H] = bytes([BEIGE]) * (SCREEN_W * VIEW_H)
            if self.mode == "inventory":
                self._draw_inventory(buf)
            else:
                self._draw_map(buf)
        self._draw_slot(buf, room_view)
        if self.mode:
            return buf
        if self.debug and self.view_scene()[0] == self.room.number:
            here = self._present()
            for z in self.room.zones:
                if z.character and not self._standing(z, here):
                    continue
                door = self.exit_of(z) or self.leaves(z)
                _rect(buf, z.x1, z.y1, z.x2 - 1, z.y2 - 1,
                      15 if door else 10 if z.character else 12)
        return buf

    def _blit8(self, buf, spr, x0, y0, clip_h=SCREEN_H):
        for yy in range(spr.h):
            y = y0 + yy
            if not 0 <= y < clip_h:
                continue
            row = yy * spr.stride
            for xx in range(spr.w):
                x = x0 + xx
                c = spr.pixels[row + xx]
                if c and 0 <= x < SCREEN_W:
                    buf[y * SCREEN_W + x] = c

    @staticmethod
    def _shrink_steps(n):
        """Source indices kept by sub_6bbd's 52/256 step (an accumulator starting full)."""
        out, acc = [], 0x100
        for k in range(n):
            if acc >= 0x100:
                acc &= 0xFF
                out.append(k)
            acc += SHRINK
        return out

    def _shrunk(self, pixels, w, h, stride):
        xs, ys = self._shrink_steps(w), self._shrink_steps(h)
        return len(xs), len(ys), [pixels[y * stride + x] for y in ys for x in xs]

    def _draw_inventory(self, buf):
        f = self.ob(self.outfit_frame())
        if f:
            self._blit8(buf, f, *FIGURE_AT, clip_h=VIEW_H)
        for (kind, n), (x1, y1, x2, y2) in self.inventory_spots():
            if kind == V.ITEM and n != self.held:
                self._blit8(buf, self.ob(self.vm.get((0x7E << 8) | n)), x1, y1, clip_h=VIEW_H)

    def _draw_map(self, buf):
        """The floor plan, showing only the rooms visited (frames, thumbnails, doors)."""
        m = self.map_room()
        if not m:
            return
        _, plan = render_room(self.map_pack, m)
        for z in self.map_pack.zones(m):
            if z.action not in self.visited:
                continue
            for y in range(max(0, z.y1 - 1), min(VIEW_H, z.y2 + 2)):
                for x in range(max(0, z.x1 - 1), min(SCREEN_W, z.x2 + 2)):
                    c = plan[y * SCREEN_W + x]
                    if c:
                        buf[y * SCREEN_W + x] = c

    def _draw_slot(self, buf, room_view):
        """The middle slot (sub_0b1a): Rukov small with his items in tiny rows; on the map and
        inventory screens, the room shrunk instead (the way back)."""
        x1, y1, x2, y2 = SLOT
        for y in range(y1, y2):
            buf[y * SCREEN_W + x1:y * SCREEN_W + x2] = bytes([BEIGE]) * (x2 - x1)
        def put(w, h, px, x0, y0):
            for yy in range(h):
                for xx in range(w):
                    c = px[yy * w + xx]
                    x, y = x0 + xx, y0 + yy
                    if c and x1 <= x < x2 and y1 <= y < y2:
                        buf[y * SCREEN_W + x] = c
        if self.mode:
            put(*self._shrunk(room_view, SCREEN_W, VIEW_H, SCREEN_W), x1, y1)
            return
        f = self.ob(self.outfit_frame())
        if f:
            put(*self._shrunk(f.pixels, f.w, f.h, f.stride), x1 + 4, y1 + 2)
        for k, i in enumerate(self.vm.inventory()):
            g = self.ob(self.vm.get((0x7E << 8) | i))
            if not g:
                continue
            w, h, px = self._shrunk(g.pixels, g.w, g.h, g.stride)
            cx, cy = x1 + 0x15 + 6 * (k % 7), y1 + 0x1A - 4 * (k // 7)
            put(w, h, px, cx - w // 2, cy - h // 2)

    def clock_text(self):
        day, hour, minute, _ = self.vm.clock
        return "day %d %02d:%02d" % (day, hour, minute)

    def caption(self, mouse=None):
        s = "%s  chapter %d  %s  room %d: %s" % (self.game.edition, self.chapter, self.clock_text(),
                                                 self.room.number, self.room_name() or "?")
        if self.held:
            s += "  |  in hand: %s" % self.name(V.ITEM, self.held, article=False)
        z = self.zone_at(*mouse) if mouse and mouse[1] < VIEW_H else None
        if z is not None:
            dest = self.exit_of(z)
            s += "  |  zone %04x" % z.action
            if dest:
                s += "  (to room %d: %s)" % (dest, self.room_name(dest) or "?")
            elif self.leaves(z):
                s += "  (leave)"
        return s


def _rect(buf, x1, y1, x2, y2, c):
    for x in range(max(0, x1), min(SCREEN_W, x2 + 1)):
        for y in (y1, y2):
            if 0 <= y < SCREEN_H:
                buf[y * SCREEN_W + x] = c
    for y in range(max(0, y1), min(SCREEN_H, y2 + 1)):
        for x in (x1, x2):
            if 0 <= x < SCREEN_W:
                buf[y * SCREEN_W + x] = c


def snapshot(eng, path, mouse=(160, 100)):
    """Save what the window would show now (for tests and scripted play-throughs; no window)."""
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    import pygame
    if not pygame.get_init():
        pygame.init()
    if not hasattr(eng, "display"):
        eng.display = Display(eng.game)
    img = eng.display.compose(eng, mouse)
    pygame.image.save(pygame.transform.scale(img, (SCREEN_W * SCALE, SCREEN_H * SCALE)), path)


def run(game_path, chapter=1, room=None, debug=False, screenshot=None, clicks=()):
    """Open the game window. With `screenshot`, play `clicks` ((x, y), ("right", x, y), "wait" or
    "inventory"), render one frame to that PNG and exit (no window)."""
    if screenshot:
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    import pygame

    try:
        eng = Engine(GameDir(game_path), chapter, room, debug)
    except ValueError as e:
        print(e)
        return 2
    pygame.init()
    display = Display(eng.game, animate=not screenshot)

    def present(window, mouse):
        now = None if screenshot else pygame.time.get_ticks()
        window.blit(pygame.transform.scale(display.compose(eng, mouse, now), window.get_size()), (0, 0))
        pygame.display.flip()

    if screenshot:
        window = pygame.display.set_mode((SCREEN_W * SCALE, SCREEN_H * SCALE))
        mouse = (160, 100)
        for c in clicks:
            if c == "wait":
                eng.pass_time()
            elif c == "inventory":
                eng.mode = "inventory"
            elif c[0] == "right":
                eng.right_click(c[1], c[2])
                mouse = c[1:]
            elif c[0] == "hover":
                mouse = c[1:]
            else:
                eng.click(*c)
                mouse = c
        present(window, mouse)
        pygame.image.save(window, screenshot)
        pygame.quit()
        return 0

    window = pygame.display.set_mode((SCREEN_W * SCALE, SCREEN_H * SCALE))
    pygame.mouse.set_visible(False)
    clock = pygame.time.Clock()
    mouse = (160, 100)
    running = True
    while running:
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                running = False
            elif ev.type == pygame.MOUSEMOTION:
                mouse = (ev.pos[0] // SCALE, ev.pos[1] // SCALE)
            elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                eng.click(*mouse)
            elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 3:
                eng.right_click(*mouse)
            elif ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE:
                    if not eng.back():
                        running = False
                elif ev.key in (pygame.K_SPACE, pygame.K_RETURN):
                    eng.back()
                elif ev.key == pygame.K_w:
                    eng.pass_time()
                elif ev.key in (pygame.K_i, pygame.K_TAB):
                    if eng.menu:
                        eng.menu = None
                    elif not eng.messages:
                        eng.mode = None if eng.mode == "inventory" else "inventory"
                elif ev.key == pygame.K_F1:
                    eng.debug = not eng.debug
                elif ev.key == pygame.K_PAGEUP:
                    eng.goto(eng.room.number + 1)
                elif ev.key == pygame.K_PAGEDOWN:
                    eng.goto(eng.room.number - 1)
                elif pygame.K_1 <= ev.key <= pygame.K_9 and \
                        ev.key - pygame.K_0 in eng.game.chapter_numbers():
                    eng.load_chapter(ev.key - pygame.K_0)
        pygame.display.set_caption(eng.caption(mouse))
        present(window, mouse)
        clock.tick(60)
    pygame.quit()
    return 0
