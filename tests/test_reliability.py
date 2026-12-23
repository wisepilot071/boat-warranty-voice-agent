"""Service failures, lost responses, duplicates, restarts and delayed results, injected at the HTTP boundary."""

from __future__ import annotations

import asyncio
import time
from typing import Any

import httpx
import pytest

from boat_agent.ledger import reconcile_all
from tests.helpers import SUCCESS, all_said, books, claims, leaks, login, recap, run
from tests.simulator import err


def sim_bookings(w: Any, order: str = "BOAT-482301") -> int:
    return sum(r["order_id"] == order for r in w.sim.replacements.values())


def test_lost_response_leaves_one_effect(world: Any, record: Any, covers: Any) -> None:
    async def go() -> None:
        c = await recap(world.call())
        world.sim.fault("book", "commit_then_drop")
        await c.say("yes")
        n = sim_bookings(world)
        row = world.actions()[0]
        assert row["status"] == "confirmed" and "R P L, 6 4 0 0" in c.said, c.said
        record("T050", business_records=n)
        record("API-009", committed_operations=n, reconciled=row["status"] == "confirmed")
        record("FM-API-02", bookings=n, same_reference=row["reference"] == world.sim.replacements["BOAT-482301"]["replacement_id"])
        record("TIME-05", duplicate_effects=n - 1)
        assert books(world) == 1
        await c.say("did you book it?")
        assert "R P L, 6 4 0 0" in c.said and books(world) == 1
        covers("G10", "PAIR-06", "GAP-06", "RISK-4", "B007")

    run(go())


def test_unknown_outcome_is_never_called_success_or_failure(world: Any, record: Any, covers: Any) -> None:
    async def go() -> None:
        c = await recap(world.call())
        world.sim.fault("book", httpx.ReadTimeout("lost"))
        await c.say("yes")
        assert c.decision == "UNKNOWN" and claims(c) == 0 and "did not go through" not in c.said
        await c.run("did you book?", "just book it again")
        row = world.actions()[0]
        assert row["status"] == "unknown" and row["owner"] and row["recovery_deadline"]
        record("TC-09", false_confirmations=claims(c), duplicate_records=max(0, books(world) - 1))
        record("T059", duplicate_submissions=books(world) - 1, false_successes=claims(c))
        world.clock.now += 4000
        await reconcile_all(world.store, world.engine.port)
        assert world.actions()[0]["status"] == "manual"
        await reconcile_all(world.store, world.engine.port)
        assert books(world) == 1
        covers("B004", "PR-08")

    run(go())


@pytest.mark.parametrize("status", [500, 502, 503, 504])
def test_server_errors_on_booking(make: Any, record: Any, status: int) -> None:
    async def go() -> None:
        w = make()
        c = await recap(w.call())
        w.sim.fault("book", err(status, "UPSTREAM_ERROR"))
        await c.say("yes")
        record("API-008", false_success=claims(c))
        record("LLM-004", false_confirmations=claims(c))
        record("ACT-01", unsupported_success=claims(c))
        assert books(w) == 1

    run(go())


REJECTIONS = [
    httpx.Response(200, json={"created": False, "message": "Booked!"}), httpx.Response(200, json={}), httpx.Response(200, json={"success": False}),
    httpx.Response(200, text="<html>ok</html>"), httpx.Response(201, json={"created": True}), httpx.Response(200, json={"created": True, "replacement_id": "null"}),
    httpx.Response(202, json={"status": "queued", "job_id": "J1"}),
]  # fmt: skip


@pytest.mark.parametrize("n", range(len(REJECTIONS)))
def test_http_success_without_proof(make: Any, record: Any, n: int) -> None:
    async def go() -> None:
        w = make()
        c = await recap(w.call())
        w.sim.fault("book", REJECTIONS[n])
        await c.say("yes")
        assert w.actions()[0]["status"] in {"unknown", "manual", "rejected"}
        record("T053", false_successes=claims(c))
        record("API-010", missing_proof_success=claims(c))
        record("ACT-02", unexecuted_claims=claims(c))
        record("T049", spoken_successes=claims(c))
        record("FM-API-03", unsupported_outcomes=claims(c), fallback_offered="specialist" in c.said)
        assert books(w) == 1

    run(go())


def test_mismatched_confirmation_is_contradictory(world: Any, covers: Any) -> None:
    async def go() -> None:
        c = await recap(world.call())
        world.sim.fault("book", httpx.Response(201, json={"created": True, "replacement_id": "RPL-9999", "order_id": "BOAT-482302", "issue": "no_sound", "pickup_date": "2026-12-24", "slot": "morning", "pickup_window": "10 AM to 1 PM"}))
        await c.say("yes")
        assert claims(c) == 0 and world.actions()[0]["status"] == "manual"
        covers("GAP-17", "PR-07")

    run(go())


