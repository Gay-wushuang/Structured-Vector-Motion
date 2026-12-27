"""One scoped swatch, invisible frames, contour clipping and clip isolation."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np
import reel
import reel_render as rr
import sample_binding
import wardrobe
import wardrobe_source

D = "M0 0L24 0L24 24L0 24Z"


def _fixture():
    shirt = {
        "id": "shirt",
        "track": wardrobe.TRACK,
        "paths": [dict(color="#FFFFFF", d=D, light=255)],
        "effect": "fabric",
    }
    plate = {"id": "plate", "paths": [dict(color="#DC694F", d=D)]}
    f = dict(tracks={"shirt": wardrobe.TRACK}, paints=dict(plate=1, shirt=1))
    spec = dict(
        id="example",
        width=24,
        height=24,
        garment={"id": "shirt"},
        pts=[0, 1, 2],
        frames=[f, dict(paints=dict(plate=1)), f],
    )
    return spec, shirt, plate


class GarmentTests(unittest.TestCase):
    def test_profile_refuses_stale_clip_or_duplicate_pass(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(sample_binding, "PRIVATE", folder))
        spec = dict(sourceSHA256="2" * 64, width=1280, height=720, frames=[dict(paints={})] * 1171)
        with self.assertRaises(ValueError):
            wardrobe.check_profile(spec)
        (folder / "wardrobe.sha256").write_bytes(b"2" * 64 + b"\n")
        wardrobe.check_profile(spec)
        for update in (
            dict(sourceSHA256="other"),
            dict(width=1920),
            dict(garment={}),
            dict(frames=[]),
        ):
            with self.assertRaises(ValueError):
                wardrobe.check_profile({**spec, **update})
        spec["frames"][0] = dict(paints=dict(shirt=1))
        with self.assertRaises(ValueError):
            wardrobe.check_profile(spec)

    def test_one_swatch_returns_after_flash_without_painting_base(self):
        spec, shirt, plate = _fixture()
        record = wardrobe.swatch(spec, wardrobe.SWATCH)
        edits = rr.validate(record, spec)
        self.assertEqual(len(edits), 1)
        base = rr.svg(dict(layers=[plate]), 24, 24, 0, [])
        for i in range(3):
            layers = [plate, shirt] if i != 1 else [plate]
            self.assertEqual(rr.svg(dict(layers=layers), 24, 24, i, []), base)
            painted = rr.svg(dict(layers=layers), 24, 24, i, edits)
            if i == 1:
                self.assertEqual(painted, base)
            else:
                self.assertIn(wardrobe.SWATCH.encode(), painted)
                self.assertIn(b"#DC694F", painted)
                off = [dict(edits[0], visible=False)]
                self.assertEqual(rr.svg(dict(layers=layers), 24, 24, i, off), base)
        for update in (
            dict(x=1),
            dict(y=2),
            dict(end=1),
            dict(track="t23"),
            dict(colors={"0": "#123456"}),
        ):
            with self.assertRaises(ValueError):
                rr.validate(dict(record, edits=[dict(edits[0], **update)]), spec)

    def test_exposure_preserves_flash_and_handles_white_cloth(self):
        self.assertEqual(rr.fabric("#123456", 255), "#123456")
        self.assertEqual(rr.fabric("#123456", 510), "#FFFFFF")
        self.assertEqual(rr.fabric("#123456", 0), "#000000")
        self.assertGreater(wardrobe._light(645, 255), wardrobe._light(670, 255))
        with self.assertRaises(ValueError):
            rr.fabric("#123456", 511)

    def test_identical_prop_and_hair_skin_and_white_arc(self):
        frame = np.zeros((720, 1280, 3), np.uint8)
        cloth = (101, 120, 186)
        frame[40:460, 725:1240] = cloth
        frame[220:, 990:1140] = (38, 48, 179)
        frame[130:145, :] = 255
        frame[420:, 460:687] = cloth
        before = frame.copy()
        mask = wardrobe.visible(frame, 340)
        self.assertTrue(mask[300, 800])
        self.assertTrue(mask[400, 1190])
        self.assertFalse(mask[300, 1040])
        self.assertFalse(mask[135, :].any())
        self.assertFalse(mask[:, :687].any())
        np.testing.assert_array_equal(frame, before)
        frame[:] = 0
        frame[:330, 350:930] = cloth
        frame[490:, 920:] = cloth
        mask = wardrobe.visible(frame, 221)
        self.assertFalse(mask[:330].any())
        self.assertTrue(mask[620, 945])

    def test_abstains_on_insert_and_no_carry_through_whiteout(self):
        frame = np.full((720, 1280, 3), 255, np.uint8)
        for i in [0, 78, 391, 392, 521, 525, 529, 640, 753, 800, 925, 979, 1060, 1170]:
            self.assertIsNone(wardrobe.layer(frame, i))
        with self.assertRaises(ValueError):
            wardrobe.visible(frame[::2], 150)

    def test_source_composite_clips_and_does_not_mutate_input(self):
        frame = np.full((24, 24, 3), 130, np.uint8)
        mask = np.zeros((24, 24), np.uint8)
        mask[4:8, 3:10] = 255
        result = wardrobe_source.apply(frame, mask, dict(d=D, light=255), 680, "#00FF22")
        self.assertEqual(result[5, 6].tolist(), [34, 255, 0])
        self.assertTrue(np.all(frame == 130))
        self.assertTrue(np.all(result[mask == 0] == 130))
        with self.assertRaises(ValueError):
            wardrobe_source.apply(frame, np.zeros_like(mask), dict(d=D, light=255), 680, "#00FF22")

    def test_web_export_keeps_composite_opt_in_and_rejects_stale_project(self):
        spec, _, _ = _fixture()
        spec["garment"]["profile"] = "power-visible-fabric/1"
        record = wardrobe.swatch(spec, wardrobe.SWATCH)
        vector = Mock()
        progress = Mock()
        root, source, output = Path("project"), Path("input.mp4"), Path("output.mp4")
        dispatch = reel.web_export(root, source, spec, vector)
        with patch.object(wardrobe_source, "export") as composite:
            dispatch(record, output, progress)
            vector.assert_called_once_with(record, output, progress)
            composite.assert_not_called()
            dispatch({"composite": record}, output, progress)
            composite.assert_called_once_with(root, source, record, output, progress)
            with self.assertRaises(ValueError):
                dispatch({"composite": dict(record, project="old")}, output, progress)
            with self.assertRaises(ValueError):
                dispatch({"composite": record, "ignored": True}, output, progress)
            with self.assertRaises(ValueError):
                reel.web_export(root, source, {}, vector)({"composite": record}, output, progress)
            self.assertEqual(composite.call_count, 1)

    def test_existing_destination_protected(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            with self.assertRaises(FileExistsError):
                wardrobe.build(root, root / "missing.mp4", root)
            with self.assertRaises(FileExistsError):
                wardrobe_source.export(root, root / "missing.mp4", {}, root)
