"""Shared command line front end for the A/B/C acceptance entry points."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from . import stages
from .util import AcceptanceError, CandidateBinding


def domain_main(domain: str, argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog=f"python -m tools.acceptance.gt_{domain.lower()}",
        description=(
            "Run the two-stage PRODUCE/SCORE acceptance harness for a sealed "
            "development or validation fixture manifest."
        ),
    )
    parser.add_argument("--manifest", type=Path, required=True)
    stage = parser.add_mutually_exclusive_group(required=True)
    stage.add_argument(
        "--produce-only",
        action="store_true",
        help="read only fixture inputs/config and seal production products",
    )
    stage.add_argument(
        "--score-only",
        action="store_true",
        help="read a sealed production directory and the independent truth tree",
    )
    parser.add_argument("--output", type=Path, help="new directory for --produce-only")
    parser.add_argument("--input", type=Path, help="sealed directory for --score-only")
    parser.add_argument("--report", type=Path, help="acceptance report for --score-only")
    parser.add_argument("--candidate-sha", help="explicit candidate commit SHA")
    parser.add_argument(
        "--require-clean",
        action="store_true",
        help="reject a dirty worktree (formal acceptance)",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="replace an existing score report instead of preserving the first result",
    )
    parser.add_argument("--ffmpeg", help="fixed ffmpeg executable for C media checks")
    parser.add_argument("--ffprobe", help="fixed ffprobe executable for C media checks")
    args = parser.parse_args(argv)

    if args.produce_only and args.output is None:
        parser.error("--produce-only requires --output")
    if args.score_only and (args.input is None or args.report is None):
        parser.error("--score-only requires --input and --report")
    try:
        candidate = CandidateBinding.resolve(
            explicit=args.candidate_sha,
            require_clean=args.require_clean,
        )
        if args.produce_only:
            manifest = stages.produce(
                args.manifest,
                args.output,
                candidate=candidate,
                require_clean=args.require_clean,
                ffmpeg=args.ffmpeg,
                ffprobe=args.ffprobe,
            )
            stages.print_json(
                {
                    "stage": "PRODUCE",
                    "status": "SEALED",
                    "manifest": str(manifest),
                    "candidate_sha": candidate.candidate_sha,
                }
            )
            return 0
        report = stages.score(
            args.manifest,
            args.input,
            args.report,
            candidate=candidate,
            ffmpeg=args.ffmpeg,
            ffprobe=args.ffprobe,
            overwrite=args.overwrite,
            require_clean=args.require_clean,
        )
        stages.print_json(
            {
                "stage": "SCORE",
                "status": report["aggregate"]["status"],
                "report": str(args.report),
                "candidate_sha": candidate.candidate_sha,
                "first_failure": report["first_failure"],
                "first_blocker": report.get("first_blocker"),
            }
        )
        return stages.status_exit_code(report["aggregate"]["status"])
    except AcceptanceError as error:
        stages.print_json({"stage": "ERROR", "status": "BLOCKED", "error": str(error)})
        return 2
