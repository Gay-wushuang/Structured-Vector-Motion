"""C7 independent restoration tests.

These tests exercise only the C-owned controlled pipeline.  They do not import
the SVM Core, Domain A, or Domain B code, and they never feed authored Motion
Tracks into repair.
"""

from __future__ import annotations

import hashlib
import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

from prototype.video_restoration import sequence
from prototype.video_restoration.c7 import pipeline
from prototype.video_restoration.c7.__main__ import main
from prototype.video_restoration.c7.config import load_config, parse_config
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
from prototype.video_restoration.c7.media7 import Media7Error, _check_quality, _verify_video
from prototype.video_restoration.c7.pipeline import RunError, load_input_bundle, run_pipeline
from prototype.video_restoration.c7.regions import (
    AuthorizationError,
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
        cls.mask_manifest = json.loads(
            (cls.fixture.masks / "mask-manifest.json").read_text(encoding="utf-8")
        )
        cls.region, _ = load_mask_bundle(
            cls.fixture.masks,
            width=WIDTH,
            height=HEIGHT,
            frame_count=FRAME_COUNT,
            feather_px=2,
            manifest=cls.mask_manifest,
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

    def _input_copy(self, name: str) -> Path:
        target = self.root / name
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(self.fixture.input, target)
        return target

    def _mask_copy(self, name: str) -> Path:
        target = self.root / name
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(self.fixture.masks, target)
        return target

    def _write_json(self, path: Path, payload: dict) -> None:
        path.write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )

    def _hint_variant(self, name: str, mutate) -> Path:
        payload = json.loads(self.fixture.hints["valid"].read_text(encoding="utf-8"))
        mutate(payload)
        path = self.root / f"hint-{name}.json"
        self._write_json(path, payload)
        return path

    def _hint_manifest(self) -> dict:
        return {
            "clip_id": self.fixture.clip_id,
            "width": WIDTH,
            "height": HEIGHT,
            "frame_count": FRAME_COUNT,
            "ticks_per_second": 12,
            "frame_ticks": list(range(FRAME_COUNT)),
        }

    def _load_hint(self, path: Path):
        return load_motion_hint(
            path,
            mode="optional",
            manifest=self._hint_manifest(),
            min_confidence=0.9,
            max_alignment_px=8,
        )

    @staticmethod
    def _output_hashes(manifest: dict) -> list[str]:
        return [frame["output_pixel_sha256"] for frame in manifest["frames"]]

    def _assert_invalid_input(self, source: Path, config: Path, message: str) -> None:
        output = self.root / "invalid-input-output"
        diagnostic = io.StringIO()
        with redirect_stderr(diagnostic):
            code = main(
                [
                    "run",
                    "--input",
                    str(source),
                    "--mask",
                    str(self.fixture.masks),
                    "--config",
                    str(config),
                    "--output",
                    str(output),
                    "--no-media",
                ]
            )
        self.assertEqual(code, 2, diagnostic.getvalue())
        self.assertIn(message, diagnostic.getvalue())
        self.assertFalse(output.exists())

    def test_exact_duration_on_non_unit_ticks(self) -> None:
        source = self._input_copy("duration-even")
        path = source / "video-manifest.json"
        data = json.loads(path.read_bytes())
        data.pop("bundle_digest")
        data.update(timebase_ticks_per_second=24, frame_ticks=list(range(0, 48, 2)))
        for duration in ("2/1", "4/2", {"numerator": 2, "denominator": 1}):
            self._write_json(path, data | {"duration_seconds": duration})
            bundle = load_input_bundle(source)
            self.assertEqual(bundle.frame_ticks[8], 16)
            self.assertEqual(bundle.records[8]["presentation_pts"], "2/3")

    def test_wrong_duration_rejected_even_with_fresh_digest(self) -> None:
        source = self._input_copy("duration-conflict")
        path = source / "video-manifest.json"
        data = json.loads(path.read_bytes())
        data.update(timebase_ticks_per_second=24, frame_ticks=list(range(0, 48, 2)))
        for duration in ("3/1", "20000000000000001/10000000000000000"):
            data["duration_seconds"] = duration
            projection = {
                k: v
                for k, v in data.items()
                if k
                not in ("scenario_kind", "clip_id", "clean_reference_in_input", "bundle_digest")
            }
            projection["frames"] = [
                {k: v for k, v in frame.items() if k != "file"} for frame in data["frames"]
            ]
            data["bundle_digest"] = digest_json(projection)
            self._write_json(path, data)
            self._assert_invalid_input(source, self.fixture.config, "duration_seconds")

    def test_invalid_or_missing_duration(self) -> None:
        source = self._input_copy("duration-invalid")
        path = source / "video-manifest.json"
        data = json.loads(path.read_bytes())
        data.pop("duration_seconds")
        self._write_json(path, data)
        self._assert_invalid_input(source, self.fixture.config, "duration_seconds")
        for value in (
            "0/1",
            "-2/1",
            "1/0",
            "bad",
            True,
            2.0,
            None,
            {"numerator": True, "denominator": 1},
        ):
            with self.subTest(value=value):
                self._write_json(path, data | {"duration_seconds": value})
                self._assert_invalid_input(source, self.fixture.config, "duration_seconds")

    def test_config_rejects_duplicate_keys_at_every_depth(self) -> None:
        path = self.root / "ambiguous.json"
        for raw in (
            '{"repair": {}, "repair": {}}',
            '{"repair":{"max_changed_fraction":"1/1000","max_changed_fraction":"1/4"}}',
            '{"hints":{"mode":"off","mode":"optional"}}',
            '{"photometric":{"enabled":true,"enabled":false}}',
        ):
            with self.subTest(raw=raw):
                path.write_text(raw, encoding="utf-8")
                self._assert_invalid_input(self.fixture.input, path, "duplicate JSON key")

    def test_single_fraction_preserves_guard(self) -> None:
        path = self.root / "guard.json"
        cfg = json.loads(self.fixture.config.read_bytes())
        cfg["repair"]["max_changed_fraction"] = "1/1000"
        self._write_json(path, cfg)
        self.assertEqual(load_config(path).max_changed_fraction, Fraction(1, 1000))
        result = run_pipeline(
            input_dir=self.fixture.input,
            mask_dir=self.fixture.masks,
            config_path=path,
            output_dir=self.root / "guard",
            export=False,
        )
        self.assertEqual(result.exit_code, 5)
        self.assertEqual(result.manifest["status"], "PARTIAL")
        self.assertEqual(result.manifest["comparison"]["repair"]["changed_pixels"], 0)

    def test_config_numbers_reject_before_conversion(self) -> None:
        path = self.root / "numeric.json"
        for value in (2, -1, 10**320, True, float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value):
                self._write_json(path, {"hints": {"min_confidence": value}})
                self._assert_invalid_input(
                    self.fixture.input,
                    path,
                    "invalid JSON" if isinstance(value, float) else "min_confidence",
                )
        for section, key in (
            ("repair", "max_changed_fraction"),
            ("defect", "min_context_fraction"),
            ("photometric", "stable_max_residual_p95_dn"),
        ):
            for value in (10**320, True, float("inf"), float("nan")):
                with self.assertRaises(ValueError):
                    parse_config({section: {key: value}})
        for value in (0, 1):
            self.assertEqual(
                parse_config({"hints": {"min_confidence": value}}).hint_min_confidence, value
            )

    def test_quality_limits_include_each_comparison_half(self) -> None:
        error = np.zeros((2, 4, 8, 3), dtype=np.int16)
        error[1, :, 4:] = 3
        with self.assertRaisesRegex(Media7Error, "right frame 1"):
            _check_quality(Path("comparison.mp4"), error, comparison=True)
        error.fill(0)
        error[0, 0, 0] = 12
        with self.assertRaisesRegex(Media7Error, "left frame 0"):
            _check_quality(Path("comparison.mp4"), error, comparison=True)

    @unittest.skipUnless(_media_tools_available(), "FFmpeg/PyAV media tools unavailable")
    def test_srgb_transfer_and_half_frame_quality(self) -> None:
        import av

        result = self._run("color", self.fixture.hints["occluded"], export=True)
        self.assertEqual(result.exit_code, 5)
        for name in ("before.mp4", "after.mp4", "comparison.mp4"):
            record = result.manifest["media"]["files"][name]["verification"]
            with av.open(str(result.output / name)) as container:
                frames = list(container.decode(video=0))
                self.assertEqual(len(frames), FRAME_COUNT)
                for item in [container.streams.video[0].codec_context, *frames]:
                    self.assertEqual(
                        (item.colorspace, item.color_range, item.color_primaries, item.color_trc),
                        (1, 1, 1, 13),
                    )
            self.assertEqual(
                set(record["quality"]), {"left", "right"} if name == "comparison.mp4" else {"full"}
            )
            for quality in record["quality"].values():
                self.assertLessEqual(quality["max_frame_mae_dn"], 2.0)
                self.assertGreaterEqual(quality["min_frame_psnr_db"], 40.0)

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
        donor_valid = [~mask for mask in defect]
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

    def test_fresh_digests_cannot_authorize_contaminated_donors(self) -> None:
        for role in ("defect", "ghost"):
            with self.subTest(role=role):
                masks = self._mask_copy("conflict-" + role)
                path = masks / "mask-manifest.json"
                manifest = json.loads(path.read_bytes())
                i = next(i for i, mask in enumerate(getattr(self.region, role)) if mask.any())
                record = manifest["roles"]["donor_valid"]["files"][i]
                donor = masks / "donor_valid" / record["file"]
                with Image.open(donor) as image:
                    pixels = np.array(image)
                pixels[getattr(self.region, role)[i]] = 255
                Image.fromarray(pixels).save(donor)
                record["file_sha256"] = sequence.digest(donor.read_bytes())
                record["pixel_sha256"] = sequence.digest(pixels.tobytes())
                self._write_json(path, manifest)
                out = self.root / ("rejected-" + role)
                with patch.object(pipeline, "authorize") as authorize_mock:
                    with self.assertRaisesRegex(AuthorizationError, "donor_valid.*must exclude"):
                        run_pipeline(
                            input_dir=self.fixture.input,
                            mask_dir=masks,
                            config_path=self.fixture.config,
                            output_dir=out,
                            export=False,
                        )
                    authorize_mock.assert_not_called()
                self.assertFalse(out.exists())

    def test_persistent_ghost_without_donors_stays_unresolved(self) -> None:
        # Reviewer reproduction. The target is dirty in every frame.
        frames = np.full((24, 256, 256, 3), 100, dtype=np.uint8)
        frames[:, 7, 7] = 150
        frames[12, 7, 7] = 130
        empty = np.zeros((256, 256), dtype=bool)
        roi = empty.copy()
        roi[4:12, 4:12] = True
        dirty = empty.copy()
        dirty[7, 7] = True
        config = parse_config({"photometric": {"enabled": False}, "hints": {"mode": "off"}})
        plan = load_motion_hint(
            None, mode="off", manifest={}, min_confidence=0.9, max_alignment_px=8
        )

        def region(ghost, donors):
            return validate_region(
                width=256,
                height=256,
                frame_count=24,
                roi_xyxy=(4, 4, 12, 12),
                feather_px=0,
                roi=roi,
                stable=~roi,
                photometric=empty,
                defect=(empty,) * 24,
                ghost=ghost,
                donor_valid=donors,
                mask_digests={},
            )

        with self.assertRaisesRegex(AuthorizationError, "donor_valid"):
            region((dirty,) * 24, (~empty,) * 24)
        for persistent in (True, False):
            with self.subTest(persistent=persistent):
                ghost = tuple(dirty if persistent or i == 12 else empty for i in range(24))
                masks = region(ghost, tuple(~m for m in ghost))
                auth = authorize(masks, config_digest=config.digest)
                result = repair_frames(frames, auth, plan, config)
                auth.assert_authorized(frames, result.frames)
                if persistent:
                    self.assertEqual(
                        (result.resolved_pixels, result.unresolved_pixels, result.changed_pixels),
                        (0, 24, 0),
                    )
                    np.testing.assert_array_equal(result.frames, frames)
                else:
                    self.assertEqual(
                        (result.resolved_pixels, result.unresolved_pixels, result.changed_pixels),
                        (1, 0, 1),
                    )
                    np.testing.assert_array_equal(result.frames[12, 7, 7], [150] * 3)

    def test_photometric_write_mask_must_be_rectangular_when_nonempty(self) -> None:
        r = self.region
        photo = r.photometric.copy()
        rows, cols = np.nonzero(photo)
        photo[rows[0], cols[0]] = False
        with self.assertRaisesRegex(AuthorizationError, "one half-open rectangle"):
            validate_region(
                width=r.width,
                height=r.height,
                frame_count=r.frame_count,
                roi_xyxy=r.roi_xyxy,
                feather_px=r.feather_px,
                roi=r.roi,
                stable=r.stable,
                photometric=photo,
                defect=r.defect,
                ghost=r.ghost,
                donor_valid=r.donor_valid,
                mask_digests=r.mask_digests,
            )

    def test_config_swap_after_validation_seals_original_and_fails(self) -> None:
        path = self.root / "swapped-config.json"
        original = self.fixture.config.read_bytes()
        path.write_bytes(original)

        def swap(source):
            validated = load_config(source)
            path.write_bytes(b'{"repair":{"window_radius":0}}')
            return validated

        with patch.object(pipeline, "load_config", side_effect=swap):
            run = run_pipeline(
                input_dir=self.fixture.input,
                mask_dir=self.fixture.masks,
                config_path=path,
                output_dir=self.root / "swapped-config",
                export=False,
            )
        self.assertEqual((run.exit_code, run.manifest["status"]), (7, "FAILED"))
        self.assertFalse(run.manifest["source"]["source_unchanged"])
        self.assertTrue(run.manifest["source"]["archive_matches"])
        self.assertEqual((run.output / "config.json").read_bytes(), original)
        self.assertEqual(
            run.manifest["source"]["snapshot_sha256"]["config.json"], sequence.digest(original)
        )
        self.assertEqual(run.manifest["config"], load_config(self.fixture.config).record())

    def test_input_mask_and_hint_evidence_is_bound_to_the_consumed_bytes(self) -> None:
        inp = self._input_copy("swap-input")
        masks = self._mask_copy("swap-masks")
        hint = self.root / "swap-hint.json"
        hint.write_bytes(self.fixture.hints["valid"].read_bytes())
        paths = {
            "input-manifest.json": inp / "video-manifest.json",
            "mask-manifest.json": masks / "mask-manifest.json",
            "motion-hints.json": hint,
        }
        original = {k: v.read_bytes() for k, v in paths.items()}

        def swap(*args, **kwargs):
            loaded = load_motion_hint(*args, **kwargs)
            for path in paths.values():
                path.write_bytes(b"{}")
            return loaded

        with patch.object(pipeline, "load_motion_hint", side_effect=swap):
            run = run_pipeline(
                input_dir=inp,
                mask_dir=masks,
                config_path=self.fixture.config,
                output_dir=self.root / "swapped-manifests",
                hint_path=hint,
                export=False,
            )
        self.assertEqual(run.exit_code, 7)
        source = run.manifest["source"]
        self.assertFalse(source["source_unchanged"])
        self.assertTrue(source["archive_matches"])
        for name, data in original.items():
            self.assertEqual((run.output / name).read_bytes(), data)
            self.assertEqual(source["snapshot_sha256"][name], sequence.digest(data))
        self.assertEqual(
            source["input_manifest_sha256"], source["snapshot_sha256"]["input-manifest.json"]
        )
        self.assertEqual(
            run.manifest["authorization"]["mask_manifest_sha256"],
            source["snapshot_sha256"]["mask-manifest.json"],
        )
        self.assertEqual(
            run.manifest["motion_hints"]["digest"], source["snapshot_sha256"]["motion-hints.json"]
        )

    def test_archive_mismatch_fails_even_if_sources_match(self) -> None:
        out = self.root / "archive-changed"

        def change(*args, **kwargs):
            (out / "config.json").write_bytes(b"{}")
            return repair_frames(*args, **kwargs)

        with patch.object(pipeline, "repair_frames", side_effect=change):
            run = self._run(out.name)
        self.assertEqual((run.exit_code, run.manifest["status"]), (7, "FAILED"))
        self.assertTrue(run.manifest["source"]["source_unchanged"])
        self.assertFalse(run.manifest["source"]["archive_matches"])

    def test_mask_file_digest_tamper_is_rejected(self) -> None:
        masks = self._mask_copy("masks-tampered-file")
        shutil.copyfile(masks / "defect" / "000007.png", masks / "defect" / "000008.png")
        output = self.root / "run-mask-tampered-file"
        with self.assertRaises(AuthorizationError):
            run_pipeline(
                input_dir=self.fixture.input,
                mask_dir=masks,
                config_path=self.fixture.config,
                output_dir=output,
                export=False,
            )
        self.assertFalse(output.exists())

    def test_mask_manifest_frame_mapping_is_rejected(self) -> None:
        masks = self._mask_copy("masks-mismatched-manifest")
        manifest = json.loads((masks / "mask-manifest.json").read_text(encoding="utf-8"))
        manifest["roles"]["defect"]["files"][8]["index"] = 7
        self._write_json(masks / "mask-manifest.json", manifest)
        output = self.root / "run-mask-mismatched-manifest"
        with self.assertRaises(AuthorizationError):
            run_pipeline(
                input_dir=self.fixture.input,
                mask_dir=masks,
                config_path=self.fixture.config,
                output_dir=output,
                export=False,
            )
        self.assertFalse(output.exists())

    def test_mask_role_digest_and_strict_index_before_authorization(self) -> None:
        masks = self._mask_copy("strict-records")
        for case in ("role", "boolean", "float", "pixel", "file"):
            with self.subTest(case=case):
                manifest = json.loads(json.dumps(self.mask_manifest))
                roles = manifest["roles"]
                record = roles["defect"]["files"][1]
                if case == "role":
                    roles["other"] = roles.pop("stable")
                elif case == "pixel":
                    record["pixel_sha256"] = "sha256:" + "0" * 64
                elif case == "file":
                    record["file"] = "000002.png"
                else:
                    record["index"] = True if case == "boolean" else 1.0
                self._write_json(masks / "mask-manifest.json", manifest)
                self._assert_masks_rejected(masks, case)

    def _assert_masks_rejected(self, masks: Path, case: str) -> None:
        output = self.root / f"blocked-{case}"
        with self.assertRaises(AuthorizationError):
            run_pipeline(
                input_dir=self.fixture.input,
                mask_dir=masks,
                config_path=self.fixture.config,
                output_dir=output,
                export=False,
            )
        self.assertFalse(output.exists())

    def test_constant_mask_reencoding_is_rejected(self) -> None:
        masks = self._mask_copy("changed-constant")
        path = masks / "photometric" / "000008.png"
        original = path.read_bytes()
        with Image.open(path) as image:
            pixels = image.copy()
        pixels.save(path, compress_level=0)
        self.assertNotEqual(original, path.read_bytes())
        self._assert_masks_rejected(masks, "constant")

    def test_ambiguous_or_unreadable_hint_uses_standalone(self) -> None:
        baseline = self._run("strict-baseline").manifest
        valid = self.fixture.hints["valid"].read_text(encoding="utf-8")
        for case in ("huge", "boolean", "duplicate", "integer-limit", "missing"):
            with self.subTest(case=case):
                payload = json.loads(valid)
                path = self.root / f"{case}-optional.json"
                if case == "huge":
                    payload["subjects"][0]["frames"][0]["confidence"] = 10**400
                    self._write_json(path, payload)
                elif case == "boolean":
                    payload["source"]["frame_ticks"][0] = False
                    self._write_json(path, payload)
                elif case == "duplicate":
                    path.write_text('{"camera_motion":[],' + valid[1:], encoding="utf-8")
                elif case == "integer-limit":
                    path.write_text('{"value":' + "1" * 5000 + "}", encoding="utf-8")
                result = self._run(f"strict-{case}", path).manifest
                self.assertTrue(result["motion_hints"]["status"].startswith("REJECTED_"))
                self.assertEqual(result["motion_hints"]["fallback"], "STANDALONE")
                self.assertEqual(result["authorization"], baseline["authorization"])
                self.assertEqual(self._output_hashes(result), self._output_hashes(baseline))

    def test_stale_hint_falls_back_to_standalone(self) -> None:
        standalone = self._run("stale-standalone")
        hint = self._hint_variant(
            "stale",
            lambda payload: payload["source"].update(frame_ticks=list(range(1, FRAME_COUNT + 1))),
        )
        result = self._run("stale-hint", hint)
        manifest = result.manifest
        self.assertEqual(manifest["motion_hints"]["status"], "REJECTED_MISMATCH")
        self.assertEqual(manifest["motion_hints"]["fallback"], "STANDALONE")
        self.assertEqual(self._output_hashes(manifest), self._output_hashes(standalone.manifest))

    def test_tampered_hint_json_is_rejected_and_falls_back(self) -> None:
        standalone = self._run("tampered-standalone")
        path = self.root / "hint-broken.json"
        path.write_text('{"profile": "svm-c-mock-motion-hints@0.1", ', encoding="utf-8")
        result = self._run("tampered-hint", path)
        manifest = result.manifest
        self.assertEqual(manifest["motion_hints"]["status"], "REJECTED_INTEGRITY")
        self.assertEqual(manifest["motion_hints"]["fallback"], "STANDALONE")
        self.assertEqual(self._output_hashes(manifest), self._output_hashes(standalone.manifest))

    def test_malformed_hint_types_are_rejected_without_crashing(self) -> None:
        cases = {
            "camera-list": lambda payload: payload.__setitem__("camera_motion", []),
            "lineage-list": lambda payload: payload.__setitem__("lineage", []),
        }
        for name, mutate in cases.items():
            with self.subTest(name=name):
                plan = self._load_hint(self._hint_variant(name, mutate))
                self.assertEqual(plan.status, HintStatus.REJECTED_INTEGRITY)
        standalone = self._run("malformed-standalone")
        hint = self._hint_variant(
            "camera-list-run", lambda payload: payload.__setitem__("camera_motion", [])
        )
        result = self._run("malformed-hint", hint)
        manifest = result.manifest
        self.assertEqual(manifest["motion_hints"]["status"], "REJECTED_INTEGRITY")
        self.assertEqual(manifest["motion_hints"]["fallback"], "STANDALONE")
        self.assertIn(manifest["status"], {"COMPLETE", "PARTIAL"})
        self.assertTrue((result.output / "run-manifest.json").is_file())
        self.assertEqual(self._output_hashes(manifest), self._output_hashes(standalone.manifest))

    def test_out_of_range_hint_evidence_is_rejected(self) -> None:
        def interval_past_end(payload: dict) -> None:
            payload["camera_motion"] = "STATIC"
            payload["global_alignment"] = [
                {
                    "source_index": FRAME_COUNT - 1,
                    "target_index": FRAME_COUNT,
                    "status": "SUPPORTED",
                    "confidence": 0.99,
                    "reference": "VIEW_SPACE",
                    "semantics": "GLOBAL_VIEW_TRANSLATION",
                    "translation": {"dx": 0, "dy": 0},
                }
            ]

        cases = {
            "confidence": lambda payload: payload["subjects"][0]["frames"][12].__setitem__(
                "confidence", 2.0
            ),
            "nan-confidence": lambda payload: payload["subjects"][0]["frames"][5].__setitem__(
                "confidence", float("nan")
            ),
            "bounds": lambda payload: payload["subjects"][0]["frames"][3].__setitem__(
                "bounds_xyxy", [250, 10, 300, 20]
            ),
            "alignment-past-end": interval_past_end,
        }
        for name, mutate in cases.items():
            with self.subTest(name=name):
                plan = self._load_hint(self._hint_variant(name, mutate))
                self.assertIn(
                    plan.status,
                    {HintStatus.REJECTED_INTEGRITY, HintStatus.REJECTED_MISMATCH},
                )
        standalone = self._run("range-standalone")
        hint = self._hint_variant(
            "confidence-run",
            lambda payload: payload["subjects"][0]["frames"][12].__setitem__("confidence", 2.0),
        )
        result = self._run("range-hint", hint)
        manifest = result.manifest
        self.assertEqual(manifest["motion_hints"]["status"], "REJECTED_INTEGRITY")
        self.assertEqual(manifest["motion_hints"]["fallback"], "STANDALONE")
        self.assertEqual(
            manifest["authorization"]["authorization_id"],
            standalone.manifest["authorization"]["authorization_id"],
        )
        self.assertEqual(self._output_hashes(manifest), self._output_hashes(standalone.manifest))

    def test_invalid_pts_and_duplicate_frame_mappings_are_rejected(self) -> None:
        def misaligned_ticks(manifest: dict) -> None:
            manifest["timebase_ticks_per_second"] = 24
            manifest["frame_ticks"] = [3 * index for index in range(FRAME_COUNT)]

        def duplicate_ticks(manifest: dict) -> None:
            manifest["frame_ticks"][3] = 2

        def zero_fps_denominator(manifest: dict) -> None:
            manifest["fps"] = {"numerator": 12, "denominator": 0}

        def duplicate_frame_index(manifest: dict) -> None:
            manifest["frames"][3]["index"] = 2

        cases = {
            "misaligned-ticks": misaligned_ticks,
            "duplicate-ticks": duplicate_ticks,
            "zero-fps-denominator": zero_fps_denominator,
            "duplicate-frame-index": duplicate_frame_index,
        }
        for name, mutate in cases.items():
            with self.subTest(name=name):
                input_dir = self._input_copy(f"input-{name}")
                manifest = json.loads(
                    (input_dir / "video-manifest.json").read_text(encoding="utf-8")
                )
                mutate(manifest)
                self._write_json(input_dir / "video-manifest.json", manifest)
                output = self.root / f"run-{name}"
                with self.assertRaises(RunError):
                    run_pipeline(
                        input_dir=input_dir,
                        mask_dir=self.fixture.masks,
                        config_path=self.fixture.config,
                        output_dir=output,
                        export=False,
                    )
                self.assertFalse(output.exists())

    def test_non_unit_tick_preview_uses_source_tick(self) -> None:
        input_dir = self._input_copy("input-24tps")
        manifest = json.loads((input_dir / "video-manifest.json").read_text(encoding="utf-8"))
        manifest["timebase_ticks_per_second"] = 24
        manifest["frame_ticks"] = [2 * index for index in range(FRAME_COUNT)]
        manifest.pop("bundle_digest", None)
        self._write_json(input_dir / "video-manifest.json", manifest)
        output = self.root / "run-24tps"
        if output.exists():
            shutil.rmtree(output)
        result = run_pipeline(
            input_dir=input_dir,
            mask_dir=self.fixture.masks,
            config_path=self.fixture.config,
            output_dir=output,
            export=False,
        )
        records = result.manifest["frames"]
        for index, record in enumerate(records):
            self.assertEqual(record["tick"], 2 * index)
            self.assertEqual(Fraction(record["presentation_pts"]), Fraction(index, 12))
        expected_index = max(
            range(FRAME_COUNT),
            key=lambda index: (records[index]["changed_pixels"], -index),
        )
        comparison = result.manifest["comparison"]
        self.assertEqual(comparison["frame_index"], expected_index)
        self.assertEqual(comparison["tick"], 2 * expected_index)
        for key in ("before", "after", "comparison"):
            self.assertTrue(comparison[key].endswith(f"tick-{2 * expected_index:04d}.png"))
            self.assertTrue((output / comparison[key]).is_file())
        export_manifest = json.loads(
            (output / "video-export-manifest.json").read_text(encoding="utf-8")
        )
        self.assertEqual(
            export_manifest["source"]["frame_ticks"],
            [2 * index for index in range(FRAME_COUNT)],
        )

    def test_authorization_rejects_write_outside_write_mask(self) -> None:
        config = load_config(self.fixture.config)
        authorization = authorize(self.region, config_digest=config.digest)
        frames, _ = sequence.load_sequence(
            self.fixture.input / "frames",
            width=WIDTH,
            height=HEIGHT,
            names=sequence.FRAME_NAMES[:FRAME_COUNT],
        )
        tampered = frames.copy()
        outside = ~authorization.write_mask(0)
        y, x = np.argwhere(outside)[0]
        tampered[0, int(y), int(x), 0] = (int(tampered[0, int(y), int(x), 0]) + 1) % 256
        violations = authorization.authorized_changes(frames, tampered)
        self.assertEqual(int(np.count_nonzero(violations)), 1)
        with self.assertRaises(AuthorizationError):
            authorization.assert_authorized(frames, tampered)

    def test_frame_status_and_write_occurrences_match_final_output(self) -> None:
        result = self._run("accounting")
        manifest = result.manifest
        before = _load_run_frames(result.output, "frames-original")
        after = _load_run_frames(result.output, "frames-repaired")
        changed = np.any(before != after, axis=-1)
        expected_occurrences = sum(
            int(np.count_nonzero(self.region.write_mask(index))) for index in range(FRAME_COUNT)
        )
        support = manifest["authorization"]["support"]
        self.assertEqual(support["write_pixel_occurrences"], expected_occurrences)
        self.assertEqual(
            support["photometric_pixels"], int(np.count_nonzero(self.region.photometric))
        )
        self.assertGreater(expected_occurrences, support["photometric_pixels"])
        adjusted: list[int] = []
        for index, record in enumerate(manifest["frames"]):
            frame_changed = int(np.count_nonzero(changed[index]))
            self.assertEqual(record["changed_pixels"], frame_changed)
            if frame_changed:
                self.assertNotEqual(record["status"], "UNCHANGED")
            else:
                self.assertEqual(record["status"], "UNCHANGED")
            photo = record["photometric"]
            written = int(np.count_nonzero(changed[index] & self.region.photometric))
            self.assertEqual(photo["written_changed_pixels"], written)
            self.assertGreaterEqual(photo["normalized_roi_changed_pixels"], written)
            if record["status"] == "ADJUSTED":
                adjusted.append(index)
        self.assertTrue(adjusted)
        first = manifest["frames"][0]["photometric"]
        self.assertEqual(
            first["normalized_roi_changed_pixels"], int(np.count_nonzero(self.region.roi))
        )
        self.assertEqual(
            first["written_changed_pixels"], int(np.count_nonzero(self.region.photometric))
        )

    @unittest.skipUnless(_media_tools_available(), "FFmpeg/PyAV media tools unavailable")
    def test_truncated_export_is_detected_by_full_decode(self) -> None:
        result = self._run("decode-guard", self.fixture.hints["valid"], export=True)
        data = (result.output / "after.mp4").read_bytes()
        truncated = self.root / "truncated-after.mp4"
        truncated.write_bytes(data[: max(1024, len(data) // 3)])
        expected = _load_run_frames(result.output, "frames-repaired")
        with self.assertRaises(Media7Error):
            _verify_video(truncated, expected, fps=12)

    def test_repeated_runs_are_byte_identical(self) -> None:
        first = self._run("repeat-first")
        second = self._run("repeat-second")
        self.assertGreater(len(_hash_tree(first.output)), 0)
        self.assertEqual(_hash_tree(first.output), _hash_tree(second.output))


if __name__ == "__main__":
    unittest.main()
