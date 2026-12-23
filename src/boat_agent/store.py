"""SQLite persistence: sessions, transaction ledger, webhook dedupe, audit and kill switch.

SQLite gives atomic uniqueness for one host. Several gateway hosts need a shared database first; see
docs/readiness.md.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from . import redact

MIGRATIONS = Path(__file__).resolve().parents[2] / "migrations"
LIVE = ("reserved", "dispatched", "confirmed", "unknown", "manual")
_NEXT = {
    "reserved": {"dispatched", "rejected"},
    "dispatched": {"confirmed", "rejected", "unknown"},
    "unknown": {"confirmed", "rejected", "manual"},
    "manual": {"confirmed", "rejected"},
}


class Store:
    def __init__(self, path: str, clock: Callable[[], float] = time.time, migrations: Path = MIGRATIONS) -> None:
        self.clock = clock
        self._lock = threading.RLock()
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None, timeout=10)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=FULL")
        self._migrate(migrations)

    audit_lost = False

    def _migrate(self, folder: Path) -> None:
        self._db.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name TEXT PRIMARY KEY, applied_at REAL NOT NULL)")
        done = {r[0] for r in self._db.execute("SELECT name FROM schema_migrations")}
        for f in sorted(folder.glob("*.sql")):
            if f.name not in done:
                stamp = f"INSERT INTO schema_migrations VALUES ('{f.name}', {self.clock()});"  # noqa: S608
                self._db.executescript(f"BEGIN IMMEDIATE;\n{f.read_text(encoding='utf-8')}\n{stamp}\nCOMMIT;")

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                yield self._db
            except BaseException:
                self._db.execute("ROLLBACK")
                raise
            self._db.execute("COMMIT")

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def ping(self) -> bool:
        with self._lock:
            return bool(self._db.execute("SELECT 1").fetchone())

    # sessions
    def load(self, call_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._db.execute("SELECT body FROM sessions WHERE call_id=?", (call_id,)).fetchone()
        return json.loads(row["body"]) if row else None

    def save(self, call_id: str, body: dict[str, Any]) -> None:
        with self.tx() as db:
            db.execute(
                "INSERT INTO sessions VALUES (?,?,?,0) ON CONFLICT(call_id) DO UPDATE SET body=excluded.body, updated_at=excluded.updated_at",
                (call_id, json.dumps(body, ensure_ascii=False), self.clock()),
            )

    def end_session(self, call_id: str) -> None:
        """Drop private dialogue state. Ledger rows needed for reconciliation stay."""
        with self.tx() as db:
            db.execute("DELETE FROM sessions WHERE call_id=?", (call_id,))

    def purge(self, session_ttl: float, audit_ttl: float) -> int:
        now = self.clock()
        with self.tx() as db:
            n = db.execute("DELETE FROM sessions WHERE updated_at < ?", (now - session_ttl,)).rowcount
            db.execute("DELETE FROM audit WHERE at < ?", (now - audit_ttl,))
            db.execute(
                "UPDATE actions SET payload='{}', result=NULL WHERE status IN ('confirmed','rejected') AND updated_at < ?",
                (now - audit_ttl,),
            )
        return n

    # ledger
    def reserve(self, *, tenant: str, kind: str, object_key: str, call_id: str, digest: str, payload: dict[str, Any],
                policy_version: str, consent: dict[str, Any]) -> tuple[dict[str, Any], bool]:  # fmt: skip
        """Atomically claim the business object. Returns (row, created)."""
        now = self.clock()
        with self.tx() as db:
            row = db.execute(
                f"SELECT * FROM actions WHERE tenant=? AND kind=? AND object_key=? AND status IN ({','.join('?' * len(LIVE))})",  # noqa: S608
                (tenant, kind, object_key, *LIVE),
            ).fetchone()
            if row:
                return dict(row), False
            aid = uuid.uuid4().hex
            db.execute(
                "INSERT INTO actions (id,tenant,kind,object_key,call_id,digest,payload,policy_version,consent,status,created_at,updated_at)"
                " VALUES (?,?,?,?,?,?,?,?,?,'reserved',?,?)",
                (aid, tenant, kind, object_key, call_id, digest, json.dumps(payload), policy_version, json.dumps(consent), now, now),
            )
            return dict(db.execute("SELECT * FROM actions WHERE id=?", (aid,)).fetchone()), True

    def advance(self, action_id: str, status: str, **values: Any) -> bool:
        """Compare-and-set along the allowed transitions. A late or duplicate event cannot roll state back."""
        allowed = [k for k, v in _NEXT.items() if status in v]
        cols = {k: json.dumps(v) if isinstance(v, dict) else v for k, v in values.items()}
        if not set(cols) <= {"reference", "result", "reason", "owner", "recovery_deadline"}:
            raise ValueError("unknown ledger column")
        sets = "".join(f", {k}=?" for k in cols)
        with self.tx() as db:
            cur = db.execute(
                f"UPDATE actions SET status=?, updated_at=?, attempts=attempts+?{sets} WHERE id=? AND status IN ({','.join('?' * len(allowed))})",  # noqa: S608
                (status, self.clock(), int(status == "dispatched"), *cols.values(), action_id, *allowed),
            )
            return cur.rowcount == 1

    def actions(self, *, call_id: str | None = None, object_key: str | None = None, status: tuple[str, ...] = ()) -> list[dict[str, Any]]:
        sql, args = "SELECT * FROM actions WHERE 1=1", list[Any]()
        if call_id is not None:
            sql, args = sql + " AND call_id=?", [*args, call_id]
        if object_key is not None:
            sql, args = sql + " AND object_key=?", [*args, object_key]
        if status:
            sql, args = sql + f" AND status IN ({','.join('?' * len(status))})", [*args, *status]
        with self._lock:
            return [dict(r) for r in self._db.execute(sql + " ORDER BY created_at, rowid", args)]

    # events
    def webhook(self, event_key: str, call_id: str, status: str, rank: int) -> bool:
        """Record once. An older status never overwrites a newer one."""
        now = self.clock()
        with self.tx() as db:
            if db.execute("INSERT OR IGNORE INTO webhook_events VALUES (?,?,?,?)", (event_key, call_id, rank, now)).rowcount == 0:
                return False
            db.execute(
                "INSERT INTO call_status VALUES (?,?,?,?) ON CONFLICT(call_id) DO UPDATE SET status=excluded.status, rank=excluded.rank,"
                " updated_at=excluded.updated_at WHERE excluded.rank >= call_status.rank",
                (call_id, status, rank, now),
            )
            return True

    def call_status(self, call_id: str) -> str | None:
        with self._lock:
            row = self._db.execute("SELECT status FROM call_status WHERE call_id=?", (call_id,)).fetchone()
        return row["status"] if row else None

    def request_no_contact(self, subject: str, call_id: str) -> None:
        with self.tx() as db:
            db.execute("INSERT OR IGNORE INTO contact_requests VALUES (?,?,'awaiting_owner',?)", (subject, call_id, self.clock()))

    def contact_requests(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(r) for r in self._db.execute("SELECT * FROM contact_requests")]

    def audit(self, call_id: str, event: str, **detail: Any) -> None:
        """A lost log never ends a call, but new bookings and tickets stop until logging works again."""
        row = (self.clock(), redact.ref(call_id), event, json.dumps(redact.fields(detail), ensure_ascii=False))
        try:
            self._write_audit(row)
            self.audit_lost = False
        except sqlite3.Error:
            self.audit_lost = True

    def _write_audit(self, row: tuple[Any, ...]) -> None:
        with self.tx() as db:
            db.execute("INSERT INTO audit (at,call_ref,event,detail) VALUES (?,?,?,?)", row)

    def audit_rows(self, call_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._db.execute("SELECT * FROM audit ORDER BY seq").fetchall()
        out = [dict(r) | {"detail": json.loads(r["detail"])} for r in rows]
        return [r for r in out if call_id is None or r["call_ref"] == redact.ref(call_id)]

    def set_flag(self, name: str, value: str) -> None:
        with self.tx() as db:
            db.execute("INSERT INTO flags VALUES (?,?,?) ON CONFLICT(name) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at", (name, value, self.clock()))

    def flag(self, name: str) -> str | None:
        with self._lock:
            row = self._db.execute("SELECT value FROM flags WHERE name=?", (name,)).fetchone()
        return row["value"] if row else None
