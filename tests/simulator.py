"""ISOLATED TEST SIMULATOR of the documented D2C contract. Never imported by product code.

It stands in for the assignment API so the real HTTP adapter can be exercised at the transport boundary.
A pass here is not proof of a boAt or class-API integration.
"""

from __future__ import annotations

import asyncio
import copy
import json
from typing import Any

import httpx

_O = lambda oid, product, model, status="delivered", till="2027-06-09", **k: {  # noqa: E731
    "order_id": oid, "product": product, "model": model, "status": status, "price_inr": 1499, "warranty_till": till, "delivered_on": "2026-06-10" if status == "delivered" else None, **k}  # fmt: skip
CUSTOMERS: dict[str, dict[str, Any]] = {
    "9200000301": {"name": "Aditi Menon", "pincode": "560102", "orders": [_O("BOAT-482301", "wireless earbuds", "Airdopes 141"), _O("BOAT-482302", "bluetooth speaker", "Stone 352", till="2026-11-01")]},
    "9200000302": {"name": "Rajesh Nair", "pincode": "400053", "orders": [_O("BOAT-482303", "headphones", "Rockerz 450")]},
    "9200000303": {"name": "Pooja Iyer", "pincode": "110017", "orders": [_O("BOAT-482304", "smartwatch", "Wave Call 2", "in_transit", expected_delivery="2026-12-26"), _O("BOAT-482307", "bluetooth speaker", "Stone 1200", "cancelled", cancelled_on="2026-12-15")]},
    "9200000304": {"name": "Imran Shaikh", "pincode": "500081", "orders": [_O("BOAT-482305", "wireless earbuds", "Airdopes 161")]},
    "9200000305": {"name": "Karan Bhatia", "pincode": "799001", "orders": [_O("BOAT-482306", "neckband", "Rockerz 255 Pro Plus")]},
    "9200000450": {"name": "Demo Test", "pincode": "560001", "orders": [_O("BOAT-482308", "wireless earbuds", "Airdopes 141")]},
}  # fmt: skip
_W = {"morning": "10 AM to 1 PM", "afternoon": "1 PM to 5 PM", "evening": "5 PM to 8 PM"}
SLOTS = [(d, s) for d, names in (("2026-12-24", ("morning", "afternoon", "evening")), ("2026-12-26", ("afternoon",)), ("2026-12-28", ("morning", "evening"))) for s in names]
ISSUES = {"no_sound", "not_charging", "bluetooth_pairing", "battery_drain", "physical_damage", "water_damage"}
TOKEN = "simulator-token"


