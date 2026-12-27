import unittest

import cv2 as cv
import interval_contacts
import numpy as np


def shot(kind):
    frames = []
    for i in range(29):
        src = np.full((176, 288, 3), 195, np.uint8)
        for x, y in ((96, 65), (135, 64), (114, 102), (156, 118), (125, 114)):
            cv.circle(src, (x, y), 4, (105, 101, 110), 1)
        for points in ([[65, 64], [91, 84], [116, 84]], [[126, 84], [146, 84], [170, 66]]):
            cv.polylines(src, [np.int32(points)], False, (29, 31, 37), 2, cv.LINE_AA)
        if kind == "cross":
            cv.line(src, (i * 2 + 93, 56), (i * 2 + 93, 112), (22, 22, 22), 5, cv.LINE_AA)
        if kind == "permanent" or (kind == "bridge" and 12 <= i <= 16):
            cv.line(src, (116, 84), (126, 84), (30, 30, 30), 2, cv.LINE_AA)
        frames.append(
            cv.warpAffine(
                src,
                np.float32([[1, 0, i * 0.5], [0, 1, 0]]),
                (288, 176),
                borderMode=cv.BORDER_REPLICATE,
            )
        )
    return frames


class ContactTests(unittest.TestCase):
    def test_false_connection_disappears_for_whole_span(self):
        frames = shot("bridge")
        original = np.stack(frames)
        truth = shot("clean")
        events, out = interval_contacts.analyze(frames)
        np.testing.assert_array_equal(original, np.stack(frames))
        self.assertEqual(set(out), set(range(12, 17)))
        self.assertEqual(len(events), 1)
        event = events[0]
        self.assertEqual((event["kind"], event["action"]), ("bridge", "repair"))
        self.assertEqual(len(set(event["donors"])), 4)
        self.assertEqual(sum(d < 12 for d in event["donors"]), 2)
        self.assertEqual(sum(d > 16 for d in event["donors"]), 2)
        for i, f in out.items():
            _, labels = cv.connectedComponents(np.uint8(cv.cvtColor(f, cv.COLOR_BGR2GRAY) < 120))
            self.assertNotEqual(labels[84, 100 + i // 2], labels[84, 137 + i // 2])
            self.assertLess(cv.norm(f, truth[i]), cv.norm(frames[i], truth[i]))

    def test_passing_foreground_protected(self):
        events, out = interval_contacts.analyze(shot("cross"))
        self.assertEqual(out, {})
        self.assertTrue(any(e["kind"] == "occlusion" and e["action"] == "keep" for e in events))

    def test_permanent_contact_and_missing_context_unchanged(self):
        self.assertEqual(interval_contacts.analyze(shot("permanent"))[1], {})
        self.assertEqual(interval_contacts.analyze(shot("bridge")[:15])[1], {})
