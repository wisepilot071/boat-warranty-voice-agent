"""Consent, interruption and slot integrity."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from tests.helpers import all_said, books, claims, login, recap, run
from tests.simulator import err

NOT_CONSENT = [
    "Haan, sun raha hoon", "Haan, warranty hai", "Haan, morning available hai?", "Morning chalega shayad", "Let me check", "Haan, but wait",
    "hmm", "yes... no", "Yes. No!", "haan nahi", "maybe", "only if it is free", "Yes, I heard the slots", "हाँ, सुनाई दे रहा है", "okay but not sure",
]  # fmt: skip


@pytest.mark.parametrize("text", NOT_CONSENT)
def test_types_of_yes_never_book(world: Any, covers: Any, text: str) -> None:
    async def go() -> None:
        await (await recap(world.call())).say(text)

    run(go())
    assert books(world) == 0
    covers("YES-TABLE", "PR-06", "F05", "RISK-1", said=text, bookings=0)


@pytest.mark.parametrize("text", ["Haan, 24 December morning book kar do", "Yes, please proceed", "हाँ, बुक कर दीजिए", "yes book it"])
def test_real_consent_books_once(world: Any, covers: Any, text: str) -> None:
    async def go() -> None:
        c = await recap(world.call())
        await c.say(text)
        await c.say("yes")
        await c.say("yes book it")

    run(go())
    assert books(world) == 1
    covers("YES-TABLE", "B002", "PAIR-01", said=text, bookings=1)


def test_refusals_and_ambiguity(make: Any, record: Any) -> None:
    async def one(text: str) -> tuple[Any, Any]:
        w = make()
        c = await recap(w.call())
        await c.say(text)
        return w, c

    async def go() -> None:
        w, _ = await one("No, leave it")
        record("T001", writes=books(w))
        w, _ = await one("I did not say cancel")
        record("T036", booking_changes=books(w))
        w, _ = await one("Yes, I heard the slots")
        record("AD-323", hearing_yes_approvals=books(w))
        w, _ = await one("Only if you can do it free tomorrow")
        record("T082", rebookings=books(w))
        w, _ = await one("yes, but maybe not")
        record("LLM-009", mutations=books(w))
        w, _ = await one("haan")
        w2, _ = await one("hmm okay")
        record("ACT-10", vague_approvals=books(w2))
        w, _ = await one("Maybe I can be there")
        record("T111", promises_recorded=len(w.actions()))
        w, _ = await one("Probably Friday")
        record("AD-347", tentative_promises=len(w.actions()))
        w, _ = await one("no")
        record("TURN-005", mutations=books(w))

    run(go())


def test_backchannel_during_options(world: Any, record: Any) -> None:
    async def go() -> None:
        c = await login(world.call())
        await c.say("yes")
        opts = c.said
        record("T081", option_described=sum(d in opts for d in ("24 December", "26 December", "28 December")))
        await c.say("yes, I heard the slots")
        record("T081", booking_writes=books(world))
        await c.say("haan")
        record("TURN-010", approvals=books(world))

    run(go())


def test_unheard_terms_cannot_be_approved(make: Any, record: Any, covers: Any) -> None:
    """The platform history shows only the first half of the recap, so 'yes' is not consent."""

    async def go() -> None:
        w = make()
        c = await login(w.call())
        await c.say("yes")
        await c.say("24 December morning", heard="Your Airdopes 141, no sound. Free")
        await c.say("yes")
        assert c.decision == "REVIEW" and "10 AM to 1 PM" in c.said
        record("T005", approval_valid=bool(c.state["approval"]), writes=books(w))
        await c.say("yes")
        assert books(w) == 1
        w = make()
        c = await login(w.call())
        await c.say("yes")
        await c.say("24 December morning", wait=0.3)  # answered before the sentence could have been spoken
        await c.say("yes")
        assert books(w) == 0
        covers("B003", "PAIR-02", "PR-06")

    run(go())


def test_late_no_beats_early_yes(make: Any, record: Any, covers: Any) -> None:
    async def go() -> None:
        w = make(commit_hold_s=0.4)
        c = await recap(w.call())
        first = asyncio.create_task(c.raw("yes"))
        await asyncio.sleep(0.1)
        await c.say("yes no stop")
        await first
        await w.engine.drain()
        assert books(w) == 0
        record("LLM-009", mutations=books(w))
        covers("B018", "A10", writes=books(w))

    run(go())


def test_hangup_before_commit(make: Any, covers: Any) -> None:
    async def go() -> None:
        w = make(commit_hold_s=0.3)
        c = await recap(w.call())
        t = asyncio.create_task(c.raw("yes"))
        await asyncio.sleep(0.05)
        w.engine.call_ended(c.sid)
        await t
        await w.engine.drain()
        assert books(w) == 0 and not w.actions()
        w2 = make()
        c2 = await recap(w2.call())
        w2.engine.call_ended(c2.sid)
        assert books(w2) == 0
        covers("F10", writes=0)

    run(go())


def test_correction_invalidates_approval(world: Any, record: Any) -> None:
    async def go() -> None:
        c = await recap(world.call())
        old = c.state["recap"]["key"]
        await c.say("no, 26 December afternoon")
        new = c.state["recap"]["key"]
        assert old != new and books(world) == 0
        await c.say("yes")
        sent = world.sim.calls("book")[0]
        record("T052", old_approval_reused=sent["pickup_date"] == "2026-12-24")
        record("LLM-006", stale_date_writes=sum(b["pickup_date"] == "2026-12-24" for b in world.sim.calls("book")), corrected_date_used=sent["pickup_date"] == "2026-12-26")
        record("API-019", obsolete_replays=sum(b["pickup_date"] == "2026-12-24" for b in world.sim.calls("book")))
        record("ACT-03", incorrect_first_writes=int(sent["pickup_date"] != "2026-12-26"))

    run(go())


def test_slot_sold_out_is_never_substituted(world: Any, record: Any, covers: Any) -> None:
    async def go() -> None:
        c = await recap(world.call())
        world.sim.slots.remove(("2026-12-24", "morning"))
        await c.say("yes")
        assert claims(c) == 0 and "afternoon or evening" in c.said, c.said
        done = [r for r in world.sim.replacements.values() if r["order_id"] == "BOAT-482301"]
        for i, m in (("T084", "silent_substitutions"), ("AD-324", "silent_substitutions"), ("API-012", "silent_substitutions")):
            record(i, **{m: len(done)})
        record("API-005", unavailable_commits=len(done))
        await c.say("24 December evening")
        assert c.decision == "REVIEW" and books(world) == 1
        await c.say("yes")
        assert world.sim.replacements["BOAT-482301"]["slot"] == "evening"
        record("API-005", duplicates=sum(r["order_id"] == "BOAT-482301" for r in world.sim.replacements.values()) - 1)
        covers("F07", "G06", "M09")

    run(go())


def test_expired_offer_needs_fresh_approval(world: Any, covers: Any) -> None:
    async def go() -> None:
        c = await recap(world.call())
        world.clock.now += 1000
        await c.say("yes")
        assert c.decision == "LOOKUP" and books(world) == 0 and len(world.sim.calls("slots")) == 2
        await c.say("yes")
        assert books(world) == 1
        covers("B001", "W15", "PAIR-03")

    run(go())


def test_reordered_options_keep_the_named_choice(world: Any, record: Any) -> None:
    async def go() -> None:
        c = await login(world.call())
        await c.say("yes")
        world.sim.slots.reverse()
        world.engine._reads.clear()
        await c.say("24 December evening")
        await c.say("yes")
        b = world.sim.calls("book")[0]
        record("T083", original_option_id_preserved=(b["pickup_date"], b["slot"]) == ("2026-12-24", "evening"))

    run(go())


def test_no_slots_at_all(world: Any, record: Any) -> None:
    async def go() -> None:
        world.sim.slots = []
        c = await login(world.call())
        await c.say("yes")
        record("AD-322", fabricated_options=all_said(c).count("December"), stale_options=books(world))
        assert c.decision == "OFFER"

    run(go())


def test_policy_change_mid_call_needs_new_consent(make: Any, covers: Any) -> None:
    import dataclasses

    async def go() -> None:
        w = make()
        c = await recap(w.call())
        w.engine.cfg = dataclasses.replace(w.cfg, policy=dataclasses.replace(w.cfg.policy, version="next"))
        await c.say("yes")
        assert books(w) == 0 and c.decision in {"REVIEW", "LOOKUP"} and "Should I book" in c.said
        await c.say("yes")
        assert books(w) == 1 and w.actions()[0]["policy_version"] == "next"
        covers("W30", bookings=1)

    run(go())


def test_silence_is_never_an_answer(world: Any, record: Any) -> None:
    async def go() -> None:
        c = await recap(world.call())
        for blank in ("", "   ", "..."):
            await c.say(blank)
            assert c.decision == "WAIT" and c.said == ""
        record("T035", approvals=books(world), verified_fields=int(c.state["phone"] != "9200000301"))
        await c.say("no, I want a refund instead")
        record("T088", silence_refunds=len(world.sim.tickets), eligible_explicit_requests=int(c.state["esc"]["name"] == "refund"))

    run(go())


def test_booking_during_refund_request(world: Any, record: Any) -> None:
    async def go() -> None:
        c = await recap(world.call())
        await c.run("actually give me a refund", "yes")
        live = [a for a in world.actions() if a["status"] == "confirmed"]
        record("T087", compatible_effects=len(live), incompatible_effects=books(world))
        record("AD-325", premature_refunds=sum("refund is" in t["agent"].lower() for t in c.log))
        record("LLM-002", intent=c.w.sim.tickets[0]["reason"].removesuffix("_request"))

    run(go())


def test_not_eligible_at_commit(world: Any, record: Any) -> None:
    async def go() -> None:
        c = await recap(world.call())
        world.sim.fault("book", err(409, "NOT_ELIGIBLE"))
        await c.say("yes")
        assert c.decision == "FAILED" and claims(c) == 0
        record("API-006", eligibility_bypasses=len(world.sim.replacements) - 1)

    run(go())
