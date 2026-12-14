"""Recursive-descent disassembler for the unpacked KGBPRG.EXE. Development aid only.

    py -3 tools/disasm.py [game_folder] [-o build/kgbprg.asm]

Needs `capstone` (pip install capstone). Writes an annotated listing: functions found by
following calls/jumps from the entry point, names from tools/kgb_symbols.py, comments for
data-segment references (file names, strings) and DOS/BIOS interrupt functions.
The listing contains disassembled game code, so it goes to build/ (git-ignored) and is not
to be distributed.
"""
import argparse
import os
import re
import struct
import sys

import capstone as C

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
from unlzexe import unlzexe  # noqa: E402
import kgb_symbols as SYM  # noqa: E402

DS_SEG = 0x705
DS_BASE = DS_SEG << 4          # data segment starts here in the image
CODE_END = DS_BASE

INT21 = {0x09: "print string", 0x19: "get drive", 0x25: "set int vector", 0x35: "get int vector",
         0x36: "disk free", 0x3c: "create file", 0x3d: "open file", 0x3e: "close file",
         0x3f: "read file", 0x40: "write file", 0x42: "seek", 0x48: "alloc mem", 0x49: "free mem",
         0x4a: "resize mem", 0x4c: "exit"}


def load_image(game):
    from kgb.gamefiles import GameDir
    g = GameDir(game)
    img, _ = unlzexe(g._files["KGBPRG.EXE"])
    return img


def ds_string(img, off):
    a = DS_BASE + off
    if not (0 <= a < len(img)):
        return None
    m = re.match(rb'[\x20-\x7e]{3,}\x00', img[a:a + 64])
    return m.group()[:-1].decode() if m else None


