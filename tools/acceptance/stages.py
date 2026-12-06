"""PRODUCE/SCORE orchestration, sealing and candidate binding."""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import pngio, producers, scorers
from .status import aggregate_status
from .util import (
    ACCEPTANCE_SCHEMA,
    PRODUCTION_MANIFEST_SCHEMA,
    REPO_ROOT,
    AcceptanceError,
    CandidateBinding,
    canonical_bytes,
    command_line,
    digest,
    environment,
    production_view,
    production_view_digest,
    read_json,
    resolve_inside,
    sha256_file,
    tool_versions,
    validate_manifest,
    write_json,
)

_TOOL_KEYS = (
    "python",
    "numpy",
    "Pillow",
    "opencv-python-headless",
    "shapely",
    "svgpathtools",
    "jsonschema",
)


def load_manifest(path: Path) -> tuple[dict[str, Any], Path]:
    manifest = read_json(path)
    validate_manifest(manifest)
    return manifest, path.resolve().parent


def produce(
    manifest_path: Path,
    output: Path,
    *,
    candidate: CandidateBinding,
    repo_root: Path = REPO_ROOT,
    require_clean: bool = False,
    ffmpeg: str | None = None,
    ffprobe: str | None = None,
) -> Path:
    candidate = candidate.verify(root=repo_root, require_clean=require_clean)
    manifest, root = load_manifest(manifest_path)
    if output.exists():
        raise AcceptanceError(
            f"Production output already exists: {output}; acceptance never overwrites a sealed run"
        )
    view = production_view(manifest)
    output.mkdir(parents=True)
    write_json(output / "production-view.json", view)
    producers.produce_cases(view, root, output, ffmpeg=ffmpeg, ffprobe=ffprobe)
    products = _collect_products(output)
    seal = {
        "schema": PRODUCTION_MANIFEST_SCHEMA,
        "domain": manifest["domain"],
        "dataset_id": manifest["dataset_id"],
        "split": manifest["split"],
        "profile_id": manifest["profile_id"],
        "candidate": candidate.to_json(),
        "command": command_line(),
        "environment": environment(),
        "tool_versions": tool_versions(),
        "production_view_digest": production_view_digest(view),
        "production_view_sha256": sha256_file(output / "production-view.json"),
        "inputs": [
            {
                "case_id": case["case_id"],
                "files": [
                    {"path": entry["path"], "file_sha256": entry["file_sha256"]}
                    for entry in case["inputs"]
                ],
            }
            for case in view["cases"]
        ],
        "products": products,
        "created_utc": datetime.now(UTC).isoformat(),
    }
    write_json(output / "produce-manifest.json", seal)
    return output / "produce-manifest.json"


def _collect_products(root: Path) -> list[dict[str, Any]]:
    products = []
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        relative = path.relative_to(root).as_posix()
        if relative == "produce-manifest.json":
            continue
        entry: dict[str, Any] = {
            "path": relative,
            "role": "product",
            "file_sha256": sha256_file(path),
        }
        if path.suffix.lower() == ".png":
            entry["pixel_sha256"] = pngio.pixel_sha256_file(path)
        products.append(entry)
    return products


def score(
    manifest_path: Path,
    sealed_input: Path,
    report_path: Path,
    *,
    candidate: CandidateBinding,
    repo_root: Path = REPO_ROOT,
    ffmpeg: str | None = None,
    ffprobe: str | None = None,
    overwrite: bool = False,
    require_clean: bool = False,
) -> dict[str, Any]:
    manifest, root = load_manifest(manifest_path)
    if report_path.exists() and not overwrite:
        raise AcceptanceError(
            f"Report already exists: {report_path}; preserve the first result or pass --overwrite"
        )
    try:
        candidate = candidate.verify(root=repo_root, require_clean=require_clean)
    except AcceptanceError as error:
        report = _report(
            manifest,
            manifest_path,
            candidate,
            sealed=None,
            cases=[],
            binding_issues=[str(error)],
        )
        write_json(report_path, report)
        return report
    sealed_path = sealed_input / "produce-manifest.json"
    if not sealed_path.is_file():
        report = _report(
            manifest,
            manifest_path,
            candidate,
            sealed=None,
            cases=[],
            binding_issues=["Sealed production manifest is missing"],
        )
        write_json(report_path, report)
        return report
    sealed = read_json(sealed_path)
    issues = _binding_issues(
        manifest,
        manifest_path,
        sealed,
        sealed_input,
        candidate,
        require_clean=require_clean,
    )
    if issues:
        report = _report(
            manifest,
            manifest_path,
            candidate,
            sealed=sealed,
            cases=[],
            binding_issues=issues,
            sealed_path=sealed_path,
        )
        write_json(report_path, report)
        return report
    cases = []
    for case in manifest["cases"]:
        cases.append(
            scorers.score_case(
                manifest["domain"],
                case,
                root / "truth" / case["case_id"],
                sealed_input / "products" / case["case_id"],
                root,
                ffmpeg=ffmpeg,
                ffprobe=ffprobe,
            )
        )
    report = _report(
        manifest,
        manifest_path,
        candidate,
        sealed=sealed,
        cases=cases,
        binding_issues=[],
        sealed_path=sealed_path,
    )
    write_json(report_path, report)
    return report


