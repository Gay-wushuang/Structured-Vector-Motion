from __future__ import annotations

import json
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from pathlib import Path
from typing import Any
from unittest.mock import patch
from xml.etree import ElementTree

from svm import (
    AddKeyframeChange,
    CreateGroupTransformTrackChange,
    Quality,
    SetKeyframeValueChange,
    SetOperationParameterChange,
)
from svm.change_authority import resolve_transaction_intents
from svm.motion import MotionEvaluator
from svm.path_bounds import canonical_path_bounds
from svm.policies import PolicyEnforcementError
from svm.proposals import ProposalAcceptor
from svm.studio import ACTOR, _shape, create_server

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "demo/001-group-motion/scene.svm.json"
SPEC_EXAMPLE = ROOT / "examples/023-group-transform-motion.svm.json"
CREATE = "preview-create-group-track"
CHANNELS = {"translate.x", "translate.y", "rotation_degrees", "scale"}


def load_document(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def group_with_static_path(*, wrapped: bool) -> dict[str, Any]:
    document = load_document(SPEC_EXAMPLE)
    construction = document["construction"]
    data = (
        "M -.5 -.25 c .05 .2 .1 .2 .15 .15 q .04 -.06 .08 -.04 a .04 .04 15 0 0 .1 .02 l -.1 .1 z"
    )
    construction["operations"][0].update(
        type="CreatePath", parameters={"d": data, "bounds": list(canonical_path_bounds(data))}
    )
    if wrapped:
        construction["operations"].extend(
            (
                {
                    "id": "op:wrap-static-path",
                    "type": "ConvertToPath",
                    "inputs": {"geometry": "op:block-a.geometry"},
                    "parameters": {},
                },
                {
                    "id": "op:transform-static-path",
                    "type": "Transform",
                    "inputs": {"geometry": "op:wrap-static-path.geometry"},
                    "parameters": {"matrix": [1, 0, 0, 1, 0, 0]},
                },
            )
        )
        binding = next(
            item for item in construction["output_bindings"] if item["entity"] == "entity:block-a"
        )
        binding["slot"] = "op:transform-static-path.geometry"
    return document


class StudioGroupAuthoringTest(unittest.TestCase):
    def setUp(self) -> None:
        self.server = create_server(port=0)
        self.studio = self.server.RequestHandlerClass.studio
        self.thread = threading.Thread(
            target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True
        )
        self.thread.start()
        self.addCleanup(self.close_server)

    def close_server(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def request(
        self, payload: dict[str, Any] | None, *, tick: int = 0
    ) -> tuple[int, dict[str, Any]]:
        connection = HTTPConnection(*self.server.server_address, timeout=5)
        try:
            if payload is None:
                connection.request("GET", f"/api/state?tick={tick}")
            else:
                connection.request(
                    "POST",
                    "/api/action",
                    json.dumps(payload),
                    {"Content-Type": "application/json", "X-SVM-Editor-Request": "1"},
                )
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

    def action(self, action: str, *, status: int = 200, **fields: Any) -> dict[str, Any]:
        actual, state = self.request({"action": action, "revision": self.studio.head, **fields})
        self.assertEqual(actual, status, state.get("error", action))
        if status != 200:
            self.assertIsInstance(state.get("error"), str)
        return state

    def state(self, tick: int = 0) -> dict[str, Any]:
        status, state = self.request(None, tick=tick)
        self.assertEqual(status, 200)
        return state

    def assert_accepted_state(self, state: dict[str, Any], expected: dict[str, Any]) -> None:
        for field in ("document", "svg", "revision", "undo", "redo", "groupTrackTargets"):
            self.assertEqual(state[field], expected[field], field)

    def open_demo(self) -> tuple[dict[str, Any], str]:
        document = load_document(DEMO)
        signal = next(
            group for group in document["groups"] if "entity:signal-left" in group["members"]
        )
        return self.action("open", document=document), signal["id"]

    def studio_snapshot(self) -> tuple[Any, ...]:
        studio = self.studio
        session = studio.session
        motion = session.motion
        return (
            id(session),
            id(session._runtime),
            studio.head,
            studio.store.get_document(studio.head),
            dict(studio.store.revisions),
            tuple(session._studio_redo),
            id(session.studio_preview),
            id(studio.pending_segment),
            studio.guided_source,
            studio.box,
            dict(motion.frame_cache) if motion else None,
            dict(motion.value_cache) if motion else None,
        )

    def test_studio_scrubbing_retains_only_the_current_motion_sample(self) -> None:
        initial_svg = self.state(0)["svg"]
        runtime = self.studio.session.motion
        assert runtime is not None
        initial_value_count = len(runtime.value_cache)
        for tick in range(1, 30):
            self.state(tick)
            self.assertEqual(set(runtime.frame_cache), {(tick, Quality.FINAL)})
            self.assertLessEqual(len(runtime.value_cache), initial_value_count)
        self.assertEqual(self.state(0)["svg"], initial_svg)

    def test_available_channel_can_use_a_different_id_when_the_default_is_occupied(self) -> None:
        opened, group_id = self.open_demo()
        fields = {"group_id": group_id, "property": "translate.x"}
        pending = self.action(CREATE, **fields)["preview"]
        document = opened["document"]
        document["animation"]["content"][0]["id"] = pending["track"]
        self.action("open", document=document)
        next_preview = self.action(CREATE, **fields)["preview"]
        self.assertNotEqual(next_preview["track"], pending["track"])
        replacement = self.action(CREATE, tick=24, **fields)["preview"]
        self.assertEqual(replacement["track"], next_preview["track"])
        accepted = self.action("accept-preview", preview=replacement["id"])
        self.assertEqual(
            accepted["groupTrackTargets"][group_id]["translate.x"]["track"],
            replacement["track"],
        )

    def test_demo_signal_preview_single_acceptance_and_final_round_trip(self) -> None:
        opened, group_id = self.open_demo()
        base = self.state(24)
        self.assertEqual(
            base["groupTrackTargets"][group_id]["translate.x"], {"track": None, "value": 0}
        )
        with (
            patch.object(self.studio.store, "commit", wraps=self.studio.store.commit) as commit,
            patch.object(ProposalAcceptor, "accept_anchored") as accept_anchored,
        ):
            pending = self.action(
                CREATE,
                tick=24,
                group_id=group_id,
                property="translate.x",
                value=0.25,
                interpolation="ease-in-out",
            )
            preview = pending["preview"]
            self.assert_accepted_state(pending, base)
            self.assertEqual(set(self.studio.store.revisions), {opened["revision"]})
            commit.assert_not_called()
            self.assertEqual(preview["kind"], "group-track-create")
            self.assertEqual(preview["group_id"], group_id)
            self.assertEqual(preview["property"], "translate.x")
            self.assertEqual(preview["value"], 0.25)
            self.assertEqual(preview["interpolation"], "ease-in-out")
            self.assertTrue(preview["track"].startswith("track:"))
            self.assertTrue(preview["keyframe"].startswith("keyframe:"))
            self.assertNotEqual(preview["svg"], base["svg"])
            self.assertEqual(self.state(48)["preview"]["id"], preview["id"])

            edited = self.action("accept-preview", tick=24, preview=preview["id"])
            commit.assert_called_once()
            accept_anchored.assert_not_called()
            base_revision, transaction = commit.call_args.args
            self.assertEqual(base_revision, base["revision"])
            self.assertEqual(
                transaction.changes,
                (
                    CreateGroupTransformTrackChange(
                        preview["track"], group_id, "translate.x", 24, "ease-in-out"
                    ),
                    AddKeyframeChange(preview["track"], preview["keyframe"], 0, 0.25),
                ),
            )

        child = self.studio.store.revisions[edited["revision"]]
        self.assertEqual(child.parent_ids, (base["revision"],))
        self.assertEqual(child.transaction_id, transaction.transaction_id)
        self.assertEqual(set(self.studio.store.revisions), {base["revision"], edited["revision"]})
        self.assertEqual(self.studio.store.get_document(base["revision"]), base["document"])
        self.assertEqual(edited["document"]["groups"], base["document"]["groups"])
        self.assertEqual(edited["svg"], preview["svg"])
        self.assertEqual(
            ElementTree.fromstring(edited["svg"]).get("data-svm-quality"), Quality.FINAL
        )
        self.assertIsNone(edited["preview"])
        self.assertTrue(edited["undo"])
        self.assertFalse(edited["redo"])
        self.assertEqual(
            edited["groupTrackTargets"][group_id]["translate.x"],
            {"track": preview["track"], "value": 0},
        )
        track = next(
            track
            for track in edited["document"]["animation"]["content"]
            if track["id"] == preview["track"]
        )
        self.assertEqual(
            track["keyframes"], [{"id": preview["keyframe"], "tick": 0, "value": 0.25}]
        )

        undone = self.action("undo", tick=24)
        self.assert_accepted_state(undone, {**base, "redo": True})
        self.assert_accepted_state(self.action("redo", tick=24), edited)
        saved = json.loads(json.dumps(edited["document"]))
        self.assertEqual(self.action("open", document=saved)["document"], saved)
        self.assertEqual(self.state(24)["svg"], edited["svg"])

    def test_three_static_defaults_use_existing_empty_timebase(self) -> None:
        document = load_document(SPEC_EXAMPLE)
        group = document["groups"][0]
        group["transform"].update(
            translate=[0.15, -0.25], rotation_degrees=12, scale=1.25, origin=[4, 4]
        )
        document["animation"]["content"] = []
        document["animation"]["timebase"] = {"ticks_per_second": 30}
        state = self.action("open", document=document)
        targets = state["groupTrackTargets"][group["id"]]
        self.assertEqual(set(targets), CHANNELS)
        self.assertTrue(all(target["track"] is None for target in targets.values()))
        for value in (0, -1, 1e308):
            self.action(CREATE, group_id=group["id"], property="scale", value=value, status=400)
        self.assertEqual(self.state(), state)

        for channel, value in (("translate.y", -0.25), ("rotation_degrees", 12), ("scale", 1.25)):
            with self.subTest(channel=channel):
                pending = self.action(CREATE, group_id=group["id"], property=channel, tick=17)
                preview = pending["preview"]
                self.assertEqual(pending["tick"], 17)
                self.assertEqual(preview["value"], value)
                self.assertEqual(preview["interpolation"], "linear")
                self.assertEqual(preview["svg"], pending["svg"])
                state = self.action("accept-preview", preview=preview["id"], tick=17)
                self.assertEqual(
                    state["document"]["animation"]["timebase"], {"ticks_per_second": 30}
                )
                self.assertEqual(state["document"]["groups"], [group])
                track = next(
                    track
                    for track in state["document"]["animation"]["content"]
                    if track["id"] == preview["track"]
                )
                self.assertEqual(track["target"], {"group": group["id"], "property": channel})
                self.assertEqual(track["interpolation"], "linear")
                self.assertEqual(
                    track["keyframes"], [{"id": preview["keyframe"], "tick": 0, "value": value}]
                )
        self.assertEqual(len(self.studio.store.revisions), 4)

    def test_invalid_requests_keep_accepted_state_and_current_preview(self) -> None:
        base, group_id = self.open_demo()
        fields = {"group_id": group_id, "property": "translate.x"}
        pending = self.action(CREATE, **fields)
        for invalid in (
            {"property": "translate.y"},
            {"property": "rotation_degrees"},
            {"property": "scale"},
            {"property": "origin.x"},
            {"group_id": "group:missing"},
            {"group_id": None},
            {"value": None},
            {"value": True},
            {"value": "0.25"},
            {"value": float("inf")},
            {"value": float("nan")},
            {"interpolation": "hold"},
            {"tick": True},
            {"tick": -1},
            {"tick": 1_000_001},
            {"track": "track:client"},
            {"track_id": "track:client"},
            {"keyframe": "keyframe:client"},
            {"keyframe_id": "keyframe:client"},
            {"initial_tick": 3},
            {"timebase": {"ticks_per_second": 30}},
            {"ticks_per_second": 30},
        ):
            with self.subTest(invalid=invalid):
                self.action(CREATE, status=400, **(fields | invalid))
        for body in ({"group_id": group_id}, {"property": "translate.x"}):
            self.action(CREATE, status=400, **body)
        self.assertEqual(self.request({"action": CREATE, **fields})[0], 400)
        self.action(CREATE, status=400, revision=True, **fields)
        self.action(CREATE, status=409, revision="revision:stale", **fields)
        self.assertEqual(self.state(), pending)
        self.assert_accepted_state(pending, base)
        self.assertEqual(set(self.studio.store.revisions), {base["revision"]})

    def test_group_requires_an_existing_static_transform(self) -> None:
        document = load_document(SPEC_EXAMPLE)
        group = document["groups"][0]
        del group["transform"]
        document["animation"]["content"] = []
        base = self.action("open", document=document)
        self.assertEqual(base["groupTrackTargets"], {})
        self.action(CREATE, group_id=group["id"], property="translate.x", status=400)
        self.assertEqual(self.state(), base)
        self.assertEqual(set(self.studio.store.revisions), {base["revision"]})

    def test_public_open_rejects_both_runtime_permission_actions(self) -> None:
        base, group_id = self.open_demo()
        pending = self.action(CREATE, group_id=group_id, property="translate.x")
        snapshot = self.studio_snapshot()
        for action in ("create_group_transform_track", "add_keyframe"):
            with self.subTest(action=action):
                document = load_document(SPEC_EXAMPLE)
                document["edit_permissions"] = [
                    {
                        "id": "permission:deny-authoring",
                        "actor": "editor:studio",
                        "effect": "deny",
                        "actions": [action],
                        "targets": ["*"],
                    }
                ]
                rejected = self.action("open", document=document, status=400)
                self.assertIn("edit_permissions", rejected["error"])
                self.assertEqual(self.studio_snapshot(), snapshot)
                self.assertEqual(self.state(), pending)
        self.assertEqual(self.studio.head, base["revision"])

    def test_first_keyframe_policy_denial_leaves_the_dag_intact(self) -> None:
        document = load_document(SPEC_EXAMPLE)
        document["animation"]["content"] = []
        document["edit_permissions"] = [
            {
                "id": "permission:deny-first-keyframe",
                "actor": "editor:studio",
                "effect": "deny",
                "actions": ["add_keyframe"],
                "targets": ["*"],
            }
        ]
        # The frozen interchange schema omits this Core-supported action. Load a
        # runtime-valid snapshot, then exercise the real policy at the HTTP seam.
        with patch("svm.studio._validate_schema"):
            base = self.action("open", document=document)
        fields = {"group_id": document["groups"][0]["id"], "property": "scale"}
        snapshot = self.studio_snapshot()
        self.action(CREATE, **fields, status=403)
        self.assertEqual(self.studio_snapshot(), snapshot)
        self.assertEqual(self.state(), base)
        # Stage a candidate on that same snapshot to isolate the acceptance check.
        with patch("svm.proposals.enforce_transaction_policies"):
            pending = self.action(CREATE, **fields)
        snapshot = self.studio_snapshot()
        self.action("accept-preview", preview=pending["preview"]["id"], status=403)
        self.assertEqual(self.studio_snapshot(), snapshot)
        self.assertEqual(self.state(), pending)
        self.assertEqual(set(self.studio.store.revisions), {base["revision"]})

    def test_failed_acceptance_leaves_the_dag_and_candidate_intact(self) -> None:
        base, group_id = self.open_demo()
        pending = self.action(CREATE, group_id=group_id, property="translate.x")
        preview_id = pending["preview"]["id"]

        def deny_track(document: dict[str, Any], actor: str, transaction: Any) -> None:
            self.assertEqual(document, base["document"])
            self.assertEqual(actor, "editor:studio")
            self.assertEqual(
                resolve_transaction_intents(transaction)[0],
                ("create_group_transform_track", group_id, "translate.x"),
            )
            raise PolicyEnforcementError("policy fixture denies group track creation")

        # A create-specific rule is outside the frozen permission vocabulary.
        # Exercise denial propagation at the existing Proposal Policy seam.
        snapshot = self.studio_snapshot()
        with patch("svm.proposals.enforce_transaction_policies", side_effect=deny_track):
            self.action(CREATE, group_id=group_id, property="translate.x", status=403)
            self.assertEqual(self.studio_snapshot(), snapshot)
            self.action("accept-preview", preview=preview_id, status=403)
            self.assertEqual(self.studio_snapshot(), snapshot)
        self.assertEqual(self.state(), pending)
        self.assertEqual(set(self.studio.store.revisions), {base["revision"]})

        with patch.object(self.studio, "_render", side_effect=ValueError("render fixture fails")):
            self.action("accept-preview", preview=preview_id, status=400)
        self.assertEqual(self.state(), pending)
        self.assertEqual(set(self.studio.store.revisions), {base["revision"]})
        self.action("accept-preview", preview=preview_id)
        self.assertEqual(len(self.studio.store.revisions), 2)

    def test_candidate_replacement_cancellation_and_racing_accepts(self) -> None:
        base, group_id = self.open_demo()
        fields = {"group_id": group_id, "property": "translate.x", "value": 0.25}
        first = self.action(CREATE, **fields)["preview"]
        second = self.action(CREATE, tick=24, **fields)["preview"]
        self.assertNotEqual(first["id"], second["id"])
        self.assertEqual(first["track"], second["track"])
        self.assertEqual(first["keyframe"], second["keyframe"])
        self.action("clear-preview", status=400)
        self.action("clear-preview", preview=first["id"], status=409)
        self.action("accept-preview", preview=first["id"], status=409)
        self.assertEqual(self.state()["preview"]["id"], second["id"])
        cleared = self.action("clear-preview", preview=second["id"])
        self.assert_accepted_state(cleared, base)
        self.assertIsNone(cleared["preview"])
        self.assertEqual(set(self.studio.store.revisions), {base["revision"]})
        self.action("clear-preview", preview=second["id"], status=409)
        self.action("accept-preview", preview=second["id"], status=409)

        def race(*requests: dict[str, Any]) -> list[tuple[int, dict[str, Any]]]:
            start = threading.Barrier(len(requests))

            def send(payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
                start.wait(timeout=5)
                return self.request(payload)

            with ThreadPoolExecutor(max_workers=len(requests)) as executor:
                return list(executor.map(send, requests))

        previous = self.action(CREATE, **fields)["preview"]
        revision = base["revision"]
        (replacement_status, replacement), (clear_status, _) = race(
            {"action": CREATE, "revision": revision, **fields},
            {"action": "clear-preview", "revision": revision, "preview": previous["id"]},
        )
        self.assertEqual(replacement_status, 200)
        self.assertIn(clear_status, {200, 409})
        preview = replacement["preview"]
        self.assertNotEqual(preview["id"], previous["id"])
        self.assertEqual(self.state()["preview"]["id"], preview["id"])

        request = {"action": "accept-preview", "revision": revision, "preview": preview["id"]}
        self.assertEqual(sorted(status for status, _ in race(request, request)), [200, 409])
        self.assertEqual(len(self.studio.store.revisions), 2)
        self.action("accept-preview", preview=preview["id"], status=409)

    def test_history_and_reopening_invalidate_current_candidate(self) -> None:
        document = load_document(SPEC_EXAMPLE)
        group_id = document["groups"][0]["id"]
        document["animation"]["content"] = []
        del document["animation"]["timebase"]
        base = self.action("open", document=document)
        fields = {"group_id": group_id, "property": "translate.x"}
        preview = self.action(CREATE, **fields)["preview"]
        accepted = self.action("accept-preview", preview=preview["id"])
        self.assertEqual(accepted["document"]["animation"]["timebase"], {"ticks_per_second": 24})
        before_undo = self.action(CREATE, group_id=group_id, property="scale")["preview"]
        self.assertIsNone(self.action("undo")["preview"])
        self.action("accept-preview", preview=before_undo["id"], status=409)
        before_redo = self.action(CREATE, **fields)["preview"]
        redone = self.action("redo")
        self.assertEqual(redone["revision"], accepted["revision"])
        self.assertIsNone(redone["preview"])
        self.action("accept-preview", preview=before_redo["id"], status=409)

        self.action("undo")
        branch = self.action(CREATE, value=0.25, **fields)["preview"]
        sibling = self.action("accept-preview", preview=branch["id"])
        self.assertFalse(sibling["redo"])
        self.assertNotEqual(sibling["revision"], accepted["revision"])
        self.assertEqual(len(self.studio.store.revisions), 3)
        for child in (accepted, sibling):
            self.assertEqual(
                self.studio.store.revisions[child["revision"]].parent_ids, (base["revision"],)
            )

        self.action("undo")
        before_open = self.action(CREATE, **fields)["preview"]
        reopened = self.action("open", document=document)
        self.assertEqual(reopened["revision"], base["revision"])
        self.assertIsNone(reopened["preview"])
        after_open = self.action(CREATE, tick=24, **fields)["preview"]
        self.assertNotEqual(after_open["id"], before_open["id"])
        self.assertEqual(after_open["track"], before_open["track"])
        self.assertEqual(after_open["keyframe"], before_open["keyframe"])
        self.action("accept-preview", preview=before_open["id"], status=409)
        self.assertEqual(self.state()["preview"]["id"], after_open["id"])
        repeated = self.action("accept-preview", preview=after_open["id"], tick=48)
        self.assertEqual(repeated["revision"], accepted["revision"])

    def test_anchored_and_ordinary_previews_share_the_active_slot(self) -> None:
        base, group_id = self.open_demo()
        track = next(
            track
            for track in base["document"]["animation"]["content"]
            if track["target"] == {"group": group_id, "property": "translate.y"}
        )
        keyframe = track["keyframes"][0]
        fields = {"tick": keyframe["tick"], "track": track["id"], "value": keyframe["value"] + 0.1}
        ordinary = self.action(CREATE, group_id=group_id, property="translate.x")["preview"]
        anchored = self.action("preview-keyframe", **fields)["preview"]
        self.assertEqual(anchored["track"], track["id"])
        self.assertEqual(anchored["keyframe"], keyframe["id"])
        self.action("accept-preview", preview=ordinary["id"], status=409)
        self.assertIsNone(self.action("clear-preview")["preview"])
        anchored = self.action("preview-keyframe", **fields)["preview"]
        self.action(CREATE, group_id=group_id, property="rotation_degrees", status=400)
        self.assertEqual(self.state()["preview"]["id"], anchored["id"])
        with patch.object(
            ProposalAcceptor,
            "accept_anchored",
            autospec=True,
            side_effect=ProposalAcceptor.accept_anchored,
        ) as accept_anchored:
            edited = self.action("accept-preview", tick=keyframe["tick"], preview=anchored["id"])
            accept_anchored.assert_called_once()
        self.assertEqual(edited["svg"], anchored["svg"])
        self.assertEqual(edited["motionValues"][track["id"]], fields["value"])
        self.assertEqual(len(self.studio.store.revisions), 2)

    def test_history_prepares_evaluation_and_projection_before_checkout(self) -> None:
        base, group_id = self.open_demo()
        fields = {"group_id": group_id, "property": "translate.x"}
        pending = self.action(CREATE, **fields)
        accepted = self.action("accept-preview", preview=pending["preview"]["id"])
        track = next(
            track
            for track in base["document"]["animation"]["content"]
            if track["target"] == {"group": group_id, "property": "translate.y"}
        )
        for action, target in (("undo", base), ("redo", accepted)):
            with self.subTest(action=action):
                if action == "undo":
                    self.action(
                        "preview-keyframe",
                        track=track["id"],
                        value=track["keyframes"][0]["value"] + 1,
                    )
                else:
                    self.action(CREATE, **fields)
                snapshot = self.studio_snapshot()
                for owner, method in (
                    (MotionEvaluator, "evaluate"),
                    (self.studio, "_render"),
                    (self.studio, "_project"),
                ):
                    with self.subTest(method=method):
                        with patch.object(owner, method, side_effect=ValueError(method)):
                            self.action(action, tick=18, status=400)
                        self.assertEqual(self.studio_snapshot(), snapshot)
                updated = self.action(action, tick=18)
                self.assertEqual(updated["revision"], target["revision"])
                self.assertEqual(updated["document"], target["document"])
                self.assertIsNone(updated["preview"])
                self.assertEqual(dict(self.studio.store.revisions), snapshot[4])

    def test_scale_rejects_tick_24_counterexample_before_preview_and_accept(self) -> None:
        document = load_document(DEMO)
        group = next(
            group for group in document["groups"] if "entity:signal-left" in group["members"]
        )
        group_id = group["id"]
        group["transform"]["origin"] = [3, 0]
        tracks = document["animation"]["content"]
        tracks[:] = [
            track for track in tracks if track["target"] != {"group": group_id, "property": "scale"}
        ]
        rotation = next(
            track
            for track in tracks
            if track["target"] == {"group": group_id, "property": "rotation_degrees"}
        )
        for frame in rotation["keyframes"]:
            frame["value"] = 0 if frame["tick"] == 0 else 45
        self.action("open", document=document)
        pending = self.action(CREATE, group_id=group_id, property="translate.x")
        snapshot = self.studio_snapshot()
        fields = {"group_id": group_id, "property": "scale"}
        self.action(CREATE, **fields, value=7e307, tick=24, status=400)
        self.assertEqual(self.studio_snapshot(), snapshot)
        self.assertEqual(self.state(), pending)

        # Model a candidate staged by the earlier implementation. Tick 24
        # alone actually renders, so acceptance needs its own envelope check.
        unsafe = self.studio.session.prepare_group_track(group_id, "scale", ACTOR, value=7e307)
        self.studio._render(unsafe.scene(24), self.studio.box)
        with self.assertRaises(ValueError):
            self.studio._render(unsafe.scene(0), self.studio.box)
        self.studio.session.set_studio_preview(unsafe)
        snapshot = self.studio_snapshot()
        self.action("accept-preview", preview=unsafe.preview_id, tick=24, status=400)
        self.assertEqual(self.studio_snapshot(), snapshot)

        valid = self.action(CREATE, **fields, value=2.5, tick=24)["preview"]
        accepted = self.action("accept-preview", preview=valid["id"], tick=24)
        box = self.studio.box
        ticks = (0, 12, 24, 48)
        svgs = [self.studio._render(self.studio.session.studio_scene(tick), box) for tick in ticks]
        saved = json.loads(json.dumps(accepted["document"]))
        self.action("open", document=saved)
        reopened = [
            self.studio._render(self.studio.session.studio_scene(tick), box) for tick in ticks
        ]
        self.assertEqual(reopened, svgs)

    def test_scale_accounts_for_camera_keyframes_away_from_the_preview_tick(self) -> None:
        document = load_document(SPEC_EXAMPLE)
        group_id = document["groups"][0]["id"]
        document["animation"]["semantics_version"] = "svm-motion@0.6"
        document["animation"]["content"] = [
            {
                "id": "track:camera-scale",
                "target": {"camera": "presentation", "property": "scale"},
                "value_type": "number",
                "interpolation": "ease-in-out",
                "keyframes": [
                    {"id": "keyframe:camera-start", "tick": 0, "value": 1},
                    {"id": "keyframe:camera-end", "tick": 48, "value": 1e150},
                ],
            }
        ]
        document["presentation"]["camera"] = {
            "position": [3, 0],
            "scale": 1,
            "rotation_degrees": 45,
        }
        self.action("open", document=document)
        fields = {"group_id": group_id, "property": "scale"}
        snapshot = self.studio_snapshot()
        self.action(CREATE, **fields, value=1e160, status=400)
        self.assertEqual(self.studio_snapshot(), snapshot)
        preview = self.action(CREATE, **fields, value=2.5)["preview"]
        self.action("accept-preview", preview=preview["id"])
        snapshot = self.studio_snapshot()
        self.action("track-keyframe", track=preview["track"], value=1e160, status=400)
        self.assertEqual(self.studio_snapshot(), snapshot)
        self.assertIn('data-svm-quality="FINAL"', self.state(48)["svg"])

    def test_move_writes_only_the_changed_satellite_axes(self) -> None:
        for tick, x, y, expected in (
            (48, 510, 346, (SetKeyframeValueChange,)),
            (48, 400, 400, (SetKeyframeValueChange,)),
            (48, 510, 400, (SetKeyframeValueChange, SetKeyframeValueChange)),
            (36, 516, 305.5, (AddKeyframeChange,)),
        ):
            with self.subTest(tick=tick, x=x, y=y):
                base = self.action("demo")
                store = self.studio.store
                with patch.object(store, "commit", wraps=store.commit) as commit:
                    moved = self.action("move", operation="op:satellite", tick=tick, x=x, y=y)
                commit.assert_called_once()
                changes = commit.call_args.args[1].changes
                self.assertEqual(tuple(type(change) for change in changes), expected)
                self.assertEqual(len(store.revisions), 2)
                self.assertEqual(store.revisions[moved["revision"]].parent_ids, (base["revision"],))
                self.assertEqual(
                    moved["motionValues"], {"track:satellite-cx": x, "track:satellite-cy": y}
                )

    def test_move_static_axis_and_zero_axes_keep_transaction_granularity(self) -> None:
        base, group_id = self.open_demo()
        operation = next(
            op
            for op in base["document"]["construction"]["operations"]
            if op["type"] == "CreateRectangle"
        )
        x, y = (operation["parameters"][prop] for prop in ("x", "y"))
        store = self.studio.store
        with patch.object(store, "commit", wraps=store.commit) as commit:
            self.action("move", operation=operation["id"], x=x + 1, y=y)
        commit.assert_called_once()
        self.assertEqual(
            commit.call_args.args[1].changes,
            (SetOperationParameterChange(operation["id"], "x", x + 1),),
        )
        self.action("undo")
        pending = self.action(CREATE, group_id=group_id, property="translate.x")
        snapshot = self.studio_snapshot()
        with patch.object(store, "commit", wraps=store.commit) as commit:
            no_op = self.action("move", operation=operation["id"], x=float(x), y=float(y))
        commit.assert_not_called()
        self.assertEqual(no_op, pending)
        self.assertEqual(self.studio_snapshot(), snapshot)

    def test_group_translation_rejects_reopen_and_neighbor_overflow(self) -> None:
        for interior in (False, True):
            with self.subTest(interior=interior):
                document = load_document(SPEC_EXAMPLE)
                document["groups"][0]["transform"].update(origin=[2, 0], scale=6e307)
                tracks = {
                    track["target"]["property"]: track for track in document["animation"]["content"]
                }
                translation, rotation = tracks["translate.x"], tracks["rotation_degrees"]
                indices = (0, 2) if interior else (2,)
                translation["keyframes"] = [
                    dict(translation["keyframes"][index], value=0) for index in indices
                ]
                keys = ((0, 0), (24, 0), (25, 180)) if interior else ((0, 180), (24, 0), (48, 0))
                for frame, (tick, value) in zip(rotation["keyframes"], keys, strict=True):
                    frame.update(tick=tick, value=value)
                document["animation"]["content"] = [translation, rotation]
                self.action("open", document=document)
                pending = self.action(
                    CREATE, group_id=document["groups"][0]["id"], property="translate.y", tick=24
                )
                unsafe = self.studio.session.prepare_group_keyframe(
                    translation["id"], 24, 1e308, ACTOR
                )
                self.studio._render(unsafe.scene(24), self.studio.box)
                bad_tick = 25 if interior else 0
                if interior:
                    self.studio._render(unsafe.scene(0), self.studio.box)
                with self.assertRaises(ValueError):
                    self.studio._render(unsafe.scene(bad_tick), self.studio.box)
                snapshot = self.studio_snapshot()
                if not interior:
                    self.action("open", document=unsafe.document, status=400)
                self.action(
                    "preview-add-group-keyframe",
                    track=translation["id"],
                    tick=24,
                    value=1e308,
                    status=400,
                )
                self.assertEqual(self.studio_snapshot(), snapshot)
                self.assertEqual(self.state(24)["preview"], pending["preview"])

                self.studio.session.set_studio_preview(unsafe)
                snapshot = self.studio_snapshot()
                self.action("accept-preview", preview=unsafe.preview_id, tick=24, status=400)
                self.assertEqual(self.studio_snapshot(), snapshot)

    def test_group_keyframe_range_excludes_unrelated_animated_construction(self) -> None:
        document = load_document(SPEC_EXAMPLE)
        _shape(
            "unrelated",
            "Unrelated",
            "CreateRectangle",
            {"x": 1, "y": 1, "width": 2, "height": 2},
            "#112233",
        ).apply(document)
        construction = document["construction"]
        construction["operations"].append(
            {
                "id": "op:unrelated-transform",
                "type": "Transform",
                "inputs": {"geometry": "op:unrelated.geometry"},
                "parameters": {"matrix": [1, 0, 0, 1, 0, 0]},
            }
        )
        construction["output_bindings"][-1]["slot"] = "op:unrelated-transform.geometry"
        document["animation"]["content"].append(
            {
                "id": "track:unrelated-x",
                "target": {"operation": "op:unrelated", "parameter": "x"},
                "value_type": "number",
                "keyframes": [
                    {"id": "keyframe:unrelated-start", "tick": 0, "value": 1},
                    {"id": "keyframe:unrelated-end", "tick": 48, "value": 3},
                ],
            }
        )
        self.action("open", document=document)
        pending = self.action(
            "preview-add-group-keyframe", track="track:group-rotation", tick=12, value=7
        )["preview"]
        accepted = self.action("accept-preview", preview=pending["id"], tick=18)
        self.assertEqual(accepted["document"]["construction"], construction)
        reopened = self.action("open", document=accepted["document"])
        self.assertEqual(reopened["document"], accepted["document"])

    def test_group_keyframes_keep_static_paths_editable_and_reopenable(self) -> None:
        for wrapped in (False, True):
            with self.subTest(wrapped=wrapped):
                document = group_with_static_path(wrapped=wrapped)
                self.action("open", document=document)
                for track, value in (("translate-x", 2), ("translate-y", -2), ("rotation", 10)):
                    pending = self.action(
                        "preview-add-group-keyframe",
                        track=f"track:group-{track}",
                        tick=12,
                        value=value,
                    )["preview"]
                    accepted = self.action("accept-preview", preview=pending["id"], tick=12)
                self.action(
                    "preview-add-group-keyframe",
                    track="track:group-scale",
                    tick=12,
                    value=2,
                    status=400,
                )
                self.action("open", document=accepted["document"])
                self.assertEqual(self.state(12)["svg"], accepted["svg"])

    def test_static_path_range_still_rejects_unsafe_group_transform(self) -> None:
        document = group_with_static_path(wrapped=True)
        document["groups"][0]["transform"].update(origin=[2, 0], scale=6e307)
        tracks = {track["target"]["property"]: track for track in document["animation"]["content"]}
        translation, rotation = tracks["translate.x"], tracks["rotation_degrees"]
        translation["keyframes"] = [dict(frame, value=0) for frame in translation["keyframes"][::2]]
        for frame, (tick, value) in zip(
            rotation["keyframes"], [(0, 0), (24, 0), (25, 180)], strict=True
        ):
            frame.update(tick=tick, value=value)
        document["animation"]["content"] = [translation, rotation]
        self.action("open", document=document)
        candidate = self.studio.session.prepare_group_keyframe(translation["id"], 24, 1e308, ACTOR)
        self.studio._render(candidate.scene(24), self.studio.box)
        with self.assertRaises(ValueError):
            self.studio._render(candidate.scene(25), self.studio.box)
        snapshot = self.studio_snapshot()
        self.action(
            "preview-add-group-keyframe", track=translation["id"], tick=24, value=1e308, status=400
        )
        self.assertEqual(self.studio_snapshot(), snapshot)
        self.studio.session.set_studio_preview(candidate)
        snapshot = self.studio_snapshot()
        self.action("accept-preview", preview=candidate.preview_id, tick=24, status=400)
        self.assertEqual(self.studio_snapshot(), snapshot)

    def test_group_keyframe_keeps_members_with_animated_construction_editable(self) -> None:
        for wrapper in ("Transform", "Clip"):
            with self.subTest(wrapper=wrapper):
                document = load_document(SPEC_EXAMPLE)
                construction = document["construction"]
                inputs = {"geometry": "op:block-a.geometry"}
                params = {"matrix": [1, 0, 0, 1, 0, 0]}
                if wrapper == "Clip":
                    construction["operations"].append(
                        {
                            "id": "op:clip-window",
                            "type": "CreateRectangle",
                            "inputs": {},
                            "parameters": {"x": -2, "y": -2, "width": 4, "height": 4},
                        }
                    )
                    inputs = {"content": "op:block-a.geometry", "clip": "op:clip-window.geometry"}
                    params = {}
                construction["operations"].append(
                    {
                        "id": "op:wrap-member",
                        "type": wrapper,
                        "inputs": inputs,
                        "parameters": params,
                    }
                )
                binding = next(
                    item
                    for item in construction["output_bindings"]
                    if item["entity"] == "entity:block-a"
                )
                binding["slot"] = "op:wrap-member.geometry"
                document["animation"]["content"].append(
                    {
                        "id": "track:member-x",
                        "target": {"operation": "op:block-a", "parameter": "x"},
                        "value_type": "number",
                        "keyframes": [
                            {"id": "keyframe:member-start", "tick": 0, "value": -0.5},
                            {"id": "keyframe:member-end", "tick": 48, "value": 0.3},
                        ],
                    }
                )
                self.action("open", document=document)
                pending = self.action(
                    "preview-add-group-keyframe", track="track:group-rotation", tick=12, value=10
                )["preview"]
                accepted = self.action("accept-preview", preview=pending["id"], tick=18)
                self.assertEqual(accepted["document"]["construction"], construction)
                self.action("open", document=accepted["document"])
                self.assertEqual(self.state(18)["svg"], accepted["svg"])

    def test_group_keyframe_rejects_camera_composition_overflow_at_later_tick(self) -> None:
        document = load_document(SPEC_EXAMPLE)
        animation = document["animation"]
        animation["semantics_version"] = "svm-motion@0.6"
        document["presentation"]["camera"] = {"position": [0, 0], "rotation_degrees": 0, "scale": 1}
        animation["content"].append(
            {
                "id": "track:camera-scale",
                "target": {"camera": "presentation", "property": "scale"},
                "value_type": "number",
                "keyframes": [
                    {"id": f"keyframe:camera-{tick}", "tick": tick, "value": value}
                    for tick, value in ((0, 1), (12, 1), (13, 1e200))
                ],
            }
        )
        self.action("open", document=document)
        track_id = "track:group-translate-x"
        candidate = self.studio.session.prepare_group_keyframe(track_id, 12, 1e120, ACTOR)
        self.studio._render(candidate.scene(12), self.studio.box)
        scene = candidate.scene(13)
        camera = scene.camera_transform
        assert camera is not None
        transformed = scene.entities[0].geometry["matrix"]
        self.assertEqual(camera[0] * transformed[4], float("inf"))
        snapshot = self.studio_snapshot()
        self.action("preview-add-group-keyframe", track=track_id, tick=12, value=1e120, status=400)
        self.assertEqual(self.studio_snapshot(), snapshot)
        self.studio.session.set_studio_preview(candidate)
        snapshot = self.studio_snapshot()
        self.action("accept-preview", preview=candidate.preview_id, tick=12, status=400)
        self.assertEqual(self.studio_snapshot(), snapshot)


if __name__ == "__main__":
    unittest.main()
