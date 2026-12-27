"""Smoke check for the isolated A admission prototype."""

import sys
import tempfile
import unittest
from pathlib import Path

PROTOTYPE = Path(__file__).resolve().parents[1]


class ManifestAdmissionSmokeTests(unittest.TestCase):
    def test_missing_manifest_fields_are_not_admitted(self):
        sys.path.insert(0, str(PROTOTYPE))
        try:
            from manifest_validation import validate_manifest

            with tempfile.TemporaryDirectory() as directory:
                result = validate_manifest({}, root=Path(directory))
        finally:
            sys.path.remove(str(PROTOTYPE))
        self.assertEqual(result["status"], "BLOCKED")
        self.assertFalse(result["admission_ready"])
        self.assertTrue(result["errors"])
