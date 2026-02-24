"""
main.py
-------
RehabAI – entry point.

Starts the Flask dashboard in a background daemon thread, then runs the
real-time OpenCV + MediaPipe loop in the foreground.

Usage:
    python main.py [--exercise knee_flexion] [--patient-id 1]
                   [--webcam 0] [--port 5000] [--headless]

Press  Q  or close the window to end the session and save results.
"""

import os
import argparse
import threading
import logging
import logging.handlers
import sys
import time
from collections import deque

# Suppress OpenCV's V4L2 "can't open camera by index" chatter before import
os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")

import cv2
import numpy as np

# Local modules
import config
import database
from pose_module      import PoseDetector
from angle_module     import calculate_angle, angle_velocity, angle_smoothed
from exercises        import get_exercise, EXERCISE_REGISTRY
from stability_module import StabilityMonitor
from scoring          import Scorer
import dashboard      # imports Flask app


# ---------------------------------------------------------------------------
# Logging setup
# ---------------------------------------------------------------------------

def setup_logging(level: int = logging.INFO) -> None:
    """Configure structured logging with console + rotating file handler."""
    os.makedirs(config.DATA_DIR, exist_ok=True)
    log_path = os.path.join(config.DATA_DIR, "rehabai.log")

    fmt = "%(asctime)s [%(levelname)s] %(name)s – %(message)s"
    datefmt = "%Y-%m-%d %H:%M:%S"

    root = logging.getLogger()
    root.setLevel(level)

    if not root.handlers:
        # Console
        ch = logging.StreamHandler()
        ch.setFormatter(logging.Formatter(fmt, datefmt))
        root.addHandler(ch)

        # Rotating file (5 MB × 3 backups)
        fh = logging.handlers.RotatingFileHandler(
            log_path, maxBytes=5 * 1024 * 1024, backupCount=3
        )
        fh.setFormatter(logging.Formatter(fmt, datefmt))
        root.addHandler(fh)

    # Suppress noisy third-party loggers
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    logging.getLogger("absl").setLevel(logging.ERROR)


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

DISPLAY_WINDOW = "RehabAI – Press Q to quit"

# UI colours (BGR)
COL_WHITE   = (255, 255, 255)
COL_YELLOW  = (0,   255, 255)
COL_GREEN   = (0,   200,  80)
COL_RED     = (50,   50, 220)
COL_ORANGE  = (0,   165, 255)
COL_DARK    = (20,   20,  20)


# ---------------------------------------------------------------------------
# Overlay helpers
# ---------------------------------------------------------------------------

def _draw_panel(frame: np.ndarray, lines: list[tuple], origin: tuple = (10, 30)) -> None:
    """
    Draw a semi-transparent panel with text lines.
    Each line is (text, colour, font_scale).
    """
    panel_h = len(lines) * 28 + 16
    panel_w = 340
    x, y = origin

    overlay = frame.copy()
    cv2.rectangle(overlay, (x, y - 22), (x + panel_w, y + panel_h), COL_DARK, -1)
    cv2.addWeighted(overlay, 0.55, frame, 0.45, 0, frame)

    for i, (text, colour, scale) in enumerate(lines):
        cv2.putText(
            frame, text,
            (x + 8, y + i * 28),
            cv2.FONT_HERSHEY_SIMPLEX, scale, colour, 1, cv2.LINE_AA,
        )


def _draw_angle_arc(frame: np.ndarray, landmarks: dict, angle: float, w: int, h: int) -> None:
    """Draw a small arc near the knee to visualise the joint angle."""
    knee = landmarks.get("knee")
    if knee is None:
        return
    cx, cy = int(knee[0] * w), int(knee[1] * h)
    radius = 40
    start_angle = 0
    end_angle = int(angle)
    colour = COL_GREEN if 90 <= angle <= 120 else COL_ORANGE
    cv2.ellipse(frame, (cx, cy), (radius, radius), 0, start_angle, end_angle, colour, 3)
    cv2.putText(
        frame, f"{angle:.0f}deg",
        (cx + radius + 4, cy + 5),
        cv2.FONT_HERSHEY_SIMPLEX, 0.7, COL_YELLOW, 2, cv2.LINE_AA,
    )


