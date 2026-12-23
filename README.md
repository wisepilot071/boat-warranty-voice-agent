# boAt warranty replacement voice agent

A voice agent on [Bolna](https://www.bolna.ai) that verifies a caller, checks the warranty, books a free replacement pickup or raises a ticket. English, Hindi and Hinglish.

Student case study for Mesa School of Business. It uses a mock API and mock customers. **Not affiliated with or endorsed by boAt.**

| What | Where |
|---|---|
| Pitch deck | [Open the 10 slides](https://wisepilot071.github.io/boat-warranty-voice-agent/pitch/) |
| System prompt used by the live agent | [bolna/deck/prompt.md](bolna/deck/prompt.md) |
| The six tool definitions, without the class key | [bolna/tools.contract.json](bolna/tools.contract.json) |
| Test log with tool calls from Bolna | [submission/test-log.md](submission/test-log.md) |
| Script that creates or updates the Bolna agent | [tools/deck_agent.py](tools/deck_agent.py) |
| Trained caller-intent model: code, data preparation, results | [training/](training/README.md), [report](training/reports/REPORT.md) |

**Results:** all 13 brief scenarios (16 calls) passed in Bolna text chat. Median reply 2.0 s, worst 11.0 s. Voice calls are not covered by these numbers.

**Different from the brief:** there is no live Transfer Call. The agent raises a ticket and says why. It is set to end the call after that, but the automatic hang-up is not confirmed in the final test runs.

The live agent runs on Bolna with Gemini. The rest of this repository is a stricter gateway with its own tests, and a separately trained intent model. Neither is connected to the live agent.

No keys are in this repository. Model files, recordings and the source dataset are left out.

---

# Gateway

A caller phones, proves who they are, describes a fault, and leaves with either a booked replacement pickup or a support ticket. Bolna handles the phone, speech and voice. This gateway is the agent's model endpoint and makes every decision.

**Status of the gateway:** built and tested in text against a simulator. It is not deployed. See [docs/operator-report.md](docs/operator-report.md).

```
Caller → Bolna (Sarvam speech to text) → this gateway → boAt services
Caller ← Bolna (Sarvam voice)          ←
```

## Set up

Needs Python 3.12+ and [uv](https://docs.astral.sh/uv/).

PowerShell:

```powershell
uv sync
.venv\Scripts\python -m pytest -n 6
```

Unix:

```bash
uv sync
.venv/bin/python -m pytest -n 6
```

If the folder path is very long on Windows, put the environment somewhere short before `uv sync`: `$env:UV_PROJECT_ENVIRONMENT = "C:\venvs\boat"`.

`tools/check.sh` runs lint, types and tests together. `python tools/coverage.py --check` rebuilds the checklist and fails if anything is missing or unexplained.

## Run the gateway

Variable names are in [.env.example](.env.example). Secrets are given by reference (`env:NAME` or `file:/path`), never as the value.

```powershell
$env:APP_ENV = "staging"
$env:GATEWAY_TOKEN_REF = "env:GATEWAY_TOKEN"   # GATEWAY_TOKEN: 32+ random characters, set from your secret manager
.venv\Scripts\python -m uvicorn boat_agent.app:create_app --factory --port 8080 --workers 1 --no-access-log
```

```bash
export APP_ENV=staging GATEWAY_TOKEN_REF=env:GATEWAY_TOKEN
.venv/bin/python -m uvicorn boat_agent.app:create_app --factory --port 8080 --workers 1 --no-access-log
```

`/healthz` says the process is alive. `/readyz` returns 503 until a business service is bound. Writes stay off until `ENABLE_LIVE_WRITES=true`. Always use one worker: calls live in memory and the ledger is one SQLite file.

`deploy/Dockerfile` builds the same service. It has not been built here, because Docker was not available.

## Bolna

```powershell
.venv\Scripts\python -m boat_agent.bolna create    # dry run, sends nothing
```

Creating, updating, rolling back and attaching a number are covered in [docs/agent-studio.md](docs/agent-studio.md).

## Where things are

| Path | What it is |
|---|---|
| `src/boat_agent/engine.py` | Call flow, consent, tickets and transfer |
| `src/boat_agent/understand.py`, `entities.py` | Intents, faults, numbers and dates in English, Hindi and Hinglish |
| `src/boat_agent/services.py` | Adapter for the six business operations |
| `src/boat_agent/store.py`, `ledger.py` | Sessions, write ledger, recovery |
| `src/boat_agent/speech.py` | Everything the agent can say |
| `src/boat_agent/bolna.py`, `admin.py` | Bolna and operator commands |
| `requirements.jsonl`, `coverage.csv` | One row per requirement, with status and evidence |
| `evidence/` | Raw observations, results, and a log of every recorded suite run |
| `docs/` | Readiness, runbook, runtime cards, policy, handoff, reports |