def _binding_issues(
    manifest: dict[str, Any],
    manifest_path: Path,
    sealed: dict[str, Any],
    sealed_input: Path,
    candidate: CandidateBinding,
    *,
    require_clean: bool,
) -> list[str]:
    issues: list[str] = []
    sealed_candidate = sealed.get("candidate", {})
    sealed_sha = sealed_candidate.get("candidate_sha")
    sealed_head = sealed_candidate.get("head_sha")
    if sealed_sha != candidate.candidate_sha:
        issues.append(
            f"candidate_sha mismatch: produced {sealed_sha}, scoring {candidate.candidate_sha}"
        )
    if sealed_head is None:
        issues.append("sealed production does not record a verified checkout HEAD")
    elif sealed_head != candidate.head_sha:
        issues.append(f"producer HEAD {sealed_head} differs from scoring HEAD {candidate.head_sha}")
    elif sealed_sha != sealed_head:
        issues.append("sealed candidate_sha was not bound to its verified checkout HEAD")
    if sealed_candidate.get("worktree_dirty") is None:
        issues.append("sealed production does not record worktree cleanliness")
    if require_clean and sealed_candidate.get("worktree_dirty"):
        issues.append("produced candidate worktree was dirty")
    if sealed.get("domain") != manifest["domain"]:
        issues.append("sealed domain does not match the fixture manifest")
    if sealed.get("dataset_id") != manifest["dataset_id"]:
        issues.append("sealed dataset_id does not match the fixture manifest")
    view = production_view(manifest)
    if sealed.get("production_view_digest") != production_view_digest(view):
        issues.append("production view digest does not match the current fixture manifest")
    view_path = sealed_input / "production-view.json"
    if not view_path.is_file():
        issues.append("production view file is missing")
    elif sealed.get("production_view_sha256") != sha256_file(view_path):
        issues.append("production view file SHA-256 does not match its seal")
    sealed_inputs = {case["case_id"]: case["files"] for case in sealed.get("inputs", [])}
    for case in manifest["cases"]:
        expected = [
            {"path": entry["path"], "file_sha256": entry["file_sha256"]} for entry in case["inputs"]
        ]
        if sealed_inputs.get(case["case_id"]) != expected:
            issues.append(f"{case['case_id']}: sealed input binding differs from the manifest")
        for entry in case["inputs"]:
            try:
                verify_dataset_file(manifest_path.parent, entry, case["case_id"])
            except AcceptanceError as error:
                issues.append(str(error))
        for entry in case["truth"]:
            try:
                path = verify_dataset_file(manifest_path.parent, entry, case["case_id"])
                if entry.get("media_type") == "application/json" and entry.get("truth_digest"):
                    payload = read_json(path)
                    if digest(payload) != entry["truth_digest"]:
                        issues.append(
                            f"{case['case_id']}: truth digest mismatch for {entry['path']}"
                        )
            except AcceptanceError as error:
                issues.append(str(error))
    existing = {
        path.relative_to(sealed_input).as_posix()
        for path in sealed_input.rglob("*")
        if path.is_file() and path.name != "produce-manifest.json"
    }
    declared = {entry["path"] for entry in sealed.get("products", [])}
    if existing != declared:
        missing = sorted(declared - existing)
        extra = sorted(existing - declared)
        if missing:
            issues.append(f"sealed products are missing: {missing}")
        if extra:
            issues.append(f"sealed directory contains undeclared products: {extra}")
    for entry in sealed.get("products", []):
        path = resolve_inside(sealed_input, entry["path"])
        if not path.is_file():
            continue
        if sha256_file(path) != entry.get("file_sha256"):
            issues.append(f"product SHA-256 mismatch: {entry['path']}")
        if entry.get("pixel_sha256") and path.suffix.lower() == ".png":
            if pngio.pixel_sha256_file(path) != entry["pixel_sha256"]:
                issues.append(f"product pixel SHA-256 mismatch: {entry['path']}")
    current_versions = tool_versions()
    sealed_versions = sealed.get("tool_versions", {})
    for key in _TOOL_KEYS:
        if sealed_versions.get(key) != current_versions.get(key):
            issues.append(
                f"tool version mismatch for {key}: "
                f"produced {sealed_versions.get(key)}, scoring {current_versions.get(key)}"
            )
    return issues


