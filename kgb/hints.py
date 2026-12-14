"""Hints: a word from Rukov's father when the player is stuck, shown as red narration.

Conspiracy (the CD release) has its own hint system, and the port plays it from the player's
files:
- each chapter script's section 2 answers verb 40 on the room with the number of the hint
  that fits the game as it stands (`return n`), or 255 when the player needs no help;
- THx1.SQX .. THx4.SQX (x = the language letter: A, D, F, S) hold each chapter's hints, a
  table of word offsets (from 0x100 below the start) then 0-terminated texts; hint n is
  text n;
- THxH.SQX holds the replies for 255, from "You're doing fine. Push on." to "Stop bothering
  me"; each ask without a hint gets the next one (the last repeats), a hint starts them over.
(The original shows the father on film, HELP.BGF; the port shows the words.)

The floppy and beta releases have neither the routine nor the texts, so they have no hints."""

import struct

from . import vm as V
from .cryo import decompress_a

HINT_VERB = 40
NO_HINT = 255


def parse_texts(data):
    """A TH*.SQX file: word offsets counted from 0x100 below the file's start (the first one is
    0x100 + the table's size), then the texts."""
    d, _ = decompress_a(data, 2)
    n = (struct.unpack_from("<H", d, 0)[0] - 0x100) // 2
    out = []
    for k in range(n):
        o = struct.unpack_from("<H", d, 2 * k)[0] - 0x100
        end = d.find(b"\0", o)
        out.append(d[o:end if end >= 0 else len(d)].decode("latin1").replace("^", " ").strip())
    return out


class Hints:
    def __init__(self, game):
        self.game = game
        self._texts = {}
        self.nudges = 0                   # asks in a row that found no hint

    def _file(self, lang, part):
        for letter in (lang, "A"):        # chapter 1's U (US) script shares the A texts
            name = "TH%s%s.SQX" % (letter, part)
            if letter and self.game.has(name):
                return name
        return None

    def texts(self, lang, part):
        key = (lang, part)
        if key not in self._texts:
            name = self._file(lang, part)
            self._texts[key] = parse_texts(self.game.read(name)) if name else []
        return self._texts[key]

    def available(self, chapter, lang):
        return bool(self.texts(lang, str(chapter)))

    def number(self, eng):
        """Ask the chapter script which hint fits now (verb 40 on the room, section 2). It runs
        on a copy of the game state: nothing it touches stays changed, nothing is said."""
        m = eng.vm
        saved = bytes(m.data)
        said = len(eng.messages)
        try:
            m.data[m.cur + V.CUR_CHR] = 0          # no conversation starts from the end code
            code = m.act(HINT_VERB, V.ROOM, m.room)
        except Exception:
            code = None
        finally:
            m.data[:] = saved
            del eng.messages[said:]
        return code

    def ask(self, eng):
        """The text to show now."""
        if not self.available(eng.chapter, eng.lang):
            return ("No hints here: only Conspiracy, the CD release, carries them.")
        n = self.number(eng)
        hints = self.texts(eng.lang, str(eng.chapter))
        if n and n != NO_HINT and n < len(hints) and hints[n]:
            self.nudges = 0
            return hints[n]
        nudges = self.texts(eng.lang, "H")
        if not nudges:
            return "You are on the right track. Keep going."
        self.nudges += 1
        return nudges[min(self.nudges, len(nudges) - 1)]
