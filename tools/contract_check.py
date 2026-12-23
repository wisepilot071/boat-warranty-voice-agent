"""Read-only check of a real business service against the adapter. It never books and never raises a ticket.

Set BOAT_API_BASE_URL, BOAT_AUTH_SECRET_REF (for example env:BOAT_TOKEN), CHECK_PHONE and CHECK_PINCODE for a test customer you are allowed to use.
"""

from __future__ import annotations

import asyncio
import os
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

from boat_agent.config import _secret
from boat_agent.services import D2CHttp


async def main() -> int:
    need = [k for k in ("BOAT_API_BASE_URL", "BOAT_AUTH_SECRET_REF", "CHECK_PHONE", "CHECK_PINCODE") if not os.environ.get(k)]
    if need:
        print("Set first:", ", ".join(need))
        return 2
    token = _secret(os.environ, "BOAT_AUTH_SECRET_REF")
    if not token:
        print("BOAT_AUTH_SECRET_REF does not resolve to a value.")
        return 2
    api = D2CHttp(os.environ["BOAT_API_BASE_URL"], token, today=lambda: datetime.now(ZoneInfo("Asia/Kolkata")).date())
    bad = 0

    def show(name: str, out: object, ok: bool) -> None:
        nonlocal bad
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name}: kind={getattr(out, 'kind', '?')} code={getattr(out, 'code', '')}")

    wrong = await api.verify_customer(os.environ["CHECK_PHONE"], "000000")
    show("wrong pincode is refused", wrong, not wrong.ok or not wrong.data.get("verified"))
    who = await api.verify_customer(os.environ["CHECK_PHONE"], os.environ["CHECK_PINCODE"])
    show("verify_customer", who, who.ok)
    for o in who.data.get("orders", []) if who.ok else []:
        got = await api.get_order_status(o["order_id"])
        show("get_order_status", got, got.ok)
        cover = await api.check_warranty(o["order_id"], "no_sound")
        show("check_warranty", cover, cover.kind in {"ok", "rejected"})
    slots = await api.get_pickup_slots(os.environ["CHECK_PINCODE"])
    show("get_pickup_slots", slots, slots.kind in {"ok", "rejected"})
    print("book_replacement and raise_ticket were not called.")
    return int(bool(bad))


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
