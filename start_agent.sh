#!/bin/bash
# Capx QA Agent Launcher (v6 — Cross-platform)
# Runs on Mac (local) and Linux (VPS/server).
# Usage: ./start_agent.sh [--force|--status]

set -euo pipefail

AGENT_DIR="$(cd "$(dirname "$0")" && pwd)"
LOG_DIR="$AGENT_DIR/logs"
mkdir -p "$LOG_DIR"

DATE=$(date +%Y%m%d_%H%M%S)
LOG_FILE="$LOG_DIR/run_${DATE}.log"

echo "[$(date)] Starting Capx QA Agent v6..." | tee -a "$LOG_FILE"

# ── Virtual display (Linux only) ────────────────────────────────────────────
if [[ "$(uname)" != "Darwin" ]]; then
    if ! pgrep -x Xvfb > /dev/null 2>&1; then
        echo "[$(date)] Starting Xvfb virtual display..." | tee -a "$LOG_FILE"
        Xvfb :99 -screen 0 1920x1080x24 &
        sleep 2
    fi
    export DISPLAY=:99
    echo "[$(date)] Display: $DISPLAY" | tee -a "$LOG_FILE"
else
    echo "[$(date)] macOS detected — skipping Xvfb." | tee -a "$LOG_FILE"
fi

# ── Activate venv if present ────────────────────────────────────────────────
if [[ -f "$AGENT_DIR/venv/bin/activate" ]]; then
    source "$AGENT_DIR/venv/bin/activate"
    echo "[$(date)] Python venv activated." | tee -a "$LOG_FILE"
fi

# ── Run ─────────────────────────────────────────────────────────────────────
cd "$AGENT_DIR"
python3 run_agent.py "$@" 2>&1 | tee -a "$LOG_FILE"

EXIT_CODE=${PIPESTATUS[0]}
echo "[$(date)] Agent finished with exit code: $EXIT_CODE" | tee -a "$LOG_FILE"
exit $EXIT_CODE
