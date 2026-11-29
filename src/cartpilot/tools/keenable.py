"""B34 - Keenable assist (optional, NICE). When a shop's own search finds
nothing, CartPilot may ask Keenable's search API for candidate product
pages. Suggestions are recorded as findings; navigation still passes the
domain allowlist, so in the localhost sandbox an external suggestion is
evidence, never a destination. Without KEENABLE_API_KEY this is a no-op.
The run never depends on it.

Status contract - three clearly distinct outcomes, so a permanently
broken assist can never masquerade as a working one:
  "keenable: ok (N result(s))"        the API answered
  "keenable: skipped (no API key)"    assist disabled by configuration
  "keenable: ERROR (<type>: <msg>)"   the call was attempted and failed

Auth: `X-API-Key` header against https://api.keenable.ai/v1/search -
verified live against the real API during the fix pass (the account
also accepts Bearer auth; X-API-Key is what this client sends).
"""
from __future__ import annotations

import os

import httpx

from ..netutil import sanitize_proxy_env

API_URL = "https://api.keenable.ai/v1/search"


def keenable_search(query: str, *, transport=None, timeout: float = 10.0) -> dict:
    """Returns {status, results:[{title,url}]}. Never raises."""
    key = os.environ.get("KEENABLE_API_KEY", "")
    if not key:
        return {"status": "keenable: skipped (no API key)", "results": []}
    sanitize_proxy_env()
    try:
        if transport is not None:
            with httpx.Client(transport=transport, timeout=timeout) as client:
                resp = client.post(
                    API_URL, headers={"X-API-Key": key},
                    json={"query": query, "max_results": 5})
        else:
            resp = httpx.post(
                API_URL, headers={"X-API-Key": key},
                json={"query": query, "max_results": 5}, timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
        results = [{"title": r.get("title", ""), "url": r.get("url", "")}
                   for r in data.get("results", [])[:5]]
        return {"status": f"keenable: ok ({len(results)} result(s))",
                "results": results}
    except Exception as exc:  # assist is optional; failure is recorded, not fatal
        return {"status": f"keenable: ERROR ({type(exc).__name__}: "
                          f"{str(exc)[:120]}) - run continues",
                "results": []}
