"""Independent Studio bridge tests, no project or research artifact writes."""

from __future__ import annotations

import hashlib
import unittest
from copy import deepcopy
from unittest.mock import patch
from xml.etree import ElementTree as ET

from bridge import MAX_PROJECT_BYTES, propose

from svm.evaluator import canonical_bytes
from svm.proposals import ProposalAcceptor
from svm.studio import Studio

EVIDENCE = b'{"frame":4,"method":"synthetic-fixture"}'
RING = "M0 0L20 0L20 20L0 20Z M5 5L5 15L15 15L15 5Z"
CURVE = "M21,0 Q26 1 30 10 C30 15 26 19 21 20 Z"


def fixture() -> dict:
    return {
        "width": 80,
        "height": 40,
        "layers": [
            {
                "id": "l0",
                "name": "边框 & 图形",
                "x": 3.25,
                "y": 2,
                "visible": True,
                "opacity": 0.8,
                "paths": [{"d": RING, "color": "#ccff00"}, {"d": CURVE, "color": "#112233"}],
                "shadow": {"dx": 2, "dy": -1, "color": "#010203", "opacity": 0.5},
            },
            {
                "id": "l1",
                "name": "隐藏",
                "x": 0,
                "y": 0,
                "visible": False,
                "opacity": 1,
                "paths": [{"d": "M0 0 20 0 20 20 0 20Z", "color": "#FFFFFF"}],
                "shadow": None,
            },
        ],
    }


