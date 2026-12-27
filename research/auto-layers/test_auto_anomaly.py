import tempfile
import unittest
from pathlib import Path

import auto_anomaly as scan
import cv2 as cv
import inspect_video
import numpy as np


class InspectionTests(unittest.TestCase):
    def setUp(self):
        self.intact = np.full((180, 240, 3), 184, np.uint8)
        cv.line(self.intact, (40, 85), (196, 85), (23, 23, 23), 2)
        self.damaged = self.intact.copy()
        self.damaged[80:90, 116:122] = 184

    def run_sample(self, ref, now):
        images = dict.fromkeys(range(17), ref)
        images[8] = now
        backup = now.copy()
        out, events = scan.inspect_frame(images, 8)
        np.testing.assert_array_equal(backup, now)
        self.assertFalse(np.shares_memory(out, now))
        self.assertEqual(int(np.any(out != now, axis=2).sum()), sum(e["pixels"] for e in events))
        for event in events:
            if event["pixels"]:
                self.assertEqual(event["action"], "repair")
                self.assertEqual(len(set(event["donors"])), 4)
                self.assertEqual(sum(n < 8 for n in event["donors"]), 2)
                self.assertEqual(sum(n > 8 for n in event["donors"]), 2)
        return out, events

    def test_an_interrupted_dark_line_reconnects_without_a_seed(self):
        out, events = self.run_sample(self.intact, self.damaged)
        self.assertTrue(any(e["kind"] == "gap" and e["pixels"] for e in events))
        self.assertLess(int(out[85, 46:190].max()), 100)
        unchanged = np.all(self.intact == self.damaged, axis=2)
        np.testing.assert_array_equal(out[unchanged], self.intact[unchanged])

    def test_ambiguous_contact_in_repeated_texture_is_not_cut(self):
        out, events = self.run_sample(self.damaged, self.intact)
        self.assertTrue(any(e["kind"] == "bridge" and not e["pixels"] for e in events))
        np.testing.assert_array_equal(out, self.intact)

    def test_repair_is_not_applied_to_persistent_or_one_sided_gap(self):
        np.testing.assert_array_equal(self.run_sample(self.damaged, self.damaged)[0], self.damaged)
        frames = {n: self.intact if n < 8 else self.damaged for n in range(17)}
        np.testing.assert_array_equal(scan.inspect_frame(frames, 8)[0], self.damaged)

    def test_missing_context_never_reads_over_a_shot_boundary(self):
        for i in (0, 1, 2, 6, 7, 8):
            frames = dict.fromkeys(range(9), self.intact)
            frames[i] = self.damaged
            out, records = scan.inspect_frame(frames, i)
            np.testing.assert_array_equal(out, self.damaged)
            self.assertFalse(any(e["pixels"] for e in records))

    def test_moving_speck_is_protected(self):
        frames = {}
        for i in range(17):
            a = self.intact.copy()
            cv.circle(a, (50 + 6 * i, 40), 2, (35, 35, 35), -1)
            frames[i] = a
        out, _ = scan.inspect_frame(frames, 8)
        np.testing.assert_array_equal(out, frames[8])

    def test_isolated_nonmoving_impulse(self):
        bad = self.intact.copy()
        bad[40:45, 112:117] = 30
        out, events = self.run_sample(self.intact, bad)
        self.assertLess(cv.norm(out, self.intact), cv.norm(bad, self.intact))
        self.assertTrue(any(e["kind"] == "artifact" and e["pixels"] for e in events))

    def test_bent_line_uses_two_sided_structure(self):
        bent = self.intact.copy()
        bent[81:90, 100:138] = 184
        cv.polylines(bent, [np.array([[99, 85], [118, 89], [138, 85]])], False, (23, 23, 23), 2)
        out, events = self.run_sample(self.intact, bent)
        self.assertLess(cv.norm(out, self.intact), cv.norm(bent, self.intact))
        self.assertTrue(any(e["kind"] == "warp" and e["pixels"] for e in events))
        self.assertEqual(events, self.run_sample(self.intact, bent)[1])

    def test_readout_keeps_all_repairs_and_no_duplicates_in_one_location(self):
        _, events = self.run_sample(self.intact, self.damaged)
        head = events[0]
        same = dict(head, kind="occlusion", action="keep", pixels=0)
        self.assertEqual(inspect_video.highlights([same, head, same]), [head])

    def test_does_not_overwrite_previous_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "existing").write_bytes(b"kept")
            with self.assertRaises(FileExistsError):
                inspect_video.build(p / "missing.mp4", p)
            self.assertEqual((p / "existing").read_bytes(), b"kept")
