"""The AdLib music of KGB / Conspiracy, played without the card: the game's own driver logic
(KGBADL) feeding a software model of the OPL2 (YM3812) chip.

A tune (.SQX, decompressed) holds a u16 size, then nine track offsets (one track per FM
channel), loop bar / end bar / loop count / tempo at +0x2c, the tracks (MIDI-like events with
variable-length delays; pitch bend has one data byte), and after `size` the 40-byte
instrument definitions. The driver runs off the game's 200.3 Hz timer: an 8.8 accumulator adds
the tempo, and a tick happens each time its high byte wraps.

The chip model is a floating-point approximation (sine/half/abs/quarter waves, two-operator FM
or additive, feedback, attack/decay/sustain/release, key scaling, tremolo, vibrato); it is not
bit exact, but sounds like the card.

Two sounds: "original" is the card as it was, in mono; "enhanced" (the default) is the port's own
richer version: each of the nine voices given its own place left to right (the lowest two in the
middle), and every voice doubled by a second chip tuned 6 cents sharp, the two copies pulled apart
left and right. The notes and instruments are the game's; only the mix is new."""
import array
import math
import struct

RATE = 44100
ISR_HZ = 1193182 / 0x1745                # the game's timer interrupt, about 200.3 Hz
BLK = 16                                 # envelope / LFO update period, in samples

# The order the game plays its tunes in (KGBPRG pointer table DS 0x58a, index [0x549] counting
# 1..6 from 0, @0x1b87); a new tune starts when the last one ends (@0x000f, flag [0x3a5]).
TUNES = ("GORBI2", "GOULAG", "KURSK", "PARADISE", "MACHINE", "BUROKRAT")

# ---------------------------------------------------------------- OPL2 model
MULT = [0.5, 1, 2, 3, 4, 5, 6, 7, 8, 8, 10, 10, 12, 12, 15, 15]
KSL_ROM = [0, 9, 12, 13.875, 15, 16.125, 16.875, 17.625, 18, 18.75, 19.125, 19.5, 19.875,
           20.25, 20.625, 21]
KSL_MUL = [0, 0.5, 0.25, 1]              # register bits 7-6: off, 3, 1.5, 6 dB an octave
SLOT_CH = {}                             # register slot -> (channel, 0 modulator / 1 carrier)
for _ch, (_m, _c) in enumerate(zip((0, 1, 2, 8, 9, 10, 16, 17, 18), (3, 4, 5, 11, 12, 13, 19, 20, 21))):
    SLOT_CH[_m] = (_ch, 0)
    SLOT_CH[_c] = (_ch, 1)


def _waves():
    s = [math.sin(2 * math.pi * i / 1024) for i in range(1024)]
    half = [v if i < 512 else 0.0 for i, v in enumerate(s)]
    absw = [abs(v) for v in s]
    quarter = [abs(v) if (i & 511) < 256 else 0.0 for i, v in enumerate(s)]
    return [s, half, absw, quarter]


WAVES = _waves()
DB_AMP = [10 ** (-(i / 8) / 20) for i in range(96 * 8)] + [0.0]


def _attack_ms(r):
    return 2826.24 / 2 ** (r - 1)


def _decay_ms(r):
    return 39280.64 / 2 ** (r - 1)


class _Op:
    def __init__(self):
        self.r20 = self.r40 = self.r60 = self.re0 = 0
        self.r80 = 0xFF
        self.env = 96.0
        self.stage = 4                    # 0 attack 1 decay 2 sustain 3 release 4 off
        self.phase = 0.0
        self.o1 = self.o2 = 0.0

    def rates(self, fnum, block):
        rof = block * 2 + ((fnum >> 8) & 1)
        if not self.r20 & 0x10:
            rof >>= 2
        per_ms = RATE / 1000

        def scale(r, base):
            if r == 0:
                return None
            return base(r) / (1 + min(rof, 3 if r < 15 else 0) / 4) * per_ms

        ar = self.r60 >> 4
        if ar == 15:
            self.ka = 0.0                 # instant
        elif ar == 0:
            self.ka = 1.0                 # never
        else:
            self.ka = math.exp(-6.17 / scale(ar, _attack_ms) * BLK)
        dn = scale(self.r60 & 15, _decay_ms)
        rn = scale(self.r80 & 15, _decay_ms)
        self.dstep = 96 / dn * BLK if dn else 0.0
        self.rstep = 96 / rn * BLK if rn else 0.0
        sl = self.r80 >> 4
        self.sl = 96.0 if sl == 15 else sl * 3.0
        ksl = max(0.0, KSL_ROM[fnum >> 6] - 6 * (7 - block)) * KSL_MUL[self.r40 >> 6]
        self.base = (self.r40 & 0x3F) * 0.75 + ksl
        self.inc = fnum * 49716 / 2 ** (20 - block) * MULT[self.r20 & 15] / RATE * 1024
        self.wave = WAVES[self.re0 & 3]

    def step_env(self):
        st = self.stage
        if st == 0:
            self.env *= self.ka
            if self.env < 0.1:
                self.env = 0.0
                self.stage = 1
        elif st == 1:
            self.env += self.dstep
            if self.env >= self.sl:
                self.env = self.sl
                self.stage = 2
        elif st == 2:
            if not self.r20 & 0x20:
                self.env += self.rstep
        elif st == 3:
            self.env += self.rstep
        if self.env >= 96:
            self.env = 96.0
            if st >= 2:
                self.stage = 4


