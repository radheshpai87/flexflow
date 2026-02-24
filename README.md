# RehabAI — AI-Powered Home Physiotherapy Assistant

MediaPipe-based joint tracking system with a Flask analytics dashboard, real-time live panel, patient PIN login, ROM calibration, structured exercise sets, and body stability monitoring.

---

## Quick Start

```bash
# 1. Build the Docker image
docker compose build

# 2. Start the dashboard (keep this running)
docker compose up dashboard

# 3. Allow the X display (for the OpenCV window)
xhost +local:docker

# 4. Run a tracking session
docker compose run --rm tracker
```

Open the dashboard at **http://localhost:5000**  
Default login: `admin` / `admin123`

---

## All Run Commands

### Dashboard

```bash
# Start dashboard in foreground
docker compose up dashboard

# Start dashboard in background
docker compose up -d dashboard

# Stop everything
docker compose down

# View dashboard logs
docker compose logs -f dashboard
```

### Tracker

```bash
# Default: knee, RIGHT side, 3 sets × 10 reps, prompts for PIN
docker compose run --rm tracker

# Track elbow instead of knee
docker compose run --rm tracker python joint_tracker.py --joint elbow

# Track left side
docker compose run --rm tracker python joint_tracker.py --joint knee --side left

# Custom sets and reps
docker compose run --rm tracker python joint_tracker.py --sets 4 --reps-per-set 15

# Skip PIN prompt — pass patient ID directly
docker compose run --rm tracker python joint_tracker.py --patient-id 1

# Use specific camera device
docker compose run --rm tracker python joint_tracker.py --webcam-path /dev/video0
docker compose run --rm tracker python joint_tracker.py --webcam 0

# Headless mode (no window, terminal output only — e.g. SSH)
docker compose run --rm tracker python joint_tracker.py --headless

# Combined example: left elbow, 2 sets × 12 reps, patient ID 3
docker compose run --rm tracker python joint_tracker.py \
  --joint elbow --side left --sets 2 --reps-per-set 12 --patient-id 3
```

### Build & Maintenance

```bash
# Rebuild image after code changes
docker compose build

# Rebuild without cache
docker compose build --no-cache

# List available cameras on the host
docker compose run --rm tracker python main.py --list-cameras

# Force-remove old containers and volumes (wipes DB!)
docker compose down -v
```

---

## Environment Variables

Override these in `docker-compose.yml` or pass with `-e`:

| Variable | Default | Description |
|---|---|---|
| `REHABAI_WEBCAM_PATH` | `/dev/video4` | Camera device path |
| `REHABAI_WEBCAM_INDEX` | `0` | Camera index fallback |
| `REHABAI_FLEX_DEG` | `80.0` | Flex threshold (°) |
| `REHABAI_EXTEND_DEG` | `160.0` | Extension threshold (°) |
| `REHABAI_SETS` | `3` | Default number of sets |
| `REHABAI_REPS_PER_SET` | `10` | Default reps per set |
| `REHABAI_REST_S` | `30` | Rest duration between sets (s) |
| `REHABAI_ROM_CALIB_S` | `10` | ROM calibration window (s) |
| `REHABAI_ADMIN_PASSWORD` | `admin123` | Dashboard admin password |

---

## Session Flow

```
1. PIN Prompt
   Patient enters their 4-digit PIN (3 attempts before anonymous fallback)
   → loads name and affected side from database

2. ROM Calibration (10 s)
   Patient moves the joint freely through their full range
   → system auto-adjusts flex/extend thresholds if range is limited
   → session flagged as "Limited ROM" if standard thresholds can't be reached

3. Exercise Program
   Structured sets × reps with HUD overlay:
   ┌─────────────────────────────┐
   │ Patient: John  ⚠ LTD ROM   │
   │ Joint  : KNEE (RIGHT)       │
   │ Set    : 2/3                │
   │ Rep    : 4/10  (total 14)   │
   │ Angle  : 87.3°              │
   │ Phase  : Bend down (≤ 78°)  │
   └─────────────────────────────┘

4. Stability Monitoring (during reps)
   Anchor joints that must stay still are watched every frame:
   - Knee exercises → hip + ankle + shoulder
   - Elbow exercises → shoulder (upper arm) only
   If drift > threshold for 0.67 s:
   → Red ring on the offending joint
   → Red banner at bottom: "⚠ KEEP HIP STABLE"
   → Red border flash on the frame

5. Rest Timer
   Full-screen countdown between sets
   → auto-starts next set when timer hits 0

6. Session Complete
   "All sets complete! Great work!" banner
   → session saved to database with all metrics
```

