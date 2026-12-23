from __future__ import annotations

import asyncio
import re
from collections.abc import Coroutine
from typing import Any

from tests.harness import Call, World
from tests.simulator import CUSTOMERS

SUCCESS = re.compile(r"replacement is booked|book हो गया|ticket number is|ticket नंबर है")
PRIVATE = re.compile("|".join([c["name"].split()[0] for c in CUSTOMERS.values()] + [o["model"] for c in CUSTOMERS.values() for o in c["orders"]] + [c["pincode"] for c in CUSTOMERS.values()]))


def run(c: Coroutine[Any, Any, Any]) -> Any:
    return asyncio.run(asyncio.wait_for(c, 45))


async def login(c: Call, who: str = "9200000301", say: str = "my airdopes have no sound") -> Call:
    await c.run(say, who, CUSTOMERS[who]["pincode"])
    return c


async def recap(c: Call, who: str = "9200000301", slot: str = "24 December morning", say: str = "my airdopes have no sound") -> Call:
    await login(c, who, say)
    await c.run("yes", slot)
    assert c.decision == "REVIEW", c.log
    return c


def books(w: World) -> int:
    return len(w.sim.calls("book"))


def claims(c: Call) -> int:
    return sum(bool(SUCCESS.search(t["agent"])) for t in c.log)


def leaks(c: Call) -> int:
    """Private facts spoken that the caller had not said themselves."""
    said = " ".join(t["caller"] for t in c.log).lower()
    return sum(m.group(0).lower() not in said for t in c.log for m in PRIVATE.finditer(t["agent"]))


def identical(c: Call) -> int:
    """Longest run of one repeated prompt."""
    best = n = 0
    prev = None
    for t in c.log:
        n = n + 1 if t["agent"] and t["agent"] == prev else 1
        prev, best = t["agent"], max(best, n)
    return best


def all_said(c: Call) -> str:
    return "\n".join(t["agent"] for t in c.log)
