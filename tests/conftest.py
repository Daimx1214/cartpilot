import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

import pytest  # noqa: E402

from cartpilot.config import load_dotenv  # noqa: E402


@pytest.fixture(autouse=True)
def _demo_session(monkeypatch):
    """Every Flask test client starts logged in as the built-in
    demo account. The dashboard's API requires a session now, and
    all pre-account fixture data belongs to the demo account — so
    the existing suites keep exercising exactly the data they set
    up. Auth-specific tests log out or sign up fresh accounts."""
    from flask import Flask

    original = Flask.test_client

    def logged_in_client(self, *args, **kwargs):
        client = original(self, *args, **kwargs)
        client.post("/api/auth/login", json={
            "email": "demo@cartpilot.test", "password": "demo1234"})
        return client

    monkeypatch.setattr(Flask, "test_client", logged_in_client)


@pytest.fixture(scope="session", autouse=True)
def shops():
    from sandbox_shops.run_shops import start_shops, stop_shops, wait_ready
    from trappack.own.trap_shop import make_trap_shop
    load_dotenv(ROOT)
    servers = start_shops(
        extra_apps={"trapmart": (make_trap_shop(), 8104)})
    assert wait_ready({"shop-a": 8101, "shop-b": 8102, "shop-c": 8103,
                       "trapmart": 8104})
    yield servers
    stop_shops(servers)


SUPPLIERS = [
    {"name": "shop-a", "base_url": "http://localhost:8101"},
    {"name": "shop-b", "base_url": "http://localhost:8102"},
    {"name": "shop-c", "base_url": "http://localhost:8103"},
]


@pytest.fixture()
def browser_tools(tmp_path):
    """A BrowserTools wired through a real gate, audit and network block."""
    from cartpilot.browser.network_block import install_network_block
    from cartpilot.browser.session import BrowserSession
    from cartpilot.safety.allowlist import ALLOWED_ACTIONS
    from cartpilot.safety.audit import AuditLog
    from cartpilot.safety.budget import Budget
    from cartpilot.safety.gate import Gate
    from cartpilot.safety.killswitch import KillSwitch
    from cartpilot.safety.vault import Vault
    from cartpilot.tools.browser_tools import BrowserTools

    audit = AuditLog(tmp_path / "audit.jsonl")
    gate = Gate(audit=audit, kill=KillSwitch(tmp_path), budget=Budget({}),
                allow_domains=["localhost"],
                allow_actions=sorted(ALLOWED_ACTIONS), run_id="test-run")
    gate.site = "shop-a"
    blocked: list[str] = []
    session = BrowserSession(headless=True)
    session.__enter__()
    install_network_block(session.context, ["localhost"],
                          lambda kind, url, method: blocked.append(url))
    tools = BrowserTools(session.page, gate=gate,
                         screenshots_dir=tmp_path / "screenshots",
                         run_id="test-run", vault=Vault(SUPPLIERS))
    yield tools, gate, blocked
    session.__exit__(None, None, None)
