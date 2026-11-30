"""Regression: API-only mode without a CORS allowlist must not be
silent.

On 2026-11-30 the live backend was restarted without
CARTPILOT_CORS_ORIGINS. Every script-side check kept passing (curl
does not enforce CORS) while every browser on the GitHub Pages
origin failed to read any API response — the site showed "Can't
reach the server" for hours. create_app now warns loudly at
startup in exactly that configuration; these tests pin the
warning so the misconfiguration can never go unnoticed again.
"""
import pytest

from cartpilot.dashboard.server import create_app

FRONTEND = "https://daimx1214.github.io"


@pytest.fixture()
def root(tmp_path):
    (tmp_path / "approvals").mkdir()
    (tmp_path / "screenshots").mkdir()
    return tmp_path


def test_api_only_without_cors_origins_warns(root, capsys):
    create_app(root, api_only=True, cors_origins=[])
    out = capsys.readouterr().out
    assert "CARTPILOT_CORS_ORIGINS" in out
    assert "WARNING" in out


def test_api_only_with_cors_origins_does_not_warn(root, capsys):
    app = create_app(root, api_only=True, cors_origins=[FRONTEND])
    out = capsys.readouterr().out
    assert "CARTPILOT_CORS_ORIGINS" not in out
    # And the allowlist actually answers the browser's preflight.
    pre = app.test_client().options("/api/auth/login", headers={
        "Origin": FRONTEND,
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "Content-Type, Authorization"})
    assert pre.headers.get("Access-Control-Allow-Origin") == FRONTEND
    assert "Authorization" in pre.headers.get(
        "Access-Control-Allow-Headers", "")


def test_local_mode_without_cors_does_not_warn(root, capsys):
    # Same-origin local dashboard: no CORS origins is correct
    # there and must stay quiet.
    create_app(root, api_only=False, cors_origins=[])
    out = capsys.readouterr().out
    assert "CARTPILOT_CORS_ORIGINS" not in out
