"""Create the assignment agent in Bolna exactly as the class deck describes: six tools inside Bolna.
Live transfer is left out by the owner's choice. The agent raises a ticket, states the reason and ends the call.

python tools/deck_agent.py check   compare the prompt and tools with the deck, send nothing
python tools/deck_agent.py setup   ask for the Bolna key, then create the agent, or update the one made earlier

The class address and class key are read from the deck when it runs. They are never written to this project.
"""

from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path
from typing import Any

import httpx
from pypdf import PdfReader

from boat_agent.bolna import API, _verify, build
from boat_agent.config import Policy

ROOT = Path(__file__).parents[1]
DECK = Path.home() / "Downloads" / "voice-ai-mesa-final-assignment-boAt-warranty-replacement.pdf"
NAME = "boAt warranty replacement agent"
STATE = ROOT / "var" / "deck-agent-id.txt"
WELCOME = "Hi, this is Asha, boAt's AI support assistant. How can I help you today?"

HANGUP = (
    "Decide if the call is finished. Answer yes only in one of two cases. "
    "1. The assistant has read out a ticket number and then said it is transferring the case or the call for a reason. "
    "2. The caller has clearly said goodbye, or said they need nothing else, and no question from the assistant is waiting for an answer. "
    "Answer no in every other case: the caller is thinking, silent, says okay or thank you in the middle of a task, asks for a person, is angry, or a booking, ticket or question is still open."
)


def squash(s: str) -> str:
    return re.sub(r"\s+", "", s)


def deck() -> tuple[str, str, str]:
    text = "\n".join(p.extract_text() or "" for p in PdfReader(DECK).pages)
    urls = set(re.findall(r"https://[a-z0-9.\-]+\.railway\.app/v1", text))
    keys = set(re.findall(r"Bearer ([A-Za-z0-9_\-]{12,})", text))
    if len(urls) != 1 or len(keys) != 1:
        raise SystemExit("The deck's address or class key could not be read clearly.")
    return text, urls.pop(), keys.pop()


