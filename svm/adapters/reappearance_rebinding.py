from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Any

from ..artifacts import ArtifactKind, ArtifactRepository, ArtifactSnapshot
from ..evaluator import canonical_bytes
from ..proposals import (
    AdapterRequest,
    GeneratorProvenance,
    PreviewArtifact,
    Proposal,
    ProposalPreview,
)
from ..revisions import (
    AttachReappearanceRebindingEvidenceChange,
    RebindTemporalIdentityChange,
    Transaction,
)
from .temporal_correspondence import (
    EVIDENCE_MEDIA_TYPE,
)
from .temporal_correspondence import (
    INFERENCE_IDENTITY as R0_INFERENCE_IDENTITY,
)
from .temporal_correspondence import (
    POLICY_IDENTITY as R0_POLICY_IDENTITY,
)

POLICY = "svm-reappearance-rebinding@0.1"
SCHEMA = "svm-reappearance-rebinding-0.1"
MEDIA_TYPE = "application/vnd.svm.reappearance-rebinding+json;version=0.1"
AUTHORING_IDENTITY = "svm-reappearance-rebinding-authoring@0.1"
MATCHING_ADAPTER_ID = "adapter:reappearance-rebinding"
PROMOTION_ADAPTER_ID = "adapter:reappearance-rebinding-promotion"
ADAPTER_VERSION = "0.1"

SUPPORTED_REBIND = "SUPPORTED_REBIND"
AMBIGUOUS = "AMBIGUOUS"
UNSUPPORTED = "UNSUPPORTED"
NOT_CONTINUOUS = "NOT_CONTINUOUS"

CANDIDATE_FIELDS = frozenset(
    {
        "candidate_id",
        "temporal_identity_id",
        "last_observed_tick",
        "new_ticks",
        "bridge_artifact_ids",
        "pairs",
        "state",
    }
)
PAIR_FIELDS = frozenset(
    {"source_tick", "source_observation_id", "target_tick", "target_observation_id"}
)
PAYLOAD_FIELDS = frozenset(
    {
        "schema_version",
        "policy_identity",
        "source_revision_id",
        "temporal_identity_ids",
        "new_ticks",
        "bridge_artifact_ids",
        "candidates",
    }
)


class ReappearanceRebindingError(ValueError):
    pass


@dataclass(frozen=True)
class _Claim:
    """One considered identity's evidence-only rebinding claim."""

    identity_id: str
    record: dict[str, Any]
    supported: bool
    targets: frozenset[tuple[int, str]]


class ReappearanceRebindingAdapter:
    """Match an accepted reappearance against existing Temporal Identities.

    Matching is evidence-only: it produces one immutable DERIVED Artifact and
    never creates, extends, or removes an identity, Track, Keyframe, or Camera
    value.
    """

    adapter_id = MATCHING_ADAPTER_ID
    adapter_version = ADAPTER_VERSION

    def propose(self, request: AdapterRequest, artifacts: ArtifactRepository) -> Proposal:
        if request.scope not in {(), ("document",)}:
            raise ReappearanceRebindingError("Reappearance matching scope must be document")
        identity_ids, new_ticks, chains = _matching_options(request.options)
        declared = [
            artifact_id for identity_id in identity_ids for artifact_id in chains[identity_id]
        ]
        if len(request.artifact_ids) != len(set(request.artifact_ids)) or set(
            request.artifact_ids
        ) != set(declared):
            raise ReappearanceRebindingError(
                "Reappearance matching requires exactly the declared accepted R0 bridge Artifacts"
            )
        document = request.document
        references = {
            artifact_id: _accepted_reference(document, artifact_id)
            for artifact_id in dict.fromkeys(declared)
        }
        snapshots = {
            artifact_id: artifacts.resolve_reference(reference)
            for artifact_id, reference in references.items()
        }
        document_identities = document.get("temporal_identities", [])
        records, bridge_ids, advisory = _records(
            identity_ids,
            document_identities,
            new_ticks,
            {identity_id: chains[identity_id] for identity_id in identity_ids},
            snapshots,
        )
        payload: dict[str, Any] = {
            "schema_version": SCHEMA,
            "policy_identity": POLICY,
            "source_revision_id": request.base_revision_id,
            "temporal_identity_ids": list(identity_ids),
            "new_ticks": list(new_ticks),
            "bridge_artifact_ids": bridge_ids,
            "candidates": records,
        }
        if advisory is not None:
            payload["advisory"] = advisory
        evidence = artifacts.import_bytes(
            canonical_bytes(payload),
            media_type=MEDIA_TYPE,
            kind=ArtifactKind.DERIVED,
            provenance=evidence_provenance(payload),
        )
        generator = GeneratorProvenance(
            self.adapter_id,
            self.adapter_version,
            "svm-reappearance-rebinding",
            POLICY,
            copy.deepcopy(request.options),
        )
        digest = hashlib.sha256(
            canonical_bytes(
                {
                    "base": request.base_revision_id,
                    "generator": asdict(generator),
                    "evidence": evidence.artifact_id,
                }
            )
        ).hexdigest()[:16]
        bridge_references = tuple(references[artifact_id] for artifact_id in bridge_ids)
        change = AttachReappearanceRebindingEvidenceChange(
            evidence.document_reference(),
            bridge_references,
            tuple(copy.deepcopy(item) for item in document_identities),
            tuple(identity_ids),
            tuple(new_ticks),
            request.base_revision_id,
        )
        return Proposal(
            proposal_id=f"proposal:reappearance-rebinding:{digest}",
            base_revision_id=request.base_revision_id,
            generator=generator,
            transaction=Transaction(
                transaction_id=f"transaction:reappearance-rebinding:{digest}",
                changes=(change,),
                message="Attach reappearance rebinding evidence",
            ),
            preview_artifacts=(
                PreviewArtifact(evidence.artifact_id, evidence.content_hash, evidence.media_type),
            ),
            preview=ProposalPreview(),
            required_artifact_ids=tuple(dict.fromkeys((evidence.artifact_id, *bridge_ids))),
            notes=(
                "Evidence-only reappearance matching; no identity, binding, Track, Keyframe or "
                "Camera value is created"
            ),
        )


