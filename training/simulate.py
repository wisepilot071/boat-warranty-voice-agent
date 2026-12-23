"""Readable call traces through the trained flow with fake case and phone providers. Text only, no audio, no real cases."""

from __future__ import annotations

import json
import os
import re
import sys
from functools import partial
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
sys.path[:0] = [str(HERE.parent / "src"), str(HERE.parent)]
from boat_agent.support import calls  # noqa: E402
from boat_agent.support.encoder import Encoder  # noqa: E402
from boat_agent.support.handoff import Desk, HandoffStore  # noqa: E402
from boat_agent.support.router import Router  # noqa: E402
from tests.test_support import Cases, Phone  # noqa: E402


def trace(title: str, turns: list[str], read: Any, plan: list[Any] | None = None, finish: bool = True, error: tuple[str, str] | None = None) -> list[str]:
    cases, phone = Cases(), Phone()
    cases.plan = list(plan or [])
    desk = Desk(HandoffStore(), cases, phone, female=True)
    call = calls.SupportCall("call-demo", desk, read)
    out, k = [f"### {title}", ""], 0

    def add(who: str, what: str) -> None:
        nonlocal k
        k += 1
        out.append(f"{k}. **{who}** {what}")

    for text in turns:
        add("Caller:", text)
        seen = len(phone.log)
        t = call.hear(text)
        if t.say:
            add("Agent:", t.say)
        for kind, _, said in phone.log[seen:]:
            if kind == "play":
                add("System:", "case accepted, receipt matched")
                add("Agent, final sentence:", said)
    if error:
        add("System:", f"{error[0]} while a {error[1]} request is unfinished")
        add("Agent:", call.error(error[0], unresolved=error[1]).say)
    if finish and phone.n("play"):
        desk.playback("call-demo", "playback_finished", phone.last)
        add("System:", "that exact audio finished, disconnect sent, call ended")
    else:
        add("System:", f"call still open, disconnects sent: {phone.n('hangup')}, cases sent: {len(cases.sent)}")
    return [*out, ""]


def main() -> None:
    read = partial(calls.read_guarded, Router(HERE / "artifacts/router-v3", Encoder(os.environ["ENCODER_DIR"])))
    if "--call" in sys.argv:
        want = sys.argv[sys.argv.index("--call") + 1]
        folder = want.rsplit("-", 1)[0]
        c = next(x for x in map(json.loads, (HERE / folder / "challenge.jsonl").read_text(encoding="utf-8").splitlines()) if x["id"] == want)
        print("\n".join(trace(f"{want} ({c['kind']}), expected end: {c['final']}", [t["say"] for t in c["turns"]], read)))
        return
    out = ["# Example calls from the trained flow", "", "Text simulation with fake providers. No audio, no real cases.", ""]
    out += trace("Solved without a handoff", ["Hi, my earbuds were delivered but the charging case is missing", "Actually wait, I found it under the packing", "thanks, no need for a manager or anything"], read)
    out += trace("Angry caller, two languages, handed over", ["mera refund abhi tak nahi aaya", "Your service is stupid. I called three times about this refund", "मुझे मैनेजर से बात करनी है", "इससे कोई फ़ायदा नहीं हुआ, और सवाल मत पूछिए"], read)
    out += trace("Refund answer lost", ["When will my refund reach my bank"], read, error=("llm_timeout", "refund"))
    out += trace("Case not accepted, so no announcement and no hangup", ["my refund has not come", "connect me to an agent", "that did not help, I want an agent now"], read, plan=["reject"])
    text = "\n".join(out)
    assert not re.search(r"\d{6,}", text)
    (HERE / "reports/example_calls.md").write_text(text, encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