def _draw_stability_warning(frame: np.ndarray, reasons: list[str]) -> None:
    """Big red stability warning at top of frame."""
    h, w = frame.shape[:2]
    overlay = frame.copy()
    cv2.rectangle(overlay, (0, 0), (w, 50), (0, 0, 180), -1)
    cv2.addWeighted(overlay, 0.7, frame, 0.3, 0, frame)
    msg = "  WARNING: " + "  |  ".join(reasons)
    cv2.putText(frame, msg, (10, 34),
                cv2.FONT_HERSHEY_SIMPLEX, 0.65, COL_WHITE, 2, cv2.LINE_AA)


def _draw_gamification(frame: np.ndarray, level: int, score_so_far: int) -> None:
    """Level badge and progress bar in the bottom-right corner."""
    h, w = frame.shape[:2]
    badge_text = f"LEVEL {level}"
    bar_w = 160
    bar_x, bar_y = w - bar_w - 15, h - 45

    # Score bar background
    cv2.rectangle(frame, (bar_x, bar_y), (bar_x + bar_w, bar_y + 18), (50, 50, 50), -1)
    fill = int(bar_w * min(score_so_far, 100) / 100)
    bar_col = COL_GREEN if score_so_far >= 70 else (COL_ORANGE if score_so_far >= 40 else COL_RED)
    cv2.rectangle(frame, (bar_x, bar_y), (bar_x + fill, bar_y + 18), bar_col, -1)
    cv2.rectangle(frame, (bar_x, bar_y), (bar_x + bar_w, bar_y + 18), COL_WHITE, 1)
    cv2.putText(frame, f"{score_so_far}%", (bar_x + bar_w + 5, bar_y + 14),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, COL_WHITE, 1, cv2.LINE_AA)

    # Badge
    cv2.putText(frame, badge_text, (bar_x, bar_y - 8),
                cv2.FONT_HERSHEY_SIMPLEX, 0.65, COL_YELLOW, 2, cv2.LINE_AA)


# ---------------------------------------------------------------------------
# Flask startup
# ---------------------------------------------------------------------------

def _start_flask() -> None:
    """Run Flask in a daemon thread so it doesn't block the CV loop."""
    dashboard.app.run(
        host=config.FLASK_HOST,
        port=config.FLASK_PORT,
        debug=False,
        use_reloader=False,
        threaded=True,
    )


# ---------------------------------------------------------------------------
# Main session loop
# ---------------------------------------------------------------------------

def _list_cameras(max_check: int = 8) -> None:
    """Print all available video capture devices (suppresses OpenCV noise)."""
    import subprocess
    import glob

    print("Scanning for cameras...")

    # Prefer scanning by /dev/videoN paths – metadata-only nodes (used by
    # even-number+1 pairs) won't open as a VideoCapture and are skipped
    # automatically, and we avoid spurious OpenCV WARN lines.
    paths = sorted(glob.glob("/dev/video*"))
    if not paths:
        paths = [f"/dev/video{i}" for i in range(max_check)]

    found = False

    # Silence OpenCV's own stderr chatter while probing
    _null_fd = os.open(os.devnull, os.O_WRONLY)
    _saved_stderr = os.dup(2)
    os.dup2(_null_fd, 2)
    try:
        for path in paths:
            cap = cv2.VideoCapture(path, cv2.CAP_V4L2)
            opened = cap.isOpened()
            if opened:
                w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            cap.release()

            if not opened:
                continue

            # Derive the numeric index from the device path for --webcam flag
            idx = path.replace("/dev/video", "")

            # Get human-readable card name via v4l2-ctl
            try:
                info = subprocess.check_output(
                    ["v4l2-ctl", "-d", path, "--info"],
                    stderr=subprocess.DEVNULL, text=True,
                )
                card = next(
                    (l.split(":", 1)[1].strip() for l in info.splitlines()
                     if "Card type" in l), "Unknown"
                )
            except Exception:
                card = "Unknown"

            print(f"  Index {idx}  {path}  [{card}]  default {w}x{h}")
            found = True
    finally:
        os.dup2(_saved_stderr, 2)
        os.close(_saved_stderr)
        os.close(_null_fd)

    if not found:
        print("  No cameras found.")
    print()
    print("To use a specific camera:")
    print("  python main.py --webcam <index>")
    print("  python main.py --webcam-path /dev/videoN")
    print("  REHABAI_WEBCAM_PATH=/dev/videoN python main.py")


