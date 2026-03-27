# Capx QA Testing Agent — Complete Explainer

**Version:** v6 (Claude Code)
**Date:** March 27, 2026

---

## What Is This?

The Capx QA Testing Agent is a bot that automatically tests the Capx Super App (app.capx.ai) by acting like a real user. It opens a browser, logs in with a crypto wallet, clicks through every page, and even executes real trades on the blockchain — then sends you a full report on Telegram.

It runs on its own, twice a week, with zero human intervention.

---

## What Did We Build (And What Changed From the Manus Version)?

We took the original Manus-hosted agent and rebuilt it to run anywhere — your Mac, a Linux server, or any VPS. Here's what changed:

### Bugs We Fixed

| Problem | What Was Happening | How We Fixed It |
|---------|--------------------|-----------------|
| **Dual LoopGuard bug** | `run_agent.py` created a LoopGuard and tried to pass it to the test agent, but the agent ignored it and created its own. Two guards ran independently — the one tracking the overall run was useless. | `CapxTestAgent.__init__` now accepts a `loop_guard` parameter. Both the runner and the agent share the same guard instance. |
| **Hardcoded paths** | Every file had `/home/ubuntu/capx-agent` baked in. Wouldn't work on any other machine. | Every file now uses `Path(__file__).parent` — it figures out where it lives at runtime. Works on Mac, Linux, anywhere. |
| **Secrets in `.gitignore` gap** | The old `.gitignore` didn't exclude `.credentials/` or `config.json`. Live private keys and Telegram tokens were committed to the repo. | Both are now gitignored. Templates (`.env.example`, `config.example.json`) are provided instead. |

### What We Replaced

| Old (Manus) | New | Why |
|-------------|-----|-----|
| `CreditTracker` | `RunTracker` | CreditTracker monitored Manus compute credits (14K/month budget). Completely irrelevant now. RunTracker just tracks run history — when you ran, how many tests passed, how many trades went through. Simple and useful. |
| `setup_wallet.py` | `setup_agent.py` | Old script just generated a wallet silently. New one is an interactive wizard — generates wallet, asks for your Telegram bot token, writes `config.json`, and tells you exactly what to do next. |
| `injected_provider.js` (CDN) | Kept `dist/injected_provider_bundled.js` | The old unbundled JS tried to load ethers.js from a CDN at runtime, which Capx's Content Security Policy blocked. The bundled version (already in the repo) has ethers.js compiled directly into it. We just kept what worked. |

### New Capabilities We Added

| Feature | What It Does |
|---------|-------------|
| **ERC-20 approve+swap handling** | When you sell a token, some tokens need a two-step process: first an "Approve" transaction, then the actual swap. The old agent didn't handle this. The new one detects the approval step and signs both transactions automatically. |
| **Balance tracking** | Every delta-neutral trade cycle now records your CAPX balance before and after, and reports the exact delta (Δ). So you can see if the buy+sell left you at roughly the same balance. |
| **Screenshots on success** | Old agent only took screenshots when a test failed. Now it also screenshots every successful delta-neutral trade — so you have visual proof of each trade completing. |
| **Cross-platform** | `start_agent.sh` detects if you're on Mac (skips Xvfb) or Linux (starts virtual display). Just works on both. |
| **`.env` file support** | You can set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in a `.env` file instead of (or in addition to) `config.json`. |
| **`--status` flag** | Run `python3 run_agent.py --status` to see your full run history without actually running the agent. |

---

## How Does It Actually Work?

### The Big Picture

```
You run setup_agent.py once
        ↓
It generates a crypto wallet + config
        ↓
You fund that wallet with CAPX tokens
        ↓
You run the agent (manually or via cron)
        ↓
Agent opens a headless browser
        ↓
Injects a fake "MetaMask" into the browser
        ↓
Logs into app.capx.ai using that wallet
        ↓
Runs 34 tests (clicking, navigating, trading)
        ↓
Generates Excel + Markdown reports
        ↓
Sends everything to your Telegram group
```

