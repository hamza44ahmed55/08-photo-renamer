"""Reading a folder and deciding what to do, without touching anything."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import support
from photo_renamer import naming, plan as planner


def make_folder(files):
    """A temporary folder holding exactly the files given."""
    folder = tempfile.mkdtemp()
    for name, data in files.items():
        with open(os.path.join(folder, name), "wb") as handle:
            handle.write(data)
    return folder


class BuildTests(unittest.TestCase):
    def test_a_photo_is_named_by_the_day_it_was_taken(self):
        folder = make_folder({"IMG_0001.jpg": support.jpeg_with_exif(taken_at="2026:03:14 15:30:12")})
        plan = planner.build_plan(folder)
        self.assertEqual(plan.renames, 1)
        self.assertEqual(plan.entries[0].new_name, "2026-03-14_153012.jpg")
        self.assertEqual(plan.entries[0].source, "exif")

    def test_the_place_is_added_when_the_photo_has_one(self):
        folder = make_folder({"IMG_0002.jpg": support.jpeg_with_exif(
            taken_at="2026:03:14 15:30:12", latitude=24.09, longitude=32.9)})
        plan = planner.build_plan(folder)
        self.assertEqual(plan.entries[0].new_name, "2026-03-14_153012_24.09N_32.90E.jpg")

    def test_the_plan_writes_nothing(self):
        folder = make_folder({"IMG_0003.jpg": support.jpeg_with_exif()})
        before = sorted(os.listdir(folder))
        planner.build_plan(folder)
        self.assertEqual(sorted(os.listdir(folder)), before)

    def test_two_photos_taken_in_the_same_second_both_get_a_name(self):
        folder = make_folder({
            "a.jpg": support.jpeg_with_exif(taken_at="2026:03:14 15:30:12"),
            "b.jpg": support.jpeg_with_exif(taken_at="2026:03:14 15:30:12"),
        })
        plan = planner.build_plan(folder)
        self.assertEqual(sorted(entry.new_name for entry in plan.entries),
                         ["2026-03-14_153012.jpg", "2026-03-14_153012_2.jpg"])

    def test_photos_are_numbered_in_the_order_of_the_day_not_the_alphabet(self):
        folder = make_folder({
            "zzz.jpg": support.jpeg_with_exif(taken_at="2026:03:14 09:00:00"),
            "aaa.jpg": support.jpeg_with_exif(taken_at="2026:03:14 09:00:00"),
        })
        plan = planner.build_plan(folder)
        self.assertEqual([entry.old_name for entry in plan.entries], ["aaa.jpg", "zzz.jpg"])

    def test_a_file_that_is_not_a_photo_is_left_alone_and_listed(self):
        folder = make_folder({"notes.txt": b"shopping list", "IMG_0004.jpg": support.jpeg_with_exif()})
        plan = planner.build_plan(folder)
        self.assertEqual(plan.skipped, ["notes.txt"])
        self.assertEqual(plan.renames, 1)

    def test_a_photo_already_named_correctly_is_not_renamed_again(self):
        folder = make_folder({"2026-03-14_153012.jpg": support.jpeg_with_exif(taken_at="2026:03:14 15:30:12")})
        plan = planner.build_plan(folder)
        self.assertEqual(plan.renames, 0)
        self.assertEqual(plan.unchanged, ["2026-03-14_153012.jpg"])

    def test_a_png_uses_the_file_time_and_says_so(self):
        folder = make_folder({"shot.png": support.png()})
        plan = planner.build_plan(folder)
        entry = plan.entries[0]
        self.assertEqual(entry.source, "file time")
        self.assertIn("no EXIF in a png file", entry.note)

    def test_a_photo_with_broken_exif_still_gets_a_name_from_the_file_time(self):
        folder = make_folder({"broken.jpg": support.broken_exif()})
        plan = planner.build_plan(folder)
        entry = plan.entries[0]
        self.assertEqual(entry.source, "file time")
        self.assertIn("EXIF unreadable", entry.note)

    def test_a_folder_that_is_not_there_is_refused(self):
        with self.assertRaises(ValueError):
            planner.build_plan("/definitely/not/a/folder")

    def test_a_template_with_an_unknown_token_is_refused_before_anything_is_read(self):
        folder = make_folder({"IMG_0005.jpg": support.jpeg_with_exif()})
        with self.assertRaises(naming.TemplateError):
            planner.build_plan(folder, "{date}_{nope}{ext}")

    def test_a_custom_template_is_used_and_made_safe(self):
        folder = make_folder({"IMG_0006.jpg": support.jpeg_with_exif(taken_at="2026:03:14 15:30:12")})
        plan = planner.build_plan(folder, "{date} {name}{ext}")
        self.assertEqual(plan.entries[0].new_name, "2026-03-14_IMG_0006.jpg")

    def test_the_plan_counts_where_each_date_came_from(self):
        folder = make_folder({"a.jpg": support.jpeg_with_exif(), "b.png": support.png()})
        self.assertEqual(planner.build_plan(folder).sources(), {"exif": 1, "file time": 1})


class ValidateTests(unittest.TestCase):
    def test_a_plan_is_checked_before_anything_is_written(self):
        folder = make_folder({"a.jpg": support.jpeg_with_exif(taken_at="2026:03:14 15:30:12")})
        plan = planner.build_plan(folder)
        first = plan.entries[0]
        plan.entries.append(planner.Entry(first.path, first.old_name, first.new_name,
                                          first.taken_at, first.source))
        with self.assertRaises(ValueError):
            planner.validate_plan(plan)
        self.assertEqual(sorted(os.listdir(folder)), ["a.jpg"])


class ApplyTests(unittest.TestCase):
    def test_applying_renames_the_files_on_disk(self):
        folder = make_folder({"IMG_0007.jpg": support.jpeg_with_exif(taken_at="2026:03:14 15:30:12")})
        moved = planner.apply_plan(planner.build_plan(folder))
        self.assertEqual(len(moved), 1)
        self.assertEqual(sorted(os.listdir(folder)), ["2026-03-14_153012.jpg"])

    def test_a_file_already_sitting_on_a_temporary_name_is_not_touched(self):
        # The staging directory is made fresh for every run, so nothing the
        # folder already holds can be overwritten by a guessed name.
        folder = make_folder({
            "IMG_0009.jpg": support.jpeg_with_exif(taken_at="2026:03:14 15:30:12"),
            ".renaming-0-1.tmp": b"somebody else's file",
        })
        plan = planner.build_plan(folder)
        planner.apply_plan(plan)
        with open(os.path.join(folder, ".renaming-0-1.tmp"), "rb") as handle:
            self.assertEqual(handle.read(), b"somebody else's file")
        self.assertIn("2026-03-14_153012.jpg", os.listdir(folder))

    def test_two_files_wanting_one_name_stops_the_whole_apply(self):
        folder = make_folder({"a.jpg": support.jpeg_with_exif(taken_at="2026:03:14 15:30:12")})
        plan = planner.build_plan(folder)
        first = plan.entries[0]
        plan.entries.append(planner.Entry(first.path, first.old_name, first.new_name,
                                          first.taken_at, first.source))
        with self.assertRaises(ValueError):
            planner.apply_plan(plan)
        self.assertEqual(sorted(os.listdir(folder)), ["a.jpg"])

    def test_two_photos_can_swap_names_without_one_being_lost(self):
        # Each photo currently carries the other one's name, which is exactly
        # what happens after a bad sort of a folder. Nothing may be overwritten.
        folder = make_folder({
            "2026-01-01_000000.jpg": support.jpeg_with_exif(taken_at="2026:05:05 05:05:05"),
            "2026-05-05_050505.jpg": support.jpeg_with_exif(taken_at="2026:01:01 00:00:00"),
        })
        plan = planner.build_plan(folder)
        moved = planner.apply_plan(plan)
        self.assertEqual(len(moved), 2)
        self.assertEqual(sorted(os.listdir(folder)),
                         ["2026-01-01_000000.jpg", "2026-05-05_050505.jpg"])
        with open(os.path.join(folder, "2026-05-05_050505.jpg"), "rb") as handle:
            self.assertTrue(handle.read().startswith(b"\xff\xd8"), "a real photo, not a leftover")
        self.assertFalse([name for name in os.listdir(folder) if name.startswith(".renaming-")])

    def test_a_target_name_taken_by_a_file_that_stays_put_stops_the_apply(self):
        folder = make_folder({
            "IMG_0008.jpg": support.jpeg_with_exif(taken_at="2026:03:14 15:30:12"),
            "2026-03-14_153012.jpg.bak": b"keep out",
        })
        plan = planner.build_plan(folder)
        first = plan.entries[0]
        plan.entries[0] = planner.Entry(first.path, first.old_name, "2026-03-14_153012.jpg.bak",
                                        first.taken_at, first.source)
        with self.assertRaises(ValueError):
            planner.apply_plan(plan)


if __name__ == "__main__":
    unittest.main()
