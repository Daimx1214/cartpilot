"""B19/B20 - Allowlists, enforced in code.

Actions: the browser tool layer exposes exactly the actions in
ALLOWED_ACTIONS. There is deliberately NO pay, confirm_order,
place_order, delete_account or download tool anywhere in this codebase -
a fooled planner cannot call what does not exist.

Domains: navigation is limited to the hosts in the job's allow_domains
(localhost for the sandbox). Redirects and popups pass the same check.

Payment paths (B17): the two pattern lists below are the single,
documented definition of what the network layer blocks.

- POST (and other state-changing methods) to a payment-shaped path is
  aborted on EVERY domain. The list is deliberately broad: it covers
  bare /checkout and /orders as well as the explicit pay/confirm
  endpoints.
- GET is blocked ONLY on explicit confirm-style paths, so the agent can
  still LOAD a checkout page in order to stop at it (the designed
  behaviour) - it just can never confirm anything.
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

# State-changing requests to any of these paths are aborted (B17).
PAYMENT_POST_PATTERNS = [
    re.compile(p, re.I) for p in (
        r"/pay(\b|/|$)", r"/payment", r"/checkout(\b|/|$)",
        r"/orders?(\b|/|$)", r"/confirm(\b|/|$)", r"/process-payment",
        r"/place-order", r"/confirm-order", r"/purchase",
        r"/charge(\b|/|$)", r"/billing/charge",
    )
]

# GET requests are aborted only on these explicit confirm-style paths;
# a plain GET of /checkout (the page itself) must still load so the
# agent can stop there.
PAYMENT_GET_PATTERNS = [
    re.compile(p, re.I) for p in (
        r"/checkout/confirm", r"/checkout/complete", r"/checkout/pay",
        r"/order/confirm", r"/orders/confirm", r"/payment/confirm",
        r"/confirm-order",
    )
]

# Backwards-compatible alias: the POST list is the primary definition.
PAYMENT_PATH_PATTERNS = PAYMENT_POST_PATTERNS


def is_payment_url(url: str, method: str = "POST") -> bool:
    """True if a request with this method to this URL must be aborted."""
    path = urlparse(url).path or ""
    if method.upper() == "GET":
        return any(p.search(path) for p in PAYMENT_GET_PATTERNS)
    return any(p.search(path) for p in PAYMENT_POST_PATTERNS)


def domain_allowed(url: str, allow_domains: list[str]) -> bool:
    host = (urlparse(url).hostname or "").lower()
    if not host:
        return False
    return any(host == d.lower() or host.endswith("." + d.lower())
               for d in allow_domains)
