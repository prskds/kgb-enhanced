"""Dialogue text: .WRQ word dictionary + .PHZ bit-packed phrase table (see docs/FORMATS.md).

Two variants, told apart by the dictionary header (first page offset):
- KGB 1992 (0x20, 16 pages): word refs of 12 / 6 bits, prefix `1` = 12-bit word, `00` = 6-bit.
- Conspiracy (0x2e, up to 23 pages): word refs of 13 / 7 bits, prefix `1` = 7-bit word, `00` = 13-bit;
  dictionary words may embed an earlier word (byte < 0x20). Decoder: CSPPRG.EXE (unpacked) @0x53d8.
"""
import re
import struct

from .cryo import decompress_a, DecodeError

PUNCT = " .!,#:?-\\s;^"   # 4-bit punctuation codes; >= 12 ends the phrase
PUNCT_CSP = " .!,#:?-\\&;^"  # Conspiracy: code 9 is '&'
# POLB font code points that are accented letters in the French files.
FR_ACCENTS = {"{": "é", "}": "è", "[": "à", "`": "û", "|": "ê", "~": "î", "_": "ù", "]": "â", "@": "ï"}


def _french(text):
    t = "".join(FR_ACCENTS.get(c, c) for c in text)
    return re.sub(r"(\w)' ", r"\1'", t)   # the game drops the space after an elision apostrophe


class _End(DecodeError):
    """The file ended inside a phrase."""


class _Bits:
    def __init__(self, data, pos):
        self.d, self.p, self.buf = data, pos, 1

    def bit(self):
        b = self.buf & 1
        self.buf >>= 1
        if self.buf == 0:
            try:
                nb = self.d[self.p]
            except IndexError:
                raise _End("phrase ran past end of file")
            self.p += 1
            self.buf = 0x80 | (nb >> 1)
            b = nb & 1
        return b

    def bits(self, n):
        v = 0
        for _ in range(n):
            v = (v << 1) | self.bit()
        return v


class PhraseBook:
    """All phrases of one chapter/language, decoded on demand."""

    def __init__(self, wrq_bytes, phz_bytes, lang="A"):
        self.lang = lang
        self.words, _ = decompress_a(wrq_bytes, 2)
        npages = struct.unpack("<H", self.words[:2])[0] // 2
        self.pages = list(struct.unpack("<%dH" % npages, self.words[:2 * npages]))
        self.conspiracy = npages > 16
        if self.conspiracy:
            self.long_bits, self.short_bits, self.mask, self.punct = 13, 7, 0x1FFF, PUNCT_CSP
        else:
            self.long_bits, self.short_bits, self.mask, self.punct = 12, 6, 0xFFF, PUNCT
        self.phz = phz_bytes
        first = struct.unpack("<H", phz_bytes[:2])[0]
        self.table = list(struct.unpack("<%dH" % (first // 2), phz_bytes[:first]))

    def __len__(self):
        return len(self.table)

    def _word(self, ref):
        page, idx = ref >> 8, ref & 0xFF
        pos = self.pages[page]
        w = self.words
        for _ in range(idx):
            while w[pos] < 0x80:
                pos += 1
            pos += 1
        out = bytearray()
        stack = []                       # return positions for embedded words (Conspiracy)
        while True:
            b = w[pos]
            pos += 1
            if self.conspiracy and b < 0x20:
                # embed the word that starts after the (b+1)-th word end before this byte
                if len(stack) > 8:
                    raise DecodeError("embedded word nesting too deep")
                t, ends = pos - 1, 0
                while ends < b + 1:
                    t -= 1
                    if t < self.pages[0]:
                        raise DecodeError("embedded word before dictionary start")
                    if w[t] & 0x80:
                        ends += 1
                stack.append(pos)
                pos = t + 1
                continue
            if b & 0x7F:
                out.append(b & 0x7F)
            if b & 0x80:
                if not stack:
                    break
                pos = stack.pop()
        return out.decode("latin1")

    def get(self, i, with_commands=False):
        """Decode phrase i. Placeholders appear as <ffc>-style tokens (filled at runtime by the game).
        An unused slot is empty: the German files of chapters 3 and 4 point them at offset 0 (the
        other languages at a filler phrase)."""
        if not self.used(i):
            return ("", []) if with_commands else ""
        return self.at(self.table[i], with_commands)

    def used(self, i):
        """Whether phrase slot i holds a phrase (its offset lies past the offset table)."""
        return self.table[i] >= 2 * len(self.table)

    def at(self, offset, with_commands=False, inline=False):
        """Decode the phrase bitstream at a byte offset in the PHZ file. Choice texts (dialogue
        answers, actions) are stored after the indexed phrases and referenced this way. With
        `inline`, command tokens stay in the text as {cmd:xxxx} (KGBPRG 0x3f6e prints a
        variable there: 0x10ad + k a saved game's description, other refs as a number)."""
        B = _Bits(self.phz, offset)
        out, cmds = [], []

        mask = self.mask
        cmd, first_ph = mask - 6, mask - 5          # 0xff9 / 0xffa (1992), 0x1ff9 / 0x1ffa (Conspiracy)
        # A `1` bit selects this width, `00` the other one; `01` is punctuation.
        one, zero = ((self.short_bits, self.long_bits) if self.conspiracy
                     else (self.long_bits, self.short_bits))

        def word(nbits, space):
            cap = B.bit()
            ref = B.bits(nbits)
            if ref == cmd:                   # command token: 16 extra bits, a variable to print
                cmds.append(B.bits(16))
                if inline:
                    out.append("{cmd:%04x}" % cmds[-1])
                return "mid"
            if ref & mask >= first_ph:       # runtime placeholder
                out.append("<%03x>" % (ref & mask))
                return "after"
            w = self._word(ref & mask)
            if space:
                out.append(" ")
            out.append(w[:1].upper() + w[1:] if cap else w)
            return "after"

        # The last line of some files lacks its final byte (Conspiracy, chapter 2: the sleeper's
        # last "Zzz"; chapter 3, every edition): it ends where the file does.
        try:
            self._phrase(B, out, word, one, zero)
        except _End:
            pass
        text = "".join(out)
        if self.lang == "F":
            text = _french(text)
        return (text, cmds) if with_commands else text

    def _phrase(self, B, out, word, one, zero):
        """The words and punctuation of one phrase, added to `out` as they are read."""
        if B.bit():
            st = ("w", one, False)
        elif B.bit() == 0:
            st = ("w", zero, False)
        else:
            st = ("p",)
        for _ in range(600):
            if st[0] == "w":
                st = (word(st[1], st[2]),)
            elif st[0] in ("after", "mid"):
                sp = st[0] == "after"
                if B.bit():
                    st = ("w", one, sp)
                elif B.bit():
                    st = ("p",)
                else:
                    st = ("w", zero, sp)
            else:
                v = B.bits(4)
                if v >= 12:
                    break
                ch = self.punct[v]
                out.append({"\\": "'s", "^": "\n", "#": "…"}.get(ch, ch))
                if ch in (" ", "^", "-"):
                    st = ("mid",)
                elif B.bit():
                    st = ("w", one, True)
                elif B.bit() == 0:
                    st = ("w", zero, True)
                else:
                    st = ("p",)

    def all(self):
        for i in range(len(self)):
            try:
                t = self.get(i)
            except (DecodeError, IndexError):
                t = ""
            yield i, t
