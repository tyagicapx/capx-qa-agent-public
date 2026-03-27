"""
Wallet utility functions for the Capx QA Testing Agent.
Handles decryption and loading of wallet credentials.

Credential resolution order:
  1. CREDENTIALS_DIR env var (set in .env or shell)
  2. <project_root>/.credentials/ (default)
"""

import base64
import json
import os
from pathlib import Path

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

PROJECT_DIR = Path(__file__).parent


def _get_credentials_dir() -> Path:
    """Resolve the credentials directory from env or default."""
    env_dir = os.environ.get("CREDENTIALS_DIR")
    if env_dir:
        return Path(env_dir)
    return PROJECT_DIR / ".credentials"


def load_wallet() -> dict:
    """
    Load and decrypt wallet credentials.

    Returns dict with keys:
        address, private_key, seed_phrase, network (dict)

    Raises FileNotFoundError if any credential file is missing.
    """
    credentials_dir = _get_credentials_dir()

    key_file       = credentials_dir / "encryption_key.txt"
    salt_file      = credentials_dir / "salt.bin"
    enc_file       = credentials_dir / "wallet.enc"

    for f in (key_file, salt_file, enc_file):
        if not f.exists():
            raise FileNotFoundError(
                f"Missing credential file: {f}\n"
                f"Run `python3 setup_agent.py` to generate wallet credentials."
            )

    password       = key_file.read_text().strip()
    salt           = salt_file.read_bytes()
    encrypted_data = enc_file.read_bytes()

    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=480000,
    )
    key    = base64.urlsafe_b64encode(kdf.derive(password.encode()))
    fernet = Fernet(key)

    decrypted_data = fernet.decrypt(encrypted_data)
    return json.loads(decrypted_data.decode())


if __name__ == "__main__":
    wallet = load_wallet()
    print(f"Address: {wallet['address']}")
    print(f"Network: {wallet['network']['name']}")
