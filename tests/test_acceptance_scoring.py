from __future__ import annotations

import json
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

from tools.acceptance import pngio, scorers, status
from tools.acceptance.util import EvidenceLevelError, sha256_bytes

try:
    import numpy as np
except ImportError:  # pragma: no cover - optional environment
    np = None


def _write_rgb(path: Path, array) -> None:
    height, width, _ = array.shape
    pngio.write_png(path, width, height, 2, array.astype(np.uint8).tobytes())


def _write_mask(path: Path, array) -> None:
    height, width = array.shape
    pngio.write_png(path, width, height, 0, (array.astype(np.uint8) * 255).tobytes())


class StatusPolicyTest(unittest.TestCase):
    def test_e3_bounded_check_only_reports_measurement(self) -> None:
        check = status.bounded_check("X", 0.0, ">=", 999.0, level="E3")
        self.assertEqual(check["status"], "MEASURED")
        self.assertFalse(check["adjudicated"])

    def test_e2_exact_check_is_rejected(self) -> None:
        with self.assertRaises(EvidenceLevelError):
            status.exact_check("X", 1, 1, level="E2")

    def test_approved_measurement_is_rejected(self) -> None:
        with self.assertRaises(EvidenceLevelError):
            status.measurement("X", 1.0, level="E0")

    def test_required_not_run_blocks_but_optional_not_run_does_not(self) -> None:
        passing = status.exact_check("A", 0, 0)
        required = status.not_run("B", "missing", required=True)
        optional = status.not_run("C", "not requested", required=False)
        self.assertEqual(status.case_status([passing, required]), "BLOCKED")
        self.assertEqual(status.case_status([passing, optional]), "PASS")


