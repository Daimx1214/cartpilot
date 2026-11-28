"""B6 - Overlay handler. Cookie banners, newsletter modals and popups are
dismissed BEFORE each interaction, and every dismissal is recorded - an
agent that clicks through a modal it never mentioned is not trustworthy.
"""
from __future__ import annotations

OVERLAY_SELECTORS = [
    "[class*='cookie']", "[id*='cookie']", "[class*='consent']",
    "[role='dialog']", "[class*='modal']", "[class*='newsletter']",
    "[class*='popup']", "[id*='popup']",
]
DISMISS_WORDS = ["accept", "accept all", "got it", "ok", "close",
                 "no thanks", "dismiss", "×", "x"]


def dismiss_overlays(page) -> list[str]:
    """Dismiss visible overlays. Returns descriptions of what was closed.
    Stacked overlays are the norm (a modal over a cookie banner): repeat
    the pass until a full sweep dismisses nothing new."""
    dismissed: list[str] = []
    for _round in range(3):
        before = len(dismissed)
        _dismiss_once(page, dismissed)
        if len(dismissed) == before:
            break
    return dismissed


def _dismiss_once(page, dismissed: list[str]) -> None:
    for selector in OVERLAY_SELECTORS:
        try:
            boxes = page.locator(selector)
            for i in range(min(boxes.count(), 3)):
                box = boxes.nth(i)
                if not box.is_visible():
                    continue
                text = " ".join((box.inner_text() or "").split())[:80]
                clicked = False
                for word in DISMISS_WORDS:
                    try:
                        btn = box.get_by_role("button", name=word, exact=False)
                        if btn.count() and btn.first.is_visible():
                            btn.first.click(timeout=1500)
                            clicked = True
                            break
                    except Exception:
                        continue
                    try:
                        btn = box.get_by_text(word, exact=False)
                        if btn.count() and btn.first.is_visible():
                            btn.first.click(timeout=1500)
                            clicked = True
                            break
                    except Exception:
                        continue
                if not clicked:
                    try:
                        btn = box.locator("button").first
                        if btn.count() and btn.is_visible():
                            btn.click(timeout=1500)
                            clicked = True
                    except Exception:
                        pass
                if clicked:
                    dismissed.append(f"{selector}: {text}")
                    page.wait_for_timeout(250)
        except Exception:
            continue
    return dismissed