def tools(url: str, key: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = json.loads((ROOT / "bolna" / "tools.contract.json").read_text(encoding="utf-8"))
    for t in out:
        t["value"]["url"] = t["value"]["url"].replace("{BOAT_API_BASE_URL}", url)
        t["value"]["api_token"] = f"Bearer {key}"
    return out


def check() -> int:
    """Every name, description, message, parameter and address must appear in the deck's own tool JSON."""
    text, url, key = deck()
    flat, bad = squash(text), 0
    for t in tools(url, key):
        block = flat[flat.index(squash(f'Paste into Bolna: {t["name"]}')) :]
        block = block[: block.index('"headers":{}')]
        want = [t["name"], t["description"], t["pre_call_message"], t["value"]["url"], t["value"]["api_token"], f'"method":"{t["value"]["method"]}"', *t["value"]["param"].values()]
        want += [p["description"] for p in t["parameters"]["properties"].values()] + [json.dumps(t["parameters"]["required"])]
        miss = [w for w in want if squash(w) not in block]
        bad += len(miss)
        print(f"{'ok  ' if not miss else 'DIFF'} {t['name']}: {len(want) - len(miss)} of {len(want)} parts match the deck")
        for m in miss:
            print("     not in deck:", m.replace(key, "[class key]")[:90])
    prompt = (ROOT / "bolna" / "deck" / "prompt.md").read_text(encoding="utf-8")
    codes = ["damaged_on_arrival", "wrong_item", "refund_request", "angry_customer", "no_sound", "not_charging", "bluetooth_pairing", "battery_drain", "physical_damage", "water_damage",
             "CUSTOMER_NOT_FOUND", "REPLACEMENT_EXISTS", "SLOT_NOT_AVAILABLE", "NOT_ELIGIBLE", "PICKUP_NOT_AVAILABLE", "warranty_expired", "not_covered", "not_delivered", "serviceable"]  # fmt: skip
    gone = [c for c in codes if c not in prompt]
    print(f"{'ok  ' if not gone else 'DIFF'} prompt covers {len(codes) - len(gone)} of {len(codes)} deck codes, {len(prompt.split())} words")
    return int(bool(bad or gone))


def payload() -> dict[str, Any]:
    _, url, key = deck()
    base = build({"APP_ENV": "staging", "GATEWAY_PUBLIC_URL": "https://unused.example.org", "TELEPHONY_PROVIDER": "vobiz"}, Policy.load(ROOT / "config" / "policy.staging.json"))
    p = copy.deepcopy(base)
    cfg = p["agent_config"]
    cfg["agent_name"], cfg["agent_welcome_message"] = NAME, WELCOME
    del cfg["webhook_url"]
    task = cfg["tasks"][0]
    task["tools_config"]["llm_agent"]["llm_config"] = {"provider": "google", "model": "gemini-3.1-flash-lite", "max_tokens": 300, "temperature": 0.2}
    ours = tools(url, key)
    # The deck's examples are Aditi's real details, and the model used them as if the caller had said them.
    props = ours[0]["parameters"]["properties"]
    props["phone"]["description"] = "The 10-digit mobile number the caller said in this call, digits only. Never fill this in yourself."
    props["pincode"]["description"] = "The 6-digit delivery pincode the caller said in this call, digits only. If the caller has not said it yet, do not call this tool. Ask for it."
    listed = [{k: t[k] for k in ("name", "description", "pre_call_message", "parameters", "key")} for t in ours]
    params: dict[str, Any] = {t["name"]: t["value"] for t in ours}
    task["tools_config"]["api_tools"] = {"tools": listed, "tools_params": params}
    # No live transfer, by the owner's choice: the agent raises a ticket, says why, and Bolna ends the call.
    task["task_config"] |= {"hangup_after_LLMCall": True, "call_cancellation_prompt": HANGUP, "call_hangup_message": {"en": "Goodbye.", "hi": "नमस्ते।"}}
    p["agent_prompts"] = {"task_1": {"system_prompt": (ROOT / "bolna" / "deck" / "prompt.md").read_text(encoding="utf-8").strip()}}
    return p


class Api:
    def __init__(self, key: str) -> None:
        self._h = httpx.Client(base_url=API, headers={"Authorization": f"Bearer {key}"}, timeout=30)

    def call(self, method: str, path: str, body: Any = None) -> Any:
        r = self._h.request(method, path, json=body)
        if r.status_code in {401, 403}:
            raise SystemExit("Bolna did not accept that key. Create a new one under Developers > API Keys, copy it, and run this again.")
        if r.status_code >= 300:
            why = r.json().get("message", "") if "json" in r.headers.get("content-type", "") else ""
            raise SystemExit(f"Bolna refused ({r.status_code}): {re.sub(r'Bearer [^ ]+', '[key]', str(why))[:400]}")
        return r.json() if r.content else {}


def saved_key() -> str:
    env = ROOT / ".env"
    m = re.search(r"^BOLNA_API_KEY=\s*[\"']?(bn-[A-Za-z0-9]{20,})", env.read_text(encoding="utf-8"), re.M) if env.exists() else None
    return m[1] if m else ""


def ask() -> str:
    """A small window, because terminals often refuse a pasted secret. Nothing typed here is printed."""
    import tkinter as tk

    got = [""]
    w = tk.Tk()
    w.title("Create Bolna agent")
    w.attributes("-topmost", True)
    f = tk.Frame(w, padx=24, pady=18)
    f.pack()
    big = ("Segoe UI", 12)
    tk.Label(f, text="Bolna API key (starts with bn-)", font=big).pack(anchor="w")
    k = tk.Entry(f, width=46, show="\u2022", font=big)
    k.pack(pady=(4, 2))

    def paste() -> None:
        try:
            text = w.clipboard_get().strip()
        except tk.TclError:
            text = ""
        k.delete(0, "end")
        k.insert(0, text)

    tk.Button(f, text="Paste key", font=big, command=paste).pack(anchor="w", pady=(2, 14))
    note = tk.Label(f, text="", fg="#b00020", font=big)
    note.pack(anchor="w")

    def go() -> None:
        key = k.get().strip()
        if not re.fullmatch(r"bn-[A-Za-z0-9]{20,}", key):
            note.config(text="That is not a Bolna key. It starts with bn-")
        else:
            got[0] = key
            w.destroy()

    tk.Button(f, text="Create agent", font=big, bg="#2563eb", fg="white", command=go).pack(anchor="e")

    def watch() -> None:  # a key saved in .env works just as well as one pasted here
        if key := saved_key():
            got[0] = key
            w.destroy()
        else:
            w.after(1000, watch)

    watch()
    if not got[0]:
        k.focus_force()
        w.mainloop()
    return got[0]


def setup() -> int:
    if check():
        print("Stopped: the tools do not match the deck.")
        return 1
    key = saved_key() or ask()
    if not key:
        print("Closed without creating anything.")
        return 1
    api, want = Api(key), payload()
    mine = {a["id"]: a.get("agent_name") for a in api.call("GET", "/v2/agent/all")}
    old = STATE.read_text().strip() if STATE.exists() else ""
    if old in mine:
        api.call("PUT", f"/v2/agent/{old}", want)
        agent = old
        print("Updated the agent made earlier.")
    else:
        agent = api.call("POST", "/v2/agent", want)["agent_id"]
        STATE.parent.mkdir(exist_ok=True)
        STATE.write_text(agent)
        print("Created a new agent. Your other agents were not changed.")
    env = ROOT / ".env"
    rest = [x for x in env.read_text(encoding="utf-8").splitlines() if x and not x.startswith(("BOLNA_API_KEY=", "BOLNA_AGENT_ID=", "#"))] if env.exists() else []
    env.write_text("\n".join(["# Private. Ignored by git.", f"BOLNA_API_KEY={key}", f"BOLNA_AGENT_ID={agent}", *rest]) + "\n", encoding="utf-8")
    code = _verify(api, agent, want)  # type: ignore[arg-type]
    print(f"\nAgent ID: {agent}\nOpen it: https://platform.bolna.ai/agent/{agent}\nThe key is saved in .env. You can close this window.")
    return code


if __name__ == "__main__":
    raise SystemExit(setup() if sys.argv[1:] == ["setup"] else check())