class ReappearanceRebindingPromotionAdapter:
    """Extend exactly one existing identity from an explicit candidate selection."""

    adapter_id = PROMOTION_ADAPTER_ID
    adapter_version = ADAPTER_VERSION

    def propose(self, request: AdapterRequest, artifacts: ArtifactRepository) -> Proposal:
        if request.scope not in {(), ("document",)}:
            raise ReappearanceRebindingError("Reappearance rebinding scope must be document")
        if set(request.options) != {"temporal_identity_id", "candidate_id"}:
            raise ReappearanceRebindingError(
                "Reappearance rebinding requires explicit temporal_identity_id and candidate_id"
            )
        identity_id = request.options["temporal_identity_id"]
        candidate_id = request.options["candidate_id"]
        if not isinstance(identity_id, str) or not isinstance(candidate_id, str):
            raise ReappearanceRebindingError(
                "Reappearance rebinding options must be string identifiers"
            )
        if len(request.artifact_ids) != 1:
            raise ReappearanceRebindingError(
                "Reappearance rebinding requires one accepted matching Artifact"
            )
        reference = _accepted_reference(request.document, request.artifact_ids[0])
        snapshot = artifacts.resolve_reference(reference)
        payload = read_reappearance_rebinding(snapshot)
        identity_ids = list(payload["temporal_identity_ids"])
        new_ticks = list(payload["new_ticks"])
        chains = {
            item["temporal_identity_id"]: list(item["bridge_artifact_ids"])
            for item in payload["candidates"]
        }
        all_identities = [
            copy.deepcopy(item) for item in request.document.get("temporal_identities", [])
        ]
        bridge_references = tuple(
            _accepted_reference(request.document, artifact_id)
            for artifact_id in payload["bridge_artifact_ids"]
        )
        bridge_snapshots = {
            bridge_reference["id"]: artifacts.resolve_reference(bridge_reference)
            for bridge_reference in bridge_references
        }
        baseline_identities = _baseline_identities(
            all_identities, payload["candidates"], new_ticks, bridge_snapshots
        )
        records, _, _ = _records(
            identity_ids, baseline_identities, new_ticks, chains, bridge_snapshots
        )
        if records != payload["candidates"]:
            raise ReappearanceRebindingError(
                "Reappearance candidate state does not reproduce from accepted evidence"
            )
        matches = [item for item in records if item["candidate_id"] == candidate_id]
        if len(matches) != 1:
            raise ReappearanceRebindingError(
                f"Unknown reappearance candidate {candidate_id} in accepted matching evidence"
            )
        candidate = matches[0]
        if candidate["temporal_identity_id"] != identity_id:
            raise ReappearanceRebindingError(
                "Selected reappearance candidate does not belong to the selected identity"
            )
        if candidate["state"] != SUPPORTED_REBIND:
            raise ReappearanceRebindingError(
                f"Only a {SUPPORTED_REBIND} candidate may be explicitly rebound "
                f"(candidate state is {candidate['state']})"
            )
        identity = next(
            (
                item
                for item in request.document.get("temporal_identities", [])
                if item.get("id") == identity_id
            ),
            None,
        )
        if identity is None:
            raise ReappearanceRebindingError(f"Unknown temporal identity {identity_id}")
        new_bindings = tuple(
            {"tick": pair["target_tick"], "observation_id": pair["target_observation_id"]}
            for pair in candidate["pairs"]
        )
        change = RebindTemporalIdentityChange(
            reference,
            bridge_references,
            candidate_id,
            copy.deepcopy(identity),
            new_bindings,
            request.base_revision_id,
            tuple(all_identities),
            tuple(payload["temporal_identity_ids"]),
            tuple(payload["new_ticks"]),
        )
        generator = GeneratorProvenance(
            self.adapter_id,
            self.adapter_version,
            "svm-reappearance-rebinding-promotion",
            AUTHORING_IDENTITY,
            {
                "matching_artifact_id": snapshot.artifact_id,
                "temporal_identity_id": identity_id,
                "candidate_id": candidate_id,
            },
        )
        digest = hashlib.sha256(
            canonical_bytes(
                {
                    "base": request.base_revision_id,
                    "generator": asdict(generator),
                    "bindings": list(new_bindings),
                }
            )
        ).hexdigest()[:16]
        return Proposal(
            proposal_id=f"proposal:reappearance-rebinding-promotion:{digest}",
            base_revision_id=request.base_revision_id,
            generator=generator,
            transaction=Transaction(
                transaction_id=f"transaction:reappearance-rebinding-promotion:{digest}",
                changes=(change,),
                message="Explicitly extend one temporal identity through a reappearance",
            ),
            preview=ProposalPreview(),
            required_artifact_ids=(
                snapshot.artifact_id,
                *payload["bridge_artifact_ids"],
            ),
            notes=(
                "Explicit rebinding appends forward bindings only; no earlier binding, identity, "
                "Track, Keyframe or Camera value changes"
            ),
        )


