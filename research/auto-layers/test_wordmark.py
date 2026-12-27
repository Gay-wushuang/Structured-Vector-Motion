"""Small synthetic wordmarks and explicit rejection cases. No model or font files."""

import unittest

import cv2 as cv
import numpy as np
import wordmark


def fixture():
    image = np.full((220, 570, 3), (194, 215, 249), np.uint8)
    truth = []
    for index, (letter, color) in enumerate(
        zip("BRXC", [(130, 25, 40), (30, 60, 150), (155, 57, 40), (66, 54, 127)], strict=True)
    ):
        part = np.zeros(image.shape[:2], np.uint8)
        cv.putText(part, letter, (27 + 79 * index, 166), cv.FONT_HERSHEY_DUPLEX, 2.5, 255, 6)
        if index == 0:
            cv.circle(part, (56, 96), 6, 255, -1)
        image[part > 0] = color
        truth.append(part)
    return image, truth


class WordmarkTests(unittest.TestCase):
    def test_visible_masks_preserve_holes_and_detached_accent(self):
        image, truth = fixture()
        source = image[None]
        before = source.copy()
        hits = wordmark.detect(source)
        self.assertEqual(len(hits), len(truth))
        for item, expected in zip(hits, truth, strict=True):
            self.assertEqual(item["kind"], "glyph")
            self.assertIsNone(item["shadow"])
            self.assertTrue(0 <= item["confidence"] <= 1)
            self.assertEqual(item["mask"].dtype, np.uint8)
            np.testing.assert_array_equal(item["mask"], expected)
        self.assertEqual(hits[0]["color"], "#281982")
        np.testing.assert_array_equal(source, before)

    def test_tiny_motion_and_specks_do_not_erase_first_frame(self):
        image, truth = fixture()
        fields = []
        for i in range(8):
            shifted = np.roll(image, (-min(i, 3), 0), axis=(0, 1))
            cv.circle(shifted, (443, 64 + i * 8), 1, (12, 24, 52), -1)
            fields.append(shifted)
        hits = wordmark.detect(np.stack(fields))
        self.assertEqual(len(hits), len(truth))
        np.testing.assert_array_equal(
            np.maximum.reduce([item["mask"] for item in hits]), np.maximum.reduce(truth)
        )

    def test_abstain_on_busy_background_two_lines_and_flat_icons(self):
        image, truth = fixture()
        busy = image.copy()
        busy[:80] = np.random.default_rng(34).integers(0, 256, busy[:80].shape, dtype=np.uint8)
        two_lines = image.copy()
        two_lines[np.roll(np.maximum.reduce(truth), -90, axis=0) > 0] = (10, 20, 30)
        icons = np.zeros_like(image)
        for i in range(5):
            cv.circle(icons, (50 + 72 * i, 110), 24, (255,) * 3, -1)
        single = np.zeros_like(image)
        single[truth[1] > 0] = (255,) * 3
        for scene in (busy, two_lines, icons, single, np.zeros_like(image)):
            self.assertEqual(wordmark.detect(scene[None]), [])
        self.assertEqual(wordmark.detect(np.stack([image, icons, icons, icons, icons])), [])

    def test_invalid_arguments(self):
        a = np.zeros((25, 64, 64, 3), np.uint8)
        for bad in (a, a[:0], a[:1, :, :, 0], a[:1].astype(float), a[:1, :, :, :2]):
            with self.assertRaises(ValueError):
                wordmark.detect(bad)


if __name__ == "__main__":
    unittest.main()
