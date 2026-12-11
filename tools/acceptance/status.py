"""Acceptance status vocabulary and evidence-level gating.

Only E0/E1 checks may produce PASS/FAIL.  E2/E3/E4 checks always report
measurements; they never assert a pass until the planning line approves and
records a threshold.
"""

from __future__ import annotations

from typing import Any

from .util import EvidenceLevelError

EVIDENCE_LEVELS = ("E0", "E1", "E2", "E3", "E4")
APPROVED_LEVELS = frozenset({"E0", "E1"})
CHECK_STATUSES = (
    "PASS",
    "FAIL",
    "MEASURED",
    "NOT_APPLICABLE",
    "METRIC_UNDEFINED",
    "NOT_RUN",
    "BLOCKED",
)

_COMPARATORS = {
    "==": lambda value, limit: value == limit,
    ">=": lambda value, limit: value >= limit,
    "<=": lambda value, limit: value <= limit,
    ">": lambda value, limit: value > limit,
    "<": lambda value, limit: value < limit,
}


def _validate_level(level: str) -> None:
    if level not in EVIDENCE_LEVELS:
        raise EvidenceLevelError(f"Unknown evidence level {level!r}")


def exact_check(
    check_id: str,
    actual: Any,
    expected: Any,
    *,
    level: str = "E0",
    reason: str | None = None,
) -> dict[str, Any]:
    _validate_level(level)
    if level not in APPROVED_LEVELS:
        raise EvidenceLevelError(f"{check_id}: exact structural checks must be E0/E1, not {level}")
    status = "PASS" if actual == expected else "FAIL"
    return {
        "id": check_id,
        "kind": "exact",
        "status": status,
        "evidence_level": level,
        "actual": actual,
        "expected": expected,
        "adjudicated": True,
        "reason": reason,
    }


def bounded_check(
    check_id: str,
    value: float | int | None,
    comparator: str,
    limit: float | int,
    *,
    level: str,
    unit: str | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    _validate_level(level)
    if comparator not in _COMPARATORS:
        raise EvidenceLevelError(f"{check_id}: unknown comparator {comparator!r}")
    check: dict[str, Any] = {
        "id": check_id,
        "kind": "bounded",
        "evidence_level": level,
        "actual": value,
        "threshold": {"comparator": comparator, "value": limit, "unit": unit},
        "unit": unit,
        "note": note,
    }
    if level not in APPROVED_LEVELS:
        check["status"] = "MEASURED"
        check["adjudicated"] = False
        return check
    if value is None:
        check["status"] = "METRIC_UNDEFINED"
        check["adjudicated"] = True
        return check
    passed = bool(_COMPARATORS[comparator](value, limit))
    check["status"] = "PASS" if passed else "FAIL"
    check["adjudicated"] = True
    return check


def measurement(
    check_id: str,
    value: Any,
    *,
    level: str,
    unit: str | None = None,
    candidate_limit: dict[str, Any] | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    _validate_level(level)
    if level in APPROVED_LEVELS:
        raise EvidenceLevelError(f"{check_id}: approved levels require a bounded/exact check")
    return {
        "id": check_id,
        "kind": "measurement",
        "status": "MEASURED",
        "evidence_level": level,
        "actual": value,
        "unit": unit,
        "candidate_threshold": candidate_limit,
        "adjudicated": False,
        "note": note,
    }


def not_applicable(check_id: str, reason: str, *, level: str = "E0") -> dict[str, Any]:
    _validate_level(level)
    return {
        "id": check_id,
        "kind": "status",
        "status": "NOT_APPLICABLE",
        "evidence_level": level,
        "reason": reason,
        "adjudicated": True,
    }


def metric_undefined(check_id: str, reason: str, *, level: str = "E0") -> dict[str, Any]:
    _validate_level(level)
    return {
        "id": check_id,
        "kind": "status",
        "status": "METRIC_UNDEFINED",
        "evidence_level": level,
        "reason": reason,
        "adjudicated": True,
    }


def not_run(check_id: str, reason: str, *, required: bool = True) -> dict[str, Any]:
    return {
        "id": check_id,
        "kind": "status",
        "status": "NOT_RUN",
        "reason": reason,
        "required": required,
        "adjudicated": False,
    }


def blocked(check_id: str, reason: str) -> dict[str, Any]:
    return {
        "id": check_id,
        "kind": "status",
        "status": "BLOCKED",
        "reason": reason,
        "adjudicated": False,
    }


def case_status(checks: list[dict[str, Any]]) -> str:
    statuses = [check["status"] for check in checks]
    if "BLOCKED" in statuses:
        return "BLOCKED"
    if "FAIL" in statuses or "METRIC_UNDEFINED" in statuses:
        return "FAIL"
    if any(check["status"] == "NOT_RUN" and check.get("required", True) for check in checks):
        return "BLOCKED"
    if "MEASURED" in statuses:
        return "MEASURED"
    if "PASS" in statuses:
        return "PASS"
    return "NOT_APPLICABLE"


def aggregate_status(case_statuses: list[str]) -> str:
    if not case_statuses:
        return "BLOCKED"
    if "BLOCKED" in case_statuses:
        return "BLOCKED"
    if "FAIL" in case_statuses:
        return "CHANGES_REQUIRED"
    if "MEASURED" in case_statuses:
        return "MEASURED"
    if "PASS" in case_statuses:
        return "PASS"
    return "BLOCKED"


def first_failure(checks: list[dict[str, Any]]) -> dict[str, Any] | None:
    for check in checks:
        if check["status"] in {"FAIL", "METRIC_UNDEFINED"}:
            return {
                "check_id": check["id"],
                "status": check["status"],
                "actual": check.get("actual"),
                "expected": check.get("expected") or check.get("threshold"),
                "reason": check.get("reason") or check.get("note"),
            }
    return None


def first_blocker(checks: list[dict[str, Any]]) -> dict[str, Any] | None:
    for check in checks:
        if check["status"] == "BLOCKED" or (
            check["status"] == "NOT_RUN" and check.get("required", True)
        ):
            return {
                "check_id": check["id"],
                "status": check["status"],
                "reason": check.get("reason"),
            }
    return None
