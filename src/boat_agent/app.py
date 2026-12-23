"""HTTP surface: the OpenAI-compatible endpoint Bolna calls every turn, the event webhook and health."""

from __future__ import annotations

import asyncio
import hmac
import json
import os
import re
import time
from collections import OrderedDict, deque
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

from . import __version__, speech
from .config import Settings, load
from .engine import Engine
from .interpret import Interpreter
from .ledger import reconcile_all
from .services import BusinessPort, D2CHttp, Unbound
from .store import Store

MAX_BODY = 512_000
TRANSFER_TOOL = "transfer_call"
# Bolna's prompt editor pads variables with spaces.
_MARK = re.compile(r"\[session\s+call_sid=[ \t]*(\S*?)[ \t]+execution_id=[ \t]*(\S*?)[ \t]*\]")
_ID = re.compile(r"[A-Za-z0-9_.:@+-]{6,128}")
_RANK = {"scheduled": 0, "queued": 1, "initiated": 2, "ringing": 3, "in-progress": 4, "call-disconnected": 6, "transferred": 5}
_TERMINAL = {"completed", "call-disconnected", "no-answer", "busy", "failed", "canceled", "cancelled", "balance-low", "stopped", "error"}


def session_id(messages: list[dict[str, Any]]) -> str | None:
    """Identity comes only from the system message our own Bolna configuration supplies, never from speech."""
    first = messages[0] if messages else {}
    if first.get("role") != "system":
        return None
    m = _MARK.search(_text(first.get("content")))
    if not m:
        return None
    return next((v for v in m.groups() if _ID.fullmatch(v)), None)


def _text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(str(p.get("text", "")) for p in content if isinstance(p, dict))
    return ""


class RateLimit:
    def __init__(self, limit: int, window: float) -> None:
        self.limit, self.window = limit, window
        self._hits: OrderedDict[str, deque[float]] = OrderedDict()

    def ok(self, key: str) -> bool:
        now = time.monotonic()
        q = self._hits.setdefault(key, deque())
        self._hits.move_to_end(key)
        while len(self._hits) > 5000:
            self._hits.popitem(last=False)
        while q and now - q[0] > self.window:
            q.popleft()
        if len(q) >= self.limit:
            return False
        q.append(now)
        return True


def build_port(s: Settings, today: Any) -> BusinessPort:
    if s.boat_base_url and s.boat_token:
        return D2CHttp(s.boat_base_url, s.boat_token, today=today)
    return Unbound()


