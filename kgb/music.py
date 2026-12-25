"""Music: the game's AdLib tunes in its jukebox order (kgb/adlib.py), streamed to pygame's mixer
(settings menu > Music > Sound: Enhanced, the default, or Original), or (Sound: MIDI) its MT-32
tunes sent to a MIDI device (kgb/mt32.py).

A separate process renders the current tune into chunks (growing from half a second to eight),
two ahead; a thread here hands them to a mixer channel (one playing, the next queued behind it)
as the channel frees up. Nothing waits on the game loop, and the rendering does not compete with
the game for Python's time, so busy frames cannot make the music skip; the game loop's
`update()` only starts the next tune when one has played out (KGBPRG @0x000f -> @0x1b3c). Everything is read
from the game folder when played.

The tunes are made as 16-bit at 44.1 kHz, stereo (Enhanced) or mono (Original); the mixer plays whatever format the sound device
opened with (pygame.init() opens it in stereo), so each chunk is converted to that format first.
Raw samples handed over in the wrong format play garbled and too fast."""
import array
import multiprocessing
import queue
import threading
import time

from . import ANDROID
from .adlib import RATE, TUNES, Tune
from .cryo import decompress_a

CHUNK = RATE // 2                         # the first chunk: half a second, so a tune starts at once
MAX_CHUNK = 8 * RATE                      # then each chunk twice as long, up to 8 s: the feeder
                                          # has that long to queue the next one, so a busy game
                                          # thread cannot starve the channel
AHEAD = 2                                 # chunks rendered ahead


