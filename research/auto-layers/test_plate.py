"""Regression cases for gradient fields, faint lights and multi-part lettering."""

from __future__ import annotations

import unittest
from unittest.mock import patch

import cv2 as cv
import halo
import numpy as np
import shades
import vectors
from candidate import Review, controls
from pipeline import analyze
from test_linework import HAS_RENDERER, raster
from test_wordmark import fixture


def title():
    image = np.zeros((360, 640), np.uint8)
    cv.putText(image, "BRXC", (105, 208), cv.FONT_HERSHEY_DUPLEX, 3.2, 255, 7)
    d = cv.distanceTransform(255 - image, cv.DIST_L2, 5)
    gray = (15 + 85 * np.exp(-d / 7.5)).astype(np.uint8)
    gray[image > 0] = 255
    cv.circle(gray, (80, 70), 2, 192, -1)
    return cv.cvtColor(gray, cv.COLOR_GRAY2BGR), image


def sky():
    y, x = np.indices((216, 384))
    image = np.stack([245 - y * 0.3, 231 - y * 0.5, 226 - x * 0.42], axis=2).astype(np.uint8)
    cv.line(image, (8, 70), (350, 190), (255,) * 3, 2, cv.LINE_AA)
    return image


class PlateTests(unittest.TestCase):
    def test_halo_abstention_without_gradient_and_under_low_budget(self):
        img, mask = title()
        self.assertIsNone(halo.fit(img, mask, 100))
        self.assertIsNone(halo.fit(cv.cvtColor(mask, cv.COLOR_GRAY2BGR), mask, 325000))
        self.assertIsNone(halo.fit(img, mask * 0, 325000))

    def test_measured_halo_separates_highlights_and_holes(self):
        img, mask = title()
        with patch("foreground.saliency", side_effect=AssertionError("not needed")):
            data = analyze(img[None], dict(pts=[0]))
        e = data["evidence"]
        self.assertEqual(e["paintMethods"], ["measured-halo-v1"])
        self.assertIsNone(e["modelSHA"])
        self.assertEqual(
            [o["kind"] for o in e["observations"].values()],
            ["plate", "glow", "texture", *["glyph"] * 4],
        )
        layers = data["scene"]["layers"]
        self.assertEqual(layers[3]["paths"][0]["d"].count("Z"), 3)
        review = Review(data)
        edits = controls(data["scene"])
        preview = review.preview(edits)
        self.assertIsNone(review.accepted)
        edits[1]["visible"] = False
        no_glow = review.preview(edits)
        self.assertNotEqual(no_glow["digest"], preview["digest"])
        self.assertIsNone(review.accepted)

    def test_flat_color_letters_are_independent(self):
        image, truth = fixture()
        data = analyze(image[None], dict(pts=[0]), use_model=False)
        self.assertEqual(len(data["scene"]["layers"]), len(truth) + 1)
        self.assertEqual(data["evidence"]["paintMethods"], ["wordmark-plate-v1"])
        self.assertEqual(len(data["scene"]["layers"][0]["paths"]), 1)

    def test_budget_and_noise_rejection(self):
        p = np.array([[0, 0, 0], [255, 255, 255]], np.uint8)
        labels = (np.indices((100, 160)).sum(0) % 2).astype(np.uint8)
        self.assertEqual(shades.fit(labels, p, 200000), [])
        labels[:, :80] = 1
        labels[:, 80:] = 0
        self.assertEqual(shades.fit(labels, p, 50), [])

    @unittest.skipUnless(HAS_RENDERER, "offline SVG rasterizer unavailable")
    def test_bounded_vector_gradient_improves_color_preserving_bright_line(self):
        image = sky()
        methods = set()
        paths = vectors.quantize(image, None, 10, 190000, methods=methods)
        self.assertEqual(methods, {"adaptive-palette-v1"})
        self.assertLessEqual(sum(len(path["d"]) for path in paths), 190000)
        self.assertEqual(paths, vectors.quantize(image, None, 10, 190000))
        coarse = vectors.quantize(image, None, 10, 89000)
        after = raster(paths, (384, 216))[:, :, ::-1]
        before = raster(coarse, (384, 216))[:, :, ::-1]
        self.assertLess(cv.absdiff(image, after).mean(), 0.8 * cv.absdiff(image, before).mean())
        self.assertGreater((after[image.min(2) > 250].min(1) > 235).mean(), 0.8)
