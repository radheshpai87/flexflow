"""
migrate.py
----------
One-time migration: import legacy sessions.json into the SQLite database.

Run once after upgrading:
    python migrate.py

Safe to run multiple times – skips sessions that are already in the DB
(matched by exact date string).
"""

import json
import os
import sys
import logging

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger("migrate")

# Must import after path is set up
import config
import database


def migrate_json_to_sqlite(json_path: str = config.LEGACY_JSON_PATH) -> int:
    """
    Read sessions from json_path, insert into the SQLite sessions table.
    Returns the count of sessions inserted.
    """
    if not os.path.exists(json_path):
        logger.info("No legacy sessions.json found at %s – nothing to migrate.", json_path)
        return 0

    with open(json_path) as f:
        try:
            legacy = json.load(f)
        except json.JSONDecodeError as e:
            logger.error("Cannot parse %s: %s", json_path, e)
            return 0

    if not isinstance(legacy, list) or len(legacy) == 0:
        logger.info("sessions.json is empty – nothing to migrate.")
        return 0

    database.init_db()

    # Collect existing dates to avoid duplicates
    existing = {s["date"] for s in database.load_sessions()}

    inserted = 0
    for rec in legacy:
        date = rec.get("date", "")
        if date in existing:
            logger.debug("Skipping duplicate date: %s", date)
            continue
        database.save_session(
            metrics={
                "total_reps":      rec.get("total_reps", 0),
                "best_angle":      rec.get("best_angle", 180.0),
                "stability_score": rec.get("stability_score", 0.0),
                "recovery_score":  rec.get("recovery_score", 0),
                "risk_flag":       rec.get("risk_flag", False),
            },
            patient_id=None,
            exercise_type="knee_flexion",
        )
        inserted += 1
        logger.info("Migrated session: %s (score=%s)", date, rec.get("recovery_score"))

    logger.info("Migration complete. %d session(s) inserted.", inserted)
    return inserted


if __name__ == "__main__":
    count = migrate_json_to_sqlite()
    sys.exit(0 if count >= 0 else 1)