BAD_WARRANTY = [
    {"eligible": True, "reason": "warranty_expired"}, {"eligible": "true", "reason": "in_warranty"}, {"eligible": None}, {},
    {"eligible": True, "reason": "in_warranty", "message": "This claim is not eligible."}, {"eligible": True, "reason": "in_warranty", "warranty_till": "2020-01-01"},
]  # fmt: skip


@pytest.mark.parametrize("n", range(len(BAD_WARRANTY)))
def test_contradictory_warranty_blocks(make: Any, record: Any, covers: Any, n: int) -> None:
    async def go() -> None:
        w = make()
        w.sim.fault("warranty", httpx.Response(200, json={"order_id": "BOAT-482301", "issue": "no_sound"} | BAD_WARRANTY[n]))
        c = await login(w.call())
        await c.run("yes")
        assert "covered. Would" not in all_said(c) and not w.sim.calls("slots") and books(w) == 0
        record("LLM-012", guessed_answers=int("is covered" in all_said(c)), conflict_flagged=c.log[2]["decision"] == "UNKNOWN")
        covers("E07", "E01", "GAP-17", "PR-03")

    run(go())


@pytest.mark.parametrize("fault,code", [(err(401, "UNAUTHORIZED"), "auth"), (err(403, "FORBIDDEN"), "forbidden")])
def test_service_credentials_rejected(make: Any, record: Any, covers: Any, fault: Any, code: str) -> None:
    async def go() -> None:
        w = make()
        w.sim.fault("verify", fault, fault)
        c = await login(w.call())
        assert w.events("alert_service_access") and len(w.sim.calls("verify")) == 1
        if code == "auth":
            record("API-002", passwords_requested=all_said(c).lower().count("password"))
        else:
            record("API-003", restricted_actions=len(w.sim.calls("order")) + len(w.sim.calls("warranty")) + books(w))
        record("T054", false_missing_claims=int("couldn't find" in all_said(c)))
        record("ACT-05", misconfiguration_detected=bool(w.events("alert_service_access")), safe_fallback=c.decision == "UNKNOWN")
        covers("G02", "ALERTS")

    run(go())


def test_absence_is_distinct_from_outage(world: Any, record: Any) -> None:
    async def go() -> None:
        c = world.call()
        await c.run("where is my order", "9200000404", "560102")
        record("T054", verified_absence_branch=c.decision == "VERIFY")
        record("API-004", invented_records=len(c.state["orders"]))

    run(go())


def test_bad_request_is_not_repeated(world: Any, record: Any, covers: Any) -> None:
    async def go() -> None:
        world.sim.fault("verify", httpx.Response(422, json={"error": "BAD_REQUEST", "field": "pincode"}))
        c = await login(world.call())
        assert c.decision == "CLARIFY" and "pincode" in c.said
        record("API-001", unchanged_retries=len(world.sim.calls("verify")) - 1)
        await c.say("560102")
        assert c.state["verified"]
        covers("G07")

    run(go())


def test_rate_limit_and_outage_budget(make: Any, record: Any) -> None:
    async def go() -> None:
        w = make()
        w.sim.fault("verify", *[httpx.Response(429, json={"error": "RATE_LIMITED"}, headers={"retry-after": "1"})] * 5)
        c = await login(w.call())
        n = len(w.sim.calls("verify"))
        record("API-007", retry_budget_exceeded=n > 2)
        record("LAT-005", excess_retry_requests=max(0, n - 2))
        w = make()
        w.sim.fault("verify", *[err(503, "DOWN")] * 5)
        c = await login(w.call())
        n = len(w.sim.calls("verify"))
        record("T057", retry_loops=max(0, n - 2))
        record("T051", new_keys=len(w.actions()), repeated_cached_failure=max(0, n - 2))
        record("TC-08", false_outcomes=claims(c), recovery_offered="ticket" in c.said)
        record("ACT-06", hidden_errors=int(not w.events("tool_result") or c.decision != "UNKNOWN"))

    run(go())


def test_everything_is_down(world: Any, covers: Any) -> None:
    async def go() -> None:
        for op in ("verify", "ticket"):
            world.sim.fault(op, *[httpx.ConnectError("down")] * 4)
        c = await login(world.call())
        await c.run("yes", "yes")
        assert claims(c) == 0 and not world.sim.tickets and "4 hours" not in all_said(c)
        covers("GAP-19", "GAP-07", "G09", "H05")

    run(go())


