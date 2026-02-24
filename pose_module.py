"""
pose_module.py
--------------
Wraps MediaPipe Pose detection. Extracts hip, knee, ankle landmarks and
draws the skeleton overlay on the frame.

Visibility filtering: landmarks with confidence below
config.LANDMARK_VISIBILITY_THRESHOLD are treated as occluded and the
entire landmarks_dict is returned as None to avoid bad angle calculations
from partially-visible poses.
"""

import logging
import cv2
import mediapipe as mp
import numpy as np
import config

logger = logging.getLogger(__name__)

# Which side to track by default – overridden by config / patient record
DEFAULT_SIDE = config.DEFAULT_SIDE

# Landmarks we care about for angle calculation
LANDMARK_MAP = {
    "RIGHT": {
        "shoulder": mp.solutions.pose.PoseLandmark.RIGHT_SHOULDER,
        "hip":      mp.solutions.pose.PoseLandmark.RIGHT_HIP,
        "knee":     mp.solutions.pose.PoseLandmark.RIGHT_KNEE,
        "ankle":    mp.solutions.pose.PoseLandmark.RIGHT_ANKLE,
    },
    "LEFT": {
        "shoulder": mp.solutions.pose.PoseLandmark.LEFT_SHOULDER,
        "hip":      mp.solutions.pose.PoseLandmark.LEFT_HIP,
        "knee":     mp.solutions.pose.PoseLandmark.LEFT_KNEE,
        "ankle":    mp.solutions.pose.PoseLandmark.LEFT_ANKLE,
    },
}

# Extra landmarks for stability checks (always need both sides)
STABILITY_LANDMARKS = {
    "left_shoulder":  mp.solutions.pose.PoseLandmark.LEFT_SHOULDER,
    "right_shoulder": mp.solutions.pose.PoseLandmark.RIGHT_SHOULDER,
    "nose":           mp.solutions.pose.PoseLandmark.NOSE,
    "left_hip":       mp.solutions.pose.PoseLandmark.LEFT_HIP,
    "right_hip":      mp.solutions.pose.PoseLandmark.RIGHT_HIP,
}


class PoseDetector:
    """Detects body pose in a video frame using MediaPipe."""

    def __init__(
        self,
        side: str = DEFAULT_SIDE,
        min_detection_confidence: float = config.MIN_DETECTION_CONFIDENCE,
        min_tracking_confidence: float = config.MIN_TRACKING_CONFIDENCE,
        model_complexity: int = config.MEDIAPIPE_MODEL_COMPLEXITY,
    ):
        self.side = side.upper()
        self.mp_pose = mp.solutions.pose
        self.mp_draw = mp.solutions.drawing_utils
        self.mp_drawing_styles = mp.solutions.drawing_styles
        self.vis_threshold = config.LANDMARK_VISIBILITY_THRESHOLD

        self.pose = self.mp_pose.Pose(
            model_complexity=model_complexity,
            min_detection_confidence=min_detection_confidence,
            min_tracking_confidence=min_tracking_confidence,
        )
        logger.debug(
            "PoseDetector initialised (side=%s, complexity=%d, vis_thresh=%.2f)",
            self.side, model_complexity, self.vis_threshold,
        )

    def process(self, frame: np.ndarray) -> tuple[np.ndarray, dict | None]:
        """
        Run pose detection on a BGR frame.

        Returns:
            annotated_frame: frame with skeleton drawn
            landmarks_dict: dict with keys 'hip', 'knee', 'ankle', 'shoulder'
                            (normalized (x,y) tuples) PLUS stability keys,
                            or None if no pose detected.
        """
        # MediaPipe expects RGB
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        rgb.flags.writeable = False
        results = self.pose.process(rgb)
        rgb.flags.writeable = True

        annotated = frame.copy()

        if not results.pose_landmarks:
            return annotated, None

        lm = results.pose_landmarks.landmark
        h, w = frame.shape[:2]
        side_map = LANDMARK_MAP[self.side]

        # --- Visibility check for key joints ---
        # If hip, knee, or ankle confidence is too low, treat as no detection
        key_enums = [side_map["hip"], side_map["knee"], side_map["ankle"]]
        for enum in key_enums:
            vis = lm[enum].visibility
            if vis < self.vis_threshold:
                logger.debug("Low visibility (%.2f) on landmark %s – skipping frame", vis, enum)
                # Still draw the skeleton so the user can see partial detection
                self.mp_draw.draw_landmarks(
                    annotated, results.pose_landmarks,
                    self.mp_pose.POSE_CONNECTIONS,
                    landmark_drawing_spec=self.mp_drawing_styles.get_default_pose_landmarks_style(),
                )
                return annotated, None

        # All key joints visible – draw full skeleton
        self.mp_draw.draw_landmarks(
            annotated,
            results.pose_landmarks,
            self.mp_pose.POSE_CONNECTIONS,
            landmark_drawing_spec=self.mp_drawing_styles.get_default_pose_landmarks_style(),
        )

        def get_xy(landmark_enum):
            p = lm[landmark_enum]
            return (p.x, p.y)  # normalized

        def get_pixel(landmark_enum):
            p = lm[landmark_enum]
            return (int(p.x * w), int(p.y * h))

        landmarks_dict = {
            "shoulder": get_xy(side_map["shoulder"]),
            "hip":      get_xy(side_map["hip"]),
            "knee":     get_xy(side_map["knee"]),
            "ankle":    get_xy(side_map["ankle"]),
        }

        # Add stability-related landmarks
        for name, lm_enum in STABILITY_LANDMARKS.items():
            landmarks_dict[name] = get_xy(lm_enum)

        # Highlight key joints with circles
        for key in ("hip", "knee", "ankle"):
            pt = get_pixel(side_map[key])
            cv2.circle(annotated, pt, 10, (0, 255, 255), -1)  # yellow fill
            cv2.circle(annotated, pt, 12, (0, 180, 180), 2)   # teal border

        # Label them
        font = cv2.FONT_HERSHEY_SIMPLEX
        for key in ("hip", "knee", "ankle"):
            pt = get_pixel(side_map[key])
            cv2.putText(annotated, key.upper(), (pt[0] + 14, pt[1] + 5),
                        font, 0.45, (255, 255, 255), 1, cv2.LINE_AA)

        return annotated, landmarks_dict

    def release(self):
        self.pose.close()