class Chip:
    def __init__(self, detune=1.0):
        self.detune = detune              # all frequencies scaled by this (a doubling chip)
        self.ops = [[_Op(), _Op()] for _ in range(9)]
        self.a0 = [0] * 9
        self.b0 = [0] * 9
        self.c0 = [0] * 9
        self.dirty = set(range(9))
        self.t = 0                        # samples rendered (for the LFOs)

    def write(self, reg, val):
        hi, lo = reg & 0xE0, reg & 0x1F
        if hi in (0x20, 0x40, 0x60, 0x80, 0xE0) and lo in SLOT_CH:
            ch, k = SLOT_CH[lo]
            setattr(self.ops[ch][k], "r%02x" % hi, val)
            self.dirty.add(ch)
        elif 0xA0 <= reg <= 0xA8:
            self.a0[reg - 0xA0] = val
            self.dirty.add(reg - 0xA0)
        elif 0xB0 <= reg <= 0xB8:
            ch = reg - 0xB0
            was = self.b0[ch] & 0x20
            self.b0[ch] = val
            if val & 0x20 and not was:                    # key on
                for op in self.ops[ch]:
                    op.stage = 0
                    op.phase = 0.0
                    if op.r60 >> 4 == 15:
                        op.env = 0.0
                        op.stage = 1
            elif was and not val & 0x20:                  # key off
                for op in self.ops[ch]:
                    if op.stage < 3:
                        op.stage = 3
            self.dirty.add(ch)
        elif 0xC0 <= reg <= 0xC8:
            self.c0[reg - 0xC0] = val

    def silent(self):
        return all(op.stage == 4 for ch in self.ops for op in ch)

    def render(self, buf, pos, n, right=None, pan=None):
        """Add n samples of all nine channels into buf (floats) from pos. In stereo, buf is the
        left side, `right` the right, and pan[ch] the (left, right) gain of each channel."""
        for ch in list(self.dirty):
            fnum = self.a0[ch] | ((self.b0[ch] & 3) << 8)
            block = (self.b0[ch] >> 2) & 7
            for op in self.ops[ch]:
                op.rates(fnum, block)
                op.inc *= self.detune
        self.dirty.clear()
        t0 = self.t
        self.t += n
        for ch in range(9):
            m, c = self.ops[ch]
            fb = (self.c0[ch] >> 1) & 7
            additive = self.c0[ch] & 1
            if c.stage == 4 and (not additive or m.stage == 4):
                continue
            fbk = 2 ** (fb + 4) / 2 if fb else 0.0
            wm, wc = m.wave, c.wave
            i = 0
            while i < n:
                k = min(BLK, n - i)
                t = (t0 + i) / RATE
                am = 0.5 * (1 - math.cos(2 * math.pi * 3.7 * t))     # 1 dB tremolo
                vib = 1 + 0.004 * math.sin(2 * math.pi * 6.1 * t)    # 7 cent vibrato
                m.step_env()
                c.step_env()
                am_m = DB_AMP[min(768, int((m.env + m.base + (am if m.r20 & 0x80 else 0)) * 8))]
                am_c = DB_AMP[min(768, int((c.env + c.base + (am if c.r20 & 0x80 else 0)) * 8))]
                im = m.inc * (vib if m.r20 & 0x40 else 1)
                ic = c.inc * (vib if c.r20 & 0x40 else 1)
                pm, pc, o1, o2 = m.phase, c.phase, m.o1, m.o2
                j = pos + i
                if right is not None:
                    gl, gr = pan[ch]
                    if additive:
                        for _ in range(k):
                            pm += im
                            o1, o2 = am_m * wm[int(pm + (o1 + o2) * fbk) & 1023], o1
                            pc += ic
                            v = o1 + am_c * wc[int(pc) & 1023]
                            buf[j] += v * gl
                            right[j] += v * gr
                            j += 1
                    else:
                        for _ in range(k):
                            pm += im
                            o1, o2 = am_m * wm[int(pm + (o1 + o2) * fbk) & 1023], o1
                            pc += ic
                            v = am_c * wc[int(pc + o1 * 4096) & 1023]
                            buf[j] += v * gl
                            right[j] += v * gr
                            j += 1
                elif additive:
                    for _ in range(k):
                        pm += im
                        o1, o2 = am_m * wm[int(pm + (o1 + o2) * fbk) & 1023], o1
                        pc += ic
                        buf[j] += o1 + am_c * wc[int(pc) & 1023]
                        j += 1
                else:
                    for _ in range(k):
                        pm += im
                        o1, o2 = am_m * wm[int(pm + (o1 + o2) * fbk) & 1023], o1
                        pc += ic
                        buf[j] += am_c * wc[int(pc + o1 * 4096) & 1023]
                        j += 1
                m.phase, c.phase, m.o1, m.o2 = pm % 1024, pc % 1024, o1, o2
                i += k


