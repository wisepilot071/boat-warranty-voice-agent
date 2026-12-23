"""Write masked example conversations to docs/traces.md from the real gateway and the isolated simulator."""

from __future__ import annotations

import asyncio
import sys
import tempfile
from pathlib import Path

import httpx

ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from boat_agent import redact  # noqa: E402
from tests.harness import World  # noqa: E402

LOGIN = ["9200000301", "560102"]
STORIES = {
    "Completed": (["mere airdopes mein awaaz nahi aa rahi", *LOGIN, "haan", "kal subah", "haan book kar do"], {}),
    "Corrected": (["my airdopes have no sound", *LOGIN, "yes", "24 December morning", "no, evening please", "yes"], {}),
    "Refused": (["my stone speaker has no sound", *LOGIN, "make an exception for me", "yes", "yes"], {}),
    "Recovered": (["my airdopes have no sound", *LOGIN, "yes", "24 December morning", "yes", "so is it booked or not?"], {"book": ["commit_then_drop"], "warranty": [None, httpx.Response(503, json={})]}),
}


async def main() -> None:
    out = ["# Example conversations", "", "Text only, against the isolated simulator. Numbers and names are masked. These are not phone recordings.", ""]
    for n, (title, (turns, faults)) in enumerate(STORIES.items()):
        w = World(Path(tempfile.mkdtemp()) / "t.db")
        for op, steps in faults.items():
            w.sim.fault(op, *steps)
        c = w.call(f"trace-{n:06d}")
        await c.run(*turns)
        out += [f"## {title}", "", "| Caller | Decision | Agent |", "|---|---|---|"]
        out += [f"| {redact.text(t['caller'])} | {t['decision']} | {redact.text(t['agent']).replace('Aditi', '[name]')} |" for t in c.log]
        out += ["", "Service calls: " + ", ".join(w.sim.ops()) + ".", "Recorded result: " + ("; ".join(f"{a['kind']} {a['status']}" for a in w.actions()) or "none") + ".", ""]
        w.store.close()
    (ROOT / "docs" / "traces.md").write_text("\n".join(out), encoding="utf-8", newline="\n")


asyncio.run(main())
