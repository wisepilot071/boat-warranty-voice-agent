"""Phrasings written after the rules, first run unseen. Now a fixed regression set."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tests.helpers import books, login, recap, run

P = json.loads((Path(__file__).parent / "data" / "phrases.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("part", range(4))
def test_nothing_unclear_books(make: Any, covers: Any, part: int) -> None:
    async def go() -> None:
        booked = []
        for text in P["not_consent"][part::4]:
            w = make()
            c = await recap(w.call())
            await c.say(text)
            booked += [text] if books(w) else []
        assert booked == []
        covers("RISK-1")

    run(go())


@pytest.mark.parametrize("part", range(2))
def test_plain_agreement_books_once(make: Any, part: int) -> None:
    async def go() -> None:
        for text in P["consent"][part::2]:
            w = make()
            c = await recap(w.call())
            await c.say(text)
            assert books(w) == 1, (text, c.said)

    run(go())


@pytest.mark.parametrize("issue", P["faults"])
def test_a_fault_is_right_or_asked_about(make: Any, issue: str) -> None:
    async def go() -> None:
        asked = []
        for text in P["faults"][issue]:
            w = make()
            await login(w.call(), "9200000302", text)
            got = [x["issue"] for x in w.sim.calls("warranty")]
            assert got in ([], [issue]), (text, got)
            asked += [] if got else [text]
        assert len(asked) <= 1, asked

    run(go())
