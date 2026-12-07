"""Independent HTTP acceptance for the signed R6 contract (c877f0c, §§1–6)."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from http.client import HTTPConnection
from pathlib import Path
from typing import Any
from unittest.mock import patch
from xml.etree import ElementTree

import test_studio_group_motion_r5 as r5

from svm import AddKeyframeChange, Quality
from svm.motion import MotionEvaluator
from svm.phase1_demo import load_config, run_demo
from svm.proposals import ProposalAcceptor
from svm.studio import ACTOR, Studio, create_server

ADD = "preview-add-group-keyframe"
ACCEPT = "accept-preview"
CLEAR = "clear-preview"
KIND = "group-keyframe-add"


def track_by_id(document: dict[str, Any], track_id: str) -> dict[str, Any]:
    return next(track for track in document["animation"]["content"] if track["id"] == track_id)


def scale_counterexample() -> tuple[dict[str, Any], str]:
    """An extreme insertion at 24 renders there but breaks tick 25.

    The Signal Group origin is (3, 0). At 24 a 45° rotation reduces the
    matrix's translation components. At 25 rotation returns to zero while
    interpolation still holds most of the inserted scale.
    """
    document, group = r5.signal_scale_document()
    rotation = track_by_id(document, "track:fixture-signal-rotation")
    rotation["keyframes"] = [
        {"id": f"keyframe:r6-rotation-{tick}", "tick": tick, "value": value}
        for tick, value in ((0, 0), (24, 45), (25, 0), (60, 0))
    ]
    track = "track:r6-signal-scale"
    document["animation"]["content"].append(
        {
            "id": track,
            "target": {"group": group, "property": "scale"},
            "value_type": "number",
            "interpolation": "linear",
            "keyframes": [
                {"id": "keyframe:r6-scale-start", "tick": 0, "value": 1},
                {"id": "keyframe:r6-scale-end", "tick": 60, "value": 1},
            ],
        }
    )
    return document, track


def translation_reopen_counterexample(*, interior: bool) -> tuple[dict[str, Any], str]:
    """The insertion renders at tick 24 but its neighbors can overflow."""
    document, group_id = r5.signal_scale_document()
    group = next(group for group in document["groups"] if group["id"] == group_id)
    group["transform"]["scale"] = 1e307
    rotation = track_by_id(document, "track:fixture-signal-rotation")
    # A new first key is held before tick 24. In the interior variant the
    # interpolated translation is still large when rotation changes at 25.
    rotation_values = ((0, 0), (24, 0), (25, 180)) if interior else ((0, 180), (24, 0))
    rotation["keyframes"] = [
        {"id": f"keyframe:r6-reopen-rotate-{tick}", "tick": tick, "value": value}
        for tick, value in rotation_values
    ]
    track = "track:r6-reopen-translate-x"
    document["animation"]["content"].append(
        {
            "id": track,
            "target": {"group": group_id, "property": "translate.x"},
            "value_type": "number",
            "interpolation": "linear",
            "keyframes": [
                {"id": f"keyframe:r6-reopen-x-{tick}", "tick": tick, "value": 0}
                for tick in ((0, 60) if interior else (60,))
            ],
        }
    )
    return document, track


class StudioGroupKeyframesR6Test(unittest.TestCase):
    def setUp(self) -> None:
        self.start_server()

    def start_server(self, **kwargs: Any) -> None:
        server = create_server(port=0, **kwargs)
        self.server = server
        self.studio = server.RequestHandlerClass.studio
        worker = threading.Thread(
            target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True
        )
        worker.start()

        def close() -> None:
            server.shutdown()
            server.server_close()
            worker.join(timeout=2)

        self.addCleanup(close)

    def request(
        self, payload: dict[str, Any] | None = None, *, tick: int = 0
    ) -> tuple[int, dict[str, Any]]:
        connection = HTTPConnection(*self.server.server_address, timeout=30)
        try:
            if payload is None:
                connection.request("GET", f"/api/state?tick={tick}")
            else:
                connection.request(
                    "POST",
                    "/api/action",
                    json.dumps(payload),
                    {"X-SVM-Editor-Request": "1", "Content-Type": "application/json"},
                )
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

    def action(self, action: str, *, status: int = 200, **fields: Any) -> dict[str, Any]:
        actual, state = self.request({"action": action, "revision": self.studio.head, **fields})
        self.assertEqual(actual, status, state.get("error", action))
        if status != 200:
            self.assertTrue(state.get("error"))
            self.assertIsInstance(state["error"], str)
        return state

    def state(self, tick: int) -> dict[str, Any]:
        status, state = self.request(tick=tick)
        self.assertEqual(status, 200, state)
        return state

    def open_spec(self) -> str:
        self.action("open", document=r5.load_document(r5.SPEC_EXAMPLE))
        return "track:group-translate-x"

    def pending(self, track: str, tick: int = 12, value: float = 19) -> dict[str, Any]:
        result = self.action(ADD, track=track, tick=tick, value=value)
        self.assertEqual(result["tick"], tick)
        self.assertEqual(result["preview"]["kind"], KIND)
        return result["preview"]

    def snapshot(self, tick: int) -> tuple[Any, ...]:
        state = self.state(tick)
        session = self.studio.session
        store = self.studio.store
        documents = {revision: store.get_document(revision) for revision in store.revisions}
        return (
            state,
            store,
            dict(store.revisions),
            documents,
            session,
            session._runtime,
            tuple(session._studio_redo),
            session.studio_preview,
            self.studio.pending_segment,
        )

    def assert_unchanged(self, before: tuple[Any, ...]) -> None:
        # Check identity and historical snapshots as well as the HTTP projection.
        state, store, revisions, documents, session, runtime, redo, preview, segment = before
        self.assertIs(self.studio.session, session)
        self.assertIs(self.studio.store, store)
        self.assertEqual(self.studio.head, state["revision"])
        self.assertEqual(store.revisions, revisions)
        self.assertEqual({key: store.get_document(key) for key in revisions}, documents)
        self.assertIs(session._runtime, runtime)
        self.assertEqual(tuple(session._studio_redo), redo)
        self.assertIs(session.studio_preview, preview)
        self.assertIs(self.studio.pending_segment, segment)
        self.assertEqual(self.state(state["tick"]), state)

    def test_a1_four_channels_insert_only_one_change_preserving_the_document(self) -> None:
        for path, inside, after in ((r5.DEMO, 24, 156), (r5.SPEC_EXAMPLE, 12, 60)):
            for index, channel in enumerate(r5.CHANNELS):
                with self.subTest(document=path.name, channel=channel):
                    document = r5.load_document(path)
                    track = next(
                        track
                        for track in document["animation"]["content"]
                        if track["target"].get("group") and track["target"]["property"] == channel
                    )
                    if index % 2:
                        document["animation"]["semantics_version"] = "svm-motion@0.4"
                        track["interpolation"] = "ease-in-out"
                    self.action("open", document=document)
                    tick = after if index % 2 else inside
                    base = self.state(tick)
                    # The equal-to-sample case still inserts an explicit key.
                    value = (
                        base["motionValues"][track["id"]]
                        if index == 0
                        else (1.25 if index == 3 else -0.25)
                    )
                    previewed = self.action(ADD, track=track["id"], tick=tick, value=value)
                    preview = previewed["preview"]
                    self.assertEqual({**previewed, "preview": None}, base)
                    self.assertEqual(set(self.studio.store.revisions), {base["revision"]})
                    expected_change = AddKeyframeChange(
                        track["id"], preview["keyframe"], tick, value
                    )
                    with patch.object(
                        ProposalAcceptor,
                        "accept",
                        autospec=True,
                        side_effect=ProposalAcceptor.accept,
                    ) as accept:
                        result = self.action(ACCEPT, preview=preview["id"], tick=tick)
                    accept.assert_called_once()
                    proposal = accept.call_args.args[2]
                    self.assertEqual(proposal.transaction.changes, (expected_change,))
                    self.assertEqual(
                        set(self.studio.store.revisions), {base["revision"], result["revision"]}
                    )
                    child = self.studio.store.revisions[result["revision"]]
                    self.assertEqual(child.parent_ids, (base["revision"],))
                    self.assertEqual(child.transaction_id, proposal.transaction.transaction_id)
                    expected = deepcopy(document)
                    frames = track_by_id(expected, track["id"])["keyframes"]
                    frames.append({"id": preview["keyframe"], "tick": tick, "value": value})
                    frames.sort(key=lambda frame: frame["tick"])
                    self.assertEqual(result["document"], expected)
                    self.assertEqual(result["motionValues"][track["id"]], value)
                    self.assertIsNone(result["preview"])
                    self.assertEqual(result["svg"], preview["svg"])
                    self.assertEqual(self.studio.store.get_document(base["revision"]), document)

    def test_a1_fixed_samples_preserve_linear_and_ease_in_out_after_insertion(self) -> None:
        track_id = "track:group-translate-x"
        # Quarter- and three-quarter-interval samples distinguish smoothstep
        # from linear. At the midpoint both curves would give the same result.
        expected = {
            "linear": (4, 12, 28, 52, 80, 144, 176),
            "ease-in-out": (2.5, 13.5, 23.5, 56.5, 74, 138, 182),
        }
        for interpolation, values in expected.items():
            with self.subTest(interpolation=interpolation):
                document = r5.load_document(r5.SPEC_EXAMPLE)
                document["animation"]["semantics_version"] = "svm-motion@0.4"
                track = track_by_id(document, track_id)
                track["interpolation"] = interpolation
                for frame, value in zip(track["keyframes"], (0, 64, 128), strict=True):
                    frame["value"] = value
                self.action("open", document=document)

                inside = self.pending(track_id, tick=12, value=16)
                self.action(ACCEPT, preview=inside["id"], tick=18)
                # Sample before appending so the first insertion's effect is
                # observable independently of the held value at the tail.
                self.assertEqual(self.state(54)["motionValues"][track_id], 128)

                tail = self.pending(track_id, tick=72, value=192)
                accepted = self.action(ACCEPT, preview=tail["id"], tick=66)
                accepted_track = track_by_id(accepted["document"], track_id)
                self.assertEqual(accepted_track["interpolation"], interpolation)
                self.assertEqual(
                    accepted_track["keyframes"],
                    [
                        track["keyframes"][0],
                        {"id": inside["keyframe"], "tick": 12, "value": 16},
                        *track["keyframes"][1:],
                        {"id": tail["keyframe"], "tick": 72, "value": 192},
                    ],
                )
                self.assertEqual(accepted["tick"], 66)
                self.assertEqual(accepted["motionValues"][track_id], values[-1])
                samples = dict(zip((3, 9, 15, 21, 30, 54, 66), values, strict=True))
                samples.update({0: 0, 12: 16, 24: 64, 48: 128, 72: 192, 84: 192})
                for tick, value in samples.items():
                    with self.subTest(tick=tick):
                        self.assertEqual(self.state(tick)["motionValues"][track_id], value)

    def test_a1_identity_collision_uses_first_free_suffix_and_is_replayable(self) -> None:
        document = r5.load_document(r5.DEMO)
        track = "track:demo-1-translate-x"
        self.action("open", document=document)
        generated = self.pending(track, tick=24)["keyframe"]
        self.assertTrue(generated.startswith("keyframe:"))
        keys = track_by_id(document, track)["keyframes"]
        keys[0]["id"], keys[1]["id"] = generated, f"{generated}-2"
        self.action("open", document=document)
        first = self.pending(track, tick=24)
        second = self.pending(track, tick=24)
        self.assertEqual(first["keyframe"], f"{generated}-3")
        self.assertEqual(second["keyframe"], first["keyframe"])
        self.assertNotEqual(first["id"], second["id"])
        accepted = self.action(ACCEPT, preview=second["id"])
        frames = track_by_id(accepted["document"], track)["keyframes"]
        self.assertEqual(frames[:2], keys[:2])

    def test_a2_seek_and_confirm_keep_insert_tick_and_server_intent(self) -> None:
        self.action("open", document=r5.load_document(r5.DEMO))
        track = "track:demo-1-translate-x"
        preview = self.pending(track, tick=24, value=0.25)
        snapshot = self.snapshot(48)
        self.assertEqual(
            {key: value for key, value in snapshot[0]["preview"].items() if key != "svg"},
            {key: value for key, value in preview.items() if key != "svg"},
        )
        for name, value in {
            "track": "track:demo-2-translate-y",
            "keyframe": "keyframe:client",
            "keyframe_tick": 48,
            "value": 3,
        }.items():
            with self.subTest(field=name):
                self.action(ACCEPT, preview=preview["id"], tick=48, status=400, **{name: value})
                self.assert_unchanged(snapshot)
        accepted = self.action(ACCEPT, preview=preview["id"], tick=48)
        self.assertEqual(accepted["tick"], 48)
        self.assertEqual(accepted["svg"], snapshot[0]["preview"]["svg"])
        before = track_by_id(snapshot[0]["document"], track)["keyframes"]
        after = track_by_id(accepted["document"], track)["keyframes"]
        self.assertEqual(
            [frame for frame in after if frame not in before],
            [{"id": preview["keyframe"], "tick": 24, "value": 0.25}],
        )

    def test_a3_bad_inputs_and_duplicate_key_leave_active_preview_unchanged(self) -> None:
        track = self.open_spec()
        pending = self.pending(track)
        snapshot = self.snapshot(12)
        valid = {"track": track, "tick": 12, "value": 1}
        malformed = [
            {key: value for key, value in valid.items() if key != missing} for missing in valid
        ]
        for field, values in (
            ("tick", (0, -1, 1_000_001, 24, 24.0, 24.25, True, "12", None)),
            ("value", (True, False, "1", None, float("inf"), float("-inf"), float("nan"), 10**400)),
            ("track", ("track:missing", 0, None)),
            ("keyframe", ("keyframe:client",)),
            ("group_id", ("group:client",)),
            ("property", ("scale",)),
            ("timebase", (60,)),
            ("interpolation", ("linear",)),
        ):
            malformed.extend({**valid, field: value} for value in values)
        for fields in malformed:
            with self.subTest(fields=fields):
                self.action(ADD, status=400, **fields)
                self.assert_unchanged(snapshot)
        for action in (ACCEPT, CLEAR):
            for fields in ({}, {"preview": 123}, {"preview": ""}):
                with self.subTest(action=action, fields=fields):
                    self.action(action, status=400, **fields)
                    self.assert_unchanged(snapshot)
        self.action(ACCEPT, preview=pending["id"])

    def test_a3_tick_endpoints_and_existing_non_group_target(self) -> None:
        track = self.open_spec()
        for tick in (1, 1_000_000):
            preview = self.pending(track, tick=tick)
            self.assertEqual(preview["keyframe_tick"], tick)
            self.action(CLEAR, preview=preview["id"])
        # The built-in example produces a real operation track through the
        # normal canvas action.
        self.action("demo")
        state = self.action("move", tick=48, operation="op:satellite", x=510, y=350)
        non_group = next(
            track["id"]
            for track in state["document"]["animation"]["content"]
            if "operation" in track["target"]
        )
        snapshot = self.snapshot(12)
        self.action(ADD, track=non_group, tick=12, value=2, status=400)
        self.assert_unchanged(snapshot)

    def test_a3_normal_open_schema_rejection_has_no_writes(self) -> None:
        track = self.open_spec()
        self.pending(track)
        snapshot = self.snapshot(12)
        denied = r5.deny_document("add_keyframe")
        rejected = self.action("open", document=denied, status=400)
        self.assertIn("edit_permissions", rejected["error"])
        self.assert_unchanged(snapshot)

    def test_a3_runtime_policy_rejects_preview_and_accept_independently(self) -> None:
        denied = r5.deny_document("add_keyframe")
        track = "track:demo-1-translate-x"
        denied["edit_permissions"][0]["targets"] = [track]
        # Only the open fixture bypasses Schema. Preview hits real Policy.
        with patch("svm.studio._validate_schema"):
            self.action("open", document=denied)
        snapshot = self.snapshot(24)
        self.action(ADD, track=track, tick=24, value=0.25, status=403)
        self.assert_unchanged(snapshot)
        # Prepare the candidate once with the Policy seam temporarily allowed.
        # The explicit HTTP accept below is then denied by the real rule.
        with patch("svm.proposals.enforce_transaction_policies"):
            preview = self.pending(track, tick=24, value=0.25)
        snapshot = self.snapshot(24)
        self.action(ACCEPT, preview=preview["id"], tick=24, status=403)
        self.assert_unchanged(snapshot)

    def test_a4_replace_cancel_reopen_and_conflicts(self) -> None:
        track = self.open_spec()
        base = self.state(12)
        first = self.pending(track)
        second = self.pending(track, value=20)
        self.assertNotEqual(first["id"], second["id"])
        self.assertEqual(first["keyframe"], second["keyframe"])
        snapshot = self.snapshot(12)
        self.action(ADD, track=track, tick=12, value=20, revision="revision:stale", status=409)
        for action in (ACCEPT, CLEAR):
            self.action(action, preview=first["id"], status=409)
            self.action(action, preview=second["id"], revision="revision:stale", status=409)
        self.assert_unchanged(snapshot)
        self.assertEqual(self.action(CLEAR, preview=second["id"], tick=12), base)
        cancelled = self.snapshot(12)
        for action in (ACCEPT, CLEAR):
            self.action(action, preview=second["id"], status=409)
        self.assert_unchanged(cancelled)
        previous = self.pending(track)
        reopened = self.action("open", document=base["document"])
        self.assertEqual(reopened["revision"], base["revision"])
        self.assertIsNone(reopened["preview"])
        active = self.pending(track)
        self.assertNotEqual(previous["id"], active["id"])
        self.assertEqual(previous["keyframe"], active["keyframe"])
        snapshot = self.snapshot(12)
        for action in (ACCEPT, CLEAR):
            self.action(action, preview=previous["id"], status=409)
        self.assert_unchanged(snapshot)

    def test_a4_concurrent_accept_commits_once_and_navigation_invalidates_tokens(self) -> None:
        track = self.open_spec()
        base = self.state(12)
        preview = self.pending(track)
        payload = {
            "action": ACCEPT,
            "revision": base["revision"],
            "preview": preview["id"],
            "tick": 12,
        }
        start = threading.Barrier(2, timeout=10)

        def confirm() -> tuple[int, dict[str, Any]]:
            start.wait()
            return self.request(payload)

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = [pool.submit(confirm) for _ in range(2)]
            responses = sorted(
                (result.result(timeout=35) for result in results), key=lambda r: r[0]
            )
        self.assertEqual([status for status, _ in responses], [200, 409])
        child = responses[0][1]
        self.assertEqual(self.state(12), child)
        self.assertEqual(len(self.studio.store.revisions), 2)
        later = self.pending(track, tick=15)
        undone = self.action("undo", tick=12)
        self.assertEqual(undone["revision"], base["revision"])
        self.assertEqual(undone["document"], base["document"])
        self.assertIsNone(undone["preview"])
        same_head = self.pending(track)
        snapshot = self.snapshot(12)
        for stale in (preview, later):
            for action in (ACCEPT, CLEAR):
                self.action(action, preview=stale["id"], status=409)
        self.assert_unchanged(snapshot)
        redone = self.action("redo", tick=12)
        self.assertEqual(redone, child)
        self.action(ACCEPT, preview=same_head["id"], status=409)

    def test_a4_undo_redo_faults_keep_pending_and_retry_same_revision(self) -> None:
        track = self.open_spec()
        base = self.state(12)
        preview = self.pending(track)
        child = self.action(ACCEPT, preview=preview["id"], tick=12)
        for action, target in (("undo", base), ("redo", child)):
            kept = self.pending(track, tick=15)
            snapshot = self.snapshot(15)
            for fault in r5.StudioGroupMotionR5Test.FAULTS:
                with self.subTest(action=action, fault=fault):
                    with r5.StudioGroupMotionR5Test.FAULTS[fault]():
                        self.action(action, tick=15, status=400)
                    self.assert_unchanged(snapshot)
                    self.assertEqual(self.state(15)["preview"], kept)
            retried = self.action(action, tick=12)
            self.assertEqual(retried["revision"], target["revision"])
            self.assertEqual(retried["document"], target["document"])
            self.assertEqual(retried["svg"], target["svg"])
            self.assertIsNone(retried["preview"])

    def test_a4_failed_accept_projection_keeps_pending_and_can_retry(self) -> None:
        track = self.open_spec()
        preview = self.pending(track)
        snapshot = self.snapshot(12)
        with patch.object(Studio, "_render", side_effect=ValueError("R6 test render failure")):
            self.action(ACCEPT, preview=preview["id"], tick=12, status=400)
        self.assert_unchanged(snapshot)
        accepted = self.action(ACCEPT, preview=preview["id"], tick=12)
        self.assertEqual(accepted["svg"], preview["svg"])
        self.assertEqual(len(self.studio.store.revisions), 2)

    def test_a5_scale_checks_both_boundaries_when_insert_tick_can_render(self) -> None:
        document, track = scale_counterexample()
        self.action("open", document=document)
        kept = self.pending("track:demo-1-translate-x", tick=24, value=0.25)
        snapshot = self.snapshot(24)

        # Prove that evaluating/rendering only the insertion tick is insufficient.
        unsafe = deepcopy(document)
        keys = track_by_id(unsafe, track)["keyframes"]
        keys.insert(1, {"id": "keyframe:r6-proof", "tick": 24, "value": 7e307})
        evaluator = MotionEvaluator(unsafe)
        self.assertIn("<svg", Studio._render(evaluator.evaluate(24).scene, self.studio.box))
        with self.assertRaises((ValueError, OverflowError)):
            Studio._render(evaluator.evaluate(25).scene, self.studio.box)

        for value in (0, -1, 7e307):
            with self.subTest(value=value):
                self.action(ADD, track=track, tick=24, value=value, status=400)
                self.assert_unchanged(snapshot)
        self.assertEqual(self.state(24)["preview"]["id"], kept["id"])
        # Bypass only the preview check, so acceptance receives the actual
        # unsafe prepared candidate and must independently reject it.
        with patch.object(Studio, "_check_group_scale"):
            unsafe_preview = self.pending(track, tick=24, value=7e307)
        snapshot = self.snapshot(24)
        self.action(ACCEPT, preview=unsafe_preview["id"], tick=24, status=400)
        self.assert_unchanged(snapshot)
        self.action(CLEAR, preview=unsafe_preview["id"], tick=24)

    def test_a5_translation_on_scaled_group_must_also_reopen(self) -> None:
        self.check_translation_boundary(interior=False, bad_tick=0)

    def test_a5_translation_on_scaled_group_must_render_between_keys(self) -> None:
        self.check_translation_boundary(interior=True, bad_tick=25)

    def check_translation_boundary(self, *, interior: bool, bad_tick: int) -> None:
        document, track = translation_reopen_counterexample(interior=interior)
        value = 1.6e308
        edited = deepcopy(document)
        track_by_id(edited, track)["keyframes"].insert(
            int(interior), {"id": "keyframe:r6-reopen-x-24", "tick": 24, "value": value}
        )

        self.action("open", document=document)
        evaluator = MotionEvaluator(edited)
        self.assertIn("<svg", Studio._render(evaluator.evaluate(24).scene, self.studio.box))
        with self.assertRaises((ValueError, OverflowError)):
            Studio._render(evaluator.evaluate(bad_tick).scene, self.studio.box)

        with self.subTest(boundary="preview and normal open"):
            # An existing anchored candidate must survive both rejections.
            kept = self.action(
                "preview-keyframe", tick=18, track="track:demo-1-translate-x", value=0.25
            )["preview"]
            snapshot = self.snapshot(24)
            if not interior:
                self.action("open", document=edited, status=400)
                self.assert_unchanged(snapshot)
            self.action(ADD, track=track, tick=24, value=value, status=400)
            self.assert_unchanged(snapshot)
            self.assertEqual(self.state(24)["preview"]["id"], kept["id"])

        with self.subTest(boundary="accept"):
            self.action("open", document=document)
            # Stage the actual Proposal at the session seam. This omits the
            # HTTP preview gate so a broken accept check cannot hide behind it.
            session = self.studio.session
            prepared = session.prepare_group_keyframe(track, 24, value, ACTOR)
            session.set_studio_preview(prepared)
            snapshot = self.snapshot(24)
            self.action(ACCEPT, preview=prepared.preview_id, tick=24, status=400)
            self.assert_unchanged(snapshot)
            cleared = self.action(CLEAR, preview=prepared.preview_id, tick=24)
            reopened = self.action("open", document=cleared["document"])
            self.assertEqual(reopened["document"], document)
            self.assertEqual(reopened["revision"], snapshot[0]["revision"])
            self.assertIn('data-svm-quality="FINAL"', self.state(bad_tick)["svg"])

    def test_a6_normal_scale_final_samples_and_same_viewbox_reopen(self) -> None:
        document, track = scale_counterexample()
        base = self.action("open", document=document)
        preview = self.pending(track, tick=24, value=2.5)
        active = self.state(24)
        self.assertEqual(active["document"], base["document"])
        self.assertNotEqual(active["svg"], preview["svg"])
        self.assertEqual(self.action(CLEAR, preview=preview["id"], tick=24)["svg"], active["svg"])
        preview = self.pending(track, tick=24, value=2.5)
        accepted = self.action(ACCEPT, preview=preview["id"], tick=24)
        self.action("fit", tick=0)
        ticks = {0: 1, 12: 1.75, 24: 2.5, 42: 1.75, 60: 1, 72: 1}
        reference = {tick: self.state(tick) for tick in ticks}
        saved = json.loads(json.dumps(accepted["document"]))
        self.assertEqual(self.action("open", document=saved)["document"], saved)
        self.action("fit", tick=0)
        for tick, value in ticks.items():
            with self.subTest(tick=tick):
                current = self.state(tick)
                self.assertAlmostEqual(current["motionValues"][track], value)
                self.assertEqual(current["viewBox"], reference[tick]["viewBox"])
                self.assertEqual(current["svg"], reference[tick]["svg"])
                self.assertEqual(
                    ElementTree.fromstring(current["svg"]).get("data-svm-quality"), Quality.FINAL
                )

    def assert_group_keyframe_reopens(
        self, document: dict[str, Any], track: str, value: float
    ) -> None:
        initial = self.action("open", document=document)
        base = self.state(12)
        result = self.action(ADD, track=track, tick=12, value=value)
        preview = result["preview"]
        self.assertEqual({**result, "preview": None}, base)
        self.assertEqual(set(self.studio.store.revisions), {initial["revision"]})
        self.assertEqual(preview["keyframe_tick"], 12)
        self.assertNotEqual(preview["svg"], base["svg"])

        accepted = self.action(ACCEPT, preview=preview["id"], tick=12)
        self.assertEqual(accepted["svg"], preview["svg"])
        expected = deepcopy(document)
        keys = track_by_id(expected, track)["keyframes"]
        keys.insert(1, {"id": preview["keyframe"], "tick": 12, "value": value})
        self.assertEqual(accepted["document"], expected)
        fixed = {tick: self.state(tick) for tick in (0, 6, 12, 18, 48, 60)}
        saved = json.loads(json.dumps(accepted["document"]))
        self.assertEqual(self.action("open", document=saved)["document"], expected)
        for tick, sample in fixed.items():
            reopened = self.state(tick)
            self.assertEqual(reopened["viewBox"], sample["viewBox"])
            self.assertEqual(reopened["svg"], sample["svg"])
            self.assertEqual(
                ElementTree.fromstring(reopened["svg"]).get("data-svm-quality"), Quality.FINAL
            )

    def test_a7_static_cubic_path_group_can_insert_translate_and_rotate(self) -> None:
        golden = r5.load_document(r5.ROOT / "examples/008-golden-d.svm.json")
        cubic = next(
            operation
            for operation in golden["construction"]["operations"]
            if operation["type"] == "CreatePath"
        )
        for track, value in (("track:group-translate-x", 22), ("track:group-rotation", 9)):
            with self.subTest(track=track):
                document = r5.load_document(r5.SPEC_EXAMPLE)
                document["construction"]["operations"][0].update(
                    type="CreatePath", parameters=cubic["parameters"]
                )
                self.assert_group_keyframe_reopens(document, track, value)

    def test_a7_group_can_translate_an_animated_member_with_transform(self) -> None:
        document = self.animated_rectangle_document()
        document["construction"]["operations"].append(
            {
                "id": "op:r6-wrapped-block",
                "type": "Transform",
                "inputs": {"geometry": "op:block-a.geometry"},
                "parameters": {"matrix": [1, 0, 0, 1, 0.1, 0.05]},
            }
        )
        self.assert_group_keyframe_reopens(document, "track:group-translate-x", 22)

    def test_a7_group_can_rotate_an_animated_member_with_clip(self) -> None:
        document = self.animated_rectangle_document()
        # Keep the clip and the moving rectangle overlapped at all fixture samples.
        document["construction"]["operations"][1]["parameters"]["cx"] = -0.25
        document["construction"]["operations"].append(
            {
                "id": "op:r6-wrapped-block",
                "type": "Clip",
                "inputs": {"content": "op:block-a.geometry", "clip": "op:block-b.geometry"},
                "parameters": {},
            }
        )
        self.assert_group_keyframe_reopens(document, "track:group-rotation", 9)

    @staticmethod
    def animated_rectangle_document() -> dict[str, Any]:
        document = r5.load_document(r5.SPEC_EXAMPLE)
        document["construction"]["output_bindings"][0]["slot"] = "op:r6-wrapped-block.geometry"
        document["animation"]["content"].append(
            {
                "id": "track:r6-rectangle-x",
                "target": {"operation": "op:block-a", "parameter": "x"},
                "value_type": "number",
                "interpolation": "linear",
                "keyframes": [
                    {"id": "keyframe:r6-rectangle-x-0", "tick": 0, "value": -0.5},
                    {"id": "keyframe:r6-rectangle-x-48", "tick": 48, "value": -0.3},
                ],
            }
        )
        return document

    def test_a7_first_key_and_anchored_preview_interoperate_with_r6(self) -> None:
        document, group = r5.signal_scale_document()
        base = self.action("open", document=document)
        created = self.action(r5.CREATE, group_id=group, property="translate.x", tick=24)["preview"]
        authored = self.action(ACCEPT, preview=created["id"], tick=24)
        track = created["track"]
        self.assertEqual(
            [frame["tick"] for frame in track_by_id(authored["document"], track)["keyframes"]],
            [0],
        )
        self.assertEqual(
            self.studio.store.revisions[authored["revision"]].parent_ids, (base["revision"],)
        )
        ordinary = self.pending(track, tick=24, value=0.25)
        inserted = self.action(ACCEPT, preview=ordinary["id"], tick=24)
        older = self.pending(track, tick=36, value=0.5)
        anchored = self.action("preview-keyframe", track=track, tick=24, value=0.75)["preview"]
        snapshot = self.snapshot(24)
        self.action(ACCEPT, preview=older["id"], status=409)
        self.assert_unchanged(snapshot)
        with patch.object(
            ProposalAcceptor,
            "accept_anchored",
            autospec=True,
            side_effect=ProposalAcceptor.accept_anchored,
        ) as accept:
            edited = self.action(ACCEPT, preview=anchored["id"], tick=24)
        accept.assert_called_once()
        self.assertEqual(edited["motionValues"][track], 0.75)
        self.assertEqual(
            self.studio.store.revisions[edited["revision"]].parent_ids, (inserted["revision"],)
        )

    def test_a7_segment_accept_has_its_own_token_and_history(self) -> None:
        track = self.open_spec()
        preview = self.pending(track)
        segment = self.action("prepare-demo-segment")["segment"]
        self.assertEqual(self.state(12)["preview"], preview)
        self.action("accept-segment", preview=preview["id"], status=409)
        self.assertEqual(self.state(12)["preview"], preview)
        self.action(CLEAR, preview=preview["id"], tick=12)
        self.action(ACCEPT, preview=segment["id"], status=409)
        accepted = self.action("accept-segment", preview=segment["id"])
        self.assertEqual(accepted["segmentReceipt"]["track_count"], 2)
        self.assertIsNone(accepted["preview"])
        self.assertEqual(self.state(94)["svg"], segment["lastSvg"])
        (segment_base,) = self.studio.store.revisions[accepted["revision"]].parent_ids
        undone = self.action("undo")
        self.assertEqual(undone["revision"], segment_base)
        self.assertEqual(undone["document"]["entities"], [])

    def test_a7_phase1_refuses_add_and_keeps_existing_value_edit(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        bundle = Path(temp.name) / "phase1"
        run_demo(r5.ROOT, load_config(r5.ROOT), bundle)
        self.start_server(reference_bundle=bundle)
        baseline = self.action("recovery")
        track = next(
            track["id"]
            for track in baseline["document"]["animation"]["content"]
            if track["target"].get("property") == "translate.x"
        )
        existing = self.action("preview-keyframe", track=track, tick=12, value=17)["preview"]
        snapshot = self.snapshot(12)
        self.action(ADD, track=track, tick=11, value=17, status=400)
        self.assert_unchanged(snapshot)
        edited = self.action(ACCEPT, preview=existing["id"], tick=12)
        self.assertEqual(edited["motionValues"][track], 17)
        self.assertIsNotNone(edited["source"])
        self.assertEqual(
            self.studio.store.revisions[edited["revision"]].parent_ids, (baseline["revision"],)
        )


if __name__ == "__main__":
    unittest.main()
