"""
exercises/knee_flexion.py
--------------------------
Knee-flexion rehabilitation exercise tracker.

State machine:
  extended → flexing → flexed → extending → extended  (+1 rep)

All speed thresholds are in deg/second (frame-rate independent).
"""

import time
import config
from exercises.base import BaseExercise

# State constants
STATE_EXTENDED  = "extended"
STATE_FLEXING   = "flexing"
STATE_FLEXED    = "flexed"
STATE_EXTENDING = "extending"


class KneeFlexion(BaseExercise):
    """
    Tracks knee-flexion repetitions.

    Configuration pulled from config.py:
      KNEE_EXTENDED_THRESHOLD  – angle above which leg is 'extended' (default 150°)
      KNEE_FLEXED_THRESHOLD    – angle below which leg is 'flexed'   (default 90°)
      FAST_MOVEMENT_SPEED_DEG_S – max safe angular speed             (default 60 deg/s)
      EXERCISE_HYSTERESIS      – dead-band on threshold              (default 5°)
    """

    name = "Knee Flexion"
    joint_triplet = ("hip", "knee", "ankle")

    def __init__(self):
        self._state:    str   = STATE_EXTENDED
        self._reps:     int   = 0
        self._best:     float = 180.0
        self._rep_start: float | None = None
        self._durations: list[float] = []
        self._flex_reached: bool = False

        self.ext  = config.KNEE_EXTENDED_THRESHOLD
        self.flex = config.KNEE_FLEXED_THRESHOLD
        self.hyst = config.EXERCISE_HYSTERESIS

    # ----------------------------------------------------------------
    # BaseExercise interface
    # ----------------------------------------------------------------

    def update(self, angle: float, dt: float) -> None:
        if angle < self._best:
            self._best = angle

        h = self.hyst

        if self._state == STATE_EXTENDED:
            if angle < self.ext - h:
                self._state = STATE_FLEXING
                self._rep_start = time.monotonic()
                self._flex_reached = False

        elif self._state == STATE_FLEXING:
            if angle < self.flex - h:
                self._state = STATE_FLEXED
                self._flex_reached = True
            elif angle > self.ext + h:
                # Aborted before reaching full flex – reset without counting
                self._state = STATE_EXTENDED
                self._rep_start = None   # clear stale timestamp

        elif self._state == STATE_FLEXED:
            if angle > self.flex + h:
                self._state = STATE_EXTENDING

        elif self._state == STATE_EXTENDING:
            if angle > self.ext - h:
                self._state = STATE_EXTENDED
                if self._flex_reached:
                    self._reps += 1
                    if self._rep_start is not None:
                        self._durations.append(time.monotonic() - self._rep_start)
                    self._rep_start = None
                    self._flex_reached = False
            elif angle < self.flex - h:
                self._state = STATE_FLEXED

    def get_feedback(self, angle: float, speed_deg_s: float) -> str:
        if speed_deg_s > config.FAST_MOVEMENT_SPEED_DEG_S:
            return "Slow Down"
        if angle < 60:
            return "Bend More"
        if self.flex <= angle <= 120:
            return "Good Form"
        if self._state == STATE_EXTENDING and angle < self.ext - 10:
            return "Full Extension Needed"
        if self._state in (STATE_FLEXING, STATE_FLEXED) and angle > config.MIN_FLEX_FOR_REP:
            return "Bend More"
        return "Keep Going"

    @property
    def reps(self) -> int:
        return self._reps

    @property
    def state(self) -> str:
        return self._state

    @property
    def best_angle(self) -> float:
        return self._best

    @property
    def rep_durations(self) -> list[float]:
        return self._durations

    def reset(self) -> None:
        self.__init__()
