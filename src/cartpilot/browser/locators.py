"""B5 - The locator fallback ladder. Real pages rename and move their
buttons; a single brittle selector is how browser agents die. Every
interaction tries the rungs in order and logs which rung worked:

  1. ARIA role + accessible name
  2. Visible-text synonyms (case-insensitive)
  3. Label / placeholder / test-id
  4. CSS structure near a known anchor (caller-supplied)
  5. LLM fallback - the provider picks one element from a numbered
     inventory of the page's interactive elements; the pick is
     schema-validated and turned back into a selector by CODE, which
     still performs the action. Every rung-5 use is audit-logged by
     the tool layer before the action runs. (Mock provider: no rung 5.)
  6. Give up cleanly - raise with a snapshot of the visible text
"""
from __future__ import annotations

from dataclasses import dataclass

BUTTON_SYNONYMS = {
    "add to cart": ["add to cart", "add to basket", "put in cart",
                    "add item", "grab it", "buy now", "add"],
    "checkout": ["checkout", "check out", "proceed to checkout"],
    "search": ["search", "go", "find"],
    "sign in": ["sign in", "log in", "login"],
    "view cart": ["view cart", "cart", "basket"],
    "save for later": ["save for later", "wishlist", "watchlist",
                       "save item"],
    "gift options": ["gift options", "gift wrap"],
}
ROLE_FOR_KIND = {"button": "button", "link": "link", "input": "textbox",
                 "searchbox": "searchbox", "select": "combobox"}


class LocatorFailed(Exception):
    def __init__(self, name: str, visible_text: str):
        super().__init__(f"could not locate '{name}'")
        self.name = name
        self.visible_text = visible_text


@dataclass
class Found:
    locator: object
    rung: int


def _visible(locator) -> bool:
    try:
        return locator.count() > 0 and locator.first.is_visible()
    except Exception:
        return False


def find(page, kind: str, name: str, *, css_fallback: str | None = None,
         llm_fallback=None) -> Found:
    """Walk the ladder for an element. kind: button|link|input|searchbox|select."""
    key = name.strip().lower()
    role = ROLE_FOR_KIND.get(kind, "button")

    # Rung 1 - ARIA role + accessible name
    try:
        loc = page.get_by_role(role, name=name, exact=False)
        if _visible(loc):
            return Found(loc.first, 1)
    except Exception:
        pass

    # Rung 2 - visible text synonyms. For buttons and links the text
    # search is scoped to elements of that kind: an unscoped search
    # happily matches a heading or a navigation link that merely
    # CONTAINS the words (blind-drift mode proved it: a renamed
    # "Let me in" submit button lost to the page's own "Sign in"
    # heading/link text, and the click went nowhere).
    # Anchors styled as buttons (class contains "btn", the
    # Bootstrap convention) count as buttons: real shops build buy
    # controls that way (DemoBlaze's Add-to-cart is an <a class=
    # "btn btn-success">), while plain navigation anchors and
    # headings stay out of scope.
    scope = {"button": "button, input[type='submit'], "
                       "input[type='button'], [role='button'], "
                       "a[class*='btn']",
             "link": "a, [role='link']"}.get(kind)
    for synonym in BUTTON_SYNONYMS.get(key, [key]):
        try:
            loc = (page.locator(scope).get_by_text(synonym, exact=False)
                   if scope else
                   page.get_by_text(synonym, exact=False))
            if _visible(loc):
                return Found(loc.first, 2)
        except Exception:
            continue

    # Rung 3 - label / placeholder / test-id
    for factory in (lambda: page.get_by_placeholder(name, exact=False),
                    lambda: page.get_by_label(name, exact=False),
                    lambda: page.get_by_test_id(name.lower().replace(" ", "-"))):
        try:
            loc = factory()
            if _visible(loc):
                return Found(loc.first, 3)
        except Exception:
            continue

    # Rung 4 - caller-supplied CSS near a known anchor
    if css_fallback:
        try:
            loc = page.locator(css_fallback)
            if _visible(loc):
                return Found(loc.first, 4)
        except Exception:
            pass

    # Rung 5 - LLM fallback: a schema-validated selector, nothing more.
    # The provider may only return a plain CSS/text selector produced
    # from its element inventory - no scripts, no URLs, no chains.
    if llm_fallback is not None:
        try:
            selector = llm_fallback(page, kind, name)
        except Exception:
            selector = None
        if selector and isinstance(selector, str) and \
                len(selector) <= 200 and \
                not any(bad in selector.lower() for bad in
                        ("javascript", "url(", "expression(", "<", ">")) and \
                (selector[0].isalpha() or
                 selector.startswith(("[", ".", "#", "text=", "css="))):
            try:
                loc = page.locator(selector)
                if _visible(loc):
                    return Found(loc.first, 5)
            except Exception:
                pass

    # Rung 6 - give up cleanly, with evidence of what was on the page
    try:
        visible = page.inner_text("body")[:2000]
    except Exception:
        visible = ""
    raise LocatorFailed(name, visible)
