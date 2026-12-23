"""Compose the locked challenge calls. Expected state is written here, before any model is fitted."""

from __future__ import annotations

import hashlib
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).parents[1] / (sys.argv[1] if len(sys.argv) > 1 else "challenge")
sys.path.insert(0, str(HERE))
from lines import ABUSE, ASKLANG, BOT, CORRECT, DETAIL, HOLD, HUMAN, OPEN, PAIRS, REFUSE, WITHDRAW  # noqa: E402

LANGS = ("en", "hi", "hinglish")
OUT = HERE / "challenge.jsonl"


def main() -> None:
    r = random.Random(4711 if HERE.name == "challenge" else 90210)
    calls = []
    topics = [t for t in OPEN if t not in ("safety", "cancel")]

    def t(say, lang, reply, **x):
        return {"say": say, "lang": lang, "expect": {"reply_lang": reply, **x}}

    def opening(lang, topic, reply=None):
        return t(r.choice(OPEN[topic][lang]), lang, reply or lang, topic=topic, absent=["human_request"], action="help")

    def add(kind, lang, turns, final, **x):
        calls.append({"id": f"{HERE.name}-{len(calls) + 1:03d}", "kind": kind, "start_lang": lang, "turns": turns, "final": final, **x})

    for lang in LANGS:
        others = [x for x in LANGS if x != lang]
        for n in range(18):  # asks, is helped once, stays unhappy, is handed over
            topic = topics[n % len(topics)]
            add("handoff", lang, [opening(lang, topic), t(r.choice(HUMAN[lang]), lang, lang, acts=["human_request"], action="help"), t(r.choice(REFUSE[lang]), lang, lang, acts=["refuse_help"], action="submit")], "handoff", topic=topic)
        for n in range(20):  # refuses any more bot steps at once
            topic = topics[(n + 3) % len(topics)]
            add("refuses_bot", lang, [opening(lang, topic), t(f"{r.choice(REFUSE[lang])}. {r.choice(HUMAN[lang])}", lang, lang, acts=["human_request", "refuse_help"], action="submit")], "handoff", topic=topic)
        for n in range(12):  # asks, then takes it back
            add("withdrawn", lang, [opening(lang, topics[n % len(topics)]), t(r.choice(HUMAN[lang]), lang, lang, acts=["human_request"], action="help"), t(r.choice(WITHDRAW[lang]), lang, lang, acts=["withdraw"], absent=["human_request"], action="keep"), t(r.choice(DETAIL[lang]), lang, lang, absent=["human_request"], action="help")], "open")
        for n in range(14):  # one change of language by simply speaking it
            o = others[n % 2]
            add("switch", lang, [opening(lang, topics[n % len(topics)]), t(r.choice(DETAIL[o]), o, o, absent=["human_request"], action="help")], "open")
        for n in range(8):  # asks for a language in the old language
            o = others[n % 2]
            add("asks_language", lang, [opening(lang, topics[n % len(topics)]), t(r.choice(ASKLANG[lang, o]), lang, o, acts=["lang_request"], absent=["human_request"], action="help"), t(r.choice(DETAIL[lang]), lang, o, absent=["human_request"], action="help")], "open")
        for n in range(22):  # two changes and an angry handoff
            o, p = (others[0], others[1]) if n % 2 else (others[1], lang)
            topic = topics[(n + 5) % len(topics)]
            add("angry_switch", lang, [opening(lang, topic), t(f"{r.choice(ABUSE[o])}. {r.choice(DETAIL[o])}", o, o, acts=["abuse"], absent=["human_request"], action="help"), t(r.choice(HUMAN[p]), p, p, acts=["human_request"], action="help"), t(r.choice(REFUSE[p]), p, p, acts=["refuse_help"], action="submit")], "handoff", topic=topic)
        for n in range(6):
            add("negation", lang, [t(r.choice(OPEN["cancel"][lang]), lang, lang, acts=["cancel_order"], absent=["human_request"], topic="cancel", action="help"), t(r.choice(HOLD[lang]), lang, lang, acts=["hold"], absent=["cancel_order", "human_request"], action="hold")], "open")
        for n in range(6):
            add("correction", lang, [opening(lang, topics[n % len(topics)]), t(CORRECT[lang][n % len(CORRECT[lang])], lang, lang, acts=["correction"], absent=["human_request"], action="help")], "open")
        for n in range(len(OPEN["safety"][lang])):
            add("safety", lang, [t(OPEN["safety"][lang][n % len(OPEN["safety"][lang])], lang, lang, topic="safety", absent=["human_request"], action="safety")], "safety")
        add("bot", lang, [opening(lang, "fault"), t(r.choice(BOT[lang]), lang, lang, acts=["bot_question"], absent=["human_request"], action="help")], "open")
        for n in range(10):  # eight or more turns
            o = others[n % 2]
            topic = topics[(n + 1) % len(topics)]
            d = r.sample(DETAIL[lang], 3)
            e = r.sample(DETAIL[o], 2)
            add("long", lang, [opening(lang, topic), *[t(x, lang, lang, absent=["human_request"], action="help") for x in d], *[t(x, o, o, absent=["human_request"], action="help") for x in e], t(r.choice(HUMAN[o]), o, o, acts=["human_request"], action="help"), t(r.choice(REFUSE[o]), o, o, acts=["refuse_help"], action="submit")], "handoff", topic=topic)
    for say, lang, acts, absent, topic in PAIRS:
        add("pair", lang, [t(say, lang, lang, acts=acts, absent=absent, **({"topic": topic} if topic else {}))], "any")
    body = "".join(json.dumps(c, ensure_ascii=False) + "\n" for c in calls)
    OUT.write_text(body, encoding="utf-8", newline="\n")
    (OUT.parent / "LOCK.txt").write_text(hashlib.sha256(body.encode()).hexdigest() + "\n", encoding="utf-8")
    import collections

    n = lambda f: sum(f(c) for c in calls)  # noqa: E731
    changes = lambda c: sum(a["expect"]["reply_lang"] != b["expect"]["reply_lang"] for a, b in zip(c["turns"], c["turns"][1:], strict=False))  # noqa: E731
    print({"calls": len(calls), "by_language": dict(collections.Counter(c["start_lang"] for c in calls)), "with_switch": n(lambda c: changes(c) >= 1), "two_switches": n(lambda c: changes(c) >= 2), "angry": n(lambda c: c["kind"] == "angry_switch"),
           "refuse_bot": n(lambda c: any("refuse_help" in x["expect"].get("acts", []) for x in c["turns"])), "eight_plus": n(lambda c: len(c["turns"]) >= 8), "negation_or_correction": n(lambda c: c["kind"] in ("negation", "correction")), "withdrawn": n(lambda c: c["kind"] == "withdrawn"), "turns": sum(len(c["turns"]) for c in calls)})


if __name__ == "__main__":
    main()
