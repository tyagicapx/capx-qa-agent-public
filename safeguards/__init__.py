"""
Safeguards Package for Capx QA Agent (v2 — Hardened)
======================================================

Provides:
- LoopGuard v2: 13-layer anti-loop protection (industry best practices)
- ToolCircuitOpen: Exception for disabled tools
- RunTracker: Lightweight run history & statistics
"""

from .loop_guard import LoopGuard, LoopGuardViolation, ToolCircuitOpen, SAFEGUARD_CONFIG
from .run_tracker import RunTracker

__all__ = [
    "LoopGuard",
    "LoopGuardViolation",
    "ToolCircuitOpen",
    "SAFEGUARD_CONFIG",
    "RunTracker",
]
