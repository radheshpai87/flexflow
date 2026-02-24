"""
exercises/base.py
-----------------
Abstract base class that every exercise must implement.
"""

from abc import ABC, abstractmethod


class BaseExercise(ABC):
    """
    Contract for a rehabilitation exercise tracker.

    Subclasses implement the joint triplet (which landmarks to use),
    their state machine, and their feedback rules.
    """

    # Display name (shown in UI and reports)
    name: str = "Unknown Exercise"
    # Which landmark group to pass as (A, B, C) for angle calculation
    # Values: keys from the landmarks_dict returned by PoseDetector
    joint_triplet: tuple[str, str, str] = ("hip", "knee", "ankle")

    # ----------------------------------------------------------------
    # Abstract interface
    # ----------------------------------------------------------------

    @abstractmethod
    def update(self, angle: float, dt: float) -> None:
        """
        Process one frame.

        Args:
            angle: current joint angle in degrees.
            dt:    elapsed time since last frame in seconds.
        """

    @abstractmethod
    def get_feedback(self, angle: float, speed_deg_s: float) -> str:
        """
        Return a corrective feedback string for on-screen display.

        Args:
            angle:       current joint angle in degrees.
            speed_deg_s: angular speed in degrees per second.
        """

    @property
    @abstractmethod
    def reps(self) -> int:
        """Number of completed repetitions."""

    @property
    @abstractmethod
    def state(self) -> str:
        """Current state machine state as a human-readable string."""

    @property
    @abstractmethod
    def best_angle(self) -> float:
        """
        Most extreme (most therapeutic) angle reached.
        For flexion exercises this is the minimum angle (deepest bend).
        """

    @property
    @abstractmethod
    def rep_durations(self) -> list[float]:
        """List of seconds taken for each completed repetition."""

    @abstractmethod
    def reset(self) -> None:
        """Reset to initial state for a new session."""
