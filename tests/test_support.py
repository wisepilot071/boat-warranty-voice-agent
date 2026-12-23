"""Support flow: reviewed speech, failures, handoff order and the real HTTP entry point with fake providers.
Fixture replays are regression tests on supplied data. They say nothing about the trained model."""

from __future__ import annotations

import asyncio
import collections
import csv
import json
import os
import re
from pathlib import Path
from typing import Any

import httpx
import pytest

from boat_agent.app import create_app
from boat_agent.support import calls, lines
from boat_agent.support.handoff import (
    ENDED,
    FINAL_PLAYING,
    HANGUP_PENDING,
    HELPING,
    SUBMITTING,
    CaseTimeout,
    Desk,
    HandoffStore,
    Receipt,
)
from boat_agent.support.service import Support, TextPhone, TicketCases, UnboundCases
from tests.harness import World

ROOT = Path(__file__).parents[1]
PKG = ROOT / "training" / "package"
L3 = lines.LANGS
needs_data = pytest.mark.skipif(not PKG.exists(), reason="the source dataset is not in the public copy")
CODES = [c for c in lines.REASONS if re.fullmatch(r"C\d\d|DIRECT", c)]


class Cases:
    def __init__(self) -> None:
        self.saved: dict[str, dict[str, Any]] = {}
        self.sent: list[str] = []
        self.queries = 0
        self.amended: list[str] = []
        self.plan: list[Any] = []
        self.lookup_down = 0

    def _receipt(self, op: str, **x: Any) -> Receipt:
        c = self.saved[op]
        return Receipt(**({"case_id": f"CASE-{op}", "call_id": c["call_id"], "operation": op, "durable": True, "reason": c["reason"]} | x))

    def submit(self, op: str, case: dict[str, Any]) -> Receipt | None:
        self.sent.append(op)
        step = self.plan.pop(0) if self.plan else None
        if step == "lost_before":
            raise CaseTimeout
        if step == "reject":
            return None
        self.saved[op] = dict(case)
        if step == "lost_after":
            raise CaseTimeout
        return self._receipt(op, **step) if isinstance(step, dict) else self._receipt(op)

    def query(self, op: str) -> Receipt | None:
        self.queries += 1
        if self.lookup_down:
            self.lookup_down -= 1
            raise CaseTimeout
        return self._receipt(op) if op in self.saved else None

    def amend(self, case_id: str, op: str, case: dict[str, Any]) -> Receipt | None:
        self.amended.append(op)
        if self.plan and self.plan.pop(0) == "amend_fails":
            return None
        return Receipt(case_id, case["call_id"], op, True, case["reason"])


class Phone:
    def __init__(self) -> None:
        self.log: list[tuple[str, str, str]] = []
        self.fail = 0

    def play(self, call_id: str, playback_id: str, text: str) -> None:
        self.log.append(("play", playback_id, text))

    def stop(self, call_id: str) -> None:
        self.log.append(("stop", call_id, ""))

    def hangup(self, call_id: str, command_id: str) -> bool:
        self.log.append(("hangup", call_id, command_id))
        if self.fail:
            self.fail -= 1
            return False
        return True

    def n(self, kind: str) -> int:
        return sum(x[0] == kind for x in self.log)

    @property
    def last(self) -> str:
        return [x for x in self.log if x[0] == "play"][-1][1]


def desk(path: Any = ":memory:", **k: Any) -> tuple[Desk, Cases, Phone]:
    c, p = Cases(), Phone()
    return Desk(HandoffStore(path), c, p, **k), c, p


def go(d: Desk, reason: str = "C07", lang: str = "en", call: str = "call-1") -> str:
    return d.request(call, reason=reason, lang=lang, insists=True, facts={})


