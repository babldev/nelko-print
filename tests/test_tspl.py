"""Unit tests for nelko_print.tspl (no physical printer required)."""

from __future__ import annotations

import unittest
from PIL import Image, ImageDraw

from nelko_print.tspl import build_tspl_page, fit_to_label


class TestTspl(unittest.TestCase):
    def test_white_label_polarity_is_all_ones(self) -> None:
        img = Image.new("RGB", (800, 1200), "white")
        page = build_tspl_page(img)
        self.assertEqual(page.white_ratio, 1.0)
        self.assertIn(b"BITMAP 6,9,100,1200,0,", page.tspl_payload)
        self.assertIn(b"\r\nPRINT 1,1\r\n", page.tspl_payload)

    def test_landscape_auto_rotates_to_portrait(self) -> None:
        img = Image.new("RGB", (1200, 800), "white")
        draw = ImageDraw.Draw(img)
        draw.rectangle([0, 0, 200, 200], fill="black")
        fitted = fit_to_label(img, auto_rotate=True)
        self.assertEqual(fitted.size, (800, 1200))

    def test_dark_label_safety_guard(self) -> None:
        img = Image.new("RGB", (800, 1200), "black")
        with self.assertRaises(ValueError):
            build_tspl_page(img)
        page = build_tspl_page(img, allow_dark=True)
        self.assertEqual(page.white_ratio, 0.0)

    def test_dither_and_copies(self) -> None:
        img = Image.new("L", (400, 600), 200)
        page = build_tspl_page(img, dither=True, copies=3, density=10)
        self.assertIn(b"DENSITY 10\r\n", page.tspl_payload)
        self.assertIn(b"\r\nPRINT 1,3\r\n", page.tspl_payload)


if __name__ == "__main__":
    unittest.main()
