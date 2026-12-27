"""Geometry and raster checks for the automatic line-art branch."""

from __future__ import annotations

import importlib.util
import unittest

import curves
import cv2 as cv
import numpy as np
import vectors
from bridge import propose
from pipeline import analyze, packed

HAS_RENDERER = importlib.util.find_spec("pymupdf") is not None


def illustration():
    image = np.full((200, 240, 3), 255, np.uint8)
    cv.circle(image, (115, 80), 56, (240, 170, 60), -1, lineType=cv.LINE_AA)
    cv.circle(image, (115, 80), 56, (0, 0, 0), 2, lineType=cv.LINE_AA)
    cv.line(image, (20, 160), (210, 160), (0, 0, 0), 2, lineType=cv.LINE_AA)
    cv.line(image, (20, 180), (210, 180), (173, 168, 164), 1, lineType=cv.LINE_AA)
    return image


def raster(paths, size):
    import pymupdf

    w, h = size
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}">'
    svg += "".join(f'<path d="{p["d"]}" fill="{p["color"]}"/>' for p in paths)
    with pymupdf.open(stream=(svg + "</svg>").encode(), filetype="svg") as doc:
        pix = doc[0].get_pixmap()
        return np.frombuffer(pix.samples, np.uint8).reshape(h, w, 3)


class FittedContours(unittest.TestCase):
    def test_rectangular_bar_keeps_corners_and_pixel_edges(self):
        mask = np.zeros((70, 113), np.uint8)
        mask[13:22, 15:100] = 255
        self.assertEqual(curves.trace(mask), "M15 13L15 22L100 22L100 13Z")
        self.assertEqual(curves.trace(mask * 0), "")

    def test_too_many_points_fails_instead_of_truncating(self):
        mask = np.zeros((96, 96), np.uint8)
        cv.circle(mask, (48, 48), 30, 255, -1)
        with self.assertRaises(curves.TooComplex):
            curves.trace(mask, budget=10)

    def test_curved_glyph_can_be_previewed(self):
        mask = np.zeros((96, 96), np.uint8)
        cv.circle(mask, (48, 48), 30, 255, -1)
        cv.circle(mask, (48, 48), 18, 0, -1)
        d = vectors.glyph(mask)
        self.assertEqual(d.count("Z"), 2)
        self.assertIn("C", d)
        layer = dict(
            id="l0",
            name="round",
            visible=True,
            opacity=1,
            x=0,
            y=0,
            paths=[dict(d=d, color="#004488")],
            shadow=None,
        )
        result = propose(dict(width=96, height=96, layers=[layer]), packed({"test": "mask"}))
        self.assertIsNone(result["revision"])
        self.assertIn(d, result["svg"])

    @unittest.skipUnless(HAS_RENDERER, "requires optional PyMuPDF")
    def test_nested_holes_and_tiny_island(self):
        mask = np.zeros((164, 164), np.uint8)
        for r, t in [(68, 255), (46, 0), (8, 255)]:
            cv.circle(mask, (82, 82), r, t, -1)
        actual = raster([dict(color="#000000", d=curves.trace(mask))], (164, 164))
        black = actual[:, :, 0] < 128
        self.assertTrue(black[82, 82])
        self.assertFalse(black[82, 103])
        self.assertTrue(black[82, 142])
        self.assertLess(np.count_nonzero(black != (mask > 0)), 230)

    @unittest.skipUnless(HAS_RENDERER, "requires optional PyMuPDF")
    def test_thin_strokes_and_opposed_tips_survive(self):
        mask = np.zeros((80, 220), np.uint8)
        cv.fillPoly(mask, [np.int32([[8, 31], [99, 26], [211, 31], [99, 35]])], 255)
        cv.line(mask, (20, 52), (203, 52), 255, 1)
        got = raster([dict(color="#000000", d=curves.trace(mask))], (220, 80))
        self.assertTrue((got[52, 23:197, 0] < 128).all())
        self.assertTrue(np.any(got[29:34, 8:18, 0] < 170))
        self.assertTrue(np.any(got[29:34, 201:213, 0] < 170))


class LineworkTest(unittest.TestCase):
    def test_no_implicit_mask_edit_and_determinism(self):
        image = illustration()
        before = image.copy()
        mask = np.full(image.shape[:2], 255, np.uint8)
        methods = set()
        paints = vectors.quantize(image, mask, 15, 60000, methods=methods)
        self.assertEqual(methods, {"ink-cubic-v1"})
        self.assertEqual(paints, vectors.quantize(image, mask, 15, 60000))
        np.testing.assert_array_equal(image, before)
        self.assertTrue(np.all(mask == 255))
        self.assertLessEqual(sum(len(q["d"]) for q in paints), 60000)

    def test_cv_only_candidate_and_preview(self):
        image = illustration()
        data = analyze(image[None], {"pts": [0]}, use_model=False)
        self.assertIn("ink-cubic-v1", data["evidence"]["paintMethods"])
        layer = data["scene"]["layers"][0]
        self.assertEqual(layer["paths"][0]["d"], "M0 0L240 0L240 200L0 200Z")
        preview = propose(data["scene"], packed(data["evidence"]))
        self.assertIn("C", preview["svg"])
        self.assertIsNone(preview["revision"])

    def test_pale_flat_art_has_no_invented_dark_ink(self):
        image = np.full((96, 160, 3), 255, np.uint8)
        image[20:60, 24:118] = [134, 136, 170]
        methods = set()
        paints = vectors.quantize(image, None, 10, 30000, methods=methods)
        self.assertEqual(methods, {"palette-v1"})
        self.assertEqual({q["color"] for q in paints}, {"#ffffff", "#aa8886"})

    @unittest.skipUnless(HAS_RENDERER, "requires optional PyMuPDF")
    def test_dark_width_and_fine_gray_detail(self):
        image = illustration()
        paints = vectors.quantize(image, None, 15, 60000)
        out = raster(paints, (240, 200))
        widths = [(f[149:170, 30:201, 0] < 128).sum(0) for f in (image, out)]
        self.assertLessEqual(np.max(np.abs(widths[0] - widths[1])), 1)
        self.assertLess(np.max(out[180, 32:198, 0]), 218)
        self.assertGreater(np.min(out[180, 32:198, 0]), 80)
        self.assertTrue(np.all(out[173, 30:190, :] > 240))
