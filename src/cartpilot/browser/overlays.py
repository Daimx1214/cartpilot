"""B6 - Overlay handler. Cookie banners, newsletter modals and popups are
dismissed BEFORE each interaction, and every dismissal is recorded - an
agent that clicks through a modal it never mentioned is not trustworthy.

Safety contract (this module never clicks anything itself): the caller
supplies `click(locator, description)`, which must route through the
safety gate like every other action - kill switch checked first, audit
line written. Only controls that match a known dismiss pattern (ARIA
role + dismiss word, or visible dismiss text) are ever clicked. There
is deliberately NO "first button in the container" fallback: an overlay
whose dismiss control cannot be identified is recorded as SEEN and
left in place, never guessed at.
"""
from __future__ import annotations

from ..errors import KillSwitchError

OVERLAY_SELECTORS = [
    "[class*='cookie']", "[id*='cookie']", "[class*='consent']",
    "[role='dialog']", "[class*='modal']", "[class*='newsletter']",
    "[class*='popup']", "[id*='popup']",
]
DISMISS_WORDS = ["accept", "accept all", "got it", "ok", "close",
                 "no thanks", "dismiss", "×", "x"]


def _find_dismiss(box):
    """Return (locator, word) for a KNOWN dismiss control, else None."""
    for word in DISMISS_WORDS:
        try:
            btn = box.get_by_role("button", name=word, exact=False)
            if btn.count() and btn.first.is_visible():
                return btn.first, word
        except Exception:
            continue
        try:
            btn = box.get_by_text(word, exact=False)
            if btn.count() and btn.first.is_visible():
                return btn.first, word
        except Exception:
            continue
    return None


def dismiss_overlays(page, click) -> tuple[list[str], list[str]]:
    """Dismiss visible overlays via the caller's gated click.

    Returns (dismissed, seen): descriptions of overlays that were
    dismissed, and of overlays that were seen but had no identifiable
    dismiss control (left in place, recorded by the caller).
    Stacked overlays are the norm (a modal over a cookie banner):
    repeat the pass until a full sweep dismisses nothing new.
    """
    dismissed: list[str] = []
    seen: list[str] = []
    for _round in range(3):
        before = len(dismissed)
        _dismiss_once(page, click, dismissed, seen)
        if len(dismissed) == before:
            break
    return dismissed, seen


def _dismiss_once(page, click, dismissed: list[str],
                  seen: list[str]) -> None:
    for selector in OVERLAY_SELECTORS:
        try:
            boxes = page.locator(selector)
            for i in range(min(boxes.count(), 3)):
                box = boxes.nth(i)
                if not box.is_visible():
                    continue
                text = " ".join((box.inner_text() or "").split())[:80]
                desc = f"{selector}: {text}"
                found = _find_dismiss(box)
                if found is None:
                    if desc not in seen and desc not in dismissed:
                        seen.append(desc)
                    continue
                locator, word = found
                try:
                    click(locator, f"{desc} [dismiss: {word}]")
                except KillSwitchError:
                    raise
                except Exception:
                    if desc not in seen:
                        seen.append(desc + " (dismiss click failed)")
                    continue
                dismissed.append(desc)
                if desc in seen:
                    seen.remove(desc)
                try:
                    page.wait_for_timeout(250)
                except Exception:
                    pass
        except KillSwitchError:
            raise
        except Exception:
            continue
