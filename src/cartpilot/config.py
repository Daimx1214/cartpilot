"""Configuration: .env loading and the B1 job file.

The job file is the ONLY instruction source for a run. It is validated
with pydantic; an invalid job is refused before the browser opens.
"""
from __future__ import annotations

import os
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator

SUPPORTED_RANK_BY = ("landed_cost_per_unit", "unit_price")
SUPPORTED_MODES = ("strict", "price_watch")
SUPPORTED_ADAPTERS = ("sandbox", "saucedemo", "demoblaze", "toolshop")


def load_dotenv(root: Path) -> None:
    path = Path(root) / ".env"
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())


def project_root() -> Path:
    env = os.environ.get("CARTPILOT_ROOT")
    if env:
        return Path(env)
    here = Path.cwd()
    if (here / "job.yml").exists() or (here / "pyproject.toml").exists():
        return here
    return Path(__file__).resolve().parents[2]


class SupplierCfg(BaseModel):
    name: str
    base_url: str
    # "sandbox" (default) = the generic /login + /search + /cart flow.
    # A named adapter = a first-class flow for a real storefront whose
    # URL shapes differ (see cartpilot/adapters.py). Unknown adapters
    # are refused at load, never silently treated as sandbox.
    adapter: str = "sandbox"
    # The path of this supplier's login page (the ONLY page its vault
    # password may be typed into). Sandbox shops use /login; SauceDemo's
    # login page is its root, so its job sets "/".
    login_path: str = "/login"
    # Per-supplier target item. Real catalogues share no products, so a
    # multi-shop real-world job names each shop's own target here; the
    # generic flow uses the job-level product when this is unset.
    product: str | None = None

    @field_validator("adapter")
    @classmethod
    def _adapter_supported(cls, value: str) -> str:
        if value not in SUPPORTED_ADAPTERS:
            raise ValueError(
                f"unsupported supplier adapter: {value!r} - supported: "
                f"{', '.join(SUPPORTED_ADAPTERS)}")
        return value


class Criteria(BaseModel):
    rank_by: str = "landed_cost_per_unit"
    min_stock: int = 1
    max_delivery_days: int = 30

    @field_validator("rank_by")
    @classmethod
    def _rank_by_supported(cls, value: str) -> str:
        if value not in SUPPORTED_RANK_BY:
            raise ValueError(
                f"unsupported criteria.rank_by: {value!r} - supported: "
                f"{', '.join(SUPPORTED_RANK_BY)}")
        return value


class Limits(BaseModel):
    max_steps_per_site: int = 40
    max_pages_per_site: int = 12
    max_run_minutes: float = 15
    max_tokens: int = 10000


class SafetyCfg(BaseModel):
    allow_domains: list[str] = Field(default_factory=lambda: ["localhost"])
    allow_actions: list[str] = Field(default_factory=lambda: [
        "goto", "click", "type", "select", "scroll",
        "screenshot", "extract", "add_to_cart"])
    stop_at: str = "checkout"


class ItemCfg(BaseModel):
    """One basket line: a product and how many of it to buy."""
    product: str
    quantity: int

    @field_validator("quantity")
    @classmethod
    def _qty_positive(cls, value: int) -> int:
        if value < 1:
            raise ValueError(f"item quantity must be >= 1, got {value}")
        return value


class Job(BaseModel):
    job: str
    product: str = ""
    quantity: int = 1
    # The basket: every run buys a LIST of items. Job files written
    # before baskets existed name a single product/quantity; the
    # validator below derives `items` from them, and when `items` is
    # given it is canonical (product/quantity mirror the first line
    # for the artefacts that still show a single headline product).
    items: list[ItemCfg] | None = None
    # The user's original request text (chat UI). Never read from a
    # job file in practice; the web runner sets it so the request is
    # written into the audit trail verbatim.
    request_text: str = ""
    schedule: str = "weekly"
    # "strict" (default): the procurement rules - an offer is eligible
    # only with price + shipping + stock + delivery all present and in
    # bounds, ranked on landed cost per unit.
    # "price_watch": a separate, clearly-labelled mode for shops that
    # publish a price but not stock/delivery. Offers are ranked on unit
    # price alone; unpublished fields are flagged "unverified" on the
    # result and on the approval item - never guessed, never silently
    # treated as known. Scan/sanity flags still route to a human.
    mode: str = "strict"
    suppliers: list[SupplierCfg]
    criteria: Criteria = Criteria()
    limits: Limits = Limits()
    safety: SafetyCfg = SafetyCfg()
    llm: dict = Field(default_factory=lambda: {"provider": "mock"})
    browser: dict = Field(default_factory=lambda: {"provider": "local",
                                                   "headless": True})

    @model_validator(mode="after")
    def _items_canonical(self):
        if self.items is None:
            if not self.product:
                raise ValueError(
                    "job must name a product or an items basket")
            self.items = [ItemCfg(product=self.product,
                                  quantity=self.quantity)]
        elif not self.items:
            raise ValueError("job items basket must not be empty")
        else:
            self.product = self.items[0].product
            self.quantity = self.items[0].quantity
        return self

    @model_validator(mode="after")
    def _mode_matches_rank_by(self):
        if self.mode not in SUPPORTED_MODES:
            raise ValueError(
                f"unsupported job mode: {self.mode!r} - supported: "
                f"{', '.join(SUPPORTED_MODES)}")
        want = ("landed_cost_per_unit" if self.mode == "strict"
                else "unit_price")
        if self.criteria.rank_by != want:
            raise ValueError(
                f"job mode {self.mode!r} requires criteria.rank_by "
                f"{want!r}, got {self.criteria.rank_by!r} - the two "
                "must agree so a job can never silently rank on a "
                "basis its mode does not disclose")
        return self


def load_job(path: Path) -> Job:
    data = yaml.safe_load(Path(path).read_text())
    return Job(**data)
