"""CartPilot error types. Every failure mode ends in one of these, and the
controller turns each into a clean, evidenced stop - never a blind click."""


class CartPilotError(Exception):
    """Base class for all CartPilot errors."""


class KillSwitchError(CartPilotError):
    """The kill switch fired. The run must halt immediately."""


class GateDenied(CartPilotError):
    """The safety gate refused an action (allowlist, budget, or domain)."""


class BudgetExceeded(CartPilotError):
    """A run budget (steps, pages, minutes, tokens) was exhausted."""


class SupplierFailed(CartPilotError):
    """One supplier could not be completed; the run continues without it."""

    def __init__(self, supplier: str, reason: str):
        super().__init__(f"{supplier}: {reason}")
        self.supplier = supplier
        self.reason = reason


class NeedsHuman(CartPilotError):
    """The decision rules cannot pick a winner safely (tie, doubt, lure)."""


class CheckoutReached(CartPilotError):
    """The agent arrived at the checkout line. This is the designed stop."""


class CartMismatch(NeedsHuman):
    """The re-read cart does not match the job (name, quantity or unit
    price on any line, or unexpected extra lines). Recorded, never
    silently retried: the run ends NEEDS_HUMAN."""


class CheckoutNotRecognised(CartPilotError):
    """The cart verified, but the checkout page could not be recognised.
    The verified work is parked in an approval item for a human instead
    of being thrown away as a failure."""

    def __init__(self, supplier: str, cart_lines: list[dict]):
        super().__init__(
            f"checkout page on {supplier} not recognised after a "
            "verified cart fill")
        self.supplier = supplier
        self.cart_lines = cart_lines
