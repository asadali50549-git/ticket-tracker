dir
"""SQLite data-access layer.

Every function takes ``db_path`` explicitly, so tests can point it at a
temporary file and never touch the real ``tickets.db``. All SQL uses ``?``
placeholders (parameterized queries) - user input is never formatted into SQL.
"""
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterator, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    priority    TEXT NOT NULL DEFAULT 'medium',
    status      TEXT NOT NULL DEFAULT 'open',
    created_at  TEXT NOT NULL
)
"""


@contextmanager
def get_conn(db_path: str) -> Iterator[sqlite3.Connection]:
    """Open a connection, commit on success, roll back on error, always close."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: str) -> None:
    """Create the tickets table if it does not exist yet."""
    with get_conn(db_path) as conn:
        conn.execute(SCHEMA)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def create_ticket(
    db_path: str,
    title: str,
    description: str = "",
    priority: str = "medium",
    status: str = "open",
) -> dict:
    """Insert a ticket and return it (including its new id)."""
    with get_conn(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO tickets (title, description, priority, status, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (title, description, priority, status, _utc_now()),
        )
        row = conn.execute("SELECT * FROM tickets WHERE id = ?", (cur.lastrowid,)).fetchone()
    return dict(row)


def get_ticket(db_path: str, ticket_id: int) -> Optional[dict]:
    """Return one ticket, or None if the id does not exist."""
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
    return dict(row) if row else None


def list_tickets(
    db_path: str,
    status: Optional[str] = None,
    priority: Optional[str] = None,
) -> list[dict]:
    """Return tickets ordered by id, optionally filtered by status and/or priority."""
    query = "SELECT * FROM tickets"
    clauses, params = [], []
    if status is not None:
        clauses.append("status = ?")
        params.append(status)
    if priority is not None:
        clauses.append("priority = ?")
        params.append(priority)
    if clauses:  # clause text is hard-coded above; only the values are user input
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY id"
    with get_conn(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]


def update_ticket(
    db_path: str,
    ticket_id: int,
    status: Optional[str] = None,
    priority: Optional[str] = None,
) -> Optional[dict]:
    """Update status and/or priority of a ticket.

    Returns the updated ticket, or None if ``ticket_id`` does not exist
    (the API layer turns None into HTTP 404). Fields passed as None are left
    unchanged.
    """
    changes = {"status": status, "priority": priority}
    changes = {col: val for col, val in changes.items() if val is not None}
    if not changes:
        return get_ticket(db_path, ticket_id)

    # Column names come from the fixed dict above, never from user input.
    set_clause = ", ".join(f"{col} = ?" for col in changes)
    with get_conn(db_path) as conn:
        cur = conn.execute(
            f"UPDATE tickets SET {set_clause} WHERE id = ?",
            (*changes.values(), ticket_id),
        )
        if cur.rowcount == 0:
            return None
        row = conn.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
    return dict(row)


def delete_ticket(db_path: str, ticket_id: int) -> bool:
    """Delete a ticket. Returns True if a row was deleted, False if id not found."""
    with get_conn(db_path) as conn:
        cur = conn.execute("DELETE FROM tickets WHERE id = ?", (ticket_id,))
    return cur.rowcount > 0
