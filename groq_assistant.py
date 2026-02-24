"""
groq_assistant.py
-----------------
Groq AI integration for RehabAI.

Two entry-points:
  suggest_prescription(intake, joint)   → dict  — for doctors: draft a prescription
  get_exercise_tips(prescription, phase) → list[str] — for patients: movement cues

Set GROQ_API_KEY in your environment (or docker-compose.yml).

Model used: llama3-70b-8192  (fast, free tier available at console.groq.com)
"""

import json
import logging
import os
import re

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Client initialisation
# ---------------------------------------------------------------------------

def _get_client():
    """Return an initialised Groq client, raising if the key is missing."""
    try:
        from groq import Groq  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "groq package not installed. Run: pip install groq"
        ) from exc

    api_key = os.environ.get("GROQ_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "GROQ_API_KEY environment variable is not set. "
            "Get a free key at https://console.groq.com and add it to docker-compose.yml."
        )
    return Groq(api_key=api_key)


_MODEL = "llama-3.3-70b-versatile"


def _chat(system_prompt: str, user_prompt: str, max_tokens: int = 512) -> str:
    """Call the Groq chat API and return the assistant message content."""
    client = _get_client()
    resp = client.chat.completions.create(
        model=_MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user",   "content": user_prompt},
        ],
        max_tokens=max_tokens,
        temperature=0.3,
    )
    return resp.choices[0].message.content.strip()


# ---------------------------------------------------------------------------
# Doctor-side: prescription drafting
# ---------------------------------------------------------------------------

_RX_SYSTEM = """You are an expert physiotherapy AI assistant helping a licensed
physiotherapist draft exercise prescriptions. You must respond with valid JSON only —
no markdown, no code fences, no extra text. Respond with exactly this structure:
{
  "exercise_type": "<knee_flexion|elbow_flexion|neck_flexion>",
  "sets": <int 1-5>,
  "reps_per_set": <int 6-20>,
  "rest_s": <int 20-90>,
  "frequency_per_week": <int 1-7>,
  "notes": "<brief clinical rationale, max 2 sentences>",
  "safety_warnings": "<important safety considerations, max 2 sentences>"
}
Be conservative for acute/post-surgical patients. Prioritise safety over intensity.
"""


def suggest_prescription(intake: dict, joint: str = "knee") -> dict:
    """
    Use Groq to draft a prescription based on the patient's intake record.

    Parameters
    ----------
    intake : dict   — as returned by database.get_patient_intake()
    joint  : str    — 'knee' or 'elbow'

    Returns
    -------
    dict with keys: exercise_type, sets, reps_per_set, rest_s,
                    frequency_per_week, notes, safety_warnings
    """
    # Sensible fallback in case API is unavailable
    _defaults: dict = {
        "exercise_type":      f"{joint}_flexion",
        "sets":               3,
        "reps_per_set":       10,
        "rest_s":             30,
        "frequency_per_week": 3,
        "notes":              "Standard rehabilitation protocol. Adjust based on patient tolerance.",
        "safety_warnings":    "Stop immediately if sharp pain. Do not exceed the prescribed angle limits.",
    }

    phase  = intake.get("phase", "RECOVERY")
    weeks  = intake.get("weeks_post_surgery") or 0
    pain   = intake.get("pain_level") or 0
    clr    = "Yes" if intake.get("doctor_clearance") else "No"
    issues = []
    if intake.get("has_diabetes"):       issues.append("diabetes")
    if intake.get("has_hypertension"):   issues.append("hypertension")
    if intake.get("has_osteoporosis"):   issues.append("osteoporosis")
    if intake.get("has_neurological"):   issues.append("neurological condition")
    if intake.get("has_balance_issues"): issues.append("balance issues")
    conds  = ", ".join(issues) if issues else "none"
    goals  = intake.get("goals") or "general rehabilitation"
    restr  = intake.get("movement_restrictions") or "none specified"
    st     = intake.get("surgery_type") or "N/A"

    prompt = (
        f"Patient: {intake.get('age') or '?'}yo {intake.get('gender') or 'unknown'}, "
        f"phase={phase}, joint={joint}, surgery_type={st}, "
        f"weeks_post_surgery={weeks}, pain_level={pain}/10, "
        f"doctor_clearance={clr}, comorbidities={conds}, "
        f"goals={goals}, restrictions={restr}. "
        f"Please draft an appropriate exercise prescription."
    )

    try:
        raw = _chat(_RX_SYSTEM, prompt, max_tokens=400)
        # Strip any accidental markdown code fences
        raw = re.sub(r"```json?|```", "", raw).strip()
        data = json.loads(raw)
        # Validate expected keys
        for k in ("exercise_type", "sets", "reps_per_set", "rest_s",
                  "frequency_per_week", "notes", "safety_warnings"):
            if k not in data:
                raise ValueError(f"Missing key: {k}")
        logger.info("Groq prescription draft generated for phase=%s joint=%s", phase, joint)
        return data
    except Exception as exc:
        logger.warning("Groq prescription suggestion failed (%s), using defaults.", exc)
        return _defaults


