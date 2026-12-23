"""C7 independent restoration tests.

These tests exercise only the C-owned controlled pipeline.  They do not import
the SVM Core, Domain A, or Domain B code, and they never feed authored Motion
Tracks into repair.
"""

from __future__ import annotations

import hashlib
import shutil
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

import numpy as np

from prototype.video_restoration import sequence
from prototype.video_restoration.c7.config import parse_config
from prototype.video_restoration.c7.donors import repair_frames
from prototype.video_restoration.c7.fixture import (
    FRAME_COUNT,
    HEIGHT,
    WIDTH,
    generate_fixture,
)
from prototype.video_restoration.c7.hints import (
    HINT_PROFILE,
    HintStatus,
    MotionHintPlan,
    load_motion_hint,
)
from prototype.video_restoration.c7.pipeline import run_pipeline
from prototype.video_restoration.c7.regions import (
    authorize,
    load_mask_bundle,
    validate_region,
)
from prototype.video_restoration.c7.util import digest_json

REPO_ROOT = Path(__file__).resolve().parents[1]


def _media_tools_available() -> bool:
    try:
        import av  # noqa: F401
        import imageio_ffmpeg  # noqa: F401
    except ImportError:
        return False
    return True


def _hash_tree(directory: Path) -> dict[str, str]:
    return {
        path.relative_to(directory).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(directory.rglob("*"))
        if path.is_file()
    }


def _load_run_frames(run: Path, directory: str) -> np.ndarray:
    frames, _ = sequence.load_sequence(
        run / directory,
        width=WIDTH,
        height=HEIGHT,
        names=sequence.FRAME_NAMES[:FRAME_COUNT],
    )
    return frames


