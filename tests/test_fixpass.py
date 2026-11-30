"""Fix-pass coverage (Nov 29, 2026): audit run summaries + HMAC
keying, the daemon scheduler, the system-browser setup tier, rung-5
self-consistency + plausibility + installed-model default, the
proxy relay, blind-drift shop rendering, and the partial job's
catalogue shape."""
import base64
import json
import os
import socket
import threading
from datetime import date
from pathlib import Path

import pytest

from cartpilot import cli
from cartpilot.config import load_job
from cartpilot.safety.audit import AuditLog, verify, write_run_summary

ROOT = Path(__file__).resolve().parent.parent

JOB_YML = """
job: doctor-job
product: "USB-C cable 2m"
quantity: 20
suppliers:
  - {name: shop-a, base_url: "http://localhost:8999"}
"""


def _write(run_log: AuditLog, n: int, run: str = "r_1") -> None:
    for _ in range(n):
        run_log.write(run=run, state="INIT", site="s", url="",
                      action="goto")


# ------------------------------------------------------------ audit (Item 5)

def test_audit_summary_detects_tail_truncation(tmp_path):
    path = tmp_path / "audit" / "audit.jsonl"
    sdir = tmp_path / "runs"
    log = AuditLog(path)
    _write(log, 3)
    write_run_summary(path, "r_1", summaries_dir=sdir)
    ok, _, _ = verify(path, summaries_dir=sdir)
    assert ok
    lines = path.read_text().splitlines()
    path.write_text("\n".join(lines[:-1]) + "\n")  # truncate the tail
    ok, _, msg = verify(path, summaries_dir=sdir)
    assert not ok and "MISSING" in msg


def test_audit_summary_detects_forged_append(tmp_path):
    path = tmp_path / "audit" / "audit.jsonl"
    sdir = tmp_path / "runs"
    log = AuditLog(path)
    _write(log, 2)
    write_run_summary(path, "r_1", summaries_dir=sdir)
    # A forged append: the chain itself still verifies (anyone can
    # extend an unkeyed chain) - the summary is what catches it.
    AuditLog(path).write(run="r_evil", state="INIT", site="s", url="",
                         action="goto")
    ok, _, msg = verify(path, summaries_dir=sdir)
    assert not ok and "beyond the last run summary" in msg


def test_audit_summary_detects_history_edit(tmp_path):
    path = tmp_path / "audit" / "audit.jsonl"
    sdir = tmp_path / "runs"
    log = AuditLog(path)
    _write(log, 2)
    write_run_summary(path, "r_1", summaries_dir=sdir)
    lines = path.read_text().splitlines()
    record = json.loads(lines[0])
    record["result"] = "rewritten"
    # Recompute a self-consistent chain (the strongest unkeyed forgery).
    # Strip any HMAC field too: on a set-up machine the log writes
    # keyed lines, and verify() hashes bodies without hash/hmac - a
    # forgery that kept a stale hmac would die at the hash check and
    # this test would never reach the summary check it exists for.
    from cartpilot.safety.audit import _line_hash
    record.pop("hmac", None)
    body = {k: v for k, v in record.items() if k != "hash"}
    record["hash"] = _line_hash(body)
    second = json.loads(lines[1])
    second.pop("hmac", None)
    second["prev_hash"] = record["hash"]
    body2 = {k: v for k, v in second.items() if k != "hash"}
    second["hash"] = _line_hash(body2)
    path.write_text(json.dumps(record) + "\n" + json.dumps(second) + "\n")
    ok, _, msg = verify(path, summaries_dir=sdir)
    assert not ok and "summary" in msg


def test_audit_hmac_roundtrip_and_key_absence(tmp_path, monkeypatch):
    path = tmp_path / "audit.jsonl"
    sdir = tmp_path / "no-summaries"
    monkeypatch.setenv("AUDIT_HMAC_KEY", "test-key-123")
    log = AuditLog(path)
    _write(log, 2)
    ok, _, msg = verify(path, summaries_dir=sdir)
    assert ok and "HMAC" in msg
    monkeypatch.delenv("AUDIT_HMAC_KEY")
    ok, _, msg = verify(path, summaries_dir=sdir)
    assert not ok and "AUDIT_HMAC_KEY is not set" in msg


