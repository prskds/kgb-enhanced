import array
import unittest

from kgb.record import Track


def pcm(value, n):
    return array.array("h", [value] * n).tobytes()


class TrackTest(unittest.TestCase):
    """The music of a recording: chunks put where they played, cut where they stopped."""

    def test_queue_follows_and_stop_cuts(self):
        t = Track(10, 1)                        # 10 samples a second, mono
        t.play(pcm(1, 10), at=100.0)            # 100.0 - 101.0
        t.queue(pcm(2, 10))                     # 101.0 - 102.0
        t.stop(101.5)
        out = array.array("h")
        out.frombytes(t.samples(99.5, 102.0))
        self.assertEqual(list(out), [0] * 5 + [1] * 10 + [2] * 5 + [0] * 5)

    def test_play_replaces_what_was_queued(self):
        t = Track(10, 1)
        t.play(pcm(1, 10), at=0.0)
        t.queue(pcm(2, 10))
        t.play(pcm(3, 10), at=0.5)              # a new tune half way through the first chunk
        out = array.array("h")
        out.frombytes(t.samples(0.0, 1.5))
        self.assertEqual(list(out), [1] * 5 + [3] * 10)

    def test_a_chunk_started_before_the_recording(self):
        t = Track(10, 2)                        # stereo: two samples a frame
        t.play(pcm(7, 20), at=-0.5)
        out = array.array("h")
        out.frombytes(t.samples(0.0, 1.0))
        self.assertEqual(list(out), [7] * 10 + [0] * 10)


if __name__ == "__main__":
    unittest.main()
