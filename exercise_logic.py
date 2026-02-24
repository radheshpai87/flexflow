"""
exercise_logic.py
-----------------
State machine for knee-flexion rehabilitation exercises.
Counts reps, tracks best (most flexed) angle, and generates form feedback.
"""

import time
from collections import deque


# Angle thresholds (degrees)
EXTENDED_THRESHOLD = 150   # leg is considered "extended" above this
FLEXED_THRESHOLD   = 90    # leg is considered "flexed" below this

# Feedback velocity threshold (deg/frame) – movement too fast if exceeded
FAST_MOVEMENT_VELOCITY = 15.0

# Minimum angle reached before a rep is "counted"
MIN_FLEX_FOR_REP = 100     # must go below this to credit a rep

# States
STATE_EXTENDED  = "extended"
STATE_FLEXING   = "flexing"
STATE_FLEXED    = "flexed"
STATE_EXTENDING = "extending"


class ExerciseTracker:
    """
    Tracks knee-flexion repetitions using a 4-state machine.

    Cycle:  extended  →  flexing  →  flexed  →  extending  →  extended  (+1 rep)

    Hysteresis of ±5° on both thresholds prevents noise-triggered false reps.
    """

    HYSTERESIS = 5  # degrees

    def __init__(self):
        self.state: str = STATE_EXTENDED
        self.reps: int = 0
        self.best_angle: float = 180.0   # smaller = more flexed
        self._rep_start_time: float | None = None
        self.rep_durations: list[float] = []   # seconds per rep
        self._flex_reached_in_cycle: bool = False

    # ------------------------------------------------------------------
    # Core update
    # ------------------------------------------------------------------

    def update(self, angle: float) -> None:
        """
        Feed the current knee angle. Updates state, rep count, best angle.

        Args:
            angle: current knee angle in degrees.
        """
        # Track best (most flexed) angle seen
        if angle < self.best_angle:
            self.best_angle = angle

        h = self.HYSTERESIS

        if self.state == STATE_EXTENDED:
            # Started extending – wait for leg to begin bending
            if angle < EXTENDED_THRESHOLD - h:
                self.state = STATE_FLEXING
                self._rep_start_time = time.time()
                self._flex_reached_in_cycle = False

        elif self.state == STATE_FLEXING:
            if angle < FLEXED_THRESHOLD - h:
                self.state = STATE_FLEXED
                self._flex_reached_in_cycle = True
            elif angle > EXTENDED_THRESHOLD + h:
                # Went back without full flex – reset without counting
                self.state = STATE_EXTENDED

        elif self.state == STATE_FLEXED:
            if angle > FLEXED_THRESHOLD + h:
                self.state = STATE_EXTENDING

        elif self.state == STATE_EXTENDING:
            if angle > EXTENDED_THRESHOLD - h:
                self.state = STATE_EXTENDED
                if self._flex_reached_in_cycle:
                    self.reps += 1
                    if self._rep_start_time is not None:
                        duration = time.time() - self._rep_start_time
                        self.rep_durations.append(duration)
                    self._flex_reached_in_cycle = False
            elif angle < FLEXED_THRESHOLD - h:
                # Went back into flexion before extending fully
                self.state = STATE_FLEXED

    # ------------------------------------------------------------------
    # Feedback
    # ------------------------------------------------------------------

    def get_feedback(self, angle: float, velocity: float) -> str:
        """
        Return a corrective feedback string based on current angle and velocity.

        Args:
            angle:    current knee angle in degrees.
            velocity: angular velocity in deg/frame.

        Returns:
            A short guidance string for on-screen display.
        """
        if velocity > FAST_MOVEMENT_VELOCITY:
            return "Slow Down"

        if angle < 60:
            return "Bend More"

        if 90 <= angle <= 120:
            return "Good Form"

        if self.state == STATE_EXTENDING and angle < EXTENDED_THRESHOLD - 10:
            return "Full Extension Needed"

        if self.state in (STATE_FLEXING, STATE_FLEXED) and angle > MIN_FLEX_FOR_REP:
            return "Bend More"

        return "Keep Going"

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------

    def reset(self) -> None:
        """Reset the tracker for a new session."""
        self.__init__()