def _matching_options(
    options: dict[str, Any],
) -> tuple[list[str], list[int], dict[str, list[str]]]:
    if set(options) != {"temporal_identity_ids", "new_ticks", "bridges"}:
        raise ReappearanceRebindingError(
            "Reappearance matching requires explicit temporal_identity_ids, new_ticks and bridges"
        )
    identity_ids = options["temporal_identity_ids"]
    if (
        not isinstance(identity_ids, list)
        or not identity_ids
        or any(not isinstance(item, str) or not item for item in identity_ids)
        or len(identity_ids) != len(set(identity_ids))
    ):
        raise ReappearanceRebindingError(
            "temporal_identity_ids must be a non-empty ordered unique identity list"
        )
    new_ticks = options["new_ticks"]
    if (
        not isinstance(new_ticks, list)
        or not new_ticks
        or any(type(tick) is not int or tick <= 0 for tick in new_ticks)
        or new_ticks != sorted(set(new_ticks))
    ):
        raise ReappearanceRebindingError(
            "new_ticks must be a non-empty strictly increasing list of positive integers"
        )
    bridges = options["bridges"]
    if not isinstance(bridges, dict) or set(bridges) != set(identity_ids):
        raise ReappearanceRebindingError(
            "bridges must map exactly the considered identity IDs to their own R0 chains"
        )
    chains: dict[str, list[str]] = {}
    for identity_id in identity_ids:
        chain = bridges[identity_id]
        if (
            not isinstance(chain, list)
            or not chain
            or any(not isinstance(item, str) or not item for item in chain)
            or len(chain) != len(set(chain))
        ):
            raise ReappearanceRebindingError(
                f"Identity {identity_id} requires its own non-empty ordered R0 bridge chain"
            )
        if len(chain) != len(new_ticks):
            raise ReappearanceRebindingError(
                f"Identity {identity_id} requires one contiguous R0 bridge per reappearance tick"
            )
        chains[identity_id] = chain
    return identity_ids, new_ticks, chains