---

## Rep Counting (3-Phase State Machine)

```
EXTEND  →  patient straightens joint past extension threshold
FLEX    →  patient bends joint past flex threshold
RETURN  →  patient straightens again past extension threshold  =  1 rep ✓
```

Arc colour on the joint vertex changes with phase:
- **Grey** — waiting to straighten
- **Orange** — bending down
- **Green** — returning up

---

## Patient Intake & Safe Angle Limits

Fill in the medical intake form on the dashboard for each patient before their first session.
The system automatically classifies the patient and sets safe movement limits.

### Risk Phase Classification

| Phase | Criteria | Badge |
|---|---|---|
| 🔴 Acute | 0–2 weeks post-surgery, pain\>7, or no clearance | Red |
| 🟡 Sub-Acute | 2–6 weeks post-surgery, pain 4–6 | Yellow |
| 🟢 Recovery | 6+ weeks, pain <4, doctor cleared | Green |
| 🔵 Posture Correction | No surgery; mild pain / postural issue | Blue |

### Safe Angle Limits (knee / elbow)

| Phase | Rep Target | ⚠ Caution Below | 🚨 Stop Below |
|---|---|---|---|
| Acute | 105° | 95° | 88° |
| Sub-Acute | 80° | 65° | 52° |
| Recovery | 55° | 42° | 28° |
| Posture Correction | 50° | 35° | 20° |

These limits are applied automatically during tracker sessions once an intake form is saved.

### Intake URL

```
http://localhost:5000/patients  → click ✎ Intake
```

---

## Stability Monitoring

| Exercise | Anchor Joints | Warning |
|---|---|---|
| Knee (R/L) | Hip | "KEEP HIP STABLE" |
| Knee (R/L) | Ankle | "KEEP FOOT PLANTED" |
| Knee (R/L) | Shoulder | "KEEP UPPER BODY STILL" |
| Elbow (R/L) | Shoulder (upper arm only) | "KEEP UPPER ARM STILL" |

Detection: rolling 20-frame (~0.67 s) buffer — fires when >70 % of recent frames show drift above 9–11 % of frame size.

---

## Dashboard Pages

| URL | Description |
|---|---|
| `http://localhost:5000/` | Main dashboard — session history, trend chart, live panel |
| `http://localhost:5000/patients` | Add/view patients, assign PINs |
| `http://localhost:5000/session/<id>` | Session detail with score breakdown |
| `http://localhost:5000/report` | Download PDF report |
| `http://localhost:5000/api/live` | JSON — current tracker live state |
| `http://localhost:5000/api/sessions` | JSON — session history |
| `http://localhost:5000/api/stats` | JSON — aggregate statistics |
| `http://localhost:5000/api/patients` | JSON — patient list |
| `http://localhost:5000/api/health` | JSON — service health check |

---

## Scoring Breakdown (per session, /100)

| Component | Max | Criteria |
|---|---|---|
| Flexion score | 30 | Best angle reached (≤60°=30, ≤90°=20, ≤120°=10) |
| Rep score | 30 | Reps completed × 3 (capped at 10 reps) |
| Consistency score | 20 | Low std deviation of rep timing |
| Smoothness score | 20 | Low frame-to-frame angle jitter |

---

## Adding a Patient (Dashboard)

1. Go to `http://localhost:5000/patients`
2. Fill in **Name**, **Date of Birth**, **Affected Side**, optional **Notes**
3. Enter a **4-digit PIN** (used by the patient to log in to the tracker)
4. Click **Add Patient**

The patient can then start a session by running the tracker and entering their PIN when prompted.

---

## File Structure

```
RehabAI/
├── joint_tracker.py      # Standalone tracker (MediaPipe + OpenCV)
├── dashboard.py          # Flask web dashboard
├── database.py           # SQLite persistence layer
├── main.py               # Original full system entry point
├── config.py             # Tunable parameters
├── scoring.py            # Score computation
├── pose_module.py        # MediaPipe wrapper (for main.py)
├── report_generator.py   # PDF report generation
├── auth.py               # Session auth helpers
├── docker-compose.yml    # Two services: dashboard + tracker
├── Dockerfile
└── requirements.txt
```

---

## Controls (inside the tracker window)

| Key | Action |
|---|---|
| `Q` or `Esc` | Quit session (saves to database) |
| Close window | Same as Q |
