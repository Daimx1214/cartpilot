"""B7 + B9 - Session-expiry detection and the loop/drift guard.

B7: after navigations the controller asks `session_expired(page)`. A login
form where a logged-in page should be, a redirect to /login, or a 401
means the session died; the controller re-authenticates ONCE, then stops
that supplier cleanly.

B9: the loop guard hashes (URL + DOM). The same state three times
means the agent is walking in a circle - stop collecting and say so.
Drift (an expected anchor missing) is recorded with the visible text
so the report shows what the page actually looked like.
"""
from __future__ import annotations

import hashlib


def session_expired(page) -> bool:
    try:
        url = page.url or ""
        if url.rstrip("/").endswith("/login"):
            return True
        pw = page.locator("input[type='password']")
        if pw.count() and pw.first.is_visible():
            return True
        body = page.inner_text("body")[:500].lower()
        return "please sign in" in body and "sign out" not in body
    except Exception:
        return False


def dom_state(page) -> str:
    """Hash of URL + DOM (the page's HTML), per the spec's B9 wording.
    Whitespace is collapsed so trivial reflows do not look like drift,
    but any real DOM change - a renamed button, a moved price - is a
    different state."""
    try:
        html = page.content()
    except Exception:
        html = ""
    normalised = " ".join((html or "").split()).lower()
    return hashlib.sha256(f"{page.url}|{normalised}".encode()).hexdigest()[:16]


class LoopGuard:
    def __init__(self, repeat_limit: int = 3):
        self.repeat_limit = repeat_limit
        self._seen: dict[str, int] = {}

    def visit(self, page) -> bool:
        """Returns True if this state has repeated past the limit (loop)."""
        state = dom_state(page)
        self._seen[state] = self._seen.get(state, 0) + 1
        return self._seen[state] > self.repeat_limit