# ---------------------------------------------------------------------------
# Patient-side: exercise movement tips
# ---------------------------------------------------------------------------

_TIPS_SYSTEM = """You are a friendly, encouraging physiotherapy coach guiding a patient
through their home exercise session. Write exactly 5 short, numbered movement tips for
the given exercise and recovery phase. Each tip must be one sentence, plain English,
no medical jargon. Focus on: posture, breathing, movement speed, pain monitoring,
and one motivational cue. Respond with a JSON array of 5 strings only — no other text."""


def get_exercise_tips(prescription: dict, phase: str) -> list[str]:
    """
    Generate 5 patient-friendly exercise cues for use in the exercise guide page.

    Parameters
    ----------
    prescription : dict  — as returned by database.get_prescription()
    phase        : str   — e.g. 'ACUTE', 'SUB_ACUTE', 'RECOVERY', 'NON_SURGICAL'

    Returns
    -------
    list of 5 str tip strings
    """
    _fallback = {
        "knee": [
            "Stand straight with feet shoulder-width apart before starting.",
            "Bend your knee slowly and smoothly — avoid jerky movements.",
            "Breathe out as you bend down, breathe in as you straighten up.",
            "Stop if you feel sharp pain — mild discomfort is normal.",
            "Great job taking control of your recovery! Consistency is key.",
        ],
        "elbow": [
            "Keep your upper arm close to your side throughout the movement.",
            "Bend your elbow slowly and smoothly — avoid swinging.",
            "Breathe out as you curl up, breathe in as you lower down.",
            "Stop if you feel sharp pain — mild discomfort is normal.",
            "You are doing great — every rep counts towards your recovery!",
        ],
        "neck": [
            "Sit upright with your shoulders relaxed before starting.",
            "Lower your chin toward your chest slowly — no jerky movements.",
            "Breathe out as you tilt forward, breathe in as you return.",
            "Stop immediately if you feel tingling, numbness, or dizziness.",
            "Excellent work — your neck will feel better with each session!",
        ],
    }
    joint = prescription.get("joint", "knee").lower()

    prompt = (
        f"Exercise: {prescription.get('exercise_type', joint + '_flexion')}, "
        f"phase={phase}, sets={prescription.get('sets')}, "
        f"reps={prescription.get('reps_per_set')}, "
        f"doctor_notes={prescription.get('notes') or 'none'}. "
        f"Give 5 numbered movement tips for the patient."
    )

    try:
        raw = _chat(_TIPS_SYSTEM, prompt, max_tokens=300)
        raw = re.sub(r"```json?|```", "", raw).strip()
        tips = json.loads(raw)
        if isinstance(tips, list) and len(tips) >= 3:
            return [str(t) for t in tips[:5]]
        raise ValueError("Bad tips format")
    except Exception as exc:
        logger.warning("Groq tips generation failed (%s), using fallback.", exc)
        return _fallback.get(joint, _fallback["knee"])
