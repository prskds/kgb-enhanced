"""Ctrl+R: record the game, picture and music, to an MP4 in recordings/ (the port's own).

The picture is the game's (its chosen size, without the background around it), taken each frame
just before it is shown and piped to ffmpeg as it is played, at a steady FPS: a slow frame is
repeated, so the video keeps time with the music. The music is not taken from the sound card: the
jukebox (kgb/music.py) tells the recording each chunk it hands to the mixer and when it starts,
so the recording has exactly what was played, and nothing else on the computer. The MT-32 tunes
go to a MIDI device and are not recorded. When the recording stops, the music is written out and
put with the picture in the background; a notice says where the file is.

ffmpeg is looked for in the ffmpeg folder next to kgb/ (git-ignored), then on the PATH, then in
the imageio-ffmpeg package."""
import os
import queue
import shutil
import subprocess
import threading
import time
import wave

from . import ROOT

FOLDER = os.path.join(ROOT, "recordings")
FPS = 30


def find_ffmpeg():
    for path in (os.environ.get("KGB_FFMPEG"),
                 os.path.join(ROOT, "ffmpeg", "ffmpeg.exe" if os.name == "nt" else "ffmpeg"),
                 shutil.which("ffmpeg")):
        if path and os.path.isfile(path):
            return path
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def _quiet():
    """No console window for ffmpeg on Windows."""
    return {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}


class Track:
    """The music as played: chunks of 16-bit samples at the mixer's rate, each where it started
    (perf_counter seconds). A chunk stopped or replaced is cut where that happened."""

    def __init__(self, freq, channels):
        self.freq, self.channels = freq, channels
        self.parts = []                        # [start s, pcm bytes, end s]
        self.lock = threading.Lock()

    def seconds(self, pcm):
        return len(pcm) / (2 * self.channels * self.freq)

    def play(self, pcm, at):
        """`pcm` starts now (`at`): whatever was playing or queued stops there."""
        with self.lock:
            self._cut(at)
            self.parts.append([at, pcm, at + self.seconds(pcm)])

    def queue(self, pcm):
        """`pcm` starts when the last chunk ends."""
        with self.lock:
            at = self.parts[-1][2] if self.parts else time.perf_counter()
            self.parts.append([at, pcm, at + self.seconds(pcm)])

    def stop(self, at):
        with self.lock:
            self._cut(at)

    def _cut(self, at):
        self.parts = [p for p in self.parts if p[0] < at]
        for p in self.parts:
            p[2] = min(p[2], at)

    def samples(self, start, end):
        """The music from `start` to `end` (perf_counter s), silence where none played."""
        frame = 2 * self.channels
        out = bytearray(int((end - start) * self.freq) * frame)
        with self.lock:
            parts = [list(p) for p in self.parts]
        for at, pcm, stop in parts:
            a, b = max(at, start), min(stop, end)
            if b <= a:
                continue
            src = int((a - at) * self.freq) * frame
            dst = int((a - start) * self.freq) * frame
            n = min(int((b - a) * self.freq) * frame, len(pcm) - src, len(out) - dst)
            if n > 0:
                out[dst:dst + n] = pcm[src:src + n]
        return bytes(out)


class Recorder:
    def __init__(self, ffmpeg, size, music=None, folder=FOLDER, fps=FPS):
        self.ffmpeg, self.size, self.fps = ffmpeg, size, fps
        os.makedirs(folder, exist_ok=True)
        self.path = os.path.join(folder, time.strftime("KGB %Y-%m-%d %H-%M-%S.mp4"))
        self._video = self.path[:-4] + ".video.mp4"
        self._audio = self.path[:-4] + ".wav"
        w, h = size
        self._proc = subprocess.Popen(
            [ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
             "-s", "%dx%d" % (w, h), "-r", str(fps), "-i", "-",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
             self._video],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **_quiet())
        self._frames = queue.Queue(4)
        self._writer = threading.Thread(target=self._write, name="record video", daemon=True)
        self._writer.start()
        self.written = 0                       # video frames sent so far (repeats counted)
        self.music = music
        self.track = None
        if music is not None and getattr(music, "format", None):
            freq, _, channels = music.format
            self.track = Track(freq, channels)
            music.attach(self.track)
        self.start = time.perf_counter()
        self.end = None

    def _write(self):
        while True:
            item = self._frames.get()
            if item is None:
                break
            data, count = item
            try:
                for _ in range(count):
                    self._proc.stdin.write(data)
            except OSError:
                break

    def frame(self, surface, now=None):
        """The picture now: sent once for each video frame due since the last (none if one is
        not due yet; if the encoder is behind, the next picture is sent that many more times)."""
        import pygame
        now = time.perf_counter() if now is None else now
        due = int((now - self.start) * self.fps) + 1 - self.written
        if due <= 0 or self._frames.full():
            return
        if surface.get_size() != self.size:    # the window changed size: keep the video's
            surface = pygame.transform.scale(surface, self.size)
        self._frames.put((pygame.image.tobytes(surface, "RGB"), due))
        self.written += due

    def stop(self):
        """Stop taking pictures and music; returns a thread that finishes the file."""
        self.end = time.perf_counter()
        if self.music is not None and self.track is not None:
            self.music.detach(self.track)
        self._frames.put(None)
        done = threading.Thread(target=self._finish, name="record finish", daemon=False)
        done.start()
        return done

    def _finish(self):
        self.error = None
        self._writer.join()
        try:
            self._proc.stdin.close()
        except OSError:
            pass
        self._proc.wait()
        try:
            if self.track is None:
                os.replace(self._video, self.path)
                return
            end = self.start + self.written / self.fps    # the music as long as the picture
            with wave.open(self._audio, "wb") as w:
                w.setnchannels(self.track.channels)
                w.setsampwidth(2)
                w.setframerate(self.track.freq)
                w.writeframes(self.track.samples(self.start, end))
            subprocess.run([self.ffmpeg, "-y", "-loglevel", "error", "-i", self._video,
                            "-i", self._audio, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                            "-shortest", "-movflags", "+faststart", self.path],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, **_quiet())
            for p in (self._video, self._audio):
                os.remove(p)
        except Exception as e:                  # the parts stay, for a look by hand
            self.error = e
