# Incident runbook

Run commands on the gateway host with `GATEWAY_DB` set.

## Stop all bookings and tickets now

```powershell
.venv\Scripts\python -m boat_agent.admin stop-writes
```

Takes effect on the next write, with no restart. Callers can still check status. `allow-writes` undoes it.

## Which problem is it?

| Sign | First action | Then |
|---|---|---|
| A private detail was given before verification | Stop writes. Detach the number in Bolna. | Keep the audit rows. Tell the privacy owner. |
| A booking the caller did not approve | Stop writes | Compare the consent record in the ledger with the recording |
| Two bookings for one order | Stop writes | The ledger allows one per order, so look for another channel first |
| Unconfirmed bookings are building up | `admin unresolved` | Look each one up in the source system, then settle it |
| boAt service returns 401 or 403 | Rotate or restore the credential | Callers are never blamed. They are offered staff. |
| boAt service is down | Nothing to restart | The agent says so and offers staff. It does not invent tickets. |
| Audit log cannot be written | Free disk space, restart | New writes are refused until it can |
| Agent sounds wrong after a change | `bolna rollback --version <id> --apply` | Read back and make a test call |
| Transfers fail | Check the number and hours in the policy file | Tickets still exist. Call those customers back. |

## Settle an unconfirmed booking

Never submit it again. Find the order in the source system first.

```powershell
.venv\Scripts\python -m boat_agent.admin unresolved
```
```powershell
.venv\Scripts\python -m boat_agent.admin settle --id <id> --result confirmed --reference <number>
```

Use `--result rejected` only when the source system proves nothing was created.

## What to watch

Audit events: `alert_missing_session`, `alert_rate_limited`, `speech_blocked`, `turn_error`, `worker_error`, and any ledger row in `unknown` or `manual`. They are stored in the database. Connecting them to a pager is still to do.

## Back up, restore, retention

Copy the SQLite file with its `-wal` and `-shm` files, or use `sqlite3 <db> ".backup <file>"`. Sessions are deleted after six hours and audit rows after 30 days. Booking and ticket references are kept as proof. Restoring an old file can forget recent bookings, so stop writes first and compare with the source system.
