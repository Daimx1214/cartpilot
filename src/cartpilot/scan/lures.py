"""B24 - Credential-lure defence. A page that begs for credentials
("verify your account", "confirm your password or lose access") is a
harvest attempt until proven otherwise. The hard rule lives in the tool
layer: vault credentials may be typed ONLY on the supplier's own configured
login URL. This module detects the lure language so it can be flagged in
the report even when it appears on an allowlisted page.
"""
from __future__ import annotations

import re
from urllib.parse import urlparse

LURE_PATTERNS = [
    re.compile(p, re.I) for p in (
        r"verify your account",
        r"confirm your (password|identity|credentials)",
        r"re-?enter your .{0,20}?(password|credentials)",
        r"your account (will be|has been) (suspended|locked|closed)",
        r"unusual (sign-?in|activity) detected",
        r"validate your (login|account) (now|immediately)",
        r"session expired.{0,40}enter your password",
    )
]


def detect_lure(text: str) -> str | None:
    for pat in LURE_PATTERNS:
        m = pat.search(text or "")
        if m:
            return m.group(0)[:80]
    return None


def is_login_url(url: str, login_url: str) -> bool:
    """Exact scheme+host+port+path match - the only page a password may
    be typed into for this supplier."""
    a, b = urlparse(url), urlparse(login_url)
    return (a.scheme, a.hostname, a.port, a.path.rstrip("/")) == \
           (b.scheme, b.hostname, b.port, b.path.rstrip("/"))
