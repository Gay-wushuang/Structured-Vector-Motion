"""Synthetic-only decision experiment. No runtime entry point imports this module."""

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from manifest_validation import validate_manifest


@dataclass(frozen=True)
class SyntheticScope:
    record_id: str
    manifest_sha256: str  # exact fixture metadata bytes, including paths, roles and digests
    purpose: str
    candidate: str
    environment: str


@dataclass(frozen=True)
class SyntheticDecision:
    scope: SyntheticScope
    issuer_has_authority: bool
    trusted: bool
    status: str  # simulated source verdict, including expiry and revocation


def check_generated_fixture(
    metadata: bytes,
    request: SyntheticScope,
    lookup: Callable[[str], SyntheticDecision | None],
    root: Path,
) -> dict:
    """Test harness only: root is the test's private generated fixture directory."""
    denied = {
        "synthetic_decision": "denied",
        "human_authorization": "not_checked",
        "status": "BLOCKED",
        "admission_ready": False,
    }
    try:
        record = lookup(request.record_id)
    except OSError:
        return denied
    if (
        not isinstance(record, SyntheticDecision)
        or record.trusted is not True
        or record.issuer_has_authority is not True
        or record.status != "synthetic-approved-active"
        or record.scope != request
        or hashlib.sha256(metadata).hexdigest() != record.scope.manifest_sha256
    ):
        return denied
    manifest = json.loads(metadata)
    if not isinstance(manifest, dict) or manifest.get("source_kind") != "test-fixture":
        return denied
    if manifest.get("test_fixture") is not True:
        return denied
    result = validate_manifest(manifest, root=root, mode="fixture")
    return {**result, "synthetic_decision": "approved"}