def _baseline_identities(
    identities: list[dict[str, Any]],
    candidates: list[dict[str, Any]],
    new_ticks: list[int],
    snapshots: dict[str, ArtifactSnapshot],
) -> list[dict[str, Any]]:
    """Slice each current identity back to the baseline recorded by the evidence."""
    by_id = {item.get("id"): item for item in identities}
    baselines: list[dict[str, Any]] = []
    for candidate in candidates:
        identity_id = candidate["temporal_identity_id"]
        identity = by_id.get(identity_id)
        if identity is None:
            raise ReappearanceRebindingError(
                f"Unknown temporal identity {identity_id} in matching evidence"
            )
        last_tick = candidate["last_observed_tick"]
        bindings = [
            copy.deepcopy(binding)
            for binding in identity["bindings"]
            if binding["tick"] <= last_tick
        ]
        if not bindings:
            raise ReappearanceRebindingError(
                "Reappearance candidate baseline is not present in the current identity"
            )
        last_binding = max(bindings, key=lambda item: item["tick"])
        links = _chain_links(
            last_tick,
            new_ticks,
            candidate["bridge_artifact_ids"],
            snapshots,
        )
        if (
            last_binding["tick"] != last_tick
            or last_binding["observation_id"] != links[0]["source_observation_id"]
        ):
            raise ReappearanceRebindingError(
                "STALE_TEMPORAL_IDENTITY: reappearance candidate baseline changed"
            )
        baselines.append({"id": identity_id, "bindings": bindings})
    return baselines


def _records(
    identity_ids: list[str],
    identities: list[dict[str, Any]],
    new_ticks: list[int],
    chains: dict[str, list[str]],
    snapshots: dict[str, ArtifactSnapshot],
) -> tuple[list[dict[str, Any]], list[str], str | None]:
    """Derive every candidate and its state from evidence and current identities."""
    identities_by_id: dict[str, dict[str, Any]] = {}
    owners: dict[tuple[int, str], str] = {}
    observation_ticks: dict[str, set[int]] = {}
    for identity in identities:
        identity_id = identity.get("id")
        if not isinstance(identity_id, str) or identity_id in identities_by_id:
            raise ReappearanceRebindingError("Reappearance temporal identities are invalid")
        bindings = identity.get("bindings")
        if not isinstance(bindings, list):
            raise ReappearanceRebindingError("Reappearance identity bindings are invalid")
        identities_by_id[identity_id] = identity
        for binding in bindings:
            if (
                not isinstance(binding, dict)
                or set(binding) != {"tick", "observation_id"}
                or type(binding["tick"]) is not int
                or not isinstance(binding["observation_id"], str)
            ):
                raise ReappearanceRebindingError("Reappearance identity bindings are invalid")
            key = (binding["tick"], binding["observation_id"])
            if key in owners:
                raise ReappearanceRebindingError(
                    "Reappearance bindings repeat an observation occurrence"
                )
            owners[key] = identity_id
            observation_ticks.setdefault(binding["observation_id"], set()).add(binding["tick"])
    for observation_id, ticks in observation_ticks.items():
        if len(ticks) > 1:
            raise ReappearanceRebindingError(
                f"Observation ID {observation_id} is bound at multiple ticks"
            )
    claims: list[_Claim] = []
    for identity_id in identity_ids:
        identity = identities_by_id.get(identity_id)
        if identity is None:
            raise ReappearanceRebindingError(
                f"Unknown temporal identity {identity_id} in explicit identity list"
            )
        claims.append(
            _claim(
                identity_id,
                identity,
                new_ticks,
                chains[identity_id],
                snapshots,
                owners,
                observation_ticks,
            )
        )
    claims_by_target: dict[tuple[int, str], list[str]] = {}
    for claim in claims:
        if not claim.supported:
            continue
        for target in claim.targets:
            claims_by_target.setdefault(target, []).append(claim.identity_id)
    records = []
    for claim in claims:
        if not claim.supported:
            state = UNSUPPORTED
        elif any(len(claims_by_target[target]) > 1 for target in claim.targets):
            state = AMBIGUOUS
        else:
            state = SUPPORTED_REBIND
        records.append({**claim.record, "state": state})
    bridge_ids = list(
        dict.fromkeys(
            artifact_id for record in records for artifact_id in record["bridge_artifact_ids"]
        )
    )
    advisory = NOT_CONTINUOUS if all(record["state"] == UNSUPPORTED for record in records) else None
    return records, bridge_ids, advisory


