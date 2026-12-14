"""Rewind: look back over what happened in this chapter, and (the port's own addition) play on
from an earlier moment.

The original (KGBPRG @0x5b4b) keeps a 1 KB log of what was shown (lines, moves, rooms) from
the start of the chapter (@0x16a4) and in saved games. The rewind button sets the game aside,
replays the log a step at a time with the panel's back and forward halves (cursor bank frame
14 at 262,182, @0x5c84) and puts the present back on any other click (@0x5c28): the past can
only be watched.

The port keeps a journal of moments instead, the whole chapter long:
  - a line: a line of text as it was shown, with the scene behind it;
  - a turn: the game waiting for the player, after an action and its lines. A turn keeps the
    game's state as a saved game does, so play can go on from it ("Continue from here").
"""
import pickle
import zlib

LIMIT = 4000                       # moments kept; the oldest go first


class Moment:
    __slots__ = ("scene", "dark", "clock", "line", "speaker", "_state", "backtrack")

    def __init__(self, scene, dark, clock, line=None, speaker=0, state=None, backtrack=None):
        self.scene, self.dark, self.clock = scene, dark, clock
        self.line, self.speaker = line, speaker
        self._state = zlib.compress(pickle.dumps(state), 1) if state is not None else None
        self.backtrack = backtrack

    @property
    def resumable(self):
        return self._state is not None

    def state(self):
        return pickle.loads(zlib.decompress(self._state)) if self._state else None

    def kept(self):
        """For a saved game: what was shown, without the state (too big to keep in every save)."""
        return (self.scene[0], sorted(self.scene[1].items()), self.dark, tuple(self.clock),
                self.line, self.speaker)

    @classmethod
    def from_kept(cls, t):
        room, here, dark, clock, line, speaker = t
        return cls((room, dict(here)), dark, clock, line, speaker)


class Journal:
    def __init__(self):
        self.moments = []
        self._last_turn = None     # the scene of the last turn, to skip a turn where nothing changed

    def reset(self, moments=()):
        self.moments = list(moments)
        last = self.moments[-1] if self.moments else None
        self._last_turn = (last.scene[0], tuple(sorted(last.scene[1].items()))) \
            if last and last.line is None else None

    def __len__(self):
        return len(self.moments)

    def __getitem__(self, i):
        return self.moments[i]

    def add(self, m):
        self.moments.append(m)
        if len(self.moments) > LIMIT:
            del self.moments[:len(self.moments) - LIMIT]

    def line(self, scene, dark, clock, text, speaker):
        self.add(Moment(scene, dark, clock, str(text), speaker))

    def turn(self, scene, dark, clock, state, backtrack, changed):
        """The game waits for the player. Kept when something was said since the last turn or
        the scene changed (a wait where nothing happens adds nothing). `state` is called only
        when the turn is kept."""
        key = (scene[0], tuple(sorted(scene[1].items())))
        if not changed and key == self._last_turn:
            return False
        self._last_turn = key
        self.add(Moment(scene, dark, clock, state=state(), backtrack=backtrack))
        return True

    def cut(self, i):
        """Play goes on from moment i: everything after it is gone."""
        self.reset(self.moments[:i + 1])

    def kept(self):
        return [m.kept() for m in self.moments]