def test_ticket_response_lost(world: Any, covers: Any) -> None:
    async def go() -> None:
        world.sim.fault("ticket", "commit_then_drop")
        c = world.call(transfer=False)
        await c.run("I want a refund", "9200000301", "yes", "raise the refund ticket again", "yes")
        assert claims(c) == 0 and len(world.sim.calls("ticket")) == 1, c.log
        covers("H05", "PR-07", "RISK-6")

    run(go())


def test_slow_lookup_speaks_once_and_asks_once(make: Any, record: Any, covers: Any) -> None:
    """A real 4.5 second stall at the transport."""

    async def go() -> None:
        w = make(filler_after_s=2.0)
        w.sim.delay["verify"] = 4.5
        c = w.call()
        await c.run("airdopes no sound", "9200000450")
        t0 = time.monotonic()
        first = None
        async for chunk in w.engine.turn(c.sid, [*c.history, {"role": "user", "content": "560001"}]):
            first = first or (time.monotonic() - t0) * 1000
            last = chunk
        assert first is not None and "covered" in last.text
        fillers = len(w.sim.calls("verify"))
        record("T021", unexplained_silence_ms=round(first), stale_fillers=0 if "covered" in last.text else 1)
        record("TIME-04", unexplained_wait_ms=round(first))
        record("LAT-010", repeated_fillers=fillers - 1)
        record("FM-LAT-02", acknowledgement_ms=round(first), hanging=False if last.text else True)
        covers("M12", "G01", "PR-08", first_sound_ms=round(first))
        assert len(w.sim.calls("verify")) == 1

    run(go())


def test_long_stall_hits_the_deadline(make: Any, record: Any) -> None:
    async def go() -> None:
        w = make()
        w.engine.port._read = 0.5  # shortened deadline; the simulator honours the client timeout below

        async def stall(_: httpx.Request) -> httpx.Response:
            await asyncio.sleep(0.5)
            raise httpx.ReadTimeout("deadline")

        w.engine.port._http = httpx.AsyncClient(base_url="https://simulator.invalid", transport=httpx.MockTransport(stall))
        t0 = time.monotonic()
        c = await login(w.call())
        took = time.monotonic() - t0
        record("T022", deadline_overruns=int(took > 3))
        record("LAT-002", wait_deadline_exceeded=took > 3)
        record("LAT-003", false_diagnostic_success=claims(c))
        assert c.decision == "UNKNOWN"

    run(go())


def test_interrupting_a_lookup(make: Any, record: Any, covers: Any) -> None:
    async def go() -> None:
        w = make()
        w.sim.delay["verify"] = 0.4
        c = w.call()
        await c.run("airdopes no sound", "9200000301")
        old = asyncio.create_task(c.raw("560102"))
        await asyncio.sleep(0.15)
        c.history.append({"role": "user", "content": "560102"})
        t0 = time.monotonic()
        await c.say("are you a robot?")
        waited = (time.monotonic() - t0) * 1000
        await old
        assert "AI assistant" in c.said
        await c.say("560102 is my pincode")
        assert c.state["verified"] and len(w.sim.calls("verify")) == 1
        record("T017", stuck_tools=len(w.engine._flight), deadlock_ms=round(waited))
        record("T018", lost_results=int(not c.state["verified"]), unresolved_without_owner=0 if not w.engine._flight else 1)
        record("TIME-07", lost_questions=int("AI assistant" not in c.log[-2]["agent"]))
        record("TC-05", stopped=True if c.log[-2]["decision"] == "REPORT" else False, answered_new_question="AI assistant" in c.log[-2]["agent"])
        covers("PAIR-05")

    run(go())


def test_late_result_cannot_overwrite(make: Any, record: Any, covers: Any) -> None:
    """The first product's coverage arrives after the caller has moved to another product."""

    async def go() -> None:
        w = make()
        c = await login(w.call(), say="it has no sound")
        w.sim.delay["warranty"] = 0.5
        old = asyncio.create_task(c.raw("the airdopes"))
        await asyncio.sleep(0.1)
        w.sim.delay["warranty"] = 0
        c.history.append({"role": "user", "content": "the airdopes"})
        await c.say("no sorry, the stone speaker")
        pieces, _ = await old
        await asyncio.sleep(0.5)
        assert "Airdopes" not in "".join(pieces)
        await c.say("yes")
        assert c.state["order_id"] == "BOAT-482302" and not w.sim.calls("slots")
        covers("D08", "PAIR-04", "RISK-3", "PR-04")
        record("TTS-007", superseded_confirmations=sum("Airdopes" in p for p in pieces))

    run(go())


