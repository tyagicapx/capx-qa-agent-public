#!/usr/bin/env python3
"""
Run Tracker — Lightweight Run History & Statistics
====================================================
Tracks every agent run: when it ran, how long, how many tests passed,
how many TX hashes captured. Persists to a local JSON ledger.

No credit budgeting; just clean run history and CLI tooling for visibility.

Usage:
    from safeguards.run_tracker import RunTracker
    tracker = RunTracker()
    tracker.record_run({...})

    # CLI
    python3 -m safeguards.run_tracker --status
    python3 -m safeguards.run_tracker --history 10
"""

import json
import os
import sys
from datetime import datetime
from pathlib import Path


_DEFAULT_LEDGER_FILE = Path(__file__).parent / "run_history.json"
_DEFAULT_LOG_FILE    = Path(__file__).parent / "run_tracker.log"


# ─── Ledger I/O ──────────────────────────────────────────────────────────────

def _load_ledger(ledger_file: Path) -> dict:
    if ledger_file.exists():
        try:
            with open(ledger_file) as f:
                return json.load(f)
        except Exception:
            pass
    return {"runs": [], "total_runs": 0, "total_passes": 0, "total_failures": 0}


def _save_ledger(ledger: dict, ledger_file: Path) -> None:
    ledger_file.parent.mkdir(parents=True, exist_ok=True)
    with open(ledger_file, "w") as f:
        json.dump(ledger, f, indent=2)


# ─── RunTracker ──────────────────────────────────────────────────────────────

class RunTracker:
    """
    Lightweight run history tracker for the Capx QA Agent.

    Records each run's stats (duration, pass/fail counts, TX count)
    and provides a summary for reporting and CLI inspection.
    """

    def __init__(self, data_dir: str = None):
        if data_dir:
            d = Path(data_dir)
            self.ledger_file = d / "run_history.json"
            self.log_file    = d / "run_tracker.log"
        else:
            self.ledger_file = _DEFAULT_LEDGER_FILE
            self.log_file    = _DEFAULT_LOG_FILE

        self.ledger   = _load_ledger(self.ledger_file)
        self.run_id   = datetime.now().strftime("%Y%m%d_%H%M%S")
        self._log(f"RunTracker initialized. Total historical runs: {self.ledger['total_runs']}")

    # ── Logging ──────────────────────────────────────────────────────────

    def _log(self, msg: str) -> None:
        ts    = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        entry = f"[{ts}] [TRACKER] {msg}"
        print(f"  {entry}")
        try:
            with open(self.log_file, "a") as f:
                f.write(entry + "\n")
        except Exception:
            pass

    # ── Record ───────────────────────────────────────────────────────────

    def record_run(self, summary: dict) -> dict:
        """
        Record a completed run.

        Args:
            summary: dict with keys:
                duration_sec, total_actions, total_page_loads,
                total_tests, passed, failed, tx_count, guard_violations

        Returns the saved record.
        """
        record = {
            "run_id":           self.run_id,
            "timestamp":        datetime.now().isoformat(),
            "duration_sec":     summary.get("duration_sec", 0),
            "total_actions":    summary.get("total_actions", 0),
            "total_page_loads": summary.get("total_page_loads", 0),
            "total_tests":      summary.get("total_tests", 0),
            "passed":           summary.get("passed", 0),
            "failed":           summary.get("failed", 0),
            "errors":           summary.get("errors", 0),
            "skipped":          summary.get("skipped", 0),
            "tx_count":         summary.get("tx_count", 0),
            "guard_violations": summary.get("guard_violations", 0),
        }

        pass_rate = 0.0
        if record["total_tests"] > 0:
            pass_rate = record["passed"] / record["total_tests"] * 100

        record["pass_rate_pct"] = round(pass_rate, 1)

        self.ledger["runs"].append(record)
        self.ledger["total_runs"]    += 1
        self.ledger["total_passes"]  += record["passed"]
        self.ledger["total_failures"] += record["failed"] + record["errors"]
        _save_ledger(self.ledger, self.ledger_file)

        self._log(
            f"Run #{self.ledger['total_runs']} recorded. "
            f"Tests: {record['passed']}/{record['total_tests']} passed "
            f"({record['pass_rate_pct']}%). "
            f"Duration: {record['duration_sec']}s. "
            f"TXs: {record['tx_count']}. "
            f"Guard violations: {record['guard_violations']}."
        )
        return record

    # ── Status / Reporting ───────────────────────────────────────────────

    def get_status(self) -> dict:
        """Return current tracker status dict for inclusion in reports."""
        runs = self.ledger["runs"]
        recent = runs[-10:] if len(runs) >= 10 else runs

        avg_pass_rate = 0.0
        if recent:
            avg_pass_rate = sum(r.get("pass_rate_pct", 0) for r in recent) / len(recent)

        last_run = runs[-1] if runs else None

        return {
            "total_runs":         self.ledger["total_runs"],
            "total_passes":       self.ledger["total_passes"],
            "total_failures":     self.ledger["total_failures"],
            "avg_pass_rate_pct":  round(avg_pass_rate, 1),
            "last_run":           last_run["timestamp"] if last_run else "never",
            "last_pass_rate_pct": last_run.get("pass_rate_pct", 0) if last_run else 0,
        }

    def get_report_line(self) -> str:
        """One-line summary for reports."""
        s = self.get_status()
        return (
            f"Total Runs: {s['total_runs']} | "
            f"Lifetime: {s['total_passes']}P / {s['total_failures']}F | "
            f"Avg Pass Rate: {s['avg_pass_rate_pct']}% | "
            f"Last Run: {s['last_run']}"
        )

    def get_history(self, n: int = 10) -> list:
        """Return the last N run records."""
        return self.ledger["runs"][-n:]


# ─── CLI ─────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Capx QA Agent Run Tracker")
    parser.add_argument("--status",  action="store_true", help="Show summary stats")
    parser.add_argument("--history", type=int, default=10, metavar="N",
                        help="Show last N runs (default: 10)")
    parser.add_argument("--data-dir", default=None, help="Custom data directory")
    args = parser.parse_args()

    t = RunTracker(data_dir=args.data_dir)

    if args.status:
        print(json.dumps(t.get_status(), indent=2))
    else:
        history = t.get_history(args.history)
        if not history:
            print("No runs recorded yet.")
        else:
            print(f"\n{'Run ID':<20} {'Date':<20} {'Tests':<10} {'Pass%':<8} {'TXs':<6} {'Duration'}")
            print("-" * 80)
            for r in history:
                date = r["timestamp"][:16].replace("T", " ")
                tests = f"{r['passed']}/{r['total_tests']}"
                print(f"{r['run_id']:<20} {date:<20} {tests:<10} {r['pass_rate_pct']:<8} {r['tx_count']:<6} {r['duration_sec']}s")
        print(f"\n{t.get_report_line()}")
