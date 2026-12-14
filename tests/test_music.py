"""The AdLib music (kgb/adlib.py, kgb/music.py), against the real game files."""
import os
import sys
import time
import unittest

os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from kgb.gamefiles import CONSPIRACY, find_game  # noqa: E402

CSP = find_game(CONSPIRACY)


class DeviceFormat(unittest.TestCase):
    """The tune is mono 44.1 kHz; the mixer plays the device's format (stereo after pygame.init)."""

    def test_stereo_keeps_the_tempo(self):
        import array
        from kgb.music import Convert
        mono = array.array("h", range(-500, 500))
        out = Convert(44100, 2)(mono)
        self.assertEqual(len(out), 2 * len(mono))             # not read as half as many frames
        self.assertEqual((out[0::2], out[1::2]), (mono, mono))

    def test_other_rates_keep_the_tempo_across_chunks(self):
        import array
        from kgb.music import Convert
        c = Convert(48000, 1)
        out = array.array("h")
        for _ in range(40):
            out.extend(c(array.array("h", [1000] * 11025)))      # 10 s in quarter seconds
        self.assertAlmostEqual(len(out) / 48000, 10.0, places=3)
        self.assertEqual(set(out), {0, 1000} if out[0] == 0 else {1000})

    def test_stereo_tunes_keep_their_sides(self):
        import array
        from kgb.music import Convert
        lr = array.array("h", [100, -100] * 2000)
        out = Convert(44100, 2, 2)(lr)
        self.assertEqual(out, lr)
        out = Convert(22050, 2, 2)(lr)
        self.assertEqual(len(out), len(lr) // 2)
        self.assertEqual((set(out[0::2]), set(out[1::2])), ({100}, {-100}))
        self.assertEqual(set(Convert(44100, 1, 2)(lr)), {0})   # a mono device gets both


@unittest.skipUnless(CSP, "needs the Conspiracy CD copy")
class Tunes(unittest.TestCase):
    def test_a_tune_plays_and_is_the_same_however_it_is_cut(self):
        from kgb.adlib import RATE, TUNES, Tune
        from kgb.cryo import decompress_a
        self.assertEqual(TUNES, ("GORBI2", "GOULAG", "KURSK", "PARADISE", "MACHINE", "BUROKRAT"))
        d, _ = decompress_a(CSP.read("GORBI2.SQX"), 2)
        a, b = Tune(d), Tune(d)
        one = a.render(RATE)
        two = b.render(1000) + b.render(RATE - 1000)
        self.assertEqual(len(one), RATE)
        self.assertEqual(one, two)
        self.assertGreater(max(abs(v) for v in one), 1000)       # not silence

    def test_enhanced_is_stereo_and_as_loud(self):
        import math
        from kgb.adlib import RATE, Tune
        from kgb.cryo import decompress_a
        d, _ = decompress_a(CSP.read("GORBI2.SQX"), 2)
        e, o = Tune(d, "enhanced"), Tune(d, "original")
        self.assertEqual((e.channels, o.channels), (2, 1))
        lr, mono = e.render(3 * RATE), o.render(3 * RATE)
        self.assertEqual(len(lr), 2 * len(mono))
        self.assertNotEqual(lr[0::2], lr[1::2])                  # the voices are spread apart

        def rms(x):
            return math.sqrt(sum(v * v for v in x) / len(x))
        self.assertAlmostEqual(rms(lr) / rms(mono), 1, delta=0.2)

    def test_the_loudest_tune_stays_below_full_scale(self):
        from kgb.adlib import RATE, Limiter, Tune
        from kgb.cryo import decompress_a
        d, _ = decompress_a(CSP.read("MACHINE.SQX"), 2)
        for sound in ("enhanced", "original"):
            t = Tune(d, sound)
            pcm = t.render(20 * RATE)
            self.assertLessEqual(max(abs(v) for v in pcm), Limiter.CEILING)
            self.assertLess(t.limiter.least, 1)                  # it did have to turn down


@unittest.skipUnless(CSP, "needs the Conspiracy CD copy")
class Jukebox(unittest.TestCase):
    def test_next_tune_when_one_ends(self):
        from kgb import music
        m = music.Music(CSP)
        try:
            if not m.available:
                self.skipTest("no audio device")
            m.start("KURSK")
            self.assertEqual((m.tunes[m.index - 1], m.playing), ("KURSK", True))
            t = time.time()
            while not m._channel.get_busy() and time.time() - t < 10:
                time.sleep(0.01)                                 # rendered in its own process
            self.assertTrue(m._channel.get_busy())
            m._ending = True                                     # the feeder's "played out"
            m.update()
            self.assertEqual(m.tunes[m.index - 1], "PARADISE")   # the next in the jukebox
            m.stop()
            self.assertFalse(m.playing)
        finally:
            m.close()

    def test_render_process_ends_the_tune(self):
        import queue as Q
        from kgb import music
        from kgb.cryo import decompress_a
        d, _ = decompress_a(CSP.read("GORBI2.SQX"), 2)
        chunks = Q.Queue()
        old = music.Tune

        class Short(old):                    # ends after a second
            def render(self, n):
                if self.pos >= music.RATE:
                    self.done = True
                    return old.render(self, 0)
                return old.render(self, n)

        music.Tune = Short
        try:
            music.render_tune(d, 44100, 2, chunks)
        finally:
            music.Tune = old
        sizes = []
        while True:
            c = chunks.get_nowait()
            if c is None:
                break
            sizes.append(len(c) // 4)                            # stereo 16-bit frames
        self.assertEqual(sizes[:2], [music.RATE // 2, music.RATE])   # growing chunks
        self.assertTrue(chunks.empty())

    def test_settings_menu_switches_music(self):
        from kgb.engine import Engine
        from kgb import vm as V

        class Fake:
            available, playing, starts = True, True, 0

            def start(self):
                self.playing, self.starts = True, self.starts + 1

            def stop(self):
                self.playing = False

        eng = Engine(CSP, 1)
        eng.jukebox = Fake()
        eng._music_flag()
        self.assertEqual(eng.vm.cur_byte(V.SOUND) & 1, 1)
        eng.vm.run(0x6CB3)                                       # "Music OFF." (cur[0x52]--)
        self.assertFalse(eng.jukebox.playing)
        eng.vm.run(0x6CAD)                                       # "Music ON." (cur[0x52]++)
        self.assertTrue(eng.jukebox.playing)
        self.assertEqual(eng.jukebox.starts, 1)
        eng.vm.run(0x6C9F)                                       # "Sound ON.": the tune goes on
        self.assertEqual(eng.jukebox.starts, 1)


class MT32(unittest.TestCase):
    """The MT-32 tunes (kgb/mt32.py)."""

    @unittest.skipUnless(CSP, "needs the Conspiracy CD copy")
    def test_a_tune_plays_through_and_ends_with_silence(self):
        from kgb.adlib import ISR_HZ
        from kgb.cryo import decompress_a
        from kgb.mt32 import M32_TUNES, Sequencer
        self.assertEqual(M32_TUNES, ("BUROKRAT", "KURSK", "GOULAG", "PARADISE"))
        d, _ = decompress_a(CSP.read("KURSK.M32"), 2)
        s, n, msgs = Sequencer(d), 0, []
        while not s.ended and n < 600 * ISR_HZ:
            msgs += s.isr()
            n += 1
        self.assertTrue(s.ended)
        self.assertAlmostEqual(n / ISR_HZ, 274.3, delta=1)        # about four and a half minutes
        on = [m for m in msgs if m[0] & 0xF0 == 0x90]
        off = [m for m in msgs if m[0] & 0xF0 == 0x80]
        self.assertEqual(len(on), len(off))
        self.assertTrue(all(len(m) == 3 for m in on))
        self.assertIn((0xB0, 0x7B, 0), msgs[-20:])                # all notes off at the end

    def test_general_midi_gets_mapped_sounds(self):
        from kgb.mt32 import MT32_TO_GM, is_mt32, to_gm
        self.assertEqual(len(MT32_TO_GM), 128)
        self.assertEqual(to_gm((0xC1, 48)), (0xC1, 48))          # strings stay strings
        self.assertEqual(to_gm((0xC1, 88)), (0xC1, 56))          # trumpet
        self.assertEqual(to_gm((0xC9, 88)), (0xC9, 88))          # the rhythm channel is left alone
        self.assertEqual(to_gm((0x91, 60, 100)), (0x91, 60, 100))
        self.assertTrue(is_mt32("MT-32 Synth Emulator"))
        self.assertFalse(is_mt32("Microsoft GS Wavetable Synth"))


if __name__ == "__main__":
    unittest.main()