class Convert:
    """16-bit mono or stereo (`source` channels) at RATE -> 16-bit at the device's rate with its
    number of channels. Keeps its place between chunks, so a tune resampled in pieces has no
    seams."""

    def __init__(self, freq, channels, source=1):
        self.step = RATE / freq
        self.channels = channels
        self.source = source
        self.pos = 1.0                    # where the next output sample is, in [prev] + chunk
        self.prev = 0
        if source == 2:
            self.sides = (Convert(freq, 1), Convert(freq, 1))

    def __call__(self, pcm):
        if self.source == 2:
            left, right = (side(pcm[k::2]) for k, side in enumerate(self.sides))
            if self.channels == 1:
                return array.array("h", ((a + b) // 2 for a, b in zip(left, right)))
            wide = array.array("h", bytes(2 * self.channels * len(left)))
            for c in range(self.channels):
                wide[c::self.channels] = left if c % 2 == 0 else right
            return wide
        if self.step != 1:
            src = [self.prev] + list(pcm)
            last = len(src) - 1
            out = array.array("h")
            pos = self.pos
            while pos <= last:
                i = int(pos)
                a = src[i]
                out.append(a if i == last else int(a + (src[i + 1] - a) * (pos - i)))
                pos += self.step
            self.pos, self.prev = pos - last, src[-1]
            pcm = out
        n = self.channels
        if n == 1:
            return pcm
        wide = array.array("h", bytes(2 * n * len(pcm)))
        for c in range(n):
            wide[c::n] = pcm
        return wide


def render_tune(data, freq, channels, chunks, sound="original"):
    """Runs in its own process: renders a tune into chunks of the mixer's format, then None.
    Python runs one thread at a time per process, so a render thread inside the game would
    compete with the game for time and fall behind when the game is busy."""
    tune = Tune(data, sound)
    convert, size = Convert(freq, channels, tune.channels), CHUNK
    while not tune.done:
        pcm = tune.render(size)
        size = min(MAX_CHUNK, size * 2)
        if not len(pcm):
            break
        chunks.put(convert(pcm).tobytes())
    chunks.put(None)


DEVICES = ("enhanced", "original", "mt32")   # the AdLib tunes (kgb/adlib.SOUNDS), or the MT-32
                                             # tunes to a MIDI device (kgb/mt32.py)


class Music:
    def __init__(self, game, device="enhanced"):
        from .mt32 import M32_TUNES
        self.game = game
        self.adlib_tunes = [t for t in TUNES if game.has(t + ".SQX")]
        self.mt32_tunes = [t for t in M32_TUNES if game.has(t + ".M32")]
        self.device = "original"
        self.tunes = self.adlib_tunes
        self._midi = None                 # kgb.mt32.Output once MT-32 music has played
        self._midi_tried = False
        self._player = None               # kgb.mt32.Player of the tune playing
        self.index = 0                    # [0x549]: the last tune started, 1-based; 0 none yet
        self.playing = self._ending = False
        self.underruns = 0                # times the channel ran dry in the middle of a tune
        self._proc = self._chunks = None  # the process rendering the tune, and its queue
        self._stop = None
        self._channel = None
        self._lock = threading.Lock()     # the feeder and stop() both touch the channel
        self._segs = []                   # (start, pcm): the chunk playing and the one queued
        self._taps = []                   # recordings told of each chunk (kgb/record.Track)
        self.format = None                # (frequency, size, channels) the mixer plays
        try:
            import pygame
            if not pygame.mixer.get_init():
                pygame.mixer.init(RATE, -16, 2, 1024)
            if pygame.mixer.get_init()[1] != -16:     # samples must be signed 16-bit
                pygame.mixer.quit()
                pygame.mixer.init(RATE, -16, 2, 1024, allowedchanges=0)
            self.format = pygame.mixer.get_init()
            self._pygame = pygame
            pygame.mixer.set_reserved(1)
            self._channel = pygame.mixer.Channel(0)
        except Exception:                 # no sound device: the game runs silent
            self._pygame = None
        self.set_device(device)

    @property
    def available(self):
        if self.device == "mt32":
            return bool(self.tunes and self.midi())
        return bool(self._pygame and self.tunes)

    def midi(self):
        """The MIDI output for the MT-32 tunes (opened the first time it is asked for)."""
        if not self._midi_tried:
            self._midi_tried = True
            from .mt32 import Output
            self._midi = Output.open()
        return self._midi

    def mt32_available(self):
        """The copy has the MT-32 tunes (the beta has none) and there is a MIDI output."""
        return bool(self.mt32_tunes and self.midi())

    def set_device(self, device):
        """Play the AdLib tunes ("enhanced" or "original") or the MT-32 tunes ("mt32"; the
        enhanced AdLib ones when this copy or this computer cannot). A tune playing stops, and
        the new jukebox starts from its first tune."""
        if device not in DEVICES or device == "mt32" and not self.mt32_available():
            device = "enhanced"
        if device == self.device and self.tunes is (self.mt32_tunes if device == "mt32" else self.adlib_tunes):
            return
        was = self.playing
        self.stop()
        self.device = device
        self.tunes = self.mt32_tunes if device == "mt32" else self.adlib_tunes
        self.index = 0
        if was:
            self.start()

    def start(self, name=None):
        """Stop what is playing and start the next tune of the jukebox (@0x1b3c), or the tune
        `name`, after which the jukebox goes on from there."""
        self.stop()
        if not self.available:
            return
        if name in self.tunes:
            self.index = self.tunes.index(name) + 1
        else:
            self.index = self.index % len(self.tunes) + 1
        name = self.tunes[self.index - 1]
        if self.device == "mt32":
            from .mt32 import MIDI_TRIM_DB, Player
            data, _ = decompress_a(self.game.read(name + ".M32"), 2)
            self._player = Player(data, self.midi(), MIDI_TRIM_DB.get(name, 0.0))
            self.playing = True
            return
        data, _ = decompress_a(self.game.read(name + ".SQX"), 2)
        stop = threading.Event()
        if ANDROID:                       # no multiprocessing there
            from .phone import forked
            chunks, proc = forked(render_tune, data, self.format[0], self.format[2], self.device)
        else:
            ctx = multiprocessing.get_context("spawn")
            chunks = ctx.Queue(AHEAD)
            proc = ctx.Process(target=render_tune,
                               args=(data, self.format[0], self.format[2], chunks, self.device),
                               name="music " + name, daemon=True)
            proc.start()
        self._stop, self._proc, self._chunks = stop, proc, chunks
        threading.Thread(target=self._feed, args=(chunks, stop), name="music feed", daemon=True).start()
        self.playing = True

    def stop(self):
        """Silence (@0x1b6d)."""
        if self._player:
            self._player.stop()
            self._player = None
        with self._lock:
            self.playing = self._ending = False
            if self._stop:
                self._stop.set()
            self._stop = None
            if self._channel:
                self._channel.stop()
            now = time.perf_counter()
            for tap in self._taps:
                tap.stop(now)
            self._segs = []
        if self._proc:
            self._proc.terminate()
            self._chunks.cancel_join_thread()
            self._proc = self._chunks = None


    def _feed(self, chunks, stop):
        """Keep one chunk playing and the next queued behind it; at the end of the tune, wait
        until the last of it has played and flag it for update()."""
        ch, make = self._channel, self._pygame.mixer.Sound
        first = True
        while not stop.is_set():
            if ch.get_busy() and ch.get_queue() is not None:
                stop.wait(0.005)
                continue
            try:
                pcm = chunks.get(timeout=0.05)
            except (queue.Empty, OSError, EOFError, ValueError):
                continue
            if pcm is None:
                while ch.get_busy() and not stop.is_set():
                    stop.wait(0.02)
                with self._lock:
                    if not stop.is_set():
                        self._ending = True
                return
            sound = make(buffer=pcm)
            with self._lock:
                if stop.is_set():
                    return
                if ch.get_busy():
                    ch.queue(sound)
                    self._segs = self._segs[-1:] + [(None, pcm)]
                    for tap in self._taps:
                        tap.queue(pcm)
                else:
                    if not first:
                        self.underruns += 1       # the channel ran dry mid-tune: a gap
                    ch.play(sound)
                    now = time.perf_counter()
                    self._segs = [(now, pcm)]
                    for tap in self._taps:
                        tap.play(pcm, now)
            first = False

    def attach(self, tap):
        """Tell `tap` (kgb/record.Track) of every chunk played from now, starting with the one
        playing and the one queued."""
        with self._lock:
            for start, pcm in self._segs:
                if start is None:
                    tap.queue(pcm)
                else:
                    tap.play(pcm, start)
            self._taps.append(tap)

    def detach(self, tap):
        with self._lock:
            if tap in self._taps:
                self._taps.remove(tap)

    def update(self):
        """Called each frame: when a tune has played to its end, start the next one."""
        if self.playing and (self._ending or (self._player and self._player.done)):
            self.start()

    def close(self):
        self.stop()
        if self._midi:
            self._midi.close()
            self._midi = None
