"""Synthetic overlay tests with no source file, font dependency or decoded fixtures."""

import unittest

import cv2 as cv
import numpy as np
from lettering import detect


def row(ink=255, background=114, shadow=10, displacement=(5, 7)):
    """Split visible ink from its shifted silhouette; never include the latter in truth."""
    image = np.full((184, 490, 3), background, np.uint8)
    mask = np.zeros(image.shape[:2], np.uint8)
    for index, glyph in enumerate("AXY3V"):
        cv.putText(mask, glyph, (50 + 70 * index, 108), cv.FONT_HERSHEY_DUPLEX, 2.0, 255, 4)
    if shadow is not None:
        dx, dy = displacement
        offset = cv.warpAffine(mask, np.float32([[1, 0, dx], [0, 1, dy]]), mask.shape[::-1])
        image[offset > 0] = shadow
    image[mask > 0] = ink
    return image, mask


class LetteringTests(unittest.TestCase):
    def test_isolated_mark_with_moving_background(self):
        frames = np.random.default_rng(1).integers(50, 80, (9, 172, 288, 3), dtype=np.uint8)
        mask = np.zeros(frames.shape[1:3], np.uint8)
        cv.circle(mask, (182, 97), 36, 255, 12)
        for frame in frames:
            frame[mask > 0] = (237, 245, 255)
        before = frames.copy()
        hits = detect(frames, 4)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["kind"], "mark")
        self.assertEqual(hits[0]["color"], "#fff5ed")
        self.assertIsNone(hits[0]["shadow"])
        np.testing.assert_array_equal(hits[0]["mask"], mask)
        np.testing.assert_array_equal(frames, before)

    def test_static_light_and_dark_rows(self):
        for ink, bg, shadow in [
            (255, 114, 10),
            (0, 228, 250),
            (255, 171, 65),
            (20, 238, None),
        ]:
            with self.subTest(ink=ink, bg=bg):
                frame, mask = row(ink, bg, shadow)
                hits = detect(frame[None], 0)
                self.assertEqual(len(hits), 5)
                np.testing.assert_array_equal(np.sum([x["mask"] for x in hits], axis=0), mask)
                for hit in hits:
                    self.assertEqual(hit["kind"], "glyph")
                    self.assertEqual(hit["mask"].dtype, np.uint8)
                    self.assertTrue(0 <= hit["confidence"] <= 1)
                    self.assertEqual(hit["color"], "#" + f"{ink:02x}" * 3)
                    if shadow is None:
                        self.assertIsNone(hit["shadow"])
                    else:
                        effect = hit["shadow"]
                        self.assertIsNotNone(effect)
                        self.assertEqual((effect["dx"], effect["dy"]), (5, 7))
                        self.assertTrue(0 < effect["opacity"] <= 1)

    def test_vertical_rotated_sequence_tracks_reference_shadow(self):
        frames = []
        for i in range(12):
            image, mask = row(shadow=214 if i in (2, 6, 10) else 10)
            frames.append(cv.rotate(image, cv.ROTATE_90_CLOCKWISE))
        truth = cv.rotate(mask, cv.ROTATE_90_CLOCKWISE)
        for ref in (6, 9):
            hits = detect(np.stack(frames), ref)
            self.assertEqual(len(hits), 5)
            np.testing.assert_array_equal(np.maximum.reduce([q["mask"] for q in hits]), truth)
            for hit in hits:
                effect = hit["shadow"]
                self.assertEqual((effect["dx"], effect["dy"]), (-7, 5))
                self.assertEqual(effect["color"], "#d6d6d6" if ref == 6 else "#0a0a0a")

    def test_abstain_on_noise_low_contrast_and_moving_ink(self):
        rng = np.random.default_rng(13)
        noise = rng.integers(0, 256, (12, 144, 320, 3), dtype=np.uint8)
        faint, _ = row(188, 166, None)
        moving = np.zeros((14, 144, 320, 3), np.uint8)
        for i, frame in enumerate(moving):
            cv.circle(frame, (32 + 18 * i, 74), 23, (255,) * 3, -1)
        for frames in (noise, noise[:1], faint[None], moving, np.zeros_like(noise)):
            self.assertEqual(detect(frames, 0), [])

    def test_colored_row_crosses_subject_without_absorbing_white_clothing(self):
        frames = np.full((288, 718, 3), (155, 186, 62), np.uint8)
        # An unrelated dark shape and a white patch interrupt a caption's baseline.
        cv.ellipse(frames, (334, 134), (84, 112), -8, 0, 360, (6, 6, 6), -1)
        cv.circle(frames, (328, 123), 44, (248,) * 3, -1)
        cv.putText(frames, "A", (400, 64), cv.FONT_HERSHEY_DUPLEX, 1.4, (255,) * 3, 3)
        ink = np.zeros(frames.shape[:2], np.uint8)
        for pos, glyph in [(51, "F"), (135, "Q"), (486, "B"), (596, "6")]:
            cv.putText(ink, glyph, (pos, 168), cv.FONT_HERSHEY_DUPLEX, 1.8, 255, 5)
        # A separate crossbar must stay with the last stroke.
        ink[121:125, 611:627] = 255
        frames[ink > 0] = (249, 246, 251)
        hits = detect(np.stack([frames] * 6), 0)
        self.assertEqual(len(hits), 4)
        self.assertTrue(all(q["kind"] == "glyph" and q["shadow"] is None for q in hits))
        np.testing.assert_array_equal(np.maximum.reduce([q["mask"] for q in hits]), ink)

    def test_invalid_windows(self):
        a = np.zeros((25, 40, 48, 3), np.uint8)
        for window, ref in (
            (a, 0),
            (a[:0], 0),
            (a[:1], 1),
            (a[:1], -1),
            (a[:1].astype(float), 0),
            (a[:1, :, :, 0], 0),
        ):
            with self.assertRaises(ValueError):
                detect(window, ref)


if __name__ == "__main__":
    unittest.main()
