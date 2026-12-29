# File formats (KGB 1992 release)

Reverse-engineered from the data and from `KGBPRG.EXE` (LZEXE 0.91 packed; unpack with `tools/unlzexe.py`,
disassemble as 16-bit x86). Offsets below refer to the *unpacked* image.

## Compression variant A (`.SQX`, `.SCR`, `.WRQ`, ...) - routine @0x619f
`[u16 unknown][b0][b1][b2][n][stream]`. b0..b2 is a permutation of 0,1,2; n is 3..7.
Flag bits are read LSB-first from little-endian 16-bit words. Prefix: `0` -> action b0, `10` -> b1, `11` -> b2.
Actions: 0 = literal byte; 1 = short match (2 flag bits = count-2, next byte = 256-distance);
2 = long match (u16: low n bits = count, high bits = distance; count 0 -> extra count byte, 0 = end).

## Compression variant B (compressed `.ANC` sprite blocks) - routine @0x625d
No header. Flag `1` = literal. `01` = long match (u16: count = low 6 bits of low byte, 0 -> extra byte, 0 = end;
distance from rol(w,2) byte-swapped | 0xFC00). `00` = short match (3 flag bits = count-2, byte = 256-distance).

## `.SCR` images and `TAB.SQX`
Variant A, 64000 bytes = 320x200 8-bit. `.SCR` has a second variant-A block after the image: a 768-byte
VGA palette with 6-bit components. `TAB.SQX` is the UI panel and uses `TAB.PAL` (raw 768 bytes, 6-bit).

