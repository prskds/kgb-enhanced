"""Chapter state from the chapter script file (CHAPnX.SQX): starting room, room names, door links.

The script file holds the chapter's whole mutable state (see docs/FORMATS.md, "Chapter scripts").
Only the parts the engine needs so far are read here; the bytecode itself is not interpreted yet.
"""
import struct

from .cryo import decompress_a

# A door link whose far end is this "room" leaves the location (every location has one street door).
# How the game handles it is not traced yet; travel itself is offered by the script as choices
# (e.g. the chapter 4 taxi), which set cur+0x2d to the destination room. See docs/FORMATS.md.
LEAVE = 254

# Offsets in the current-state record (header word [0x10]).
CUR_ROOM = 0x29
CUR_CLOCK = 0x35            # day, hour, minute


class ChapterState:
    def __init__(self, sqx_bytes):
        self.data = bytearray(decompress_a(sqx_bytes, 2)[0])
        self.header = struct.unpack_from("<16H", self.data)
        self.cur = self.header[8]          # current-state record
        self.rooms = self.header[10]       # 16-byte record per room   (var table 2)
        self.links = self.header[12]       # 16-byte record per link   (var table 4)

    @property
    def start_room(self):
        return self.data[self.cur + CUR_ROOM]

    @property
    def clock(self):
        return tuple(self.data[self.cur + CUR_CLOCK:self.cur + CUR_CLOCK + 3])

    def room_name_phrase(self, room):
        """Phrase number of a room's name (record +6, low 12 bits), as the save routine uses it."""
        return struct.unpack_from("<H", self.data, self.rooms + room * 16 + 6)[0] & 0xFFF

    def link_ends(self, link):
        """The two rooms a door link joins (record +3 and +4). Engine: KGBPRG 0x0681 / 0x47f5."""
        o = self.links + link * 16
        return self.data[o + 3], self.data[o + 4]

    def link_count(self):
        return (self.header[13] - self.header[12]) // 16

    def through(self, link, room):
        """Room reached by taking `link` from `room`, or None if the link does not touch this room
        (the game then ignores the click). Lock conditions are not checked yet."""
        a, b = self.link_ends(link)
        if room == a and b:
            return b
        if room == b and a:
            return a
        return None