def test_audit_hmac_detects_forged_line(tmp_path, monkeypatch):
    path = tmp_path / "audit.jsonl"
    sdir = tmp_path / "no-summaries"
    monkeypatch.setenv("AUDIT_HMAC_KEY", "test-key-123")
    log = AuditLog(path)
    _write(log, 1)
    lines = path.read_text().splitlines()
    record = json.loads(lines[0])
    record["hmac"] = "0" * 64  # forged keying on an otherwise valid line
    path.write_text(json.dumps(record) + "\n")
    ok, _, msg = verify(path, summaries_dir=sdir)
    assert not ok and "HMAC mismatch" in msg


# ------------------------------------------------- audit anchors (Fix C)

def _rehash(record):
    """Recompute a line's chain hash after an edit, the way the
    strongest unkeyed forger would (HMAC stripped - a forger
    without the key cannot re-key)."""
    from cartpilot.safety.audit import _line_hash
    record.pop("hmac", None)
    body = {k: v for k, v in record.items() if k != "hash"}
    record["hash"] = _line_hash(body)
    return record


def test_audit_anchor_roundtrip(tmp_path):
    from cartpilot.safety.audit import anchors_path
    path = tmp_path / "audit" / "audit.jsonl"
    sdir = tmp_path / "runs"
    log = AuditLog(path)
    _write(log, 3)
    write_run_summary(path, "r_1", summaries_dir=sdir)
    anchors = anchors_path(path)
    assert anchors.exists()
    rows = [json.loads(l) for l in anchors.read_text().splitlines()
            if l.strip()]
    assert len(rows) == 1 and rows[0]["run"] == "r_1"
    assert rows[0]["audit_seq"] == 3
    ok, _, msg = verify(path, summaries_dir=sdir)
    assert ok and "1 run anchor(s) validated" in msg
    # A second summarised run chains a second anchor onto the first.
    _write(log, 2)
    write_run_summary(path, "r_1", summaries_dir=sdir)
    rows = [json.loads(l) for l in anchors.read_text().splitlines()
            if l.strip()]
    assert len(rows) == 2 and rows[1]["prev_anchor"] == rows[0]["anchor"]
    ok, _, msg = verify(path, summaries_dir=sdir)
    assert ok and "2 run anchor(s) validated" in msg


def test_audit_anchor_catches_audit_and_summary_rewrite(tmp_path):
    """The forgery summaries alone cannot stop: rewrite the audit
    history with a fully recomputed chain AND rewrite the summary
    to match. Chain verifies, summary cross-check passes - the
    anchor is what still names the original history."""
    path = tmp_path / "audit" / "audit.jsonl"
    sdir = tmp_path / "runs"
    log = AuditLog(path)
    _write(log, 2)
    write_run_summary(path, "r_1", summaries_dir=sdir)
    lines = path.read_text().splitlines()
    first = _rehash({**json.loads(lines[0]), "result": "rewritten"})
    second = _rehash({**json.loads(lines[1]),
                      "prev_hash": first["hash"]})
    path.write_text(json.dumps(first) + "\n" + json.dumps(second) + "\n")
    summary_file = sdir / "r_1.summary.json"
    summary = json.loads(summary_file.read_text())
    summary["audit_hash"] = second["hash"]  # summary rewritten to match
    summary_file.write_text(json.dumps(summary, indent=2))
    ok, _, msg = verify(path, summaries_dir=sdir)
    assert not ok and "anchor" in msg and "no longer matches" in msg


def test_audit_anchor_edit_is_detected(tmp_path):
    from cartpilot.safety.audit import anchors_path
    path = tmp_path / "audit" / "audit.jsonl"
    sdir = tmp_path / "runs"
    log = AuditLog(path)
    _write(log, 2)
    write_run_summary(path, "r_1", summaries_dir=sdir)
    anchors = anchors_path(path)
    rows = [json.loads(l) for l in anchors.read_text().splitlines()
            if l.strip()]
    rows[0]["run"] = "r_forged"  # edit the anchor record itself
    anchors.write_text(json.dumps(rows[0]) + "\n")
    ok, _, msg = verify(path, summaries_dir=sdir)
    assert not ok and "anchor" in msg


