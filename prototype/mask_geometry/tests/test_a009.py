"""Executable A-009 experiments; no accepted Document or persistent store."""

import copy
import sys
import unittest
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import experiments_a009 as exp  # noqa: E402
import fixtures  # noqa: E402
import mask_geometry as mg  # noqa: E402

CASES = {case.name: case for case in fixtures.CASES}


def request(rows):
    return fixtures.make_request(fixtures.MaskCase("experiment", tuple(rows)))


class ExperimentTests(unittest.TestCase):
    def rejects(self, code, func, *args):
        with self.assertRaises(mg.MaskGeometryError) as caught:
            func(*args)
        self.assertEqual(caught.exception.code, code)

    def test_partition_and_explicit_selection(self):
        case = CASES["two_components_no_seed"]
        req = fixtures.make_request(case)
        supports = exp.candidate_supports(req)
        left = frozenset((x, y) for y in (1, 2) for x in (1, 2))
        right = frozenset((x, y) for y in (1, 2) for x in (5, 6))
        self.assertEqual(supports, [left, right])
        self.rejects("MULTIPLE_COMPONENTS", mg.mask_to_geometry, req)
        for pixels in supports:
            seed = min(pixels)
            selected = mg.mask_to_geometry(replace(req, component_seed=seed))
            self.assertEqual(selected["selection"]["bounds"], [*seed, seed[0] + 2, seed[1] + 2])
            self.assertEqual(selected["checks"]["polygon_area"], len(pixels))
        # One foreground bridge merges both visible lobes into one candidate.
        bridged = request(("00000000", "01111110", "01100110", "00000000"))
        self.assertEqual(len(exp.candidate_supports(bridged)), 1)

    def test_topology_preview_and_conversion_limits(self):
        for name, area, hole_counts in (
            ("hole_ring", 16, [1]),
            ("nested_island_outer", 28, [1, 0]),
            ("two_components_no_seed", 8, [0, 0]),
        ):
            with self.subTest(name=name):
                case = CASES[name]
                req = fixtures.make_request(case)
                self.rejects(case.expected_error, mg.mask_to_geometry, req)
                polygons = exp.topology_preview(req)["polygons"]
                self.assertEqual([len(p["holes"]) for p in polygons], hole_counts)
                self.assertEqual(
                    sum(
                        mg._ring_area(p["exterior"]) - sum(mg._ring_area(h) for h in p["holes"])
                        for p in polygons
                    ),
                    area,
                )
                for y, row in enumerate(case.rows):
                    for x, sample in enumerate(row):
                        pt = x + 0.5, y + 0.5
                        count = sum(
                            mg._point_in_ring(pt, p["exterior"])
                            and not any(mg._point_in_ring(pt, h) for h in p["holes"])
                            for p in polygons
                        )
                        self.assertEqual(count, int(sample))
        inner = fixtures.make_request(CASES["nested_island_inner"])
        self.rejects("NESTED_COMPONENT", mg.mask_to_geometry, inner)
        diagonal = fixtures.make_request(CASES["diagonal_touch"])
        self.assertEqual(len(exp.candidate_supports(diagonal)), 1)
        self.rejects("NON_MANIFOLD_BOUNDARY", exp.topology_preview, diagonal)

    def test_clipping_and_unobservable_completeness(self):
        rows = CASES["single_rect"].rows
        for crop in (rows[1:], rows[:4], tuple(r[1:] for r in rows), tuple(r[:4] for r in rows)):
            self.rejects("BORDER_TOUCHING_COMPONENT", mg.mask_to_geometry, request(crop))
        # Cut through the foreground itself, removing one of three columns.
        clipped = tuple(row[2:] for row in rows)
        self.assertEqual(sum(row.count("1") for row in clipped), 6)
        self.rejects("BORDER_TOUCHING_COMPONENT", mg.mask_to_geometry, request(clipped))
        # Simulate a foreground column lost to an occluder inside the frame.
        visible = tuple(r[:3] + "0" + r[4:] for r in rows)
        result = mg.mask_to_geometry(request(visible))
        self.assertEqual(result["checks"]["polygon_area"], 6)
        self.assertEqual(mg.mask_to_geometry(request(rows))["checks"]["polygon_area"], 9)

    def test_nonbinary_inputs_never_silently_thresholded(self):
        cv2, np = mg._opencv()
        for name, samples in (
            ("nonbinary-label", [1, 1, 1, 1]),
            ("soft", [25, 100, 155, 230]),
            ("antialiased-edge", [64, 255, 255, 64]),
        ):
            with self.subTest(name=name):
                image = np.zeros((6, 6), dtype=np.uint8)
                image[1:5, 1:5] = samples
                ok, png = cv2.imencode(".png", image)
                self.assertTrue(ok)
                req = fixtures.make_request(CASES["single_rect"], content=png.tobytes())
                self.rejects("NON_BINARY_MASK", exp.candidate_supports, req)
                self.rejects("NON_BINARY_MASK", mg.mask_to_geometry, req)

    def test_digest_scope(self):
        req = fixtures.make_request(CASES["two_components_seed_left"])
        first = mg.mask_to_geometry(req)

        def compare(other, same_pixel, same_geometry_digest, same_result):
            result = mg.mask_to_geometry(other)
            self.assertEqual(result["geometry"], first["geometry"])
            self.assertEqual(
                result["mask"]["pixel_digest"] == first["mask"]["pixel_digest"], same_pixel
            )
            for key, same in (
                ("geometry_digest", same_geometry_digest),
                ("result_digest", same_result),
            ):
                self.assertEqual(first["digests"][key] == result["digests"][key], same)

        compare(req, True, True, True)
        compare(replace(req, component_seed=(2, 2)), True, True, False)
        changed = request(("00000000", "01100110", "01100100", "00000000", "00000000"))
        compare(replace(changed, component_seed=(1, 1)), False, False, False)