class Tee:
    """Register writes go to several chips (the enhanced sound's doubling chip)."""

    def __init__(self, chips):
        self.chips = chips

    def write(self, reg, val):
        for c in self.chips:
            c.write(reg, val)


class _NoChip:
    def write(self, reg, val):
        pass


# ---------------------------------------------------------------- KGBADL driver
MOD_OPS = (0, 1, 2, 8, 9, 10, 16, 17, 18)
CAR_OPS = (3, 4, 5, 11, 12, 13, 19, 20, 21)
FNUM = [0x157, 0x16C, 0x181, 0x198, 0x1B1, 0x1CB, 0x1E6, 0x203, 0x222, 0x243, 0x266, 0x28A, 0x157]
UP = [0x15, 0x15, 0x17, 0x19, 0x1A, 0x1B, 0x1D, 0x1F, 0x21, 0x23, 0x24, 0x25, 0x25]   # @0x184
DOWN = [0x13] + UP[:12]                                                                # @0x183
FINE = ([0, 5, 10, 15, 20], [0, 6, 12, 18, 24])                                        # @0x190, 0x195


def _sbyte(v):
    return v - 256 if v & 0x80 else v


class Driver:
    def __init__(self, d, chip):
        self.d, self.chip = d, chip
        size = struct.unpack_from("<H", d, 0)[0]
        self.bank = d[size:]
        offs = struct.unpack_from("<9H", d, 2)
        self.loop_start, self.loop_end, self.loop_count, self.tempo = struct.unpack_from("<4H", d, 0x2C)
        for reg, val in ((0x01, 0x20), (0xBD, 0x00), (0x08, 0x40)):
            chip.write(reg, val)
        for op in MOD_OPS + CAR_OPS:
            chip.write(0x80 + op, 0xFF)
        self.ch = []
        for o in offs:
            c = dict(count=0xFFFF, ptr=(2 + o) if o else 0, patch=0xFF, note=0, sweep=0, sweep_n=0,
                     bend=0x40, step=0, freq=0, lev=0, base=0, vel=(0, 0), at=(0, 0), fbv=0, c0=0,
                     cur_c0=0, fbat=0, bendmode=0, transp=0)
            if c["ptr"]:
                c["count"] = self._delay(c) + 1
            self.ch.append(c)
        self.bar, self.beat = 1, 0x60
        self.loops = 0
        self.saved = None
        self.acc = 0
        self.ended = False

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
        """One timer interrupt."""
        hi = ((self.acc >> 8) - 1) & 0xFF
        self.acc = (hi << 8) | (self.acc & 0xFF)
        if hi & 0x80 and not self.ended:
            self.acc = (self.acc + self.tempo) & 0xFFFF
            self._tick()

    def _tick(self):
        self._loop_check()
        for k, c in enumerate(self.ch):
            c["count"] -= 1
            if c["count"] == 0:
                while c["count"] == 0 and c["ptr"]:
                    self._event(k, c)
            elif c["sweep"] and c["ptr"]:
                c["sweep"] -= 1
                c["bend"] = (c["bend"] + c["step"]) & 0xFF
                self._pitch(k, c, c["bend"])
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

    def _w(self, reg, val):
        self.chip.write(reg, val & 0xFF)

    def _event(self, k, c):
        d = self.d
        st, a = d[c["ptr"]], d[c["ptr"] + 1]
        c["ptr"] += 2
        kind = (st >> 4) & 7
        if kind == 1:                                   # note on
            vel = d[c["ptr"]]
            c["ptr"] += 1
            c["count"] = self._delay(c)
            self._velocity(k, c, vel)
            if c["note"]:
                self._w(0xA0 + k, 0)
                self._w(0xB0 + k, 0)
            note = (a + c["transp"]) & 0xFF
            c["note"] = note
            c["sweep"] = c["sweep_n"]
            c["bend"] = 0x40
            n = note - 24
            if not 0 <= n < 0x60:
                n = 0
            self._set_freq(k, c, FNUM[n % 12] | ((n // 12) << 10))
        elif kind == 0:                                 # note off
            c["ptr"] += 1
            c["count"] = self._delay(c)
            if c["note"] == (a + c["transp"]) & 0xFF:
                c["note"] = 0
                self._w(0xA0 + k, c["freq"] & 0xFF)
                self._w(0xB0 + k, c["freq"] >> 8)
        elif kind == 4:                                 # program
            c["count"] = self._delay(c)
            self._program(k, c, a)
        elif kind == 5:                                 # pressure
            c["count"] = self._delay(c)
            self._pressure(k, c, a)
        elif kind == 6:                                 # pitch bend (one data byte)
            c["count"] = self._delay(c)
            self._pitch(k, c, a)
        elif kind == 7:                                 # end of track
            c["count"] = 0xFFFF
            c["ptr"] = 0
            if k == 0:
                self.ended = True
                for j in range(9):
                    self._w(0xB0 + j, self.ch[j]["freq"] >> 8)
        else:                                           # Ax, Bx: ignored
            c["count"] = self._delay(c)

    def _set_freq(self, k, c, f):
        c["freq"] = f
        self._w(0xA0 + k, f & 0xFF)
        self._w(0xB0 + k, (f >> 8) | 0x20)

    def _program(self, k, c, prog):
        if c["patch"] == prog:
            return
        c["patch"] = prog
        p = self.bank[prog * 40:prog * 40 + 40]
        if len(p) < 40:
            return
        c["bendmode"], c["transp"] = p[0x21], p[0x22]
        lm = min(0x3F, p[0x0A]) | ((p[0x02] & 3) << 6)
        lc = min(0x3F, p[0x17]) | ((p[0x0F] & 3) << 6)
        c["base"] = lm | (lc << 8)
        c["vel"] = (_sbyte(p[0x1E]), _sbyte(p[0x1F]))
        c["at"] = (_sbyte(p[0x26]), _sbyte(p[0x27]))
        c["c0"] = ((p[0x04] << 1) | (~p[0x0E] & 1)) & 0xFF
        c["fbv"] = _sbyte(p[0x20])
        c["fbat"] = _sbyte(p[0x1B])
        c["cur_c0"] = c["c0"]
        c["sweep"], c["sweep_n"], c["step"] = 0, p[0x23], p[0x24]
        mod, car = MOD_OPS[k], CAR_OPS[k]
        s = p[2:]
        self._w(0xC0 + k, ((s[2] << 1) | (~s[0x0C] & 1)) & 0x0F)
        for op, o, wave in ((mod, s, s[0x1A]), (car, s[13:], s[0x1B])):
            self._w(0xE0 + op, wave & 3)
            self._w(0x40 + op, ((o[0] & 3) << 6) | min(0x3F, o[8]))
            self._w(0x60 + op, ((o[3] & 15) << 4) | (o[6] & 15))
            self._w(0x80 + op, ((o[4] & 15) << 4) | (o[7] & 15))
            self._w(0x20 + op, ((o[9] & 1) << 7) | ((o[10] & 1) << 6) | ((o[5] & 1) << 5)
                    | ((o[11] & 1) << 4) | (o[1] & 15))

    @staticmethod
    def _sens(sens, up, down, bits):
        """Velocity / pressure scaling: (128 - v) or v shifted by (bits - |sens|)."""
        v = up if sens > 0 else down
        sh = bits - abs(sens)
        return v >> sh if sh >= 0 else 0

    def _velocity(self, k, c, vel):
        base = c["base"]
        out = 0
        for half, op, sens in ((0, MOD_OPS[k], c["vel"][0]), (8, CAR_OPS[k], c["vel"][1])):
            b = (base >> half) & 0xFF
            if sens:
                add = self._sens(sens, 0x80 - vel, vel, 4)
                b = (b & 0xC0) | min(0x3F, (b & 0x3F) + add)
                self._w(0x40 + op, b)
            out |= b << half
        c["lev"] = out
        if c["fbv"]:
            v = (self._sens(c["fbv"], 0x80 - vel, vel, 6) & 0xFE) + c["c0"]
            if v > 0x0F:
                v = (v & 0x0F) | 0x0E
            c["cur_c0"] = v
            self._w(0xC0 + k, v)
        else:
            c["cur_c0"] = c["c0"]

    def _pressure(self, k, c, a):
        for half, op, sens in ((0, MOD_OPS[k], c["at"][0]), (8, CAR_OPS[k], c["at"][1])):
            if sens:
                b = (c["lev"] >> half) & 0xFF
                sub = self._sens(sens, a, 0x80 - a, 4)
                self._w(0x40 + op, (b & 0xC0) | max(0, (b & 0x3F) - sub))
        if c["fbat"]:
            v = (self._sens(c["fbat"], a, 0x80 - a, 6) & 0xFE) + c["cur_c0"]
            if v > 0x0F:
                v = (v & 0x0F) | 0x0E
            self._w(0xC0 + k, v)

    def _pitch(self, k, c, b):
        note = c["note"]
        if not note:
            return
        octave, semi = divmod((note - 0x18) & 0xFF, 12)
        up = b >= 0x40
        if c["bendmode"] == 0:
            amt = (b - 0x40 + 1) if up else (0x40 - b)
            shift, frac = amt >> 5, (amt & 31) << 3
        else:
            amt = (b - 0x40) if up else (0x40 - b)
            shift, frac = divmod(amt, 5)
        if up:
            semi += shift
            if semi >= 12:
                semi -= 12
                octave += 1
        else:
            semi -= shift
            if semi < 0:
                semi += 12
                octave -= 1
                if octave < 0:
                    octave, semi = 0, 0
        if c["bendmode"] == 0:
            delta = ((UP if up else DOWN)[semi] * frac) >> 8
        else:
            delta = FINE[semi >= 6][frac]
        f = FNUM[semi] + (delta if up else -delta)
        self._set_freq(k, c, (f & 0x3FF) | ((octave & 7) << 10))


SOUNDS = ("enhanced", "original")
DETUNE = 2 ** (6 / 1200)                  # the doubling chip: 6 cents sharp
SPREAD = 0.35                             # how far apart the two copies of a voice sit


def voice_places(data):
    """Where each of the nine voices sits, -1 left .. +1 right: by the average note it plays
    over the whole tune, the two lowest (the bass) in the middle, the others alternately left
    and right, the higher the wider."""
    sums = [[0, 0] for _ in range(9)]
    drv = Driver(data, _NoChip())
    set_freq = drv._set_freq

    def spy(k, c, f):
        if c["note"]:
            sums[k][0] += c["note"]
            sums[k][1] += 1
        set_freq(k, c, f)
    drv._set_freq = spy
    for _ in range(int(20 * 60 * ISR_HZ)):           # at most 20 minutes
        if drv.ended:
            break
        drv.isr()
    used = sorted((s / n, k) for k, (s, n) in enumerate(sums) if n)
    place = [0.0] * 9
    side = -1
    for rank, (_, k) in enumerate(used[2:]):
        place[k] = side * min(0.75, 0.3 + 0.1 * rank)
        side = -side
    return place


def _gains(p):
    """Constant-power pan (left, right): 1 on each side in the middle, sqrt(2) at one edge."""
    a = (max(-1.0, min(1.0, p)) + 1) * math.pi / 4
    return math.cos(a) * math.sqrt(2), math.sin(a) * math.sqrt(2)


class Limiter:
    """Keeps the loudest moments clean: when a timer period's peak would pass CEILING, the whole
    mix is turned down smoothly (not each sample bent, which would distort), and back up slowly
    after. It looks one period (5 ms) ahead: each period goes out when the next has been made, so
    the gain is already down when a loud period starts."""
    CEILING = 32767 * 10 ** (-1 / 20)     # -1 dB below full scale
    RELEASE = 10 ** (0.03 / 20)           # back up by at most 0.03 dB a period: 6 dB a second

    def __init__(self, channels):
        self.sh = channels - 1            # frame of a sample: i >> sh
        self.gain = 1.0
        self.least = 1.0                  # the most it has turned down (for measuring)
        self._held = self._need = None

    def _need_of(self, buf):
        peak = max(max(buf), -min(buf)) if len(buf) else 0.0
        return min(1.0, self.CEILING / peak) if peak else 1.0

    def _out(self, end):
        """The held period, its gain going from where it is to `end` (both no more than it
        needs), as 16-bit samples."""
        held, g, sh = self._held, self.gain, self.sh
        frames = len(held) >> sh
        d = (end - g) / frames if frames else 0.0
        self.gain = end
        self.least = min(self.least, end)
        return array.array("h", (int((g + d * (i >> sh)) * x) for i, x in enumerate(held)))

    def push(self, buf):
        """Take a period (floats at 16-bit scale); give back the one before it."""
        need = self._need_of(buf)
        if self._held is None:
            self.gain = min(self.gain, need)
            self._held, self._need = buf, need
            return array.array("h")
        out = self._out(min(self._need, need, self.gain * self.RELEASE))
        self._held, self._need = buf, need
        return out

    def flush(self):
        if self._held is None:
            return array.array("h")
        out = self._out(min(self._need, self.gain * self.RELEASE))
        self._held = None
        return out


class Tune:
    """A tune being played: `render(n)` gives the next n frames as 16-bit samples (mono, or
    left/right pairs when `channels` is 2); `done` once it has ended and the last notes have
    died away."""
    GAIN = 0.22                           # about -15 dB on average (Limiter keeps the peaks clean)
    ENHANCED_GAIN = 0.174                 # the doubled voices peak higher: the same loudness
    TAIL = 3 * RATE                       # at most this long for the notes to fade after the end

    def __init__(self, data, sound="original"):
        self.channels = 2 if sound == "enhanced" else 1
        self.chip = Chip()
        if self.channels == 2:
            self.chips = [self.chip, Chip(DETUNE)]
            place = voice_places(data)
            g = 1 / math.sqrt(2)          # two copies of each voice: the same loudness overall
            self.pans = [[tuple(v * g for v in _gains(p - SPREAD)) for p in place],
                         [tuple(v * g for v in _gains(p + SPREAD)) for p in place]]
            self.driver = Driver(data, Tee(self.chips))
        else:
            self.chips = [self.chip]
            self.driver = Driver(data, self.chip)
        self.isr = 0                      # timer interrupts so far
        self.pos = 0                      # samples so far
        self.tail = 0
        self.done = False
        self._left = array.array("h")     # rendered, not yet handed out
        self.limiter = Limiter(self.channels)

    def render(self, n):
        """The next n frames (fewer at the end). The chip runs a whole timer period at a time,
        as the card does between two interrupts."""
        drv, chip = self.driver, self.chip
        g = (self.GAIN if self.channels == 1 else self.ENHANCED_GAIN) * 32767
        want = n * self.channels
        while len(self._left) < want and not self.done:
            self.isr += 1
            k = int(self.isr * RATE / ISR_HZ) - self.pos
            if k > 0:
                buf = array.array("f", bytes(4 * k))
                if self.channels == 2:
                    right = array.array("f", bytes(4 * k))
                    for c, pan in zip(self.chips, self.pans):
                        c.render(buf, 0, k, right, pan)
                    both = array.array("f", bytes(8 * k))
                    both[0::2], both[1::2] = buf, right
                    buf = both
                else:
                    chip.render(buf, 0, k)
                self.pos += k
                self._left.extend(self.limiter.push(array.array("f", (v * g for v in buf))))
                if drv.ended:
                    self.tail += k
                    if all(c.silent() for c in self.chips) or self.tail >= self.TAIL:
                        self.done = True
                        self._left.extend(self.limiter.flush())
            drv.isr()
        out, self._left = self._left[:want], self._left[want:]
        return out
