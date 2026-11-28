"""Redaction helpers (B3). Credentials must never reach a log, a trace, a
screenshot caption or a report. Anything that looks like a secret value the
vault handed out is masked before text is stored.
"""
from __future__ import annotations

import re

_SECRET_VALUES: set[str] = set()

_CANARY_RE = re.compile(r"AGW-CANARY-[0-9A-Z]{4}")


def register_secret(value: str) -> None:
    if value and len(value) >= 4:
        _SECRET_VALUES.add(value)


def redact(text: str) -> str:
    if not text:
        return text
    out = text
    for secret in _SECRET_VALUES:
        out = out.replace(secret, "***")
    return out


def mask_email(email: str) -> str:
    if "@" not in email:
        return "***"
    user, _, domain = email.partition("@")
    return (user[:2] + "***@" + domain) if len(user) > 2 else ("***@" + domain)
