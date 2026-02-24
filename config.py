"""
config.py
---------
Single source of truth for every tunable parameter.
Override any value via environment variables at runtime:
    REHABAI_WEBCAM_INDEX=1 python main.py
All thresholds include a clinical rationale comment.
"""

import os


# ---------------------------------------------------------------------------
# App / server
# ---------------------------------------------------------------------------
WEBCAM_INDEX      = int(os.environ.get("REHABAI_WEBCAM_INDEX", 0))
# Preferred: set a device path to use a specific camera regardless of index ordering.
# Example: REHABAI_WEBCAM_PATH=/dev/video4 python main.py
# When set, this takes priority over WEBCAM_INDEX.
WEBCAM_DEVICE_PATH = os.environ.get("REHABAI_WEBCAM_PATH", "")   # e.g. "/dev/video4"
FLASK_PORT        = int(os.environ.get("REHABAI_FLASK_PORT", 5000))
FLASK_HOST        = os.environ.get("REHABAI_FLASK_HOST", "0.0.0.0")
SECRET_KEY        = os.environ.get("REHABAI_SECRET_KEY", "change-me-in-production-32chars!")

# ---------------------------------------------------------------------------
# Storage
# ---------------------------------------------------------------------------
DATA_DIR          = os.environ.get("REHABAI_DATA_DIR",
                                   os.path.join(os.path.dirname(__file__), "data"))
DATABASE_PATH     = os.environ.get("REHABAI_DB_PATH",
                                   os.path.join(DATA_DIR, "rehabai.db"))
LEGACY_JSON_PATH  = os.path.join(os.path.dirname(__file__), "sessions.json")

# ---------------------------------------------------------------------------
# Pose detection
# ---------------------------------------------------------------------------
# 0 = Lite (fastest), 1 = Full (default), 2 = Heavy (most accurate)
MEDIAPIPE_MODEL_COMPLEXITY = int(os.environ.get("REHABAI_MODEL_COMPLEXITY", 1))
MIN_DETECTION_CONFIDENCE   = float(os.environ.get("REHABAI_DET_CONF", 0.6))
MIN_TRACKING_CONFIDENCE    = float(os.environ.get("REHABAI_TRK_CONF", 0.6))
# Landmarks with visibility below this are treated as occluded
LANDMARK_VISIBILITY_THRESHOLD = float(os.environ.get("REHABAI_VIS_THRESH", 0.6))
DEFAULT_SIDE      = os.environ.get("REHABAI_SIDE", "RIGHT").upper()

# ---------------------------------------------------------------------------
# Angle / velocity
# ---------------------------------------------------------------------------
ANGLE_HISTORY_LEN = int(os.environ.get("REHABAI_ANGLE_HISTORY", 60))
SMOOTH_WINDOW     = int(os.environ.get("REHABAI_SMOOTH_WINDOW", 5))

# ---------------------------------------------------------------------------
# Exercise: Knee Flexion
# ---------------------------------------------------------------------------
# Anatomical reference: full knee extension is ~180°; functional flexion
# for stair-climbing is ~90°; deep squat requires ~60° or less.
KNEE_EXTENDED_THRESHOLD = float(os.environ.get("REHABAI_KNEE_EXT", 150))
KNEE_FLEXED_THRESHOLD   = float(os.environ.get("REHABAI_KNEE_FLEX", 90))
# Movement is flagged as too fast above this speed (deg/second)
# Typical safe rehab cadence: ≤ 60 deg/s for controlled knee flexion
FAST_MOVEMENT_SPEED_DEG_S = float(os.environ.get("REHABAI_FAST_SPEED", 60.0))
# Minimum flexion depth for a rep to count
MIN_FLEX_FOR_REP    = float(os.environ.get("REHABAI_MIN_FLEX", 100))
EXERCISE_HYSTERESIS = float(os.environ.get("REHABAI_HYSTERESIS", 5))

# ---------------------------------------------------------------------------
# Stability
# ---------------------------------------------------------------------------
# Shoulder tilt: normalised |left_y - right_y|.
# >0.05 ≈ >3.6° tilt on a standard camera FOV – clinically significant asymmetry.
SHOULDER_TILT_THRESHOLD  = float(os.environ.get("REHABAI_SHOULDER_TILT", 0.05))
# Lateral shift: how far nose.x deviates from centre (0.5).
# >0.15 ≈ leaning >~10 cm at arm's length.
LATERAL_SHIFT_THRESHOLD  = float(os.environ.get("REHABAI_LAT_SHIFT", 0.15))
# Angle variance (deg²) over rolling window.
# >200 means SD > 14° within 1 s – characteristic of uncontrolled movement.
ANGLE_VARIANCE_THRESHOLD = float(os.environ.get("REHABAI_ANG_VAR", 200.0))
# Frames before stability checks start (warm-up / settling period)
STABILITY_WARMUP_FRAMES  = int(os.environ.get("REHABAI_WARMUP", 60))
# Rolling window length (frames) for stability score
STABILITY_WINDOW         = int(os.environ.get("REHABAI_STAB_WINDOW", 60))
# Deduction per violation per second (normalised to fps later in the module)
STABILITY_DEDUCTION_PER_S = float(os.environ.get("REHABAI_STAB_DEDUCT", 2.0))

# ---------------------------------------------------------------------------
# Scoring weights (must sum to 100)
# ---------------------------------------------------------------------------
SCORE_FLEXION_MAX     = int(os.environ.get("REHABAI_SCORE_FLEX",    30))
SCORE_STABILITY_MAX   = int(os.environ.get("REHABAI_SCORE_STAB",    30))
SCORE_CONSISTENCY_MAX = int(os.environ.get("REHABAI_SCORE_CONS",    20))
SCORE_SMOOTHNESS_MAX  = int(os.environ.get("REHABAI_SCORE_SMOOTH",  20))
# Smoothness: variance cap – at or above this vel variance → 0 pts
SMOOTHNESS_VARIANCE_CAP   = float(os.environ.get("REHABAI_SMOOTH_CAP", 300.0))
# Consistency: stddev cap – at or above this stddev → 0 pts
CONSISTENCY_STDDEV_CAP    = float(os.environ.get("REHABAI_CONS_CAP", 3.0))

# ---------------------------------------------------------------------------
# Gamification level thresholds
# ---------------------------------------------------------------------------
LEVEL_2_THRESHOLD = int(os.environ.get("REHABAI_LVL2", 40))
LEVEL_3_THRESHOLD = int(os.environ.get("REHABAI_LVL3", 70))

# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------
REPORT_DIR        = os.environ.get("REHABAI_REPORT_DIR", "/tmp")
REPORT_MAX_HISTORY_ROWS = int(os.environ.get("REHABAI_REPORT_ROWS", 10))
