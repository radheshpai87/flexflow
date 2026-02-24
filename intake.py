"""
intake.py
---------
Patient intake classification, safe angle limits, and exercise plan generation.

Phases
------
  ACUTE        – 0-2 weeks post-surgery, OR pain > 7, OR no doctor clearance
  SUB_ACUTE    – 2-6 weeks post-surgery, pain 4-6, partial clearance
  RECOVERY     – 6+ weeks post-surgery, pain < 4, doctor cleared
  NON_SURGICAL – No surgery; postural correction / mild pain

Safe-angle Vocabulary (MediaPipe angle space)
---------------------------------------------
  180° = joint fully extended / straight
  lower angle = more flexion (more bent)

  rep_target  – the angle the patient should reach to complete a rep
                (becomes the active_flex_thr in the tracker)
  warn_angle  – if angle drops BELOW this, show "⚠ Reduce angle" caution
  stop_angle  – if angle drops BELOW this, show "🚨 STOP" danger alert
  extend_thr  – extension threshold (always 160°; same across phases)

The safety rule is:  rep_target > warn_angle > stop_angle
"""

# ---------------------------------------------------------------------------
# Phase classification
# ---------------------------------------------------------------------------

def classify_phase(intake: dict) -> str:
    """
    Return one of:  ACUTE  |  SUB_ACUTE  |  RECOVERY  |  NON_SURGICAL
    """
    if not intake.get("had_surgery"):
        return "NON_SURGICAL"

    weeks   = int(intake.get("weeks_post_surgery") or 0)
    pain    = int(intake.get("pain_level")         or 0)
    cleared = bool(intake.get("doctor_clearance"))

    if weeks <= 2 or pain > 7 or not cleared:
        return "ACUTE"
    elif weeks <= 6 or pain >= 4:
        return "SUB_ACUTE"
    else:
        return "RECOVERY"


# ---------------------------------------------------------------------------
# Phase display metadata
# ---------------------------------------------------------------------------

PHASE_META = {
    "ACUTE": {
        "label":       "Acute Phase",
        "emoji":       "🔴",
        "colour_hex":  "#F87171",
        "badge_bg":    "rgba(248,113,113,0.10)",
        "description": "0-2 weeks post-surgery or high pain. Very conservative movement limits.",
    },
    "SUB_ACUTE": {
        "label":       "Sub-Acute Phase",
        "emoji":       "🟡",
        "colour_hex":  "#FBBF24",
        "badge_bg":    "rgba(251,191,36,0.10)",
        "description": "2-6 weeks post-surgery. Gradually increasing range of motion.",
    },
    "RECOVERY": {
        "label":       "Recovery Phase",
        "emoji":       "🟢",
        "colour_hex":  "#34D399",
        "badge_bg":    "rgba(52,211,153,0.10)",
        "description": "6+ weeks post-surgery, doctor cleared. Working toward full ROM.",
    },
    "NON_SURGICAL": {
        "label":       "Posture Correction",
        "emoji":       "🔵",
        "colour_hex":  "#4F8CFF",
        "badge_bg":    "rgba(79,140,255,0.10)",
        "description": "No surgery. Postural improvement or mild pain management.",
    },
}


# ---------------------------------------------------------------------------
# Safe angle limits
# (rep_target, warn_angle, stop_angle)
#   rep_target  – patient should aim to reach this angle (flex threshold)
#   warn_angle  – below this angle → "⚠ Reduce angle slightly"
#   stop_angle  – below this angle → "🚨 STOP immediately"
# ---------------------------------------------------------------------------

_LIMITS: dict[tuple, tuple] = {
    # Knee surgery
    ("ACUTE",        "knee"):  (120, 105,  95),
    ("SUB_ACUTE",    "knee"):  (100,  85,  70),
    ("RECOVERY",     "knee"):  ( 90,  70,  50),
    ("NON_SURGICAL", "knee"):  ( 80,  60,  40),

    # Elbow surgery
    ("ACUTE",        "elbow"): (120, 105,  95),
    ("SUB_ACUTE",    "elbow"): (100,  80,  65),
    ("RECOVERY",     "elbow"): ( 85,  65,  45),
    ("NON_SURGICAL", "elbow"): ( 75,  55,  35),

    # Neck (cervical flexion) — nose→shoulder_mid→hip_mid angle
    # Neutral ≈ 160-170°, flexed forward ≈ 120-140°
    ("ACUTE",        "neck"): (150, 140, 130),
    ("SUB_ACUTE",    "neck"): (145, 135, 120),
    ("RECOVERY",     "neck"): (140, 125, 110),
    ("NON_SURGICAL", "neck"): (135, 120, 105),
}