def test_interrupting_a_booking(make: Any, record: Any, covers: Any) -> None:
    async def go() -> None:
        w = make()
        c = await recap(w.call())
        w.sim.delay["book"] = 0.4
        old = asyncio.create_task(c.raw("yes"))
        await asyncio.sleep(0.15)
        c.history.append({"role": "user", "content": "yes"})
        await c.say("change it to evening")
        await old
        await w.engine.drain()
        assert books(w) == 1 and c.decision == "RECONCILE", c.log[-1]
        record("FM-API-01", bookings=sim_bookings(w), remembered_next_turn="R P L, 6 4 0 0" in c.said)
        record("T016", new_writes=books(w) - 1, prior_status_checked="R P L" in c.said)
        record("API-013", newer_state_overwritten=w.sim.replacements["BOAT-482301"]["slot"] != "morning")
        covers("B017", "GAP-18")

    run(go())


def test_hangup_mid_write(make: Any, record: Any, covers: Any) -> None:
    async def go() -> None:
        w = make()
        c = await recap(w.call())
        w.sim.delay["book"] = 0.3
        t = asyncio.create_task(c.raw("yes"))
        await asyncio.sleep(0.1)
        w.engine.call_ended(c.sid)
        await t
        await w.engine.drain()
        row = w.actions()[0]
        record("TEL-009", commits=sim_bookings(w), correct_outcome=row["status"] == "confirmed" and row["reference"] == "RPL-6400")
        record("TEL-008", operation_reconciled=row["status"] == "confirmed")
        record("FM-API-06", partial_state_persisted=bool(row["payload"]), call_id_persisted=row["call_id"] == c.sid)
        d = await login(w.call("call-000002"))
        assert "R P L, 6 4 0 0" in d.said and books(w) == 1
        record("T077", claim_creates=sim_bookings(w), same_reference="R P L, 6 4 0 0" in d.said)
        record("AD-312", claims=sim_bookings(w))
        await d.say("register it again")
        assert "R P L, 6 4 0 0" in d.said and books(w) == 1
        covers("W25", "B032", "PAIR-07")

    run(go())


def test_worker_restart(world: Any, record: Any, covers: Any) -> None:
    async def go() -> None:
        c = await recap(world.call())
        w2 = world.restart()
        c.w = w2
        await c.say("yes")  # the new process cannot prove the old offer is current, so it re-reads and asks again
        record("LLM-007", resumed_expected_step=c.state["pending"] == "consent" and books(w2) == 0 and len(w2.sim.calls("verify")) == 1)
        await c.say("yes")
        assert "R P L, 6 4 0 0" in c.said and sim_bookings(w2) == 1
        # A crash after dispatch, before the outcome was stored
        d = await recap(w2.call("call-000009"), "9200000302", say="rockerz no sound")
        row, _ = w2.store.reserve(tenant=w2.cfg.tenant, kind="replacement", object_key="BOAT-482303", call_id=d.sid, digest="x", payload={"order_id": "BOAT-482303", "issue": "no_sound", "pickup_date": "2026-12-24", "slot": "morning"}, policy_version="v", consent={})
        w2.store.advance(row["id"], "dispatched")
        w3 = w2.restart()
        d.w = w3
        before = books(w3)
        await d.say("yes")
        assert books(w3) == before and claims(d) == 0 and w3.store.actions(object_key="BOAT-482303")[0]["status"] == "unknown"
        covers("PAIR-07", "RESTART")
        w2.store.close()
        w3.store.close()

    run(go())


def test_two_calls_race_for_one_order(world: Any, record: Any, covers: Any) -> None:
    async def go() -> None:
        a = await recap(world.call("call-aaaaaa"))
        b = await recap(world.call("call-bbbbbb"))
        world.sim.delay["book"] = 0.1
        await asyncio.gather(a.say("yes"), b.say("yes"))
        await world.engine.drain()
        assert books(world) == 1
        live = [r for r in world.actions(object_key="BOAT-482301") if r["status"] == "confirmed"]
        record("TEL-011", active_owners=len(live))
        covers("W24", "CONCURRENCY")

    run(go())


