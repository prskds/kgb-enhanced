"""Tests against the real game files: every copy in the project (conspiracy, kgb_disk, kgb_beta or
any other folder), or KGB_DIR. Skipped when there is none."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from kgb import image  # noqa: E402
from kgb.cryo import decompress_a, decompress_b, DecodeError  # noqa: E402
from kgb.gamefiles import (BETA, CONSPIRACY, DISK, GameDir, edition_of, find_game,  # noqa: E402
                           project_game_dirs)

GAMES = [GameDir(p) for p in project_game_dirs()] or [g for g in [find_game()] if g]
GAME = find_game(BETA)            # the copy with both English and French dialogue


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

    def test_copies_found_under_any_folder_name(self):
        from kgb import gamefiles
        layout = {"my old game": {"KGBPRG.EXE", "CHAP1.PAC"},                       # beta
                  os.path.join("Downloads", "KGB disks"): {"kgbprg.exe", "chap1.pac", "CHAP4.PAC"},
                  "build": {"CSPPRG.EXE", "CHAP1.PAC"},                              # Conspiracy
                  "notes": {"readme.txt"}}
        with tempfile.TemporaryDirectory() as d:
            for folder, files in layout.items():
                os.makedirs(os.path.join(d, folder))
                for f in files:
                    open(os.path.join(d, folder, f), "wb").close()
            old, gamefiles.PROJECT_DIR = gamefiles.PROJECT_DIR, d
            try:
                found = gamefiles.project_game_dirs()
            finally:
                gamefiles.PROJECT_DIR = old
        self.assertEqual([os.path.relpath(p, d) for p in found],
                         ["build", os.path.join("Downloads", "KGB disks"), "my old game"])

    def test_editions_from_file_names(self):
        base = {"CHAP1.PAC", "CHAP2.PAC", "CHAP3.PAC"}
        self.assertEqual(edition_of(base | {"CSPPRG.EXE", "KGBPRG.EXE", "CHAP4.PAC"}), CONSPIRACY)
        self.assertEqual(edition_of(base | {"KGBPRG.EXE", "CHAP4.PAC"}), DISK)
        self.assertEqual(edition_of(base | {"KGBPRG.EXE"}), BETA)
        self.assertEqual(edition_of(base | {"KGBPRG.EXE", "CHAP4.PAC", "SPRA.ANC"}), DISK)
        self.assertEqual(edition_of(base | {"KGBPRG.EXE", "CHAP4.PAC", "SPRITES.ANC"}), BETA)  # a beta with chapter 4
        self.assertIsNone(edition_of(base))
        self.assertIsNone(edition_of({"KGBPRG.EXE"}))


@unittest.skipUnless(GAMES, "no game copy found (put one in the project, or set KGB_DIR)")
class EveryCopy(unittest.TestCase):
    def test_all_compressed_files_consume_exactly(self):
        for g in GAMES:
            for n in g.names("SQX"):
                data = g.read(n + ".SQX")
                out, end = decompress_a(data, 2)
                self.assertEqual(end, len(data), (g.edition, n))
                self.assertGreater(len(out), 0)

    def test_backgrounds_are_320x200(self):
        for g in GAMES:
            for n in g.backgrounds():
                pix, pal = g.load_background(n)
                self.assertEqual(len(pix), 64000, (g.edition, n))
                self.assertEqual(len(pal), 256)

    def test_sprite_blocks_match_dimensions(self):
        for g in GAMES:
            bad = [(b, f.index) for b in g.sprite_banks() for f in g.load_bank(b)
                   if f.w > 2 and f.pixels is None]
            # Conspiracy's POLTIT frame 0 is the one known exception (docs/FORMATS.md)
            self.assertEqual([x for x in bad if x != ("POLTIT", 0)], [], g.edition)

    def test_every_phrase_decodes(self):
        for g in GAMES:
            for chap, lang in g.chapters():
                book = g.phrases(chap, lang)
                # every slot that holds a phrase decodes (only entry 0 is empty); German
                # chapters 3 and 4 leave their unused slots at offset 0
                texts = [t for i, t in book.all() if book.used(i)]
                self.assertEqual(sum(1 for t in texts if not t.strip()), 1, (g.edition, chap, lang))
                self.assertGreater(len(texts), 300, (g.edition, chap, lang))

    def test_cursors_and_chapter_sentences(self):
        for g in GAMES:
            self.assertEqual((g.cursor_bank()[0].w, g.cursor_bank()[0].h), (28, 7), g.edition)
            for ch in g.chapter_numbers():
                self.assertTrue(g.chapter_sentence(ch, g.default_lang(ch)), (g.edition, ch))


@unittest.skipUnless(GAME, "needs the beta copy (kgb_beta)")
class BetaFiles(unittest.TestCase):
    def test_known_phrases(self):
        en = GAME.phrases(1, "A")
        self.assertEqual(en.get(1), "What a superb office you have, comrade!")
        self.assertEqual(en.get(4), "A pity this office is so small.")
        fr = GAME.phrases(1, "F")
        self.assertEqual(fr.get(3), "Dommage que nous n'ayons pas de collègues femmes.")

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
