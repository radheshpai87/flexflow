"""
scoring.py
----------
Computes the overall recovery score (0–100) from four sub-components.
All weights and normalization caps are read from config.py so they can be
tuned via environment variables without code changes.

Sub-components:
  - Max flexion achieved      (config.SCORE_FLEXION_MAX    pts, default 30)
  - Stability score           (config.SCORE_STABILITY_MAX  pts, default 30)
  - Rep consistency           (config.SCORE_CONSISTENCY_MAX pts, default 20)
  - Movement smoothness       (config.SCORE_SMOOTHNESS_MAX  pts, default 20)
"""

import logging
import numpy as np
from collections import deque
from stability_module import StabilityMonitor
import config

logger = logging.getLogger(__name__)

# Rolling velocity history length (frames)
VELOCITY_WINDOW = 60


class Scorer:
    """Accumulates per-frame data and computes the final session score."""

    def __init__(self, stability_monitor: StabilityMonitor):
        self._stability = stability_monitor
        self._velocity_window: deque = deque(maxlen=VELOCITY_WINDOW)

    # ------------------------------------------------------------------
    # Per-frame update
    # ------------------------------------------------------------------

    def update(self, velocity_deg_s: float) -> None:
        """
        Call once per frame with the current angular speed (deg/s).
        Best angle is now owned by the exercise object – no duplicate tracking.
        """
        self._velocity_window.append(velocity_deg_s)

    # ------------------------------------------------------------------
    # Final score computation
    # ------------------------------------------------------------------

    def compute_recovery_score(
        self,
        best_angle: float,
        rep_durations: list[float],
    ) -> dict:
        """
        Compute the final recovery score breakdown.

        Args:
            best_angle:    most flexed angle achieved this session (from exercise.best_angle).
            rep_durations: list of seconds per completed rep (from exercise.rep_durations).

        Returns:
            dict with flexion_score, stability_score, consistency_score,
                      smoothness_score, total, level, stability_badge, best_angle.
        """
        flex_max  = config.SCORE_FLEXION_MAX
        stab_max  = config.SCORE_STABILITY_MAX
        cons_max  = config.SCORE_CONSISTENCY_MAX
        smooth_max = config.SCORE_SMOOTHNESS_MAX

        # --- Max flexion ---
        if best_angle <= 60:
            flexion_score = flex_max
        elif best_angle <= 90:
            flexion_score = int(flex_max * 2 / 3)
        elif best_angle <= 120:
            flexion_score = int(flex_max * 1 / 3)
        else:
            flexion_score = 0

        # --- Stability ---
        raw_stab = self._stability.stability_score()   # 0–100
        stability_score = round(raw_stab / 100 * stab_max, 1)

        # --- Rep consistency ---
        if len(rep_durations) < 2:
            consistency_score = cons_max // 2   # neutral
        else:
            stddev = float(np.std(rep_durations))
            consistency_score = int(
                max(0, cons_max * (1 - stddev / config.CONSISTENCY_STDDEV_CAP))
            )

        # --- Smoothness ---
        if len(self._velocity_window) < 5:
            smoothness_score = smooth_max // 2   # neutral
        else:
            vel_var = float(np.var(list(self._velocity_window)))
            smoothness_score = int(
                max(0, smooth_max * (1 - vel_var / config.SMOOTHNESS_VARIANCE_CAP))
            )

        total = int(flexion_score + stability_score + consistency_score + smoothness_score)
        total = min(100, max(0, total))

        level = self.get_level(total)
        stability_badge = raw_stab >= 80

        logger.debug(
            "Score: flex=%d stab=%.1f cons=%d smooth=%d total=%d",
            flexion_score, stability_score, consistency_score, smoothness_score, total,
        )

        return {
            "flexion_score":      flexion_score,
            "stability_score":    round(stability_score, 1),
            "consistency_score":  consistency_score,
            "smoothness_score":   smoothness_score,
            "total":              total,
            "level":              level,
            "stability_badge":    stability_badge,
            "best_angle":         round(best_angle, 1),
        }

    # ------------------------------------------------------------------
    # Gamification
    # ------------------------------------------------------------------

    @staticmethod
    def get_level(score: int) -> int:
        if score < config.LEVEL_2_THRESHOLD:
            return 1
        if score <= config.LEVEL_3_THRESHOLD:
            return 2
        return 3

    @staticmethod
    def level_label(level: int) -> str:
        return {1: "Beginner", 2: "Progressing", 3: "Advanced"}.get(level, "Unknown")