class Simulator:
    def __init__(self) -> None:
        self.customers = copy.deepcopy(CUSTOMERS)
        self.slots = list(SLOTS)
        self.replacements: dict[str, dict[str, Any]] = {"BOAT-482305": {"replacement_id": "RPL-1731", "order_id": "BOAT-482305", "issue": "no_sound", "pickup_date": "2026-12-24", "slot": "morning", "pickup_window": _W["morning"]}}
        self.tickets: list[dict[str, Any]] = []
        self.log: list[tuple[str, dict[str, Any]]] = []
        self.auth: list[str | None] = []
        self.script: dict[str, list[Any]] = {}
        self.delay: dict[str, float] = {}

    def fault(self, op: str, *steps: Any) -> None:
        """Queue behaviours: an httpx.Response, an exception, 'commit_then_drop', or None for normal."""
        self.script.setdefault(op, []).extend(steps)

    def calls(self, op: str | None = None) -> list[dict[str, Any]]:
        return [a for n, a in self.log if op in (None, n)]

    def ops(self) -> list[str]:
        return [n for n, _ in self.log]

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    async def handle(self, req: httpx.Request) -> httpx.Response:
        op = {"customers": "verify", "orders": "order", "warranty": "warranty", "pickup-slots": "slots", "replacements": "book", "tickets": "ticket"}[req.url.path.rsplit("/", 1)[-1]]
        args = json.loads(req.content) if req.content else dict(req.url.params)
        self.log.append((op, args))
        self.auth.append(req.headers.get("authorization"))
        wait = self.delay.get(op, 0.0)
        if wait:
            await asyncio.sleep(wait)
        step = self.script[op].pop(0) if self.script.get(op) else None
        if step == "commit_then_drop":
            getattr(self, "_slots_op" if op == "slots" else op)(args)
            raise httpx.ReadTimeout("response lost", request=req)
        if isinstance(step, Exception):
            raise step
        if isinstance(step, httpx.Response):
            return step
        if callable(step):
            return step(args)
        if req.headers.get("authorization") != f"Bearer {TOKEN}":
            return err(401, "UNAUTHORIZED")
        return getattr(self, "_slots_op" if op == "slots" else op)(args)

    def _find(self, order_id: str) -> dict[str, Any] | None:
        return next((o for c in self.customers.values() for o in c["orders"] if o["order_id"] == order_id), None)

    def verify(self, a: dict[str, Any]) -> httpx.Response:
        if a["phone"] == "9200000500":
            return err(500, "UPSTREAM_ERROR")
        c = self.customers.get(a["phone"])
        if c is None:
            return err(404, "CUSTOMER_NOT_FOUND")
        if c["pincode"] != a["pincode"]:
            return httpx.Response(200, json={"verified": False, "message": "The pincode does not match."})
        return httpx.Response(200, json={"verified": True, "phone": a["phone"], **c, "message": "Thank you."})

    def order(self, a: dict[str, Any]) -> httpx.Response:
        o = self._find(a["order_id"])
        return httpx.Response(200, json=o) if o else err(404, "ORDER_NOT_FOUND")

    def warranty(self, a: dict[str, Any]) -> httpx.Response:
        if a["issue"] not in ISSUES:
            return httpx.Response(422, json={"error": "BAD_REQUEST", "field": "issue", "message": "bad issue"})
        o = self._find(a["order_id"])
        if o is None:
            return err(404, "ORDER_NOT_FOUND")
        if a["order_id"] in self.replacements:
            return httpx.Response(409, json={"error": "REPLACEMENT_EXISTS", **self.replacements[a["order_id"]], "message": "A replacement is already open."})
        reason = "not_delivered" if o["status"] != "delivered" else "warranty_expired" if o["warranty_till"] < "2026-12-23" else "not_covered" if a["issue"] in {"water_damage", "physical_damage"} else "in_warranty"
        return httpx.Response(200, json={"order_id": a["order_id"], "issue": a["issue"], "eligible": reason == "in_warranty", "reason": reason, "warranty_till": o["warranty_till"], "message": "Checked."})

    def slots_(self) -> list[dict[str, str]]:
        return [{"date": d, "slot": s, "window": _W[s]} for d, s in self.slots]

    def _slots_op(self, a: dict[str, Any]) -> httpx.Response:
        ok = a["pincode"] != "799001"
        return httpx.Response(200, json={"pincode": a["pincode"], "serviceable": ok, "slots": self.slots_() if ok else [], "message": "Options."})

    def book(self, a: dict[str, Any]) -> httpx.Response:
        if a["order_id"] in self.replacements:
            return httpx.Response(409, json={"error": "REPLACEMENT_EXISTS", **self.replacements[a["order_id"]]})
        if (a["pickup_date"], a["slot"]) not in self.slots:
            return httpx.Response(409, json={"error": "SLOT_NOT_AVAILABLE", "available": self.slots_()})
        r = {"replacement_id": f"RPL-{6400 + len(self.replacements) - 1}", **a, "pickup_window": _W[a["slot"]]}
        self.replacements[a["order_id"]] = r
        return httpx.Response(201, json={"created": True, **r, "message": "Done."})

    def ticket(self, a: dict[str, Any]) -> httpx.Response:
        if a.get("reason") not in {"damaged_on_arrival", "wrong_item", "refund_request", "angry_customer", "other"}:
            return httpx.Response(422, json={"error": "BAD_REQUEST", "field": "reason"})
        t = {"ticket_id": f"TKT-{2393 + len(self.tickets)}", **a, "priority": "P1" if a["reason"] in {"damaged_on_arrival", "angry_customer"} else "P2", "callback": "within 4 hours"}
        self.tickets.append(t)
        return httpx.Response(201, json={"created": True, **t, "message": "Raised."})


def err(status: int, code: str) -> httpx.Response:
    return httpx.Response(status, json={"error": code, "message": code.lower()})