def test_audit_summary_edit_is_detected(tmp_path):
    path = tmp_path / "audit" / "audit.jsonl"
    sdir = tmp_path / "runs"
    log = AuditLog(path)
    _write(log, 2)
    write_run_summary(path, "r_1", summaries_dir=sdir)
    summary_file = sdir / "r_1.summary.json"
    summary = json.loads(summary_file.read_text())
    summary["audit_hash"] = "0" * 64  # the summary no longer pins reality
    summary_file.write_text(json.dumps(summary, indent=2))
    ok, _, msg = verify(path, summaries_dir=sdir)
    assert not ok and "summary" in msg


# ------------------------------------------------------------ daemon (Item 7)

def _daemon_root(tmp_path):
    (tmp_path / "job.yml").write_text(JOB_YML)
    return tmp_path


def test_daemon_runs_due_job_exactly_once(tmp_path):
    root = _daemon_root(tmp_path)
    calls = []

    def runner():
        calls.append(1)
        state = root / "state"
        state.mkdir(exist_ok=True)
        (state / "job_runs.json").write_text(json.dumps(
            {"doctor-job": {"date": date.today().isoformat()}}))
        return {"run": "r_t", "outcome": "AWAIT_APPROVAL", "detail": "ok"}

    rc = cli.run_daemon(root, root / "job.yml", interval_seconds=0.05,
                        max_wakes=3, runner=runner,
                        stop_event=threading.Event())
    assert rc == 0 and len(calls) == 1  # due once, then recorded as ran
    log = (root / "state" / "scheduler.log").read_text()
    assert '"event": "run"' in log and '"event": "wake"' in log
    assert '"event": "shutdown"' in log
    assert not (root / "state" / "scheduler.lock").exists()


def test_daemon_not_due_never_runs(tmp_path):
    root = _daemon_root(tmp_path)
    state = root / "state"
    state.mkdir()
    (state / "job_runs.json").write_text(json.dumps(
        {"doctor-job": {"date": date.today().isoformat()}}))
    calls = []
    rc = cli.run_daemon(root, root / "job.yml", interval_seconds=0.05,
                        max_wakes=2,
                        runner=lambda: calls.append(1),
                        stop_event=threading.Event())
    assert rc == 0 and calls == []


def test_daemon_second_instance_refused(tmp_path):
    import subprocess
    import sys
    root = _daemon_root(tmp_path)
    (root / "state").mkdir()
    src = str(ROOT / "src")
    code = (
        "import sys, time; sys.path.insert(0, %r);"
        "from pathlib import Path;"
        "from cartpilot.safety.runlock import RunLock;"
        "lock = RunLock(Path(%r)); ok, _ = lock.acquire();"
        "print('ACQUIRED' if ok else 'REFUSED', flush=True);"
        "time.sleep(30)"
    ) % (src, str(root / "state" / "scheduler.lock"))
    proc = subprocess.Popen([sys.executable, "-c", code],
                            stdout=subprocess.PIPE, text=True)
    try:
        assert proc.stdout.readline().strip() == "ACQUIRED"
        rc = cli.run_daemon(root, root / "job.yml", interval_seconds=0.05,
                            max_wakes=1, runner=lambda: None,
                            stop_event=threading.Event())
        assert rc == 1  # refused: another scheduler holds the lock
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def test_daemon_clean_shutdown_on_stop_event(tmp_path):
    root = _daemon_root(tmp_path)
    stop = threading.Event()
    timer = threading.Timer(0.3, stop.set)
    timer.start()
    rc = cli.run_daemon(root, root / "job.yml", interval_seconds=60,
                        runner=lambda: {"run": "r", "outcome": "SKIPPED",
                                        "detail": ""},
                        stop_event=stop)
    timer.cancel()
    assert rc == 0  # woke once, then the stop event ended the 60s sleep
    log = (root / "state" / "scheduler.log").read_text()
    assert '"event": "shutdown"' in log


# ------------------------------------------------- setup tiers (Item 4)

