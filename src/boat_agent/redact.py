"""Redaction for logs, audit rows and CRM free text."""

from __future__ import annotations

import hashlib
import re
from typing import Any

_PRIVATE = {"phone", "pincode", "name", "order_id", "ticket_id", "replacement_id", "reference", "text", "summary", "authorization", "api_token", "address", "email"}  # fmt: skip
_DIGITS = re.compile(r"\d[\d\s\-]{3,}\d")
_BEARER = re.compile(r"(?i)(bearer\s+)\S+")
_REF = re.compile(r"\b(BOAT|RPL|TKT)[-\s]?[\d\s]{3,}\b", re.I)
_EMAIL = re.compile(r"\S+@\S+")


def text(value: str) -> str:
    value = _BEARER.sub(r"\1[redacted]", value)
    value = _EMAIL.sub("[email]", value)
    value = _REF.sub(lambda m: f"{m.group(1).upper()}-[redacted]", value)
    return _DIGITS.sub("[number]", value)


def fields(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: "[redacted]" if k.lower() in _PRIVATE and v else fields(v) for k, v in value.items()}
    if isinstance(value, list):
        return [fields(v) for v in value]
    return text(value) if isinstance(value, str) else value


def ref(value: str) -> str:
    """Stable, non-reversible correlation label."""
    return hashlib.sha256(value.encode()).hexdigest()[:12]
