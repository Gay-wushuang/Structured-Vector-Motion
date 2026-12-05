"""Executable B-domain acceptance entry point."""

from __future__ import annotations

import sys
from collections.abc import Sequence

from .cli import domain_main


def main(argv: Sequence[str] | None = None) -> int:
    return domain_main("B", argv)


if __name__ == "__main__":
    sys.exit(main())
