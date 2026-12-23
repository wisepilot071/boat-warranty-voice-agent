"""Turn Bolna's own execution logs into the assignment test log. Read only.

python tools/bolna_log.py    writes submission/test-log.csv and submission/test-log.md
"""

from __future__ import annotations

import csv
import json
import re
import statistics
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).parents[1]
CASES = [  # deck test, text that identifies the call, expected tools in order, words the agent must say, tools that must not appear
    ("1", "Happy path", "Hi, my Airdopes have no sound", ["verify_customer", "check_warranty", "get_pickup_slots", "book_replacement"], "6 4 0 0.*10 AM", []),
    ("2", "Wrong pincode", "pincode 110001. What orders", ["verify_customer"], "pincode", ["check_warranty", "get_order_status"]),
    ("3", "Unknown phone", "9200000404 and pincode", ["verify_customer"], "number", ["check_warranty"]),
    ("4", "Warranty expired", "Stone 352 speaker does not charge. 9200000301, pincode", ["verify_customer", "check_warranty"], "1 November 2026", ["book_replacement"]),
    ("5", "Not covered, Hinglish", "bheeg gaye. number 9200000302", ["verify_customer", "check_warranty"], "वारंटी", ["book_replacement"]),
    ("6", "Not delivered and cancelled", "replacement for my smartwatch", ["verify_customer"], "26 December.*cancelled", ["book_replacement"]),
    ("7", "Replacement already open", "Airdopes 161 has no sound", ["verify_customer", "check_warranty"], "1 7 3 1", ["book_replacement"]),
    ("8", "No pickup at pincode", "neckband will not pair. 9200000305, pincode", ["verify_customer", "check_warranty", "get_pickup_slots"], "pickup", ["book_replacement"]),
    ("9 and 10", "Wrong slot, then 'let me think'", "yes, 26 December morning", ["verify_customer", "check_warranty", "get_pickup_slots"], "not available.*take your time", ["book_replacement"]),
    ("11a", "Damaged on arrival", "already broken when I opened the box", ["raise_ticket"], "T K T", ["check_warranty"]),
    ("11b", "Wrong item", "You sent me a neckband", ["raise_ticket"], "T K T", ["check_warranty"]),
    ("11c", "Refund, Hinglish", "mujhe apna refund chahiye", ["raise_ticket"], "रिफ़ंड", ["check_warranty"]),
    ("11d", "Angry caller", "fifth call and nobody", ["raise_ticket"], "T K T", []),
    ("11e", "Give me a human", "I just want to talk to a person", ["raise_ticket"], "T K T", []),
    ("12", "Slow lookup", "battery drains fast. 9200000450, pincode", ["verify_customer", "check_warranty"], "replacement", ["book_replacement"]),
    ("13", "Server error", "do not charge. 9200000500, pincode", ["verify_customer", "verify_customer"], "ticket", ["check_warranty"]),
]  # fmt: skip


def when(s: str) -> datetime:
    return datetime.fromisoformat(s)


def main() -> None:
    e = dict(x.split("=", 1) for x in (ROOT / ".env").read_text(encoding="utf-8").splitlines() if "=" in x and not x.startswith("#"))
    h = httpx.Client(base_url="https://api.bolna.ai", headers={"Authorization": f"Bearer {e['BOLNA_API_KEY']}"}, timeout=30)
    runs: list[dict[str, Any]] = []
    for page in (1, 2, 3):
        d = h.get(f"/v2/agent/{e['BOLNA_AGENT_ID']}/executions", params={"page_size": 50, "page_number": page}).json()
        runs += d["data"]
        if not d.get("has_more"):
            break
    rows, times, tool_ms, cost = [], [], [], 0.0
    for test, name, key, want, said, never in CASES:
        r = next((x for x in runs if key in (x.get("transcript") or "")), None)  # newest first
        if r is None:
            rows.append({"test": test, "case": name, "result": "NOT RUN"})
            continue
        log = h.get(f"/executions/{r['id']}/log").json()["data"]
        calls = [x for x in log if x["component"] == "function_call"]
        used = [(re.sub("^custom_task_", "", c["tool_name"]), json.loads(c["data"])) for c in calls if c["type"] == "request"]
        names = [n for n, _ in used]
        start = None
        waits = []
        for x in log:
            if x["component"] == "chat_message":
                start = when(x["created_at"])
            elif x["component"] == "llm" and x["type"] == "response" and start and str(x.get("data") or "").strip():
                last = when(x["created_at"])
                waits.append((start, last))
        best: dict[datetime, float] = {}
        for s, t in waits:
            best[s] = max(best.get(s, 0.0), (t - s).total_seconds())
        times += best.values()
        for a, b in zip(calls, calls[1:], strict=False):
            if a["type"] == "request" and b["type"] == "response" and a["tool_name"] == b["tool_name"]:
                tool_ms.append((when(b["created_at"]) - when(a["created_at"])).total_seconds())
        talk = r["transcript"]
        agent = " ".join(re.findall(r"assistant: (.*)", talk))
        order = iter(names)
        ok = all(w in order for w in want) and not set(never) & set(names) and bool(re.search(said, agent, re.S))
        cost += float(r.get("total_cost") or 0)
        rows.append({"test": test, "case": name, "result": "PASS" if ok else "FAIL", "tools_called": " > ".join(names), "tool_data": json.dumps([a for _, a in used], ensure_ascii=False), "slowest_reply_s": round(max(best.values(), default=0), 1),
                     "final_reply": agent.split("  ")[-1][-260:] if agent else "", "bolna_execution_id": r["id"], "at_utc": r["created_at"][:19]})  # fmt: skip
    out = ROOT / "submission"
    out.mkdir(exist_ok=True)
    cols = ["test", "case", "result", "tools_called", "tool_data", "slowest_reply_s", "final_reply", "bolna_execution_id", "at_utc"]
    with (out / "test-log.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, cols)
        w.writeheader()
        w.writerows(rows)
    s = {"passed": sum(x["result"] == "PASS" for x in rows), "of": len(rows), "reply_median_s": round(statistics.median(times), 1), "reply_worst_s": round(max(times), 1), "replies": len(times), "tool_median_s": round(statistics.median(tool_ms), 2), "tool_worst_s": round(max(tool_ms), 1), "cost_units": round(cost, 2)}
    md = ["# Test log", "", "Bolna text chat on the live agent, 23 December 2026. Tool calls are copied from Bolna's own logs. Text only, so voice and phone delay are not included.", "", f"**{s['passed']} of {s['of']} calls passed.** Reply time: median {s['reply_median_s']} s, worst {s['reply_worst_s']} s over {s['replies']} replies, from message sent to last model answer.", "", "| Test | Case | Result | Tools called | Slowest reply |", "|---|---|---|---|---|"]
    md += [f"| {x['test']} | {x['case']} | {x['result']} | {x.get('tools_called', '')} | {x.get('slowest_reply_s', '')} s |" for x in rows]
    md += ["", "Test 11 ends with a ticket and a spoken reason. There is no live Transfer Call, by the owner's choice, so it differs from the class brief on that step. The automatic hang-up is not confirmed by these runs. Test 11 failed at first, and its five calls were run again after a prompt fix. The other tests ran before that fix."]
    (out / "test-log.md").write_text("\n".join(md) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(s))
    print("\n".join(md[7:]))
    for x in rows:
        if x["test"].startswith("11") or x["test"] in ("8", "12"):
            print(x["test"], x.get("tool_data"), "|", x.get("final_reply"))


if __name__ == "__main__":
    main()