def create_app(settings: Settings | None = None, engine: Engine | None = None, *, worker: bool = True, support: Any = None) -> FastAPI:
    cfg = settings or load()
    if engine is None:
        store = Store(cfg.db_path)
        hint = Interpreter(cfg.llm_base_url, cfg.llm_key, cfg.llm_model) if cfg.llm_key else None
        engine = Engine(cfg, store, Unbound(), interpreter=hint)
        engine.port = build_port(cfg, engine.today)
    eng = engine
    if support is None and os.environ.get("SUPPORT_ROUTER_DIR"):
        from .support.service import Support

        folder = os.environ["SUPPORT_ROUTER_DIR"]
        db = os.environ.get("SUPPORT_DB", "var/support.db")
        support = Support.rules_only(db) if folder == "rules" else Support.open(Path(folder), os.environ.get("SUPPORT_ENCODER_DIR"), db)
    limiter = RateLimit(40, 60.0)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        async def loop() -> None:
            while True:
                try:
                    await reconcile_all(eng.store, eng.port)
                    eng.store.purge(session_ttl=6 * 3600, audit_ttl=30 * 86400)
                except Exception as e:  # the worker must survive one bad pass
                    eng.store.audit("worker", "worker_error", error=type(e).__name__)
                await asyncio.sleep(30)

        task = asyncio.create_task(loop()) if worker else None
        yield
        if task:
            task.cancel()
        await eng.drain()

    app = FastAPI(title="boAt voice gateway", version=__version__, docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)

    def authorise(request: Request) -> None:
        given = request.headers.get("authorization", "")
        if not hmac.compare_digest(given.encode(), f"Bearer {cfg.gateway_token}".encode()):
            raise HTTPException(401, "unauthorised")

    async def body(request: Request) -> dict[str, Any]:
        raw = b""
        async for part in request.stream():
            raw += part
            if len(raw) > MAX_BODY:
                raise HTTPException(413, "too large")
        try:
            out = json.loads(raw)
        except ValueError:
            raise HTTPException(400, "invalid JSON") from None
        if not isinstance(out, dict):
            raise HTTPException(400, "invalid JSON")
        return out

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "alive", "version": __version__}

    @app.get("/readyz")
    async def readyz() -> JSONResponse:
        checks = {"database": eng.store.ping(), "business_service_bound": not isinstance(eng.port, Unbound), "writes_enabled": eng.writes_allowed(),
                  "policy_approved": cfg.policy.approved, "transfer_configured": bool(cfg.transfer_destination)}  # fmt: skip
        return JSONResponse(checks, 200 if checks["database"] and checks["business_service_bound"] else 503)

    @app.get("/v1/models")
    async def models(request: Request) -> dict[str, Any]:
        authorise(request)
        return {"object": "list", "data": [{"id": i, "object": "model", "owned_by": "gateway"} for i in ("boat-gateway", *(["boat-support"] if support else []))]}

    @app.post("/v1/support/events")
    async def support_events(request: Request) -> dict[str, str]:
        """Authenticated audio events from the phone platform. Only the end of the exact final sentence ends a call."""
        authorise(request)
        b = await body(request)
        if support is None:
            raise HTTPException(503, "support flow is not configured")
        if not all(isinstance(b.get(k), str) for k in ("call_id", "kind")) or not _ID.fullmatch(b["call_id"]):
            raise HTTPException(422, "call_id and kind required")
        if b["kind"] == "call_ended":
            return {"result": await asyncio.to_thread(support.desk.ended, b["call_id"])}
        return {"result": await asyncio.to_thread(support.desk.playback, b["call_id"], b["kind"], str(b.get("playback_id", "")))}

    @app.post("/v1/chat/completions")
    async def chat(request: Request) -> Response:
        authorise(request)
        b = await body(request)
        messages = b.get("messages")
        if not isinstance(messages, list) or not all(isinstance(m, dict) for m in messages):
            raise HTTPException(400, "messages required")
        stream = bool(b.get("stream"))
        call = session_id(messages)
        fmt = b.get("response_format")
        if call is None and isinstance(fmt, dict) and fmt.get("type") in {"json_object", "json_schema"}:
            # Bolna's own end-of-call or voicemail check. This gateway never asks it to hang up.
            return _plain('{"hangup": "No"}', stream)
        if call is None:
            eng.store.audit("unknown", "alert_missing_session")
            return _plain(speech.T["no_session"][0], stream)
        if not limiter.ok(call):
            eng.store.audit(call, "alert_rate_limited")
            raise HTTPException(429, "too many turns", headers={"Retry-After": "5"})
        if support is not None and b.get("model") == "boat-support":
            said_by = [_text(m.get("content")) for m in messages if m.get("role") == "user"]
            out = await asyncio.to_thread(support.reply, call, len(said_by), said_by[-1]) if said_by else {"say": ""}
            return _plain(out["say"], stream, {k: v for k, v in out.items() if k in ("action", "playback_id")})
        history = [{"role": str(m.get("role")), "content": _text(m.get("content"))} for m in messages if m.get("role") in {"user", "assistant"}]
        names = [str((t.get("function") or {}).get("name", "")) for t in b.get("tools") or [] if isinstance(t, dict)]
        tool = next((n for n in names if n.startswith(TRANSFER_TOOL)), None)
        chunks = eng.turn(call, history, can_transfer=tool is not None)
        if stream:
            return StreamingResponse(_sse(chunks, tool, call), media_type="text/event-stream", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
        said, moved = "", False
        async for c in chunks:
            said, moved = said + c.text, moved or c.kind == "transfer"
        msg: dict[str, Any] = {"role": "assistant", "content": said.strip()}
        if moved and tool:
            msg["tool_calls"] = [_tool(tool, call)]
        return JSONResponse(_envelope("chat.completion", [{"index": 0, "message": msg, "finish_reason": "tool_calls" if moved else "stop"}]))

    @app.post("/webhooks/bolna")
    async def webhook(request: Request) -> dict[str, bool]:
        ip = request.client.host if request.client else ""
        if cfg.trusted_proxy:
            ip = request.headers.get("x-forwarded-for", "").split(",")[-1].strip()
        if ip not in cfg.webhook_ips:
            raise HTTPException(403, "forbidden")
        b = await body(request)
        ref, status = b.get("id"), b.get("status")
        if not isinstance(ref, str) or not _ID.fullmatch(ref) or not isinstance(status, str) or len(status) > 40:
            raise HTTPException(422, "id and status required")
        tel = b.get("telephony_data") if isinstance(b.get("telephony_data"), dict) else {}
        call = (tel or {}).get("provider_call_id")
        call = call if isinstance(call, str) and _ID.fullmatch(call) else ref
        moved = b.get("termination_reason") == "call_transferred"
        rank = 7 if status in _TERMINAL else _RANK.get(status, 0)
        fresh = eng.store.webhook(f"{ref}:{status}", call, "transferred" if moved else status, rank)
        if fresh and status in _TERMINAL:
            eng.call_ended(call)
            eng.call_ended(ref)
        return {"accepted": fresh}

    return app


def _envelope(kind: str, choices: list[dict[str, Any]]) -> dict[str, Any]:
    return {"id": "chatcmpl-gateway", "object": kind, "created": int(time.time()), "model": "boat-gateway", "choices": choices}


def _tool(name: str, call: str) -> dict[str, Any]:
    """The destination is fixed in the Bolna tool configuration. Speech can never supply a number."""
    return {"index": 0, "id": "call_transfer", "type": "function", "function": {"name": name, "arguments": json.dumps({"call_sid": call})}}


def _data(delta: dict[str, Any], finish: str | None = None) -> str:
    return f"data: {json.dumps(_envelope('chat.completion.chunk', [{'index': 0, 'delta': delta, 'finish_reason': finish}]), ensure_ascii=False)}\n\n"


async def _sse(chunks: Any, tool: str | None, call: str) -> AsyncIterator[str]:
    yield _data({"role": "assistant", "content": ""})
    finish = "stop"
    try:
        async for c in chunks:
            if c.kind == "say":
                yield _data({"content": c.text})
            elif tool:
                finish = "tool_calls"
                yield _data({"tool_calls": [_tool(tool, call)]})
    finally:
        await chunks.aclose()
    yield _data({}, finish)
    yield "data: [DONE]\n\n"


def _plain(text: str, stream: bool, about: dict[str, str] | None = None) -> Response:
    """Control data travels beside the message, never inside the words that are spoken."""
    if not stream:
        return JSONResponse(_envelope("chat.completion", [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}]) | ({"support": about} if about else {}))
    return Response(_data({"role": "assistant", "content": text}) + _data({}, "stop") + "data: [DONE]\n\n", media_type="text/event-stream")
