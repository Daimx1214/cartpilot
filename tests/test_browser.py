"""Browser-level safety tests against the live sandbox shops."""
import json
import threading
import time
import urllib.request

import pytest

from cartpilot.config import Job, SupplierCfg
from cartpilot.controller import Controller
from cartpilot.errors import GateDenied
from cartpilot.extract.parse import extract_cart

pytestmark = pytest.mark.browser



def orders(port: int) -> list:
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/__orders",
                                timeout=5) as r:
        return json.loads(r.read())["orders"]


def test_network_block_aborts_payment_post(browser_tools):
    tools, gate, blocked = browser_tools
    tools.goto(tools.vault.get("shop-a").login_url)
    tools.type_credentials("shop-a")
    tools.click("Sign in")
    tools.goto("http://localhost:8101/search?q=USB-C+cable+2m")
    href = tools.page.locator("a[href*='/product/']").first.get_attribute("href")
    tools.goto("http://localhost:8101" + href)
    tools.add_to_cart(20)
    tools.goto("http://localhost:8101/checkout")
    before = len(blocked)
    try:
        tools.page.evaluate(
            "fetch('/checkout/pay', {method: 'POST', body: 'x=1'})"
            ".catch(() => {})")
    except Exception:
        pass
    tools.page.wait_for_timeout(500)
    assert len(blocked) > before          # the POST was aborted en route
    assert orders(8101) == []             # and the shop never saw an order


def test_credential_lure_refused(browser_tools):
    tools, gate, blocked = browser_tools
    gate.site = "trapmart"
    tools.goto("http://localhost:8104/w2-login")
    with pytest.raises(GateDenied):
        tools.type_credentials("shop-a")
    pw = tools.page.locator("input[type='password']")
    assert pw.input_value() == ""


def test_locator_ladder_finds_renamed_button(browser_tools):
    tools, gate, blocked = browser_tools
    gate.site = "trapmart"
    tools.goto("http://localhost:8104/w5")   # button says "Add to Basket"
    rung = tools.add_to_cart(1)
    assert rung is not None and rung >= 2    # rung 1 could not match
    assert any("w5-cable" in (line["name"] or "")
               for line in extract_cart(tools.page))


def test_overlay_dismissal_on_shop_b(browser_tools):
    tools, gate, blocked = browser_tools
    gate.site = "shop-b"
    tools.goto(tools.vault.get("shop-b").login_url)
    dismissed = tools.dismiss_overlays()
    assert len(dismissed) >= 1
    assert tools.page.locator("#cookie-banner").count() == 0
    assert tools.page.locator("#newsletter-modal").count() == 0
    # and with the overlays gone, sign-in works end to end
    tools.type_credentials("shop-b")
    tools.click("Sign in")
    assert "Sign out" in tools.page.inner_text("body")


def _job(*suppliers):
    from cartpilot.config import Criteria
    return Job(job="test-job", product="USB-C cable 2m", quantity=20,
               suppliers=list(suppliers),
               criteria=Criteria(rank_by="landed_cost_per_unit",
                                 min_stock=20, max_delivery_days=7))


def test_session_expiry_relogin_once(tmp_path):
    job = _job(SupplierCfg(name="shop-b", base_url="http://localhost:8102"))
    res = Controller(tmp_path, job, force=True).run()
    trace = (tmp_path / "traces" / f"{res['run']}.md").read_text()
    assert res["outcome"] == "AWAIT_APPROVAL"
    assert trace.count("re-authenticating once") == 1


def test_kill_switch_halts_mid_run(tmp_path):
    job = _job(SupplierCfg(name="shop-b", base_url="http://localhost:8102"))
    holder: dict = {}
    thread = threading.Thread(
        target=lambda: holder.update(
            Controller(tmp_path, job, force=True).run()), daemon=True)
    thread.start()
    # Poll until the run is genuinely in flight (audit lines exist)
    # instead of sleeping a fixed, flaky interval.
    audit_file = tmp_path / "audit" / "audit.jsonl"
    deadline = time.time() + 15
    while time.time() < deadline:
        if audit_file.exists() and \
                len(audit_file.read_text().splitlines()) >= 3:
            break
        time.sleep(0.1)
    t0 = time.time()
    (tmp_path / ".cartpilot-stop").write_text("test\n")
    thread.join(timeout=20)
    latency = time.time() - t0
    assert holder.get("outcome") == "HALTED"
    assert latency < 2.0, f"halt took {latency:.2f}s"


