"""
storage.py
----------
Compatibility shim – delegates to database.py (SQLite).

The flat sessions.json implementation has been replaced by SQLite.
This module keeps the old API surface alive so that any external code
that still imports storage continues to work without modification.
"""

import logging

import database

logger = logging.getLogger(__name__)
logger.debug("storage.py: delegating to database.py (SQLite backend)")


def save_session(metrics: dict, patient_id: int | None = None) -> None:
    """Append a session record via the database module."""
    database.save_session(metrics, patient_id=patient_id)


def load_sessions(patient_id: int | None = None, limit: int = 200) -> list[dict]:
    """Return sessions as a list of dicts (newest last)."""
    rows = database.load_sessions(patient_id=patient_id, limit=limit)
    # Reverse so oldest is first (matches legacy JSON order)
    return list(reversed(rows))


def clear_sessions() -> None:
    """Delete all session rows (test helper only)."""
    with database.get_db() as conn:
        conn.execute("DELETE FROM sessions")
    logger.warning("storage.clear_sessions(): all sessions deleted from database")
