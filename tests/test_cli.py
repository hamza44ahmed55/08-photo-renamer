"""The command line: the words a person reads and the exit code a script reads."""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import support
from photo_renamer import journal, plan as planner
from photo_renamer.cli import main


def run(*argv):
    """Run the command line and return (exit code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


class Folder:
    def __init__(self, files):
        self.path = tempfile.mkdtemp()
        for name, data in files.items():
            with open(os.path.join(self.path, name), "wb") as handle:
                handle.write(data)

    def names(self):
        return sorted(os.listdir(self.path))


class PlanTests(unittest.TestCase):
    def test_a_plan_prints_the_change_and_touches_nothing(self):
        folder = Folder({"IMG_0001.jpg": support.jpeg_with_exif(taken_at="2026:03:14 15:30:12")})
        code, out, err = run("plan", folder.path)
        self.assertEqual(code, 0, err)
        self.assertIn("IMG_0001.jpg", out)
        self.assertIn("2026-03-14_153012.jpg", out)
        self.assertIn("dry run", out)
        self.assertEqual(folder.names(), ["IMG_0001.jpg"])

    def test_the_plan_says_when_a_name_rests_on_the_file_time(self):
        folder = Folder({"shot.png": support.png()})
        code, out, _ = run("plan", folder.path)
        self.assertEqual(code, 0)
        self.assertIn("the file time", out)

    def test_a_folder_that_is_not_there_is_one_line_and_exit_two(self):
        code, out, err = run("plan", "/definitely/not/a/folder")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("error:", err)
        self.assertNotIn("Traceback", err)

    def test_a_bad_template_is_refused_with_the_real_tokens(self):
        folder = Folder({"IMG_0001.jpg": support.jpeg_with_exif()})
        code, _, err = run("plan", folder.path, "--template", "{date}_{nope}{ext}")
        self.assertEqual(code, 2)
        self.assertIn("{place}", err)

    def test_the_json_plan_carries_the_source_of_every_date(self):
        folder = Folder({"IMG_0001.jpg": support.jpeg_with_exif(), "shot.png": support.png()})
        code, out, _ = run("plan", folder.path, "--json")
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["renames"], 2)
        self.assertEqual(payload["sources"], {"exif": 1, "file time": 1})
        self.assertEqual(payload["entries"][0]["to"].endswith(".jpg"), True)


class ApplyTests(unittest.TestCase):
    def test_apply_renames_and_writes_the_journal(self):
        folder = Folder({"IMG_0002.jpg": support.jpeg_with_exif(taken_at="2026:03:14 15:30:12")})
        code, out, err = run("apply", folder.path)
        self.assertEqual(code, 0, err)
        self.assertIn("2026-03-14_153012.jpg", out)
        self.assertIn("Journal", out)
        self.assertIn("2026-03-14_153012.jpg", folder.names())
        self.assertIn(journal.JOURNAL_NAME, folder.names())

    def test_apply_with_nothing_to_do_changes_nothing(self):
        folder = Folder({"2026-03-14_153012.jpg": support.jpeg_with_exif(taken_at="2026:03:14 15:30:12")})
        code, out, _ = run("apply", folder.path)
        self.assertEqual(code, 0)
        self.assertIn("nothing to change", out.lower())
        self.assertNotIn(journal.JOURNAL_NAME, folder.names())

    def test_apply_json_lists_what_moved(self):
        folder = Folder({"IMG_0003.jpg": support.jpeg_with_exif()})
        code, out, _ = run("apply", folder.path, "--json")
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["renamed"], 1)
        self.assertEqual(payload["moved"][0]["from"], "IMG_0003.jpg")


class JournalSafetyTests(unittest.TestCase):
    def test_a_plan_that_cannot_run_leaves_no_journal_behind(self):
        # The CLI checks the plan before it writes the journal, so a journal can
        # never list a rename that did not happen. The plan is made invalid here
        # on purpose, because build_plan itself never produces one.
        folder = Folder({"IMG_0006.jpg": support.jpeg_with_exif(taken_at="2026:03:14 15:30:12")})
        plan = planner.build_plan(folder.path)
        first = plan.entries[0]
        plan.entries.append(planner.Entry(first.path, first.old_name, first.new_name,
                                          first.taken_at, first.source))
        with mock.patch("photo_renamer.cli.planner.build_plan", return_value=plan):
            code, _, err = run("apply", folder.path)
        self.assertEqual(code, 2)
        self.assertIn("same name", err)
        self.assertNotIn(journal.JOURNAL_NAME, folder.names())


class UndoTests(unittest.TestCase):
    def test_undo_puts_the_names_back_after_an_apply(self):
        folder = Folder({"IMG_0004.jpg": support.jpeg_with_exif(taken_at="2026:03:14 15:30:12")})
        run("apply", folder.path)
        code, out, err = run("undo", folder.path)
        self.assertEqual(code, 0, err)
        self.assertIn("Put back: 1", out)
        self.assertEqual(folder.names(), sorted(["IMG_0004.jpg", journal.JOURNAL_NAME]))

    def test_undo_with_no_journal_is_one_line_and_exit_two(self):
        folder = Folder({})
        code, _, err = run("undo", folder.path)
        self.assertEqual(code, 2)
        self.assertIn("nothing to undo", err)

    def test_undo_reports_a_file_that_cannot_be_put_back(self):
        folder = Folder({})
        journal.write(folder.path, [("gone.jpg", "2026-01-01_000000.jpg")])
        code, out, _ = run("undo", folder.path)
        self.assertEqual(code, 1)
        self.assertIn("Could not: 1", out)


class HelpTests(unittest.TestCase):
    def test_help_names_the_three_commands_and_the_tokens(self):
        code, out, _ = run("--help")
        self.assertEqual(code, 0)
        for command in ("plan", "apply", "undo", "{date}", "{place}"):
            self.assertIn(command, out)

    def test_no_command_and_an_unknown_one_both_exit_two(self):
        self.assertEqual(run()[0], 2)
        code, _, err = run("rename", "/tmp")
        self.assertEqual(code, 2)
        self.assertIn("unknown command", err)


if __name__ == "__main__":
    unittest.main()