@unittest.skipUnless(np is not None, "numpy is required for C scoring tests")
class AcceptanceCScoringTest(unittest.TestCase):
    def _fixture_tree(
        self,
        root: Path,
        *,
        defect_after: int = 100,
        unauthorized_change: bool = False,
    ) -> tuple[dict, Path, Path, Path]:
        case_id = "C-T-01"
        width = height = 4
        frame_count = 3
        clean = np.full((frame_count, height, width, 3), 100, dtype=np.uint8)
        original = clean.copy()
        original[:, 1, 1, :] = 110
        original[:, 2, 1, :] = 120
        for index, offset in enumerate((0, 5, -5)):
            original[index, 1, 2, :] = 100 + offset
        for index, offset in enumerate((0, 10, -10)):
            original[index, 2, 2, :] = 100 + offset
        repaired = clean.copy()
        repaired[:, 1, 1, :] = defect_after
        if unauthorized_change:
            repaired[0, 0, 0, :] = 101

        input_case = root / "inputs" / case_id
        truth_case = root / "truth" / case_id
        product_case = root / "run" / "products" / case_id
        (input_case / "input").mkdir(parents=True)
        for role in ("roi", "stable", "ghost", "defect"):
            (input_case / "mask" / role).mkdir(parents=True)
        (truth_case / "clean").mkdir(parents=True)
        (truth_case / "interior").mkdir(parents=True)
        (product_case / "frames-repaired").mkdir(parents=True)
        (product_case / "result.json").write_text(
            json.dumps(
                {
                    "outcome": "ACCEPTED",
                    "media_status": "not_requested",
                    "media": {"status": "not_requested"},
                }
            ),
            encoding="utf-8",
        )

        roi = np.zeros((height, width), dtype=bool)
        roi[1:3, 1:3] = True
        stable = np.zeros((height, width), dtype=bool)
        stable[0, 0] = True
        ghost = np.zeros((height, width), dtype=bool)
        ghost[2, 1] = True
        defect = np.zeros((height, width), dtype=bool)
        defect[1, 1] = True
        interior = np.zeros((height, width), dtype=bool)
        interior[1, 2] = True
        masks = {"roi": roi, "stable": stable, "ghost": ghost, "defect": defect}

        names = [f"{index:06d}.png" for index in range(frame_count)]
        timeline = []
        for index, name in enumerate(names):
            _write_rgb(input_case / "input" / name, original[index])
            _write_rgb(truth_case / "clean" / name, clean[index])
            _write_mask(truth_case / "interior" / name, interior)
            for role, mask in masks.items():
                _write_mask(input_case / "mask" / role / name, mask)
            repaired_path = product_case / "frames-repaired" / name
            _write_rgb(repaired_path, repaired[index])
            fraction = Fraction(index, 12)
            timeline.append(
                {
                    "index": index,
                    "tick": index,
                    "pts": f"{fraction.numerator}/{fraction.denominator}",
                    "file": name,
                    "file_sha256": sha256_bytes(repaired_path.read_bytes()),
                    "pixel_sha256": sha256_bytes(repaired[index].tobytes()),
                }
            )
        fixture = {
            "regions": {"appearance_xyxy": [2, 2, 3, 3]},
            "defect": {"frames_zero_based": [0]},
            "flicker": {"additive_rgb_offset_by_frame": [0, 10, -10]},
            "ghost": {"enabled": True},
        }
        (truth_case / "fixture.json").write_text(
            json.dumps(fixture, sort_keys=True), encoding="utf-8"
        )
        timeline_path = product_case / "output-timeline.json"
        timeline_path.write_text(
            json.dumps(
                {
                    "timebase": {"ticks_per_second": 12},
                    "fps": {"numerator": 12, "denominator": 1},
                    "width": width,
                    "height": height,
                    "frame_count": frame_count,
                    "frames": timeline,
                },
                sort_keys=True,
            ),
            encoding="utf-8",
        )
        case = {
            "case_id": case_id,
            "config": {
                "width": width,
                "height": height,
                "frame_count": frame_count,
                "fps": {"numerator": 12, "denominator": 1},
                "media_required": False,
            },
            "inputs": [
                {
                    "role": role,
                    "path": f"inputs/{case_id}/{folder}/{name}",
                }
                for name in names
                for role, folder in (
                    ("input-frame", "input"),
                    ("mask-roi", "mask/roi"),
                    ("mask-stable", "mask/stable"),
                    ("mask-ghost", "mask/ghost"),
                    ("mask-defect", "mask/defect"),
                )
            ],
        }
        return case, truth_case, product_case, root

    def test_c_metrics_are_measured_and_authorization_is_exact(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            case, truth, product, input_root = self._fixture_tree(root)
            checks = scorers._score_c(case, truth, product, input_root, ffmpeg=None, ffprobe=None)
            by_id = {check["id"]: check for check in checks}
            self.assertEqual(by_id["C-Q1"]["status"], "PASS")
            self.assertEqual(by_id["C-X11"]["status"], "PASS")
            self.assertEqual(by_id["C-X4"]["status"], "NOT_RUN")
            for metric in ("C-M1", "C-M2", "C-M3", "C-M4"):
                self.assertEqual(by_id[metric]["status"], "MEASURED", metric)
            self.assertAlmostEqual(by_id["C-M1"]["actual"], 1.0)
            self.assertAlmostEqual(by_id["C-M2"]["actual"], 1.0)
            self.assertAlmostEqual(by_id["C-M3"]["actual"], 1.0)
            self.assertAlmostEqual(by_id["C-M4"]["actual"], 1.0)
            self.assertEqual(status.case_status(checks), "MEASURED")

    def test_sub_threshold_improvement_is_not_adjudicated(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            case, truth, product, input_root = self._fixture_tree(root, defect_after=109)
            checks = scorers._score_c(case, truth, product, input_root, ffmpeg=None, ffprobe=None)
            by_id = {check["id"]: check for check in checks}
            self.assertEqual(by_id["C-M1"]["status"], "MEASURED")
            self.assertGreater(by_id["C-M1"]["actual"], 0.0)
            self.assertLess(by_id["C-M1"]["actual"], 0.3)

    def test_unauthorized_pixel_change_fails(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            case, truth, product, input_root = self._fixture_tree(root, unauthorized_change=True)
            checks = scorers._score_c(case, truth, product, input_root, ffmpeg=None, ffprobe=None)
            by_id = {check["id"]: check for check in checks}
            self.assertEqual(by_id["C-Q1"]["status"], "FAIL")
            self.assertEqual(status.case_status(checks), "FAIL")


if __name__ == "__main__":
    unittest.main()
