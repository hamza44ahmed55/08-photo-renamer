"""The record of what moved, and the way back."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import support
from photo_renamer import journal, plan as planner


def make_folder(files):
    """A temporary folder holding exactly the files given."""
    folder = tempfile.mkdtemp()
    for name, data in files.items():
        with open(os.path.join(folder, name), "wb") as handle:
            handle.write(data)
    return folder


class WriteTests(unittest.TestCase):
    def test_the_journal_records_both_names(self):
        folder = make_folder({})
        path = journal.write(folder, [("IMG_1.jpg", "2026-03-14_153012.jpg")])
        self.assertTrue(os.path.exists(path))
        with open(path, encoding="utf-8") as handle:
            lines = handle.read().strip().splitlines()
        self.assertEqual(lines[0], "when,old_name,new_name")
        self.assertIn("IMG_1.jpg,2026-03-14_153012.jpg", lines[1])

    def test_a_second_batch_is_appended_not_replaced(self):
        folder = make_folder({})
        journal.write(folder, [("a.jpg", "x.jpg")])
        journal.write(folder, [("b.jpg", "y.jpg")])
        with open(journal.journal_path(folder), encoding="utf-8") as handle:
            self.assertEqual(len(handle.read().strip().splitlines()), 3)

    def test_only_the_last_batch_is_returned_for_an_undo(self):
        folder = make_folder({})
        journal.write(folder, [("a.jpg", "x.jpg")])
        journal.write(folder, [("b.jpg", "y.jpg")])
        self.assertEqual(journal.read(folder), [("b.jpg", "y.jpg")])


class UndoTests(unittest.TestCase):
    def test_an_undo_puts_the_names_back(self):
        folder = make_folder({"IMG_0001.jpg": support.jpeg_with_exif(taken_at="2026:03:14 15:30:12")})
        plan = planner.build_plan(folder)
        journal.write(folder, [(entry.old_name, entry.new_name) for entry in plan.entries])
        planner.apply_plan(plan)
        self.assertEqual(sorted(os.listdir(folder)),
                         sorted(["2026-03-14_153012.jpg", journal.JOURNAL_NAME]))

        rows = journal.undo(folder)
        self.assertEqual([row.ok for row in rows], [True])
        self.assertEqual(sorted(os.listdir(folder)),
                         sorted(["IMG_0001.jpg", journal.JOURNAL_NAME]))

    def test_an_undo_of_a_swap_is_itself_a_swap(self):
        # Two photos that carry each other's names: undoing has to move both, or
        # the first one back finds its old name still taken.
        folder = make_folder({
            "2026-01-01_000000.jpg": support.jpeg_with_exif(taken_at="2026:05:05 05:05:05"),
            "2026-05-05_050505.jpg": support.jpeg_with_exif(taken_at="2026:01:01 00:00:00"),
        })
        plan = planner.build_plan(folder)
        journal.write(folder, [(entry.old_name, entry.new_name) for entry in plan.entries])
        planner.apply_plan(plan)
        rows = journal.undo(folder)
        self.assertTrue(all(row.ok for row in rows), [row.reason for row in rows])
        self.assertEqual(sorted(name for name in os.listdir(folder) if name.endswith(".jpg")),
                         ["2026-01-01_000000.jpg", "2026-05-05_050505.jpg"])
        self.assertFalse([name for name in os.listdir(folder) if name.startswith(".undoing-")])

    def test_a_file_that_vanished_is_reported_not_fatal(self):
        folder = make_folder({})
        journal.write(folder, [("gone.jpg", "2026-01-01_000000.jpg")])
        rows = journal.undo(folder)
        self.assertFalse(rows[0].ok)
        self.assertIn("not there any more", rows[0].reason)

    def test_an_original_name_that_is_taken_again_is_reported(self):
        folder = make_folder({"IMG_1.jpg": b"new photo with the old name"})
        with open(os.path.join(folder, "2026-01-01_000000.jpg"), "wb") as handle:
            handle.write(b"renamed")
        journal.write(folder, [("IMG_1.jpg", "2026-01-01_000000.jpg")])
        rows = journal.undo(folder)
        self.assertFalse(rows[0].ok)
        self.assertIn("taken again", rows[0].reason)

    def test_undoing_with_no_journal_says_so(self):
        folder = make_folder({})
        with self.assertRaises(ValueError) as caught:
            journal.undo(folder)
        self.assertIn("nothing to undo", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