### Step-by-Step: What Happens During a Run

1. **`start_agent.sh`** (or `run_agent.py`) kicks things off.

2. **Schedule check** — Is it Wednesday or Saturday? If not, it exits (unless you used `--force`).

3. **LoopGuard starts** — The 13-layer safety system begins monitoring. A background watchdog thread starts checking every 60 seconds that the agent hasn't frozen.

4. **Wallet decryption** — The agent reads `.credentials/wallet.enc`, decrypts it using the encryption key + salt with PBKDF2 (480,000 iterations), and loads the wallet address and private key into memory.

5. **Browser launch** — Playwright opens a headless Chromium browser. Before any page loads, it injects the bundled JavaScript provider (`dist/injected_provider_bundled.js`) with the live wallet credentials substituted in.

6. **The injected provider** sits at `window.ethereum` and pretends to be MetaMask. When the Capx app (which uses RainbowKit) looks for wallets, it finds our fake MetaMask immediately. Every blockchain request — login signatures, transaction signing, chain switching — is handled silently in the background. No popups, no human clicks.

7. **Tests run sequentially**: AUTH → NAV → Trading UI → Delta-Neutral → Store → Launchpad → Wallet. Before every single click, fill, or navigation, the LoopGuard checks all 13 safety layers.

8. **For each delta-neutral trade** (7 assets):
   - Check CAPX balance
   - Click Buy tab → 25% button → BUY button → Confirm
   - Wait for TX hash in browser console
   - Click Sell tab → 100% button → SELL button → Confirm
   - Handle approve TX if needed
   - Check CAPX balance again
   - Record the delta

9. **Report generation** — `report_generator.py` creates a color-coded Excel spreadsheet (green = passed, red = failed, orange = error) and a Markdown summary.

10. **Telegram delivery** — Sends a summary message + both files to your Telegram group.

11. **RunTracker records** the run stats to `safeguards/run_history.json`.

12. **Cleanup** — Browser closes, watchdog stops, process exits.

---

## The 34 Test Cases

### Suite 1: Authentication (2 tests)
| ID | What It Tests |
|----|---------------|
| AUTH-01 | Can the wallet connect and log in? |
| AUTH-02 | Is the browser connected to Capx Mainnet (Chain ID 757)? |

### Suite 2: Navigation (6 tests)
| ID | What It Tests |
|----|---------------|
| NAV-01 | Does the Trade page load with token listings? |
| NAV-02 | Does the Store page load? |
| NAV-03 | Does the Governance page load? |
| NAV-04 | Does the Launchpad page load? |
| NAV-05 | Does the Profile page load? |
| NAV-06 | Does the Wallet page load? |

### Suite 3: Trading UI (10 tests)
| ID | What It Tests |
|----|---------------|
| TRD-01 | Can you click a token to open its trade page? |
| TRD-02 | Does the TradingView chart load? |
| TRD-03 | Is the Buy panel visible with CAPX input? |
| TRD-04 | Is the Sell panel visible with token input? |
| TRD-05 | Do the 25%, 50%, 75%, 100% buttons work? |
| TRD-06 | Can you type a CAPX amount and get a quote? |
| TRD-07 | Can you execute a real BUY of KIRRIN? |
| TRD-08 | Can you execute a real SELL of KIRRIN (delta-neutral reset)? |
| TRD-09 | Does the Activity feed show trade records? |
| TRD-10 | Is transaction history visible on the Profile page? |

### Suite 4: Delta-Neutral Trading (7 tests)
| ID | What It Tests |
|----|---------------|
| AST-01 through AST-07 | Full buy+sell cycle for each of the 7 assets: KIRRIN, BITE, REPLY, FIZZY, ZERO, KITCHY, CANDY |

