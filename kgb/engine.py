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
import math
import os
import pickle
import re
import struct
import time

from . import vm as V
from . import useful
from .gamefiles import BETA, GameDir
from .pac import Pack, render_room
from .script import Script
from .smooth import enhanced
from .state import LEAVE
from .vm import Hooks, Machine
from .warnings import Warnings
from .rewind import Journal, Moment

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
MENU_ROWS_MAX, MENU_MIN_W, MENU_HEADER_H = 9, 200, 14     # the port's own menus (settings ...)
GAME_FADE_MS = 400                 # into the game after the opening; out of it on quitting
QUIT_PROMPT_MS = 3000              # Esc with nothing to close asks for a second Esc this long
# The full-screen list of saved games: a title bar, then rows with a picture on the right.
THUMB_W, THUMB_H = 80, 37                                 # the room's 320 x 148, a quarter
SAVES_X, SAVES_Y, SAVES_W, SAVES_ROW_H, SAVES_GAP, SAVES_SHOWN = 8, 22, 286, 41, 3, 4
SAVES_BACK = (8, 3, 16, 15)                               # the way back, in the title bar
SAVES_NEW = (238, 5, 70, 11)                              # save mode: "New save", in it too
SAVES_BUTTON_W, SAVES_BUTTON_H = 36, 11                   # a row's Delete (then Delete / Keep)
SQUARE_FRAME = 15
SQUARE_BUTTONS = [(24, 71, 33, 48), (24, 47, 0, 15), (48, 71, 0, 15), (72, 95, 0, 15),
                  (0, 23, 16, 32), (72, 95, 16, 32), (0, 23, 33, 48), (72, 95, 33, 48),
                  (0, 23, 0, 15), (24, 71, 16, 32)]          # verbs 0-8, then 9 = smart pointer
SMART = 9
# Hidden (cur[0x40] = the link hidden behind or in, @0x464b): the original shows a sign over the
# hiding place (the player's account; not traced yet). The port uses SPRITES frame 21, a 26 x 25
# picture, centred on the place's zone: a stand-in until the original's own is known.
HIDING_FRAME, HIDING_LINK = 21, 0x40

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
from . import ANDROID, HOME
SAVE_DIR = os.path.join(HOME, "saves")
# The port's settings (settings menu > Graphics): full screen or a window, the picture's size
# (a whole multiple of 320 x 200) and the background around it. Only the original sharp pixels
# for now (an upscaled set may come later).
CLASSIC_SCALE = 3                 # Automatic size for Classic graphics: 960 x 600, if it fits
DEFAULT_OPTIONS = {"fullscreen": True, "scale": 0, "background": "black", "graphics": "enhanced",
                   "ratio": "wide",     # stretched over the whole screen, or "normal": 16:10
                   "copy": "",         # copy: the game folder chosen (relative to the project)
                   "music": "enhanced",  # settings menu > Music > Sound: the AdLib tunes
                   "remaster": True,    # Enhanced: the redrawn pictures (kgb/remaster.py)
                   "warnings": True,    # the port's one-time nudges (kgb/warnings.py)
                   "hints": True,       # the port's hints (kgb/hints.py): settings menu and H key
                   "eye": False,        # a button that lights up what can be used (phones)
                   "taught": False,     # the first start's page on how to play (phones) was shown
                   "welcomed": False}   # the first start's choice (look, music, help) is made
                                         # "enhanced" (stereo, doubled) or "original", or "mt32"
                                         # (shown as MIDI: the MT-32 tunes to a MIDI device)
if ANDROID:                               # what a phone is fast enough for
    DEFAULT_OPTIONS.update(ratio="normal", music="original", eye=True)
MUSIC_DEVICES = ("enhanced", "original", "mt32")
LOOK_NOTE_MS = 2000                    # how long Ctrl+G's note stays in the corner
GRAPHICS = ("classic", "enhanced", "redrawn")   # enhanced: the port's own improvements, built up
                                       # bit by bit; redrawn: those, with the pictures drawn anew
BACKGROUNDS = ("black", "textured")    # around the picture: black, or TAB.SCR's faces (make_backdrop)
RATIOS = ("normal", "wide")
IN_USE = "\x01"                    # leads a menu line: the value in use (drawn as a mark)


def options_path():
    return os.path.join(SAVE_DIR, "options.json")


def load_options():
    import json
    o = dict(DEFAULT_OPTIONS)
    try:
        with open(options_path(), encoding="utf-8") as f:
            saved = json.load(f)
        if isinstance(saved, dict):
            o.update({k: v for k, v in saved.items() if k in o and type(v) is type(o[k])})
    except (OSError, ValueError):
        pass
    o["scale"] = max(0, o["scale"])            # 0: Automatic (Engine.scale)
    from .remaster import REDRAWN_DIR, have_patches
    if o["graphics"] not in GRAPHICS or o["graphics"] == "redrawn" and not have_patches(REDRAWN_DIR):
        o["graphics"] = DEFAULT_OPTIONS["graphics"]
    if o["background"] not in BACKGROUNDS:
        o["background"] = DEFAULT_OPTIONS["background"]
    if o["ratio"] not in RATIOS:
        o["ratio"] = DEFAULT_OPTIONS["ratio"]
    if o["music"] not in MUSIC_DEVICES:
        o["music"] = DEFAULT_OPTIONS["music"]
    return o


def save_options(options):
    import json
    try:
        os.makedirs(SAVE_DIR, exist_ok=True)
        with open(options_path(), "w", encoding="utf-8") as f:
            json.dump(options, f, indent=1)
    except OSError:
        pass
# The red outline under the pointer (recording of the original): the hit table's rectangles, edges inclusive.
# The last is rewind (entry 4, @0x5b4b; see kgb/rewind.py).
BUTTON_OUTLINES = [(5, 161, 62, 197), (69, 161, 126, 197), (138, 164, 203, 194), (215, 161, 251, 197),
                   (258, 178, 313, 197)]
REWIND_BUTTON = BUTTON_OUTLINES[4]
EYE_BUTTON = (296, 3, 317, 20)     # the port's own, on a phone: lights up what can be used
SPOT_STEP = 3                      # how finely Engine.spots looks for it
NEAR = 9                           # a tap this far beside a thing (1/320 of the picture) is on it
# While rewinding the button is cursor bank frame 14 (@0x5c84: 48 x 12 at 262,182), split into
# back and forward halves; edges inclusive.
REWIND_FRAME, REWIND_AT = 13, (262, 182)          # index in the bank (frame 14 counted from 1)
REWIND_BACK, REWIND_FORWARD = (262, 182, 285, 193), (286, 182, 309, 193)
CONTINUE_BUTTON = (212, 133, 315, 145)            # the port's "Continue from here" (view, bottom right)
SETTINGS_BUTTON = (5, 161, 63, 198)
MAP_BUTTON = (69, 161, 127, 198)
SLOT = (139, 165, 203, 194)        # DS 0x274: the middle slot (x 139-202, y 165-193)
HOURGLASS = (215, 161, 252, 198)   # panel button: let time pass
PLAYER = 0x29                      # Rukov's character number
STREETS = 12                       # chapter 1: rooms 1-12 are Kursk Street and its side streets
MICROPHONE = 28                     # chapter 2's microphone, and the lines that break it (L5bb9)
MIC_BROKEN = (2796, 2798)
RITA, RITA_ASKS = 60, 2914          # chapter 1: Rita in the cell, "My name's Rita. Who are you?"
# Chapter 1: Belussov on the landing. The replies that get you further with him now (see
# _belussov_relents), what he says to them, and his answers that tell his openings apart.
BELUSSOV, LANDING, INSULTED = 52, 24, 5
ANYONE_WHO_KNOWS, ANY_CRIMINALS, BIG_MOUTH, BE_NICE, SOMETHING_TO_CHECK = 2424, 2410, 2437, 2415, 2398
NOT_THE_MILITIA, NOT_ALL_NIGHT = 2417, 2374
FAMILY_MAN, COME_IN, LEANS_ON_RYUMIN, LEFORTOVO_TOPIC = 2430, 2434, 2416, 2490
RYUMIN_NAMED = 363                 # his script + this: he has pointed you to Ryumin (L6131)
# Chapter 1: the cocaine the youth leaves for the twins in the club's toilet, whether he has been
# there (cur + this, low nibble: L439e), and the line as you wake up in Verto's cell.
COCAINE, VERTO, DEAL_DONE, WAKES_IN_CELL = 6, 58, 0x1E, 2884
CLUB, PUNK, DEAL_NEAR, SHOWN_OUT = 35, 15, 0x1D, 0x20  # the club's main room; cur + 0x1D, low nibble: he goes in
# ten minutes; cur + 0x20, high nibble: the manager wants you gone
PUNK_WAITS = ("The young punk keeps glancing from the clock to the toilet door. He is waiting for something. It may "
              "pay to stay in here and keep an eye on him.")
CAMERA, WAREHOUSE = 26, 28        # chapter 2: the camera, and the street outside the warehouse
CAR, GARAGE = 53, 24              # the smugglers' car, where it is parked (chapter 2)
WAREHOUSE_KEYPAD, WAREHOUSE_BUZZER = 134, 135
CHAPKIN, CHAPKIN_AT_PARK = 15, 350  # chapter 2: Chapkin's first line at Ladoga Park
HOTEL_BODY, CANAL = 4, 32          # chapter 2: the body from the hotel, the canal behind it
HOTEL_BED, SPY_HOLE = 22, 1731      # chapter 2: the bed in your room, the line that ends your day
BODY_IN_CANAL = "The body slips into the canal with a dull splash and sinks out of sight."
# Chapter 3, below decks: what these lines leave out (the port's own; see _boat_line).
HOURS_SLIP_BY = "The boat's motor cheerfully chugs you into a vigilant half-sleep."
HOURS_PASSED = "You check your watch and realize hours have passed - it is now {}."
DECKS_DARK = "Through a porthole, you see that night has fallen. The decks are not lit up."
SAVINKOV, SAVINKOV_AT_BOW = 3, 9    # chapter 3: he, and he as seen on the other deck
# The rendezvous at sea: who comes from or goes to "nowhere" there (room 0 in the script) did so
# without a way: Wallace and the crate over the rail from the boat alongside, Obukov and Kapiton
# down the stairwell with the cases. {(deck, who): the middle of the rail or the stairwell}
ON_DECK = {(8, 3): (312, 84), (8, 5): (312, 84), (8, 12): (312, 84), (9, 11): (308, 72),
           (8, 1): (154, 135), (8, 4): (154, 135), (9, 7): (162, 133), (9, 10): (162, 133)}
BLUE_CASE, BLACK_CASE, RADIO_ROOM, DECKS = 16, 18, 5, (8, 9)
SECOND_MEETING = 41                 # the event that stops the boat again, four hours later
LONG_WAIT = "An intelligence officer's life seems to be 90 percent waiting"
CABIN_TALK = 2621                   # "Savinkov's speaking..." (heard at the cabin door)
LISTEN_BELOW = ("Savinkov and the others have gone below, and up here nothing will happen for hours. What they "
                "are saying behind the cabin door may be worth a listen.")
LISTEN_HERE = "Savinkov and the others are behind the cabin door. What they are saying may be worth a listen."
HIDE_FIRST = ("It will be hours before the boat stops again, and you are standing in plain sight. Better find "
              "a place to hide on deck before you settle down to wait.")
SAVINKOV_FINDS = "Savinkov, looking determined, gives the place a thorough inspection."
SAVINKOV_BODY = "Savinkov's mouth opens as he sees Obukov's unconscious body."
SAVINKOV_SEARCHES = "Savinkov finds no trace of Obukov below, and begins to search the boat from end to end."
SAVINKOV_ALARMED = ("Below, Savinkov comes upon Obukov's unconscious body, and begins to search the boat "
                    "from end to end.")
DECKS_SAFE = "It may be safe to move unseen above ground."
# Chapter 4: at 9:15 Agabekov drives out of the Department 7 garage, seen only from the street
# outside; nothing in the original sends you there (the port's own, asked for by a player).
DEPARTMENT_7, DEPARTMENT_7_HALL, AGABEKOV_DRIVES = 30, 31, 4
QUAY_PLAN = ("Tired from your journey, you stand on the dock and plan your next steps, and recall hearing "
             "Savinkov mention a fourth collaborator picking up the package around 9 AM.")
GARAGE_WATCHED = ("You linger in the street outside Department 7, keeping an eye on the garage. It is a quarter "
                  "past nine when something stirs.")
# Chapter 4: Tsibulenko (in his laboratory) questions the man locked in the green room through a grating.
# The numbers of the script's events that bring his voice back.
TSIBULENKO, LABORATORY, GREEN_ROOM, GREEN_ROOM_DOOR = 5, 29, 7, 87
DOOR_SLAMS, VOICE_AGAIN, VOICE_EVENTS = 759, 10, (9, 10, 11)
# Chapter 4: in the dark of Tsibulenko's cabinet Rukov's dead father speaks to him.
FATHER, CABINET, FATHER_SPEAKS, VISION_OVER = 25, 32, 919, 920
# Chapter 4, the back of the gallery: what the letter-opener in the statue still waits for (the
# original only says that nothing came of it; see _statue_waits).
STATUE, SWORD, LETTER_OPENER, PAINTING_LAMPS = 130, 7, 9, 152
SWORD_IN_THE_WAY = "The martyr has only one wound, and the sword is still in it."
LAMPS_STILL_ON = ("The letter-opener fits the wound, but nothing gives. All the while the lamps above the "
                  "painting keep up a faint electric hum.")
# The manageress lets nobody take the sword; the letter-opener on her desk she did not mind.
MANAGERESS, HER_DESK = 23, 128
OPENER_BACK = "The manageress is beside you before you can pocket it. She takes the letter-opener and lays it back on the desk."
OPENER_HERS = "That is mine, if you don't mind! The exhibits are on the walls. My desk is not one of them."
# Chapter 4, the end: Vovlov on the floor, Savinkov's pistol in your hand. A minute later Vovlov
# "recovers his own gun"; shot before that, he has none to drop.
PISTOL, VOVLOV, VOVLOV_DOWN = 10, 16, 1283
# Redrawn has a picture the original lacks: shot, Vovlov clutches his chest, his eyes open, until his
# last words are out. It is his picture 933 (propped up, with his gun) with this bit set.
WOUNDED = 0x1000
VOVLOV_WOUNDED = 933 | WOUNDED
VOVLOV_ARMED, VOVLOV_DIES, DROPS_HIS_GUN = 1285, 1287, "Vovlov drops his gun and "
THE_END = 240                       # next_chapter: the closing credits (KGBPRG @0x3fa9)
GREENBERG = 40                      # chapter 4: the American in the bookseller's cellar
CONTACT, PARK_BENCH, PARK_GATE = 5, 20, 21      # chapter 2: the man Romeo meets, in Ladoga Park
CONTACT_ARRIVES = "A surly-looking man in a leather jacket walks past you into the park, and sits down on the bench."
CONTACT_LEAVES = "Romeo's contact enters the subway"
CONTACT_COMES_OUT = ("Romeo's contact, who was waiting on the bench, comes out of the park with the briefcase, "
                     "and enters the subway station over the street.")
CHAPKIN_SEEN = "A figure emerges, resembling Chapkin from his photographs at Department 7."
GUARD, GUARD_GREETING = 10, 297     # chapter 2: the corridor guard, and Agabekov's line he borrows
GUARD_EJECTS = "What are you doing in here, comrade? Out!"
BODIES = (10, 12)                  # the barman and Lyonka: the bodies the script looks for (L3db2)
PASSERSBY = (23, 24, 26, 27, 28)   # the street's random passers-by (event 47; not 25, whose scene
                                   # about a body is the script's own)
BODY_FOUND = 0x02                  # cur.bit[0x4].6: someone has noticed the body
WITNESS_TEXT = ("%s stares at the body, then backs away and runs off, shouting for the "
                "militia.")
MATCH_BURNING = 0x48               # cur[0x48]: the player's match burns (bit 0)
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
# The bar of actions a tap opens on a phone: what does something there, in words.
BAR_WORDS = {V.INSPECT: "Look", V.TALK: "Talk", V.GO: "Go", V.USE: "Use", V.MOVE: "Carry", V.FIGHT: "Fight", V.LISTEN: "Listen",
             V.KNOCK: "Knock", V.HIDE_BEHIND: "Hide"}
BAR_H, BAR_PAD, BAR_GAP, BAR_MIN_W, BAR_LETTERS = 22, 9, 3, 36, 1.5   # a button; its letters against the menus'
BAR_OFF = 14                       # above the thing; without room there, this far above the finger, or below it
DOUBLE_TAP_S = 0.5                 # two taps on the eye this close together: a double tap
DID_S = 2.5                        # on a phone: what a tap did stays in the red line this long after
WAIT_MINUTES = 5                   # per click (the walkthrough: 4:00 -> 4:05); not traced yet
WAIT_RATE = 450                    # the hourglass: game seconds a real second (7.5 minutes)

_PLACEHOLDER = re.compile(r"<[0-9a-f]{3,4}>")
_TARGET = re.compile(r"<1ff[ce]>")
_HELD = re.compile(r"<1ffa>")
_COMMAND = re.compile(r"\{cmd:([0-9a-f]{4})\}")


YOU = -1          # Message.speaker for the player's own lines


class Scene(tuple):
    """(room, {character: picture}) as seen at one moment, and how dark the room was then (`dark`,
    see Engine.darkness): the script may switch the light on further down, before its lines are
    read (chapter 2: Viktor's friend comes into the dark room and is knocked out in it)."""

    def __new__(cls, room, here, dark):
        s = tuple.__new__(cls, (room, here))
        s.dark = dark
        return s


class Message(str):
    """A line to show: `speaker` 0 = narration (red, top), else the character who speaks
    (white, with their portrait or near them), YOU = the player. `scene` is what was on screen
    when it was said, `effects` what plays before it (characters coming and going, the wipe)."""
    part, parts = 0, 1                                # the box of it shown (Display.fitted)

    def __new__(cls, text, speaker=0):
        s = str.__new__(cls, text)
        s.speaker = speaker
        s.scene = None
        s.effects = []
        return s


# Timings from DOSBox captures of the original (70 frames a second).
RECT_MS, DISSOLVE_MS, WIPE_MS = 215, 430, 285
DIAG_MS = 1890                    # room change with no door: a ragged diagonal sweep (132 frames)
UNROLL_MS = 600                   # a loaded game rolls down (the original: 1070 ms, 149 rows,
                                  # a retrace every other row; the port's quicker)
