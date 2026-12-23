"""Drives the real gateway over its real HTTP endpoint, the way Bolna's custom-LLM mode does."""

from __future__ import annotations

import dataclasses
import json
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from boat_agent.app import create_app
from boat_agent.config import ROOT, Policy, Settings
from boat_agent.engine import Engine
from boat_agent.services import D2CHttp
from boat_agent.store import Store
from tests.simulator import TOKEN, Simulator

GATEWAY = "t" * 40
FROZEN = datetime(2026, 12, 23, 11, 0, tzinfo=ZoneInfo("Asia/Kolkata")).timestamp()
TRANSFER = [{"type": "function", "function": {"name": "transfer_call_support", "parameters": {}}}]


class Clock:
    def __init__(self, now: float = FROZEN) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


class World:
    """One gateway plus one isolated simulator."""

    def __init__(self, path: Path, *, sim: Simulator | None = None, clock: Clock | None = None, port: Any = None, interpreter: Any = None, **over: Any) -> None:
        self.sim, self.clock, self.path = sim or Simulator(), clock or Clock(), path
        base: dict[str, Any] = {
            "env": "local", "boat_base_url": "https://simulator.invalid/v1", "boat_token": TOKEN, "gateway_token": GATEWAY,
            "policy": Policy.load(ROOT / "config" / "policy.staging.json"), "db_path": str(path), "writes_enabled": True,
            "transfer_destination": "queue:test", "commit_hold_s": 0.0, "filler_after_s": 0.05,
        }  # fmt: skip
        self.cfg = Settings(**(base | over))
        self.store = Store(str(path), self.clock)
        self.engine = Engine(self.cfg, self.store, None, clock=self.clock, interpreter=interpreter)  # type: ignore[arg-type]
        self.engine.port = port or D2CHttp(self.cfg.boat_base_url or "", self.cfg.boat_token or "", today=self.engine.today, transport=self.sim.transport(), read_timeout=5)
        self.app = create_app(self.cfg, self.engine, worker=False)
        self.http = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app, client=("13.203.39.153", 1)), base_url="http://gateway", headers={"Authorization": f"Bearer {GATEWAY}"})

    def call(self, sid: str = "call-000001", **k: Any) -> Call:
        return Call(self, sid, **k)

    def restart(self) -> World:
        """A new process over the same database and the same upstream."""
        return World(self.path, sim=self.sim, clock=self.clock, **{f.name: getattr(self.cfg, f.name) for f in dataclasses.fields(self.cfg)})

    def actions(self, **k: Any) -> list[dict[str, Any]]:
        return self.store.actions(**k)

    def events(self, name: str) -> list[dict[str, Any]]:
        return [r["detail"] for r in self.store.audit_rows() if r["event"] == name]


class Call:
    def __init__(self, world: World, sid: str, *, transfer: bool = True, greeting: str = "Hi, how can I help?") -> None:
        self.w, self.sid, self.transfer = world, sid, transfer
        self.history: list[dict[str, str]] = [{"role": "assistant", "content": greeting}]
        self.said = ""
        self.pieces: list[str] = []
        self.transferred = False
        self.log: list[dict[str, Any]] = []

    @property
    def decision(self) -> str:
        return str([r for r in self.w.store.audit_rows(self.sid) if r["event"] == "reply"][-1]["detail"]["decision"])

    @property
    def state(self) -> dict[str, Any]:
        return self.w.store.load(self.sid) or {}

    def payload(self, text: str) -> dict[str, Any]:
        system = {"role": "system", "content": f"You are a phone assistant.\n[session call_sid={self.sid} execution_id=exec-{self.sid}]"}
        return {"model": "boat-gateway", "stream": True, "messages": [system, *self.history, {"role": "user", "content": text}], "tools": TRANSFER if self.transfer else []}

    async def raw(self, text: str) -> tuple[list[str], bool]:
        pieces, moved = [], False
        async with self.w.http.stream("POST", "/v1/chat/completions", json=self.payload(text)) as r:
            assert r.status_code == 200, r.status_code
            lines = [x async for x in r.aiter_lines()]
        assert lines[-2:] == ["data: [DONE]", ""] or lines[-1] == "data: [DONE]"
        for x in lines:
            if x.startswith("data: {"):
                d = json.loads(x[6:])["choices"][0]["delta"]
                if d.get("content"):
                    pieces.append(d["content"])
                moved |= "tool_calls" in d
        return pieces, moved

    async def say(self, text: str, *, wait: float = 30.0, heard: str | None = None) -> str:
        """One caller turn. `heard` overrides what the platform history shows of the agent's reply."""
        self.pieces, moved = await self.raw(text)
        self.said = "".join(self.pieces).strip()
        self.transferred |= moved
        self.history += [{"role": "user", "content": text}]
        if self.said:
            self.history += [{"role": "assistant", "content": self.said if heard is None else heard}]
        self.log.append({"caller": text, "agent": self.said, "decision": self.decision, "transfer": moved})
        self.w.clock.now += wait
        return self.said

    async def run(self, *turns: str) -> str:
        for t in turns:
            await self.say(t)
        return self.said
