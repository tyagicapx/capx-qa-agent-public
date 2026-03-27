"""
Loop Guard v2 — Hardened Anti-Loop Protection System
=====================================================
Capx QA Testing Agent — Defense-in-Depth Safeguard

Implements industry best practices from:
  - Cloudatler "The $50,000 Loop" (circuit breaker patterns)
  - Syntaxia "AI Agent Safety" (rollback & escalation)
  - Rocketfarm/OWASP 2026 (least privilege, observability)
  - Reddit r/AI_Agents (reasoning-level circuit breakers)

Defense Layers:
  1. GLOBAL TIMEOUT        — Hard kill after max execution time
  2. TEST TIMEOUT           — Per-test timeout with forced abort
  3. ACTION COUNTER         — Max actions per test and per run
  4. PAGE LOAD GUARD        — Max page navigations per test
  5. TX RETRY LIMIT         — Max transaction retries per asset
  6. DUPLICATE GUARD        — Detects repeated identical actions
  7. STATE TRACKER          — Detects stuck states (same URL + content hash)
  8. HEARTBEAT WATCHDOG     — Kills process if stalled
  9. TOOL CIRCUIT BREAKER   — Disables tools after repeated failures (NEW)
 10. ERROR RATE MONITOR     — Sliding window failure rate tracking (NEW)
 11. CONSECUTIVE FAIL BREAK — Stops run if too many tests fail in a row (NEW)
 12. ACTION COOLDOWN        — Prevents rapid-fire retries of same action (NEW)
 13. STRUCTURED AUDIT TRAIL — Full observability log for every action (NEW)
"""

import hashlib
import json
import os
import signal
import sys
import threading
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path


# ─── Configuration ───────────────────────────────────────────────────────────

SAFEGUARD_CONFIG = {
    # ── Global limits ──
    "max_run_duration_sec": 1800,       # 30 minutes hard cap for entire run
    "max_tests_per_run": 40,            # Max number of tests in a single run
    "max_total_actions": 500,           # Max total actions (clicks, navigations, etc.)

    # ── Per-test limits ──
    "max_test_duration_sec": 180,       # 3 minutes per individual test
    "max_actions_per_test": 50,         # Max actions within a single test
    "max_page_loads_per_test": 10,      # Max page navigations per test
    "max_tx_retries_per_asset": 2,      # Max transaction retry attempts per asset

    # ── Loop detection ──
    "max_identical_actions": 3,         # Max times the same action can repeat consecutively
    "stuck_state_threshold": 5,         # Number of checks with same state = stuck
    "heartbeat_interval_sec": 60,       # Watchdog check interval
    "heartbeat_stall_limit_sec": 300,   # Kill if no heartbeat for 5 minutes

    # ── Tool circuit breaker (NEW) ──
    "tool_failure_threshold": 3,        # Failures before tool is disabled
    "tool_failure_window_sec": 120,     # Time window for counting failures
    "tool_cooldown_sec": 300,           # How long a tripped tool stays disabled

    # ── Error rate monitor (NEW) ──
    "error_rate_window_size": 10,       # Sliding window of last N tests
    "error_rate_threshold": 0.6,        # If 60%+ of recent tests fail, halt run

    # ── Consecutive failure breaker (NEW) ──
    "max_consecutive_failures": 5,      # Stop run after 5 consecutive test failures

    # ── Action cooldown (NEW) ──
    "action_cooldown_sec": 1.0,         # Min seconds between identical actions
    "rapid_fire_threshold": 5,          # Flag if same action fires 5+ times in 10s
    "rapid_fire_window_sec": 10,        # Window for rapid-fire detection
}


# ─── Paths ──────────────────────────────────────────────────────────────────

SAFEGUARD_DIR = Path(__file__).parent
STATE_FILE = SAFEGUARD_DIR / "loop_guard_state.json"
LOG_FILE = SAFEGUARD_DIR / "loop_guard.log"
AUDIT_FILE = SAFEGUARD_DIR / "audit_trail.jsonl"


def _log(level, message):
    """Write to the loop guard log file."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    entry = f"[{timestamp}] [{level}] {message}"
    print(f"  [GUARD] {entry}")
    try:
        with open(LOG_FILE, "a") as f:
            f.write(entry + "\n")
    except Exception:
        pass


class LoopGuardViolation(Exception):
    """Raised when a safeguard limit is breached."""
    pass


class ToolCircuitOpen(Exception):
    """Raised when a tool's circuit breaker is open (tool temporarily disabled)."""
    pass


