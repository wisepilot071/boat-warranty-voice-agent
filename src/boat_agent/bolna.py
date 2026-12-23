"""Build, create, update, read back and roll back the Bolna agent. Every command is a dry run unless --apply is given
and the matching ENABLE_* flag is on. No command places a call, buys anything or touches an agent it was not pointed at."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

from .config import _DENY_HOST, _DENY_PART, ROOT, ConfigError, Policy, _flag

API = "https://api.bolna.ai"
FLAGS = {"create": "ENABLE_BOLNA_CREATE", "update": "ENABLE_BOLNA_UPDATE", "rollback": "ENABLE_BOLNA_UPDATE", "attach": "ENABLE_BOLNA_CALLS"}
_UUID = re.compile(r"[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")
_PHONE = re.compile(r"\+[1-9]\d{7,14}")
_PRIVATE = re.compile(r"token|secret|api_key|authorization|call_transfer_number|webhook_url|base_url|phone", re.I)


def prompt(policy: Policy) -> str:
    return (ROOT / "bolna" / "prompt.md").read_text(encoding="utf-8").replace("{agent_name}", policy.agent_name).strip()


def welcome(policy: Policy) -> str:
    if policy.approved and policy.brand_name:
        return f"Hi, I'm {policy.agent_name}, {policy.brand_name}'s AI support assistant. How can I help?"
    return f"Hi, I'm {policy.agent_name}, an AI support assistant on a private test line. How can I help?"


def build(env: Mapping[str, str], policy: Policy) -> dict[str, Any]:
    """One full agent payload. Nothing secret is in it: the gateway key is stored once in Bolna's Custom LLM screen."""
    live = env.get("APP_ENV") == "production"
    public = (env.get("GATEWAY_PUBLIC_URL") or "").rstrip("/")
    u = urlsplit(public)
    host = (u.hostname or "").lower()
    problems = []
    if u.scheme != "https" or not host or u.query or u.username or host in _DENY_HOST:
        problems.append("GATEWAY_PUBLIC_URL must be a public https address")
    elif live and any(p in host for p in _DENY_PART):
        problems.append("production gateway is on a tunnel or fixture host")
    if live and not (policy.approved and policy.brand_name):
        problems.append("production needs an approved policy with a brand name")
    dest = env.get("TRANSFER_DESTINATION") or ""
    if dest and not _PHONE.fullmatch(dest):
        problems.append("TRANSFER_DESTINATION must be in +<country><number> form")
    if live and not dest:
        problems.append("production needs a staffed TRANSFER_DESTINATION")
    if problems:
        raise ConfigError("; ".join(problems))
    transfer = {
        "tools": [{"name": "transfer_call", "key": "transfer_call", "description": "Requested only by the support gateway after a ticket is on record.",
                   "parameters": {"type": "object", "properties": {"call_sid": {"type": "string", "description": "unique call id"}}, "required": ["call_sid"]}}],
        "tools_params": {"transfer_call": {"method": "POST", "url": None, "api_token": None,
                                           "param": json.dumps({"call_transfer_number": dest, "call_sid": "%(call_sid)s"})}},
    }  # fmt: skip
    carrier = env.get("TELEPHONY_PROVIDER") or "plivo"
    io = {"provider": carrier, "format": "linear16" if carrier == "trunk" else "wav"}
    # One Hindi recogniser and one Hindi voice carry English, Hindi and Hinglish, so a language change loses no state.
    tools_config = {
        "llm_agent": {"agent_type": "simple_llm_agent", "agent_flow_type": "streaming",
                      "llm_config": {"provider": "custom", "model": "boat-gateway", "base_url": f"{public}/v1", "family": "gateway", "max_tokens": 300, "temperature": 0.2}},
        "transcriber": {"provider": "sarvam", "model": "saaras:v4", "language": "hi", "stream": True, "endpointing": 300, "vad_prefix_padding_ms": 400,
                        "keywords": "boAt,Airdopes,Rockerz,Stone,replacement,warranty,pickup,pincode",
                        "context": "Phone support for headphones and speakers. Callers mix Hindi and English and read out mobile numbers, six-digit pincodes and dates."},
        "synthesizer": {"provider": "sarvam", "provider_config": {"voice": "Priya", "voice_id": "priya", "model": "bulbul:v3", "language": "hi", "speed": 1.0},
                        "stream": True, "caching": False, "buffer_size": 250, "audio_format": "wav"},
        "input": io, "output": io, "api_tools": transfer if dest else None,
    }  # fmt: skip
    task_config = {
        "hangup_after_silence": 30, "hangup_after_LLMCall": False, "incremental_delay": 400, "number_of_words_for_interruption": 1, "backchanneling": False,
        "ambient_noise": False, "call_terminate": 600, "check_if_user_online": True, "trigger_user_online_message_after": 12,
        "check_user_online_message": {"en": "Are you still there?", "hi": "क्या आप लाइन पर हैं?"}, "voicemail": False, "dtmf_enabled": True, "welcome_message_delay": 300,
        "call_hangup_message": {"en": "I'll end the call now. Please call again if you need help.", "hi": "मैं अभी call बंद कर रही हूँ। ज़रूरत हो तो दोबारा call कीजिए।"},
    }  # fmt: skip
    name = f"{policy.brand_name or 'Support'} warranty agent ({env.get('APP_ENV') or 'staging'})"
    return {
        "agent_config": {
            "agent_name": name, "agent_type": "other", "agent_welcome_message": welcome(policy), "webhook_url": f"{public}/webhooks/bolna", "call_summary_enabled": False,
            "tasks": [{"task_type": "conversation", "toolchain": {"execution": "sequential", "pipelines": [["transcriber", "llm", "synthesizer"]]},
                       "tools_config": tools_config, "task_config": task_config}],
        },
        "agent_prompts": {"task_1": {"system_prompt": prompt(policy)}},
    }  # fmt: skip