class C7RestorationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.temporary = tempfile.TemporaryDirectory(prefix="c7-tests-")
        cls.root = Path(cls.temporary.name)
        cls.fixture = generate_fixture(cls.root / "fixture")
        cls.region, _ = load_mask_bundle(
            cls.fixture.masks,
            width=WIDTH,
            height=HEIGHT,
            frame_count=FRAME_COUNT,
            feather_px=2,
        )

    @classmethod
    def tearDownClass(cls) -> None:
        cls.temporary.cleanup()

    def _run(self, name: str, hint: Path | None = None, *, export: bool = False):
        output = self.root / name
        if output.exists():
            shutil.rmtree(output)
        return run_pipeline(
            input_dir=self.fixture.input,
            mask_dir=self.fixture.masks,
            config_path=self.fixture.config,
            output_dir=output,
            hint_path=hint,
            export=export,
        )

    def test_standalone_without_motion_hint(self) -> None:
        result = self._run("standalone")
        manifest = result.manifest
        self.assertEqual(manifest["motion_hints"]["status"], "ABSENT")
        self.assertFalse(manifest["motion_hints"]["used_in_donor_selection"])
        self.assertEqual(manifest["authorization"]["motion_hint_used_for_authorization"], False)
        self.assertGreater(manifest["comparison"]["repair"]["requested_pixels"], 0)
        self.assertGreater(manifest["comparison"]["repair"]["resolved_pixels"], 0)
        self.assertGreater(manifest["comparison"]["metrics"]["defect_changed_pixels"], 0)
        self.assertEqual(manifest["comparison"]["metrics"]["outside_authorized_changed_pixels"], 0)
        self.assertTrue(manifest["source"]["source_unchanged"])
        self.assertEqual(result.exit_code, manifest["exit_code"])
        self.assertIn(manifest["status"], {"COMPLETE", "PARTIAL"})

    def test_valid_motion_hint_is_usable_and_audited(self) -> None:
        standalone = self._run("standalone-valid")
        result = self._run("valid-hint", self.fixture.hints["valid"])
        manifest = result.manifest
        self.assertEqual(manifest["motion_hints"]["status"], "USABLE")
        self.assertTrue(manifest["motion_hints"]["used_in_donor_selection"])
        self.assertEqual(manifest["motion_hints"]["authorization_effect"], "NONE")
        self.assertEqual(manifest["motion_hints"]["camera_motion"], "STATIC")
        self.assertGreater(manifest["motion_hints"]["runtime"]["excluded_donor_pixel_samples"], 0)
        self.assertEqual(
            manifest["authorization"]["authorization_id"],
            standalone.manifest["authorization"]["authorization_id"],
        )
        self.assertEqual(manifest["comparison"]["metrics"]["outside_authorized_changed_pixels"], 0)
        self.assertGreater(manifest["comparison"]["repair"]["resolved_pixels"], 0)

    def test_low_confidence_hint_rejected_and_falls_back(self) -> None:
        standalone = self._run("standalone-low")
        result = self._run("low-hint", self.fixture.hints["low-confidence"])
        manifest = result.manifest
        self.assertEqual(
            manifest["motion_hints"]["status"], HintStatus.REJECTED_LOW_CONFIDENCE.value
        )
        self.assertFalse(manifest["motion_hints"]["used_in_donor_selection"])
        self.assertEqual(manifest["motion_hints"]["fallback"], "STANDALONE")
        self.assertEqual(
            [frame["output_pixel_sha256"] for frame in manifest["frames"]],
            [frame["output_pixel_sha256"] for frame in standalone.manifest["frames"]],
        )

    def test_occlusion_hint_degrades_without_corruption(self) -> None:
        standalone = self._run("standalone-occluded")
        result = self._run("occluded-hint", self.fixture.hints["occluded"])
        manifest = result.manifest
        self.assertEqual(manifest["motion_hints"]["status"], "USABLE")
        self.assertTrue(manifest["motion_hints"]["excluded_donor_frames"])
        self.assertGreater(
            manifest["comparison"]["repair"]["unresolved_pixels"],
            standalone.manifest["comparison"]["repair"]["unresolved_pixels"],
        )
        self.assertLess(
            manifest["comparison"]["metrics"]["defect_changed_pixels"],
            standalone.manifest["comparison"]["metrics"]["defect_changed_pixels"],
        )
        self.assertEqual(manifest["comparison"]["metrics"]["outside_authorized_changed_pixels"], 0)
        before = _load_run_frames(result.output, "frames-original")
        after = _load_run_frames(result.output, "frames-repaired")
        changed = np.any(before != after, axis=-1)
        self.assertFalse(
            np.any(
                changed & ~np.stack([self.region.write_mask(index) for index in range(FRAME_COUNT)])
            )
        )

    def test_mismatched_hint_rejected_and_falls_back(self) -> None:
        standalone = self._run("standalone-mismatch")
        result = self._run("mismatch-hint", self.fixture.hints["mismatch"])
        manifest = result.manifest
        self.assertEqual(manifest["motion_hints"]["status"], "REJECTED_MISMATCH")
        self.assertFalse(manifest["motion_hints"]["used_in_donor_selection"])
        self.assertEqual(
            [frame["output_pixel_sha256"] for frame in manifest["frames"]],
            [frame["output_pixel_sha256"] for frame in standalone.manifest["frames"]],
        )

    def test_hint_cannot_supply_repair_authorization(self) -> None:
        standalone = self._run("standalone-forbidden")
        result = self._run("forbidden-hint", self.fixture.hints["forbidden-authorization"])
        manifest = result.manifest
        self.assertEqual(
            manifest["motion_hints"]["status"],
            "REJECTED_AUTHORIZATION_FIELD",
        )
        self.assertEqual(
            manifest["authorization"]["authorization_id"],
            standalone.manifest["authorization"]["authorization_id"],
        )
        self.assertEqual(
            manifest["authorization"]["roi_xyxy"],
            standalone.manifest["authorization"]["roi_xyxy"],
        )
        self.assertEqual(
            [frame["output_pixel_sha256"] for frame in manifest["frames"]],
            [frame["output_pixel_sha256"] for frame in standalone.manifest["frames"]],
        )

    def test_unauthorized_pixels_never_change(self) -> None:
        result = self._run("authorized-check", self.fixture.hints["valid"])
        before = _load_run_frames(result.output, "frames-original")
        after = _load_run_frames(result.output, "frames-repaired")
        changed = np.any(before != after, axis=-1)
        authorized = np.stack([self.region.write_mask(index) for index in range(FRAME_COUNT)])
        self.assertEqual(int(np.count_nonzero(changed & ~authorized)), 0)
        self.assertEqual(
            result.manifest["comparison"]["metrics"]["outside_authorized_changed_pixels"], 0
        )

    def test_original_input_is_not_modified(self) -> None:
        before = {
            "input": _hash_tree(self.fixture.input),
            "masks": _hash_tree(self.fixture.masks),
            "hint": hashlib.sha256(self.fixture.hints["valid"].read_bytes()).hexdigest(),
            "config": hashlib.sha256(self.fixture.config.read_bytes()).hexdigest(),
        }
        result = self._run("source-immutable", self.fixture.hints["valid"])
        after = {
            "input": _hash_tree(self.fixture.input),
            "masks": _hash_tree(self.fixture.masks),
            "hint": hashlib.sha256(self.fixture.hints["valid"].read_bytes()).hexdigest(),
            "config": hashlib.sha256(self.fixture.config.read_bytes()).hexdigest(),
        }
        self.assertEqual(before, after)
        self.assertTrue(result.manifest["source"]["source_unchanged"])

    def test_frame_indices_and_timestamps_are_exact(self) -> None:
        result = self._run("timing", self.fixture.hints["valid"])
        manifest = result.manifest
        self.assertEqual(len(manifest["frames"]), FRAME_COUNT)
        for index, frame in enumerate(manifest["frames"]):
            self.assertEqual(frame["index"], index)
            self.assertEqual(frame["tick"], index)
            self.assertEqual(Fraction(frame["presentation_pts"]), Fraction(index, 12))
            self.assertEqual(
                Fraction(
                    frame["presentation_pts_record"]["numerator"],
                    frame["presentation_pts_record"]["denominator"],
                ),
                Fraction(index, 12),
            )
        export_manifest = __import__("json").loads(
            (result.output / "video-export-manifest.json").read_text(encoding="utf-8")
        )
        self.assertEqual(
            export_manifest["source"]["presentation_pts"],
            [frame["presentation_pts"] for frame in manifest["frames"]],
        )
        self.assertEqual(export_manifest["source"]["frame_ticks"], list(range(FRAME_COUNT)))

    def test_default_config_temporarily_disable_donors_keeps_original(self) -> None:
        config = __import__("json").loads(self.fixture.config.read_text(encoding="utf-8"))
        config["repair"]["window_radius"] = 0
        config_path = self.root / "no-donors-config.json"
        config_path.write_text(
            __import__("json").dumps(config, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        output = self.root / "no-donors"
        if output.exists():
            shutil.rmtree(output)
        result = run_pipeline(
            input_dir=self.fixture.input,
            mask_dir=self.fixture.masks,
            config_path=config_path,
            output_dir=output,
            hint_path=None,
            export=False,
        )
        manifest = result.manifest
        self.assertEqual(manifest["status"], "PARTIAL")
        self.assertGreater(manifest["comparison"]["repair"]["requested_pixels"], 0)
        self.assertEqual(
            manifest["comparison"]["repair"]["unresolved_pixels"],
            manifest["comparison"]["repair"]["requested_pixels"],
        )
        self.assertEqual(manifest["comparison"]["metrics"]["defect_changed_pixels"], 0)
        self.assertEqual(manifest["comparison"]["metrics"]["ghost_changed_pixels"], 0)
        before_input = _load_run_frames(result.output, "frames-original")
        after = _load_run_frames(result.output, "frames-repaired")
        requested = np.stack([self.region.repair_mask(index) for index in range(FRAME_COUNT)])
        self.assertTrue(np.array_equal(before_input[requested], after[requested]))
        source_frames, _ = sequence.load_sequence(
            self.fixture.input / "frames",
            width=WIDTH,
            height=HEIGHT,
            names=sequence.FRAME_NAMES[:FRAME_COUNT],
        )
        self.assertTrue(np.array_equal(before_input, source_frames))

    @unittest.skipUnless(_media_tools_available(), "FFmpeg/PyAV media tools unavailable")
    def test_exported_video_fully_decodes(self) -> None:
        result = self._run("media", self.fixture.hints["valid"], export=True)
        manifest = result.manifest
        self.assertEqual(manifest["media"]["status"], "VERIFIED")
        for name in ("before.mp4", "after.mp4", "comparison.mp4"):
            record = manifest["media"]["files"][name]
            verification = record["verification"]
            self.assertEqual(verification["codec"], "h264")
            self.assertEqual(verification["pix_fmt"], "yuv420p")
            self.assertEqual(verification["decoded_frames"], FRAME_COUNT)
            self.assertEqual(verification["decoded_pts"], list(range(FRAME_COUNT)))
            self.assertLessEqual(verification["decoded_max_frame_rgb_mae_dn"], 2.0)
            self.assertGreaterEqual(verification["psnr_db"], 40.0)
            self.assertTrue((result.output / name).is_file())
        self.assertEqual(manifest["media"]["files"]["before.mp4"]["verification"]["width"], 256)
        self.assertEqual(manifest["media"]["files"]["comparison.mp4"]["verification"]["width"], 512)
        export_manifest = __import__("json").loads(
            (result.output / "video-export-manifest.json").read_text(encoding="utf-8")
        )
        self.assertTrue(export_manifest["decode_verification"]["all_frames_decoded"])
        self.assertEqual(
            export_manifest["decode_verification"]["decoded_frames"]["after.mp4"],
            FRAME_COUNT,
        )

    def test_motion_guided_integer_alignment(self) -> None:
        width = height = 12
        frame_count = 5
        rng = np.random.default_rng(7)
        background = rng.integers(20, 230, size=(height, width, 3), dtype=np.uint8)
        frames = np.empty((frame_count, height, width, 3), dtype=np.uint8)
        for frame_index in range(frame_count):
            shift = 2 * (frame_index - 2)
            for x in range(width):
                source_x = min(max(x - shift, 0), width - 1)
                frames[frame_index, :, x] = background[:, source_x]
        frames[2, 4:6, 4:6] = (250, 0, 250)

        roi = np.zeros((height, width), dtype=bool)
        roi[2:10, 2:10] = True
        stable = np.zeros((height, width), dtype=bool)
        stable[0:2, 0:2] = True
        photometric = np.zeros((height, width), dtype=bool)
        defect = [np.zeros((height, width), dtype=bool) for _ in range(frame_count)]
        defect[2][4:6, 4:6] = True
        ghost = [np.zeros((height, width), dtype=bool) for _ in range(frame_count)]
        donor_valid = [np.ones((height, width), dtype=bool) for _ in range(frame_count)]
        mask_digests = {
            role: digest_json({"role": role})
            for role in ("roi", "stable", "defect", "ghost", "donor_valid", "photometric")
        }
        region = validate_region(
            width=width,
            height=height,
            frame_count=frame_count,
            roi_xyxy=(2, 2, 10, 10),
            feather_px=0,
            roi=roi,
            stable=stable,
            photometric=photometric,
            defect=tuple(defect),
            ghost=tuple(ghost),
            donor_valid=tuple(donor_valid),
            mask_digests=mask_digests,
        )
        config = parse_config(
            {
                "repair": {
                    "window_radius": 2,
                    "minimum_observations": 2,
                    "donor_tolerance_dn": 2,
                },
                "photometric": {"enabled": False},
                "hints": {"mode": "optional"},
            }
        )
        authorization = authorize(region, config_digest=config.digest)
        plan = MotionHintPlan(
            profile=HINT_PROFILE,
            mode="optional",
            status=HintStatus.USABLE,
            reason=None,
            digest="sha256:" + "0" * 64,
            clip_id="alignment",
            camera_motion="TRANSLATED",
            subjects=("target",),
            excluded_frames=frozenset(),
            subject_rects={},
            alignment_steps={
                (0, 1): (-2, 0),
                (1, 2): (-2, 0),
                (2, 3): (-2, 0),
                (3, 4): (-2, 0),
            },
            issues=(),
        )
        hinted = repair_frames(frames, authorization, plan, config)
        self.assertGreater(hinted.hint_aligned_donor_pairs, 0)
        self.assertEqual(hinted.hint_excluded_pixels, 0)
        configured_manifest = {
            "clip_id": "alignment",
            "width": width,
            "height": height,
            "frame_count": frame_count,
            "ticks_per_second": 12,
            "frame_ticks": list(range(frame_count)),
        }
        absent = load_motion_hint(
            None,
            mode="optional",
            manifest=configured_manifest,
            min_confidence=0.9,
            max_alignment_px=8,
        )
        unhinted = repair_frames(frames, authorization, absent, config)
        self.assertTrue(np.array_equal(hinted.frames[2][4:6, 4:6], background[4:6, 4:6]))
        self.assertGreater(hinted.resolved_pixels, 0)
        self.assertGreater(unhinted.unresolved_pixels, 0)
        self.assertFalse(np.array_equal(unhinted.frames[2][4:6, 4:6], background[4:6, 4:6]))
        authorization.assert_authorized(frames, hinted.frames)
        authorization.assert_authorized(frames, unhinted.frames)


if __name__ == "__main__":
    unittest.main()
