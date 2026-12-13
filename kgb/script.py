"""Chapter script decoder: CHAPnX.SQX bytecode -> blocks, conditions and operations.

Traced from KGBPRG.EXE (see docs/FORMATS.md, "Chapter scripts"):
  script_run_blocks @0x306d, script_eval_cond @0x3580, script_exec_body @0x311f,
  get_var @0x375c, set_var @0x385a, opcode handlers via the table at CS:0x30eb.
This module only decodes and names things; it does not run them.
"""
import struct

from .cryo import decompress_a

# ---- blocks ----
IF, ELSE, ENDIF = 0x8000, 0x4000, 0x2000

# ---- conditions: type byte t, low 3 bits ----
COND_ZERO, COND_NONZERO, COND_EQ, COND_NE, COND_GT, COND_LT, COND_RAND = range(7)
COND_IMM = 0x08          # second operand is a byte, not a variable
COND_OR = 0x10           # OR with what follows (without it: AND)
COND_GROUP = 0x20        # part of a bracketed group that continues with the next condition
COND_SYM = {COND_EQ: "==", COND_NE: "!=", COND_GT: ">", COND_LT: "<"}

# ---- operations ----
OP_NAMES = {
    0: "set", 1: "clear", 2: "schedule", 3: "add", 4: "sub", 5: "choices", 6: "new_choices",
    7: "copy", 8: "say", 9: "say_any", 10: "goto", 11: "gosub", 12: "select", 13: "return", 14: "end",
    15: "random", 16: "move", 17: "inc", 18: "dec", 19: "set_all", 20: "add_imm", 21: "sub_imm",
    22: "let", 23: "wait", 24: "place", 25: "remove",
}
OP_CODES = {v: k for k, v in OP_NAMES.items()}

# ---- variables ----
TABLES = {1: "chr", 2: "room", 3: "t3", 4: "link"}
CUR_BYTES = {0x28: "cur_chr", 0x29: "cur_room", 0x2a: "cur_t3", 0x2b: "cur_link",
             0x2c: "cur_chr2", 0x2d: "cur_room2", 0x2e: "cur_t32", 0x2f: "cur_link2",
             0x35: "day", 0x36: "hour", 0x37: "minute", 0x39: "end_code", 0x3a: "next_chapter"}
FIELD_NAMES = {(1, "b", 4): "room", (1, "w", 6): "sprite", (2, "w", 3): "name",
               (4, "b", 3): "a", (4, "b", 4): "b"}


def var_name(ref):
    """Readable name of a variable reference (get_var @0x375c)."""
    k = ref >> 13
    if k >= 6:
        return "#%d" % (ref & 0x1FFF)                    # constant
    if k == 5:
        return "flag[%d]%s" % (ref & 0xFFF, ".hi" if ref & 0x1000 else "")
    lo, hi = ref & 0xFF, ref >> 8
    if k == 0:                                           # the current-state record
        if lo < 0x40:
            return "cur.bit[0x%x].%d" % (lo >> 3, lo & 7)
        if lo < 0x80:
            off = (lo - 0x30) >> 1
            return "cur.nib[0x%x].%s" % (off, "lo" if (lo - 0x30) & 1 else "hi")
        if lo < 0xC0:
            off = lo - 0x58
            return CUR_BYTES.get(off, "cur[0x%x]" % off)
        return "cur.w[0x%x]" % ((lo - 0xC0) * 2 + 0x68)
    idx = {0xFE: "cur", 0xFF: "cur2"}.get(lo, str(lo))
    kind, f = (hi >> 3) & 3, hi & 7
    name = TABLES[k]
    if kind == 0:
        return "%s[%s].bit%d" % (name, idx, f)
    if kind == 1:
        return "%s[%s].nib%d" % (name, idx, f)
    sz = "b" if kind == 2 else "w"
    field = FIELD_NAMES.get((k, sz, f))
    if field:
        return "%s[%s].%s" % (name, idx, field)
    return "%s[%s].%s%d" % (name, idx, sz, f)


def constant(ref):
    """Value of a constant reference (table 6/7), else None."""
    return ref & 0x1FFF if ref >> 13 >= 6 else None


