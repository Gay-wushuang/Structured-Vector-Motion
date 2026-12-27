"""Controls for full-window multi-region planar consistency."""

import unittest

import cv2 as cv
import numpy as np
from planar_motion import estimate


class PlanarTests(unittest.TestCase):
    def setUp(self):
        self.mask = np.zeros((320, 432), np.uint8)
        self.mask[36:284, 70:362] = 255
        self.ref = np.zeros_like(self.mask)
        self.ref[self.mask > 0] = 210
        rng = np.random.default_rng(39)
        for x, y in rng.integers([92, 62], [341, 258], size=(140, 2)):
            cv.rectangle(self.ref, (int(x), int(y)), (int(x + 6), int(y + 7)), 42, -1)
        frames = []
        for i in range(6):
            m = cv.getRotationMatrix2D((216, 160), i * 0.33, 1 - i * 0.008)
            m[:, 2] += (i, -i)
            frames.append(cv.warpAffine(self.ref, m, (432, 320)))
        self.frames = np.repeat(np.stack(frames)[..., None], 3, axis=3)

    def test_scaled_plane(self):
        result = estimate(self.frames, self.mask)
        self.assertIsNotNone(result)
        self.assertEqual(result["type"], "similarity")
        self.assertEqual(result["values"][0], [1, 0, 0, 0])
        a, b, x, y = result["values"][-1]
        self.assertAlmostEqual(abs(complex(a, b)), 0.96, delta=0.002)
        center = complex(a, b) * complex(216, 160) + complex(x, y)
        self.assertLess(abs(center - complex(221, 155)), 0.4)

    def test_failed_quadrant_rejects_entire_window(self):
        self.frames[3, :160, :216] = 0
        self.assertIsNone(estimate(self.frames, self.mask))

    def test_moving_texture_static_boundary(self):
        self.frames[-1, :60] = self.frames[0, :60]
        self.frames[-1, -60:] = self.frames[0, -60:]
        self.frames[-1, :, :91] = self.frames[0, :, :91]
        self.frames[-1:, :, 341:] = self.frames[:1, :, 341:]
        self.assertIsNone(estimate(self.frames, self.mask))

    def test_static_and_empty(self):
        self.assertIsNone(estimate(self.frames, np.zeros_like(self.mask)))
        self.assertIsNone(estimate(self.frames[:1].repeat(3, axis=0), self.mask))


if __name__ == "__main__":
    unittest.main()
