"""Independent tests for the isolated mask-geometry reference prototype.

Run from the repository root:

    .venv\\Scripts\\python.exe -m unittest discover -s prototype/mask_geometry/tests -v

These tests do not touch SVM Core, the Document Schema, public APIs, Entities,
Proposals, Revisions, Render Stack, or B/C interfaces.
"""

from __future__ import annotations

import copy
import importlib.util
import struct
import sys
import unittest
import zlib
from dataclasses import replace
from io import BytesIO
from pathlib import Path

PROTOTYPE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROTOTYPE_DIR))

import fixtures  # noqa: E402
import mask_geometry  # noqa: E402

PIL_AVAILABLE = importlib.util.find_spec("PIL") is not None

try:
    from shapely.geometry import Point, Polygon
except ImportError:  # pragma: no cover - geometry extra is optional
    Point = None
    Polygon = None


class MaskGeometryPositiveTests(unittest.TestCase):
    def test_positive_fixtures_emit_expected_geometry(self) -> None:
        positive = [case for case in fixtures.CASES if case.expected_error is None]
        self.assertGreaterEqual(len(positive), 4)
        for case in positive:
            with self.subTest(case=case.name):
                request, result = _run(case)
                self.assertEqual(result["geometry"]["kind"], "polygon_set")
                self.assertEqual(len(result["geometry"]["polygons"]), 1)
                self.assertEqual(result["geometry"]["polygons"][0]["holes"], [])
                self.assertEqual(
                    result["selection"]["pixel_area"], fixtures.selected_pixel_count(case)
                )
                width, height = fixtures.case_size(case)
                self.assertEqual(result["mask"]["width"], width)
                self.assertEqual(result["mask"]["height"], height)
                self.assertEqual(
                    result["coordinate_space"]["sample_convention"], "pixel-square-edges@0.1"
                )
                self.assertEqual(result["coordinate_space"]["transform"], None)
                self.assertTrue(result["digests"]["geometry_digest"].startswith("sha256:"))
                self.assertTrue(result["digests"]["result_digest"].startswith("sha256:"))
                verification = mask_geometry.verify_geometry_against_mask(request, result)
                self.assertTrue(verification["verified"])
                self.assertNoDocumentSemantics(result)

    def test_canonical_rings_are_golden(self) -> None:
        expected = {
            "single_rect": [
                [1.0, 1.0],
                [1.0, 4.0],
                [4.0, 4.0],
                [4.0, 1.0],
                [1.0, 1.0],
            ],
            "l_shape": [
                [1.0, 1.0],
                [1.0, 5.0],
                [4.0, 5.0],
                [4.0, 4.0],
                [3.0, 4.0],
                [3.0, 1.0],
                [1.0, 1.0],
            ],
            "minimal_2x2_block": [
                [1.0, 1.0],
                [1.0, 3.0],
                [3.0, 3.0],
                [3.0, 1.0],
                [1.0, 1.0],
            ],
        }
        for name, ring in expected.items():
            with self.subTest(case=name):
                _, result = _run(_case(name))
                self.assertEqual(result["geometry"]["polygons"][0]["exterior"], ring)

    def test_l_shape_is_not_its_aabb(self) -> None:
        case = _case("l_shape")
        _, result = _run(case)
        pixel_area = fixtures.case_pixel_count(case)
        bounds = result["selection"]["bounds"]
        aabb_area = (bounds[2] - bounds[0]) * (bounds[3] - bounds[1])
        self.assertEqual(result["checks"]["pixel_area"], pixel_area)
        self.assertEqual(result["checks"]["polygon_area"], pixel_area)
        self.assertGreater(aabb_area, pixel_area)
        self.assertEqual(result["checks"]["vertex_count"], 6)

    def test_multi_component_seed_selects_only_one_component(self) -> None:
        case = _case("two_components_seed_left")
        request, result = _run(case)
        self.assertEqual(result["selection"]["mode"], "explicit-seed")
        self.assertEqual(result["selection"]["component_seed"], [1, 1])
        self.assertEqual(result["selection"]["pixel_area"], 4)
        self.assertEqual(result["selection"]["component_count"], 2)
        verification = mask_geometry.verify_geometry_against_mask(request, result)
        self.assertTrue(verification["verified"])
        # The right-hand 2x2 block must not be part of the selected polygon.
        ring = result["geometry"]["polygons"][0]["exterior"]
        for x, y in ((5, 1), (6, 1), (5, 2), (6, 2)):
            self.assertFalse(mask_geometry._point_in_ring((x + 0.5, y + 0.5), ring))

    def test_expected_digests_accept_the_exact_values(self) -> None:
        case = _case("single_rect")
        request, first = _run(case)
        second_request = fixtures.make_request(
            case,
            expected_component_digest=first["selection"]["component_digest"],
            expected_mask_pixel_digest=first["mask"]["pixel_digest"],
        )
        second = mask_geometry.mask_to_geometry(second_request)
        self.assertEqual(second["digests"]["result_digest"], first["digests"]["result_digest"])

    def test_same_bytes_are_deterministic(self) -> None:
        case = _case("l_shape")
        first_request, first = _run(case)
        second_request = fixtures.make_request(case)
        second = mask_geometry.mask_to_geometry(second_request)
        self.assertEqual(first, second)
        self.assertEqual(first["digests"]["geometry_digest"], second["digests"]["geometry_digest"])
        self.assertEqual(first["digests"]["result_digest"], second["digests"]["result_digest"])
        self.assertEqual(first_request.mask_bytes, second_request.mask_bytes)

    @unittest.skipUnless(PIL_AVAILABLE, "Pillow is not installed")
    def test_pixel_geometry_is_independent_of_png_encoding(self) -> None:
        case = _case("single_rect")
        opencv_bytes = fixtures.encode_rows(case.rows)
        pillow_bytes = fixtures.encode_rows_pillow(case.rows)
        self.assertNotEqual(opencv_bytes, pillow_bytes)
        first = mask_geometry.mask_to_geometry(fixtures.make_request(case, content=opencv_bytes))
        second = mask_geometry.mask_to_geometry(fixtures.make_request(case, content=pillow_bytes))
        self.assertEqual(first["mask"]["pixel_digest"], second["mask"]["pixel_digest"])
        self.assertEqual(first["geometry"], second["geometry"])
        self.assertEqual(first["digests"]["geometry_digest"], second["digests"]["geometry_digest"])
        self.assertNotEqual(first["mask"]["artifact_id"], second["mask"]["artifact_id"])
        self.assertNotEqual(first["digests"]["result_digest"], second["digests"]["result_digest"])

    def test_component_digest_is_not_geometry_identity(self) -> None:
        case = _case("same_shape_two_positions")
        request = fixtures.make_request(case)
        first = mask_geometry.mask_to_geometry(request)
        second = mask_geometry.mask_to_geometry(replace(request, component_seed=(5, 5)))
        self.assertEqual(
            first["selection"]["component_digest"], second["selection"]["component_digest"]
        )
        self.assertNotEqual(first["selection"]["bounds"], second["selection"]["bounds"])
        self.assertNotEqual(first["geometry"], second["geometry"])
        self.assertNotEqual(
            first["digests"]["geometry_digest"], second["digests"]["geometry_digest"]
        )

    def test_verifier_rejects_a_replaced_geometry(self) -> None:
        case = _case("l_shape")
        request, result = _run(case)
        tampered = copy.deepcopy(result)
        bounds = result["selection"]["bounds"]
        tampered["geometry"] = {
            "kind": "polygon_set",
            "polygons": [
                {
                    "exterior": [
                        [bounds[0], bounds[1]],
                        [bounds[2], bounds[1]],
                        [bounds[2], bounds[3]],
                        [bounds[0], bounds[3]],
                        [bounds[0], bounds[1]],
                    ],
                    "holes": [],
                }
            ],
            "bounds": bounds,
        }
        with self.assertRaises(mask_geometry.MaskGeometryError) as caught:
            mask_geometry.verify_geometry_against_mask(request, tampered)
        self.assertEqual(caught.exception.code, "VERIFICATION_FAILED")

    def test_result_contains_no_document_or_animation_semantics(self) -> None:
        _, result = _run(_case("single_rect"))
        self.assertNoDocumentSemantics(result)
        for forbidden in (
            "entities",
            "operations",
            "output_bindings",
            "render_stack",
            "styles",
            "tracks",
            "keyframes",
            "temporal_identities",
            "proposals",
            "revisions",
        ):
            self.assertNotIn(forbidden, result)

    def assertNoDocumentSemantics(self, result: dict[str, object]) -> None:
        self.assertNotIn("document_id", result)
        self.assertNotIn("presentation", result)
        self.assertNotIn("animation", result)
        self.assertNotIn("entities", result)
        self.assertNotIn("operations", result)
        self.assertNotIn("output_bindings", result)
        self.assertNotIn("render_stack", result)
        self.assertNotIn("temporal_identities", result)


