import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2 as cv
import ink_candidate as ic
import ink_contact as contact
import ink_motion as ink
import numpy as np
import sample_binding


class InkTests(unittest.TestCase):
    def test_profile_is_source_bound(self):
        guides = dict(
            schema="svm-ink-guides/1",
            referenceFrame=0,
            sourceSHA256="1" * 64,
            surfaces=[dict(id="triangle", strength=0.5, polygon=[[1, 1], [12, 1], [1, 12]])],
        )
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(sample_binding, "PRIVATE", folder))
        (folder / "ink.sha256").write_bytes(b"1" * 64 + b"\r\n")
        spec = dict(
            pts=list(range(145)), width=1280, height=720, sourceSHA256=guides["sourceSHA256"]
        )
        ic.validate(guides, spec)
        with self.assertRaises(ValueError):
            ic.validate({**guides, "sourceSHA256": "2" * 64}, {**spec, "sourceSHA256": "2" * 64})
        with self.assertRaises(ValueError):
            ic.validate({**guides, "sourceSHA256": "2" * 64}, spec)
        for update in (dict(sourceSHA256="other"), dict(pts=[]), dict(height=1080)):
            with self.assertRaises(ValueError):
                ic.validate(guides, {**spec, **update})
        guides["surfaces"][0]["strength"] = 1.2
        with self.assertRaises(ValueError):
            ic.validate(guides, spec)

    def test_private_presets_fail_closed_on_missing_malformed_or_crossed_pins(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(sample_binding, "PRIVATE", folder))
        (folder / "wardrobe.sha256").write_bytes(b"1" * 64)
        with self.assertRaises(ValueError):
            sample_binding.require_source("ink", "1" * 64)
        for data in (b"", b"x" * 64, b"1" * 65, b"1" * 64 + b"\nsecond"):
            (folder / "ink.sha256").write_bytes(data)
            with self.subTest(data=data), self.assertRaises(ValueError):
                sample_binding.require_source("ink", "1" * 64)

    def test_motion_keeps_edges_and_sparks(self):
        base = np.full((120, 180, 3), 100, np.uint8)
        cv.line(base, (15, 28), (155, 28), (10, 10, 10), 1)
        now = base.copy()
        now[75, 95] = 103
        now[58:64, 80:85] = (76, 61, 255)
        original = now.copy()
        out = ink.temporal(base, now, base)
        self.assertLess(int(out[75, 95, 0]), 103)
        np.testing.assert_array_equal(out[61, 82], now[61, 82])
        np.testing.assert_array_equal(out[28], base[28])
        np.testing.assert_array_equal(original, now)
        np.testing.assert_array_equal(ink.temporal(base, now, 255 - base), now)

    def test_balance_bounded_and_flat_areas_untouched(self):
        f = np.full((100, 128, 3), 105, np.uint8)
        cv.rectangle(f, (25, 25), (70, 70), (222, 222, 222), -1)
        out, gain = ink.balance(f, ink.sharpness(f) + 0.02)
        self.assertGreater(gain, 0.0)
        self.assertLessEqual(gain, 0.18)
        self.assertLessEqual(cv.absdiff(out, f).max(), 7)
        np.testing.assert_array_equal(out[44:51, 44:51], f[44:51, 44:51])
        self.assertEqual(ink.balance(f, 0.0)[1], 0.0)

    def test_fit_and_abstention(self):
        pts = np.array([[10, 10], [19, 21], [28, 35], [120, 75]], np.float64)
        m = ink.similarity(pts, pts + [2, -1])
        np.testing.assert_allclose(m, [[1, 0, 2], [0, 1, -1]], atol=0.000001)
        g = np.zeros((100, 160), np.uint8)
        self.assertIsNone(ink.observe(g, g, pts)[0])
        with self.assertRaises(ValueError):
            ink.similarity(pts * 0, pts)

    def test_leaves_compromised_motion_missing(self):
        items = [
            dict(
                surfaces=dict(
                    part=dict(
                        matrix=None if i == 5 else [[1, 0, 2], [0, 1, 2]], points=50, accepted=45
                    )
                )
            )
            for i in range(11)
        ]
        ic._smooth(items)
        self.assertIsNone(items[5]["surfaces"]["part"]["motion"])
        trust = [it["surfaces"]["part"]["trust"] for it in items]
        self.assertEqual(trust, [1, 0.75, 0.5, 0.25, 0, 0, 0, 0.25, 0.5, 0.75, 1])

    def test_surface_keeps_measured_red_light_and_exterior(self):
        a = np.full((96, 96, 3), 65, np.uint8)
        b = a.copy()
        a[35:65, 40:42] = 4
        a[32, 29] = (20, 34, 230)
        b[33, 55] = (46, 60, 240)
        mask = np.zeros(a.shape[:2], np.uint8)
        mask[20:70, 20:70] = 255
        out, w = ink.restore(a, b, mask, np.float64([[1, 0, 0], [0, 1, 0]]), 0.8)
        np.testing.assert_array_equal(out[mask == 0], b[mask == 0])
        self.assertLess(out[50, 40, 0], b[50, 40, 0])
        for y, x in ((32, 29), (33, 55)):
            self.assertEqual(w[y, x], 0)
            np.testing.assert_array_equal(out[y, x], b[y, x])

    def test_optional_cut_requires_both_ends_and_a_weak_link(self):
        a = np.zeros((720, 1280, 3), np.uint8)
        a[:] = (142, 149, 181)
        cv.line(a, (420, 195), (430, 188), (18, 25, 37), 2)
        g = ink.gray(a)
        same, info = contact.separate(g, g, a)
        self.assertIs(same, a)
        self.assertEqual(info["state"], "clear")
        a[203, 375:440] = 30
        a[203, 405] = 93
        g = ink.gray(a)
        cut, info = contact.separate(g, g, a)
        self.assertEqual(info["state"], "optional")
        self.assertLessEqual(info["edited"], 20)
        self.assertFalse(contact.bridge(ink.gray(cut)[182:218, 375:440], 120).any())
        self.assertEqual(a[203, 405, 0], 93)
        a[203, 405] = 30
        g = ink.gray(a)
        self.assertEqual(contact.separate(g, g, a)[1]["edited"], 0)

    def test_existing_result_preserved(self):
        with tempfile.TemporaryDirectory() as name:
            path = Path(name)
            with self.assertRaises(FileExistsError):
                ic.build(path / "none.mp4", path, {}, 1)
