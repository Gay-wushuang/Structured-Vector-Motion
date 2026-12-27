"""Synthetic checks for visible correspondence candidates, without source clips."""

import unittest

import cv2 as cv
import numpy as np
from reel_links import link, observe


def sample(x=60, *, color=(24, 72, 190), paper=10, duplicate=False, radius=17):
    frame = np.full((180, 320, 3), paper, np.uint8)
    regions = []
    if x is not None:
        for dx in [0, 90] if duplicate else [0]:
            mask = np.zeros(frame.shape[:2], np.uint8)
            cv.circle(mask, (x + dx, 97), radius, 255, -1)
            frame[mask > 0] = color
            regions.append(("object", "candidate", mask))
    return observe(frame, regions)


class LinkTests(unittest.TestCase):
    def test_single_gap_preserves_only_real_exposures(self):
        observations = [sample(x) for x in [60, 62, None, 66, 68, None, None, 71, 75]]
        hits = link(observations, [])
        self.assertEqual(hits, link(observations, []))
        self.assertEqual(hits[0]["object"], hits[4]["object"])
        self.assertEqual([hits[i] for i in [2, 5, 6]], [{}, {}, {}])
        self.assertNotEqual(hits[4]["object"], hits[7]["object"])
        self.assertEqual(hits[7], hits[8])

    def test_duplicate_never_becomes_a_bridge(self):
        self.assertEqual(link([sample(), sample(duplicate=True), sample()], []), [{}, {}, {}])

    def test_two_plausible_predecessors_or_successors_abstain(self):
        image = np.zeros((180, 320, 3), np.uint8)
        items = []
        for key, x in [("object", 42), ("other", 78)]:
            mask = np.zeros(image.shape[:2], np.uint8)
            cv.circle(mask, (x, 97), 17, 255, -1)
            image[mask != 0] = (24, 72, 190)
            items.append((key, "candidate", mask))
        pair = observe(image, items)
        self.assertEqual(link([pair, sample()], []), [{}, {}])
        self.assertEqual(link([sample(), pair], []), [{}, {}])
        self.assertEqual(link([sample(42), sample()], [])[0].keys(), {"object"})

    def test_role_alone_cannot_bridge_changes(self):
        for changed in [sample(200), sample(color=(200, 72, 24)), sample(radius=5)]:
            self.assertEqual(link([sample(), changed], []), [{}, {}])

    def test_hard_cut_splits_even_if_foreground_stays_identical(self):
        a, b = sample(), sample(paper=240)
        for candidates in [[], [dict(start=0, end=1), dict(start=2, end=3)]]:
            result = link([a, a, b, b], candidates)
            self.assertNotEqual(result[1]["object"], result[2]["object"])
            self.assertEqual(result[0], result[1])
            self.assertEqual(result[2], result[3])

    def test_candidate_seam_requires_consecutive_visual_support(self):
        boundaries = [dict(start=0, end=1), dict(start=2, end=3)]
        a, b = sample(), sample(64)
        joined = link([a, a, b, b], boundaries)
        self.assertEqual(joined[0]["object"], joined[-1]["object"])
        broken = link([a, sample(None), b, b], boundaries)
        self.assertEqual(broken[0], {})
        self.assertEqual(broken[1], {})
        self.assertEqual(broken[2], broken[3])

    def test_title_joins_rendered_glyphs_independently(self):
        image = np.full((220, 570, 3), 249, np.uint8)
        for i, letter in enumerate("BRXC"):
            cv.putText(
                image, letter, (27 + 79 * i, 166), cv.FONT_HERSHEY_DUPLEX, 2.5, (32, 64, 100), 6
            )
        keys = [f"glyph{i + 1}" for i in range(4)]
        layers = [dict(id=key) for key in ["plate", "glow", *keys]]
        a = observe(image, [], layers)
        b = observe(np.roll(image, 3, axis=1), [], layers)
        hits = link([a, b], [])
        self.assertEqual(set(hits[0]), set(keys))
        self.assertEqual(len(set(hits[0].values())), len(keys))
        self.assertEqual(hits[0], hits[1])
        self.assertEqual(link([a, observe(image, [], layers[:-1])], []), [{}, {}])

    def test_small_or_invalid_masks_are_never_promoted(self):
        self.assertEqual(link([sample(radius=1), sample(radius=1)], []), [{}, {}])
        frame = np.zeros((128, 128, 3), np.uint8)
        with self.assertRaises(ValueError):
            observe(frame, [("k", "invalid", frame[:, :, 0][:100])])
        with self.assertRaises(ValueError):
            observe(frame.astype(float), [])


if __name__ == "__main__":
    unittest.main()
