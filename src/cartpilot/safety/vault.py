"""B3 - Test-account vault. Credentials live only in the environment
(.env), one pair per supplier. The vault hands a password to the browser
tool layer only for the exact login URL of the supplier it belongs to -
that binding is enforced in the tool layer (B24), not by politeness.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

from .redact import register_secret


@dataclass
class Credentials:
    supplier: str
    username: str
    password: str
    login_url: str  # the ONLY page this password may be typed into


class Vault:
    def __init__(self, suppliers: list[dict]):
        self._creds: dict[str, Credentials] = {}
        for sup in suppliers:
            key = sup["name"].upper().replace("-", "_")
            username = os.environ.get(f"{key}_USER", "")
            password = os.environ.get(f"{key}_PASSWORD", "")
            if username and password:
                register_secret(password)
                register_secret(username)
                login_path = sup.get("login_path") or "/login"
                self._creds[sup["name"]] = Credentials(
                    supplier=sup["name"], username=username, password=password,
                    login_url=sup["base_url"].rstrip("/") + login_path)

    def has(self, supplier: str) -> bool:
        return supplier in self._creds

    def get(self, supplier: str) -> Credentials | None:
        return self._creds.get(supplier)

    def suppliers_with_credentials(self) -> list[str]:
        return sorted(self._creds)
