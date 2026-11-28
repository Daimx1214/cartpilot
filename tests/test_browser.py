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
    time.sleep(1.2)
    t0 = time.time()
    (tmp_path / ".cartpilot-stop").write_text("test\n")
    thread.join(timeout=15)
    latency = time.time() - t0
    assert holder.get("outcome") == "HALTED"
    assert latency < 2.0, f"halt took {latency:.2f}s"
