"""Command line entry point for the independent C7 restoration slice."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .fixture import generate_fixture
from .media7 import Media7Error
from .pipeline import RunError, run_pipeline


def _summary(result) -> dict:
    manifest = result.manifest
    return {
        "status": manifest["status"],
        "exit_code": manifest["exit_code"],
        "run_id": manifest["run_id"],
        "semantic_digest": manifest["semantic_digest"],
        "hint_status": manifest["motion_hints"]["status"],
        "requested_pixels": manifest["comparison"]["repair"]["requested_pixels"],
        "changed_pixels": manifest["comparison"]["repair"]["changed_pixels"],
        "media_status": manifest["media"]["status"],
        "source_unchanged": manifest["source"]["source_unchanged"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    fixture_parser = subparsers.add_parser("fixture", help="write the controlled sample")
    fixture_parser.add_argument("--output", type=Path, required=True)
    fixture_parser.add_argument("--seed", type=int, default=20261202)
    run_parser = subparsers.add_parser("run", help="run restoration")
    run_parser.add_argument("--input", type=Path, required=True)
    run_parser.add_argument("--mask", type=Path, required=True)
    run_parser.add_argument("--config", type=Path, required=True)
    run_parser.add_argument("--output", type=Path, required=True)
    run_parser.add_argument("--hints", type=Path)
    run_parser.add_argument("--ffmpeg")
    run_parser.add_argument("--no-media", action="store_true")
    arguments = parser.parse_args(argv)
    try:
        if arguments.command == "fixture":
            paths = generate_fixture(arguments.output, arguments.seed)
            print(json.dumps({"fixture": str(paths.root), "clip_id": paths.clip_id}))
            return 0
        result = run_pipeline(
            input_dir=arguments.input,
            mask_dir=arguments.mask,
            config_path=arguments.config,
            output_dir=arguments.output,
            hint_path=arguments.hints,
            ffmpeg=arguments.ffmpeg,
            export=not arguments.no_media,
        )
        print(json.dumps(_summary(result), sort_keys=True))
        return result.exit_code
    except (RunError, Media7Error, OSError, ValueError) as error:
        exit_code = error.exit_code if isinstance(error, (RunError, Media7Error)) else 2
        print(error, file=sys.stderr)
        return exit_code


if __name__ == "__main__":
    sys.exit(main())