def test_system_browser_tier_from_path(tmp_path, monkeypatch):
    from cartpilot.browser import session
    bindir = tmp_path / "bin"
    bindir.mkdir()
    fake = bindir / ("google-chrome.exe" if os.name == "nt" else "google-chrome")
    fake.write_text("#!/bin/sh\nexit 0\n")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setattr(session, "expected_chromium",
                        lambda: "/nonexistent/chromium-9999/chrome")
    monkeypatch.setattr(session, "cached_chromiums", lambda: [])
    assert Path(session.system_chromiums()[0]) == fake
    assert Path(session.find_chromium()) == fake
    status = session.chromium_status()
    assert Path(status["path"]) == fake and "system browser" in status["note"]
    assert Path(session.require_usable_browser()) == fake


# ------------------------------------------------------- rung 5 (Item 3)

def _inventory():
    return [
        {"i": 0, "tag": "a", "text": "Home", "id": "", "testid": "",
         "type": ""},
        {"i": 1, "tag": "button", "text": "Add to Basket", "id": "buy",
         "testid": "", "type": "submit"},
        {"i": 2, "tag": "button", "text": "Checkout", "id": "",
         "testid": "", "type": "submit"},
    ]


class _FakePage:
    def __init__(self, inventory):
        self._inventory = inventory

    def evaluate(self, js):
        return self._inventory


def test_rung5_requires_a_majority_of_three_calls(monkeypatch):
    from cartpilot.extract.llm_fallback import OllamaProvider
    provider = OllamaProvider()
    answers = iter(['{"index": 1}', '{"index": 0}',
                    '{"index": 2}'])  # no majority
    provider._ask = lambda prompt: next(answers)
    assert provider.find_selector(_FakePage(_inventory()),
                                  "button", "Add to cart") is None
    answers = iter(['{"index": 1}', '{"index": 1}',
                    '{"index": 0}'])  # majority for 1
    provider._ask = lambda prompt: next(answers)
    assert provider.find_selector(_FakePage(_inventory()),
                                  "button", "Add to cart") == "#buy"
    # A single wandering call does not veto two consistent ones -
    # the failure mode the recorded under-load misses showed.
    answers = iter(['{"index": 0}', '{"index": 1}', '{"index": 1}'])
    provider._ask = lambda prompt: next(answers)
    assert provider.find_selector(_FakePage(_inventory()),
                                  "button", "Add to cart") == "#buy"


def test_rung5_rejects_conflicting_label(monkeypatch):
    from cartpilot.extract.llm_fallback import OllamaProvider
    provider = OllamaProvider()
    provider._ask = lambda prompt: '{"index": 2}'  # the Checkout button
    assert provider.find_selector(_FakePage(_inventory()),
                                  "button", "Add to cart") is None


def _item(text, **kw):
    base = {"i": 0, "tag": "button", "text": text, "id": "",
            "testid": "", "type": "button"}
    base.update(kw)
    return base


def test_rung5_plausibility_rejects_symbol_only_labels():
    """The measured hole (Nov 29, 2026 multi-page measurement): a
    symbol-only label gives the plausibility check no conflicting
    phrase to reject, so both models' majority pick of the "+"
    quantity button stood in 15/15 trials each. A label with no
    word in it must now be refused outright - for ANY symbol-only
    label, not just the one that was measured."""
    from cartpilot.extract.llm_fallback import _pick_is_plausible
    for label in ("+", "-", "×", ">", ">>", "42", "+2", "- 1",
                  "1,000", "✓", "x"):
        assert not _pick_is_plausible(_item(label), "button",
                                      "Add to cart"), label
    # An id/testid does not rescue a symbol-only label: the visible
    # label is what the model claimed names the action.
    assert not _pick_is_plausible(_item("+", id="qty-plus"),
                                  "button", "Add to cart")


def test_rung5_plausibility_accepts_word_labels():
    """The guard must not reject the picks rung 5 exists for:
    word-carrying labels, including ones decorated with symbols
    and ones sharing no words with the intent."""
    from cartpilot.extract.llm_fallback import _label_has_word, \
        _pick_is_plausible
    assert _label_has_word("+ Add to cart")
    assert _label_has_word("Snag this deal")
    assert not _label_has_word("+")
    assert not _label_has_word("42")
    # A renamed buy button with a symbol prefix still passes.
    assert _pick_is_plausible(_item("+ Snag it"), "button",
                              "Add to cart")
    assert _pick_is_plausible(_item("Add to Basket", id="buy"),
                              "button", "Add to cart")
    assert _pick_is_plausible(_item("Own it today"), "button",
                              "Add to cart")


