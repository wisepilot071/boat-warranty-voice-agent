"""Operator commands: the transaction kill switch and the list of actions people must settle."""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime

from .redact import ref
from .store import Store


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m boat_agent.admin", description=__doc__)
    p.add_argument("command", choices=["status", "stop-writes", "allow-writes", "unresolved", "settle"])
    p.add_argument("--id", help="settle: action id")
    p.add_argument("--result", choices=["confirmed", "rejected"], help="settle: what a person proved in the source system")
    p.add_argument("--reference", help="settle: the reference found in the source system")
    a = p.parse_args(argv)
    store = Store(os.environ.get("GATEWAY_DB", "var/gateway.db"))
    try:
        if a.command in {"stop-writes", "allow-writes"}:
            store.set_flag("kill_switch", "on" if a.command == "stop-writes" else "off")
            store.audit("operator", a.command)
        if a.command == "settle":
            row = next((r for r in store.actions(status=("unknown", "manual")) if r["id"] == a.id), None)
            if not row or not a.result or (a.result == "confirmed" and not a.reference):
                print("Give an unresolved --id, a --result, and the --reference when confirmed.")
                return 2
            store.advance(a.id, a.result, reference=a.reference, reason="settled_by_staff")
            store.audit("operator", "settled", action=a.id, result=a.result)
        if a.command == "unresolved":
            for r in store.actions(status=("reserved", "dispatched", "unknown", "manual")):
                print(json.dumps({"id": r["id"], "kind": r["kind"], "object": ref(str(r["object_key"])), "status": r["status"], "attempts": r["attempts"],
                                  "since": datetime.fromtimestamp(r["created_at"]).isoformat(timespec="seconds")}))  # fmt: skip
            return 0
        print(f"New bookings and tickets are {'STOPPED' if store.flag('kill_switch') == 'on' else 'allowed if ENABLE_LIVE_WRITES is on'}.")
        return 0
    finally:
        store.close()


if __name__ == "__main__":
    raise SystemExit(main())