# ---- decoded structures ----
class Cond:
    __slots__ = ("t", "a", "b")

    def __init__(self, t, a, b=None):
        self.t, self.a, self.b = t, a, b

    def text(self):
        kind = self.t & 7
        a = var_name(self.a)
        if kind == COND_ZERO:
            return "not %s" % a
        if kind == COND_NONZERO:
            return a
        b = "%d" % self.b if self.t & COND_IMM else var_name(self.b)
        if kind == COND_RAND:
            return "random(%s) <= %s" % (a, b)
        return "%s %s %s" % (a, COND_SYM.get(kind, "?%d" % kind), b)


class Op:
    __slots__ = ("code", "args")

    def __init__(self, code, args):
        self.code, self.args = code, args

    @property
    def name(self):
        return OP_NAMES.get(self.code, "op%d" % self.code)


class Block:
    __slots__ = ("offset", "header", "conds", "ops", "error")

    def __init__(self, offset, header):
        self.offset, self.header = offset, header
        self.conds, self.ops, self.error = [], [], None

    @property
    def length(self):
        return self.header & 0xFFF

    @property
    def end(self):
        return self.offset + self.length


class ScriptError(Exception):
    pass


# ---- parsing ----
def parse_conds(body):
    """Conditions of an IF block (sub_3619). Returns the list and the number of bytes used."""
    out, i = [], 0
    while i < len(body):
        t = body[i]
        a = body[i + 1] << 8 | body[i + 2]
        i += 3
        if t & 7 < 2:
            out.append(Cond(t, a))
        elif t & COND_IMM:
            out.append(Cond(t, a, body[i]))
            i += 1
        else:
            out.append(Cond(t, a, body[i] << 8 | body[i + 1]))
            i += 2
        if i > len(body):
            raise ScriptError("condition runs past the block")
    return out, i


def _is_op(b):
    return b & 0xE0 == 0xE0


def parse_ops(body):
    """Operations of a block body (script_exec_body and the handlers)."""
    ops, i, n = [], 0, len(body)
    while i < n:
        b = body[i]
        if not _is_op(b):
            raise ScriptError("expected an opcode at +%d, found %02x" % (i, b))
        code, i, args = b & 0x1F, i + 1, []
        if code == 2:                                   # schedule: day [hour minute] event
            day = body[i]
            i += 1
            if day:
                args += [day, body[i], body[i + 1]]
                i += 2
            else:
                args.append(0)
            args.append(body[i])
            i += 1
        elif code in (13, 14):                          # return / end [code byte]
            if i < n:
                args.append(body[i])
                i += 1
        elif code in (20, 21, 22):                      # var, byte
            args += [body[i] << 8 | body[i + 1], body[i + 2]]
            i += 3
        elif code == 23:                                # wait n
            args.append(body[i])
            i += 1
        elif code in (8, 9):                            # say: phrase refs, 0xa1 speaker, 0xa0-0xbf flags
            while i < n and not _is_op(body[i]):
                b = body[i]
                if b & 0xE0 == 0xA0:
                    if b == 0xA1:
                        args.append(("speaker", body[i + 1]))
                        i += 2
                    else:
                        args.append(("flag", b))
                        i += 1
                else:
                    args.append(b << 8 | body[i + 1])
                    i += 2
        else:                                           # big-endian u16 refs up to the next opcode
            while i < n and not _is_op(body[i]):
                args.append(body[i] << 8 | body[i + 1])
                i += 2
        if i > n:
            raise ScriptError("operands of op %d run past the block" % code)
        ops.append(Op(code, args))
    return ops


