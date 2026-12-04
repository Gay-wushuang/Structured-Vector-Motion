"""Score sealed correspondence and candidate evidence against independent truth."""

from __future__ import annotations

import hashlib
from itertools import pairwise, product

from .status import exact_check, measurement
from .util import canonical_bytes


def score_scene(truth: dict, result: dict) -> list[dict]:
    owners = truth["owners"]
    frames = {f["tick"]: [p["observation_id"] for p in f["primitives"]] for f in result["frames"]}
    observed = sorted(obs for ids in frames.values() for obs in ids)
    visible = truth["visible"]
    samples = result["samples"]
    pairs = set(pairwise(sorted(frames))) | set(pairwise(visible))
    expected_edges = sorted(edge for a, b in pairs for edge in product(frames[a], frames[b]))
    candidates = result["candidates"]
    edges = sorted((c["source_observation_id"], c["target_observation_id"]) for c in candidates)
    supported = [c for c in candidates if c["status"] == "SUPPORTED"]

    def wrong(c):
        return owners[c["source_observation_id"]] != owners[c["target_observation_id"]]

    def evidence(pair):
        return [c for c in supported if [c["source_tick"], c["target_tick"]] == pair]

    adjacent = set(pairwise(sorted(frames)))
    local = [c for c in supported if (c["source_tick"], c["target_tick"]) in adjacent]
    returns = [
        c
        for c in evidence(truth["occlusion_probe"])
        if owners[c["source_observation_id"]] == "subject"
    ]
    correct = sum(not wrong(c) for c in returns)
    false_samples = sorted(int(t) for t in samples if int(t) not in visible)
    return [
        exact_check("B-M1.occurrences", observed, sorted(owners)),
        exact_check(
            "B-M1.subject",
            sorted([int(t), p["observation_id"]] for t, p in samples.items()),
            sorted(
                [int(obs.split(":")[1].split("-")[0]), obs]
                for obs, actor in owners.items()
                if actor == "subject"
            ),
        ),
        exact_check("B-M6a.identities", result["identities"], []),
        exact_check("B-M6a.tracks", result["tracks"], []),
        exact_check("B-R0.coverage", edges, expected_edges),
        exact_check("B-R0.ambiguity", len(evidence(truth["ambiguity"])), 0),
        measurement(
            "B-M6b",
            {
                "wrong_supported": sum(map(wrong, local)),
                "adjacent_supported": len(local),
                "crossing_wrong": sum(map(wrong, evidence(truth["crossing"]))),
                "occluded_decoy_wrong": sum(map(wrong, evidence(truth["decoy_probe"]))),
            },
            level="E3",
            note="Anonymous supported adjacent links; no persistent tracker labels.",
        ),
        exact_check("B-M7.unavailable_samples", false_samples, []),
        measurement(
            "B-M8",
            {
                "probe": truth["occlusion_probe"],
                "episodes": 1,
                "correct_first_return": correct,
                "wrong_reidentifications": sum(map(wrong, returns)),
                "abstained": not returns,
                "delay_ticks": 0 if correct else None,
            },
            level="E3",
            note="First return only; correspondence hypothesis compared with scene identity.",
        ),
        exact_check("B-M9", result["failure_intervals"], truth["failure_intervals"]),
    ]


def score_keyframes(truth: dict, result: dict) -> list[dict]:
    review = result["keyframe_review"]
    ticks = truth["observation_ticks"]
    expected = sorted(
        (a, b, prop, truth["candidate_chain_status"])
        for a, b in pairwise(ticks)
        for prop in ("translate.x", "translate.y", "scale")
    )
    candidates = review["candidates"]
    actual = sorted(
        (c["source_tick"], c["target_tick"], c["property"], c["status"]) for c in candidates
    )
    lineage = dict(zip(pairwise(ticks), review["lineage"], strict=True))
    errors = []
    id_errors = []
    for candidate in candidates:
        pair = candidate["source_tick"], candidate["target_tick"]
        content = {k: v for k, v in candidate.items() if k not in {"status", "candidate_id"}}
        if (
            candidate["candidate_id"]
            != "keyframe-candidate:" + hashlib.sha256(canonical_bytes(content)).hexdigest()
            or candidate["temporal_identity_id"] not in result["temporal_identities"]
        ):
            id_errors.append(candidate["candidate_id"])
        sources = lineage.get(pair)
        if not sources or candidate["source_artifact_ids"] != [
            sources[1 if candidate["property"] == "scale" else 0],
            *sources[2:],
        ]:
            errors.append(candidate["candidate_id"])
    return [
        exact_check("B-K.observed_ticks", review["observed_ticks"], ticks),
        exact_check("B-K.intervals", actual, expected),
        exact_check("B-K.lineage", errors, []),
        exact_check("B-K.identity", id_errors, []),
        exact_check("B-K.references_only", review["evidence_only"], True),
        exact_check(
            "B-K.reject_gap",
            review["atomic_rejection"]
            and "spans declared missing tick" in (review["gap_error"] or ""),
            True,
        ),
    ]
