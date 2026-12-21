from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from tools.acceptance import fixtures, producers, stages, summary
from tools.acceptance.b_scores import score_scene
from tools.acceptance.util import (
    ACCEPTANCE_SCHEMA,
    CandidateBinding,
    read_json,
    write_json,
)

CANDIDATE_HEAD = "1" * 40


def _candidate() -> CandidateBinding:
    return CandidateBinding.resolve(require_clean=False)


class AcceptancePipelineTest(unittest.TestCase):
    def _produce_and_score(self, domain: str, root: Path) -> tuple[Path, dict]:
        candidate = _candidate()
        manifest_path = fixtures.build_dataset(domain, "dev", root / "fixtures")
        dataset_root = manifest_path.parent
        truth = dataset_root / "truth"
        hidden = dataset_root / "truth-hidden"
        truth.rename(hidden)
        try:
            sealed = stages.produce(manifest_path, root / "run", candidate=candidate)
            self.assertTrue(sealed.is_file())
        finally:
            hidden.rename(truth)
        report = stages.score(
            manifest_path,
            root / "run",
            root / "report.json",
            candidate=candidate,
        )
        return manifest_path, report

    def test_a_development_run_is_executable_and_truth_isolated(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest_path, report = self._produce_and_score("A", root)
            view = read_json(root / "run" / "production-view.json")
            serialized = json.dumps(view)
            self.assertNotIn('"truth"', serialized)
            self.assertNotIn('"expect"', serialized)
            self.assertNotIn('"seed"', serialized)
            self.assertEqual(report["aggregate"]["status"], "MEASURED")
            self.assertEqual(report["aggregate"]["failed"], 0)
            self.assertEqual(report["binding_issues"], [])
            self.assertEqual(report["candidate_sha"], report["head_sha"])
            self.assertTrue(report["candidate_verified"])
            for case in report["cases"]:
                checks = {check["id"]: check for check in case["checks"]}
                self.assertEqual(checks["A-M8"]["status"], "PASS")
                self.assertEqual(checks["A-M9"]["status"], "PASS")
                if case["checks"][0]["actual"] == "ACCEPTED":
                    self.assertEqual(checks["A-M1"]["status"], "PASS")
                    self.assertEqual(checks["A-M3"]["status"], "PASS")
                    self.assertEqual(checks["A-M4"]["status"], "PASS")
                    self.assertEqual(checks["A-PROMOTION"]["status"], "PASS")
                    self.assertEqual(checks["A-M5.mean_boundary_px"]["status"], "MEASURED")
            self.assertTrue((root / "run" / "products" / "A-P-01" / "mask.png").is_file())
            self.assertTrue((root / "run" / "products" / "A-N-01" / "result.json").is_file())

    def test_b_development_run_preserves_structural_truth(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            _, report = self._produce_and_score("B", root)
            self.assertEqual(report["aggregate"]["status"], "MEASURED")
            self.assertEqual(report["aggregate"]["failed"], 0)
            for case in report["cases"]:
                checks = {check["id"]: check for check in case["checks"]}
                if case["case_id"] == "B-N-03":
                    for name in (
                        "B-M9",
                        "B-R0.ambiguity",
                        "B-M6a.identities",
                        "B-M7.unavailable_samples",
                    ):
                        self.assertEqual(checks[name]["status"], "PASS")
                    continue
                self.assertEqual(checks["B-K.reject_gap"]["status"], "PASS")
                self.assertEqual(checks["B-K.intervals"]["status"], "PASS")
                for check_id in ("B-M1", "B-M6a", "B-M7", "B-M9", "B-M11.sampled_ticks"):
                    self.assertEqual(
                        checks[check_id]["status"], "PASS", (case["case_id"], check_id)
                    )
                self.assertEqual(checks["B-M2"]["status"], "MEASURED")
                self.assertAlmostEqual(checks["B-M2"]["actual"]["max"], 0.0, delta=1e-6)

    def test_b_negative_controls(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest, _ = self._produce_and_score("B", root)
            view = read_json(root / "run" / "production-view.json")
            control = next(case for case in view["cases"] if case["case_id"] == "B-K-04")
            config = control["config"]
            for key, reason in (
                ("authored_spans", "explicit support"),
                ("selected_inferences", "0 explicitly selected"),
            ):
                with self.subTest(key=key):
                    original = config.pop(key)
                    dest = root / key
                    producers.produce_cases({"cases": [control]}, manifest.parent, dest)
                    product = dest / "products" / control["case_id"]
                    self.assertIn(reason, read_json(product / "result.json")["error"])
                    self.assertFalse((product / "recovered.svm.json").exists())
                    config[key] = original
            truth = read_json(manifest.parent / "truth/B-N-03/motion.json")
            product = root / "run/products/B-N-03/result.json"
            for field, forged in (
                ("start_tick", 4),
                ("end_tick", 7),
                ("state", "MISSING"),
                ("reason", "no_frame"),
            ):
                with self.subTest(field=field):
                    result = read_json(product)
                    result["failure_intervals"][0][field] = forged
                    check = next(c for c in score_scene(truth, result) if c["id"] == "B-M9")
                    self.assertEqual(check["status"], "FAIL")
            result = read_json(product)
            result["samples"]["5"] = result["samples"]["4"]
            # Inject location-preserving links at the position swap. The scorer
            # must detect both even if a future R0 policy abstains here.
            for candidate in result["candidates"]:
                if [candidate["source_tick"], candidate["target_tick"]] == truth["crossing"]:
                    candidate["status"] = (
                        "SUPPORTED" if candidate["displacement"] == [0, 0] else "UNCERTAIN"
                    )
            checks = {c["id"]: c for c in score_scene(truth, result)}
            self.assertEqual(checks["B-M7.unavailable_samples"]["status"], "FAIL")
            self.assertEqual(checks["B-M6b"]["actual"]["crossing_wrong"], 2)

    def test_unverified_candidate_binding_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest_path, report = self._produce_and_score("A", root)
            self.assertEqual(report["aggregate"]["status"], "MEASURED")
            mismatch = CandidateBinding("2" * 40, False, "explicit")
            blocked = stages.score(
                manifest_path,
                root / "run",
                root / "mismatch.json",
                candidate=mismatch,
            )
            self.assertEqual(blocked["aggregate"]["status"], "BLOCKED")
            self.assertFalse(blocked["candidate_verified"])
            self.assertTrue(
                any("does not match checkout HEAD" in issue for issue in blocked["binding_issues"])
            )

    def test_tampered_product_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest_path, report = self._produce_and_score("A", root)
            self.assertEqual(report["aggregate"]["status"], "MEASURED")
            tampered = root / "tampered"
            shutil.copytree(root / "run", tampered)
            mask = tampered / "products" / "A-P-01" / "mask.png"
            mask.write_bytes(mask.read_bytes() + b"tamper")
            blocked = stages.score(
                manifest_path,
                tampered,
                root / "tampered-report.json",
                candidate=_candidate(),
            )
            self.assertEqual(blocked["aggregate"]["status"], "BLOCKED")
            self.assertTrue(
                any("product SHA-256 mismatch" in issue for issue in blocked["binding_issues"])
            )

    def test_tampered_truth_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest_path, report = self._produce_and_score("A", root)
            self.assertEqual(report["aggregate"]["status"], "MEASURED")
            copied_root = root / "copied-fixtures"
            shutil.copytree(manifest_path.parent, copied_root)
            truth = copied_root / "truth" / "A-P-01" / "truth.json"
            payload = json.loads(truth.read_text(encoding="utf-8"))
            payload["tampered"] = True
            truth.write_text(json.dumps(payload), encoding="utf-8")
            blocked = stages.score(
                copied_root / "manifest.json",
                root / "run",
                root / "truth-report.json",
                candidate=_candidate(),
            )
            self.assertEqual(blocked["aggregate"]["status"], "BLOCKED")
            self.assertTrue(any("SHA-256 mismatch" in issue for issue in blocked["binding_issues"]))

    def test_reproduction_produces_identical_products(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest_path = fixtures.build_dataset("A", "dev", root / "fixtures")
            candidate = _candidate()
            first = stages.produce(manifest_path, root / "first", candidate=candidate)
            second = stages.produce(manifest_path, root / "second", candidate=candidate)
            first_seal = read_json(first)
            second_seal = read_json(second)
            self.assertEqual(
                first_seal["production_view_digest"],
                second_seal["production_view_digest"],
            )
            self.assertEqual(first_seal["products"], second_seal["products"])


class AcceptanceSummaryTest(unittest.TestCase):
    def _report(self, path: Path, candidate: str, status: str, domain: str) -> None:
        write_json(
            path,
            {
                "schema": ACCEPTANCE_SCHEMA,
                "domain": domain,
                "dataset_id": f"{domain.lower()}-dev@0.1",
                "candidate_sha": candidate,
                "head_sha": candidate,
                "candidate_verified": True,
                "producer_candidate_sha": candidate,
                "producer_head_sha": candidate,
                "producer_candidate_verified": True,
                "aggregate": {"status": status},
                "first_failure": None,
            },
        )

    def test_same_candidate_reports_aggregate_measured(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self._report(root / "a.json", CANDIDATE_HEAD, "PASS", "A")
            self._report(root / "b.json", CANDIDATE_HEAD, "MEASURED", "B")
            code = summary.main(
                [
                    "--report",
                    str(root / "a.json"),
                    "--report",
                    str(root / "b.json"),
                    "--output",
                    str(root / "summary.json"),
                    "--require-domain",
                    "A",
                    "--require-domain",
                    "B",
                ]
            )
            self.assertEqual(code, 0)
            aggregated = read_json(root / "summary.json")
            self.assertEqual(aggregated["status"], "MEASURED")
            self.assertEqual(aggregated["issues"], [])

    def test_unverified_report_blocks_summary(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            report = root / "a.json"
            self._report(report, CANDIDATE_HEAD, "PASS", "A")
            payload = read_json(report)
            payload["candidate_verified"] = False
            write_json(report, payload)
            code = summary.main(
                [
                    "--report",
                    str(report),
                    "--output",
                    str(root / "summary.json"),
                    "--require-domain",
                    "A",
                ]
            )
            self.assertEqual(code, 2)
            aggregated = read_json(root / "summary.json")
            self.assertEqual(aggregated["status"], "BLOCKED")
            self.assertTrue(any("not verified" in issue for issue in aggregated["issues"]))

    def test_candidate_mismatch_and_missing_domain_block(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self._report(root / "a.json", "1" * 40, "PASS", "A")
            self._report(root / "b.json", "2" * 40, "PASS", "B")
            code = summary.main(
                [
                    "--report",
                    str(root / "a.json"),
                    "--report",
                    str(root / "b.json"),
                    "--output",
                    str(root / "summary.json"),
                    "--require-domain",
                    "C",
                ]
            )
            self.assertEqual(code, 2)
            aggregated = read_json(root / "summary.json")
            self.assertEqual(aggregated["status"], "BLOCKED")
            self.assertTrue(any("candidate_sha" in issue for issue in aggregated["issues"]))
            self.assertTrue(any("C" in issue for issue in aggregated["issues"]))


if __name__ == "__main__":
    unittest.main()