## `.ANC` sprite banks
`u16` offset table (first value = table size in bytes). Block: `u16` header + `u16` height + pixels, rows padded
to an even width. Header bits 0-8 = width (9 bits: Conspiracy's POLTIT title "CONSPIRACY" is 318 wide),
bits 10-11 set = variant B. Bit 9 has an unknown meaning. Palette `TAB.PAL`,
index 0 transparent. `POLB`/`POLS`/`POLH`/`POLTIT` are bitmap fonts (POLB: 96 glyphs from ASCII 0x20).

## Dialogue: `CHAPnX.WRQ` + `CHAPnX.PHZ` (X = A English, F French)
WRQ = variant A; 16 x u16 page offsets, then words (7-bit chars, last char has bit 7 set), page 0 = most frequent.
Word ref = `page<<8 | index` (12 bits; page 0 only for the 6-bit form).
PHZ = u16 table of 4000 phrase offsets + bit-packed phrases (routine @0x3e6e), bits MSB-first from bytes:
start: `1` word12 / `01` punct / `00` word6. After a word: same (a space is emitted before the next word).
word = 1 capitalise bit + N-bit ref; ref 0xff9 = command (+16 bits, meaning unknown); >= 0xffa = runtime placeholder.
punct = 4-bit code into ` .!,#:?-\s;^` (`#` ellipsis, `\` 's, `^` newline); >= 12 ends the phrase.
**Conspiracy** (decoder @0x53d8 in unpacked `CSPPRG.EXE`) changes this: the WRQ header has 23 page offsets
(first page at 0x2e, pages 0-22), word refs are **13 / 7 bits** (page = bits 8-12), and the prefixes swap:
`1` = 7-bit word, `00` = 13-bit word (`01` = punctuation as before). Command = 0x1ff9, placeholders >= 0x1ffa.
Punctuation code 9 is `&` instead of `s`. Dictionary words may embed an earlier word: a byte `b < 0x20`
means "continue with the word that starts after the (b+1)-th word end before this byte, then resume".
`kgb/text.py` picks the variant from the WRQ header. German (`D`) chapters 3-4 still fail to decode, which is
unexplained: the bit consumption is the same for all languages, so it is probably the German-only special
characters 0xab/0xbd. Language 4 also remaps some font characters.
French accents are font code points: `{`é `}`è `[`à `` ` ``û `|`ê `~`î `_`ù `]`â `@`ï.

## Sprite frame header (in `.ANC` and `.PAC` banks)
`u16 hdr, u16 height`, then pixels. `hdr & 0x1ff` = width (rows padded to even), `hdr & 0x0c00` = compressed
(variant B). Bits 12-15 are filled in at draw time with the part's colour offset (see below).

## `.PAC` packs (`CHAPn.PAC` rooms, `MAPn.PAC` maps) - loader @0x195e
`u16 N`, `u16 size[N+2]`, blocks back to back (sizes add up exactly on all six files).
- **block 0** (raw): zone lists. u16 offset table (first entry = table size) indexed by room number;
  each list = 6-byte records `x1/2, x2/2, y1, y2, u16 action`. `0xff00|n` = a door on **link n**, not a room:
  the chapter script's link table (`[0x18]`, 16 bytes per link, var refs `0x93nn` / `0x94nn`) gives the two rooms
  at +3 and +4; clicking goes to the other end, and the click is ignored if the current room is neither end
  (KGBPRG 0x0681; 799 of 812 door zones in all chapters match). Lock conditions (vars `0x10a0`, `0x42rr`,
  `0x95nn`) are not handled yet. A room's starting room and name: see "Chapter scripts".
A link end of **254** marks a street door that leaves the location (every location has one). Going through it
runs the script's door action (section 4, verb 2), which for each street door offers the destination choices
("You go to… the park / Department 7 / Hotel Gostinitsa / …", plus places the story has revealed: Gorki street
when `flag[1053]`, Progress of Mankind Street when `room[14].bit0`, Great Patriotic War street when
`flag[1110]`). A destination's handler sets `cur+0x67`, then L52a5 writes it to `cur+0x2d`, which moves the
player, and adds the travel time. Outside the KGB building after 9:15 the list also offers "You hail a cab."
(choice 167), whose sub-choices are "follow Agabekov's car." / "drive round the block a few times." (+5 min) /
"go to the V.I. Lenin Museum of Socialist Accomplishment." (+45 min, then the hotel).
  `0x00nn` = the room itself (usually the last zone, covering the view: "Inspect quay 19."). Any other value
  is a place where **character `action >> 10` stands with sprite `action & 0x3ff`** (bank << 7 | frame, the low
  10 bits of a layout part's sprite word). It counts only while that character is in the room: the zone
  matching its current sprite, else its first zone (@0x47e0). E.g. `0x0b18` = character 2 with sprite 0x318.
  Not every link is a door: quay 19's links 110-112 are the port, the guard cabin and the water (type 0).
- **block 1** (variant A): room layouts, drawn by @0x69e0. Byte 0 = room count, u16 offsets at `0x100 + 2*room`.
  Room: `u8 count` (bit 7 = no clip rect), 3 unknown bytes, clip `x1/2, y1, x2/2, y2` (normally 0,0,320,149),
  then `count` 6-byte parts:
  `u8 x/2` (>= 0xc0 negative), `u8 y` (>= 0xd0 negative),
  `u16 sprite` = frame (bits 0-6), bank (7-9), hidden (11), colour offset x16 added to every pixel (12-15),
  `u16 attr` = rows-1 (0-2), columns-1 (3-5), shade s (6-7: 0 = drawn; 1..3 = a shadow, each opaque pixel darkens the screen pixel under it to (8 - s)/8 through a table KGBMCGA @0x13d2 builds from the palette), double rows with alternating v-flip (8),
  double columns with alternating h-flip (9), shrink s (10-13: the frame is drawn at (16 - s)/16 size, @0x6bbd), v-flip (14), h-flip (15).
  Tiles repeat by the sprite's width/height.
- **blocks 2..**: sprite banks, `.ANC` layout, up to 128 frames. CHAP packs have 8, MAP packs 4.

Current chapter is DS:0x27e. Segment tables: CHAP pack -> DS:0x514 (zones), 0x516 (layout), 0x518.. (banks);
MAP pack -> DS:0x530...

## Engine layout (`KGBPRG.EXE` unpacked)
Code 0x0000-0x704f (CS = 0), data segment at 0x7050 (DS = 0x705). Entry calls `init_system` @0x1230,
then `main_loop` @0x0005 dispatches on DS:0x396 through the table at DS:0x382.
All file names are plain strings at DS:0x5ef-0x87a.
Drivers are code overlays loaded from variant-A `.SQX` files; each starts with a table of `call X / retf`
4-byte stubs. Far-pointer tables in DS: 0x3a8 (seg 0x4fa), 0x3d4 (seg 0x4fe), 0x3f4 (seg 0x4fc, video:
`KGBMCGA.SQX`). Video entry 10 (DS:0x41c, driver 0x0c0d) draws a sprite: `dh` bit 1 = h-flip,
bit 0 = v-flip, high nibble = shade table; clip rect at DS:0x6e92. The driver builds its shade
tables at 0x13d2: tables 0-3 at 7/8, 6/8, 5/8, 4/8 brightness, then dimmer/brighter ones (15/16,
17/16, ...). Entry 29 (DS:0x468, driver 0x133b) passes a rectangle `[di]` = x1, x2, y1, y2
(inclusive) through table `ax`.
**Dark rooms:** after drawing a room's layout (characters included), KGBPRG 0x698b checks room
bit 2 (byte 0, mask 0x20) and, if set, darkens the room's clip rect through table 3 (half
brightness), or table 2 while the player's match burns (cur 0x48 bit 0). In chapter 1 the bar's
back office (14), the office above it (34), the meat shop rooms (15-17), toilets (23, 25, 33) and
the studio (31) start dark; the script clears the bit when a light is switched on (e.g. L3f5e).
`KGBADL/KGBSDB/KGBMID.SQX` are the AdLib / Sound Blaster / MIDI drivers.

## Chapter scripts: `CHAPnX.SQX` (game logic) - interpreter @0x306d
The file list for a chapter is not in the exe but in `LANGn.SQX` (a small code overlay, org 0x100): a table
of 4 chapter entries at 0xd1, each a 0-terminated list of name pointers. Chapters 1-3 load `CHAPnX.WRQ`,
`CHAPnX.PHZ`, `CHAPnX.SQX`, `OBn.ANC`; data chapter 4's list is only `ERROR.SQX`. The exe also names
`CHAP4.PAC`, `MAP4.PAC` and `TABANG.SCR`; none of them (nor `ERROR.SQX`, `CHAP2F.PHZ`) are in the beta,
which this describes. The next chapter is chosen by the script: it writes the number to
`cur+0x3a` (var `0x1092`; values 0xfc-0xff are menu actions: new game / restore / restart chapter / quit),
and the main loop then calls `start_chapter`; if loading fails it shuts down (exit path @0x00a4).
CHAP1 sets 2, CHAP2 sets 3, CHAP3 sets 4 (CHAP3A.SQX @0x488d); with no chapter 4 to load, the beta ends there.
Story chapters (per a full playthrough): 1 Golitsin's office / Kursk street = data chapter 1 (49 rooms);
2 Leningrad, Ladoga park, warehouse, hotel = data chapter 2 (54 rooms); 3 the ship Viktor Matsnev = data
chapter 3 (10 rooms, only 427 distinct phrases). Story chapter 4 (dock, mental asylum, art gallery) has no
rooms, dialogue or script in the beta, the only release without it.
**Chapter 4 is in both full releases**, KGB on floppy disks (`CHAP4.PAC`, `OB4.ANC`, `CHAP4A.WRQ/PHZ/SQX`)
and *Conspiracy* on CD (`CSPPRG.EXE`). Conspiracy has `CHAP4.PAC` (41 rooms),
`MAP4.PAC`, `OB4.ANC`, `TABANG.SCR`, `CHAP4x.WRQ/PHZ/SQX` for languages A, U, F, D, S, and `LANG0-4.SQX`
that list all four chapters (plus per-language `THxn.SQX` files). Its files use the same formats: the pack parses
with `kgb/pac.py`, and script sections 0-3 of `CHAP4A.SQX` parse exactly (section 4 runs into trailing data, as
in 1992 chapters 2-3). Conspiracy also changes the chapter 1-3 files (different scripts, packs and text).
The byte before each file name in the exe and in `LANGn.SQX` is the floppy number (@0x215f:
`((b-1) & 0x7f) >> [0x87a]) + '1'`), used for the "Insert disk N" prompt.
`PSM.SQX` (1587 bytes unpacked) is a code overlay (org 0x100) loaded at startup into the WRQ slot and called
through the far pointer at DS:0x4ec; its only DOS call is read-file. `KGB.SEK` (95997 bytes, not variant A:
a table of sorted 3-byte entries, then ~7.6 bits/byte data) is named right before that call, so it is most likely
a sequence the overlay streams at startup (intro). Not decoded. `start_chapter` loads them back to back: WRQ -> seg DS:0x50c (phrase
dictionary), PHZ -> 0x50e, script -> **0x510**. The script file (variant A, ~51 KB) is both the bytecode
and the whole mutable game state; the engine reads and writes it in place (it is what a save would hold).

Header (u16): `[0x00..0x08]` start of script sections 0-4 (contiguous, back to back),
`[0x0a]` dialogue/other data (not script blocks), `[0x0c]` event table, `[0x0e]` gosub stack top (end of file),
`[0x10..0x1e]` the 8 variable tables (see below), `[0x20]` table of object/zone groups (6-byte entries, used by ops 5/6).
- `[0x10]` = the current-state record: `+0x29` current room, `+0x35/36/37/38` game clock day/hour/minute/second (chapter 1 starts on day 1 at 16:00)
  (wrap 24/60/60), `+0x39`, `+0x4d` pending flags checked after each script run.
- `[0x12]..[0x14]` = 16-byte character records (var table 1): `+4` room (0 = nowhere), `+8` u16 name phrase,
  `+0xa` description, `+0xc` u16 sprite (low 10 bits). After a room loads, `sync_room_objects` @0x3c13 hides
  every layout part named by a character zone, then shows each character's sprite in its room (@0x45c2 shows
  a part by sprite number, clearing hidden bit 11; @0x45c7 hides it).
- `[0x14]` = 16-byte record per room (var table 2): `+6` u16, low 12 bits = phrase number of the room's name
  (used for save titles). `[0x16]` = 16-byte item records (var table 3): `+3` room and `+4` link (container) where
  it lies, `+5` who has it (**250 = the player**, else a character), `+6` type, `+8` name phrase, `+0xa`
  description. `[0x18]` = 16-byte record per link (doors and room objects, var table 4): byte 0 flags (bit 3
  container, bit 4 open, bit 5 locked, bit 7 inspected; bits numbered from the MSB), `+3`, `+4` = the rooms it
  joins, `+5` type (16 door, 44 telephone, 57 window (a guess: "too high to jump"), 67 water, …), `+8` name, `+0xa`/`+0xc` description
  from either side.
- The chapter starts in room `cur+0x29` (1992: chapter 1 room 44, chapters 2-3 room 1; Conspiracy chapter 4:
  room 22, "quay 19", on day 5 at 08:00).
- Event table at `[0x0c]`: 192 u16 offsets relative to `[0x00]` (entry points; all land on block starts),
  then from `+0x180` a schedule of 4-byte entries `hour, min, sec, event#` (0 = free slot, `0xff` = end),
  filled at run time by op 2 and fired by @0x2fa8 when the clock passes them.

**Blocks.** A script is a list of blocks: `u16 header` (LE) + body. `header & 0xfff` = length including header.
Bit 15 = IF: the body is conditions only; if false, skip forward to the matching ELSE/ENDIF (bit 14 = ELSE,
bit 13 = ENDIF; IF/ENDIF nest by counting). Reaching an ELSE block from the true branch skips to its ENDIF.
Sections 0-4 of all three chapters parse with no leftovers (chapter 1: 2631 blocks).

An ELSE block may carry its own conditions (else-if), and an ENDIF block's operations run after the construct.
Decoder and listing: `kgb/script.py`, `py -3 -m kgb script --chapter N` (all 7 scripts of both editions decode
completely; every event entry, goto/gosub target and choice handler lands on a block start). Section 4 ends with
one padding byte before the word-aligned `[0x0a]` data.

**Conditions** (@0x3580/0x3619/0x3654): byte `t` + operands. `t & 7`: 0 = `not a`, 1 = `a` (one operand),
2 `a == b`, 3 `a != b`, 4 `a > b`, 5 `a < b`, 6 `random(a) <= b`. `t & 8`: `b` is an immediate byte, else a
variable. Conditions are ANDed; `t & 0x10` ORs this one with what follows; `t & 0x20` opens/continues a
bracketed group (AND group, or OR group if its first condition has 0x10).

**Operands** are big-endian u16 variable refs, resolved by `get_var` @0x375c: bits 13-15 = table k.
- k = 0, the current-state record (high byte ignored), by the low byte `l`: `l < 0x40` bit `l&7` of byte `l>>3`
  (bits numbered from the MSB, mask table CS:0x3743); `< 0x80` nibble of byte `(l-0x30)>>1` (odd = low nibble);
  `< 0xc0` byte `l-0x58` (so `0x81` = `cur+0x29`, current room); else word `(l-0xc0)*2+0x68`.
- k = 1-4, 16-byte records (1 characters, 2 rooms, 3 items, 4 links): low byte = record index, with
  `0xfe` = the current one (`cur+0x27+k`: 0x28 character, 0x29 room, 0x2a, 0x2b link) and `0xff` = the second
  current set (`cur+0x2b+k`). High byte bits 3-4: bit (bit `hi&7` of byte 0) / nibble / byte `hi&7` / word
  `(hi&7)*2`. E.g. `0x34nn` = character nn's room, `0x5bnn` = room nn's name phrase, `0x93nn`/`0x94nn` = link
  nn's two rooms.
- k = 5: byte table `[0x1a]`, index `ref & 0xfff`, value `& 0x7f` (or `& 0x80` if bit 12 is set).
- k = 6-7: **a constant**, `ref & 0x1fff`. Setter: @0x385a (ax = ref, dx = value).

**Opcodes**: a byte with the top 3 bits set (`0xE0 | op`), followed by operands until the next such byte.
Handlers via the near-pointer table at CS:0x30eb (26 entries):

| op | meaning (as far as traced) |
|---|---|
| 0 / 1 | set each var to 0xffff / 0 (true / false) |
| 17 / 18 | increment / decrement each var (saturating) |
| 3 / 4 | `a += b + c ...` / `a -= ...` (saturating) |
| 20 / 21 / 22 | `a += #imm` / `a -= #imm` / `a = #imm` (byte immediate) |
| 7 | `a = b` |
| 19 | set every following var to the value of the first |
| 2 | schedule event, raw bytes: `day [hour minute] event#`; high bit on a field = relative to the current clock; day = 0 cancels the event |
| 5 | offer choices: pairs `(choice, handler address)`; the choice is a constant, bit 12 set withdraws it and its sub-choices. Choice n's entry is at the pointer `[0x20 + 2n]`; entries are 6 bytes from 0x220 to `[0x1e]`: level, flags (bit 7 = offered), u16 **text: a byte offset into the PHZ file** (phrase bitstreams stored after the indexed phrases, decoded like any phrase), u16 handler. Offering a choice also offers its parents (lower levels before it), so choices form a menu tree, e.g. "You go to…" > "Department 7." Every script run starts with the list cleared (@0x2710); the menu shows level 0 after each run (@0x3044) |
| 6 | the same after clearing the choice list |
| 8 | display phrases (@0x3d41): a ref `0xc000\|n` is phrase n (bit 12 changes the ending), a word-sized variable holds a phrase ref, other variables are numbers; `A1 nn` sets the speaker (`cur+0x28`); `A2` before a piece continues the sentence ("You find", "a", "pack of cards", "."; phrase 0 ends it); other `A0-BF` bytes are flags. After a select only the chosen phrase is said. Placeholders in the text: `<1ffe>`/`<1ffc>` the target's name, `<1ffa>` the item in hand |
| 9 | display a random line of stock-reply list n (@0x3dad): lists at `[0x1e]` up to `[0x10]`, each `id, count, count x u16 PHZ offset` (1 "You drop…", 2 "Very well, comrade." / "Done.", 3 "You can't.", 4 "That course of action proves fruitless." …) |
| 10 | goto (raw address in the script) |
| 11 | gosub (return stack grows down from `[0x0e]`) |
| 12 | select: finds which of its operands equals the first, and the next op then uses only that operand (e.g. `select x, #1, #2, #3` + `goto a, b, c`) |
| 20 / 21 / 22 | `var += byte`, `var -= byte`, `var = byte` (exactly one pair) |
| 23 | wait `byte * 50` ticks |
| 13 | return (with an optional byte into `cur+0x39`) |
| 14 | end of script (same optional byte) |
| 15 | `b = random(a)` (@0x608a) |
| 16 | move/animate a character (@0x4e3e, @0x479c) |
| 23 | wait `n * 50` ticks |
| 24 / 25 | place / remove an object or character sprite in a room (@0x45c2 / @0x45c7) |

**Running.** Interpreter: `kgb/vm.py`. Section 0 runs every time the player enters a room (@0x14fd, after
drawing it); chapter 4's starts by setting the clock and schedule the first time.

**Verbs.** The verb is in `cur+0x46`, numbered like its name in the phrase book: phrase `0xd34 + n` (the same in
all chapters of both editions): 0 Inspect, 1 Talk to, 2 Go through, 3 Use, 4 Move, 5 Fight, 6 Listen at,
7 Knock at, 8 Hide behind, 9 Take, 10 Destroy, 12 Peep through the keyhole, 14 Drop X, 15 Put X in, 16 Put X on,
17 Use X on, 18 Give X to, 19 Put X back in your pocket, 20/21 Go up/down, 24-31 moving a body, 32 Listen to,
33 Hide in, 34 Put X on (wear), 35 Dive into the sea, 36 Throw X into the water, 37 Go to. Each section handles
the verbs on one kind of target and starts with `select by cur[0x46]`: **section 1 characters** (target in
`cur+0x28`), **2 the room itself**, **3 inventory items** (`cur+0x2a`), **4 links**, i.e. doors and room
objects (`cur+0x2b`). With an item in hand, the item goes in `cur+0x2a` and the target in the second set
(`cur+0x2c` character, `+0x2e` item, `+0x2f` link): "Give the ID card to the guard" = section 1, verb 18,
`cur_t3` = card, `cur_chr2` = guard. Taking an item found in a container is verb 9 on the container, with
the item in `cur+0x2e` (chapter 4's take routine L4222 sets the item's `+5` to 250). The cursor's default verb
(@0x2c9b, shown with phrase `0xd34 + verb`): Talk to for characters; for links by type, Go through for doors
(Knock at if locked), Use for telephones once inspected and a few other types, else Inspect; with an item in
hand Give for characters, Drop for the room, Use X on for tools, Put X in for containers, else Put X on.
Every phrase said (@0x3d5d -> @0x2627) counts in its flag byte (`h[13] + n`: low 6 bits saturating at 0x3f,
bit 7 set), so script conditions on `flag[n]` mean "phrase n has been said".

**How text is shown** (drawn by kgb/display.py; colours and box sizes are taken from screenshots, not traced).
`^` in a phrase starts a new box. Animation sequences: steps of (n, n picture numbers, 0), ending in 0xff, each
redrawing only those pieces over the face. Behind the portrait (@0x6315-0x6477): the room redrawn with no
characters (`cur[0x29]` set to 0 for it), the 80x38 piece at x = centre of the speaker's zone - 20 (- 60 from x
160 on), y = top of the zone (at most 0x6e), enlarged 4x by the video driver to fill the view; the portrait at
(0,16), 150x133 (portrait header words at 0x0a-0x10). A DOSBox capture of the original (70 frames a second)
shows: a character arriving = a 1-pixel XOR rectangle growing from the door's centre to the sprite's box (15
frames), then the sprite dissolving in pixel by pixel (30 frames); leaving = the reverse; a character given another
picture (standing, then sitting; a turn; a gun drawn) = the old one dissolving into the new, always (set_var 0x3e at
@0x3ac8 -> sub_458b, the driver's dissolve over both boxes); changing room = a wipe
in 16-pixel columns from the side of the door used (20 frames); going into a portrait = the room (characters
included) zooming towards the 80x38 piece over about 7 frames, laid over the previous picture as a mesh of 4x4
cells that fills in, before the portrait screen. Travelling to another place (room byte 1, the place: 1 the streets, 2 Department P, 3 Uncle
Vanya's, 4 Red October Street; @0x4ac4 calls sub_154e when it differs): everything fades to black (64
frames), the travel picture fades in (30), holds (84), fades out (64). The pictures are at DS 0x5e6, chosen by
`cur[0x3e]`: MOSC128 MOSCOU1 MERPETER LENIN128 (CSPPRG DS 0x7ec). Then TAB.SCR's own picture (the blue
Lenin/Marx/Engels faces) fades in with the panel (32), holds (25), and the new room is revealed by a hand sweeping
clockwise from 12 o'clock around (160, 74) (34 frames). The chapter's opening (start_chapter @0x1656,
sub_16e1): the picture from DS 0x596 (PLACROUG TRAIN MERPETER TABANG) fades in. The title comes from POLTIT.ANC
frames 1, 2 and chapter+2, boxes at DS 0x894 (x1 x2 y1 y2: 104/1,215/318,25,60 ; 48,225,86,128 ;
246,275,86,121), with dark shadows first. Then a dark box at y 177-192 and the sentence typed in POLB, one letter
every 24 ticks (about 120 ms). The sentence comes from the language module LANGn.SQX (A U F D S = 0-4), through
its function at vector `[0x3f0]`: a table of four word offsets (the module is loaded at 0x100) placed just
before the strings ("Moscow, Wednesday August 14, 1991. KGB offices..." in 1992, "Moscow, August 14, 1991.
KGB Department P..." on the CD). A click types the rest quickly (the 24-tick pause returns early); the typed
sentence then stays until a click. Then a slow fade (about 80 frames) to black, the faces, and the clock wipe into the first room.
GENEA.SQX and GENEZ.SQX are the opening and closing credits as text (`# x y text`, `# P ms`). The mouse pointer (sub_571e): SPRITES.ANC
frames 0-10 are the verb words LOOK TALK GO USE MOVE FIGHT LISTEN KNOCK HIDE TAKE DESTROY (frame = verb
`[0x28e]`), centred on the mouse; frame 11 is the arrow (hotspot at its tip) over the panel (y >= 149) and in
menus. An item in hand shows its picture from OBn.ANC (item variable 0x7e = record word 12, 1-based; carrying a
body: frame 18). With no target under the mouse the word is drawn with colour offset 0x53 (`[0x4a3b]`, passed to
the driver's sprite call [0x4b8]); a target with script entries of its own blinks between the two. Right click
(sub_0179) opens SPRITES frame 15, a 96x49 square of buttons centred on the mouse and kept on screen: HIDE TALK GO
USE / MOVE SMART-POINTER FIGHT / LISTEN LOOK KNOCK. Its hit table at DS 0x90 (14-byte entries x1 x2 y1 y2 ...,
handler at +0xc, end x2 = 999) gives the verb by entry order (0-8, 9 = smart pointer). Handler 0xc56 sets
`[0x28e]` = verb and `[0x28f]` = 0 (or 0xff for the smart pointer, which lets each target choose the verb again),
and puts the item in hand away. On the inventory screen (`[0x292]`) the 62x32 frame 14 is used instead (LOOK USE
DESTROY TAKE, table DS 0x12a, verbs through DS 0x170: 0 3 10 9). The reply chosen in a conversation is not shown
again: only the answer follows. Scripts often move characters by setting their
room variable, not with op 16; the engine compares who is in the room each time something is shown. Clock font POLH: glyph 15 is the colon, 16-25 the digits, 13 PM, 14 AM. In op 8, a phrase reference with bit 12 set
is narration (`[0x3d54]` = 0xa0: red box at the top). With bit 12 clear it is speech (`[0x3d54]` = 0x2e) by
the character in `cur+0x28`, which `A1 nn` sets and which stays set across ops. Speech is shown in white in a
box near the speaker, or with their portrait (@0x424d -> @0x62e5). Box shown per sentence: sub_40fe.
Portrait: character byte `+6`, low 7 bits = 1-based index into the chapter's portrait list (CSPPRG table at
DS 0x7ae; KGBPRG at DS 0x5ae). Ch1: VANY IRIN GUZE VOVL LOGI SYTE GALU YASA VERT GREE. Ch2: SAVI KUTS DROB GREE
AGAB CHAP NATA TAMA. Ch3: SAVI. Ch4: SAVI GREE PROF FANT GERA GORB VOVL VANY (there is no FANT.SQX). The
portrait shows only if the speaker is in the room and either no other visible character is there
(`chr+1 & 0xf0` = 0) or bit 7 of `+6` is set. Portrait file `XXXX.SQX` (variant A): word 0 = paragraph offset of
a sprite bank (`.ANC` layout, normal palette: face halves, body, eyes, mouths). At +0x14, word offsets
(relative to +0x14) to "pictures": lists of (frame+1, x, y) bytes ending in 0. Picture 0 is the whole face (4
pieces, about 149x133). The others are single eye or mouth pieces. Then word offsets to 6 animation sequences:
steps of picture numbers ending in 0 (exact meaning not yet traced; lip-sync @0x64e0, @0x6501). Fonts:
POLB (big, colour 1 = letter, 16 = its dark edge) for messages, POLS (small) for the status line; glyph =
character - 0x20.

**Hourglass** (@0x043b): verb 11 through section 0; time passes (`[0x398]` = 600 ticks) only if the verb is still
11 afterwards. `cur[0x3f]` != 0 routes the next action of any kind to L34b3 (`select by cur[0x3f]`).
**Events** (sub_2fa8): all due events in table order, against the clock on entry, stopping when one leaves a
menu open. **Carrying a body**: `[0x295]` = the body (Move, verb 4, on a knocked-out character, var 0x2a).
Clicks then pick verbs 24-31 by link type (@0x2cb7) and run section 4 with the body in `cur+0x28` and the link
in `cur+0x2f`. **Chapter change**: `cur+0x3a` (252 new game, 253 restore, 254 restart, 255 quit, else a
chapter); writing a chapter number saves `cur[0x67]` for it (`[0x8b7+n]`), restored by start_chapter.

**Conversations** (`[0x0a]`, i.e. `h[5]`): 0x14-byte records, ended by byte 0 = 0. `+0` character, `+1`
condition number (0 = none; the talk menu uses the first record of the character whose condition holds),
`+2` script base, `+4` condition list (entries: u16 length including itself + script conditions; entry n is
condition n; empty = true), `+6 +8 +0xa +0xc +0xe` the five topic areas (You say / You ask about / You talk
about / You ask for / You instruct<1ffe> to; each ends where the next starts; `+6` is also the jump base),
`+0x10..+0x12` the numbered conversations (u16 `len & 0x7ff` incl. itself, then items). A topic is a u16
header (bits 0-10 length incl. header, bit 11 sub-topic of the one before, bits 12-13 times asked, bits
14-15 how many times it may be asked, 0 = always) then items. Bytes `Cn` set the level (`CF` ends); `E0|k`
"if condition k" for the next item, `E0` else; the byte after one also carries the level bits. Items are 2
bytes: bit 7 level - 1, bit 6 level + 1, bits 4-5 kind, 12-bit n: 0 the character says phrase n, 1 a reply
for the player (offered in choice slot 0xa1+k), 2 run script at base + n, 3 jump to `+6` base + n.
"Talk to" (section 1) sets `cur+0x44`; after the run @0x0787 builds the topic menu (@0x22ac/@0x237b, choice
slots 250 + 6*(1 + area*32 + k), headings in the first slot of each area, flags 0xc0 = offered +
conversation). A script ending with code n while `cur+0x28` (the speaker) is set plays numbered
conversation n of that character (@0x30b9 -> @0x2468). Playing (@0x253b) runs items at the current level and
stops at the first lower one; picking a reply (@0x24cc) counts a topic as asked, marks the reply said, sets
`chr[cur].bit3` and plays on one level deeper from after it. Topics whose reply is followed by a bare `E0`
and headings with nothing under them are not offered.

Events fire when the clock's day/hour/minute reaches their slot (@0x2fa8,
scanning the 96 slots in order; each handler cancels its own slot). Writing some state bytes has side effects
(set_var @0x3901): `cur+0x2d` moves the player to that room, `cur+0x52` (bit 0 music, bit 4 sound, flipped by the settings menu)
starts the next tune or stops the music (@0x395d), `cur+0x38/37/36`
(second/minute/hour) carry into the next field at 60/60/24, `cur+0x3a` picks the next chapter.

Zone actions in `.PAC` block 0 tie into this: see the `.PAC` section (link / room / character with sprite).

## Save games: `KGBn.SAV` (n = slot 1-4) - writer @0x1dc6, slot titles read @0x1d2c
`u8 data chapter` (DS:0x27e), `u8 slot`, 128-byte title (the current room's name phrase, NUL-terminated;
the rest is stale buffer), 4 bytes from DS:0x8b8, then from @0x1e71: `u16 n` + n bytes (DS:0x4a40 buffer),
`u16 n` + the script state from `[0x10]` up to `[0x00]` (exactly the chapter's state region, e.g. 0x2954 bytes
for chapter 1), `u16 0x180` + the clock schedule, then data from the `[0x0a]` block. Checked against a real
save: chapter 1, room 45 ("corridor"), clock day 1 16:00, matching the opening of the game (4 p.m. in your office).

## `LOGO.HNM`: Cryo's logo (played by `LOGO.EXE`, which `KGB.BAT` runs before `kgbprg`)
Identical in all three releases. `LOGO.EXE` is LZEXE-packed. The file is a list of chunks,
each a u16 size (itself included), ending with size 0.
- Chunk 0, the palette: records [first colour, count] then count 6-bit triples, until a
  first colour of 0xff.
- Every other chunk is a picture: u16 w (width bits 0-8; 0x200 = LZ-packed after 6 more bytes,
  the same LZ as `.SEK`; 0x8000 = run-length rows, with 0x4000 = mirrored left-right and
  0x2000 = upside down), u16 c (rows in the low byte, 0 = nothing; high byte 0xff = colour 0
  transparent, 0xfe = opaque), then u16 x, u16 y and the pixels. Run-length codes per row:
  n < 0x80, n + 1 bytes as they are; else the next byte 0x101 - n times.

The first picture is a 160 x 100 quarter, which the player mirrors into all four quarters
(0xc72). It then cycles colours 0x50-0x9f 251 times at the screen refresh. Each step shifts
them down one and adds a new colour at 0x9f from a table of gradients (0xcbc: [count, dr, dg,
db], 8.8 fixed point). The other 36 pictures follow one BIOS tick apart, each with one more
step. At the end every pixel below colour 0xa0 is cleared (0xa51). Kept in `kgb/hnm.py`.

## Not yet understood
- The colours of character sprites (skin comes out red: probably a per-bank palette or the colour-offset
  bits).
- The data after the script in section 4 of chapters 2 and 3.
- Shade tables (attr bits 6-7): the driver uses separate blit routines; probably dithered/translucent
  drawing. Drawn opaque for now, which makes some chapter-2 walls look speckled.
- Character `.SQX` files (AGAB, DROB, GALU, ...): start with a count, an 8-byte block, an offset table and
  `0xFF`-terminated frame-index sequences. Look like per-character animation data; the game logic that
  refers to phrase numbers has not been located.
- `CHAP.SQX`: different shape from the character files; purpose unknown.
- Zone actions other than exits; room-layout header bytes 1-3.
- `KGB.SEK` contents (see above), `LOGO.HNM`, `SPTEMPSP.BKG`; the leading u16 in variant-A files.
- Conspiracy: `POLTIT.ANC` frame 0 (62x36, flag 9) does not decode; the `.BGF` full-motion video is out of scope.


### Panel, inventory screen, map, saves

- Panel hit table DS 0x4 (handler 0x3aa): settings (5-62, 161-197) runs verb 32 on the room, i.e.
  the script's own menu (restart, restart chapter, load, save, options, quit); map (69-126); the
  middle slot (139-202, 165-193): inventory screen, back to the room, or put the held item away;
  hourglass (215-251); rewind (258-313, 178-197).
- Save slot n sets cur[0x4d] = 128 + n, load slot n sets it to n; cur[0x49..0x4c] mark the slots
  that hold a game (the script only offers "Load game" then). The port writes its own saves/.
- Inventory screen (sub_0a7c): view filled with colour 0x4a; the worn outfit (item cur[0x3b],
  byte 7 = OB frame) at (20, 11); items 7 to a row centred from (106, 136), 30 apart, rows 24
  higher. Rukov is character 0x29 ("Talk to yourself."); an item's default verb is TAKE; a click
  on nothing with an item in hand puts it back in the pocket. Right click: SPRITES frame 14 with
  LOOK USE DESTROY TAKE (DS 0x12a buttons, verbs DS 0x170).
- Middle slot (sub_0b1a): the figure at 52/256 scale (sub_6bbd) at (+4, +2), tiny items 7 to a
  row from x+0x15 step 6, rows from y+0x1a going up 4; on the map/inventory screens the room
  shrunk the same way instead.
- Map: MAPn.PAC floor plans; zones carry room numbers; only visited rooms are drawn.
- Reply panel (@0x2740): each reply = its text width + 12, at most 0x11c (a longer one takes
  wraps inside one taller bar); panel = widest + 30, centred; 11-pixel text rows, 3 to 5 shown,
  centred on y 128; left column back arrow, right column scroll arrows. No other text goes with
  it (the recordings show the panel alone over the room). While it is up the main loop sends
  clicks only to it (@0x0116): the room and the panel buttons do not answer (nor outline). At the
  top level the left column holds a square that closes it, as right click does (@0x0d5a); while
  an offered choice has flag 0x10 (sub_26d0) neither works and the square is not drawn (@0x2ae3):
  a question that must be answered, like Vovlov asking for the codename.
- Room changes the script makes without a door (the guard's escort) use the diagonal sweep;
  the palette fades of a journey cannot be cut short by clicks. A portrait conversation zooms in
  once (recording of the original) and the portrait stays for the whole talk, replies included;
  at its end the port meshes back to the room (the reverse of the zoom in; not seen in the
  recordings).


### Music

- Tunes: `GORBI2 GOULAG KURSK PARADISE MACHINE BUROKRAT .SQX` (both editions), pointer table DS 0x58a in
  that order (records: a flag byte, then the name). sub_1b87 plays them in rotation: counter [0x549]
  1..6, wrapping. The main loop moves to the next tune when [0x3a5] is set (sub_1b3c). [0x54b] = a music
  device is present; [0x4d5] = music on, also kept in the chapter state at cur[0x52] (sub_1b57).
  Conspiracy adds `MORNING` and `CRYOMUS` (the Cryo logo jingle), and `.M32` versions (Roland MT-32) of
  BUROKRAT GOULAG KURSK PARADISE MORNING CRYOMUS. `PSM.SQX` is loaded at start (probably the AdLib
  instrument bank). Drivers: `KGBADL` AdLib, `KGBSDB` Sound Blaster, `KGBMID` MIDI; Conspiracy also
  `KGBADP`/`KGBSDP` (the Pro cards) and `KGBTDY` (Tandy).
- Format (after variant-A unpacking; read from KGBMID @0x128-0x47e): u16, then at +2 nine u16 track
  offsets relative to +2 (0 = unused); at +2+0x2a: loop start bar, loop end bar, loop count, and a tempo
  word added to an accumulator each timer tick (a MIDI tick when its high byte runs out). 96 ticks a bar
  counter step ([0x121] = 0x60). A track is a delay, then events each followed by a delay; delays are
  big-endian 7-bit groups with the top bit meaning "more" (as MIDI). Events are plain MIDI messages
  without running status: 8x 9x Bx Ex take two data bytes, Ax Cx Dx one; Fx ends the track.
- `.SQX` tunes put every track on channel 0 with the driver's own instrument numbers; `.M32` tunes use
  channels 1-9 with MT-32 programs, drums on channel 9 (MIDI channel 10).
- [0x3a5] (next tune) is never set by KGBPRG itself: the music driver sets it when the tune ends.
  The port plays the AdLib version (kgb/adlib.py: KGBADL's event handling and timing, an OPL2 model;
  the instrument bank is the 40-byte records after the song) in the same rotation, from the start of
  the game (@0x14a2).

### The opening and the credits (Conspiracy, CSPPRG.EXE; DS = image 0x8b90, timer 200.3 Hz)

- KGB.BAT runs `logo` (LOGO.EXE plays LOGO.HNM, the Cryo logo) and then the game; KGBPRG loads
  LOGOV.SCR (the Virgin Games logo) itself. The floppy release has no credits file.
- Conspiracy's opening (@0x1949, then @0x1748): LOGOS.BGF (the logos as video; music cue
  [0x719] = 0xfe, then 0xff), TCD1?.SCR "Moscow, August 1991...", INTRO.BGF, TCD2?.SCR "Some days
  before...", more video, a wait of 400 ticks, then the credits GENEA.SQX (@0x231e picks GENEA or,
  at the end of the game, GENEZ by [0xe19]); a click or key ends them and the game starts.
  `?` in TCD1?.SCR is the language letter (A, D, F, S).
