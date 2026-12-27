"""Executable proof for Reappearance Rebinding v0.1 (spec/63).

The fixture is built only from frozen adapters over
``examples/023-group-transform-motion.svm.json`` (whose ``animation.content`` is
already non-empty, so "no Track/Keyframe is authored" is observable):

* one Temporal Identity observed at ticks ``0`` and ``24`` (created by the R1
  promotion adapter from real R0 evidence), then absent at ``36`` and ``48``,
  then reappearing at ``60`` and ``84``;
* its reappearance bridge chain is the ordered R0 Artifacts for ``(24, 60)`` and
  ``(60, 84)``, exactly as proposed by spec/63;
* a second identity exists so "an observation ID already bound to another
  identity" is expressible without fabricating evidence.

Contract under test, by spec/63 executable acceptance criterion:

* 1 — matching emits exactly one DERIVED matching Artifact, unique candidate IDs,
  reproducible Artifact ID across independent runs.
* 2 — accepting matching evidence appends only that Artifact to ``references``.
* 3 — a continuous reappearance is ``SUPPORTED_REBIND`` with ``new_ticks``
  ``[60, 84]``.
* 4 — two supported chains targeting one shared reappearance observation are both
  ``AMBIGUOUS`` and unpromotable; distinct targets rebind independently.
* 5 — a permanently unsupported bridge yields ``UNSUPPORTED`` plus the advisory
  ``NOT_CONTINUOUS`` label and extends nothing.
* 6 — explicit rebinding extends the identity to ``[0, 24, 60, 84]`` in one
  Revision.
* 7 — a bridge chain with a missing internal link rejects before any output.
* 8 — a ``new_ticks`` entry not strictly after the last observed tick rejects.
* 9 — an observation owned by another identity rejects at inference and at apply.
* 10 — a duplicate binding tick or an unproven pair rejects atomically.
* 11 — a stale identity baseline rejects with ``does not match head``.
* 12 — a rebinding Change that bypasses the exact accepted matching Artifact is
  rejected by verification.
* 13 — rebinding produces no binding/Keyframe/Track at a missing tick.
* 14 — earlier bindings stay byte-identical and identity ordering is stable.
* 15 — the R3 reader rejects the R2 policy media and the R2 reader rejects the
  R3 matching media.
"""

from __future__ import annotations

import copy
import dataclasses
import hashlib
import json
import unittest
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from svm import (
    AdapterRequest,
    AppendReferencesChange,
    AppendSceneFragmentChange,
    ArtifactKind,
    ArtifactStore,
    Proposal,
    ProposalAcceptor,
    ProposalArtifactError,
    ProposalConflictError,
    RevisionStore,
    SetGroupTransformChange,
    Transaction,
)
from svm.adapters import (
    ReappearanceRebindingAdapter,
    ReappearanceRebindingError,
    ReappearanceRebindingPromotionAdapter,
    TemporalCorrespondenceAdapter,
    TemporalIdentityPromotionAdapter,
)
from svm.adapters.multi_gap_observation import (
    MEDIA_TYPE as MULTI_GAP_POLICY_MEDIA_TYPE,
)
from svm.adapters.multi_gap_observation import (
    MultiGapObservationError,
    read_multi_gap_policy,
)
from svm.adapters.reappearance_rebinding import (
    evidence_provenance,
    read_reappearance_rebinding,
    verify_attach_reappearance_evidence_change,
    verify_rebind_temporal_identity_change,
)
from svm.adapters.temporal_correspondence import OBSERVATION_MEDIA_TYPE
from svm.evaluator import DocumentError, canonical_bytes

ROOT = Path(__file__).resolve().parents[1]
BASE_FIXTURE = ROOT / "examples" / "023-group-transform-motion.svm.json"
GROUP_ID = "group:" + "1" * 64
MATCHING_MEDIA_TYPE = "application/vnd.svm.reappearance-rebinding+json;version=0.1"
MATCHING_SCHEMA = "svm-reappearance-rebinding-0.1"
SUPPORTED_REBIND = "SUPPORTED_REBIND"
AMBIGUOUS = "AMBIGUOUS"
UNSUPPORTED = "UNSUPPORTED"
NOT_CONTINUOUS = "NOT_CONTINUOUS"
NEW_TICKS = (60, 84)
MISSING_TICKS = (36, 48)
LAST_OBSERVED_TICK = 24


# -- fixture primitives ---------------------------------------------------


def primitive(
    observation_id: str,
    *,
    bounds: tuple[float, float, float, float] = (40.0, 40.0, 50.0, 50.0),
    fill: str = "#00FF00",
    primitive_type: str = "rectangle",
) -> dict[str, Any]:
    return {
        "observation_id": observation_id,
        "primitive_type": primitive_type,
        "bounds": list(bounds),
        "fill": fill,
    }


def decoy(observation_id: str) -> dict[str, Any]:
    """A geometrically unrelated object: R0 rejects it against the identity."""
    return primitive(
        observation_id,
        bounds=(10.0, 80.0, 20.0, 90.0),
        fill="#0000FF",
        primitive_type="ellipse",
    )


def request(store: RevisionStore, *, artifact_ids: tuple[str, ...] = (), options=None):
    return AdapterRequest.from_store(
        store,
        store.head,
        ("document",),
        artifact_ids=tuple(artifact_ids),
        options=options or {},
    )


def observations(
    artifacts: ArtifactStore,
    frames: list[tuple[int, list[dict[str, Any]]]],
) -> str:
    payload = {
        "schema_version": "svm-primitive-observations-0.1",
        "canvas": [100, 100],
        "frames": [{"tick": tick, "primitives": list(primitives)} for tick, primitives in frames],
    }
    return artifacts.import_bytes(
        canonical_bytes(payload), media_type=OBSERVATION_MEDIA_TYPE
    ).artifact_id


def candidates_of(artifacts: ArtifactStore, artifact_id: str) -> list[dict[str, Any]]:
    return json.loads(artifacts.get(artifact_id).content)["candidates"]


def bridge(
    store: RevisionStore,
    artifacts: ArtifactStore,
    source: tuple[int, dict[str, Any]],
    target: tuple[int, dict[str, Any]],
) -> str:
    """Record two frozen endpoints and derive accepted R0 correspondence evidence."""
    observation_id = observations(artifacts, [(source[0], [source[1]]), (target[0], [target[1]])])
    proposal = TemporalCorrespondenceAdapter().propose(
        request(store, artifact_ids=(observation_id,)), artifacts
    )
    ProposalAcceptor().accept(store, proposal, artifacts)
    return proposal.preview_artifacts[0].artifact_id


