#!/usr/bin/env python3
"""
Capx QA Agent Runner (v6 - Local/VPS)
=======================================
Entry point with full safeguard integration:
  1. Schedule enforcement (Wed & Sat only, bypass with --force)
  2. LoopGuard v2 anti-loop protection (shared with agent)
  3. RunTracker for run history & statistics
  4. 40-minute absolute hard kill via SIGALRM
  5. Graceful error handling and Telegram alerts

Usage:
    python3 run_agent.py           # Runs only on scheduled days (Wed/Sat)
    python3 run_agent.py --force   # Force run regardless of day
    python3 run_agent.py --status  # Show run history without running
"""

import asyncio
import json
import os
import signal
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

# ─── Dynamic project root ────────────────────────────────────────────────────
PROJECT_DIR   = Path(__file__).parent
SAFEGUARDS_DIR = PROJECT_DIR / "safeguards"

sys.path.insert(0, str(PROJECT_DIR))
sys.path.insert(0, str(SAFEGUARDS_DIR))

# ─── Load .env if present ────────────────────────────────────────────────────
_env_file = PROJECT_DIR / ".env"
if _env_file.exists():
    for line in _env_file.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())

# ─── Configuration ───────────────────────────────────────────────────────────
SCHEDULED_DAYS         = [2, 5]          # Wednesday=2, Saturday=5
CONFIG_FILE            = PROJECT_DIR / "config.json"
LOG_DIR                = PROJECT_DIR / "logs"
MAX_TOTAL_RUNTIME_SEC  = 2400            # 40-min absolute outer kill

LOG_DIR.mkdir(exist_ok=True)


def log(message: str, level: str = "INFO") -> None:
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line      = f"[{timestamp}] [{level}] {message}"
    print(line)
    log_file = LOG_DIR / f"agent_{datetime.now().strftime('%Y%m%d')}.log"
    try:
        with open(log_file, "a") as f:
            f.write(line + "\n")
    except Exception:
        pass


def load_config() -> dict:
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE) as f:
            return json.load(f)
    return {}


def send_telegram_alert(message: str) -> None:
    try:
        import requests
        config = load_config()
        tg     = config.get("telegram", {})
        token  = tg.get("bot_token") or os.environ.get("TELEGRAM_BOT_TOKEN")
        chat_id = tg.get("chat_id") or os.environ.get("TELEGRAM_CHAT_ID")
        if token and chat_id:
            requests.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={"chat_id": chat_id, "text": message, "parse_mode": "Markdown"},
                timeout=10,
            )
    except Exception as e:
        log(f"Telegram alert failed: {e}", "ERROR")


def hard_timeout_handler(signum, frame):
    log(f"HARD TIMEOUT: Process exceeded {MAX_TOTAL_RUNTIME_SEC}s. Force killing.", "CRITICAL")
    send_telegram_alert(
        f"*CAPX QA AGENT — HARD TIMEOUT*\n\n"
        f"Process exceeded {MAX_TOTAL_RUNTIME_SEC}s absolute limit.\n"
        f"Force killed to prevent runaway execution."
    )
    os._exit(1)


def should_run() -> bool:
    return datetime.now().weekday() in SCHEDULED_DAYS


# ─── Main Execution ──────────────────────────────────────────────────────────

