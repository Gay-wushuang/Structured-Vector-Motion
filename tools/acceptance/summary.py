"""Combine A/B/C reports and reject acceptance runs with different candidates."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from .stages import print_json, status_exit_code
from .util import (
    ACCEPTANCE_SCHEMA,
    SUMMARY_SCHEMA,
    AcceptanceError,
    read_json,
    write_json,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m tools.acceptance.summary",
        description="Aggregate acceptance reports that must share one candidate SHA.",
    )
    parser.add_argument("--report", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--require-domain",
        action="append",
        choices=("A", "B", "C"),
        default=[],
        help="fail with BLOCKED when a required domain report is absent",
    )
    args = parser.parse_args(argv)
    try:
        reports = [read_json(path) for path in args.report]
        issues = []
        candidates = {report.get("candidate_sha") for report in reports if isinstance(report, dict)}
        if not reports:
            issues.append("no acceptance reports were provided")
        if len(candidates) > 1:
            issues.append(
                "acceptance reports do not share one candidate_sha: "
                + ", ".join(sorted(str(value) for value in candidates))
            )
        if any(not isinstance(report, dict) for report in reports):
            issues.append("an acceptance report is not a JSON object")
        if any(
            isinstance(report, dict) and report.get("schema") != ACCEPTANCE_SCHEMA
            for report in reports
        ):
            issues.append("an acceptance report has an unsupported schema")
        if any(
            isinstance(report, dict)
            and report.get("producer_candidate_sha") is not None
            and report.get("producer_candidate_sha") != report.get("candidate_sha")
            for report in reports
        ):
            issues.append("a report was scored under a different producer candidate_sha")
        for report in reports:
            if not isinstance(report, dict):
                continue
            domain = report.get("domain")
            if report.get("head_sha") is None or report.get("candidate_sha") != report.get(
                "head_sha"
            ):
                issues.append(f"{domain}: scoring candidate is not bound to a verified HEAD")
            if report.get("candidate_verified") is not True:
                issues.append(f"{domain}: scoring candidate was not verified against HEAD")
            if report.get("producer_head_sha") is None or report.get(
                "producer_candidate_sha"
            ) != report.get("producer_head_sha"):
                issues.append(f"{domain}: producer candidate is not bound to a verified HEAD")
            if report.get("producer_candidate_verified") is not True:
                issues.append(f"{domain}: producer candidate was not verified against HEAD")
        domains = {
            report.get("domain")
            for report in reports
            if isinstance(report, dict) and report.get("domain")
        }
        for domain in args.require_domain:
            if domain not in domains:
                issues.append(f"required domain {domain} report is missing")
        statuses = [
            report.get("aggregate", {}).get("status", "BLOCKED")
            for report in reports
            if isinstance(report, dict)
        ]
        if issues:
            status = "BLOCKED"
        elif "BLOCKED" in statuses:
            status = "BLOCKED"
        elif "CHANGES_REQUIRED" in statuses:
            status = "CHANGES_REQUIRED"
        elif "MEASURED" in statuses:
            status = "MEASURED"
        elif statuses and all(value == "PASS" for value in statuses):
            status = "PASS"
        else:
            status = "BLOCKED"
        summary = {
            "schema": SUMMARY_SCHEMA,
            "candidate_sha": next(iter(candidates)) if len(candidates) == 1 else None,
            "status": status,
            "thresholds_approved": False,
            "issues": issues,
            "reports": [
                {
                    "path": str(path),
                    "domain": report.get("domain"),
                    "dataset_id": report.get("dataset_id"),
                    "status": report.get("aggregate", {}).get("status", "BLOCKED"),
                    "first_failure": report.get("first_failure"),
                }
                for path, report in zip(args.report, reports, strict=True)
                if isinstance(report, dict)
            ],
        }
        write_json(args.output, summary)
        print_json({"stage": "SUMMARY", "status": status, "output": str(args.output)})
        return status_exit_code(status)
    except AcceptanceError as error:
        print_json({"stage": "SUMMARY", "status": "BLOCKED", "error": str(error)})
        return 2


if __name__ == "__main__":
    sys.exit(main())
