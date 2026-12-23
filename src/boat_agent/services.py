"""Typed business port, the documented D2C HTTP contract and a disabled binding.

Every response is validated field by field. HTTP 200 alone never counts as a business success.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Literal, Protocol

import httpx

Kind = Literal["ok", "not_found", "rejected", "invalid_input", "auth", "forbidden", "rate_limited", "unavailable", "unknown", "malformed", "contradictory", "disabled"]  # fmt: skip
TICKET_REASONS = ("damaged_on_arrival", "wrong_item", "refund_request", "angry_customer", "other")


@dataclass(frozen=True)
class Outcome:
    kind: Kind
    code: str = ""
    data: dict[str, Any] = field(default_factory=dict)
    retry_after: float | None = None

    @property
    def ok(self) -> bool:
        return self.kind == "ok"


class BusinessPort(Protocol):
    async def verify_customer(self, phone: str, pincode: str) -> Outcome: ...
    async def get_order_status(self, order_id: str) -> Outcome: ...
    async def check_warranty(self, order_id: str, issue: str) -> Outcome: ...
    async def get_pickup_slots(self, pincode: str) -> Outcome: ...
    async def book_replacement(self, order_id: str, issue: str, pickup_date: str, slot: str) -> Outcome: ...
    async def raise_ticket(self, phone: str, reason: str, summary: str, order_id: str | None) -> Outcome: ...


class Unbound:
    """Used when no approved contract is configured. Never fabricates a result."""

    async def _off(self, *_: Any) -> Outcome:
        return Outcome("disabled", "NOT_CONFIGURED")

    verify_customer = get_order_status = check_warranty = get_pickup_slots = book_replacement = raise_ticket = _off


_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_REF = {"replacement": re.compile(r"RPL-\d{3,10}"), "ticket": re.compile(r"TKT-\d{3,10}")}
_ORDER = re.compile(r"[A-Z]{2,8}-\d{4,12}")
_WINDOW = re.compile(r"\d{1,2}(?::\d{2})? ?(?:AM|PM) to \d{1,2}(?::\d{2})? ?(?:AM|PM)")
_CALLBACK = re.compile(r"(?:within|in) \d{1,3} (?:minutes?|hours?|working hours?|days?|working days?)", re.I)
_DENIAL = re.compile(r"not (?:eligible|covered)|expired|cannot be replaced|no longer covered", re.I)
_SLOT_NAMES = {"morning", "afternoon", "evening"}
_STATUSES = {"delivered", "in_transit", "cancelled", "delayed", "returned"}


def _is_date(v: Any) -> bool:
    if not isinstance(v, str) or not _DATE.fullmatch(v):
        return False
    try:
        date.fromisoformat(v)
    except ValueError:
        return False
    return True


def _short(v: Any, limit: int = 80) -> str:
    """Display text from the service, reduced to a plain label. Never an instruction."""
    return re.sub(r"[^\w\s.,'&+()/-]", "", v)[:limit].strip() if isinstance(v, str) else ""


def _label(v: Any, words: int, limit: int = 40) -> str:
    """A product or person name only. Anything after a sentence break, or longer than a name, is dropped."""
    out = re.split(r"[.,:;!?](?:\s|$)", _short(v, 200))[0].strip()
    return out if 0 < len(out) <= limit and len(out.split()) <= words else ""


def _order(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict) or not isinstance(raw.get("order_id"), str) or not _ORDER.fullmatch(raw["order_id"]):
        return None
    model = _label(raw.get("model"), 5) or _label(raw.get("product"), 4) or "product"
    out: dict[str, Any] = {"order_id": raw["order_id"], "model": model, "product": _label(raw.get("product"), 4)}
    out["status"] = raw["status"] if raw.get("status") in _STATUSES else "unknown"
    for k in ("delivered_on", "warranty_till", "expected_delivery", "cancelled_on"):
        out[k] = raw[k] if _is_date(raw.get(k)) else None
    return out


def _existing(body: dict[str, Any]) -> dict[str, Any]:
    """Details of an already open replacement, from fields first and the message only as a fallback."""
    msg = body.get("message") if isinstance(body.get("message"), str) else ""
    rid = body.get("replacement_id") or body.get("existing_replacement_id")
    if not (isinstance(rid, str) and _REF["replacement"].fullmatch(rid)):
        m = re.search(r"R\s?P\s?L[\s-]*((?:\d\s?){3,10})", str(msg))
        rid = "RPL-" + re.sub(r"\s", "", m.group(1)) if m else None
    slot = body.get("slot") if body.get("slot") in _SLOT_NAMES else None
    if slot is None:
        found = [s for s in _SLOT_NAMES if re.search(rf"\b{s}\b", str(msg), re.I)]
        slot = found[0] if len(found) == 1 else None
    day = body.get("pickup_date") if _is_date(body.get("pickup_date")) else None
    day_text = None
    if day is None:
        m2 = re.search(r"\b(\d{1,2}) (January|February|March|April|May|June|July|August|September|October|November|December)\b", str(msg))
        day_text = f"{m2.group(1)} {m2.group(2)}" if m2 else None
    win = body.get("pickup_window")
    return {"replacement_id": rid, "pickup_date": day, "pickup_day_text": day_text, "slot": slot,
            "window": win if isinstance(win, str) and _WINDOW.fullmatch(win) else None,
            "order_id": body.get("order_id"), "issue": body.get("issue") if isinstance(body.get("issue"), str) else None}  # fmt: skip


class D2CHttp:
    """The six documented operations over HTTPS. Credentials stay in this process."""

    def __init__(self, base_url: str, token: str, *, today: Any, read_timeout: float = 10.0, write_timeout: float = 15.0,
                 transport: httpx.AsyncBaseTransport | None = None) -> None:  # fmt: skip
        self._today = today
        self._read = read_timeout
        self._write = write_timeout
        self._http = httpx.AsyncClient(
            base_url=base_url.rstrip("/"), headers={"Authorization": f"Bearer {token}"}, transport=transport, follow_redirects=False,
            limits=httpx.Limits(max_connections=50),
        )  # fmt: skip

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _call(self, method: str, path: str, args: dict[str, Any], *, write: bool) -> Outcome:
        try:
            r = await self._http.request(
                method, path, params=None if write else args, json=args if write else None, timeout=self._write if write else self._read)  # fmt: skip
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout):
            return Outcome("unavailable", "NOT_SENT")
        except httpx.HTTPError:
            return Outcome("unknown" if write else "unavailable", "NO_RESPONSE")
        if len(r.content) > 200_000:
            return Outcome("unknown" if write else "malformed", "TOO_LARGE")
        try:
            body = r.json()
        except ValueError:
            body = None
        if not isinstance(body, dict):
            return Outcome("unknown" if write or r.status_code >= 500 and write else "unavailable" if r.status_code >= 500 else "malformed", "NOT_JSON")
        code = body["error"] if isinstance(body.get("error"), str) and re.fullmatch(r"[A-Z_]{3,40}", body["error"]) else ""
        s = r.status_code
        if s in (200, 201):
            return Outcome("ok", code, body)
        if s == 202:  # accepted for later is not done
            return Outcome("unknown" if write else "malformed", "QUEUED")
        if s == 401:
            return Outcome("auth", code or "UNAUTHORIZED")
        if s == 403:
            return Outcome("forbidden", code)
        if s == 404:
            return Outcome("not_found", code, {}) if code.endswith("_NOT_FOUND") else Outcome("unavailable", "NO_ROUTE")
        if s in (400, 422):
            f = body.get("field")
            return Outcome("invalid_input", code, {"field": f if isinstance(f, str) and f.isidentifier() else None})
        if s == 409:
            return Outcome("rejected", code, body)
        if s == 429:
            ra = r.headers.get("retry-after", "")
            return Outcome("rate_limited", code, retry_after=float(ra) if ra.isdigit() else None)
        if s == 503 and code == "PACK_NOT_RELEASED":
            return Outcome("unavailable", code)
        return Outcome("unknown" if write else "unavailable", code or f"HTTP_{s}")

    async def verify_customer(self, phone: str, pincode: str) -> Outcome:
        o = await self._call("GET", "/d2c/customers", {"phone": phone, "pincode": pincode}, write=False)
        if not o.ok:
            return o
        b = o.data
        if b.get("verified") is False:
            return Outcome("ok", "NOT_VERIFIED", {"verified": False})
        if b.get("verified") is not True or not isinstance(b.get("orders"), list):
            return Outcome("malformed", "VERIFY_SHAPE")
        if str(b.get("phone", phone)) != phone or str(b.get("pincode", pincode)) != pincode:
            return Outcome("contradictory", "WRONG_SUBJECT")
        orders = [x for x in map(_order, b["orders"]) if x]
        if len(orders) != len(b["orders"]):
            return Outcome("malformed", "ORDER_SHAPE")
        return Outcome("ok", "VERIFIED", {"verified": True, "name": _label(b.get("name"), 5, 60), "pincode": pincode, "orders": orders})

    async def get_order_status(self, order_id: str) -> Outcome:
        o = await self._call("GET", "/d2c/orders", {"order_id": order_id}, write=False)
        if not o.ok:
            return o
        order = _order(o.data)
        if order is None:
            return Outcome("malformed", "ORDER_SHAPE")
        return Outcome("ok", "", order) if order["order_id"] == order_id else Outcome("contradictory", "WRONG_ORDER")

    async def check_warranty(self, order_id: str, issue: str) -> Outcome:
        o = await self._call("GET", "/d2c/warranty", {"order_id": order_id, "issue": issue}, write=False)
        if o.kind == "rejected":
            return Outcome("rejected", o.code, _existing(o.data) if o.code == "REPLACEMENT_EXISTS" else {})
        if not o.ok:
            return o
        b = o.data
        eligible, reason, till = b.get("eligible"), b.get("reason"), b.get("warranty_till")
        if not isinstance(eligible, bool) or not isinstance(reason, str):
            return Outcome("malformed", "WARRANTY_SHAPE")
        if b.get("order_id") != order_id or b.get("issue", issue) != issue:
            return Outcome("contradictory", "WRONG_CLAIM")
        expired = isinstance(till, str) and _is_date(till) and date.fromisoformat(till) < self._today()
        if eligible != (reason == "in_warranty") or (eligible and (expired or _DENIAL.search(str(b.get("message", ""))))):
            return Outcome("contradictory", "FIELDS_DISAGREE")
        return Outcome("ok", "", {"eligible": eligible, "reason": reason, "warranty_till": till if _is_date(till) else None})

    async def get_pickup_slots(self, pincode: str) -> Outcome:
        o = await self._call("GET", "/d2c/pickup-slots", {"pincode": pincode}, write=False)
        if not o.ok:
            return o
        b = o.data
        if not isinstance(b.get("serviceable"), bool) or not isinstance(b.get("slots"), list) or str(b.get("pincode", pincode)) != pincode:
            return Outcome("malformed", "SLOTS_SHAPE")
        return self._slots(b["slots"], serviceable=b["serviceable"])

    def _slots(self, raw: list[Any], *, serviceable: bool) -> Outcome:
        slots = []
        for x in raw:
            if not (isinstance(x, dict) and _is_date(x.get("date")) and x.get("slot") in _SLOT_NAMES and isinstance(x.get("window"), str) and _WINDOW.fullmatch(x["window"])):
                return Outcome("malformed", "SLOT_SHAPE")
            if date.fromisoformat(x["date"]) >= self._today():
                slots.append({"date": x["date"], "slot": x["slot"], "window": x["window"]})
        if slots and not serviceable:
            return Outcome("contradictory", "UNSERVICEABLE_WITH_SLOTS")
        return Outcome("ok", "", {"serviceable": serviceable, "slots": sorted(slots, key=lambda s: (s["date"], ("morning", "afternoon", "evening").index(s["slot"])))})

    async def book_replacement(self, order_id: str, issue: str, pickup_date: str, slot: str) -> Outcome:
        want = {"order_id": order_id, "issue": issue, "pickup_date": pickup_date, "slot": slot}
        o = await self._call("POST", "/d2c/replacements", dict(want), write=True)
        if o.kind == "rejected":
            return Outcome("rejected", o.code, _existing(o.data) if o.code == "REPLACEMENT_EXISTS" else {})
        if not o.ok:
            return o
        b = o.data
        rid, win = b.get("replacement_id"), b.get("pickup_window")
        if b.get("created") is False:
            return Outcome("rejected", o.code or "NOT_CREATED")
        if b.get("created") is not True or not isinstance(rid, str) or not _REF["replacement"].fullmatch(rid):
            return Outcome("unknown", "NO_PROOF")
        if any(b.get(k) != v for k, v in want.items()):
            return Outcome("contradictory", "BOOKED_DIFFERENTLY", {"replacement_id": rid})
        return Outcome("ok", "", {**want, "replacement_id": rid, "window": win if isinstance(win, str) and _WINDOW.fullmatch(win) else None})

    async def raise_ticket(self, phone: str, reason: str, summary: str, order_id: str | None) -> Outcome:
        args = {"phone": phone, "reason": reason, "summary": summary} | ({"order_id": order_id} if order_id else {})
        o = await self._call("POST", "/d2c/tickets", args, write=True)
        if not o.ok:
            return o
        b = o.data
        tid, cb = b.get("ticket_id"), b.get("callback")
        if b.get("created") is not True or not isinstance(tid, str) or not _REF["ticket"].fullmatch(tid):
            return Outcome("unknown", "NO_PROOF")
        if b.get("reason", reason) != reason or str(b.get("phone", phone)) != phone:
            return Outcome("contradictory", "TICKET_DIFFERS", {"ticket_id": tid})
        return Outcome("ok", "", {"ticket_id": tid, "callback": cb if isinstance(cb, str) and _CALLBACK.fullmatch(cb.strip()) else None,
                                  "priority": b.get("priority") if b.get("priority") in ("P1", "P2", "P3") else None})  # fmt: skip