### Suite 5: Store (4 tests)
| ID | What It Tests |
|----|---------------|
| STR-01 | Does searching for "Kirrin" return results? |
| STR-02 | Can you open an agent's detail page? |
| STR-03 | Can you click the upvote button? |
| STR-04 | Does the "Trade" button on a store page navigate to the trade page? |

### Suite 6: Launchpad (2 tests)
| ID | What It Tests |
|----|---------------|
| LCH-01 | Does the Launchpad show presale listings? |
| LCH-02 | Is the Allocations tab accessible? |

### Suite 7: Wallet (3 tests)
| ID | What It Tests |
|----|---------------|
| WLT-01 | Does the wallet page show your CAPX balance (UI + on-chain verification)? |
| WLT-02 | Is the token list displayed? |
| WLT-03 | Does the Send Token UI load with recipient/amount fields? |

---

## The Delta-Neutral Strategy (Why the Agent Doesn't Lose Money)

The agent needs to test real trades — but you don't want it draining your wallet. So it uses a **delta-neutral** approach:

```
For each of the 7 tokens:
  1. BUY using 25% of your CAPX balance
  2. Immediately SELL 100% of those tokens back

Net result: You end up with roughly the same CAPX you started with.
```

There's a small cost from trading fees and slippage, but it's minimal. The agent reports the exact balance change (Δ) so you can monitor it.

---

## Safety: The 13-Layer LoopGuard System

Autonomous agents can go haywire — clicking the same button forever, getting stuck on a loading page, running for hours. LoopGuard prevents all of this:

| # | Layer | What It Does | Limit |
|---|-------|-------------|-------|
| 1 | **Global Timeout** | Kills the entire run after too long | 30 minutes |
| 2 | **Test Timeout** | Kills any single test that takes too long | 3 minutes |
| 3 | **Action Counter** | Limits clicks, fills, navigations | 50/test, 500/run |
| 4 | **Page Load Guard** | Limits page navigations per test | 10/test |
| 5 | **TX Retry Limit** | Limits transaction retries per token | 2/asset |
| 6 | **Duplicate Guard** | Detects clicking the same button repeatedly | 3 consecutive |
| 7 | **Stuck State** | Hashes the URL + page content; if nothing changes for 5 checks, it's stuck | 5 checks |
| 8 | **Heartbeat Watchdog** | Background thread that kills the process if the main thread stops responding | 5 min stall |
| 9 | **Tool Circuit Breaker** | Disables a specific interaction (e.g., "click Buy") if it fails 3 times in a row | 3 failures → 5 min cooldown |
| 10 | **Error Rate Monitor** | If 60%+ of the last 10 tests fail, something is fundamentally broken — halt | 60% threshold |
| 11 | **Consecutive Failure Breaker** | If 5 tests fail in a row, stop wasting time | 5 in a row |
| 12 | **Action Cooldown** | Prevents rapid-fire clicking (same action 5+ times in 10 seconds) | 5 in 10s |
| 13 | **Audit Trail** | Every single action is logged to a JSONL file for post-mortem analysis | Always on |

On top of all this, `run_agent.py` sets a **40-minute SIGALRM hard kill** — an outer safety net above LoopGuard's 30-minute limit.

---

## Security

### Wallet Encryption
Your private key and seed phrase are never stored in plain text. They're encrypted using:
- **PBKDF2-HMAC-SHA256** with **480,000 iterations** (key derivation)
- **Fernet** symmetric encryption (AES-128-CBC)
- Stored as 3 files: `wallet.enc` (encrypted data), `salt.bin` (random salt), `encryption_key.txt` (password)

All 3 files are in `.credentials/` which is **gitignored**.

### No Keys in Source Code
The bundled JavaScript provider uses placeholder tokens (`__WALLET_ADDRESS__` and `__PRIVATE_KEY__`). These are replaced with real values **only at runtime, in memory**. If you read the JS file on disk, you'll see the placeholders, not actual keys.