# ------------------------------------------------------------------ supplied fixtures
@needs_data
def test_every_dialogue_line_is_reviewed_and_speakable() -> None:
    rows = [json.loads(x) for x in (PKG / "data/annotated.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 7125
    n = 0
    for r in rows:
        for i, (lang, key) in enumerate(zip(r["reply_languages"], r["speech_ids"], strict=True)):
            text = r["messages"][2 * i + 2]["content"]
            n += 1
            assert lines.speakable(text)
            if key.startswith("handoff_"):
                code = key[8:]
                assert lines.announcement(code, lang) == text and lines.line(key, lang) != text  # only the desk may say it
            elif key in lines.EVIDENCE:
                assert lines.line(key, lang) != text and lines.line(key, lang, frozenset({key})) == text
            elif key not in lines.OWN:
                assert lines.line(key, lang) == text
    assert n == 16380


@needs_data
def test_441_unsatisfied_and_147_resolved_paths() -> None:
    rows = [json.loads(x) for x in (PKG / "data/annotated.jsonl").read_text(encoding="utf-8").splitlines()]
    count: collections.Counter[str] = collections.Counter()
    for r in rows:
        if r["style"] not in ("unsatisfied", "resolved"):
            continue
        count[r["style"]] += 1
        d, c, p = desk()
        first, last = r["reply_languages"][0], r["reply_languages"][-1]
        assert d.request("x", reason=r["source"], lang=first, insists=False, facts={}) == "try_help" and not c.sent
        if r["style"] == "resolved":
            d.withdraw("x")
            assert not p.log and d.get("x").state == HELPING
            continue
        assert go(d, r["source"], last, "x") == "submitted"
        assert p.log[-1][2] == r["messages"][-1]["content"]
        assert d.playback("x", "playback_started", p.last) == "ignored" and not p.n("hangup")
        assert d.playback("x", "playback_finished", p.last) == "ended"
        assert [x[0] for x in p.log] == ["play", "hangup"] and len(c.sent) == 1
    assert count == {"unsatisfied": 441, "resolved": 147}


@needs_data
def test_failure_drills_and_blocked_outputs() -> None:
    drills = [json.loads(x) for x in (PKG / "data/failure_drills.jsonl").read_text(encoding="utf-8").splitlines()]
    for x in drills:
        _, said = lines.error_line(x["event"], x["language"])
        assert said == ("" if x["channel"] in ("listen", "recording") else x["say"])
    blocked = [json.loads(x) for x in (PKG / "qa/blocked_outputs.jsonl").read_text(encoding="utf-8").splitlines()]
    d, _, p = desk()
    for x in blocked:  # raw output has no route to speech: as a key it is unknown, as an event it is unknown
        said = lines.line(str(x["raw"]), x["lang"])
        assert said in (lines.ERRORS["fallback"][x["lang"]], lines.ERRORS["llm_unverified_claim"][x["lang"]])
        _, err = lines.error_line(str(x["raw"]), x["lang"], unresolved=x["unresolved_write"])
        assert err == lines.ERRORS[x["expected"]][x["lang"]]
        assert d.request("y", reason=x["raw"], lang=x["lang"], insists=False, facts={}) in ("try_help", "ask_reason", "submitted", "ignored")
        if p.log:
            assert all(str(x["raw"]) != t for _, _, t in p.log)
    assert (len(drills), len(blocked)) == (486, 735)


def test_csv_is_what_the_runtime_says() -> None:
    f = Path.home() / "Downloads" / "boAt-Error-Responses.csv"
    if not f.exists():
        pytest.skip("source file is not on this computer")
    rows = list(csv.DictReader(f.open(encoding="utf-8-sig")))
    for r in rows:
        for lang in L3:
            if r["action"] == "hangup_on_final_playback_finished":
                assert lines.announcement(r["event"], lang) == r[lang]
                assert all(r[lang] != e[lang] for e in lines.ERRORS.values())  # never a generic fallback
            else:
                assert lines.ERRORS[r["event"]][lang] == r[lang]
    assert len(rows) == 104


@pytest.mark.parametrize("code", [c for c in lines.REASONS])
def test_decision_table_covers_every_case(code: str) -> None:
    table = json.loads((ROOT / "training/decision_table.json").read_text(encoding="utf-8")) if (ROOT / "training/decision_table.json").exists() else None
    for lang in L3:
        s = lines.announcement(code, lang, female=True)
        assert lines.speakable(s) and "XYZ" not in s and code not in s
        assert bool(re.search(r"[\u0900-\u097f]", s)) == (lang == "hi")
        assert "raha hoon" not in s and "रहा हूँ" not in s
    if table and code.startswith("C"):
        assert any(row["id"].startswith(code) for row in table)


def test_own_lines_are_clean_and_complete() -> None:
    every = [*lines.OWN.values(), *(x for v in lines.STEP.values() for x in v)]
    for row in every:
        assert set(row) == set(L3)
        for lang, s in row.items():
            assert lines.speakable(s) and len(re.findall(r"[.?!।](?:\s|$)", s)) <= 4 and s.count("?") <= 1, s
            assert bool(re.search(r"[\u0900-\u097f]", s)) == (lang == "hi"), s
            assert not re.search(r"(?:has been|have) (?:cancelled|refunded|booked)|within \d|calm down", s, re.I)


# ------------------------------------------------------------------ order of events
@pytest.mark.parametrize("bad", [{"case_id": ""}, {"call_id": "someone-else"}, {"durable": False}, {"operation": "other"}, {"reason": "C01"}, "reject"])
def test_only_a_matching_durable_receipt_counts(bad: Any) -> None:
    d, c, p = desk()
    c.plan = [bad]
    assert go(d) == "not_confirmed"
    assert not p.log and d.get("call-1").state == HELPING  # nothing announced, call still open
    assert go(d) == "submitted" and c.sent[0] == c.sent[1]  # same operation, so the service can deduplicate


def test_lost_answers_never_create_a_second_case() -> None:
    d, c, p = desk()
    c.plan = ["lost_after"]
    assert go(d) == "submitted" and len(c.sent) == 1 and c.queries == 1
    d, c, p = desk()
    c.plan = ["lost_before"]
    assert go(d) == "submitted" and len(c.saved) == 1  # proven absent, then sent once
    d, c, p = desk()
    c.plan, c.lookup_down = ["lost_after"], 1
    assert go(d) == "not_confirmed" and d.get("call-1").state == SUBMITTING and not p.log
    assert go(d) == "submitted" and len(c.sent) == 1


@pytest.mark.parametrize("lang", L3)
def test_stale_duplicate_and_crossed_audio_events(lang: str) -> None:
    d, c, p = desk()
    go(d, lang=lang)
    go(d, call="call-2")
    mine = d.get("call-1").playback_id
    for call, kind, pid in (("call-1", "playback_finished", "old"), ("call-1", "playback_finished", d.get("call-2").playback_id), ("call-9", "playback_finished", mine), ("call-1", "tts_generated", mine), ("call-1", "queued", mine)):
        assert d.playback(call, kind, pid) == "ignored"
    assert not p.n("hangup")
    assert d.playback("call-1", "playback_finished", mine) == "ended" and d.playback("call-1", "playback_finished", mine) == "ignored"
    assert p.n("hangup") == 1 and d.get("call-2").state == FINAL_PLAYING
    assert [e for e, _ in d.store.events("call-1")] == ["submitting", "accepted", "final_playing", "hangup_requested", "ended"]


def test_interruption_correction_withdrawal_and_amendment() -> None:
    d, c, p = desk()
    go(d)
    old = p.last
    assert d.interrupted("call-1", withdraw=False, reason=None, lang="hi") == "submitted" and p.log[-1][2] == lines.announcement("C07", "hi")
    assert d.playback("call-1", "playback_finished", old) == "ignored" and len(c.sent) == 1  # late event of the cut sentence
    assert d.interrupted("call-1", withdraw=False, reason="C47", lang="hi") == "submitted" and p.log[-1][2] == lines.announcement("C47", "hi") and len(c.amended) == 1
    c.plan = ["amend_fails"]
    n = p.n("play")
    assert d.interrupted("call-1", withdraw=False, reason="C09", lang="hi") == "not_confirmed" and p.n("play") == n and d.get("call-1").reason == "C47"
    assert d.interrupted("call-1", withdraw=True, reason=None, lang="hi") == "withdrawn" and d.get("call-1").state == HELPING and not p.n("hangup")
    d, c, p = desk()
    go(d)
    assert d.playback("call-1", "playback_failed", p.last) == "recover" and d.retry("call-1") == "submitted" and len(c.sent) == 1
    assert d.playback("call-1", "playback_finished", p.last) == "ended"


def test_hangup_failure_retries_only_the_hangup() -> None:
    alerts: list[str] = []
    d, c, p = desk(alert=alerts.append)
    p.fail = 2
    go(d)
    assert d.playback("call-1", "playback_finished", p.last) == "hangup_pending" and d.get("call-1").state == HANGUP_PENDING
    assert d.retry("call-1") == "hangup_pending" and d.retry("call-1") == "ended"
    assert (p.n("play"), p.n("hangup"), len(c.sent)) == (1, 3, 1) and len({x[2] for x in p.log if x[0] == "hangup"}) == 1
    d, c, p = desk(alert=alerts.append)
    p.fail = 9
    go(d)
    d.playback("call-1", "playback_finished", p.last)
    for _ in range(6):
        d.retry("call-1")
    assert p.n("hangup") == 4 and len(alerts) == 1 and d.get("call-1").state != ENDED


@pytest.mark.parametrize("stage", ["submitting", "playing", "hangup"])
def test_restart_resumes_without_repeating(tmp_path: Path, stage: str) -> None:
    f = tmp_path / "h.db"
    d, c, p = desk(f)
    if stage == "submitting":
        c.plan, c.lookup_down = ["lost_after"], 1
    p.fail = 1 if stage == "hangup" else 0
    go(d)
    if stage == "hangup":
        d.playback("call-1", "playback_finished", p.last)
    again = Desk(HandoffStore(f), c, p)
    assert again.store.pending() == [("boat", "call-1")]
    again.retry("call-1")
    assert len(c.sent) == 1
    if stage != "hangup":
        assert again.playback("call-1", "playback_finished", p.last) == "ended"
    assert again.get("call-1").state == ENDED


def test_caller_hangs_up_first() -> None:
    d, c, p = desk()
    go(d)
    assert d.ended("call-1") == "ended" and p.n("hangup") == 0 and p.n("stop") == 1
    assert d.playback("call-1", "playback_finished", p.last) == "ignored" and d.retry("call-1") == "nothing" and go(d) == "ignored" and len(c.sent) == 1


def test_missing_reason_is_asked_once_then_direct() -> None:
    d, c, p = desk()
    assert d.request("a", reason=None, lang="en", insists=False, facts={}) == "try_help"
    assert d.request("a", reason=None, lang="en", insists=True, facts={}) == "ask_reason"
    assert d.request("a", reason=None, lang="en", insists=True, facts={}) == "submitted"
    assert "speak to a person directly" in p.log[-1][2]


# ------------------------------------------------------------------ failures and the HTTP service
@pytest.mark.parametrize("lang", L3)
def test_unfinished_write_comes_before_any_other_error(lang: str) -> None:
    for w in ("refund", "cancel", "pickup", "ticket", "address"):
        for e in lines.ERRORS:
            assert lines.error_line(e, lang, unresolved=w) == ("reconcile", lines.ERRORS[f"{w}_unknown"][lang])
    assert lines.error_line("llm_timeout", lang)[0] == "read_once" and lines.error_line("llm_timeout", lang, repeated=True)[0] == "offer_alternative"
    assert "two" in lines.error_line("asr_number", "en")[1]


def test_class_ticket_service_is_never_resent_after_a_lost_answer() -> None:
    seen: list[dict[str, Any]] = []

    def make(answer: Any) -> TicketCases:
        def h(r: httpx.Request) -> httpx.Response:
            seen.append(json.loads(r.content))
            if isinstance(answer, Exception):
                raise answer
            return answer

        return TicketCases("https://x.invalid/v1", "t", httpx.MockTransport(h))

    good = httpx.Response(200, json={"created": True, "ticket_id": "TKT-1", "phone": "9200000301"})
    for answer, want, n in ((good, "submitted", 1), (httpx.ReadTimeout("x"), "not_confirmed", 1), (httpx.Response(500, json={}), "not_confirmed", 1), (httpx.Response(422, json={}), "not_confirmed", 1), (httpx.Response(200, json={"created": True}), "not_confirmed", 1)):
        seen.clear()
        p = Phone()
        d = Desk(HandoffStore(), make(answer), p)
        assert d.request("c", reason="T-refund", lang="en", insists=True, facts={"phone": "9200000301"}) == want
        assert len(seen) == n and seen[0]["reason"] == "refund_request" and bool(p.log) == (want == "submitted")
        if isinstance(answer, httpx.ReadTimeout):
            d.request("c", reason="T-refund", lang="en", insists=True, facts={"phone": "9200000301"})
            assert len(seen) == 1


def scripted(text: str) -> calls.Reading:
    acts = {a for a, w in (("human_request", "person"), ("refuse_help", "useless"), ("withdraw", "never mind"), ("hold", "keep it")) if w in text}
    return calls.Reading(frozenset(acts), "refund" if "refund" in text else "safety" if "smoke" in text else "none", None, "en", None)


def test_through_the_real_http_service(world: World) -> None:
    ended: list[str] = []
    cases = Cases()
    phone = TextPhone(lambda c: bool(ended.append(c)) or True)
    app = create_app(world.cfg, world.engine, worker=False, support=Support(Desk(HandoffStore(), cases, phone), phone, scripted))

    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://g", headers={"Authorization": f"Bearer {world.cfg.gateway_token}"}) as h:
            said: list[str] = []

            async def say(text: str) -> dict[str, Any]:
                said.append(text)
                m = [{"role": "system", "content": "[session call_sid=call-http01 execution_id=exec-http01]"}, *[{"role": "user", "content": x} for x in said]]
                r = await h.post("/v1/chat/completions", json={"model": "boat-support", "messages": m})
                return r.json()

            a = await say("my refund is late")
            assert "refund" in a["choices"][0]["message"]["content"].lower() and "support" in a
            await say("give me a person")
            b = await say("useless, person now")
            final = b["choices"][0]["message"]["content"]
            assert final == lines.announcement("T-refund", "en") and b["support"]["playback_id"] not in final
            ev = lambda **x: h.post("/v1/support/events", json={"call_id": "call-http01", **x})  # noqa: E731
            assert (await ev(kind="playback_finished", playback_id="wrong")).json() == {"result": "ignored"} and not ended
            assert (await h.post("/v1/support/events", json={}, headers={"Authorization": "x"})).status_code == 401
            assert (await ev(kind="playback_finished", playback_id=b["support"]["playback_id"])).json() == {"result": "ended"}
            assert ended == ["call-http01"] and len(cases.sent) == 1
            assert (await say("hello?"))["choices"][0]["message"]["content"] == ""  # nothing more is ever said
            old = await h.post("/v1/chat/completions", json=world.call().payload("my airdopes have no sound") | {"model": "boat-gateway"})
            assert "mobile number" in old.text  # the earlier flow is untouched

    asyncio.run(run())


def test_no_case_service_means_no_announcement_and_no_hangup() -> None:
    phone = Phone()
    d = Desk(HandoffStore(), UnboundCases(), phone)
    c = calls.SupportCall("n", d, scripted)
    c.hear("my refund is late")
    c.hear("give me a person")
    t = c.hear("useless, person now")
    assert t.say == lines.ERRORS["case_not_confirmed"]["en"] and not phone.log


# ------------------------------------------------------------------ the trained router, when it is installed
@pytest.fixture(scope="module")
def read() -> Any:
    pytest.importorskip("sklearn")
    folder, enc = ROOT / "training/artifacts/router-v3", os.environ.get("ENCODER_DIR")
    if not enc or not (folder / "model.joblib").exists():
        pytest.skip("set ENCODER_DIR to test the trained router")
    from functools import partial

    from boat_agent.support.encoder import Encoder
    from boat_agent.support.router import Router

    return partial(calls.read_guarded, Router(folder, Encoder(enc)))


def test_router_file_is_checked_before_loading(tmp_path: Path) -> None:
    pytest.importorskip("sklearn")
    from boat_agent.support.router import Router

    (tmp_path / "config.json").write_text(json.dumps({"model_sha256": "0" * 64}), encoding="utf-8")
    (tmp_path / "model.joblib").write_bytes(b"not a model")
    with pytest.raises(ValueError, match="checksum"):
        Router(tmp_path)


@pytest.mark.parametrize(("a", "b"), [(a, b) for a in L3 for b in L3 if a != b])
def test_trained_call_keeps_the_problem_across_languages(read: Any, a: str, b: str) -> None:
    say = {"en": ("My refund has not come back yet", "That did not help, stop repeating it", "Please connect me to a manager"), "hi": ("मेरा रिफ़ंड अभी तक नहीं आया", "इससे मदद नहीं हुई, वही मत दोहराइए", "मुझे मैनेजर से बात करनी है"), "hinglish": ("mera refund abhi tak nahi aaya", "isse help nahi hui, wahi mat dohrao", "mujhe manager se baat karni hai")}
    d, c, p = desk()
    call = calls.SupportCall("sw", d, read)
    one = call.hear(say[a][0])
    assert one.lang == a and one.key == "step:refund:0"
    two = call.hear(say[b][2])
    assert two.lang == b and two.action == "help" and two.say and not c.sent
    three = call.hear(say[b][1])
    assert three.action == "submit" and p.log[-1][2] in (lines.announcement(x, b) for x in ("T-refund", "C07", "C08", "C33"))


def test_trained_interruption_of_the_final_sentence(read: Any) -> None:
    d, c, p = desk()
    call = calls.SupportCall("i", d, read)
    call.hear("mera refund abhi tak nahi aaya")
    call.hear("agent se baat karao")
    call.hear("manager se baat karao abhi")
    first = p.last
    t = call.hear("nahi, transfer mat karo")
    assert t.action == "keep" and t.say and d.playback("i", "playback_finished", first) == "ignored" and not p.n("hangup")


TABLE = json.loads((ROOT / "training/decision_table.json").read_text(encoding="utf-8")) if (ROOT / "training/decision_table.json").exists() else []


@pytest.mark.parametrize("row", TABLE, ids=[r["id"] for r in TABLE])
def test_decision_table_row(row: dict[str, str]) -> None:
    """The whole path for one case in every start and end language: help once, still unhappy, handed over, ended."""
    topic = row["topic"]
    for a in L3:
        for b in L3:
            d, c, p = desk(female=True)
            now = {"acts": frozenset(), "lang": a}
            call = calls.SupportCall("t", d, lambda _, now=now: calls.Reading(now["acts"], topic if not now["acts"] else "none", row["id"][:3] if row["id"][0] == "C" else None, now["lang"], None))
            one = call.hear(row[f"trigger_{a}"])
            assert one.say and lines.speakable(one.say) and one.lang == a
            if topic == "safety":
                assert one.action == "safety" and one.say == row[f"say_{a}"] and not c.sent
                continue
            now |= {"acts": frozenset({"human_request"}), "lang": b}
            two = call.hear("person")
            assert two.action == "help" and two.lang == b and two.say != one.say and not c.sent
            now["acts"] = frozenset({"refuse_help"})
            three = call.hear("no use")
            if three.action == "ask_reason":
                three = call.hear("no use")
            assert three.action == "submit" and len(c.sent) == 1
            want = row["escalation_reason"] if topic != "none" or row["id"][0] == "C" else "DIRECT"
            assert p.log[-1][2] == lines.announcement(want, b, female=True), p.log[-1][2]
            assert d.playback("t", "playback_finished", p.last) == "ended" and p.log[-1][0] == "hangup"


@pytest.mark.parametrize(("text", "solved"), [("Actually I found it", True), ("it is working now", True), ("haan mil gaya", True), ("अब ठीक हो गया", True), ("it is not working", False), ("app says it is fixed", False), ("abhi tak nahi mila", False), ("अभी ठीक नहीं हुआ", False)])
def test_a_solved_problem_is_noticed(text: str, solved: bool) -> None:
    d, _, _ = desk()
    assert (calls.SupportCall("s", d, scripted).hear(text).key == "solved") is solved
