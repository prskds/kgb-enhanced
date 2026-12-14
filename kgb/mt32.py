"""The MT-32 music of KGB: the .M32 tunes, played the way the game's MIDI driver (KGBMID) plays
them, sent to a MIDI output device.

The floppy release plays these when its MIDI driver is chosen (KGBPRG @0x1f83: driver 3 picks
the four-tune table at DS 0x648 in place of the six AdLib tunes); the CD release ships the same
files but no longer plays them. A tune (.M32, decompressed like the .SQX tunes) has the AdLib
tunes' layout: a u16 size, nine track offsets, loop bar / end bar / loop count / tempo at +0x2c,
then the tracks. The events are MIDI with the channel in the status byte; the driver sends them
to an MPU-401 as they are, using the MT-32's built-in sounds (it sends no SysEx):

    status & 0x70   data read      sent
    0x00, 0x10      2 + delay      status, note, velocity
    0x20            1 + delay      nothing
    0x30            2 + delay      status, controller, value (volume 7 scaled by the master volume)
    0x40, 0x50      1 + delay      status, value
    0x60            2 + delay      status, lsb, msb
    0x70            -              end of the track; the end of track 0 ends the tune

Timing, loops and delays are the AdLib driver's (kgb/adlib.py): one tick each time the 8.8
accumulator's high byte wraps, 200.3 timer interrupts a second.

A real MT-32 (or an emulator's MIDI driver, such as Munt) gets the program numbers as they are.
Any other synthesizer (Windows' own General MIDI synth) gets them mapped to the nearest General
MIDI sounds and its pitch bend range set to the MT-32's 12 semitones."""
import struct
import threading
import time

from .adlib import ISR_HZ

# KGBPRG (floppy) DS 0x648: the jukebox when the MIDI driver plays (@0x1f83 counts 1..4)
M32_TUNES = ("BUROKRAT", "KURSK", "GOULAG", "PARADISE")
MASTER = 0xE6                 # KGBMID's master volume at start ([0x13f])
MT32_NAMES = ("MT-32", "MT32", "MUNT", "LAPC", "CM-32", "CM32", "CM-64", "CM64")

# The MT-32's 128 built-in sounds, each to the nearest General MIDI program (our own mapping,
# by the MT-32's sound names: piano, organ, strings, brass, ...)
MT32_TO_GM = (
    0, 1, 0, 4, 5, 4, 5, 3, 16, 17, 18, 18, 19, 19, 20, 21,          # pianos, organs, accordion
    6, 6, 6, 7, 7, 7, 8, 8, 62, 63, 62, 63, 38, 39, 38, 39,          # harpsi, clavi, celesta, syn brass/bass
    88, 89, 52, 98, 97, 99, 14, 85, 14, 96, 68, 101, 86, 103, 88, 80,  # fantasy .. square wave
    48, 48, 49, 45, 40, 40, 42, 42, 43, 46, 46, 24, 25, 26, 27, 104,   # strings, harp, guitars, sitar
    32, 32, 33, 34, 36, 37, 35, 35, 73, 73, 72, 72, 74, 75, 64, 65,    # basses, flutes, recorder, sax
    66, 67, 71, 71, 68, 69, 70, 22, 56, 56, 57, 57, 60, 60, 58, 61,    # sax, reeds, harmonica, brass
    61, 11, 11, 12, 112, 9, 14, 13, 12, 107, 109, 77, 78, 78, 76, 76,  # brass, mallets, bells, koto ..
    47, 117, 118, 118, 118, 116, 116, 119, 115, 112, 55, 124, 123, 80, 98, 75)  # percussion, effects


