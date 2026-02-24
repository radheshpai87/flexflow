"""
joint_tracker.py
----------------
Fully self-contained joint-angle tracker using MediaPipe Pose.
No local project imports required – just  pip install opencv-python mediapipe.

Tracks either the KNEE (hip → knee → ankle) or ELBOW (shoulder → elbow → wrist)
and prints "Good job!" whenever the user bends that joint past 90 degrees.

Usage:
    python joint_tracker.py                        # knee, right side, camera 0
    python joint_tracker.py --joint elbow          # track elbow instead
    python joint_tracker.py --joint knee --side left
    python joint_tracker.py --webcam 4             # use eMeet C960 index
    python joint_tracker.py --webcam-path /dev/video4
    python joint_tracker.py --headless             # no window, terminal only

Controls:
    Q / Esc  →  quit
"""

import argparse
import os
import sys
import time

# Suppress OpenCV V4L2 probe noise before importing cv2
os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")

import cv2
import mediapipe as mp
import numpy as np


# ---------------------------------------------------------------------------
# Tunable parameters  (override via environment variables)
# ---------------------------------------------------------------------------
WEBCAM_INDEX        = int(os.environ.get("REHABAI_WEBCAM_INDEX", 0))
WEBCAM_DEVICE_PATH  = os.environ.get("REHABAI_WEBCAM_PATH", "")

MODEL_COMPLEXITY    = int(os.environ.get("REHABAI_MODEL_COMPLEXITY", 1))
DET_CONFIDENCE      = float(os.environ.get("REHABAI_DET_CONF", 0.6))
TRK_CONFIDENCE      = float(os.environ.get("REHABAI_TRK_CONF", 0.6))
VIS_THRESHOLD       = float(os.environ.get("REHABAI_VIS_THRESH", 0.6))

# Rep cycle thresholds
# A full rep = joint straightens past EXTEND_THRESHOLD, bends past FLEX_THRESHOLD,
# then straightens back past EXTEND_THRESHOLD → "Good job!"
FLEX_THRESHOLD   = float(os.environ.get("REHABAI_FLEX_DEG",   80.0))   # must reach THIS to count as flexed
EXTEND_THRESHOLD = float(os.environ.get("REHABAI_EXTEND_DEG", 160.0))  # must reach THIS to count as extended
# Keep the on-screen banner visible for this many seconds
GOOD_JOB_DISPLAY_S  = 2.0

# Structured sets defaults (override via CLI or env)
DEFAULT_SETS        = int(os.environ.get("REHABAI_SETS",         3))
DEFAULT_REPS_PER_SET = int(os.environ.get("REHABAI_REPS_PER_SET", 10))
REST_DURATION_S     = int(os.environ.get("REHABAI_REST_S",       30))

# ROM calibration window length
ROM_CALIB_DURATION_S = int(os.environ.get("REHABAI_ROM_CALIB_S", 10))

# Shared DB path used for live-state and PIN lookup
_DB_PATH = os.environ.get(
    "REHABAI_DB_PATH",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "rehabai.db"),
)

_PIN_SALT = "rehabai-pin-v1"


def _hash_pin(raw: str) -> str:
    import hashlib
    return hashlib.sha256((_PIN_SALT + str(raw).strip()).encode()).hexdigest()


