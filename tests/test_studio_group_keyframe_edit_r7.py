"""Independent R7 HTTP acceptance, contract cfa146d1392680a00abbda4a1df2188f50beb2bb."""

from __future__ import annotations

import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import studio_group_keyframe_edit_r7_fixtures as f
import test_studio_group_keyframes_r6 as r6
import test_studio_group_motion_r5 as r5

from svm import SetKeyframeValueChange
from svm.motion import MotionEvaluator
from svm.proposals import ProposalAcceptor
from svm.studio import Studio

EDIT = "preview-edit-group-keyframe"
ACCEPT = "accept-preview"
CLEAR = "clear-preview"


def target(case):
    frames = r6.track_by_id(case.document, case.track)["keyframes"]
    frame = next(frame for frame in frames if frame["tick"] == case.tick)
    return {**case.fields(), "keyframe": frame["id"]}


class StudioGroupValueEditR7Test(unittest.TestCase):
    def setUp(self):
        rig = r6.StudioGroupKeyframesR6Test()
        self.rig = rig
        self.addCleanup(rig.doCleanups)
        rig.setUp()
        self.action = rig.action
        self.state = rig.state
        self.snapshot = rig.snapshot
        self.assert_unchanged = rig.assert_unchanged

    def preview(self, case):
        state = self.action(EDIT, **target(case))
        self.assertEqual(state["preview"]["kind"], "group-keyframe-edit")
        return state["preview"]

    def test_e1_e2_routes_single_change_and_history(self):
        cases = [
            (f.single_translation(), "ordinary"),
            *(
                (f.spec_edit(channel, tick), mode)
                for channel, mode, tick in (
                    ("translate.x", "anchored", 0),
                    ("translate.y", "anchored", 24),
                    ("rotation_degrees", "ordinary", 24),
                    ("scale", "ordinary", 0),
                )
            ),
        ]
        for case, mode in cases:
            with self.subTest(track=case.track, mode=mode):
                if case.tick == 24:
                    case.document["animation"]["semantics_version"] = "svm-motion@0.4"
                    r6.track_by_id(case.document, case.track)["interpolation"] = "ease-in-out"
                self.action("open", document=case.document)
                base = self.snapshot(case.tick)
                validate = "validate_anchored" if mode == "anchored" else "validate"
                commit = "accept_anchored" if mode == "anchored" else "accept"
                with patch.object(
                    ProposalAcceptor,
                    validate,
                    autospec=True,
                    side_effect=getattr(ProposalAcceptor, validate),
                ) as spy:
                    candidate = self.preview(case)
                spy.assert_called_once()
                self.assertEqual(candidate["mode"], mode)
                self.assertEqual(candidate["keyframe_tick"], case.tick)
                for key in ("track", "keyframe", "value"):
                    self.assertEqual(candidate[key], target(case)[key])
                sampled = self.state(48)
                self.assertEqual(sampled["revision"], base[0]["revision"])
                self.assertEqual(sampled["document"], base[0]["document"])
                self.assertEqual({**self.state(case.tick), "preview": None}, base[0])
                self.assertEqual(set(self.rig.studio.store.revisions), set(base[2]))
                self.assertEqual(sampled["preview"]["id"], candidate["id"])
                self.assertEqual(sampled["preview"]["keyframe_tick"], case.tick)
                with patch.object(
                    ProposalAcceptor,
                    commit,
                    autospec=True,
                    side_effect=getattr(ProposalAcceptor, commit),
                ) as spy:
                    accepted = self.action(ACCEPT, tick=48, preview=candidate["id"])
                spy.assert_called_once()
                proposal = spy.call_args.args[2]
                change = SetKeyframeValueChange(case.track, candidate["keyframe"], case.value)
                self.assertEqual(proposal.transaction.changes, (change,))
                parent, child = base[0]["revision"], accepted["revision"]
                revisions = self.rig.studio.store.revisions
                self.assertEqual(set(revisions), {parent, child})
                self.assertEqual(revisions[child].parent_ids, (parent,))
                self.assertEqual(
                    revisions[child].transaction_id, proposal.transaction.transaction_id
                )
                self.assertEqual(accepted["document"], case.with_replacement())
                self.assertEqual(accepted["tick"], 48)
                self.assertEqual(accepted["svg"], sampled["preview"]["svg"])
                self.assertIsNone(accepted["preview"])
                undone = self.action("undo", tick=case.tick)
                self.assertEqual(undone["revision"], parent)
                self.assertEqual(undone["svg"], base[0]["svg"])
                self.assertEqual(self.action("redo", tick=48), accepted)

    def test_e2_fixed_samples_follow_interpolation_and_hold_edited_tail(self):
        samples = {
            "linear": ((8, 24, 28, 20, 16), (34, 38, 40)),
            "ease-in-out": ((5, 27, 29.5, 18.5, 16), (33.25, 38.75, 40)),
        }
        for interpolation, (middle_samples, tail_samples) in samples.items():
            with self.subTest(interpolation=interpolation):
                document = r5.load_document(r5.SPEC_EXAMPLE)
                document["animation"]["semantics_version"] = "svm-motion@0.4"
                track_id = f.SPEC_TRACKS["rotation_degrees"]
                track = r6.track_by_id(document, track_id)
                track["interpolation"] = interpolation
                for key, value in zip(track["keyframes"], (0, 8, 16), strict=True):
                    key["value"] = value
                self.action("open", document=document)

                # Interior samples at one quarter and three quarters
                # distinguish linear from smoothstep on both adjacent intervals.
                middle = f.ExistingKeyEdit(document, track_id, 24, 32)
                pending = self.preview(middle)
                accepted = self.action(ACCEPT, tick=60, preview=pending["id"])
                self.assertEqual(accepted["document"], middle.with_replacement())
                for tick, value in zip((6, 18, 30, 42, 60), middle_samples, strict=True):
                    self.assertEqual(self.state(tick)["motionValues"][track_id], value, tick)

                tail = f.ExistingKeyEdit(accepted["document"], track_id, 48, 40)
                pending = self.preview(tail)
                accepted = self.action(ACCEPT, tick=0, preview=pending["id"])
                self.assertEqual(accepted["document"], tail.with_replacement())
                for tick, value in zip((30, 42, 60), tail_samples, strict=True):
                    self.assertEqual(self.state(tick)["motionValues"][track_id], value, tick)
                self.assertEqual(self.state(24)["motionValues"][track_id], 32)
                self.assertEqual(self.state(48)["motionValues"][track_id], 40)
                self.assertEqual(self.state(1_000_000)["motionValues"][track_id], 40)

    def test_e3_invalid_input_and_confirm_overrides_preserve_active_candidate(self):
        case = f.spec_edit("rotation_degrees", 24)
        self.action("open", document=case.document)
        candidate = self.preview(case)
        snapshot = self.snapshot(case.tick)
        fields = target(case)
        bad = [{k: v for k, v in fields.items() if k != key} for key in fields]
        for key, values in (
            ("track", ("track:missing", "", None, "track:group-scale")),
            ("keyframe", ("keyframe:missing", "", None, True)),
            ("tick", (-1, 1_000_001, 12, 24.0, 24.5, "24", True)),
            ("value", (True, "15", None, float("inf"), float("nan"), 10**400)),
            ("interpolation", ("linear",)),
            ("timebase", (24,)),
        ):
            bad.extend({**fields, key: value} for value in values)
        frame = r6.track_by_id(case.document, case.track)["keyframes"][1]
        bad.append({**fields, "value": float(frame["value"])})
        for fields in bad:
            with self.subTest(fields=fields):
                self.action(EDIT, status=400, **fields)
                self.assert_unchanged(snapshot)
        for action in (ACCEPT, CLEAR):
            for fields in ({}, {"preview": ""}, {"preview": 1}):
                self.action(action, status=400, **fields)
                self.assert_unchanged(snapshot)
        for field in ("track", "keyframe", "keyframe_tick", "value"):
            self.action(ACCEPT, preview=candidate["id"], status=400, **{field: "override"})
            self.assert_unchanged(snapshot)
        self.action(ACCEPT, tick=24, preview=candidate["id"])

    def test_e3_non_group_track_and_nonpositive_scale_are_rejected(self):
        self.action("demo")
        operation_edit = self.action("move", tick=48, operation="op:satellite", x=510, y=350)
        track = next(
            track
            for track in operation_edit["document"]["animation"]["content"]
            if "operation" in track["target"]
        )
        key = track["keyframes"][-1]
        before = self.snapshot(key["tick"])
        self.action(
            EDIT,
            status=400,
            track=track["id"],
            keyframe=key["id"],
            tick=key["tick"],
            value=key["value"] + 1,
        )
        self.assert_unchanged(before)
        case = f.spec_edit("scale", 24)
        self.action("open", document=case.document)
        self.preview(case)
        before = self.snapshot(case.tick)
        for value in (0, -1):
            self.action(EDIT, status=400, **{**target(case), "value": value})
            self.assert_unchanged(before)

    def test_e3_real_policy_denies_preview_and_accept_in_both_modes(self):
        for channel in ("rotation_degrees", "translate.y"):
            with self.subTest(channel=channel):
                case = f.permission_denial(channel)
                opened = self.action("open", document=case.document)
                self.assertEqual(opened["document"], case.document)
                before = self.snapshot(case.tick)
                response = self.action(EDIT, status=403, **target(case))
                self.assertIn("permission:r7-deny-value-edit", response["error"])
                self.assert_unchanged(before)
                # Permit only fixture preparation, then restore real Policy.
                with patch("svm.proposals.enforce_transaction_policies"):
                    candidate = self.preview(case)
                before = self.snapshot(case.tick)
                response = self.action(ACCEPT, status=403, preview=candidate["id"])
                self.assertIn("permission:r7-deny-value-edit", response["error"])
                self.assert_unchanged(before)

    def test_e4_tokens_replace_cancel_and_survive_neither_navigation_nor_reopen(self):
        rotation = f.spec_edit("rotation_degrees", 24)
        translate = f.spec_edit("translate.y", 24)
        self.action("open", document=rotation.document)
        base = self.state(24)
        first = self.preview(translate)
        replacement = self.preview(rotation)
        second = self.preview(translate)
        self.assertEqual(len({first["id"], replacement["id"], second["id"]}), 3)
        before = self.snapshot(24)
        for action in (ACCEPT, CLEAR):
            for expired in (first, replacement):
                self.action(action, preview=expired["id"], status=409)
            self.action(action, revision="revision:expired", preview=second["id"], status=409)
        self.assert_unchanged(before)
        self.assertEqual(self.action(CLEAR, tick=24, preview=second["id"]), base)
        self.action(ACCEPT, preview=second["id"], status=409)
        current = self.preview(rotation)
        accepted = self.action(ACCEPT, tick=24, preview=current["id"])
        self.assertEqual(self.action("undo", tick=24)["revision"], base["revision"])
        after_undo = self.preview(rotation)
        self.assertNotEqual(after_undo["id"], current["id"])
        self.action(ACCEPT, preview=current["id"], status=409)
        self.assertEqual(self.action("redo", tick=24), accepted)
        self.action(CLEAR, preview=after_undo["id"], status=409)
        self.action("open", document=rotation.document)
        reopened = self.preview(rotation)
        self.assertNotIn(reopened["id"], {current["id"], after_undo["id"]})
        before = self.snapshot(24)
        self.action(CLEAR, preview=current["id"], status=409)
        self.assert_unchanged(before)

    def test_e4_concurrent_confirmation_consumes_anchored_candidate_once(self):
        case = f.spec_edit("translate.x", 24)
        base = self.action("open", document=case.document)
        candidate = self.preview(case)
        request = dict(action=ACCEPT, revision=base["revision"], preview=candidate["id"], tick=48)
        start = threading.Barrier(2, timeout=10)

        def send():
            start.wait()
            return self.rig.request(request)

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(send) for _ in range(2)]
            results = [future.result(timeout=35) for future in futures]
        self.assertEqual(sorted(status for status, _ in results), [200, 409])
        self.assertEqual(self.state(48)["document"], case.with_replacement())
        self.assertEqual(len(self.rig.studio.store.revisions), 2)
        before = self.snapshot(48)
        self.action(ACCEPT, tick=48, preview=candidate["id"], status=409)
        self.assert_unchanged(before)

    def test_e4_failed_projection_keeps_pending_and_retries(self):
        case = f.spec_edit("rotation_degrees", 24)
        self.action("open", document=case.document)
        candidate = self.preview(case)
        for fault in r5.StudioGroupMotionR5Test.FAULTS.values():
            before = self.snapshot(24)
            with fault():
                self.action(ACCEPT, tick=25, preview=candidate["id"], status=400)
            self.assert_unchanged(before)
        child = self.action(ACCEPT, tick=25, preview=candidate["id"])
        second = f.spec_edit("translate.x", 24)
        for navigation in ("undo", "redo"):
            self.preview(second)
            before = self.snapshot(24)
            for fault in r5.StudioGroupMotionR5Test.FAULTS.values():
                with fault():
                    self.action(navigation, tick=24, status=400)
                self.assert_unchanged(before)
            retried = self.action(navigation, tick=24)
            self.assertIsNone(retried["preview"])
        self.assertEqual(retried["revision"], child["revision"])

    def test_e5_all_three_overflow_shapes_fail_before_publishing(self):
        for make in (f.scale_overflow, f.rigid_overflow, f.camera_overflow):
            with self.subTest(fixture=make.__name__):
                case = make()
                self.action("open", document=case.document)
                self.state(25)
                runtime = MotionEvaluator(case.with_replacement())
                renderer = self.rig.studio
                self.assertIn("<svg", Studio._render(runtime.evaluate(24).scene, renderer.box))
                late = runtime.evaluate(25).scene
                if late.camera_transform is None:
                    with self.assertRaises(ValueError):
                        Studio._render(late, renderer.box)
                else:
                    self.assertEqual(
                        late.camera_transform[0] * late.entities[0].geometry["matrix"][4],
                        float("inf"),
                    )
                # Prepare an unrelated valid legacy anchored candidate first.
                control = next(
                    track
                    for track in case.document["animation"]["content"]
                    if track["target"].get("property") == "translate.y"
                )
                key = control["keyframes"][0]
                kept = self.action(
                    "preview-keyframe",
                    track=control["id"],
                    tick=key["tick"],
                    value=key["value"] + 0.125,
                )["preview"]
                before = self.snapshot(24)
                self.action(EDIT, status=400, **target(case))
                self.assert_unchanged(before)
                self.assertEqual(self.state(24)["preview"]["id"], kept["id"])

    def test_e5_unsafe_acceptance_is_rechecked_after_preview_guard_is_bypassed(self):
        for make in (f.scale_overflow, f.rigid_overflow, f.camera_overflow):
            with self.subTest(fixture=make.__name__):
                case = make()
                self.action("open", document=case.document)
                # Leave proposal and Policy validation active. The unsafe
                # group is still renderable at the pinned edit tick.
                with (
                    patch.object(Studio, "_check_group_scale"),
                    patch("svm.studio.check_group_affine_envelope"),
                ):
                    staged = self.preview(case)
                before = self.snapshot(24)
                self.action(ACCEPT, tick=24, preview=staged["id"], status=400)
                self.assert_unchanged(before)

    def test_e5_supported_path_and_moving_members_remain_editable(self):
        for geometry in ("CreatePath", "Transform", "Clip"):
            with self.subTest(geometry=geometry):
                if geometry == "CreatePath":
                    document = r5.load_document(r5.SPEC_EXAMPLE)
                    example = r5.load_document(r5.ROOT / "examples/008-golden-d.svm.json")
                    path = next(
                        op for op in example["construction"]["operations"] if op["type"] == geometry
                    )
                    document["construction"]["operations"][0].update(
                        type=geometry, parameters=path["parameters"]
                    )
                else:
                    document = r6.StudioGroupKeyframesR6Test.animated_rectangle_document()
                    inputs = {"geometry": "op:block-a.geometry"}
                    params = {"matrix": [1, 0, 0, 1, 0.1, 0.05]}
                    if geometry == "Clip":
                        document["construction"]["operations"][1]["parameters"]["cx"] = -0.25
                        inputs = {"content": "op:block-a.geometry", "clip": "op:block-b.geometry"}
                        params = {}
                    document["construction"]["operations"].append(
                        dict(
                            id="op:r6-wrapped-block",
                            type=geometry,
                            inputs=inputs,
                            parameters=params,
                        )
                    )
                case = f.ExistingKeyEdit(document, f.SPEC_TRACKS["rotation_degrees"], 24, 27)
                self.action("open", document=document)
                preview = self.preview(case)
                accepted = self.action(ACCEPT, tick=24, preview=preview["id"])
                self.assertEqual(accepted["document"], case.with_replacement())
                self.action("open", document=accepted["document"])
                self.assertEqual(self.state(24)["svg"], accepted["svg"])

    def test_e6_save_reopen_preserves_fixed_final_samples(self):
        case = f.spec_edit("scale", 24)
        self.action("open", document=case.document)
        candidate = self.preview(case)
        before = self.state(24)
        self.assertEqual(before["document"], case.document)
        self.assertNotEqual(before["svg"], candidate["svg"])
        self.assertEqual(self.action(CLEAR, tick=24, preview=candidate["id"])["svg"], before["svg"])
        candidate = self.preview(case)
        accepted = self.action(ACCEPT, preview=candidate["id"], tick=24)
        self.action("fit", tick=0)
        samples = {tick: self.state(tick) for tick in (0, 12, 24, 36, 48, 72)}
        self.action("open", document=accepted["document"])
        self.action("fit", tick=0)
        for tick, sample in samples.items():
            reopened = self.state(tick)
            self.assertEqual(reopened["viewBox"], sample["viewBox"])
            self.assertEqual(reopened["svg"], sample["svg"])
            self.assertIn('data-svm-quality="FINAL"', reopened["svg"])

    def test_e7_r7_cancellation_keeps_independent_segment_candidate(self):
        case = f.spec_edit("rotation_degrees", 24)
        self.action("open", document=case.document)
        candidate = self.preview(case)
        segment = self.action("prepare-demo-segment", tick=24)["segment"]
        before = self.snapshot(24)
        self.action("accept-segment", preview=candidate["id"], status=409)
        self.assert_unchanged(before)
        self.action(CLEAR, tick=24, preview=candidate["id"])
        self.action(ACCEPT, tick=24, preview=segment["id"], status=409)
        accepted = self.action("accept-segment", preview=segment["id"])
        self.assertEqual(accepted["segmentReceipt"]["track_count"], 2)
        self.assertEqual(self.state(segment["lastTick"])["svg"], segment["lastSvg"])

    def test_e7_legacy_anchored_identity_and_phase1_retained(self):
        case = f.spec_edit("translate.y", 24)
        self.action("open", document=case.document)
        first = self.action("preview-keyframe", **case.fields())["preview"]
        self.assertNotIn("kind", first)
        self.assertIsNone(self.action(CLEAR)["preview"])
        self.assertEqual(
            self.action("preview-keyframe", **case.fields())["preview"]["id"], first["id"]
        )
        self.action(ACCEPT, preview=first["id"], tick=24)
        self.action("open", document=case.document)
        direct = self.action("track-keyframe", **case.fields())
        self.assertEqual(direct["document"], case.with_replacement())
        self.assertIsNone(direct["preview"])

        with f.phase1_reference() as bundle:
            self.rig.start_server(reference_bundle=bundle)
            recovery = self.action("recovery")
            track = next(
                track["id"]
                for track in recovery["document"]["animation"]["content"]
                if track["target"].get("property") == "translate.x"
            )
            case = f.ExistingKeyEdit(recovery["document"], track, 12, 17)
            snapshot = self.snapshot(12)
            self.action(EDIT, status=400, **target(case))
            self.action("track-keyframe", status=400, **case.fields())
            self.assert_unchanged(snapshot)
            first = self.action("preview-keyframe", **case.fields())["preview"]
            self.action(CLEAR)
            rebuilt = self.action("preview-keyframe", **case.fields())["preview"]
            self.assertEqual(rebuilt["id"], first["id"])
            accepted = self.action(ACCEPT, preview=first["id"], tick=12)
            self.assertEqual(accepted["document"], case.with_replacement())
            self.assertIsNotNone(accepted["source"])


if __name__ == "__main__":
    unittest.main()
