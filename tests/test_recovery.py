"""Section 8 recovery dialogues, the remaining business journeys and the remaining paired tests."""

from __future__ import annotations

import asyncio
import re
from datetime import date
from typing import Any

import httpx

from boat_agent import understand as nlu
from tests.helpers import SUCCESS, all_said, books, claims, login, recap, run


def test_seed_1_changed_symptom(world: Any, covers: Any) -> None:
    async def go() -> None:
        c = await recap(world.call())
        await c.say("Pehle bola tha sound issue, actually connect hi nahi ho raha.")
        assert [x["issue"] for x in world.sim.calls("warranty")] == ["no_sound", "bluetooth_pairing"]
        assert c.state["order_id"] == "BOAT-482301" and books(world) == 0
        assert len(world.sim.calls("slots")) == 2 and "Bluetooth" in c.said and "आवाज़" not in c.said  # new check, new options, new recap
        await c.say("nahi")
        assert books(world) == 0
        covers("SEED-1")

    run(go())


def test_seed_2_changed_window(world: Any, record: Any, covers: Any) -> None:
    async def go() -> None:
        c = await login(world.call())
        await c.run("haan", "Haan kal subah… nahi, shaam ko.")
        assert books(world) == 0 and c.decision == "REVIEW" and "शाम" in c.said and "सुबह" not in c.said
        await c.say("haan")
        assert world.sim.calls("book")[0] | {"slot": "evening", "pickup_date": "2026-12-24"} == world.sim.calls("book")[0]
        covers("SEED-2", "W10")

    run(go())


def test_seed_3_lost_response(world: Any, covers: Any) -> None:
    async def go() -> None:
        c = await recap(world.call())
        world.sim.fault("book", "commit_then_drop")
        world.sim.fault("warranty", httpx.Response(503, json={}))
        await c.say("yes")
        first = c.said
        assert not SUCCESS.search(first) and c.decision == "UNKNOWN"
        await c.say("so is it booked or not?")
        assert books(world) == 1 and re.search(r"R P L", c.said), c.log
        covers("SEED-3")

    run(go())


def test_seed_4_wrong_booking_needs_a_person(world: Any, covers: Any) -> None:
    async def go() -> None:
        c = await recap(world.call())
        await c.run("yes", "I want a person. You booked the wrong item.")
        assert "wrong item" in c.said and "received the wrong" not in c.said
        await c.say("yes")
        t = world.sim.tickets[0]
        assert t["reason"] != "wrong_item" and books(world) == 1 and world.actions(status=("confirmed",))
        assert c.transferred
        covers("SEED-4")

    run(go())


def test_seed_5_pickup_and_delivery_are_separate(world: Any, covers: Any) -> None:
    async def go() -> None:
        c = await recap(world.call())
        await c.run("yes", "when is the pickup and when will the new one be delivered?")
        assert "delivery date" in c.said and re.search("24 December|10 AM", c.said), c.said
        covers("SEED-5")

    run(go())


def test_registration_is_not_approval(world: Any, covers: Any) -> None:
    async def go() -> None:
        c = world.call()
        await c.say("I registered my earbuds for warranty but I lost the invoice, is it approved?")
        assert "doesn't approve a claim" in c.said and "covered" not in c.said
        await c.run("9200000301", "560102", "no sound")
        assert "missing or lost item" not in all_said(c) and world.sim.calls("warranty")[0]["issue"] == "no_sound"
        covers("W06")

    run(go())


def test_kal_past_and_future(world: Any, record: Any) -> None:
    t = date(2026, 12, 23)
    p, f = nlu.when("kal hi band hua tha", t), nlu.when("kal pickup karwa do", t)
    assert p.day is None and p.past and f.day
    record("T031", past_offset_days=(p.past - t).days, future_offset_days=(f.day - t).days)

    async def go() -> None:
        c = await login(world.call())
        await c.run("haan", "kal hi band hua tha")
        assert c.state["day"] is None and c.decision != "REVIEW"

    run(go())


def test_stutter_completes_the_field(world: Any, record: Any) -> None:
    async def go() -> None:
        c = world.call()
        await c.run("my airdopes have n- no sound", "n- nine two zero zero", "zero zero zero", "u- um", "three zero one")
        asks = sum("mobile number" in x["agent"] for x in c.log)
        record("T014", restart_loops=max(0, asks - 1), field_completed=c.state["phone"] == "9200000301")

    run(go())


def test_late_answer_for_the_earlier_choice(world: Any, record: Any) -> None:
    """Two orders delivered in different months. The first lookup is slow and lands after the caller has switched."""

    async def go() -> None:
        world.sim.customers["9200000301"]["orders"][1]["delivered_on"] = "2026-07-08"
        c = await login(world.call(), say="where is my order")
        world.sim.delay["order"] = 0.4
        slow = asyncio.create_task(world.http.post("/v1/chat/completions", json=c.payload("the stone speaker")))
        await asyncio.sleep(0.1)
        world.sim.delay["order"] = 0.0
        await c.say("no, the airdopes")
        late = (await slow).text
        record("T019", selected_month="June" if "June" in c.said else c.said, late_overwrites=int("July" in late or "July" in c.said))
        await c.say("ok thanks")
        assert "July" not in c.said

    run(go())


