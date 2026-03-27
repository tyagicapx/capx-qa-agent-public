# Capx QA Testing Agent

Autonomous, AI-driven end-to-end testing agent for the [Capx Super App](https://app.capx.ai).

Executes **34 automated test cases** across 7 suites, performs real **on-chain trades** using a delta-neutral strategy, and delivers detailed Excel + Markdown reports to a Telegram group.

---

## How It Works

The agent uses **Playwright** (headless Chromium) with a custom **injected EIP-1193 wallet provider**. Instead of relying on the MetaMask browser extension, it injects a bundled JavaScript file that emulates MetaMask — intercepting all `eth_sendTransaction`, `personal_sign`, and `eth_signTypedData` calls and auto-signing them with the agent's private key. This completely bypasses the MetaMask popup and allows fully autonomous operation.

The provider is bundled with `ethers.js` via `esbuild`, bypassing Capx's strict Content Security Policy that blocks CDN-loaded scripts.

---

## Quick Start

### 1. Clone and install dependencies

```bash
git clone https://github.com/tyagicapx/capx-qa-agent-public.git
cd capx-qa-agent-public

pip install playwright web3 openpyxl requests cryptography
playwright install chromium
```

### 2. Generate wallet + config (one time)

```bash
python3 setup_agent.py
```

This generates a fresh Ethereum wallet, encrypts credentials into `.credentials/`, and writes `config.json` with your Telegram settings.

### 3. Fund the wallet

Send CAPX tokens to the wallet address printed by `setup_agent.py`. The agent needs CAPX to execute delta-neutral trades.

- Network: **Capx Mainnet** (Chain ID: 757)
- Explorer: https://capxscan.com

### 4. Run the agent

```bash
# macOS / local
python3 run_agent.py --force

# Linux VPS (uses Xvfb virtual display)
chmod +x start_agent.sh
./start_agent.sh --force
```

### 5. Schedule runs (Wed + Sat)

```bash
crontab -e
# Add:
0 10 * * 3,6 cd /path/to/capx-qa-agent && ./start_agent.sh >> logs/cron.log 2>&1
```

---

## Test Suites

| Suite | Tests | What It Validates |
|-------|-------|-------------------|
| **AUTH** | 2 | Wallet connection, login, Chain ID 757 |
| **NAV** | 6 | Trade, Store, Governance, Launchpad, Profile, Wallet pages |
| **Trading** | 10 | Chart, Buy/Sell panels, percentage buttons, quote estimation, real BUY+SELL |
| **Delta-Neutral** | 7 | Full buy+sell cycle for all 7 assets (KIRRIN, BITE, REPLY, FIZZY, ZERO, KITCHY, CANDY) |
| **Store** | 4 | Search, agent detail, upvote, Store→Trade navigation |
| **Launchpad** | 2 | Presale listings, allocation tab |
| **Wallet** | 3 | Balance display, token list, Send UI |

**Total: 34 test cases**

---

## Delta-Neutral Trading Strategy

To test the trading engine without market risk or fund depletion, each asset cycle:

1. **BUY 25%** of available CAPX balance
2. Wait for transaction confirmation
3. **SELL 100%** of the purchased tokens back to CAPX
4. Record CAPX balance before and after, verify Δ ≈ 0

The agent handles **two-step approve+swap** patterns automatically — if a token requires an ERC-20 approval before the swap, the agent detects it and signs both transactions.

---

## Safeguards

### LoopGuard v2 (13 layers)

Prevents infinite loops and runaway execution:

| Layer | Protection |
|-------|-----------|
| 1 | Global 30-min run timeout |
| 2 | Per-test 3-min timeout |
| 3 | Action counter (50/test, 500/run) |
| 4 | Page load limit (10/test) |
| 5 | TX retry limit (2/asset) |
| 6 | Duplicate action detection |
| 7 | Stuck-state detection (DOM hashing) |
| 8 | Heartbeat watchdog thread |
| 9 | Per-tool circuit breaker |
| 10 | Error rate monitor (60% failure → halt) |
| 11 | Consecutive failure breaker (5 in a row → halt) |
| 12 | Action cooldown (rapid-fire prevention) |
| 13 | Structured JSONL audit trail |

### RunTracker

Persists run history to `safeguards/run_history.json`. Check it anytime:

```bash
python3 -m safeguards.run_tracker --status
python3 -m safeguards.run_tracker --history 20
```

---

## File Structure

```
capx-qa-agent/
├── capx_test_agent.py          # Core agent — 34 test cases
├── run_agent.py                # Entry point — schedule + safeguards
├── report_generator.py         # Excel + Markdown + Telegram delivery
├── wallet_utils.py             # Wallet credential decryption
├── setup_agent.py              # One-time wallet + config setup
├── start_agent.sh              # Cross-platform launcher (Mac + Linux)
├── config.example.json         # Config template (copy → config.json)
├── .env.example                # Env template (copy → .env)
├── assets_registry.json        # 7 tradeable token UUIDs
├── package.json                # Node deps (ethers, esbuild)
├── src/provider_source.js      # EIP-1193 provider source
├── dist/
│   └── injected_provider_bundled.js   # Bundled ethers.js + provider (490KB)
└── safeguards/
    ├── loop_guard.py           # LoopGuard v2 (13 layers)
    ├── run_tracker.py          # Run history tracker
    └── __init__.py
```

---

## Security

- Wallet private keys are encrypted at rest using **PBKDF2-SHA256 (480,000 iterations) + Fernet** symmetric encryption
- The injected browser provider uses **runtime placeholder replacement** — no keys exist in source code
- `.credentials/` and `config.json` are **gitignored** and never committed
- Delta-neutral trading means the agent maintains ~zero market exposure
- All trades are on **Capx Mainnet only** (Chain ID 757) — the agent rejects any chain switch request to other networks

---

## Rebuilding the Provider Bundle

Only needed if you modify `src/provider_source.js`:

```bash
pnpm install
node_modules/.bin/esbuild src/provider_source.js \
  --bundle --platform=browser --format=iife \
  --global-name=CapxProvider \
  --outfile=dist/injected_provider_bundled.js
```

---

## License

MIT — Built by the CAPX team · Powered by Playwright, ethers.js, Web3.py · [capx.ai](https://capx.ai)
