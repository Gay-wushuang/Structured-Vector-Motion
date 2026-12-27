"""Run the decision experiment exclusively on generated material."""

import hashlib
import json
import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

import test_admission as baseline
from synthetic_gate import SyntheticDecision, SyntheticScope, check_generated_fixture


class SyntheticGateTests(unittest.TestCase):
    def setUp(self):
        fixture = baseline.AdmissionTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.root = fixture.root
        self.manifest = fixture.manifest
        self.metadata = json.dumps(self.manifest).encode()
        self.scope = SyntheticScope(
            "synthetic-grant-1",
            hashlib.sha256(self.metadata).hexdigest(),
            "synthetic-validation",
            "synthetic-candidate",
            "synthetic-environment",
        )
        self.decision = SyntheticDecision(self.scope, True, True, "synthetic-approved-active")

    def test_synthetic_positive_keeps_actual_admission_false(self):
        result = check_generated_fixture(
            self.metadata, self.scope, Mock(return_value=self.decision), self.root
        )
        self.assertEqual(result["status"], "VERIFIED")
        self.assertEqual(result["synthetic_decision"], "approved")
        self.assertEqual(result["human_authorization"], "not_applicable")
        self.assertFalse(result["admission_ready"])

    def assert_zero_access(self, lookup, scope=None, metadata=None):
        with patch("synthetic_gate.validate_manifest") as machine:
            result = check_generated_fixture(
                metadata or self.metadata, scope or self.scope, lookup, self.root
            )
            self.assertEqual(result["status"], "BLOCKED")
            self.assertFalse(result["admission_ready"])
            machine.assert_not_called()

    def test_denied_record_states(self):
        for record in (
            None,
            replace(self.decision, trusted=False),
            replace(self.decision, issuer_has_authority=False),
            *(replace(self.decision, status=s) for s in ("expired", "revoked", "unknown")),
        ):
            with self.subTest(record=record):
                self.assert_zero_access(Mock(return_value=record))

    def test_unavailable_source_with_empty_or_matching_poisoned_cache(self):
        for cache in ({}, {self.scope.manifest_sha256: self.decision}):
            with patch.dict(baseline.validation.REVIEWED_GRANTS, cache, clear=True):
                self.assert_zero_access(Mock(side_effect=OSError("synthetic source unavailable")))

    def test_context_must_match(self):
        for key in ("purpose", "candidate", "environment", "record_id"):
            with self.subTest(key=key):
                self.assert_zero_access(
                    Mock(return_value=self.decision), replace(self.scope, **{key: "other"})
                )

    def test_material_and_role_binding(self):
        for block, field, value in [
            ("image", "sha256", "sha256:" + "0" * 64),
            ("derived", "gray8", "extra.png"),
            ("derived", "binary_mask", "gray.png"),
        ]:
            manifest = json.loads(self.metadata)
            manifest[block][field] = value
            self.assert_zero_access(
                Mock(return_value=self.decision), metadata=json.dumps(manifest).encode()
            )

    def test_even_matching_record_cannot_select_real_mode(self):
        self.manifest.update(source_kind="real-photo", test_fixture=False)
        data = json.dumps(self.manifest).encode()
        scope = replace(self.scope, manifest_sha256=hashlib.sha256(data).hexdigest())
        self.assert_zero_access(Mock(return_value=replace(self.decision, scope=scope)), scope, data)

    def test_byte_mismatch_stops_access_at_snapshot(self):
        for index, name in enumerate(("source.png", "gray.png", "mask.png")):
            path = self.root / name
            original = path.read_bytes()
            path.write_bytes(original + b"changed")
            with (
                self.subTest(name=name),
                patch.object(
                    baseline.validation, "_resolve_path", wraps=baseline.validation._resolve_path
                ) as resolve,
                patch.object(
                    baseline.validation,
                    "_decode_gray_bytes",
                    wraps=baseline.validation._decode_gray_bytes,
                ) as decode,
            ):
                result = check_generated_fixture(
                    self.metadata, self.scope, Mock(return_value=self.decision), self.root
                )
                self.assertEqual(result["status"], "BLOCKED")
                self.assertEqual(result["synthetic_decision"], "approved")
                self.assertFalse(result["admission_ready"])
                self.assertEqual(resolve.call_count, index + 1)
                self.assertEqual(decode.call_count, index)
            path.write_bytes(original)