class StudioBridgeTest(unittest.TestCase):
    def test_default_preview_has_no_document_or_revision(self):
        scene = fixture()
        saved = deepcopy(scene)
        with patch.object(ProposalAcceptor, "accept", side_effect=AssertionError):
            preview = propose(scene, EVIDENCE)
        self.assertIsNone(preview["document"])
        self.assertIsNone(preview["revision"])
        self.assertEqual(scene, saved)
        root = ET.fromstring(preview["svg"])
        self.assertEqual(root.get("viewBox"), "0 0 80 40")
        self.assertEqual(root.get("data-svm-quality"), "FINAL")
        entries = list(root[0])
        self.assertEqual(
            [e.get("fill") for e in entries],
            ["#010203", "#010203", "#ccff00", "#112233", "#FFFFFF"],
        )
        self.assertEqual([e.get("opacity") for e in entries], ["0.4", "0.4", "0.8", "0.8", "0"])
        self.assertEqual(entries[2][0][0].get("d"), RING)
        self.assertEqual(entries[3][0][0].get("d"), CURVE)
        self.assertEqual(entries[0][0].get("transform"), "matrix(1 0 0 1 2 -1)")
        self.assertEqual(entries[0][0][0].get("transform"), "matrix(1 0 0 1 3.25 2)")

    def test_explicit_accept_preserves_preview_and_evidence(self):
        preview = propose(fixture(), EVIDENCE)
        accepted = propose(fixture(), EVIDENCE, accept=True)
        self.assertEqual(accepted, propose(fixture(), EVIDENCE, accept=True))
        for field in ("base", "digest", "svg"):
            self.assertEqual(accepted[field], preview[field])
        self.assertNotEqual(accepted["base"], accepted["revision"])
        doc = accepted["document"]
        packed = canonical_bytes(doc)
        self.assertLessEqual(len(packed), MAX_PROJECT_BYTES)
        self.assertEqual(hashlib.sha256(packed).hexdigest(), preview["digest"])
        self.assertEqual(
            doc["references"][0]["content_hash"], "sha256:" + hashlib.sha256(EVIDENCE).hexdigest()
        )
        self.assertFalse(doc["animation"]["content"])
        self.assertNotEqual(propose(fixture(), b'{"frame":5}')["digest"], preview["digest"])
        edited = fixture()
        edited["layers"][0]["x"] += 1
        self.assertNotEqual(propose(edited, EVIDENCE)["digest"], preview["digest"])

    def test_studio_opens_shadow_shares_geometry_and_recolor_is_independent(self):
        doc = propose(fixture(), EVIDENCE, accept=True)["document"]
        ops = {op["id"]: op for op in doc["construction"]["operations"]}
        self.assertEqual(ops["op:l0-0-shade"]["inputs"]["geometry"], "op:l0-0-move.geometry")
        self.assertEqual(ops["op:l0-0-move"]["inputs"]["geometry"], "op:l0-0.geometry")
        self.assertEqual(sum(op["type"] == "CreatePath" for op in ops.values()), 3)
        studio = Studio()
        studio.action({"action": "open", "revision": studio.head, "document": doc})
        head = studio.head
        edit = studio.action(
            dict(
                action="preview-edit-fill",
                revision=head,
                operation="create",
                entity="entity:l0-0",
                tick=0,
                value="#be1234",
            )
        )
        self.assertEqual(head, studio.head)
        result = studio.action(
            dict(action="accept-preview", revision=head, preview=edit["preview"]["id"], tick=0)
        )
        self.assertNotEqual(head, studio.head)
        self.assertEqual(
            [e.get("fill").lower() for e in ET.fromstring(result["svg"])[0]],
            ["#010203", "#010203", "#be1234", "#112233", "#ffffff"],
        )
        self.assertFalse(doc["animation"]["content"])

    def test_authority_refusal_prevents_accept(self):
        with (
            patch.object(ProposalAcceptor, "validate", side_effect=ValueError("denied")),
            patch.object(ProposalAcceptor, "accept", side_effect=AssertionError),
        ):
            with self.assertRaisesRegex(ValueError, "denied"):
                propose(fixture(), EVIDENCE, accept=True)

    def test_path_subset_rejects_incomplete_commands_and_external_markup(self):
        for d in [
            "",
            "M0 0Z",
            "M0 0L10 0L10 10",
            "M0 0L1 2M0 0L2 3Z",
            "M0 0L1,,2L2 3Z",
            "M0 0L1 1 2Z",
            "M0 0ZL4 8Z",
            "m0 0l5 6z",
            "M0 0LNaN 3Z",
            "M0 0L1e999 5Z",
            'M0 0L2 1L2 2Z" onclick="x',
        ]:
            with self.subTest(d=d), self.assertRaises(ValueError):
                scene = fixture()
                scene["layers"][0]["paths"][0]["d"] = d
                propose(scene, EVIDENCE, accept=True)

    def test_rejects_foreign_records_bad_styles_and_invalid_inputs(self):
        for override in [
            {"id": "l1"},
            {"id": "op:inject"},
            {"visible": 1},
            {"x": float("inf")},
            {"name": "bad\x00name"},
            {"opacity": 1.1},
            {"paths": []},
            {"shadow": {"dx": 1, "dy": 1, "color": "url(x)", "opacity": 1}},
            {"operation": {"type": "Transform"}},
        ]:
            with self.subTest(override=override), self.assertRaises(ValueError):
                scene = fixture()
                scene["layers"][0].update(override)
                propose(scene, EVIDENCE, accept=True)
        for evidence in [b"", b"NaN", b"\xff", b'{"a":1}oops']:
            with self.subTest(evidence=evidence), self.assertRaises(ValueError):
                propose(fixture(), evidence)
        with self.assertRaises(ValueError):
            propose(fixture(), EVIDENCE, accept=1)

    def test_rejects_document_overflow_without_truncation_or_commit(self):
        scene = fixture()
        scene["layers"][0]["paths"] *= 400
        self.assertLess(len(canonical_bytes(scene)), MAX_PROJECT_BYTES)
        with patch.object(ProposalAcceptor, "accept", side_effect=AssertionError):
            with self.assertRaisesRegex(ValueError, "512 KiB"):
                propose(scene, EVIDENCE, accept=True)
        scene = fixture()
        scene["layers"][0]["paths"][0]["d"] = RING + " " * MAX_PROJECT_BYTES
        with self.assertRaisesRegex(ValueError, "512 KiB"):
            propose(scene, EVIDENCE)


def observed(track):
    return {
        "used": 4,
        "source": {"pts": [102.803, 102.836, 102.915, 102.95, 103.25]},
        "reference": 0,
        "observations": {"l0": {"motion": track}, "l1": {"motion": None}},
    }


def spin():
    return observed({"type": "rotate", "center": [10, 11], "values": [0, 90, 90, 0]})


