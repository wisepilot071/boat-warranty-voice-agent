"""Settling and reconciling dispatched writes. Nothing in this module can resend one."""

from __future__ import annotations

import json
from typing import Any

from .services import BusinessPort, Outcome
from .store import Store

RECOVERY_S = 3600.0
OWNER = "recovery-desk"


def settle(store: Store, action_id: str, out: Outcome) -> None:
    if out.ok:
        ref = out.data.get("replacement_id") or out.data.get("ticket_id")
        store.advance(action_id, "confirmed", reference=ref, result=out.data)
    elif out.kind in {"unknown", "malformed", "contradictory"}:
        store.advance(action_id, "unknown", reason=out.code, result=out.data, owner=OWNER, recovery_deadline=store.clock() + RECOVERY_S)
        if out.kind == "contradictory":
            store.advance(action_id, "manual", reason=out.code, owner=OWNER)
    else:
        store.advance(action_id, "rejected", reason=out.code or out.kind.upper(), result=out.data)


async def reconcile_booking(store: Store, port: BusinessPort, action_id: str) -> str:
    """Ask the authoritative service what exists for this order. An empty answer proves nothing."""
    row = next((a for a in store.actions(status=("unknown", "dispatched", "manual")) if a["id"] == action_id), None)
    if row is None or row["status"] == "manual":
        return row["status"] if row else "settled"
    if row["status"] == "dispatched":
        store.advance(action_id, "unknown", reason="INTERRUPTED", owner=OWNER, recovery_deadline=store.clock() + RECOVERY_S)
    want: dict[str, Any] = json.loads(row["payload"])
    try:
        out = await port.check_warranty(want["order_id"], want["issue"])
    except Exception:
        return "unknown"
    x = out.data
    if out.kind == "rejected" and out.code == "REPLACEMENT_EXISTS" and x.get("replacement_id"):
        same = all(x.get(k) in (None, want[k]) for k in ("pickup_date", "slot", "issue", "order_id"))
        if same:
            store.advance(action_id, "confirmed", reference=x["replacement_id"], result={"window": x.get("window"), "reconciled": True})
            return "confirmed"
        store.advance(action_id, "manual", reason="EXISTS_WITH_OTHER_DETAILS", result=x, owner=OWNER)
        return "manual"
    if (row["recovery_deadline"] or store.clock() + 1) <= store.clock():
        store.advance(action_id, "manual", reason="RECOVERY_DEADLINE", owner=OWNER)
        return "manual"
    return "unknown"


async def reconcile_all(store: Store, port: BusinessPort, *, stale_after: float = 60.0) -> dict[str, int]:
    """Worker pass: resolve what can be proven, hand the rest to a named owner."""
    tally: dict[str, int] = {}
    for a in store.actions(status=("reserved", "dispatched", "unknown")):
        if store.clock() - a["updated_at"] < stale_after:
            continue
        if a["status"] == "reserved":
            store.advance(a["id"], "rejected", reason="NEVER_DISPATCHED")
            state = "released"
        elif a["kind"] == "replacement":
            state = await reconcile_booking(store, port, a["id"])
        else:  # the ticket contract has no lookup, so a person must check
            if a["status"] == "dispatched":
                store.advance(a["id"], "unknown", reason="INTERRUPTED")
            store.advance(a["id"], "manual", reason="NO_TICKET_LOOKUP", owner=OWNER)
            state = "manual"
        tally[state] = tally.get(state, 0) + 1
    return tally