class Script:
    def __init__(self, data):
        self.data = bytes(data)
        self.header = struct.unpack_from("<17H", self.data)
        h = self.header
        self.section_starts = list(h[0:5])
        self.data_start = h[5]                 # [0x0a]
        self.event_table = h[6]                # [0x0c]
        self.blocks = {}                       # offset -> Block
        self.sections = []                     # [(start, end, [Block])]
        bounds = self.section_starts + [self.data_start]
        for s, e in zip(bounds, bounds[1:]):
            blocks = self._parse_section(s, e)
            self.sections.append((s, e, blocks))
            for b in blocks:
                self.blocks[b.offset] = b

    @classmethod
    def from_file(cls, sqx_bytes):
        return cls(decompress_a(sqx_bytes, 2)[0])

    def _parse_section(self, start, end):
        out, p = [], start
        while p < end:
            if end - p == 1:                   # a padding byte before the word-aligned data block
                break
            hdr = struct.unpack_from("<H", self.data, p)[0]
            b = Block(p, hdr)
            if b.length < 2 or b.end > end:
                b.error = "bad block length %d" % b.length
                out.append(b)
                break
            body = self.data[p + 2:b.end]
            try:
                if hdr & IF:
                    b.conds, used = parse_conds(body)
                    body = body[used:]
                b.ops = parse_ops(body)
            except (ScriptError, IndexError) as e:
                b.error = str(e) or "operand runs past the block"
            out.append(b)
            p = b.end
        return out

    # ---- tables ----
    def events(self):
        """Event entry points: {event number: absolute offset} (table at [0x0c], relative to [0])."""
        out = {}
        for n in range(192):
            rel = struct.unpack_from("<H", self.data, self.event_table + 2 * n)[0]
            if rel:
                out[n] = self.header[0] + rel
        return out

    def schedule(self):
        """Scheduled events in the file as shipped: [(day, hour, minute, event)]."""
        out, p = [], self.event_table + 0x180
        while p + 4 <= len(self.data) and self.data[p] != 0xFF:
            if self.data[p]:
                out.append(tuple(self.data[p:p + 4]))
            p += 4
        return out

    def jump_targets(self):
        """Script addresses used by goto/gosub and as choice handlers."""
        out = set()
        for b in self.blocks.values():
            for op in b.ops:
                if op.code in (10, 11):
                    out.update(op.args)
                elif op.code in (5, 6):
                    out.update(op.args[1::2])
        return out

    def errors(self):
        return [b for _, _, blocks in self.sections for b in blocks if b.error]


# ---- listing ----
def _cond_text(conds):
    parts, open_group = [], False
    for i, c in enumerate(conds):
        s = c.text()
        if c.t & COND_GROUP and not open_group:
            s, open_group = "(" + s, True
        elif open_group and not c.t & COND_GROUP:
            s, open_group = s + ")", False
        parts.append(s)
        if i + 1 < len(conds):
            parts.append("or" if c.t & COND_OR else "and")
    if open_group:
        parts[-1] += ")"
    return " ".join(parts)


