"""Unit and integration tests for fastfetch_chafa."""

from __future__ import annotations

import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fastfetch_chafa.config import DEFAULT_MODULES_PRIORITY
from fastfetch_chafa.discovery import find_chafa, find_fastfetch
from fastfetch_chafa.image_info import (
    compute_target_cells,
    extract_clean_sixel,
    measure_ansi_cells,
    measure_sixel_cells,
    read_image_dimensions,
    resolve_padding,
    select_adaptive_structure,
    should_stack_top,
)


class LayoutTests(unittest.TestCase):
    def test_read_png_dimensions(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
            tf.write(b"\x89PNG\r\n\x1a\n")
            tf.write(struct.pack(">I4s", 13, b"IHDR"))
            tf.write(struct.pack(">IIBBBBB", 640, 480, 8, 6, 0, 0, 0))
            path = tf.name
        try:
            self.assertEqual(read_image_dimensions(path), (640, 480))
        finally:
            os.unlink(path)

    def test_resolve_auto_padding_and_overrides(self) -> None:
        cfg_pad = {"top": "auto", "left": "auto", "right": "auto"}
        self.assertEqual(resolve_padding(78, 18, cfg_pad), (0, 1, 2))
        self.assertEqual(resolve_padding(120, 34, cfg_pad), (1, 2, 3))
        self.assertEqual(resolve_padding(180, 48, cfg_pad), (1, 3, 4))
        self.assertEqual(resolve_padding(180, 48, cfg_pad, override_top=4, override_left=5), (4, 5, 4))

    def test_aspect_preserved_with_padding(self) -> None:
        w, h = compute_target_cells(
            120, 35, 10, 20, (1024, 1024), pad_left=2, pad_right=3, pad_top=1
        )
        self.assertGreaterEqual(w, 20)
        self.assertAlmostEqual(w / h, 2.0, delta=0.15)

        nw, nh = compute_target_cells(
            75, 24, 10, 20, (1024, 1024), min_info_cols=54, pad_left=1, pad_right=2, pad_top=1
        )
        self.assertLessEqual(nw, 18)
        self.assertLessEqual(nh, 18)

    def test_auto_stack_detection(self) -> None:
        self.assertFalse(should_stack_top(120, 40, pad_left=2, pad_right=3, min_text_cols=54))
        self.assertTrue(should_stack_top(68, 16, pad_left=1, pad_right=2, min_text_cols=54))

    def test_adaptive_structure_aligns_top_and_centers_tall_logo(self) -> None:
        # Short logo matching text height: only pad_top Break(s) at start
        short_s = select_adaptive_structure(10, DEFAULT_MODULES_PRIORITY, pad_top=1, logo_rows=10, text_valign="center")
        self.assertTrue(short_s.startswith("Break:Title:"))

        # Fullscreen tall logo (34 rows) vs ~23 rows of text: adds centering Breaks
        tall_s = select_adaptive_structure(26, DEFAULT_MODULES_PRIORITY, pad_top=1, logo_rows=34, text_valign="center")
        leading_breaks = 0
        for part in tall_s.split(":"):
            if part == "Break":
                leading_breaks += 1
            else:
                break
        self.assertGreater(leading_breaks, 1)

    def test_extract_and_measure_sixel(self) -> None:
        raw = b'\x1b[?25l\x1bP0;1;0q"1;1;305;281#0;2;0;0;0~\x1b\\\r\n\x1b[?25h'
        clean = extract_clean_sixel(raw)
        self.assertTrue(clean.startswith(b"\x1bP"))
        self.assertTrue(clean.endswith(b"\x1b\\"))
        self.assertEqual(measure_sixel_cells(clean, 10, 20, (1, 1)), (31, 15))

    def test_measure_ansi_cells(self) -> None:
        sample = "\x1b[38;2;255;0;0m████\x1b[0m\n\x1b[32m██████\x1b[0m\n".encode("utf-8")
        self.assertEqual(measure_ansi_cells(sample), (6, 2))

    def test_binary_discovery(self) -> None:
        self.assertIsNotNone(find_fastfetch())
        self.assertIsNotNone(find_chafa())


if __name__ == "__main__":
    unittest.main()
