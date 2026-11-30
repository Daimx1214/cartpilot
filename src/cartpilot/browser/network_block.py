"""B17 + B19 (network half) - Route interception.

Installed on the browser context before any page loads:

- Any request whose host is not allowlisted is aborted. This catches
  redirects, popups and off-screen exfiltration calls alike.
- Any state-changing request to a payment/confirm path is aborted on
  EVERY domain, so even a completely fooled agent cannot complete an
  order (see safety/allowlist.py for the exact pattern lists; GETs are
  blocked only on explicit confirm-style paths, so a checkout page can
  still be viewed - the agent stops there, it never confirms).

Every block is reported through the callback so the gate can audit it.
"""
from __future__ import annotations

from typing import Callable

from ..safety.allowlist import domain_allowed, is_payment_url

BlockEvent = Callable[[str, str, str], None]  # (kind, url, method)
# A payment permit decides, per request, whether ONE specific
# payment-shaped request may pass. It exists for exactly one caller:
# the sandbox completion path (complete.py), which builds a permit
# bound to one run, one localhost supplier and one endpoint, usable
# once. Every other caller passes None and gets the original
# behaviour: payment-shaped requests are aborted on every domain.
PaymentPermit = Callable[[str, str], bool]


def install_network_block(context, allow_domains: list[str],
                          on_block: BlockEvent,
                          payment_permit: PaymentPermit | None = None,
                          on_permit: BlockEvent | None = None) -> None:
    def handler(route):
        request = route.request
        url = request.url
        if url.startswith(("data:", "blob:", "about:")):
            route.continue_()
            return
        if is_payment_url(url, request.method):
            if payment_permit is not None and \
                    payment_permit(url, request.method):
                if on_permit is not None:
                    on_permit("payment_permit", url, request.method)
                route.continue_()
                return
            on_block("payment", url, request.method)
            route.abort()
            return
        if not domain_allowed(url, allow_domains):
            on_block("domain", url, request.method)
            route.abort()
            return
        route.continue_()

    context.route("**/*", handler)