### Config Security
`config.json` (with your Telegram bot token) is also **gitignored**. A template (`config.example.json`) is committed instead.

### Network Isolation
The injected provider only responds to Capx Mainnet (Chain ID 757). If any script tries to switch to a different chain, the provider rejects it.

---

## File Structure

```
capx-qa-agent/
│
├── Core Agent
│   ├── capx_test_agent.py        ← The main brain: 34 tests, trade execution, browser control
│   ├── run_agent.py              ← Entry point: schedule check, LoopGuard setup, report trigger
│   ├── report_generator.py       ← Builds Excel + Markdown reports, sends to Telegram
│   └── wallet_utils.py           ← Decrypts your wallet credentials at runtime
│
├── Setup
│   ├── setup_agent.py            ← Run once: generates wallet, creates config
│   ├── .env.example              ← Template for environment variables
│   └── config.example.json       ← Template for config.json
│
├── Launcher
│   └── start_agent.sh            ← Shell script: Mac-compatible, handles Xvfb on Linux
│
├── Wallet Provider (JavaScript)
│   ├── src/provider_source.js    ← Source code for the injected EIP-1193 provider
│   └── dist/injected_provider_bundled.js  ← Compiled version with ethers.js baked in (490KB)
│
├── Safeguards
│   ├── safeguards/loop_guard.py  ← LoopGuard v2: 13 layers of anti-loop protection
│   ├── safeguards/run_tracker.py ← Run history tracker (replaces Manus CreditTracker)
│   └── safeguards/__init__.py    ← Package exports
│
├── Data
│   ├── assets_registry.json      ← The 7 tradeable tokens with UUIDs
│   └── capx_test_cases_updated.md ← Detailed test case documentation
│
├── Generated at Runtime (gitignored)
│   ├── .credentials/             ← Encrypted wallet files
│   ├── config.json               ← Live config with Telegram token
│   ├── logs/                     ← Run logs
│   ├── screenshots/              ← Test screenshots
│   ├── reports/                  ← Excel + Markdown reports
│   └── safeguards/*.jsonl, *.json ← Audit trail, guard state, run history
│
└── old-manus-agent/              ← Archived Manus-era files (for reference only)
```

---

## How to Set Up and Run

### First Time (One-Time Setup)

```bash
# 1. Install Python dependencies
pip install playwright web3 openpyxl requests cryptography

# 2. Install the browser
playwright install chromium

# 3. Run the setup wizard
python3 setup_agent.py
# → Generates a new wallet
# → Asks for your Telegram bot token and chat ID
# → Creates .credentials/ and config.json
# → Prints your wallet address

# 4. Fund the wallet
# Send CAPX tokens to the printed address
# Network: Capx Mainnet (Chain ID 757)
# Check on: https://capxscan.com
```

### Running the Agent

```bash
# Manual run (ignores schedule)
python3 run_agent.py --force

# Check run history
python3 run_agent.py --status

# Via the cross-platform launcher
./start_agent.sh --force
```

### Scheduling (Automated Runs)

```bash
crontab -e
# Add this line for Wed + Sat at 10 AM:
0 10 * * 3,6 cd /path/to/capx-qa-agent && ./start_agent.sh >> logs/cron.log 2>&1
```

---

## What You Get After Each Run

1. **Terminal output** — Live progress of all 34 tests
2. **Excel report** — Color-coded spreadsheet with every test result, duration, TX hashes, and safeguard metrics
3. **Markdown report** — Text summary grouped by suite
4. **Telegram message** — Summary + both files delivered to your QA group
5. **Screenshots** — Saved locally for every failed test and every successful delta-neutral trade
6. **Run history** — Cumulative stats in `safeguards/run_history.json`
7. **Audit trail** — Every click, navigation, and guard violation in `safeguards/audit_trail.jsonl`

---

*Built for the CAPX team. Powered by Playwright, ethers.js, and Claude Code.*