def verify_dataset_file(root: Path, entry: dict[str, Any], case_id: str) -> Path:
    path = resolve_inside(root, entry["path"])
    if not path.is_file():
        raise AcceptanceError(f"{case_id}: missing fixture file {entry['path']}")
    if sha256_file(path) != entry.get("file_sha256"):
        raise AcceptanceError(f"{case_id}: SHA-256 mismatch for {entry['path']}")
    if entry.get("pixel_sha256") and path.suffix.lower() == ".png":
        if pngio.pixel_sha256_file(path) != entry["pixel_sha256"]:
            raise AcceptanceError(f"{case_id}: pixel SHA-256 mismatch for {entry['path']}")
    return path


def _report(
    manifest: dict[str, Any],
    manifest_path: Path,
    candidate: CandidateBinding,
    *,
    sealed: dict[str, Any] | None,
    cases: list[dict[str, Any]],
    binding_issues: list[str],
    sealed_path: Path | None = None,
) -> dict[str, Any]:
    statuses = [case["status"] for case in cases]
    if binding_issues:
        aggregate = "BLOCKED"
    else:
        aggregate = aggregate_status(statuses)
    first = None
    for case in cases:
        if case.get("first_failure") is not None:
            first = {"case_id": case["case_id"], **case["first_failure"]}
            break
    blocker = None
    if binding_issues:
        blocker = {"check_id": "CANDIDATE_BINDING", "reason": binding_issues[0]}
    else:
        for case in cases:
            if case.get("first_blocker") is not None:
                blocker = {"case_id": case["case_id"], **case["first_blocker"]}
                break
    counts = {
        "passed": sum(status == "PASS" for status in statuses),
        "failed": sum(status == "FAIL" for status in statuses),
        "blocked": sum(status == "BLOCKED" for status in statuses),
        "measured": sum(status == "MEASURED" for status in statuses),
        "not_applicable": sum(status == "NOT_APPLICABLE" for status in statuses),
    }
    sealed_candidate = (sealed or {}).get("candidate", {})
    sealed_products = (sealed or {}).get("products", [])
    sealed_inputs = (sealed or {}).get("inputs", [])
    return {
        "schema": ACCEPTANCE_SCHEMA,
        "domain": manifest["domain"],
        "dataset_id": manifest["dataset_id"],
        "split": manifest["split"],
        "profile_id": manifest["profile_id"],
        "candidate_sha": candidate.candidate_sha,
        "head_sha": candidate.head_sha,
        "candidate_source": candidate.source,
        "candidate_verified": (
            candidate.head_sha is not None and candidate.candidate_sha == candidate.head_sha
        ),
        "producer_candidate_sha": sealed_candidate.get("candidate_sha"),
        "producer_head_sha": sealed_candidate.get("head_sha"),
        "producer_candidate_source": sealed_candidate.get("source"),
        "producer_candidate_verified": (
            sealed_candidate.get("head_sha") is not None
            and sealed_candidate.get("candidate_sha") == sealed_candidate.get("head_sha")
        ),
        "worktree_dirty": candidate.worktree_dirty,
        "producer_worktree_dirty": sealed_candidate.get("worktree_dirty"),
        "fixture_manifest_sha256": sha256_file(manifest_path),
        "production_manifest_sha256": (
            sha256_file(sealed_path) if sealed_path is not None and sealed_path.is_file() else None
        ),
        "production_view_digest": (sealed or {}).get("production_view_digest"),
        "producer_command": (sealed or {}).get("command"),
        "inputs_digest": digest(sealed_inputs),
        "outputs_digest": digest(sealed_products),
        "truth_digest": manifest["truth_digest"],
        "sealed": sealed is not None,
        "thresholds_approved": False,
        "command": command_line(),
        "environment": environment(),
        "binding_issues": binding_issues,
        "cases": cases,
        "aggregate": {"status": aggregate, **counts},
        "first_failure": first,
        "first_blocker": blocker,
    }


def status_exit_code(status: str) -> int:
    if status in {"PASS", "MEASURED"}:
        return 0
    if status == "CHANGES_REQUIRED":
        return 1
    return 2


def print_json(value: Any) -> None:
    json.dump(value, sys.stdout, ensure_ascii=False, indent=2, sort_keys=True)
    sys.stdout.write("\n")


def canonical_report_bytes(report: dict[str, Any]) -> bytes:
    return canonical_bytes(report)