def _prompt_patient() -> "tuple[int | None, str, str]":
    """
    Show a terminal menu so the patient can identify themselves with a 4-digit PIN.
    Returns (patient_id, patient_name, affected_side).
    Falls back to (None, 'Anonymous', 'RIGHT') after 3 failed attempts.
    """
    if not os.path.exists(_DB_PATH):
        print("(DB not found – running as anonymous)")
        return None, "Anonymous", "RIGHT"

    import sqlite3 as _sq
    MAX_TRIES = 3
    for attempt in range(1, MAX_TRIES + 1):
        try:
            raw = input(f"\nEnter your 4-digit patient PIN [{attempt}/{MAX_TRIES}]: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return None, "Anonymous", "RIGHT"
        h = _hash_pin(raw)
        try:
            with _sq.connect(_DB_PATH, timeout=3) as c:
                c.row_factory = _sq.Row
                row = c.execute(
                    "SELECT id, name, affected_side FROM patients WHERE pin_hash = ? LIMIT 1",
                    (h,),
                ).fetchone()
            if row:
                print(f"\nWelcome, {row['name']}! Side: {row['affected_side']}")
                return int(row["id"]), str(row["name"]), str(row["affected_side"])
        except Exception as e:
            print(f"(DB error: {e})")
        print("PIN not recognised." if attempt < MAX_TRIES else "")

    print("Continuing as anonymous.")
    return None, "Anonymous", "RIGHT"


# ---------------------------------------------------------------------------
# MediaPipe landmark indices for each joint / side
# ---------------------------------------------------------------------------
_PL = mp.solutions.pose.PoseLandmark

JOINT_LANDMARKS = {
    "knee": {
        "RIGHT": (_PL.RIGHT_HIP,      _PL.RIGHT_KNEE,  _PL.RIGHT_ANKLE),
        "LEFT":  (_PL.LEFT_HIP,       _PL.LEFT_KNEE,   _PL.LEFT_ANKLE),
    },
    "elbow": {
        "RIGHT": (_PL.RIGHT_SHOULDER, _PL.RIGHT_ELBOW, _PL.RIGHT_WRIST),
        "LEFT":  (_PL.LEFT_SHOULDER,  _PL.LEFT_ELBOW,  _PL.LEFT_WRIST),
    },
}

JOINT_POINT_NAMES = {
    "knee":  ("HIP", "KNEE", "ANKLE"),
    "elbow": ("SHOULDER", "ELBOW", "WRIST"),
}

# ---------------------------------------------------------------------------
# Stability anchors
# Joints that must NOT move during each exercise.
# Format: (landmark_enum, warning_text, max_drift_normalised)
# Drift is Euclidean distance in normalised [0-1] coords vs the baseline
# captured at the start of the first rep set.
# ---------------------------------------------------------------------------
# Elbow: only the upper-arm anchor (shoulder) must stay still — the rest of
#         the body is not constrained by an elbow curl.
# Knee:  whole-body stability — hip, ankle AND shoulder to catch trunk sway.
# Thresholds are normalised Euclidean distance in MediaPipe's [0-1] space.
# Keep them loose enough (0.09-0.12) to avoid false positives from minor
# postural micro-corrections.
STABILITY_ANCHORS = {
    ("knee",  "RIGHT"): [
        (_PL.RIGHT_HIP,      "Keep hip stable",      0.09),
        (_PL.RIGHT_ANKLE,    "Keep foot planted",    0.11),
        (_PL.RIGHT_SHOULDER, "Keep upper body still", 0.10),
    ],
    ("knee",  "LEFT"): [
        (_PL.LEFT_HIP,       "Keep hip stable",      0.09),
        (_PL.LEFT_ANKLE,     "Keep foot planted",    0.11),
        (_PL.LEFT_SHOULDER,  "Keep upper body still", 0.10),
    ],
    ("elbow", "RIGHT"): [
        (_PL.RIGHT_SHOULDER, "Keep upper arm still", 0.09),
    ],
    ("elbow", "LEFT"): [
        (_PL.LEFT_SHOULDER,  "Keep upper arm still", 0.09),
    ],
}

# Warn only after this many consecutive unstable frames (~0.67 s at 30 fps).
# Higher = less sensitive to brief wobbles.
STABILITY_WARN_FRAMES = 20

# ---------------------------------------------------------------------------
# Colours (BGR)
# ---------------------------------------------------------------------------
COL_WHITE  = (255, 255, 255)
COL_YELLOW = (0,   255, 255)
COL_GREEN  = (0,   200,  80)
COL_ORANGE = (0,   165, 255)
COL_DARK   = (20,   20,  20)
COL_TEAL   = (0,   180, 180)


# ---------------------------------------------------------------------------
# Angle calculation  (self-contained, no angle_module import)
# ---------------------------------------------------------------------------
def calculate_angle(A, B, C) -> float:
    """
    Angle at vertex B formed by the ray B→A and the ray B→C.
    Returns degrees in [0, 180].
    """
    a = np.array(A, dtype=float)
    b = np.array(B, dtype=float)
    c = np.array(C, dtype=float)
    BA, BC = a - b, c - b
    n_BA, n_BC = np.linalg.norm(BA), np.linalg.norm(BC)
    if n_BA < 1e-6 or n_BC < 1e-6:
        return 0.0
    cos_theta = np.clip(np.dot(BA, BC) / (n_BA * n_BC), -1.0, 1.0)
    return float(np.degrees(np.arccos(cos_theta)))


# ---------------------------------------------------------------------------
# Drawing helpers
# ---------------------------------------------------------------------------

def _draw_angle_arc(frame: np.ndarray, vertex_px: tuple,
                    angle: float, phase: str,
                    zone: str = "safe") -> None:
    """Draw a small arc at the joint vertex showing the current angle.
    zone: 'safe' | 'warn' | 'stop'  — overrides colour when in caution/danger.
    """
    cx, cy = vertex_px
    radius = 45
    if zone == "stop":
        colour = (0, 0, 240)          # bright red
    elif zone == "warn":
        colour = COL_ORANGE           # orange
    else:
        colour = {
            "EXTEND": (160, 160, 160),
            "FLEX":   COL_ORANGE,
            "RETURN": COL_GREEN,
        }.get(phase, COL_TEAL)
    cv2.ellipse(frame, (cx, cy), (radius, radius),
                0, 0, int(angle), colour, 3)
    cv2.putText(frame, f"{angle:.0f}deg",
                (cx + radius + 6, cy + 6),
                cv2.FONT_HERSHEY_SIMPLEX, 0.75, COL_YELLOW, 2, cv2.LINE_AA)


def _draw_zone_alert(frame: np.ndarray, zone: str,
                     warn_angle: float, stop_angle: float) -> None:
    """Overlay for approaching / exceeding safe angle limits."""
    h_f, w_f = frame.shape[:2]
    if zone == "stop":
        # Full red border + large STOP banner
        cv2.rectangle(frame, (0, 0), (w_f - 1, h_f - 1), (0, 0, 220), 8)
        overlay = frame.copy()
        cv2.rectangle(overlay, (0, 0), (w_f, 76), (0, 0, 180), -1)
        cv2.addWeighted(overlay, 0.80, frame, 0.20, 0, frame)
        cv2.putText(frame,
                    f"\U0001f6a8 STOP  angle < {stop_angle:.0f}\u00b0  EXCEEDS SAFE LIMIT",
                    (20, 54),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.0, COL_WHITE, 3, cv2.LINE_AA)
    elif zone == "warn":
        # Orange top banner
        overlay = frame.copy()
        cv2.rectangle(overlay, (0, 0), (w_f, 58), (20, 100, 200), -1)
        cv2.addWeighted(overlay, 0.70, frame, 0.30, 0, frame)
        cv2.putText(frame,
                    f"\u26a0  Reduce angle slightly  (stay above {warn_angle:.0f}\u00b0)",
                    (20, 42),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.85, COL_WHITE, 2, cv2.LINE_AA)


def _draw_good_job(frame: np.ndarray, reps: int) -> None:
    """Full-width green banner at the top of the frame."""
    h, w = frame.shape[:2]
    overlay = frame.copy()
    cv2.rectangle(overlay, (0, 0), (w, 64), (0, 160, 60), -1)
    cv2.addWeighted(overlay, 0.75, frame, 0.25, 0, frame)
    cv2.putText(frame, f"Good job!  Rep {reps} complete!",
                (w // 2 - 220, 46),
                cv2.FONT_HERSHEY_SIMPLEX, 1.4, COL_WHITE, 3, cv2.LINE_AA)


def _draw_stability_alert(frame: np.ndarray, warnings: list) -> None:
    """
    Bold red banner at the bottom of the frame listing every unstable anchor.
    Also pulses the border red so the alert is hard to miss.
    """
    h_f, w_f = frame.shape[:2]
    # Red border flash
    cv2.rectangle(frame, (0, 0), (w_f - 1, h_f - 1), (0, 0, 220), 6)
    # Bottom banner
    overlay = frame.copy()
    cv2.rectangle(overlay, (0, h_f - 72), (w_f, h_f), (0, 0, 180), -1)
    cv2.addWeighted(overlay, 0.80, frame, 0.20, 0, frame)
    label = "  \u26a0  " + "   |   ".join(w.upper() for w in warnings) + "  \u26a0"
    cv2.putText(frame, label,
                (20, h_f - 22),
                cv2.FONT_HERSHEY_SIMPLEX, 0.85, COL_WHITE, 2, cv2.LINE_AA)


def _draw_hud(frame: np.ndarray, joint: str, side: str,
              angle: "float | None", phase: str, reps: int,
              current_set: int = 1, sets: int = 1,
              reps_this_set: int = 0, reps_per_set: int = 10,
              patient_name: str = "",
              rom_limited: bool = False,
              active_flex_thr: float = 80.0,
              active_ext_thr: float = 160.0,
              stability_ok: bool = True,
              patient_phase: str = "",
              warn_angle: float = 0.0,
              stop_angle: float = 0.0) -> None:
    """Info panel in the top-left corner."""
    phase_labels = {
        "EXTEND": f"Straighten  (>= {active_ext_thr:.0f}\u00b0)",
        "FLEX":   f"Bend down   (<= {active_flex_thr:.0f}\u00b0)",
        "RETURN": f"Straighten back  (>= {active_ext_thr:.0f}\u00b0)",
    }
    phase_colours = {
        "EXTEND": COL_WHITE,
        "FLEX":   COL_ORANGE,
        "RETURN": COL_GREEN,
    }
    rom_label   = "  \u26a0 LTD ROM" if rom_limited else ""
    stab_label  = "  \u26a0 UNSTABLE" if not stability_ok else ""
    stab_colour = (0, 0, 255) if not stability_ok else COL_YELLOW
    lines = [
        (f"Patient: {patient_name}{rom_label}",           COL_YELLOW,  0.50),
        (f"Joint  : {joint.upper()} ({side}){stab_label}", stab_colour, 0.55),
    ]
    if patient_phase:
        _phase_labels = {
            "ACUTE":        "\U0001f534 Acute",
            "SUB_ACUTE":    "\U0001f7e1 Sub-Acute",
            "RECOVERY":     "\U0001f7e2 Recovery",
            "NON_SURGICAL": "\U0001f535 Posture",
        }
        safe_str = f"  safe >{warn_angle:.0f}\u00b0  stop <{stop_angle:.0f}\u00b0" if warn_angle else ""
        lines.append((
            f"Phase  : {_phase_labels.get(patient_phase, patient_phase)}{safe_str}",
            COL_TEAL, 0.48,
        ))
    lines += [
        (f"Set    : {current_set}/{sets}",                 COL_TEAL,    0.65),
        (f"Rep    : {reps_this_set}/{reps_per_set}  (total {reps})", COL_YELLOW, 0.65),
        (f"Angle  : {angle:.1f}\u00b0" if angle is not None
         else "Angle  : --",                              COL_YELLOW,  0.55),
        (f"Phase  : {phase_labels.get(phase, phase)}",
                                                           phase_colours.get(phase, COL_WHITE), 0.5),
    ]
    panel_h = len(lines) * 26 + 14
    panel_w = 440
    x, y = 10, 30

    overlay = frame.copy()
    cv2.rectangle(overlay, (x, y - 22), (x + panel_w, y + panel_h),
                  COL_DARK, -1)
    cv2.addWeighted(overlay, 0.55, frame, 0.45, 0, frame)

    for i, (text, colour, scale) in enumerate(lines):
        cv2.putText(frame, text, (x + 8, y + i * 26),
                    cv2.FONT_HERSHEY_SIMPLEX, scale, colour, 1, cv2.LINE_AA)


# ---------------------------------------------------------------------------
# Main tracker loop
# ---------------------------------------------------------------------------


def _load_patient_intake_limits(patient_id: "int | None", joint: str) -> "dict | None":
    """
    Fetch the patient's intake record from the DB and return safe angle limits,
    or None if no intake record exists.
    """
    if patient_id is None or not os.path.exists(_DB_PATH):
        return None
    try:
        import sqlite3 as _sq
        with _sq.connect(_DB_PATH, timeout=2) as _c:
            _c.row_factory = _sq.Row
            row = _c.execute(
                "SELECT * FROM patient_intake WHERE patient_id = ?", (patient_id,)
            ).fetchone()
        if row is None:
            return None
        data = dict(row)
        # Import intake module (same directory)
        import intake as _im
        phase = data.get("phase") or _im.classify_phase(data)
        limits = _im.get_safe_limits(phase, joint)
        meta   = _im.PHASE_META.get(phase, {})
        limits["phase_label"] = f"{meta.get('emoji','')} {meta.get('label', phase)}"
        return limits
    except Exception as exc:
        print(f"[intake] could not load safe limits: {exc}", file=sys.stderr)
        return None


def run_tracker(joint: str = "knee",
                side: str = "RIGHT",
                webcam_index: int | None = None,
                webcam_path: str | None = None,
                patient_id: int | None = None,
                patient_name: str = "Anonymous",
                headless: bool = False,
                sets: int = DEFAULT_SETS,
                reps_per_set: int = DEFAULT_REPS_PER_SET) -> None:

    joint = joint.lower()
    side  = side.upper()

    if joint not in JOINT_LANDMARKS:
        print(f"Unknown joint '{joint}'. Choose: knee, elbow", file=sys.stderr)
        sys.exit(1)
    if side not in ("LEFT", "RIGHT"):
        print(f"Unknown side '{side}'. Choose: left, right", file=sys.stderr)
        sys.exit(1)

    # ------------------------------------------------------------------
    # PIN-based patient identification (if not supplied via --patient-id)
    # ------------------------------------------------------------------
    if patient_id is None:
        patient_id, patient_name, detected_side = _prompt_patient()
        # Use the patient's registered affected side if not explicitly chosen
        if detected_side and side == "RIGHT":
            side = detected_side.upper()

    print(f"Patient : {patient_name}  |  {side} {joint.upper()}")
    print(f"Program : {sets} sets × {reps_per_set} reps")
    print(f"Thresholds (initial): extend ≥ {EXTEND_THRESHOLD:.0f}°  flex ≤ {FLEX_THRESHOLD:.0f}°")

    # ------------------------------------------------------------------
    # Load patient intake safe limits (if intake filled in on dashboard)
    # ------------------------------------------------------------------
    _safe_limits = _load_patient_intake_limits(patient_id, joint)
    if _safe_limits:
        print(f"Intake:  {_safe_limits['phase_label']}")
        print(f"         rep_target={_safe_limits['rep_target']:.0f}°  "
              f"warn<{_safe_limits['warn_angle']:.0f}°  "
              f"stop<{_safe_limits['stop_angle']:.0f}°")
    else:
        print("No intake record found — using default thresholds.")

    # Resolve camera source: explicit arg > env var > default index
    cam_source: str | int
    if webcam_path:
        cam_source = webcam_path
    elif WEBCAM_DEVICE_PATH:
        cam_source = WEBCAM_DEVICE_PATH
    else:
        cam_source = webcam_index if webcam_index is not None else WEBCAM_INDEX

    # Open camera
    cap = cv2.VideoCapture(cam_source, cv2.CAP_V4L2)
    if not cap.isOpened():
        cap = cv2.VideoCapture(cam_source)
    if not cap.isOpened():
        print(f"ERROR: Cannot open camera '{cam_source}'.", file=sys.stderr)
        print("Tip: run  python main.py --list-cameras  to see available devices.",
              file=sys.stderr)
        sys.exit(1)

    cap.set(cv2.CAP_PROP_FRAME_WIDTH,  1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    cap.set(cv2.CAP_PROP_FPS,          30)

    print(f"  Rep cycle: straighten (≥{EXTEND_THRESHOLD:.0f}°) → bend (≤{FLEX_THRESHOLD:.0f}°) → straighten back")
    print("Press  Q / Esc  to quit.")

    # MediaPipe pose
    mp_pose  = mp.solutions.pose
    mp_draw  = mp.solutions.drawing_utils
    mp_style = mp.solutions.drawing_styles
    pose = mp_pose.Pose(
        model_complexity=MODEL_COMPLEXITY,
        min_detection_confidence=DET_CONFIDENCE,
        min_tracking_confidence=TRK_CONFIDENCE,
    )

    lm_A_enum, lm_B_enum, lm_C_enum = JOINT_LANDMARKS[joint][side]
    pt_names = JOINT_POINT_NAMES[joint]

    # ------------------------------------------------------------------
    # ROM Calibration – run before rep counting
    # ------------------------------------------------------------------
    rom_limited     = False
    active_flex_thr = FLEX_THRESHOLD
    active_ext_thr  = EXTEND_THRESHOLD

    # -- (calibration uses the open camera; done inside the main try block)
    _calib_done      = False
    _calib_start     = None        # set when pose first detected during calib
    _calib_angles: list[float] = []
    _in_calibration  = True        # flag – disables rep counting until done

    # Rep state machine
    # EXTEND  → wait for joint >= active_ext_thr (ready / starting position)
    # FLEX    → extended, now wait for joint <= active_flex_thr (bent enough)
    # RETURN  → flexed, now wait for joint >= active_ext_thr again → rep done!
    rep_phase = "EXTEND"          # current phase
    good_job_show_until = 0.0     # epoch time to keep banner on screen

    # Structured sets
    current_set      = 1
    reps_this_set    = 0
    sets_completed   = 0
    _rest_until      = 0.0        # epoch time when rest ends
    _in_rest         = False
    _session_done    = False      # True when all sets finished

    # Safe angle zone state for per-frame overlay
    _angle_zone      = "safe"     # 'safe' | 'warn' | 'stop'

    # Stability anchor monitoring
    anchors = STABILITY_ANCHORS.get((joint.lower(), side.upper()), [])
    _anchor_baseline: dict       = {}
    _anchor_drift_buf: dict      = {}
    _anchor_baseline_set         = False
    _stability_violation_frames  = 0

    # Session metrics (for DB save and summary)
    reps             = 0
    best_angle_seen  = 180.0
    angle_samples: list[float] = []
    rep_times: list[float]     = []
    _last_rep_time   = time.time()
    _session_start   = time.time()

    # Live-state writing (every LIVE_WRITE_EVERY frames)
    _live_frame      = 0
    LIVE_WRITE_EVERY = 30          # ~1 s at 30 fps
    _db_path_live = _DB_PATH

    def _write_live_state(current_angle: "float | None") -> None:
        """Upsert the live_state row in the shared DB (best-effort)."""
        if not os.path.exists(_db_path_live):
            return
        try:
            import sqlite3 as _sq
            phase_str = "CALIBRATING" if _in_calibration else ("REST" if _in_rest else rep_phase)
            with _sq.connect(_db_path_live, timeout=2) as _c:
                _c.execute(
                    """INSERT OR REPLACE INTO live_state
                       (key, joint, side, phase, angle, reps, best_angle,
                        flex_threshold, extend_threshold, updated_at)
                       VALUES ('current', ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        joint, side, phase_str,
                        round(current_angle, 1) if current_angle is not None else None,
                        reps, round(best_angle_seen, 1),
                        active_flex_thr, active_ext_thr,
                        time.strftime("%Y-%m-%d %H:%M:%S"),
                    ),
                )
        except Exception:
            pass  # never crash the tracker due to DB issues

    # Window
    WIN = f"RehabAI – {side} {joint.capitalize()} Tracker  (Q to quit)"
    display = (not headless) and bool(os.environ.get("DISPLAY", "").strip())
    if display:
        cv2.namedWindow(WIN, cv2.WINDOW_NORMAL)
        cv2.resizeWindow(WIN, 1280, 720)
        cv2.waitKey(400)

    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                print("Camera read failed – exiting.", file=sys.stderr)
                break

            h, w = frame.shape[:2]

            # --- Pose detection ---
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            rgb.flags.writeable = False
            results = pose.process(rgb)
            rgb.flags.writeable = True

            annotated = frame.copy()
            angle: float | None = None
            good = False
            now = time.time()
            _active_warnings: list = []   # (landmark_enum, warning_text) for this frame

            # ---- REST TIMER between sets --------------------------------
            if _in_rest:
                remaining = max(0.0, _rest_until - now)
                if remaining <= 0:
                    _in_rest = False
                    rep_phase = "EXTEND"
                    print(f"\nSet {current_set}/{sets} – go!")
                else:
                    h_frame, w_frame = annotated.shape[:2]
                    overlay = annotated.copy()
                    cv2.rectangle(overlay, (0, 0), (w_frame, h_frame),
                                  (20, 20, 60), -1)
                    cv2.addWeighted(overlay, 0.55, annotated, 0.45, 0, annotated)
                    cv2.putText(annotated,
                                f"REST  {remaining:.0f}s",
                                (w_frame // 2 - 140, h_frame // 2 - 20),
                                cv2.FONT_HERSHEY_SIMPLEX, 2.2, COL_YELLOW, 4, cv2.LINE_AA)
                    cv2.putText(annotated,
                                f"Next: Set {current_set}/{sets}  ({reps_per_set} reps)",
                                (w_frame // 2 - 200, h_frame // 2 + 50),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.9, COL_WHITE, 2, cv2.LINE_AA)
                    if display:
                        cv2.imshow(WIN, annotated)
                        key = cv2.waitKey(1) & 0xFF
                        if key in (ord("q"), ord("Q"), 27):
                            break
                    continue  # skip pose processing during rest

            # ---- ALL SETS DONE -----------------------------------------
            if _session_done:
                h_frame, w_frame = annotated.shape[:2]
                overlay = annotated.copy()
                cv2.rectangle(overlay, (0, 0), (w_frame, h_frame),
                              (0, 80, 0), -1)
                cv2.addWeighted(overlay, 0.55, annotated, 0.45, 0, annotated)
                cv2.putText(annotated,
                            "All sets complete!  Great work!",
                            (w_frame // 2 - 280, h_frame // 2),
                            cv2.FONT_HERSHEY_SIMPLEX, 1.3, COL_WHITE, 3, cv2.LINE_AA)
                if display:
                    cv2.imshow(WIN, annotated)
                    cv2.waitKey(3000)
                break

            if results.pose_landmarks:
                lm = results.pose_landmarks.landmark

                # ---- ROM CALIBRATION PHASE (10 s) -----------------------
                if _in_calibration:
                    vis_ok_c = all(lm[e].visibility >= VIS_THRESHOLD
                                   for e in (lm_A_enum, lm_B_enum, lm_C_enum))
                    if vis_ok_c:
                        def xy_c(e):
                            p = lm[e]; return (p.x, p.y)
                        ang_c = calculate_angle(xy_c(lm_A_enum),
                                                xy_c(lm_B_enum),
                                                xy_c(lm_C_enum))
                        _calib_angles.append(ang_c)
                        if _calib_start is None:
                            _calib_start = now

                    elapsed_c = (now - _calib_start) if _calib_start else 0
                    remaining_c = max(0, ROM_CALIB_DURATION_S - elapsed_c)

                    # Draw calibration overlay
                    h_c, w_c = annotated.shape[:2]
                    overlay_c = annotated.copy()
                    cv2.rectangle(overlay_c, (0, 0), (w_c, 80), (40, 40, 140), -1)
                    cv2.addWeighted(overlay_c, 0.7, annotated, 0.3, 0, annotated)
                    cur_ang_str = f"{_calib_angles[-1]:.0f}\u00b0" if _calib_angles else "--"
                    cv2.putText(annotated,
                                f"ROM Calibration  {remaining_c:.0f}s  "
                                f"move {side.lower()} {joint} freely   angle={cur_ang_str}",
                                (12, 52), cv2.FONT_HERSHEY_SIMPLEX, 0.85,
                                COL_YELLOW, 2, cv2.LINE_AA)

                    if _calib_start and elapsed_c >= ROM_CALIB_DURATION_S:
                        # Finish calibration
                        _in_calibration = False
                        if _calib_angles:
                            calib_max = max(_calib_angles)   # best extension
                            calib_min = min(_calib_angles)   # best flexion
                            print(f"\nROM Calibration: max extension={calib_max:.1f}°  "
                                  f"min flexion={calib_min:.1f}°")

                            # Adapt thresholds
                            if calib_max < EXTEND_THRESHOLD - 10:
                                active_ext_thr = round(calib_max * 0.92, 1)
                                rom_limited = True
                                print(f"  ⚠ Limited extension – using {active_ext_thr:.1f}° threshold")
                            if calib_min > FLEX_THRESHOLD + 10:
                                active_flex_thr = round(calib_min * 1.08, 1)
                                rom_limited = True
                                print(f"  ⚠ Limited flexion  – using {active_flex_thr:.1f}° threshold")
                            if rom_limited:
                                print("  Session will be flagged as LIMITED ROM")
                        # Apply intake safety limits (use more conservative => higher angle)
                        if _safe_limits:
                            safe_thr = _safe_limits["rep_target"]
                            if safe_thr > active_flex_thr:
                                active_flex_thr = safe_thr
                                print(f"  Intake limit applied: flex threshold \u2192 {active_flex_thr:.0f}\u00b0")
                        print(f"Starting Set 1/{sets} – go!")
                    if display:
                        cv2.imshow(WIN, annotated)
                        cv2.waitKey(1)
                    continue  # skip rep logic during calibration

                # Draw full skeleton
                mp_draw.draw_landmarks(
                    annotated, results.pose_landmarks,
                    mp_pose.POSE_CONNECTIONS,
                    landmark_drawing_spec=mp_style.get_default_pose_landmarks_style(),
                )

                # Extract the three joint points (normalised coords)
                def xy(enum):
                    p = lm[enum]
                    return (p.x, p.y)

                def px(enum):
                    p = lm[enum]
                    return (int(p.x * w), int(p.y * h))

                vis_ok = all(lm[e].visibility >= VIS_THRESHOLD
                             for e in (lm_A_enum, lm_B_enum, lm_C_enum))

                if vis_ok:
                    A, B, C = xy(lm_A_enum), xy(lm_B_enum), xy(lm_C_enum)
                    angle = calculate_angle(A, B, C)

                    # --- 3-phase rep state machine (using adaptive thresholds) ---
                    if rep_phase == "EXTEND":
                        if angle >= active_ext_thr:
                            rep_phase = "FLEX"

                    elif rep_phase == "FLEX":
                        if angle <= active_flex_thr:
                            rep_phase = "RETURN"

                    elif rep_phase == "RETURN":
                        if angle >= active_ext_thr:
                            # Full rep completed!
                            reps += 1
                            reps_this_set += 1
                            rep_times.append(now - _last_rep_time)
                            _last_rep_time = now
                            good_job_show_until = now + GOOD_JOB_DISPLAY_S
                            print(f"Good job! Set {current_set}/{sets}  Rep {reps_this_set}/{reps_per_set}")
                            rep_phase = "FLEX"   # immediately look for next rep

                            # ---- Check if set is complete ---------------
                            if reps_this_set >= reps_per_set:
                                sets_completed += 1
                                if sets_completed >= sets:
                                    _session_done = True
                                    print(f"\nAll {sets} sets complete! Great work, {patient_name}!")
                                else:
                                    current_set  += 1
                                    reps_this_set = 0
                                    _in_rest      = True
                                    _rest_until   = now + REST_DURATION_S
                                    print(f"\nSet {sets_completed}/{sets} done!  "
                                          f"Rest {REST_DURATION_S}s …")

                    # Highlight the three tracked joints
                    for enum, label in zip((lm_A_enum, lm_B_enum, lm_C_enum), pt_names):
                        pt = px(enum)
                        is_vertex = (enum == lm_B_enum)
                        colour = (
                            COL_GREEN  if (is_vertex and rep_phase == "RETURN") else
                            COL_ORANGE if (is_vertex and rep_phase == "FLEX")   else
                            COL_TEAL
                        )
                        cv2.circle(annotated, pt, 10, colour, -1)
                        cv2.circle(annotated, pt, 12, (0, 200, 200), 2)
                        cv2.putText(annotated, label, (pt[0] + 14, pt[1] + 5),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.45,
                                    COL_WHITE, 1, cv2.LINE_AA)

                    # Draw arc at vertex (B)
                    _draw_angle_arc(annotated, px(lm_B_enum), angle, rep_phase,
                                    zone=_angle_zone)

                    # ---- Zone safety check (intake safe limits) -------
                    if _safe_limits:
                        _angle_zone = (
                            "stop" if angle <= _safe_limits["stop_angle"] else
                            "warn" if angle <= _safe_limits["warn_angle"] else
                            "safe"
                        )
                    else:
                        _angle_zone = "safe"

                    # ---- Stability anchor monitoring -------------------
                    if not _anchor_baseline_set and anchors:
                        # Capture baseline on the first valid frame after calibration
                        all_anc_vis = all(
                            lm[ae].visibility >= VIS_THRESHOLD
                            for ae, _, _ in anchors
                        )
                        if all_anc_vis:
                            for ae, _, _ in anchors:
                                p = lm[ae]
                                _anchor_baseline[ae] = (p.x, p.y)
                                _anchor_drift_buf[ae] = []
                            _anchor_baseline_set = True
                            print("Stability baseline captured.")
                    elif _anchor_baseline_set:
                        for ae, warn_text, thresh in anchors:
                            if lm[ae].visibility < VIS_THRESHOLD:
                                continue
                            p = lm[ae]
                            bx, by = _anchor_baseline[ae]
                            drift = ((p.x - bx) ** 2 + (p.y - by) ** 2) ** 0.5
                            buf = _anchor_drift_buf.setdefault(ae, [])
                            buf.append(drift > thresh)
                            # Keep only the last STABILITY_WARN_FRAMES values
                            if len(buf) > STABILITY_WARN_FRAMES:
                                _anchor_drift_buf[ae] = buf[-STABILITY_WARN_FRAMES:]
                            # Warn when >70 % of recent frames are unstable
                            if (len(_anchor_drift_buf[ae]) >= 10 and
                                    sum(_anchor_drift_buf[ae]) /
                                    len(_anchor_drift_buf[ae]) > 0.70):
                                _active_warnings.append((ae, warn_text))
                                # Draw a red pulsing ring on the offending joint
                                pt_a = px(ae)
                                cv2.circle(annotated, pt_a, 22, (0, 0, 255), 4)
                                cv2.putText(annotated, warn_text,
                                            (pt_a[0] + 28, pt_a[1] + 6),
                                            cv2.FONT_HERSHEY_SIMPLEX, 0.62,
                                            (0, 0, 255), 2, cv2.LINE_AA)
                        if _active_warnings:
                            _stability_violation_frames += 1

                    # Collect metrics
                    if not (_safe_limits and _angle_zone == "stop"):
                        # Don't count reps or record data when in stop zone
                        best_angle_seen = min(best_angle_seen, angle)
                        angle_samples.append(angle)
                        if len(angle_samples) > 1800:
                            angle_samples = angle_samples[-900:]

            # Zone alert overlay (outside the vis_ok block so it stays on screen)
            if _safe_limits and _angle_zone in ("warn", "stop") and not _in_calibration:
                _draw_zone_alert(annotated,
                                 _angle_zone,
                                 _safe_limits["warn_angle"],
                                 _safe_limits["stop_angle"])

            # Write live state to DB every LIVE_WRITE_EVERY frames
            _live_frame += 1
            if _live_frame % LIVE_WRITE_EVERY == 0:
                _write_live_state(angle)

            # --- Overlay UI ---
            if now < good_job_show_until:
                _draw_good_job(annotated, reps)

            # Stability banner (shown below HUD, only during active exercise)
            if _active_warnings and not _in_rest and not _in_calibration:
                _draw_stability_alert(annotated, [w for _, w in _active_warnings])

            _draw_hud(annotated, joint, side, angle, rep_phase, reps,
                      current_set=current_set, sets=sets,
                      reps_this_set=reps_this_set, reps_per_set=reps_per_set,
                      patient_name=patient_name,
                      rom_limited=rom_limited,
                      active_flex_thr=active_flex_thr,
                      active_ext_thr=active_ext_thr,
                      stability_ok=not bool(_active_warnings),
                      patient_phase=_safe_limits["phase"] if _safe_limits else "",
                      warn_angle=_safe_limits["warn_angle"] if _safe_limits else 0.0,
                      stop_angle=_safe_limits["stop_angle"] if _safe_limits else 0.0)

            # --- Display ---
            if display:
                cv2.imshow(WIN, annotated)
                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), ord("Q"), 27):  # Q or Esc
                    break
                # Quit if window was closed
                if cv2.getWindowProperty(WIN, cv2.WND_PROP_VISIBLE) < 1:
                    break
            else:
                # Headless: print to terminal every ~15 frames
                if angle is not None:
                    phase_hint = {"EXTEND": "straighten", "FLEX": "bend down", "RETURN": "return up"}.get(rep_phase, "")
                    print(f"\r  {side} {joint}: {angle:6.1f}°  phase={rep_phase} ({phase_hint})  reps={reps}   ",
                          end="", flush=True)

    finally:
        cap.release()
        pose.close()
        if display:
            cv2.destroyAllWindows()
        # Clear the live-state row so the dashboard shows "no active session"
        try:
            if os.path.exists(_db_path_live):
                import sqlite3 as _sq
                with _sq.connect(_db_path_live, timeout=2) as _c:
                    _c.execute("DELETE FROM live_state WHERE key='current'")
        except Exception:
            pass
        print()  # newline after any \r output
        # Mark incomplete sets if session was aborted mid-way
        if not _session_done and reps_this_set > 0:
            sets_completed = max(sets_completed, 0)

    # -----------------------------------------------------------------------
    # End-of-session: compute score and save to the RehabAI database
    # -----------------------------------------------------------------------
    duration_s = time.time() - _session_start

    # Flexion score (30 pts)
    if best_angle_seen   <= 60:  flex_score = 30
    elif best_angle_seen <= 90:  flex_score = 20
    elif best_angle_seen <= 120: flex_score = 10
    else:                        flex_score = 0

    # Rep score (30 pts, up to 10 reps)
    rep_score = min(30, reps * 3)

    # Consistency score (20 pts)
    if len(rep_times) >= 2:
        cons_score = max(0, int(20 * (1.0 - float(np.std(rep_times)) / 3.0)))
    else:
        cons_score = 10

    # Smoothness + stability from angle history (20 pts)
    if len(angle_samples) >= 10:
        changes = [abs(angle_samples[i] - angle_samples[i - 1])
                   for i in range(1, len(angle_samples))]
        smooth_score = max(0, int(20 * (1.0 - float(np.mean(changes)) / 10.0)))
        stability    = max(0.0, min(100.0, 100.0 - float(np.var(angle_samples)) * 0.05))
    else:
        smooth_score = 10
        stability    = 70.0

    total_score = min(100, flex_score + rep_score + cons_score + smooth_score)

    print(f"\nSession: {reps} reps  |  best angle {best_angle_seen:.1f}\u00b0  "
          f"|  score {total_score}/100  ({duration_s:.0f}s)")

    # Save to the shared RehabAI SQLite database
    if os.path.exists(_DB_PATH):
        try:
            import sqlite3 as _sql
            _ts = time.strftime("%Y-%m-%d %H:%M")
            with _sql.connect(_DB_PATH) as _conn:
                _conn.execute("PRAGMA foreign_keys=ON")
                _conn.execute(
                    "INSERT INTO sessions "
                    "(patient_id, date, exercise_type, total_reps, best_angle, "
                    " stability_score, recovery_score, risk_flag, "
                    " flexion_score, consistency_score, smoothness_score, "
                    " sets_completed, target_sets, reps_per_set, "
                    " rom_limited, rom_flex_used, rom_extend_used) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        patient_id, _ts, f"{joint}_flexion",
                        reps, round(best_angle_seen, 1),
                        round(stability, 1), total_score,
                        1 if (total_score < 40 and reps < 3) else 0,
                        flex_score, cons_score, smooth_score,
                        sets_completed, sets, reps_per_set,
                        int(rom_limited), round(active_flex_thr, 1),
                        round(active_ext_thr, 1),
                    ),
                )
            print(f"Saved to dashboard \u2192 http://localhost:{os.environ.get('REHABAI_FLASK_PORT', 5000)}")
        except Exception as _e:
            print(f"(Could not save to database: {_e})")
    else:
        print(f"(DB not found at {_DB_PATH} \u2013 run 'python main.py' first to initialise)")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Track a single joint angle and celebrate when bent past 90°."
    )
    p.add_argument(
        "--joint", default="knee", choices=["knee", "elbow"],
        help="Joint to track (default: knee).",
    )
    p.add_argument(
        "--side", default="RIGHT", choices=["LEFT", "RIGHT",
                                            "left", "right"],
        help="Body side to track (default: RIGHT).",
    )
    p.add_argument(
        "--webcam", type=int, default=None,
        help=f"Camera device index (default: {WEBCAM_INDEX}).",
    )
    p.add_argument(
        "--webcam-path", default=None, metavar="PATH",
        help="Camera device path, e.g. /dev/video4. Takes priority over --webcam.",
    )
    p.add_argument(
        "--patient-id", type=int, default=None,
        help="Patient ID to associate this session with (from the RehabAI database).",
    )
    p.add_argument(
        "--headless", action="store_true",
        help="No display window – print angle to terminal only.",
    )
    p.add_argument(
        "--sets", type=int, default=DEFAULT_SETS,
        help=f"Number of sets in the program (default: {DEFAULT_SETS}).",
    )
    p.add_argument(
        "--reps-per-set", type=int, default=DEFAULT_REPS_PER_SET,
        help=f"Reps per set (default: {DEFAULT_REPS_PER_SET}).",
    )
    return p.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    run_tracker(
        joint=args.joint,
        side=args.side,
        webcam_index=args.webcam,
        webcam_path=args.webcam_path,
        patient_id=args.patient_id,
        headless=args.headless,
        sets=args.sets,
        reps_per_set=args.reps_per_set,
    )
