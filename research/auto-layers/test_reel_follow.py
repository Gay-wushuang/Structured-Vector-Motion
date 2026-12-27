"""Propagation and occlusion regression on known synthetic surfaces."""

import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import cv2 as cv
import numpy as np
import reel_build
import reel_plate
import reel_regions
import reel_render as rr


def _drawing(track):
    return {
        "layers": [
            {
                "id": "hand",
                "track": track,
                "paths": [
                    {"d": "M0 0L18 0L18 20Z", "color": "#C80000"},
                    {"d": "M0 0L4 0L4 3Z", "color": "#404040"},
                ],
            }
        ]
    }


def _spec():
    return dict(
        id="r",
        pts=[0, 1, 2],
        width=32,
        height=24,
        frames=[dict(paints={"hand": 2}, tracks={"hand": key}) for key in ["t1", "t7", "t1"]],
    )


def _record(**kw):
    op = dict(
        id="hand",
        track="t1",
        color=None,
        tint="#00FF00",
        opacity=1,
        x=4,
        y=0,
        start=0,
        end=2,
        visible=True,
    )
    return dict(schema=rr.EDIT_SCHEMA, project="r", edits=[op | kw])


class FollowTests(unittest.TestCase):
    def test_one_action_follows_only_explicit_observations(self):
        edits = rr.validate(_record(), _spec())
        for i in range(3):
            target = _drawing("t7" if i == 1 else "t1")
            xml = rr.svg(target, 32, 24, i, edits)
            if i == 1:
                self.assertEqual(xml, rr.svg(target, 32, 24, i, []))
            else:
                group = ET.fromstring(xml)[0]
                self.assertEqual(group.attrib["transform"], "translate(4 0)")
                self.assertEqual([p.attrib["fill"] for p in group], ["#00C800", "#404040"])
        self.assertEqual(len(edits), 1)

    def test_scope_and_stale_record_rejection(self):
        for change in [
            dict(end=1),
            dict(track="t3"),
            dict(track="t7"),
            dict(track=None),
            dict(id="ink"),
            dict(tint="red"),
            dict(color="#112233"),
            dict(colors={}),
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                rr.validate(_record(**change), _spec())
        with self.assertRaises(ValueError):
            rr.validate(_record(), _spec() | {"id": "new"})

    def test_changed_index_cannot_leak_to_offline_export(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            (base / "frames").mkdir()
            sha = rr.save(base, 0, _drawing("t7"))
            info = _spec()["frames"][0] | dict(sha256=sha)
            with self.assertRaises(ValueError):
                reel_build._render((base, base, 0, info, 32, 24, 32, 24, []))
            self.assertFalse((base / "0.png").exists())

    def test_track_does_not_erase_an_earlier_edit_in_gap(self):
        edit = _record()["edits"][0]
        earlier = {k: v for k, v in edit.items() if k not in ("track", "tint")}
        earlier["visible"] = False
        self.assertEqual(len(ET.fromstring(rr.svg(_drawing("t7"), 32, 24, 1, [earlier, edit]))), 0)

    def test_tint_level_and_grey(self):
        self.assertEqual(rr.tint("#FFFFFF", "#010203"), "#FFFFFF")
        self.assertEqual(rr.tint("#FF0000", "#44AAEE"), "#44AAEE")
        self.assertEqual(rr.tint("#800000", "#44AAEE"), "#225577")


class SurfaceTests(unittest.TestCase):
    def test_right_thumb_and_left_grip_have_independent_masks(self):
        f = np.full((360, 640, 3), 20, np.uint8)
        f[:, 170:445] = 240
        f[90:220, 170:445] = 15
        f[:, 160:172] = (95, 10, 219)
        f[:, 442:454] = (95, 10, 219)
        cv.ellipse(f, (127, 229), (28, 37), 0, 0, 360, (34, 91, 222), -1)
        cv.ellipse(f, (437, 240), (55, 140), -18, 0, 360, (34, 91, 222), -1)
        regions = reel_regions.detect(f)
        masks = {key: m for key, _, m in regions}
        self.assertEqual(set(masks), {"hand", "fingers", "phone"})
        self.assertFalse((masks["hand"] & masks["fingers"]).any())
        self.assertEqual(masks["fingers"][229, 127], 255)
        self.assertEqual(masks["hand"][240, 437], 255)
        self.assertFalse(masks["phone"][200, 422])
        old = f.copy()
        plate, surfaces, info = reel_plate.complete(f, regions, [])
        self.assertTrue(np.array_equal(f, old))
        self.assertEqual(info["observed"], 0)
        self.assertGreater(info["estimated"], 0)
        _, _, full, backing = surfaces[0]
        self.assertEqual(full[200, 422], 255)
        paint, holes = backing
        for p, color in [
            ((200, 422), [15] * 3),
            ((251, 414), [240] * 3),
            ((232, 447), [95, 10, 219]),
        ]:
            self.assertTrue(holes[p])
            np.testing.assert_array_equal(paint[p], color)
        self.assertEqual(plate.shape, f.shape)

    def test_corroboration_requires_two_compatible_exposed_views(self):
        base = np.full((160, 220, 3), (19, 75, 190), np.uint8)
        mask = np.zeros(base.shape[:2], np.uint8)
        mask[55:92, 75:112] = 255
        foreground = base.copy()
        foreground[mask != 0] = 255
        occult = np.zeros_like(mask)
        occult[:15, :15] = 255
        refs = [(1, base, {"warm": occult}), (2, base, {"warm": occult})]
        for others in [
            [],
            refs[:1],
            refs[:1] + [(2, base, {"warm": mask})],
            refs[:1] + [(2, 255 - base, {"warm": occult})],
        ]:
            self.assertEqual(
                reel_plate.complete(foreground, [("warm", "test", mask)], others)[2]["observed"], 0
            )
        plate, _, info = reel_plate.complete(foreground, [("warm", "test", mask)], refs)
        self.assertEqual(info, {"observed": 37 * 37, "estimated": 0})
        np.testing.assert_array_equal(plate[mask != 0], base[mask != 0])
