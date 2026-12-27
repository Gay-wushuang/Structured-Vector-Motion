"""Synthetic controls for the research-only masked spiral detector."""

import json
import unittest

import cv2 as cv
import numpy as np
from vortex import analyze


class VortexTests(unittest.TestCase):
    def setUp(self):
        self.h, self.w = 260, 388
        y, x = np.mgrid[: self.h, : self.w] + 0.5
        self.cx, self.cy = self.w * 0.53, self.h * 0.462
        self.r = np.hypot(x - self.cx, y - self.cy)
        self.t = np.arctan2(y - self.cy, x - self.cx)
        self.mask = (np.abs(x - self.w * 0.5) < self.w * 0.06).astype(np.uint8) * 255
        self.empty = np.zeros_like(self.mask)

    def sample(self, arms=6, pitch=0.16, rotation=0.0):
        phi = arms * (self.t - np.deg2rad(rotation)) - self.r * pitch + 2.95
        signal = (np.cos(phi) > 0.3) & (self.r < self.h * 0.5)
        return np.where(signal[..., None], [115, 142, 122], [8, 15, 23]).astype(np.uint8)

    def test_off_center_and_phase_unwrap(self):
        degrees = [-4, -2, 0, 2, 4]
        for arms, pitch in [(6, 0.16), (5, -0.09), (15, 0.29)]:
            with self.subTest(arms=arms):
                v = np.array([self.sample(arms, pitch, angle) for angle in degrees])
                v[:, self.mask > 0] = 255
                model = analyze(v, 2, self.mask)
                self.assertIsNotNone(model)
                self.assertEqual(model["arms"], arms)
                self.assertAlmostEqual(model["cx"], self.cx, delta=2.4)
                self.assertAlmostEqual(model["cy"], self.cy, delta=2.4)
                self.assertAlmostEqual(model["pitch"], pitch, delta=0.004)
                np.testing.assert_allclose(model["angles"], degrees, atol=0.25)
                self.assertEqual(model["angles"][2], 0)
                self.assertGreater(model["confidence"], 0)
                self.assertLessEqual(model["confidence"], 1)
                self.assertEqual(model["base"], "#170f08")
                json.dumps(model, allow_nan=False)

    def test_masked_pixels_do_not_contribute(self):
        v = self.sample()[None]
        original = analyze(v, 0, self.mask)
        self.assertIsNotNone(original)
        v[:, self.mask > 0] = [240, 200, 255]
        self.assertEqual(analyze(v, 0, self.mask), original)

    def test_global_svg_cubic_ribbons(self):
        result = analyze(self.sample()[None], 0, self.empty)
        self.assertIsNotNone(result)
        bands = result["bands"]
        self.assertLess(sum(len(b["d"].encode()) for b in bands), 55_000)
        self.assertGreater(len(bands), result["arms"])
        for b in bands:
            self.assertRegex(b["color"], r"^#[\da-f]{6}$")
            self.assertRegex(b["d"], r"^M[.\d -]+(?:C[.\d -]+)+Z$")
            start, *cubics = b["d"][1:-1].split("C")
            x, y = map(float, start.split())
            for seg in cubics:
                pts = list(map(float, seg.split()))
                self.assertEqual(len(pts), 6)
                self.assertTrue(np.isfinite(pts).all())
            np.testing.assert_allclose([x, y], pts[-2:], atol=0.02)
            r = np.hypot(x - result["cx"], y - result["cy"])
            self.assertLessEqual(r, result["radius"] + 0.02)
        # The inner band of each arm converges to the fitted centre.
        self.assertAlmostEqual(float(bands[0]["d"][1:].split(" ")[0]), self.cx, delta=1)

    def test_two_arm_fit_needs_visible_background_beyond_disk(self):
        clean = self.sample(arms=2, pitch=0.10)
        model = analyze(clean[None], 0, self.empty)
        self.assertIsNotNone(model)
        self.assertEqual(model["arms"], 2)
        # A perfectly coherent local swirl does not explain another scene around it.
        outer = self.r > self.h * 0.53
        unrelated = clean.copy()
        unrelated[outer] = [64, 144, 244]
        self.assertIsNone(analyze(unrelated[None], 0, self.empty))
        self.assertIsNone(analyze(np.stack([clean, unrelated]), 0, self.empty))
        self.assertIsNone(analyze(clean[None], 0, outer.astype(np.uint8) * 255))

    def test_dark_gaps_need_colour_support_even_with_matching_luma(self):
        image = self.sample()
        # Preserve the outer plate and the luminance harmonic. Change only the
        # colour of a minority of gaps so their global median stays unchanged.
        altered = (image[:, :, 0] == 8) & (self.r < self.h * 0.5) & (np.cos(self.t) < -0.25)
        original = cv.cvtColor(image, cv.COLOR_BGR2GRAY)
        image[altered] = [120, 4, 3]
        np.testing.assert_array_equal(original, cv.cvtColor(image, cv.COLOR_BGR2GRAY))
        self.assertIsNone(analyze(image[None], 0, self.empty))

    def test_concentric_rings_are_not_spirals(self):
        for pitch in [0.07, 0.16, 0.35, 0.49]:
            for mask in [self.mask, self.empty]:
                with self.subTest(pitch=pitch, masked=mask.any()):
                    self.assertIsNone(analyze(self.sample(0, pitch)[None], 0, mask))

    def test_flat_radial_spokes_and_noise(self):
        rng = np.random.default_rng(19)
        for image in (
            np.zeros_like(self.sample()),
            self.sample(9, 0),
            rng.integers(256, size=(self.h, self.w, 3), dtype=np.uint8),
        ):
            self.assertIsNone(analyze(image[None], 0, self.empty))

    def test_single_portrait(self):
        a = np.full_like(self.sample(), (210, 140, 40))
        cv.ellipse(a, (186, 124), (73, 96), 0, 0, 360, (164, 203, 249), -1)
        for x in (156, 211):
            cv.circle(a, (x, 122), 13, (24, 24, 24), -1)
        cv.ellipse(a, (183, 155), (26, 17), 0, 0, 180, (32, 12, 120), 4)
        self.assertIsNone(analyze(a[None], 0, self.empty))

    def test_unsupported_frames_or_cut_reject_whole_candidate(self):
        v = self.sample()[None]
        self.assertIsNone(analyze(v, 0, np.full_like(self.mask, 255)))
        self.assertIsNone(analyze(v, 1, self.empty))
        self.assertIsNone(analyze(v.astype(float), 0, self.empty))
        self.assertIsNone(analyze(np.vstack([v, np.zeros_like(v)]), 0, self.empty))


if __name__ == "__main__":
    unittest.main()