class StudioPoseTest(unittest.TestCase):
    def test_opt_in_rotation_uses_pts_and_reuses_poses(self):
        motion = spin()
        evidence = canonical_bytes({**motion, "edits": []})
        still = propose(fixture(), evidence, accept=True)
        self.assertFalse(still["document"]["animation"]["content"])
        preview = propose(fixture(), evidence, motion=motion)
        self.assertIsNone(preview["document"])
        self.assertIsNone(preview["revision"])
        result = propose(fixture(), evidence, accept=True, motion=motion)
        self.assertNotEqual(result["digest"], still["digest"])
        self.assertEqual(result["digest"], preview["digest"])
        self.assertEqual(result["svg"], preview["svg"])
        self.assertNotEqual(result["revision"], result["base"])
        doc = result["document"]
        self.assertEqual(doc["animation"]["timebase"], {"ticks_per_second": 1000})
        tracks = doc["animation"]["content"]
        self.assertEqual(len(tracks), 8)
        self.assertTrue(all(t["interpolation"] == "hold" for t in tracks))
        self.assertEqual(len(doc["entities"]), 9)
        self.assertFalse(doc.get("groups"))
        self.assertFalse(doc.get("camera"))
        self.assertEqual(
            sum(op["type"] == "CreatePath" for op in doc["construction"]["operations"]), 3
        )
        studio = Studio()
        opened = studio.action(dict(action="open", revision=studio.head, document=doc))
        self.assertEqual(opened["authoredEndTick"], 181)
        for tick, turned in [
            (0, False),
            (32, False),
            (33, True),
            (112, True),
            (146, True),
            (147, False),
            (181, False),
        ]:
            with self.subTest(tick=tick):
                entries = ET.fromstring(studio.state(tick)["svg"])[0]
                active = [e for e in entries if e.get("opacity") != "0" and e.get("fill") != "none"]
                self.assertEqual(
                    [e.get("fill") for e in active], ["#010203", "#010203", "#ccff00", "#112233"]
                )
                if turned:
                    for entry in active:
                        self.assertEqual(entry[0].get("transform"), "matrix(0 1 -1 0 26.25 -0.25)")
                    self.assertEqual(active[0][0][0].get("transform"), "matrix(1 0 0 1 2 -1)")
                else:
                    self.assertEqual(active[2][0].get("transform"), "matrix(1 0 0 1 3.25 2)")

    def test_translation_and_similarity_preserve_outer_offset(self):
        for track, expected in [
            (
                {"type": "translate", "values": [[0, 0], [4, -1], [3, 3], [7, -9]], "tested": 21},
                "matrix(1 0 0 1 4 -1)",
            ),
            (
                {
                    "type": "similarity",
                    "values": [[1, 0, 0, 0], [0, 1, 3, 4], [1, 0, 3, 4], [1, 0, 0, 0]],
                },
                "matrix(0 1 -1 0 8.25 2.75)",
            ),
        ]:
            with self.subTest(track=track):
                data = observed(track)
                result = propose(fixture(), canonical_bytes(data), motion=data, accept=True)
                studio = Studio()
                studio.action(
                    dict(action="open", revision=studio.head, document=result["document"])
                )
                entries = ET.fromstring(studio.state(33)["svg"])[0]
                on = [e for e in entries if e.get("opacity") != "0" and e.get("fill") != "none"]
                self.assertEqual(len(on), 4)
                self.assertTrue(all(e[0].get("transform") == expected for e in on))

    def test_unbound_invalid_or_static_motion_never_accepts(self):
        cases = [
            {**spin(), "source": {"pts": [0, 0.0001, 1, 2]}},
            {**spin(), "source": {"pts": [0, 2, 1, 4]}},
            {**spin(), "source": {"pts": [0, 1]}},
            {**spin(), "reference": 1},
            {**spin(), "observations": {}},
            observed(None),
            observed({"type": "affine", "values": [0, 1, 2, 3]}),
            observed({"type": "rotate", "center": [1, 2], "values": [1, 2, 3, 4]}),
            observed({"type": "translate", "values": [[0, 0]] * 3}),
            observed({"type": "similarity", "values": [[1, 0, 0, 0]] + [[0, 0, 0, 0]] * 3}),
        ]
        with patch.object(ProposalAcceptor, "accept", side_effect=AssertionError):
            for data in cases:
                with self.subTest(data=data), self.assertRaisesRegex(ValueError, "静态"):
                    propose(fixture(), canonical_bytes(data), motion=data, accept=True)
            with self.assertRaisesRegex(ValueError, "证据"):
                propose(fixture(), EVIDENCE, motion=spin(), accept=True)

    def test_motion_expansion_over_budget_can_still_open_as_static(self):
        scene = fixture()
        scene["layers"][0]["paths"] *= 10
        data = observed({"type": "translate", "values": [[i, 0] for i in range(24)]})
        data.update(used=24, source={"pts": [i / 30 for i in range(24)]})
        evidence = canonical_bytes(data)
        self.assertIsNotNone(propose(scene, evidence, accept=True)["document"])
        with patch.object(ProposalAcceptor, "accept", side_effect=AssertionError):
            with self.assertRaisesRegex(ValueError, "512 KiB.*静态"):
                propose(scene, evidence, motion=data, accept=True)


if __name__ == "__main__":
    unittest.main()
