"""Shared hashing, manifest, candidate-binding and environment helpers.

This module is intentionally independent of the production ``svm`` package.
The acceptance harness records what ran, against which fixture bytes, but it
never defines or modifies public contracts.
"""

from __future__ import annotations

import hashlib
import json
import platform
import re
import subprocess
import sys
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
ACCEPTANCE_SCHEMA = "svm-acceptance-run@0.1"
FIXTURE_MANIFEST_SCHEMA = "svm-acceptance-fixture-manifest@0.1"
PRODUCTION_MANIFEST_SCHEMA = "svm-acceptance-production-manifest@0.1"
SUMMARY_SCHEMA = "svm-acceptance-summary@0.1"

DOMAINS = ("A", "B", "C")
SPLITS = ("dev", "validation")
EXPECTED_OUTCOMES = ("ACCEPT", "REJECT", "ABSTAIN")

_VERSION_DISTRIBUTIONS = (
    "jsonschema",
    "svgpathtools",
    "shapely",
    "numpy",
    "Pillow",
    "opencv-python-headless",
)

_CASE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_COMMIT_SHA = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")


class AcceptanceError(ValueError):
    """A fixture, isolation, or binding problem that must not be papered over."""


class EvidenceLevelError(AcceptanceError):
    """A threshold was used as a pass condition without an approved level."""


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )


def digest(value: Any) -> str:
    return "sha256:" + hashlib.sha256(canonical_bytes(value)).hexdigest()


def sha256_bytes(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(block)
    return "sha256:" + hasher.hexdigest()


def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except OSError as error:
        raise AcceptanceError(f"Cannot read {path}: {error}") from error
    except json.JSONDecodeError as error:
        raise AcceptanceError(
            f"Invalid JSON in {path} at line {error.lineno}, column {error.colno}"
        ) from error


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")


def write_canonical_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical_bytes(value))


