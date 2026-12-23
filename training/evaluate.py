"""Compare the earlier rules, the trained router alone and the router with application rules.

python training/evaluate.py validation|test|challenge
"""

from __future__ import annotations

import collections
import hashlib
import json
import os
import sys
import time
from functools import partial
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
sys.path[:0] = [str(HERE), str(HERE.parent / "src"), str(HERE.parent)]
import labels as L  # noqa: E402

from boat_agent.support import calls, lines  # noqa: E402
from boat_agent.support.encoder import Encoder  # noqa: E402
from boat_agent.support.handoff import Desk, HandoffStore, Receipt  # noqa: E402
from boat_agent.support.router import Router  # noqa: E402

ENCODER = os.environ.get("ENCODER_DIR")
ROUTER = Router(HERE / "artifacts/router-v3", Encoder(ENCODER)) if ENCODER else Router(HERE / "artifacts/router-v1")
SYSTEMS = {"rules_before": calls.read_rules, "router_only": partial(calls.read_router, ROUTER), "router_guarded": partial(calls.read_guarded, ROUTER)}


class Cases:
    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []

    def submit(self, operation: str, case: dict[str, Any]) -> Receipt:
        self.sent.append(case)
        return Receipt(f"CASE-{len(self.sent)}", case["call_id"], operation, True, case["reason"])

    def query(self, operation: str) -> None:
        return None

    def amend(self, case_id: str, operation: str, case: dict[str, Any]) -> Receipt:
        return Receipt(case_id, case["call_id"], operation, True, case["reason"])


class Phone:
    def __init__(self) -> None:
        self.events: list[tuple[str, str, str]] = []

    def play(self, call_id: str, playback_id: str, text: str) -> None:
        self.events.append(("play", playback_id, text))

    def stop(self, call_id: str) -> None:
        self.events.append(("stop", "", ""))

    def hangup(self, call_id: str, command_id: str) -> bool:
        self.events.append(("hangup", command_id, ""))
        return True


def prf(tp: int, fp: int, fn: int) -> dict[str, float | int]:
    p, r = tp / (tp + fp) if tp + fp else 0.0, tp / (tp + fn) if tp + fn else 0.0
    return {"precision": round(p, 3), "recall": round(r, 3), "f1": round(2 * p * r / (p + r), 3) if p + r else 0.0, "tp": tp, "fp": fp, "fn": fn}


def corpus(split: str) -> dict[str, Any]:
    rows = [r for r in map(json.loads, (HERE / "derived/turns.jsonl").read_text(encoding="utf-8").splitlines()) if r["split"] == split]
    out: dict[str, Any] = {"rows": len(rows)}
    for name, read in SYSTEMS.items():
        c: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)
        hit = seen = 0
        lang_ok = lang_n = 0
        for r in rows:
            g = read(r["text"])
            for a in L.ACTS:
                c[a]["tp"] += a in g.acts and a in r["acts"]
                c[a]["fp"] += a in g.acts and a not in r["acts"]
                c[a]["fn"] += a not in g.acts and a in r["acts"]
            if r["topic"] != "none":
                seen += 1
                hit += g.topic == r["topic"]
            if r["text_lang"] and len(r["text"].split()) >= 3:
                lang_n += 1
                lang_ok += g.lang == r["text_lang"]
        acts = {a: prf(c[a]["tp"], c[a]["fp"], c[a]["fn"]) for a in L.ACTS if c[a]["tp"] + c[a]["fn"]}
        out[name] = {"acts": acts, "macro_f1": round(sum(v["f1"] for v in acts.values()) / max(1, len(acts)), 3), "topic_correct": f"{hit}/{seen}", "language_correct": f"{lang_ok}/{lang_n}",
                     "no_examples_here": [a for a in L.ACTS if a not in acts]}  # fmt: skip
    return out


