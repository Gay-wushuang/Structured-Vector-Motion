"""A-014 geometry completeness, selector, fallback and scaling tests."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from typing import Any

PROTOTYPE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROTOTYPE_DIR))

import experiments_a011 as exp11  # noqa: E402
import experiments_a014 as exp14  # noqa: E402
import mask_geometry as mg  # noqa: E402


class A014Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.metrics = exp14.run_all()
        cls.fixtures = cls.metrics["fixtures"]

    def test_solid_and_l_shape_choose_pixel_edge(self) -> None:
        for name in ("solid-16", "l-shape"):
            with self.subTest(name=name):
                result = self.fixtures[name]
                self.assertEqual(result["decision"], "PIXEL_EDGE")
                checks = result["candidates"]["pixel_edge"]["checks"]
                self.assertTrue(checks["ok"], checks["failures"])
                self.assertTrue(checks["area_matches"])
                self.assertTrue(checks["bounds_match"])
                self.assertEqual(checks["missed_foreground_centers"], 0)
                self.assertEqual(checks["spurious_background_centers"], 0)

    def test_diagonal_contact_is_rejected_by_both_producers(self) -> None:
        result = self.fixtures["diagonal-contact"]
        self.assertEqual(result["decision"], "REJECT")
        self.assertIn("DIAGONAL_TOUCH", result["warnings"])
        reasons = {item["producer"]: item["code"] for item in result["reasons"]}
        self.assertEqual(reasons["pixel_edge"], "NON_MANIFOLD_BOUNDARY")
        self.assertEqual(reasons["native"], "NATIVE_INCOMPLETE")
        self.assertIn(
            "NATIVE_SELF_TOUCHING_RING",
            result["candidates"]["native"]["checks"]["failures"],
        )

    def test_complex_holes_keep_topology_with_pixel_edge(self) -> None:
        result = self.fixtures["complex-holes-41"]
        self.assertEqual(result["decision"], "PIXEL_EDGE")
        pixel = result["candidates"]["pixel_edge"]
        self.assertTrue(pixel["checks"]["ok"], pixel["checks"]["failures"])
        self.assertEqual(pixel["checks"]["area_error"], 0.0)
        self.assertEqual(pixel["meta"]["polygon_count"], 4)
        self.assertEqual(pixel["meta"]["hole_counts"], [3, 1, 1, 0])
        native = result["candidates"]["native"]
        self.assertEqual(native["status"], "REJECTED")
        self.assertIn("NATIVE_HOLE_INCONSISTENT", native["checks"]["failures"])
        self.assertLess(native["checks"]["area_error_vs_foreground"], -0.2)

    def test_thin_line_falls_back_to_pixel_edge(self) -> None:
        result = self.fixtures["thin-line-1x6"]
        self.assertEqual(result["decision"], "PIXEL_EDGE")
        native = result["candidates"]["native"]
        self.assertEqual(native["status"], "REJECTED")
        self.assertEqual(native["code"], "NATIVE_DEGENERATE_CONTOUR")
        pixel = result["candidates"]["pixel_edge"]
        self.assertEqual(pixel["meta"]["polygon_count"], 1)
        self.assertEqual(pixel["checks"]["polygon_area"], 6.0)
        self.assertEqual(pixel["checks"]["vertex_count"], 4)

    def test_one_pixel_noise_keeps_both_components(self) -> None:
        result = self.fixtures["one-pixel-noise"]
        self.assertEqual(result["decision"], "PIXEL_EDGE")
        self.assertIn("SINGLE_PIXEL_COMPONENTS", result["warnings"])
        pixel = result["candidates"]["pixel_edge"]
        self.assertEqual(pixel["meta"]["polygon_count"], 2)
        self.assertEqual(pixel["meta"]["component_count"], 2)
        self.assertEqual(pixel["checks"]["area_error"], 0.0)
        native = result["candidates"]["native"]
        self.assertEqual(native["status"], "REJECTED")
        self.assertIn("NATIVE_SKIPPED_CONTOURS", native["checks"]["failures"])
        self.assertIn("NATIVE_COVERAGE_INCOMPLETE", native["checks"]["failures"])

    def test_high_noise_is_rejected(self) -> None:
        result = self.fixtures["high-noise-256"]
        self.assertEqual(result["decision"], "REJECT")
        reasons = {item["producer"]: item["code"] for item in result["reasons"]}
        self.assertEqual(reasons["pixel_edge"], "NON_MANIFOLD_BOUNDARY")
        self.assertEqual(reasons["native"], "NATIVE_INCOMPLETE")
        native_failures = result["candidates"]["native"]["checks"]["failures"]
        self.assertIn("NATIVE_SKIPPED_CONTOURS", native_failures)
        self.assertIn("NATIVE_COVERAGE_INCOMPLETE", native_failures)
        self.assertIn("NATIVE_AREA_CONVENTION", native_failures)

    def test_policy_rejects_border_empty_and_full(self) -> None:
        expected = {
            "border-touching": "BORDER_TOUCHING_COMPONENT",
            "empty": "EMPTY_MASK",
            "full-foreground": "FULL_FOREGROUND_MASK",
        }
        for name, code in expected.items():
            with self.subTest(name=name):
                result = self.fixtures[name]
                self.assertEqual(result["decision"], "REJECT")
                self.assertEqual(result["reasons"], [{"producer": "policy", "code": code}])

    def test_single_pixel_is_representable_but_flagged_degenerate(self) -> None:
        result = self.fixtures["single-pixel"]
        self.assertEqual(result["decision"], "PIXEL_EDGE")
        self.assertIn("DEGENERATE_COMPONENTS", result["warnings"])
        self.assertEqual(result["candidates"]["pixel_edge"]["meta"]["polygon_count"], 1)

    def test_native_is_selected_only_as_a_complete_fallback(self) -> None:
        mask = exp11.solid_square(512)
        result = exp14.select_geometry(mask)
        self.assertEqual(result["decision"], "NATIVE")
        self.assertEqual(
            result["candidates"]["pixel_edge"]["status"],
            "SKIPPED",
        )
        self.assertEqual(
            result["candidates"]["pixel_edge"]["code"],
            "PIXEL_EDGE_RESOURCE_LIMIT",
        )
        native = result["candidates"]["native"]
        self.assertTrue(native["checks"]["ok"], native["checks"]["failures"])
        self.assertLess(abs(native["checks"]["area_error_vs_foreground"]), 0.01)

    def test_profiles_do_not_silently_cross_their_boundary(self) -> None:
        mask = exp11.solid_square(512)
        exact = exp14.select_geometry(mask, profile="exact")
        self.assertEqual(exact["decision"], "REJECT")
        self.assertEqual(exact["reasons"][0]["code"], "PIXEL_EDGE_RESOURCE_LIMIT")
        diagonal = exp14.fixture_matrix()["diagonal-contact"]
        native_only = exp14.select_geometry(diagonal, profile="native-evidence")
        self.assertEqual(native_only["decision"], "REJECT")
        self.assertNotIn("pixel_edge", native_only["candidates"])

    def test_cross_resolution_time_and_memory(self) -> None:
        rows = {row["size"]: row for row in self.metrics["cross_resolution"]}
        self.assertEqual(set(rows), {128, 256, 512, 1024})
        for size in (128, 256, 512):
            row = rows[size]
            with self.subTest(size=size):
                self.assertEqual(row["pixel_edge"]["area_error"], 0.0)
                self.assertLess(row["native"]["area_error"], 0.0)
                self.assertLess(row["native"]["seconds"], row["pixel_edge"]["seconds"])
                self.assertGreater(row["native"]["tracemalloc_peak"], 0)
                self.assertGreater(row["pixel_edge"]["tracemalloc_peak"], 0)
                self.assertGreaterEqual(row["native"]["peak_rss"], row["native"]["baseline_rss"])
                self.assertGreaterEqual(
                    row["pixel_edge"]["peak_rss"], row["pixel_edge"]["baseline_rss"]
                )
        self.assertNotIn("pixel_edge", rows[1024])

    def test_invalid_masks_are_explicitly_rejected(self) -> None:
        _, np = mg._opencv()
        with self.assertRaises(exp14.A014Error):
            exp14.select_geometry(np.array([[0, 1], [1, 0]], dtype=np.uint8))
        with self.assertRaises(exp14.A014Error):
            exp14.select_geometry(np.zeros((8, 8), dtype=np.float32))
        empty = exp14.select_geometry(np.zeros((8, 8), dtype=np.uint8))
        self.assertEqual(empty["decision"], "REJECT")
        self.assertEqual(empty["reasons"][0]["code"], "EMPTY_MASK")

    def test_selection_is_deterministic(self) -> None:
        mask = exp11.solid_square(16)
        first = exp14.select_geometry(mask)
        second = exp14.select_geometry(mask)
        self.assertEqual(first["decision"], second["decision"])
        self.assertEqual(
            first["selected"]["geometry_digest"],
            second["selected"]["geometry_digest"],
        )

    def test_result_has_no_document_semantics(self) -> None:
        result: dict[str, Any] = self.fixtures["solid-16"]
        for key in ("document", "entities", "tracks", "render_stack", "revision"):
            self.assertNotIn(key, result)


if __name__ == "__main__":
    unittest.main()