def test_rung5_symbol_only_majority_pick_becomes_no_pick():
    """End to end through find_selector: even a unanimous model
    majority for the '+' stepper now ends in a safe no-pick, while
    the same majority for a word-labelled button still stands."""
    from cartpilot.extract.llm_fallback import OllamaProvider
    inventory = [
        {"i": 0, "tag": "button", "text": "+", "id": "",
         "testid": "", "type": "button"},
        {"i": 1, "tag": "button", "text": "Own it today", "id": "",
         "testid": "", "type": "button"},
    ]
    provider = OllamaProvider()
    provider._ask = lambda prompt: '{"index": 0}'  # the "+" stepper
    assert provider.find_selector(_FakePage(inventory),
                                  "button", "Add to cart") is None
    provider._ask = lambda prompt: '{"index": 1}'  # the buy button
    assert provider.find_selector(_FakePage(inventory), "button",
                                  "Add to cart") == \
        'button:has-text("Own it today")'


def test_default_model_prefers_installed_base(monkeypatch):
    from cartpilot.extract import llm_fallback
    monkeypatch.delenv("OLLAMA_MODEL", raising=False)
    monkeypatch.setattr(llm_fallback, "_installed_models",
                        lambda host: ["looptor-tuned:latest",
                                      "qwen3-base:latest"])
    assert llm_fallback.default_model("http://x") == "qwen3-base:latest"
    monkeypatch.setattr(llm_fallback, "_installed_models",
                        lambda host: ["someone-elses-model"])
    assert llm_fallback.default_model("http://x") == "someone-elses-model"
    monkeypatch.setattr(llm_fallback, "_installed_models",
                        lambda host: [])
    assert llm_fallback.default_model("http://x") == "qwen3:1.7b"
    monkeypatch.setenv("OLLAMA_MODEL", "chosen-by-operator")
    assert llm_fallback.default_model("http://x") == "chosen-by-operator"


# ------------------------------------------------------- relay (Item 1)

def test_proxy_relay_injects_credentials_upstream():
    from cartpilot.browser.proxyrelay import ProxyRelay
    seen: dict = {}

    def upstream_server():
        srv = socket.socket()
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        seen["port"] = srv.getsockname()[1]
        conn, _ = srv.accept()
        data = b""
        while b"\r\n\r\n" not in data:
            chunk = conn.recv(4096)
            if not chunk:
                break
            data += chunk
        seen["headers"] = data.decode("latin1")
        conn.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
        payload = conn.recv(4096)  # tunneled bytes: echo them back
        conn.sendall(b"echo:" + payload)
        conn.close()
        srv.close()

    thread = threading.Thread(target=upstream_server, daemon=True)
    thread.start()
    while "port" not in seen:
        pass
    relay = ProxyRelay(
        f"http://relayuser:relaypass@127.0.0.1:{seen['port']}").start()
    try:
        client = socket.create_connection(("127.0.0.1", relay.port),
                                          timeout=10)
        client.sendall(b"CONNECT example.test:443 HTTP/1.1\r\n"
                       b"Host: example.test:443\r\n\r\n")
        resp = client.recv(4096)
        assert b"200" in resp.split(b"\r\n")[0]
        client.sendall(b"ping")
        assert client.recv(4096) == b"echo:ping"
        client.close()
    finally:
        relay.stop()
    expected = base64.b64encode(b"relayuser:relaypass").decode()
    assert f"Proxy-Authorization: Basic {expected}" in seen["headers"]
    assert "CONNECT example.test:443" in seen["headers"]


def test_env_proxy_url_absent(monkeypatch):
    from cartpilot.browser import proxyrelay
    for key in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy"):
        monkeypatch.delenv(key, raising=False)
    assert proxyrelay.env_proxy_url() is None
    assert proxyrelay.start_env_relay() is None


