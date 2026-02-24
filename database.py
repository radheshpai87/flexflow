"""
database.py
-----------
SQLite persistence layer using the stdlib sqlite3 module.
Schema:
  patients  – one row per patient
  sessions  – one row per rehab session (FK → patients)
  users     – login accounts for the dashboard (doctors / admins)

On first import, creates the database file and tables if they don't exist.
Thread-safe: every call opens its own connection (check_same_thread=False is
set, but we create short-lived connections per operation to be safe in the
Flask multi-threaded context).
"""

import os
import sqlite3
import hashlib
import secrets
import logging
from datetime import datetime
from contextlib import contextmanager

import config

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Bootstrap
# ---------------------------------------------------------------------------

def _ensure_data_dir() -> None:
    os.makedirs(os.path.dirname(config.DATABASE_PATH), exist_ok=True)


def _get_connection() -> sqlite3.Connection:
    _ensure_data_dir()
    conn = sqlite3.connect(config.DATABASE_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")   # safe for concurrent readers
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def get_db():
    """Context manager: yields an open connection, commits or rolls back."""
    conn = _get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create tables if they don't exist yet."""
    _ensure_data_dir()
    with get_db() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS patients (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            name            TEXT    NOT NULL,
            dob             TEXT,
            affected_side   TEXT    NOT NULL DEFAULT 'RIGHT',
            assigned_doctor TEXT,
            notes           TEXT,
            pin_hash        TEXT,
            created_at      TEXT    NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS sessions (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id      INTEGER REFERENCES patients(id) ON DELETE SET NULL,
            date            TEXT    NOT NULL DEFAULT (datetime('now')),
            exercise_type   TEXT    NOT NULL DEFAULT 'knee_flexion',
            total_reps      INTEGER NOT NULL DEFAULT 0,
            best_angle      REAL    NOT NULL DEFAULT 180.0,
            stability_score REAL    NOT NULL DEFAULT 0.0,
            recovery_score  INTEGER NOT NULL DEFAULT 0,
            risk_flag         INTEGER NOT NULL DEFAULT 0,
            flexion_score     INTEGER NOT NULL DEFAULT 0,
            consistency_score INTEGER NOT NULL DEFAULT 0,
            smoothness_score  INTEGER NOT NULL DEFAULT 0,
            sets_completed    INTEGER NOT NULL DEFAULT 0,
            target_sets       INTEGER NOT NULL DEFAULT 0,
            reps_per_set      INTEGER NOT NULL DEFAULT 0,
            rom_limited       INTEGER NOT NULL DEFAULT 0,
            rom_flex_used     REAL    NOT NULL DEFAULT 80.0,
            rom_extend_used   REAL    NOT NULL DEFAULT 160.0,
            notes             TEXT
        );

        CREATE TABLE IF NOT EXISTS users (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            username      TEXT    UNIQUE NOT NULL,
            password_hash TEXT    NOT NULL,
            role          TEXT    NOT NULL DEFAULT 'doctor',
            created_at    TEXT    NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS live_state (
            key             TEXT PRIMARY KEY DEFAULT 'current',
            joint           TEXT,
            side            TEXT,
            phase           TEXT,
            angle           REAL,
            reps            INTEGER,
            best_angle      REAL,
            flex_threshold  REAL,
            extend_threshold REAL,
            updated_at      TEXT
        );

        CREATE INDEX IF NOT EXISTS idx_sessions_patient ON sessions(patient_id);
        CREATE INDEX IF NOT EXISTS idx_sessions_date    ON sessions(date);

        CREATE TABLE IF NOT EXISTS patient_users (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id   INTEGER UNIQUE REFERENCES patients(id) ON DELETE CASCADE,
            username     TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at   TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE INDEX IF NOT EXISTS idx_patient_users_pid ON patient_users(patient_id);

        CREATE TABLE IF NOT EXISTS prescriptions (
            id                 INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id         INTEGER NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
            doctor_id          INTEGER REFERENCES users(id) ON DELETE SET NULL,
            joint              TEXT NOT NULL DEFAULT 'knee',
            exercise_type      TEXT NOT NULL DEFAULT 'knee_flexion',
            sets               INTEGER NOT NULL DEFAULT 3,
            reps_per_set       INTEGER NOT NULL DEFAULT 10,
            rest_s             INTEGER NOT NULL DEFAULT 30,
            frequency_per_week INTEGER NOT NULL DEFAULT 3,
            start_date         TEXT,
            end_date           TEXT,
            notes              TEXT,
            groq_tips          TEXT,
            active             INTEGER NOT NULL DEFAULT 1,
            created_at         TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE INDEX IF NOT EXISTS idx_rx_patient ON prescriptions(patient_id);
        CREATE INDEX IF NOT EXISTS idx_rx_active  ON prescriptions(active);

        CREATE TABLE IF NOT EXISTS patient_intake (
            id                   INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id           INTEGER UNIQUE REFERENCES patients(id) ON DELETE CASCADE,
            -- Basic details
            age                  INTEGER,
            gender               TEXT,
            height_cm            REAL,
            weight_kg            REAL,
            occupation           TEXT,
            -- Medical background
            had_surgery          INTEGER NOT NULL DEFAULT 0,
            surgery_type         TEXT,
            surgery_date         TEXT,
            surgery_side         TEXT,
            current_issue        TEXT,
            -- Recovery info
            weeks_post_surgery   INTEGER,
            pain_level           INTEGER,
            doctor_clearance     INTEGER NOT NULL DEFAULT 0,
            movement_restrictions TEXT,
            -- Health conditions
            has_diabetes         INTEGER NOT NULL DEFAULT 0,
            has_hypertension     INTEGER NOT NULL DEFAULT 0,
            has_osteoporosis     INTEGER NOT NULL DEFAULT 0,
            has_neurological     INTEGER NOT NULL DEFAULT 0,
            has_balance_issues   INTEGER NOT NULL DEFAULT 0,
            -- Goals (comma-separated list)
            goals                TEXT,
            -- Computed phase (cached)
            phase                TEXT,
            updated_at           TEXT NOT NULL DEFAULT (datetime('now'))
        );
        """)
    _migrate_db()
    logger.info("Database initialised at %s", config.DATABASE_PATH)
    _ensure_default_admin()


def _migrate_db() -> None:
    """Add columns introduced after the initial schema (safe to re-run)."""
    # Ensure patient_intake table exists (added in a later version)
    with get_db() as conn:
        conn.execute("""
        CREATE TABLE IF NOT EXISTS patient_intake (
            id                   INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id           INTEGER UNIQUE REFERENCES patients(id) ON DELETE CASCADE,
            age                  INTEGER,
            gender               TEXT,
            height_cm            REAL,
            weight_kg            REAL,
            occupation           TEXT,
            had_surgery          INTEGER NOT NULL DEFAULT 0,
            surgery_type         TEXT,
            surgery_date         TEXT,
            surgery_side         TEXT,
            current_issue        TEXT,
            weeks_post_surgery   INTEGER,
            pain_level           INTEGER,
            doctor_clearance     INTEGER NOT NULL DEFAULT 0,
            movement_restrictions TEXT,
            has_diabetes         INTEGER NOT NULL DEFAULT 0,
            has_hypertension     INTEGER NOT NULL DEFAULT 0,
            has_osteoporosis     INTEGER NOT NULL DEFAULT 0,
            has_neurological     INTEGER NOT NULL DEFAULT 0,
            has_balance_issues   INTEGER NOT NULL DEFAULT 0,
            goals                TEXT,
            phase                TEXT,
            updated_at           TEXT NOT NULL DEFAULT (datetime('now'))
        )""")
    session_cols = [
        ("flexion_score",     "INTEGER NOT NULL DEFAULT 0"),
        ("consistency_score", "INTEGER NOT NULL DEFAULT 0"),
        ("smoothness_score",  "INTEGER NOT NULL DEFAULT 0"),
        ("sets_completed",    "INTEGER NOT NULL DEFAULT 0"),
        ("target_sets",       "INTEGER NOT NULL DEFAULT 0"),
        ("reps_per_set",      "INTEGER NOT NULL DEFAULT 0"),
        ("rom_limited",       "INTEGER NOT NULL DEFAULT 0"),
        ("rom_flex_used",     "REAL    NOT NULL DEFAULT 80.0"),
        ("rom_extend_used",   "REAL    NOT NULL DEFAULT 160.0"),
    ]
    patient_cols = [
        ("pin_hash", "TEXT"),
    ]
    with get_db() as conn:
        existing_s = {row[1] for row in conn.execute("PRAGMA table_info(sessions)")}
        for col, typedef in session_cols:
            if col not in existing_s:
                conn.execute(f"ALTER TABLE sessions ADD COLUMN {col} {typedef}")
                logger.info("Migration: added sessions.%s", col)
        existing_p = {row[1] for row in conn.execute("PRAGMA table_info(patients)")}
        for col, typedef in patient_cols:
            if col not in existing_p:
                conn.execute(f"ALTER TABLE patients ADD COLUMN {col} {typedef}")
                logger.info("Migration: added patients.%s", col)

    # Ensure patient_users table
    with get_db() as conn:
        conn.execute("""
        CREATE TABLE IF NOT EXISTS patient_users (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id   INTEGER UNIQUE REFERENCES patients(id) ON DELETE CASCADE,
            username     TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at   TEXT NOT NULL DEFAULT (datetime('now'))
        )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_patient_users_pid ON patient_users(patient_id)")

    # Ensure prescriptions table
    with get_db() as conn:
        conn.execute("""
        CREATE TABLE IF NOT EXISTS prescriptions (
            id                 INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id         INTEGER NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
            doctor_id          INTEGER REFERENCES users(id) ON DELETE SET NULL,
            joint              TEXT NOT NULL DEFAULT 'knee',
            exercise_type      TEXT NOT NULL DEFAULT 'knee_flexion',
            sets               INTEGER NOT NULL DEFAULT 3,
            reps_per_set       INTEGER NOT NULL DEFAULT 10,
            rest_s             INTEGER NOT NULL DEFAULT 30,
            frequency_per_week INTEGER NOT NULL DEFAULT 3,
            start_date         TEXT,
            end_date           TEXT,
            notes              TEXT,
            groq_tips          TEXT,
            active             INTEGER NOT NULL DEFAULT 1,
            created_at         TEXT NOT NULL DEFAULT (datetime('now'))
        )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_rx_patient ON prescriptions(patient_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_rx_active  ON prescriptions(active)")


def _hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    h = hashlib.sha256((salt + password).encode()).hexdigest()
    return f"{salt}:{h}"


def check_password(stored_hash: str, password: str) -> bool:
    try:
        salt, h = stored_hash.split(":", 1)
        return hashlib.sha256((salt + password).encode()).hexdigest() == h
    except Exception:
        return False


def _ensure_default_admin() -> None:
    """Create a default admin account if no users exist."""
    with get_db() as conn:
        row = conn.execute("SELECT id FROM users LIMIT 1").fetchone()
        if row is None:
            default_pass = os.environ.get("REHABAI_ADMIN_PASSWORD", "admin123")
            conn.execute(
                "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                ("admin", _hash_password(default_pass), "admin"),
            )
            logger.warning(
                "Default admin account created (username: admin). "
                "Change the password via REHABAI_ADMIN_PASSWORD env var."
            )


# ---------------------------------------------------------------------------
# Patient CRUD
# ---------------------------------------------------------------------------

_PIN_SALT = "rehabai-pin-v1"


def _hash_pin(raw_pin: str) -> str:
    return hashlib.sha256((_PIN_SALT + str(raw_pin).strip()).encode()).hexdigest()


def create_patient(name: str, dob: str = None, affected_side: str = "RIGHT",
                   assigned_doctor: str = None, notes: str = None,
                   pin: str = None) -> int:
    pin_hash = _hash_pin(pin) if pin and str(pin).strip() else None
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO patients (name, dob, affected_side, assigned_doctor, notes, pin_hash) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (name, dob, affected_side.upper(), assigned_doctor, notes, pin_hash),
        )
        return cur.lastrowid


def find_patient_by_pin(raw_pin: str) -> "dict | None":
    """Look up a patient by their 4-digit PIN. Returns None if not found."""
    h = _hash_pin(raw_pin)
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM patients WHERE pin_hash = ? LIMIT 1", (h,)
        ).fetchone()
    return dict(row) if row else None


def set_patient_pin(patient_id: int, raw_pin: str) -> None:
    """Set or update the PIN for an existing patient."""
    with get_db() as conn:
        conn.execute(
            "UPDATE patients SET pin_hash = ? WHERE id = ?",
            (_hash_pin(raw_pin), patient_id),
        )


def get_patient_rom_history(patient_id: int) -> dict:
    """
    Return the best (smallest) `best_angle` and the median `rom_extend_used`
    from the last 5 sessions for this patient.  Used to seed ROM calibration.
    """
    with get_db() as conn:
        rows = conn.execute(
            "SELECT best_angle, rom_extend_used FROM sessions "
            "WHERE patient_id = ? ORDER BY date DESC LIMIT 5",
            (patient_id,),
        ).fetchall()
    if not rows:
        return {"best_flex": 180.0, "best_extend": 160.0}
    flex_vals   = [r["best_angle"]     for r in rows]
    extend_vals = [r["rom_extend_used"] for r in rows]
    return {
        "best_flex":   min(flex_vals),
        "best_extend": sorted(extend_vals)[len(extend_vals) // 2],  # median
    }


def get_patient(patient_id: int) -> dict | None:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM patients WHERE id = ?", (patient_id,)).fetchone()
        return dict(row) if row else None


def list_patients() -> list[dict]:
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM patients ORDER BY name").fetchall()
        return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Session CRUD
# ---------------------------------------------------------------------------

def save_session(metrics: dict, patient_id: int | None = None,
                 exercise_type: str = "knee_flexion") -> int:
    """
    Persist a session. Returns the new session row id.
    """
    record = {
        "patient_id":      patient_id,
        "date":            datetime.now().strftime("%Y-%m-%d %H:%M"),
        "exercise_type":   exercise_type,
        "total_reps":      int(metrics.get("total_reps", 0)),
        "best_angle":      float(metrics.get("best_angle", 180.0)),
        "stability_score": float(metrics.get("stability_score", 0.0)),
        "recovery_score":  int(metrics.get("recovery_score", 0)),
        "risk_flag":         int(bool(metrics.get("risk_flag", False))),
        "flexion_score":     int(metrics.get("flexion_score", 0)),
        "consistency_score": int(metrics.get("consistency_score", 0)),
        "smoothness_score":  int(metrics.get("smoothness_score", 0)),
        "sets_completed":    int(metrics.get("sets_completed", 0)),
        "target_sets":       int(metrics.get("target_sets", 0)),
        "reps_per_set":      int(metrics.get("reps_per_set", 0)),
        "rom_limited":       int(bool(metrics.get("rom_limited", False))),
        "rom_flex_used":     float(metrics.get("rom_flex_used", 80.0)),
        "rom_extend_used":   float(metrics.get("rom_extend_used", 160.0)),
        "notes":             metrics.get("notes", None),
    }
    with get_db() as conn:
        cur = conn.execute(
            """INSERT INTO sessions
               (patient_id, date, exercise_type, total_reps, best_angle,
                stability_score, recovery_score, risk_flag,
                flexion_score, consistency_score, smoothness_score,
                sets_completed, target_sets, reps_per_set,
                rom_limited, rom_flex_used, rom_extend_used, notes)
               VALUES (:patient_id, :date, :exercise_type, :total_reps, :best_angle,
                       :stability_score, :recovery_score, :risk_flag,
                       :flexion_score, :consistency_score, :smoothness_score,
                       :sets_completed, :target_sets, :reps_per_set,
                       :rom_limited, :rom_flex_used, :rom_extend_used, :notes)""",
            record,
        )
        session_id = cur.lastrowid
    logger.info("Session saved: id=%d patient=%s score=%d",
                session_id, patient_id, record["recovery_score"])
    return session_id


def load_sessions(patient_id: int | None = None, limit: int = 500) -> list[dict]:
    """
    Load sessions, newest first. Filter by patient_id if provided.
    """
    with get_db() as conn:
        if patient_id is not None:
            rows = conn.execute(
                "SELECT s.*, p.name as patient_name "
                "FROM sessions s LEFT JOIN patients p ON s.patient_id = p.id "
                "WHERE s.patient_id = ? ORDER BY s.date DESC LIMIT ?",
                (patient_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT s.*, p.name as patient_name "
                "FROM sessions s LEFT JOIN patients p ON s.patient_id = p.id "
                "ORDER BY s.date DESC LIMIT ?",
                (limit,),
            ).fetchall()
        # Return chronological order for charting
        result = [dict(r) for r in reversed(rows)]
        # Normalise risk_flag to bool for compatibility with existing code
        for r in result:
            r["risk_flag"] = bool(r["risk_flag"])
        return result


def get_session(session_id: int) -> dict | None:
    with get_db() as conn:
        row = conn.execute(
            "SELECT s.*, p.name as patient_name "
            "FROM sessions s LEFT JOIN patients p ON s.patient_id = p.id "
            "WHERE s.id = ?",
            (session_id,),
        ).fetchone()
        if row is None:
            return None
        r = dict(row)
        r["risk_flag"] = bool(r["risk_flag"])
        return r


# ---------------------------------------------------------------------------
# User auth helpers
# ---------------------------------------------------------------------------

def get_stats(patient_id: int | None = None) -> dict:
    """Return aggregate statistics across all (or one patient's) sessions."""
    with get_db() as conn:
        clause = "WHERE s.patient_id = ?" if patient_id is not None else ""
        params = (patient_id,) if patient_id is not None else ()
        row = conn.execute(
            f"""SELECT
                  COUNT(*)                           AS total_sessions,
                  ROUND(AVG(recovery_score), 1)      AS avg_score,
                  MAX(recovery_score)                AS best_score,
                  SUM(total_reps)                    AS total_reps,
                  SUM(risk_flag)                     AS risk_sessions,
                  ROUND(MIN(best_angle), 1)          AS best_angle_ever,
                  MAX(date)                          AS latest_date
               FROM sessions s {clause}""",
            params,
        ).fetchone()
    d = dict(row) if row else {}
    d.setdefault("total_sessions", 0)
    d.setdefault("avg_score", 0)
    d.setdefault("best_score", 0)
    d.setdefault("total_reps", 0)
    d.setdefault("risk_sessions", 0)
    d.setdefault("best_angle_ever", 180)
    d.setdefault("latest_date", None)
    return d


# ---------------------------------------------------------------------------
# Patient intake CRUD
# ---------------------------------------------------------------------------

def save_patient_intake(patient_id: int, data: dict) -> None:
    """
    Insert or replace the intake record for a patient.
    Also recomputes and caches the `phase` field.
    """
    import intake as _intake
    phase = _intake.classify_phase(data)
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO patient_intake
                (patient_id, age, gender, height_cm, weight_kg, occupation,
                 had_surgery, surgery_type, surgery_date, surgery_side, current_issue,
                 weeks_post_surgery, pain_level, doctor_clearance, movement_restrictions,
                 has_diabetes, has_hypertension, has_osteoporosis, has_neurological,
                 has_balance_issues, goals, phase, updated_at)
            VALUES
                (:patient_id, :age, :gender, :height_cm, :weight_kg, :occupation,
                 :had_surgery, :surgery_type, :surgery_date, :surgery_side, :current_issue,
                 :weeks_post_surgery, :pain_level, :doctor_clearance, :movement_restrictions,
                 :has_diabetes, :has_hypertension, :has_osteoporosis, :has_neurological,
                 :has_balance_issues, :goals, :phase, datetime('now'))
            ON CONFLICT(patient_id) DO UPDATE SET
                age=excluded.age, gender=excluded.gender,
                height_cm=excluded.height_cm, weight_kg=excluded.weight_kg,
                occupation=excluded.occupation, had_surgery=excluded.had_surgery,
                surgery_type=excluded.surgery_type, surgery_date=excluded.surgery_date,
                surgery_side=excluded.surgery_side, current_issue=excluded.current_issue,
                weeks_post_surgery=excluded.weeks_post_surgery, pain_level=excluded.pain_level,
                doctor_clearance=excluded.doctor_clearance,
                movement_restrictions=excluded.movement_restrictions,
                has_diabetes=excluded.has_diabetes, has_hypertension=excluded.has_hypertension,
                has_osteoporosis=excluded.has_osteoporosis, has_neurological=excluded.has_neurological,
                has_balance_issues=excluded.has_balance_issues, goals=excluded.goals,
                phase=excluded.phase, updated_at=datetime('now')
            """,
            {
                "patient_id":            patient_id,
                "age":                   data.get("age"),
                "gender":                data.get("gender"),
                "height_cm":             data.get("height_cm"),
                "weight_kg":             data.get("weight_kg"),
                "occupation":            data.get("occupation"),
                "had_surgery":           int(bool(data.get("had_surgery"))),
                "surgery_type":          data.get("surgery_type"),
                "surgery_date":          data.get("surgery_date"),
                "surgery_side":          data.get("surgery_side"),
                "current_issue":         data.get("current_issue"),
                "weeks_post_surgery":    data.get("weeks_post_surgery"),
                "pain_level":            data.get("pain_level"),
                "doctor_clearance":      int(bool(data.get("doctor_clearance"))),
                "movement_restrictions": data.get("movement_restrictions"),
                "has_diabetes":          int(bool(data.get("has_diabetes"))),
                "has_hypertension":      int(bool(data.get("has_hypertension"))),
                "has_osteoporosis":      int(bool(data.get("has_osteoporosis"))),
                "has_neurological":      int(bool(data.get("has_neurological"))),
                "has_balance_issues":    int(bool(data.get("has_balance_issues"))),
                "goals":                 data.get("goals"),
                "phase":                 phase,
            },
        )


def get_patient_intake(patient_id: int) -> "dict | None":
    """Return the intake record for a patient, or None if not filled in."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM patient_intake WHERE patient_id = ?", (patient_id,)
        ).fetchone()
    return dict(row) if row else None


def get_user_by_username(username: str) -> dict | None:
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE username = ?", (username,)
        ).fetchone()
        return dict(row) if row else None


# ---------------------------------------------------------------------------
# Live-state helpers  (used by joint_tracker ↔ dashboard real-time panel)
# ---------------------------------------------------------------------------

def update_live_state(data: dict) -> None:
    """Upsert the single live-state row so the dashboard can read it."""
    import time as _time
    with get_db() as conn:
        conn.execute(
            """INSERT OR REPLACE INTO live_state
               (key, joint, side, phase, angle, reps, best_angle,
                flex_threshold, extend_threshold, updated_at)
               VALUES ('current', :joint, :side, :phase, :angle, :reps,
                       :best_angle, :flex_threshold, :extend_threshold,
                       :updated_at)""",
            {
                "joint":            data.get("joint"),
                "side":             data.get("side"),
                "phase":            data.get("phase"),
                "angle":            data.get("angle"),
                "reps":             data.get("reps", 0),
                "best_angle":       data.get("best_angle"),
                "flex_threshold":   data.get("flex_threshold"),
                "extend_threshold": data.get("extend_threshold"),
                "updated_at":       data.get("updated_at",
                                             _time.strftime("%Y-%m-%d %H:%M:%S")),
            },
        )


def get_live_state() -> "dict | None":
    """Return the current live state row, or None if no session is running."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM live_state WHERE key='current'"
        ).fetchone()
    return dict(row) if row else None


def clear_live_state() -> None:
    """Remove the live-state row (called when a tracker session ends)."""
    with get_db() as conn:
        conn.execute("DELETE FROM live_state WHERE key='current'")



def create_user(username: str, password: str, role: str = "doctor") -> int:
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
            (username, _hash_password(password), role),
        )
        return cur.lastrowid


def change_password(username: str, new_password: str) -> None:
    with get_db() as conn:
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE username = ?",
            (_hash_password(new_password), username),
        )


# ---------------------------------------------------------------------------
# Patient web-portal user management
# ---------------------------------------------------------------------------

_PT_PASS_SALT = "rehabai-patient-v1"


def create_patient_user(patient_id: int, username: str, password: str) -> int:
    """Create a web login for a patient. Raises sqlite3.IntegrityError if username taken."""
    ph = _hash_password(password)
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO patient_users (patient_id, username, password_hash) "
            "VALUES (?, ?, ?)",
            (patient_id, username.strip().lower(), ph),
        )
        return cur.lastrowid


def update_patient_user(patient_id: int, username: str, password: str) -> None:
    """Create or replace the patient web login (upsert by patient_id)."""
    ph = _hash_password(password)
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO patient_users (patient_id, username, password_hash)
            VALUES (?, ?, ?)
            ON CONFLICT(patient_id) DO UPDATE SET
                username=excluded.username,
                password_hash=excluded.password_hash
            """,
            (patient_id, username.strip().lower(), ph),
        )


def get_patient_user_by_patient(patient_id: int) -> "dict | None":
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM patient_users WHERE patient_id = ?", (patient_id,)
        ).fetchone()
    return dict(row) if row else None


def authenticate_patient(username: str, password: str) -> "dict | None":
    """
    Validate patient credentials.  Returns the patient row (from `patients`)
    on success, or None on failure.
    """
    with get_db() as conn:
        row = conn.execute(
            "SELECT pu.*, p.name, p.affected_side, p.dob "
            "FROM patient_users pu "
            "JOIN patients p ON pu.patient_id = p.id "
            "WHERE pu.username = ?",
            (username.strip().lower(),),
        ).fetchone()
    if row is None:
        return None
    d = dict(row)
    if not check_password(d["password_hash"], password):
        return None
    return d


# ---------------------------------------------------------------------------
# Prescription CRUD
# ---------------------------------------------------------------------------

def save_prescription(data: dict) -> int:
    """
    Insert a new prescription row.  Returns the new row id.
    Required keys: patient_id, doctor_id, joint, exercise_type,
                   sets, reps_per_set, rest_s, frequency_per_week.
    Optional: start_date, end_date, notes, groq_tips.
    """
    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO prescriptions
                (patient_id, doctor_id, joint, exercise_type, sets, reps_per_set,
                 rest_s, frequency_per_week, start_date, end_date, notes, groq_tips, active)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
            """,
            (
                data["patient_id"],
                data.get("doctor_id"),
                data.get("joint", "knee"),
                data.get("exercise_type", "knee_flexion"),
                int(data.get("sets", 3)),
                int(data.get("reps_per_set", 10)),
                int(data.get("rest_s", 30)),
                int(data.get("frequency_per_week", 3)),
                data.get("start_date"),
                data.get("end_date"),
                data.get("notes"),
                data.get("groq_tips"),
            ),
        )
        return cur.lastrowid


def update_prescription_tips(rx_id: int, tips: str) -> None:
    """Cache Groq-generated tips on an existing prescription."""
    with get_db() as conn:
        conn.execute(
            "UPDATE prescriptions SET groq_tips = ? WHERE id = ?",
            (tips, rx_id),
        )


def list_prescriptions(patient_id: int, active_only: bool = False) -> list[dict]:
    with get_db() as conn:
        clause = "AND active = 1" if active_only else ""
        rows = conn.execute(
            f"SELECT rx.*, u.username AS doctor_name "
            f"FROM prescriptions rx "
            f"LEFT JOIN users u ON rx.doctor_id = u.id "
            f"WHERE rx.patient_id = ? {clause} ORDER BY rx.created_at DESC",
            (patient_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_prescription(rx_id: int) -> "dict | None":
    with get_db() as conn:
        row = conn.execute(
            "SELECT rx.*, u.username AS doctor_name, p.name AS patient_name,"
            " p.affected_side "
            "FROM prescriptions rx "
            "LEFT JOIN users u ON rx.doctor_id = u.id "
            "LEFT JOIN patients p ON rx.patient_id = p.id "
            "WHERE rx.id = ?",
            (rx_id,),
        ).fetchone()
    return dict(row) if row else None


def deactivate_prescription(rx_id: int) -> None:
    with get_db() as conn:
        conn.execute("UPDATE prescriptions SET active = 0 WHERE id = ?", (rx_id,))
