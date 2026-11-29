import unittest

from merge_backend import merge_text


class MergeTests(unittest.TestCase):
    def test_game_edit_between_two_mod_edits(self):
        self.assertEqual(merge_text("a\nB\nc\n", "a\nb\nc\n", "A\nb\nC\n"), ("A\nB\nC\n", False))

    def test_insertions_at_replacement_boundaries(self):
        base = "a\nb\nc\n"
        added = "a\nfirst\nb\nlast\nc\n"
        changed = "a\nB\nc\n"
        for game, mod in ((added, changed), (changed, added)):
            self.assertEqual(merge_text(game, base, mod), ("a\nfirst\nB\nlast\nc\n", False))

    def test_different_insertions_in_same_gap_need_review(self):
        merged, conflict = merge_text("a\nx\nb\n", "a\nb\n", "a\ny\nb\n")
        self.assertTrue(conflict)
        self.assertIn("<<<<<<< current\nx\n", merged)
        self.assertIn("=======\ny\n", merged)

    def test_insertion_inside_deleted_range_needs_review(self):
        _, conflict = merge_text("a\nd\n", "a\nb\nc\nd\n", "a\nb\nextra\nc\nd\n")
        self.assertTrue(conflict)

    def test_same_change_survives_once(self):
        self.assertEqual(merge_text("x\na\nb\n", "a\nb\n", "x\na\nB\n"), ("x\na\nB\n", False))
