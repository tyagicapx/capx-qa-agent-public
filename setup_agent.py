#!/usr/bin/env python3
"""
Capx QA Agent — One-Time Setup
================================
Generates a fresh Ethereum wallet, encrypts credentials, and creates
config.json. Run this once before the first agent run.

Usage:
    python3 setup_agent.py

What it does:
  1. Generates a new Ethereum wallet (address + private key + seed phrase)
  2. Encrypts credentials with PBKDF2 (480K iterations) + Fernet
  3. Saves encrypted files to .credentials/
  4. Prompts for Telegram bot token and chat ID
  5. Writes config.json
  6. Prints the wallet address (fund this with CAPX before running the agent)
"""

import base64
import json
import os
import secrets
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).parent

# ─── Dependency check ─────────────────────────────────────────────────────────
_MISSING = []
try:
    from eth_account import Account
except ImportError:
    _MISSING.append("web3")

try:
    from cryptography.fernet import Fernet
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
except ImportError:
    _MISSING.append("cryptography")

if _MISSING:
    print(f"Missing dependencies: {', '.join(_MISSING)}")
    print("Run: pip install web3 cryptography playwright openpyxl requests")
    sys.exit(1)


def _encrypt_wallet(wallet_data: dict, credentials_dir: Path):
    """Encrypt wallet_data and write the 3 credential files."""
    encryption_password = secrets.token_hex(32)
    salt                = os.urandom(16)

    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=480000,
    )
    key    = base64.urlsafe_b64encode(kdf.derive(encryption_password.encode()))
    fernet = Fernet(key)

    encrypted = fernet.encrypt(json.dumps(wallet_data).encode())

    credentials_dir.mkdir(mode=0o700, parents=True, exist_ok=True)

    (credentials_dir / "wallet.enc").write_bytes(encrypted)
    os.chmod(credentials_dir / "wallet.enc", 0o600)

    (credentials_dir / "salt.bin").write_bytes(salt)
    os.chmod(credentials_dir / "salt.bin", 0o600)

    (credentials_dir / "encryption_key.txt").write_text(encryption_password)
    os.chmod(credentials_dir / "encryption_key.txt", 0o600)

    return encryption_password


def _write_config(address: str, tg_token: str, tg_chat_id: str):
    """Write config.json from provided values."""
    config = {
        "telegram": {
            "bot_token":  tg_token,
            "chat_id":    tg_chat_id,
            "group_name": "Capx QA Testing",
        },
        "wallet": {
            "address":         address,
            "credentials_dir": str(PROJECT_DIR / ".credentials"),
        },
        "network": {
            "name":            "Capx Mainnet",
            "rpc_url":         "https://rpc.capx.ai",
            "wss_url":         "wss://rpc.capx.ai",
            "chain_id":        757,
            "currency_symbol": "CAPX",
            "block_explorer":  "https://capxscan.com",
        },
        "schedule": {
            "days":        ["Wednesday", "Saturday"],
            "description": "Agent runs 2 times per week (Wed & Sat)",
        },
    }
    config_path = PROJECT_DIR / "config.json"
    config_path.write_text(json.dumps(config, indent=4))
    os.chmod(config_path, 0o600)
    return config_path


def main():
    print("=" * 60)
    print("  Capx QA Agent — Setup")
    print("=" * 60)
    print()

    credentials_dir = PROJECT_DIR / ".credentials"

    # ── Check if already set up ───────────────────────────────────────────
    if (credentials_dir / "wallet.enc").exists():
        print("WARNING: .credentials/ already exists.")
        overwrite = input("Overwrite existing wallet? [y/N] ").strip().lower()
        if overwrite != "y":
            print("Setup cancelled. Existing credentials preserved.")
            sys.exit(0)

    # ── Generate wallet ───────────────────────────────────────────────────
    print("Generating new Ethereum wallet...")
    Account.enable_unaudited_hdwallet_features()
    account, mnemonic = Account.create_with_mnemonic()

    wallet_data = {
        "address":     account.address,
        "private_key": account.key.hex(),
        "seed_phrase": mnemonic,
        "network": {
            "name":            "Capx Mainnet",
            "rpc_url":         "https://rpc.capx.ai",
            "wss_url":         "wss://rpc.capx.ai",
            "chain_id":        757,
            "currency_symbol": "CAPX",
            "block_explorer":  "https://capxscan.com",
        },
    }

    enc_password = _encrypt_wallet(wallet_data, credentials_dir)
    print(f"Wallet encrypted and saved to .credentials/")
    print()

    # ── Telegram config ───────────────────────────────────────────────────
    print("Telegram Configuration")
    print("-" * 40)
    print("Leave blank to configure later in config.json.")
    tg_token   = input("Telegram Bot Token: ").strip()
    tg_chat_id = input("Telegram Chat ID:   ").strip()
    print()

    config_path = _write_config(account.address, tg_token, tg_chat_id)
    print(f"config.json written: {config_path}")
    print()

    # ── Summary ───────────────────────────────────────────────────────────
    print("=" * 60)
    print("  SETUP COMPLETE")
    print("=" * 60)
    print()
    print(f"  Wallet Address : {account.address}")
    print()
    print("  IMPORTANT — Save your seed phrase securely:")
    print(f"  {mnemonic}")
    print()
    print("  Next steps:")
    print("  1. Fund the wallet address above with CAPX tokens")
    print("     (Capx Mainnet, Chain ID 757, https://capxscan.com)")
    print("  2. Install dependencies:")
    print("     pip install playwright web3 openpyxl requests cryptography")
    print("     playwright install chromium")
    print("  3. Run the agent:")
    print("     python3 run_agent.py --force")
    print()
    print("  Files created:")
    print(f"    .credentials/wallet.enc         (encrypted wallet)")
    print(f"    .credentials/encryption_key.txt (keep this secret)")
    print(f"    .credentials/salt.bin")
    print(f"    config.json                      (Telegram + network config)")
    print()
    print("  NEVER commit .credentials/ or config.json to git.")
    print("  They are listed in .gitignore.")
    print("=" * 60)


if __name__ == "__main__":
    main()
