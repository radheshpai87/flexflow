"""
stability_module.py
-------------------
Detects instability / fall risk based on:
  1. Shoulder height asymmetry
  2. Lateral body shift (nose off-centre)
  3. Angle variance over a rolling window

Score design:
  - Rolling window (not monotonically decreasing): the score reflects posture
    quality over the LAST N frames so it recovers when the patient stabilises.
  - Warm-up suppression: checks are disabled for the first STABILITY_WARMUP_FRAMES
    frames to avoid penalising normal start-of-session movement.
  - Deduction is normalised to dt (seconds), not frames, so it is
    frame-rate independent.
"""

import logging
import numpy as np
from collections import deque
import config

logger = logging.getLogger(__name__)


class StabilityMonitor:
    """
    Tracks postural stability metrics and computes a running stability score.

    Score is a rolling mean of per-frame quality (100 = perfect, 0 = constant
    violations), averaged over STABILITY_WINDOW frames.
    """

    def __init__(self):
        self._angle_window:  deque = deque(maxlen=config.STABILITY_WINDOW)
        # Rolling window of per-frame scores (0 or 100) for averaging
        self._score_window:  deque = deque(maxlen=config.STABILITY_WINDOW)
        self._frame_count:   int   = 0

        # Latest violation flags (for UI display)
        self.shoulder_tilt_risk:    bool = False
        self.lateral_shift_risk:    bool = False
        self.angle_variance_risk:   bool = False

    # ------------------------------------------------------------------
    # Per-frame update
    # ------------------------------------------------------------------

    def update(self, landmarks: dict, angle: float, dt: float = 1 / 30) -> None:
        """
        Update stability metrics for the current frame.

        Args:
            landmarks: dict from PoseDetector.process() – needs
                       'left_shoulder', 'right_shoulder', 'nose'.
            angle:     current joint angle in degrees.
            dt:        elapsed time since last frame (seconds).
        """
        self._angle_window.append(angle)
        self._frame_count += 1

        # Gracefully handle missing landmarks (e.g. pose not yet detected)
        if not landmarks:
            self._score_window.append(100.0)   # neutral – don't penalise absence
            return

        # Suppress checks during warm-up phase
        in_warmup = self._frame_count <= config.STABILITY_WARMUP_FRAMES

        if in_warmup:
            self.shoulder_tilt_risk  = False
            self.lateral_shift_risk  = False
            self.angle_variance_risk = False
            self._score_window.append(100.0)
            return

        # --- Shoulder tilt ---
        ls = landmarks.get("left_shoulder")
        rs = landmarks.get("right_shoulder")
        if ls is not None and rs is not None:
            self.shoulder_tilt_risk = abs(ls[1] - rs[1]) > config.SHOULDER_TILT_THRESHOLD
        else:
            # Unknown – do not penalise, but log
            self.shoulder_tilt_risk = False
            logger.debug("Shoulder landmarks missing – tilt check skipped")

        # --- Lateral shift ---
        nose = landmarks.get("nose")
        if nose is not None:
            self.lateral_shift_risk = abs(nose[0] - 0.5) > config.LATERAL_SHIFT_THRESHOLD
        else:
            self.lateral_shift_risk = False

        # --- Angle variance (only once enough history) ---
        if len(self._angle_window) >= 10:
            var = float(np.var(list(self._angle_window)))
            self.angle_variance_risk = var > config.ANGLE_VARIANCE_THRESHOLD
        else:
            self.angle_variance_risk = False

        # --- Per-frame score ---
        # Deduct from 100 proportional to time × number of active violations
        violations = sum([
            self.shoulder_tilt_risk,
            self.lateral_shift_risk,
            self.angle_variance_risk,
        ])
        deduction = violations * config.STABILITY_DEDUCTION_PER_S * dt
        frame_score = max(0.0, 100.0 - deduction * 100)
        self._score_window.append(frame_score)

        if violations:
            logger.debug("Stability violations (%d): %s", violations, self.risk_reasons())

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    def is_at_risk(self) -> bool:
        """Return True if any stability threshold is currently exceeded."""
        return (
            self.shoulder_tilt_risk
            or self.lateral_shift_risk
            or self.angle_variance_risk
        )

    def stability_score(self) -> float:
        """
        Return the rolling stability score in [0, 100].
        Reflects posture quality over the last STABILITY_WINDOW frames
        and recovers as the patient stabilises.
        """
        if not self._score_window:
            return 100.0
        return round(float(np.mean(self._score_window)), 1)

    def risk_reasons(self) -> list[str]:
        """Return a list of active risk labels (for display / report)."""
        reasons = []
        if self.shoulder_tilt_risk:
            reasons.append("Shoulder Tilt")
        if self.lateral_shift_risk:
            reasons.append("Lateral Shift")
        if self.angle_variance_risk:
            reasons.append("Erratic Movement")
        return reasons

    def reset(self) -> None:
        """Reset for a new session."""
        self.__init__()
