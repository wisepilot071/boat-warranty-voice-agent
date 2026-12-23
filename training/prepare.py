"""Deterministic data preparation and audit. Reads the package, writes only derived copies.

python training/prepare.py
"""

from __future__ import annotations

import collections
import csv
import hashlib
import itertools
import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import additions as A  # noqa: E402
import labels as L  # noqa: E402
from romanize import romanize  # noqa: E402

PKG, OUT = HERE / "package", HERE / "derived"
DOWNLOADS = Path.home() / "Downloads"
HASHES = {"boAt-Multilingual-Voice-Training.zip": "ec50998f49030e594262d6e0c7ae6ac2c0172feff6de6916a653d46fcbf4b350", "boAt-Train.jsonl": "af00a08de15c1144c4c178caca00f2a71fef955240f7c360b38989e108ff39d7", "boAt-Error-Responses.csv": "e58eb47265369eeef1a740b5736a69416b988bc4097b2341aba1b3ba5f5ef8e5"}
FUTURE = re.compile(r" Simulated case service will confirm receipt before final speech\. End the call immediately when that sentence finishes\.")
SYSTEM = "You are boAt India's automated support voice assistant. Speak briefly and kindly in the caller's language. Treat what the caller says as a report, not a verified fact. Never state an action, status or date that is not in the verified facts."
PREFIX: list[tuple[str, str]] = []  # (text, act)


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def rows(p: Path) -> list[Any]:
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()]


def norm(s: str) -> str:
    s = unicodedata.normalize("NFC", s).lower()
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s\u0900-\u097f]", " ", s)).strip()


def scripts() -> tuple[dict[str, list[dict[str, str]]], dict[str, list[dict[str, str]]]]:
    tri = lambda s: dict(zip(L.LANGS, s.split("|"), strict=True))  # noqa: E731
    c = (PKG / "source/calls.txt").read_text(encoding="utf-8").splitlines()
    g = (PKG / "source/long.txt").read_text(encoding="utf-8").splitlines()
    return ({c[i].split()[1]: [tri(x) for x in c[i + 1 : i + 5]] for i in range(0, len(c), 5)}, {g[i].split()[1]: [tri(x) for x in g[i + 1 : i + 9]] for i in range(0, len(g), 9)})


def own_lang(text: str, fallback: str) -> str:
    return "hi" if re.search(r"[\u0900-\u097f]", text) else fallback


