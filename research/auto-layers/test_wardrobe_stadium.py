"""Synthetic checks for the stadium-specific garment selector."""

import unittest

import cv2 as cv
import numpy as np
from wardrobe_stadium import mask


def _runner(x: int, y: int) -> np.ndarray:
    frame = np.full((720, 1280, 3), 255, np.uint8)
    skin, cloth = (54, 83, 210), (112, 162, 239)
    cv.rectangle(frame, (x - 10, y - 38), (x + 10, y + 39), skin, -1)
    cv.line(frame, (x - 17, y + 6), (x - 49, y + 52), skin, 8)
    cv.line(frame, (x + 17, y + 6), (x + 49, y + 52), skin, 8)
    cv.line(frame, (x - 17, y + 6), (x - 44, y + 41), cloth, 1)
    cv.fillPoly(
        frame,
        [
            np.array(
                [
                    (x - 8, y - 14),
                    (x + 8, y - 14),
                    (x + 24, y + 6),
                    (x + 16, y + 10),
                    (x + 12, y + 8),
                    (x - 12, y + 15),
                    (x - 16, y + 8),
                    (x - 24, y + 6),
                ]
            )
        ],
        cloth,
    )
    # Same colour on an unrelated shape and a shoe.
    cv.circle(frame, (x - 22, y - 16), 5, cloth, -1)
    cv.circle(frame, (x - 80, y + 160), 9, cloth, -1)
    return frame


class StadiumTests(unittest.TestCase):
    def test_far_and_reentry_preserve_skin_and_unrelated_matching_colours(self):
        for index, x, y in [(495, 640, 256), (533, 574, 263), (544, 657, 263), (562, 640, 243)]:
            with self.subTest(index=index):
                frame = _runner(x, y)
                before = frame.copy()
                result = mask(frame, index)
                np.testing.assert_array_equal(frame, before)
                self.assertEqual(result.dtype, np.uint8)
                self.assertEqual(set(np.unique(result)), {0, 255})
                self.assertEqual(result[y, x], 255)
                self.assertEqual(result[y + 2, x - 15], 255)
                self.assertFalse(result[(frame[:, :, 0] == 54)].any())
                self.assertFalse(result[y - 16, x - 22])
                self.assertFalse(result[y + 41, x - 44])
                self.assertFalse(result[y + 160, x - 80])
                np.testing.assert_array_equal(result, mask(frame, index))

    def test_flash_and_end_of_shot_do_not_propagate_stale_selection(self):
        frame = _runner(640, 256)
        for index in (393, 521, 525, 529, 635, 646):
            self.assertFalse(mask(frame, index).any())
        self.assertFalse(mask(frame[::2, ::2], 495).any())
        for colour in ((255, 255, 255), (112, 162, 239), (38, 81, 215)):
            frame[:] = colour
            for index in (394, 495, 530, 634):
                self.assertFalse(mask(frame, index).any())

    def test_zoom_and_foreground_occlusion(self):
        frame = np.full((720, 1280, 3), 255, np.uint8)
        cv.rectangle(frame, (480, 60), (820, 390), (182, 205, 250), -1)
        cv.circle(frame, (570, 140), 16, (255, 255, 255), -1)
        result = mask(frame, 396)
        self.assertEqual(result[200, 590], 255)
        self.assertFalse(result[140, 570])
        self.assertFalse(result[400, 670])
        cv.circle(frame, (649, 230), 16, (255, 255, 255), -1)
        self.assertFalse(mask(frame, 396).any())


if __name__ == "__main__":
    unittest.main()
