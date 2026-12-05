"""Conservative B-domain occlusion and tracking-failure evidence.

The records built here are deliberately outside the Document/Revision
contract. They turn *explicit* visibility declarations plus actual Temporal
Identity observation bindings into deterministic evidence:

- occlusion intervals only for declared ``OCCLUDED`` ticks;
- tracking failure intervals with inclusive endpoints and bracketing
  observations;
- coverage that separates observed ticks from render-only interpolation ticks;
- explicit abstentions when the evidence is insufficient.

Absence is never treated as occlusion, interpolation is never treated as an
observation, and no function here creates an Entity, Track, Keyframe, or
observation binding.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .evaluator import canonical_bytes

VISIBLE = "VISIBLE"
OCCLUDED = "OCCLUDED"
UNKNOWN = "UNKNOWN"
_STATUSES = frozenset({VISIBLE, OCCLUDED, UNKNOWN})

POLICY_IDENTITY = "svm-explicit-visibility-evidence-policy@0.1"
SCHEMA_VERSION = "svm-occlusion-failure-evidence-0.1"

COVERAGE_UNOBSERVED = "UNOBSERVED"
COVERAGE_SINGLE = "SINGLE_OBSERVATION"
COVERAGE_PARTIAL = "PARTIALLY_OBSERVED"
COVERAGE_FULL = "FULLY_OBSERVED"


class TemporalEvidenceError(ValueError):
    """Raised when evidence declarations contradict the accepted schedule."""


@dataclass(frozen=True)
class VisibilityDeclaration:
    """One caller-declared visibility state for a planned occurrence."""

    tick: int
    status: str
    reason: str
    occluder_reference: str | None = None


@dataclass(frozen=True)
class ObservationBinding:
    """The ``(tick, observation_id)`` pair of an accepted Temporal Identity."""

    tick: int
    observation_id: str


@dataclass(frozen=True)
class TemporalEvidenceReport:
    """Deterministic occlusion/failure/coverage evidence."""

    report_id: str
    payload: dict[str, Any]

    def to_bytes(self) -> bytes:
        return canonical_bytes(self.payload)


def build_temporal_evidence(
    temporal_identity_id: str,
    planned_ticks: Sequence[int],
    bindings: Sequence[ObservationBinding],
    declarations: Sequence[VisibilityDeclaration] = (),
) -> TemporalEvidenceReport:
    """Build evidence for one identity over an explicit planned schedule.

    ``bindings`` are the identity's actual observations. ``declarations`` are
    explicit per-tick visibility statements; a missing tick with no declaration
    becomes ``UNKNOWN`` and never an occlusion. A declared ``VISIBLE`` tick must
    have an observation, and an ``OCCLUDED``/``UNKNOWN`` tick must not have one.
    """

    if not isinstance(temporal_identity_id, str) or not temporal_identity_id:
        raise TemporalEvidenceError("A non-empty temporal identity ID is required")
    ticks = _normalize_planned_ticks(planned_ticks)
    tick_set = set(ticks)
    normalized_bindings = _normalize_bindings(bindings, tick_set)
    binding_by_tick = {binding.tick: binding for binding in normalized_bindings}
    normalized_declarations = _normalize_declarations(declarations, tick_set, set(binding_by_tick))
    declaration_by_tick = {declaration.tick: declaration for declaration in normalized_declarations}

    status_by_tick: dict[int, str] = {}
    for tick in ticks:
        if tick in binding_by_tick:
            status_by_tick[tick] = VISIBLE
        elif tick in declaration_by_tick:
            status_by_tick[tick] = declaration_by_tick[tick].status
        else:
            status_by_tick[tick] = UNKNOWN

    missing_details = [
        _missing_detail(tick, status_by_tick[tick], declaration_by_tick.get(tick))
        for tick in ticks
        if tick not in binding_by_tick
    ]

    failure_intervals = _failure_intervals(
        ticks, normalized_bindings, status_by_tick, missing_details
    )
    occlusion_intervals = _occlusion_intervals(
        ticks, normalized_bindings, status_by_tick, declaration_by_tick
    )
    coverage = _coverage(ticks, normalized_bindings, missing_details, failure_intervals)
    abstentions = _abstentions(normalized_bindings, missing_details, failure_intervals)

    body: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "policy_identity": POLICY_IDENTITY,
        "temporal_identity_id": temporal_identity_id,
        "planned_ticks": ticks,
        "observed_bindings": [
            {"tick": binding.tick, "observation_id": binding.observation_id}
            for binding in normalized_bindings
        ],
        "missing_ticks": missing_details,
        "coverage": coverage,
        "occlusion_intervals": occlusion_intervals,
        "failure_intervals": failure_intervals,
        "abstentions": abstentions,
    }
    report_id = "temporal-evidence-report:" + hashlib.sha256(canonical_bytes(body)).hexdigest()
    return TemporalEvidenceReport(report_id=report_id, payload={**body, "report_id": report_id})


def build_identity_evidence(
    identity: Mapping[str, Any],
    planned_ticks: Sequence[int],
    declarations: Sequence[VisibilityDeclaration] = (),
) -> TemporalEvidenceReport:
    """Build evidence directly from an accepted Temporal Identity record."""

    if not isinstance(identity, Mapping):
        raise TemporalEvidenceError("A temporal identity record is required")
    identity_id = identity.get("id")
    if not isinstance(identity_id, str) or not identity_id:
        raise TemporalEvidenceError("A non-empty temporal identity ID is required")
    raw_bindings = identity.get("bindings")
    if not isinstance(raw_bindings, list):
        raise TemporalEvidenceError("Temporal identity bindings must be an array")
    bindings: list[ObservationBinding] = []
    for item in raw_bindings:
        if not isinstance(item, Mapping) or set(item) != {"tick", "observation_id"}:
            raise TemporalEvidenceError("Temporal identity binding fields are invalid")
        bindings.append(
            ObservationBinding(tick=item["tick"], observation_id=item["observation_id"])
        )
    return build_temporal_evidence(identity_id, planned_ticks, bindings, declarations)


def _normalize_planned_ticks(planned_ticks: Sequence[int]) -> list[int]:
    ticks = list(planned_ticks)
    if not ticks:
        raise TemporalEvidenceError("A non-empty planned tick schedule is required")
    for tick in ticks:
        _validate_tick(tick)
    if ticks != sorted(set(ticks)):
        raise TemporalEvidenceError("Planned ticks must be strictly increasing")
    return ticks


def _normalize_bindings(
    bindings: Sequence[ObservationBinding], tick_set: set[int]
) -> list[ObservationBinding]:
    seen: set[int] = set()
    result: list[ObservationBinding] = []
    for binding in bindings:
        if not isinstance(binding, ObservationBinding):
            raise TemporalEvidenceError("Observation bindings must be ObservationBinding values")
        _validate_tick(binding.tick)
        if binding.tick not in tick_set:
            raise TemporalEvidenceError("Observation binding tick is outside the planned schedule")
        if binding.tick in seen:
            raise TemporalEvidenceError("Observation binding ticks must be unique")
        if not isinstance(binding.observation_id, str) or not binding.observation_id:
            raise TemporalEvidenceError("Observation binding requires a non-empty observation ID")
        seen.add(binding.tick)
        result.append(binding)
    result.sort(key=lambda binding: binding.tick)
    return result


def _normalize_declarations(
    declarations: Sequence[VisibilityDeclaration],
    tick_set: set[int],
    binding_ticks: set[int],
) -> list[VisibilityDeclaration]:
    seen: set[int] = set()
    result: list[VisibilityDeclaration] = []
    for declaration in declarations:
        if not isinstance(declaration, VisibilityDeclaration):
            raise TemporalEvidenceError(
                "Visibility declarations must be VisibilityDeclaration values"
            )
        _validate_tick(declaration.tick)
        if declaration.tick not in tick_set:
            raise TemporalEvidenceError(
                "Visibility declaration tick is outside the planned schedule"
            )
        if declaration.tick in seen:
            raise TemporalEvidenceError("Duplicate visibility declaration for one tick")
        if declaration.status not in _STATUSES:
            raise TemporalEvidenceError("Unsupported visibility declaration status")
        if not isinstance(declaration.reason, str) or not declaration.reason:
            raise TemporalEvidenceError("Visibility declaration requires a non-empty reason")
        if declaration.occluder_reference is not None and (
            not isinstance(declaration.occluder_reference, str)
            or not declaration.occluder_reference
        ):
            raise TemporalEvidenceError("Occluder reference must be a non-empty string")
        if declaration.status != OCCLUDED and declaration.occluder_reference is not None:
            raise TemporalEvidenceError("Only an occluded tick may name an occluder")
        has_binding = declaration.tick in binding_ticks
        if declaration.status == VISIBLE and not has_binding:
            raise TemporalEvidenceError("A declared visible tick requires an observation binding")
        if declaration.status != VISIBLE and has_binding:
            raise TemporalEvidenceError("An observed tick cannot be declared occluded or unknown")
        seen.add(declaration.tick)
        result.append(declaration)
    result.sort(key=lambda declaration: declaration.tick)
    return result


def _missing_detail(
    tick: int, status: str, declaration: VisibilityDeclaration | None
) -> dict[str, Any]:
    return {
        "tick": tick,
        "status": status,
        "declared": declaration is not None,
        "reason": declaration.reason if declaration is not None else "undeclared",
        "occluder_reference": (declaration.occluder_reference if declaration is not None else None),
    }


def _failure_intervals(
    ticks: list[int],
    bindings: list[ObservationBinding],
    status_by_tick: dict[int, str],
    missing_details: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    detail_by_tick = {item["tick"]: item for item in missing_details}
    runs: list[list[int]] = []
    current: list[int] = []
    for tick in ticks:
        if status_by_tick[tick] != VISIBLE:
            current.append(tick)
            continue
        if current:
            runs.append(current)
            current = []
    if current:
        runs.append(current)

    intervals: list[dict[str, Any]] = []
    for run in runs:
        preceding = _adjacent_binding(bindings, run[0], before=True)
        following = _adjacent_binding(bindings, run[-1], before=False)
        details = [detail_by_tick[tick] for tick in run]
        statuses = {detail["status"] for detail in details}
        if statuses == {OCCLUDED}:
            summary = OCCLUDED
        elif statuses == {UNKNOWN}:
            summary = UNKNOWN
        else:
            summary = "MIXED"
        content = {
            "first_tick": run[0],
            "last_tick": run[-1],
            "ticks": run,
            "status": summary,
            "missing": details,
            "preceding_observation": _binding_json(preceding),
            "following_observation": _binding_json(following),
            "open_start": preceding is None,
            "open_end": following is None,
            "bracketed": preceding is not None and following is not None,
            "render_interpolation_available": preceding is not None and following is not None,
        }
        intervals.append(
            {
                "failure_interval_id": "tracking-failure-interval:"
                + hashlib.sha256(canonical_bytes(content)).hexdigest(),
                **content,
            }
        )
    return intervals


def _occlusion_intervals(
    ticks: list[int],
    bindings: list[ObservationBinding],
    status_by_tick: dict[int, str],
    declaration_by_tick: dict[int, VisibilityDeclaration],
) -> list[dict[str, Any]]:
    binding_ticks = {binding.tick for binding in bindings}
    runs: list[list[int]] = []
    current: list[int] = []
    for tick in ticks:
        if tick not in binding_ticks and status_by_tick[tick] == OCCLUDED:
            current.append(tick)
            continue
        if current:
            runs.append(current)
            current = []
    if current:
        runs.append(current)

    intervals: list[dict[str, Any]] = []
    for run in runs:
        declarations = [declaration_by_tick[tick] for tick in run]
        preceding = _adjacent_binding(bindings, run[0], before=True)
        following = _adjacent_binding(bindings, run[-1], before=False)
        content = {
            "first_tick": run[0],
            "last_tick": run[-1],
            "ticks": run,
            "reasons": sorted({declaration.reason for declaration in declarations}),
            "occluder_references": sorted(
                {
                    declaration.occluder_reference
                    for declaration in declarations
                    if declaration.occluder_reference is not None
                }
            ),
            "preceding_observation": _binding_json(preceding),
            "following_observation": _binding_json(following),
            "evidence_only": True,
        }
        intervals.append(
            {
                "occlusion_interval_id": "occlusion-interval:"
                + hashlib.sha256(canonical_bytes(content)).hexdigest(),
                **content,
            }
        )
    return intervals


def _coverage(
    ticks: list[int],
    bindings: list[ObservationBinding],
    missing_details: list[dict[str, Any]],
    failure_intervals: list[dict[str, Any]],
) -> dict[str, Any]:
    observed_ticks = [binding.tick for binding in bindings]
    missing_ticks = [detail["tick"] for detail in missing_details]
    interpolated = sorted(
        tick
        for interval in failure_intervals
        if interval["render_interpolation_available"]
        for tick in interval["ticks"]
    )
    unbracketed = sorted(
        tick
        for interval in failure_intervals
        if not interval["render_interpolation_available"]
        for tick in interval["ticks"]
    )
    if not observed_ticks:
        status = COVERAGE_UNOBSERVED
    elif len(observed_ticks) == 1:
        status = COVERAGE_SINGLE
    elif missing_ticks:
        status = COVERAGE_PARTIAL
    else:
        status = COVERAGE_FULL
    return {
        "status": status,
        "planned_ticks": ticks,
        "observed_ticks": observed_ticks,
        "missing_ticks": missing_ticks,
        "interpolated_render_ticks": interpolated,
        "unbracketed_missing_ticks": unbracketed,
    }


def _abstentions(
    bindings: list[ObservationBinding],
    missing_details: list[dict[str, Any]],
    failure_intervals: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    if not bindings:
        result.append({"scope": "motion", "reason": "no-observed-bindings"})
    elif len(bindings) == 1:
        result.append({"scope": "motion", "reason": "insufficient-observations"})
    undeclared = [detail["tick"] for detail in missing_details if not detail["declared"]]
    if undeclared:
        result.append(
            {
                "scope": "visibility",
                "reason": "missing-cause-not-declared",
                "ticks": undeclared,
            }
        )
    for interval in failure_intervals:
        if interval["status"] == "MIXED":
            result.append(
                {
                    "scope": "failure",
                    "reason": "mixed-failure-causes",
                    "first_tick": interval["first_tick"],
                    "last_tick": interval["last_tick"],
                }
            )
        if not interval["render_interpolation_available"]:
            result.append(
                {
                    "scope": "interpolation",
                    "reason": "no-bracketing-observations",
                    "first_tick": interval["first_tick"],
                    "last_tick": interval["last_tick"],
                }
            )
    return result


def _adjacent_binding(
    bindings: list[ObservationBinding], tick: int, *, before: bool
) -> ObservationBinding | None:
    ordered = sorted(bindings, key=lambda binding: binding.tick)
    if before:
        earlier = [binding for binding in ordered if binding.tick < tick]
        return earlier[-1] if earlier else None
    later = [binding for binding in ordered if binding.tick > tick]
    return later[0] if later else None


def _binding_json(binding: ObservationBinding | None) -> dict[str, Any] | None:
    if binding is None:
        return None
    return {"tick": binding.tick, "observation_id": binding.observation_id}


def _validate_tick(tick: Any) -> None:
    if not isinstance(tick, int) or isinstance(tick, bool) or tick < 0:
        raise TemporalEvidenceError("Ticks must be non-negative integers")
