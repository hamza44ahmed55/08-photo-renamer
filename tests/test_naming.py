"""Turning a moment and a place into a name, and keeping names apart."""

import unittest

from photo_renamer import naming


class PlaceTests(unittest.TestCase):
    def test_a_fix_becomes_a_short_sortable_place(self):
        self.assertEqual(naming.place_token(24.09, 32.9), "_24.09N_32.90E")

    def test_the_hemispheres_are_kept(self):
        self.assertEqual(naming.place_token(-33.9, -70.6), "_33.90S_70.60W")

    def test_no_fix_means_no_place(self):
        self.assertEqual(naming.place_token(None, None), "")
        self.assertEqual(naming.place_token(24.0, None), "")


class TemplateTests(unittest.TestCase):
    def test_the_default_template_produces_a_sortable_name(self):
        name = naming.render(naming.DEFAULT_TEMPLATE, "2026-03-14", "153012", "_24.09N_32.90E", "", ".jpg")
        self.assertEqual(name, "2026-03-14_153012_24.09N_32.90E.jpg")

    def test_a_name_without_a_place_has_no_double_separator(self):
        name = naming.render(naming.DEFAULT_TEMPLATE, "2026-03-14", "153012", "", "", ".jpg")
        self.assertEqual(name, "2026-03-14_153012.jpg")

    def test_an_unknown_token_is_refused_with_the_real_ones_listed(self):
        with self.assertRaises(naming.TemplateError) as caught:
            naming.check_template("{date}_{nope}{ext}")
        message = str(caught.exception)
        self.assertIn("{nope}", message)
        self.assertIn("{place}", message)

    def test_a_template_that_cannot_be_sorted_or_typed_is_refused(self):
        with self.assertRaises(naming.TemplateError):
            naming.check_template("{time}{ext}")
        with self.assertRaises(naming.TemplateError):
            naming.check_template("{date}_{time}")

    def test_the_original_name_can_be_kept_in_the_new_one(self):
        name = naming.render("{date}_{name}{ext}", "2026-03-14", "153012", name="IMG_0042", ext=".jpg")
        self.assertEqual(name, "2026-03-14_IMG_0042.jpg")

    def test_the_extension_keeps_its_case_and_type(self):
        self.assertEqual(naming.render("{date}{ext}", "2026-03-14", "153012", ext=".jpeg"),
                         "2026-03-14.jpeg")


class SafetyTests(unittest.TestCase):
    def test_characters_that_break_a_path_are_replaced(self):
        self.assertEqual(naming.sanitise("a/b:c*d?e"), "a-b-c-d-e")

    def test_spaces_become_underscores_so_names_stay_searchable(self):
        self.assertEqual(naming.sanitise("my  photo name.jpg"), "my_photo_name.jpg")

    def test_a_name_that_would_be_empty_is_refused(self):
        with self.assertRaises(ValueError):
            naming.sanitise("///")

    def test_a_very_long_name_is_cut_but_keeps_its_extension(self):
        name = naming.sanitise("x" * 400 + ".jpg")
        self.assertLessEqual(len(name), naming.MAX_LENGTH + 4)
        self.assertTrue(name.endswith(".jpg"))


class SequenceTests(unittest.TestCase):
    def test_a_free_name_is_kept(self):
        self.assertEqual(naming.with_sequence("a.jpg", set()), "a.jpg")

    def test_a_taken_name_gets_the_next_number(self):
        self.assertEqual(naming.with_sequence("a.jpg", {"a.jpg"}), "a_2.jpg")
        self.assertEqual(naming.with_sequence("a.jpg", {"a.jpg", "a_2.jpg"}), "a_3.jpg")

    def test_the_comparison_ignores_case_because_a_phone_does(self):
        self.assertEqual(naming.with_sequence("A.JPG", {"a.jpg"}), "A_2.JPG")


if __name__ == "__main__":
    unittest.main()