# ─── Tool Circuit Breaker ───────────────────────────────────────────────────

class ToolCircuitBreaker:
    """
    Per-tool circuit breaker following the industry pattern:
      CLOSED → OPEN after N failures in window → auto-resets after cooldown.

    When OPEN, tool calls immediately return an error without executing,
    preventing the agent from burning resources retrying a broken tool.
    """

    CLOSED = "CLOSED"
    OPEN = "OPEN"

    def __init__(self, failure_threshold=3, window_sec=120, cooldown_sec=300):
        self.failure_threshold = failure_threshold
        self.window_sec = window_sec
        self.cooldown_sec = cooldown_sec

        self.state = self.CLOSED
        self.failures = []          # List of failure timestamps
        self.opened_at = None       # When the circuit was opened
        self.total_trips = 0        # Total times this breaker has tripped

    def record_failure(self, tool_name):
        """Record a failure. Returns True if circuit just tripped to OPEN."""
        now = time.time()
        self.failures.append(now)

        # Prune old failures outside the window
        cutoff = now - self.window_sec
        self.failures = [t for t in self.failures if t > cutoff]

        if len(self.failures) >= self.failure_threshold and self.state == self.CLOSED:
            self.state = self.OPEN
            self.opened_at = now
            self.total_trips += 1
            _log("WARNING", f"CIRCUIT OPEN: Tool '{tool_name}' disabled after "
                 f"{len(self.failures)} failures in {self.window_sec}s. "
                 f"Cooldown: {self.cooldown_sec}s. Total trips: {self.total_trips}")
            return True
        return False

    def record_success(self):
        """Record a success. Resets failure count if circuit is closed."""
        if self.state == self.CLOSED:
            self.failures = []

    def is_open(self):
        """Check if circuit is open. Auto-resets after cooldown."""
        if self.state == self.OPEN:
            if time.time() - self.opened_at > self.cooldown_sec:
                self.state = self.CLOSED
                self.failures = []
                _log("INFO", f"Circuit breaker auto-reset after {self.cooldown_sec}s cooldown.")
                return False
            return True
        return False

    def get_status(self):
        return {
            "state": self.state,
            "recent_failures": len(self.failures),
            "total_trips": self.total_trips,
        }


# ─── Main LoopGuard ─────────────────────────────────────────────────────────