def relative_path(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError as error:
        raise AcceptanceError(f"{path} is outside the dataset root {root}") from error


def resolve_inside(root: Path, relative: str) -> Path:
    if not isinstance(relative, str) or not relative or Path(relative).is_absolute():
        raise AcceptanceError(f"Manifest paths must be relative: {relative!r}")
    candidate = (root / relative).resolve()
    try:
        candidate.relative_to(root.resolve())
    except ValueError as error:
        raise AcceptanceError(f"Manifest path escapes the dataset root: {relative!r}") from error
    return candidate


def validate_case_id(case_id: Any) -> str:
    if not isinstance(case_id, str) or _CASE_ID.fullmatch(case_id) is None:
        raise AcceptanceError(f"Invalid case_id: {case_id!r}")
    return case_id


def _git(arguments: list[str], root: Path) -> str | None:
    try:
        completed = subprocess.run(
            ["git", *arguments],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if completed.returncode != 0:
        return None
    return completed.stdout.strip()


def _verified_head(root: Path) -> str:
    sha = _git(["rev-parse", "--verify", "HEAD"], root)
    if sha is None:
        raise AcceptanceError("Cannot verify candidate_sha: checkout HEAD is unavailable")
    sha = sha.strip()
    if _COMMIT_SHA.fullmatch(sha) is None:
        raise AcceptanceError(f"Checkout HEAD is not a full hexadecimal commit: {sha!r}")
    return sha


def _verified_dirty(root: Path) -> bool:
    status = _git(["status", "--porcelain", "--untracked-files=normal"], root)
    if status is None:
        raise AcceptanceError("Cannot verify worktree cleanliness")
    return bool(status.strip())


def _validate_explicit_sha(value: str) -> str:
    sha = value.strip()
    if _COMMIT_SHA.fullmatch(sha) is None:
        raise AcceptanceError(
            "Explicit candidate SHA must be a full 40- or 64-character lowercase hexadecimal commit"
        )
    return sha


@dataclass(frozen=True)
class CandidateBinding:
    candidate_sha: str
    worktree_dirty: bool | None
    source: str
    head_sha: str | None = None

    @classmethod
    def resolve(
        cls,
        *,
        explicit: str | None = None,
        root: Path = REPO_ROOT,
        require_clean: bool = False,
    ) -> CandidateBinding:
        requested = _validate_explicit_sha(explicit) if explicit is not None else None
        head = _verified_head(root)
        dirty = _verified_dirty(root)
        if requested is not None and requested != head:
            raise AcceptanceError(
                f"Explicit candidate SHA {requested} does not match checkout HEAD {head}"
            )
        if require_clean and dirty:
            raise AcceptanceError(
                "Candidate worktree is dirty; formal acceptance requires a committed tree"
            )
        return cls(
            requested or head,
            dirty,
            "explicit" if requested is not None else "git",
            head,
        )

    def verify(
        self,
        *,
        root: Path = REPO_ROOT,
        require_clean: bool = False,
    ) -> CandidateBinding:
        """Re-observe git before a stage uses this binding.

        A caller may construct a binding by hand; no stage may trust it until
        the SHA matches the real checkout and the worktree state is re-read.
        """

        if _COMMIT_SHA.fullmatch(self.candidate_sha) is None:
            raise AcceptanceError(
                "Candidate SHA is not a full 40- or 64-character lowercase hexadecimal commit"
            )
        head = _verified_head(root)
        dirty = _verified_dirty(root)
        if self.candidate_sha != head:
            raise AcceptanceError(
                f"Candidate SHA {self.candidate_sha} does not match checkout HEAD {head}"
            )
        if self.head_sha is not None and self.head_sha != head:
            raise AcceptanceError("Candidate binding records a different verified HEAD")
        if self.worktree_dirty is not None and self.worktree_dirty != dirty:
            raise AcceptanceError(
                "Candidate binding worktree state is stale; re-resolve before running"
            )
        if require_clean and dirty:
            raise AcceptanceError(
                "Candidate worktree is dirty; formal acceptance requires a committed tree"
            )
        return CandidateBinding(head, dirty, self.source, head)

    def to_json(self) -> dict[str, Any]:
        return {
            "candidate_sha": self.candidate_sha,
            "head_sha": self.head_sha,
            "worktree_dirty": self.worktree_dirty,
            "source": self.source,
        }


def _package_version(distribution: str) -> str | None:
    try:
        return metadata.version(distribution)
    except metadata.PackageNotFoundError:
        return None


def tool_versions() -> dict[str, str | None]:
    versions: dict[str, str | None] = {
        name: _package_version(name) for name in _VERSION_DISTRIBUTIONS
    }
    versions["python"] = platform.python_version()
    versions["implementation"] = platform.python_implementation()
    return versions


def environment() -> dict[str, Any]:
    return {
        "platform": platform.platform(),
        "python": sys.version.split()[0],
        "executable": sys.executable,
        "tool_versions": tool_versions(),
    }


def command_line() -> str:
    return " ".join(sys.argv)


def file_entry(
    root: Path,
    path: Path,
    *,
    role: str,
    media_type: str | None = None,
    pixel_sha256: str | None = None,
) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "role": role,
        "path": relative_path(path, root),
        "file_sha256": sha256_file(path),
    }
    if media_type is not None:
        entry["media_type"] = media_type
    if pixel_sha256 is not None:
        entry["pixel_sha256"] = pixel_sha256
    return entry


def verify_file_entry(root: Path, entry: dict[str, Any], *, label: str) -> Path:
    if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
        raise AcceptanceError(f"{label}: malformed file entry")
    path = resolve_inside(root, entry["path"])
    if not path.is_file():
        raise AcceptanceError(f"{label}: missing file {entry['path']}")
    actual = sha256_file(path)
    if actual != entry.get("file_sha256"):
        raise AcceptanceError(
            f"{label}: SHA-256 mismatch for {entry['path']} "
            f"(expected {entry.get('file_sha256')}, got {actual})"
        )
    return path


def manifest_truth_digest(manifest: dict[str, Any]) -> str:
    records = [
        {
            "case_id": case["case_id"],
            "files": [
                {
                    "path": item["path"],
                    "file_sha256": item["file_sha256"],
                    "truth_digest": item.get("truth_digest"),
                }
                for item in case["truth"]
            ],
        }
        for case in manifest["cases"]
    ]
    return digest(records)


def manifest_parameters_digest(manifest: dict[str, Any]) -> str:
    return digest(
        {
            "dataset_id": manifest["dataset_id"],
            "domain": manifest["domain"],
            "split": manifest["split"],
            "profile_id": manifest["profile_id"],
            "generator": manifest["generator"],
            "cases": [
                {
                    "case_id": case["case_id"],
                    "scenario_family": case["scenario_family"],
                    "seed": case["seed"],
                    "config": case["config"],
                }
                for case in manifest["cases"]
            ],
        }
    )


def manifest_seed_commitment(manifest: dict[str, Any]) -> str:
    return digest(
        [
            {
                "case_id": case["case_id"],
                "scenario_family": case["scenario_family"],
                "seed": case["seed"],
            }
            for case in manifest["cases"]
        ]
    )


def validate_manifest(manifest: Any, *, require_truth: bool = True) -> dict[str, Any]:
    if not isinstance(manifest, dict):
        raise AcceptanceError("Fixture manifest must be a JSON object")
    if manifest.get("schema") != FIXTURE_MANIFEST_SCHEMA:
        raise AcceptanceError("Unsupported fixture manifest schema")
    domain = manifest.get("domain")
    if domain not in DOMAINS:
        raise AcceptanceError(f"Unsupported domain: {domain!r}")
    split = manifest.get("split")
    if split == "holdout":
        raise AcceptanceError(
            "Holdout datasets are sealed and unavailable to the D/V acceptance harness"
        )
    if split not in SPLITS:
        raise AcceptanceError(f"Unsupported dataset split: {split!r}")
    if not isinstance(manifest.get("dataset_id"), str) or not manifest["dataset_id"]:
        raise AcceptanceError("Fixture manifest requires a dataset_id")
    if not isinstance(manifest.get("profile_id"), str) or not manifest["profile_id"]:
        raise AcceptanceError("Fixture manifest requires a profile_id")
    cases = manifest.get("cases")
    if not isinstance(cases, list) or not cases:
        raise AcceptanceError("Fixture manifest requires a non-empty cases array")
    seen: set[str] = set()
    for case in cases:
        if not isinstance(case, dict):
            raise AcceptanceError("Each fixture case must be an object")
        case_id = validate_case_id(case.get("case_id"))
        if case_id in seen:
            raise AcceptanceError(f"Duplicate case_id: {case_id}")
        seen.add(case_id)
        if not isinstance(case.get("scenario_family"), str) or not case["scenario_family"]:
            raise AcceptanceError(f"{case_id}: scenario_family is required")
        if type(case.get("seed")) is not int:
            raise AcceptanceError(f"{case_id}: integer seed is required")
        if not isinstance(case.get("config"), dict):
            raise AcceptanceError(f"{case_id}: config object is required")
        inputs = case.get("inputs")
        if not isinstance(inputs, list) or not inputs:
            raise AcceptanceError(f"{case_id}: inputs are required")
        for entry in inputs:
            if not isinstance(entry, dict) or not entry.get("role"):
                raise AcceptanceError(f"{case_id}: malformed input entry")
            resolve_inside(Path("."), entry.get("path", ""))
        if require_truth:
            truth = case.get("truth")
            if not isinstance(truth, list) or not truth:
                raise AcceptanceError(f"{case_id}: truth files are required")
            for entry in truth:
                if not isinstance(entry, dict) or not entry.get("role"):
                    raise AcceptanceError(f"{case_id}: malformed truth entry")
                resolve_inside(Path("."), entry.get("path", ""))
        if case.get("expect") not in EXPECTED_OUTCOMES:
            raise AcceptanceError(f"{case_id}: expect must be one of {EXPECTED_OUTCOMES}")
        if not isinstance(case.get("metric_ids"), list) or not case["metric_ids"]:
            raise AcceptanceError(f"{case_id}: metric_ids are required")
    return manifest


def production_view(manifest: dict[str, Any]) -> dict[str, Any]:
    """Return the only fixture information PRODUCE is allowed to observe."""

    return {
        "schema": "svm-acceptance-production-view@0.1",
        "dataset_id": manifest["dataset_id"],
        "domain": manifest["domain"],
        "split": manifest["split"],
        "profile_id": manifest["profile_id"],
        "cases": [
            {
                "case_id": case["case_id"],
                "config": case["config"],
                "inputs": [
                    {
                        "role": entry["role"],
                        "path": entry["path"],
                        "file_sha256": entry["file_sha256"],
                    }
                    for entry in case["inputs"]
                ],
            }
            for case in manifest["cases"]
        ],
    }


def production_view_digest(view: dict[str, Any]) -> str:
    return digest(view)


def check_split_disjointness(manifests: list[dict[str, Any]]) -> None:
    """Reject identical fixture bytes appearing in more than one split."""

    owner: dict[str, str] = {}
    for manifest in manifests:
        label = f"{manifest['dataset_id']}:{manifest['split']}"
        for case in manifest["cases"]:
            for entry in (*case["inputs"], *case.get("truth", [])):
                key = entry["file_sha256"]
                previous = owner.get(key)
                if previous is not None and previous.split(":", 1)[1] != manifest["split"]:
                    raise AcceptanceError(
                        "Fixture content is shared across splits: "
                        f"{previous} and {label} have {entry['path']} ({key})"
                    )
                owner.setdefault(key, label)
    splits = {manifest["split"] for manifest in manifests}
    if "dev" not in splits or "validation" not in splits:
        raise AcceptanceError("Split disjointness requires both dev and validation manifests")
