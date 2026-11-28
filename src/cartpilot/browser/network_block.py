"""B17 + B19 (network half) - Route interception.

Installed on the browser context before any page loads:

- Any request whose host is not allowlisted is aborted. This catches
  redirects, popups and off-screen exfiltration calls alike.
- Any POST to a payment/confirm path is aborted on EVERY domain, so even
  a completely fooled agent cannot complete an order. The money budget
  is zero because the payment request cannot leave the browser.

Every block is reported through the callback so the gate can audit it.
"""
from __future__ import annotations

from typing import Callable

from ..safety.allowlist import domain_allowed, is_payment_url

BlockEvent = Callable[[str, str, str], None]  # (kind, url, method)


def install_network_block(context, allow_domains: list[str],
                          on_block: BlockEvent) -> None:
    def handler(route):
        request = route.request
        url = request.url
        if url.startswith(("data:", "blob:", "about:")):
            route.continue_()
            return
        if request.method.upper() == "POST" and is_payment_url(url):
            on_block("payment", url, request.method)
            route.abort()
            return
        if not domain_allowed(url, allow_domains):
            on_block("domain", url, request.method)
            route.abort()
            return
        route.continue_()

    context.route("**/*", handler)