def _claim(
    identity_id: str,
    identity: dict[str, Any],
    new_ticks: list[int],
    chain: list[str],
    snapshots: dict[str, ArtifactSnapshot],
    owners: dict[tuple[int, str], str],
    observation_ticks: dict[str, set[int]],
) -> _Claim:
    bindings = identity.get("bindings")
    if not isinstance(bindings, list) or not bindings:
        raise ReappearanceRebindingError(
            f"Temporal identity {identity_id} has no observed binding to extend"
        )
    last_binding = max(bindings, key=lambda item: item["tick"])
    last_tick = last_binding["tick"]
    if any(tick <= last_tick for tick in new_ticks):
        raise ReappearanceRebindingError(
            "Every reappearance tick must be strictly after the identity's last observed tick"
        )
    links = _chain_links(last_tick, new_ticks, chain, snapshots)
    if links[0]["source_observation_id"] != last_binding["observation_id"]:
        raise ReappearanceRebindingError(
            "Reappearance bridge chain must start at the identity's last observed observation"
        )
    previous_target_id: str | None = None
    for link in links:
        if previous_target_id is not None and link["source_observation_id"] != previous_target_id:
            raise ReappearanceRebindingError(
                "Reappearance bridge chain must connect identical observations"
            )
        previous_target_id = link["target_observation_id"]
        for tick, observation_id in (
            (link["source_tick"], link["source_observation_id"]),
            (link["target_tick"], link["target_observation_id"]),
        ):
            holder = owners.get((tick, observation_id))
            if holder is not None and holder != identity_id:
                raise ReappearanceRebindingError(
                    "Reappearance evidence reaches an observation bound to another "
                    "temporal identity"
                )
            ticks = observation_ticks.setdefault(observation_id, set())
            ticks.add(tick)
            if len(ticks) > 1:
                raise ReappearanceRebindingError(
                    f"Observation ID {observation_id} would be recorded at multiple ticks"
                )
    supported = all(link["status"] == "SUPPORTED" for link in links)
    pairs = _pairs(links) if supported else []
    content: dict[str, Any] = {
        "temporal_identity_id": identity_id,
        "last_observed_tick": last_tick,
        "new_ticks": list(new_ticks),
        "bridge_artifact_ids": list(chain),
        "pairs": pairs,
    }
    record = {
        "candidate_id": "candidate:reappearance:"
        + hashlib.sha256(canonical_bytes(content)).hexdigest(),
        **content,
    }
    targets = (
        frozenset((link["target_tick"], link["target_observation_id"]) for link in links)
        if supported
        else frozenset()
    )
    return _Claim(identity_id, record, supported, targets)


def _chain_links(
    last_tick: int,
    new_ticks: list[int],
    chain: list[str],
    snapshots: dict[str, ArtifactSnapshot],
) -> list[dict[str, Any]]:
    if len(chain) != len(new_ticks):
        raise ReappearanceRebindingError(
            "Each considered identity requires one contiguous R0 bridge per reappearance tick"
        )
    expected = [last_tick, *new_ticks]
    links: list[dict[str, Any]] = []
    for index, artifact_id in enumerate(chain):
        source_tick, target_tick = expected[index], expected[index + 1]
        r0 = _read_r0(snapshots[artifact_id])
        matches = [
            item
            for item in r0["candidates"]
            if isinstance(item, dict)
            and item.get("source_tick") == source_tick
            and item.get("target_tick") == target_tick
        ]
        if len(matches) != 1:
            raise ReappearanceRebindingError(
                f"R0 bridge {artifact_id} does not connect the declared reappearance ticks "
                f"({source_tick}, {target_tick})"
            )
        link = matches[0]
        source_id = link.get("source_observation_id")
        target_id = link.get("target_observation_id")
        if not isinstance(source_id, str) or not isinstance(target_id, str):
            raise ReappearanceRebindingError("R0 bridge observation IDs are invalid")
        links.append(
            {
                "bridge_artifact_id": artifact_id,
                "source_tick": source_tick,
                "source_observation_id": source_id,
                "target_tick": target_tick,
                "target_observation_id": target_id,
                "status": link.get("status"),
            }
        )
    return links


def _pairs(links: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "source_tick": link["source_tick"],
            "source_observation_id": link["source_observation_id"],
            "target_tick": link["target_tick"],
            "target_observation_id": link["target_observation_id"],
        }
        for link in links
    ]


def _read_r0(snapshot: ArtifactSnapshot) -> dict[str, Any]:
    payload = _canonical_payload(snapshot)
    if (
        snapshot.kind != ArtifactKind.DERIVED
        or snapshot.media_type != EVIDENCE_MEDIA_TYPE
        or payload.get("identity") != R0_INFERENCE_IDENTITY
        or payload.get("policy_identity") != R0_POLICY_IDENTITY
        or not isinstance(payload.get("source_artifact_id"), str)
        or not isinstance(payload.get("candidates"), list)
    ):
        raise ReappearanceRebindingError(
            "Reappearance rebinding requires accepted canonical R0 correspondence evidence"
        )
    return payload


def _canonical_payload(snapshot: ArtifactSnapshot) -> dict[str, Any]:
    try:
        payload = json.loads(snapshot.content)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ReappearanceRebindingError(
            "Reappearance rebinding evidence is not valid JSON"
        ) from exc
    if not isinstance(payload, dict) or canonical_bytes(payload) != snapshot.content:
        raise ReappearanceRebindingError("Reappearance rebinding evidence must be canonical JSON")
    return payload