# Extension thresholds per joint — angle above which we consider "extended"
_EXTEND_THR = {
    "knee":  160.0,
    "elbow": 160.0,
    "neck":  158.0,   # nose-shoulderMid-hipMid is ~160-170 neutral
}
EXTEND_THR = 160.0   # default fallback


def get_safe_limits(phase: str, joint: str) -> dict:
    """
    Returns a dict with:
        rep_target   – flex threshold to count a rep (°)
        warn_angle   – angle below which a caution warning fires (°)
        stop_angle   – angle below which a STOP / danger alert fires (°)
        extend_thr   – extension threshold (°)
        phase        – phase name passed back for convenience
    """
    rep_target, warn_angle, stop_angle = _LIMITS.get(
        (phase, joint.lower()),
        (80, 55, 35),   # safe fallback
    )
    ext = _EXTEND_THR.get(joint.lower(), EXTEND_THR)
    return {
        "rep_target":  float(rep_target),
        "warn_angle":  float(warn_angle),
        "stop_angle":  float(stop_angle),
        "extend_thr":  float(ext),
        "phase":       phase,
    }


def angle_zone(angle: float, warn_angle: float, stop_angle: float) -> str:
    """
    Map a live angle value to one of three zones:
        'safe'  – within safe limits            → green  ✅
        'warn'  – approaching / slightly over   → orange ⚠
        'stop'  – exceeds dangerous limit       → red    🚨
    """
    if angle <= stop_angle:
        return "stop"
    if angle <= warn_angle:
        return "warn"
    return "safe"


ZONE_MESSAGES = {
    "safe": "Good posture. Maintain alignment.",
    "warn": "Reduce angle slightly. Avoid strain.",
    "stop": "STOP immediately. Exceeds your safe recovery limit.",
}


# ---------------------------------------------------------------------------
# Exercise plan generation
# ---------------------------------------------------------------------------

_PLANS: dict[str, dict[str, list]] = {
    "ACUTE": {
        "knee": [
            {"name": "Straight Leg Raise",        "sets": 2, "reps": 10, "rest_s": 60},
            {"name": "Ankle Pumps",                "sets": 3, "reps": 15, "rest_s": 30},
            {"name": "Quad Sets (isometric hold)", "sets": 3, "reps": 10, "rest_s": 45},
        ],
        "elbow": [
            {"name": "Gentle Pendulum Swing",      "sets": 2, "reps": 10, "rest_s": 60},
            {"name": "Passive Elbow Flex (≤90°)",  "sets": 2, "reps": 10, "rest_s": 45},
            {"name": "Wrist Circles",              "sets": 2, "reps": 15, "rest_s": 30},
        ],
    },
    "SUB_ACUTE": {
        "knee": [
            {"name": "Seated Knee Flexion",        "sets": 3, "reps": 12, "rest_s": 45},
            {"name": "Mini Squats (to 60°)",        "sets": 3, "reps": 10, "rest_s": 45},
            {"name": "Standing Calf Raise",        "sets": 3, "reps": 15, "rest_s": 30},
            {"name": "Side-Lying Leg Raise",        "sets": 2, "reps": 12, "rest_s": 30},
        ],
        "elbow": [
            {"name": "Elbow Flexion / Extension",  "sets": 3, "reps": 12, "rest_s": 45},
            {"name": "Forearm Supination",         "sets": 2, "reps": 15, "rest_s": 30},
            {"name": "Light Bicep Curl",           "sets": 3, "reps": 10, "rest_s": 45},
        ],
    },
    "RECOVERY": {
        "knee": [
            {"name": "Full Knee Flexion",          "sets": 3, "reps": 12, "rest_s": 30},
            {"name": "Bodyweight Squat",           "sets": 3, "reps": 10, "rest_s": 30},
            {"name": "Step-Ups",                   "sets": 3, "reps": 12, "rest_s": 30},
            {"name": "Leg Press (light)",          "sets": 3, "reps": 10, "rest_s": 45},
            {"name": "Walking 5 min",              "sets": 1, "reps":  1, "rest_s": 60},
        ],
        "elbow": [
            {"name": "Full Elbow Flexion/Extension","sets": 3, "reps": 15, "rest_s": 30},
            {"name": "Resistance Band Curl",       "sets": 3, "reps": 12, "rest_s": 30},
            {"name": "Modified Push-Ups",          "sets": 2, "reps": 10, "rest_s": 45},
            {"name": "Overhead Tricep Extension",  "sets": 3, "reps": 12, "rest_s": 30},
        ],
    },
    "NON_SURGICAL": {
        "knee": [
            {"name": "Wall Squat",                 "sets": 3, "reps": 12, "rest_s": 30},
            {"name": "Knee Flexion Stretch",        "sets": 3, "reps": 12, "rest_s": 30},
            {"name": "Hip Flexor Stretch",         "sets": 2, "reps": 10, "rest_s": 30},
            {"name": "Hamstring Stretch",          "sets": 2, "reps": 10, "rest_s": 30},
        ],
        "elbow": [
            {"name": "Elbow Flexion Curls",        "sets": 3, "reps": 15, "rest_s": 30},
            {"name": "Wrist Rotation",             "sets": 2, "reps": 20, "rest_s": 20},
            {"name": "Forearm Stretch",            "sets": 2, "reps": 10, "rest_s": 20},
        ],
    },
}

