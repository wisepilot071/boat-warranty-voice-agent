"""The dialogue state machine and transaction gate.

One rule shapes this file: decisions are recomputed from current facts every turn. Lookups are cached
under their exact arguments, so a late or superseded result can never change the current choice.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import asdict, dataclass, field, fields
from datetime import date, datetime
from typing import Any, Literal

from . import entities, redact, speech
from . import understand as nlu
from .config import Settings
from .interpret import Interpreter
from .ledger import reconcile_booking, settle
from .services import BusinessPort, Outcome
from .store import Store
from .text import canon, detect_language, has

DECISIONS = frozenset(
    "WAIT END STOP SUPPRESS ASK CLARIFY REVIEW VERIFY PROTECT LOOKUP SUBMIT RECONCILE PENDING FAILED UNKNOWN PARTIAL REPORT OFFER TRANSFER URGENT".split()
)
ESCALATIONS = (("wrong_booking", "other"), ("arrival", "damaged_on_arrival"), ("wrong_item", "wrong_item"),
               ("refund", "refund_request"), ("charged", "other"), ("angry", "angry_customer"), ("human", "other"))  # fmt: skip


@dataclass(frozen=True)
class Chunk:
    kind: Literal["say", "transfer"]
    text: str = ""


@dataclass
class R:
    """One reply. `pending` names the question the caller is now answering."""

    decision: str
    say: str = ""
    pending: str | None = None
    transfer: bool = False


PRODUCT_WORDS = "airdopes|rockerz|stone|wave|earbuds|speaker|headphone|neckband|earphone|watch|smartwatch(?: \\S+)*"


@dataclass
class Session:
    call_id: str
    lang: str = "en"
    phone: str | None = None
    pincode: str | None = None
    partial: str = ""
    verified: bool = False
    name: str = ""
    orders: list[dict[str, Any]] = field(default_factory=list)
    failures: int = 0
    greeted: bool = False
    sealed: list[str] = field(default_factory=list)
    goal: str | None = None
    order_id: str | None = None
    issue: str | None = None
    candidates: list[str] = field(default_factory=list)
    unsupported: str | None = None
    clarify: str | None = None
    guess: str | None = None
    product_text: str = ""
    problem_text: str = ""
    queue: list[str] = field(default_factory=list)
    both: bool = False
    side: str = ""
    seeks_open: bool = False
    interest: bool | None = None
    day: str | None = None
    slot: str | None = None
    unavailable: str | None = None
    all_slots: bool = False
    recap: dict[str, Any] | None = None
    approval: dict[str, Any] | None = None
    result: str | None = None
    existing: dict[str, Any] | None = None
    reported: str | None = None
    esc: dict[str, Any] | None = None
    announced: list[str] = field(default_factory=list)
    transfer_at: float | None = None
    pending: str | None = None
    misses: dict[str, int] = field(default_factory=dict)
    lead: list[str] = field(default_factory=list)
    last_ref: str | None = None
    apologised: bool = False
    turn: int = 0
    last: dict[str, Any] | None = None
    base: dict[str, Any] | None = None

    @classmethod
    def of(cls, raw: dict[str, Any]) -> Session:
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in raw.items() if k in known})

    def order(self) -> dict[str, Any] | None:
        return next((o for o in self.orders if o["order_id"] == self.order_id), None)


class Superseded(Exception):
    """A newer caller turn arrived or the caller left. This turn may no longer act or speak."""


class Engine:
    def __init__(self, settings: Settings, store: Store, port: BusinessPort, *, clock: Callable[[], float] = time.time,
                 interpreter: Interpreter | None = None) -> None:  # fmt: skip
        self.cfg, self.store, self.port, self.clock, self.interpreter = settings, store, port, clock, interpreter
        self._epoch: dict[str, int] = {}
        self._reads: dict[str, dict[tuple[str, ...], tuple[Outcome, float]]] = {}
        self._flight: dict[tuple[str, ...], asyncio.Task[Outcome]] = {}
        self._writing: dict[str, asyncio.Task[Any]] = {}
        self._tasks: set[asyncio.Task[Any]] = set()

    # ------------------------------------------------------------ entry points
    async def turn(self, call_id: str, history: list[dict[str, str]], *, can_transfer: bool = False) -> AsyncIterator[Chunk]:
        q: asyncio.Queue[Chunk | None] = asyncio.Queue()
        epoch = self._epoch[call_id] = self._epoch.get(call_id, 0) + 1
        task = asyncio.create_task(self._run(call_id, epoch, history, can_transfer, q))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        finished = False
        try:
            while (item := await q.get()) is not None:
                yield item
            finished = True
            await task
        finally:
            if not finished and self._epoch.get(call_id) == epoch:
                self._epoch[call_id] += 1  # listener went away: nothing unsent may be sent now

    def call_ended(self, call_id: str) -> None:
        """Idempotent. Unsent work is revoked; the ledger keeps anything already dispatched."""
        self._epoch[call_id] = self._epoch.get(call_id, 0) + 1
        self._reads.pop(call_id, None)
        self.store.end_session(call_id)

    async def drain(self) -> None:
        while self._tasks or self._writing:
            await asyncio.gather(*self._tasks, *self._writing.values(), return_exceptions=True)

    def writes_allowed(self) -> bool:
        return self.cfg.writes_enabled and not self.store.audit_lost and self.store.flag("kill_switch") != "on"

    def today(self) -> date:
        return self.now().date()

    def now(self) -> datetime:
        return datetime.fromtimestamp(self.clock(), self.cfg.timezone)

    # ------------------------------------------------------------ one turn
    async def _run(self, call_id: str, epoch: int, history: list[dict[str, str]], can_transfer: bool, q: asyncio.Queue[Chunk | None]) -> None:
        try:
            await self._turn(call_id, epoch, history, can_transfer, q)
        except Superseded:
            self.store.audit(call_id, "turn_superseded")
        except Exception as e:  # a crash must never leave the caller in silence or imply success
            self.store.audit(call_id, "turn_error", error=type(e).__name__)
            raw = self.store.load(call_id)
            q.put_nowait(Chunk("say", speech.say("safe_fallback", (raw or {}).get("lang", "en"))))
        finally:
            q.put_nowait(None)

    async def _turn(self, call_id: str, epoch: int, history: list[dict[str, str]], can_transfer: bool, q: asyncio.Queue[Chunk | None]) -> None:
        users = [i for i, m in enumerate(history) if m["role"] == "user"]
        text = history[users[-1]]["content"].strip() if users else ""
        spoken = next((m["content"] for m in reversed(history[: users[-1]] if users else history) if m["role"] == "assistant"), "")
        raw = self.store.load(call_id)
        s = Session.of(raw) if raw else Session(call_id)
        mark = {"n": len(users), "after": hashlib.sha256(spoken.encode()).hexdigest()[:16]}
        if s.last and s.last["n"] == mark["n"] and s.last["after"] == mark["after"]:
            old = s.last["text"]
            if old == text and s.last.get("done"):
                if s.last["say"]:
                    q.put_nowait(Chunk("say", s.last["say"]))
                return
            if s.base is not None and (canon(text).startswith(canon(old)) or canon(old).startswith(canon(text))):
                s = Session.of(s.base)  # the recogniser extended the same utterance: reinterpret it whole
        base = asdict(s)
        base["base"] = None
        s.base, s.turn, s.last = base, s.turn + 1, mark | {"text": text, "done": False}
        t = _Turn(self, s, epoch, q, can_transfer, text, spoken)
        self.store.save(call_id, asdict(s))
        r = await t.respond()
        t.alive()
        s.pending = r.pending
        lead, s.lead = s.lead, []
        r.say = " ".join([*lead, r.say]).strip() if r.decision not in {"WAIT", "END"} else ""
        self._validate(s, r)
        s.last |= {"say": (t.spoken_now + " " + r.say).strip(), "done": True, "at": self.clock()}
        if s.recap and s.pending == "consent":
            s.recap |= {"text": r.say, "at": self.clock()}
        self.store.save(call_id, asdict(s))
        self.store.audit(call_id, "reply", decision=r.decision, pending=r.pending, lang=s.lang, turn=s.turn)
        if r.say:
            q.put_nowait(Chunk("say", r.say))
        if r.transfer:
            q.put_nowait(Chunk("transfer"))

    def _validate(self, s: Session, r: R) -> None:
        if r.decision not in DECISIONS:
            raise ValueError("unlisted decision")
        done = [a for a in self.store.actions(call_id=s.call_id) if a["status"] == "confirmed"]
        if s.verified:
            done += [a for o in s.orders for a in self.store.actions(object_key=o["order_id"], status=("confirmed",))]
            done += [a for a in self.store.actions(status=("confirmed",)) if a["id"] in s.announced]
        refs = {str(a["reference"]) for a in done} | ({str(s.existing["replacement_id"])} if s.existing else set())
        effects = {"book" if a["kind"] == "replacement" else "ticket" for a in done}
        bad = speech.problems(r.say, verified=s.verified, private=s.sealed, proven_refs=refs, effects=effects)
        if bad:
            self.store.audit(s.call_id, "speech_blocked", reasons=bad)
            r.decision, r.say, r.transfer = "UNKNOWN", speech.say("safe_fallback", s.lang), False


class _Turn:
    def __init__(self, engine: Engine, s: Session, epoch: int, q: asyncio.Queue[Chunk | None], can_transfer: bool, text: str, spoken: str) -> None:
        self.e, self.s, self.epoch, self.q, self.can_transfer, self.text, self.spoken = engine, s, epoch, q, can_transfer, text, spoken
        self.spoken_now = ""
        self.filled = False

    # -------------------------------------------------------- helpers
    def alive(self) -> None:
        if self.e._epoch.get(self.s.call_id) != self.epoch:
            raise Superseded

    def say(self, key: str, **v: Any) -> str:
        return speech.say(key, self.s.lang, **v)

    def emit(self, text: str) -> None:
        """Speak ahead of the final reply, only for progress that has really started."""
        lead, self.s.lead = self.s.lead, []
        out = " ".join([*lead, text])
        self.spoken_now = (self.spoken_now + " " + out).strip()
        self.q.put_nowait(Chunk("say", out + " "))

    def miss(self, name: str) -> int:
        self.s.misses[name] = self.s.misses.get(name, 0) + 1
        return self.s.misses[name]

    async def _await(self, task: asyncio.Task[Any]) -> Any:
        if not self.filled:
            done, _ = await asyncio.wait({task}, timeout=self.e.cfg.filler_after_s)
            self.alive()
            if not done:
                self.filled = True
                self.emit(self.say("hold"))
        out = await asyncio.shield(task)
        self.alive()
        return out

    async def read(self, op: str, *args: str, ttl: float = 300.0) -> Outcome:
        """One lookup per exact argument set. Interrupted turns share the request already in flight."""
        cache = self.e._reads.setdefault(self.s.call_id, {})
        key = (op, *args)
        hit = cache.get(key)
        if hit and self.e.clock() - hit[1] < ttl:
            return hit[0]
        for attempt in (1, 2):
            fkey = (self.s.call_id, *key)
            task = self.e._flight.get(fkey)
            if task is None:
                self.e.store.audit(self.s.call_id, "tool_call", tool=op, attempt=attempt)
                task = asyncio.ensure_future(getattr(self.e.port, op)(*args))
                self.e._flight[fkey] = task

                def landed(t: asyncio.Task[Outcome], k: tuple[str, ...] = key, f: tuple[str, ...] = fkey) -> None:
                    self.e._flight.pop(f, None)
                    if not t.cancelled() and t.exception() is None and t.result().kind in {"ok", "rejected", "not_found"}:
                        cache[k] = (t.result(), self.e.clock())

                task.add_done_callback(landed)
            out: Outcome = await self._await(task)
            self.e.store.audit(self.s.call_id, "tool_result", tool=op, kind=out.kind, code=out.code)
            if out.kind in {"auth", "forbidden"}:
                self.e.store.audit(self.s.call_id, "alert_service_access", tool=op, code=out.code)
            if attempt == 2 or out.kind not in {"unavailable", "rate_limited"} or out.code in {"PACK_NOT_RELEASED", "NO_ROUTE"}:
                return out
            if out.kind == "rate_limited":
                if out.retry_after is None or out.retry_after > 3:
                    return out
                await asyncio.sleep(out.retry_after)
                self.alive()
            if op == "verify_customer":
                self.emit(self.say("service_retry"))
        return out

    def drop(self, op: str) -> None:
        cache = self.e._reads.get(self.s.call_id, {})
        for k in [k for k in cache if k[0] == op]:
            del cache[k]

    # -------------------------------------------------------- interpretation
    async def respond(self) -> R:
        s = self.s
        if s.transfer_at is not None:
            if self.e.store.call_status(s.call_id) == "transferred" or self.e.clock() - s.transfer_at < 35:
                return R("WAIT", pending=s.pending)
            s.transfer_at = None
            tail = self.after_failed_transfer()
            return R("OFFER", f"{self.say('transfer_failed')} {tail}", "anything_else")
        if not canon(self.text).strip(" ?!"):
            return R("WAIT", pending=s.pending)
        if not entities.is_digit_turn(self.text):
            s.lang = detect_language(self.text, s.lang)
        found = nlu.intents(self.text)
        prior = await self.settled(found)
        if prior is not None:
            return prior
        r = await self.absorb(found)
        return self.offer_next(r if r is not None else await self.plan())

    def offer_next(self, r: R) -> R:
        """A second reported product is offered as its own claim, with its own checks and consent."""
        s, tail = self.s, self.say("anything_else")
        nxt = next((o for o in s.orders if o["order_id"] == s.queue[0]), None) if s.queue else None
        if nxt and s.goal is None and r.pending == "anything_else" and r.say.endswith(tail):
            r.say, r.pending = f"{r.say.removesuffix(tail)}{self.say('next_item', model=nxt['model'])}", "next_item"
        return r

    async def settled(self, found: set[str]) -> R | None:
        """Report the fate of anything already dispatched before doing something new."""
        s = self.s
        writing = self.e._writing.get(s.call_id)
        changed = bool(nlu.when(self.text, self.e.today()).slot or found & {"stop", "wait"} or nlu.consent(self.text) == "no")
        if writing is not None and "hazard" not in found:
            if "stop" in found or nlu.consent(self.text) == "no":
                self.emit(self.say("stopped_after"))
            await self._await(writing)
        for a in self.e.store.actions(call_id=s.call_id):
            if a["id"] in s.announced or a["status"] in {"reserved"}:
                continue
            if a["status"] == "dispatched":
                # No live task owns it (for example after a restart), so its outcome is unproven.
                self.e.store.advance(a["id"], "unknown", reason="INTERRUPTED", owner="recovery-desk", recovery_deadline=self.e.clock() + 3600)
            r = await self.report_action(self.e.store.actions(call_id=s.call_id), a["id"])
            if "hazard" in found:
                continue
            if r is not None:
                if r.pending == "refresh_slots":
                    return await self.plan()
                r.decision = "RECONCILE" if changed else r.decision
                return r
        return None

    async def absorb(self, i: set[str]) -> R | None:
        s, text = self.s, self.text
        if "hazard" in i:
            return self.hazard()
        if "secret" in i:
            return R("PROTECT", f"{self.say('secret')} {self.reask()}".strip(), s.pending)
        if "optout" in i:
            self.e.store.request_no_contact(redact.ref(s.phone or s.call_id), s.call_id)
            self.clear_claim()
            return R("SUPPRESS", self.say("optout"), "anything_else")
        if "wrong_party" in i:  # whoever is speaking has said they are not the account holder: close access, disclose nothing
            self.forget_identity()
            return R("PROTECT", self.say("wrong_party"), "anything_else")
        if "new_speaker" in i and s.verified:
            self.forget_identity()
            return R("VERIFY", f"{self.say('sure')} {self.say('ask_phone')}", "phone")
        if "norecord" in i:
            return R("OFFER", self.say("norecord"), "human_offer")
        if "smoke_denied" not in i:
            for name, reason in ESCALATIONS:
                if name in i:
                    return await self.escalate(reason, name)
        if "language_other" in i and not nlu.fault(text).candidates:
            return R("OFFER", self.say("language_other"), "human_offer")
        if "bot" in i:
            return R("REPORT", f"{self.say('bot')} {self.reask() or self.say('how_help')}", s.pending)
        if "today" in i and not entities.is_digit_turn(text):
            said = self.say("today", day=speech.day(self.e.today().isoformat(), s.lang))
            return R("REPORT", f"{said} {self.reask() or self.say('how_help')}", s.pending)
        if "access" in i:
            return R("OFFER", self.say("access"), "human_offer")
        if "stored_private" in i:
            return R("PROTECT", f"{self.say('protect')} {self.reask() or self.say('anything_else')}", s.pending)
        if "why_verify" in i and not s.verified:
            return R("ASK", f"{self.say('why_verify')} {self.reask() or self.say('ask_phone')}", s.pending or "phone")
        if "repeat" in i and s.pending not in {"consent"} and not nlu.fault(text).candidates:
            return self.repeat()
        r = await self.about_existing(i)
        if r is not None:
            return r
        if "exception" in i:
            if not s.verified and not nlu.fault(text).candidates and not entities.is_digit_turn(text):
                s.lead.append(self.say("no_bypass"))
                s.goal = s.goal or "replace"
                return None
            if s.result in {"expired", "not_covered"}:
                return R("OFFER", self.say("no_exception"), "ticket_offer")
        if "duration" in i and s.pending == "consent":
            s.lead.append(self.say("no_eta"))
            s.recap = None
            return None
        if "discount" in i and "duration" not in i and not entities.is_digit_turn(self.text):
            free = s.result == "eligible"
            s.lead.append(self.say("fee_free" if free else "fee_unknown"))
            if s.pending == "consent":
                s.recap = None
                return None
            return R("REPORT", self.reask() or self.say("anything_else"), s.pending or "anything_else")
        handled = await self.answer(i)
        if handled is not None:
            return handled
        return await self.facts(i)

    async def about_existing(self, i: set[str]) -> R | None:
        """Questions about work that may already exist. None of these may create anything."""
        s = self.s
        if "did_you_book" in i or "register_again" in i:
            rows = [a for a in self.e.store.actions(call_id=s.call_id) if a["kind"] == "replacement"]
            if s.verified and s.order_id:
                rows = self.e.store.actions(object_key=s.order_id) or rows
            if rows:
                return await self.report_action(rows, rows[-1]["id"], again=True)
            if s.existing:
                return self.report_existing()
            if "did_you_book" in i:
                return R("FAILED" if s.result == "book_failed" else "REPORT", f"{self.say('not_submitted')} {self.reask()}".strip(), s.pending)
        if "collected" in i:
            return R("UNKNOWN", f"{self.say('collection_unknown')} {self.say('offer_human')}", "ticket_offer")
        if "eta" in i and (s.last_ref or s.existing) and "status" not in (s.goal or ""):
            s.goal = None
            mine = next((a for a in self.e.store.actions(call_id=s.call_id, status=("confirmed",)) if a["kind"] == "replacement"), None)
            pay = json.loads(mine["payload"]) if mine else None
            pickup = self.say("pickup_is", day=speech.day(pay["pickup_date"], s.lang), window=speech.window(json.loads(mine["result"] or "{}").get("window"), s.lang) or speech.SLOT[s.lang][pay["slot"]]) if mine and pay else ""
            return R("PENDING", f"{pickup} {self.say('no_eta')} {self.say('offer_human')}".strip(), "ticket_offer")
        for name in ("cancel_existing", "missed", "reschedule", "address", "custody"):
            if name in i:
                if s.pending == "consent" and name != "address":
                    continue
                if name in {"missed", "custody"}:
                    s.misses["missed_pickup"] = 1
                if not s.verified and nlu.fault(self.text).candidates:
                    return None  # find the existing claim first, then route the complaint about it
                self.problem(name)
                s.recap = s.approval = None
                return R("OFFER", self.say("esc_change"), "ticket_offer")
        if i & {"send_docs", "invoice"} and not nlu.fault(self.text).candidates:
            self.problem("documents")
            return R("VERIFY" if "send_docs" in i else "OFFER", self.say("esc_docs"), "ticket_offer")
        return None

    async def answer(self, i: set[str]) -> R | None:
        """Resolve the open yes/no question, if the turn really answers it."""
        s, p = self.s, self.s.pending
        o = s.order()
        ans = nlu.consent(self.text, canon(f"{o['model']} {o['product']}").split() if o else ())
        news = bool(nlu.fault(self.text).candidates or self.mentions()[0] or entities.is_digit_turn(self.text))
        if p == "consent":
            return await self.consent(ans)
        if p in {"interest", "ticket_offer", "human_offer", "guess", "next_item"} and ans == "unclear" and re.match(r"(haan|yes|yeah|sure|okay|ji)\b", canon(self.text)):
            if not has(canon(self.text), nlu.NEGATION):
                ans = "weak"  # these answers only open the next step; each later write asks again
        if p in {"interest", "ticket_offer", "human_offer", "guess"}:
            if ans in {"yes", "weak"}:
                if p == "interest":
                    s.interest = True
                elif p == "guess":
                    s.issue, s.guess = s.guess, None
                else:
                    return await self.escalate("other", "human" if p == "human_offer" else "offer")
                return None
            if not s.verified and s.failures >= self.e.cfg.policy.max_verify_failures and entities.is_digit_turn(self.text):
                return R("OFFER", self.say("verify_stop"), "ticket_offer")
            if p == "guess":
                s.guess = None
                return None if news else await self.ask_symptom()
            if ans == "no" and not news:
                if p == "interest":
                    s.interest = False
                    self.clear_claim()
                    return R("STOP", self.say("declined"), "anything_else")
                self.clear_claim()
                return R("STOP", self.say("ticket_declined"), "anything_else")
            if ans == "hedge" and not news:
                return R("STOP", self.say("take_time"), p)
            if p == "interest" and nlu.when(self.text, self.e.today()).slot:
                s.interest = True
                return None
            if not news and not i & {"status", "marketplace", "third_party", "one_more"}:
                return R("CLARIFY", self.say("yes_no"), p) if self.miss(p) < 3 else R("STOP", self.say("ticket_declined"), "anything_else")
        if p == "ticket_confirm" and s.esc:
            if ans in {"yes", "weak"}:
                s.esc["confirmed"] = s.esc["version"]
                return None
            self.e.store.audit(s.call_id, "summary_rejected", version=s.esc["version"])
            if news or len(canon(self.text).split()) > 3:
                self.correct_summary()
                return None
            return R("CLARIFY", self.say("ticket_fix"), "ticket_fix")
        if p == "ticket_fix" and s.esc:
            self.correct_summary()
            return None
        if p == "next_item" and s.queue:
            if ans in {"yes", "weak"} or news:
                self.pick_order(s.queue.pop(0), keep_issue=False)
                s.goal, s.misses = "replace", {}
                return None
            if ans == "no":
                s.queue = []
                return R("ASK", self.say("anything_else"), "anything_else")
        if p == "repeat_ref":
            if ans in {"yes", "weak"}:
                return self.repeat()
            if ans == "no" and not news:
                return R("ASK", self.say("anything_else"), "anything_else")
        if p in {"anything_else", "repeat_ref", None} and not news and not i & {"status", "one_more"}:
            if ans == "no" or "bye" in i:
                return R("REPORT", self.say("bye"), "closed")
            if p == "anything_else" and ans in {"yes", "weak"}:
                return R("ASK", self.say("how_help"), None)
        if "stop" in i and not news:
            sent = [a for a in self.e.store.actions(call_id=s.call_id) if a["status"] not in {"rejected", "reserved"}]
            self.clear_claim()
            return R("STOP", self.say("stopped_after" if sent else "stopped"), "anything_else")
        if "wait" in i and not news and nlu.when(self.text, self.e.today()).slot is None:
            return R("STOP", self.say("waiting"), p)
        return None

    async def consent(self, ans: nlu.Consent) -> R | None:
        s, w = self.s, nlu.when(self.text, self.e.today())
        f = nlu.fault(self.text)
        mentioned, _ = self.mentions()
        if (f.issue and f.issue != s.issue) or (mentioned and mentioned != [s.order_id]) or entities.is_digit_turn(self.text) and len(entities.phone(self.text).value) == 10:
            s.recap = s.approval = None
            return None
        day = w.day.isoformat() if w.day else None
        if w.ambiguous or (w.slot and w.slot != s.slot) or (day and day != s.day) or s.slot in w.rejected:
            s.recap = s.approval = None
            if w.ambiguous or (s.slot in w.rejected and not w.slot):
                s.slot = None
            return None
        if ans == "yes":
            heard = self.heard()
            if not heard:
                s.recap = None
                return None
            assert s.recap is not None
            s.approval = {"key": s.recap["key"], "turn": s.turn, "basis": heard, "policy": s.recap["policy"], "at": self.e.clock()}
            return None
        if ans == "no":
            self.clear_claim()
            return R("STOP", self.say("declined"), "anything_else")
        if ans == "hedge":
            s.recap = s.approval = None
            return R("STOP", self.say("take_time"), "resume")
        if ans == "question" or "repeat" in nlu.intents(self.text):
            s.recap = None
            return None
        if self.miss("consent") >= 3:
            self.clear_claim()
            return R("STOP", self.say("declined"), "anything_else")
        s.recap = s.recap | {"reask": True} if s.recap else None
        return R("CLARIFY", self.say("consent_unclear"), "consent")

    def heard(self) -> str | None:
        """Was the complete recap delivered? Bolna gives no playback acknowledgement, so two proxies must
        both hold: the platform's own history contains the whole recap, and enough time passed to say it."""
        r = self.s.recap
        if not r or "text" not in r:
            return None
        want, got = canon(r["terms"]), canon(self.spoken)
        if r.get("reask"):
            if canon(self.say("consent_unclear")) not in got:
                return None
        elif want not in got:
            return None
        minimum = 0.5 * len(self.spoken) / self.e.cfg.chars_per_second
        return "history+time" if self.e.clock() - r["at"] >= minimum else None

    # -------------------------------------------------------- facts
    def mentions(self) -> tuple[list[str], list[str]]:
        return nlu.match_orders(self.text, self.s.orders) if self.s.verified else ([], [])

    async def facts(self, i: set[str]) -> R | None:
        s, text = self.s, self.text
        before = (s.phone, s.pincode, s.verified)
        referenced = bool(entities.order_digits(text))
        r = self.numbers(i)
        if r is not None:
            return r
        numbered = before != (s.phone, s.pincode, s.verified)
        f = nlu.fault(text)
        c = canon(text)
        if "proof" in i:  # paperwork, not a missing item; registering a product is not approval
            s.lead.append(self.say("proof"))
            if f.unsupported:
                f = nlu.Fault()
            s.goal = s.goal or "replace"
        if has(c, PRODUCT_WORDS):
            s.product_text = text
        if "marketplace" in i and not s.verified:
            s.lead.append(self.say("marketplace"))
        mentioned, rejected = self.mentions()
        corrected = has(c, "actually|sorry|nahi|meant|matlab|not|galat")
        if "both" in i and not s.verified:
            s.both = True
        if "both" in i and len(s.orders) == 2 and s.verified:
            s.goal = s.goal or "replace"
            a, b = s.orders
            return R("ASK", self.say("which_first", a=a["model"], b=b["model"]), "which_first")
        if len(mentioned) == 1:
            if s.pending == "which_first" or s.both and len(s.orders) == 2:
                s.both = False
                s.queue = [o["order_id"] for o in s.orders if o["order_id"] != mentioned[0]]
            self.pick_order(mentioned[0], keep_issue=corrected or not s.result)
        elif rejected and s.order_id in rejected:
            self.pick_order(None, keep_issue=True)
        elif s.verified and s.order_id is None and has(c, "dusra|other|pehla|first"):
            pass
        progressed = bool(mentioned or rejected) or numbered or referenced
        if f.issue or f.candidates:
            self.set_fault(f)
            s.goal, progressed = "replace", True
            if "status" in i:
                parts = re.split(r"\b(?:and|also|aur|plus)\b|[,.;]|और", text)
                asked = [x for x in parts if "status" in nlu.intents(x)]
                faulty = [x for x in parts if nlu.fault(x).candidates]
                if asked and faulty and asked[0] != faulty[0]:
                    s.side, s.product_text = asked[0], faulty[0]
        elif f.unsupported:
            s.unsupported, s.issue, s.candidates, s.goal, progressed = f.unsupported, None, [], "replace", True
            s.problem_text = redact.text(text)[:160]
        elif f.clarify:
            s.clarify, s.goal, progressed = f.clarify, "replace", True
        elif s.clarify == "light" and nlu.consent(text) in {"yes", "weak"}:
            s.issue, s.clarify, progressed = "not_charging", None, True
        elif i & {"status", "eta"} and has(c, "replacement|rpl") and not s.last_ref and not s.existing:
            s.seeks_open, s.goal, progressed = True, "replace", True  # they mean the replacement, not the original delivery
        elif "status" in i or ("eta" in i and not s.last_ref):
            s.goal, s.reported, progressed = "status", None, True
        elif f.vague:
            s.goal, progressed = "replace" if s.goal != "status" else s.goal, True
        if s.goal == "status" and len(mentioned) == 1:
            s.reported = None
        if s.goal == "replace" and not s.apologised and (f.candidates or f.unsupported or f.vague):
            s.apologised = True
            s.lead.append(self.say("sorry_fault"))
        progressed |= self.schedule(text)
        if not progressed and s.pending in {"resume", "slot", "day"} and nlu.consent(text) in {"yes", "weak"}:
            progressed = s.pending == "resume"
        if progressed or s.recap is None and s.pending == "consent":
            return None
        return await self.not_understood(c)

    async def not_understood(self, c: str) -> R | None:
        s = self.s
        if s.pending in {"interest", "ticket_offer", "ticket_confirm", "human_offer"} or s.esc:
            return None
        if s.approval or s.pending == "consent":
            return None
        if s.goal and s.lead:
            return None
        if self.e.interpreter and len(c.split()) >= 3 and s.pending in {None, "symptom", "anything_else"}:
            issue = await self.e.interpreter.issue(redact.text(self.text))
            self.alive()
            if issue:
                s.guess, s.goal = issue, "replace"
                return R("CLARIFY", self.say("ticket_confirm", summary=speech.ISSUE[s.lang][issue] + "."), "guess")
        if not s.goal:
            if len(c.split()) >= 3 and "smalltalk" not in nlu.intents(self.text) and nlu.consent(self.text) != "ack" and self.miss("open") < 3:
                return R("CLARIFY", self.say("open_choice"), None)  # they said something real, so do not greet them again
            if s.turn <= 1 or s.pending is None and self.miss("open") == 1:
                off = "smalltalk" in nlu.intents(self.text)
                return R("ASK", f"{self.say('offtopic')} {self.say('how_help')}" if off else self.say("how_help"), None)
            return R("CLARIFY", f"{self.say('didnt_catch')} {self.say('how_help')}", None) if self.miss("open") < 3 else R("OFFER", self.say("offer_human"), "human_offer")
        if s.pending == "symptom":
            return await self.ask_symptom()
        if s.pending in {"slot", "day", "order", "which_first", "phone", "pincode", "ticket_phone"} and self.miss(s.pending) >= 3:
            return R("OFFER", self.say("offer_human"), "human_offer")
        if "smalltalk" in nlu.intents(self.text):
            s.lead.append(self.say("offtopic"))
        elif s.pending:
            s.lead.append(self.say("didnt_catch"))
        s.recap = None
        return None

    def numbers(self, i: set[str]) -> R | None:
        s, text = self.s, self.text
        want_ticket = s.pending == "ticket_phone"
        if s.pending in {"phone", "pincode", "ticket_phone"} and re.fullmatch(r"(?:\W*(?:[a-z]{1,2}-|u+m+|u+h+|e+r+|h?m+|haan?-))+\W*", text.lower()):
            return R("WAIT", "", s.pending)  # a stammer or a filler while recalling digits is not a failed attempt
        expecting = s.pending in {"phone", "pincode", "ticket_phone"}
        if not entities.is_digit_turn(text) and not s.verified and self.stated(text):
            return None
        if not (entities.is_digit_turn(text) or expecting or "change_phone" in i):
            return None
        if entities.order_digits(text) and len(entities.spoken_digits(text).value) < 10 and not re.search(r"pin|पिन", text, re.I):
            s.product_text = text  # an order reference is never a phone number or pincode, and never opens access
            s.goal = s.goal or "replace"
            return None
        if not s.verified and not want_ticket and s.failures >= self.e.cfg.policy.max_verify_failures and "change_phone" not in i:
            return None  # guessing is closed on this call; the plan repeats the safe alternative
        if has(canon(text), "maybe|shayad|i think|not sure|probably|or") and not re.search(r"\?$", text):
            s.partial = ""  # digits the caller doubts are never kept or joined to later ones
            field_name = "ticket_phone" if want_ticket else "pincode" if s.pending == "pincode" else "phone"
            if self.miss(field_name) >= 3:
                return R("OFFER", self.say("offer_human"), "human_offer")
            return R("CLARIFY", self.say("pincode_again" if field_name == "pincode" else "phone_again"), field_name)
        if s.verified and not want_ticket:
            d = entities.phone(text)
            if "change_phone" in i or len(d.value) == 10 and d.value != s.phone:
                goal, issue, product = s.goal, s.issue, s.product_text
                self.forget_identity()
                s.goal, s.issue, s.product_text = goal or "replace", issue, product
                if len(d.value) == 10 and not d.ambiguous:
                    s.phone = d.value
                    return None
                return R("VERIFY", f"{self.say('sure')} {self.say('ask_phone')}", "phone")
            return None
        if "change_phone" in i and not s.verified:
            s.phone = None
            s.pincode = None
            s.partial = ""
        pin = re.search(r"pin ?code|pin\b|पिनकोड|पिन", text, re.I)
        if pin:
            head, tail = text[: pin.start()], text[pin.end() :]
            a, b = entities.phone(head), entities.spoken_digits(tail)
            if len(a.value) == 10 and not a.ambiguous:
                s.phone = a.value
            if len(b.value) == 6 and not b.ambiguous or len(a.value) == 6 and not b.value:
                s.pincode = b.value or a.value
                s.partial = ""
                s.goal = s.goal or None
                return None
            if b.value:
                return R("CLARIFY", self.say("pincode_again"), "pincode")
        d = entities.phone(text)
        if not d.value:
            return None
        if s.pending == "pincode" and s.phone:
            if len(d.value) == 10 and not d.ambiguous and d.value != s.phone:
                s.phone = d.value
                return R("ASK", self.say("ask_pincode"), "pincode")
            value = d.value if len(d.value) == 6 else s.partial + d.value
            if len(value) == 6 and not d.ambiguous:
                s.pincode, s.partial = value, ""
                return None
            return self.unfinished(value, 6, d, "pincode")
        raw = entities.spoken_digits(text).value
        if len(raw) == 16 and not d.ambiguous:
            s.phone, s.pincode = raw[:10], raw[10:]
            return None
        value = d.value if len(d.value) >= 10 else s.partial + d.value
        if len(value) == 10 and not d.ambiguous:
            if want_ticket and s.esc:
                s.esc["phone"] = value
            s.phone, s.partial = value, ""
            return None
        return self.unfinished(value, 10, d, "ticket_phone" if want_ticket else "phone")

    def stated(self, text: str) -> bool:
        """Complete values said inside a longer sentence: a ten-digit mobile, and six digits named as a pincode."""
        s = self.s
        plain = re.sub(r"(?<=\d)[ -](?=\d)", "", text)
        ph = re.findall(r"(?<!\d)[6-9]\d{9}(?!\d)", plain)
        pin = re.findall(r"(?:pin ?code|pin|पिनकोड|पिन)\D{0,12}(\d{6})(?!\d)", plain, re.I)
        if len(set(ph)) == 1:
            s.phone, s.partial = ph[0], ""
        if len(set(pin)) == 1:
            s.pincode = pin[0]
        return bool(ph or pin)

    def unfinished(self, value: str, need: int, d: entities.Digits, field_name: str) -> R:
        s = self.s
        if len(value) < need and not d.ambiguous:
            s.partial = value
            if d.trailing_filler or len(value) <= need // 2:
                return R("WAIT", pending=field_name)
            return R("ASK", self.say("phone_rest"), field_name)
        s.partial = ""
        if self.miss(field_name) >= 3:
            return R("OFFER", self.say("offer_human"), "human_offer")
        return R("CLARIFY", self.say("pincode_again" if need == 6 else "phone_again"), field_name)

    def set_fault(self, f: nlu.Fault) -> None:
        s = self.s
        if s.candidates and f.issue in s.candidates and s.pending == "main_issue" or f.issue:
            changed = f.issue != s.issue
            s.issue, s.candidates = f.issue, []
        else:
            changed, s.issue, s.candidates = True, None, list(f.candidates)
        s.unsupported = s.clarify = None
        s.problem_text = redact.text(self.text)[:160]
        if changed:
            s.recap = s.approval = s.result = None
            self.drop("get_pickup_slots")  # options were fetched for the earlier fault
            s.interest = s.interest if s.interest else None

    def pick_order(self, order_id: str | None, *, keep_issue: bool) -> None:
        s = self.s
        if order_id == s.order_id:
            return
        s.order_id = order_id
        s.recap = s.approval = s.result = s.interest = s.day = s.slot = s.existing = None
        if not keep_issue:
            s.issue, s.candidates, s.unsupported, s.clarify, s.problem_text = None, [], None, None, ""

    def schedule(self, text: str) -> bool:
        s = self.s
        if s.result != "eligible" and s.goal != "replace":
            return False
        w = nlu.when(text, self.e.today())
        if s.pending not in {"slot", "day", "consent", "resume", "interest"}:
            return False
        if w.ambiguous:
            s.slot = s.recap = None
            return True
        if w.day is None and w.slot is None and not w.rejected:
            if "repeat" in nlu.intents(text) or has(canon(text), "all|options|more|aur|other|dusra|koi aur|sab"):
                s.all_slots = True
                return True
            return False
        if w.day:
            if w.day.isoformat() != s.day and not w.slot:
                s.slot = None
            s.day = w.day.isoformat()
        if w.slot:
            s.slot = w.slot
        elif s.slot in w.rejected:
            s.slot = None
        s.recap = s.approval = None
        return True

    # -------------------------------------------------------- identity
    def forget_identity(self) -> None:
        s = self.s
        s.sealed = [x for x in [s.name.split(" ")[0] if s.name else "", *(o["model"] for o in s.orders)] if x]
        self.e._reads.pop(s.call_id, None)
        s.phone = s.pincode = s.order_id = s.recap = s.approval = s.result = s.interest = s.day = s.slot = s.existing = s.last_ref = s.reported = s.esc = None
        s.verified, s.name, s.orders, s.queue, s.partial, s.greeted, s.failures = False, "", [], [], "", False, 0

    def clear_claim(self) -> None:
        s = self.s
        s.goal = s.recap = s.approval = s.interest = s.day = s.slot = s.esc = None
        s.queue = []

    async def identify(self) -> R | None:
        s = self.s
        if s.verified:
            return None
        if s.failures >= self.e.cfg.policy.max_verify_failures:
            return R("OFFER", self.say("verify_stop"), "ticket_offer")
        if not s.phone:
            return R("ASK", self.say("ask_phone"), "phone")
        if not s.pincode:
            return R("ASK", self.say("ask_pincode"), "pincode")
        out = await self.read("verify_customer", s.phone, s.pincode, ttl=600)
        if out.ok and out.data["verified"]:
            s.verified, s.name, s.orders, s.sealed = True, out.data["name"], out.data["orders"], []
            if s.product_text:
                hit, _ = nlu.match_orders(s.product_text, s.orders)
                if len(hit) == 1:
                    self.pick_order(hit[0], keep_issue=True)
            return None
        if out.ok or out.kind == "not_found":
            s.failures += 1
            s.pincode = None
            missing = out.kind == "not_found"
            if missing:
                s.phone = None
            if s.failures >= self.e.cfg.policy.max_verify_failures:
                return R("OFFER", self.say("verify_stop"), "ticket_offer")
            return R("VERIFY", self.say("phone_not_found" if missing else "not_verified"), "phone" if missing else "pincode")
        if out.kind == "invalid_input":
            f = "phone" if out.data.get("field") == "phone" else "pincode"
            setattr(s, f, None)
            if self.miss("invalid") < 2:
                return R("CLARIFY", self.say("phone_again" if f == "phone" else "pincode_again"), f)
        return self.read_failed(out)

    def read_failed(self, out: Outcome) -> R:
        self.s.recap = self.s.approval = None
        return R("UNKNOWN", self.say("conflict" if out.kind == "contradictory" else "service_down"), "ticket_offer")

    # -------------------------------------------------------- the plan
    async def plan(self) -> R:
        s = self.s
        if s.esc:
            return await self.ticket()
        if s.goal is None:
            if s.phone and not s.verified:
                s.goal = "open"
            else:
                return R("ASK", self.say("how_help"), None)
        r = await self.identify()
        if r is not None:
            return r
        if not s.greeted:
            s.greeted = True
            if s.name:
                s.lead.append(self.say("hello_name", name=s.name.split(" ")[0]))
        if s.goal == "open":
            s.goal = None
            return R("ASK", self.say("open_choice" if s.misses.get("open") else "how_help"), None)
        if not s.orders:
            return R("OFFER", self.say("no_orders"), "ticket_offer")
        models = speech.join_and([o["model"] for o in s.orders], s.lang)
        if s.order_id is None:
            named = bool(s.product_text) and not nlu.match_orders(s.product_text, s.orders)[0]
            generic = named and not re.search(r"\d", nlu._numbers(s.product_text)) and len(s.orders) > 1
            if named and not generic:
                s.product_text = ""
                return R("CLARIFY", self.say("order_unknown", models=models), "order")
            if len(s.orders) > 1:
                return R("CLARIFY" if s.pending == "order" else "ASK", self.say("which_order", models=models), "order")
            s.order_id = s.orders[0]["order_id"]
        return await (self.status() if s.goal == "status" else self.replace())

    async def status(self) -> R:
        s = self.s
        assert s.order_id is not None
        if s.reported == s.order_id:
            return R("ASK", self.say("anything_else"), "anything_else")
        out = await self.read("get_order_status", s.order_id, ttl=60)
        if not out.ok:
            return self.read_failed(out)
        s.reported = s.order_id
        said = self.describe(out.data, claim=False)
        if said is None:
            return R("UNKNOWN", self.say("status_unknown", model=out.data["model"]), "ticket_offer")
        return R("REPORT", f"{said} {self.say('anything_else')}", "anything_else")

    def describe(self, o: dict[str, Any], *, claim: bool) -> str | None:
        m, lang = o["model"], self.s.lang
        if o["status"] in {"in_transit", "delayed"}:
            due = o.get("expected_delivery")
            line = self.say("in_transit_due", model=m, day=speech.day(due, lang)) if due and due >= self.e.today().isoformat() else self.say("in_transit", model=m)
            return f"{line} {self.say('not_delivered_claim')}" if claim else line
        if o["status"] == "cancelled":
            line = self.say("cancelled" if claim else "cancelled_status", model=m)
            return f"{line} {self.say('cancelled_on', day=speech.day(o['cancelled_on'], lang))}" if o.get("cancelled_on") else line
        if o["status"] == "delivered" and o.get("delivered_on") and not claim:
            return self.say("delivered", model=m, day=speech.day(o["delivered_on"], lang))
        return None

    async def ask_symptom(self) -> R:
        n = self.miss("symptom")
        if n >= 3:
            return R("OFFER", self.say("symptom_stop"), "ticket_offer")
        return R("CLARIFY", self.say("ask_symptom" if n == 1 else "ask_symptom2"), "symptom")

    async def replace(self) -> R:
        s, lang = self.s, self.s.lang
        o = s.order()
        assert o is not None
        if s.side:  # the caller also asked where another order is: a read, answered first
            hit, _ = nlu.match_orders(s.side, s.orders)
            s.side = ""
            if len(hit) == 1:
                got = await self.read("get_order_status", hit[0], ttl=60)
                line = self.describe(got.data, claim=False) if got.ok else None
                s.lead.append(line or self.say("status_unknown_short"))
        if o["status"] != "delivered":
            said = self.describe(o, claim=True)
            s.goal = None
            return R("REPORT", f"{said} {self.say('anything_else')}", "anything_else") if said else R("UNKNOWN", self.say("status_unknown", model=o["model"]), "ticket_offer")
        if s.issue is None:
            if s.unsupported:
                part = s.unsupported
                return R("OFFER", self.say("unsupported", part=part), "ticket_offer")
            if s.candidates:
                names = speech.join_and([speech.ISSUE[lang][c] for c in s.candidates], lang)
                if self.miss("main_issue") >= 3:
                    return R("OFFER", self.say("symptom_stop"), "ticket_offer")
                return R("CLARIFY", self.say("ask_main_issue", issues=names), "main_issue")
            if s.clarify:
                return R("CLARIFY", self.say(f"ask_{s.clarify}"), "symptom")
            if s.seeks_open and self.miss("seeks_open") == 1:
                return R("CLARIFY", self.say("ask_reported"), "symptom")
            return await self.ask_symptom()
        out = await self.read("check_warranty", o["order_id"], s.issue, ttl=self.e.cfg.offer_ttl_s)
        if out.kind == "rejected" and out.code == "REPLACEMENT_EXISTS":
            s.existing, s.result = out.data, "existing"
            return self.report_existing()
        if not out.ok:
            return self.read_failed(out)
        if s.seeks_open:
            s.seeks_open = False
            s.lead.append(self.say("none_open", model=o["model"]))
        if not out.data["eligible"]:
            s.recap = s.approval = None
            return self.denied(o, out.data)
        s.result = "eligible"
        if s.interest is None:
            return R("OFFER", self.say("eligible", model=o["model"]), "interest")
        return await self.pickup(o)

    def denied(self, o: dict[str, Any], w: dict[str, Any]) -> R:
        s = self.s
        assert s.issue is not None
        if w["reason"] == "warranty_expired":
            s.result = "expired"
            till = w.get("warranty_till") or o.get("warranty_till")
            text = self.say("expired", model=o["model"], day=speech.day_year(till, s.lang)) if till else self.say("expired_nodate", model=o["model"])
            return R("OFFER", text, "ticket_offer")
        if w["reason"] == "not_delivered":
            return R("REPORT", f"{self.say('not_delivered_claim')} {self.say('anything_else')}", "anything_else")
        if w["reason"] != "not_covered":
            s.result = "review"  # inspection, missing proof or a reason this version does not know: never spoken as a refusal
            return R("OFFER", self.say("needs_review"), "ticket_offer")
        s.result = "not_covered"
        return R("OFFER", self.say("not_covered", issue=speech.ISSUE[s.lang][s.issue]), "ticket_offer")

    def report_existing(self) -> R:
        s = self.s
        x = s.existing or {}
        s.goal = None
        if not x.get("replacement_id"):
            return self.read_failed(Outcome("malformed"))
        s.last_ref = x["replacement_id"]
        said = [self.say("existing", ref=speech.reference(x["replacement_id"]))]
        d = speech.day(x["pickup_date"], s.lang) if x.get("pickup_date") else x.get("pickup_day_text") if s.lang == "en" else None
        if d:
            part = speech.window(x["window"], s.lang) if x.get("window") else speech.SLOT[s.lang][x["slot"]] if x.get("slot") else ""
            said.append(self.say("existing_pickup", when=f"{d}, {part}" if part else d))
        said.append(self.say("existing_none_new"))
        if s.misses.pop("missed_pickup", 0):
            return R("REPORT", f"{' '.join(said)} {self.say('offer_human')}", "ticket_offer")
        return R("REPORT", f"{' '.join(said)} {self.say('anything_else')}", "anything_else")

    async def pickup(self, o: dict[str, Any]) -> R:
        s, lang = self.s, self.s.lang
        assert s.pincode is not None and s.issue is not None
        approved = s.approval
        cached = self.e._reads.get(s.call_id, {}).get(("get_pickup_slots", s.pincode))
        stale = cached is None or self.e.clock() - cached[1] >= self.e.cfg.offer_ttl_s
        out = await self.read("get_pickup_slots", s.pincode, ttl=self.e.cfg.offer_ttl_s)
        if not out.ok:
            return self.read_failed(out)
        slots = out.data["slots"]
        if not out.data["serviceable"]:
            s.recap = s.approval = None
            return R("OFFER", self.say("no_pickup"), "ticket_offer")
        if not slots:
            s.recap = s.approval = None
            return R("OFFER", self.say("no_slots_now"), "ticket_offer")
        if approved and stale:
            s.approval = s.recap = None
            s.lead.append(self.say("terms_changed"))
        chosen = self.choose(slots)
        if isinstance(chosen, R):
            if approved:
                chosen.decision = "LOOKUP"
            return chosen
        key = hashlib.sha256(json.dumps([s.phone, o["order_id"], s.issue, chosen, self.e.cfg.policy.version], sort_keys=True).encode()).hexdigest()
        if s.approval and s.recap and s.approval["key"] == s.recap["key"] == key:
            return await self.book(o, chosen, key)
        s.approval = None
        text = self.say("recap", model=o["model"], issue=speech.ISSUE[lang][s.issue], day=speech.day(chosen["date"], lang), window=speech.window(chosen["window"], lang))
        s.recap = {"key": key, "terms": text, "policy": self.e.cfg.policy.version}
        return R("LOOKUP" if approved else "REVIEW", text, "consent")

    def choose(self, slots: list[dict[str, str]]) -> dict[str, str] | R:
        s, lang = self.s, self.s.lang
        opts, more = speech.options(slots, lang, 31 if s.all_slots else 3)
        s.all_slots = False
        if s.day is None and s.slot is None:
            return R("ASK", self.say("slots", options=opts) + (f" {self.say('slots_more')}" if more else ""), "slot")
        if s.day is None:
            fits = [x for x in slots if x["slot"] == s.slot]
            if len(fits) == 1:
                s.day = fits[0]["date"]
                return fits[0]
            if not fits:
                asked = speech.SLOT[lang][s.slot or "morning"]
                s.slot = None
                return R("CLARIFY", self.say("slot_missing", asked=f"in the {asked}" if lang == "en" else f"{asked} में", options=opts), "slot")
            return R("CLARIFY", self.say("which_day", slot=speech.SLOT[lang][s.slot or ""], days=speech.join([speech.day(x["date"], lang) for x in fits[:3]], lang)), "day")
        that_day = [x for x in slots if x["date"] == s.day]
        if not that_day:
            asked = speech.day(s.day, lang)
            s.day = None
            return R("CLARIFY", self.say("slot_missing", asked=f"on {asked}" if lang == "en" else f"{asked} को", options=opts), "slot")
        if s.slot is None:
            return R("CLARIFY", self.say("which_slot", day=speech.day(s.day, lang), slots=speech.join([speech.SLOT[lang][x["slot"]] for x in that_day], lang)), "slot")
        hit = next((x for x in that_day if x["slot"] == s.slot), None)
        if hit:
            return hit
        asked = f"{speech.day(s.day, lang)} {speech.SLOT[lang][s.slot]}"
        only, _ = speech.options(that_day, lang)
        s.slot = None
        return R("CLARIFY", self.say("slot_missing", asked=f"on {asked}" if lang == "en" else f"{asked} को", options=only), "slot")

    # -------------------------------------------------------- writes
    async def book(self, o: dict[str, Any], slot: dict[str, str], key: str) -> R:
        s = self.s
        assert s.approval is not None and s.issue is not None
        self.e.store.audit(s.call_id, "write_gate", tool="book_replacement")  # no evidence, no write
        if not self.e.writes_allowed():
            s.approval = s.recap = None
            return R("FAILED", f"{self.say('writes_off')} {self.say('offer_human')}", "ticket_offer")
        await asyncio.sleep(self.e.cfg.commit_hold_s)  # a clipped "yes... no" arrives here as a newer turn
        self.alive()
        approval, s.approval, s.recap = s.approval, None, None  # consent is consumed exactly once
        args = {"order_id": o["order_id"], "issue": s.issue, "pickup_date": slot["date"], "slot": slot["slot"]}
        row, created = self.e.store.reserve(
            tenant=self.e.cfg.tenant, kind="replacement", object_key=o["order_id"], call_id=s.call_id, digest=key, payload=args,
            policy_version=self.e.cfg.policy.version, consent={"turn": approval["turn"], "basis": approval["basis"], "recap": key})  # fmt: skip
        if created:
            self.e.store.save(s.call_id, asdict(s))
            await self.dispatch(row, "book_replacement", args)
        r = await self.report_action(self.e.store.actions(object_key=o["order_id"]), row["id"]) or R("UNKNOWN", self.say("book_unknown"))
        return await self.plan() if r.pending == "refresh_slots" else r

    async def dispatch(self, row: dict[str, Any], op: str, args: dict[str, Any]) -> None:
        """Marker first, send once, then record the outcome even if the caller has moved on."""
        store = self.e.store
        self.alive()
        if not self.e.writes_allowed() or not store.advance(row["id"], "dispatched"):
            store.advance(row["id"], "rejected", reason="REVOKED_BEFORE_DISPATCH")
            return

        async def send() -> None:
            store.audit(self.s.call_id, "tool_call", tool=op, attempt=1)
            try:
                out: Outcome = await getattr(self.e.port, op)(**args)
            except Exception:
                out = Outcome("unknown", "ADAPTER_ERROR")
            store.audit(self.s.call_id, "tool_result", tool=op, kind=out.kind, code=out.code)
            settle(store, row["id"], out)
            if out.kind == "unknown" and op == "book_replacement":
                await reconcile_booking(store, self.e.port, row["id"])

        task = asyncio.create_task(send())
        self.e._writing[self.s.call_id] = task
        task.add_done_callback(lambda _: self.e._writing.pop(self.s.call_id, None))
        await self._await(task)

    async def report_action(self, rows: list[dict[str, Any]], action_id: str, *, again: bool = False) -> R | None:
        s = self.s
        a = next((x for x in rows if x["id"] == action_id), None)
        if a is None:
            return None
        if a["id"] not in s.announced:
            s.announced.append(a["id"])
        if a["status"] in {"unknown", "dispatched"} and again and a["kind"] == "replacement":
            await reconcile_booking(self.e.store, self.e.port, a["id"])
        a = next(x for x in self.e.store.actions(object_key=a["object_key"]) if x["id"] == action_id)
        result = json.loads(a["result"] or "{}")
        return self.booking_result(a, result, again) if a["kind"] == "replacement" else self.ticket_result(a, result)

    def booking_result(self, a: dict[str, Any], result: dict[str, Any], again: bool) -> R:
        s, lang = self.s, self.s.lang
        if a["status"] == "confirmed":
            s.last_ref, s.result, s.goal = a["reference"], "booked", None
            pay = json.loads(a["payload"])
            cached = result.get("window")
            when = speech.window(cached, lang) if cached else speech.SLOT[lang].get(pay.get("slot", ""), "")
            text = self.say("booked", ref=speech.reference(a["reference"]), day=speech.day(pay["pickup_date"], lang), window=when)
            tail = self.say("booked_tail") if not again else self.say("anything_else")
            return R("REPORT", f"{text} {self.say('no_eta')} {tail}", "repeat_ref" if not again else "anything_else")
        if a["status"] == "rejected":
            return self.booking_rejected(a, result)
        s.result, s.goal = "book_unknown", None
        if a["status"] == "manual":
            return R("UNKNOWN", f"{self.say('book_mismatch')} {self.say('offer_human')}", "ticket_offer")
        self.problem("unknown_booking")
        if a["reason"] == "QUEUED":
            return R("PENDING", f"{self.say('book_queued')} {self.say('book_unknown_owner')} {self.say('offer_human')}", "ticket_offer")
        return R("RECONCILE" if again else "UNKNOWN", f"{self.say('book_unknown')} {self.say('book_unknown_owner')} {self.say('offer_human')}", "ticket_offer")

    def booking_rejected(self, a: dict[str, Any], result: dict[str, Any]) -> R:
        s = self.s
        code = a["reason"]
        if code == "REPLACEMENT_EXISTS":
            s.existing, s.result = result, "existing"
            return self.report_existing()
        if code == "SLOT_NOT_AVAILABLE":
            self.drop("get_pickup_slots")
            s.slot = s.day = None
            s.goal, s.interest, s.result = "replace", True, "eligible"
            s.lead.append(self.say("slot_gone"))
            return R("FAILED", "", "refresh_slots")
        if code == "PICKUP_NOT_AVAILABLE":
            return R("OFFER", self.say("no_pickup"), "ticket_offer")
        if code == "NOT_ELIGIBLE":
            self.drop("check_warranty")
        s.result = "book_failed"
        return R("FAILED", self.say("book_failed"), "ticket_offer")

    # -------------------------------------------------------- assisted routes
    def problem(self, what: str) -> None:
        self.s.problem_text = redact.text(self.text)[:160]
        self.s.unsupported = None
        self.s.esc = None
        self.s.guess = None
        self.s.clarify = None
        self.e.store.audit(self.s.call_id, "assisted_route", what=what)

    async def escalate(self, reason: str, name: str) -> R:
        s = self.s
        i = nlu.intents(self.text)
        f = nlu.fault(self.text)
        if f.issue:
            s.issue = f.issue
        hit, _ = self.mentions()
        if len(hit) == 1:
            s.order_id = hit[0]
        if has(canon(self.text), PRODUCT_WORDS):
            s.product_text = self.text
        s.recap = s.approval = None
        if s.esc and s.esc["name"] == name == "human" and s.esc.get("asked", 0) >= 1 and not s.phone:
            return self.hand_over("TRANSFER", self.say("esc_human"))
        first = s.esc is None
        if name != "offer":
            s.problem_text = redact.text(self.text)[:160] if (name != "human" or not s.problem_text) else s.problem_text
        also: list[str] = (s.esc or {}).get("also", [])
        if s.esc and s.esc["name"] != name and s.esc["name"] in {"arrival", "wrong_item", "wrong_booking", "refund"}:
            also = list(dict.fromkeys([*also, name]))  # a second request adds to the case, it never erases the first
            name, reason = s.esc["name"], s.esc["reason"]
        s.esc = {"reason": reason, "name": name, "also": also, "version": (s.esc or {}).get("version", 0) + 1, "confirmed": 0,
                 "transfer": name != "offer", "note": (s.esc or {}).get("note", ""), "asked": (s.esc or {}).get("asked", 0), "wants_human": "human" in i}  # fmt: skip
        if first and name != "offer":
            key = "esc_human" if reason == "other" else f"esc_{reason}"
            s.lead.append(self.say(key))
        self.numbers(set())
        return await self.ticket()

    def correct_summary(self) -> None:
        s = self.s
        assert s.esc is not None
        f = nlu.fault(self.text)
        if has(canon(self.text), PRODUCT_WORDS):
            s.product_text = self.text
            s.problem_text = redact.text(self.text)[:160]  # the corrected product replaces the earlier wording
        if f.issue:
            s.issue, s.unsupported = f.issue, None
        elif f.unsupported:
            s.unsupported, s.issue = f.unsupported, None
        hit, _ = self.mentions()
        if len(hit) == 1:
            s.order_id = hit[0]
        s.esc["note"] = redact.text(self.text)[:160]
        s.esc["version"] += 1

    def summary(self, lang: str) -> str:
        """Short, factual, and explicit about what is the caller's statement versus a checked result."""
        s = self.s
        assert s.esc is not None
        en = lang == "en"
        o = s.order() if s.verified else None
        said_item = re.search(r"\b(?:airdopes|rockerz|stone|wave call|earbuds|earphones|speaker|neckband|headphones?|smartwatch)(?: (?:speaker|\d{2,4}))?", canon(s.product_text))
        item = o["model"] if o else (f"the {said_item[0]}" if en else said_item[0]) if said_item else ("the product" if en else "product")
        name, out = s.esc["name"], []
        said = {
            "arrival": (f"{item} arrived damaged.", f"{item} टूटा हुआ मिला।"),
            "wrong_item": ("You received the wrong product.", "आपको गलत product मिला।"),
            "refund": (f"You want a refund for {item}.", f"आपको {item} का refund चाहिए।"),
            "charged": ("You're disputing a charge you were asked to pay.", "आप एक charge पर आपत्ति कर रहे हैं जो आपसे लिया गया।"),
            "wrong_booking": ("A pickup was booked for the wrong item and needs correcting.", "Pickup गलत product के लिए book हुआ है और उसे ठीक करना है।"),
            "hazard": ("Possible safety problem with the product.", "Product से safety का खतरा हो सकता है।"),
        }
        named = [said[n][not en] for n in (name, *s.esc.get("also", [])) if n in said]
        if named:
            out += named
        elif s.issue:
            label = speech.ISSUE[lang][s.issue]
            out.append(f"{item[0].upper() + item[1:]}, {label}." if en else f"{item}, problem {label}।")
        elif s.unsupported:
            out.append(f"{item[0].upper() + item[1:]}, {s.unsupported} problem." if en else f"{item}, {s.unsupported} की problem।")
        verdict = {
            "expired": ("Warranty has ended.", "Warranty खत्म हो चुकी है।"),
            "not_covered": ("Warranty check says not covered.", "Warranty में cover नहीं है।"),
            "review": ("Warranty check needs a person to review it.", "Warranty की जाँच किसी व्यक्ति को करनी होगी।"),
            "eligible": ("Warranty check says eligible.", "Warranty में cover है।"),
            "book_unknown": ("The booking result is not confirmed.", "Booking की पुष्टि नहीं हुई है।"),
            "book_failed": ("The booking did not go through.", "Booking नहीं हो पाई।"),
            "existing": ("A replacement is already open.", "Replacement पहले से open है।"),
            "booked": ("A replacement is already booked.", "Replacement पहले से book है।"),
        }.get(s.result or "")
        if name == "angry":
            out.append("You're unhappy with how this has been handled." if en else "आप अब तक की service से नाखुश हैं।")
        if verdict and name != "wrong_booking":
            out.append(verdict[not en])
        if s.failures and not s.verified:
            out.append("Account could not be verified." if en else "Account verify नहीं हो पाया।")
        if s.esc.get("note"):
            out.append("I've added what you just told me." if en else "आपने जो अभी बताया, वो भी जोड़ दिया है।")
        out.append("You want a specialist to help." if en else "आप specialist की मदद चाहते हैं।")
        return " ".join(out)

    def crm_summary(self) -> str:
        s = self.s
        assert s.esc is not None
        text = self.summary("en").replace("I've added what you just told me. ", "").replace("You want a specialist to help.", "Caller requests specialist help.")
        text = text.replace("You received", "Caller reports receiving").replace("You're unhappy", "Caller is unhappy").replace("You're disputing", "Caller is disputing").replace("you were asked", "they were asked").replace("You want", "Caller wants")
        for label, v in (("Caller said", s.problem_text), ("Caller correction", s.esc.get("note"))):
            if v:
                text += f' {label}: "{v}".'
        steps = [n for n, done in (("verified account", s.verified), ("checked warranty", s.result in {"expired", "not_covered", "review", "eligible", "existing", "booked"})) if done]
        return f"{text} Already done: {', '.join(steps) or 'nothing yet'}. Language: {'Hindi' if s.lang == 'hi' else 'English'}."[:900]

    async def ticket(self) -> R:
        s = self.s
        assert s.esc is not None
        e = s.esc
        phone = e.get("phone") or s.phone
        if not phone:
            e["asked"] = e.get("asked", 0) + 1
            if e["asked"] > 2:
                return self.hand_over("TRANSFER", "") if e["transfer"] else R("STOP", self.say("ticket_declined"), "anything_else")
            return R("ASK", self.say("ticket_phone"), "ticket_phone")
        if e["confirmed"] != e["version"]:
            return R("REVIEW", self.say("ticket_confirm", summary=self.summary(s.lang)), "ticket_confirm")
        if not self.e.writes_allowed():
            return self.hand_over("FAILED", self.say("ticket_failed"))
        order_id = s.order_id if s.verified else None
        args = {"phone": phone, "reason": e["reason"], "summary": self.crm_summary(), "order_id": order_id}
        scope = "verified" if s.verified else s.call_id
        obj = redact.ref(f"{phone}|{scope}|{e['reason']}|{order_id}")
        row, created = self.e.store.reserve(
            tenant=self.e.cfg.tenant, kind="ticket", object_key=obj, call_id=s.call_id, digest=redact.ref(json.dumps(args)), payload=args,
            policy_version=self.e.cfg.policy.version, consent={"turn": s.turn, "summary_version": e["version"]})  # fmt: skip
        if created:
            self.e.store.save(s.call_id, asdict(s))
            await self.dispatch(row, "raise_ticket", args)
        return await self.report_action(self.e.store.actions(object_key=obj), row["id"]) or R("UNKNOWN", self.say("ticket_unknown"))

    def ticket_result(self, a: dict[str, Any], result: dict[str, Any]) -> R:
        s = self.s
        wants = bool(s.esc and s.esc["transfer"])
        if a["status"] == "confirmed":
            s.last_ref = a["reference"]
            mine = a["call_id"] == s.call_id
            text = self.say("ticket_done" if mine else "ticket_exists", ref=speech.reference(a["reference"]))
            cb = result.get("callback")
            text += " " + (self.say("ticket_callback", callback=speech.callback(cb, s.lang)) if cb else self.say("ticket_nocallback"))
            s.esc = s.goal = None
            return self.hand_over("REPORT", text) if wants else R("REPORT", f"{text} {self.say('anything_else')}", "anything_else")
        s.esc = None
        text = self.say("ticket_failed" if a["status"] == "rejected" else "ticket_unknown")
        return self.hand_over("FAILED" if a["status"] == "rejected" else "UNKNOWN", text)

    def can_hand_over(self) -> bool:
        return self.can_transfer and bool(self.e.cfg.transfer_destination) and self.e.cfg.policy.staffed(self.e.now())

    def hand_over(self, decision: str, text: str) -> R:
        s = self.s
        s.esc = None
        if self.can_hand_over():
            s.transfer_at = self.e.clock()
            self.e.store.audit(s.call_id, "transfer_requested")
            return R("URGENT" if decision == "URGENT" else "TRANSFER", f"{text} {self.say('transfer')}".strip(), None, transfer=True)
        return R("OFFER" if decision == "TRANSFER" else decision, f"{text} {self.say('transfer_off')} {self.public()} {self.say('anything_else')}".replace("  ", " ").strip(), "anything_else")

    def public(self) -> str:
        n = self.e.cfg.policy.public_number
        return self.say("public_line", number=" ".join(n)) if n else ""

    def after_failed_transfer(self) -> str:
        s = self.s
        rows = [a for a in self.e.store.actions(call_id=s.call_id) if a["kind"] == "ticket" and a["status"] == "confirmed"]
        if not rows:
            return f"{self.public()} {self.say('anything_else')}".strip()
        cb = json.loads(rows[-1]["result"] or "{}").get("callback")
        tail = self.say("ticket_callback", callback=speech.callback(cb, s.lang)) if cb else self.say("ticket_nocallback")
        return f"{self.say('ticket_done', ref=speech.reference(rows[-1]['reference']))} {tail} {self.say('anything_else')}"

    def hazard(self) -> R:
        """Priority route: no diagnostics, no courier, no paperwork first."""
        s = self.s
        self.clear_claim()
        s.problem_text = redact.text(self.text)[:160]
        self.e.store.audit(s.call_id, "alert_safety")
        guidance = self.e.cfg.policy.raw.get("approved_safety_guidance") or {}
        text = " ".join(x for x in (self.say("hazard"), guidance.get(s.lang, "")) if x)
        if self.can_hand_over():
            return self.hand_over("URGENT", text)
        s.esc = {"reason": "other", "name": "hazard", "version": 1, "confirmed": 0, "transfer": True, "note": "SAFETY REPORT", "asked": 0}
        phone = s.phone
        ask = self.say("ticket_confirm", summary=self.summary(s.lang)) if phone else self.say("ticket_phone")
        return R("URGENT", f"{text} {self.say('transfer_off')} {self.public()} {ask}".replace("  ", " "), "ticket_confirm" if phone else "ticket_phone")

    # -------------------------------------------------------- repetition
    def reask(self) -> str:
        key = {"phone": "ask_phone", "pincode": "ask_pincode", "ticket_phone": "ticket_phone", "symptom": "ask_symptom", "interest": "offer_human", "human_offer": "offer_human",
               "ticket_offer": "offer_human"}.get(self.s.pending or "")  # fmt: skip
        if self.s.pending == "interest" and self.s.order():
            return self.say("eligible", model=self.s.order()["model"])  # type: ignore[index]
        if self.s.pending in {"slot", "day", "consent", "order", "ticket_confirm"} and self.s.base:
            return str((self.s.base.get("last") or {}).get("say", ""))
        return self.say(key) if key else ""

    def repeat(self) -> R:
        s = self.s
        if s.last_ref and s.pending in {"repeat_ref", "anything_else"}:
            return R("REPORT", f"{speech.reference(s.last_ref)}. {self.say('anything_else')}", "anything_else")
        if s.pending == "slot":
            s.all_slots = True
        before = str(((s.base or {}).get("last") or {}).get("say", ""))
        return R("REPORT", before or self.say("how_help"), s.pending)