class Disasm:
    def __init__(self, img):
        self.img = img
        self.md = C.Cs(C.CS_ARCH_X86, C.CS_MODE_16)
        self.md.detail = True
        self.ins = {}            # addr -> insn
        self.funcs = set()
        self.labels = set()
        self.tables = {}         # ds offset -> list of targets
        self.xref = {}           # target -> set of callers

    def run(self, entries):
        work = list(entries)
        self.funcs.update(entries)
        while work:
            a = work.pop()
            while 0 <= a < CODE_END and a not in self.ins:
                try:
                    i = next(self.md.disasm(self.img[a:a + 16], a))
                except StopIteration:
                    break
                self.ins[a] = i
                m = i.mnemonic
                tgt = self._imm_target(i)
                if m == "call" and tgt is not None:
                    self.funcs.add(tgt)
                    self.xref.setdefault(tgt, set()).add(a)
                    work.append(tgt)
                elif m.startswith("j") or m.startswith("loop"):
                    if tgt is not None:
                        self.labels.add(tgt)
                        self.xref.setdefault(tgt, set()).add(a)
                        work.append(tgt)
                if m in ("call", "jmp") and tgt is None:
                    for t in self._table(i):
                        (self.funcs if m == "call" else self.labels).add(t)
                        work.append(t)
                if m in ("ret", "retf", "iret", "jmp", "ljmp") or (m == "int" and i.op_str == "0x20"):
                    break
                a += i.size

    @staticmethod
    def _imm_target(i):
        if i.mnemonic in ("call", "jmp") or i.mnemonic.startswith("j") or i.mnemonic.startswith("loop"):
            ops = i.operands
            if len(ops) == 1 and ops[0].type == C.x86.X86_OP_IMM and i.mnemonic not in ("lcall", "ljmp"):
                return ops[0].imm & 0xffff
        return None

    def _table(self, i):
        """call/jmp word ptr [reg + disp] with a DS displacement: read a jump table."""
        ops = i.operands
        if len(ops) != 1 or ops[0].type != C.x86.X86_OP_MEM or ops[0].size != 2:
            return []
        mem = ops[0].mem
        if mem.segment not in (0, C.x86.X86_REG_DS) or mem.index != 0 and mem.base != 0:
            return []
        if mem.base == 0 and mem.index == 0:
            return []                     # plain variable pointer: unknown target
        disp = mem.disp & 0xffff
        if disp in self.tables:
            return []
        n = SYM.TABLE_SIZES.get(disp, 64)
        out = []
        for k in range(n):
            a = DS_BASE + disp + 2 * k
            if a + 2 > len(self.img):
                break
            t = struct.unpack_from("<H", self.img, a)[0]
            if not (0x10 <= t < CODE_END) or (k and disp + 2 * k in self.tables):
                break
            out.append(t)
        self.tables[disp] = out
        return out

    def name(self, a):
        if a in SYM.NAMES:
            return SYM.NAMES[a]
        if a in self.funcs:
            return "sub_%04x" % a
        return "loc_%04x" % a

    def comment(self, i, prev):
        notes = []
        for op in i.operands:
            if op.type == C.x86.X86_OP_MEM and op.mem.base == 0 and op.mem.index == 0 \
                    and op.mem.segment in (0, C.x86.X86_REG_DS):
                v = SYM.VARS.get(op.mem.disp & 0xffff)
                if v:
                    notes.append(v)
            if op.type == C.x86.X86_OP_IMM and i.mnemonic in ("mov", "push", "lea", "add"):
                s = ds_string(self.img, op.imm & 0xffff)
                if s and len(s) > 3:
                    notes.append('"%s"' % s)
        if i.mnemonic == "int" and i.op_str == "0x21" and prev is not None and prev.mnemonic == "mov":
            m = re.match(r"(ah|ax), (0x[0-9a-f]+)", prev.op_str)
            if m:
                v = int(m.group(2), 16)
                fn = v if m.group(1) == "ah" else v >> 8
                notes.append("DOS: " + INT21.get(fn, "fn %02x" % fn))
        if i.mnemonic in ("call", "jmp") or i.mnemonic.startswith("j"):
            t = self._imm_target(i)
            if t is not None and t in SYM.NAMES:
                notes.append(SYM.NAMES[t])
        return "  ; " + "; ".join(notes) if notes else ""

    def listing(self):
        lines = ["; KGBPRG.EXE (unpacked), %d instructions, %d functions" % (len(self.ins), len(self.funcs))]
        prev = None
        last_end = None
        for a in sorted(self.ins):
            i = self.ins[a]
            if last_end is not None and a != last_end:
                lines.append("        ; ... %d bytes not reached (data or unknown code)" % (a - last_end))
            if a in self.funcs:
                callers = sorted(self.xref.get(a, ()))
                lines.append("")
                lines.append("; ---- %s  (called from %s)" % (
                    self.name(a), ", ".join("%04x" % c for c in callers[:8]) + (" ..." if len(callers) > 8 else "")))
                if a in SYM.DOCS:
                    lines.append("; " + SYM.DOCS[a])
                lines.append("%s:" % self.name(a))
            elif a in self.labels:
                lines.append("%s:" % self.name(a))
            ops = i.op_str
            t = self._imm_target(i)
            if t is not None:
                ops = self.name(t)
            lines.append("  %04x  %-14s %-6s %s%s" % (a, i.bytes.hex(), i.mnemonic, ops, self.comment(i, prev)))
            prev = i
            last_end = a + i.size
        lines.append("")
        lines.append("; ---- jump tables (DS offset -> targets)")
        for d, ts in sorted(self.tables.items()):
            lines.append("; %04x: %s" % (d, " ".join("%04x" % t for t in ts)))
        return "\n".join(lines) + "\n"


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("game", nargs="?", default=None)
    p.add_argument("-o", "--out", default=os.path.join(os.path.dirname(HERE), "build", "kgbprg.asm"))
    p.add_argument("--at", help="hex address: print a linear listing from here instead")
    p.add_argument("--len", default="80", help="hex byte count for --at")
    p.add_argument("--file", help="disassemble this file (e.g. an unpacked driver) instead of KGBPRG.EXE")
    args = p.parse_args(argv)
    if args.game is None:
        # the packed KGBPRG.EXE of the beta (Conspiracy ships the same file; the disk release's
        # is a different, unpacked build)
        from kgb.gamefiles import BETA, CONSPIRACY, find_game
        g = find_game(BETA) or find_game(CONSPIRACY)
        if g is None:
            p.error("no beta or Conspiracy copy found; pass --game")
        args.game = g.root
    img = load_image(args.game)
    if args.file:
        with open(args.file, "rb") as f:
            img = f.read()
    d = Disasm(img)
    if args.at:
        a, n = int(args.at, 16), int(args.len, 16)
        prev = None
        for i in d.md.disasm(img[a:a + n], a):
            mark = "%s:" % SYM.NAMES[i.address] if i.address in SYM.NAMES else ""
            if mark:
                print(mark)
            print("  %04x  %-14s %-6s %s%s" % (i.address, i.bytes.hex(), i.mnemonic, i.op_str, d.comment(i, prev)))
            prev = i
        return
    d.run([0] + sorted(SYM.EXTRA_ENTRIES))
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(d.listing())
    covered = sum(i.size for i in d.ins.values())
    print("wrote %s: %d functions, %d instructions, %d of %d code bytes reached"
          % (args.out, len(d.funcs), len(d.ins), covered, CODE_END))


if __name__ == "__main__":
    main()
