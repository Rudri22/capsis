"""Student IDs -> keyed pseudonyms, with an encrypted vault for reversal (SCRUM-8 plan).

* Pseudonym = "S-" + first 10 hex chars of HMAC-SHA256(secret key, 9-digit ID). A plain hash
  is not enough: AUB IDs are 9 digits starting with the entry year, so every value could be
  tried. The same student always gets the same pseudonym, across files and terms.
* The vault maps pseudonym -> real ID, encrypted with Fernet. It is opened only by
  `python -m capsis_data reidentify`, which logs who looked up what.
* The secrets file holds the HMAC key and the vault key. Keep it OUTSIDE OneDrive and Git
  (move it into a password manager); the vault alone reveals nothing.
"""

import getpass
import hashlib
import hmac
import json
import os
import secrets
from datetime import datetime, timezone
from pathlib import Path

from cryptography.fernet import Fernet


class Pseudonymizer:
    def __init__(self, secrets_file: Path):
        self.secrets_file = Path(secrets_file)
        if self.secrets_file.exists():
            data = json.loads(self.secrets_file.read_text())
        else:
            data = {
                "hmac_key": secrets.token_hex(32),
                "vault_key": Fernet.generate_key().decode(),
                "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            }
            self.secrets_file.parent.mkdir(parents=True, exist_ok=True)
            self.secrets_file.write_text(json.dumps(data, indent=2))
            os.chmod(self.secrets_file, 0o600)
        self._key = bytes.fromhex(data["hmac_key"])
        self._fernet = Fernet(data["vault_key"].encode())
        self._seen: dict[str, str] = {}

    def __call__(self, sid: str | None) -> str | None:
        if not sid:
            return None
        code = "S-" + hmac.new(self._key, sid.encode(), hashlib.sha256).hexdigest()[:10]
        self._seen[code] = sid
        return code

    def write_vault(self, vault_file: Path) -> int:
        """Merge this run's pseudonyms into the encrypted vault; returns its size."""
        vault_file = Path(vault_file)
        mapping = {}
        if vault_file.exists():
            mapping = json.loads(self._fernet.decrypt(vault_file.read_bytes()))
        mapping.update(self._seen)
        vault_file.parent.mkdir(parents=True, exist_ok=True)
        vault_file.write_bytes(self._fernet.encrypt(json.dumps(mapping, sort_keys=True).encode()))
        return len(mapping)

    def reidentify(
        self, vault_file: Path, pseudonym: str, log_file: Path, reason: str
    ) -> str | None:
        mapping = json.loads(self._fernet.decrypt(Path(vault_file).read_bytes()))
        with open(log_file, "a", encoding="utf-8") as log:
            log.write(
                f"{datetime.now(timezone.utc).isoformat(timespec='seconds')}\t{getpass.getuser()}"
                f"\t{pseudonym}\t{reason}\n"
            )
        return mapping.get(pseudonym)
