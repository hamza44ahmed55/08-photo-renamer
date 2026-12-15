"""Reading the few EXIF fields a name needs, and refusing the rest safely."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import support
from photo_renamer import exif


class FindTests(unittest.TestCase):
    def test_a_jpeg_with_exif_is_found(self):
        block = exif.find_exif_block(support.jpeg_with_exif())
        self.assertIsNotNone(block)
        self.assertTrue(block.startswith(b"II") or block.startswith(b"MM"))

    def test_a_jpeg_without_exif_returns_nothing(self):
        self.assertIsNone(exif.find_exif_block(support.jpeg_without_exif()))

    def test_a_png_is_not_even_looked_at(self):
        self.assertIsNone(exif.find_exif_block(support.png()))


class ReadTests(unittest.TestCase):
    def test_the_date_the_place_and_the_orientation_are_read(self):
        data = exif.read_exif(support.jpeg_with_exif(latitude=24.09, longitude=32.9, orientation=6))
        self.assertEqual(data.taken_at, "2026:03:14 15:30:12")
        self.assertAlmostEqual(data.latitude, 24.09, places=3)
        self.assertAlmostEqual(data.longitude, 32.9, places=3)
        self.assertEqual(data.orientation, 6)
        self.assertTrue(data.has_place)

    def test_a_photo_from_the_southern_and_western_hemispheres_is_not_flipped(self):
        data = exif.read_exif(support.jpeg_with_exif(latitude=-33.9, longitude=-70.6))
        self.assertLess(data.latitude, 0)
        self.assertLess(data.longitude, 0)

    def test_a_photo_with_no_place_says_so(self):
        data = exif.read_exif(support.jpeg_with_exif())
        self.assertFalse(data.has_place)
        self.assertIsNone(data.latitude)

    def test_the_file_date_is_used_when_the_shutter_date_is_missing(self):
        data = exif.read_exif(support.jpeg_with_exif(taken_at=None, file_date="2025:01:02 03:04:05"))
        self.assertEqual(data.taken_at, "2025:01:02 03:04:05")

    def test_a_block_with_no_date_at_all_reads_as_empty_not_as_an_error(self):
        data = exif.read_exif(support.jpeg_with_exif(taken_at=None))
        self.assertEqual(data.taken_at, "")


class RefusalTests(unittest.TestCase):
    def test_a_truncated_block_is_refused_with_a_reason(self):
        with self.assertRaises(exif.ExifError) as caught:
            exif.read_exif(support.broken_exif())
        self.assertIn("past the end", str(caught.exception))

    def test_a_jpeg_without_a_block_is_refused_with_a_reason(self):
        with self.assertRaises(exif.ExifError) as caught:
            exif.read_exif(support.jpeg_without_exif())
        self.assertIn("no EXIF block", str(caught.exception))

    def test_a_block_that_is_not_a_tiff_structure_is_refused(self):
        payload = exif.EXIF_HEADER + b"XX" + b"\x00" * 20
        app1 = b"\xff\xe1" + (len(payload) + 2).to_bytes(2, "big") + payload
        with self.assertRaises(exif.ExifError):
            exif.read_exif(b"\xff\xd8" + app1 + b"\xff\xd9")

    def test_a_header_that_lies_about_its_length_does_not_loop_forever(self):
        data = b"\xff\xd8" + b"\xff\xe1" + b"\x00\x01" + b"\x00" * 8
        with self.assertRaises(exif.ExifError):
            exif.read_exif(data)


class ContainerTests(unittest.TestCase):
    def test_the_container_is_named_for_the_message_a_person_reads(self):
        self.assertEqual(exif.container(support.jpeg_with_exif()), "jpeg")
        self.assertEqual(exif.container(support.png()), "png")
        self.assertEqual(exif.container(b"\x00\x00\x00\x18ftypheic" + b"\x00" * 8), "heic")
        self.assertEqual(exif.container(b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 8), "mp4")
        self.assertEqual(exif.container(b"GIF89a" + b"\x00" * 8), "gif")
        self.assertEqual(exif.container(b"not a photo"), "unknown")


if __name__ == "__main__":
    unittest.main()
