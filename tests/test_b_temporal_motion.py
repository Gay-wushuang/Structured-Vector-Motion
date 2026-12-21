from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path
from typing import Any

from svm import (
    AdapterRequest,
    AppendReferencesChange,
    ArtifactKind,
    ArtifactStore,
    MotionEvaluator,
    ProposalAcceptor,
    RevisionStore,
    Transaction,
)
from svm.adapters import (
    MultiGapTemporalIdentityPromotionAdapter,
    ObservedSimilarityMotionAdapter,
    ObservedTranslationMotionAdapter,
    TemporalCorrespondenceAdapter,
    TemporalCorrespondenceError,
    TemporalIdentityPromotionAdapter,
    TemporalIdentityPromotionError,
    TemporalMotionTargetBindingAdapter,
    TemporalMotionTargetBindingError,
)
from svm.adapters.temporal_correspondence import (
    OBSERVATION_MEDIA_TYPE,
    OBSERVATION_MEDIA_TYPE_V2,
)
from svm.evaluator import canonical_bytes
from svm.temporal_evidence import (
    OCCLUDED,
    UNKNOWN,
    ObservationBinding,
    TemporalEvidenceError,
    VisibilityDeclaration,
    build_identity_evidence,
    build_temporal_evidence,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "b_temporal_motion"
EMPTY_DOCUMENT = ROOT / "examples" / "005-empty-canvas.svm.json"
GROUP_MOTION_DOCUMENT = ROOT / "examples" / "023-group-transform-motion.svm.json"
GROUP_DOCUMENT = ROOT / "examples" / "022-group-transform.svm.json"
GROUP = "group:" + "1" * 64
IDENTITY = "temporal-identity:" + "5" * 64


def load_fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def empty_environment() -> tuple[RevisionStore, ArtifactStore]:
    document = json.loads(EMPTY_DOCUMENT.read_text(encoding="utf-8"))
    return RevisionStore.create(document), ArtifactStore()


def frame_primitives(fixture: dict[str, Any]) -> dict[int, list[dict[str, Any]]]:
    return {frame["tick"]: frame["primitives"] for frame in fixture["frames"]}


def observation_payload(
    fixture: dict[str, Any], source_tick: int, target_tick: int
) -> tuple[dict[str, Any], str]:
    frames = frame_primitives(fixture)
    schema = fixture["observation_schema"]
    media_type = (
        OBSERVATION_MEDIA_TYPE_V2
        if schema == "svm-primitive-observations-0.2"
        else OBSERVATION_MEDIA_TYPE
    )
    payload = {
        "schema_version": schema,
        "canvas": fixture["canvas"],
        "frames": [
            {"tick": source_tick, "primitives": copy.deepcopy(frames[source_tick])},
            {"tick": target_tick, "primitives": copy.deepcopy(frames[target_tick])},
        ],
    }
    return payload, media_type


def request(
    store: RevisionStore,
    artifact_ids: tuple[str, ...] = (),
    options: dict[str, Any] | None = None,
) -> AdapterRequest:
    assert store.head is not None
    return AdapterRequest.from_store(
        store,
        store.head,
        ("document",),
        artifact_ids=artifact_ids,
        options=options,
    )


def attach_reference(store: RevisionStore, snapshot: Any) -> None:
    assert store.head is not None
    document = store.get_document(store.head)
    if any(item["id"] == snapshot.artifact_id for item in document.get("references", [])):
        return
    digest = snapshot.artifact_id.rsplit(":", 1)[-1][:16]
    store.commit(
        store.head,
        Transaction(
            f"transaction:b-temporal-observation:{digest}",
            (AppendReferencesChange((snapshot.document_reference(),)),),
        ),
    )


def accept_r0(
    store: RevisionStore,
    artifacts: ArtifactStore,
    fixture: dict[str, Any],
    source_tick: int,
    target_tick: int,
    *,
    attach_observation: bool = False,
) -> tuple[str, dict[str, Any], str]:
    payload, media_type = observation_payload(fixture, source_tick, target_tick)
    observation = artifacts.import_bytes(
        canonical_bytes(payload),
        media_type=media_type,
        kind=ArtifactKind.REFERENCE,
        provenance={"provider": "fixture:b-temporal-motion@0.1"},
    )
    if attach_observation:
        attach_reference(store, observation)
    proposal = TemporalCorrespondenceAdapter().propose(
        request(store, (observation.artifact_id,)), artifacts
    )
    ProposalAcceptor().accept(store, proposal, artifacts)
    evidence_id = proposal.preview_artifacts[0].artifact_id
    return evidence_id, json.loads(artifacts.get(evidence_id).content), observation.artifact_id


def promoted_inference(payload: dict[str, Any]) -> dict[str, Any]:
    supported = [item for item in payload["candidates"] if item["status"] == "SUPPORTED"]
    if len(supported) != 1:
        raise AssertionError("Fixture pair must have exactly one SUPPORTED correspondence")
    return supported[0]


def promote(
    store: RevisionStore,
    artifacts: ArtifactStore,
    evidence_id: str,
    inference_id: str,
) -> tuple[Any, dict[str, Any]]:
    proposal = TemporalIdentityPromotionAdapter().propose(
        request(store, (evidence_id,), {"inference_ids": [inference_id]}), artifacts
    )
    revision = ProposalAcceptor().accept(store, proposal, artifacts)
    return proposal, store.get_document(revision.revision_id)


def declarations_from_fixture(fixture: dict[str, Any]) -> list[VisibilityDeclaration]:
    return [
        VisibilityDeclaration(
            tick=item["tick"],
            status=item["status"],
            reason=item["reason"],
            occluder_reference=item.get("occluder_reference"),
        )
        for item in fixture.get("visibility", [])
    ]


def subject_bindings(fixture: dict[str, Any]) -> list[ObservationBinding]:
    bindings = []
    for frame in fixture["frames"]:
        subject = [item for item in frame["primitives"] if "subject" in item["observation_id"]]
        if len(subject) != 1:
            raise AssertionError("Fixture frame must contain exactly one subject primitive")
        bindings.append(ObservationBinding(frame["tick"], subject[0]["observation_id"]))
    return bindings


def max_missing_run(schedule: list[int], missing: list[int]) -> int:
    longest = 0
    current = 0
    missing_set = set(missing)
    for tick in schedule:
        if tick in missing_set:
            current += 1
            longest = max(longest, current)
        else:
            current = 0
    return longest


def promote_multi_gap(
    store: RevisionStore,
    artifacts: ArtifactStore,
    fixture: dict[str, Any],
    missing_ticks: list[int],
) -> tuple[dict[str, Any], dict[str, Any], str, list[str], list[str]]:
    schedule = fixture["schedule"]
    observed = [tick for tick in schedule if tick not in missing_ticks]
    evidence_ids: list[str] = []
    inference_ids: list[str] = []
    for source_tick, target_tick in zip(observed[:-1], observed[1:], strict=True):
        evidence_id, payload, _ = accept_r0(
            store,
            artifacts,
            fixture,
            source_tick,
            target_tick,
            attach_observation=True,
        )
        candidate = promoted_inference(payload)
        evidence_ids.append(evidence_id)
        inference_ids.append(candidate["inference_id"])
    proposal = MultiGapTemporalIdentityPromotionAdapter().propose(
        request(
            store,
            tuple(evidence_ids),
            {
                "inference_ids": inference_ids,
                "expected_tick_schedule": list(schedule),
                "missing_ticks": list(missing_ticks),
                "max_missing_occurrences": max(
                    len(missing_ticks), max_missing_run(schedule, missing_ticks)
                ),
            },
        ),
        artifacts,
    )
    revision = ProposalAcceptor().accept(store, proposal, artifacts)
    document = store.get_document(revision.revision_id)
    identity = next(
        item
        for item in document["temporal_identities"]
        if item["id"] == proposal.preview.temporal_identity_id
    )
    return (
        identity,
        document,
        proposal.preview_artifacts[0].artifact_id,
        evidence_ids,
        inference_ids,
    )


def binding_ticks(identity: dict[str, Any]) -> list[int]:
    return [binding["tick"] for binding in identity["bindings"]]


class TemporalEvidenceRecordTest(unittest.TestCase):
    def test_full_coverage_is_deterministic_and_order_independent(self) -> None:
        bindings = [
            ObservationBinding(24, "observation:subject-0024"),
            ObservationBinding(0, "observation:subject-0000"),
            ObservationBinding(12, "observation:subject-0012"),
        ]
        first = build_temporal_evidence("temporal-identity:fixture", [0, 12, 24], bindings)
        second = build_temporal_evidence(
            "temporal-identity:fixture", [0, 12, 24], list(reversed(bindings))
        )
        self.assertEqual(first.to_bytes(), second.to_bytes())
        self.assertEqual(first.report_id, second.report_id)
        self.assertEqual(first.payload["report_id"], first.report_id)
        coverage = first.payload["coverage"]
        self.assertEqual(coverage["status"], "FULLY_OBSERVED")
        self.assertEqual(coverage["observed_ticks"], [0, 12, 24])
        self.assertEqual(coverage["missing_ticks"], [])
        self.assertEqual(first.payload["failure_intervals"], [])
        self.assertEqual(first.payload["occlusion_intervals"], [])
        self.assertEqual(first.payload["abstentions"], [])

    def test_declared_occlusion_and_unknown_merge_into_one_failure_interval(self) -> None:
        declarations = [
            VisibilityDeclaration(12, OCCLUDED, "occluder-visible", "observation:occluder"),
            VisibilityDeclaration(24, UNKNOWN, "visibility-unresolved"),
            VisibilityDeclaration(36, OCCLUDED, "occluder-visible", "observation:occluder"),
        ]
        report = build_temporal_evidence(
            "temporal-identity:fixture",
            [0, 12, 24, 36, 48],
            [ObservationBinding(0, "observation:a"), ObservationBinding(48, "observation:b")],
            declarations,
        )
        self.assertEqual(len(report.payload["failure_intervals"]), 1)
        interval = report.payload["failure_intervals"][0]
        self.assertEqual((interval["first_tick"], interval["last_tick"]), (12, 36))
        self.assertEqual(interval["ticks"], [12, 24, 36])
        self.assertEqual(interval["status"], "MIXED")
        self.assertTrue(interval["bracketed"])
        self.assertEqual(interval["preceding_observation"]["tick"], 0)
        self.assertEqual(interval["following_observation"]["tick"], 48)
        self.assertEqual(
            [
                (item["first_tick"], item["last_tick"])
                for item in report.payload["occlusion_intervals"]
            ],
            [(12, 12), (36, 36)],
        )
        self.assertEqual(report.payload["coverage"]["interpolated_render_ticks"], [12, 24, 36])
        self.assertIn(
            {
                "scope": "failure",
                "reason": "mixed-failure-causes",
                "first_tick": 12,
                "last_tick": 36,
            },
            report.payload["abstentions"],
        )

    def test_missing_without_declaration_stays_unknown_and_never_occlusion(self) -> None:
        report = build_temporal_evidence(
            "temporal-identity:fixture",
            [0, 12, 24],
            [ObservationBinding(24, "observation:subject-0024")],
        )
        self.assertEqual(report.payload["coverage"]["status"], "SINGLE_OBSERVATION")
        self.assertEqual(report.payload["occlusion_intervals"], [])
        self.assertEqual(report.payload["coverage"]["unbracketed_missing_ticks"], [0, 12])
        self.assertEqual(report.payload["failure_intervals"][0]["status"], UNKNOWN)
        self.assertEqual(
            report.payload["abstentions"],
            [
                {"scope": "motion", "reason": "insufficient-observations"},
                {
                    "scope": "visibility",
                    "reason": "missing-cause-not-declared",
                    "ticks": [0, 12],
                },
                {
                    "scope": "interpolation",
                    "reason": "no-bracketing-observations",
                    "first_tick": 0,
                    "last_tick": 12,
                },
            ],
        )

    def test_interpolated_ticks_are_never_reported_as_observed(self) -> None:
        report = build_temporal_evidence(
            "temporal-identity:fixture",
            [0, 12, 24],
            [
                ObservationBinding(0, "observation:subject-0000"),
                ObservationBinding(24, "observation:subject-0024"),
            ],
            [VisibilityDeclaration(12, OCCLUDED, "occluder-visible")],
        )
        self.assertEqual([item["tick"] for item in report.payload["observed_bindings"]], [0, 24])
        self.assertEqual(report.payload["coverage"]["interpolated_render_ticks"], [12])
        self.assertEqual(
            [
                (item["first_tick"], item["last_tick"])
                for item in report.payload["occlusion_intervals"]
            ],
            [(12, 12)],
        )
        self.assertFalse(any(item["tick"] == 12 for item in report.payload["observed_bindings"]))

    def test_invalid_evidence_contracts_reject(self) -> None:
        identity = "temporal-identity:fixture"
        cases = [
            (
                "outside schedule",
                lambda: build_temporal_evidence(
                    identity, [0, 12], [ObservationBinding(24, "observation:late")]
                ),
            ),
            (
                "duplicate binding",
                lambda: build_temporal_evidence(
                    identity,
                    [0, 12],
                    [
                        ObservationBinding(0, "observation:a"),
                        ObservationBinding(0, "observation:b"),
                    ],
                ),
            ),
            (
                "visible without observation",
                lambda: build_temporal_evidence(
                    identity,
                    [0, 12],
                    [],
                    [VisibilityDeclaration(0, "VISIBLE", "declared")],
                ),
            ),
            (
                "observed cannot be occluded",
                lambda: build_temporal_evidence(
                    identity,
                    [0, 12],
                    [ObservationBinding(0, "observation:a")],
                    [VisibilityDeclaration(0, OCCLUDED, "occluder-visible")],
                ),
            ),
            (
                "duplicate declaration",
                lambda: build_temporal_evidence(
                    identity,
                    [0, 12],
                    [],
                    [
                        VisibilityDeclaration(0, UNKNOWN, "missing"),
                        VisibilityDeclaration(0, UNKNOWN, "missing"),
                    ],
                ),
            ),
            (
                "unsupported status",
                lambda: build_temporal_evidence(
                    identity, [0, 12], [], [VisibilityDeclaration(0, "INVISIBLE", "x")]
                ),
            ),
            (
                "missing reason",
                lambda: build_temporal_evidence(
                    identity, [0, 12], [], [VisibilityDeclaration(0, UNKNOWN, "")]
                ),
            ),
            (
                "occluder on unknown",
                lambda: build_temporal_evidence(
                    identity,
                    [0, 12],
                    [],
                    [VisibilityDeclaration(0, UNKNOWN, "missing", "observation:occluder")],
                ),
            ),
            (
                "empty schedule",
                lambda: build_temporal_evidence(identity, [], []),
            ),
            (
                "unsorted schedule",
                lambda: build_temporal_evidence(identity, [12, 0], []),
            ),
            (
                "empty identity",
                lambda: build_temporal_evidence("", [0], []),
            ),
        ]
        for label, call in cases:
            with self.subTest(label=label), self.assertRaises(TemporalEvidenceError):
                call()

    def test_identity_record_requires_exact_bindings(self) -> None:
        identity = {
            "id": "temporal-identity:fixture",
            "bindings": [{"tick": 0, "observation_id": "observation:a"}],
            "provenance": [],
        }
        report = build_identity_evidence(identity, [0, 12])
        self.assertEqual(report.payload["coverage"]["status"], "SINGLE_OBSERVATION")
        with self.assertRaises(TemporalEvidenceError):
            build_identity_evidence(
                {
                    "id": "temporal-identity:fixture",
                    "bindings": [
                        {
                            "tick": 0,
                            "observation_id": "observation:a",
                            "local_object_id": "object:01",
                        }
                    ],
                },
                [0, 12],
            )


class BTemporalMotionScenarioTest(unittest.TestCase):
    def test_normal_continuous_motion_requires_explicit_identity_and_translation_evidence(
        self,
    ) -> None:
        fixture = load_fixture("normal-continuous-motion")
        store, artifacts = empty_environment()
        pairs = list(zip(fixture["schedule"][:-1], fixture["schedule"][1:], strict=True))
        evidence_ids: list[str] = []
        inference_ids: list[str] = []
        for source_tick, target_tick in pairs:
            evidence_id, payload, _ = accept_r0(store, artifacts, fixture, source_tick, target_tick)
            candidate = promoted_inference(payload)
            expected = fixture["truth"]["displacement_per_pair"][f"{source_tick}->{target_tick}"]
            self.assertEqual(candidate["displacement"], expected)
            self.assertEqual(store.get_document(store.head).get("temporal_identities", []), [])
            evidence_ids.append(evidence_id)
            inference_ids.append(candidate["inference_id"])
        for evidence_id, inference_id in zip(evidence_ids, inference_ids, strict=True):
            _, document = promote(store, artifacts, evidence_id, inference_id)
        self.assertEqual(len(document["temporal_identities"]), 1)
        identity = document["temporal_identities"][0]
        self.assertEqual(binding_ticks(identity), fixture["truth"]["identity_binding_ticks"])
        report = build_identity_evidence(identity, fixture["schedule"])
        self.assertEqual(report.payload["coverage"]["status"], "FULLY_OBSERVED")
        self.assertEqual(report.payload["failure_intervals"], [])
        self.assertEqual(report.payload["occlusion_intervals"], [])
        self.assertEqual(report.payload["abstentions"], [])

        motion = ObservedTranslationMotionAdapter().propose(
            request(
                store,
                tuple(evidence_ids),
                {
                    "temporal_identity_id": identity["id"],
                    "inference_ids": inference_ids,
                },
            ),
            artifacts,
        )
        revision = ProposalAcceptor().accept(store, motion, artifacts)
        payload = json.loads(artifacts.get(motion.preview_artifacts[0].artifact_id).content)
        observed = {
            (item["source_tick"], item["target_tick"]): [
                item["translation"]["dx"],
                item["translation"]["dy"],
            ]
            for item in payload["intervals"]
        }
        expected = {
            (source_tick, target_tick): value
            for key, value in fixture["truth"]["displacement_per_pair"].items()
            for source_tick, target_tick in [tuple(int(part) for part in key.split("->"))]
        }
        self.assertEqual(observed, expected)
        after = store.get_document(revision.revision_id)
        self.assertEqual(after["animation"]["content"], [])
        self.assertEqual(after.get("groups", []), [])

    def test_repeated_content_and_local_ids_never_create_identity(self) -> None:
        fixture = load_fixture("repeated-content")
        store, artifacts = empty_environment()
        payload, media_type = observation_payload(fixture, 0, 12)
        duplicate = copy.deepcopy(payload)
        duplicate["frames"][1]["primitives"][0]["observation_id"] = duplicate["frames"][0][
            "primitives"
        ][0]["observation_id"]
        observation = artifacts.import_bytes(
            canonical_bytes(duplicate),
            media_type=media_type,
            kind=ArtifactKind.REFERENCE,
        )
        with self.assertRaisesRegex(TemporalCorrespondenceError, "duplicated"):
            TemporalCorrespondenceAdapter().propose(
                request(store, (observation.artifact_id,)), artifacts
            )
        for extra_field, value in (
            ("local_object_id", "object:01"),
            ("mask_digest", "sha256:" + "0" * 64),
        ):
            tampered = copy.deepcopy(payload)
            tampered["frames"][0]["primitives"][0][extra_field] = value
            observation = artifacts.import_bytes(
                canonical_bytes(tampered),
                media_type=media_type,
                kind=ArtifactKind.REFERENCE,
            )
            with (
                self.subTest(field=extra_field),
                self.assertRaisesRegex(TemporalCorrespondenceError, "invalid fields"),
            ):
                TemporalCorrespondenceAdapter().propose(
                    request(store, (observation.artifact_id,)), artifacts
                )

        evidence_id, evidence_payload, _ = accept_r0(store, artifacts, fixture, 0, 12)
        candidate = promoted_inference(evidence_payload)
        self.assertEqual(candidate["displacement"], [0, 0])
        document = store.get_document(store.head)
        self.assertEqual(document.get("temporal_identities", []), [])
        self.assertEqual(len(store.revisions), 2)
        _proposal, promoted = promote(store, artifacts, evidence_id, candidate["inference_id"])
        self.assertEqual(len(promoted["temporal_identities"]), 1)
        identity = promoted["temporal_identities"][0]
        self.assertEqual(binding_ticks(identity), [0, 12])
        self.assertEqual(len({item["observation_id"] for item in identity["bindings"]}), 2)

    def test_brief_disappearance_abstains_without_an_occlusion_declaration(self) -> None:
        fixture = load_fixture("brief-disappearance")
        report = build_temporal_evidence(
            "temporal-identity:fixture",
            fixture["schedule"],
            subject_bindings(fixture),
        )
        self.assertEqual(report.payload["coverage"]["status"], "PARTIALLY_OBSERVED")
        self.assertEqual(
            [
                (item["first_tick"], item["last_tick"])
                for item in report.payload["failure_intervals"]
            ],
            [(12, 12), (36, 36)],
        )
        self.assertEqual(report.payload["occlusion_intervals"], [])
        self.assertEqual([item["tick"] for item in report.payload["missing_ticks"]], [12, 36])
        self.assertTrue(
            all(
                item["status"] == UNKNOWN and not item["declared"]
                for item in report.payload["missing_ticks"]
            )
        )
        self.assertEqual(report.payload["coverage"]["interpolated_render_ticks"], [12, 36])
        self.assertIn(
            {
                "scope": "visibility",
                "reason": "missing-cause-not-declared",
                "ticks": [12, 36],
            },
            report.payload["abstentions"],
        )

    def test_multi_gap_identity_never_binds_or_invents_missing_ticks(self) -> None:
        fixture = load_fixture("brief-disappearance")
        store, artifacts = empty_environment()
        identity, document, policy_id, _evidence_ids, _inference_ids = promote_multi_gap(
            store, artifacts, fixture, [12, 36]
        )
        self.assertEqual(binding_ticks(identity), fixture["truth"]["identity_binding_ticks"])
        self.assertEqual({binding["tick"] for binding in identity["bindings"]}, {0, 24, 48})
        policy = json.loads(artifacts.get(policy_id).content)
        self.assertEqual(policy["missing_ticks"], [12, 36])
        self.assertEqual(policy["observed_ticks"], [0, 24, 48])
        self.assertEqual(document["animation"]["content"], [])
        report = build_identity_evidence(identity, fixture["schedule"])
        self.assertEqual(report.payload["coverage"]["interpolated_render_ticks"], [12, 36])
        self.assertFalse(
            any(tick in {12, 36} for tick in report.payload["coverage"]["observed_ticks"])
        )

    def test_declared_occlusion_reappearance_is_evidence_only(self) -> None:
        fixture = load_fixture("occluded-reappearance")
        declarations = declarations_from_fixture(fixture)
        report = build_temporal_evidence(
            "temporal-identity:fixture",
            fixture["schedule"],
            subject_bindings(fixture),
            declarations,
        )
        self.assertEqual(report.payload["coverage"]["status"], "PARTIALLY_OBSERVED")
        self.assertEqual(
            [
                (item["first_tick"], item["last_tick"])
                for item in report.payload["occlusion_intervals"]
            ],
            [(12, 12), (36, 36)],
        )
        self.assertEqual(
            [item["status"] for item in report.payload["failure_intervals"]],
            [OCCLUDED, OCCLUDED],
        )
        self.assertEqual(
            [
                reference
                for item in report.payload["occlusion_intervals"]
                for reference in item["occluder_references"]
            ],
            ["observation:occluder-0012", "observation:occluder-0036"],
        )
        self.assertEqual(report.payload["abstentions"], [])

        store, artifacts = empty_environment()
        identity, document, policy_id, _, _ = promote_multi_gap(store, artifacts, fixture, [12, 36])
        self.assertEqual(binding_ticks(identity), [0, 24, 48])
        policy = json.loads(artifacts.get(policy_id).content)
        self.assertEqual(policy["missing_ticks"], [12, 36])
        self.assertEqual(document["animation"]["content"], [])
        bound = build_identity_evidence(identity, fixture["schedule"], declarations)
        self.assertEqual(
            [
                (item["first_tick"], item["last_tick"])
                for item in bound.payload["occlusion_intervals"]
            ],
            [(12, 12), (36, 36)],
        )

    def test_ambiguous_decoys_abstain_and_cannot_be_promoted(self) -> None:
        fixture = load_fixture("similar-decoy-ambiguous")
        store, artifacts = empty_environment()
        evidence_id, payload, _ = accept_r0(store, artifacts, fixture, 0, 12)
        supported = [item for item in payload["candidates"] if item["status"] == "SUPPORTED"]
        self.assertEqual(supported, [])
        self.assertEqual({item["status"] for item in payload["candidates"]}, {"UNCERTAIN"})
        uncertain = next(item for item in payload["candidates"] if item["status"] == "UNCERTAIN")
        before = store.get_document(store.head)
        revisions = len(store.revisions)
        with self.assertRaisesRegex(TemporalIdentityPromotionError, "Only a SUPPORTED"):
            TemporalIdentityPromotionAdapter().propose(
                request(
                    store,
                    (evidence_id,),
                    {"inference_ids": [uncertain["inference_id"]]},
                ),
                artifacts,
            )
        self.assertEqual(store.get_document(store.head), before)
        self.assertEqual(len(store.revisions), revisions)

    def test_unique_decoy_is_evidence_only_and_never_automatic_identity(self) -> None:
        fixture = load_fixture("unique-decoy-known-limitation")
        store, artifacts = empty_environment()
        evidence_id, payload, _ = accept_r0(store, artifacts, fixture, 0, 12)
        candidate = promoted_inference(payload)
        self.assertEqual(candidate["displacement"], [2, 0])
        self.assertEqual(store.get_document(store.head).get("temporal_identities", []), [])
        self.assertEqual(len(store.revisions), 2)

    def test_non_uniform_sampling_uses_actual_pair_spacing(self) -> None:
        fixture = load_fixture("non-uniform-sampling")
        store, artifacts = empty_environment()
        evidence_ids: list[str] = []
        inference_ids: list[str] = []
        for source_tick, target_tick in zip(
            fixture["schedule"][:-1], fixture["schedule"][1:], strict=True
        ):
            evidence_id, payload, _ = accept_r0(store, artifacts, fixture, source_tick, target_tick)
            candidate = promoted_inference(payload)
            self.assertEqual(
                candidate["displacement"],
                fixture["truth"]["displacement_per_pair"][f"{source_tick}->{target_tick}"],
            )
            evidence_ids.append(evidence_id)
            inference_ids.append(candidate["inference_id"])
        document: dict[str, Any] = {}
        for evidence_id, inference_id in zip(evidence_ids, inference_ids, strict=True):
            _, document = promote(store, artifacts, evidence_id, inference_id)
        identity = document["temporal_identities"][0]
        self.assertEqual(binding_ticks(identity), fixture["truth"]["identity_binding_ticks"])
        report = build_identity_evidence(identity, fixture["schedule"])
        self.assertEqual(report.payload["coverage"]["status"], "FULLY_OBSERVED")
        self.assertEqual(report.payload["failure_intervals"], [])
        self.assertEqual(report.payload["abstentions"], [])

    def test_identity_conflict_rejects_atomically(self) -> None:
        fixture = load_fixture("identity-conflict")
        store, artifacts = empty_environment()
        first_evidence, first_payload, _ = accept_r0(store, artifacts, fixture, 0, 1)
        first = promoted_inference(first_payload)
        _, document = promote(store, artifacts, first_evidence, first["inference_id"])
        second_evidence, second_payload, _ = accept_r0(store, artifacts, fixture, 2, 3)
        second = promoted_inference(second_payload)
        _, document = promote(store, artifacts, second_evidence, second["inference_id"])
        self.assertEqual(len(document["temporal_identities"]), 2)
        bridge_evidence, bridge_payload, _ = accept_r0(store, artifacts, fixture, 1, 2)
        bridge = promoted_inference(bridge_payload)
        before = store.get_document(store.head)
        revisions = len(store.revisions)
        with self.assertRaisesRegex(TemporalIdentityPromotionError, "TEMPORAL_IDENTITY_CONFLICT"):
            TemporalIdentityPromotionAdapter().propose(
                request(
                    store,
                    (bridge_evidence,),
                    {"inference_ids": [bridge["inference_id"]]},
                ),
                artifacts,
            )
        self.assertEqual(store.get_document(store.head), before)
        self.assertEqual(len(store.revisions), revisions)
        self.assertEqual(len(store.get_document(store.head)["temporal_identities"]), 2)

    def test_bounds_only_observations_abstain_from_similarity(self) -> None:
        fixture = load_fixture("bounds-only-insufficient-geometry")
        store, artifacts = empty_environment()
        evidence_id, payload, observation_id = accept_r0(store, artifacts, fixture, 0, 12)
        candidate = promoted_inference(payload)
        _, document = promote(store, artifacts, evidence_id, candidate["inference_id"])
        identity = document["temporal_identities"][0]
        similarity = ObservedSimilarityMotionAdapter().propose(
            request(
                store,
                (evidence_id, observation_id),
                {
                    "temporal_identity_id": identity["id"],
                    "inference_ids": [candidate["inference_id"]],
                },
            ),
            artifacts,
        )
        revision = ProposalAcceptor().accept(store, similarity, artifacts)
        observed = json.loads(artifacts.get(similarity.preview_artifacts[0].artifact_id).content)
        interval = observed["intervals"][0]
        self.assertEqual(interval["status"], "UNCERTAIN")
        self.assertEqual(interval["reason"], "insufficient_geometry")
        self.assertEqual(interval["rotation_degrees"]["status"], "UNCERTAIN")
        self.assertIsNone(interval["rotation_degrees"]["value"])
        self.assertEqual(interval["scale"]["status"], "UNCERTAIN")
        self.assertIsNone(interval["scale"]["value"])
        self.assertEqual(store.get_document(revision.revision_id)["animation"]["content"], [])

    def test_single_observation_abstains_from_motion(self) -> None:
        report = build_temporal_evidence(
            "temporal-identity:fixture",
            [0, 12, 24],
            [ObservationBinding(12, "observation:only")],
        )
        self.assertEqual(report.payload["coverage"]["status"], "SINGLE_OBSERVATION")
        self.assertIn(
            {"scope": "motion", "reason": "insufficient-observations"},
            report.payload["abstentions"],
        )

    def test_wrong_target_binding_is_rejected_without_mutation(self) -> None:
        document = json.loads(GROUP_DOCUMENT.read_text(encoding="utf-8"))
        document["temporal_identities"] = [
            {
                "id": IDENTITY,
                "bindings": [
                    {"tick": 0, "observation_id": "observation:a"},
                    {"tick": 1, "observation_id": "observation:b"},
                ],
                "provenance": [
                    {
                        "candidate_id": "candidate:correspondence:" + "a" * 64,
                        "inference_id": "inference:correspondence:" + "a" * 64,
                        "evidence_artifact_id": "artifact:" + "0" * 64,
                        "evidence_policy_identity": "svm-bounds-correspondence-policy@0.1",
                        "promotion_policy_identity": (
                            "svm-explicit-temporal-identity-promotion@0.1"
                        ),
                    }
                ],
            }
        ]
        store = RevisionStore.create(document)
        before = store.get_document(store.head)
        revisions = len(store.revisions)
        for identity_id, group_id, message in (
            ("temporal-identity:" + "9" * 64, GROUP, "one temporal identity"),
            (IDENTITY, "group:" + "9" * 64, "one Group"),
        ):
            with (
                self.subTest(group=group_id),
                self.assertRaisesRegex(TemporalMotionTargetBindingError, message),
            ):
                TemporalMotionTargetBindingAdapter().propose(
                    request(
                        store,
                        options={"temporal_identity_id": identity_id, "group_id": group_id},
                    ),
                    None,
                )
        broken = request(store, options={"temporal_identity_id": IDENTITY, "group_id": GROUP})
        del broken.document["groups"][0]["transform"]
        with self.assertRaisesRegex(TemporalMotionTargetBindingError, "static transform"):
            TemporalMotionTargetBindingAdapter().propose(broken, None)
        self.assertEqual(store.get_document(store.head), before)
        self.assertEqual(len(store.revisions), revisions)
        valid = TemporalMotionTargetBindingAdapter().propose(
            request(store, options={"temporal_identity_id": IDENTITY, "group_id": GROUP}),
            None,
        )
        revision = ProposalAcceptor().accept(store, valid)
        after = store.get_document(revision.revision_id)
        self.assertEqual(len(after["motion_target_bindings"]), 1)
        self.assertEqual(after["animation"]["content"], [])

    def test_interpolation_is_not_an_observation(self) -> None:
        document = json.loads(GROUP_MOTION_DOCUMENT.read_text(encoding="utf-8"))
        sampled = MotionEvaluator(document).sample_document(12)
        group = next(item for item in sampled["groups"] if item["id"] == GROUP)
        self.assertEqual(group["transform"]["translate"], [20, -5])
        self.assertEqual(group["transform"]["rotation_degrees"], 2)
        self.assertAlmostEqual(group["transform"]["scale"], 1.05)
        track = next(
            item
            for item in sampled["animation"]["content"]
            if item["id"] == "track:group-translate-x"
        )
        self.assertEqual([item["tick"] for item in track["keyframes"]], [0, 24, 48])

        report = build_temporal_evidence(
            IDENTITY,
            [0, 12, 24],
            [
                ObservationBinding(0, "observation:subject-0000"),
                ObservationBinding(24, "observation:subject-0024"),
            ],
            [VisibilityDeclaration(12, OCCLUDED, "occluder-visible")],
        )
        self.assertEqual(report.payload["coverage"]["observed_ticks"], [0, 24])
        self.assertEqual(report.payload["coverage"]["interpolated_render_ticks"], [12])
        self.assertFalse(any(item["tick"] == 12 for item in report.payload["observed_bindings"]))

    def test_rotation_and_scale_are_observed_from_ordered_landmarks(self) -> None:
        fixture = load_fixture("rotation-scale-motion")
        store, artifacts = empty_environment()
        evidence_id, payload, observation_id = accept_r0(store, artifacts, fixture, 0, 12)
        candidate = promoted_inference(payload)
        _, document = promote(store, artifacts, evidence_id, candidate["inference_id"])
        identity = document["temporal_identities"][0]
        similarity = ObservedSimilarityMotionAdapter().propose(
            request(
                store,
                (evidence_id, observation_id),
                {
                    "temporal_identity_id": identity["id"],
                    "inference_ids": [candidate["inference_id"]],
                },
            ),
            artifacts,
        )
        revision = ProposalAcceptor().accept(store, similarity, artifacts)
        observed = json.loads(artifacts.get(similarity.preview_artifacts[0].artifact_id).content)
        interval = observed["intervals"][0]
        self.assertEqual(interval["status"], "SUPPORTED")
        self.assertEqual(interval["rotation_degrees"]["status"], "SUPPORTED")
        self.assertAlmostEqual(interval["rotation_degrees"]["value"], 30.0, places=6)
        self.assertEqual(interval["scale"]["status"], "SUPPORTED")
        self.assertAlmostEqual(interval["scale"]["value"], 1.5, places=6)
        self.assertAlmostEqual(interval["translation"]["dx"], 10.0, places=6)
        self.assertAlmostEqual(interval["translation"]["dy"], 10.0, places=6)
        after = store.get_document(revision.revision_id)
        self.assertEqual(after["animation"]["content"], [])
        self.assertEqual(after.get("groups", []), [])


if __name__ == "__main__":
    unittest.main()
