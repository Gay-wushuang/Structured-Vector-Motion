"""Synthetic region tests. No clip, GPU or model required."""

import unittest

import cv2 as cv
import numpy as np
from reel_regions import NAMES, detect


class RegionTests(unittest.TestCase):
    def test_phone_hand_are_disjoint(self):
        frame = np.zeros((360, 600, 3), np.uint8)
        frame[:, 170:430] = 240
        frame[90:220, 170:430] = 18
        frame[:, 161:172] = (95, 10, 219)
        frame[:, 430:441] = (95, 10, 219)
        cv.ellipse(frame, (437, 261), (58, 130), -18, 0, 360, (34, 91, 222), -1)
        original = frame.copy()
        items = detect(frame)
        self.assertEqual([k for k, name, m in items], ["phone", "hand"])
        phone, hand = [m for k, name, m in items]
        self.assertTrue(phone[170, 230])
        self.assertTrue(hand[270, 425])
        self.assertFalse((phone & hand).any())
        self.assertTrue(np.array_equal(frame, original))
        for key, name, m in items:
            self.assertEqual(NAMES[key], name)
            self.assertRegex(key, r"^[a-z0-9]+$")
            self.assertEqual(m.dtype, np.uint8)
            self.assertEqual(set(np.unique(m)), {0, 255})

    def test_sky_requires_distinct_dark_anchor(self):
        f = np.full((360, 640, 3), (246, 162, 80), np.uint8)
        cv.rectangle(f, (210, 150), (225, 185), (248, 248, 250), -1)
        cv.rectangle(f, (219, 199), (225, 224), (129, 113, 230), -1)
        self.assertEqual(detect(f), [])
        cv.rectangle(f, (211, 185), (226, 201), (23, 16, 25), -1)
        items = detect(f)
        self.assertEqual([k for k, name, m in items], ["sky"])
        self.assertTrue(items[0][2][191, 220])
        self.assertFalse(items[0][2][5, 10])

    def test_two_supported_legs(self):
        f = np.full((420, 700, 3), (255, 255, 255), np.uint8)
        f[260:] = (36, 218, 248)
        f[:80, :140] = (105, 23, 240)
        f[110:260, :140] = (53, 108, 221)
        f[112:158, 329:370] = (111, 156, 233)
        cv.circle(f, (349, 106), 12, (30, 24, 44), -1)
        f[158:185, 332:368] = (16, 14, 31)
        f[185:278, 335:345] = (45, 99, 232)
        self.assertEqual(detect(f), [])
        f[185:278, 355:365] = (45, 99, 232)
        items = detect(f)
        self.assertEqual([k for k, name, m in items], ["runner"])
        self.assertTrue(items[0][2][190, 341])

    def test_noise_and_flat_fields(self):
        rng = np.random.default_rng(2)
        self.assertEqual(detect(rng.integers(256, size=(360, 640, 3), dtype=np.uint8)), [])
        for c in [(0, 0, 0), (40, 166, 222), (255, 255, 255), (224, 138, 37)]:
            self.assertEqual(detect(np.full((360, 640, 3), c, np.uint8)), [])


if __name__ == "__main__":
    unittest.main()