TAKE_MS = 230                     # 0x6f5d: 16 steps, a retrace each, from the item to the slot
TAKE_TO = (171, 180)              # ... the middle of the slot (0x0eeb)
BLINK_MS = 160                    # pointer over something holding items: bit 3 of a 50 Hz count (0x57e7)
# The box of what was found (0x0947): 149 x 51 at y 86, x = mouse x - 37 kept within 0..170.
FOUND_W, FOUND_H, FOUND_Y, FOUND_X_MAX = 0x95, 0x33, 0x56, 0xAA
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
    sprite dissolves in) or going out ('out': the reverse), changing where they are ('swap':
    the old picture dissolves into the new one), or the wipe to another room."""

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
        elif kind == "unroll":
            self.duration = UNROLL_MS
        elif kind == "take":
            self.duration = TAKE_MS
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
        self.cursors = game.cursor_bank()
        self.pack = None
        self.carry = {}           # chapter -> the byte the previous chapter handed it
        self.finished = False     # the script asked to quit (next_chapter 255)
        self.ending = False       # the game is won: the closing credits are due (next_chapter 240)
        self._dying = None        # Vovlov's last words: "line", the one about his wound, then "words"
        self.won = False          # they are over: the last choices stand on a black screen
        self.jukebox = None       # kgb.music.Music when the game runs with sound
        self.options = load_options()     # the port's settings (graphics), kept between runs
        self.options_changed = False      # the window must be made again (run() does it)
        self.screen_size = (1920, 1080)   # the desktop's size (run() sets it)
        self._menu_stack = []             # the engine menus above the one shown (back goes up)
        self._backtrack = None            # the game kept by cur[0x34] (see backtrack_point)
        self.saves_view = None            # the full-screen list of saved games, when open
        self.quit_prompt = 0              # until when (ms) "Press Esc again to quit" shows
        self.look_note = None             # (text, until ms): the look just switched to (Ctrl+G)
        self.port_notice = None           # (title, text, until ms): e.g. where a recording went
        self.restart_with = None          # settings > Game settings: the copy to start again with
        self._wait_line = None            # the wait's own line ("You wait…"): the clock runs under it
        self.waiting, self._tick_ms = False, 0.0   # the hourglass: the clock runs (tick)
        self.run_clock = False            # the window sets it: waits run on the clock
        self.journal = Journal()          # what was shown, for the rewind button (kgb/rewind.py)
        self.rewind = None                # while rewinding: the moment shown (index in the journal)
        self.load_chapter(chapter, room)

    # ---- chapter and rooms ----
    def load_chapter(self, chapter, room=None):
        """Load a chapter and start its script; without `room`, start where the script starts."""
        if chapter not in self.game.chapter_numbers():
            raise ValueError("%s has no chapter %d (it has %s)" % (
                self.game.edition, chapter, ", ".join(map(str, self.game.chapter_numbers()))))
        self.chapter, self.won, self._dying = chapter, False, None
        self.pack = Pack(self.game.read("CHAP%d.PAC" % chapter))
        self.lang = self.game.default_lang(chapter)
        self.state = self.game.chapter_state(chapter, self.lang)
        self.text = self.game.phrases(chapter, self.lang)
        self.vm = Machine(Script.from_file(self.game.read("CHAP%d%s.SQX" % (chapter, self.lang))), self,
                          texts=self.text)
        self.vm.room_zones = self._zone_actions
        self.state.data = self.vm.data                # the links' rooms as the script changes them
                                                      # (cars parked, the elevator's floor)
        self.vm.carry = self.carry                    # kept across chapters, like KGBPRG [0x8b7]
        self.vm.data[self.vm.cur + V.CARRY] = self.carry.get(chapter, 0)   # start_chapter @0x16ad
        self.messages, self.menu_parent, self._travel = [], None, []
        self._punk_told = False   # see _punk_waits
        self.teach = False        # the page on how to play is asked for
        self.talk_with = None     # the character whose topics stay offered while you talk
        self.menu = None          # the engine's own menu: (header, [(text, has_children, action)])
        self.held = None          # inventory item in hand (the cursor)
        self.verb_mode = None     # a verb chosen from the right-click square; None = smart pointer
        self.mode = None          # None (the room), "map" or "inventory"
        self.visited = set()      # rooms seen: the map shows only these
        self.warnings = Warnings(self)                # the port's one-time nudges (kgb/warnings.py)
        self.warnings.start_chapter(chapter)
        self.journal.reset()                          # the log starts with the chapter (@0x16a4)
        self.rewind, self._new_lines = None, []
        self.choice_scroll = 0
        try:
            self.map_pack = Pack(self.game.read("MAP%d.PAC" % chapter))
        except Exception:
            self.map_pack = None
        self._mark_saves()
        self.square = None        # top-left of the right-click square while it is open
        self.did = None           # on a phone: [what a tap just did, "Inspect the port.", shown until]
        self.square_item = None   # on a phone: the item it was opened for, which its buttons act on
        self.square_lit = ()      # its buttons (verbs) that do something to what it was opened over
        self.bar = None           # on a phone: a tap's actions, {"target", "buttons": [(verb, word, rect)]}
        try:
            self.objects = self.game.load_bank("OB%d" % chapter)
        except Exception:
            self.objects = []
        self.subject = None       # (kind, n): what <1ffe>/<1ffc> in the text name
        self._sentence, self._sentence_who = "", 0
        self._seen = None         # (room, {character: sprite}) the player last saw
        self._effects = []        # effects waiting for the next message
        self.tail_effects = []    # effects to play once every message has been read
        self.found = None         # the box of what a search turned up (state 3)
        self._click_x = SCREEN_W // 2
        self._action_link = None  # the door or object the player last used
        self._screens = {}
        self._music_flag()
        self.vm.start()                              # the opening, in the script's start room
        if room and room != self.vm.room:
            self._travel = []
            self.vm.enter_room(room)                  # --room: just put the player there
        self.goto(self.vm.room)
        self._settle()
        if chapter == 4 and not room and not self.messages:
            self._piece(QUAY_PLAN, False, 0)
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
        self.bar = None
        self.redraw()

    def redraw(self):
        """Draw the current room with the characters who are in it."""
        self._screens = {}
        self.screen = self.screen_for(self.live_scene())

    def live_scene(self):
        return self._scene(self.room.number, dict(self._present()))

    def _scene(self, room, here):
        return Scene(room, here, self.darkness(room))

    def screen_for(self, scene, dark=None):
        """The 8-bit frame of a room with these characters (room and panel, no overlays)."""
        room, here = scene
        dark = self.scene_dark(scene) if dark is None else dark
        key = (room, tuple(sorted(here.items())), dark)
        if key not in self._screens:
            if len(self._screens) > 32:
                self._screens = {}
            buf = bytearray(self.panel)
            hide, show = self.scene_sprites(scene)
            render_room(self.pack, room, buf, hide=hide, show=show, palette=self.pal,
                        dark=dark, bottom=VIEW_H)
            self._screens[key] = buf
        return self._screens[key]

    def scene_sprites(self, scene):
        """(hide, show): the sprite numbers of a room's characters, and of those drawn now."""
        room, here = scene
        zones = self.pack.room(room).zones
        hide = {z.character[1] for z in zones if z.character}
        show = set()
        for c, spr in here.items():
            spr &= 0x3FF                              # (without WOUNDED)
            if not spr:                               # no picture: not drawn (@0x45c7: the garage door,
                continue                              # chapter 2, is closed while its "character" has none)
            mine = [z.character[1] for z in zones if z.character and z.character[0] == c]
            show.add(spr if spr in mine or not mine else mine[0])
        return hide, show

    def darkness(self, room):
        """How dark a room is drawn (KGBPRG 0x698b): 0 when lit; for an unlit room (room bit 2,
        which the script clears when someone switches the light on) shade table 3, half
        brightness, or 2 while the player's match burns (cur 0x48)."""
        if not 1 <= room <= self.pack.room_count:
            return 0
        try:
            if not self.vm.field(2, room, 0) & 0x20:
                return 0
        except Exception:
            return 0
        return 3 - (self.vm.cur_byte(MATCH_BURNING) & 1)

    def like(self, scene, here):
        """The same room in the same light with these characters."""
        return Scene(scene[0], here, self.scene_dark(scene))

    def scene_dark(self, scene):
        """How dark the room of a scene is drawn: as it was then, else as it is now."""
        dark = getattr(scene, "dark", None)
        return self.darkness(scene[0]) if dark is None else dark

    def match_light(self):
        """The port's own: while a match burns in a dark room, the room as it is lit (8-bit,
        view rows), for the display to show around the flame. None otherwise (lit room, no
        match, the inventory or map open, rewinding)."""
        if self.mode or self.rewind is not None:
            return None
        if self.chapter == 3:                         # there the script sets the match's flag for
            return None                               # good at nightfall: the night's light on deck
        scene = self.view_scene()
        if scene[0] != self.room.number or self.scene_dark(scene) != 2:
            return None
        return self.screen_for(scene, 0)

    def view_scene(self):
        """What the view shows now: the scene of the message on screen, else the room as it is
        (while rewinding: the moment's)."""
        if self.rewind is not None:
            return self.rewind_moment().scene
        e = self.playing()
        if e and (e.scene or e.to):                  # (a chapter's intro has no scene of
            return e.scene or e.to                   # its own: the room it leads to)
        if self.messages and self.messages[0].scene:
            return self.messages[0].scene
        return self.live_scene()

    # ---- characters coming and going ----
    def _observe(self):
        """Compare who is in the player's room with what was last seen there and queue the
        effects: someone appeared, someone left (also: left with the player), another room."""
        room = self.vm.room
        here = dict(self.vm.characters_in(room)) if 1 <= room <= self.pack.room_count else {}
        if self._dying and VOVLOV in here:
            here[VOVLOV] = VOVLOV_WOUNDED
        now_in = lambda r, who: self._scene(r, dict(who))   # (with the light as it is now)
        seen, self._seen = self._seen, now_in(room, here)
        was = getattr(self, "_rooms", {})            # where everyone was: the door they came by
        self._rooms = {c: self.vm.field(1, c, V.CHR_ROOM) for c in range(1, self.vm.count(1))}
        if seen is None or not 1 <= room <= self.pack.room_count:
            return self._seen
        old, before = seen
        then_in = lambda who: Scene(old, dict(who), self.scene_dark(seen))
        if old == room:
            now = dict(before)
            for c in [c for c in before if c not in here]:
                self._effects.append(Effect("out", now_in(room, now), c, self._door(room, c, now[c])))
                del now[c]
            for c in [c for c in here if c not in before]:
                now[c] = here[c]
                self._effects.append(Effect("in", now_in(room, now), c,
                                            self._door(room, c, here[c], was.get(c, 0))))
            for c in [c for c in here if c in now and here[c] != now[c]]:
                # Someone sits down, turns, draws a gun before your eyes: the old picture
                # dissolves into the new one, as someone arriving does. The original does it
                # whenever a character's picture is set to another (@0x3ac8, sub_458b).
                a, b = now_in(room, now), now_in(room, {**now, c: here[c]})
                if (now[c] | here[c]) & WOUNDED or self.screen_for(a) != self.screen_for(b):
                    self._effects.append(Effect("swap", a, c, to=b))
                now[c] = here[c]
        elif 1 <= old <= self.pack.room_count:
            still = self.vm.characters_in(old)
            now = dict(before)
            for c in [c for c in before if c not in still]:       # gone, e.g. with the player
                self._effects.append(Effect("out", then_in(now), c, self._door(old, c, now[c])))
                del now[c]
            if self.vm.field(2, old, 1) != self.vm.field(2, room, 1):      # another place
                pic = TRAVEL_PICTURES[self.vm.cur_byte(0x3E) & 3]
                self._effects.append(Effect("travel", then_in(now), to=now_in(room, here), picture=pic))
            else:
                door = self._door_zone(old, self._action_link)
                if door is None:            # moved by the script, no door used (Vovlov's escort):
                    self._effects.append(Effect("diag", then_in(now), to=now_in(room, here)))
                else:                       # the slow diagonal sweep of the original, else the wipe
                    side = 0 if (door.x1 + door.x2) // 2 < SCREEN_W // 2 else 1
                    self._effects.append(Effect("wipe", then_in(now), to=now_in(room, here), side=side))
        return self._seen

    def _door_zone(self, room, link):
        if link is None:
            return None
        return next((z for z in self.pack.room(room).zones if z.link == link), None)

    def _door(self, room, who, sprite, other=None):
        """Where the rectangle starts or ends (KGBPRG 0x483e): the door of the link joining the
        player's room and `other`, the room the character goes to or comes from; failing that,
        the room's one other link that leads somewhere; with several, none (the sprite only
        dissolves)."""
        leaving = other is None
        if leaving:
            other = self.vm.field(1, who, V.CHR_ROOM)
        if self.chapter == 3 and not other and (room, who) in ON_DECK and not (leaving and who == 11):
            return ON_DECK[room, who]
        fallback = None
        for link in range(1, self.state.link_count()):
            a, b = self.state.link_ends(link)
            if a == room:
                if not b:
                    continue
                if b == other:
                    fallback = link
                    break
            elif b == room:
                if a == other:
                    fallback = link
                    break
            else:
                continue
            fallback = link if fallback is None else -1      # a second one: no telling which
        else:
            if fallback == -1:
                fallback = None
        z = self._door_zone(room, fallback)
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
        """A click during an effect finishes it and the ones queued with it. Someone coming
        in or going out cannot be cut short: the original draws the rectangle inside the
        script's move (@0x4927) without reading the mouse, so the click is ignored."""
        q = self._queue()
        if q and q[0].start is not None and q[0].kind == "intro":
            return q[0].click(getattr(self, "_now", q[0].start))
        if q and q[0].start is not None and q[0].kind in ("travel", "in", "out"):
            return True                   # these run to the end (a journey's palette fades too)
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

    def pass_time(self, minutes=WAIT_MINUTES, run=False):
        """The hourglass (@0x043b): verb 11 through section 0 ("You wait…"); time passes only if
        the script left the verb alone (a pending cur[0x3f] situation takes the click instead).
        With `run` the clock runs on screen (tick) until a click stops it or something happens;
        without, `minutes` pass at once (tests, scripted play)."""
        self.menu = None
        self._action_link = None                      # no door used while waiting
        if self._wait_with_cases() or self._wait_advice():
            self._settle()
            return
        self._voice_returns()
        if self.vm.wait():
            if run:
                self.waiting, self._tick_ms = True, 0.0
                self._wait_line = self.messages[0] if self.messages else None
            else:
                self.vm.advance(minutes=minutes)
        self._settle()

    def _wait_with_cases(self):
        """The port's own (chapter 3): with Savinkov's cases taken from the radio room nothing
        happens on deck until the boat stops again, hours later, and he misses them. The script
        lets such hours pass at once ("So, you settle down and wait."), but only for one who
        hides and has heard him give his orders (section 0, 0x222c); here also with the cases."""
        vm = self.vm
        if vm.room not in DECKS or not self._before_second_meeting() or \
                self.name(V.ITEM, BLUE_CASE) != "the blue case" or \
                all(vm.field(3, i, V.ITEM_ROOM) == RADIO_ROOM for i in (BLUE_CASE, BLACK_CASE)):
            return False
        return self._hours_to_second_meeting()

    def _agabekov_drives(self):
        """The port's own (chapter 4): outside Department 7 before 9:15, whoever wants to leave the
        street, or comes out of the building, sees Agabekov drive off first: the time until then
        passes at once, the script's own event does the rest (and offers the cab)."""
        vm = self.vm
        due = [e for e in vm.scheduled() if e[3] == AGABEKOV_DRIVES]
        if self.chapter != 4 or vm.room != DEPARTMENT_7 or not due or vm.cur_byte(0x3F):
            return False
        day, hour, minute, _ = due[0]
        now, then = vm.clock, (day * 24 + hour) * 60 + minute - 1
        gap = then + 1 - (now[0] * 24 + now[1]) * 60 - now[2]
        if gap <= 0:
            return False
        if gap > 2:
            self._piece(GARAGE_WATCHED, False, 0)
        vm.data[vm.cur + V.DAY:vm.cur + V.DAY + 4] = bytes((then // 1440, then // 60 % 24, then % 60, 56))
        vm.advance(seconds=10)
        self._settle()
        return True

    def _voice_returns(self):
        """The port's own (chapter 4): asked "Are you ready now?", two of the replies ("Call Litvinov!",
        "I am captain Maksim Rukov") get "wait" for an answer like the others, but the original's
        conversation forgets to start the timer for them: nobody ever spoke again behind the locked
        doors. The voice comes back after two minutes, as after the other replies."""
        vm = self.vm
        if self.chapter == 4 and vm.room == GREEN_ROOM and vm.said(DOOR_SLAMS) and \
                vm.field(1, TSIBULENKO, V.CHR_ROOM) == LABORATORY and vm.field(4, GREEN_ROOM_DOOR, 0) & 0x04 and \
                not vm.choices() and not any(e[3] in VOICE_EVENTS for e in vm.scheduled()):
            vm.schedule(0x80, 0x80, 0x80 | 2, VOICE_AGAIN)

    def _before_second_meeting(self):
        """Chapter 3, the cargo is on board and nothing else is due before the boat stops again."""
        due = sorted(self.vm.scheduled())
        if self.chapter != 3 or not due or due[0][3] != SECOND_MEETING or self.vm.cur_byte(0x3F):
            return False
        now = self.vm.clock
        return (due[0][0] * 24 + due[0][1]) * 60 + due[0][2] - (now[0] * 24 + now[1]) * 60 - now[2] > 10

    def _wait_advice(self):
        """The port's own (chapter 3): once the cargo is on board, the original lets the clock run
        for hours without a word, unless you have listened at the cabin door and hidden. The first
        wait now says what there is to do; no time passes. Whoever waits again all the same: the
        hours pass at once for one who hides, as the script does it."""
        vm = self.vm
        if vm.room not in DECKS + (RADIO_ROOM,) or not self._before_second_meeting():
            return False
        now = vm.clock
        minutes = (now[0] * 24 + now[1]) * 60 + now[2]
        given = self.__dict__.setdefault("_advice", {})
        hidden = vm.cur_byte(0x40)
        for wanted, line in ((not vm.said(CABIN_TALK), LISTEN_HERE if vm.room == RADIO_ROOM else LISTEN_BELOW),
                             (not hidden, HIDE_FIRST)):
            if wanted and not 0 <= minutes - given.get(line, minutes + 1) < 240:
                given[line] = minutes                 # (an earlier game loaded: said again)
                self._piece(line, False, 0)
                return True
        return bool(hidden and vm.room in DECKS and self._hours_to_second_meeting())

    def _hours_to_second_meeting(self):
        """The script's own line for a long wait, and the clock just before the boat stops again."""
        vm = self.vm
        day, hour, minute, _ = sorted(vm.scheduled())[0]
        now, then = vm.clock, (day * 24 + hour) * 60 + minute - 1
        line = next((n for n in range(2700, 2860) if self.text.get(n).startswith(LONG_WAIT)), None)
        if line is None:
            return False
        self.say(line, 0, narration=True)
        vm.data[vm.cur + V.DAY:vm.cur + V.DAY + 4] = bytes((then // 1440, then // 60 % 24, then % 60, 56))
        self._slept_from = now
        vm.advance(seconds=10)
        return True

    def tick(self, ms):
        """The clock running during a wait (the original's sub_0260 adds 3 seconds per count
        of a timer not traced yet): WAIT_RATE game seconds a real second, so the minutes are
        seen to pass. It stops once an event changes what is on screen: a line, a menu, an
        effect, someone arriving or leaving, another room."""
        if not self.waiting:
            return False
        if self.menu or self.saves_view or self.choice_box() or self._queue() or \
                (self.messages and self.messages[0] != self._wait_line):
            self.waiting = False
            return False
        self._tick_ms += min(ms, 100) * WAIT_RATE / 1000      # game seconds owed
        step = int(self._tick_ms)
        if not step:
            return False
        self._tick_ms -= step
        before = (self.room.number, self.live_scene()[1:])
        fired = self.vm.advance(seconds=step)
        self._settle()
        if fired and (self.messages[1:] or (self.messages and self.messages[0] != self._wait_line)
                      or self.menu or self.choice_box() or self._queue()
                      or (self.room.number, self.live_scene()[1:]) != before):
            self.waiting = False
        return True

    def stop_waiting(self):
        """A click or key while the clock runs stops it there (and puts the wait's line away)."""
        if not self.waiting:
            return False
        self.waiting = False
        if self.messages and self.messages[0] == self._wait_line:
            self.back()
        return True

    def _settle(self):
        """Follow travel requests and due events until nothing more happens."""
        if self.__dict__.get("_mic_unbreak"):         # see _mic_spared
            self._mic_unbreak = False
            self.vm.data[self.vm.record(3, MICROPHONE)] &= ~0x20
        self._hours_passed()
        self._slept_from = None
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
        self._contact_arrives()
        self._punk_waits()
        self._witnessed()
        self._end_sentence()
        self._observe()
        if self._effects:
            self.tail_effects += self._effects
            self._effects = []
        if hasattr(self, "warnings"):
            self.warnings.arrived(self.vm.room, self.visited)
        if hasattr(self, "warnings") and not self.vm.choices():
            for text in (self.warnings.entering(self.vm.room) if self.options["warnings"] else ()):
                self._message(text)                   # after the room's own words
        self.menu_parent = None
        self._save_or_load()
        if self.held and self.held not in self.vm.inventory():
            self.held = None
        if self.talk_with and (not self.vm.choices() or self.talk_with not in self._present()):
            self.talk_with = None     # the answer is over (@0x0fdb shows only the replies offered)
        if not self._next_chapter():
            self.redraw()
        self._log()

    def _contact_arrives(self):
        """The port's own (chapter 2): the man Romeo meets sits down in Ladoga Park at 14:55
        (at the entrance he walks past you without a word). Missed, he seems to come only after
        Romeo has gone, when he leaves: a line tells of him now, see also _contact_leaves."""
        vm = self.vm
        if self.chapter != 2:
            return
        now = vm.field(1, CONTACT, V.CHR_ROOM)
        was, self._contact_was = self.__dict__.get("_contact_was"), now
        if was != 0 or now != PARK_BENCH or vm.room != PARK_GATE or vm.clock[1] != 14 or \
                self.name(V.CHR, CONTACT) != "the surly man":
            return
        self._piece(CONTACT_ARRIVES, False, 0)

    def _punk_waits(self):
        """The port's own (chapter 1): ten minutes after you first enter the club the punk goes to
        the toilet with the cocaine, and only while you are there (event 28); nothing told you to
        stay. A line points him out, once the manager has let you be."""
        vm = self.vm
        if self.chapter != 1 or self._punk_told or vm.room != CLUB or vm.choices() or \
                not vm.cur_byte(DEAL_NEAR) & 0xF or vm.cur_byte(SHOWN_OUT) >> 4:
            return
        self._punk_told = True
        if not vm.cur_byte(DEAL_DONE) & 0xF and vm.field(1, PUNK, V.CHR_ROOM) == CLUB:
            self._piece(PUNK_WAITS, False, 0)

    def _witnessed(self):
        """The port's own (chapter 1, Kursk Street): a passerby who sees a body in the street
        with you runs for the militia. The script's own sirens and arrest follow: the flag it
        sets when the body is found (cur.bit[0x4].6, L3db2) and event 46 a minute later. The
        original reacts only to a body left in another street, or by chance with the man of
        around forty (his "What are you playing at?" scene, left as it is)."""
        vm = self.vm
        if self.chapter != 1 or vm.cur_byte(4) & BODY_FOUND or not 1 <= vm.room <= STREETS:
            return
        if self.name(V.CHR, BODIES[-1]) != "Lyonka":
            return                                    # another copy, other numbers: leave it
        if not any(vm.can_carry(b) and vm.field(1, b, V.CHR_ROOM) == vm.room for b in BODIES):
            return
        seen = [c for c in PASSERSBY if vm.field(1, c, V.CHR_ROOM) == vm.room]
        if not seen:
            return
        who = seen[0]
        text = WITNESS_TEXT % self.name(V.CHR, who)
        self._message(text[0].upper() + text[1:])
        for c in seen:
            vm.data[vm.record(1, c) + V.CHR_ROOM] = 0     # they run off
        vm.data[vm.cur + 4] |= BODY_FOUND
        vm.schedule(0, 0, 0, 45)                      # the script's own search for a body: done
        vm.schedule(0x80, 0x80, 0x81, 46)             # the sirens, in a minute

    # ---- rewind (kgb/rewind.py) ----
    def _log(self, changed=False):
        """Into the journal: the lines just said, then the game waiting for the player (a turn,
        which can be played on from) unless replies are open or the chapter is ending."""
        clock = tuple(self.vm.clock)
        lines, self._new_lines = self._new_lines, []
        for m in lines:
            scene = m.scene or self.live_scene()
            self.journal.line(scene, self.scene_dark(scene), clock, m, m.speaker)
        if self.vm.choices() or self.vm.cur_byte(V.NEXT_CHAPTER) != self.chapter or self.finished:
            return
        scene = self.live_scene()
        self.journal.turn(scene, self.scene_dark(scene), clock, self._state, self._backtrack,
                          changed or bool(lines))

    def rewind_moment(self):
        return self.journal[self.rewind] if self.rewind is not None else None

    def start_rewind(self):
        """The rewind button: the present is set aside and the last moment shown. Not while
        text, replies, a menu or an effect is up (the panel does not answer then)."""
        if not len(self.journal) or self.messages or self.choice_box() or self.saves_view or \
                self.found or self._queue():
            return False
        self.mode, self.square, self.menu, self._menu_stack = None, None, None, []
        self.waiting = False
        self.rewind = len(self.journal) - 1
        return True

    def rewind_step(self, step):
        if self.rewind is not None and not self.menu:
            self.rewind = max(0, min(len(self.journal) - 1, self.rewind + step))

    def end_rewind(self):
        """Back to the present (@0x5c28: the game as it was set aside)."""
        self.rewind, self.menu, self._menu_stack = None, None, []
        self.redraw()

    def rewind_continues(self):
        """Play can go on from the moment shown: the game waited for the player there, and it
        is not the present itself."""
        m = self.rewind_moment()
        return bool(m and m.resumable and self.rewind < len(self.journal) - 1)

    def rewind_status(self, mouse):
        r = self.button_at(*mouse) if mouse else None
        if r == REWIND_BACK:
            return "Back"
        if r == REWIND_FORWARD:
            return "Forward"
        if r == CONTINUE_BUTTON:
            return "Continue from here"
        if self.menu:
            return ""
        m = self.rewind_moment()
        return "%s (%d of %d)" % (self.room_name(m.scene[0]) or "Rewind", self.rewind + 1,
                                   len(self.journal))

    def rewind_line(self):
        m = self.rewind_moment()
        return Message(m.line, m.speaker) if m and m.line else None

    def rewind_click(self, x, y):
        def inside(r):
            return r[0] <= x <= r[2] and r[1] <= y <= r[3]
        m = self.rewind_moment()
        if inside(REWIND_BACK):
            self.rewind_step(-1)
        elif inside(REWIND_FORWARD):
            self.rewind_step(1)
        elif self.rewind_continues() and inside(CONTINUE_BUTTON):
            self.menu = ("Continue from here?", [
                ("Yes: undo everything after this", False, self.continue_from_rewind),
                ("No: keep looking", False, lambda: None)])
            self.choice_scroll = 0
        else:
            self.end_rewind()
        return True

    def continue_from_rewind(self):
        """The port's own: play goes on from the moment shown; what came after it is gone."""
        i, m = self.rewind, self.rewind_moment()
        if m is None or not m.resumable:
            return False
        state = m.state()
        self.journal.cut(i)
        kept = list(self.journal.moments)
        self.rewind = None
        self._restore(state, journal=kept)
        self._backtrack = m.backtrack
        return True

    def shown_clock(self):
        m = self.rewind_moment()
        return m.clock if m else self.vm.clock

    # ---- saved games ----
    def save_path(self, slot):
        return os.path.join(SAVE_DIR, "KGBPY%d.SAV" % slot)

    def save_slots(self):
        """The slots that hold a saved game (no limit in the port; the original had 4)."""
        out = []
        try:
            for name in os.listdir(SAVE_DIR):
                m = re.fullmatch(r"KGBPY(\d+)\.SAV", name, re.I)
                if m:
                    out.append(int(m.group(1)))
        except OSError:
            pass
        return sorted(out)

    def _mark_saves(self):
        """Read every saved game's description. cur[0x49..0x4c]: slots 1-4's rating, 0 = free
        (the script's own menu offers Load for the others; KGBPRG 0x1dc6 copies cur[0x42] there
        and keeps the room's name as the slot's description, see _commands)."""
        self.save_info = {}
        for slot in self.save_slots():
            try:
                with open(self.save_path(slot), "rb") as f:
                    info = pickle.load(f)
            except (OSError, pickle.UnpicklingError, EOFError, AttributeError, ImportError):
                continue
            if isinstance(info, dict):
                info.setdefault("time", os.path.getmtime(self.save_path(slot)))
                self.save_info[slot] = info
        for k in range(4):
            info = self.save_info.get(k + 1)
            rating = max(1, min(255, int(info.get("rating", 1)))) if info else 0
            self.vm.data[self.vm.cur + 0x49 + k] = rating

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

    def _state(self, room=None):
        return {"version": 1, "edition": self.game.edition,
                "chapter": self.chapter, "lang": self.lang, "data": bytes(self.vm.data),
                "carrying": self.vm.carrying, "carry": dict(self.vm.carry), "carry_engine": dict(self.carry),
                "room": room or self.room.number, "visited": sorted(self.visited), "held": self.held,
                "verb_mode": self.verb_mode, "warned": sorted(self.warnings.given),
                "desc": self.room_name(), "rating": self.vm.cur_byte(0x42), "time": time.time(),
                "clock": self.clock_text()}

    def save_game(self, slot):
        os.makedirs(SAVE_DIR, exist_ok=True)
        state = self._state()
        state["journal"] = self.journal.kept()        # the log goes in the save too (as in the original)
        if self._backtrack:
            state["backtrack"] = self._backtrack      # the port's own: "Backtrack to ..." after loading
        try:
            state["thumb"] = self.thumbnail()
        except Exception:
            pass
        with open(self.save_path(slot), "wb") as f:
            pickle.dump(state, f)
        self._mark_saves()

    def backtrack_point(self):
        """The script wrote cur[0x34] (@0x3a50 -> sub_1e51): the game as it is now is kept in
        memory; after a failure, next_chapter 253 comes back here (sub_1f8f)."""
        self._backtrack = self._state(self.vm.cur_byte(V.CUR_ROOM) or None)

    def load_game(self, slot):
        try:
            with open(self.save_path(slot), "rb") as f:
                state = pickle.load(f)
        except (OSError, pickle.UnpicklingError, EOFError):
            return False
        if not self.save_fits(state):
            return False
        if not self._restore(state):
            return False
        # The script's own "Backtrack to <room>" (cur[0x34], in the save) needs the game kept
        # there. A save from before the port kept it in saves: back to the game as loaded,
        # rather than to the start of the chapter.
        kept = state.get("backtrack")
        if kept is None and self.vm.cur_byte(V.BACKTRACK):
            kept = {k: v for k, v in state.items() if k not in ("journal", "thumb", "backtrack")}
        self._backtrack = kept
        return True

    def save_fits(self, info):
        """A save keeps the script's memory as it is, and each release lays it out its own way
        (chapter 1: 52734 bytes in Conspiracy, 51966 on the floppy disks, 51198 in the beta),
        so only the release that made it can load it. Saves from before the release was kept
        are taken as this one's."""
        return info.get("edition", self.game.edition) == self.game.edition

    def _restore(self, state, journal=None):
        """Saved game or backtrack point: the chapter, the script's memory, then the room, which
        rolls down over the old screen (@0x1f38..0x1f61, the same for both). The rewind journal:
        `journal` when playing on from a rewind, a saved game's own, else the one so far."""
        prior = list(self.journal.moments)
        self.carry = dict(state.get("carry_engine", {}))
        self.load_chapter(state["chapter"])
        self.vm.data[:] = state["data"]
        self._punk_told = bool(self.vm.cur_byte(DEAL_NEAR) & 0xF)
        self._park_car()
        self._undress_body()
        self.vm.carrying = state.get("carrying", 0)
        self.vm.carry = dict(state.get("carry", {}))
        self.messages, self._effects, self.tail_effects = [], [], []
        self.visited = set(state.get("visited", ()))
        self.warnings.start_chapter(self.chapter, state.get("warned", ()))
        self.held, self.verb_mode, self.mode = state.get("held"), state.get("verb_mode"), None
        self.saves_view = None
        self.goto(state["room"])
        self._seen = self.live_scene()
        self._mark_saves()
        self._music_flag()                           # @0x1f39
        if journal is None:
            journal = [Moment.from_kept(t) for t in state["journal"]] if "journal" in state else prior
            self.journal.reset(journal)
            self._new_lines = []
            self._log(changed=True)                  # the game as loaded: a turn to play on from
        else:
            self.journal.reset(journal)
            self._new_lines = []
        # The loaded room rolls down over the old screen (@0x1f61, driver entry 0xd4).
        self.tail_effects = [Effect("unroll", self._seen, to=self._seen)]
        return True

    def _park_car(self):
        """Saves made before the port gave a character his picture when the script puts him in a
        room (vm.set): the smugglers' car in the garage (chapter 2, L37cf) was kept without."""
        if self.chapter == 2 and self.vm.count(1) > CAR and self.vm.field(1, CAR, V.CHR_ROOM) == GARAGE \
                and not self.vm.field(1, CAR, V.CHR_SPRITE, True):
            mine = [a & 0x3FF for a in self._zone_actions(GARAGE) if a >> 10 == CAR and a >> 8 != 0xFF]
            if mine:
                struct.pack_into("<H", self.vm.data, self.vm.record(1, CAR) + V.CHR_SPRITE, mine[0])

    def _undress_body(self):
        """Saves made before the port ran the script's Take for things taken off a body: the one
        in the hotel (chapter 2) still wore the hat and the raincoat taken from him. His pictures
        go in fours: dressed, without the hat, without the coat, without both (L8694)."""
        body, hat, coat = 4, 13, 14
        if self.chapter != 2 or self.vm.count(1) <= body or self.vm.count(3) <= coat:
            return
        at = self.vm.record(1, body) + V.CHR_SPRITE
        value, = struct.unpack_from("<H", self.vm.data, at)
        first = next((f for f in (924, 930, 640) if f <= value & 0x3FF < f + 4), None)
        if first is not None:
            gone = [self.vm.field(3, i, V.ITEM_OWNER) != body for i in (hat, coat)]
            struct.pack_into("<H", self.vm.data, at, value & 0xFC00 | first + gone[0] + 2 * gone[1])

    def _next_chapter(self):
        """Leave the chapter when the script set next_chapter (main loop @0x002b), once the
        last message has been read: another chapter, 252 a new game, 253 back to the backtrack
        point (after a failure; sub_1f8f), 254 this chapter again, 255 quit."""
        v = self.vm.cur_byte(V.NEXT_CHAPTER)
        if self.messages or v == self.chapter:
            return False
        if v == 255:
            self.finished = True
            return False
        if v == THE_END:                              # then this chapter's last choices, as there
            self.ending = True
            self.vm.data[self.vm.cur + V.NEXT_CHAPTER] = self.chapter
            return False
        if v == 253:
            if self._backtrack:
                self._restore(self._backtrack)
                return True
            v = self.chapter                         # nothing kept: the chapter again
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
        if self._mic_spared(phrase):
            return
        self._chapkin_seen(phrase)
        self._hours_passed()
        self._father_speaks(phrase)
        self._deal_without_you(phrase)
        phrase = self._savinkov_comes(phrase)
        own = self.warnings.instead(phrase, self.options["warnings"]) or self._guard_line(phrase) or \
            self._contact_leaves(phrase) or self._boat_line(phrase) or self._vovlov_dies(phrase)
        self._piece(own or self.text.get(phrase), more, self._who(narration))  # own: kgb/warnings.py
        then = self.warnings.after(phrase) if self.options["warnings"] else None
        if then:
            self._piece(then, False, 0)

    def _belussov_relents(self, entry):
        """The port's own (chapter 1): one sentence alone got you into Belussov's apartment, and
        any other answer shut you out of it for good. More of the replies the game has lead there
        now. An apology, or asking him for a name (also when he comes to the door again), makes him
        ask why you pick on a family man, and then he can be flattered as before; being nice about
        Lefortovo gets you asked in at once, where he names Ryumin. Insults and threats don't help.
        Returns True if it has answered the reply `entry`."""
        vm = self.vm
        d, rec, p = vm.data, vm.conv_rec, vm._w(entry + 4)
        if self.chapter != 1 or vm.room != LANDING or vm.talking != BELUSSOV or rec is None or \
                not p or not d[entry + 1] & 0x40:
            return False
        reply = (d[p - 2] & 0xF) << 8 | d[p - 1]
        q = p
        while d[q] & 0xC0 == 0xC0:
            q += 1
        answer = (d[q] & 0xF) << 8 | d[q + 1]             # what he would say to it
        insulted = d[vm.record(1, BELUSSOV) + 2] & 0xF <= INSULTED
        if reply == BE_NICE:
            at = vm.conv_say(rec, COME_IN)
        elif not insulted and (reply in (ANYONE_WHO_KNOWS, BIG_MOUTH) or
                               (reply, answer) in ((ANY_CRIMINALS, NOT_THE_MILITIA),
                                                   (SOMETHING_TO_CHECK, NOT_ALL_NIGHT))):
            at = vm.conv_say(rec, FAMILY_MAN)
        else:
            return False
        if at is None:
            return False
        vm.reset_choices()
        vm.mark_said(0xC000 | reply)
        self.reply(reply)
        vm.play(*at)
        if reply == BE_NICE:
            vm.mark_said(0xC000 | LEANS_ON_RYUMIN)
            self.say(LEANS_ON_RYUMIN, BELUSSOV)
            vm.run(vm._w(rec + 2) + RYUMIN_NAMED)
            vm.topic_asked(rec, LEFORTOVO_TOPIC)          # he has said it all: not asked twice
        return True

    def _deal_without_you(self, phrase):
        """The port's own (chapter 1): the youth brings the cocaine to the club only while you
        stand there, some ten minutes after you came in. If you never saw him, the script had
        Verto say that a thief took it from the toilet, and Rita believed you were that thief.
        Now the deal has gone through without you, as when you see it and leave the bag alone:
        Verto has it when you wake up in his cell."""
        vm = self.vm
        if self.chapter != 1 or phrase != WAKES_IN_CELL or vm.data[vm.cur + DEAL_DONE] & 0xF:
            return
        vm.data[vm.cur + DEAL_DONE] |= 1
        vm.data[vm.record(3, COCAINE) + V.ITEM_OWNER] = VERTO

    def _father_speaks(self, phrase):
        """Chapter 4, Conspiracy: a film (cur[0x4f] = 7, HELP.BGF) stands where KGB on floppy disks
        has the father's words. The port plays no films, so he says them here too: they are in the
        CD's own text, in each of its languages."""
        vm = self.vm
        if self.chapter == 4 and phrase == VISION_OVER and vm.room == CABINET and not vm.said(FATHER_SPEAKS):
            vm.mark_said(0xC000 | FATHER_SPEAKS)
            self._piece(self.text.get(FATHER_SPEAKS), False, FATHER)

    def _savinkov_comes(self, phrase):
        """The port's own (chapter 3): Savinkov looks for Obukov in the cabin (events 21 and 22,
        also at night: "I'll just go get Obukov."), and when he is not there, or lies there
        knocked out, the script has Savinkov find you at once, wherever you are: he talked to
        you from another room. Now he comes to where you are first, as in event 16 (L2914), and
        a line says why. Returns the line to show."""
        vm = self.vm
        if self.chapter != 3 or vm.field(1, SAVINKOV, V.CHR_ROOM) == vm.room:
            return phrase
        line = self.text.get(phrase)
        finds, body = line.startswith(SAVINKOV_FINDS), line.startswith(SAVINKOV_BODY)
        if not finds and not body:
            return phrase
        self._piece(SAVINKOV_ALARMED if body else SAVINKOV_SEARCHES, False, 0)
        vm.move(SAVINKOV_AT_BOW, 0)
        vm.move(SAVINKOV, vm.room)
        if body:                                      # (that line has him find you beside it)
            return next((n for n in range(phrase - 200, phrase + 200)
                         if self.text.get(n).startswith(SAVINKOV_FINDS)), phrase)
        return phrase

    def _contact_leaves(self, phrase):
        """The port's own (chapter 2): seen from the entrance of Ladoga Park, Romeo's contact
        comes out after Romeo; the line says where he has been, and what he carries."""
        if self.chapter == 2 and self.vm.room == PARK_GATE and self.text.get(phrase).startswith(CONTACT_LEAVES):
            return CONTACT_COMES_OUT
        return None

    def _statue_waits(self, verb, kind, n, held):
        """The port's own (chapter 4): the letter-opener opens the secret door once the sword is
        out of the statue and the paintings' lamps are off (@0x4570). Says what is missing."""
        if self.chapter != 4 or (verb, kind, n, held) != (V.USE_ON, V.LINK, STATUE, LETTER_OPENER):
            return False
        vm = self.vm
        if vm.field(3, SWORD, V.ITEM_LINK) == STATUE:
            line = SWORD_IN_THE_WAY
        elif vm.field(4, PAINTING_LAMPS, 0) & 0x08:       # (they are on)
            line = LAMPS_STILL_ON
        else:
            return False
        self._piece(line, False, 0)
        return True

    def _shoots_vovlov(self, verb, kind, n, held):
        """The port's own (chapter 4): the script never marks Vovlov, knocked down, as out cold, so
        the pistol was offered to him ("doesn't want the pistol") while he got his breath back."""
        return (self.chapter, verb, kind, n, held) == (4, V.GIVE, V.CHR, VOVLOV, PISTOL) and \
            self.vm.said(VOVLOV_DOWN)

    def _vovlov_dies(self, phrase):
        """The port's own (chapter 4): the one line for his death has him drop his gun, also while
        it still lies out of his reach. Then the line goes without it."""
        if self.chapter != 4 or phrase != VOVLOV_DIES:
            return None
        if self.options.get("graphics") == "redrawn":
            self._dying = "line"
        if self.vm.said(VOVLOV_ARMED):
            return None
        line = self.text.get(phrase)
        return "Vovlov " + line[len(DROPS_HIS_GUN):] if line.startswith(DROPS_HIS_GUN) else None

    def _opener_guarded(self, item, kind, n):
        """The port's own (chapter 4): the manageress takes the letter-opener back as long as she
        is anywhere about (room 0: gone), as the script has her do with the sword. True if she did."""
        if (self.chapter, item, kind, n) != (4, LETTER_OPENER, V.LINK, HER_DESK):
            return False
        if not self.vm.field(1, MANAGERESS, V.CHR_ROOM) or self.vm.can_carry(MANAGERESS):
            return False
        self._piece(OPENER_BACK, False, 0)
        self._piece(OPENER_HERS, False, MANAGERESS)
        return True

    def _boat_line(self, phrase):
        """The port's own (chapter 3): the line about the dark decks says what that is good for.
        And as the hours slip by, the clock before the script moves it on is kept (_hours_passed)."""
        if self.chapter != 3:
            return None
        line = self.text.get(phrase)
        if line.startswith(HOURS_SLIP_BY):
            self._slept_from = self.vm.clock
        return line + " " + DECKS_SAFE if line == DECKS_DARK else None

    def _hours_passed(self):
        """The port's own (chapter 3): after "The hours slip by" a line tells the hour it is, once
        the script has moved the clock on (14:40 to 19:00 in the engine room)."""
        since, now = self.__dict__.get("_slept_from"), self.vm.clock
        if since and now[:2] != since[:2]:
            self._slept_from = None
            hour, minute = now[1], now[2]
            if minute == 59:                          # (a few seconds before the hour)
                hour, minute = (hour + 1) % 24, 0
            self._piece(HOURS_PASSED.format("%d%s%s" % (hour % 12 or 12, ":%02d" % minute if minute else "",
                                                        "am" if hour < 12 else "pm")), False, 0)

    def _mic_spared(self, phrase):
        """The port's own (chapter 2): the Department 7 guard, handing back what you left with
        him, no longer breaks the microphone ("Sorry, comrade. I think I broke your
        microphone…", or noticed at the street entrance: L5bb9). The line goes, and the broken
        flag the script sets next (t3[28].bit2: it stops recording until repaired) is cleared
        once the script has run (_settle)."""
        if self.chapter != 2 or phrase not in MIC_BROKEN:
            return False
        if self.name(V.ITEM, MICROPHONE) != "the microphone":
            return False                              # another copy, other numbers: leave it
        self._mic_unbreak = True
        return True

    def _rita_asks(self, who):
        """The port's own (chapter 1): in the cell Rita brushes off whatever you say to her, and
        only five minutes after she came in (event 36), or after all four of her topics, does she
        ask who you are. Talking to her now starts that conversation at once; event 36 finds it
        begun and does nothing."""
        vm = self.vm
        if self.chapter != 1 or who != RITA or vm.talking != who or not vm.choices() or \
                vm.get(0xA000 | RITA_ASKS) or self.name(V.CHR, RITA) != "the young lady":
            return
        vm.reset_choices()
        vm.converse(RITA, 1)

    def _chapkin_seen(self, phrase):
        """The port's own (chapter 2): at Ladoga Park nothing says the man meeting Romeo's
        contact is Chapkin (event16, his first line there): a line of narration first."""
        if self.chapter == 2 and phrase == CHAPKIN_AT_PARK and self.name(V.CHR, CHAPKIN) == "Chapkin":
            self._piece(CHAPKIN_SEEN, False, 0)

    def _body_sinks(self, body, kind, n):
        """The port's own (chapter 2): the script takes the body away without a word when it goes
        into the canal (L8842); a line of narration says so."""
        if self.chapter == 2 and (body, kind, n) == (HOTEL_BODY, V.LINK, CANAL) and \
                not self.vm.carrying and not self.vm.field(1, body, V.CHR_ROOM) and \
                self.name(V.LINK, CANAL) == "the canal":
            self._message(BODY_IN_CANAL)

    def _guard_line(self, phrase):
        """The port's own (chapter 2): when the corridor guard finds you touching things in an
        office (L8e9b), the original has him say Agabekov's greeting ("You must be Rukov! You
        could have waited in the corridor! I suppose you have some questions."). He gets a
        line of his own."""
        if self.chapter != 2 or phrase != GUARD_GREETING or self.vm.cur_byte(V.CUR_CHR) != GUARD:
            return None
        if self.name(V.CHR, GUARD) != "the guard":
            return None                               # another copy, other numbers: leave it
        return GUARD_EJECTS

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
        if self._dying == "words" and m.speaker != VOVLOV:
            self._dying = None                        # "As Vovlov dies, …"
        m.scene = self._observe()
        if m.speaker > 0 and m.scene:                 # as the original decides it: now
            m.portrait = self.portrait_of(m.speaker, m.scene)
        m.effects, self._effects = self._effects, []
        if self.tail_effects and not self.messages:   # not played yet: they come first
            m.effects[:0], self.tail_effects = self.tail_effects, []
        if self._dying == "line":
            self._dying = "words"
        self.messages.append(m)
        self._new_lines.append(m)

    def _fill(self, text):
        if self.subject:
            text = _TARGET.sub(" " + self.name(*self.subject), text)
        if self.held:
            text = _HELD.sub(" " + self.name(V.ITEM, self.held), text)
        return _PLACEHOLDER.sub("", text)

    def _message(self, text):
        self._piece(text, False, 0)

    def moved(self, who, old, room):
        """Someone comes into or leaves your room: seen at once, as in the original, not only
        what is left when the next line comes up. Obukov crosses the back storeroom to the
        office (chapter 2, L4135) in one go: in by one door, out by the other."""
        if self._seen is None or self.vm.room not in (old, room):
            return
        self.__dict__.setdefault("_rooms", {})[who] = old        # the door he comes by
        self._observe()

    def travel(self, room):
        self._travel.append(room)
        self._observe()

    def music(self, flags):
        """The settings menu turned the music on or off (cur[0x52] bit 0; @0x395d: on starts
        the next tune, off stops it). Only a change of the music bit counts here, so that
        switching sound effects leaves the tune alone."""
        m = self.jukebox
        if not m:
            return
        if flags & 1 and not m.playing:
            m.start()
        elif not flags & 1 and m.playing:
            m.stop()

    def _music_flag(self):
        """Tell the script whether music plays (@0x1b57 writes [0x4d5] into cur[0x52])."""
        m = self.jukebox
        if m and m.available:
            c = self.vm.cur + V.SOUND
            self.vm.data[c] = (self.vm.data[c] & ~1 & 0xFF) | int(m.playing)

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
        there (KGBPRG 0x47e0: the zone matching the character's sprite, else its first zone);
        link zones only while the link has this room at one of its ends (KGBPRG 0x0681: the car
        outside the KGB building, chapter 2, is link 46 only while the script parks it there)."""
        here = self._present()
        camera = self._camera_at_warehouse()
        for z in self.room.zones:
            if not z.contains(x, y):
                continue
            ch = z.character
            if ch is not None:
                if not camera and self._standing(z, here):
                    return z
            elif z.link is None or self._link_here(z.link):
                if camera and z.link == WAREHOUSE_BUZZER:
                    return next((q for q in self.room.zones if q.link == WAREHOUSE_KEYPAD), z)
                return z
        return None

    def _camera_at_warehouse(self):
        """The port's own (chapter 2): with the camera in hand outside the warehouse, Romeo's
        contact takes no clicks (he stands in front of the keypad, and the camera was offered
        to him), and the buzzer beside the keypad counts as the keypad: the camera is used on
        it to read the code he types (L8c9f)."""
        return self.chapter == 2 and self.held == CAMERA and self.room.number == WAREHOUSE \
            and self.name(V.ITEM, CAMERA) == "the camera"

    def _link_here(self, link):
        try:
            return self.room.number in self.state.link_ends(link)
        except Exception:
            return True

    def _standing(self, z, here):
        c, spr = z.character
        if not here.get(c):                           # not here, or no picture now (@0x0672)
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
        z = self.zone_at(x, y)
        if z is None and self.vm.carrying and y < VIEW_H and not self.mode:
            return V.ROOM, self.room.number           # the port's own: carrying a body, a click on
                                                      # the floor puts it down ("Leave the body
                                                      # where it is."), as Esc does
        if z is None and not self.vm.carrying and \
                any(q.link is None and q.character is None for q in self.room.zones) and \
                (self.held or self.found_items(V.ROOM, self.room.number)):
            return V.ROOM, self.room.number           # the port's own: drop it anywhere on the floor,
                                                      # and look there for what lies on it
        return self.target_of(z)

    # ---- the port's own, for fingers: what can be used here, lit up (kgb/phone.py) ----
    revealed = None      # [ms it began (set by Display), spots()] while everything is lit
    _spots_kept = None
    eye_open = False     # on a phone: a double tap on the eye keeps it all lit, until it is tapped again
    _eye_tapped = None   # when it was tapped last
    point_out = False    # a finger moves the pointer: what is under it is lit

    def in_the_open(self):
        """Nothing lies over the room or the inventory: no text, menu, list or question."""
        return not (self.messages or self.menu or self.square or self.saves_view or self.found or
                    self.rewind is not None or self.choice_box()) and self.mode != "map"

    def spots(self):
        """[(target, (x1, y1, x2, y2), name, points)] of what can be used here: as much of it as
        can be clicked, not what someone stands in front of. The floor is left out."""
        if not self.in_the_open():
            return []
        if self.mode == "inventory":
            return [(t, r, self._spot_name(t), [((r[0] + r[2]) // 2, (r[1] + r[3]) // 2)])
                    for t, r in self.inventory_spots()]
        here, camera = self._present(), self._camera_at_warehouse()
        zones = [z for z in self.room.zones        # as zone_at has them, the front-most first
                 if (not camera and self._standing(z, here) if z.character is not None else
                     z.link is None or self._link_here(z.link))]
        key = (self.chapter, self.room.number, camera, tuple(map(id, zones)),
               tuple(self.vm.field(4, z.link, 8, True) if z.link is not None else 0 for z in zones))
        if self._spots_kept and self._spots_kept[0] == key:
            return self._spots_kept[1]                # (looked for once: a finger asks every frame)
        seen = {}
        for y in range(1, VIEW_H, SPOT_STEP):
            row = [z for z in zones if z.y1 <= y < z.y2]
            for x in range(1, SCREEN_W, SPOT_STEP) if row else ():
                z = next((z for z in row if z.x1 <= x < z.x2), None)
                if z is None:
                    continue
                if camera and z.link == WAREHOUSE_BUZZER:
                    z = self.zone_at(x, y)
                if self.target_of(z)[0] != V.ROOM:
                    seen.setdefault(id(z), (z, []))[1].append((x, y))
        out, named = [], set()
        for z, points in seen.values():
            t, xs, ys = self.target_of(z), [p[0] for p in points], [p[1] for p in points]
            rect = (max(min(z.x1, min(xs)), min(xs) - SPOT_STEP), max(min(z.y1, min(ys)), min(ys) - SPOT_STEP),
                    min(max(z.x2, max(xs) + 1), max(xs) + SPOT_STEP), min(max(z.y2, max(ys) + 1), max(ys) + SPOT_STEP))
            out.append((t, rect, "" if t in named else self._spot_name(t), points))
            named.add(t)                              # (a thing of two parts is named once)
        self._spots_kept = key, out
        return out

    def _spot_name(self, t):
        s = self.name(*t, article=False)
        return "" if s == "it" else s[:1].upper() + s[1:]

    def reveal(self):
        """Light up all of it for a moment (the eye button, two fingers, F2)."""
        spots = self.spots()
        self.revealed = [None, spots] if spots else None

    def tap_eye(self):
        """Once: all lit for a moment. Twice (a phone): it stays, from room to room. Then once
        more: off."""
        now, last = time.monotonic(), self._eye_tapped
        self._eye_tapped = None if self.eye_open else now
        if self.eye_open:
            self.eye_open = False
        elif ANDROID and last is not None and now - last < DOUBLE_TAP_S:
            self.eye_open = True
        else:
            self.reveal()

    def lit(self, mouse):
        """What is lit now: everything, or what the finger has the pointer on."""
        if not self.in_the_open() or self.mode:
            self.bar = None
        if not self.in_the_open():
            self.revealed = None
        if self.bar:                                  # what the bar is about
            return [s[:2] + ("",) + s[3:] for s in self.spots() if s[0] == self.bar["target"]][:1]
        if self.eye_open:
            return self.spots()
        if self.revealed:
            return self.revealed[1]
        if self.point_out and mouse and mouse[1] < VIEW_H:
            t = self.target_at(*mouse)
            if t and t[0] != V.ROOM:
                return [s for s in self.spots() if s[0] == t]
        return []

    def eye_button(self):
        """Where the eye is (x1, y1, x2, y2), or None: in a corner where it hides nothing whole."""
        if not self.options["eye"] or not self.in_the_open():
            return None
        return EYE_BUTTON

    def near(self, x, y):
        """Where a finger that came down at (x, y) meant: a finger is wide, so beside a thing
        counts as on it."""
        if y >= VIEW_H or self.mode == "map" or self.held or self.vm.carrying or not self.in_the_open():
            return x, y
        if self.bar and self.bar_button(x, y) is not None:
            return x, y
        eye, t = self.eye_button(), self.target_at(x, y)
        if t and t[0] != V.ROOM or eye and eye[0] <= x < eye[2] and eye[1] <= y < eye[3]:
            return x, y
        far, at = min((((px - x) ** 2 + (py - y) ** 2, (px, py)) for s in self.spots() for px, py in s[3]),
                      default=(None, None))
        return at if at and far <= NEAR ** 2 else (x, y)

    # ---- what does something here: a phone's bar of actions, the square's lit buttons ----
    def useful_verbs(self, target):
        """The verbs that do something to it, the smart pointer's first (kgb/useful.py)."""
        chosen, self.verb_mode = self.verb_mode, None
        try:
            best = self.default_verb(target)
        finally:
            self.verb_mode = chosen
        return useful.useful(self.vm, self.chapter, *target, best)

    def open_bar(self, target, x, y):
        """On a phone, where no pointer shows what a tap would do: a bar with what can usefully be
        done to it. False when that is one thing only (the tap then does it) or none of its own."""
        if self.verb_mode is not None or self.held or self.vm.carrying or self.mode or target[0] == V.ROOM:
            return False
        verbs = [v for v in self.useful_verbs(target) if v in BAR_WORDS]
        if len(verbs) < 2:
            return False
        words = ["Search" if v == V.INSPECT and target[0] == V.CHR and self.vm.can_carry(target[1]) else BAR_WORDS[v]
                 for v in verbs]
        widths = [max(BAR_MIN_W, math.ceil(self.small_width(w) * BAR_LETTERS) + 2 * BAR_PAD) for w in words]
        whole = sum(widths) + BAR_GAP * (len(widths) - 1)
        left = max(5, min(SCREEN_W - 5 - whole, x - whole // 2))
        over = next((s[1][1] for s in self.spots() if s[0] == target), 0) - BAR_H - 5
        top = over if over >= 5 else y - BAR_OFF - BAR_H if y - BAR_OFF - BAR_H >= 5 else y + BAR_OFF
        buttons = []
        for v, w, wide in zip(verbs, words, widths):
            buttons.append((v, w, (left, top, left + wide, top + BAR_H)))
            left += wide + BAR_GAP
        self.bar = {"target": target, "buttons": buttons}
        return True

    def bar_button(self, x, y):
        """The verb of the bar's button at (x, y), or None; a finger may come down just beside it."""
        more = BAR_GAP // 2 + 1
        return next((v for v, _, (x1, y1, x2, y2) in self.bar["buttons"]
                     if x1 - more <= x < x2 + more and y1 - 2 * more <= y < y2 + 2 * more), None)

    def bar_click(self, x, y):
        """A tap while the bar is up: a button does it; the thing itself once more does the first
        (the smart pointer's); another thing gets its own bar; anywhere else only closes it.
        False: the tap is for the panel."""
        bar, verb = self.bar, self.bar_button(x, y)
        self.bar, eye = None, self.eye_button()
        if verb is None and eye and eye[0] <= x < eye[2] and eye[1] <= y < eye[3]:
            return False
        if verb is None:
            t = self.target_at(x, y) if y < VIEW_H else None
            if t == bar["target"]:
                verb = bar["buttons"][0][0]
            elif y >= VIEW_H or t and t[0] != V.ROOM:
                return False
        if verb is not None:
            self.do(verb, *bar["target"])
        return True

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
        if target == (V.LINK, HOTEL_BED) and not self.held and self._tired():
            return V.USE
        if target == (V.CHR, CHAPKIN) and not self.held and self._injected():
            return V.TALK                             # awake, and he answers
        verb = self.vm.default_verb(target[0], target[1], self.held)
        return V.USE_ON if self._shoots_vovlov(verb, *target, self.held) else verb

    def _injected(self):
        """Chapter 2: Chapkin has had the syringe and answers questions."""
        return self.chapter == 2 and self.vm.get(0x2A00 | CHAPKIN) == 3

    def _tired(self):
        """The port's own (chapter 2): the bed in your hotel room is there to be used, not looked
        at, while using it puts you to sleep: the script's test (La239, event123), once you have
        found the spy-hole and until Chapkin or Savinkov has come."""
        vm = self.vm
        return self.chapter == 2 and self.name(V.LINK, HOTEL_BED) == "the bed" and \
            bool(vm.get(0xA000 | SPY_HOLE)) and not vm.field(1, CHAPKIN, 1) >> 4 and \
            vm.field(1, CHAPKIN, V.CHR_ROOM) != 2 and not vm.cur_byte(0x86) | vm.cur_byte(0x87)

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
        self._doing(self.verb_text(verb, kind, n))
        if self.mode == "inventory" and verb == V.TAKE and kind == V.ITEM and n in self.vm.inventory():
            self.hold(n)                              # taken in hand, the pointer shows it
            return
        self.subject = (kind, n)
        self.menu = None
        self._action_link = n if kind == V.LINK else None
        if self.vm.carrying:
            body = self.vm.carrying
            self.vm.drag(kind, n, verb if V.BODY_INTO <= verb <= V.LEAVE_BODY else None)   # every click drags the body (or leaves it)
            self._body_sinks(body, kind, n)
            self._settle()
            return
        if verb == V.MOVE and kind == V.CHR and self.vm.can_carry(n):
            self.vm.carrying = n                      # pick the body up: no script runs
            return
        if verb == V.GO and kind == V.LINK:
            self.go_through(n)
            return
        held = self.held if verb in V.HELD_VERBS else None
        if self._shoots_vovlov(verb, kind, n, held):
            verb = V.USE_ON
        if held and kind == V.CHR:
            self.subject = (V.ITEM, held)             # @0x0765: <1ffc> names the item ("doesn't want the …")
        self.talk_with = self.vm.talking = None
        lit = self.vm.cur_byte(MATCH_BURNING) & 1
        if verb == V.USE and (kind, n) == (V.LINK, HOTEL_BED) and self._tired():
            self.verb_mode = None                     # you wake to the smart pointer, not still to USE
        if not (held and self._statue_waits(verb, kind, n, held)):
            self.vm.act(verb, kind, n, held)
        if kind == V.CHR:
            self._rita_asks(n)
        if self.mode == "inventory" and not lit and self.vm.cur_byte(MATCH_BURNING) & 1:
            self.mode = None                          # a match struck: the room, by its light
        if kind == V.CHR and self.vm.talking == n and self.vm.choices():
            self.talk_with = n                        # the talk menu is open
        if held:
            self._end_sentence()
            self.held = None                          # back in the pocket after use
        self._open_found(kind, n)
        self._settle()

    # ---- what a container or a character holds (KGBPRG 0x0866-0x0a65, 0x0e00-0x0f44) ----
    def found_items(self, kind, n):
        """Items at a target as the program lists them (0x0ba2 / 0x0c18, list DS 0x2cb): for a
        character those whose holder (+5) is them, if their record allows it (variable 0x2a00|n);
        for a link the items whose room (+3) and link (+4) are here and it, for the room itself
        link 0. Item 3 comes first when a flag says so (0x3f00|n, 0x9f00|link, 0x5dfe). The
        search starts at item 4, as the scripts' own loops do.
        The port's own: the floor also lists what lies at a link that is no longer in this room
        (put on the car outside the KGB building, which then drove off), else it is lost."""
        vm, out = self.vm, []
        try:
            if kind == V.CHR:
                if not vm.get((0x2A << 8) | n):
                    return []
                if vm.get((0x3F << 8) | n):
                    out.append(3)
                out += [i for i in range(4, vm.count(3)) if vm.field(3, i, V.ITEM_OWNER) == n]
            else:
                link = n if kind == V.LINK else 0
                if vm.get((0x9F << 8) | link if link else 0x5DFE):
                    out.append(3)
                room = self.room.number
                out += [i for i in range(4, vm.count(3)) if vm.field(3, i, V.ITEM_ROOM) == room
                        and (vm.field(3, i, V.ITEM_LINK) == link or not link and
                             not self._link_here(vm.field(3, i, V.ITEM_LINK)))]
        except (IndexError, KeyError):
            return out
        return [i for i in out if vm.field(3, i, V.ITEM_NAME, True)]

    def _open_found(self, kind, n):
        """The script sets cur[0x45] when a search turned something up (after "You find ..."):
        the program then shows what is there in a box (0x0879, state 3). The port's own: the
        floor also shows what lies at a link no longer here, which the script doesn't look for."""
        items = None
        if not self.vm.cur_byte(0x45):
            if kind != V.ROOM:
                return
            items = self.found_items(kind, n)
            if not any(self.vm.field(3, i, V.ITEM_LINK) for i in items):
                return
        self.vm.data[self.vm.cur + 0x45] = 0
        if kind not in (V.CHR, V.LINK, V.ROOM):
            return
        items = items or self.found_items(kind, n)
        if items:
            x = max(0, min(FOUND_X_MAX, self._click_x - 0x25))
            self.found = {"target": (kind, n), "items": items, "scroll": 0, "x": x}

    def found_box(self):
        """(x1, y1, x2, y2) of the box while it is up and nothing is being said, else None."""
        if not self.found or self.messages or self.playing():
            return None
        x = self.found["x"]
        return x, FOUND_Y, x + FOUND_W, FOUND_Y + FOUND_H

    def found_spots(self, found=None):
        """[(item, centre, hit rect)] for the items shown (8 at most, 4 a row; 0x099c, 0x09fd)."""
        f = found or self.found
        if not f:
            return []
        x, out = f["x"], []
        for k, i in enumerate(f["items"][f["scroll"]:f["scroll"] + 8]):
            col, row = k % 4, k // 4
            cx, cy = x + 30 + 30 * col, FOUND_Y + 14 + 24 * row
            x1, y1 = x + 15 + 30 * col, FOUND_Y + 2 + 24 * row
            out.append((i, (cx, cy), (x1, y1, x1 + 29, y1 + 23)))
        return out

    def found_buttons(self):
        """{'close': rect, 'up': rect or None, 'down': rect or None} (0x2a7b: the left column
        closes, the right one scrolls by 4)."""
        box = self.found_box()
        if not box:
            return {}
        x1, y1, x2, y2 = box
        cy = (y1 + y2) // 2
        more = len(self.found["items"]) - self.found["scroll"] > 8
        return {"close": (x1 + 2, cy - 7, x1 + 11, cy + 9),
                "up": (x2 - 10, y1 + 2, x2 - 1, y1 + 16) if self.found["scroll"] else None,
                "down": (x2 - 10, y2 - 16, x2 - 1, y2 - 2) if more else None}

    def found_centre(self, found=None):
        return (found or self.found)["x"] + FOUND_W / 2, FOUND_Y + FOUND_H / 2

    def found_point(self, mx, my):
        """Where the mouse is in the layout of the box, drawn smaller about its middle at the big
        resolutions (as menu_point)."""
        if not self.found or self.menu_ratio == 1:
            return mx, my
        cx, cy = self.found_centre()
        return (math.floor(cx + (mx + 0.5 - cx) / self.menu_ratio),
                math.floor(cy + (my + 0.5 - cy) / self.menu_ratio))

    def found_at(self, x, y):
        for i, _, (x1, y1, x2, y2) in self.found_spots():
            if x1 <= x <= x2 and y1 <= y <= y2:
                return i, (x1, y1, x2, y2)
        return None

    def found_click(self, x, y):
        """A click while the box is up: an item is taken, the columns close or scroll. A click
        outside the box closes it (the port's own: the original's state 3 ignored it)."""
        def inside(r):
            return r and r[0] <= x <= r[2] and r[1] <= y <= r[3]
        b = self.found_buttons()
        box = self.found_box()
        if box and not inside(box):
            self.found = None
        elif inside(b.get("close")):
            self.found = None
        elif inside(b.get("up")):
            self.found["scroll"] = max(0, self.found["scroll"] - 4)
        elif inside(b.get("down")):
            self.found["scroll"] += 4
        else:
            hit = self.found_at(x, y)
            if hit:
                self._take_found(*hit)
        return True

    def _take_found(self, item, rect):
        """0x0e63: the item goes in cur_t3 / cur_t32 and the script's Take runs; if the player
        now has it, a rectangle carries it to the middle slot (0x6f5d). Then the box shows what
        is left, or closes."""
        f = self.found
        snapshot = dict(f, items=list(f["items"]))
        kind, n = f["target"]
        self._doing(self._take_text(item))
        self.subject = (V.ITEM, item)
        if self._opener_guarded(item, kind, n):
            self.found = None
            self._settle()
            return
        if kind == V.CHR:
            self.vm.take_from(item, n)
        else:
            self.vm.take(item, n if kind == V.LINK else 0)
        if self.vm.field(3, item, V.ITEM_OWNER) == V.CARRIED:
            e = Effect("take", self._observe())
            e.box, e.found = rect, snapshot
            self._effects.append(e)
        items = self.found_items(kind, n)
        if items:
            f["items"] = items
            if f["scroll"] >= len(items):
                f["scroll"] = 0
        else:
            self.found = None
        self._settle()

    def go_through(self, link):
        stop = self.warnings.leaving(self.vm.room, link) if self.options["warnings"] else None
        if stop:                                      # the port's warning: the player stops
            self._message(stop)
            self._log()
            return
        before = self.vm.room
        if self.state.through(link, before) == LEAVE and self._agabekov_drives():
            return
        said = len(self.messages)
        self.vm.use_door(link)
        if not self._travel and len(self.messages) == said and not self._sentence \
                and not self.vm.choices():
            dest = self.state.through(link, self.room.number)   # the script had nothing to say
            if dest and dest != LEAVE and 1 <= dest <= self.pack.room_count:
                self._travel.append(dest)
        self._settle()
        if before == DEPARTMENT_7_HALL:
            self._agabekov_drives()

    def use_door(self, z):
        self.go_through(z.link)

    def _take_text(self, i):
        kind = self.vm.field(3, i, V.ITEM_TYPE)
        if kind in (25, 26):                          # money: the amount is the item's word 7
            return "Take the %d %s." % (self.vm.field(3, i, 14, True), "rubles" if kind == 25 else "dollars")
        return self.verb_text(V.TAKE, V.ITEM, i)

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

    def _doing(self, text):
        """The port's own, for a finger, which has no pointer whose word tells it: the red line
        says what the tap did, while the answer is read and a moment longer."""
        if ANDROID and text:
            self.did = [text, time.monotonic() + DID_S]

    def _done(self):
        """What the red line says on a phone when no finger is dragging over something."""
        if self.did and (self.messages or self.playing()):
            self.did[1] = time.monotonic() + DID_S
        if self.did and time.monotonic() < self.did[1]:
            return self.did[0]
        self.did = None
        if self.held and not self.messages:
            name = self.name(V.ITEM, self.held, article=False)
            return "In your hand: %s." % name
        return ""

    def pocket(self):
        if self.held:
            self._doing(self.verb_text(V.POCKET))
        self.held = None
        self.menu = None

    # ---- the port's settings menu (the panel's left button) ----
    def settings_menu(self):
        """The port's own settings, in place of the script's menu (verb 32 on the room): saved
        games without a slot limit, graphics, music, restart and quit. A click outside closes it,
        the left column goes back up a level, the wheel scrolls it."""
        items = [("Ask for a hint", False, self.hint)] if self.options["hints"] else []
        items.append(("Save game", False, self._save_menu))
        if self.save_info:
            items.append(("Load game", False, self._load_menu))
        items.append(("Game settings", True, self._game_settings_menu))
        items += [("Graphics", True, self._graphics_menu),
                  ("Music", True, self._music_menu)]
        if self._backtrack and self.vm.cur_byte(V.BACKTRACK):
            items.append(("Backtrack to " + self.room_name(self._backtrack["room"]), False,
                          lambda: self._leave(253)))
        items += [("Restart this chapter", False, lambda: self._leave(254)),
                  ("Start a new game", False, lambda: self._leave(252)),
                  ("Quit", False, self._quit)]
        self.menu = ("Settings", items)

    def _slot_label(self, slot):
        info = self.save_info.get(slot, {})
        when = time.strftime("%d %b %H:%M", time.localtime(info.get("time", 0)))
        where = info.get("desc") or "?"
        return "%d. %s - chapter %s, %s (%s)" % (slot, when, info.get("chapter", "?"),
                                                where[:1].upper() + where[1:], info.get("clock", ""))

    def _recent_slots(self):
        return sorted(self.save_info, key=lambda s: -self.save_info[s].get("time", 0))

    def _save_menu(self):
        self._open_saves("save")

    def _load_menu(self):
        self._open_saves("load")

    def _open_saves(self, kind):
        """The full-screen list of saved games (Display.saves_screen); the settings menu closes
        behind it and comes back when it is left without saving or loading."""
        self.menu, self._menu_stack = None, []
        self.saves_view = {"kind": kind, "scroll": 0}

    def saves_entries(self):
        """What the list holds: the saves, newest first (a new one is its own button)."""
        return self._recent_slots()

    def saves_shown(self):
        """How many saves fit: more when the list is drawn smaller than the picture."""
        return max(SAVES_SHOWN, int((SCREEN_H / self.menu_ratio - SAVES_Y) // (SAVES_ROW_H + SAVES_GAP)))

    def saves_height(self):
        """The list's height in its own pixels, title bar and all: the screen's with 4 rows."""
        return SCREEN_H + (self.saves_shown() - SAVES_SHOWN) * (SAVES_ROW_H + SAVES_GAP)

    def saves_rows(self):
        """[(slot or None for a new save, (x, y, w, h))] of the rows on screen."""
        entries = self.saves_entries()
        shown = self.saves_shown()
        top = max(0, min(self.saves_view["scroll"], len(entries) - shown))
        self.saves_view["scroll"] = top
        out = []
        for k, slot in enumerate(entries[top:top + shown]):
            out.append((slot, (SAVES_X, SAVES_Y + k * (SAVES_ROW_H + SAVES_GAP), SAVES_W, SAVES_ROW_H)))
        return out

    def saves_arrows(self):
        """(up rect or None, down rect or None) in the column right of the rows."""
        n = len(self.saves_entries())
        top = self.saves_view["scroll"]
        ax = SAVES_X + SAVES_W + 3
        shown = self.saves_shown()
        bottom = SAVES_Y + shown * (SAVES_ROW_H + SAVES_GAP) - SAVES_GAP
        return ((ax, SAVES_Y, 14, 14) if top > 0 else None,
                (ax, bottom - 14, 14, 14) if top + shown < n else None)

    def saves_buttons(self, slot, rect):
        """A row's small buttons [(name, label, (x, y, w, h))]: Delete; once clicked, the
        question's Delete and Keep."""
        x, y, w, h = rect
        bx = x + w - THUMB_W - 3 - 6 - SAVES_BUTTON_W
        by = y + h - SAVES_BUTTON_H - 3
        if self.saves_view.get("confirm") == slot:
            return [("yes", "Delete", (bx - SAVES_BUTTON_W - 4, by, SAVES_BUTTON_W, SAVES_BUTTON_H)),
                    ("no", "Keep", (bx, by, SAVES_BUTTON_W, SAVES_BUTTON_H))]
        return [("delete", "Delete", (bx, by, SAVES_BUTTON_W, SAVES_BUTTON_H))]

    def delete_save(self, slot):
        """A saved game taken off the list: moved to saves/deleted (so it can still be got
        back by hand), not erased."""
        path = self.save_path(slot)
        gone = os.path.join(SAVE_DIR, "deleted")
        try:
            os.makedirs(gone, exist_ok=True)
            target = os.path.join(gone, time.strftime("%Y-%m-%d %H-%M-%S ") + os.path.basename(path))
            os.replace(path, target)
        except OSError:
            return False
        self._mark_saves()
        return True

    def saves_text(self, slot):
        """The row's lines: (heading, place, chapter and the game's clock, date saved)."""
        info = self.save_info.get(slot, {})
        when = time.strftime("%d %b %Y, %H:%M", time.localtime(info.get("time", 0)))
        if not self.save_fits(info):
            when = "Made with " + info["edition"]
        return ("Save %d" % slot, self._place(info.get("desc") or "?"),
                "Chapter %s, %s" % (info.get("chapter", "?"), info.get("clock", "")), when)

    @staticmethod
    def _place(name):
        return name[:1].upper() + name[1:]

    def saves_click(self, x, y):
        if SAVES_BACK[0] <= x < SAVES_BACK[0] + SAVES_BACK[2] and \
                SAVES_BACK[1] <= y < SAVES_BACK[1] + SAVES_BACK[3]:
            return self.back()
        if self.saves_view["kind"] == "save" and SAVES_NEW[0] <= x < SAVES_NEW[0] + SAVES_NEW[2] \
                and SAVES_NEW[1] <= y < SAVES_NEW[1] + SAVES_NEW[3]:
            self.saves_view = None
            self.save_game(max(self.save_slots() or [0]) + 1)
            return True
        up, down = self.saves_arrows()
        for rect, step in ((up, -1), (down, 1)):
            if rect and rect[0] <= x < rect[0] + rect[2] and rect[1] <= y < rect[1] + rect[3]:
                self.saves_view["scroll"] += step
                return True
        asked = self.saves_view.pop("confirm", None)
        for slot, (rx, ry, rw, rh) in self.saves_rows():
            if not (rx <= x < rx + rw and ry <= y < ry + rh):
                continue
            if asked == slot:
                self.saves_view["confirm"] = slot
            for name, _, (bx, by, bw, bh) in self.saves_buttons(slot, (rx, ry, rw, rh)):
                if bx <= x < bx + bw and by <= y < by + bh:
                    self.saves_view.pop("confirm", None)
                    if name == "delete":
                        self.saves_view["confirm"] = slot
                    elif name == "yes":
                        self.delete_save(slot)
                    return True
            if asked == slot:                     # a click elsewhere on the question: no
                self.saves_view.pop("confirm", None)
                return True
            if rx <= x < rx + rw and ry <= y < ry + rh:
                kind = self.saves_view["kind"]
                if kind == "load" and not self.save_fits(self.save_info.get(slot, {})):
                    return True                       # another release's save: not here
                self.saves_view = None
                if kind == "save":
                    self.save_game(slot)                  # over this one
                else:
                    self.load_game(slot)
                return True
        return True

    def saves_at(self, x, y):
        if not self.saves_view:
            return None
        return next((r for s, r in self.saves_rows()
                     if r[0] <= x < r[0] + r[2] and r[1] <= y < r[1] + r[3]
                     and (self.saves_view["kind"] == "save" or
                          self.save_fits(self.save_info.get(s, {})))), None)

    def thumbnail(self):
        """The room as it is (no menus), shrunk to THUMB_W x THUMB_H: (w, h, RGB bytes), each
        pixel the mean of a 4 x 4 block."""
        buf, pal = self.screen_for(self.live_scene()), self.pal
        out = bytearray()
        for ty in range(THUMB_H):
            for tx in range(THUMB_W):
                r = g = b = 0
                for yy in range(4):
                    row = (ty * 4 + yy) * SCREEN_W + tx * 4
                    for xx in range(4):
                        c = pal[buf[row + xx]]
                        r += c[0]
                        g += c[1]
                        b += c[2]
                out += bytes((r >> 4, g >> 4, b >> 4))
        return THUMB_W, THUMB_H, bytes(out)

    def _graphics_menu(self):
        """Each setting: its name on the left, what it is set to on the right; it opens the list
        of its choices (the one in use marked)."""
        o = self.options
        items = [("Display\t" + ("Full screen" if o["fullscreen"] else "Windowed"), True, self._display_menu),
                 ("Resolution\t%d x %d" % self.screen_size, False, self._graphics_menu)   # all of it
                 if o["ratio"] == "wide" and o["fullscreen"] else
                 ("Resolution\t" + self._resolution_label(o["scale"]), True, self._resolution_menu),
                 ("Ratio\t" + ("Widescreen" if o["ratio"] == "wide" else "Normal"), True, self._ratio_menu),
                 ("Mode\t" + o["graphics"].capitalize(), True, self._mode_menu),
                 ("Background\t" + o["background"].capitalize(), True, self._background_menu)]
        from .remaster import have_patches
        if o["graphics"] == "enhanced" and have_patches():   # only with the patches here
            items.append(("Sharper pictures\t" + ("On" if o["remaster"] else "Off"), True,
                          self._remaster_menu))
        self.menu = ("Graphics", items)

    def _remaster_menu(self):
        """Enhanced: the remaster's redrawn rooms, portraits and pictures (kgb/remaster.py),
        shown at 640x400 and up where the remaster/ folder has them."""
        self._choice("Sharper pictures", [("On", True), ("Off", False)], "remaster")

    def copies(self):
        """[(folder relative to the project, edition)] of the game copies in the project."""
        if not hasattr(self, "_copies"):
            from .gamefiles import project_copies
            try:
                self._copies = [(self._rel(p), ed) for p, ed in project_copies()]
            except OSError:
                self._copies = []
        return self._copies

    @staticmethod
    def _rel(path):
        """A folder as the settings keep it: relative to the project when it is inside."""
        from .gamefiles import PROJECT_DIR
        try:
            rel = os.path.relpath(path, PROJECT_DIR)
        except ValueError:                            # another drive
            return path
        return path if rel.startswith("..") else rel

    def _copy_name(self, root):
        rel = os.path.normcase(self._rel(root))
        return next((ed for f, ed in self.copies() if os.path.normcase(f) == rel), self.game.edition)

    def copy_text(self):
        return "Playing %s from %s" % (self.game.edition, self._rel(self.game.root))

    def _game_settings_menu(self):
        """Settings > Game settings: the port's help (warnings, hints), the release playing
        (picking another copy restarts the game with it) and the folder it is read from."""
        o = self.options
        n = len(self.copies())
        items = [("Warnings\t" + ("On" if o["warnings"] else "Off"), True, self._warnings_menu),
                 ("Hints\t" + ("On" if o["hints"] else "Off"), True, self._hints_menu),
                 ("Release\t" + self.game.edition, n > 1,
                  self._copies_menu if n > 1 else self._game_settings_menu),
                 ("Folder\t" + self._rel(self.game.root), False, self._game_settings_menu)]
        if ANDROID:
            items.insert(2, ("Eye button\t" + ("On" if o["eye"] else "Off"), True, self._eye_menu))
        items.append(("How to play", False, self._how_to_play))
        self.menu = ("Game settings", items)

    def _how_to_play(self):
        """The page on the controls: the window's loop shows it until a click or a key."""
        self.menu = None
        self.teach = True

    def _warnings_menu(self):
        """The port's one-time nudges before something that would lose the game for good."""
        self._choice("Warnings", [("On (default)", True), ("Off", False)], "warnings")

    def _hints_menu(self):
        """The port's hints: the settings menu's first line and the H key."""
        self._choice("Hints", [("On (default)", True), ("Off", False)], "hints")

    def _eye_menu(self):
        """On a phone: the button that lights up what can be used (two fingers do it as well)."""
        self._choice("Eye button", [("On (default)", True), ("Off", False)], "eye")

    def _copies_menu(self):
        """Settings > Game settings: the copies found; picking another restarts the game with it."""
        here = os.path.normcase(self._rel(self.game.root))
        items = []
        for folder, ed in self.copies():
            mine = os.path.normcase(folder) == here
            items.append(((IN_USE if mine else "") + "%s (%s)" % (ed, folder), False,
                          (lambda f=folder, m=mine: self._switch_copy(f, m))))
        self.menu = ("Release", items)

    def _switch_copy(self, folder, same):
        self.menu, self._menu_stack = None, []
        if same:
            return
        from .gamefiles import PROJECT_DIR
        self.options["copy"] = folder
        save_options(self.options)
        self.restart_with = os.path.join(PROJECT_DIR, folder)
        self.finished = True

    def _mode_menu(self):
        """Redrawn is offered where its pictures are (the redrawn/ folder)."""
        from .remaster import REDRAWN_DIR, have_patches
        modes = [("Classic", "classic"), ("Enhanced (default)", "enhanced")]
        if have_patches(REDRAWN_DIR):
            modes.append(("Redrawn", "redrawn"))
        self._choice("Mode", modes, "graphics")

    def next_look(self, now):
        """Ctrl+G: the next graphics mode (Classic, Enhanced, Redrawn where its pictures are),
        kept as the setting, with its name in the corner for a moment."""
        from .remaster import REDRAWN_DIR, have_patches
        looks = [g for g in GRAPHICS if g != "redrawn" or have_patches(REDRAWN_DIR)]
        before = self.scale()
        look = looks[(looks.index(self.options["graphics"]) + 1) % len(looks)]
        self.options["graphics"] = look
        save_options(self.options)
        if self.scale() != before:                    # Automatic: Classic is smaller
            self.options_changed = True
        if self.menu and self.menu[0] == "Graphics":  # open: it shows the new value
            self._graphics_menu()
        elif self.menu and self.menu[0] == "Mode":
            self._mode_menu()
        self.look_note = ("Graphics: " + look.capitalize(), now + LOOK_NOTE_MS)

    def _ratio_menu(self):
        """Widescreen: stretched to the screen's shape. Normal: the picture's own, 16:10."""
        self._choice("Ratio", [("Widescreen (default)", "wide"), ("Normal", "normal")],
                     "ratio")

    def wide_window(self):
        """Widescreen in a window: as high as the size chosen, in the screen's shape."""
        w, h = self.screen_size
        high = SCREEN_H * self.scale()
        return max(SCREEN_W, min(round(high * w / h), w - 16)), high

    def _background_menu(self):
        self._choice("Background", [("Black (default)", "black"), ("Textured", "textured")],
                     "background")

    def _resolution_text(self, k):
        return "%d x %d" % (SCREEN_W * k, SCREEN_H * k)

    def _resolution_label(self, k):
        return self._resolution_text(k) if k else "Automatic (%s)" % self._resolution_text(self.scale())

    def scale(self):
        """The picture's whole-number size: the one chosen, if the screen holds it; Automatic (0)
        is the largest the screen holds for Enhanced graphics, whose redrawn pictures and text
        gain from every step, and 960 x 600 for Classic, whose big pixels look best not too big."""
        top = self.max_scale_for(self.options["fullscreen"])
        k = self.options["scale"]
        if not k:
            k = top if enhanced(self.options) else CLASSIC_SCALE
        return max(1, min(k, top))

    def _choice(self, title, options, key):
        """A list of a setting's values [(text, value)]; picking one sets it and goes back up."""
        items = [((IN_USE if self.options[key] == v else "") + text, False,
                  (lambda v=v: self._set_option(key, v))) for text, v in options]
        self.menu = (title, items)

    def _display_menu(self):
        self._choice("Display", [("Windowed", False), ("Full screen", True)], "fullscreen")

    def max_scale_for(self, fullscreen):
        """The largest whole multiple of 320 x 200 the screen holds: all of it in full screen,
        less the title bar and task bar in a window."""
        w, h = self.screen_size
        if not fullscreen:
            w, h = w - 16, h - 100
        return max(1, min(w // SCREEN_W, h // SCREEN_H))

    def _resolution_menu(self):
        """Automatic (the default), then 960 x 600 up to the largest the screen holds (smaller
        ones too when even that does not fit)."""
        top = self.max_scale_for(self.options["fullscreen"])
        low = min(CLASSIC_SCALE, top)
        opts = [(self._resolution_label(0) + " (default)", 0)] + \
            [(self._resolution_text(k), k) for k in range(low, top + 1)]
        self._choice("Resolution", opts, "scale")

    def _set_option(self, key, value):
        self.options[key] = value
        top = self.max_scale_for(self.options["fullscreen"])
        if self.options["scale"]:
            self.options["scale"] = min(self.options["scale"], top)   # a window must fit the screen
        save_options(self.options)
        self.options_changed = True
        if self._menu_stack:
            self._menu_stack.pop()                    # the old Graphics level: shown afresh
        self._graphics_menu()                         # back up, showing the new value

    def _music_on(self):
        if self.jukebox and self.jukebox.available:
            return self.jukebox.playing
        return bool(self.vm.cur_byte(V.SOUND) & 1)

    def _music_text(self):
        if not self._music_on():
            return "Off"
        return {"mt32": "MIDI", "original": "Original"}.get(self.options["music"], "Enhanced")

    def _music_menu(self):
        """Settings > Music: each setting, its name on the left and its value on the right (as
        in Graphics)."""
        self.menu = ("Music", [("Sound\t" + self._music_text(), True, self._sound_menu)])

    def _sound_menu(self):
        """Settings > Music > Sound: the game's AdLib tunes, Enhanced (the port's stereo,
        doubled mix) or Original (the card in mono), its MT-32 tunes to a MIDI device, or none.
        MIDI needs the .M32 files (not in the beta) and a MIDI output on this computer."""
        now = self._music_text()
        midi = bool(self.jukebox and self.jukebox.mt32_available())

        def row(text, mark, value):
            return (IN_USE if now == mark else "") + text, False, lambda: self._set_music(value)
        items = [row("Enhanced (default)", "Enhanced", "enhanced"),
                 row("Original", "Original", "original"),
                 row("MIDI", "MIDI", "mt32") if midi else
                 ("MIDI (not available)", False, self._sound_menu),
                 row("Off", "Off", None)]
        self.menu = ("Sound", items)

    def _set_music(self, device):
        """Pick the music: "enhanced", "original", "mt32", or None for off (cur[0x52] bit 0, as
        the game's own menu does)."""
        if device:
            self.options["music"] = device
            save_options(self.options)
            if self.jukebox:
                self.jukebox.set_device(device)
        c = self.vm.cur + V.SOUND
        self.vm.data[c] = (self.vm.data[c] & 0xFE) | int(device is not None)   # bit 0: music
        self.music(self.vm.data[c])
        if self._menu_stack:
            self._menu_stack.pop()                    # the old Music level: shown afresh
        self._music_menu()

    def _leave(self, code):
        """Restart the chapter (254) or the game (252), as the script's menu does (@0x002b)."""
        self.menu, self._menu_stack = None, []
        self.vm.data[self.vm.cur + V.NEXT_CHAPTER] = code
        self._next_chapter()

    def hint(self):
        """The port's own hint for the game as it stands (kgb/hints.py), as red narration: the
        same hint asked again says more."""
        from .hints import Hints
        if getattr(self, "hints", None) is None or self.hints.chapter != self.chapter:
            self.hints = Hints(self)
        self.menu, self._menu_stack = None, []
        logged = len(self._new_lines)
        self._piece(self.hints.ask(), False, 0)
        del self._new_lines[logged:]                  # a hint is not part of the story (rewind)

    def _quit(self):
        self.menu, self._menu_stack = None, []
        self.finished = True

    def scroll(self, steps):
        """The mouse wheel: scroll the menu or the box of found items (down for steps > 0);
        while rewinding, step through the moments (down = later)."""
        if self.rewind is not None and not self.menu:
            self.rewind_step(1 if steps > 0 else -1)
        elif self.saves_view:
            self.saves_view["scroll"] = max(0, self.saves_view["scroll"] + steps)
            self.saves_rows()                         # clamps it
        elif self.found_box():
            f = self.found
            f["scroll"] = max(0, min(f["scroll"] + 4 * steps, max(0, (len(f["items"]) - 5) // 4 * 4)))
        elif self.choice_box():
            self.choice_scroll = max(0, self.choice_scroll + steps)
            self.choice_box()                         # clamps it to the last full page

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

    def _commands(self, text):
        """Fill the phrase's command tokens (KGBPRG 0x3f6e): a constant (0xc000 + n) or a word
        field of a table (room[0].name, as "Backtrack to <the room>") prints the phrase it holds
        (low 12 bits); 0x10ad..0x10b0 print slot k's saved description (DS 0x3d68 + 128 k);
        any other ref prints that variable as a number (0x10a1 + k is cur[0x49 + k], the slot's
        rating)."""
        def phrase(n):
            n &= 0xFFF
            return " " + self.text.get(n) if n and self.text.get(n) else ""

        def fill(m):
            ref = int(m.group(1), 16)
            if ref & 0xE000 == 0xC000:
                return phrase(ref)
            if 0x10AD <= ref <= 0x10B0:
                d = self.save_info.get(ref - 0x10AD + 1, {}).get("desc", "")
                return " " + d if d else ""
            try:
                if ref & 0xE000 and (ref >> 8) & 0x18 == 0x18:
                    return phrase(self.vm.get(ref))
                return " %d" % self.vm.get(ref)
            except Exception:
                return ""
        return _COMMAND.sub(fill, text)

    def _entry_text(self, entry):
        return self._choice_text(int.from_bytes(self.vm.data[entry + 2:entry + 4], "little"))

    def _choice_text(self, offset):
        saved = self.subject
        who = self.talk_with or self.vm.talking
        if who:                                       # <1ffe> = the conversation partner (@0x30d2)
            self.subject = (V.CHR, who)
        try:
            return self._fill(self._commands(self.text.at(offset, inline=True))).strip()
        except Exception:
            return "?"
        finally:
            self.subject = saved

    LOAD_CHOICES = range(66, 70)          # the script's load slots 1-4 (choice66: cur[0x4d] = n)

    def _loads_saves(self, entry):
        """The script's "Load game..." entry: the one whose sub-entries are the load slots."""
        try:
            slots = {self.vm._entry(n) for n in self.LOAD_CHOICES}
            return any(e in slots for e, _, _, _ in self.vm.choices(entry))
        except Exception:
            return False

    def choose(self, entry, has_children):
        if self.menu:
            shown = self.menu
            _, kids, action = shown[1][entry]
            self.menu = None
            action()
            if self.menu is None:
                self._menu_stack = []                 # done: the whole menu closes
            elif kids:
                self._menu_stack.append(shown)        # a level down; back comes up here
            self.choice_scroll = 0 if kids else self.choice_scroll
            return
        if has_children:
            if self._loads_saves(entry):              # the script's "Load game..." (after a
                self._open_saves("load")              # death too): the port's own saves screen
                return
            self.menu_parent = entry
            self.choice_scroll = 0
            return
        # The reply chosen is not shown again (as in the original): only the answer follows.
        self.choice_scroll = 0
        room, here, asked = self.vm.room, self._present(), self.talk_with
        heading, meets = self.menu_parent, self.vm.talking
        if not self._belussov_relents(entry):
            self.vm.choose(entry)
        self._voice_returns()
        self._settle()
        # The port's own: the script ends the talk with the injected Chapkin after each answer.
        # Ask on at once, so that his portrait stays until you leave (or he can't, or someone comes).
        if asked == CHAPKIN and self._injected() and not self.vm.choices() and \
                (self.vm.room, self._present()) == (room, here):
            self.do(V.TALK, V.CHR, CHAPKIN)
        # So too Greenberg in chapter 4: his questions stay until you leave them or run out.
        if self.chapter == 4 and GREENBERG in (asked, meets) and not self.vm.choices() and \
                (self.vm.room, self._present()) == (room, here) and self.vm.talk_menu(GREENBERG) and \
                self.vm.choices():
            self.talk_with = GREENBERG
            headings = [e for e, _, _, kids in self.vm.choices() if kids]
            if heading in headings or len(headings) == 1:
                self.menu_parent = heading if heading in headings else headings[0]

    # ---- layout of the overlays, in 320x200 coordinates ----
    def hiding(self):
        """The link the player is hidden behind or in (cur[0x40], set @0x464b, cleared as a
        conversation starts or by the script), if it belongs to the room they are in; else 0."""
        link = self.vm.cur_byte(HIDING_LINK)
        if not link or link >= self.state.link_count():
            return 0
        return link if self.vm.room in self.state.link_ends(link) else 0

    def hiding_spot(self, w, h):
        """Where a w x h sign goes over the hiding place: centred on its zone, kept in the
        view; None when not hidden or the place has no zone here."""
        z = self._door_zone(self.vm.room, self.hiding())
        if z is None:
            return None
        x = (z.x1 + z.x2) // 2 - w // 2
        y = (z.y1 + z.y2) // 2 - h // 2
        return max(0, min(SCREEN_W - w, x)), max(0, min(VIEW_H - h, y))

    def portrait_file(self, who):
        """The character's portrait file, if they have one (character byte +6, low 7 bits =
        1-based index in the chapter's list)."""
        n = self.vm.field(1, who, 6) if who > 0 else 0
        names = PORTRAITS.get(self.chapter, ())
        return names[(n & 0x7F) - 1] if 1 <= (n & 0x7F) <= len(names) else None

    def line_portrait(self, m):
        """The portrait a line is shown with: decided when it was said (the original decides as
        the line comes up, in the middle of the script, which may change the speaker's byte +6
        further on: Savinkov's bit 7 is set only when he catches you, @0x2878)."""
        if hasattr(m, "portrait"):
            return m.portrait
        who = getattr(m, "speaker", 0)
        return self.portrait_of(who) if who > 0 else None

    def portrait_of(self, who, scene=None):
        """The speaker's portrait file (@0x62e5) if it is shown now: the speaker is here and
        nobody else visible is, or byte +6 has bit 7."""
        if who <= 0:
            return None
        n = self.vm.field(1, who, 6)
        names = PORTRAITS.get(self.chapter, ())
        if not 1 <= (n & 0x7F) <= len(names):
            return None
        here = (scene or self.view_scene())[1]
        if who not in here:
            return None
        others = [c for c in here if c != who and not self.vm.field(1, c, 1) & 0xF0]
        name = names[(n & 0x7F) - 1]
        # The port's own: Verto always has the twins, Rita or the American beside him, so that
        # the original never showed the portrait it has of him. (Classic graphics: as it was.)
        if others and not n & 0x80 and not (name == "VERT" and enhanced(self.options)):
            return None
        return name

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
        return self.screen_for((room, {}), self.scene_dark(self.view_scene())), (x, y, 80, 38)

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

    def on_black(self):
        """After the closing credits: only the menu shows, on black, not the room it was won in."""
        return bool(self.won and not self.messages and self.rewind is None and self.choice_box())

    def choice_box(self):
        """(x, y, w, h, header, [(entry, lines, kids, rect)]) or None: the beige reply panel, laid
        out like @0x2740: each reply is its text width + 12 (at most 284; a longer one wraps
        inside one taller bar), the panel is the widest + 30, centred; 11-pixel text rows, 3 to
        5 shown, centred on y 128; more replies scroll with the arrows in the right-hand column.
        A wrapped reply's `line` holds its lines joined by newlines."""
        if self.messages:
            return None
        header, items = self.choice_list()
        if not items and not (self.menu and header):
            return None
        entries = []                                  # (entry, [lines], kids)
        # The port's menus: the title in a bar of its own above the rows (not a row: nothing to
        # click), more rows and a wider panel than the script's reply panel.
        widest = max(self.small_width(header) + 24, MENU_MIN_W) if header else 0
        for e, text, kids in items:
            if "\t" in text:                          # a setting: name and value, apart
                key, value = text.split("\t", 1)
                w = self.small_width(key) + self.small_width(value) + 36 + (8 if kids else 0)
                widest = max(widest, min(w, CHOICE_MAX_W))
                entries.append((e, [text], kids))
                continue
            w = self.small_width(text) + 12 + (8 if kids else 0)
            lines = [text] if w <= CHOICE_MAX_W else self._wrap_small(text, CHOICE_MAX_W - 12 - (8 if kids else 0))
            widest = max(widest, min(w, CHOICE_MAX_W))
            entries.append((e, lines, kids))
        total = sum(len(lines) for _, lines, _ in entries)
        shown = max(3, min(MENU_ROWS_MAX if header else CHOICE_ROWS_MAX, total))
        # The last scroll position that still fills the panel, then the replies that fit.
        last, used = len(entries), 0
        while last > 0 and used + len(entries[last - 1][1]) <= shown:
            last -= 1
            used += len(entries[last][1])
        self.choice_scroll = max(0, min(getattr(self, "choice_scroll", 0), last))
        w = widest + 30
        x = (SCREEN_W - w) // 2
        h = shown * CHOICE_ROW_H
        y = (SCREEN_H // 2 if self.won else 128) - h // 2
        if self.options.get("graphics") != "classic":  # the original's five rows reach into the strip with
            # the line of text under the view: they stay above it (at the size they are drawn)
            y -= max(0, math.ceil(y + h / 2 + h / 2 * min(1, self.menu_ratio) - VIEW_H))
        if header:                                    # the menu and its title bar, in the view
            y = max(MENU_HEADER_H + 4, (VIEW_H - h + MENU_HEADER_H) // 2)
        out, row, k = [], 0, self.choice_scroll
        while k < len(entries):
            e, lines, kids = entries[k]
            n = len(lines)
            if row + n > shown and row:
                break
            rect = (x + CHOICE_ARROW_W, y + row * CHOICE_ROW_H, w - 2 * CHOICE_ARROW_W - 1, n * CHOICE_ROW_H)
            out.append((e, "\n".join(lines), kids, rect))
            row += n
            k += 1
        self._choice_more = (self.choice_scroll > 0, k < len(entries))
        return x, y, w, h, header, out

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
        """The left column: (rect, True when it leads back to the parent menu); at the top level
        the square that closes the panel, or None while a reply must be picked (@0x2ae3)."""
        box = self.choice_box()
        if not box:
            return None
        if self.menu_parent is None and not self.menu and self.vm.must_answer():
            return None
        x, y, w, h = box[:4]
        sub = self.menu_parent is not None or bool(self.menu and self._menu_stack)
        return (x + 1, y + 1, CHOICE_ARROW_W - 2, h - 2), sub

    def pointer(self, mouse):
        """(bank, frame, colour shift, centred) of the mouse pointer (sub_571e)."""
        if self.found_box():
            mouse = self.found_point(*mouse)
            if any(r and r[0] <= mouse[0] <= r[2] and r[1] <= mouse[1] <= r[3]
                   for r in self.found_buttons().values()):
                return self.cursors, CURSOR_ARROW, 0, False   # the port's own: over a button,
                                                              # the arrow, not "TAKE"
            return self.cursors, V.TAKE, 0, True      # state 3: the word of [0x28e] = 9 everywhere
        if mouse[1] >= VIEW_H or self.saves_view or self.choice_box() or self.menu or \
                self.rewind is not None:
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
            verb, shift = self.verb_mode or 0, NO_TARGET_SHIFT
        else:
            verb, shift = self.default_verb(t), 0
            if not 0 <= verb <= 10:
                verb = self.verb_mode or 0
        if not self.messages and not self.mode and \
                self.found_items(*(t or (V.ROOM, self.room.number))):
            # Something here holds items (0x57e1): the word blinks between its own colours and
            # the dim ones of "nothing here".
            shift = 0 if int(time.monotonic() * 1000 / BLINK_MS) & 1 else NO_TARGET_SHIFT
        return self.cursors, verb, shift, True

    def cursor_word(self, mouse):
        """The verb's word beside the cursor ('TALK', 'INSPECT')."""
        if self.messages or self.choice_box():
            return ""
        t = self.target_at(*mouse)
        if t is None:
            return ""
        s = self.verb_text(self.default_verb(t), *t).split()
        return s[0].rstrip(".").upper() if s else ""

    menu_ratio = 1       # the menus', replies' and square's size against the picture's (Display.compose sets it)

    menu_fixed = None    # on a phone, where it is bigger: the point it grows about (Display sets it)

    def menu_centre(self):
        """The middle of the menu or reply panel being shown, title bar and all; None if none."""
        box = self.choice_box()
        if not box:
            return None
        if self.menu_fixed:
            return self.menu_fixed
        x, y, w, h, header = box[:5]
        return x + w / 2, y + (h - (MENU_HEADER_H if header else 0)) / 2

    def menu_point(self, mx, my):
        """Where the mouse is in the layout of a menu, replies or list of saves drawn smaller than the picture (about its
        middle); elsewhere the same point."""
        if self.saves_view and self.menu_ratio != 1:  # the list, about the screen's middle
            return (math.floor(SCREEN_W / 2 + (mx + 0.5 - SCREEN_W / 2) / self.menu_ratio),
                    math.floor(self.saves_height() / 2 + (my + 0.5 - SCREEN_H / 2) / self.menu_ratio))
        centre = self.menu_centre() if self.menu_ratio != 1 else None
        if not centre:
            return mx, my
        cx, cy = centre
        return (math.floor(cx + (mx + 0.5 - cx) / self.menu_ratio),
                math.floor(cy + (my + 0.5 - cy) / self.menu_ratio))

    def choice_at(self, mx, my):
        box = self.choice_box()
        if box:
            for e, t, kids, (x, y, w, h) in box[5]:
                if e is not None and x <= mx < x + w and y <= my < y + h:
                    return e, kids
        return None

    def talking_to(self):
        """The conversation partner while their replies are offered, else None."""
        if self.messages or not self.vm.choices():
            return None
        return self.talk_with or self.vm.talking or None

    def _dismiss(self):
        """Click a message away; on a phone a long one may go on in another box first."""
        msg = self.messages[0]
        if msg.part + 1 < msg.parts:
            msg.part += 1
            return
        self.messages.pop(0)

    def status(self, mouse):
        """What a left click would do, like the game's status line: 'Inspect the port.'
        ('Talk to the young woman.' while the replies are shown)."""
        if self.rewind is not None:
            return self.rewind_status(mouse)
        if self.found_box():
            hit = self.found_at(*self.found_point(*mouse)) if mouse else None   # 0x2c0f: "Take the …"
            return self._take_text(hit[0]) if hit else ""
        if self.choice_box() and self.talking_to() and not self.menu:
            return self.verb_text(V.TALK, V.CHR, self.talking_to())
        if ANDROID:
            if self.square and self.square_item:
                return self._spot_name((V.ITEM, self.square_item))
            if self.choice_box() and not self.messages:
                return ""
            if self.bar:
                return self._spot_name(self.bar["target"])
            if not self.point_out or self.messages:
                return self._done()
        if not mouse or self.messages or self.choice_box():
            return ""
        t = self.target_at(*mouse)
        if t is None:
            return self.verb_text(V.POCKET) if self.held else ""
        return self.verb_text(self.default_verb(t), *t)

    # ---- input ----
    def click(self, x, y):
        self._click_x = x
        if self.skip_effects():
            return True
        if self.stop_waiting():
            return True
        if self.saves_view:
            return self.saves_click(*self.menu_point(x, y))
        if self.rewind is not None and not self.menu:
            return self.rewind_click(x, y)
        if self.square:
            return self.square_click(*self.square_point(x, y))
        if self.messages:
            self._dismiss()
            self._next_chapter()
            return True
        if self.found_box():
            return self.found_click(*self.found_point(x, y))
        if self.bar and self.in_the_open() and self.bar_click(x, y):
            return True
        self.bar = None
        self.revealed, eye = None, self.eye_button()
        if eye and eye[0] <= x < eye[2] and eye[1] <= y < eye[3]:
            self.tap_eye()
            return True
        blank = self.on_black()
        x, y = self.menu_point(x, y)
        back = self.choice_back()
        if back:
            r = back[0]
            if r[0] <= x < r[0] + r[2] and r[1] <= y < r[1] + r[3]:
                self.back()               # the arrow: up a level; the square: close (@0x2adb)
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
        if self.menu:                 # a click outside the engine's menu closes it, all levels
            box = self.choice_box()
            if box and box[4] and box[0] <= x < box[0] + box[2] and \
                    box[1] - MENU_HEADER_H <= y < box[1] + box[3]:
                return True           # on its title bar or between rows: nothing
            self.menu, self._menu_stack = None, []
            return True
        if blank:                     # nothing else is there to be clicked
            return True
        box = self.choice_box()
        if box:
            # While a reply panel is up the main loop sends clicks only to it (@0x0116: with
            # game_state set, neither the room nor the panel buttons answer). The port's own:
            # a click outside the panel ends a talk that may be left, as the square does.
            x1, y1, w, h = box[:4]
            top = y1 - (MENU_HEADER_H if box[4] else 0)
            outside = not (x1 <= x < x1 + w and top <= y < y1 + h)
            if outside and self.vm.choices() and not self.vm.must_answer():
                self.stop_talking()
            return True
        def inside(r):
            return r[0] <= x < r[2] and r[1] <= y < r[3]
        if inside(HOURGLASS):
            self.mode = None
            self.pass_time(run=self.run_clock)
            return True
        r = REWIND_BUTTON
        if r[0] <= x <= r[2] and r[1] <= y <= r[3]:
            self.start_rewind()
            return True
        if inside(SETTINGS_BUTTON):
            self.mode = None
            self.choice_scroll = 0
            self.settings_menu()          # the port's menu (the original: SETTINGS_VERB on the room)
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
        if ANDROID and self.mode == "inventory" and not self.held and t and t[0] == V.ITEM:
            self.item_square(t[1])
            return True
        if t is not None:
            if not (ANDROID and self.open_bar(t, x, y)):
                self.do(self.default_verb(t), *t)
            return True
        if self.mode == "inventory" and self.held and y < VIEW_H:
            self.pocket()                             # "Put the rubles back in your pocket."
            return True
        return False

    def right_click(self, x, y):
        """Open the verb square around the mouse (closing it if open); while text or a menu
        is up, the same as back()."""
        if self.rewind is not None:
            return self.back()
        self.bar = None
        if self.square:
            self.square = None
            return True
        if self.saves_view or self.messages or self.menu or self.found or self.choice_box() \
                or y >= VIEW_H:
            return self.back()
        t = self.target_at(x, y) if ANDROID and self.mode == "inventory" and not self.held else None
        if t and t[0] == V.ITEM:
            return self.item_square(t[1])
        f = self.cursors[self.square_frame()]
        self.square_item, self.square_lit, t = None, (), self.target_at(x, y)
        if t and t[0] in (V.CHR, V.LINK) and not self.mode and not self.held and not self.vm.carrying \
                and self.options["graphics"] != "classic":
            self.square_lit = tuple(v for v in self.useful_verbs(t) if v < SMART)
        self.square = (max(0, min(SCREEN_W - f.w, x - f.w // 2)),
                       max(0, min(SCREEN_H - f.h, y - f.h // 2)))
        return True

    def item_square(self, item):
        """The port's own, for a finger: the small square just above an item of the inventory. Its
        buttons do it to that item at once, with no verb to carry over to it first."""
        x1, y1, x2, _ = next(r for t, r in self.inventory_spots() if t == (V.ITEM, item))
        f = self.cursors[SMALL_SQUARE_FRAME]
        more = 0.2                                    # it is drawn bigger about its middle, by up to a third
        self.square_item = item
        self.square = (round(max(f.w * more, min(SCREEN_W - f.w * (1 + more), (x1 + x2 - f.w) / 2))),
                       round(max(f.h * more, y1 - f.h * (1 + more))))
        return True

    def slot_item(self):
        """The port's own, for a finger, which has no pointer to show it: (OB frame, x, y) of the
        item in hand, on top of the middle slot's own picture until it is used or put away."""
        f = self.ob(self.vm.get((0x7E << 8) | self.held)) if ANDROID and self.held and self.rewind is None else None
        x1, y1, x2, y2 = SLOT
        return f and (f, (x2 - x1 - f.w) // 2, (y2 - y1 - f.h) // 2)

    def button_at(self, x, y):
        """The panel button under the pointer (its outline rectangle), or None."""
        if self.rewind is not None:
            if self.menu:
                return None
            buttons = [REWIND_BACK, REWIND_FORWARD]
            if self.rewind_continues():
                buttons.append(CONTINUE_BUTTON)
            return next((r for r in buttons if r[0] <= x <= r[2] and r[1] <= y <= r[3]), None)
        if self.messages or self.square or self.menu or self.found or self.saves_view or \
                self.choice_box():
            return None               # nothing but the panel answers while it is up (recording)
        return next((r for r in BUTTON_OUTLINES if r[0] <= x <= r[2] and r[1] <= y <= r[3]), None)

    def square_centre(self):
        f = self.cursors[self.square_frame()]
        return self.square[0] + f.w / 2, self.square[1] + f.h / 2

    def square_point(self, mx, my):
        """Where the mouse is in the layout of the square, drawn smaller about its middle at the
        big resolutions (as menu_point)."""
        if not self.square or self.menu_ratio == 1:
            return mx, my
        cx, cy = self.square_centre()
        return (math.floor(cx + (mx + 0.5 - cx) / self.menu_ratio),
                math.floor(cy + (my + 0.5 - cy) / self.menu_ratio))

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
        (sx, sy), item = self.square, self.square_item
        self.square = self.square_item = None
        small = self.mode == "inventory"
        buttons = SMALL_SQUARE_BUTTONS if small else SQUARE_BUTTONS
        for k, (x1, x2, y1, y2) in enumerate(buttons):
            verb = SMALL_SQUARE_VERBS[k] if small else k
            if sx + x1 <= x <= sx + x2 and sy + y1 <= y <= sy + y2:
                if item:
                    self.verb_mode = None
                    self.do(verb, V.ITEM, item)
                    return True
                self.verb_mode = None if verb == SMART else verb
                self.held = None
                if verb == SMART and self.vm.carrying:   # the port's own: done with the body, it
                    self.do(V.LEAVE_BODY, V.ROOM, self.room.number)   # stays where it is
                return True
        return True

    def back(self):
        """Esc: dismiss a message, close a menu, put the item in hand away. False if nothing to do."""
        if self.saves_view:           # the list of saved games: back to the settings menu
            self.saves_view = None
            self.settings_menu()
            return True
        if self.bar:
            self.bar = None
            return True
        if self.square and ANDROID:   # (the phone's back button)
            self.square = None
            return True
        if self.messages:
            self._dismiss()
            return True
        if self.found:                # right click / Esc closes the box (0x0d26 -> 0x0d35)
            self.found = None
            return True
        if self.menu:
            self.menu = self._menu_stack.pop() if self._menu_stack else None   # up a level
            self.choice_scroll = 0
            return True
        if self.rewind is not None:
            self.end_rewind()
            return True
        if self.menu_parent is not None:
            self.menu_parent = None
            return True
        if self.vm.choices():
            # Right click / the square close the replies (@0x0d5a), unless one must be picked
            # (flag 0x10, sub_26d0): Vovlov waiting for the codename.
            if not self.vm.must_answer():
                self.stop_talking()
            return True
        if self.talk_with:
            self.stop_talking()
            return True
        if self.held:
            self.pocket()
            return True
        if self.vm.carrying:          # the port's own: put the body down where you stand
            self.do(V.LEAVE_BODY, V.ROOM, self.room.number)
            return True
        return False

    # ---- drawing (8-bit buffer -> pygame) ----
    def frame(self):
        """The 320x200 8-bit frame: room, panel, characters (and zone outlines when debugging).
        Text, menus and the cursor go on top in RGB (kgb/display.py)."""
        if self.vm.room == self.room.number:
            self.visited.add(self.room.number)
        m = self.rewind_moment()
        if m:                                         # a moment of the past, the rewind halves
            buf = bytearray(self.screen_for(m.scene, m.dark))
            self._draw_slot(buf, bytes(buf[:SCREEN_W * VIEW_H]))
            if REWIND_FRAME < len(self.cursors):
                self._blit8(buf, self.cursors[REWIND_FRAME], *REWIND_AT)
            return buf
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

    def inventory_pictures(self):
        """[(OB frame, x, y)] the inventory screen draws: Rukov in his outfit, then each item
        (not the one in hand)."""
        out = []
        f = self.ob(self.outfit_frame())
        if f:
            out.append((f,) + FIGURE_AT)
        return out + self.inventory_items()

    items_later = False  # the items are drawn after scaling, smaller (Display._compose)

    def inventory_items(self):
        """[(OB frame, x, y)] of the items on the inventory screen."""
        out = []
        for (kind, n), (x1, y1, x2, y2) in self.inventory_spots():
            if kind == V.ITEM and n != self.held:
                g = self.ob(self.vm.get((0x7E << 8) | n))
                if g:
                    out.append((g, x1, y1))
        return out

    def _draw_inventory(self, buf):
        pics = self.inventory_pictures()
        if self.items_later:
            pics = pics[:len(pics) - len(self.inventory_items())]
        for f, x, y in pics:
            self._blit8(buf, f, x, y, clip_h=VIEW_H)

    def _draw_map(self, buf):
        """The floor plan, showing only the rooms visited (frames, thumbnails, doors)."""
        m = self.map_room()
        if not m:
            return
        _, plan = render_room(self.map_pack, m, palette=self.pal)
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
        item = self.slot_item()
        def put(w, h, px, x0, y0):
            for yy in range(h):
                for xx in range(w):
                    c = px[yy * w + xx]
                    x, y = x0 + xx, y0 + yy
                    if c and x1 <= x < x2 and y1 <= y < y2:
                        buf[y * SCREEN_W + x] = c
        if self.mode:
            put(*self._shrunk(room_view, SCREEN_W, VIEW_H, SCREEN_W), x1, y1)
        else:
            for f, x, y, centred in self.slot_pictures():
                w, h, px = self._shrunk(f.pixels, f.w, f.h, f.stride)
                put(w, h, px, x1 + x - (w // 2 if centred else 0), y1 + y - (h // 2 if centred else 0))
        if item:                                      # on top of it
            f, x, y = item
            px = [f.pixels[b * f.stride + a] for b in range(f.h) for a in range(f.w)]
            if self.mode:                             # a light edge, or it is lost in the small room
                for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    put(f.w, f.h, [c and BEIGE for c in px], x1 + x + dx, y1 + y + dy)
            put(f.w, f.h, px, x1 + x, y1 + y)

    def slot_pictures(self):
        """[(OB frame, x, y, centred)] what the slot shows of Rukov, from its corner (the redrawn
        look draws the same from its own pictures)."""
        f, out = self.ob(self.outfit_frame()), []
        if f:
            out.append((f, 4, 2, False))
        for k, i in enumerate(self.vm.inventory()):
            g = self.ob(self.vm.get((0x7E << 8) | i))
            if g:
                out.append((g, 0x15 + 6 * (k % 7), 0x1A - 4 * (k // 7), True))
        return out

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


class View(list):
    """Where the picture is: [zoom, left, top]. `shown`: the size it is stretched to
    (Ratio > Widescreen), else None."""
    shown = None


def stretch_scale(w, h):
    """The whole zoom a picture stretched to w x h is drawn at first: enough for its height, one
    more if that makes the width come out even. So its height is only ever made smaller, and at
    1920, 2560 and 3840 wide (16:9) its width needs no scaling at all: text stays sharp."""
    k = max(1, (h + SCREEN_H - 1) // SCREEN_H)
    return k + 1 if w == SCREEN_W * (k + 1) else k


def mouse_at(view, pos):
    """The place in the 320 x 200 picture of a point of the window."""
    k, ox, oy = view
    shown = getattr(view, "shown", None)
    if shown:
        x, y = pos[0] * SCREEN_W // shown[0], pos[1] * SCREEN_H // shown[1]
    else:
        x, y = (pos[0] - ox) // k, (pos[1] - oy) // k
    return min(SCREEN_W - 1, max(0, x)), min(SCREEN_H - 1, max(0, y))


def mouse_fine(view, pos):
    """Where in that place's pixel the point is, in pixels of the picture at its zoom."""
    k, ox, oy = view
    shown = getattr(view, "shown", None)
    at = mouse_at(view, pos)
    if shown:
        x, y = pos[0] * SCREEN_W * k // shown[0], pos[1] * SCREEN_H * k // shown[1]
    else:
        x, y = pos[0] - ox, pos[1] - oy
    return min(k - 1, max(0, x - at[0] * k)), min(k - 1, max(0, y - at[1] * k))


def make_backdrop(game, w, h):
    """What fills the screen around the picture in full screen: TAB.SCR's faces (Lenin, Marx,
    Engels in muted blue-green, above the panel; every release has it), scaled to cover the
    screen and darkened. Black if the picture cannot be read."""
    import pygame
    surf = pygame.Surface((w, h))
    surf.fill((0, 0, 0))
    try:
        pix, pal = game.load_background("TAB")
    except Exception:
        return surf
    img = pygame.image.frombuffer(bytes(c for p in pix[:SCREEN_W * VIEW_H] for c in pal[p]),
                                  (SCREEN_W, VIEW_H), "RGB")
    z = max(w / SCREEN_W, h / VIEW_H)
    big = pygame.transform.smoothscale(img, (int(SCREEN_W * z + 1), int(VIEW_H * z + 1)))
    surf.blit(big, ((w - big.get_width()) // 2, (h - big.get_height()) // 2))
    shade = pygame.Surface((w, h))
    shade.set_alpha(120)
    surf.blit(shade, (0, 0))
    return surf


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


def _events():
    """What happened since the last frame (on a phone: a finger as the mouse, kgb/phone.py)."""
    import pygame
    if ANDROID:
        from .phone import events
        return events()
    return pygame.event.get()


def play_opening(eng, display, window, present_image, ctrl_r=None):
    """Cryo's logo, Virgin's, the KGB title and the credits (kgb/title.py) before chapter 1. A
    click or a key fades the part on screen out quickly and goes on to the next; Esc fades out
    of all of it. False if the window was closed."""
    import pygame
    from .display import letter_px
    from .title import Opening, Sharp, TITLE_TUNE, SKIP_FADE_MS, LANDING_MS, lands, _dim
    k = getattr(display, "hires_k", 0)
    patches = display._patches() if k >= 2 and enhanced(eng.options) and display._remaster_on(eng) else None
    try:
        opening = Opening(eng.game, display, LANDING_MS if lands(patches) else None)
    except Exception:
        return True                                   # a file it cannot read: straight to the game
    picture, making = opening.frame, iter(())
    if k >= 2 and enhanced(eng.options):
        sharp = Sharp(opening, k, letter_px(k), patches)
        picture, making = sharp.frame, sharp.prepare()
        while next(making, False):                    # the logos now, the title while one shows
            pass
    clock = pygame.time.Clock()
    t0 = pygame.time.get_ticks()
    tune = False
    fading = None                                     # (picture, fade start, where to go after)
    while True:
        now = pygame.time.get_ticks()
        t = now - t0
        for ev in _events():
            if ev.type == pygame.QUIT:
                return False
            if ev.type == pygame.KEYDOWN and ev.key == pygame.K_r and ev.mod & pygame.KMOD_CTRL:
                if ctrl_r:                            # start or stop a recording, nothing else
                    ctrl_r()
                continue
            if ev.type in (pygame.MOUSEBUTTONDOWN, pygame.KEYDOWN) and fading is None:
                img = picture(t)
                if img is None:
                    return True
                esc = ev.type == pygame.KEYDOWN and getattr(ev, "key", None) == pygame.K_ESCAPE
                fading = (img.copy(), now, None if esc else opening.next_section(t))
        if fading:
            img, start, to = fading
            left = 1 - (now - start) / SKIP_FADE_MS
            if left > 0:
                present_image(window, _dim(img, left))
                clock.tick(60)
                continue
            fading = None
            if to is None:
                return True
            t0 = now - to
            t = to
        if not tune and t >= opening.music_at and eng.jukebox:
            eng.jukebox.start(TITLE_TUNE)             # sub_1f32: the first tune of the table
            tune = True
        img = picture(t)
        if img is None:
            return True
        took = pygame.time.get_ticks() - now
        kind, start, length = opening.part(t)[:3]
        # It had to be made first: nothing is skipped. (Not so on a slow phone while the title
        # comes together: a second would last many.)
        if took > (200 if ANDROID and kind == "frame" else 60):
            t0 += took
        if kind == "logo" or kind == "hnm" and start + length - t > 300:
            next(making, None)                        # a still picture: time to make another
        if eng.jukebox:
            eng.jukebox.update()
        present_image(window, img)
        clock.tick(60)


def play_ending(eng, display, window, present_image, last=None, ctrl_r=None):
    """The closing credits (kgb/title.py Ending) once the game is won, with the title's tune. `last`:
    the picture on screen, which goes out to black first. A click or a key goes on to the next
    page, Esc ends them. False if the window was closed."""
    import pygame
    from .display import letter_px
    from .title import Ending, TITLE_TUNE, SKIP_FADE_MS, _dim
    k = getattr(display, "hires_k", 0)
    new = k >= 2 and enhanced(eng.options)
    patches = display._patches() if new and display._remaster_on(eng) else None
    try:
        ending = Ending(eng.game, display, [n for c in sorted(PORTRAITS) for n in PORTRAITS[c]],
                        k if new else 1, letter_px(k) if new else 1, patches)
    except Exception:
        return True                                   # a file it cannot read: on with the game
    if not ending.length:
        return True
    clock = pygame.time.Clock()
    t0 = pygame.time.get_ticks()
    while last is not None and pygame.time.get_ticks() - t0 < GAME_FADE_MS:
        pygame.event.pump()
        present_image(window, _dim(last, 1 - (pygame.time.get_ticks() - t0) / GAME_FADE_MS))
        clock.tick(60)
    if eng.jukebox and eng.jukebox.playing:           # (not if the player has turned it off)
        eng.jukebox.start(TITLE_TUNE)
    t0, fading = pygame.time.get_ticks(), None        # (picture, fade start, where to go after)
    while True:
        now = pygame.time.get_ticks()
        for ev in _events():
            if ev.type == pygame.QUIT:
                return False
            if ev.type == pygame.KEYDOWN and ev.key == pygame.K_r and ev.mod & pygame.KMOD_CTRL:
                if ctrl_r:
                    ctrl_r()
                continue
            if ev.type in (pygame.MOUSEBUTTONDOWN, pygame.KEYDOWN) and fading is None:
                esc = ev.type == pygame.KEYDOWN and getattr(ev, "key", None) == pygame.K_ESCAPE
                fading = (now - t0, now, ending.length if esc else ending.next_page(now - t0))
        if fading:
            t, start, to = fading
            left = 1 - (now - start) / SKIP_FADE_MS
            if left > 0:                              # the page goes; at the end all of it
                img = ending.frame(t, now, 1.0 if to >= ending.length else left)
                if to >= ending.length:
                    img = _dim(img, left)
            else:
                t0, fading = now - to, None
        if not fading:
            if now - t0 >= ending.length:
                return True
            img = ending.frame(now - t0, now)
            t0 += max(0, pygame.time.get_ticks() - now - 30)      # it had to be made: nothing is lost
        if eng.jukebox:
            eng.jukebox.update()
        present_image(window, img)
        clock.tick(60)


def welcome_choice(eng, display, window, present_image, view, ctrl_r=None):
    """The first start (the port's own): before anything else, Graphics (Enhanced or Classic),
    Music (Enhanced, Original or MIDI; each played as it is picked), Warnings and Hints (on or
    off). Start, Return or Esc keeps what is chosen and goes on. False if the window was closed."""
    import pygame
    from .title import TITLE_TUNE
    o = eng.options
    chosen = {k: o[k] for k in ("graphics", "music", "warnings", "hints")}
    box = eng.jukebox
    midi = bool(box and box.mt32_available())
    disabled = set() if midi else {("music", "mt32")}
    if chosen["music"] == "mt32" and not midi:
        chosen["music"] = "enhanced"

    def listen():
        if box:
            box.set_device(chosen["music"])
            box.start(TITLE_TUNE)
    listen()
    clock = pygame.time.Clock()
    mouse = None
    while True:
        for ev in _events():
            if ev.type == pygame.QUIT:
                return False
            if ev.type == pygame.KEYDOWN and ev.key == pygame.K_r and ev.mod & pygame.KMOD_CTRL:
                if ctrl_r:                            # start or stop a recording, nothing else
                    ctrl_r()
                continue
            if ev.type == pygame.MOUSEMOTION:
                mouse, display.pointer_fine = mouse_at(view, ev.pos), mouse_fine(view, ev.pos)
            done = ev.type == pygame.KEYDOWN and ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER,
                                                             pygame.K_SPACE, pygame.K_ESCAPE)
            if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and mouse:
                for (key, value), (x, y, w, h) in display.welcome_layout().items():
                    if x <= mouse[0] < x + w and y <= mouse[1] < y + h and (key, value) not in disabled:
                        if key == "start":
                            done = True
                        elif value == display.WELCOME_TOGGLE:
                            chosen[key] = not chosen[key]
                        elif chosen[key] != value:
                            chosen[key] = value
                            if key == "music":
                                listen()
            if done:
                o.update(chosen, welcomed=True)
                save_options(o)
                if box:
                    box.stop()
                return True
        if box:
            box.update()
        k = view[0]
        display.hires_k = k                           # this screen's text is always sharp
        img = display.welcome_screen(eng, chosen, disabled, mouse)
        present_image(window, img, lambda w: display.draw_hires(w, k, view[1], view[2])
                      if display.hires_k >= 2 else None)
        clock.tick(60)


def beta_notice(eng, display, window, present_image, view, ctrl_r=None, screen=None):
    """The port's own, at each start with the beta: it only holds chapters 1 to 3. A click or
    a key goes on. False if the window was closed."""
    import pygame
    clock = pygame.time.Clock()
    while True:
        for ev in _events():
            if ev.type == pygame.QUIT:
                return False
            if ev.type == pygame.KEYDOWN and ev.key == pygame.K_r and ev.mod & pygame.KMOD_CTRL:
                if ctrl_r:
                    ctrl_r()
                continue
            if ev.type in (pygame.MOUSEBUTTONDOWN, pygame.KEYDOWN):
                return True
        if eng.jukebox:
            eng.jukebox.update()
        k = view[0]
        display.hires_k = k
        img = (screen or display.beta_screen)(eng)
        present_image(window, img, lambda w: display.draw_hires(w, k, view[1], view[2])
                      if display.hires_k >= 2 else None)
        clock.tick(60)


def how_to_play(eng, display, window, present_image, view, ctrl_r=None):
    """The port's own: a page on the controls, at the first start on a phone and from the
    settings. A click or a key goes on. False if the window was closed."""
    return beta_notice(eng, display, window, present_image, view, ctrl_r, display.how_to_screen)


def chapter_cheat(key, c_held, chapters):
    """The debugging shortcut: with C held, a number key starts that chapter from its
    beginning. The chapter, or None (C not held, not a digit, or no such chapter here)."""
    import pygame
    if not c_held:
        return None
    digits = {getattr(pygame, name % n): n for n in range(1, 10) for name in ("K_%d", "K_KP%d")}
    n = digits.get(key)
    return n if n in chapters else None


def run(game_path, chapter=1, room=None, debug=False, screenshot=None, clicks=(), music=True,
        fullscreen=None, title=True, record=False):
    """Open the game as the settings say (settings menu > Graphics: full screen with the picture
    centred on a backdrop, or a window; the picture's size; the background);
    `fullscreen` overrides the first for this run. With `screenshot`, play `clicks` ((x, y),
    ("right", x, y), "wait" or "inventory"), render one frame to that PNG and exit (no window).
    `music`: play the AdLib tunes (kgb/music.py). `record`: record from the very first picture
    (as Ctrl+R; Ctrl+R stops it, and so does quitting)."""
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

    view = View([SCALE, 0, 0])    # whole-number zoom, then the picture's top-left in the window
    backdrop = [None]

    def fit(window):
        """The picture at the chosen size, centred (smaller only if the screen cannot hold it);
        full screen fills the rest with the backdrop. Widescreen: a picture to draw on in the
        window's place, which present_image stretches over all of it. Returns what to draw on."""
        w, h = window.get_size()
        view.shown = None
        if eng.options["ratio"] == "wide":
            backdrop[0], view.shown = None, (w, h)
            view[:] = [stretch_scale(w, h), 0, 0]
            return pygame.Surface((SCREEN_W * view[0], SCREEN_H * view[0])).convert()
        k = max(1, min(eng.scale(), w // SCREEN_W, h // SCREEN_H))
        view[:] = [k, (w - SCREEN_W * k) // 2, (h - SCREEN_H * k) // 2]
        backdrop[0] = None
        if (view[1] or view[2]) and eng.options["background"] == "textured":
            backdrop[0] = make_backdrop(eng.game, w, h)
        return window

    def open_window():
        if ANDROID:
            from .phone import open_screen
            win = open_screen()               # (the settings' size still applies inside it)
            eng.screen_size = win.get_size()
        elif eng.options["fullscreen"]:
            win = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)   # the desktop's resolution
        else:
            k = eng.scale()
            wide = eng.options["ratio"] == "wide"
            win = pygame.display.set_mode(eng.wide_window() if wide else (SCREEN_W * k, SCREEN_H * k))
        return fit(win)

    fade = [None]                 # (start ms, True: in from black / False: out to black)
    rec = [None]                  # the recording running (Ctrl+R; kgb/record.py)
    shown = [None]                # what the picture on the window is made of (picture_key)
    under = [None]                # that picture without its text, once only the text changes
    finishing = []                # recordings stopped, their files still being made

    def present(window, mouse):
        now = None if screenshot else pygame.time.get_ticks()
        k, ox, oy = view
        # Enhanced, k >= 2: some text and the pointer are drawn after scaling (Display.draw_hires)
        display.hires_k = k if enhanced(eng.options) and not screenshot else 0
        display.soft = not screenshot
        img = display.compose(eng, mouse, now)
        display.keep_shown(window, k, ox, oy)
        frame = img                                   # as composed (the redraws compare with it)
        level = 1.0
        if fade[0] and now is not None:
            start, into = fade[0]
            f = min(1.0, (now - start) / GAME_FADE_MS)
            if f >= 1 and into:
                fade[0] = None
            else:
                from .title import _dim
                level = f if into else 1 - f
                img = _dim(img, level)
        # The same picture as before, with the pointer elsewhere: only the pointer is drawn (a
        # whole picture takes about as long as the screen gives a frame: the pointer jerked).
        plain = display.hires_k >= 2 and not rec[0] and not eng.look_note
        key = display.picture_key(frame, window, k, ox, oy, level) if plain else None
        last, shown[0] = shown[0], key
        if key is not None and key == last:
            display.move_pointer(window, k, ox, oy)
            return to_screen(window)
        # Only the text differs (the name of what the pointer is on): the picture under it is kept
        # and laid down again, in place of scaling and putting it together anew.
        words = key is not None and last is not None and key[:-1] == last[:-1]
        if words and under[0] is not None and under[0].get_size() == window.get_size():
            window.blit(under[0], (0, 0))
            display.draw_hires(window, k, ox, oy, level)
            return to_screen(window)
        under[0] = None
        if display.hires_k >= 2:
            img = frame                               # (a fade darkens the whole of it, once)
        def after(w):
            if display.hires_k >= 2:
                display._draw_rooms(w, k, ox, oy)     # a transition playing
                display.draw_remaster(w, frame, k, ox, oy)   # the redrawn pictures
                if words:
                    under[0] = w.copy()
                if level < 1:
                    display._darken(w, level)
                display.draw_hires(w, k, ox, oy, level)
            if eng.look_note and now is not None:
                display.look_note(w, k, ox, oy, eng.look_note[0], eng.look_note[1] - now, bool(rec[0]))
                if now >= eng.look_note[1]:
                    eng.look_note = None
        present_image(window, img, after)

    def present_image(window, img, after=None):
        """A 320 x 200 picture (the game's frame, or the opening's), at the chosen size,
        centred on the background the settings choose (textured or black)."""
        k, ox, oy = view
        if ox or oy:
            if backdrop[0] is not None:
                window.blit(backdrop[0], (0, 0))
            else:
                window.fill((0, 0, 0))
        size = (SCREEN_W * k, SCREEN_H * k)
        if img.get_size() != size and not img.get_flags() & pygame.SRCALPHA:
            pygame.transform.scale(img.convert(window), size, window.subsurface((ox, oy) + size))
        else:
            if img.get_size() != size:
                img = pygame.transform.scale(img, size)
            window.blit(img, (ox, oy))
        if after:
            after(window)
        if rec[0]:
            rec[0].frame(window.subsurface((ox, oy) + size))
            r = max(3, 3 * k)                         # a red dot while recording (not recorded)
            pygame.draw.circle(window, (220, 30, 30), (ox + size[0] - 2 * r, oy + 2 * r), r)
        to_screen(window)

    def to_screen(window):
        if view.shown:
            pygame.transform.smoothscale(window, view.shown, pygame.display.get_surface())
        pygame.display.flip()

    def toggle_recording():
        """Ctrl+R: start recording the picture and the music, or stop and save it."""
        from .record import Recorder, find_ffmpeg
        now = pygame.time.get_ticks()
        if rec[0]:
            finishing.append((rec[0], rec[0].stop()))
            rec[0] = None
            eng.port_notice = ("Recording", "Saving the video...", now + 60000)
            return
        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            eng.port_notice = ("Recording", "Needs ffmpeg in the ffmpeg folder.", now + 4000)
            return
        k = view[0]
        try:
            rec[0] = Recorder(ffmpeg, (SCREEN_W * k, SCREEN_H * k), eng.jukebox)
        except OSError:
            eng.port_notice = ("Recording", "ffmpeg would not start.", now + 4000)
            return
        eng.port_notice = None

    def recordings_done():
        """A notice once a stopped recording's file is made."""
        for item in finishing[:]:
            r, thread = item
            if not thread.is_alive():
                finishing.remove(item)
                text = "Saved: recordings\\" + os.path.basename(r.path) if not r.error else \
                    "Could not save the video."
                eng.port_notice = ("Recording", text, pygame.time.get_ticks() + 5000)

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

    if fullscreen is not None:
        eng.options["fullscreen"] = bool(fullscreen)   # for this run only (not saved)
    try:
        eng.screen_size = tuple(pygame.display.get_desktop_sizes()[0])
    except Exception:
        pass
    if eng.options["scale"]:
        eng.options["scale"] = min(eng.options["scale"], eng.max_scale_for(eng.options["fullscreen"]))
    window = open_window()
    pygame.mouse.set_visible(False)
    eng.run_clock = True                              # waits run on the clock (Engine.tick)
    if music:
        from .music import Music
        eng.jukebox = Music(eng.game, eng.options["music"])
    if record:
        toggle_recording()

    def finish_recordings():
        if rec[0]:                                    # quitting while recording: keep it
            finishing.append((rec[0], rec[0].stop()))
            rec[0] = None
        for _, thread in finishing:
            thread.join()

    if not eng.options["welcomed"]:                  # the first start: graphics and music
        if not welcome_choice(eng, display, window, present_image, view, toggle_recording):
            finish_recordings()
            if eng.jukebox:
                eng.jukebox.close()
            pygame.quit()
            return 0
    if ANDROID and not eng.options["taught"]:         # once, on a phone: the touch controls
        if not how_to_play(eng, display, window, present_image, view, toggle_recording):
            finish_recordings()
            if eng.jukebox:
                eng.jukebox.close()
            pygame.quit()
            return 0
        eng.options["taught"] = True
        save_options(eng.options)
    if eng.game.edition == BETA:                      # every start: what the beta holds
        if not beta_notice(eng, display, window, present_image, view, toggle_recording):
            finish_recordings()
            if eng.jukebox:
                eng.jukebox.close()
            pygame.quit()
            return 0
    if title and eng.chapter == 1 and room is None:
        display.hires_k = view[0] if enhanced(eng.options) else 0
        if not play_opening(eng, display, window, present_image, toggle_recording):
            finish_recordings()
            if eng.jukebox:
                eng.jukebox.close()
            pygame.quit()
            return 0
        fade[0] = (pygame.time.get_ticks(), True)    # the game comes up out of black
    if eng.jukebox:
        eng.jukebox.start("KURSK" if eng.chapter == 1 else None)   # with the game (@0x14a2)
        eng._music_flag()
    clock = pygame.time.Clock()
    mouse = (160, 100)
    running = True
    while running:
        for ev in _events():
            if ev.type == pygame.QUIT:
                running = False
            elif ev.type == pygame.MOUSEMOTION:
                mouse, display.pointer_fine = mouse_at(view, ev.pos), mouse_fine(view, ev.pos)
            elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                eng.click(*(eng.near(*mouse) if ANDROID else mouse))
            elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 3:
                eng.right_click(*mouse)
            elif ev.type == pygame.MOUSEWHEEL:
                eng.scroll(-ev.y)                     # wheel down scrolls a menu down
            elif ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_r and ev.mod & pygame.KMOD_CTRL:
                    toggle_recording()
                elif ev.key == pygame.K_g and ev.mod & pygame.KMOD_CTRL:
                    eng.next_look(pygame.time.get_ticks())
                elif ev.key == pygame.K_ESCAPE:
                    now = pygame.time.get_ticks()
                    if eng.quit_prompt and now < eng.quit_prompt:
                        eng.finished = True           # Esc again: quit
                    elif not eng.back():
                        eng.quit_prompt = now + QUIT_PROMPT_MS   # "Press Esc again to quit."
                    else:
                        eng.quit_prompt = 0
                elif eng.rewind is not None:          # rewinding: the arrows step, others return
                    if ev.key in (pygame.K_LEFT, pygame.K_RIGHT):
                        eng.rewind_step(-1 if ev.key == pygame.K_LEFT else 1)
                    elif ev.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_BACKSPACE):
                        eng.back()
                elif ev.key == pygame.K_BACKSPACE:
                    eng.start_rewind()
                elif ev.key in (pygame.K_SPACE, pygame.K_RETURN):
                    eng.back()
                elif ev.key == pygame.K_w:
                    if not eng.stop_waiting():
                        eng.pass_time(run=True)
                elif ev.key == pygame.K_h and not eng.messages and eng.options["hints"]:
                    eng.hint()
                elif ev.key in (pygame.K_i, pygame.K_TAB):
                    if eng.menu:
                        eng.menu = None
                    elif not eng.messages:
                        eng.mode = None if eng.mode == "inventory" else "inventory"
                elif ev.key == pygame.K_F2:           # (two fingers on a phone)
                    eng.reveal()
                elif ev.key == pygame.K_F1:
                    eng.debug = not eng.debug
                elif ev.key == pygame.K_PAGEUP:
                    eng.goto(eng.room.number + 1)
                elif ev.key == pygame.K_PAGEDOWN:
                    eng.goto(eng.room.number - 1)
                elif (ch := chapter_cheat(ev.key, pygame.key.get_pressed()[pygame.K_c],
                                          eng.game.chapter_numbers())):
                    eng.load_chapter(ch)              # C + 1-4: start that chapter (debugging)
        if ANDROID:
            from .phone import pointing
            eng.point_out = pointing()
        if eng.teach:                                 # settings > How to play
            eng.teach = False
            if not how_to_play(eng, display, window, present_image, view, toggle_recording):
                running = False
                break
        if eng.ending:                                # the game is won (240)
            eng.ending = False
            k, ox, oy = view
            last = window.subsurface((ox, oy, SCREEN_W * k, SCREEN_H * k)).copy()
            if not play_ending(eng, display, window, present_image, last, toggle_recording):
                running = False
                break
            eng.won = True
            display._key = display._fade = None       # (the last speaker's face does not come back)
            fade[0], shown[0] = (pygame.time.get_ticks(), True), None
        if eng.finished:                              # Quit, from the menu or the script (255)
            running = False
            fade[0] = (pygame.time.get_ticks(), False)
            end = fade[0][0] + GAME_FADE_MS
            while pygame.time.get_ticks() < end:      # out to black
                pygame.event.pump()
                present(window, mouse)
                clock.tick(60)
            break
        if eng.options_changed:                       # settings > Graphics
            eng.options_changed = False
            window = open_window()
        pygame.display.set_caption(("[REC]  " if rec[0] else "") + eng.caption(mouse))
        recordings_done()
        if eng.jukebox:
            eng.jukebox.update()
        eng.tick(clock.get_time())                    # a wait running on the clock
        present(window, mouse)
        display.make_ready(eng, mouse, pygame.time.get_ticks())
        clock.tick(60)
    finish_recordings()
    if eng.jukebox:
        eng.jukebox.close()
    pygame.quit()
    if eng.restart_with:                              # settings > Game settings: the other copy
        return run(eng.restart_with, music=music, fullscreen=fullscreen, title=False)
    return 0
