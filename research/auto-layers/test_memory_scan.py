import base64
import unittest

import cv2 as cv
import memory_scan
import numpy as np
import structure_memory
import track_video


def medallion(case):
    w, h = 216, 160
    image = np.full((h, w, 3), 227, "B")
    cv.rectangle(image, (28, 22), (185, 136), (184, 190, 209), -1)
    cv.rectangle(image, (28, 22), (185, 136), (39, 30, 26), 2, cv.LINE_AA)
    for x in (38, 65, 94, 115, 146, 174):
        for y in (34, 124):
            cv.circle(image, (x, y), 4, (50, 43, 30), 2, cv.LINE_AA)
    for points in (
        [[45, 89], [78, 60], [136, 60], [167, 88]],
        [[42, 74], [72, 94], [103, 94]],
        [[111, 94], [145, 94], [174, 76]],
    ):
        cv.polylines(image, [np.int32(points)], False, (34, 35, 45), 2, cv.LINE_AA)
    frames = []
    yy, xx = np.indices((h, w), dtype="f")
    for i in range(89):
        base = image.copy()
        if 20 <= i <= 50:
            if case == "gap":
                base[56:64, 103:112] = (184, 190, 209)
            if case == "bridge":
                cv.line(base, (103, 94), (111, 94), (34, 35, 45), 2, cv.LINE_AA)
        if case == "permanent":
            base[56:64, 103:112] = (184, 190, 209)
        if case == "moving":
            cv.rectangle(base, (-37 + 3 * i, 42), (-22 + 3 * i, 113), (35, 41, 50), -1)
        offset = 0
        if case == "bend" and 20 <= i <= 50:
            offset = 3 * np.exp(-(((xx - 110) / 15) ** 2 + ((yy - 60) / 12) ** 2) / 2)
        f = cv.remap(
            base, xx - (i - 44) * 0.25, yy + offset, cv.INTER_CUBIC, borderMode=cv.BORDER_REPLICATE
        )
        frames.append(f)
    return frames


class MemoryTests(unittest.TestCase):
    def test_sustained_break_join_and_bend(self):
        truth = medallion("clean")
        for case, kind in (("gap", "missing"), ("bridge", "bridge"), ("bend", "warp")):
            with self.subTest(case=case):
                frames = medallion(case)
                before = np.stack(frames)
                out, tracks, events = memory_scan.process(frames, 2)
                np.testing.assert_array_equal(before, frames)
                self.assertTrue(tracks[0]["memory"]["seen"] >= 8)
                selected = [
                    e for e in events if e.get("long") and e["kind"] == kind and e["pixels"]
                ]
                self.assertEqual([(e["start"], e["end"]) for e in selected], [(20, 50)])
                self.assertTrue(all(k < 20 or k > 50 for k in selected[0]["donors"]))
                self.assertEqual(
                    sum(
                        int(np.any(x != y, axis=2).sum()) for x, y in zip(out, frames, strict=True)
                    ),
                    sum(e["pixels"] for e in events),
                )
                np.testing.assert_array_equal(out[:20] + out[51:], frames[:20] + frames[51:])
                original = cv.norm(np.vstack(truth), np.vstack(frames), cv.NORM_L1)
                self.assertLess(cv.norm(np.vstack(truth), np.vstack(out), cv.NORM_L1), original)
                if kind != "warp":
                    # Independent native-pixel flood fill across the ink ends.
                    for t in range(20, 51):
                        row = 60 if kind == "missing" else 94
                        x = round(107 + (t - 44) * 0.25)
                        ink = out[t][row - 6 : row + 7, x - 9 : x + 10, 0] < 110
                        _, labels = cv.connectedComponents(ink.astype("B"))
                        self.assertGreater(labels[6, 1], 0)
                        self.assertGreater(labels[6, -2], 0)
                        self.assertEqual(bool(labels[6, 1] == labels[6, -2]), kind == "missing")

    def test_foreground_and_permanent_gap_untouched(self):
        for case in ("moving", "permanent", "clean"):
            source = medallion(case)
            out, tracks, _ = memory_scan.process(source, 2)
            self.assertTrue(tracks)
            np.testing.assert_array_equal(out, source)

    def test_memory_preview_does_not_mirror_offscreen_image(self):
        frames = [np.full((80, 90, 3), 180, "B") for _ in range(8)]
        track = {"observations": [{"motion": np.eye(2, 3)} for _ in frames]}
        tiles = np.full((8, 40, 65), 180, "B")
        area = np.ones((40, 65), "B")
        bank = structure_memory.gallery(tiles, area, np.ones(len(frames), bool))
        record = structure_memory.preview(bank, track, (-10, 0, 65, 40), frames, area)
        png = cv.imdecode(
            np.frombuffer(base64.b64decode(record["png"]), dtype="B"), cv.IMREAD_COLOR
        )
        for tile in np.hsplit(png, 3):
            self.assertLess(tile[:, :10].max(), 40)
            self.assertEqual(tile[:, 10:].min(), 180)

    def test_no_track_no_paint_and_cut_resets(self):
        blank = [np.full((96, 144, 3), 90, "B")] * 32
        self.assertEqual(memory_scan.process(blank)[1:], ([], []))
        short = medallion("gap")[:12]
        out, tracks, events = track_video._analyze(
            short * 2, [dict(start=0, end=11), dict(start=12, end=23)], 2, memory=True
        )
        self.assertFalse(any(e["pixels"] for e in events))
        np.testing.assert_array_equal(out, short * 2)
        self.assertEqual({t["shot"] for t in tracks}, {1, 2})
        for t in tracks:
            bank = t["memory"]
            self.assertEqual(
                (bank["early"], bank["late"]), (bank["anchors"][0], bank["anchors"][-1])
            )
            self.assertTrue(
                all(t["boxes"][i] is not None and i // 12 + 1 == t["shot"] for i in bank["anchors"])
            )
