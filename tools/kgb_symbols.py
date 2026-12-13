"""Names for KGBPRG.EXE (unpacked image offsets). Grown as the engine is understood.
Code addresses are offsets in the code segment (CS = 0). Variables are DS offsets (DS = 0x705)."""

NAMES = {
    0x0000: "entry",
    0x0005: "main_loop",
    0x1230: "init_system",
    0x3e6e: "phrase_decode",
    0x1599: "load_file",
    0x1656: "start_chapter",
    0x1870: "load_map_pac",
    0x1894: "chapter_table_lookup",
    0x18a6: "load_chapter_pac",
    0x195e: "load_pac",
    0x1adc: "bytes_to_paras",
    0x619f: "unpack_a",
    0x625d: "unpack_b",
    0x69e0: "draw_room_layout",
    0x6a2f: "draw_room_parts",
    0x304c: "script_run_main",
    0x306d: "script_run_blocks",
    0x311f: "script_exec_body",
    0x3580: "script_eval_cond",
    0x369f: "script_prefix",
    0x3735: "var_byte_cur",
    0x374b: "get_var",
    0x375c: "get_var_ds",
    0x3c13: "sync_room_objects",
}

# Script opcode handlers: table of 26 near pointers at CS:0x30eb, opcode = byte & 0x1f.
SCRIPT_OPS = [0x317f, 0x3184, 0x31be, 0x3281, 0x32a8, 0x3342, 0x333f, 0x3392, 0x33cc, 0x33d1,
              0x3423, 0x342f, 0x3452, 0x3479, 0x349b, 0x34af, 0x34d0, 0x3193, 0x31a8, 0x33b5,
              0x32c4, 0x32e9, 0x3302, 0x3312, 0x3524, 0x3534]
for _i, _a in enumerate(SCRIPT_OPS):
    NAMES.setdefault(_a, "op_%02d" % _i)

DOCS = {
    0x195e: "PAC loader: u16 N, u16 sizes[N+2]; block0 raw, block1 unpack_a, then N sprite banks. "
            "di = segment table, si = callback after block 1",
    0x69e0: "ax = room-1, cx = layout segment, bx = bank segment table. Sets clip rect DS:0x6e92",
    0x306d: "si -> block list in the chapter script (seg [0x510]). Block = u16 hdr (bits 0-11 length incl. hdr, "
            "bit 15 = condition follows, bit 14 = prefix) + body",
    0x311f: "cx bytes of opcodes at si; opcode = byte & 0x1f, dispatched through CS:0x30eb",
    0x375c: "ax = variable ref: bits 13-15 select a table via pointer at [0x10 + 2*k], low bits index into it",
}

VARS = {
    0x027e: "cur_chapter",
    0x0396: "game_state",
    0x0514: "chap_zones_seg",
    0x050c: "chap_wrq_seg",
    0x050e: "chap_phz_seg",
    0x0510: "chap_script_seg",
    0x0516: "chap_layout_seg",
    0x0518: "chap_bank_segs",
    0x0530: "map_pac_segs",
    0x6e92: "clip_rect",
    0x6f7a: "scroll_x",
    0x6f7c: "scroll_y",
}

# Jump tables whose length is known (DS offset -> entry count).
TABLE_SIZES = {}

# Code reached only through far pointers / unknown means.
EXTRA_ENTRIES = {0x1ae8, 0x1b31, 0x16e1} | set(SCRIPT_OPS)
