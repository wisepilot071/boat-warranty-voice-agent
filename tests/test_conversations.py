"""Versioned text conversations through the real HTTP endpoint. Text simulation only, never audio evidence."""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Any

import pytest

from tests.harness import World
from tests.simulator import CUSTOMERS

CASES = [json.loads(x) for x in (Path(__file__).parent / "data" / "conversations.jsonl").read_text(encoding="utf-8").splitlines()]
PIN = {k[-3:]: (k, v["pincode"]) for k, v in CUSTOMERS.items()}
PRIVATE = [c["name"].split()[0] for c in CUSTOMERS.values()]
MODELS = ["Airdopes 141", "Airdopes 161", "Stone 352", "Rockerz 450", "Wave Call 2", "Stone 1200", "Rockerz 255"]


def expand(turns: list[str]) -> list[str]:
    out: list[str] = []
    for t in turns:
        out += PIN[t[1:]] if t.startswith("@") else [t]
    return out


def invariants(w: World, log: list[dict[str, Any]], sim: Any) -> None:
    for n, t in enumerate(log):
        a = t["agent"]
        assert not re.search(r"[*#`{}<>\[\]]|https?:|_|\bAPI\b|\bJSON\b", a), a
        assert not re.search(r"\b(RPL|TKT|BOAT)[- ]?\d", a), f"unspaced reference: {a}"
        assert a.count("?") <= 1, f"more than one question: {a}"
        if re.search(r"replacement is booked|book हो गया", a):
            assert any(x["kind"] == "replacement" and x["status"] == "confirmed" for x in w.actions()), a
        said = " ".join(x["caller"] for x in log[: n + 1])
        if not t["verified"]:
            assert not any(p in a for p in PRIVATE), a
            assert not any(m in a for m in MODELS if m.lower() not in said.lower()), a


@pytest.mark.parametrize("case", CASES, ids=[f"{c['id']}-{c['v']}" for c in CASES])
def test_conversation(world: World, covers: Any, case: dict[str, Any]) -> None:
    async def go() -> Any:
        c = world.call()
        for t in expand(case["turns"]):
            await c.say(t)
            c.log[-1]["verified"] = c.state.get("verified", False)
        return c

    c = asyncio.run(go())
    x, sim = case["x"], world.sim
    trace = "\n".join(f"  {t['caller']!r} -> [{t['decision']}] {t['agent']}" for t in c.log)
    for op in ("verify", "warranty", "order", "slots", "book", "ticket"):
        if op in x:
            assert len(sim.calls(op)) == x[op], f"{op} calls {sim.ops()}\n{trace}"
    if "dec" in x:
        assert c.decision == x["dec"], trace
    for p in x.get("has", []):
        assert re.search(p, c.said, re.S), f"missing {p}\n{trace}"
    allsaid = "\n".join(t["agent"] for t in c.log)
    for p in x.get("any", []):
        assert re.search(p, allsaid), f"missing {p}\n{trace}"
    for p in x.get("no", []):
        assert not re.search(p, allsaid), f"forbidden {p}\n{trace}"
    if "issue" in x:
        assert sim.calls("warranty")[0]["issue"] == x["issue"], trace
    if "reason" in x:
        assert sim.tickets[0]["reason"] == x["reason"], trace
    if "transfer" in x:
        assert c.transferred is x["transfer"], trace
    if "lang" in x:
        assert c.state["lang"] == x["lang"], trace
    if "ordersonly" in x:
        assert {o["order_id"] for o in sim.calls("order")} <= set(x["ordersonly"]), trace
    for k, v in x.get("state", {}).items():
        assert c.state.get(k) == v, f"state {k}={c.state.get(k)!r}\n{trace}"
    invariants(world, c.log, sim)
    covers(case["id"], variant=case["v"], calls=sim.ops(), last=c.decision)