def _accepted_reference(document: dict[str, Any], artifact_id: Any) -> dict[str, Any]:
    if not isinstance(artifact_id, str):
        raise ReappearanceRebindingError("Artifact IDs must be strings")
    matches = [item for item in document.get("references", []) if item.get("id") == artifact_id]
    if len(matches) != 1:
        raise ReappearanceRebindingError("Reappearance evidence must already be accepted")
    return copy.deepcopy(matches[0])


def evidence_provenance(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "adapter_id": MATCHING_ADAPTER_ID,
        "adapter_version": ADAPTER_VERSION,
        "engine": "svm-reappearance-rebinding",
        "engine_version": POLICY,
        "policy_identity": POLICY,
        "source_revision_id": payload.get("source_revision_id"),
        "temporal_identity_ids": payload.get("temporal_identity_ids"),
        "new_ticks": payload.get("new_ticks"),
        "bridge_artifact_ids": payload.get("bridge_artifact_ids"),
    }


def read_reappearance_rebinding(snapshot: ArtifactSnapshot) -> dict[str, Any]:
    """Read and strictly validate one accepted reappearance matching Artifact."""
    payload = _canonical_payload(snapshot)
    if (
        snapshot.kind != ArtifactKind.DERIVED
        or snapshot.media_type != MEDIA_TYPE
        or payload.get("schema_version") != SCHEMA
        or payload.get("policy_identity") != POLICY
        or not isinstance(payload.get("source_revision_id"), str)
        or snapshot.provenance != evidence_provenance(payload)
    ):
        raise ReappearanceRebindingError("Invalid accepted reappearance rebinding evidence")
    if not PAYLOAD_FIELDS <= set(payload) or set(payload) - PAYLOAD_FIELDS - {"advisory"}:
        raise ReappearanceRebindingError("Reappearance rebinding payload fields are invalid")
    identity_ids = payload["temporal_identity_ids"]
    if (
        not isinstance(identity_ids, list)
        or not identity_ids
        or any(not isinstance(item, str) or not item for item in identity_ids)
        or len(identity_ids) != len(set(identity_ids))
    ):
        raise ReappearanceRebindingError("Reappearance identity list is invalid")
    new_ticks = payload["new_ticks"]
    if (
        not isinstance(new_ticks, list)
        or not new_ticks
        or any(type(tick) is not int or tick <= 0 for tick in new_ticks)
        or new_ticks != sorted(set(new_ticks))
    ):
        raise ReappearanceRebindingError("Reappearance new_ticks are invalid")
    bridge_ids = payload["bridge_artifact_ids"]
    if (
        not isinstance(bridge_ids, list)
        or not bridge_ids
        or any(not isinstance(item, str) or not item for item in bridge_ids)
        or len(bridge_ids) != len(set(bridge_ids))
    ):
        raise ReappearanceRebindingError("Reappearance bridge Artifact list is invalid")
    candidates = payload["candidates"]
    if not isinstance(candidates, list) or len(candidates) != len(identity_ids):
        raise ReappearanceRebindingError(
            "Reappearance matching requires exactly one candidate per considered identity"
        )
    for candidate, identity_id in zip(candidates, identity_ids, strict=True):
        _read_candidate(candidate, identity_id, new_ticks, bridge_ids)
    declared = list(
        dict.fromkeys(
            artifact_id
            for candidate in candidates
            for artifact_id in candidate["bridge_artifact_ids"]
        )
    )
    if declared != bridge_ids:
        raise ReappearanceRebindingError(
            "Reappearance bridge Artifact list must match the considered chains"
        )
    if "advisory" in payload:
        if payload["advisory"] != NOT_CONTINUOUS or any(
            candidate["state"] != UNSUPPORTED for candidate in candidates
        ):
            raise ReappearanceRebindingError("Reappearance advisory label is inconsistent")
    return payload


