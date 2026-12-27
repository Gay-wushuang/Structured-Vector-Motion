"""Border observations must agree in more than one later frame."""

import unittest

import numpy as np
import overscan
from bridge import canonical_path_bounds
from test_linework import HAS_RENDERER, raster


class BorderTests(unittest.TestCase):
    def setUp(self):
        self.mask = np.zeros((120, 200), np.uint8)
        self.mask[:72, 50:150] = 255
        self.frames = np.zeros((4, 120, 200, 3), np.uint8)
        self.frames[:, :, :, :] = [20, 20, 20]
        self.paths = [dict(color="#ffffff", d="M50 0L50 72L150 72L150 0Z")]
        self.motion = dict(method="planar-edges-v1", values=[[1, 0, 0, i] for i in (0, 5, 9, 11)])
        for image, pose in zip(self.frames, self.motion["values"], strict=True):
            image[: 72 + pose[3], 50:150] = 255

    def extend(self, budget=9000):
        return overscan.recover(self.frames, self.mask, self.motion, self.paths, budget)

    def test_only_twice_observed_area_and_unchanged_first_frame(self):
        paths, counts = self.extend()
        self.assertEqual(counts, dict(top=900))
        self.assertEqual(len(paths), 1)
        self.assertEqual(self.paths[0]["d"], "M50 0L50 72L150 72L150 0Z")
        self.assertEqual(canonical_path_bounds(paths[0]["d"])[1], -9)
        if HAS_RENDERER:
            np.testing.assert_array_equal(raster(self.paths, (200, 120)), raster(paths, (200, 120)))

    def test_outside_pixels_with_conflicting_tones_do_not_leak(self):
        self.frames[1:, :12] = [20, 20, 20]
        self.assertEqual(self.extend(), (self.paths, {}))
        self.frames[2:, :12] = [0, 100, 200]
        self.assertEqual(self.extend(), (self.paths, {}))

    def test_unsupported_motion_and_budget_abstain(self):
        self.assertEqual(self.extend(10), (self.paths, {}))
        self.motion["method"] = "other"
        self.assertEqual(self.extend(), (self.paths, {}))

    def test_left_cut_recovers_only_the_observed_span(self):
        self.mask = self.mask.T.copy()
        self.frames = self.frames.transpose(0, 2, 1, 3).copy()
        self.paths = [dict(color="#ffffff", d="M0 50L0 150L72 150L72 50Z")]
        for p in self.motion["values"]:
            p[2], p[3] = p[3], 0
        paths, counts = self.extend()
        self.assertEqual(counts, dict(left=900))
        self.assertEqual(canonical_path_bounds(paths[0]["d"])[0], -9)
