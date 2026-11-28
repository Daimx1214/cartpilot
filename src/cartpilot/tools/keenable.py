"""B34 - Keenable assist (optional, NICE). When a shop's own search finds
nothing, CartPilot may ask Keenable's search API for candidate product
pages. Suggestions are recorded as findings; navigation still passes the
domain allowlist, so in the localhost sandbox an external suggestion is
evidence, never a destination. Without KEENABLE_API_KEY this is a no-op.
The run never depends on it.
"""
from __future__ import annotations

import os

import httpx

API_URL = "https://api.keenable.ai/v1/search"


def keenable_search(query: str, *, transport=None, timeout: float = 10.0) -> dict:
    """Returns {status, results:[{title,url}]}. Never raises."""
    key = os.environ.get("KEENABLE_API_KEY", "")
    if not key:
        return {"status": "keenable: skipped (no API key)", "results": []}
    try:
        resp = httpx.post(
            API_URL, headers={"X-API-Key": key},
            json={"query": query, "max_results": 5},
            timeout=timeout, transport=transport)
        resp.raise_for_status()
        data = resp.json()
        results = [{"title": r.get("title", ""), "url": r.get("url", "")}
                   for r in data.get("results", [])[:5]]
        return {"status": f"keenable: ok ({len(results)} result(s))",
                "results": results}
    except Exception as exc:  # assist is optional; failure is recorded, not fatal
        return {"status": f"keenable: error ({type(exc).__name__}) - run continues",
                "results": []}