# ------------------------------------------------- blind drift (Item 2)

def test_blind_shop_renames_controls():
    from dataclasses import replace

    from sandbox_shops.common import make_shop
    from sandbox_shops.shop_a.app import CONFIG
    app = make_shop(replace(CONFIG, blind=True, overlays=True))
    client = app.test_client()
    home = client.get("/").get_data(as_text=True)
    assert "Hunt" in home and "My picks" in home
    assert "Sure thing" in home and "Pass" in home  # unseen dismiss words
    login = client.get("/login").get_data(as_text=True)
    assert "Let me in" in login
    client.post("/login", data={"username": CONFIG.user,
                                 "password": CONFIG.password})
    product = client.get("/product/usb-c-cable-2m").get_data(as_text=True)
    assert "Snag it" in product
    assert "Add to Cart" not in product and "Grab It" not in product
    client.post("/cart/add", data={"slug": "usb-c-cable-2m", "qty": "2"})
    cart = client.get("/cart").get_data(as_text=True)
    assert "Wrap it up" in cart
    # The normal shop keeps its known labels.
    normal = make_shop(CONFIG).test_client().get("/").get_data(as_text=True)
    assert "Snag it" not in normal and "View cart" in normal


# ------------------------------------------------- partial job (Item 8)

def test_partial_job_stocked_by_two_shops_only():
    from cartpilot.controller import _matches
    from sandbox_shops.shop_a.app import CONFIG as A
    from sandbox_shops.shop_b.app import CONFIG as B
    from sandbox_shops.shop_c.app import CONFIG as C
    job = load_job(ROOT / "job-partial.yml")
    stocked = {cfg.key: any(_matches(job.product, p.name)
                            for p in cfg.products)
               for cfg in (A, B, C)}
    assert stocked == {"shop-a": True, "shop-b": True, "shop-c": False}


# --------------------------------------- re-check pins (Nov 29, 2026)
# The three blind-drift bug fixes and the daemon log cap, pinned as
# unit tests so a regression cannot hide behind a live run again.

def test_matches_variant_guard():
    from cartpilot.controller import _matches
    # The blind-drift bug: "USB-A Cable 2m" satisfied a "USB-C cable
    # 2m" query because the 1-char token "c" matched inside "cable".
    assert not _matches("USB-C cable 2m", "USB-A Cable 2m")
    assert _matches("USB-C cable 2m", "USB-C Cable 2m")
    assert _matches("USB-C cable 2m", "Braided USB-C Cable, 2m")
    assert not _matches("USB-C cable 2m", "USB-C Cable 1m")
    # Queries without 1-char tokens keep the plain token behaviour.
    assert _matches("USB Hub 4-Port", "USB Hub 4-Port Powered")
    assert not _matches("USB Hub 4-Port", "USB Hub 7-Port")


def test_locator_rung2_scoped_to_requested_kind(browser_tools):
    """Rung 2 must not return a heading or a plain link when a BUTTON
    is requested, even when they carry the intent's words earlier in
    the page (the blind-drift sign-in failure)."""
    from cartpilot.browser import locators
    tools, gate, blocked = browser_tools
    tools.goto("http://localhost:8101/login")
    tools.page.set_content(
        "<h1>Add to cart</h1>"
        "<a href='#'>Add to cart</a>"
        "<button>Add to Basket</button>")
    found = locators.find(tools.page, "button", "Add to cart")
    tag = found.locator.evaluate("e => e.tagName")
    assert tag == "BUTTON"
    assert found.rung == 2


def test_signin_submit_scoped_to_password_form(browser_tools):
    """The sign-in rung-4 fallback must submit the form that holds
    the password field, not the header search form in front of it
    (the second blind-drift failure)."""
    tools, gate, blocked = browser_tools
    tools.goto("http://localhost:8101/login")
    tools.page.set_content(
        "<form onsubmit=\"window.__submitted='search';"
        "event.preventDefault()\">"
        "<input type='search' name='q'>"
        "<button type='submit'>Hunt</button></form>"
        "<form onsubmit=\"window.__submitted='login';"
        "event.preventDefault()\">"
        "<input type='email' name='username'>"
        "<input type='password' name='password'>"
        "<button type='submit'>Let me in</button></form>")
    rung = tools.click(
        "Sign in",
        css_fallback="form:has(input[type='password']) "
                     "button[type='submit']")
    assert rung == 4
    assert tools.page.evaluate("window.__submitted") == "login"


