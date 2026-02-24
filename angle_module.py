"""
angle_module.py
---------------
Joint angle calculation and velocity utilities.
All functions operate on plain (x, y) tuples / numpy arrays.

NOTE: angle_velocity returns deg/second (not deg/frame).
Pass the measured frame dt for frame-rate-independent thresholds.
"""

import numpy as np
from collections import deque
from typing import Tuple
import config


def calculate_angle(
    A: Tuple[float, float],
    B: Tuple[float, float],
    C: Tuple[float, float],
) -> float:
    """
    Calculate the angle at joint B formed by points A-B-C.

    Args:
        A: proximal point (e.g. hip)  – (x, y)
        B: vertex point (e.g. knee)   – (x, y)
        C: distal point (e.g. ankle)  – (x, y)

    Returns:
        Angle in degrees [0, 180].

    Example:
        >>> calculate_angle((0, 1), (0, 0), (1, 0))
        90.0
    """
    a = np.array(A, dtype=float)
    b = np.array(B, dtype=float)
    c = np.array(C, dtype=float)

    BA = a - b
    BC = c - b

    norm_BA = np.linalg.norm(BA)
    norm_BC = np.linalg.norm(BC)

    # Guard against zero-length vectors (landmarks stacked on top of each other)
    if norm_BA < 1e-6 or norm_BC < 1e-6:
        return 0.0

    cos_theta = np.dot(BA, BC) / (norm_BA * norm_BC)
    # Clamp to [-1, 1] to prevent NaN from floating-point overshoot
    cos_theta = np.clip(cos_theta, -1.0, 1.0)

    angle = float(np.degrees(np.arccos(cos_theta)))
    return angle


def angle_velocity(history: deque, dt: float = 1 / 30) -> float:
    """
    Compute instantaneous angular speed in **degrees per second**.

    Args:
        history: deque of recent angle readings (need at least 2 entries).
        dt:      elapsed time since last frame in seconds (default: 1/30 s).

    Returns:
        Angular speed in deg/s.  0.0 if history has < 2 entries or dt == 0.
    """
    if len(history) < 2 or dt <= 0:
        return 0.0
    return abs(float(history[-1]) - float(history[-2])) / dt


def angle_smoothed(history: deque, window: int = config.SMOOTH_WINDOW) -> float:
    """
    Return the moving average of the last `window` angle readings.
    Useful for display to reduce jitter.
    """
    if not history:
        return 0.0
    samples = list(history)[-window:]
    return float(np.mean(samples))