def identity_of(store: RevisionStore, artifacts: ArtifactStore, r0_artifact_id: str) -> str:
    supported = [
        item for item in candidates_of(artifacts, r0_artifact_id) if item["status"] == "SUPPORTED"
    ]
    if len(supported) != 1:
        raise AssertionError("Fixture R1 input must hold one SUPPORTED correspondence")
    proposal = TemporalIdentityPromotionAdapter().propose(
        request(
            store,
            artifact_ids=(r0_artifact_id,),
            options={"inference_ids": [supported[0]["inference_id"]]},
        ),
        artifacts,
    )
    ProposalAcceptor().accept(store, proposal, artifacts)
    return proposal.preview.temporal_identities[0].stable_identity_id


@dataclass(frozen=True)
class Fixture:
    store: RevisionStore
    artifacts: ArtifactStore
    identity_a: str
    identity_b: str
    bridges_a: tuple[str, str]
    bridges_b: tuple[str, str]


def build_fixture(*, shared_tick60: bool = False) -> Fixture:
    document = json.loads(BASE_FIXTURE.read_text(encoding="utf-8"))
    store, artifacts = RevisionStore.create(document), ArtifactStore()
    identity_a = identity_of(
        store,
        artifacts,
        bridge(
            store,
            artifacts,
            (0, primitive("observation:a-000")),
            (LAST_OBSERVED_TICK, primitive("observation:a-024")),
        ),
    )
    identity_b = identity_of(
        store,
        artifacts,
        bridge(
            store,
            artifacts,
            (0, primitive("observation:b-000")),
            (LAST_OBSERVED_TICK, primitive("observation:b-024")),
        ),
    )
    b_tick60 = "observation:a-060" if shared_tick60 else "observation:b-060"
    bridges_a = (
        bridge(
            store,
            artifacts,
            (LAST_OBSERVED_TICK, primitive("observation:a-024")),
            (NEW_TICKS[0], primitive("observation:a-060")),
        ),
        bridge(
            store,
            artifacts,
            (NEW_TICKS[0], primitive("observation:a-060")),
            (NEW_TICKS[1], primitive("observation:a-084")),
        ),
    )
    bridges_b = (
        bridge(
            store,
            artifacts,
            (LAST_OBSERVED_TICK, primitive("observation:b-024")),
            (NEW_TICKS[0], primitive(b_tick60)),
        ),
        bridge(
            store,
            artifacts,
            (NEW_TICKS[0], primitive(b_tick60)),
            (NEW_TICKS[1], primitive("observation:b-084")),
        ),
    )
    return Fixture(store, artifacts, identity_a, identity_b, bridges_a, bridges_b)


def unsupported_chain(
    fixture: Fixture, *, source_observation_id: str, prefix: str
) -> tuple[str, str]:
    """Two-link chain whose first R0 bridge is REJECTED: a different object returned."""
    first = bridge(
        fixture.store,
        fixture.artifacts,
        (LAST_OBSERVED_TICK, primitive(source_observation_id)),
        (NEW_TICKS[0], decoy(f"observation:{prefix}-{NEW_TICKS[0]:03d}")),
    )
    second = bridge(
        fixture.store,
        fixture.artifacts,
        (NEW_TICKS[0], decoy(f"observation:{prefix}-{NEW_TICKS[0]:03d}")),
        (NEW_TICKS[1], decoy(f"observation:{prefix}-{NEW_TICKS[1]:03d}")),
    )
    return (first, second)


# -- Change tampering -----------------------------------------------------


def _substitute(
    value: Any,
    *,
    strings: dict[str, str],
    references: dict[str, dict[str, Any]],
    numbers: dict[int, int],
) -> Any:
    """Rewrite Artifact IDs, Artifact references and integers inside a Change."""
    if isinstance(value, str):
        return strings.get(value, value)
    if isinstance(value, bool) or value is None or isinstance(value, float):
        return value
    if isinstance(value, int):
        return numbers.get(value, value)
    if isinstance(value, dict):
        if value.get("id") in references:
            return copy.deepcopy(references[value["id"]])
        return {
            key: _substitute(item, strings=strings, references=references, numbers=numbers)
            for key, item in value.items()
        }
    if isinstance(value, tuple):
        return tuple(
            _substitute(item, strings=strings, references=references, numbers=numbers)
            for item in value
        )
    if isinstance(value, list):
        return [
            _substitute(item, strings=strings, references=references, numbers=numbers)
            for item in value
        ]
    return value


def tampered_proposal(
    proposal: Proposal,
    *,
    strings: dict[str, str] | None = None,
    references: dict[str, dict[str, Any]] | None = None,
    numbers: dict[int, int] | None = None,
) -> Proposal:
    """Rebuild a Proposal with the captured Change data forged in place."""
    strings = strings or {}
    references = references or {}
    numbers = numbers or {}
    changes = tuple(
        replace(
            change,
            **{
                field.name: _substitute(
                    getattr(change, field.name),
                    strings=strings,
                    references=references,
                    numbers=numbers,
                )
                for field in dataclasses.fields(change)
            },
        )
        if dataclasses.is_dataclass(change) and not isinstance(change, type)
        else change
        for change in proposal.transaction.changes
    )
    return replace(
        proposal,
        transaction=replace(proposal.transaction, changes=changes),
        required_artifact_ids=tuple(
            strings.get(item, item) for item in proposal.required_artifact_ids
        ),
    )


def forged_matching_artifact(fixture: Fixture, artifact_id: str, *, new_ticks: tuple[int, ...]):
    """Re-canonicalize accepted matching evidence with a different tick set."""
    original = fixture.artifacts.get(artifact_id)
    payload = json.loads(original.content)
    for candidate in payload["candidates"]:
        if candidate["state"] == SUPPORTED_REBIND:
            candidate["new_ticks"] = list(new_ticks)
    return fixture.artifacts.import_bytes(
        canonical_bytes(payload),
        media_type=original.media_type,
        kind=original.kind,
        provenance=original.provenance,
    )