def redacted(v: Any, key: str = "") -> Any:
    if isinstance(v, dict):
        return {k: redacted(x, k) for k, x in v.items()}
    if isinstance(v, list):
        return [redacted(x, key) for x in v]
    if isinstance(v, str) and v:
        if _PRIVATE.search(key):
            return "<redacted>"
        return re.sub(r"\+?\d[\d -]{8,}\d", "<number>", v)
    return v


def flatten(v: Any, path: str = "") -> dict[str, Any]:
    if isinstance(v, dict) and v:
        return {k: x for a, b in v.items() for k, x in flatten(b, f"{path}.{a}" if path else a).items()}
    if isinstance(v, list) and v:
        return {k: x for i, b in enumerate(v) for k, x in flatten(b, f"{path}[{i}]").items()}
    return {path: v}


def diff(want: dict[str, Any], have: dict[str, Any]) -> list[tuple[str, Any, Any]]:
    """Fields we set that the platform does not hold with the same value. Platform-added defaults are ignored."""
    flat, theirs = flatten(comparable(want)), flatten(comparable(have))
    return [(k, theirs.get(k, "<absent>"), v) for k, v in flat.items() if v is not None and theirs.get(k, "<absent>") != v]


def comparable(p: dict[str, Any]) -> dict[str, Any]:
    c = p.get("agent_config", p)
    return {**{k: c.get(k) for k in ("agent_name", "agent_welcome_message", "webhook_url", "tasks")}, "agent_prompts": p.get("agent_prompts")}


class Client:
    def __init__(self, key: str, transport: httpx.BaseTransport | None = None) -> None:
        self._h = httpx.Client(base_url=API, headers={"Authorization": f"Bearer {key}"}, timeout=20, transport=transport, follow_redirects=False)

    def call(self, method: str, path: str, body: Any = None) -> Any:
        r = self._h.request(method, path, json=body)
        if r.status_code >= 300:  # never echo the response: it can contain configuration
            raise ConfigError(f"Bolna answered HTTP {r.status_code} to {method} {path}. Nothing was retried.")
        return r.json() if r.content else {}


def _agent_id(env: Mapping[str, str]) -> str:
    v = env.get("BOLNA_AGENT_ID") or ""
    if not _UUID.fullmatch(v):
        raise ConfigError("BOLNA_AGENT_ID must name the one agent to change")
    return v


def _gate(cmd: str, env: Mapping[str, str], apply: bool) -> bool:
    if not apply:
        print(f"Dry run. Nothing was sent. To {cmd} for real, set {FLAGS[cmd]}=true and add --apply.")
        return False
    if not _flag(env.get(FLAGS[cmd])):
        raise ConfigError(f"{FLAGS[cmd]} is off")
    if not env.get("BOLNA_API_KEY"):
        raise ConfigError("BOLNA_API_KEY is not set")
    return True


def _live_version(api: Client, agent: str) -> str | None:
    rows = api.call("GET", f"/v2/agent/{agent}/versions")
    rows = rows if isinstance(rows, list) else next((v for v in rows.values() if isinstance(v, list)), [])
    return next((r["id"] for r in rows if r.get("is_current")), None)


def _show(v: Any) -> None:
    print(json.dumps(redacted(v), indent=2, ensure_ascii=False))