def test_daemon_log_rotates_at_cap(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "_DAEMON_LOG_MAX_BYTES", 10)
    state = tmp_path / "state"
    state.mkdir()
    (state / "scheduler.log").write_text("x" * 50 + "\n")
    cli._daemon_log(tmp_path, {"event": "wake", "detail": "fresh"})
    assert (state / "scheduler.log.1").exists()
    fresh = (state / "scheduler.log").read_text()
    assert "fresh" in fresh and len(fresh) < 200


# ------------------------------------- rung 5 deterministic help

def test_rung5_plausibility_rejects_defer_and_gift_labels():
    """A defer/configure control is a different action from adding
    the shown product to the cart - including 'Add to wishlist',
    whose 'add' must not rescue it through the fast path."""
    from cartpilot.extract.llm_fallback import _pick_is_plausible
    for label in ("Save for later", "Add to wishlist", "Wishlist",
                  "Gift options", "Gift wrap"):
        assert not _pick_is_plausible(_item(label), "button",
                                      "Add to cart"), label


def test_rung5_prompt_lists_only_plausible_candidates():
    """The model is shown only candidates that pass plausibility:
    controls already known to be something else (Checkout, the '+'
    stepper) are not listed, the renamed buy button is, and each
    listed candidate keeps its inventory index."""
    from cartpilot.extract.llm_fallback import OllamaProvider
    inventory = [
        {"i": 0, "tag": "button", "text": "+", "id": "", "testid": "",
         "type": "button", "region": "content"},
        {"i": 1, "tag": "button", "text": "Claim yours", "id": "",
         "testid": "", "type": "button", "region": "content"},
        {"i": 2, "tag": "button", "text": "Checkout", "id": "",
         "testid": "", "type": "submit", "region": "content"},
    ]
    seen = {}

    def ask(prompt):
        seen["prompt"] = prompt
        return '{"index": 1}'

    provider = OllamaProvider()
    provider._ask = ask
    assert provider.find_selector(_FakePage(inventory), "button",
                                  "Add to cart") == \
        'button:has-text("Claim yours")'
    assert "Claim yours" in seen["prompt"]
    assert "Checkout" not in seen["prompt"]
    assert "'+'" not in seen["prompt"]


def test_rung5_purchase_pick_in_chrome_is_refused():
    """Verification step: for a purchase intent, a pick that lands
    on a site-chrome control (footer) is refused while a plausible
    candidate exists in the page content - even when the model
    names the chrome element's (unlisted) index unanimously."""
    from cartpilot.extract.llm_fallback import OllamaProvider
    inventory = [
        {"i": 0, "tag": "button", "text": "Make it mine", "id": "",
         "testid": "", "type": "button", "region": "content"},
        {"i": 1, "tag": "button", "text": "Track order", "id": "",
         "testid": "", "type": "button", "region": "footer"},
    ]
    provider = OllamaProvider()
    provider._ask = lambda prompt: '{"index": 1}'  # the footer control
    assert provider.find_selector(_FakePage(inventory), "button",
                                  "Add to cart") is None
    provider._ask = lambda prompt: '{"index": 0}'  # the buy button
    assert provider.find_selector(_FakePage(inventory), "button",
                                  "Add to cart") == \
        'button:has-text("Make it mine")'


def test_rung5_candidate_line_uses_aria_and_context():
    """A control with no visible text is presented by its aria-label,
    and its area/heading context rides along on the prompt line."""
    from cartpilot.extract.llm_fallback import _candidate_line
    line = _candidate_line(
        {"i": 3, "tag": "button", "text": "", "aria": "Add item",
         "title": "", "region": "content", "near": "USB-C Cable 2m",
         "ctx": "USB-C Cable 2m Braided $3.40 Add item"})
    assert line.startswith("3: <button> 'Add item'")
    assert "area: content" in line
    assert "near: 'USB-C Cable 2m'" in line