def op_text(op, text=None, labels=None):
    """One operation as text. `text` = phrase book for say ops; `labels` = {offset: name}."""
    a = op.args
    if op.code == 2:
        if a[0] == 0:
            return "cancel event %d" % a[-1]
        day, hour, minute, ev = a

        def f(v, unit):
            return ("+%d%s" % (v & 0x7F, unit)) if v & 0x80 else "%d%s" % (v, unit)
        when = " ".join(f(v, u) for v, u in ((day, "d"), (hour, "h"), (minute, "m")))
        return "schedule event %d at %s" % (ev, when)
    if op.code == 9:      # a random line from a stock-reply list (@0x3dad; see vm.Machine.message_lists)
        return "say_any " + ", ".join(
            ("list %d" % constant(x)) if isinstance(x, int) and constant(x) is not None
            else ("<%s>" % var_name(x) if isinstance(x, int) else "speaker=%d" % x[1]) for x in a)
    if op.code == 8:
        parts = []
        for x in a:
            if isinstance(x, tuple):
                parts.append("speaker=%d" % x[1] if x[0] == "speaker" else "flag %02x" % x[1])
            elif x >> 13 == 6:
                n = x & 0xFFF
                s = ""
                if text is not None:
                    try:
                        s = text.get(n).replace("\n", " / ")
                    except Exception:
                        s = "?"
                    s = ' "%s"' % (s[:70] + ("..." if len(s) > 70 else ""))
                parts.append("%d%s" % (n, s))
            else:
                parts.append("<%s>" % var_name(x))
        return "%s %s" % (op.name, ", ".join(parts))
    if op.code in (10, 11):
        return "%s %s" % (op.name, ", ".join((labels or {}).get(t, "%04x" % t) for t in a))
    if op.code in (5, 6):
        # (choice, handler) pairs; a choice value with 0x1000 set removes it instead (op_05 @0x3342)
        pairs = []
        for i in range(0, len(a) - 1, 2):
            c = constant(a[i])
            who = ("choice %d" % (c & 0xFFF) + (" off" if c & 0x1000 else "")) if c is not None \
                else "<%s>" % var_name(a[i])
            pairs.append("%s -> %s" % (who, (labels or {}).get(a[i + 1], "%04x" % a[i + 1])))
        return "%s %s" % (op.name, ", ".join(pairs))
    if op.code == 12 and a:
        return "select by %s among %s (picks the next op's operand)" % (
            var_name(a[0]), ", ".join(map(var_name, a[1:])))
    if op.code == 19 and a:
        return "%s = %s" % (", ".join(map(var_name, a[1:])), var_name(a[0]))
    if op.code in (13, 14, 23):
        return op.name + (" %d" % a[0] if a else "")
    if op.code in (20, 21, 22):
        sym = {20: "+=", 21: "-=", 22: "="}[op.code]
        return "%s %s %d" % (var_name(a[0]), sym, a[1])
    if op.code in (0, 1):
        return "%s = %s" % (", ".join(map(var_name, a)), "true" if op.code == 0 else "false")
    if op.code in (17, 18):
        return "%s %s" % (", ".join(map(var_name, a)), "++" if op.code == 17 else "--")
    if op.code == 7 and len(a) >= 2:
        return "%s = %s" % (var_name(a[0]), var_name(a[1]))
    if op.code in (3, 4) and a:
        sym = "+" if op.code == 3 else "-"
        return "%s %s= %s" % (var_name(a[0]), sym, (" %s " % sym).join(map(var_name, a[1:])))
    if op.code == 15 and len(a) == 2:
        return "%s = random(%s)" % (var_name(a[1]), var_name(a[0]))
    return "%s %s" % (op.name, ", ".join(map(var_name, a)))


def listing(script, text=None, out=None):
    """Write a readable listing of the whole script. Returns the lines if out is None."""
    lines = []
    labels = {off: "event%d" % n for n, off in script.events().items()}
    for b in script.blocks.values():
        for op in b.ops:
            if op.code in (5, 6):
                for i in range(0, len(op.args) - 1, 2):
                    c = constant(op.args[i])
                    if c is not None:
                        labels.setdefault(op.args[i + 1], "choice%d_%04x" % (c & 0xFFF, op.args[i + 1]))
    for t in sorted(script.jump_targets()):
        labels.setdefault(t, "L%04x" % t)
    for n, (s, e, blocks) in enumerate(script.sections):
        lines.append("")
        lines.append("; ===== section %d  %04x-%04x  (%d blocks)" % (n, s, e, len(blocks)))
        depth = 0
        for b in blocks:
            if b.offset in labels:
                lines.append("%s:" % labels[b.offset])
            pre = "%04x " % b.offset
            if b.header & ENDIF:
                depth = max(0, depth - 1)
                lines.append(pre + "  " * (depth + 1) + "endif")
                pre = " " * 5
            if b.header & ELSE:
                depth = max(0, depth - 1)
                lines.append(pre + "  " * (depth + 1) +
                             ("else if " + _cond_text(b.conds) if b.header & IF else "else"))
                depth += 1
            elif b.header & IF:
                lines.append(pre + "  " * (depth + 1) + "if " + _cond_text(b.conds))
                depth += 1
            elif not b.header & ENDIF:
                if not b.ops:
                    lines.append(pre.rstrip())
            else:
                pre = " " * 5
            if b.header & (IF | ELSE):
                pre = " " * 5
            pad = "  " * (depth + 1)
            for op in b.ops:
                lines.append("%s%s%s" % (pre, pad, op_text(op, text, labels)))
                pre = " " * 5
            if b.error:
                lines.append("     %s!! %s" % (pad, b.error))
    if out is not None:
        out.write("\n".join(lines) + "\n")
        return None
    return lines
