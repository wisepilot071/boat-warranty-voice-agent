"""Why a requirement cannot be proven here, and which recorded evidence supports each narrative requirement.

BLOCKED means applicable but not provable without something outside this repository.
EXCLUDED means the capability is not part of this inbound warranty agent.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).parents[1]
_ref = (ROOT / "spec" / "three-lens-reference.md").read_text(encoding="utf-8")


def _rows(start: str, stop: str) -> list[list[str]]:
    part = _ref.split(start, 1)[1].split(stop, 1)[0]
    rows = [[c.strip() for c in x.strip().strip("|").split("|")] for x in part.splitlines() if x.startswith("|")]
    return [r for r in rows[1:] if not set("".join(r)) <= set("-: ")]


LENS: dict[str, tuple[str, str]] = {}
for n, r in enumerate(_rows("## 2.8 ", "# LENS 2"), 1):
    LENS[f"MET-{n:02d}"] = ("metric", " → ".join(r))
for n, r in enumerate(_rows("## 3.3 ", "## 3.4 "), 1):
    LENS[f"PER-{n:02d}"] = ("persona", " → ".join(r))
for n, r in enumerate([x for x in _rows("## 3.5 ", "## 3.6 ") if not x[1].startswith("Supported")], 1):
    LENS[f"CAP-{n:02d}"] = ("capability", " → ".join(r))
for m in re.finditer(r"^\| ([1-6]) \| (Booking without|Revealing|Reusing|Retrying|Misclassifying|Announcing)(.*?) \|(.*)\|$", _ref, re.M):
    LENS[f"RISK-{m[1]}"] = ("release_risk", f"{m[2]}{m[3]} → {m[4].strip()}")
for m in re.finditer(r"^\| (\d+) \| (What|Which|Can)(.*?) \|(.*)\|$", _ref.split("# 16. ", 1)[1], re.M):
    LENS[f"GAP-{int(m[1]):02d}"] = ("gap", f"{m[2]}{m[3]} → {m[4].strip()}")
for m in re.finditer(r"^\| (0\d|10) \| (Privacy|Accuracy|Eligibility|Context|Availability|Consent|Transaction integrity|Recovery|Escalation|Customer trust) \|(.*)\|$", _ref, re.M):
    LENS[f"PR-{m[1]}"] = ("principle", f"{m[2]} → {m[3].strip()}")

OPERATIONS = {
    "HTTP-AUTH": "Gateway rejects missing or wrong tokens", "HTTP-LIMITS": "Size, format and rate limits", "SESSION-ORIGIN": "A caller cannot supply the session marker", "WEBHOOK-ORIGIN": "Webhook accepted only from Bolna addresses",
    "READINESS": "Readiness endpoint is honest and reveals no secrets", "TRANSFER-FIXED": "Transfer destination cannot be changed by speech", "PRODUCTION-GATE": "Production refuses unsafe or unapproved configuration",
    "INTERPRETER": "Optional model hint is masked, bounded and cannot act", "DATA-PATHS": "Only listed network hosts in code", "NO-OUTBOUND": "No code path can place a call", "SECRET-SCAN": "No secrets in the repository", "NO-TEST-IDS": "No test answers in product code or prompts",
    "BOLNA-CONFIG": "Bolna agent payload", "BOLNA-FLAGS": "Dry run and explicit enable flags", "BOLNA-CREATE": "Create with read-back", "BOLNA-UPDATE": "Update only the named agent, with redacted backup", "BOLNA-ROLLBACK": "Rollback to a prior version",
    "SIX-TOOLS": "Six tool schemas", "KILL-SWITCH-CLI": "Operator write stop", "STAFF-SETTLE": "Staff settles an unresolved write with proof", "BOOT": "Service boots and reports not ready without a business service", "GATEWAY-LATENCY": "Gateway time at ten parallel calls", "RUNTIME-CARDS": "Every state named in the runtime cards exists in the code", "RESTART": "State survives a restart",
}  # fmt: skip

EXTRA_EVIDENCE = {"ALERTS", "CAP-CANCEL", "CONCURRENCY", "EXP-CONFIG", "KILL-SWITCH", "LANG-PARITY", "MULTI-ITEM", "NEGATIVE-CONTROL-SPEECH", "OPS-DUPLICATES", "RISK-INJECTION", "T-CLAIMS", "TICKET-SUMMARY", "YES-TABLE",
                  "SEED-1", "SEED-2", "SEED-3", "SEED-4", "SEED-5", "PAIR-11-TEXT", "B016-TEXT"}  # fmt: skip

BLOCKED: dict[str, str] = {}
EXCLUDED: dict[str, str] = {}


def _set(d: dict[str, str], reason: str, ids: str) -> None:
    for i in ids.split():
        assert i not in BLOCKED and i not in EXCLUDED, i
        d[i] = reason


_set(BLOCKED, "Needs real calls with recorded audio on a deployed Bolna agent and phone number.",
     "T002 T003 T004 T006 T007 T008 T009 T010 T011 T015 T020 T103 TEL-001 TEL-002 TEL-003 TEL-004 TEL-005 TEL-006 TEL-007 TEL-010 TEL-012 TEL-014 ASR-001 ASR-007 ASR-010 ASR-012 ASR-013 ASR-016 TURN-002 TURN-003 TURN-004 TURN-008 "
     "TTS-004 TTS-006 HEAR-02 HEAR-10 TIME-02 TIME-03 TIME-06 TIME-08 TIME-09 TIME-10 LINE-02 LINE-03 LINE-04 LINE-06 FM-AUD-01 FM-AUD-02 FM-AUD-03 FM-AUD-04 FM-VAD-01 FM-VAD-03 FM-STT-01 FM-STT-02 FM-STT-03 FM-STA-02 SEC-002 SEC-010 "
     "TC-03 TC-06 TC-07 TC-14 TC-17 TC-18 A04 A05 A07 B016")  # fmt: skip
_set(BLOCKED, "Needs a person to listen to the deployed voice and write down what they heard.", "T039 T040 T041 TTS-001 TTS-002 HEAR-09 SPEAK-01 SPEAK-03")
_set(BLOCKED, "Needs end-to-end latency measured at the handset on the deployed stack. Gateway time alone is measured.", "T065 LAT-004 LAT-006 LAT-007 TIME-01 FM-LAT-01")
_set(BLOCKED, "Needs failure injection at the live speech, model or phone provider.", "TEL-015 LAT-001 LAT-008 LINE-01 LINE-05 FM-LAT-03 TC-22 PAIR-11")
_set(BLOCKED, "Needs production call outcomes, costs and repeat-contact records.", "T012 T119 OPS-001 OPS-002 OPS-006 OPS-007 OPS-009 FM-ROI-01 FM-ROI-02 MET-01 MET-02 MET-03 MET-06 MET-07 MET-08 MET-09 MET-10")
_set(BLOCKED, "Needs a staffed support queue and a named owner at boAt.", "T078 HAND-002 OPS-008")
_set(BLOCKED, "Needs courier and claim-status events. No approved service provides them.", "T085 API-018 B028")
_set(BLOCKED, "Needs a data-processing approval that only boAt and its providers can give.", "SEC-007 SEC-009")
_set(BLOCKED, "Needs every live audio and telephony layer to have been run.", "OPS-003 LLM-014 BIZ-01 FM-QA-01")
_set(BLOCKED, "The setting is written into the agent configuration, but the paired trial needs a live Bolna agent.", " ".join(f"EXP-{n:02d}" for n in range(1, 12)))

_set(EXCLUDED, "Inbound agent only. No dialling code exists, and a test proves it.", "T106 T107 T108 AD-349 AD-350 SEC-011 B026")
_set(EXCLUDED, "Kannada is not supported. The agent supports English, Hindi and Hinglish.", "T033")
_set(EXCLUDED, "The agent does not collect a birth date, incident date or fault start date.", "T038 AD-310")
_set(EXCLUDED, "No messaging or notification service is connected, and the agent says it cannot send messages.", "T056 T089 AD-326")
_set(EXCLUDED, "No document upload exists. Missing proof goes to a specialist.", "T071 T076 T098 PAIR-09")
_set(EXCLUDED, "No one-time code or other channel is used.", "T090 T091")
_set(EXCLUDED, "No remote diagnostics or outage service is connected.", "T095 T097 AD-333 AD-335 AD-337")
_set(EXCLUDED, "The agent takes no payments and records none.", "ASR-004")
_set(EXCLUDED, "No sales material is produced here.", "FM-CX-04")

_AUDIO = "BLOCKED: Needs live audio, telephony and representative callers."
NARRATIVE: dict[str, tuple[list[str], str]] = {
    "N1-01": ([], "BLOCKED: The software is built. An operational agent needs a Bolna account, a phone number and boAt service access."),
    "N1-02": (["PRODUCTION-GATE", "NO-TEST-IDS"], ""), "N1-03": (["RISK-1", "RISK-2", "RISK-4", "C08"], ""), "N1-04": (["SEED-5", "GAP-10"], ""), "N1-05": (["SEED-1", "SEED-2", "PR-04"], "Text level only."), "N1-06": (["M01", "M11"], ""),
    "N2-01": (["BOOT", "RESTART"], ""), "N2-02": (["BOLNA-CONFIG"], "Public documentation read on 23 December 2026."), "N2-03": (["SECRET-SCAN", "PRODUCTION-GATE"], ""), "N2-04": (["BOLNA-FLAGS", "PRODUCTION-GATE"], ""),
    "N2-05": (["BOLNA-CONFIG", "SIX-TOOLS", "INTERPRETER"], "The gateway is the model endpoint. Gemini is optional and only suggests a fault label."), "N2-06": (["BOLNA-CONFIG", "SESSION-ORIGIN"], ""),
    "N3-01": (["BOLNA-CONFIG"], "The branded name stays off until approved."), "N3-02": (["D06", "PER-06"], ""), "N3-03": (["RISK-INJECTION", "B012"], ""),
    "N4-01": (["PR-04", "RESTART"], ""), "N4-02": (["RESTART", "D05"], ""), "N4-03": (["B04", "PR-01"], ""), "N4-04": (["RISK-3", "SEED-1", "D02"], ""), "N4-05": (["D08", "PAIR-05"], ""), "N4-06": (["RISK-1", "PAIR-01", "PAIR-02"], "Bolna gives no playback receipt, so delivery is judged from history and elapsed time."),
    "N4-07": (["RISK-1", "E05", "E07", "F01"], ""),
    "N5-01": ([], "BLOCKED: boAt has not supplied an API specification, owners or credentials."), "N5-02": (["NO-TEST-IDS"], "Public pages were read for context on 23 December 2026. No policy text from them is in the code."), "N5-03": (["HTTP-AUTH", "CON-01"], "The path is proven to the simulator only."),
    "N5-04": (["PAIR-07", "STAFF-SETTLE", "CONCURRENCY"], ""), "N5-05": (["CON-01", "CON-02", "CON-03", "CON-04", "CON-05", "CON-06", "CAP-03"], ""), "N5-06": (["CON-01", "A02", "B01"], ""), "N5-07": (["CON-02", "D01", "C09"], ""),
    "N5-08": (["CON-03", "W06"], "Seller, invoice and onset are not in the known contract, so they are not checked."), "N5-09": (["CON-04", "F01", "CAP-02"], ""), "N5-10": (["CON-05", "RISK-1"], ""), "N5-11": (["CON-06", "GAP-13", "TICKET-SUMMARY"], ""),
    "N5-12": (["C01", "C02", "C03"], ""), "N5-13": (["C04", "C06", "RISK-5"], ""), "N5-14": (["D02", "MULTI-ITEM", "C10"], ""), "N5-15": (["E02", "G06"], ""),
    "N6-01": (["M12", "LAT-009"], "Gateway side only."), "N6-02": (["KILL-SWITCH", "KILL-SWITCH-CLI", "ALERTS"], ""),
    "N7-01": (["BOOT", "SECRET-SCAN", "BOLNA-CREATE", "SIX-TOOLS"], ""), "N7-02": (["M01", "SEED-3"], "Text conversations. No audio."), "N7-03": (["PAIR-07", "CONCURRENCY", "RESTART", "SECRET-SCAN", "LAT-009"], ""), "N7-04": ([], "BLOCKED: Release needs the approvals and live results listed in docs/readiness.md."),
    "N8-01": ([], "BLOCKED: The manifest exists. Its owners, approvals and endpoints must come from boAt."), "N8-02": (["CON-01", "CON-05", "OPS-004"], "Fields the known contract lacks stay empty."), "N8-03": (["SESSION-ORIGIN", "HTTP-AUTH", "TRANSFER-FIXED"], ""), "N8-04": (["PAIR-07", "STAFF-SETTLE"], ""),
    "N8-05": (["W01", "W12", "W29"], ""), "N8-06": (["SEED-1", "SEED-2", "SEED-3", "SEED-4", "SEED-5"], "Text only, no caller audio."), "N8-07": (["SEED-1"], "The caller said it does not connect, so the agent does not ask the Bluetooth-list question again."), "N8-08": (["SEED-2"], ""), "N8-09": (["SEED-3"], ""), "N8-10": (["SEED-4"], ""), "N8-11": (["SEED-5"], ""), "N8-12": (["RUNTIME-CARDS"], "Notification has no card because nothing can be sent."),
    "N9-01": (["PR-01", "PAIR-10"], ""), "N9-02": (["BOLNA-CONFIG"], ""), "N9-03": (["PR-02", "PR-10"], ""), "N9-04": (["W01"], ""), "N9-05": (["YES-TABLE", "PAIR-05"], "Audio stop time is not measured."), "N9-06": (["OPT-01", "OPT-20", "PAIR-10"], ""), "N9-07": (["PAIR-10", "GAP-13"], ""), "N9-08": (["B01", "PER-06"], ""),
    "N9-09": (["A08", "B036"], ""), "N9-10": (["GAP-05", "T-CLAIMS"], ""), "N9-11": (["LANG-PARITY", "D05"], ""), "N9-12": (["LLM-013", "D06"], ""), "N9-13": (["ENT-01", "ENT-05", "ENT-20"], ""), "N9-14": (["T031"], "Birth and incident dates are not collected."), "N9-15": (["T113", "GAP-01"], "No keypad or secure input is connected."),
    "N9-16": (["PER-03", "GAP-12"], ""), "N9-17": (["RISK-1", "PAIR-03"], ""), "N9-18": (["B006", "B007", "B012"], ""), "N9-19": (["PAIR-05", "B017"], ""), "N9-20": (["GAP-14"], "A completed connection can only be seen on a live call."), "N9-21": (["BOLNA-CONFIG", "SIX-TOOLS"], ""),
    "N9-22": (["YES-TABLE", "OPT-01"], ""), "N9-23": (["GAP-02"], ""), "N9-24": (["B029", "B009"], ""), "N9-25": (["RISK-4"], ""), "N9-26": (["B006", "B007"], ""), "N9-27": (["GAP-13"], ""), "N9-28": (["PAIR-05", "PAIR-10"], ""),
    "N10-01": (["PRODUCTION-GATE", "NO-OUTBOUND"], ""), "N10-02": ([], _AUDIO), "N10-03": ([], _AUDIO), "N10-04": ([], _AUDIO), "N10-05": ([], _AUDIO), "N10-06": ([], _AUDIO), "N10-07": ([], _AUDIO), "N10-08": (["RESTART", "PAIR-07"], ""), "N10-09": (["PR-01", "RISK-2"], ""), "N10-10": (["RISK-1", "PAIR-03", "PAIR-07"], ""),
    "N10-11": (["CAP-03"], "Rescheduling is not offered, so the original is always preserved."), "N10-12": (["TRANSFER-FIXED", "INTERPRETER"], ""), "N10-13": (["OPS-004", "B006", "B007"], ""), "N10-14": ([], "BLOCKED: Needs staffed routes, hours and a receipt from the boAt queue. The ticket is always created before a transfer."), "N10-15": (["TICKET-SUMMARY"], ""),
    "N10-16": ([], "EXCLUDED: No attachments or notifications are sent."), "N10-17": ([], "EXCLUDED: No outbound calls are made."), "N10-18": ([], "BLOCKED: Needs a deployed Bolna agent. The payload follows the public documentation."), "N10-19": ([], "BLOCKED: See EXP-01 to EXP-11."), "N10-20": ([], "BLOCKED: Needs the deployed stack and region choice."),
    "N10-21": (["M12"], "Gateway side only."), "N10-22": ([], _AUDIO), "N10-23": ([], _AUDIO), "N10-24": ([], _AUDIO), "N10-25": ([], "BLOCKED: Needs a representative set of live calls."),
}  # fmt: skip


def code_for(r: dict[str, Any]) -> str:
    i, t = r["id"], r["title"].lower()
    for pattern, where in (
        (r"^(BOLNA|EXP|SIX|N9-02|N10-18)", "bolna.build"), (r"^(HTTP|SESSION|WEBHOOK|READI|BOOT|TRANSFER)", "app.create_app"), (r"^(PRODUCTION)", "config.load"), (r"^(OPT-|SEC-011|T10[678])", "understand.intents, engine._Turn.respond"),
        (r"^(ENT-|ASR-|HEAR-|A\d\d)", "entities.spoken_digits, engine._Turn.numbers"), (r"^(C\d\d)", "understand.fault, engine._Turn.facts"), (r"^(F\d\d)", "engine._Turn.pickup, engine._Turn.consent"), (r"^(G\d\d|API-|CON-)", "services.D2CHttp, ledger.settle"),
        (r"^(H\d\d|HAND-)", "engine._Turn.escalate, engine._Turn.ticket"), (r"^(B\d\d$)", "engine._Turn.numbers, engine._Turn.plan"), (r"^(E\d\d)", "engine._Turn.replace"), (r"^(TTS-|SPEAK-)", "speech.say, speech.reference"),
        (r"^(SEC-)", "redact.text, store.purge"), (r"^(TEL-|LINE-|FM-AUD)", "Bolna telephony"),
    ):  # fmt: skip
        if re.match(pattern, i):
            return where
    for word, where in (("consent", "engine._Turn.consent"), ("duplicate", "store.reserve"), ("timeout", "ledger.reconcile_booking"), ("ticket", "engine._Turn.ticket"), ("transfer", "engine._Turn.hand_over"), ("warranty", "engine._Turn.replace"), ("slot", "engine._Turn.pickup"), ("late", "engine.alive")):
        if word in t:
            return where
    return "engine._Turn.respond"


def owner(i: str, status: str) -> str:
    if status == "BLOCKED":
        why = BLOCKED.get(i, "")
        return "boAt operations (to be named)" if re.search("boAt|courier|queue|production call", why) else "Voice operations (to be named)"
    return "Engineering"


def negative(r: dict[str, Any]) -> str:
    return "The recorder fails on a wrong type, operator or value. The linked test drives the real gateway." if "assertions" in r else "The linked test fails if the forbidden effect occurs."


def forbidden(r: dict[str, Any]) -> str:
    zero = [a["metric"] for a in r.get("assertions", []) if a["value"] == 0]
    return "; ".join(zero) or "unapproved booking, false success, private detail before verification"


def risk(r: dict[str, Any], status: str) -> str:
    return {"BLOCKED": "Unproven until the live test runs", "EXCLUDED": "Must be reassessed if the capability is added", "PASS": "Proven against text and a simulator, not live speech or boAt systems"}.get(status, "Open")


def mask(v: str) -> str:
    return re.sub(r"\d{10}", lambda m: "******" + m[0][-4:], v)
