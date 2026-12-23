"""Binds the support flow to the HTTP service. Every missing connection is an explicit unconfigured state."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

import httpx

from . import calls, lines
from .handoff import CaseTimeout, Desk, HandoffStore, Receipt


class UnboundCases:
    """No case service is connected, so no case is ever accepted and the call stays open."""

    def submit(self, operation: str, case: dict[str, Any]) -> Receipt | None:
        return None

    def query(self, operation: str) -> Receipt | None:
        return None

    def amend(self, case_id: str, operation: str, case: dict[str, Any]) -> Receipt | None:
        return None


class TicketCases:
    """The class ticket service. It has no lookup and no amendment, so a lost answer stays unknown and is never resent."""

    needs_phone = True
    KINDS = {"T-wrong_item": "wrong_item", "T-damaged": "damaged_on_arrival", "T-refund": "refund_request"}

    def __init__(self, base_url: str, token: str, transport: httpx.BaseTransport | None = None) -> None:
        self._h = httpx.Client(base_url=base_url, headers={"Authorization": f"Bearer {token}"}, timeout=8, transport=transport)

    def submit(self, operation: str, case: dict[str, Any]) -> Receipt | None:
        if not case.get("phone"):
            return None
        body = {"phone": case["phone"], "reason": self.KINDS.get(case["reason"], "other"), "summary": f"Caller reports {lines.REASONS[case['reason']]['en']}. Language: {case['language']}. Caller asked for a person."}
        try:
            r = self._h.post("/d2c/tickets", json=body)
        except httpx.ConnectError:
            return None  # nothing was sent
        except httpx.HTTPError as e:
            raise CaseTimeout from e
        if r.status_code >= 500 or r.status_code == 202:
            raise CaseTimeout
        try:
            d = r.json()
        except ValueError as e:
            raise CaseTimeout from e
        ok = r.status_code == 200 and d.get("created") is True and isinstance(d.get("ticket_id"), str) and d.get("phone") == case["phone"]
        return Receipt(d["ticket_id"], case["call_id"], operation, True, case["reason"]) if ok else None

    def query(self, operation: str) -> Receipt | None:
        raise CaseTimeout

    def amend(self, case_id: str, operation: str, case: dict[str, Any]) -> Receipt | None:
        return None


class TextPhone:
    """Used when a platform fetches our text and speaks it itself. The final sentence waits here to be collected."""

    def __init__(self, hangup: Callable[[str], bool] | None = None) -> None:
        self.waiting: dict[str, tuple[str, str]] = {}
        self._hangup = hangup

    def play(self, call_id: str, playback_id: str, text: str) -> None:
        self.waiting[call_id] = (playback_id, text)

    def stop(self, call_id: str) -> None:
        self.waiting.pop(call_id, None)

    def hangup(self, call_id: str, command_id: str) -> bool:
        return self._hangup(call_id) if self._hangup else False


class Support:
    def __init__(self, desk: Desk, phone: TextPhone, read: Callable[[str], calls.Reading]) -> None:
        self.desk, self.phone, self.read = desk, phone, read
        self._last: dict[str, tuple[int, str, dict[str, str]]] = {}

    @classmethod
    def open(cls, router: Path, encoder: str | None, db: str, cases: Any = None, hangup: Callable[[str], bool] | None = None, female: bool = True) -> Support:
        from .encoder import Encoder
        from .router import Router

        phone = TextPhone(hangup)
        r = Router(router, Encoder(encoder) if encoder else None)
        return cls(Desk(HandoffStore(db), cases or UnboundCases(), phone, female=female), phone, partial(calls.read_guarded, r))

    @classmethod
    def rules_only(cls, db: str, cases: Any = None) -> Support:
        """Rollback switch: the behaviour before training."""
        phone = TextPhone()
        return cls(Desk(HandoffStore(db), cases or UnboundCases(), phone, female=True), phone, calls.read_rules)

    def reply(self, call_id: str, turns: int, text: str) -> dict[str, str]:
        """One finished caller sentence in, one reviewed sentence out. A repeated request gets the same answer."""
        old = self._last.get(call_id)
        if old and old[:2] == (turns, text):
            return old[2]
        t = calls.SupportCall(call_id, self.desk, self.read).hear(text)
        out = {"say": t.say, "action": t.action}
        if t.action in ("submit", "final") and call_id in self.phone.waiting:
            out["playback_id"], out["say"] = self.phone.waiting.pop(call_id)
        if out["say"] and not lines.speakable(out["say"]):
            out["say"] = lines.ERRORS["fallback"][t.lang]
        self._last[call_id] = (turns, text, out)
        if len(self._last) > 2000:
            self._last.pop(next(iter(self._last)))
        return out
