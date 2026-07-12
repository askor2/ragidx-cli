import tempfile
import unittest
from pathlib import Path

from ragidx.index import build, iter_notes, search, stats, tokenize


def write_notes(root, files):
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


class TokenizeTest(unittest.TestCase):
    def test_drops_stopwords_and_single_letters(self):
        self.assertEqual(tokenize("The RPC endpoint is a node"), ["rpc", "endpoint", "node"])

    def test_splits_punctuation_and_lowercases(self):
        self.assertEqual(tokenize("Batch,JSON-RPC!"), ["batch", "json", "rpc"])


class IndexTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "notes"
        self.root.mkdir()
        self.db = Path(self.tmp.name) / "idx.db"

    def tearDown(self):
        self.tmp.cleanup()


class BuildTest(IndexTestCase):
    def test_indexes_supported_notes_only(self):
        write_notes(
            self.root,
            {"a.md": "# Alpha\nrpc gateway", "b.txt": "beta rpc", "c.png": "binary"},
        )
        report = build(self.root, self.db)
        self.assertEqual(report.added, 2)
        self.assertEqual(stats(self.db)["documents"], 2)

    def test_iter_notes_is_sorted(self):
        write_notes(self.root, {"z.txt": "z", "a.md": "a"})
        names = [path.name for path in iter_notes(self.root)]
        self.assertEqual(names, ["a.md", "z.txt"])

    def test_second_build_skips_unchanged_notes(self):
        write_notes(self.root, {"a.md": "rpc gateway"})
        build(self.root, self.db)
        report = build(self.root, self.db)
        self.assertEqual((report.added, report.updated, report.skipped), (0, 0, 1))

    def test_edit_replaces_postings(self):
        write_notes(self.root, {"a.md": "alpha"})
        build(self.root, self.db)
        write_notes(self.root, {"a.md": "beta"})
        report = build(self.root, self.db)
        self.assertEqual(report.updated, 1)
        self.assertEqual(search(self.db, "alpha"), [])
        self.assertEqual(len(search(self.db, "beta")), 1)

    def test_deleted_note_is_removed(self):
        note = self.root / "a.md"
        note.write_text("alpha", encoding="utf-8")
        build(self.root, self.db)
        note.unlink()
        report = build(self.root, self.db)
        self.assertEqual(report.removed, 1)
        self.assertEqual(stats(self.db)["documents"], 0)


class SearchTest(IndexTestCase):
    def test_ranks_repeated_term_first(self):
        write_notes(
            self.root, {"dense.md": "rpc rpc rpc gateway", "sparse.md": "rpc notes"}
        )
        build(self.root, self.db)
        hits = search(self.db, "rpc", limit=2)
        self.assertEqual(hits[0].path, "dense.md")

    def test_limit_is_respected(self):
        write_notes(self.root, {"a.md": "rpc", "b.md": "rpc", "c.md": "rpc"})
        build(self.root, self.db)
        self.assertEqual(len(search(self.db, "rpc", limit=2)), 2)

    def test_stopword_query_returns_nothing(self):
        write_notes(self.root, {"a.md": "rpc gateway"})
        build(self.root, self.db)
        self.assertEqual(search(self.db, "the of"), [])

    def test_snippet_contains_query_term(self):
        write_notes(self.root, {"a.md": "# RPC\n\nlocal rpc gateway on port 8545"})
        build(self.root, self.db)
        self.assertIn("rpc", search(self.db, "gateway")[0].snippet.lower())


if __name__ == "__main__":
    unittest.main()