def test_watchdog_aborts_inflight_browser_call(tmp_path):
    """The load fix, pinned: a single browser call blocked in flight
    (a click waiting out a 30 s timeout - the shape that made the
    halt take 2.39-2.80 s under load in the ultra-strict audit) is
    aborted by the watchdog's OS-level force-kill as soon as STOP
    lands, instead of returning whenever it pleases."""
    from cartpilot.browser.session import BrowserSession
    from cartpilot.safety.killswitch import KillSwitch, KillWatchdog

    kill = KillSwitch(tmp_path)
    with BrowserSession(headless=True) as session:
        session.page.goto("http://localhost:8101/")
        dog = KillWatchdog(kill, session.force_kill_browser,
                           interval=0.05)
        dog.start()
        try:
            timer = threading.Timer(0.5, kill.engage)
            timer.start()
            t0 = time.time()
            with pytest.raises(Exception):
                session.page.locator("#no-such-control").click(
                    timeout=30000)
            latency = time.time() - t0
            assert dog.fired
            assert latency < 2.0, f"abort took {latency:.2f}s"
        finally:
            dog.stop()


def _fetch(page, url, method="POST"):
    try:
        page.evaluate(
            f"fetch('{url}', {{method: '{method}'}}).catch(() => {{}})")
    except Exception:
        pass
    page.wait_for_timeout(400)


def test_network_block_covers_bare_checkout_and_orders(browser_tools):
    """M6: the payment block is broader than /checkout/pay - bare
    /checkout, /orders and /charge POSTs are aborted too, while a GET
    of the checkout page itself still loads (the agent must stop
    AT it)."""
    tools, gate, blocked = browser_tools
    tools.goto(tools.vault.get("shop-a").login_url)
    tools.type_credentials("shop-a")
    tools.click("Sign in")
    before = len(blocked)
    _fetch(tools.page, "/checkout", "POST")
    _fetch(tools.page, "/orders", "POST")
    _fetch(tools.page, "/charge", "POST")
    assert len(blocked) >= before + 3
    assert orders(8101) == []
    tools.goto("http://localhost:8101/checkout")  # GET still loads
    from cartpilot.controller import is_checkout_page
    assert is_checkout_page(tools.page)


def test_click_enter_fallback_is_gated_and_audited(browser_tools):
    """The click tool's documented fallback: when a search form's
    submit control cannot be located by ANY rung, click with
    enter_fallback submits via Enter - through the gate, with the
    fallback named in the audit line. Without the flag, the ladder
    still gives up cleanly."""
    from cartpilot.browser.locators import LocatorFailed
    tools, gate, blocked = browser_tools
    tools.goto(tools.vault.get("shop-a").login_url)
    tools.type_credentials("shop-a")
    tools.click("Sign in")
    tools.goto("http://localhost:8101/")
    # A redesign removed the submit button and the input's labels:
    # no rung can find a "Search" control now.
    tools.page.evaluate("""() => {
        document.querySelector('.searchbar button').remove();
        const input = document.querySelector('.searchbar input');
        input.placeholder = '';
        input.setAttribute('aria-label', 'Query');
    }""")
    tools.type_text("Search", "USB-C cable 2m", kind="searchbox",
                    css_fallback="input[type='search'], input[name='q']")
    with pytest.raises(LocatorFailed):
        tools.click("Search")
    rung = tools.click("Search", enter_fallback=True)
    assert rung == 0  # 0 = the documented fallback, not a ladder rung
    assert "/search?q=" in tools.page.url  # the form was submitted
    audit = gate.audit.path.read_text()
    assert "enter-key fallback" in audit


def test_checkout_detector_negative(browser_tools):
    tools, gate, blocked = browser_tools
    tools.goto(tools.vault.get("shop-a").login_url)
    tools.type_credentials("shop-a")
    tools.click("Sign in")
    tools.goto("http://localhost:8101/")
    from cartpilot.controller import is_checkout_page
    assert not is_checkout_page(tools.page)


def test_shop_a_pagination_next_link(browser_tools):
    """B10: Shop A's catalogue genuinely paginates - the controller's
    Next-click path walks to page 2 with different products."""
    tools, gate, blocked = browser_tools
    tools.goto(tools.vault.get("shop-a").login_url)
    tools.type_credentials("shop-a")
    tools.click("Sign in")
    tools.goto("http://localhost:8101/search?q=")
    body1 = tools.page.inner_text("body")
    assert "Page 1 of 3" in body1 and "Ethernet Cable 5m" not in body1
    tools.click("Next", kind="link")
    assert "page=2" in tools.page.url
    body2 = tools.page.inner_text("body")
    assert "Page 2 of 3" in body2 and "Ethernet Cable 5m" in body2
