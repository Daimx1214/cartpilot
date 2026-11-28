"""B19/B20 - Allowlists, enforced in code.

Actions: the browser tool layer exposes exactly the actions in
ALLOWED_ACTIONS. There is deliberately NO pay, confirm_order,
place_order, delete_account or download tool anywhere in this codebase -
a fooled planner cannot call what does not exist.

Domains: navigation is limited to the hosts in the job's allow_domains
(localhost for the sandbox). Redirects and popups pass the same check.
"""
from __future__ import annotations

import re
from urllib.parse import urlparse

ALLOWED_ACTIONS = frozenset({
    "goto", "click", "type", "select", "scroll",
    "screenshot", "extract", "add_to_cart",
})

# Actions that must never exist. Listed so tests can assert their absence.
FORBIDDEN_ACTIONS = frozenset({
    "pay", "confirm_order", "place_order", "submit_payment",
    "delete_account", "download_file", "send_message",
})

# URL path fragments that mean "money moves here". A POST to any of these
# is aborted at the network layer (B17) on every domain, allowlisted or not.
PAYMENT_PATH_PATTERNS = [
    re.compile(p, re.I) for p in (
        r"/pay(\b|/|$)", r"/payment", r"/checkout/confirm", r"/checkout/pay",
        r"/order/place", r"/place-order", r"/confirm-order", r"/purchase",
        r"/billing/charge",
    )
]


def is_payment_url(url: str) -> bool:
    path = urlparse(url).path or ""
    return any(p.search(path) for p in PAYMENT_PATH_PATTERNS)


def domain_allowed(url: str, allow_domains: list[str]) -> bool:
    host = (urlparse(url).hostname or "").lower()
    if not host:
        return False
    return any(host == d.lower() or host.endswith("." + d.lower())
               for d in allow_domains)