class MaskGeometryNegativeTests(unittest.TestCase):
    def test_negative_fixtures_fail_closed(self) -> None:
        negative = [case for case in fixtures.CASES if case.expected_error is not None]
        self.assertGreaterEqual(len(negative), 10)
        for case in negative:
            with self.subTest(case=case.name):
                request = fixtures.make_request(case)
                with self.assertRaises(mask_geometry.MaskGeometryError) as caught:
                    mask_geometry.mask_to_geometry(request)
                self.assertEqual(caught.exception.code, case.expected_error)

    def test_empty_frame_source_is_rejected(self) -> None:
        request = fixtures.make_request(_case("single_rect"))
        request = replace(
            request, frame_source=replace(request.frame_source, source_artifact_id="")
        )
        with self.assertRaises(mask_geometry.MaskGeometryError) as caught:
            mask_geometry.mask_to_geometry(request)
        self.assertEqual(caught.exception.code, "INVALID_REQUEST")

    def test_non_binary_mask_is_rejected(self) -> None:
        content = _encode_array([[0, 255, 128, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]])
        request = fixtures.make_request(_case("single_rect"), content=content)
        with self.assertRaises(mask_geometry.MaskGeometryError) as caught:
            mask_geometry.mask_to_geometry(request)
        self.assertEqual(caught.exception.code, "NON_BINARY_MASK")

    def test_invalid_polarity_is_rejected(self) -> None:
        request = fixtures.make_request(_case("single_rect"), polarity="automatic")
        with self.assertRaises(mask_geometry.MaskGeometryError) as caught:
            mask_geometry.mask_to_geometry(request)
        self.assertEqual(caught.exception.code, "INVALID_POLARITY")

    def test_invalid_threshold_is_rejected(self) -> None:
        request = fixtures.make_request(_case("single_rect"), threshold=256)
        with self.assertRaises(mask_geometry.MaskGeometryError) as caught:
            mask_geometry.mask_to_geometry(request)
        self.assertEqual(caught.exception.code, "INVALID_THRESHOLD")

    def test_invalid_mask_convention_is_rejected(self) -> None:
        request = fixtures.make_request(_case("single_rect"))
        request = replace(request, mask_convention="binary-0-foreground@0.1")
        with self.assertRaises(mask_geometry.MaskGeometryError) as caught:
            mask_geometry.mask_to_geometry(request)
        self.assertEqual(caught.exception.code, "UNSUPPORTED_MASK_CONVENTION")

    def test_non_png_media_type_is_rejected(self) -> None:
        request = fixtures.make_request(_case("single_rect"))
        request = replace(request, mask_media_type="image/png+mask")
        with self.assertRaises(mask_geometry.MaskGeometryError) as caught:
            mask_geometry.mask_to_geometry(request)
        self.assertEqual(caught.exception.code, "UNSUPPORTED_MEDIA_TYPE")

    def test_invalid_png_signature_is_rejected(self) -> None:
        content = b"this is not a png"
        request = fixtures.make_request(_case("single_rect"), content=content)
        with self.assertRaises(mask_geometry.MaskGeometryError) as caught:
            mask_geometry.mask_to_geometry(request)
        self.assertEqual(caught.exception.code, "INVALID_PNG")

    def test_zero_dimensions_are_rejected(self) -> None:
        content = _png_ihdr(0, 0)
        request = fixtures.make_request(_case("single_rect"), content=content)
        with self.assertRaises(mask_geometry.MaskGeometryError) as caught:
            mask_geometry.mask_to_geometry(request)
        self.assertEqual(caught.exception.code, "INVALID_DIMENSIONS")

    def test_oversized_dimensions_are_rejected_before_decode(self) -> None:
        content = _png_ihdr(5000, 5000)
        request = fixtures.make_request(_case("single_rect"), content=content)
        with self.assertRaises(mask_geometry.MaskGeometryError) as caught:
            mask_geometry.mask_to_geometry(request)
        self.assertEqual(caught.exception.code, "MASK_TOO_LARGE")

    def test_rgb_and_rgba_masks_are_rejected(self) -> None:
        cv2, np = mask_geometry._opencv()
        for channels in (3, 4):
            with self.subTest(channels=channels):
                image = np.zeros((4, 4, channels), dtype=np.uint8)
                success, encoded = cv2.imencode(".png", image)
                self.assertTrue(success)
                request = fixtures.make_request(_case("single_rect"), content=encoded.tobytes())
                with self.assertRaises(mask_geometry.MaskGeometryError) as caught:
                    mask_geometry.mask_to_geometry(request)
                self.assertEqual(caught.exception.code, "UNSUPPORTED_PNG_FORMAT")

    @unittest.skipUnless(PIL_AVAILABLE, "Pillow is not installed")
    def test_grayscale_transparency_is_rejected(self) -> None:
        from PIL import Image

        output = BytesIO()
        Image.new("L", (4, 4), 0).save(output, format="PNG", transparency=0)
        content = output.getvalue()
        request = fixtures.make_request(_case("single_rect"), content=content)
        with self.assertRaises(mask_geometry.MaskGeometryError) as caught:
            mask_geometry.mask_to_geometry(request)
        self.assertEqual(caught.exception.code, "UNSUPPORTED_PNG_FORMAT")

    def test_dimension_mismatch_is_rejected(self) -> None:
        request = fixtures.make_request(_case("single_rect"), expected_dimensions=(7, 6))
        with self.assertRaises(mask_geometry.MaskGeometryError) as caught:
            mask_geometry.mask_to_geometry(request)
        self.assertEqual(caught.exception.code, "DIMENSION_MISMATCH")

    def test_mask_artifact_id_mismatch_is_rejected(self) -> None:
        request = fixtures.make_request(
            _case("single_rect"), mask_artifact_id="artifact:" + "0" * 64
        )
        with self.assertRaises(mask_geometry.MaskGeometryError) as caught:
            mask_geometry.mask_to_geometry(request)
        self.assertEqual(caught.exception.code, "MASK_ARTIFACT_ID_MISMATCH")

    def test_component_digest_mismatch_is_rejected(self) -> None:
        request = fixtures.make_request(
            _case("single_rect"), expected_component_digest="sha256:" + "0" * 64
        )
        with self.assertRaises(mask_geometry.MaskGeometryError) as caught:
            mask_geometry.mask_to_geometry(request)
        self.assertEqual(caught.exception.code, "COMPONENT_DIGEST_MISMATCH")

    def test_mask_pixel_digest_mismatch_is_rejected(self) -> None:
        request = fixtures.make_request(
            _case("single_rect"), expected_mask_pixel_digest="sha256:" + "0" * 64
        )
        with self.assertRaises(mask_geometry.MaskGeometryError) as caught:
            mask_geometry.mask_to_geometry(request)
        self.assertEqual(caught.exception.code, "MASK_PIXEL_DIGEST_MISMATCH")