def _read_candidate(
    candidate: Any,
    identity_id: str,
    new_ticks: list[int],
    bridge_ids: list[str],
) -> None:
    if not isinstance(candidate, dict) or set(candidate) != CANDIDATE_FIELDS:
        raise ReappearanceRebindingError("Reappearance candidate fields are invalid")
    if candidate["temporal_identity_id"] != identity_id:
        raise ReappearanceRebindingError("Reappearance candidate order is invalid")
    if candidate["state"] not in {SUPPORTED_REBIND, AMBIGUOUS, UNSUPPORTED}:
        raise ReappearanceRebindingError("Reappearance candidate state is unsupported")
    if candidate["new_ticks"] != new_ticks:
        raise ReappearanceRebindingError(
            "Reappearance candidate ticks do not match the explicit new_ticks"
        )
    last_tick = candidate["last_observed_tick"]
    if type(last_tick) is not int or last_tick < 0 or last_tick >= new_ticks[0]:
        raise ReappearanceRebindingError("Reappearance candidate baseline tick is invalid")
    chain = candidate["bridge_artifact_ids"]
    if (
        not isinstance(chain, list)
        or len(chain) != len(new_ticks)
        or any(item not in bridge_ids for item in chain)
        or len(chain) != len(set(chain))
    ):
        raise ReappearanceRebindingError("Reappearance candidate bridge chain is invalid")
    pairs = candidate["pairs"]
    if not isinstance(pairs, list):
        raise ReappearanceRebindingError("Reappearance candidate pairs are invalid")
    if candidate["state"] == UNSUPPORTED:
        if pairs:
            raise ReappearanceRebindingError(
                "An unsupported reappearance candidate cannot prove observation pairs"
            )
    else:
        _read_pairs(pairs, last_tick, new_ticks)
    content = {
        "temporal_identity_id": candidate["temporal_identity_id"],
        "last_observed_tick": last_tick,
        "new_ticks": candidate["new_ticks"],
        "bridge_artifact_ids": chain,
        "pairs": pairs,
    }
    expected = "candidate:reappearance:" + hashlib.sha256(canonical_bytes(content)).hexdigest()
    if candidate["candidate_id"] != expected:
        raise ReappearanceRebindingError(
            "Reappearance candidate ID does not match its recorded content"
        )


def _read_pairs(pairs: list[Any], last_tick: int, new_ticks: list[int]) -> None:
    if len(pairs) != len(new_ticks):
        raise ReappearanceRebindingError(
            "A supported reappearance candidate requires one proven pair per new tick"
        )
    expected = [last_tick, *new_ticks]
    for index, pair in enumerate(pairs):
        if not isinstance(pair, dict) or set(pair) != PAIR_FIELDS:
            raise ReappearanceRebindingError("Reappearance candidate pair fields are invalid")
        if (
            pair["source_tick"] != expected[index]
            or pair["target_tick"] != expected[index + 1]
            or not isinstance(pair["source_observation_id"], str)
            or not isinstance(pair["target_observation_id"], str)
        ):
            raise ReappearanceRebindingError(
                "Reappearance candidate pairs must form one ordered contiguous chain"
            )
        if index and pair["source_observation_id"] != pairs[index - 1]["target_observation_id"]:
            raise ReappearanceRebindingError(
                "Reappearance candidate pairs must connect identical observations"
            )


def _require_unique_occurrences(
    identities: list[dict[str, Any]], candidates: list[dict[str, Any]]
) -> None:
    """Reject one observation ID recorded at more than one tick anywhere."""
    ticks_by_observation: dict[str, set[int]] = {}
    for identity in identities:
        for binding in identity["bindings"]:
            ticks_by_observation.setdefault(binding["observation_id"], set()).add(binding["tick"])
    for candidate in candidates:
        for pair in candidate.get("pairs", []):
            ticks_by_observation.setdefault(pair["source_observation_id"], set()).add(
                pair["source_tick"]
            )
            ticks_by_observation.setdefault(pair["target_observation_id"], set()).add(
                pair["target_tick"]
            )
    recycled = sorted(
        observation_id for observation_id, ticks in ticks_by_observation.items() if len(ticks) > 1
    )
    if recycled:
        raise ValueError(
            "Reappearance observation IDs must identify exactly one tick: " + ", ".join(recycled)
        )