def run_session(
    exercise_slug: str = "knee_flexion",
    patient_id: int | None = None,
    webcam_index: int | None = None,
    webcam_path: str | None = None,
    headless: bool = False,
) -> None:
    """
    Run a single rehabilitation session.

    Args:
        exercise_slug: exercise key from EXERCISE_REGISTRY (default: knee_flexion).
        patient_id:    database patient ID to associate this session with.
        webcam_index:  override config.WEBCAM_INDEX (ignored when webcam_path is set).
        webcam_path:   device path, e.g. '/dev/video4' – takes priority over index.
        headless:      skip cv2.imshow (no display required).
    """
    # Resolve camera source: path beats index beats config default
    effective_path = webcam_path or config.WEBCAM_DEVICE_PATH or ""
    cam_idx = webcam_index if webcam_index is not None else config.WEBCAM_INDEX

    # --- Initialise modules ---
    exercise  = get_exercise(exercise_slug)
    detector  = PoseDetector()
    stability = StabilityMonitor()
    scorer    = Scorer(stability)

    angle_history: deque = deque(maxlen=config.ANGLE_HISTORY_LEN)

    _cam_label = effective_path if effective_path else str(cam_idx)
    logger.info(
        "Session starting – exercise=%s patient_id=%s camera=%s",
        exercise.name, patient_id, _cam_label,
    )

    # --- Detect display ---
    display_available = (not headless) and bool(os.environ.get("DISPLAY", "").strip())
    if not display_available:
        logger.info("Headless mode – terminal stats only.")
    else:
        logger.info("Display: %s", os.environ["DISPLAY"])

    # --- Open webcam (force V4L2 on Linux, fallback to auto) ---
    # Prefer device path when available (stable across reboots).
    _cam_source = effective_path if effective_path else cam_idx
    cap = cv2.VideoCapture(_cam_source, cv2.CAP_V4L2)
    if not cap.isOpened():
        cap = cv2.VideoCapture(_cam_source)
    if not cap.isOpened():
        logger.error(
            "Cannot open camera '%s'. Run --list-cameras to see available devices.",
            _cam_source,
        )
        return
    logger.info("Opened camera: %s", _cam_source)

    cap.set(cv2.CAP_PROP_FRAME_WIDTH,  1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    cap.set(cv2.CAP_PROP_FPS,          30)

    # Verify readable before starting
    for _attempt in range(30):
        ret, _test = cap.read()
        if ret:
            logger.info("Webcam OK – %dx%d", _test.shape[1], _test.shape[0])
            break
        time.sleep(0.05)
    else:
        logger.error("Webcam opens but cannot read frames. Check device permissions.")
        cap.release()
        return

    logger.info("Session started. Press Q or close window to end.")
    logger.info("Dashboard: http://localhost:%d", config.FLASK_PORT)

    # Pre-create the window before the loop so WND_PROP_VISIBLE is reliable
    if display_available:
        try:
            cv2.namedWindow(DISPLAY_WINDOW, cv2.WINDOW_NORMAL)
            cv2.resizeWindow(DISPLAY_WINDOW, 1280, 720)
            cv2.moveWindow(DISPLAY_WINDOW, 0, 0)
            # Give XWayland/window-manager time to actually render the window
            # before we start checking WND_PROP_VISIBLE
            cv2.waitKey(800)
        except Exception as e:
            logger.warning("namedWindow failed (%s) – falling back to headless.", e)
            display_available = False

    _live_score  = 0
    _frame_idx   = 0
    _window_shown      = False
    _window_was_visible = False   # True once WND_PROP_VISIBLE first returns >= 1
    _MIN_FRAMES_BEFORE_CLOSE_CHECK = 30

    _last_ts = time.perf_counter()   # for dt calculation
    _consec_read_fails = 0
    _MAX_READ_FAILS = 60             # stop after 2 s of continuous failures

    try:
        while True:
            ret, frame = cap.read()
            now = time.perf_counter()
            dt = now - _last_ts
            _last_ts = now
            # Clamp dt to [1/120, 1/5] to handle pauses / very high fps
            dt = max(1 / 120, min(dt, 1 / 5))

            if not ret:
                _consec_read_fails += 1
                if _consec_read_fails >= _MAX_READ_FAILS:
                    logger.error("Webcam stopped delivering frames – ending session.")
                    break
                time.sleep(0.033)
                continue
            _consec_read_fails = 0

            # Mirror the frame so user sees a natural reflection
            frame = cv2.flip(frame, 1)
            h, w = frame.shape[:2]

            # --- Pose detection ---
            annotated, landmarks = detector.process(frame)

            if landmarks is None:
                no_detect_msg = "No pose detected – step into frame"
                cv2.putText(annotated, no_detect_msg,
                            (w // 2 - 200, h // 2),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.8, COL_ORANGE, 2, cv2.LINE_AA)
            else:
                # --- Angle calculation ---
                A, B, C = (
                    landmarks[exercise.joint_triplet[0]],
                    landmarks[exercise.joint_triplet[1]],
                    landmarks[exercise.joint_triplet[2]],
                )
                angle_raw = calculate_angle(A, B, C)
                angle_history.append(angle_raw)
                angle_smooth = angle_smoothed(angle_history)
                speed_deg_s  = angle_velocity(angle_history, dt)

                # --- Exercise state machine ---
                exercise.update(angle_smooth, dt)
                feedback = exercise.get_feedback(angle_smooth, speed_deg_s)

                # --- Stability ---
                stability.update(landmarks, angle_smooth, dt)

                # --- Scorer ---
                scorer.update(speed_deg_s)

                # --- Live score (every 30 frames) ---
                _frame_idx += 1
                if _frame_idx % 30 == 0:
                    est = scorer.compute_recovery_score(
                        exercise.best_angle, exercise.rep_durations
                    )
                    _live_score = est["total"]

                # --- Overlays ---
                if stability.is_at_risk():
                    _draw_stability_warning(annotated, stability.risk_reasons())

                _draw_angle_arc(annotated, landmarks, angle_smooth, w, h)

                feedback_col = COL_GREEN if feedback == "Good Form" else COL_ORANGE
                panel_lines = [
                    (f"Exercise:  {exercise.name}",               COL_WHITE,  0.55),
                    (f"Reps:      {exercise.reps}",               COL_WHITE,  0.65),
                    (f"Angle:     {angle_smooth:.1f}deg",         COL_YELLOW, 0.65),
                    (f"State:     {exercise.state}",              COL_WHITE,  0.55),
                    (f"Feedback:  {feedback}",                    feedback_col, 0.65),
                    (f"Stability: {stability.stability_score():.0f}/100", COL_WHITE, 0.55),
                ]
                top_offset = 76 if stability.is_at_risk() else 30
                _draw_panel(annotated, panel_lines, origin=(10, top_offset))

                _draw_gamification(annotated, Scorer.get_level(_live_score), _live_score)

            # Quit hint
            cv2.putText(annotated, "Press Q to end session",
                        (w - 250, h - 12),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (160, 160, 160), 1, cv2.LINE_AA)

            if display_available:
                try:
                    cv2.imshow(DISPLAY_WINDOW, annotated)
                    _window_shown = True
                except Exception as e:
                    logger.warning("imshow failed (%s) – switching to headless.", e)
                    display_available = False

            if not display_available and _frame_idx > 0:
                if _frame_idx % 30 == 0 and landmarks:
                    logger.info(
                        "[Live] Reps: %d  Angle: %.1f  State: %s  Stability: %.0f  Score: %d",
                        exercise.reps, angle_history[-1], exercise.state,
                        stability.stability_score(), _live_score,
                    )
                elif _frame_idx % 150 == 0 and not landmarks:
                    logger.info(
                        "[Headless] Running – no pose detected yet. "
                        "Stand in front of the webcam. (frame %d)", _frame_idx,
                    )

            key = cv2.waitKey(1) & 0xFF if display_available else 0xFF
            if display_available and _frame_idx > _MIN_FRAMES_BEFORE_CLOSE_CHECK:
                vis = cv2.getWindowProperty(DISPLAY_WINDOW, cv2.WND_PROP_VISIBLE)
                if vis >= 1:
                    _window_was_visible = True
                # Only auto-close if the window was visible before and now is gone
                if _window_was_visible and vis < 1:
                    logger.info("Window closed by user.")
                    break
            if key == ord("q"):
                break

    except KeyboardInterrupt:
        pass
    finally:
        cap.release()
        cv2.destroyAllWindows()
        detector.release()

    # --- Save session ---
    if len(angle_history) >= 1:
        final = scorer.compute_recovery_score(
            exercise.best_angle, exercise.rep_durations
        )
        session_data = {
            "total_reps":        exercise.reps,
            "best_angle":        final["best_angle"],
            "stability_score":   stability.stability_score(),
            "recovery_score":    final["total"],
            "risk_flag":         stability.is_at_risk(),
            "flexion_score":     final["flexion_score"],
            "consistency_score": final["consistency_score"],
            "smoothness_score":  final["smoothness_score"],
        }
        database.save_session(session_data, patient_id=patient_id,
                              exercise_type=exercise_slug)

        logger.info("Session saved to database (patient_id=%s).", patient_id)

        sep = "=" * 48
        logger.info(sep)
        logger.info("  SESSION SUMMARY")
        logger.info(sep)
        logger.info("  Exercise         : %s", exercise.name)
        logger.info("  Reps completed   : %d", exercise.reps)
        logger.info("  Best angle       : %.1f deg", final["best_angle"])
        logger.info("  Recovery score   : %d / 100", final["total"])
        logger.info("  Level            : %d (%s)",
                    final["level"], Scorer.level_label(final["level"]))
        logger.info("  Stability score  : %.1f / 100", stability.stability_score())
        logger.info("  Stability badge  : %s", 'YES' if final['stability_badge'] else 'No')
        logger.info("  Risk flag        : %s", 'YES' if session_data['risk_flag'] else 'No')
        logger.info(sep)
        logger.info("Dashboard: http://localhost:%d", config.FLASK_PORT)
    else:
        logger.warning("Session too short to record (< 1 angle reading).")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def _parse_args() -> argparse.Namespace:
    exercises_list = ", ".join(EXERCISE_REGISTRY.keys())
    p = argparse.ArgumentParser(
        description="RehabAI – Intelligent Home Physiotherapy Assistant"
    )
    p.add_argument(
        "--exercise", default="knee_flexion",
        choices=list(EXERCISE_REGISTRY.keys()),
        help=f"Exercise to perform. Available: {exercises_list}",
    )
    p.add_argument(
        "--patient-id", type=int, default=None,
        help="Database patient ID to associate this session with.",
    )
    p.add_argument(
        "--webcam", type=int, default=None,
        help=f"Webcam device index (default: {config.WEBCAM_INDEX}).",
    )
    p.add_argument(
        "--webcam-path", default=None, metavar="PATH",
        help="Device path of the USB camera, e.g. /dev/video4. "
             "Takes priority over --webcam index.",
    )
    p.add_argument(
        "--list-cameras", action="store_true",
        help="List all available camera devices and exit.",
    )
    p.add_argument(
        "--port", type=int, default=config.FLASK_PORT,
        help=f"Flask dashboard port (default: {config.FLASK_PORT}).",
    )
    p.add_argument(
        "--headless", action="store_true",
        help="Disable cv2.imshow (no display required). Stats log to terminal.",
    )
    p.add_argument(
        "--debug", action="store_true",
        help="Enable DEBUG-level logging.",
    )
    return p.parse_args()


if __name__ == "__main__":
    args = _parse_args()

    setup_logging(logging.DEBUG if args.debug else logging.INFO)

    # Handle --list-cameras before anything else (no DB / Flask needed)
    if args.list_cameras:
        _list_cameras()
        sys.exit(0)

    # Initialise database (creates tables if not exist)
    database.init_db()

    # Override port if specified on CLI
    if args.port != config.FLASK_PORT:
        config.FLASK_PORT = args.port
        config.FLASK_HOST = config.FLASK_HOST

    # Start Flask dashboard in background thread
    flask_thread = threading.Thread(target=_start_flask, daemon=True)
    flask_thread.start()
    logger.info("Dashboard starting on http://localhost:%d", config.FLASK_PORT)

    # Brief delay so Flask can bind before the CV window tries to open
    time.sleep(1.0)

    # Run the physiotherapy session (blocks until Q pressed or webcam ends)
    run_session(
        exercise_slug=args.exercise,
        patient_id=args.patient_id,
        webcam_index=args.webcam,
        webcam_path=args.webcam_path,
        headless=args.headless,
    )

    # Keep Flask alive after session ends so the user can review the dashboard
    logger.info("Session ended. Dashboard still running – press Ctrl+C to exit.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        logger.info("Bye!")
        sys.exit(0)
