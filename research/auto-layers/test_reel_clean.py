"""Synthetic controls for disputed or unobservable figure backgrounds."""

import unittest

import cv2 as cv
import numpy as np
import reel_clean


def scene(x, shift=0):
    rng = np.random.default_rng(8)
    field = cv.GaussianBlur(rng.integers(0, 256, (154, 218, 3), dtype=np.uint8), (5, 5), 0.95)
    truth = np.roll(field, shift, axis=1)
    image = truth.copy()
    mask = np.zeros(field.shape[:2], np.uint8)
    cv.rectangle(mask, (x, 61), (x + 14, 88), 255, -1)
    image[mask > 0] = (15, 80, 240)
    return image, mask, truth


class CleanPlates(unittest.TestCase):
    def test_temporal_reveal(self):
        frame, mask, truth = scene(98)
        ref, other, _ = scene(140)
        f0, m0 = frame.copy(), mask.copy()
        improved, plate, observed = reel_clean.complete(frame, "sky", mask, [(1, ref, other)])
        self.assertTrue(np.array_equal(frame, f0))
        self.assertTrue(np.array_equal(mask, m0))
        self.assertFalse(np.any(observed[improved == 0]))
        self.assertTrue(np.array_equal(plate[improved == 0], frame[improved == 0]))
        self.assertTrue(np.array_equal(plate[mask > 0], truth[mask > 0]))
        self.assertTrue(np.all(observed[mask > 0] == 255))

    def test_translating_texture_uses_correct_direction(self):
        frame, mask, truth = scene(98)
        ref, other, _ = scene(140, 4)
        _, plate, observed = reel_clean.complete(frame, "runner", mask, [(1, ref, other)])
        self.assertGreater(cv.countNonZero(observed), 0.85 * cv.countNonZero(mask))
        self.assertLess(cv.absdiff(plate, truth)[mask > 0].mean(), 3.0)

    def test_reject_hidden_or_cut_donors(self):
        frame, mask, _ = scene(98)
        ref, other, _ = scene(140)
        for refs in [[], [(1, frame, mask)], [(2, np.zeros_like(ref), other)], [(0, ref, other)]]:
            with self.subTest(donors=len(refs)):
                improved, plate, obs = reel_clean.complete(frame, "sky", mask, refs)
                self.assertFalse(np.any(obs))
                self.assertTrue(np.array_equal(plate[improved == 0], frame[improved == 0]))
                self.assertFalse(np.array_equal(plate[mask > 0], frame[mask > 0]))

    def test_separated_shoes_need_both_sides(self):
        frame = np.full((360, 400, 3), 255, np.uint8)
        mask = np.zeros(frame.shape[:2], np.uint8)
        mask[30:100, 120:280] = 255
        mask[100:245, 173:183] = 255
        mask[100:245, 217:227] = 255
        frame[mask > 0] = (35, 90, 230)
        frame[270:292, 150:186] = (157, 51, 218)
        improved, _, _ = reel_clean.complete(frame, "runner", mask, [])
        self.assertFalse(improved[278, 170])
        frame[270:292, 214:250] = (157, 51, 218)
        improved, plate, obs = reel_clean.complete(frame, "runner", mask, [])
        self.assertTrue(improved[278, 170])
        self.assertTrue(improved[278, 230])
        self.assertGreater(plate[278, 230].min(), 235)
        mask[214:245, 217:227] = 0
        frame[248:270, 153:160] = (157, 51, 218)
        improved, _, _ = reel_clean.complete(frame, "runner", mask, [])
        self.assertTrue(improved[278, 170])
        self.assertTrue(improved[278, 230])
        self.assertFalse(obs.any())

    def test_fringe_at_top_border(self):
        image, mask, _ = scene(0)
        mask[:] = 0
        mask[0, 0] = 255
        _, _, observed = reel_clean.complete(image, "runner", mask, [])
        self.assertFalse(np.any(observed))

    def test_no_evidence_for_invalid_role(self):
        frame, mask, _ = scene(90)
        with self.assertRaises(ValueError):
            reel_clean.complete(frame, "other", mask, [])
        for fill in (0, 255):
            _, plate, obs = reel_clean.complete(frame, "sky", np.full_like(mask, fill), [])
            self.assertFalse(obs.any())
            self.assertTrue(np.array_equal(plate, frame))


if __name__ == "__main__":
    unittest.main()