class FrameReplayTests(unittest.TestCase):
    def setUp(self):
        case = CASES["two_components_seed_left"]
        cv2, np = mg._opencv()
        gray = np.array([[220 if c == "1" else 40 for c in row] for row in case.rows], np.uint8)
        ok, png = cv2.imencode(".png", gray)
        self.assertTrue(ok)
        self.source = png.tobytes()
        source, mask, analysis = exp.replay_analysis(self.source, 128, "light")
        frame = mg.FrameSource(source.artifact_id, "fixture:occurrence:7", 14, 7)
        self.record = exp.FrameRecord(frame, analysis.artifact_id)
        self.analysis = analysis.content
        self.req = replace(
            fixtures.make_request(case, content=mask.content),
            frame_source=frame,
            analysis_artifact_id=analysis.artifact_id,
        )
        self.result = mg.mask_to_geometry(self.req)

    def verify(self, **changes):
        args = dict(
            record=self.record,
            source_png=self.source,
            analysis_bytes=self.analysis,
            request=self.req,
            claimed_result=self.result,
        )
        exp.verify_replay(**(args | changes))

    def test_same_source_two_manifest_occurrences(self):
        self.verify()
        frame = replace(
            self.record.frame, occurrence_id="fixture:occurrence:8", tick=16, frame_index=8
        )
        req = replace(self.req, frame_source=frame)
        result = mg.mask_to_geometry(req)
        self.verify(record=replace(self.record, frame=frame), request=req, claimed_result=result)
        self.assertEqual(
            result["digests"]["geometry_digest"], self.result["digests"]["geometry_digest"]
        )
        self.assertNotEqual(
            result["digests"]["result_digest"], self.result["digests"]["result_digest"]
        )

    def test_misbound_evidence_rejected(self):
        other_png = fixtures.encode_rows(CASES["single_rect"].rows)
        for field, value in (
            ("tick", 0),
            ("frame_index", 0),
            ("occurrence_id", "other"),
            ("source_artifact_id", fixtures.artifact_id(other_png)),
        ):
            with (
                self.subTest(field=field),
                self.assertRaisesRegex(mg.MaskGeometryError, "FRAME_RECORD_MISMATCH"),
            ):
                self.verify(
                    request=replace(
                        self.req, frame_source=replace(self.req.frame_source, **{field: value})
                    )
                )
        for code, changes in [
            ("FRAME_BYTES_MISMATCH", dict(source_png=other_png)),
            ("ANALYSIS_MISMATCH", dict(analysis_bytes=self.analysis + b" ")),
            (
                "FRAME_RECORD_MISMATCH",
                dict(
                    request=replace(self.req, analysis_artifact_id=fixtures.artifact_id(other_png))
                ),
            ),
            ("ANALYSIS_MISMATCH", dict(request=replace(self.req, threshold=129))),
            ("ANALYSIS_MISMATCH", dict(request=replace(self.req, polarity="dark"))),
            (
                "DERIVED_MASK_MISMATCH",
                dict(
                    request=replace(
                        self.req,
                        mask_bytes=other_png,
                        mask_artifact_id=fixtures.artifact_id(other_png),
                    )
                ),
            ),
            ("RESULT_MISMATCH", dict(request=replace(self.req, component_seed=(5, 1)))),
        ]:
            with self.subTest(code=code), self.assertRaisesRegex(mg.MaskGeometryError, code):
                self.verify(**changes)

    def test_result_digests_recomputed(self):
        for section, field in (
            ("mask", "pixel_digest"),
            ("selection", "component_digest"),
            ("digests", "geometry_digest"),
            ("digests", "result_digest"),
        ):
            changed = copy.deepcopy(self.result)
            changed[section][field] = "sha256:" + "0" * 64
            with (
                self.subTest(field=field),
                self.assertRaisesRegex(mg.MaskGeometryError, "RESULT_MISMATCH"),
            ):
                self.verify(claimed_result=changed)
