"""
exercises/__init__.py
Register available exercises and expose a factory function.
"""

from exercises.base import BaseExercise
from exercises.knee_flexion import KneeFlexion

# Registry: slug → class
EXERCISE_REGISTRY: dict[str, type[BaseExercise]] = {
    "knee_flexion": KneeFlexion,
}


def get_exercise(slug: str) -> BaseExercise:
    """
    Instantiate an exercise by its slug name.
    Raises ValueError for unknown slugs.
    """
    cls = EXERCISE_REGISTRY.get(slug)
    if cls is None:
        available = ", ".join(EXERCISE_REGISTRY.keys())
        raise ValueError(f"Unknown exercise '{slug}'. Available: {available}")
    return cls()