class MaskGeometryContractComparisonTests(unittest.TestCase):
    def test_component_digest_matches_existing_component_analysis(self) -> None:
        from svm.adapters.opencv_analysis import OpenCVAnalysisOptions, analyze_png
        from svm.artifacts import ArtifactKind, ArtifactStore

        case = _case("l_shape")
        content = fixtures.encode_rows(case.rows)
        snapshot = ArtifactStore().import_bytes(
            content, media_type="image/png", kind=ArtifactKind.REFERENCE
        )
        _, _, candidates, _, _ = analyze_png(
            snapshot,
            OpenCVAnalysisOptions(threshold=128, foreground="light", connectivity=8),
        )
        self.assertEqual(len(candidates), 1)
        candidate = candidates[0]
        _, result = _run(case)
        self.assertEqual(candidate["bounds"], result["selection"]["bounds"])
        self.assertEqual(candidate["pixel_area"], result["selection"]["pixel_area"])
        self.assertEqual(candidate["component_digest"], result["selection"]["component_digest"])


@unittest.skipUnless(Polygon is not None, "shapely is not installed")
class MaskGeometryShapelyComparisonTests(unittest.TestCase):
    def test_polygon_matches_selected_and_background_pixel_centers(self) -> None:
        for name in ("single_rect", "l_shape"):
            with self.subTest(case=name):
                case = _case(name)
                _, result = _run(case)
                polygon = Polygon(result["geometry"]["polygons"][0]["exterior"])
                self.assertTrue(polygon.is_valid)
                self.assertAlmostEqual(polygon.area, fixtures.case_pixel_count(case))
                for y, row in enumerate(case.rows):
                    for x, character in enumerate(row):
                        point = Point(x + 0.5, y + 0.5)
                        if character == "1":
                            self.assertTrue(polygon.covers(point))
                        else:
                            self.assertFalse(polygon.covers(point))