class Sequencer:
    """The driver's state for one tune: `isr()` runs one timer interrupt and returns the MIDI
    messages (tuples of 2 or 3 bytes) it sends; `ended` once the tune has played (once)."""

    def __init__(self, d, repeats=1):
        self.d = d
        offs = struct.unpack_from("<9H", d, 2)
        self.loop_start, self.loop_end, self.loop_count, self.tempo = struct.unpack_from("<4H", d, 0x2C)
        self.ch = []
        for o in offs:
            c = dict(count=0xFFFF, ptr=(2 + o) if o else 0)
            if c["ptr"]:
                c["count"] = self._delay(c) + 1
            self.ch.append(c)
        self.bar, self.beat = 1, 0x60
        self.loops = 0
        self.saved = None
        self.acc = 0
        self.repeats = repeats        # [0x13a]: the start call's count (the game gives 1); 0 forever
        self.volume = [127] * 16      # each channel's own volume (controller 7) before the master's
        self.master = MASTER
        self.ended = False
        self.out = []

    def _delay(self, c):
        d, i, v = self.d, c["ptr"], 0
        while True:
            b = d[i]
            i += 1
            v = (v << 7) | (b & 0x7F)
            if not b & 0x80:
                break
        c["ptr"] = i
        return min(v, 0xFFFF)

    def isr(self):
        self.out = []
        hi = ((self.acc >> 8) - 1) & 0xFF
        self.acc = (hi << 8) | (self.acc & 0xFF)
        if hi & 0x80 and not self.ended:
            self.acc = (self.acc + self.tempo) & 0xFFFF
            self._tick()
        return self.out

    def _tick(self):
        self._loop_check()
        tracks = self.ch
        for k, c in enumerate(tracks):
            if self.ended or self.ch is not tracks:   # the tune ended, or started over
                break
            c["count"] -= 1
            while c["count"] == 0 and c["ptr"] and not self.ended and self.ch is tracks:
                self._event(k, c)
            c["count"] &= 0xFFFF
        self.beat -= 1
        if not self.beat:
            self.beat = 0x60
            self.bar += 1

    def _loop_check(self):
        if self.loops == 0:
            if self.bar == self.loop_start and self.beat == 0x60:
                self.saved = [(c["count"], c["ptr"]) for c in self.ch]
                self.loops = (self.loop_count - 1) & 0xFFFF
        elif self.bar == self.loop_end:
            self.loops -= 1
            for c, (n, p) in zip(self.ch, self.saved):
                c["count"], c["ptr"] = n, p
            self.bar = self.loop_start

    def _event(self, k, c):
        d = self.d
        if c["ptr"] + 2 > len(d):                       # ran off the data: the track ends
            st, a = 0xFF, 0
        else:
            st, a = d[c["ptr"]], d[c["ptr"] + 1]
        c["ptr"] += 2
        kind = (st >> 4) & 7
        if kind == 7:                                   # end of the track
            c["count"], c["ptr"] = 0xFFFF, 0
            if k == 0:
                self._track0_end()
            return
        b = None
        if kind in (0, 1, 3, 6):
            b = d[c["ptr"]]
            c["ptr"] += 1
        c["count"] = self._delay(c)
        if kind == 2:                                   # key pressure: not sent
            return
        if kind == 3 and a == 7:                        # volume: kept, sent under the master's
            self.volume[st & 15] = b
            b = (self.master * b) >> 8
        self.out.append((st, a) if b is None else (st, a, b))

    def _track0_end(self):
        """@0x0335: count the plays down; at 0 the tune stops (all notes off), else it starts
        again from the top (0 at the start: forever)."""
        self.repeats -= 1
        if self.repeats == 0:
            self.ended = True
            for c in self.ch:
                c["count"] = 0xFFFF
            self.out += silence()
            return
        if self.repeats < 0:
            self.repeats = 0
        out, acc, volume = self.out, self.acc, self.volume
        self.__init__(self.d, self.repeats)
        self.out, self.acc, self.volume = out, acc, volume


def silence():
    """KGBMID @0x0407: for the ten channels, all notes off and the pitch bend centred."""
    out = []
    for ch in range(10):
        out += [(0xB0 | ch, 0x7B, 0), (0xE0 | ch, 0, 0x40)]
    return out