- Music cues: [0x719] is incremented and indexes the table at DS 0x776 (SQX) or 0x786 (M32 when
  the MIDI driver is chosen): KURSK BUROKRAT GORBI2 GOULAG PARADISE MACHINE; -2 = MORNING,
  -1 = CRYOMUS. The intro sets it to 0, so KURSK plays through the video and the credits.
- The end of KGB: the script writes 240 into next_chapter (cur+0x3a). At that write KGBPRG (@0x3fa9) plays
  GENEZ.SQX (sub_1fc1, sub_7850) on black, then the script goes on to its last choices (restart, load, quit).
  `# T n` is the n-th portrait of the chapters' lists one after the other (1-10 chapter 1, 11-18 chapter 2, 19
  chapter 3, 20-27 chapter 4), placed by its own header words (+0x0a x, +0x0c y): five stand at the right.
- Credits files (variant-A packed text): lines `# x y text` (x = centre, 0 = 160; y = top),
  `#` alone ends a page (held 500 ticks), `# P n` ends one held n ticks, `# T n` shows portrait n
  (end credits), `# X` stops. Player @0x893d: each page is drawn on black in 5 steps (level 10, 8,
  6, 4, 2: es:[0x606] building up), held, then 5 steps out (es:[0x60a]), then 50 ticks of black.
