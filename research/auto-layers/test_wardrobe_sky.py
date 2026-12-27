"""Synthetic checks for the reviewed sky shot. No footage required."""

import unittest

import cv2 as cv
import numpy as np
from wardrobe_sky import mask


def runner(x, y):
    f = np.full((720, 1280, 3), (245, 178, 80), np.uint8)
    f[y - 10 : y, x - 12 : x] = 255  # hair abutting collar
    f[y - 10 : y, x - 3 : x + 4] = (128, 106, 237)
    f[y : y + 14, x - 1 : x + 10] = 249
    f[y + 8 : y + 10, x + 4 : x + 13] = (223, 230, 252)  # arm crossing the shirt
    f[y + 14 : y + 25, x : x + 10] = 19
    f[y + 12 : y + 16, x + 12 : x + 23] = 255  # nearby lifted shoe
    return f


class SkyShirtTests(unittest.TestCase):
    def test_chin_follows_drawing_and_suppresses_other_white_parts(self):
        for x, y in [(220, 653), (223, 657)]:
            f = runner(x, y)
            original = f.copy()
            m = mask(f, 683)
            self.assertEqual(m.dtype, np.uint8)
            self.assertEqual(set(np.unique(m)), {0, 255})
            self.assertGreater(np.count_nonzero(m), 135)
            self.assertTrue(m[y + 4, x + 5])
            self.assertFalse(m[y + 8, x + 5])
            self.assertTrue(np.all(f[m > 0] == 249))
            np.testing.assert_array_equal(f, original)

    def test_flash_cut_wrong_scale_and_missing_face_abstain(self):
        f = runner(220, 653)
        for index in (644, 753, 781):
            self.assertFalse(mask(f, index).any())
        self.assertFalse(mask(f[::2, ::2], 683).any())
        f[:653] = 255
        self.assertFalse(mask(f, 683).any())
        for index in (645, 683, 752, 754):
            self.assertFalse(mask(np.full_like(f, 255), index).any())

    def test_streak_excluded_while_shirt_remains_visible(self):
        f = runner(212, 430)
        beam = np.zeros(f.shape[:2], np.uint8)
        cv.line(beam, (236, 375), (168, 485), 255, 16)
        f[beam > 0] = 255
        m = mask(f, 752)
        self.assertTrue(m[437, 216])
        self.assertFalse((m & beam).any())


if __name__ == "__main__":
    unittest.main()
