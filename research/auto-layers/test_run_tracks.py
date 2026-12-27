import tempfile
import unittest
from pathlib import Path

import cv2 as cv
import numpy as np
import run_tracks
import track_video


def badge(defect=None):
    image = np.full((176, 254, 3), 217, np.uint8)
    cv.rectangle(image, (45, 33), (185, 143), (137, 161, 198), -1)
    cv.rectangle(image, (45, 33), (185, 143), (31, 30, 29), 3)
    for x in (61, 87, 116, 155, 172):
        for y in (48, 127):
            cv.circle(image, (x, y), 5, (40, 64, 60), 2)
    cv.polylines(
        image,
        [np.int32([[69, 68], [101, 95], [128, 82], [164, 106]])],
        False,
        (31, 32, 31),
        3,
        cv.LINE_AA,
    )
    yy, xx = np.indices(image.shape[:2], dtype="f")
    frames = []
    for i in range(41):
        offset = (i - 20) * 0.5
        if defect == "missing" and 17 <= i <= 22:
            frames.append(np.full_like(image, 217))
            continue
        displacement = 0
        if defect == "bend" and 17 <= i <= 23:
            displacement = 3.0 * np.exp(
                -(((xx - 128 - offset) / 14) ** 2 + ((yy - 82) / 15) ** 2) / 2
            )
        frames.append(
            cv.remap(
                image,
                xx - offset,
                yy - displacement,
                cv.INTER_CUBIC,
                borderMode=cv.BORDER_REPLICATE,
            )
        )
    return frames


class TrackingTests(unittest.TestCase):
    def test_reacquire_directly_without_filling_gap(self):
        source = badge("missing")
        out, tracks, events = run_tracks.process(source)
        t = tracks[0]
        self.assertTrue(all(b is None for b in t["boxes"][17:23]))
        self.assertAlmostEqual(t["boxes"][-1][0] - t["boxes"][0][0], 20, delta=1)
        self.assertTrue(
            any(
                e["track"] == t["id"] and e["frame"] == 23 and e["action"] == "review"
                for e in events
            )
        )
        np.testing.assert_array_equal(out, source)

    def test_bent_engraving_and_clean_motion(self):
        truth = badge()
        source = badge("bend")
        saved = np.stack(source)
        out, tracks, events = run_tracks.process(source, 2)
        self.assertTrue(
            any(
                e["track"] == tracks[0]["id"] and e["kind"] == "warp" and e["pixels"]
                for e in events
            )
        )
        np.testing.assert_array_equal(saved, source)
        self.assertLess(
            cv.norm(np.vstack(out), np.vstack(truth), cv.NORM_L1),
            cv.norm(np.vstack(source), np.vstack(truth), cv.NORM_L1),
        )
        np.testing.assert_array_equal(out[:17] + out[24:], source[:17] + source[24:])
        clean, _, _ = run_tracks.process(truth, 2)
        np.testing.assert_array_equal(clean, truth)

    def test_inconsistent_nearby_support_vetoes_change(self):
        poses = {"observations": [{"motion": np.eye(2, 3)} for _ in range(41)]}
        images = [np.full((30, 30), 70, "B") for _ in range(41)]
        candidate = np.full((8, 8, 3), 80, "B")
        bounds = np.s_[10:18, 10:18]
        proposals = [(i, bounds, candidate, np.ones((8, 8), bool)) for i in range(17, 21)]
        event = dict(start=17, end=20, donors=[7, 9, 25, 27])
        images[15][:] = 80
        self.assertFalse(run_tracks._near_check(images, poses, event, proposals))
        images[22][:] = 80
        self.assertTrue(run_tracks._near_check(images, poses, event, proposals))

    def test_shot_reset_and_coordinates(self):
        images = badge("missing")
        _, tracks, events = track_video._analyze(
            images[:8] + images, [dict(start=0, end=7), dict(start=8, end=48)], 2
        )
        self.assertNotEqual(tracks[0]["id"], tracks[-1]["id"])
        self.assertTrue(all(v is None for v in tracks[0]["boxes"][8:]))
        self.assertTrue(all(v is None for v in tracks[-1]["boxes"][:8]))
        self.assertTrue(
            any(
                e["frame"] == 31 and e["donors"] == [24] and e["track"] == tracks[-1]["id"]
                for e in events
            )
        )

    def test_existing_results_never_replaced(self):
        with tempfile.TemporaryDirectory() as directory:
            dest = Path(directory)
            (dest / "sentinel").write_bytes(b"old")
            with self.assertRaises(FileExistsError):
                track_video.build(dest / "missing.mp4", dest)
            self.assertEqual((dest / "sentinel").read_bytes(), b"old")
