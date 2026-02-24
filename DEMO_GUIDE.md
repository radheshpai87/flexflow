# RehabAI — Demonstration Guide

> **AI-Powered Home Physiotherapy Rehabilitation System**
>
> This document walks through every step needed to build, launch, and
> demonstrate the full RehabAI platform (doctor portal + patient portal).

---

## Table of Contents

1. [Prerequisites](#1-prerequisites)
2. [Project Setup](#2-project-setup)
3. [Build & Launch (Docker)](#3-build--launch-docker)
4. [Demo Walkthrough](#4-demo-walkthrough)
   - 4.1 [Landing Page](#41-landing-page)
   - 4.2 [Doctor Portal — Login](#42-doctor-portal--login)
   - 4.3 [Doctor Portal — Add a Patient](#43-doctor-portal--add-a-patient)
   - 4.4 [Doctor Portal — Fill Intake Form](#44-doctor-portal--fill-intake-form)
   - 4.5 [Doctor Portal — Prescribe Exercises](#45-doctor-portal--prescribe-exercises)
   - 4.6 [Doctor Portal — Create Patient Login](#46-doctor-portal--create-patient-login)
   - 4.7 [Patient Portal — Login](#47-patient-portal--login)
   - 4.8 [Patient Portal — Start Exercise](#48-patient-portal--start-exercise)
   - 4.9 [Doctor Portal — Live Monitoring](#49-doctor-portal--live-monitoring)
   - 4.10 [Doctor Portal — Review Session](#410-doctor-portal--review-session)
   - 4.11 [Patient Portal — Session History](#411-patient-portal--session-history)
   - 4.12 [PDF Report Download](#412-pdf-report-download)
5. [API Endpoints (for advanced demo)](#5-api-endpoints-for-advanced-demo)
6. [Environment Variables](#6-environment-variables)
7. [Stopping & Cleanup](#7-stopping--cleanup)
8. [Troubleshooting](#8-troubleshooting)

---

## 1. Prerequisites

| Requirement     | Version / Notes                              |
|-----------------|----------------------------------------------|
| **Docker**      | 20.10+ with Docker Compose v2                |
| **Browser**     | Chrome or Edge (webcam access + MediaPipe JS) |
| **Webcam**      | Built-in or USB camera                       |
| **Groq API Key**| Optional — enables AI prescription drafts    |

Verify Docker is installed:

```bash
docker --version          # Docker version 20.10+
docker compose version    # Docker Compose v2.x
```

---

## 2. Project Setup

```bash
# Clone or navigate to the project directory
cd /home/languid/Desktop/Programs/RehabAI

# (Optional) Create a .env file for custom settings
cat > .env << 'EOF'
REHABAI_ADMIN_PASSWORD=admin123
REHABAI_SECRET_KEY=change-me-in-production-32chars!
GROQ_API_KEY=your-groq-api-key-here
EOF
```

> **Note:** If you skip the `.env` file, defaults will be used:
> - Doctor login: `admin` / `admin123`
> - AI features will be disabled (no Groq key)

---

## 3. Build & Launch (Docker)

```bash
# Build the Docker image
docker compose build

# Start the container in detached mode
docker compose up -d

# Verify it's running
docker ps --filter name=rehabai_dashboard

# Check logs (should show "Running on http://0.0.0.0:5000")
docker logs rehabai_dashboard

# Health check
curl http://localhost:5000/api/health
```

**Expected output:**
```
{"status":"ok"}
```

The application is now running at **http://localhost:5000**

---

## 4. Demo Walkthrough

### 4.1 Landing Page

1. Open **http://localhost:5000** in your browser
2. You'll see the RehabAI landing page with two portal options:
   - **Doctor Login** — for clinicians to manage patients
   - **Patient Login** — for patients to perform exercises
3. The page features the dark neon medical-tech theme with glassmorphism cards

---

### 4.2 Doctor Portal — Login

1. Click **"Doctor Login →"** on the landing page
2. Enter credentials:
   - **Username:** `admin`
   - **Password:** `admin123` (or whatever you set in `REHABAI_ADMIN_PASSWORD`)
3. Click **Login**
4. You'll be redirected to the **Doctor Dashboard**

> **URL:** http://localhost:5000/login

---

### 4.3 Doctor Portal — Add a Patient

1. From the Dashboard, click **"Go to Patients ›"** or navigate to http://localhost:5000/patients
2. Fill in the **Add New Patient** form:
   - **Name:** `John Doe` (required)
   - **Date of Birth:** `1985-06-15`
   - **Affected Side:** `Right`
   - **Notes:** `TKR — right knee, 1 week post-op`
   - **4-Digit PIN:** `1234` (optional, for quick patient login)
3. Click **"Add Patient"**
4. The patient now appears in the Patient List table

> **URL:** http://localhost:5000/patients

---

### 4.4 Doctor Portal — Fill Intake Form

1. In the Patient List, click the **"✏ Intake"** button next to the patient
2. Fill in the medical intake form:

   | Field                  | Demo Value                              |
   |------------------------|-----------------------------------------|
   | Phase                  | `Acute Phase` (0-2 weeks post-surgery)  |
   | Pain Score             | `6` (out of 10)                         |
   | Surgery Type           | `Total Knee Replacement`                |
   | Surgery Date           | A date ~1 week ago                      |
   | Affected Joint         | `Knee`                                  |
   | Affected Side          | `Right`                                 |
   | Weeks Injured          | `1`                                     |
   | Health Conditions      | Check `Diabetes` and/or `Hypertension`  |
   | Occupation             | `Office Worker`                         |
   | Goals                  | `Return to walking independently`       |

3. Click **"💾 Save Intake"**
4. The system automatically calculates **Safe Angle Limits**:
   - **Rep Target** — how far the patient should bend
   - **⚠ Caution** — angle triggering a warning
   - **🚨 Stop** — angle that halts the exercise
5. A **Recommended Exercise Plan** is generated based on the phase

> **URL:** http://localhost:5000/intake/1

---

### 4.5 Doctor Portal — Prescribe Exercises

1. Navigate to the patient's detail page: click the patient name from Dashboard
2. Click **"+ New Prescription"**
3. Fill in the prescription (or click **"🤖 AI Draft"** to auto-fill via Groq AI):

   | Field            | Demo Value        |
   |------------------|-------------------|
   | Joint            | `knee`            |
   | Exercise Type    | `knee_flexion`    |
   | Sets             | `3`               |
   | Reps per Set     | `10`              |
   | Rest (seconds)   | `60`              |
   | Freq / Week      | `3`               |
   | Start Date       | Today's date      |
   | End Date         | 4 weeks from now  |
   | Notes            | `Go slow, stop if pain > 7/10` |

4. Click **"💾 Save Prescription"**

> **URL:** http://localhost:5000/doctor/prescribe/1
>
> **AI Draft** (if Groq key is set): Click the **"🤖 AI Draft"** button and the
> system will call Groq's LLM to suggest sets, reps, rest, and safety notes
> based on the patient's intake data. Review and adjust before saving.

---

### 4.6 Doctor Portal — Create Patient Login

1. Go to the patient detail page: http://localhost:5000/doctor/patient/1
2. Under the **Web Login** section, click **"Create login"**
3. Set credentials for the patient:
   - **Username:** `john_doe`
   - **Password:** `patient123`
4. Click **"💾 Save"**
5. Share these credentials with the patient (or give them verbally during consultation)

> **URL:** http://localhost:5000/doctor/patient/1/create-login

---

### 4.7 Patient Portal — Login

1. Open a **new browser window** (or incognito) to simulate the patient's device
2. Go to **http://localhost:5000**
3. Click **"Patient Login →"**
4. Enter the credentials the doctor created:
   - **Username:** `john_doe`
   - **Password:** `patient123`
5. Click **Login**
6. The patient is now on their **Home** page showing active prescriptions

> **URL:** http://localhost:5000/patient/login
>
> **Tip:** You can keep both doctor and patient portals open simultaneously
> in separate browser windows — they use independent sessions.

---

### 4.8 Patient Portal — Start Exercise

1. On the Patient Home page, find the active prescription card
2. Click **"▶ Start Exercise"**
3. **Allow webcam access** when the browser prompts
4. The exercise tracker starts:
   - The **webcam feed** shows on the left with pose landmarks overlaid
   - The **stats panel** on the right shows: angle, reps, set progress, phase
   - Real-time **feedback messages** guide the patient:
     - `"Extend your leg"` / `"Bend your knee"` / `"Good rep!"`
     - `"⚠ Caution: reduce angle"` / `"🚨 STOP"` if limits are exceeded
5. Perform knee flexion movements in front of the camera:
   - Stand sideways to the camera
   - Bend and straighten your knee slowly
   - The system counts reps automatically
6. Between sets, a **rest timer** appears with countdown
7. After all sets are complete, the session auto-saves

> **URL:** http://localhost:5000/patient/exercise/1

---

### 4.9 Doctor Portal — Live Monitoring

While the patient is exercising:

1. Switch to the **Doctor Dashboard** (other browser window)
2. The **Live Tracker** panel at the bottom updates in real-time showing:
   - Current angle
   - Rep count
   - Current phase (EXTEND / FLEX / RETURN)
   - Patient name
3. This updates automatically every 2 seconds via polling

> **URL:** http://localhost:5000/dashboard

---

### 4.10 Doctor Portal — Review Session

After the patient completes an exercise:

1. On the Doctor Dashboard, the session appears in the **Recent Sessions** table
2. Click **"Detail"** to view the session report:
   - **Session score** (0–100) broken down by:
     - Flexion depth (30 pts)
     - Stability / body sway (30 pts)
     - Consistency / rep timing (20 pts)
     - Smoothness / velocity control (20 pts)
   - **Risk assessment** — flagged if movements were dangerous
   - **ROM status** — whether range of motion was limited
   - **Exercise plan** used during the session
   - **Intake snapshot** with safe angle limits

> **URL:** http://localhost:5000/session/1

---

### 4.11 Patient Portal — Session History

1. In the Patient Portal, click **"History"** in the nav bar
2. Shows all past sessions with date, joint, reps, and risk flags
3. Patients can track their own progress over time

> **URL:** http://localhost:5000/patient/history

---

### 4.12 PDF Report Download

1. From the Doctor Dashboard, click **"📄 PDF Report"** in the report section
2. A PDF report is generated and downloaded containing:
   - Patient session summaries
   - Score breakdowns
   - Charts and progress data

> **URL:** http://localhost:5000/report

---

## 5. API Endpoints (for advanced demo)

These can be tested via `curl` from the terminal:

```bash
# Health check
curl http://localhost:5000/api/health

# Get all sessions (requires doctor auth cookie)
curl http://localhost:5000/api/sessions

# Get all patients
curl http://localhost:5000/api/patients

# Get dashboard stats
curl http://localhost:5000/api/stats

# Get live tracker state
curl http://localhost:5000/patient/api/live

# AI prescription suggestion (requires Groq key + doctor auth)
curl http://localhost:5000/api/ai-suggest/1
```

---

## 6. Environment Variables

| Variable                    | Default                           | Description                            |
|-----------------------------|-----------------------------------|----------------------------------------|
| `REHABAI_ADMIN_PASSWORD`    | `admin123`                        | Doctor portal admin password           |
| `REHABAI_SECRET_KEY`        | `change-me-in-production-32chars!`| Flask session secret key               |
| `GROQ_API_KEY`              | *(empty — AI disabled)*           | Groq API key for AI prescription drafts|
| `REHABAI_FLASK_HOST`        | `0.0.0.0`                         | Flask bind address                     |
| `REHABAI_FLASK_PORT`        | `5000`                            | Flask port                             |
| `REHABAI_DATA_DIR`          | `/app/data`                       | Persistent data directory              |

Set these in a `.env` file in the project root, or pass them directly:

```bash
REHABAI_ADMIN_PASSWORD=securepass GROQ_API_KEY=gsk_xxx docker compose up -d
```

---

## 7. Stopping & Cleanup

```bash
# Stop the container
docker compose down

# Stop and remove volumes (WARNING: deletes all patient data)
docker compose down -v

# Rebuild after code changes
docker compose build && docker compose up -d

# View logs in real-time
docker logs -f rehabai_dashboard
```

---

## 8. Troubleshooting

| Problem                           | Solution                                                    |
|-----------------------------------|-------------------------------------------------------------|
| **Port 5000 in use**              | `docker compose down` then retry, or change port in `docker-compose.yml` |
| **Webcam not detected**           | Use Chrome/Edge, check browser permissions for camera access |
| **"No intake on file" error**     | Fill the intake form for the patient before prescribing     |
| **AI Draft button does nothing**  | Set `GROQ_API_KEY` in `.env` and rebuild                    |
| **Container won't start**         | `docker logs rehabai_dashboard` to see the error            |
| **Pose not detected**             | Ensure good lighting, stand 1–2m from camera, show full body sideways |
| **Login fails**                   | Default is `admin` / `admin123` — check `REHABAI_ADMIN_PASSWORD` |
| **Patient can't log in**          | Doctor must first create patient login credentials          |

---

## Quick Demo Script (5-minute version)

```text
1. docker compose up -d              → Start the system
2. Open http://localhost:5000        → Show landing page
3. Doctor Login: admin / admin123    → Enter doctor portal
4. Add patient "John Doe"           → Create patient record
5. Fill Intake (Acute, knee, R)     → Set medical profile + safe limits
6. Prescribe (3×10, 60s rest)       → Create exercise prescription
7. Create patient login              → john_doe / patient123
8. New window → Patient Login        → Enter patient portal
9. Start Exercise → allow camera     → Show real-time tracking
10. Switch to Doctor Dashboard       → Show live monitoring
11. Complete exercise                → Show session score + detail
12. Download PDF report              → Show generated report
```

---

*RehabAI — AI-Powered Home Physiotherapy Assistant*