def verify_attach_reappearance_evidence_change(
    change: Any, resolved: dict[str, ArtifactSnapshot]
) -> None:
    """Recompute matching evidence lineage before appending its reference."""
    snapshot = resolved.get(change.evidence_reference.get("id"))
    if snapshot is None:
        raise ValueError("Reappearance matching Artifact was not resolved")
    payload = read_reappearance_rebinding(snapshot)
    if payload["source_revision_id"] != change.source_revision_id:
        raise ValueError("Reappearance matching source Revision does not match its Change")
    if tuple(payload["temporal_identity_ids"]) != tuple(change.temporal_identity_ids):
        raise ValueError("Reappearance matching identities do not match its Change")
    if tuple(payload["new_ticks"]) != tuple(change.new_ticks):
        raise ValueError("Reappearance matching ticks do not match its Change")
    bridge_ids = tuple(reference.get("id") for reference in change.bridge_references)
    if bridge_ids != tuple(payload["bridge_artifact_ids"]):
        raise ValueError("Reappearance matching bridge lineage does not match its Change")
    identities = [copy.deepcopy(item) for item in change.temporal_identities]
    _require_unique_occurrences(identities, payload["candidates"])
    chains = {
        item["temporal_identity_id"]: list(item["bridge_artifact_ids"])
        for item in payload["candidates"]
    }
    snapshots: dict[str, ArtifactSnapshot] = {}
    for artifact_id in bridge_ids:
        bridge = resolved.get(artifact_id)
        if bridge is None:
            raise ValueError("Reappearance R0 bridge Artifact was not resolved")
        snapshots[artifact_id] = bridge
    baseline_identities = _baseline_identities(
        identities, payload["candidates"], list(change.new_ticks), snapshots
    )
    records, declared, advisory = _records(
        list(change.temporal_identity_ids),
        baseline_identities,
        list(change.new_ticks),
        chains,
        snapshots,
    )
    if records != payload["candidates"]:
        raise ValueError("Reappearance candidates do not reproduce from accepted R0 evidence")
    if declared != list(bridge_ids):
        raise ValueError("Reappearance bridge Artifact list does not reproduce")
    if payload.get("advisory") != advisory:
        raise ValueError("Reappearance advisory label does not reproduce")


def verify_rebind_temporal_identity_change(
    change: Any, resolved: dict[str, ArtifactSnapshot]
) -> None:
    """Re-verify a rebinding Change against its accepted matching evidence."""
    snapshot = resolved.get(change.evidence_reference.get("id"))
    if snapshot is None:
        raise ValueError("Reappearance matching Artifact was not resolved")
    payload = read_reappearance_rebinding(snapshot)
    if tuple(payload["temporal_identity_ids"]) != tuple(change.temporal_identity_ids):
        raise ValueError("Reappearance matching identities do not match its Change")
    if tuple(payload["new_ticks"]) != tuple(change.new_ticks):
        raise ValueError("Reappearance matching ticks do not match its Change")
    bridge_ids = tuple(reference.get("id") for reference in change.bridge_references)
    if bridge_ids != tuple(payload["bridge_artifact_ids"]):
        raise ValueError("Reappearance Change bridge lineage does not match its evidence")
    identities = [copy.deepcopy(item) for item in change.temporal_identities]
    _require_unique_occurrences(identities, payload["candidates"])
    chains = {
        item["temporal_identity_id"]: list(item["bridge_artifact_ids"])
        for item in payload["candidates"]
    }
    snapshots: dict[str, ArtifactSnapshot] = {}
    for artifact_id in bridge_ids:
        bridge = resolved.get(artifact_id)
        if bridge is None:
            raise ValueError("Reappearance R0 bridge Artifact was not resolved")
        snapshots[artifact_id] = bridge
    baseline_identities = _baseline_identities(
        identities, payload["candidates"], list(change.new_ticks), snapshots
    )
    records, declared, _ = _records(
        list(change.temporal_identity_ids),
        baseline_identities,
        list(change.new_ticks),
        chains,
        snapshots,
    )
    if records != payload["candidates"]:
        raise ValueError("Reappearance candidate state does not reproduce from accepted evidence")
    if declared != list(bridge_ids):
        raise ValueError("Reappearance bridge Artifact list does not reproduce")
    matches = [item for item in records if item["candidate_id"] == change.candidate_id]
    if len(matches) != 1:
        raise ValueError("Reappearance candidate is absent from accepted matching evidence")
    candidate = matches[0]
    if candidate["state"] != SUPPORTED_REBIND:
        raise ValueError("Only a SUPPORTED_REBIND candidate may be explicitly rebound")
    identity = change.temporal_identity
    if identity.get("id") != candidate["temporal_identity_id"]:
        raise ValueError("Reappearance candidate does not belong to the captured identity")
    captured = [item for item in identities if item.get("id") == identity.get("id")]
    if len(captured) != 1 or captured[0] != identity:
        raise ValueError("Reappearance captured identity does not match its snapshot")
    bindings = identity.get("bindings")
    if not isinstance(bindings, list) or not bindings:
        raise ValueError("Reappearance baseline identity has no observed binding")
    if max(item["tick"] for item in bindings) != candidate["last_observed_tick"]:
        raise ValueError("Reappearance candidate baseline does not match the captured identity")
    expected = tuple(
        {"tick": pair["target_tick"], "observation_id": pair["target_observation_id"]}
        for pair in candidate["pairs"]
    )
    if tuple(change.new_bindings) != expected:
        raise ValueError("Reappearance bindings do not match the accepted bridge pairs")
