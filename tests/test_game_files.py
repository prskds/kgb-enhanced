"""Tests against the real game files. Set KGB_DIR to the game folder; skipped otherwise."""
import os
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from kgb import image  # noqa: E402
from kgb.cryo import decompress_a, decompress_b, DecodeError  # noqa: E402
from kgb.gamefiles import DEFAULT_GAME_DIR, GameDir, GameNotFound  # noqa: E402

PATH = os.environ.get("KGB_DIR") or (DEFAULT_GAME_DIR if os.path.isdir(DEFAULT_GAME_DIR) else None)
try:
    GAME = GameDir(PATH) if PATH else None
except GameNotFound:
    GAME = None


class CryoUnit(unittest.TestCase):
    """Tests that need no game files."""

    def test_decoders_reject_bad_input(self):
        with self.assertRaises(DecodeError):
            decompress_a(b"\x00\x00\x05\x05\x05\x05")      # header is not a permutation of 0,1,2
        with self.assertRaises(DecodeError):
            decompress_b(b"\x00")                            # truncated stream

    def test_png_writer_is_valid(self):
        pal = [(i, 255 - i, 7) for i in range(256)]
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.png")
            image.write_png(p, 3, 2, bytes([0, 1, 2, 3, 4, 5]), pal, transparent=0)
            with open(p, "rb") as f:
                self.assertEqual(f.read(8), b"\x89PNG\r\n\x1a\n")

    def test_ppm_header(self):
        self.assertEqual(image.rgb_to_ppm(b"\x00" * 12, 2, 2)[:11], b"P6 2 2 255\n")


@unittest.skipUnless(GAME, "set KGB_DIR to the 1992 game folder to run these")
class RealFiles(unittest.TestCase):
    def test_all_compressed_files_consume_exactly(self):
        for n in GAME.names("SQX"):
            data = GAME.read(n + ".SQX")
            out, end = decompress_a(data, 2)
            self.assertEqual(end, len(data), n)
            self.assertGreater(len(out), 0)

    def test_backgrounds_are_320x200(self):
        for n in GAME.backgrounds():
            pix, pal = GAME.load_background(n)
            self.assertEqual(len(pix), 64000, n)
            self.assertEqual(len(pal), 256)

    def test_sprite_blocks_match_dimensions(self):
        bad = [(b, f.index) for b in GAME.sprite_banks() for f in GAME.load_bank(b)
               if f.w > 2 and f.pixels is None]
        self.assertEqual(bad, [])

    def test_known_phrases(self):
        en = GAME.phrases(1, "A")
        self.assertEqual(en.get(1), "What a superb office you have, comrade!")
        self.assertEqual(en.get(4), "A pity this office is so small.")
        fr = GAME.phrases(1, "F")
        self.assertEqual(fr.get(3), "Dommage que nous n'ayons pas de collègues femmes.")

    def test_every_phrase_decodes(self):
        for chap, lang in GAME.chapters():
            book = GAME.phrases(chap, lang)
            texts = [t for _, t in book.all()]
            self.assertEqual(sum(1 for t in texts if not t.strip()), 1)  # only entry 0 is empty

    def test_png_roundtrip_with_pillow_if_present(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow not installed (only used for this optional check)")
        pix, pal = GAME.load_background("MOSC128")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "bg.png")
            image.write_png(p, 320, 200, pix, pal)
            im = Image.open(p).convert("RGB")
            self.assertEqual(im.size, (320, 200))
            self.assertEqual(im.tobytes(), image.indexed_to_rgb(pix, pal))
            # PPM that Tk would read must also parse
            ppm = image.rgb_to_ppm(image.indexed_to_rgb(pix, pal), 320, 200)
            p2 = os.path.join(d, "bg.ppm")
            with open(p2, "wb") as f:
                f.write(ppm)
            self.assertEqual(Image.open(p2).convert("RGB").tobytes(), im.tobytes())


if __name__ == "__main__":
    unittest.main()
