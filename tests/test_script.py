"""Chapter script decoder (kgb/script.py): synthetic cases, then every script of every game copy found."""
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from kgb.gamefiles import CONSPIRACY, GameDir, project_game_dirs  # noqa: E402
from kgb.script import (Cond, Script, listing, op_text, parse_conds, parse_ops,  # noqa: E402
                        var_name)

GAMES = [GameDir(p) for p in project_game_dirs()]
CSP = next((g for g in GAMES if g.edition == CONSPIRACY), None)


class Decoding(unittest.TestCase):
    def test_var_names(self):
        self.assertEqual(var_name(0x0081), "cur_room")          # cur byte 0x29
        self.assertEqual(var_name(0x1092), "next_chapter")      # cur byte 0x3a
        self.assertEqual(var_name(0x0001), "cur.bit[0x0].1")
        self.assertEqual(var_name(0xC000 | 49), "#49")
        self.assertEqual(var_name(0x9316), "link[22].a")
        self.assertEqual(var_name(0x5BFE), "room[cur].name")
        self.assertEqual(var_name(0x3418), "chr[24].room")
        self.assertEqual(var_name(0xA000 | 89), "flag[89]")

    def test_conditions(self):
        body = bytes([0x02 | 0x08, 0x00, 0x81, 31,              # cur_room == 31 (byte immediate)
                      0x04 | 0x10, 0x00, 0x82, 0x00, 0x83,      # var > var, OR next
                      0x00, 0xA0, 0x59])                         # not flag[89]
        conds, used = parse_conds(body)
        self.assertEqual(used, len(body))
        self.assertEqual([c.text() for c in conds],
                         ["cur_room == 31", "cur_t3 > cur_link", "not flag[89]"])

    def test_ops_with_byte_operands(self):
        body = bytes([0xE2, 0x80, 0x09, 0x0F, 0x04,              # schedule event 4 at +0d 9h 15m
                      0xF6, 0x00, 0x81, 30,                      # let cur_room = 30
                      0xE8, 0xA1, 3, 0xC0, 49,                    # say speaker=3, phrase 49
                      0xEE, 1])                                  # end 1
        ops = parse_ops(body)
        self.assertEqual([o.name for o in ops], ["schedule", "let", "say", "end"])
        self.assertEqual(op_text(ops[0]), "schedule event 4 at +0d 9h 15m")
        self.assertEqual(op_text(ops[1]), "cur_room = 30")
        self.assertEqual(ops[2].args, [("speaker", 3), 0xC000 | 49])
        self.assertEqual(ops[3].args, [1])

    def test_choices_are_pairs(self):
        ops = parse_ops(bytes([0xE5, 0xC0, 0x07, 0x2B, 0xA8, 0xD0, 0x08, 0x2B, 0x6B]))
        self.assertEqual(op_text(ops[0]), "choices choice 7 -> 2ba8, choice 8 off -> 2b6b")


@unittest.skipUnless(GAMES, "no game copy in the project")
class RealScripts(unittest.TestCase):
    def test_every_script_decodes_completely(self):
        for g in GAMES:
            for ch in g.chapter_numbers():
                lang = g.default_lang(ch)
                s = Script.from_file(g.read("CHAP%d%s.SQX" % (ch, lang)))
                where = "%s chapter %d" % (g.root, ch)
                self.assertEqual(s.errors(), [], where)
                starts = set(s.blocks)
                self.assertTrue(set(s.events().values()) <= starts, where)
                self.assertTrue(s.jump_targets() <= starts, where)
                self.assertGreater(len(listing(s, g.phrases(ch, lang))), len(s.blocks))

    @unittest.skipUnless(CSP, "no Conspiracy copy")
    def test_chapter4_taxi_and_agabekov(self):
        s = Script.from_file(CSP.read("CHAP4A.SQX"))
        text = "\n".join(listing(s, CSP.phrases(4, "A")))
        self.assertIn("schedule event 4 at +0d 9h 15m", text)
        self.assertIn('say 49 "A car drives out of the Department 7 garage."', text)
        self.assertIn("choices choice 7 -> choice7_2ba8, choice 8 -> choice8_2b6b, "
                      "choice 9 -> choice9_2b7b", text)
        self.assertIn("choice167_2b4d:", text)

    def test_cli_listing(self):
        import tempfile
        from kgb.__main__ import main
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "s.txt")
            self.assertEqual(main(["script", GAMES[0].root, "--chapter", "1", "-o", out]), 0)
            with open(out, encoding="utf-8") as f:
                self.assertIn("section 0", f.read())


if __name__ == "__main__":
    unittest.main()
