"""C7: independent, controlled video restoration with optional mock motion hints.

This package is deliberately self-contained.  It does not import Domain A or
Domain B code, does not read an SVM Document, and does not accept B's unfrozen
public API as an input contract.  Motion hints are a fixed, C-owned mock profile
used only to constrain alignment and donor selection.
"""

from .pipeline import C7_PROFILE, run_pipeline
from .regions import RepairAuthorization, RepairRegion, authorize

__all__ = [
    "C7_PROFILE",
    "RepairAuthorization",
    "RepairRegion",
    "authorize",
    "run_pipeline",
]
