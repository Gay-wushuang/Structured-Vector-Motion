"""Synthetic alignment checks with source coordinates reserved for evaluation."""

from __future__ import annotations

import unittest

import cv2 as cv
import numpy as np
from subject_motion import estimate


def fixture(turn=True):
    image = np.zeros((240, 320, 3), np.uint8)
    pattern = np.random.default_rng(712).integers(0, 256, (152, 192, 3), dtype=np.uint8)
    image[44:196, 64:256] = cv.GaussianBlur(pattern, (5, 5), 1)
    mask = np.zeros(image.shape[:2], np.uint8)
    mask[44:196, 64:256] = 255
    matrices = []
    frames = []
    for i in range(7):
        warp = cv.getRotationMatrix2D(
            (160, 120), i * 1.25 if turn else 0, 1 + i * 0.007 if turn else 1
        )
        warp[:, 2] += [i * 1.1, -i * 0.4]
        frames.append(cv.warpAffine(image, warp, (320, 240)))
        matrices.append(warp)
    return np.stack(frames), mask, matrices


class Similarity(unittest.TestCase):
    def test_rotation_scale_translation(self):
        frames, mask, truth = fixture()
        motion = estimate(frames, mask)
        self.assertIsNotNone(motion)
        self.assertEqual(motion["type"], "similarity")
        self.assertEqual(motion["values"][0], [1.0, 0.0, 0.0, 0.0])
        self.assertGreaterEqual(motion["minInliers"], 0.74 * motion["tested"])
        points = np.array([[75, 60, 1], [244, 185, 1], [165, 95, 1], [76, 180, 1]]).T
        for (a, b, x, y), gt in zip(motion["values"], truth, strict=True):
            error = (np.array([[a, -b, x], [b, a, y]]) - gt) @ points
            self.assertLess(np.max(np.linalg.norm(error, axis=0)), 0.7)

    def test_flat_short_and_missing(self):
        frames, mask, _ = fixture()
        self.assertIsNone(estimate(frames[:2], mask))
        self.assertIsNone(estimate(np.zeros_like(frames), mask))
        self.assertIsNone(estimate(frames, np.zeros_like(mask)))
        frames[3] = 0
        self.assertIsNone(estimate(frames, mask))

    def test_translation_alone_and_inconsistent_halves(self):
        frames, mask, _ = fixture(False)
        self.assertIsNone(estimate(frames, mask))
        frames, mask, _ = fixture()
        frames[1:, :, :160] = frames[:1, :, :160]
        self.assertIsNone(estimate(frames, mask))


if __name__ == "__main__":
    unittest.main()
