import unittest

from ragidx.cli import build_parser, main


class ParserTest(unittest.TestCase):
    def test_build_command_accepts_notes_and_db(self):
        args = build_parser().parse_args(["build", "notes/", "--db", "idx.db"])
        self.assertEqual(args.notes, "notes/")
        self.assertEqual(args.db, "idx.db")
        self.assertFalse(args.rebuild)

    def test_top_defaults_to_five(self):
        args = build_parser().parse_args(["search", "rpc"])
        self.assertEqual(args.top, 5)
        self.assertEqual(args.db, "idx.db")

    def test_zero_top_is_rejected(self):
        with self.assertRaises(SystemExit):
            main(["search", "rpc", "--top", "0"])


if __name__ == "__main__":
    unittest.main()
