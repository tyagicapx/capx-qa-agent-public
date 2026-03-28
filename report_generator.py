"""
Report Generator for Capx QA Testing Agent (v6)
================================================
Generates Excel and Markdown reports and sends them to Telegram.
Includes safeguard metrics (LoopGuard + RunTracker).
"""

import json
import os
from datetime import datetime
from pathlib import Path

import requests
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

PROJECT_DIR  = Path(__file__).parent
REPORTS_DIR  = PROJECT_DIR / "reports"
REPORTS_DIR.mkdir(exist_ok=True)


# ─── Colour palette ──────────────────────────────────────────────────────────
_FILL = {
    "header":  PatternFill(start_color="2C3E50", end_color="2C3E50", fill_type="solid"),
    "PASSED":  PatternFill(start_color="27AE60", end_color="27AE60", fill_type="solid"),
    "FAILED":  PatternFill(start_color="E74C3C", end_color="E74C3C", fill_type="solid"),
    "ERROR":   PatternFill(start_color="E67E22", end_color="E67E22", fill_type="solid"),
    "SKIPPED": PatternFill(start_color="95A5A6", end_color="95A5A6", fill_type="solid"),
    "ABORTED": PatternFill(start_color="8E44AD", end_color="8E44AD", fill_type="solid"),
    "BLOCKED": PatternFill(start_color="34495E", end_color="34495E", fill_type="solid"),
}
_BORDER = Border(**{s: Side(style="thin") for s in ("left", "right", "top", "bottom")})


# ─── Helpers ─────────────────────────────────────────────────────────────────

def _count_statuses(results: list) -> dict:
    """Count test results by status. Returns dict with passed, failed, errors, skipped, aborted, total, pass_rate."""
    passed  = sum(1 for r in results if r["status"] == "PASSED")
    failed  = sum(1 for r in results if r["status"] == "FAILED")
    errors  = sum(1 for r in results if r["status"] == "ERROR")
    skipped = sum(1 for r in results if r["status"] == "SKIPPED")
    aborted = sum(1 for r in results if r["status"] in ("ABORTED", "BLOCKED"))
    total   = len(results)
    pass_rate = (passed / total * 100) if total else 0
    return {
        "passed": passed, "failed": failed, "errors": errors,
        "skipped": skipped, "aborted": aborted, "total": total,
        "pass_rate": pass_rate,
    }


# ─── Public API ──────────────────────────────────────────────────────────────

def generate_report(
    results: list,
    run_date: str,
    run_timestamp: str,
    guard_summary: dict = None,
    tracker_status: dict = None,
) -> tuple:
    """Generate Excel + Markdown reports. Returns (excel_path, md_path)."""
    excel_path = _generate_excel(results, run_date, run_timestamp, guard_summary, tracker_status)
    md_path    = _generate_markdown(results, run_date, run_timestamp, guard_summary, tracker_status)
    return excel_path, md_path