class LoopGuard:
    """
    Central anti-loop protection system (v2 — Hardened).

    Must be instantiated once per test run and passed to the test agent.
    Implements 13 defense layers following industry best practices.
    """

    def __init__(self, config=None):
        self.config = {**SAFEGUARD_CONFIG, **(config or {})}
        self.run_start_time = time.time()
        self.last_heartbeat = time.time()

        # ── Global counters ──
        self.total_actions = 0
        self.total_tests_run = 0
        self.total_page_loads = 0

        # ── Per-test state ──
        self.current_test_id = None
        self.current_test_start = None
        self.test_action_count = 0
        self.test_page_loads = 0

        # ── Loop detection ──
        self.action_history = []
        self.state_history = []
        self.tx_retry_counts = defaultdict(int)

        # ── Tool circuit breakers (NEW) ──
        self.tool_breakers = defaultdict(
            lambda: ToolCircuitBreaker(
                failure_threshold=self.config["tool_failure_threshold"],
                window_sec=self.config["tool_failure_window_sec"],
                cooldown_sec=self.config["tool_cooldown_sec"],
            )
        )

        # ── Error rate monitor (NEW) ──
        self.test_results_window = []  # List of booleans: True=pass, False=fail
        self.consecutive_failures = 0

        # ── Action cooldown (NEW) ──
        self.last_action_times = {}    # action_key → last execution timestamp
        self.rapid_fire_log = []       # (timestamp, action_key) for rapid-fire detection

        # ── Audit trail (NEW) ──
        self.audit_entries = []

        # ── Watchdog ──
        self._watchdog_thread = None
        self._watchdog_active = False
        self._process_killed = False

        # ── Violations ──
        self.violations = []

        _log("INFO", f"LoopGuard v2 initialized. Layers: 13. "
             f"max_run={self.config['max_run_duration_sec']}s, "
             f"max_actions={self.config['max_total_actions']}, "
             f"tool_breaker={self.config['tool_failure_threshold']}f/{self.config['tool_failure_window_sec']}s, "
             f"error_rate_threshold={self.config['error_rate_threshold']}, "
             f"max_consecutive_fail={self.config['max_consecutive_failures']}")

    # ═══════════════════════════════════════════════════════════════════════
    # LAYER 8: Watchdog Thread
    # ═══════════════════════════════════════════════════════════════════════

    def start_watchdog(self):
        """Start the background watchdog thread that monitors for stalls."""
        self._watchdog_active = True
        self._watchdog_thread = threading.Thread(target=self._watchdog_loop, daemon=True)
        self._watchdog_thread.start()
        _log("INFO", "Watchdog thread started.")

    def stop_watchdog(self):
        """Stop the watchdog thread."""
        self._watchdog_active = False
        _log("INFO", "Watchdog thread stopped.")

    def _watchdog_loop(self):
        """Background loop: checks for stalls and kills the process if needed."""
        while self._watchdog_active:
            time.sleep(self.config["heartbeat_interval_sec"])

            if self._process_killed:
                return

            # Global timeout check
            elapsed = time.time() - self.run_start_time
            if elapsed > self.config["max_run_duration_sec"]:
                _log("CRITICAL", f"WATCHDOG: Global timeout exceeded ({elapsed:.0f}s). KILLING.")
                self._kill_process("Watchdog: global timeout exceeded")
                return

            # Heartbeat stall check
            stall_time = time.time() - self.last_heartbeat
            if stall_time > self.config["heartbeat_stall_limit_sec"]:
                _log("CRITICAL", f"WATCHDOG: No heartbeat for {stall_time:.0f}s. KILLING.")
                self._kill_process("Watchdog: heartbeat stall detected")
                return

    def _kill_process(self, reason):
        """Force-kill the current process."""
        self._process_killed = True
        violation = {
            "type": "PROCESS_KILL",
            "reason": reason,
            "timestamp": datetime.now().isoformat(),
            "elapsed_sec": time.time() - self.run_start_time,
            "total_actions": self.total_actions,
            "current_test": self.current_test_id,
        }
        self.violations.append(violation)
        self._save_state()
        self._write_audit("PROCESS_KILL", reason)
        _log("CRITICAL", f"KILLING PROCESS: {reason}")
        os.kill(os.getpid(), signal.SIGTERM)

    # ═══════════════════════════════════════════════════════════════════════
    # Heartbeat
    # ═══════════════════════════════════════════════════════════════════════

    def heartbeat(self):
        """Call this regularly to signal the agent is alive and not stuck."""
        self.last_heartbeat = time.time()

    # ═══════════════════════════════════════════════════════════════════════
    # Test Lifecycle
    # ═══════════════════════════════════════════════════════════════════════

    def begin_test(self, test_id):
        """Called at the start of each test. Resets per-test counters."""
        self.heartbeat()

        # Check global test count
        if self.total_tests_run >= self.config["max_tests_per_run"]:
            msg = f"Max tests per run ({self.config['max_tests_per_run']}) exceeded."
            _log("ERROR", msg)
            raise LoopGuardViolation(msg)

        # LAYER 11: Check consecutive failure breaker
        if self.consecutive_failures >= self.config["max_consecutive_failures"]:
            msg = (f"CONSECUTIVE FAILURE BREAKER: {self.consecutive_failures} tests "
                   f"failed in a row (limit: {self.config['max_consecutive_failures']}). "
                   f"Halting run to prevent further resource waste.")
            self._record_violation("CONSECUTIVE_FAIL_BREAK", msg)
            raise LoopGuardViolation(msg)

        # LAYER 10: Check error rate
        if len(self.test_results_window) >= self.config["error_rate_window_size"]:
            fail_count = self.test_results_window.count(False)
            rate = fail_count / len(self.test_results_window)
            if rate >= self.config["error_rate_threshold"]:
                msg = (f"ERROR RATE BREAKER: {rate:.0%} failure rate in last "
                       f"{len(self.test_results_window)} tests "
                       f"(threshold: {self.config['error_rate_threshold']:.0%}). Halting run.")
                self._record_violation("ERROR_RATE_BREAK", msg)
                raise LoopGuardViolation(msg)

        self.current_test_id = test_id
        self.current_test_start = time.time()
        self.test_action_count = 0
        self.test_page_loads = 0
        self.action_history = []
        self.state_history = []
        self.total_tests_run += 1

        self._write_audit("TEST_START", f"Test {test_id} started (#{self.total_tests_run})")
        _log("INFO", f"Test {test_id} started (#{self.total_tests_run})")

    def end_test(self, test_id, passed=True):
        """Called at the end of each test. Records result for error rate tracking."""
        self.heartbeat()
        elapsed = time.time() - (self.current_test_start or time.time())

        # LAYER 10 & 11: Update error rate window and consecutive counter
        self.test_results_window.append(passed)
        if len(self.test_results_window) > self.config["error_rate_window_size"] * 2:
            self.test_results_window = self.test_results_window[-self.config["error_rate_window_size"]:]

        if passed:
            self.consecutive_failures = 0
        else:
            self.consecutive_failures += 1

        status = "PASS" if passed else "FAIL"
        self._write_audit("TEST_END", f"Test {test_id} {status}. "
                          f"Duration: {elapsed:.1f}s, Actions: {self.test_action_count}, "
                          f"Consecutive fails: {self.consecutive_failures}")
        _log("INFO", f"Test {test_id} {status}. Duration: {elapsed:.1f}s, "
             f"Actions: {self.test_action_count}, Consecutive fails: {self.consecutive_failures}")

        self.current_test_id = None
        self.current_test_start = None

    # ═══════════════════════════════════════════════════════════════════════
    # LAYERS 1-6: Action Guards
    # ═══════════════════════════════════════════════════════════════════════

    def check_action(self, action_type, action_detail=""):
        """
        Called before every significant action (click, navigate, fill, etc.).
        Raises LoopGuardViolation if any limit is breached.
        """
        self.heartbeat()
        self.total_actions += 1
        self.test_action_count += 1

        action_key = f"{action_type}:{action_detail}"

        # LAYER 12: Action cooldown — prevent rapid-fire retries
        now = time.time()
        if action_key in self.last_action_times:
            elapsed_since_last = now - self.last_action_times[action_key]
            if elapsed_since_last < self.config["action_cooldown_sec"]:
                _log("DEBUG", f"Action cooldown: {action_key} fired {elapsed_since_last:.2f}s ago, "
                     f"min interval: {self.config['action_cooldown_sec']}s")

        # Rapid-fire detection
        self.rapid_fire_log.append((now, action_key))
        cutoff = now - self.config["rapid_fire_window_sec"]
        self.rapid_fire_log = [(t, k) for t, k in self.rapid_fire_log if t > cutoff]
        same_action_count = sum(1 for _, k in self.rapid_fire_log if k == action_key)
        if same_action_count >= self.config["rapid_fire_threshold"]:
            msg = (f"RAPID FIRE: Action '{action_key}' fired {same_action_count} times "
                   f"in {self.config['rapid_fire_window_sec']}s (limit: {self.config['rapid_fire_threshold']})")
            self._record_violation("RAPID_FIRE", msg)
            raise LoopGuardViolation(msg)

        self.last_action_times[action_key] = now

        # LAYER 3: Global action limit
        if self.total_actions > self.config["max_total_actions"]:
            msg = f"Global action limit ({self.config['max_total_actions']}) exceeded."
            self._record_violation("ACTION_LIMIT", msg)
            raise LoopGuardViolation(msg)

        # LAYER 3: Per-test action limit
        if self.test_action_count > self.config["max_actions_per_test"]:
            msg = f"Test {self.current_test_id}: action limit ({self.config['max_actions_per_test']}) exceeded."
            self._record_violation("TEST_ACTION_LIMIT", msg)
            raise LoopGuardViolation(msg)

        # LAYER 2: Per-test time limit
        if self.current_test_start:
            test_elapsed = time.time() - self.current_test_start
            if test_elapsed > self.config["max_test_duration_sec"]:
                msg = (f"Test {self.current_test_id}: time limit "
                       f"({self.config['max_test_duration_sec']}s) exceeded ({test_elapsed:.0f}s).")
                self._record_violation("TEST_TIMEOUT", msg)
                raise LoopGuardViolation(msg)

        # LAYER 1: Global run time limit
        run_elapsed = time.time() - self.run_start_time
        if run_elapsed > self.config["max_run_duration_sec"]:
            msg = (f"Global run time ({self.config['max_run_duration_sec']}s) "
                   f"exceeded ({run_elapsed:.0f}s).")
            self._record_violation("GLOBAL_TIMEOUT", msg)
            raise LoopGuardViolation(msg)

        # LAYER 6: Duplicate action detection
        self.action_history.append(action_key)
        if len(self.action_history) > 20:
            self.action_history = self.action_history[-20:]

        consecutive_same = 0
        for prev in reversed(self.action_history[:-1]):
            if prev == action_key:
                consecutive_same += 1
            else:
                break

        if consecutive_same >= self.config["max_identical_actions"]:
            msg = (f"Test {self.current_test_id}: identical action repeated "
                   f"{consecutive_same + 1} times: {action_key}")
            self._record_violation("DUPLICATE_ACTION", msg)
            raise LoopGuardViolation(msg)

        # LAYER 13: Audit trail
        self._write_audit("ACTION", f"{action_type}: {action_detail}")

    # ═══════════════════════════════════════════════════════════════════════
    # LAYER 4: Page Load Guard
    # ═══════════════════════════════════════════════════════════════════════

    def check_page_load(self, url):
        """Called before every page navigation."""
        self.total_page_loads += 1
        self.test_page_loads += 1

        if self.test_page_loads > self.config["max_page_loads_per_test"]:
            msg = (f"Test {self.current_test_id}: page load limit "
                   f"({self.config['max_page_loads_per_test']}) exceeded.")
            self._record_violation("PAGE_LOAD_LIMIT", msg)
            raise LoopGuardViolation(msg)

        self.check_action("navigate", url)

    # ═══════════════════════════════════════════════════════════════════════
    # LAYER 5: Transaction Retry Limit
    # ═══════════════════════════════════════════════════════════════════════

    def check_tx_retry(self, asset_symbol):
        """Called before retrying a transaction for a specific asset."""
        self.tx_retry_counts[asset_symbol] += 1
        if self.tx_retry_counts[asset_symbol] > self.config["max_tx_retries_per_asset"]:
            msg = f"TX retry limit ({self.config['max_tx_retries_per_asset']}) exceeded for {asset_symbol}."
            self._record_violation("TX_RETRY_LIMIT", msg)
            raise LoopGuardViolation(msg)

    # ═══════════════════════════════════════════════════════════════════════
    # LAYER 7: Stuck State Detection
    # ═══════════════════════════════════════════════════════════════════════

    def check_state(self, url, content_snippet):
        """
        Called periodically to detect stuck states.
        If the page URL and content hash haven't changed for N checks, it's stuck.
        """
        self.heartbeat()
        state_hash = hashlib.md5(f"{url}:{content_snippet[:500]}".encode()).hexdigest()
        self.state_history.append(state_hash)

        if len(self.state_history) > self.config["stuck_state_threshold"]:
            self.state_history = self.state_history[-self.config["stuck_state_threshold"]:]

        if (len(self.state_history) >= self.config["stuck_state_threshold"] and
                len(set(self.state_history)) == 1):
            msg = (f"Test {self.current_test_id}: stuck state detected "
                   f"({self.config['stuck_state_threshold']} identical states).")
            self._record_violation("STUCK_STATE", msg)
            raise LoopGuardViolation(msg)

    # ═══════════════════════════════════════════════════════════════════════
    # LAYER 9: Tool Circuit Breaker
    # ═══════════════════════════════════════════════════════════════════════

    def check_tool(self, tool_name):
        """
        Check if a tool's circuit breaker is open before using it.
        Raises ToolCircuitOpen if the tool is temporarily disabled.
        """
        breaker = self.tool_breakers[tool_name]
        if breaker.is_open():
            msg = (f"Tool '{tool_name}' is temporarily disabled "
                   f"(circuit breaker OPEN, {breaker.total_trips} trips). "
                   f"Cooldown: {self.config['tool_cooldown_sec']}s.")
            _log("WARNING", msg)
            self._write_audit("TOOL_CIRCUIT_OPEN", msg)
            raise ToolCircuitOpen(msg)

    def record_tool_failure(self, tool_name, error=""):
        """Record a tool failure. May trip the circuit breaker."""
        breaker = self.tool_breakers[tool_name]
        tripped = breaker.record_failure(tool_name)
        self._write_audit("TOOL_FAILURE", f"{tool_name}: {error}")
        if tripped:
            self._record_violation("TOOL_CIRCUIT_TRIP", f"Tool '{tool_name}' circuit breaker tripped.")

    def record_tool_success(self, tool_name):
        """Record a tool success. Resets failure count."""
        self.tool_breakers[tool_name].record_success()

    # ═══════════════════════════════════════════════════════════════════════
    # LAYER 13: Structured Audit Trail
    # ═══════════════════════════════════════════════════════════════════════

    def _write_audit(self, event_type, detail):
        """Write a structured audit entry to the JSONL audit trail."""
        entry = {
            "ts": datetime.now().isoformat(),
            "event": event_type,
            "detail": detail,
            "test": self.current_test_id,
            "action_num": self.total_actions,
            "elapsed_sec": round(time.time() - self.run_start_time, 1),
        }
        self.audit_entries.append(entry)
        try:
            SAFEGUARD_DIR.mkdir(parents=True, exist_ok=True)
            with open(AUDIT_FILE, "a") as f:
                f.write(json.dumps(entry) + "\n")
        except Exception:
            pass

    # ═══════════════════════════════════════════════════════════════════════
    # Violation Recording & State Persistence
    # ═══════════════════════════════════════════════════════════════════════

    def _record_violation(self, violation_type, message):
        """Record a violation for reporting."""
        violation = {
            "type": violation_type,
            "message": message,
            "timestamp": datetime.now().isoformat(),
            "test_id": self.current_test_id,
            "total_actions": self.total_actions,
            "elapsed_sec": round(time.time() - self.run_start_time, 1),
        }
        self.violations.append(violation)
        _log("WARNING", f"VIOLATION [{violation_type}]: {message}")
        self._write_audit("VIOLATION", f"[{violation_type}] {message}")
        self._save_state()

    def _save_state(self):
        """Save current guard state to disk for post-mortem analysis."""
        state = {
            "last_updated": datetime.now().isoformat(),
            "run_start": datetime.fromtimestamp(self.run_start_time).isoformat(),
            "elapsed_sec": round(time.time() - self.run_start_time, 1),
            "total_actions": self.total_actions,
            "total_tests_run": self.total_tests_run,
            "total_page_loads": self.total_page_loads,
            "consecutive_failures": self.consecutive_failures,
            "error_rate_window": self.test_results_window[-self.config["error_rate_window_size"]:],
            "violations": self.violations,
            "tx_retry_counts": dict(self.tx_retry_counts),
            "tool_breakers": {k: v.get_status() for k, v in self.tool_breakers.items()},
            "current_test": self.current_test_id,
            "process_killed": self._process_killed,
        }
        try:
            SAFEGUARD_DIR.mkdir(parents=True, exist_ok=True)
            with open(STATE_FILE, "w") as f:
                json.dump(state, f, indent=2)
        except Exception:
            pass

    # ═══════════════════════════════════════════════════════════════════════
    # Summary & Reporting
    # ═══════════════════════════════════════════════════════════════════════

    def get_summary(self):
        """Return a summary dict for inclusion in the test report."""
        # Calculate current error rate
        if self.test_results_window:
            recent = self.test_results_window[-self.config["error_rate_window_size"]:]
            error_rate = recent.count(False) / len(recent) if recent else 0
        else:
            error_rate = 0

        # Tool breaker statuses
        tool_statuses = {}
        for name, breaker in self.tool_breakers.items():
            status = breaker.get_status()
            if status["total_trips"] > 0 or status["recent_failures"] > 0:
                tool_statuses[name] = status

        return {
            "run_duration_sec": round(time.time() - self.run_start_time, 1),
            "total_actions": self.total_actions,
            "total_tests_run": self.total_tests_run,
            "total_page_loads": self.total_page_loads,
            "consecutive_failures": self.consecutive_failures,
            "error_rate": round(error_rate, 3),
            "violations_count": len(self.violations),
            "violations": self.violations,
            "tool_circuit_breakers": tool_statuses,
            "process_killed": self._process_killed,
            "defense_layers_active": 13,
            "audit_entries_count": len(self.audit_entries),
        }
