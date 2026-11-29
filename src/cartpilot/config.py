"""Configuration: .env loading and the B1 job file.

The job file is the ONLY instruction source for a run. It is validated
with pydantic; an invalid job is refused before the browser opens.
"""
from __future__ import annotations

import os
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, field_validator

SUPPORTED_RANK_BY = ("landed_cost_per_unit",)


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


class Job(BaseModel):
    job: str
    product: str
    quantity: int
    schedule: str = "weekly"
    suppliers: list[SupplierCfg]
    criteria: Criteria = Criteria()
    limits: Limits = Limits()
    safety: SafetyCfg = SafetyCfg()
    llm: dict = Field(default_factory=lambda: {"provider": "mock"})
    browser: dict = Field(default_factory=lambda: {"provider": "local",
                                                   "headless": True})


def load_job(path: Path) -> Job:
    data = yaml.safe_load(Path(path).read_text())
    return Job(**data)