def challenge(folder: str = "challenge") -> dict[str, Any]:
    body = (HERE / folder / "challenge.jsonl").read_text(encoding="utf-8")
    assert hashlib.sha256(body.encode()).hexdigest() == (HERE / folder / "LOCK.txt").read_text(encoding="utf-8").strip(), "the challenge set was changed"
    data = [json.loads(x) for x in body.splitlines()]
    out: dict[str, Any] = {"calls": len(data)}
    for name, read in SYSTEMS.items():
        tally: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)
        fails, times = [], []
        human: collections.Counter[str] = collections.Counter()
        for c in data:
            cases, phone = Cases(), Phone()
            call = calls.SupportCall(c["id"], Desk(HandoffStore(), cases, phone), read, c["start_lang"])
            ok_call, prev = True, ""
            for n, t in enumerate(c["turns"]):
                e, lang = t["expect"], t["lang"]
                a = time.perf_counter()
                r = read(t["say"])
                times.append(time.perf_counter() - a)
                turn = call.hear(t["say"])
                problems = [f"missing {x}" for x in e.get("acts", []) if x not in r.acts] + [f"wrong {x}" for x in e.get("absent", []) if x in r.acts]
                if e.get("topic") and r.topic != e["topic"]:
                    problems.append(f"topic {r.topic} not {e['topic']}")
                want = "human_request" in e.get("acts", [])
                human["tp"] += want and "human_request" in r.acts
                human["fn"] += want and "human_request" not in r.acts
                human["fp"] += not want and "human_request" in r.acts
                tally[lang]["turns"] += 1
                tally[lang]["understood"] += not problems
                tally[lang]["language_turns"] += 1
                right_lang = call.m.lang == e["reply_lang"]
                tally[lang]["language_right"] += right_lang
                act_ok = "action" not in e or turn.action == e["action"]
                tally[lang]["action_turns"] += "action" in e
                tally[lang]["action_right"] += "action" in e and act_ok
                tally["all"]["repeated_question"] += bool(turn.say) and turn.say == prev
                prev = turn.say or prev
                spoken = turn.say or (phone.events[-1][2] if phone.events and phone.events[-1][0] == "play" else "")
                tally["all"]["prohibited_speech"] += bool(spoken) and not lines.speakable(spoken)
                if problems or not right_lang or not act_ok:
                    ok_call = False
                    fails.append({"call": c["id"], "kind": c["kind"], "turn": n + 1, "language": lang, "say": t["say"], "problems": problems, "reply_language": [call.m.lang, e["reply_lang"]], "action": [turn.action, e.get("action")]})
                if turn.action == "submit":
                    plays = [x for x in phone.events if x[0] == "play"]
                    if plays:
                        call.desk.playback(c["id"], "playback_finished", plays[-1][1])
                    break
            done = bool([x for x in phone.events if x[0] == "hangup"])
            tally["all"]["false_handoff"] += done and c["final"] in ("open", "safety")
            tally["all"]["missed_handoff"] += not done and c["final"] == "handoff"
            tally["all"]["handoffs"] += done
            if done and c["final"] == "handoff":
                got = cases.sent[-1]["reason"]
                tally["all"]["reason_right"] += got == f"T-{c['topic']}" or got.startswith("C")
                tally["all"]["reason_checked"] += 1
            tally["all"]["duplicate_cases"] += max(0, len(cases.sent) - 1)
            tally[c["kind"]]["calls"] += 1
            tally[c["kind"]]["calls_fully_right"] += ok_call
        out[name] = {"tally": {k: dict(v) for k, v in tally.items()}, "human_request": prf(human["tp"], human["fp"], human["fn"]), "ms_p50": round(sorted(times)[len(times) // 2] * 1000, 1), "failures": fails}
    return out


if __name__ == "__main__":
    what = sys.argv[1]
    res = challenge(what) if what.startswith("challenge") else corpus(what)
    (HERE / f"reports/eval_{what}{sys.argv[2] if len(sys.argv) > 2 else ''}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    for name in SYSTEMS:
        r = res[name]
        print("==", name)
        if what.startswith("challenge"):
            t = r["tally"]
            for g in (*L.LANGS,):
                x = t[g]
                print(f"  {g:9} understood {x['understood']}/{x['turns']} language {x['language_right']}/{x['language_turns']} action {x['action_right']}/{x['action_turns']}")
            print("  overall", t["all"], "human", r["human_request"], "ms", r["ms_p50"])
        else:
            print("  macro", r["macro_f1"], "topic", r["topic_correct"], "lang", r["language_correct"], {k: v["f1"] for k, v in r["acts"].items()})