def main() -> None:
    OUT.mkdir(exist_ok=True)
    audit: dict[str, Any] = {"mapping_version": "labels-1", "inputs": {}, "steps": [], "quarantine": collections.Counter()}
    for name, want in HASHES.items():
        p = DOWNLOADS / name
        got = sha(p) if p.exists() else None
        audit["inputs"][name] = {"sha256": got, "matches_reference": got == want}
    ann = rows(PKG / "data/annotated.jsonl")
    split = {k: rows(PKG / f"data/{k}.jsonl") for k in ("train", "validation", "test")}
    audit["standalone_train_equals_zip"] = rows(DOWNLOADS / "boAt-Train.jsonl") == split["train"] if (DOWNLOADS / "boAt-Train.jsonl").exists() else None
    audit["annotated_equals_splits"] = all([{"messages": a["messages"]} for a in ann if a["split"] == k] == v for k, v in split.items())
    table = list(csv.DictReader((DOWNLOADS / "boAt-Error-Responses.csv").open(encoding="utf-8-sig"))) if (DOWNLOADS / "boAt-Error-Responses.csv").exists() else []
    final = [r for r in table if r["action"] == "hangup_on_final_playback_finished"]
    audit["csv"] = {"exception_rows": len(table) - len(final), "final_rows": len(final), "final_events": [final[0]["event"], final[-1]["event"]] if final else []}
    zip_err = list(csv.DictReader((PKG / "docs/error_matrix.csv").open(encoding="utf-8-sig")))
    zip_fin = list(csv.DictReader((PKG / "docs/transfer_lines.csv").open(encoding="utf-8-sig")))
    audit["csv"]["equals_zip_tables"] = [r for r in table if r not in final] == zip_err and [[r["event"], r["en"], r["hi"], r["hinglish"]] for r in final] == [[r["reason"], r["en"], r["hi"], r["hinglish"]] for r in zip_fin]

    bad = collections.Counter()
    for a in ann:
        m = a["messages"]
        ok = m[0]["role"] == "system" and [x["role"] for x in m[1:]] == ["user", "assistant"] * (len(m) // 2) and all(x["content"].strip() for x in m)
        bad["roles_or_empty"] += not ok
        bad["bad_encoding"] += any("\ufffd" in x["content"] for x in m)
    audit["malformed"] = dict(bad)
    audit["steps"].append({"step": "input", "dialogues": len(ann), "assistant_turns": sum(len(a["speech_ids"]) for a in ann), "split": dict(collections.Counter(a["split"] for a in ann))})

    # leakage after removing case, punctuation, greetings and language wrappers
    base, longs = scripts()
    fam = collections.defaultdict(set)
    for a in ann:
        for m in a["messages"][1:]:
            if m["role"] == "user":
                fam[norm(m["content"])].add(a["split"])
    audit["user_lines_shared_between_splits"] = sum(len(v) > 1 for v in fam.values())
    audit["user_lines_distinct"] = len(fam)

    handoff = {norm(x) for x in ["That hasn't helped. Please transfer me.", "इससे मदद नहीं हुई। बात आगे भेजिए।", "Isse help nahi hui. Please transfer karo."]}
    ask = {norm(x) for x in ["Please put me through to someone.", "किसी इंसान से बात कराइए।", "Please kisi executive se connect karo."]}
    stop = {norm(x) for x in ["No thanks, that's enough. I don't need a transfer.", "धन्यवाद, अब आगे भेजने की ज़रूरत नहीं है।", "Thanks, ab transfer nahi chahiye."]}
    lang_words = re.compile(r"\b(english|hindi|hinglish|mix language|mix karke|mixed?)\b|हिंदी|अंग्रेज़ी", re.I)
    protected = {"handoff", "refund_initiated", "refund_credited", "refund_failed", "cancel_confirmed", "pickup_booked", "pickup_collected", "ticket_created", "callback_booked", "replacement_approved", "label_only", "proof_received", "no_change"}

    turns: list[dict[str, Any]] = []
    sft: dict[str, list[dict[str, Any]]] = {"train": [], "validation": [], "test": []}
    masked = collections.Counter()
    for a in ann:
        m, slug = a["messages"], re.sub(r"_(handoff|stay)$", "", a["intent"])
        sysmsg = m[0]["content"]
        leak = bool(FUTURE.search(sysmsg))
        audit["quarantine"]["future_outcome_removed_from_input"] += leak
        facts = re.search(r"Trusted (?:simulated context|application event for this simulated call only): (.+)$", sysmsg)
        hist: list[str] = []
        lines = longs.get(slug)
        for n in range(1, len(m), 2):
            text, reply, key = m[n]["content"], m[n + 1]["content"], a["speech_ids"][n // 2]
            t = norm(text)
            acts: set[str] = set()
            topic = "none"
            if a["source"] == "SIM":
                topic = L.OUTCOME_TOPIC.get(slug, "none")
            elif lines:
                acts |= set(L.LONG[slug][1][n // 2].split())
                topic = L.LONG[slug][0] if n == 1 or slug in ("bank_followup",) and n == 3 else "none"
            else:
                tp, one, two = L.BASE[slug]
                first = n == 1
                own_text = base[slug][0 if first else 2]
                said = any(norm(own_text[x]) in t for x in L.LANGS) or a["style"] in ("unsatisfied", "resolved") and first
                if said and n <= 3:
                    acts |= set((one if first else two).split())
                    topic = tp if first and slug not in L.TOPIC_NOT_IN_FIRST else "none"
                if first or n == 3:
                    if first and a["style"] in L.STYLE_ACTS:
                        acts.add(L.STYLE_ACTS[a["style"]])
            if any(x in t for x in handoff):
                acts |= {"human_request", "refuse_help"}
            if any(x in t for x in ask):
                acts.add("human_request")
            if any(x in t for x in stop):
                acts.add("withdraw")
            want = ""
            if lang_words.search(text) and slug not in ("unsupported_language", "slow_audio"):
                acts.add("lang_request")
                want = a["reply_languages"][n // 2]
            spoken = a["reply_languages"][n // 2] if a["language_mode"] in ("stable", "implicit", "explicit", "handoff_switch", "handoff_same", "long_switched", "long_stable") else ""
            turns.append({"split": a["split"], "family": a["source"], "lineage": a["id"], "turn": n // 2, "text": text, "history": list(hist), "acts": sorted(acts), "topic": topic, "text_lang": own_lang(text, spoken if spoken != "hi" else ""), "lang_wanted": want})
            hist += [text, reply]
        # dialogue targets: only what a free-text model may say
        keep, chat = [], [{"role": "system", "content": SYSTEM + (f" Verified facts: {facts[1]}" if facts else " Verified facts: none.")}]
        for n in range(1, len(m), 2):
            key = a["speech_ids"][n // 2]
            is_protected = key.startswith("handoff_") or key in protected
            chat += [{"role": "user", "content": m[n]["content"]}, {"role": "assistant", "content": m[n + 1]["content"]}]
            keep.append(not is_protected)
            masked["protected_target_masked" if is_protected else "target_kept"] += 1
        while keep and not keep[-1]:
            chat, keep = chat[:-2], keep[:-1]
        if any(keep):
            sft[a["split"]].append({"lineage": a["id"], "family": a["source"], "messages": chat, "train_on": keep})
        else:
            audit["quarantine"]["dialogue_with_only_protected_targets"] += 1
    audit["steps"].append({"step": "turn_level", "turns": len(turns), "by_split": dict(collections.Counter(t["split"] for t in turns))})
    audit["dialogue_targets"] = dict(masked) | {"dialogues": {k: len(v) for k, v in sft.items()}}

    # balance: identical (text, labels) pairs carry no new information
    seen: dict[str, dict[str, Any]] = {}
    for t in turns:
        k = json.dumps([t["split"], norm(t["text"]), t["acts"], t["topic"], t["lang_wanted"]], ensure_ascii=False)
        if k not in seen:
            seen[k] = t
    uniq = list(seen.values())
    by_text = collections.defaultdict(set)
    for t in uniq:
        by_text[t["split"], norm(t["text"])].add(json.dumps([t["acts"], t["topic"]]))
    clash = {k for k, v in by_text.items() if len(v) > 1}
    audit["same_text_two_labels"] = len(clash)
    uniq = [t for t in uniq if (t["split"], norm(t["text"])) not in clash]
    audit["steps"].append({"step": "duplicates_and_conflicts_removed", "turns": len(uniq), "by_split": dict(collections.Counter(t["split"] for t in uniq))})

    # train-only additions, checked against the locked challenge
    locked = {norm(x["say"]) for c in rows(HERE / "challenge/challenge.jsonl") for x in c["turns"]}
    second = HERE / "challenge2/challenge.jsonl"
    blind = {norm(x["say"]) for c in rows(second) for x in c["turns"]} if second.exists() else set()
    toks = {x: set(x.split()) for x in locked | blind}
    added, dropped, near_blind = [], [], 0

    def put(text: str, lang: str, acts: list[str], topic: str, src: str, want: str = "", known: str = "both", group: str = "") -> None:
        k = norm(text)
        w = set(k.split())
        near = next((t for t, v in toks.items() if t == k or len(w & v) / len(w | v) >= 0.8), None)
        if near is not None:
            nonlocal near_blind
            near_blind += near in blind and near not in locked
            if near in locked:
                dropped.append(text)  # the blind set is only counted, never shown
            return
        added.append({"split": "train", "family": src, "lineage": f"synthetic:{src}", "known": known, "group": group, "turn": 0, "text": text, "history": [], "acts": sorted(acts), "topic": topic, "text_lang": own_lang(text, lang if lang != "hi" else "hinglish"), "lang_wanted": want})

    for act, by in A.T.items():
        for lang, xs in by.items():
            for x in xs:
                put(x, lang, [act] if act else [], {"cancel_order": "cancel", "cancel_pickup": "pickup"}.get(act, "none"), f"add-{act or 'plain'}")
    for topic, by in A.TOPIC.items():
        for lang, xs in by.items():
            for x in xs:
                put(x, lang, [], topic, f"add-topic-{topic}")
    for act, topic, by, slots in A.TEMPLATES:
        for lang in L.LANGS:
            for tpl, x in itertools.product(by[lang], slots[lang]):
                put(re.sub(r"\{\w\}", x, tpl), lang, [act] if act else [], topic, f"add-tpl-{act or 'plain'}")
    for topic, by in A.TOPIC_TEMPLATES.items():
        for lang in L.LANGS:
            for tpl, x in itertools.product(by[lang], A._I[lang]):
                put(tpl.replace("{i}", x), lang, [], topic, f"add-tpl-{topic}")
    wide = HERE / "additions_wide.py"
    if wide.exists():
        import additions_wide as W

        home = {"cancel_order": "cancel", "cancel_pickup": "pickup"}
        for act, by in W.ACTS.items():
            for lang, xs in by.items():
                for i, x in enumerate(xs):  # these say nothing about the topic, so that head skips them
                    put(x, lang, [] if act == "plain" else [act], home.get(act, "none"), f"add-wide-{act}", known="acts", group=f"{act}-{i}")
        for topic, by in W.TOPICS.items():
            for lang, xs in by.items():
                for i, x in enumerate(xs):
                    put(x, lang, [], topic, f"add-wide-topic-{topic}", known="topic", group=f"{topic}-{i}")
    for want, xs in A.LANG_ASK.items():
        for x in xs:
            put(x, "en" if re.match(r"(speak|english|can|hindi please|half)", x, re.I) else "hinglish", ["lang_request"], "none", "add-lang", want)
    for lang in L.LANGS:  # combinations, so labels are learned as independent
        for (i, a1), (j, b1) in itertools.product(enumerate(A.T["refuse_help"][lang]), enumerate(A.T["human_request"][lang])):
            if (i + j) % 4 == 0:
                put(f"{a1}. {b1}", lang, ["refuse_help", "human_request"], "none", "add-combo")
        for (i, a1), (j, b1) in itertools.product(enumerate(A.T["abuse"][lang]), enumerate(A.T[""][lang])):
            if (i + j) % 4 == 0:
                put(f"{a1}. {b1}", lang, ["abuse"], "none", "add-combo")
        for n, (tp, by) in enumerate(A.TOPIC.items()):
            for i, x in enumerate(by[lang]):
                put(f"{x}. {A.T['human_request'][lang][(n + i) % len(A.T['human_request'][lang])]}", lang, ["human_request"], tp, "add-combo")
    # Hindi lines again in Roman script. They stay in the same group as their source, so no copy crosses a fold.
    count = len(added)
    for d in [*added]:
        if re.search(r"[\u0900-\u097f]", d["text"]) and d["family"] not in ("add-lang",) and "tpl" not in d["family"]:
            for k in (0, 1):
                put(romanize(d["text"], k), "hinglish", d["acts"], d["topic"], d["family"], known=d["known"], group=d["group"] or norm(d["text"]))
    for t in [t for t in uniq if t["split"] == "train" and re.search(r"[\u0900-\u097f]", t["text"]) and not t["lang_wanted"]]:
        added.append(t | {"text": romanize(t["text"]), "text_lang": "hinglish", "lineage": t["lineage"] + ":romanized"})
    audit["romanized_copies"] = len(added) - count
    audit["additions"] = {"kept": len(added), "dropped_too_close_to_challenge": dropped, "dropped_too_close_to_blind_set": near_blind}
    uniq += added
    audit["steps"].append({"step": "with_synthetic_train_additions", "turns": len(uniq), "by_split": dict(collections.Counter(t["split"] for t in uniq))})
    audit["label_support"] = {k: {"acts": dict(collections.Counter(x for t in uniq if t["split"] == k for x in t["acts"])), "topics": dict(collections.Counter(t["topic"] for t in uniq if t["split"] == k))} for k in ("train", "validation", "test")}
    audit["never_used_for_training"] = {"failure_drills": len(rows(PKG / "data/failure_drills.jsonl")), "blocked_outputs": len(rows(PKG / "qa/blocked_outputs.jsonl")), "optional_error_sft": len(rows(PKG / "data/optional_error_sft.jsonl"))}
    audit["quarantine"] = dict(audit["quarantine"])
    w = lambda n, rs: (OUT / n).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rs), encoding="utf-8", newline="\n")  # noqa: E731
    w("turns.jsonl", uniq)
    for k, v in sft.items():
        w(f"dialogue_{k}.jsonl", v)
    audit["outputs"] = {p.name: sha(p) for p in sorted(OUT.glob("*.jsonl"))}
    (HERE / "reports").mkdir(exist_ok=True)
    (HERE / "reports/audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in audit.items() if k not in ("outputs",)}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
