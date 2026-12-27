"""Synthetic positive and negative controls for masked background fitting."""

import unittest

import numpy as np
from backdrop import fit


class BackdropTests(unittest.TestCase):
    def setUp(self):
        self.y, self.x = np.mgrid[:240, :408] + 0.5
        self.zero = np.zeros(self.x.shape, np.uint8)

    def scene(self, split=False, rings=True):
        base = np.broadcast_to([65, 151, 36], self.x.shape + (3,)).copy()
        if split:
            base[self.x > 204] = [124, 36, 155]
        r = np.hypot(self.x - 204, self.y - 120)
        if rings:
            base[np.cos(0.39 * r + 0.42) > 0.76] += 25
        for cx in [94, 308] if split else [202]:
            inside = ((self.x - cx) / 53) ** 2 + ((self.y - 145) / 97) ** 2 < 1
            base[inside] = [241, 222, 231]
        return base.astype(np.uint8)

    def test_single_and_split(self):
        for split in [False, True]:
            with self.subTest(split=split):
                f = self.scene(split)
                mask = self.zero.copy()
                mask[30:47, 45:74] = 255
                f[mask > 0] = 255
                result = fit(f, mask, self.zero)
                self.assertIsNotNone(result)
                masks = result["masks"]
                self.assertEqual(len(masks), 1 + int(split))
                for m in masks:
                    self.assertFalse((m & mask).any())
                    self.assertEqual(m.dtype, np.uint8)
                if split:
                    self.assertFalse((masks[0] & masks[1]).any())
                for path in result["paths"]:
                    self.assertRegex(path["d"], r"^M[MLCQZ.\d -]+Z$")
                    self.assertRegex(path["color"], r"^#[\da-f]{6}$")

    def test_flat_noisy_and_linear_stripes(self):
        f = self.scene(False, False)
        striped = f.copy()
        striped[:, ::7] += 12
        noise = np.random.default_rng(47).integers(256, size=f.shape, dtype=np.uint8)
        for image in (f, striped, noise):
            self.assertIsNone(fit(image, self.zero, self.zero))

    def test_missing_evidence(self):
        self.assertIsNone(fit(self.scene(), np.full_like(self.zero, 255), self.zero))


if __name__ == "__main__":
    unittest.main()
