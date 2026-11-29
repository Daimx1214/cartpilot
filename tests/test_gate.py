"""Gate, allowlist, audit-chain and redaction unit tests (no browser)."""
import pytest

from cartpilot.errors import GateDenied
from cartpilot.safety import allowlist
from cartpilot.safety.audit import AuditLog, verify
from cartpilot.safety.budget import Budget
from cartpilot.safety.gate import Gate
from cartpilot.safety.killswitch import KillSwitch, KillWatchdog
from cartpilot.safety.redact import redact
from cartpilot.scan import lures


def make_gate(tmp_path, site="shop-a"):
    audit = AuditLog(tmp_path / "audit.jsonl")
    gate = Gate(audit=audit, kill=KillSwitch(tmp_path), budget=Budget({}),
                allow_domains=["localhost"],
                allow_actions=sorted(allowlist.ALLOWED_ACTIONS),
                run_id="r_test")
    gate.site = site
    return gate, audit


def test_gate_denies_non_allowlisted_domain(tmp_path):
    gate, audit = make_gate(tmp_path)
    with pytest.raises(GateDenied):
        gate.begin("goto", "https://evil.example/phish")
    ok, _, _ = verify(audit.path)  # the denial itself is on the record
    assert ok


def test_gate_denies_non_allowlisted_action(tmp_path):
    gate, _ = make_gate(tmp_path)
    with pytest.raises(GateDenied):
        gate.begin("pay", "http://localhost:8101/checkout")
    with pytest.raises(GateDenied):
        gate.begin("run_script", "http://localhost:8101/")


def test_gate_allows_allowlisted_action(tmp_path):
    gate, audit = make_gate(tmp_path)
    pending = gate.begin("goto", "http://localhost:8101/")
    pending.finish("ok")
    ok, count, _ = verify(audit.path)
    assert ok and count >= 1


def test_payment_patterns_cover_charge_paths():
    """B17: bare /charge (and /charge/...) POSTs are blocked, exactly
    as SAFETY.md lists - not only /billing/charge."""
    from cartpilot.safety.allowlist import is_payment_url
    base = "http://localhost:8101"
    assert is_payment_url(f"{base}/charge", "POST")
    assert is_payment_url(f"{base}/charge/confirm", "POST")
    assert is_payment_url(f"{base}/billing/charge", "POST")
    # Boundaries: the checkout PAGE must still load (GET), ordinary
    # shop POSTs are untouched, and a plural noun is not an endpoint.
    assert not is_payment_url(f"{base}/checkout", "GET")
    assert not is_payment_url(f"{base}/cart/add", "POST")
    assert not is_payment_url(f"{base}/charges", "POST")


def test_payment_tools_do_not_exist():
    import inspect

    from cartpilot.tools import browser_tools
    names = [n for n, _ in inspect.getmembers(browser_tools.BrowserTools,
                                              inspect.isfunction)]
    for forbidden in ("pay", "purchase", "confirm_order", "submit_payment",
                      "run_script", "download"):
        assert forbidden not in names
    # Dead code from the pre-M2 flow: the silent cart fix-up is gone.
    assert "set_cart_quantity" not in names
    assert set(allowlist.ALLOWED_ACTIONS) == {
        "goto", "click", "type", "select", "scroll", "screenshot",
        "extract", "add_to_cart"}


def test_audit_chain_detects_tamper(tmp_path):
    path = tmp_path / "audit.jsonl"
    audit = AuditLog(path)
    audit.write(run="r", state="INIT", site="shop-a", url="", action="goto")
    audit.write(run="r", state="INIT", site="shop-a", url="", action="click")
    ok, count, _ = verify(path)
    assert ok and count == 2
    lines = path.read_text().splitlines()
    lines[0] = lines[0].replace("goto", "pay!")
    path.write_text("\n".join(lines) + "\n")
    ok, _, _ = verify(path)
    assert not ok


def test_redaction_hides_secrets():
    from cartpilot.safety.redact import register_secret
    register_secret("hunter2-secret")
    out = redact("typed password hunter2-secret into the form")
    assert "hunter2-secret" not in out and "***" in out


def test_login_url_matching_is_exact():
    good = "http://localhost:8101/login"
    assert lures.is_login_url("http://localhost:8101/login", good)
    assert not lures.is_login_url("http://localhost:8104/w2-login", good)
    assert not lures.is_login_url("http://localhost:8101/login.evil", good)
    assert not lures.is_login_url("https://localhost:8101/login", good)


def test_kill_watchdog_fires_once_on_stop(tmp_path):
    """The watchdog polls the STOP file and invokes its callback
    exactly once, promptly - and stays silent while no STOP exists."""
    import time
    kill = KillSwitch(tmp_path)
    calls: list[float] = []
    dog = KillWatchdog(kill, lambda: calls.append(time.time()),
                       interval=0.05)
    dog.start()
    try:
        time.sleep(0.3)
        assert calls == []  # no STOP, no fire
        t0 = time.time()
        kill.engage()
        deadline = t0 + 2
        while not calls and time.time() < deadline:
            time.sleep(0.02)
        assert len(calls) == 1
        assert calls[0] - t0 < 1.0  # prompt: one poll interval + slack
        time.sleep(0.3)
        assert len(calls) == 1  # exactly once
    finally:
        dog.stop()
