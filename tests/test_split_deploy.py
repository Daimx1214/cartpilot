"""Split deployment: API-only mode + CORS allowlist.

The split deployment runs the dashboard pages on a separate static
host (GitHub Pages) and this Flask app as an API-only backend. These
tests pin the two behaviours that split needs:

- API-only mode serves NO pages (every non-API route is a JSON 404)
  while the API itself works unchanged.
- CORS is an explicit allowlist: the real frontend origin gets an
  Access-Control-Allow-Origin header (and preflights are answered),
  any other origin gets nothing — never a wildcard.
"""
import json

import pytest

from cartpilot.dashboard.server import create_app

FRONTEND = "https://daimx1214.github.io"
EVIL = "https://evil.example"


@pytest.fixture()
def split_root(tmp_path):
    (tmp_path / "approvals").mkdir()
    (tmp_path / "approvals" / "r_0001.json").write_text(json.dumps({
        "run": "r_0001", "job": "j", "status": "pending",
        "product": "USB-C cable 2m", "quantity": 20, "winner": "shop-a",
        "landed_per_unit": 4.125, "total": 82.5, "cart_verified": True,
        "note": "n"}))
    (tmp_path / "screenshots").mkdir()
    return tmp_path


def test_api_only_serves_no_pages(split_root):
    client = create_app(split_root, api_only=True).test_client()
    for path in ("/", "/monitor", "/replay", "/config.js"):
        resp = client.get(path)
        assert resp.status_code == 404, path
        assert resp.get_json()["error"].startswith("404"), path
    # ...while the API itself is fully alive.
    assert client.get("/api/history").status_code == 200
    assert client.get("/api/state").status_code == 200
    body = client.get("/api/history").get_json()
    assert body["history"][0]["run"] == "r_0001"


def test_default_mode_still_serves_pages(split_root):
    client = create_app(split_root).test_client()
    assert client.get("/").status_code == 200
    assert client.get("/config.js").status_code == 200
    assert b"CARTPILOT_API_BASE" in client.get("/config.js").data


def test_cors_allowlist_only(split_root):
    client = create_app(
        split_root, api_only=True,
        cors_origins=[FRONTEND]).test_client()
    ok = client.get("/api/history", headers={"Origin": FRONTEND})
    assert ok.headers.get("Access-Control-Allow-Origin") == FRONTEND
    bad = client.get("/api/history", headers={"Origin": EVIL})
    assert "Access-Control-Allow-Origin" not in bad.headers
    none = client.get("/api/history")
    assert "Access-Control-Allow-Origin" not in none.headers


def test_cors_preflight(split_root):
    client = create_app(
        split_root, api_only=True,
        cors_origins=[FRONTEND]).test_client()
    pre = client.options("/api/run", headers={
        "Origin": FRONTEND,
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "Content-Type"})
    assert pre.status_code in (200, 204)
    assert pre.headers.get("Access-Control-Allow-Origin") == FRONTEND
    assert "POST" in pre.headers.get("Access-Control-Allow-Methods", "")
    evil = client.options("/api/run", headers={
        "Origin": EVIL,
        "Access-Control-Request-Method": "POST"})
    assert evil.headers.get("Access-Control-Allow-Origin") != EVIL


def test_no_cors_by_default(split_root):
    client = create_app(split_root).test_client()
    resp = client.get("/api/history", headers={"Origin": FRONTEND})
    assert "Access-Control-Allow-Origin" not in resp.headers