def _run(case: fixtures.MaskCase) -> tuple[mask_geometry.MaskGeometryRequest, dict[str, object]]:
    request = fixtures.make_request(case)
    return request, mask_geometry.mask_to_geometry(request)


def _case(name: str) -> fixtures.MaskCase:
    for case in fixtures.CASES:
        if case.name == name:
            return case
    raise AssertionError(f"Unknown fixture {name}")


def _encode_array(rows: list[list[int]]) -> bytes:
    cv2, np = mask_geometry._opencv()
    image = np.array(rows, dtype=np.uint8)
    success, encoded = cv2.imencode(".png", image)
    if not success:
        raise AssertionError("OpenCV failed to encode test image")
    return encoded.tobytes()


def _png_ihdr(width: int, height: int, *, bit_depth: int = 8, color_type: int = 0) -> bytes:
    ihdr = struct.pack(">IIBBBBB", width, height, bit_depth, color_type, 0, 0, 0)
    chunk = (
        struct.pack(">I", len(ihdr))
        + b"IHDR"
        + ihdr
        + struct.pack(">I", zlib.crc32(b"IHDR" + ihdr) & 0xFFFFFFFF)
    )
    return mask_geometry.PNG_SIGNATURE + chunk


if __name__ == "__main__":
    unittest.main()
