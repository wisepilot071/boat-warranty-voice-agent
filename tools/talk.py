"""Print a scripted conversation against the isolated simulator. Text only; proves nothing about audio."""

import asyncio
import sys
import tempfile
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parents[1]), str(Path(__file__).parents[1] / "src")]
from tests.harness import World  # noqa: E402


async def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdin.reconfigure(encoding="utf-8")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        w = World(Path(d) / "t.db")
        c = w.call()
        for line in [x.strip() for x in sys.stdin.read().splitlines() if x.strip()]:
            out = await c.say(line)
            print(f"  caller: {line}\n   agent: [{c.decision}{' +transfer' if c.log[-1]['transfer'] else ''}] {out}")
        print("  calls:", w.sim.ops())
        w.store.close()


asyncio.run(main())
