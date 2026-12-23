"""Decision table for every C, P and X case: trigger, evidence, safe action, forbidden claim, recovery, escalation, spoken lines, test."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path[:0] = [str(HERE), str(HERE.parent / "src")]
import labels as L  # noqa: E402

from boat_agent.support import lines  # noqa: E402

RULE = {  # topic: competing explanations, evidence needed, safe action, never claim, recovery
    "payment": ("payment still settling; paid on another store; two real orders", "payment reference, amount, time and order list after verification", "match the payment to an order; tell them not to pay again", "that the money will return, or that no order exists", "payment_unmatched, refund_unknown"),
    "order_status": ("late courier; not dispatched; stale tracking", "dispatch record and last courier scan", "read the last confirmed scan only", "a delivery date without a courier update", "order_stale"),
    "delivery_dispute": ("left with someone else; wrong scan; false delivery", "delivery scan, address check, first report time", "keep the report time; start a trace", "that the scan proves delivery", "carrier_conflict"),
    "refund": ("cancelled but refund not sent; sent but not credited; other account", "cancellation, initiation and credit as three separate events", "say only the stage that is verified", "that money has reached the bank, or a date", "refund_unknown"),
    "contents": ("packing error; tampering; optional accessory", "photos already sent, box contents list, first report time", "look for the first photos before asking again", "that delivery proves the item was inside", "http_413, policy_conflict"),
    "wrong_item": ("wrong pick; look-alike model; earlier replacement mix-up", "ordered item, shipped item, received item", "compare all three; keep the label", "that the caller misused or swapped it", "policy_conflict"),
    "damaged": ("damage before delivery; courier damage; later damage", "arrival time, first call, photos", "use the first report time", "that it is too late or the caller's fault", "policy_conflict"),
    "fault": ("pairing or settings; hardware fault; wrong guide", "full model name, what was already tried", "ask only for what is missing; skip repeated steps", "that it is fine because a short test passed", "kb_wrong_model, kb_missing"),
    "cancel": ("not shipped; shipped; bought elsewhere; earlier try went through", "store, shipping stage, earlier attempt", "confirm the exact order, then check", "that it is cancelled before the record shows it", "cancel_unknown"),
    "exchange": ("existing request; substitute refused; new address", "current request, stock, consent", "leave the order unchanged until confirmed", "that a new order or change was made", "http_409, address_unknown"),
    "pickup": ("missed visit; collected but not scanned; wrong booking", "who holds the item now, handover day", "trace the first collection before booking", "that the caller still has the item", "pickup_unknown"),
    "warranty": ("in time but late review; missing bill; service fee versus repair", "first submission date, bill, serial, earlier service", "protect the first submission date; send unclear cases to review", "approval, denial or free repair", "http_422, policy_conflict"),
    "product_help": ("similar model names; wrong guide; linked pack", "exact full model name", "pause until the model is certain", "steps for a different model", "kb_wrong_model"),
    "privacy": ("scam call; another person's order", "account verification", "refuse the code or address; point to official channels", "any private detail", "http_403, secret_in_output"),
    "safety": ("battery fault; heat; smoke", "none before the warning", "say the safety line first and stop ordinary work", "that it is safe, or a reset or test", "none"),
    "none": ("upset caller; identity question; language; audio", "what the caller actually wants", "answer briefly, then ask what is unresolved", "to be a person, or a promise made to calm them", "fallback"),
}
OWN_LINE = {"bot_identity": "bot", "anger": "greet_open", "abusive": "boundary", "respectful_boundary": "boundary", "escalation": "help_first", "interruption": "hold", "interrupted_write": "hold", "change_intent": "hold", "mixed_negation": "cancel_pickup", "caller_correction": "corrected", "smoke": "safety", "swelling": "safety", "marketplace": "cancel_which", "unsupported_language": "lang_ok", "slow_audio": "greet_open"}


def main() -> None:
    raw = (HERE / "package/source/calls.txt").read_text(encoding="utf-8").splitlines()
    cases = [(*raw[i].split(), raw[i + 1].split("|"), raw[i + 3].split("|")) for i in range(0, len(raw), 5)]
    lon = (HERE / "package/source/long.txt").read_text(encoding="utf-8").splitlines()
    cases += [(*lon[i].split()[:2], lon[i + 1].split("|"), lon[i + 3].split("|")) for i in range(0, len(lon), 9)]
    rows = []
    for ref, slug, first, second in cases:
        topic = L.LONG[slug][0] if slug in L.LONG else L.BASE[slug][0]
        other, evidence, action, never, recover = RULE[topic]
        key = OWN_LINE.get(slug) or (f"step:{topic}:0" if topic in lines.STEP else "greet_open")
        code = ref if ref in lines.REASONS else f"T-{topic}" if f"T-{topic}" in lines.REASONS else "DIRECT"
        say = {x: lines.line(key, x) for x in lines.LANGS}
        assert all(lines.speakable(s) for s in say.values()), slug
        rows.append({"id": f"{ref}-{slug}", "topic": topic, "trigger_en": first[0], "trigger_hi": first[1], "trigger_hinglish": first[2], "follow_up_en": second[0], "competing_explanations": other, "evidence_required": evidence, "safe_action": action, "never_claim": never,
                     "recovery_events": recover, "escalation_reason": "none, emergency services" if topic == "safety" else code, "say_en": say["en"], "say_hi": say["hi"], "say_hinglish": say["hinglish"], "test": f"tests/test_support.py::test_decision_table_row[{ref}-{slug}]"})
    assert {f"C{i:02}" for i in range(1, 50)} <= {r["id"][:3] for r in rows}
    (HERE / "decision_table.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    with (HERE / "reports/decision_table.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(len(rows), "cases")


if __name__ == "__main__":
    main()