# ---- Neck plans (added to each phase) ----
for _phase, _plans_dict in _PLANS.items():
    _plans_dict["neck"] = {
        "ACUTE": [
            {"name": "Gentle Chin Tuck",           "sets": 2, "reps":  8, "rest_s": 45},
            {"name": "Isometric Neck Hold",        "sets": 2, "reps": 10, "rest_s": 45},
            {"name": "Shoulder Shrugs",            "sets": 2, "reps": 10, "rest_s": 30},
        ],
        "SUB_ACUTE": [
            {"name": "Neck Flexion / Extension",   "sets": 3, "reps": 10, "rest_s": 30},
            {"name": "Side Neck Tilt",             "sets": 2, "reps": 10, "rest_s": 30},
            {"name": "Chin Tuck with Hold",        "sets": 3, "reps": 10, "rest_s": 30},
        ],
        "RECOVERY": [
            {"name": "Full Neck ROM Circles",      "sets": 3, "reps": 12, "rest_s": 20},
            {"name": "Resistance Band Neck Flex",  "sets": 3, "reps": 10, "rest_s": 30},
            {"name": "Upper Trap Stretch",         "sets": 2, "reps": 10, "rest_s": 20},
        ],
        "NON_SURGICAL": [
            {"name": "Posture Correction Chin Tuck","sets": 3, "reps": 15, "rest_s": 20},
            {"name": "Neck Flexion Stretch",       "sets": 3, "reps": 12, "rest_s": 20},
            {"name": "Levator Scapulae Stretch",   "sets": 2, "reps": 10, "rest_s": 20},
        ],
    }[_phase]


def get_exercise_plan(phase: str, joint: str) -> list[dict]:
    """Return the recommended exercise list for this phase/joint combo."""
    return _PLANS.get(phase, {}).get(joint.lower(), [])


# ---------------------------------------------------------------------------
# Intake field definitions  (used by dashboard to render the form)
# ---------------------------------------------------------------------------

SURGERY_TYPES = [
    "ACL Reconstruction",
    "Knee Replacement (TKR)",
    "Meniscus Repair",
    "Hip Replacement",
    "Shoulder Reconstruction",
    "Rotator Cuff Repair",
    "Spine / Disc Surgery",
    "Other",
]

CURRENT_ISSUES = [
    "Knee Pain",
    "Back Pain",
    "Neck Pain",
    "Shoulder Stiffness",
    "Postural Imbalance",
    "Sports Injury",
    "Hip Pain",
    "Elbow Pain",
    "Other",
]

GOAL_OPTIONS = [
    "Reduce Pain",
    "Improve Mobility",
    "Improve Posture",
    "Strength Recovery",
    "Prevent Surgery",
    "Sports Performance",
    "General Fitness",
]

OCCUPATION_OPTIONS = [
    "Sedentary (desk work)",
    "Light Activity",
    "Active / Manual Labour",
    "Athlete / Sports Professional",
    "Student",
    "Other",
]

# ---------------------------------------------------------------------------
# Safety disclaimer
# ---------------------------------------------------------------------------

DISCLAIMER = (
    "This assistant does not replace professional medical advice. "
    "Always consult your physiotherapist before progressing exercises."
)
