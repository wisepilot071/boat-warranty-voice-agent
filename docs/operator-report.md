# Operator report

23 December 2026

**The agent is built and passes its text tests. It is not live, and it has not been proven on a phone.**

## Status of each connection

| Connection | Status |
|---|---|
| Bolna agent | Script ready and tested against a fake Bolna. No agent created. |
| Phone number | None provided |
| Speech in and out | Configured (Sarvam). Never heard. |
| boAt customer, order, warranty, pickup, booking and ticket services | Adapter works against a simulator. Not connected to boAt. |
| Transfer to staff | Built. No staffed number provided. |
| Claim and courier tracking | No service exists. The agent says it cannot see this. |

## Commands used

```
uv sync --frozen
bash tools/check.sh
python tools/journal.py 3
python tools/coverage.py --check
python -m uvicorn boat_agent.app:create_app --factory --port 18080 --workers 1
python -m boat_agent.bolna create
```

## Where the important rules live

| Rule | Code |
|---|---|
| Nothing private before verification | `engine.py`: `identify`, `_validate`; `speech.py`: `problems` |
| No booking without a clear yes to the full recap | `engine.py`: `consent`, `heard`; `understand.py`: `consent` |
| One booking per order, never sent twice | `store.py`: `reserve`; `ledger.py` |
| Ticket before transfer | `engine.py`: `ticket`, `hand_over` |
| No class or test host in production | `config.py`: `validate` |

Masked examples of a completed, corrected, refused and recovered call are in [traces.md](traces.md).

## Unresolved risks

| Risk | Owner |
|---|---|
| Speech recognition, interruptions, noise and voice quality are untested | Voice operations, to be named |
| The real boAt API may differ from the assignment contract | boAt engineering, to be named |
| A nearby person's clear "yes" would count, because Bolna does not separate speakers | Voice operations, to be named |
| Bolna does not confirm that the caller heard the recap | Voice operations, to be named |
| Understanding is rule-based, so unusual phrasing leads to an extra question or staff | Engineering |
| One server and one database file. If it stops, calls stop. | Engineering |
| Alerts are stored but reach nobody | Operations, to be named |
| Unconfirmed bookings need a person to settle them | `recovery-desk`, to be named |
| The Docker image has never been built | Engineering |
| Policy, brand wording, safety wording and data processing are unapproved | boAt, to be named |

What is needed next is listed in [readiness.md](readiness.md#needed-from-the-owner).