async def run_with_safeguards() -> bool:
    from safeguards.loop_guard import LoopGuard
    from safeguards.run_tracker import RunTracker

    # ── Initialize LoopGuard (shared with agent) ──────────────────────
    log("Initializing LoopGuard v2 (13 layers)...")
    guard = LoopGuard()
    guard.start_watchdog()

    # ── Initialize RunTracker ─────────────────────────────────────────
    log("Initializing RunTracker...")
    tracker = RunTracker(data_dir=str(SAFEGUARDS_DIR))

    # ── Run the test agent ────────────────────────────────────────────
    results   = []
    run_start = time.time()

    try:
        from capx_test_agent import CapxTestAgent

        log("Initializing Capx QA Testing Agent...")
        # Pass the shared guard so run_agent.py and the agent use the same instance
        agent   = CapxTestAgent(loop_guard=guard)
        results = await agent.run_all_tests()

        passed = sum(1 for r in results if r["status"] == "PASSED")
        failed = sum(1 for r in results if r["status"] in ("FAILED", "ERROR"))
        log(f"Testing complete. Results: {passed}/{len(results)} passed, {failed} failed.")

    except Exception as e:
        log(f"Agent execution failed: {e}", "ERROR")
        traceback.print_exc()
        if not results:
            results = [{
                "test_id":      "AGENT-ERR",
                "suite":        "System",
                "title":        "Agent Execution Error",
                "status":       "ERROR",
                "duration_sec": round(time.time() - run_start, 1),
                "comments":     str(e)[:500],
                "timestamp":    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "tx_hash":      "",
            }]

    finally:
        guard.stop_watchdog()

    # ── Record run stats ──────────────────────────────────────────────
    run_duration  = time.time() - run_start
    guard_summary = guard.get_summary()
    tx_count      = sum(1 for r in results if r.get("tx_hash", ""))
    passed        = sum(1 for r in results if r["status"] == "PASSED")
    failed        = sum(1 for r in results if r["status"] in ("FAILED", "ERROR"))
    errors        = sum(1 for r in results if r["status"] == "ERROR")
    skipped       = sum(1 for r in results if r["status"] == "SKIPPED")

    tracker.record_run({
        "duration_sec":     round(run_duration),
        "total_actions":    guard_summary.get("total_actions", 0),
        "total_page_loads": guard_summary.get("total_page_loads", 0),
        "total_tests":      len(results),
        "passed":           passed,
        "failed":           failed,
        "errors":           errors,
        "skipped":          skipped,
        "tx_count":         tx_count,
        "guard_violations": guard_summary.get("violations_count", 0),
    })

    log(f"Run complete. Duration: {round(run_duration)}s. History: {tracker.get_report_line()}")

    # ── Generate & send report ────────────────────────────────────────
    try:
        from report_generator import generate_report, send_telegram_report

        run_date      = datetime.now().strftime("%Y-%m-%d")
        run_timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        tracker_status = tracker.get_status()

        excel_path, md_path = generate_report(
            results, run_date, run_timestamp,
            guard_summary=guard_summary,
            tracker_status=tracker_status,
        )

        config = load_config()
        send_telegram_report(
            config, excel_path, md_path, results,
            guard_summary=guard_summary,
            tracker_status=tracker_status,
        )

        log("Report generated and delivered to Telegram.")

    except Exception as e:
        log(f"Report generation/delivery failed: {e}", "ERROR")
        traceback.print_exc()

    return True


def show_status() -> None:
    from safeguards.run_tracker import RunTracker
    tracker = RunTracker(data_dir=str(SAFEGUARDS_DIR))
    print(json.dumps(tracker.get_status(), indent=2))
    print(f"\n{tracker.get_report_line()}")
    history = tracker.get_history(10)
    if history:
        print(f"\nLast {len(history)} runs:")
        for r in history:
            date = r["timestamp"][:16].replace("T", " ")
            print(f"  {date}  {r['passed']}/{r['total_tests']} passed  "
                  f"{r['tx_count']} TXs  {r['duration_sec']}s")


def main():
    force       = "--force"  in sys.argv
    status_only = "--status" in sys.argv

    if status_only:
        show_status()
        return

    if not force and not should_run():
        day_name = datetime.now().strftime("%A")
        log(f"Today is {day_name}. Not a scheduled run day (Wed/Sat). Use --force to override.")
        sys.exit(0)

    day_name = datetime.now().strftime("%A")
    log("=" * 60)
    log(f"Starting Capx QA Agent on {day_name}")
    log("=" * 60)

    # Virtual display for headless Linux — no-op on Mac
    if sys.platform != "darwin":
        os.environ.setdefault("DISPLAY", ":99")

    # Absolute hard kill (above LoopGuard's 30-min internal limit)
    signal.signal(signal.SIGALRM, hard_timeout_handler)
    signal.alarm(MAX_TOTAL_RUNTIME_SEC)

    try:
        success = asyncio.run(run_with_safeguards())
    except Exception as e:
        log(f"Unhandled exception: {e}", "CRITICAL")
        traceback.print_exc()
        send_telegram_alert(
            f"*CAPX QA AGENT — CRITICAL ERROR*\n\nUnhandled exception: {str(e)[:200]}"
        )
        success = False
    finally:
        signal.alarm(0)

    log("Agent run completed successfully." if success else "Agent run completed with errors.")
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