def _verify(api: Client, agent: str, want: dict[str, Any]) -> int:
    left = diff(want, api.call("GET", f"/v2/agent/{agent}"))
    for k, a, b in left:
        print(f"  read-back differs at {k}: {redacted(a, k)} instead of {redacted(b, k)}")
    print("Read-back matches." if not left else f"{len(left)} fields differ. Do not send traffic to this agent.")
    return 1 if left else 0


def main(argv: list[str] | None = None, env: Mapping[str, str] | None = None, transport: httpx.BaseTransport | None = None) -> int:
    e = os.environ if env is None else env
    p = argparse.ArgumentParser(prog="python -m boat_agent.bolna", description=__doc__)
    p.add_argument("command", choices=["render", "create", "update", "readback", "rollback", "attach"])
    p.add_argument("--apply", action="store_true")
    p.add_argument("--expect-name", help="update only: the agent's current name, so an unrelated agent is never overwritten")
    p.add_argument("--version", help="rollback only: version id printed by the last update")
    p.add_argument("--phone-number-id", help="attach only: Bolna phone number id for inbound calls")
    a = p.parse_args(argv)
    try:
        if e.get("APP_ENV", "staging") not in {"local", "staging", "production"}:
            raise ConfigError("APP_ENV must be local, staging or production")
        name = "production" if e.get("APP_ENV") == "production" else "staging"
        policy = Policy.load(Path(e.get("POLICY_FILE") or ROOT / "config" / f"policy.{name}.json"))
        cmd = a.command
        if cmd in {"render", "create", "update", "readback"}:
            want = build(e, policy)
        if cmd == "render":
            _show(want)
            return 0
        if cmd == "create":
            if not _gate(cmd, e, a.apply):
                _show(want)
                return 0
            api = Client(e["BOLNA_API_KEY"], transport)
            made = api.call("POST", "/v2/agent", want)
            print(f"Created draft agent {made['agent_id']}, version {made.get('version_id')}. No number is attached.")
            return _verify(api, made["agent_id"], want)
        agent = _agent_id(e)
        if cmd == "readback":
            if not e.get("BOLNA_API_KEY"):
                raise ConfigError("BOLNA_API_KEY is not set")
            return _verify(Client(e["BOLNA_API_KEY"], transport), agent, want)
        if cmd == "update":
            if not e.get("BOLNA_API_KEY"):
                raise ConfigError("BOLNA_API_KEY is not set. Even the dry run reads the agent first to show the difference")
            api = Client(e["BOLNA_API_KEY"], transport)
            have = api.call("GET", f"/v2/agent/{agent}")
            if a.expect_name != have.get("agent_name"):
                raise ConfigError("--expect-name does not match this agent's current name, so it may be an unrelated agent")
            changes = diff(want, have)
            for k, old, new in changes:
                print(f"  {k}: {redacted(old, k)} -> {redacted(new, k)}")
            print(f"{len(changes)} changes.")
            if not changes or not _gate(cmd, e, a.apply):
                return 0
            before = _live_version(api, agent)
            if not before:
                raise ConfigError("no live version found, so this update could not be rolled back")
            folder = ROOT / "var" / "bolna-backups"
            folder.mkdir(parents=True, exist_ok=True)
            backup = folder / f"{agent}-{datetime.now().strftime('%Y%m%dT%H%M%S')}.redacted.json"
            backup.write_text(json.dumps({"version_id": before, "config": redacted(have)}, indent=2, ensure_ascii=False), encoding="utf-8")
            print(f"Redacted backup written. Roll back with: python -m boat_agent.bolna rollback --version {before} --apply")
            api.call("PUT", f"/v2/agent/{agent}", want)
            return _verify(api, agent, want)
        if cmd == "rollback":
            if not a.version or not _UUID.fullmatch(a.version):
                raise ConfigError("--version is required")
            if not _gate(cmd, e, a.apply):
                return 0
            api = Client(e["BOLNA_API_KEY"], transport)
            api.call("POST", f"/v2/agent/{agent}/versions/{a.version}/set_current")
            ok = _live_version(api, agent) == a.version
            print("The earlier version is live again." if ok else "Could not confirm the rollback. Check the agent in the dashboard before taking calls.")
            return 0 if ok else 1
        if not a.phone_number_id:
            raise ConfigError("--phone-number-id is required")
        if not _gate(cmd, e, a.apply):
            return 0
        Client(e["BOLNA_API_KEY"], transport).call("POST", "/inbound/setup", {"agent_id": agent, "phone_number_id": a.phone_number_id})
        print("The number now answers with this agent.")
        return 0
    except (ConfigError, httpx.HTTPError) as err:
        print(f"Stopped: {err if isinstance(err, ConfigError) else type(err).__name__ + '. The outcome is unknown, so read the agent back before trying again.'}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