def send_telegram_report(
    config: dict,
    excel_path: str,
    md_path: str,
    results: list,
    guard_summary: dict = None,
    tracker_status: dict = None,
) -> None:
    """Send summary message + both report files to the Telegram group."""
    tg        = config.get("telegram", {})
    bot_token = tg.get("bot_token") or os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat_id   = tg.get("chat_id")   or os.environ.get("TELEGRAM_CHAT_ID", "")

    if not bot_token or not chat_id:
        print("[TELEGRAM] No bot token / chat ID configured — skipping delivery.")
        return

    base_url = f"https://api.telegram.org/bot{bot_token}"

    # ── Summary message ──────────────────────────────────────────────────────
    counts   = _count_statuses(results)
    passed   = counts["passed"]
    failed   = counts["failed"]
    errors   = counts["errors"]
    skipped  = counts["skipped"]
    aborted  = counts["aborted"]
    total    = counts["total"]
    pass_rate = counts["pass_rate"]
    tx_count = sum(1 for r in results if r.get("tx_hash", ""))

    dn_tests  = [r for r in results if r["suite"] == "Delta-Neutral Trading"]
    dn_passed = sum(1 for r in dn_tests if r["status"] == "PASSED")

    run_date = datetime.now().strftime("%Y-%m-%d %H:%M")

    msg = (
        f"*Capx QA Test Report*\n"
        f"Date: {run_date}\n"
        f"Target: app.capx.ai\n\n"
        f"*Results:*\n"
        f"Passed: {passed}/{total} ({pass_rate:.1f}%)\n"
        f"Failed: {failed} | Errors: {errors} | Skipped: {skipped} | Aborted: {aborted}\n\n"
        f"*Delta-Neutral Trading:*\n"
        f"Assets: {dn_passed}/{len(dn_tests)} | TX hashes: {tx_count}\n"
    )

    if tracker_status:
        msg += (
            f"\n*Run History:*\n"
            f"Total runs: {tracker_status.get('total_runs', 0)} | "
            f"Avg pass: {tracker_status.get('avg_pass_rate_pct', 0)}%\n"
        )

    if guard_summary and guard_summary.get("violations_count", 0) > 0:
        msg += f"\n*LoopGuard Violations:* {guard_summary['violations_count']}\n"
        for v in guard_summary.get("violations", [])[:3]:
            v_type = _tg_escape_markdown(str(v.get('type', '')))
            v_msg  = _tg_escape_markdown(str(v.get('message', ''))[:60])
            msg += f"  \\- {v_type}: {v_msg}\n"

    failed_tests = [r for r in results if r["status"] in ("FAILED", "ERROR", "ABORTED")]
    if failed_tests:
        msg += "\n*Failed/Error Tests:*\n"
        for r in failed_tests[:8]:
            safe_title = _tg_escape_markdown(r['title'])
            safe_cmt   = _tg_escape_markdown(r['comments'][:60])
            safe_id    = _tg_escape_markdown(r['test_id'])
            msg += f"  `{safe_id}` {safe_title}: {safe_cmt}\n"

    dn_ok = [r for r in dn_tests if r["status"] == "PASSED" and r.get("tx_hash", "")]
    if dn_ok:
        msg += "\n*Successful Trades:*\n"
        for r in dn_ok:
            safe_title = _tg_escape_markdown(r['title'])
            safe_id    = _tg_escape_markdown(r['test_id'])
            safe_tx    = _tg_escape_markdown(r['tx_hash'][:42])
            msg += f"  `{safe_id}` {safe_title}: `{safe_tx}...`\n"

    msg += "\n_Full report attached (Excel + Markdown)._"

    _tg_send_message(base_url, chat_id, msg)
    _tg_send_file(base_url, chat_id, excel_path, "Detailed QA Report (Excel)",
                  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    _tg_send_file(base_url, chat_id, md_path, "QA Summary (Markdown)", "text/markdown")
    print("[TELEGRAM] Report delivery complete.")


# ─── Excel ───────────────────────────────────────────────────────────────────

def _generate_excel(results, run_date, run_timestamp, guard_summary, tracker_status):
    wb = Workbook()
    ws = wb.active
    ws.title = "QA Test Results"

    _hdr_font   = Font(name="Calibri", bold=True, color="FFFFFF", size=11)
    _stat_font  = Font(name="Calibri", bold=True, color="FFFFFF", size=10)
    _title_font = Font(name="Calibri", bold=True, size=14, color="2C3E50")

    counts    = _count_statuses(results)
    passed    = counts["passed"]
    failed    = counts["failed"]
    errors    = counts["errors"]
    skipped   = counts["skipped"]
    aborted   = counts["aborted"]
    total     = counts["total"]
    pass_rate = counts["pass_rate"]

    # Title
    ws.merge_cells("A1:H1")
    ws["A1"].value     = f"Capx Super App — QA Test Report ({run_date})"
    ws["A1"].font      = _title_font
    ws["A1"].alignment = Alignment(horizontal="center")

    # Summary
    ws.merge_cells("A2:H2")
    ws["A2"].value = (
        f"Total: {total} | Passed: {passed} ({pass_rate:.1f}%) | Failed: {failed} | "
        f"Errors: {errors} | Skipped: {skipped} | Aborted: {aborted}"
    )
    ws["A2"].font      = Font(name="Calibri", size=11, italic=True)
    ws["A2"].alignment = Alignment(horizontal="center")

    # Tracker line
    if tracker_status:
        ws.merge_cells("A3:H3")
        ws["A3"].value = (
            f"Total Runs: {tracker_status.get('total_runs', 0)} | "
            f"Lifetime: {tracker_status.get('total_passes', 0)}P / "
            f"{tracker_status.get('total_failures', 0)}F | "
            f"Avg Pass Rate: {tracker_status.get('avg_pass_rate_pct', 0)}%"
        )
        ws["A3"].font      = Font(name="Calibri", size=10, italic=True, color="8E44AD")
        ws["A3"].alignment = Alignment(horizontal="center")

    # Headers
    start_row = 5
    headers   = ["Test ID", "Suite", "Title", "Status", "Duration (s)", "Comments", "TX Hash", "Timestamp"]
    for col, header in enumerate(headers, 1):
        cell           = ws.cell(row=start_row, column=col, value=header)
        cell.font      = _hdr_font
        cell.fill      = _FILL["header"]
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border    = _BORDER

    # Data rows
    for row_idx, r in enumerate(results, start_row + 1):
        ws.cell(row=row_idx, column=1, value=r["test_id"]).border = _BORDER
        ws.cell(row=row_idx, column=2, value=r["suite"]).border   = _BORDER
        ws.cell(row=row_idx, column=3, value=r["title"]).border   = _BORDER

        status_cell           = ws.cell(row=row_idx, column=4, value=r["status"])
        status_cell.font      = _stat_font
        status_cell.alignment = Alignment(horizontal="center")
        status_cell.border    = _BORDER
        status_cell.fill      = _FILL.get(r["status"], _FILL["SKIPPED"])

        ws.cell(row=row_idx, column=5, value=r["duration_sec"]).border = _BORDER
        ws.cell(row=row_idx, column=6, value=r["comments"]).border     = _BORDER
        ws.cell(row=row_idx, column=7, value=r.get("tx_hash", "")).border = _BORDER
        ws.cell(row=row_idx, column=8, value=r["timestamp"]).border    = _BORDER

    ws.column_dimensions["A"].width = 12
    ws.column_dimensions["B"].width = 22
    ws.column_dimensions["C"].width = 30
    ws.column_dimensions["D"].width = 12
    ws.column_dimensions["E"].width = 14
    ws.column_dimensions["F"].width = 60
    ws.column_dimensions["G"].width = 45
    ws.column_dimensions["H"].width = 22

    # Safeguards sheet
    if guard_summary:
        ws2           = wb.create_sheet("Safeguards")
        ws2["A1"].value = "Safeguard & Run Metrics"
        ws2["A1"].font  = Font(name="Calibri", bold=True, size=14, color="2C3E50")

        rows = [
            ("Run Duration (sec)",    guard_summary.get("run_duration_sec", "N/A")),
            ("Total Actions",         guard_summary.get("total_actions", "N/A")),
            ("Total Page Loads",      guard_summary.get("total_page_loads", "N/A")),
            ("Guard Violations",      guard_summary.get("violations_count", 0)),
            ("Defense Layers Active", guard_summary.get("defense_layers_active", 13)),
        ]
        if tracker_status:
            rows += [
                ("", ""),
                ("Total Historical Runs",  tracker_status.get("total_runs", 0)),
                ("Lifetime Passes",        tracker_status.get("total_passes", 0)),
                ("Lifetime Failures",      tracker_status.get("total_failures", 0)),
                ("Avg Pass Rate",          f"{tracker_status.get('avg_pass_rate_pct', 0)}%"),
                ("Last Run",               tracker_status.get("last_run", "never")),
            ]

        for i, (label, value) in enumerate(rows, 3):
            ws2.cell(row=i, column=1, value=label).font = Font(bold=True)
            ws2.cell(row=i, column=2, value=str(value))

        violations = guard_summary.get("violations", [])
        if violations:
            viol_start = len(rows) + 5
            ws2.cell(row=viol_start, column=1, value="Violations Log").font = Font(bold=True, size=12)
            for j, v in enumerate(violations[:20], viol_start + 1):
                ws2.cell(row=j, column=1, value=v.get("type", ""))
                ws2.cell(row=j, column=2, value=v.get("message", "")[:100])

        ws2.column_dimensions["A"].width = 28
        ws2.column_dimensions["B"].width = 35

    excel_path = str(REPORTS_DIR / f"capx_qa_report_{run_timestamp}.xlsx")
    wb.save(excel_path)
    print(f"[REPORT] Excel saved: {excel_path}")
    return excel_path


# ─── Markdown ────────────────────────────────────────────────────────────────

def _generate_markdown(results, run_date, run_timestamp, guard_summary, tracker_status):
    counts    = _count_statuses(results)
    passed    = counts["passed"]
    failed    = counts["failed"]
    errors    = counts["errors"]
    skipped   = counts["skipped"]
    aborted   = counts["aborted"]
    total     = counts["total"]
    pass_rate = counts["pass_rate"]

    lines = [
        "# Capx Super App — QA Test Report",
        f"**Date:** {run_date}",
        f"**Agent:** Capx QA Testing Agent v6",
        f"**Target:** https://app.capx.ai",
        "",
        "## Summary",
        "",
        "| Metric | Value |",
        "|--------|-------|",
        f"| Total Tests | {total} |",
        f"| Passed | {passed} |",
        f"| Failed | {failed} |",
        f"| Errors | {errors} |",
        f"| Skipped | {skipped} |",
        f"| Aborted / Blocked | {aborted} |",
        f"| Pass Rate | {pass_rate:.1f}% |",
        "",
    ]

    if guard_summary or tracker_status:
        lines.append("## Safeguard & Run Metrics")
        lines.append("")
        if guard_summary:
            lines += [
                "| Guard Metric | Value |",
                "|-------------|-------|",
                f"| Run Duration | {guard_summary.get('run_duration_sec', 'N/A')}s |",
                f"| Total Actions | {guard_summary.get('total_actions', 'N/A')} |",
                f"| Total Page Loads | {guard_summary.get('total_page_loads', 'N/A')} |",
                f"| Guard Violations | {guard_summary.get('violations_count', 0)} |",
                "",
            ]
        if tracker_status:
            lines += [
                "| Run History | Value |",
                "|------------|-------|",
                f"| Total Runs | {tracker_status.get('total_runs', 0)} |",
                f"| Lifetime Passes | {tracker_status.get('total_passes', 0)} |",
                f"| Lifetime Failures | {tracker_status.get('total_failures', 0)} |",
                f"| Avg Pass Rate | {tracker_status.get('avg_pass_rate_pct', 0)}% |",
                f"| Last Run | {tracker_status.get('last_run', 'never')} |",
                "",
            ]

    # Results by suite
    suites: dict = {}
    for r in results:
        suites.setdefault(r["suite"], []).append(r)

    for suite_name, suite_results in suites.items():
        lines.append(f"## {suite_name}")
        lines.append("")
        has_tx = any(r.get("tx_hash", "") for r in suite_results)
        if has_tx:
            lines += ["| Test ID | Title | Status | Duration | TX Hash | Comments |",
                      "|---------|-------|--------|----------|---------|----------|"]
        else:
            lines += ["| Test ID | Title | Status | Duration | Comments |",
                      "|---------|-------|--------|----------|----------|"]
        for r in suite_results:
            cmt = (r["comments"][:80] + "...") if len(r["comments"]) > 80 else r["comments"]
            tx  = r.get("tx_hash", "") or ""
            if has_tx:
                lines.append(
                    f"| {r['test_id']} | {r['title']} | {r['status']} | "
                    f"{r['duration_sec']}s | {tx[:30]}{'...' if len(tx) > 30 else ''} | {cmt} |"
                )
            else:
                lines.append(
                    f"| {r['test_id']} | {r['title']} | {r['status']} | "
                    f"{r['duration_sec']}s | {cmt} |"
                )
        lines.append("")

    # Failed details
    bad = [r for r in results if r["status"] in ("FAILED", "ERROR", "ABORTED", "BLOCKED")]
    if bad:
        lines.append("## Failed / Error Details")
        lines.append("")
        for r in bad:
            lines += [
                f"### {r['test_id']}: {r['title']}",
                f"- **Status:** {r['status']}",
                f"- **Comments:** {r['comments']}",
            ]
            if r.get("tx_hash"):
                lines.append(f"- **TX Hash:** {r['tx_hash']}")
            lines.append("")

    lines += [
        "## Suggestions",
        "",
        f"- Report generated by Capx QA Testing Agent v6.",
    ]
    if failed > 0 or errors > 0:
        lines.append(f"- {failed + errors} test(s) require attention.")
    if aborted > 0:
        lines.append(f"- {aborted} test(s) stopped by LoopGuard — check for stuck UI states.")
    if passed == total:
        lines.append("- All tests passed. Application functioning as expected.")
    lines.append("")

    md_path = str(REPORTS_DIR / f"capx_qa_summary_{run_timestamp}.md")
    with open(md_path, "w") as f:
        f.write("\n".join(lines))

    print(f"[REPORT] Markdown saved: {md_path}")
    return md_path


# ─── Telegram Helpers ────────────────────────────────────────────────────────

def _tg_escape_markdown(text: str) -> str:
    """Escape special characters for Telegram MarkdownV1 parse mode."""
    for ch in ("\\", "`", "*", "_", "[", "]", "(", ")"):
        text = text.replace(ch, f"\\{ch}")
    return text


def _tg_send_message(base_url: str, chat_id, text: str) -> None:
    try:
        r = requests.post(
            f"{base_url}/sendMessage",
            json={"chat_id": str(chat_id), "text": text, "parse_mode": "Markdown"},
            timeout=15,
        )
        if r.status_code == 200:
            print("[TELEGRAM] Summary message sent.")
        else:
            print(f"[TELEGRAM] Markdown message failed ({r.status_code}), retrying as plain text...")
            # Fallback: send as plain text without parse_mode
            r2 = requests.post(
                f"{base_url}/sendMessage",
                json={"chat_id": str(chat_id), "text": text},
                timeout=15,
            )
            if r2.status_code == 200:
                print("[TELEGRAM] Summary message sent (plain text fallback).")
            else:
                print(f"[TELEGRAM] Plain text fallback also failed: {r2.text[:200]}")
    except Exception as e:
        print(f"[TELEGRAM] Message error: {e}")


def _tg_send_file(base_url: str, chat_id, file_path: str, caption: str, mime: str) -> None:
    try:
        with open(file_path, "rb") as f:
            r = requests.post(
                f"{base_url}/sendDocument",
                data={"chat_id": str(chat_id), "caption": caption},
                files={"document": (os.path.basename(file_path), f, mime)},
                timeout=30,
            )
        if r.status_code == 200:
            print(f"[TELEGRAM] File sent: {os.path.basename(file_path)}")
        else:
            print(f"[TELEGRAM] File send failed: {r.text[:200]}")
    except Exception as e:
        print(f"[TELEGRAM] File error: {e}")
