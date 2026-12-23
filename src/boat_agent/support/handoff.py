"""Case handoff: submit once, wait for a durable receipt, say one sentence, hang up when that exact audio has finished.

States: HELPING, SUBMITTING, ACCEPTED, FINAL_PLAYING, HANGUP_PENDING, ENDED. Every change is stored before it is acted on.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Protocol

from .lines import LANGS, REASONS, announcement

HELPING, SUBMITTING, ACCEPTED, FINAL_PLAYING, HANGUP_PENDING, ENDED = "HELPING", "SUBMITTING", "ACCEPTED", "FINAL_PLAYING", "HANGUP_PENDING", "ENDED"
MAX_HANGUPS = 4


@dataclass(frozen=True)
class Receipt:
    case_id: str
    call_id: str
    operation: str
    durable: bool
    reason: str


class CasePort(Protocol):
    def submit(self, operation: str, case: dict[str, Any]) -> Receipt | None: ...
    def query(self, operation: str) -> Receipt | None: ...
    def amend(self, case_id: str, operation: str, case: dict[str, Any]) -> Receipt | None: ...


class PhonePort(Protocol):
    def play(self, call_id: str, playback_id: str, text: str) -> None: ...
    def stop(self, call_id: str) -> None: ...
    def hangup(self, call_id: str, command_id: str) -> bool: ...


class CaseTimeout(Exception):
    """The case service gave no answer. The case may or may not exist."""


@dataclass
class Handoff:
    call_id: str
    tenant: str = "boat"
    lang: str = "en"
    state: str = HELPING
    reason: str = ""
    said: str = ""
    attempts: int = 0
    asked_reason: bool = False
    operation: str = ""
    case_id: str = ""
    case_reason: str = ""
    playback_id: str = ""
    generation: int = 0
    command_id: str = ""
    hangups: int = 0
    facts: dict[str, Any] = field(default_factory=dict)


class HandoffStore:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self._db = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self._db.execute("CREATE TABLE IF NOT EXISTS handoff(tenant TEXT, call_id TEXT, body TEXT, PRIMARY KEY(tenant, call_id))")
        self._db.execute("CREATE TABLE IF NOT EXISTS memory(call_id TEXT PRIMARY KEY, body TEXT)")
        self._db.execute("CREATE TABLE IF NOT EXISTS handoff_log(at REAL, tenant TEXT, call_id TEXT, event TEXT, detail TEXT)")

    def load(self, tenant: str, call_id: str) -> Handoff:
        r = self._db.execute("SELECT body FROM handoff WHERE tenant=? AND call_id=?", (tenant, call_id)).fetchone()
        return Handoff(**json.loads(r[0])) if r else Handoff(call_id, tenant)

    def save(self, h: Handoff) -> None:
        self._db.execute("INSERT OR REPLACE INTO handoff VALUES(?,?,?)", (h.tenant, h.call_id, json.dumps(asdict(h), ensure_ascii=False)))

    def remember(self, call_id: str, body: dict[str, Any]) -> None:
        self._db.execute("INSERT OR REPLACE INTO memory VALUES(?,?)", (call_id, json.dumps(body, ensure_ascii=False)))

    def recall(self, call_id: str) -> dict[str, Any] | None:
        r = self._db.execute("SELECT body FROM memory WHERE call_id=?", (call_id,)).fetchone()
        return json.loads(r[0]) if r else None

    def log(self, h: Handoff, event: str, detail: str = "") -> None:
        self._db.execute("INSERT INTO handoff_log VALUES(?,?,?,?,?)", (time.time(), h.tenant, h.call_id, event, detail))

    def events(self, call_id: str) -> list[tuple[str, str]]:
        return [(r[0], r[1]) for r in self._db.execute("SELECT event, detail FROM handoff_log WHERE call_id=? ORDER BY rowid", (call_id,))]

    def pending(self) -> list[tuple[str, str]]:
        return [(r[0], r[1]) for r in self._db.execute("SELECT tenant, call_id FROM handoff WHERE json_extract(body,'$.state') IN (?,?,?,?)", (SUBMITTING, ACCEPTED, FINAL_PLAYING, HANGUP_PENDING))]


class Desk:
    """All transitions for all calls. One lock per process keeps the events of a call in order."""

    def __init__(self, store: HandoffStore, cases: CasePort, phone: PhonePort, *, female: bool = False, alert: Callable[[str], None] = lambda _: None) -> None:
        self.store, self.cases, self.phone, self.female, self.alert, self._lock = store, cases, phone, female, alert, threading.RLock()

    def get(self, call_id: str, tenant: str = "boat") -> Handoff:
        return self.store.load(tenant, call_id)

    # ---------------------------------------------------------------- asking for a person
    def request(self, call_id: str, *, reason: str | None, lang: str, insists: bool, facts: dict[str, Any], tenant: str = "boat", helped: bool = False) -> str:
        """Returns try_help, ask_reason, submitted, not_confirmed or ignored."""
        with self._lock:
            h = self.store.load(tenant, call_id)
            if h.state not in (HELPING, SUBMITTING):
                return "ignored"
            h.lang = lang if lang in LANGS else h.lang
            if reason in REASONS and reason != "DIRECT":
                h.reason = str(reason)
            h.facts |= facts
            if h.state == SUBMITTING:
                self.store.save(h)
                return self._settle(h)
            if not h.reason and not (insists and h.asked_reason):
                if insists or h.attempts or h.asked_reason:
                    if h.asked_reason:
                        h.reason = "DIRECT"
                    else:
                        h.asked_reason = True
                        self.store.save(h)
                        return "ask_reason"
                else:
                    h.attempts += 1
                    self.store.save(h)
                    return "try_help"
            if not h.reason:
                h.reason = "DIRECT"
            if not insists and not helped and h.attempts == 0:
                h.attempts += 1
                self.store.save(h)
                return "try_help"
            h.state, h.operation = SUBMITTING, h.operation or f"{h.tenant}:{h.call_id}:handoff"
            self.store.save(h)
            self.store.log(h, "submitting", h.reason)
            return self._submit(h)

    def _case(self, h: Handoff) -> dict[str, Any]:
        return {"call_id": h.call_id, "reason": h.reason, "language": h.lang, **h.facts}

    def _submit(self, h: Handoff) -> str:
        try:
            r = self.cases.submit(h.operation, self._case(h))
        except CaseTimeout:
            return self._settle(h)
        return self._accept(h, r)

    def _settle(self, h: Handoff) -> str:
        """The first answer was lost. Ask what exists before anything is sent again."""
        try:
            r = self.cases.query(h.operation)
        except CaseTimeout:
            self.store.log(h, "case_unknown")
            return "not_confirmed"
        if r is None:  # proven absent, so the same operation may be sent once more
            try:
                r = self.cases.submit(h.operation, self._case(h))
            except CaseTimeout:
                self.store.log(h, "case_unknown")
                return "not_confirmed"
        return self._accept(h, r)

    def _valid(self, h: Handoff, r: Receipt | None) -> bool:
        return isinstance(r, Receipt) and bool(r.case_id) and r.durable is True and r.call_id == h.call_id and r.operation == h.operation and r.reason == h.reason

    def _accept(self, h: Handoff, r: Receipt | None) -> str:
        if not self._valid(h, r):
            h.state = HELPING
            self.store.save(h)
            self.store.log(h, "case_not_confirmed")
            return "not_confirmed"
        assert r is not None
        h.state, h.case_id, h.case_reason = ACCEPTED, r.case_id, r.reason
        self.store.save(h)
        self.store.log(h, "accepted", h.reason)
        return self._play(h)

    # ---------------------------------------------------------------- the one final sentence
    def _play(self, h: Handoff) -> str:
        h.generation += 1
        h.playback_id = f"final-{h.generation}-{uuid.uuid4().hex[:8]}"
        h.said, h.state = announcement(h.reason, h.lang, self.female), FINAL_PLAYING
        self.store.save(h)
        self.store.log(h, "final_playing", h.said)
        self.phone.play(h.call_id, h.playback_id, h.said)
        return "submitted"

    def playback(self, call_id: str, kind: str, playback_id: str, tenant: str = "boat") -> str:
        """Only the finished event of the current final sentence on this call may end it."""
        with self._lock:
            h = self.store.load(tenant, call_id)
            if h.state != FINAL_PLAYING or playback_id != h.playback_id:
                return "ignored"
            if kind in ("playback_failed", "playback_interrupted"):
                h.state, h.playback_id = ACCEPTED, ""
                self.store.save(h)
                self.store.log(h, kind)
                return "recover"
            if kind != "playback_finished":
                return "ignored"
            h.state, h.command_id = HANGUP_PENDING, f"hangup-{uuid.uuid4().hex[:8]}"
            self.store.save(h)
            self.store.log(h, "hangup_requested")
            return self._hangup(h)

    def _hangup(self, h: Handoff) -> str:
        h.hangups += 1
        self.store.save(h)
        try:
            ok = self.phone.hangup(h.call_id, h.command_id)
        except Exception:
            ok = False
        if ok:
            return self.ended(h.call_id, h.tenant)
        self.store.log(h, "hangup_failed", str(h.hangups))
        if h.hangups >= MAX_HANGUPS:
            self.alert(f"Call could not be ended after {MAX_HANGUPS} tries")
        return "hangup_pending"

    def retry(self, call_id: str, tenant: str = "boat") -> str:
        """Used after a restart or a failed disconnect. It never sends the case or the sentence again once they are done."""
        with self._lock:
            h = self.store.load(tenant, call_id)
            if h.state == HANGUP_PENDING:
                return self._hangup(h) if h.hangups < MAX_HANGUPS else "exhausted"
            if h.state == SUBMITTING:
                return self._settle(h)
            if h.state in (ACCEPTED, FINAL_PLAYING):
                return self._play(h)
            return "nothing"

    def ended(self, call_id: str, tenant: str = "boat") -> str:
        with self._lock:
            h = self.store.load(tenant, call_id)
            if h.state != ENDED:
                if h.state == FINAL_PLAYING:
                    self.phone.stop(call_id)
                h.state = ENDED
                self.store.save(h)
                self.store.log(h, "ended")
            return "ended"

    # ---------------------------------------------------------------- the caller speaks over the final sentence
    def interrupted(self, call_id: str, *, withdraw: bool, reason: str | None, lang: str, tenant: str = "boat") -> str:
        with self._lock:
            h = self.store.load(tenant, call_id)
            if h.state not in (FINAL_PLAYING, ACCEPTED):
                return "ignored"
            self.phone.stop(call_id)
            h.state, h.playback_id = ACCEPTED, ""
            h.lang = lang if lang in LANGS else h.lang
            if withdraw:
                h.state = HELPING
                self.store.save(h)
                self.store.log(h, "withdrawn_after_acceptance")
                return "withdrawn"
            self.store.save(h)
            if reason in REASONS and reason not in ("DIRECT", h.case_reason):
                old, h.reason = h.reason, str(reason)
                op = f"{h.operation}:amend:{reason}"
                try:
                    r = self.cases.amend(h.case_id, op, self._case(h))
                except CaseTimeout:
                    r = None
                if not (isinstance(r, Receipt) and r.case_id == h.case_id and r.durable is True and r.reason == h.reason and r.call_id == h.call_id):
                    h.reason = old
                    self.store.save(h)
                    self.store.log(h, "amend_not_confirmed")
                    return "not_confirmed"
                h.case_reason = h.reason
                self.store.save(h)
                self.store.log(h, "amended", h.reason)
            return self._play(h)

    def withdraw(self, call_id: str, tenant: str = "boat") -> None:
        with self._lock:
            h = self.store.load(tenant, call_id)
            if h.state == HELPING:
                h.asked_reason = False
                self.store.save(h)
                self.store.log(h, "withdrawn")