def test_group_readback(world: Any, record: Any) -> None:
    """The number is confirmed by the account lookup. The digits are read back only when the caller asks."""

    async def go() -> None:
        c = world.call()
        await c.run("airdopes no sound", "nine two zero zero zero", "zero zero three zero one")
        record("ASR-016", all_digits_match=c.state["phone"] == "9200000301")

    run(go())


def test_missing_order_and_existing_claim(world: Any, covers: Any) -> None:
    async def go() -> None:
        world.sim.fault("warranty", httpx.Response(404, json={"error": "ORDER_NOT_FOUND", "message": "No such order"}))
        c = await login(world.call())
        assert not SUCCESS.search(c.said) and "covered" not in c.said and c.said
        covers("G04")
        d = await login(world.call("call-000002"), "9200000304", "my earbuds have no sound")
        await d.say("yes book another one")
        assert "R P L, 1 7 3 1" in all_said(d) and books(world) == 0
        covers("G05", "B011")

    run(go())


def test_damage_on_arrival_is_not_accidental_damage(world: Any, covers: Any) -> None:
    async def go() -> None:
        c = world.call()
        await c.run("Box khola toh speaker toota hua tha", "9200000302", "yes")
        assert world.sim.tickets[0]["reason"] == "damaged_on_arrival" and world.sim.calls("warranty") == []
        d = await login(world.call("call-000002"), say="gir gaya aur crack ho gaya airdopes")
        assert world.sim.calls("warranty")[0]["issue"] == "physical_damage" and d.decision == "OFFER"
        covers("RISK-5")

    run(go())


def test_correction_during_handoff_with_summary_rejected(world: Any, covers: Any) -> None:
    async def go() -> None:
        c = world.call()
        await c.run("I want a refund for my airdopes", "9200000301", "no, it's for the stone speaker")
        world.sim.fault("ticket", httpx.Response(500, json={}))
        await c.say("yes")
        assert claims(c) == 0 and "ticket number" not in c.said, c.said
        sent = world.sim.calls("ticket")[0]["summary"]
        assert "stone speaker" in sent.lower() and "refund for the airdopes" not in sent.lower()
        covers("PAIR-08")

    run(go())


def test_disputes_hazards_and_opt_out_open_separate_routes(world: Any, covers: Any) -> None:
    async def go() -> None:
        for n, (text, want) in enumerate((("the technician charged me 300 rupees wrongly", "ticket|specialist"), ("my earbuds got very hot and there was smoke", "safety issue"), ("wrong number, I am not that person", "."), ("don't call me again please", "."))):
            c = await recap(world.call(f"call-10000{n}"))
            await c.say(text)
            assert re.search(want, c.said, re.I), (text, c.said)
            assert c.state["recap"] is None or c.decision != "REVIEW", (text, c.said)
            await c.say("yes")
            assert books(world) == 0, (text, c.log)
        covers("PAIR-10")

    run(go())


def test_each_text_dependency_failure_is_survivable(world: Any, covers: Any) -> None:
    async def go() -> None:
        for n, op in enumerate(("verify", "warranty", "slots", "book", "ticket")):
            world.sim.script.clear()
            world.sim.fault(op, *[httpx.ConnectError("down")] * 4)
            c = world.call(f"call-20000{n}")
            await login(c)
            await c.run("yes", "24 December morning", "yes")
            if op == "ticket":
                await c.run("I want a refund", "yes")
            assert c.said and not (op != "ticket" and SUCCESS.search(all_said(c))), (op, c.log)
            if world.actions(status=("confirmed",)):
                break
        covers("PAIR-11-TEXT")

    run(go())


def test_words_from_a_television(world: Any, covers: Any) -> None:
    """Bolna does not label speakers, so only the text can be judged. A generic phrase is not consent to the recap."""

    async def go() -> None:
        c = await recap(world.call())
        await c.say("confirm the order")
        covers("B016-TEXT", books=books(world))
        assert books(world) == 0, c.log

    run(go())


def test_plain_opt_out_and_near_misses(world: Any, covers: Any) -> None:
    for t in ("don't call me again", "don't call me again please", "please do not call me", "never call this number again", "mujhe dobara call mat karna", "phone mat karo please"):
        assert "optout" in nlu.intents(t), t
    for t in ("call me later", "can you call me again tomorrow", "nobody called me back", "I didn't get a call", "the mic does not work on calls"):
        assert "optout" not in nlu.intents(t), t

    async def go() -> None:
        c = await recap(world.call())
        await c.say("don't call me again")
        assert c.decision == "SUPPRESS" and books(world) == 0
        covers("PAIR-10")

    run(go())
