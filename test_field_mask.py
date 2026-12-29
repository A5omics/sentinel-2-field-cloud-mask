"""Offline checks. Run python -m unittest in the example directory."""
import unittest

from field_mask import summarize


class FieldTest(unittest.TestCase):
    def test_keep_no_data_in_denominator(self):
        counts = [1, 0, 0, 0, 2, 3, 4, 0, 0, 0, 0, 0]
        self.assertTrue(summarize(counts, 90)["passes"])
        self.assertFalse(summarize(counts, 91)["passes"])

    def test_partial_field(self):
        counts = [0, 0, 0, 0, 2, 141, 0, 0, 0, 0, 31, 0]
        self.assertTrue(summarize(counts, 82.18)["passes"])
        self.assertFalse(summarize(counts, 82.19)["passes"])

    def test_no_usable_cells(self):
        self.assertFalse(summarize([0] * 8 + [2260, 240, 0, 0], 0)["passes"])
        with self.assertRaises(ValueError):
            summarize([0] * 12)

    def test_exact_decimal_cutoffs(self):
        for clear, total, cutoff in [(56, 625, 8.96), (2251, 2500, 90.04)]:
            counts = [0] * 12
            counts[4], counts[9] = clear, total - clear
            self.assertTrue(summarize(counts, cutoff)["passes"])
            self.assertFalse(summarize(counts, cutoff + 1e-10)["passes"])