# The port's own addition: each tune's level (dB), so the four MIDI tunes play equally loud
# (about -21 dB on Windows' own synth, over each tune's first minute; the tunes set no volume of
# their own). Louder would clip that synth: at full volume its peaks already reach full scale.
MIDI_TRIM_DB = {"BUROKRAT": -5.4, "KURSK": -2.4, "GOULAG": -5.0, "PARADISE": -4.9}


def channel_volume(trim_db=0.0):
    """Every channel's volume (controller 7) set for a level of trim_db below full (General MIDI
    synths follow 40 log10(v / 127) dB), and its expression at full."""
    v = max(1, min(127, round(127 * 10 ** (trim_db / 40))))
    out = []
    for ch in range(16):
        out += [(0xB0 | ch, 7, v), (0xB0 | ch, 11, 127)]
    return out


def is_mt32(name):
    n = name.upper()
    return any(m in n for m in MT32_NAMES)


def gm_setup():
    """For a General MIDI synth: the MT-32's pitch bend range (12 semitones) on every channel."""
    out = []
    for ch in range(16):
        out += [(0xB0 | ch, 101, 0), (0xB0 | ch, 100, 0), (0xB0 | ch, 6, 12), (0xB0 | ch, 38, 0),
                (0xB0 | ch, 101, 127), (0xB0 | ch, 100, 127)]
    return out


def to_gm(msg):
    """An MT-32 message for a General MIDI synth: program changes mapped to GM sounds
    (the rhythm channel, 10, is left alone)."""
    st = msg[0]
    if st & 0xF0 == 0xC0 and st & 15 != 9:
        return (st, MT32_TO_GM[msg[1] & 0x7F])
    return msg


class Output:
    """A MIDI output device (pygame.midi), the MT-32 if one is found (a real one or an
    emulator's driver), else the system's default synth. `None` from open() when there is none."""

    def __init__(self, port, name):
        self.port, self.name = port, name
        self.native = is_mt32(name)

    @classmethod
    def open(cls):
        try:
            import pygame.midi as pm
            if not pm.get_init():
                pm.init()
            outs = [(i, pm.get_device_info(i)) for i in range(pm.get_count())]
            outs = [(i, info[1].decode("latin-1", "replace")) for i, info in outs if info[3]]
            if not outs:
                return None
            pick = next(((i, n) for i, n in outs if is_mt32(n)), None)
            if pick is None:
                default = pm.get_default_output_id()
                pick = next(((i, n) for i, n in outs if i == default), outs[0])
            return cls(pm.Output(pick[0]), pick[1])
        except Exception:
            return None

    def send(self, msgs):
        for m in msgs:
            if not self.native:
                m = to_gm(m)
            self.port.write_short(*m)

    def close(self):
        try:
            self.port.close()
        except Exception:
            pass


class Player:
    """Plays one tune on its own thread, in time with the game's timer rate; `done` once it has
    played through."""

    def __init__(self, data, out, trim_db=0.0):
        self.seq = Sequencer(data)
        self.trim_db = trim_db
        self.out = out
        self.done = False
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="mt32", daemon=True)
        self._thread.start()

    def _run(self):
        out, seq = self.out, self.seq
        out.send(silence() + ([] if out.native else gm_setup()) + channel_volume(self.trim_db))
        t0, n = time.perf_counter(), 0
        while not self._stop.is_set() and not seq.ended:
            due = int((time.perf_counter() - t0) * ISR_HZ)
            if due - n > ISR_HZ:                      # far behind (the machine stalled): skip ahead
                n = due - 1
            while n < due and not seq.ended:
                out.send(seq.isr())
                n += 1
            self._stop.wait(0.002)
        if not self._stop.is_set():
            self.done = True

    def stop(self):
        self._stop.set()
        self._thread.join(0.5)
        self.out.send(silence())