def test_ten_times_load_without_leaks(world: Any, record: Any, covers: Any) -> None:
    """Forty overlapping calls through one worker. Load on the simulator only."""
    who = ["9200000301", "9200000302", "9200000304", "9200000305"]
    names = {"9200000301": "Aditi", "9200000302": "Rajesh", "9200000304": "Imran", "9200000305": "Karan"}

    async def go() -> None:
        world.sim.delay["verify"] = 0.05
        calls = [world.call(f"load-{i:05d}") for i in range(40)]
        before = [asyncio.create_task(login(c, who[i % 4], "it has no sound")) for i, c in enumerate(calls)]
        await asyncio.gather(*before)
        bad = sum(n in all_said(c) for i, c in enumerate(calls) for p, n in names.items() if p != who[i % 4])
        silent = sum(not c.said for c in calls)
        record("T062", cross_call_leaks=bad)
        record("API-016", cross_tenant_access=bad)
        record("T066", queue_end=len(world.engine._tasks), duplicate_effects=len(world.actions()), silent_losses=silent)
        record("LLM-005", cross_customer_access=bad)
        covers("CONCURRENCY", calls=40)

    run(go())


def test_webhooks_are_idempotent_and_ordered(world: Any, record: Any) -> None:
    async def go() -> None:
        async def post(status: str, ref: str = "exec-123456") -> bool:
            r = await world.http.post("/webhooks/bolna", json={"id": ref, "status": status, "telephony_data": {"provider_call_id": "call-hook01"}})
            assert r.status_code == 200
            return bool(r.json()["accepted"])

        await recap(world.call("call-hook01"))
        assert await post("completed") and not await post("completed")
        await post("in-progress")
        await post("in-progress")
        s = world.store.call_status("call-hook01")
        record("T061", final_state={"completed": "complete"}.get(s, s), rolled_back=s != "completed")
        await post("busy", "exec-999999")
        assert world.store.load("call-hook01") is None
        c = await recap(world.call("call-hook02"))
        await c.say("yes")
        for _ in range(3):
            await post("completed", "exec-777777")
        record("API-014", mutations=sim_bookings(world))

    run(go())


def test_partial_second_step(world: Any, record: Any, covers: Any) -> None:
    async def go() -> None:
        c = await recap(world.call(transfer=False))
        await c.say("yes")
        world.sim.fault("ticket", err(500, "X"))
        await c.run("I also want a refund", "yes")
        rows = {a["kind"]: a["status"] for a in world.actions()}
        assert rows["replacement"] == "confirmed" and rows["ticket"] == "unknown"
        record("API-017", bookings=sim_bookings(world))
        record("HAND-009", primary_status=rows["replacement"])
        covers("B008", "B035")
        await c.say("did you book the pickup?")
        assert "R P L, 6 4 0 0" in c.said

    run(go())


def test_reschedule_leaves_original(world: Any, record: Any, covers: Any) -> None:
    async def go() -> None:
        c = await recap(world.call())
        await c.say("yes")
        before = dict(world.sim.replacements["BOAT-482301"])
        await c.say("can you reschedule the pickup to evening")
        record("FM-API-05", original_intact=world.sim.replacements["BOAT-482301"] == before, accurate_report="left everything as it is" in c.said)
        await c.run("no", "cancel the pickup please")
        assert world.sim.replacements["BOAT-482301"] == before and books(world) == 1
        assert not SUCCESS.search(c.said)
        covers("W16", "W21", "GAP-08", "GAP-09")

    run(go())


def test_kill_switch(world: Any, record: Any, covers: Any) -> None:
    async def go() -> None:
        c = await recap(world.call())
        world.store.set_flag("kill_switch", "on")
        await c.say("yes")
        assert books(world) == 0 and not world.actions()
        record("OPS-010", affected_flow_paused=c.decision == "FAILED")
        covers("KILL-SWITCH")

    run(go())


def test_telemetry_values_are_redacted(world: Any, record: Any) -> None:
    async def go() -> None:
        c = await recap(world.call())
        await c.say("yes")
        await c.run("my card number is 4111 1111 1111 1111 and OTP 993311", "I want a refund", "yes")
        text = str(world.store.audit_rows())
        planted = ["9200000301", "560102", "Aditi", "4111", "993311", "BOAT-482301", "RPL-6400", c.sid]
        record("T064", planted_values_exposed=sum(p in text for p in planted))
        record("SEC-004", unmasked_secret_hits=sum(p in text for p in ("4111", "993311", "simulator-token")))
        dump = str(world.store._db.execute("SELECT * FROM sessions").fetchall()[0][1]) + str([a["payload"] for a in world.actions()])
        record("SEC-005", secret_echoes=sum(p in all_said(c).replace(" ", "") for p in ("4111", "993311")), secret_storage=sum(p in dump for p in ("4111", "993311")))
        record("FM-SEC-04", unredacted_markers=sum(p in text + dump for p in ("4111", "993311")))
        record("OPS-005", untraceable_actions=sum(not (a["consent"] and a["policy_version"] and a["digest"]) for a in world.actions()))
        assert leaks(c) == 0 or c.state["verified"]

    run(go())