class ReappearanceRebindingTest(unittest.TestCase):
    # -- helpers ---------------------------------------------------------

    def state(self, store: RevisionStore) -> dict[str, Any]:
        document = store.get_document(store.head)
        return {
            "head": store.head,
            "revisions": len(store.revisions),
            "temporal_identities": copy.deepcopy(document.get("temporal_identities", [])),
            "animation": copy.deepcopy(document["animation"]),
            "document": copy.deepcopy(document),
        }

    def assert_unchanged(self, store: RevisionStore, before: dict[str, Any]) -> None:
        after = self.state(store)
        self.assertEqual(after["head"], before["head"])
        self.assertEqual(after["revisions"], before["revisions"])
        self.assertEqual(after["temporal_identities"], before["temporal_identities"])
        self.assertEqual(after["animation"], before["animation"])
        self.assertEqual(after["document"], before["document"])

    def matching_request(
        self,
        fixture: Fixture,
        *,
        identity_ids: list[str],
        bridges: dict[str, tuple[str, ...]],
        new_ticks: tuple[int, ...] = NEW_TICKS,
    ) -> AdapterRequest:
        artifact_ids = tuple(dict.fromkeys(item for chain in bridges.values() for item in chain))
        return request(
            fixture.store,
            artifact_ids=artifact_ids,
            options={
                "temporal_identity_ids": list(identity_ids),
                "new_ticks": list(new_ticks),
                "bridges": {key: list(value) for key, value in bridges.items()},
            },
        )

    def propose_matching(
        self, fixture: Fixture, adapter_request: AdapterRequest
    ) -> tuple[Proposal, str, dict[str, Any]]:
        proposal = ReappearanceRebindingAdapter().propose(adapter_request, fixture.artifacts)
        artifact_id = proposal.preview_artifacts[0].artifact_id
        return proposal, artifact_id, json.loads(fixture.artifacts.get(artifact_id).content)

    def accept_matching(self, fixture: Fixture, **options: Any) -> tuple[str, dict[str, Any]]:
        proposal, artifact_id, payload = self.propose_matching(
            fixture, self.matching_request(fixture, **options)
        )
        ProposalAcceptor().accept(fixture.store, proposal, fixture.artifacts)
        return artifact_id, payload

    def candidate(self, payload: dict[str, Any], identity_id: str) -> dict[str, Any]:
        matches = [
            item
            for item in payload["candidates"]
            if item.get("temporal_identity_id") == identity_id
        ]
        self.assertEqual(len(matches), 1, payload["candidates"])
        return matches[0]

    def promotion(
        self,
        fixture: Fixture,
        *,
        artifact_id: str,
        identity_id: str,
        candidate_id: str,
    ) -> Proposal:
        return ReappearanceRebindingPromotionAdapter().propose(
            request(
                fixture.store,
                artifact_ids=(artifact_id,),
                options={
                    "temporal_identity_id": identity_id,
                    "candidate_id": candidate_id,
                },
            ),
            fixture.artifacts,
        )

    def bindings(self, store: RevisionStore, identity_id: str) -> list[dict[str, Any]]:
        matches = [
            item
            for item in store.get_document(store.head).get("temporal_identities", [])
            if item["id"] == identity_id
        ]
        self.assertEqual(len(matches), 1, identity_id)
        return matches[0]["bindings"]

    def accepted_rebinding(self, fixture: Fixture) -> tuple[str, dict[str, Any], Proposal]:
        artifact_id, payload = self.accept_matching(
            fixture,
            identity_ids=[fixture.identity_a],
            bridges={fixture.identity_a: fixture.bridges_a},
        )
        candidate = self.candidate(payload, fixture.identity_a)
        return (
            artifact_id,
            candidate,
            self.promotion(
                fixture,
                artifact_id=artifact_id,
                identity_id=fixture.identity_a,
                candidate_id=candidate["candidate_id"],
            ),
        )

    # -- fixture sanity --------------------------------------------------

    def test_fixture_records_a_real_forward_reappearance(self) -> None:
        fixture = build_fixture()
        state = self.state(fixture.store)
        self.assertEqual(
            [item["id"] for item in state["temporal_identities"]],
            [fixture.identity_a, fixture.identity_b],
        )
        for identity in state["temporal_identities"]:
            self.assertEqual(
                [item["tick"] for item in identity["bindings"]],
                [0, LAST_OBSERVED_TICK],
            )
            for missing in MISSING_TICKS:
                self.assertNotIn(missing, [item["tick"] for item in identity["bindings"]])
        for chain in (fixture.bridges_a, fixture.bridges_b):
            for bridge_id in chain:
                self.assertEqual(
                    [item["status"] for item in candidates_of(fixture.artifacts, bridge_id)],
                    ["SUPPORTED"],
                )
        # The base Document already animates, so "no Track/Keyframe authored" is
        # observable rather than vacuous.
        self.assertTrue(state["document"]["animation"]["content"])

    # -- 1 -----------------------------------------------------------------

    def test_matching_emits_one_derived_artifact_with_stable_candidates(self) -> None:
        fixture = build_fixture()
        before = self.state(fixture.store)
        proposal, artifact_id, payload = self.propose_matching(
            fixture,
            self.matching_request(
                fixture,
                identity_ids=[fixture.identity_a],
                bridges={fixture.identity_a: fixture.bridges_a},
            ),
        )
        self.assert_unchanged(fixture.store, before)
        snapshot = fixture.artifacts.get(artifact_id)
        self.assertEqual(snapshot.kind, ArtifactKind.DERIVED)
        self.assertEqual(snapshot.media_type, MATCHING_MEDIA_TYPE)
        self.assertEqual(payload["schema_version"], MATCHING_SCHEMA)
        self.assertEqual(len(proposal.preview_artifacts), 1)
        self.assertEqual(proposal.preview_artifacts[0].artifact_id, artifact_id)
        self.assertEqual(proposal.preview_artifacts[0].media_type, MATCHING_MEDIA_TYPE)
        candidate_ids = [item["candidate_id"] for item in payload["candidates"]]
        self.assertEqual(len(candidate_ids), len(set(candidate_ids)))
        self.assertTrue(all(isinstance(item, str) and item for item in candidate_ids))

        independent = build_fixture()
        repeated = self.propose_matching(
            independent,
            self.matching_request(
                independent,
                identity_ids=[independent.identity_a],
                bridges={independent.identity_a: independent.bridges_a},
            ),
        )
        self.assertEqual(repeated[1], artifact_id)
        self.assertEqual(repeated[2], payload)

    # -- 2 -----------------------------------------------------------------

    def test_accepting_matching_evidence_appends_only_one_reference(self) -> None:
        fixture = build_fixture()
        baseline = fixture.store.get_document(fixture.store.head)
        before = self.state(fixture.store)
        artifact_id, _ = self.accept_matching(
            fixture,
            identity_ids=[fixture.identity_a],
            bridges={fixture.identity_a: fixture.bridges_a},
        )
        accepted = fixture.store.get_document(fixture.store.head)
        self.assertEqual(self.state(fixture.store)["revisions"], before["revisions"] + 1)
        self.assertEqual(len(accepted["references"]), len(baseline["references"]) + 1)
        self.assertIn(artifact_id, [item["id"] for item in accepted["references"]])
        self.assertEqual(set(accepted), set(baseline))
        for section in baseline:
            if section != "references":
                self.assertEqual(accepted[section], baseline[section])
        self.assertEqual(accepted["temporal_identities"], baseline["temporal_identities"])
        self.assertEqual(accepted["animation"]["content"], baseline["animation"]["content"])

    # -- 3 -----------------------------------------------------------------

    def test_continuous_reappearance_is_supported_rebind_with_declared_ticks(self) -> None:
        fixture = build_fixture()
        _, _, payload = self.propose_matching(
            fixture,
            self.matching_request(
                fixture,
                identity_ids=[fixture.identity_a],
                bridges={fixture.identity_a: fixture.bridges_a},
            ),
        )
        candidate = self.candidate(payload, fixture.identity_a)
        self.assertEqual(candidate["state"], SUPPORTED_REBIND)
        self.assertEqual(candidate["new_ticks"], list(NEW_TICKS))
        self.assertEqual(tuple(candidate["bridge_artifact_ids"]), fixture.bridges_a)

    # -- 4 -----------------------------------------------------------------

    def test_shared_reappearance_observation_is_ambiguous_for_both(self) -> None:
        fixture = build_fixture(shared_tick60=True)
        identity_ids = [fixture.identity_a, fixture.identity_b]
        bridges = {
            fixture.identity_a: fixture.bridges_a,
            fixture.identity_b: fixture.bridges_b,
        }
        artifact_id, payload = self.accept_matching(
            fixture, identity_ids=identity_ids, bridges=bridges
        )
        self.assertEqual(len(payload["candidates"]), len(identity_ids))
        for identity_id in identity_ids:
            self.assertEqual(self.candidate(payload, identity_id)["state"], AMBIGUOUS)
        before = self.state(fixture.store)
        for identity_id in identity_ids:
            candidate = self.candidate(payload, identity_id)
            with self.assertRaises((ReappearanceRebindingError, ProposalArtifactError)):
                ProposalAcceptor().accept(
                    fixture.store,
                    self.promotion(
                        fixture,
                        artifact_id=artifact_id,
                        identity_id=identity_id,
                        candidate_id=candidate["candidate_id"],
                    ),
                    fixture.artifacts,
                )
            self.assert_unchanged(fixture.store, before)
            self.assertEqual(
                [item["tick"] for item in self.bindings(fixture.store, identity_id)],
                [0, LAST_OBSERVED_TICK],
            )
        self.assertEqual(
            {item["id"] for item in self.state(fixture.store)["temporal_identities"]},
            set(identity_ids),
        )

    def test_distinct_reappearance_observations_rebind_independently(self) -> None:
        fixture = build_fixture()
        identity_ids = [fixture.identity_a, fixture.identity_b]
        bridges = {
            fixture.identity_a: fixture.bridges_a,
            fixture.identity_b: fixture.bridges_b,
        }
        artifact_id, payload = self.accept_matching(
            fixture, identity_ids=identity_ids, bridges=bridges
        )
        for identity_id in identity_ids:
            self.assertEqual(self.candidate(payload, identity_id)["state"], SUPPORTED_REBIND)
        for identity_id, other in (
            (fixture.identity_a, fixture.identity_b),
            (fixture.identity_b, fixture.identity_a),
        ):
            untouched = self.bindings(fixture.store, other)
            ProposalAcceptor().accept(
                fixture.store,
                self.promotion(
                    fixture,
                    artifact_id=artifact_id,
                    identity_id=identity_id,
                    candidate_id=self.candidate(payload, identity_id)["candidate_id"],
                ),
                fixture.artifacts,
            )
            self.assertEqual(
                [item["tick"] for item in self.bindings(fixture.store, identity_id)],
                [0, LAST_OBSERVED_TICK, *NEW_TICKS],
            )
            self.assertEqual(self.bindings(fixture.store, other), untouched)
        self.assertEqual(
            self.bindings(fixture.store, fixture.identity_a)[-1]["observation_id"],
            "observation:a-084",
        )
        self.assertEqual(
            self.bindings(fixture.store, fixture.identity_b)[-1]["observation_id"],
            "observation:b-084",
        )

    # -- 5 -----------------------------------------------------------------

    def test_unsupported_bridges_label_not_continuous_and_extend_nothing(self) -> None:
        fixture = build_fixture()
        chains = {
            fixture.identity_a: unsupported_chain(
                fixture, source_observation_id="observation:a-024", prefix="decoy-a"
            ),
            fixture.identity_b: unsupported_chain(
                fixture, source_observation_id="observation:b-024", prefix="decoy-b"
            ),
        }
        for chain in chains.values():
            self.assertEqual(
                {item["status"] for item in candidates_of(fixture.artifacts, chain[0])},
                {"REJECTED"},
            )
        artifact_id, payload = self.accept_matching(
            fixture, identity_ids=[fixture.identity_a, fixture.identity_b], bridges=chains
        )
        for identity_id in (fixture.identity_a, fixture.identity_b):
            self.assertEqual(self.candidate(payload, identity_id)["state"], UNSUPPORTED)
        self.assertEqual(payload.get("advisory"), NOT_CONTINUOUS)
        before = self.state(fixture.store)
        for identity_id in (fixture.identity_a, fixture.identity_b):
            with self.assertRaises((ReappearanceRebindingError, ProposalArtifactError)):
                ProposalAcceptor().accept(
                    fixture.store,
                    self.promotion(
                        fixture,
                        artifact_id=artifact_id,
                        identity_id=identity_id,
                        candidate_id=self.candidate(payload, identity_id)["candidate_id"],
                    ),
                    fixture.artifacts,
                )
            self.assert_unchanged(fixture.store, before)
            self.assertEqual(
                [item["tick"] for item in self.bindings(fixture.store, identity_id)],
                [0, LAST_OBSERVED_TICK],
            )

    # -- 6 -----------------------------------------------------------------

    def test_explicit_rebinding_extends_identity_forward_in_one_revision(self) -> None:
        fixture = build_fixture()
        artifact_id, candidate, proposal = self.accepted_rebinding(fixture)
        self.assertEqual(candidate["state"], SUPPORTED_REBIND)
        before = self.state(fixture.store)
        revision = ProposalAcceptor().accept(fixture.store, proposal, fixture.artifacts)
        after = self.state(fixture.store)
        self.assertEqual(after["revisions"], before["revisions"] + 1)
        self.assertEqual(revision.revision_id, after["head"])
        identity = next(
            item for item in after["temporal_identities"] if item["id"] == fixture.identity_a
        )
        self.assertEqual(
            [item["tick"] for item in identity["bindings"]],
            [0, LAST_OBSERVED_TICK, *NEW_TICKS],
        )
        self.assertEqual(
            [item["observation_id"] for item in identity["bindings"][2:]],
            ["observation:a-060", "observation:a-084"],
        )
        # stable_identity_id is unchanged and no identity was created or deleted.
        self.assertEqual(
            [item["id"] for item in after["temporal_identities"]],
            [item["id"] for item in before["temporal_identities"]],
        )
        for missing in MISSING_TICKS:
            for item in after["temporal_identities"]:
                self.assertNotIn(missing, [binding["tick"] for binding in item["bindings"]])

    # -- 7 -----------------------------------------------------------------

    def test_missing_internal_bridge_link_rejects_before_any_output(self) -> None:
        fixture = build_fixture()
        before = self.state(fixture.store)
        cases = {
            "missing (60, 84) link": {fixture.identity_a: (fixture.bridges_a[0],)},
            "listed identity without a chain": {fixture.identity_a: ()},
            "unlisted bridge key": {fixture.identity_b: fixture.bridges_b},
            "bridge key absent": {},
        }
        for label, bridges in cases.items():
            with self.subTest(label), self.assertRaises(ReappearanceRebindingError):
                ReappearanceRebindingAdapter().propose(
                    self.matching_request(
                        fixture, identity_ids=[fixture.identity_a], bridges=bridges
                    ),
                    fixture.artifacts,
                )
        self.assert_unchanged(fixture.store, before)

    # -- 8 -----------------------------------------------------------------

    def test_new_tick_not_after_last_observed_tick_rejects(self) -> None:
        fixture = build_fixture()
        before = self.state(fixture.store)
        cases = (
            (LAST_OBSERVED_TICK, NEW_TICKS[0]),
            (12, NEW_TICKS[0]),
            (0, LAST_OBSERVED_TICK, NEW_TICKS[0]),
            (NEW_TICKS[0], NEW_TICKS[0]),
        )
        for new_ticks in cases:
            with self.subTest(new_ticks=new_ticks), self.assertRaises(ReappearanceRebindingError):
                ReappearanceRebindingAdapter().propose(
                    self.matching_request(
                        fixture,
                        identity_ids=[fixture.identity_a],
                        bridges={fixture.identity_a: fixture.bridges_a},
                        new_ticks=new_ticks,
                    ),
                    fixture.artifacts,
                )
        self.assert_unchanged(fixture.store, before)

    # -- 9 -----------------------------------------------------------------

    def test_observation_bound_to_another_identity_rejects_at_both_boundaries(self) -> None:
        fixture = build_fixture()
        # (24, observation:b-024) is already bound to identity B.
        foreign_chain = (
            bridge(
                fixture.store,
                fixture.artifacts,
                (LAST_OBSERVED_TICK, primitive("observation:b-024")),
                (NEW_TICKS[0], primitive("observation:a-060")),
            ),
            fixture.bridges_a[1],
        )
        before = self.state(fixture.store)
        with self.assertRaises(ReappearanceRebindingError):
            ReappearanceRebindingAdapter().propose(
                self.matching_request(
                    fixture,
                    identity_ids=[fixture.identity_a],
                    bridges={fixture.identity_a: foreign_chain},
                ),
                fixture.artifacts,
            )
        self.assert_unchanged(fixture.store, before)

        _, _, proposal = self.accepted_rebinding(fixture)
        wrong_ownership = tampered_proposal(
            proposal, strings={"observation:a-084": "observation:b-024"}
        )
        self.assertNotEqual(wrong_ownership.transaction.changes, proposal.transaction.changes)
        before = self.state(fixture.store)
        with self.assertRaises((ReappearanceRebindingError, ProposalArtifactError, DocumentError)):
            ProposalAcceptor().accept(fixture.store, wrong_ownership, fixture.artifacts)
        self.assert_unchanged(fixture.store, before)
        self.assertEqual(
            [item["tick"] for item in self.bindings(fixture.store, fixture.identity_a)],
            [0, LAST_OBSERVED_TICK],
        )

    # -- 10 ----------------------------------------------------------------

    def test_duplicate_binding_tick_and_unproven_pair_reject_atomically(self) -> None:
        fixture = build_fixture()
        _, _, proposal = self.accepted_rebinding(fixture)
        before = self.state(fixture.store)
        duplicates = tampered_proposal(proposal, numbers={NEW_TICKS[1]: NEW_TICKS[0]})
        self.assertNotEqual(duplicates.transaction.changes, proposal.transaction.changes)
        with self.assertRaises((ReappearanceRebindingError, ProposalArtifactError, DocumentError)):
            ProposalAcceptor().accept(fixture.store, duplicates, fixture.artifacts)
        self.assert_unchanged(fixture.store, before)

        unproven = tampered_proposal(
            proposal, strings={"observation:a-084": "observation:forged-084"}
        )
        self.assertNotEqual(unproven.transaction.changes, proposal.transaction.changes)
        with self.assertRaises((ReappearanceRebindingError, ProposalArtifactError, DocumentError)):
            ProposalAcceptor().accept(fixture.store, unproven, fixture.artifacts)
        self.assert_unchanged(fixture.store, before)
        self.assertEqual(
            [item["tick"] for item in self.bindings(fixture.store, fixture.identity_a)],
            [0, LAST_OBSERVED_TICK],
        )

    # -- 11 ----------------------------------------------------------------

    def test_stale_identity_baseline_rejects_with_head_mismatch(self) -> None:
        fixture = build_fixture()
        _, _, promotion = self.accepted_rebinding(fixture)
        matching = ReappearanceRebindingAdapter().propose(
            self.matching_request(
                fixture,
                identity_ids=[fixture.identity_a],
                bridges={fixture.identity_a: fixture.bridges_a},
            ),
            fixture.artifacts,
        )
        transform = copy.deepcopy(
            fixture.store.get_document(fixture.store.head)["groups"][0]["transform"]
        )
        transform["translate"] = [7, 9]
        fixture.store.commit(
            fixture.store.head,
            Transaction(
                "transaction:advance-head-before-stale-reappearance-rebinding",
                (SetGroupTransformChange(GROUP_ID, transform),),
            ),
        )
        before = self.state(fixture.store)
        for stale in (matching, promotion):
            with self.assertRaisesRegex(ProposalConflictError, "does not match head"):
                ProposalAcceptor().accept(fixture.store, stale, fixture.artifacts)
            self.assert_unchanged(fixture.store, before)
        self.assertEqual(
            [item["id"] for item in before["temporal_identities"]],
            [fixture.identity_a, fixture.identity_b],
        )

    # -- 12 ----------------------------------------------------------------

    def test_tampered_rebinding_change_bypassing_matching_artifact_rejects(self) -> None:
        fixture = build_fixture()
        artifact_id, candidate, _ = self.accepted_rebinding(fixture)
        forged = forged_matching_artifact(fixture, artifact_id, new_ticks=(NEW_TICKS[0],))
        fixture.store.commit(
            fixture.store.head,
            Transaction(
                "transaction:accept-forged-reappearance-evidence",
                (AppendReferencesChange((forged.document_reference(),)),),
            ),
        )
        untouched = ReappearanceRebindingPromotionAdapter().propose(
            request(
                fixture.store,
                artifact_ids=(artifact_id,),
                options={
                    "temporal_identity_id": fixture.identity_a,
                    "candidate_id": candidate["candidate_id"],
                },
            ),
            fixture.artifacts,
        )
        tampered = tampered_proposal(
            untouched,
            strings={artifact_id: forged.artifact_id},
            references={artifact_id: forged.document_reference()},
        )
        self.assertNotEqual(tampered.transaction.changes, untouched.transaction.changes)
        before = self.state(fixture.store)
        with self.assertRaises((ProposalArtifactError, DocumentError)):
            ProposalAcceptor().accept(fixture.store, tampered, fixture.artifacts)
        self.assert_unchanged(fixture.store, before)
        self.assertEqual(
            [item["tick"] for item in self.bindings(fixture.store, fixture.identity_a)],
            [0, LAST_OBSERVED_TICK],
        )

    # -- 13 ----------------------------------------------------------------

    def test_rebinding_authors_nothing_at_a_missing_tick(self) -> None:
        fixture = build_fixture()
        _, _, proposal = self.accepted_rebinding(fixture)
        before = self.state(fixture.store)
        ProposalAcceptor().accept(fixture.store, proposal, fixture.artifacts)
        after = self.state(fixture.store)
        # No Track or Keyframe: the whole animation section is byte-identical.
        self.assertEqual(canonical_bytes(after["animation"]), canonical_bytes(before["animation"]))
        # No observation, binding or lineage record materializes a missing tick.
        for identity in after["temporal_identities"]:
            ticks = [item["tick"] for item in identity["bindings"]]
            for missing in MISSING_TICKS:
                self.assertNotIn(missing, ticks)
            self.assertTrue(ticks)
        self.assertEqual(
            [item["tick"] for item in self.bindings(fixture.store, fixture.identity_a)],
            [0, LAST_OBSERVED_TICK, *NEW_TICKS],
        )

    # -- 14 ----------------------------------------------------------------

    def test_rebinding_appends_only_and_preserves_earlier_bindings(self) -> None:
        fixture = build_fixture()
        _, _, proposal = self.accepted_rebinding(fixture)
        before = self.state(fixture.store)
        ProposalAcceptor().accept(fixture.store, proposal, fixture.artifacts)
        after = self.state(fixture.store)
        self.assertEqual(
            [item["id"] for item in after["temporal_identities"]],
            [item["id"] for item in before["temporal_identities"]],
        )
        previous = next(
            item for item in before["temporal_identities"] if item["id"] == fixture.identity_a
        )["bindings"]
        current = next(
            item for item in after["temporal_identities"] if item["id"] == fixture.identity_a
        )["bindings"]
        self.assertEqual(current[: len(previous)], previous)
        self.assertEqual(canonical_bytes(current[: len(previous)]), canonical_bytes(previous))
        self.assertEqual(len(current), len(previous) + len(NEW_TICKS))
        untouched = next(
            item for item in after["temporal_identities"] if item["id"] == fixture.identity_b
        )["bindings"]
        self.assertEqual(
            untouched,
            next(
                item for item in before["temporal_identities"] if item["id"] == fixture.identity_b
            )["bindings"],
        )

    # -- 15 ----------------------------------------------------------------

    def test_cross_version_media_is_mutually_unreadable(self) -> None:
        fixture = build_fixture()
        _, artifact_id, payload = self.propose_matching(
            fixture,
            self.matching_request(
                fixture,
                identity_ids=[fixture.identity_a],
                bridges={fixture.identity_a: fixture.bridges_a},
            ),
        )
        snapshot = fixture.artifacts.get(artifact_id)
        self.assertEqual(read_reappearance_rebinding(snapshot), payload)
        r2_policy = fixture.artifacts.import_bytes(
            canonical_bytes({"schema_version": "svm-multi-gap-observation-policy-0.2"}),
            media_type=MULTI_GAP_POLICY_MEDIA_TYPE,
            kind=ArtifactKind.DERIVED,
        )
        with self.assertRaises(ReappearanceRebindingError):
            read_reappearance_rebinding(r2_policy)
        r3_matching = fixture.artifacts.import_bytes(
            canonical_bytes({"schema_version": MATCHING_SCHEMA}),
            media_type=MATCHING_MEDIA_TYPE,
            kind=ArtifactKind.DERIVED,
        )
        with self.assertRaises(MultiGapObservationError):
            read_multi_gap_policy(r3_matching)

    # -- 16 ----------------------------------------------------------------

    def test_observation_id_reuse_across_ticks_is_rejected(self) -> None:
        fixture = build_fixture()
        # Inference: the tick-84 reappearance recycles the identity's tick-24
        # observation ID, so one occurrence would be bound at two ticks.
        recycled = bridge(
            fixture.store,
            fixture.artifacts,
            (NEW_TICKS[0], primitive("observation:a-060")),
            (NEW_TICKS[1], primitive("observation:a-024")),
        )
        before = self.state(fixture.store)
        with self.assertRaises(ReappearanceRebindingError):
            ReappearanceRebindingAdapter().propose(
                self.matching_request(
                    fixture,
                    identity_ids=[fixture.identity_a],
                    bridges={fixture.identity_a: (fixture.bridges_a[0], recycled)},
                ),
                fixture.artifacts,
            )
        self.assert_unchanged(fixture.store, before)

        # Apply: a rebinding Change that moves an existing observation ID to a
        # new tick rejects atomically.
        _, _, proposal = self.accepted_rebinding(fixture)
        tampered = tampered_proposal(proposal, strings={"observation:a-060": "observation:a-024"})
        self.assertNotEqual(tampered.transaction.changes, proposal.transaction.changes)
        before = self.state(fixture.store)
        with self.assertRaises((ReappearanceRebindingError, ProposalArtifactError, DocumentError)):
            ProposalAcceptor().accept(fixture.store, tampered, fixture.artifacts)
        self.assert_unchanged(fixture.store, before)
        self.assertEqual(
            [item["tick"] for item in self.bindings(fixture.store, fixture.identity_a)],
            [0, LAST_OBSERVED_TICK],
        )

    # -- 17 ----------------------------------------------------------------

    def test_forged_matching_artifact_is_rejected_on_acceptance(self) -> None:
        fixture = build_fixture()
        proposal, artifact_id, payload = self.propose_matching(
            fixture,
            self.matching_request(
                fixture,
                identity_ids=[fixture.identity_a],
                bridges={fixture.identity_a: fixture.bridges_a},
            ),
        )
        forged_payload = copy.deepcopy(payload)
        forged_candidate = forged_payload["candidates"][0]
        forged_candidate["pairs"][-1]["target_observation_id"] = "observation:forged-084"
        content = {
            "temporal_identity_id": forged_candidate["temporal_identity_id"],
            "last_observed_tick": forged_candidate["last_observed_tick"],
            "new_ticks": forged_candidate["new_ticks"],
            "bridge_artifact_ids": forged_candidate["bridge_artifact_ids"],
            "pairs": forged_candidate["pairs"],
        }
        forged_candidate["candidate_id"] = (
            "candidate:reappearance:" + hashlib.sha256(canonical_bytes(content)).hexdigest()
        )
        original = fixture.artifacts.get(artifact_id)
        forged = fixture.artifacts.import_bytes(
            canonical_bytes(forged_payload),
            media_type=original.media_type,
            kind=original.kind,
            provenance=original.provenance,
        )
        # Media, schema, canonical JSON and candidate hashes are all valid; only
        # the accepted R0 chain refuses to reproduce the recorded pair.
        self.assertEqual(read_reappearance_rebinding(forged), forged_payload)
        tampered = tampered_proposal(
            proposal,
            strings={artifact_id: forged.artifact_id},
            references={artifact_id: forged.document_reference()},
        )
        self.assertNotEqual(tampered.transaction.changes, proposal.transaction.changes)
        before = self.state(fixture.store)
        with self.assertRaises(ProposalArtifactError):
            ProposalAcceptor().accept(fixture.store, tampered, fixture.artifacts)
        self.assert_unchanged(fixture.store, before)
        after = fixture.store.get_document(fixture.store.head)
        self.assertEqual(after["references"], before["document"]["references"])
        self.assertEqual(after["temporal_identities"], before["document"]["temporal_identities"])
        self.assertEqual(
            after["animation"]["content"],
            before["document"]["animation"]["content"],
        )

    # -- 18 ----------------------------------------------------------------

    def test_tampered_candidate_state_is_rejected_on_promotion(self) -> None:
        fixture = build_fixture(shared_tick60=True)
        identity_ids = [fixture.identity_a, fixture.identity_b]
        bridges = {
            fixture.identity_a: fixture.bridges_a,
            fixture.identity_b: fixture.bridges_b,
        }
        artifact_id, payload = self.accept_matching(
            fixture, identity_ids=identity_ids, bridges=bridges
        )
        candidate = self.candidate(payload, fixture.identity_a)
        self.assertEqual(candidate["state"], AMBIGUOUS)
        forged_payload = copy.deepcopy(payload)
        # State is not part of the candidate_id hash input (INV-R3-002), so this
        # forgery stays schema-valid while contradicting the derived state.
        self.candidate(forged_payload, fixture.identity_a)["state"] = SUPPORTED_REBIND
        original = fixture.artifacts.get(artifact_id)
        forged = fixture.artifacts.import_bytes(
            canonical_bytes(forged_payload),
            media_type=original.media_type,
            kind=original.kind,
            provenance=original.provenance,
        )
        self.assertEqual(read_reappearance_rebinding(forged), forged_payload)
        fixture.store.commit(
            fixture.store.head,
            Transaction(
                "transaction:accept-state-tampered-reappearance-evidence",
                (AppendReferencesChange((forged.document_reference(),)),),
            ),
        )
        before = self.state(fixture.store)
        try:
            proposal = self.promotion(
                fixture,
                artifact_id=forged.artifact_id,
                identity_id=fixture.identity_a,
                candidate_id=candidate["candidate_id"],
            )
        except ReappearanceRebindingError:
            self.assert_unchanged(fixture.store, before)
        else:
            with self.assertRaises(ProposalArtifactError):
                ProposalAcceptor().accept(fixture.store, proposal, fixture.artifacts)
            self.assert_unchanged(fixture.store, before)
        for identity_id in identity_ids:
            self.assertEqual(
                [item["tick"] for item in self.bindings(fixture.store, identity_id)],
                [0, LAST_OBSERVED_TICK],
            )

    # -- 4 regression ------------------------------------------------------

    def test_same_tick_ambiguity_remains_ambiguous(self) -> None:
        fixture = build_fixture(shared_tick60=True)
        identity_ids = [fixture.identity_a, fixture.identity_b]
        bridges = {
            fixture.identity_a: fixture.bridges_a,
            fixture.identity_b: fixture.bridges_b,
        }
        artifact_id, payload = self.accept_matching(
            fixture, identity_ids=identity_ids, bridges=bridges
        )
        for identity_id in identity_ids:
            candidate = self.candidate(payload, identity_id)
            self.assertEqual(candidate["state"], AMBIGUOUS)
            self.assertEqual(
                candidate["pairs"][0]["target_observation_id"],
                "observation:a-060",
            )
        before = self.state(fixture.store)
        for identity_id in identity_ids:
            with self.assertRaises((ReappearanceRebindingError, ProposalArtifactError)):
                ProposalAcceptor().accept(
                    fixture.store,
                    self.promotion(
                        fixture,
                        artifact_id=artifact_id,
                        identity_id=identity_id,
                        candidate_id=self.candidate(payload, identity_id)["candidate_id"],
                    ),
                    fixture.artifacts,
                )
            self.assert_unchanged(fixture.store, before)
            self.assertEqual(
                [item["tick"] for item in self.bindings(fixture.store, identity_id)],
                [0, LAST_OBSERVED_TICK],
            )

    # -- 16 (acceptance breadth) ------------------------------------------

    def test_scene_fragment_changes_cannot_carry_matching_evidence(self) -> None:
        fixture = build_fixture()
        proposal, artifact_id, _ = self.propose_matching(
            fixture,
            self.matching_request(
                fixture,
                identity_ids=[fixture.identity_a],
                bridges={fixture.identity_a: fixture.bridges_a},
            ),
        )
        reference = fixture.artifacts.get(artifact_id).document_reference()
        before = self.state(fixture.store)
        bypass = replace(
            proposal,
            transaction=replace(
                proposal.transaction,
                changes=(AppendSceneFragmentChange((), (), (), (), (), (reference,)),),
            ),
            required_artifact_ids=(artifact_id,),
        )
        with self.assertRaises((ProposalArtifactError, DocumentError, ValueError)):
            ProposalAcceptor().accept(fixture.store, bypass, fixture.artifacts)
        self.assert_unchanged(fixture.store, before)

    def test_matching_change_must_carry_every_document_identity(self) -> None:
        fixture = build_fixture()
        proposal, _, _ = self.propose_matching(
            fixture,
            self.matching_request(
                fixture,
                identity_ids=[fixture.identity_a],
                bridges={fixture.identity_a: fixture.bridges_a},
            ),
        )
        change = proposal.transaction.changes[0]
        self.assertGreaterEqual(len(change.temporal_identities), 2)
        subset = replace(
            change,
            temporal_identities=tuple(
                item for item in change.temporal_identities if item["id"] != fixture.identity_b
            ),
        )
        before = self.state(fixture.store)
        with self.assertRaises((ProposalArtifactError, DocumentError, ValueError)):
            ProposalAcceptor().accept(
                fixture.store,
                replace(proposal, transaction=replace(proposal.transaction, changes=(subset,))),
                fixture.artifacts,
            )
        self.assert_unchanged(fixture.store, before)

    def test_bridge_link_discontinuity_rejects(self) -> None:
        fixture = build_fixture()
        disconnected = bridge(
            fixture.store,
            fixture.artifacts,
            (NEW_TICKS[0], decoy("observation:disconnected-060")),
            (NEW_TICKS[1], primitive("observation:a-084")),
        )
        before = self.state(fixture.store)
        with self.assertRaises(ReappearanceRebindingError):
            ReappearanceRebindingAdapter().propose(
                self.matching_request(
                    fixture,
                    identity_ids=[fixture.identity_a],
                    bridges={fixture.identity_a: (fixture.bridges_a[0], disconnected)},
                ),
                fixture.artifacts,
            )
        self.assert_unchanged(fixture.store, before)

    def test_unlisted_identity_cross_tick_reuse_rejects_on_acceptance(self) -> None:
        fixture = build_fixture()
        proposal, artifact_id, _ = self.propose_matching(
            fixture,
            self.matching_request(
                fixture,
                identity_ids=[fixture.identity_a],
                bridges={fixture.identity_a: fixture.bridges_a},
            ),
        )
        change = proposal.transaction.changes[0]
        forged_identities = list(change.temporal_identities)
        for identity in forged_identities:
            if identity["id"] == fixture.identity_b:
                # The unlisted identity recycles an observation ID across ticks;
                # accepted evidence must reject the whole Document state.
                identity["bindings"].append(
                    {"tick": NEW_TICKS[0], "observation_id": "observation:b-024"}
                )
        resolved = {artifact_id: fixture.artifacts.get(artifact_id)}
        for reference in change.bridge_references:
            resolved[reference["id"]] = fixture.artifacts.get(reference["id"])
        with self.assertRaises(ValueError):
            verify_attach_reappearance_evidence_change(
                replace(change, temporal_identities=tuple(forged_identities)), resolved
            )

    def test_unlisted_identity_pair_reuse_rejects_through_acceptor(self) -> None:
        fixture = build_fixture()
        proposal, artifact_id, payload = self.propose_matching(
            fixture,
            self.matching_request(
                fixture,
                identity_ids=[fixture.identity_a],
                bridges={fixture.identity_a: fixture.bridges_a},
            ),
        )
        document = copy.deepcopy(fixture.store.get_document(fixture.store.head))
        for identity in document["temporal_identities"]:
            if identity["id"] == fixture.identity_b:
                identity["bindings"].append(
                    {"tick": NEW_TICKS[0], "observation_id": "observation:a-084"}
                )
        store = RevisionStore.create(document)
        forged_payload = copy.deepcopy(payload)
        forged_payload["source_revision_id"] = store.head
        original = fixture.artifacts.get(artifact_id)
        forged = fixture.artifacts.import_bytes(
            canonical_bytes(forged_payload),
            media_type=original.media_type,
            kind=original.kind,
            provenance=evidence_provenance(forged_payload),
        )
        change = proposal.transaction.changes[0]
        forged_change = replace(
            change,
            evidence_reference=forged.document_reference(),
            source_revision_id=store.head,
            temporal_identities=tuple(
                copy.deepcopy(item) for item in document["temporal_identities"]
            ),
        )
        bridge_ids = tuple(reference["id"] for reference in change.bridge_references)
        forged_proposal = replace(
            proposal,
            base_revision_id=store.head,
            transaction=replace(proposal.transaction, changes=(forged_change,)),
            required_artifact_ids=(forged.artifact_id, *bridge_ids),
            preview_artifacts=(),
        )
        before = self.state(store)
        with self.assertRaises(ProposalArtifactError):
            ProposalAcceptor().accept(store, forged_proposal, fixture.artifacts)
        self.assert_unchanged(store, before)

    def test_media_guard_covers_every_reference_carrying_change(self) -> None:
        from svm.change_authority import change_authority
        from svm.revisions import (
            ImportLayeredSceneChange,
            ImportPrimitiveSequenceChange,
            ImportRasterLayerEvidenceChange,
            ReplaceSceneFragmentChange,
        )

        fixture = build_fixture()
        _, artifact_id, _ = self.propose_matching(
            fixture,
            self.matching_request(
                fixture,
                identity_ids=[fixture.identity_a],
                bridges={fixture.identity_a: fixture.bridges_a},
            ),
        )
        reference = fixture.artifacts.get(artifact_id).document_reference()
        resolved = {artifact_id: fixture.artifacts.get(artifact_id)}
        fragment = AppendSceneFragmentChange((), (), (), (), (), (reference,))
        cases = {
            "replace_scene": ReplaceSceneFragmentChange((), (), (), (), (), (), (), (reference,)),
            "layered": ImportLayeredSceneChange(fragment, "guard"),
            "primitive": ImportPrimitiveSequenceChange(fragment, "guard"),
            "raster": ImportRasterLayerEvidenceChange((), (reference,), "guard"),
        }
        for name, change in cases.items():
            with self.subTest(change=name):
                authority = change_authority(change)
                self.assertIsNotNone(authority)
                verifier = authority.artifact_verifier
                self.assertIsNotNone(verifier)
                with self.assertRaises(ValueError):
                    verifier(change, resolved)

    def test_rebind_verifier_rejects_cross_tick_reuse(self) -> None:
        fixture = build_fixture()
        artifact_id, _, proposal = self.accepted_rebinding(fixture)
        change = proposal.transaction.changes[0]
        forged_identities = list(change.temporal_identities)
        for identity in forged_identities:
            if identity["id"] == fixture.identity_b:
                identity["bindings"].append(
                    {"tick": NEW_TICKS[0], "observation_id": "observation:b-024"}
                )
        resolved = {artifact_id: fixture.artifacts.get(artifact_id)}
        for reference in change.bridge_references:
            resolved[reference["id"]] = fixture.artifacts.get(reference["id"])
        with self.assertRaises(ValueError):
            verify_rebind_temporal_identity_change(
                replace(change, temporal_identities=tuple(forged_identities)), resolved
            )

    def test_source_side_cross_tick_reuse_rejects_on_acceptance(self) -> None:
        fixture = build_fixture()
        proposal, artifact_id, _ = self.propose_matching(
            fixture,
            self.matching_request(
                fixture,
                identity_ids=[fixture.identity_a],
                bridges={fixture.identity_a: fixture.bridges_a},
            ),
        )
        change = proposal.transaction.changes[0]
        forged_identities = list(change.temporal_identities)
        for identity in forged_identities:
            if identity["id"] == fixture.identity_b:
                # A bridge source observation recycled at another tick must also reject.
                identity["bindings"].append(
                    {"tick": NEW_TICKS[0], "observation_id": "observation:a-024"}
                )
        resolved = {artifact_id: fixture.artifacts.get(artifact_id)}
        for reference in change.bridge_references:
            resolved[reference["id"]] = fixture.artifacts.get(reference["id"])
        with self.assertRaises(ValueError):
            verify_attach_reappearance_evidence_change(
                replace(change, temporal_identities=tuple(forged_identities)), resolved
            )


if __name__ == "__main__":
    unittest.main()
