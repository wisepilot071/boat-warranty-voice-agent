"""Environment configuration. Production refuses to start on any fixture or unapproved binding."""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, time
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
_DENY_HOST = ("fixture.invalid", "localhost", "127.0.0.1", "::1", "0.0.0.0", "testserver")  # noqa: S104
_DENY_PART = ("mesa", "fixture", "mock", "simulator", "example.", ".invalid", ".test", ".local", "railway.app", "ngrok", "trycloudflare")
BOLNA_IPS = ("13.203.39.153", "13.126.9.249", "13.202.133.53")


class ConfigError(RuntimeError):
    pass


@dataclass(frozen=True)
class Policy:
    """Versioned business bindings. Anything unapproved stays off."""

    version: str
    approved: bool
    brand_name: str | None
    agent_name: str
    expires: str | None
    max_verify_failures: int
    transfer_hours: dict[str, str]
    transfer_days: tuple[int, ...]
    transfer_holidays: tuple[str, ...]
    public_number: str | None
    raw: dict[str, Any] = field(repr=False, default_factory=dict)

    @classmethod
    def load(cls, path: Path) -> Policy:
        p = json.loads(path.read_text(encoding="utf-8"))
        t = p.get("transfer") or {}
        return cls(p["version"], bool(p.get("approved_by") and p.get("approved_on")), p.get("brand_name"), p["agent_name"], p.get("expires_on"),
                   int(p["max_verification_failures"]), dict(t.get("hours") or {}), tuple(t.get("days") or ()), tuple(t.get("holidays") or ()),
                   p.get("public_support_number"), p)  # fmt: skip

    def staffed(self, now: datetime) -> bool:
        if not self.transfer_hours or now.weekday() not in self.transfer_days or now.date().isoformat() in self.transfer_holidays:
            return False
        return time.fromisoformat(self.transfer_hours["open"]) <= now.time() < time.fromisoformat(self.transfer_hours["close"])


@dataclass(frozen=True)
class Settings:
    env: str
    boat_base_url: str | None
    boat_token: str | None = field(repr=False)
    gateway_token: str | None = field(repr=False)
    policy: Policy
    db_path: str = "var/gateway.db"
    writes_enabled: bool = False
    transfer_destination: str | None = field(default=None, repr=False)
    timezone: ZoneInfo = field(default_factory=lambda: ZoneInfo("Asia/Kolkata"))
    webhook_ips: tuple[str, ...] = BOLNA_IPS
    trusted_proxy: bool = False
    tenant: str = "boat-in"
    commit_hold_s: float = 0.6
    filler_after_s: float = 2.0
    offer_ttl_s: float = 240.0
    chars_per_second: float = 18.0
    llm_key: str | None = field(default=None, repr=False)
    llm_model: str = "gemini-3.1-flash-lite"
    llm_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai"

    @property
    def live(self) -> bool:
        return self.env == "production"


def _flag(v: str | None) -> bool:
    return (v or "").strip().lower() in {"1", "true", "yes", "on"}


def _secret(env: Mapping[str, str], ref_name: str) -> str | None:
    """BOAT_AUTH_SECRET_REF names where the credential lives: 'env:NAME' or 'file:/run/secrets/x'."""
    ref = env.get(ref_name)
    if not ref:
        return None
    scheme, _, rest = ref.partition(":")
    if scheme == "env" and rest:
        return env.get(rest) or None
    if scheme == "file" and rest:
        p = Path(rest)
        return p.read_text(encoding="utf-8").strip() if p.is_file() else None
    raise ConfigError(f"{ref_name} must be a reference such as env:NAME or file:/path, never the secret itself")


def load(env: Mapping[str, str] | None = None) -> Settings:
    e = os.environ if env is None else env
    name = e.get("APP_ENV", "staging")
    if name not in {"local", "staging", "production"}:
        raise ConfigError("APP_ENV must be local, staging or production")
    policy = Policy.load(Path(e.get("POLICY_FILE") or ROOT / "config" / f"policy.{'production' if name == 'production' else 'staging'}.json"))
    s = Settings(
        env=name, boat_base_url=e.get("BOAT_API_BASE_URL") or None, boat_token=_secret(e, "BOAT_AUTH_SECRET_REF"),
        gateway_token=_secret(e, "GATEWAY_TOKEN_REF"), policy=policy, db_path=e.get("GATEWAY_DB", "var/gateway.db"),
        writes_enabled=_flag(e.get("ENABLE_LIVE_WRITES")), transfer_destination=e.get("TRANSFER_DESTINATION") or None,
        trusted_proxy=_flag(e.get("TRUST_PROXY_HEADERS")), llm_key=e.get("GEMINI_API_KEY") or None if _flag(e.get("ENABLE_LLM_INTERPRETER")) else None,
    )  # fmt: skip
    problems = validate(s)
    if problems:
        raise ConfigError("Refusing to start: " + "; ".join(problems))
    return s


def validate(s: Settings) -> list[str]:
    out = []
    if not s.gateway_token or len(s.gateway_token) < 32:
        out.append("GATEWAY_TOKEN_REF must resolve to a secret of at least 32 characters")
    if s.boat_base_url:
        u = urlsplit(s.boat_base_url)
        host = (u.hostname or "").lower()
        if u.username or u.password or u.query:
            out.append("BOAT_API_BASE_URL must not carry credentials or a query")
        if s.env != "local" and u.scheme != "https":
            out.append("BOAT_API_BASE_URL must use https")
        if s.live and (host in _DENY_HOST or any(p in host for p in _DENY_PART)):
            out.append("production points at a class, fixture or tunnel host")
        if not s.boat_token:
            out.append("BOAT_AUTH_SECRET_REF does not resolve")
    if s.live:
        if not s.boat_base_url:
            out.append("production has no approved business endpoint")
        if not s.policy.approved:
            out.append("the production policy file has no approver")
        if not s.policy.brand_name:
            out.append("no approved brand identity")
        if s.policy.expires and s.policy.expires < datetime.now(s.timezone).date().isoformat():
            out.append("the policy has expired")
        if not s.transfer_destination:
            out.append("no staffed transfer destination")
        if s.llm_key and not s.policy.raw.get("llm_interpreter_approved"):
            out.append("the optional language-model interpreter is not approved for production")
    return out
