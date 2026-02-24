"""
dashboard.py
------------
Flask doctor dashboard with session-based authentication.

Routes:
  GET  /login          – login form
  POST /login          – authenticate
  GET  /logout         – end session
  GET  /               – session history table + recovery trend chart
  GET  /report         – download PDF report (optionally ?patient_id=N)
  GET  /api/sessions   – raw JSON  (optionally ?patient_id=N&limit=100)
  GET  /api/health     – liveness probe for Docker HEALTHCHECK
"""

import base64
import io
import os
import time
from datetime import datetime

import matplotlib
matplotlib.use("Agg")  # non-interactive backend
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

from flask import (
    Flask, send_file, jsonify, Response,
    request, redirect, url_for, session as flask_session,
)

import config
import database
import report_generator
import intake as intake_module
from auth import (
    login_required, role_required, do_login, do_logout,
    patient_login_required, do_patient_login, do_patient_logout,
)
import groq_assistant

app = Flask(__name__)
app.secret_key = os.environ.get("FLEXFLOW_SECRET_KEY", os.urandom(32))
_START_TIME = time.time()


# ---------------------------------------------------------------------------
# Chart helper
# ---------------------------------------------------------------------------

def _build_trend_chart(sessions: list[dict]) -> str:
    """Return a base64-encoded PNG trend chart, or '' on failure."""
    if not sessions:
        return ""

    dates, scores, risks = [], [], []
    for s in sessions:
        try:
            d = datetime.strptime(s["date"], "%Y-%m-%d %H:%M")
        except (KeyError, ValueError):
            continue
        dates.append(d)
        scores.append(s.get("recovery_score", 0))
        risks.append(s.get("risk_flag", False))

    if not dates:
        return ""

    fig, ax = plt.subplots(figsize=(9, 3.5), dpi=100)
    ax.plot(dates, scores, marker="o", color="#1f618d", linewidth=2, markersize=6)

    for d, sc, risk in zip(dates, scores, risks):
        if risk:
            ax.plot(d, sc, marker="o", color="red", markersize=10, zorder=5)

    ax.set_title("Recovery Score Trend", fontsize=13, color="#1a5276")
    ax.set_ylabel("Score (0-100)")
    ax.set_ylim(0, 105)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%m/%d %H:%M"))
    fig.autofmt_xdate(rotation=30)
    ax.grid(True, alpha=0.3)
    ax.axhline(
        config.LEVEL_3_THRESHOLD, color="green", linestyle="--",
        alpha=0.5, label=f"Level 3 (>{config.LEVEL_3_THRESHOLD})"
    )
    ax.axhline(
        config.LEVEL_2_THRESHOLD, color="orange", linestyle="--",
        alpha=0.5, label=f"Level 2 (>{config.LEVEL_2_THRESHOLD})"
    )
    ax.legend(fontsize=8)
    plt.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    buf.seek(0)
    return base64.b64encode(buf.read()).decode("utf-8")


# ---------------------------------------------------------------------------
# CSS shared across pages
# ---------------------------------------------------------------------------

_CSS = """
  /* ============================================================
     FLEXFLOW — FUTURISTIC AI SAAS / DARK NEON MEDICAL-TECH THEME
     ============================================================ */
  @import url('https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&display=swap');

  :root {
    --bg-primary:    #050816;
    --bg-secondary:  #0B1226;
    --bg-card:       #0E1629;
    --border-card:   rgba(255,255,255,0.08);
    --grad-primary:  linear-gradient(135deg, #5A8FE8, #7B6FD6);
    --glow-blue:     rgba(79,140,255,0.4);
    --glow-purple:   rgba(139,92,246,0.4);
    --glow-green:    rgba(52,211,153,0.4);
    --text-primary:  #E8ECF4;
    --text-secondary:#8892A8;
    --text-muted:    #5A6478;
    --neon-blue:     #4F8CFF;
    --neon-purple:   #8B5CF6;
    --neon-green:    #34D399;
    --neon-red:      #F87171;
    --neon-amber:    #FBBF24;
    --radius-lg:     16px;
    --radius-xl:     24px;
    --font:          'Manrope', system-ui, -apple-system, sans-serif;
  }

  *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }

  body {
    font-family: var(--font);
    background: var(--bg-primary);
    color: var(--text-primary);
    -webkit-font-smoothing: antialiased;
    font-size: 16px; line-height: 1.6;
    /* Blueprint grid background */
    background-image:
      linear-gradient(rgba(79,140,255,0.03) 1px, transparent 1px),
      linear-gradient(90deg, rgba(79,140,255,0.03) 1px, transparent 1px);
    background-size: 40px 40px;
  }

  /* ---- Fade-in animation ---- */
  @keyframes fadeInUp {
    from { opacity: 0; transform: translateY(18px); }
    to   { opacity: 1; transform: translateY(0); }
  }
  .container, .section, .cards, header {
    animation: fadeInUp 0.5s ease both;
  }

  /* ---- Gradient text utility ---- */
  .grad-text {
    background: var(--grad-primary);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    background-clip: text;
  }

  /* ---- Header ---- */
  header {
    background: rgba(11,18,38,0.85);
    backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px);
    border-bottom: 1px solid var(--border-card);
    color: var(--text-primary); padding: 0 2rem;
    height: 60px; display: flex; align-items: center; justify-content: space-between;
    box-shadow: 0 0 30px rgba(79,140,255,0.08);
    position: sticky; top: 0; z-index: 100;
  }
  header h1 { font-size: 1.25rem; font-weight: 700; letter-spacing: 0.01em; }
  header span { font-size: 0.84rem; color: var(--text-secondary); display: flex; align-items: center; gap: 0.3rem; }
  .nav-pill {
    display: inline-block;
    background: rgba(79,140,255,0.1);
    border: 1px solid rgba(79,140,255,0.2);
    border-radius: 20px; padding: 4px 14px; margin-left: 4px;
    font-size: 0.8rem; color: var(--neon-blue); text-decoration: none;
    transition: all 0.3s ease;
    white-space: nowrap;
  }
  .nav-pill:hover {
    background: rgba(79,140,255,0.2);
    border-color: var(--neon-blue);
    box-shadow: 0 0 12px var(--glow-blue);
  }
  .logout-link { color: var(--text-secondary); font-size: 0.82rem; text-decoration: none;
                 margin-left: 10px; transition: color 0.3s; }
  .logout-link:hover { color: var(--neon-red); }

  /* ---- Layout ---- */
  .container { max-width: 1200px; margin: 1.8rem auto; padding: 0 1.5rem; }

  /* ---- Stat Cards ---- */
  .cards { display: flex; gap: 1rem; margin-bottom: 1.6rem; flex-wrap: wrap; }
  .card {
    flex: 1 1 170px;
    background: var(--bg-card);
    border: 1px solid var(--border-card);
    border-radius: var(--radius-lg);
    padding: 1.2rem 1.4rem; text-align: center;
    backdrop-filter: blur(12px);
    box-shadow: 0 0 20px rgba(0,0,0,0.2);
    transition: transform 0.3s ease, box-shadow 0.3s ease, border-color 0.3s ease;
    position: relative; overflow: hidden;
  }
  .card::before {
    content: ''; position: absolute; top: 0; left: 0; right: 0; height: 3px;
    background: var(--grad-primary); opacity: 0;
    transition: opacity 0.3s ease;
  }
  .card:hover {
    transform: translateY(-4px);
    box-shadow: 0 8px 30px rgba(79,140,255,0.15);
    border-color: rgba(79,140,255,0.2);
  }
  .card:hover::before { opacity: 1; }
  .card .val {
    font-size: 2rem; font-weight: 800; line-height: 1.15;
    background: var(--grad-primary);
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
    background-clip: text;
  }
  .card .lbl { font-size: 0.75rem; color: var(--text-muted); margin-top: 0.25rem;
               text-transform: uppercase; letter-spacing: 0.06em; }

  /* ---- Section panels (Glassmorphism) ---- */
  .section {
    background: var(--bg-card);
    border: 1px solid var(--border-card);
    border-radius: var(--radius-lg);
    padding: 1.4rem 1.6rem;
    backdrop-filter: blur(12px);
    box-shadow: 0 4px 24px rgba(0,0,0,0.2);
    margin-bottom: 1.5rem;
    transition: border-color 0.3s ease;
  }
  .section:hover { border-color: rgba(79,140,255,0.15); }
  .section h2 {
    font-size: 1rem; font-weight: 700; color: var(--text-primary); margin-bottom: 0.9rem;
    padding-bottom: 0.5rem; border-bottom: 1px solid rgba(255,255,255,0.06);
    display: flex; align-items: center; gap: 0.4rem;
  }
  .section h3 { font-size: 0.92rem; font-weight: 700; color: var(--neon-blue);
                margin: 0 0 0.6rem; }

  /* ---- Form ---- */
  .form-section {
    background: rgba(79,140,255,0.04); border: 1px solid rgba(79,140,255,0.1);
    border-radius: 12px; padding: 1rem 1.2rem; margin-bottom: 1.1rem;
  }
  .form-label {
    display: block; font-size: 0.82rem; font-weight: 600; color: var(--text-secondary);
    margin-bottom: 4px; margin-top: 10px;
  }
  .form-label:first-child { margin-top: 0; }
  .form-input {
    width: 100%; padding: 0.5rem 0.7rem;
    border: 1px solid rgba(255,255,255,0.1); border-radius: 8px;
    font-size: 0.9rem; color: var(--text-primary);
    background: var(--bg-secondary);
    font-family: var(--font);
    color-scheme: dark;
    transition: border-color 0.3s, box-shadow 0.3s;
  }
  .form-input:focus {
    outline: none; border-color: var(--neon-blue);
    box-shadow: 0 0 0 3px var(--glow-blue);
  }
  .form-input[type="date"]::-webkit-calendar-picker-indicator {
    filter: invert(0.7);
    cursor: pointer;
  }
  .form-select {
    appearance: none;
    background-image:
      url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6'%3E%3Cpath d='M0 0l5 6 5-6z' fill='%238892A8'/%3E%3C/svg%3E");
    background-repeat: no-repeat; background-position: right 0.6rem center;
    padding-right: 1.8rem !important;
  }
  .grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 0.8rem; }
  .grid3 { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 0.8rem; }
  .chk-group { display: flex; flex-wrap: wrap; gap: 0.8rem; margin-top: 0.3rem; }
  .chk-group label { cursor: pointer; font-size: 0.88rem; color: var(--text-secondary);
                     display: flex; align-items: center; gap: 0.3rem; }
  .form-hint { font-size: 0.75rem; color: var(--text-muted); margin-left: 6px; }
  .form-disclaimer { font-size: 0.78rem; color: var(--text-muted);
                     border-top: 1px solid rgba(255,255,255,0.06);
                     padding-top: 0.8rem; margin-top: 0.8rem; line-height: 1.5; }

  /* ---- Filter bar ---- */
  .filter-bar { display: flex; gap: 0.8rem; align-items: center; flex-wrap: wrap;
                margin-bottom: 0.9rem; font-size: 0.88rem; }
  .filter-bar label { color: var(--text-secondary); font-weight: 600; }
  .filter-bar select, .filter-bar input {
    padding: 0.38rem 0.65rem; border: 1px solid rgba(255,255,255,0.1);
    border-radius: 8px; font-size: 0.88rem; color: var(--text-primary);
    background: var(--bg-secondary); font-family: var(--font);
  }
  .filter-bar select:focus, .filter-bar input:focus {
    outline: none; border-color: var(--neon-blue);
  }
  .filter-bar button {
    padding: 0.4rem 1rem;
    background: var(--grad-primary); color: white; border: none;
    border-radius: 20px; cursor: pointer; font-size: 0.85rem; font-weight: 600;
    font-family: var(--font);
    transition: box-shadow 0.3s, transform 0.3s;
  }
  .filter-bar button:hover {
    box-shadow: 0 0 18px var(--glow-blue);
    transform: translateY(-1px);
  }

  /* ---- Table ---- */
  .table-scroll { overflow-x: auto; border-radius: 12px; }
  table { width: 100%; border-collapse: collapse; font-size: 0.86rem; min-width: 700px; }
  thead th {
    background: var(--bg-secondary);
    color: var(--neon-blue); padding: 0.6rem 0.85rem;
    text-align: left; font-weight: 700; font-size: 0.78rem;
    text-transform: uppercase; letter-spacing: 0.06em; white-space: nowrap;
    border-bottom: 1px solid rgba(79,140,255,0.15);
  }
  thead th:first-child { border-radius: 8px 0 0 0; }
  thead th:last-child  { border-radius: 0 8px 0 0; }
  tbody td { padding: 0.5rem 0.85rem;
             border-bottom: 1px solid rgba(255,255,255,0.04);
             vertical-align: middle; color: var(--text-secondary); }
  tbody tr:nth-child(even) td { background: rgba(255,255,255,0.015); }
  tbody tr[onclick] { cursor: pointer; }
  tbody tr[onclick]:hover td {
    background: rgba(79,140,255,0.08) !important;
    transition: background 0.2s;
  }
  tbody tr:hover td { background: rgba(79,140,255,0.05); }

  /* ---- Buttons ---- */
  .btn {
    display: inline-flex; align-items: center; gap: 0.4rem;
    margin-top: 0.5rem;
    background: var(--grad-primary); color: white;
    padding: 0.55rem 1.4rem; border-radius: 20px; text-decoration: none;
    font-size: 0.9rem; font-weight: 600; border: none; cursor: pointer;
    font-family: var(--font);
    transition: box-shadow 0.3s ease, transform 0.3s ease;
  }
  .btn:hover {
    box-shadow: 0 0 20px var(--glow-blue), 0 0 40px rgba(139,92,246,0.15);
    transform: translateY(-2px);
  }
  .btn:active { transform: translateY(0); }
  .btn-sm {
    padding: 0.38rem 0.9rem; font-size: 0.82rem; border-radius: 16px;
    background: var(--grad-primary); color: white; border: none; cursor: pointer;
    font-weight: 600; font-family: var(--font);
    transition: box-shadow 0.3s ease, transform 0.3s ease;
  }
  .btn-sm:hover { box-shadow: 0 0 14px var(--glow-blue); transform: translateY(-1px); }

  /* ---- Footer ---- */
  footer {
    text-align: center; padding: 1.5rem; font-size: 0.78rem;
    color: var(--text-muted); letter-spacing: 0.02em;
  }

  /* ---- Score bars ---- */
  .score-bar-wrap { background: var(--bg-secondary); border-radius: 8px; height: 22px;
                    margin: 5px 0; overflow: hidden; border: 1px solid var(--border-card); }
  .score-bar { height: 100%; border-radius: 8px; display: flex; align-items: center;
               padding: 0 8px; color: white; font-size: 0.72rem; font-weight: 700;
               white-space: nowrap; transition: width 0.5s ease;
               background: var(--grad-primary); }

  /* ---- Info grid (session detail) ---- */
  .info-grid { display: grid; grid-template-columns: 150px 1fr; gap: 0.35rem 1rem;
               font-size: 0.9rem; margin-bottom: 0.5rem; }
  .info-grid .lk { color: var(--text-muted); font-weight: 600; font-size: 0.82rem;
                   text-transform: uppercase; letter-spacing: 0.04em;
                   display: flex; align-items: center; }

  /* ---- Phase pills ---- */
  .phase-pill {
    display: inline-block; padding: 2px 10px; border-radius: 12px;
    font-size: 0.76rem; font-weight: 700; letter-spacing: 0.03em;
    white-space: nowrap; border: 1px solid transparent;
  }
  .phase-ACUTE        { background: rgba(248,113,113,0.15); color: var(--neon-red);
                        border-color: rgba(248,113,113,0.3); }
  .phase-SUB_ACUTE    { background: rgba(251,191,36,0.12); color: var(--neon-amber);
                        border-color: rgba(251,191,36,0.3); }
  .phase-RECOVERY     { background: rgba(52,211,153,0.12); color: var(--neon-green);
                        border-color: rgba(52,211,153,0.3); }
  .phase-NON_SURGICAL { background: rgba(79,140,255,0.12); color: var(--neon-blue);
                        border-color: rgba(79,140,255,0.3); }
  .phase-none         { background: rgba(255,255,255,0.04); color: var(--text-muted);
                        font-weight: 500; }

  /* ---- Alert banners ---- */
  .alert-banner {
    background: rgba(251,191,36,0.08); border: 1px solid rgba(251,191,36,0.2);
    border-left: 4px solid var(--neon-amber); border-radius: 12px;
    padding: 0.8rem 1.1rem; margin-bottom: 1.3rem; font-size: 0.88rem;
  }
  .alert-banner b { color: var(--neon-amber); }
  .info-banner {
    background: rgba(79,140,255,0.06); border: 1px solid rgba(79,140,255,0.15);
    border-left: 4px solid var(--neon-blue); border-radius: 12px;
    padding: 0.75rem 1rem; margin-bottom: 1.3rem; font-size: 0.86rem;
  }

  /* ---- Patient overview strip ---- */
  .pt-chip {
    display: inline-flex; align-items: center; gap: 0.45rem;
    background: var(--bg-card); border: 1px solid var(--border-card);
    border-radius: 20px; padding: 0.3rem 0.75rem; margin: 3px; font-size: 0.84rem;
    transition: border-color 0.3s, box-shadow 0.3s;
  }
  .pt-chip:hover { border-color: rgba(79,140,255,0.3);
                   box-shadow: 0 0 12px var(--glow-blue); }
  .pt-chip a { color: var(--neon-blue); font-weight: 600; text-decoration: none; }

  .section-table { overflow-x: auto; margin-top: 0.4rem; }

  /* ================================================================
     PATIENT PORTAL
     ================================================================ */
  .portal-patient header {
    background: rgba(11,18,38,0.9);
    border-bottom-color: rgba(52,211,153,0.15);
    box-shadow: 0 0 30px rgba(52,211,153,0.08);
  }
  .portal-patient header h1 { color: var(--text-primary); }
  .portal-patient header span { color: var(--text-secondary); }
  .portal-patient .nav-pill {
    background: rgba(52,211,153,0.1); color: var(--neon-green);
    border-color: rgba(52,211,153,0.2);
  }
  .portal-patient .nav-pill:hover {
    background: rgba(52,211,153,0.2);
    border-color: var(--neon-green);
    box-shadow: 0 0 12px var(--glow-green);
  }

  /* Prescription card */
  .rx-card {
    background: var(--bg-card); border: 1px solid var(--border-card);
    border-radius: var(--radius-lg); padding: 1.2rem 1.3rem; margin-bottom: 1rem;
    backdrop-filter: blur(12px);
    box-shadow: 0 4px 20px rgba(0,0,0,0.2);
    transition: border-color 0.3s, box-shadow 0.3s;
  }
  .rx-card:hover { border-color: rgba(52,211,153,0.2);
                   box-shadow: 0 0 24px rgba(52,211,153,0.1); }
  .rx-card h3 { font-size: 1rem; margin-bottom: 0.4rem; color: var(--neon-green); }
  .rx-card .rx-meta { font-size: 0.82rem; color: var(--text-muted); margin-bottom: 0.6rem; }
  .rx-card a.btn-start {
    display: inline-block;
    background: var(--grad-primary); color: #fff;
    padding: 0.45rem 1.2rem; border-radius: 20px; text-decoration: none;
    font-size: 0.85rem; font-weight: 600;
    transition: box-shadow 0.3s, transform 0.3s;
  }
  .rx-card a.btn-start:hover {
    box-shadow: 0 0 18px var(--glow-green);
    transform: translateY(-2px);
  }

  /* Exercise guide two-column layout */
  .exercise-guide {
    display: grid; grid-template-columns: 1fr 1fr; gap: 1.5rem; align-items: start;
  }
  @media (max-width: 800px) {
    .exercise-guide { grid-template-columns: 1fr; }
  }
  .guide-col, .live-col {
    background: var(--bg-card); border: 1px solid var(--border-card);
    border-radius: var(--radius-lg); padding: 1.2rem 1.3rem;
    backdrop-filter: blur(12px);
    box-shadow: 0 4px 20px rgba(0,0,0,0.15);
  }
  .guide-col h3, .live-col h3 {
    font-size: 1rem; color: var(--neon-blue); margin-bottom: 0.8rem;
    border-bottom: 1px solid rgba(255,255,255,0.06); padding-bottom: 0.4rem;
  }

  /* SVG joint diagram */
  .joint-svg-wrap {
    width: 100%; max-width: 320px; margin: 0 auto 1rem;
    display: flex; flex-direction: column; align-items: center;
  }
  #joint-svg { width: 100%; height: auto; }

  /* Angle zones */
  .zone-label {
    font-size: 0.82rem; display: inline-flex; align-items: center;
    gap: 0.3rem; padding: 2px 10px; border-radius: 12px; font-weight: 600;
    border: 1px solid transparent;
  }
  .zone-safe  { background: rgba(52,211,153,0.12); color: var(--neon-green);
                border-color: rgba(52,211,153,0.25); }
  .zone-warn  { background: rgba(251,191,36,0.12); color: var(--neon-amber);
                border-color: rgba(251,191,36,0.25); }
  .zone-stop  { background: rgba(248,113,113,0.12); color: var(--neon-red);
                border-color: rgba(248,113,113,0.25); }

  /* Tip list */
  .tip-list { list-style: none; padding: 0; margin: 0; }
  .tip-list li {
    padding: 0.5rem 0.5rem 0.5rem 1.8rem; position: relative;
    font-size: 0.88rem; color: var(--text-secondary);
    border-bottom: 1px solid rgba(255,255,255,0.04);
  }
  .tip-list li:last-child { border-bottom: none; }
  .tip-list li::before { content: '\\2714'; position: absolute; left: 0.3rem;
                         color: var(--neon-green); }

  /* Live tracker panel */
  .live-angle {
    font-size: 3.5rem; font-weight: 800; text-align: center;
    line-height: 1; margin: 0.6rem 0; transition: color 0.3s;
  }
  .live-angle.zone-safe  { color: var(--neon-green); }
  .live-angle.zone-warn  { color: var(--neon-amber); }
  .live-angle.zone-stop  { color: var(--neon-red); }
  .live-stat-grid {
    display: grid; grid-template-columns: 1fr 1fr; gap: 0.5rem; margin: 0.7rem 0;
  }
  .live-stat {
    background: var(--bg-secondary); border: 1px solid var(--border-card);
    border-radius: 10px; padding: 0.6rem 0.7rem; text-align: center;
  }
  .live-stat .lsv { font-size: 1.5rem; font-weight: 700; color: var(--neon-blue); }
  .live-stat .lsl { font-size: 0.75rem; color: var(--text-muted); text-transform: uppercase; }
  .live-phase-badge {
    display: inline-block; padding: 3px 14px; border-radius: 14px;
    font-size: 0.78rem; font-weight: 700; margin-bottom: 0.5rem;
    background: rgba(79,140,255,0.12); color: var(--neon-blue);
    border: 1px solid rgba(79,140,255,0.2);
  }
  .live-inactive {
    text-align: center; color: var(--text-muted); padding: 2rem 0; font-size: 0.9rem;
  }
  #live-status-dot {
    display: inline-block; width: 9px; height: 9px;
    border-radius: 50%; background: var(--text-muted); margin-right: 5px;
    transition: background 0.3s, box-shadow 0.3s;
  }
  #live-status-dot.active {
    background: var(--neon-green);
    box-shadow: 0 0 8px var(--glow-green);
  }

  /* Doctor action buttons */
  .btn-teal {
    display: inline-block;
    background: linear-gradient(135deg, #3CC7A0, #5A8FE8); color: #fff;
    padding: 0.38rem 1rem; border-radius: 16px; font-size: 0.83rem;
    text-decoration: none; font-weight: 600; border: none; cursor: pointer;
    font-family: var(--font);
    transition: box-shadow 0.3s, transform 0.3s;
  }
  .btn-teal:hover { box-shadow: 0 0 14px rgba(60,199,160,0.3); transform: translateY(-1px); }
  .btn-danger {
    display: inline-block;
    background: linear-gradient(135deg, #E87070, #D94F4F); color: #fff;
    padding: 0.38rem 1rem; border-radius: 16px; font-size: 0.83rem;
    text-decoration: none; font-weight: 600; border: none; cursor: pointer;
    font-family: var(--font);
    transition: box-shadow 0.3s, transform 0.3s;
  }
  .btn-danger:hover { box-shadow: 0 0 14px rgba(232,112,112,0.35); transform: translateY(-1px); }

  /* ---- Responsive ---- */
  @media (max-width: 768px) {
    .cards { flex-direction: column; }
    .grid2, .grid3 { grid-template-columns: 1fr; }
    header { padding: 0 1rem; }
    header span { font-size: 0.75rem; flex-wrap: wrap; }
    .container { padding: 0 1rem; }
  }
"""

_LOGIN_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1.0"/>
  <title>FlexFlow - Doctor Login</title>
  <link href="https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&display=swap" rel="stylesheet"/>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: 'Manrope', sans-serif;
      background: #050816;
      background-image:
        linear-gradient(rgba(79,140,255,0.03) 1px, transparent 1px),
        linear-gradient(90deg, rgba(79,140,255,0.03) 1px, transparent 1px);
      background-size: 40px 40px;
      min-height: 100vh; display: flex; align-items: center; justify-content: center;
      position: relative;
    }}
    body::before {{
      content: ''; position: absolute; top: 30%; left: 50%;
      transform: translate(-50%, -50%);
      width: 500px; height: 500px;
      background: radial-gradient(circle, rgba(79,140,255,0.12) 0%, rgba(139,92,246,0.06) 40%, transparent 70%);
      pointer-events: none;
    }}
    @keyframes fadeIn {{ from {{ opacity: 0; transform: translateY(20px); }} to {{ opacity: 1; transform: translateY(0); }} }}
    .card {{
      background: rgba(14,22,41,0.8);
      backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px);
      border: 1px solid rgba(255,255,255,0.08);
      border-radius: 24px; padding: 2.5rem 2.5rem;
      box-shadow: 0 8px 40px rgba(0,0,0,0.4), 0 0 60px rgba(79,140,255,0.06);
      width: 380px; position: relative; z-index: 1;
      animation: fadeIn 0.6s ease both;
    }}
    .card::before {{
      content: ''; position: absolute; top: 0; left: 0; right: 0; height: 3px;
      background: linear-gradient(135deg, #5A8FE8, #7B6FD6);
      border-radius: 24px 24px 0 0;
    }}
    h1 {{
      text-align: center; font-size: 1.5rem; margin-bottom: 0.3rem;
      background: linear-gradient(135deg, #5A8FE8, #7B6FD6);
      -webkit-background-clip: text; -webkit-text-fill-color: transparent;
      font-weight: 800;
    }}
    .subtitle {{ text-align: center; color: #5A6478; font-size: 0.85rem; margin-bottom: 1.8rem; }}
    label {{ display: block; color: #8892A8; font-size: 0.82rem; margin-bottom: 0.3rem; font-weight: 600; }}
    input {{
      width: 100%; padding: 0.6rem 0.9rem;
      border: 1px solid rgba(255,255,255,0.1);
      border-radius: 10px; font-size: 0.95rem; margin-bottom: 1rem;
      color: #E8ECF4; background: #0B1226;
      font-family: 'Manrope', sans-serif;
      transition: border-color 0.3s, box-shadow 0.3s;
    }}
    input:focus {{
      outline: none; border-color: #4F8CFF;
      box-shadow: 0 0 0 3px rgba(79,140,255,0.2);
    }}
    button {{
      width: 100%; padding: 0.7rem;
      background: linear-gradient(135deg, #5A8FE8, #7B6FD6);
      color: white; border: none; border-radius: 12px;
      font-size: 1rem; font-weight: 700; cursor: pointer;
      font-family: 'Manrope', sans-serif;
      transition: box-shadow 0.3s, transform 0.3s;
    }}
    button:hover {{
      box-shadow: 0 0 20px rgba(90,143,232,0.3), 0 0 40px rgba(123,111,214,0.1);
      transform: translateY(-2px);
    }}
    .err {{ color: #F87171; font-size: 0.85rem; margin-bottom: 0.8rem; text-align: center; }}
    .back-link {{ display: block; text-align: center; margin-top: 1.2rem;
                  color: #5A6478; font-size: 0.82rem; text-decoration: none; }}
    .back-link:hover {{ color: #4F8CFF; }}
  </style>
</head>
<body>
  <div class="card">
    <h1>FlexFlow</h1>
    <p class="subtitle">Doctor Portal Login</p>
    {error_html}
    <form method="post">
      <label for="username">Username</label>
      <input id="username" name="username" type="text" autocomplete="username" required/>
      <label for="password">Password</label>
      <input id="password" name="password" type="password" autocomplete="current-password" required/>
      <button type="submit">Sign in</button>
    </form>
    <a href="/" class="back-link">&larr; Back to portal selection</a>
  </div>
</body>
</html>"""

_LANDING_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1.0"/>
  <title>FlexFlow &mdash; AI-Powered Rehabilitation</title>
  <link href="https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&display=swap" rel="stylesheet"/>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: 'Manrope', sans-serif;
      background: #050816;
      background-image:
        linear-gradient(rgba(79,140,255,0.03) 1px, transparent 1px),
        linear-gradient(90deg, rgba(79,140,255,0.03) 1px, transparent 1px);
      background-size: 40px 40px;
      min-height: 100vh; display: flex; flex-direction: column;
      align-items: center; justify-content: center; color: #E8ECF4;
      position: relative; overflow: hidden;
    }}
    /* Radial glow behind hero */
    body::before {{
      content: ''; position: absolute; top: 20%; left: 50%;
      transform: translate(-50%, -50%);
      width: 800px; height: 600px;
      background: radial-gradient(ellipse, rgba(79,140,255,0.12) 0%, rgba(139,92,246,0.08) 30%, rgba(52,211,153,0.04) 50%, transparent 70%);
      pointer-events: none; z-index: 0;
    }}

    @keyframes fadeInUp {{
      from {{ opacity: 0; transform: translateY(30px); }}
      to   {{ opacity: 1; transform: translateY(0); }}
    }}
    @keyframes glowPulse {{
      0%, 100% {{ box-shadow: 0 0 20px rgba(79,140,255,0.15); }}
      50%      {{ box-shadow: 0 0 40px rgba(79,140,255,0.3), 0 0 60px rgba(139,92,246,0.1); }}
    }}

    .brand {{
      text-align: center; margin-bottom: 3rem; position: relative; z-index: 1;
      animation: fadeInUp 0.6s ease both;
    }}
    .brand h1 {{
      font-size: 3.5rem; font-weight: 800; letter-spacing: 2px;
      background: linear-gradient(135deg, #5A8FE8, #7B6FD6);
      -webkit-background-clip: text; -webkit-text-fill-color: transparent;
      background-clip: text;
    }}
    .brand p {{
      font-size: 1.1rem; color: #5A6478; margin-top: 0.6rem;
      letter-spacing: 0.5px;
    }}
    .portals {{
      display: flex; gap: 2rem; flex-wrap: wrap; justify-content: center;
      position: relative; z-index: 1;
    }}
    .portal-card {{
      background: rgba(14,22,41,0.6);
      backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px);
      border: 1px solid rgba(255,255,255,0.08);
      border-radius: 24px; padding: 2.5rem 2rem; width: 320px;
      text-align: center;
      transition: transform 0.3s ease, box-shadow 0.3s ease, border-color 0.3s ease;
      animation: fadeInUp 0.7s ease both;
      position: relative; overflow: hidden;
    }}
    .portal-card:nth-child(2) {{ animation-delay: 0.15s; }}
    .portal-card::before {{
      content: ''; position: absolute; top: 0; left: 0; right: 0; height: 3px;
      opacity: 0; transition: opacity 0.3s;
    }}
    .portal-card:first-child::before {{
      background: linear-gradient(135deg, #5A8FE8, #7B6FD6);
    }}
    .portal-card:last-child::before {{
      background: linear-gradient(135deg, #3CC7A0, #5A8FE8);
    }}
    .portal-card:hover {{
      transform: translateY(-8px);
      box-shadow: 0 16px 48px rgba(0,0,0,0.4);
      border-color: rgba(79,140,255,0.2);
    }}
    .portal-card:hover::before {{ opacity: 1; }}
    .portal-card .icon {{
      font-size: 3.2rem; margin-bottom: 1rem;
      filter: drop-shadow(0 0 8px rgba(79,140,255,0.3));
    }}
    .portal-card h2 {{ font-size: 1.4rem; font-weight: 700; margin-bottom: 0.5rem; }}
    .portal-card p  {{
      font-size: 0.9rem; color: #5A6478; margin-bottom: 1.5rem; line-height: 1.6;
    }}
    .portal-card a {{
      display: inline-block; padding: 0.7rem 2.2rem; border-radius: 20px;
      text-decoration: none; font-weight: 700; font-size: 0.95rem;
      transition: box-shadow 0.3s, transform 0.3s;
    }}
    .doctor-btn {{
      background: linear-gradient(135deg, #5A8FE8, #7B6FD6); color: #fff;
    }}
    .doctor-btn:hover {{
      box-shadow: 0 0 20px rgba(90,143,232,0.35), 0 0 40px rgba(123,111,214,0.12);
      transform: translateY(-2px);
    }}
    .patient-btn {{
      background: linear-gradient(135deg, #3CC7A0, #5A8FE8); color: #fff;
    }}
    .patient-btn:hover {{
      box-shadow: 0 0 20px rgba(60,199,160,0.35), 0 0 40px rgba(90,143,232,0.12);
      transform: translateY(-2px);
    }}
    .logged-in {{
      font-size: 0.82rem; margin-top: 0.8rem; color: #5A6478;
    }}
    footer {{
      margin-top: 3rem; font-size: 0.8rem; color: #3A4458;
      position: relative; z-index: 1;
    }}
    @media (max-width: 700px) {{
      .brand h1 {{ font-size: 2.2rem; }}
      .portals {{ flex-direction: column; align-items: center; }}
      .portal-card {{ width: 90%; max-width: 360px; }}
    }}
  </style>
</head>
<body>
  <div class="brand">
    <h1>&#129656; FlexFlow</h1>
    <p>AI-Powered Physical Rehabilitation Tracking</p>
  </div>

  <div class="portals">
    <div class="portal-card">
      <div class="icon">&#129657;</div>
      <h2>Doctor Portal</h2>
      <p>View patient sessions, prescribe exercises, and monitor live tracking progress.</p>
      <a href="/login" class="doctor-btn">Doctor Login &rarr;</a>
      <div class="logged-in">{doc_status}</div>
    </div>
    <div class="portal-card">
      <div class="icon">&#127939;</div>
      <h2>Patient Portal</h2>
      <p>Start your exercise session with real-time camera tracking and guided feedback.</p>
      <a href="/patient/login" class="patient-btn">Patient Login &rarr;</a>
      <div class="logged-in">{pat_status}</div>
    </div>
  </div>

  <footer>&copy; 2025 FlexFlow &mdash; All rights reserved</footer>
</body>
</html>"""


def _phase_pill(phase: str) -> str:
    """Compact coloured pill for a patient phase, usable anywhere."""
    if not phase:
        return '<span class="phase-pill phase-none">No Intake</span>'
    meta = intake_module.PHASE_META.get(phase, {})
    css  = f"phase-{phase}"
    return (
        f'<span class="phase-pill {css}">'
        f'{meta.get("emoji","")} {meta.get("label", phase)}</span>'
    )


def _render_dashboard(sessions: list[dict], chart_b64: str,
                      patients: list[dict], patient_id: "int | None",
                      intake_map: "dict | None" = None) -> str:
    rows_html = ""
    for s in reversed(sessions):
        sid = s.get("id", "")
        risk_cell = (
            '<td style="color:#F87171;font-weight:bold;">&#9888; YES</td>'
            if s.get("risk_flag")
            else '<td style="color:#34D399;">&#10003; No</td>'
        )
        exercise_type = s.get("exercise_type") or s.get("exercise", "&mdash;")
        patient_name  = s.get("patient_name") or "&mdash;"
        click = f'onclick="location.href=\'/session/{sid}\'"' if sid else ""
        flex  = s.get("flexion_score",     "&mdash;")
        cons  = s.get("consistency_score", "&mdash;")
        smth  = s.get("smoothness_score",  "&mdash;")
        sets_str = (
            f"{s.get('sets_completed', 0)}/{s.get('target_sets', 0)}"
            if s.get("target_sets", 0) > 0 else "&mdash;"
        )
        rom_str = ('<span style="color:#FBBF24;">&#9888; Ltd</span>'
                   if s.get("rom_limited") else '<span style="color:#34D399;">&#10003;</span>')
        # Lookup patient phase from intake_map
        pt_phase_cell = "&mdash;"
        if intake_map is not None and s.get("patient_id"):
            irec = intake_map.get(s["patient_id"])
            pt_phase_cell = _phase_pill(irec["phase"] if irec else "")
        rows_html += (
            f"<tr {click}>"
            f"<td>{s.get('date', '&mdash;')}</td>"
            f"<td>{patient_name}</td>"
            f"<td>{exercise_type}</td>"
            f"<td>{pt_phase_cell}</td>"
            f"<td>{s.get('total_reps', 0)}</td>"
            f"<td>{sets_str}</td>"
            f"<td>{float(s.get('best_angle', 0)):.1f}&deg;</td>"
            f"<td>{float(s.get('stability_score', 0)):.1f}</td>"
            f"<td>{flex}</td><td>{cons}</td><td>{smth}</td>"
            f"<td>{rom_str}</td>"
            f"<td><b>{s.get('recovery_score', 0)}</b></td>"
            f"{risk_cell}"
            "</tr>"
        )

    chart_section = (
        f'<img src="data:image/png;base64,{chart_b64}"'
        ' style="max-width:100%;border-radius:8px;"/>'
        if chart_b64
        else '<p style="color:#5A6478;">Not enough data for chart.</p>'
    )

    total = len(sessions)
    avg_score = (
        round(sum(s.get("recovery_score", 0) for s in sessions) / total, 1)
        if total else 0
    )
    risk_count = sum(1 for s in sessions if s.get("risk_flag"))

    # --- Intake summary stats ---
    all_pts_list = database.list_patients()
    all_intake   = {pt["id"]: database.get_patient_intake(pt["id"]) for pt in all_pts_list}
    n_with_intake  = sum(1 for v in all_intake.values() if v)
    n_needs_intake = len(all_pts_list) - n_with_intake
    acute_pts = [
        pt for pt in all_pts_list
        if all_intake.get(pt["id"]) and all_intake[pt["id"]].get("phase") in ("ACUTE", "SUB_ACUTE")
    ]

    # --- At-risk patients banner ---
    at_risk_html = ""
    if acute_pts:
        pills = " ".join(
            f'<a href="/intake/{pt["id"]}" style="text-decoration:none;">'
            f'<b>{pt["name"]}</b> {_phase_pill(all_intake[pt["id"]]["phase"])}</a>'
            for pt in acute_pts
        )
        at_risk_html = (
            '<div class="alert-banner">'
            '<b>&#9888; Patients in Acute / Sub-Acute Phase &mdash; exercise limits are active:</b>'
            f'<div style="margin-top:0.4rem;display:flex;flex-wrap:wrap;gap:0.6rem;">{pills}</div>'
            '</div>'
        )

    # --- Needs intake banner ---
    needs_intake_html = ""
    if n_needs_intake:
        needs_pts = [
            f'<a href="/intake/{pt["id"]}" style="color:#4F8CFF;"><b>{pt["name"]}</b></a>'
            for pt in all_pts_list if not all_intake.get(pt["id"])
        ]
        needs_intake_html = (
            '<div class="info-banner">'
            '&#128203; <b>Patients without intake form:</b> '
            + ", ".join(needs_pts)
            + ' &nbsp;&mdash;&nbsp; <a href="/patients" style="color:#4F8CFF;font-weight:600;">Go to Patients &rsaquo;</a>'
            '</div>'
        )

    # Patient filter dropdown
    patient_options = '<option value="">All patients</option>'
    for pt in patients:
        sel = "selected" if pt["id"] == patient_id else ""
        patient_options += (
            f'<option value="{pt["id"]}" {sel}>{pt["name"]}</option>'
        )

    filter_bar = (
        '<div class="filter-bar">'
        '<form method="get" style="display:flex;gap:0.8rem;align-items:center;flex-wrap:wrap;">'
        "<label>Patient:</label>"
        f"<select name=\"patient_id\">{patient_options}</select>"
        '<button type="submit">Filter</button>'
        '<a href="/" class="btn" style="margin-top:0;padding:0.35rem 0.9rem;font-size:0.88rem;">Reset</a>'
        "</form></div>"
    )

    if not sessions:
        table_section = '<p style="color:#5A6478;">No sessions recorded yet.</p>'
    else:
        table_section = (
            "<table><thead><tr>"
            "<th>Date</th><th>Patient</th><th>Exercise</th><th>Phase</th><th>Reps</th>"
            "<th>Sets</th><th>Best Angle</th><th>Stability</th>"
            "<th>Flex</th><th>Cons</th><th>Smooth</th>"
            "<th>ROM</th><th>Recovery Score</th><th>Risk</th>"
            "</tr></thead>"
            f"<tbody>{rows_html}</tbody></table>"
        )

    report_param = f"?patient_id={patient_id}" if patient_id else ""
    current_user = flask_session.get("username", "unknown")
    risk_color   = "#F87171" if risk_count else "#34D399"
    intake_color = "#F87171" if n_needs_intake else "#34D399"

    # Patient overview cards (compact)
    pt_overview = "".join(
        '<div class="pt-chip">'
        f'<a href="/intake/{pt["id"]}">{pt["name"]}</a>'
        + _phase_pill(all_intake[pt["id"]]["phase"] if all_intake.get(pt["id"]) else "")
        + '</div>'
        for pt in all_pts_list
    ) or '<span style="color:#5A6478;">No patients yet.</span>'

    return (
        "<!DOCTYPE html>"
        '<html lang="en"><head>'
        '<meta charset="UTF-8"/>'
        '<meta name="viewport" content="width=device-width, initial-scale=1.0"/>'
        '<meta http-equiv="refresh" content="30"/>'
        "<title>FlexFlow &#8211; Doctor Dashboard</title>"
        f"<style>{_CSS}</style>"
        "</head><body>"
        "<header>"
        "<h1>FlexFlow &#8211; Doctor Dashboard</h1>"
        "<span>"
        " <a href='/dashboard' class='nav-pill'>&#127968; Dashboard</a>"
        " <a href='/patients' class='nav-pill'>&#128101; Patients</a>"
        " <a href='/logout' class='nav-pill'>Log out</a></span>"
        "</header>"
        '<div class="container">'

        # Stats cards
        '<div class="cards">'
        f'<div class="card"><div class="val">{total}</div>'
        '<div class="lbl">Total Sessions</div></div>'
        f'<div class="card"><div class="val">{avg_score}</div>'
        '<div class="lbl">Avg Recovery Score</div></div>'
        f'<div class="card"><div class="val" style="color:{risk_color}">{risk_count}</div>'
        '<div class="lbl">Risk Sessions</div></div>'
        f'<div class="card"><div class="val">{n_with_intake}/{len(all_pts_list)}</div>'
        '<div class="lbl">Intake Forms Filled</div></div>'
        f'<div class="card" style="border-left:4px solid {intake_color};">'
        f'<div class="val" style="color:{intake_color};">{n_needs_intake}</div>'
        '<div class="lbl">Need Intake Form</div></div>'
        "</div>"

        # Banners
        + at_risk_html
        + needs_intake_html +

        # Patient overview strip
        '<div class="section">'
        '<h2>&#128203; Patient Overview '
        '<a href="/patients" style="font-size:0.78rem;font-weight:400;color:#4F8CFF;margin-left:0.5rem;">'
        'Manage patients &rsaquo;</a></h2>'
        f'<div style="display:flex;flex-wrap:wrap;gap:2px;">{ pt_overview }</div>'
        '</div>'

        # ---- Live Session Panel ----
        """<div class="section" id="live-panel">
  <h2>&#128250; Live Session
    <span id="live-badge" style="margin-left:0.6rem;font-size:0.75rem;padding:2px 10px;
          border-radius:10px;background:rgba(255,255,255,0.06);color:#5A6478;">Waiting&hellip;</span>
  </h2>
  <div id="live-body" style="color:#5A6478;font-size:0.95rem;">No active tracker session detected.</div>
</div>
<style>
  #live-panel .live-angle {
    font-size: 3.2rem; font-weight: 800; color: #4F8CFF; line-height: 1.1;
  }
  #live-panel .live-grid {
    display: flex; gap: 2rem; align-items: flex-end; flex-wrap: wrap; margin-top: 0.5rem;
  }
  .live-phase-EXTEND { background:rgba(79,140,255,0.15); color:#4F8CFF; }
  .live-phase-FLEX   { background:rgba(251,191,36,0.15); color:#FBBF24; }
  .live-phase-RETURN { background:rgba(52,211,153,0.15); color:#34D399; }
  .live-phase-badge  { padding:3px 14px; border-radius:12px; font-size:0.83rem;
                       font-weight:700; display:inline-block; margin-top:4px;
                       border:1px solid rgba(255,255,255,0.1); }
</style>
<script>
(function(){
  var INTERVAL = 1000;
  function phaseLabel(p){
    return {EXTEND:"Straighten (\u2265160\u00b0)",FLEX:"Bend down (\u226480\u00b0)",RETURN:"Return up (\u2265160\u00b0)"}[p]||p;
  }
  function poll(){
    fetch('/api/live').then(function(r){return r.json();}).then(function(d){
      var badge = document.getElementById('live-badge');
      var body  = document.getElementById('live-body');
      if(!d.active){
        badge.textContent = 'Idle';
        badge.style.background='rgba(255,255,255,0.06)'; badge.style.color='#5A6478';
        body.innerHTML = '<span style="color:#5A6478;">No active tracker session detected.</span>';
        return;
      }
      badge.textContent = 'LIVE';
      badge.style.background='rgba(248,113,113,0.15)'; badge.style.color='#F87171';
      var angle  = d.angle != null ? d.angle.toFixed(1)+'\u00b0' : '--';
      var pClass = 'live-phase-'+(d.phase||'EXTEND');
      body.innerHTML =
        '<div class="live-grid">'
        +'<div><div class="live-angle">'+angle+'</div>'
        +'<div style="color:#5A6478;font-size:0.8rem;">Current Angle</div></div>'
        +'<div><div style="font-size:1.8rem;font-weight:700;color:#4F8CFF;">'+d.reps+'</div>'
        +'<div style="color:#5A6478;font-size:0.8rem;">Reps</div></div>'
        +'<div><div style="font-size:1.4rem;font-weight:600;">'+d.side+' '+d.joint+'</div>'
        +'<span class="live-phase-badge '+pClass+'">'+phaseLabel(d.phase)+'</span></div>'
        +'<div style="font-size:0.85rem;color:#5A6478;">'
        +'Best: <b>'+(d.best_angle!=null?d.best_angle.toFixed(1)+'\u00b0':'--')+'</b><br/>'
        +'Updated: '+(d.updated_at||'')
        +'</div>'
        +'</div>';
    }).catch(function(){});
  }
  poll();
  setInterval(poll, INTERVAL);
})();
</script>"""

        '<div class="section"><h2>&#128200; Recovery Trend</h2>'
        f'{chart_section}</div>'

        '<div class="section"><h2>&#128203; Session History</h2>'
        f'{filter_bar}<div class="section-table">{table_section}</div></div>'

        '<div class="section"><h2>&#128196; Generate Report</h2>'
        '<p style="margin-bottom:0.8rem;color:#8892A8;font-size:0.88rem;">'
        "Download a full PDF report including metrics, trend analysis, and recommendations."
        "</p>"
        f'<a href="/report{report_param}" class="btn">&#11123;&nbsp; Download PDF Report</a>'
        "</div>"

        '<div class="section" style="border:1px solid rgba(248,113,113,0.2);background:rgba(248,113,113,0.04);">'
        '<h2 style="color:#F87171;">&#9888; Danger Zone</h2>'
        '<p style="color:#8892A8;font-size:0.88rem;margin-bottom:0.8rem;">'
        'Permanently delete all patients, prescriptions, sessions, and intake data.</p>'
        '<form method="post" action="/doctor/clear-db" '
        'onsubmit="return confirm(\'Are you sure? This will delete ALL data and cannot be undone.\');">'
        '<button type="submit" class="btn" '
        'style="background:#F87171;border:none;padding:0.55rem 1.6rem;">'
        '&#128465; Clear Database</button></form></div>'

        "</div>"
        "<footer>FlexFlow &#8211; AI-Powered Home Physiotherapy Assistant</footer>"
        "</body></html>"
    )


# ---------------------------------------------------------------------------
# Detail / management page renderers
# ---------------------------------------------------------------------------

def _score_bar(score: int, max_score: int, color: str = "#4F8CFF") -> str:
    pct = max(0, min(100, int(100 * score / max_score))) if max_score else 0
    return (
        f'<div class="score-bar-wrap">'
        f'<div class="score-bar" style="background:{color};width:{pct}%">'
        f"{score}/{max_score}</div></div>"
    )


def _render_session_detail(s: dict) -> str:
    total = s.get("recovery_score", 0)
    risk  = s.get("risk_flag", False)
    badge_color = "#34D399" if total >= 70 else ("#FBBF24" if total >= 40 else "#F87171")
    risk_badge  = ('<span style="background:rgba(248,113,113,0.15);color:#F87171;padding:2px 10px;'
                   'border-radius:10px;font-size:0.82rem;">&#9888; Risk</span>'
                   if risk else "&#10003; None")
    stab_pts = round(float(s.get("stability_score", 0)) * 30 / 100)

    # Sets and ROM info
    sets_done   = s.get("sets_completed", 0)
    target_sets = s.get("target_sets", 0)
    reps_per_s  = s.get("reps_per_set", 0)
    sets_str    = f"{sets_done}/{target_sets}" if target_sets else "&mdash;"
    rom_lim     = s.get("rom_limited", 0)
    rom_flex    = s.get("rom_flex_used", 80.0)
    rom_ext     = s.get("rom_extend_used", 160.0)
    rom_badge   = ('<span style="background:rgba(251,191,36,0.15);color:#FBBF24;padding:2px 8px;'
                   'border-radius:8px;font-size:0.82rem;">&#9888; Limited ROM</span>'
                   if rom_lim else
                   '<span style="color:#34D399;">&#10003; Full ROM</span>')

    # Patient intake phase & safe limits
    intake_section = ""
    if s.get("patient_id"):
        irec = database.get_patient_intake(s["patient_id"])
        if irec and irec.get("phase"):
            phase  = irec["phase"]
            meta   = intake_module.PHASE_META.get(phase, {})
            jt     = (s.get("exercise_type") or "knee").replace("_flexion","").lower()
            limits = intake_module.get_safe_limits(phase, jt)
            plan   = intake_module.get_exercise_plan(phase, jt)
            plan_rows = "".join(
                f'<tr><td style="padding:4px 8px;">{e["name"]}</td>'
                f'<td style="padding:4px 8px;text-align:center;">{e["sets"]}x{e["reps"]}</td>'
                f'<td style="padding:4px 8px;text-align:center;color:#5A6478;">{e["rest_s"]}s rest</td></tr>'
                for e in plan
            )
            conds = []
            if irec.get("has_diabetes"):      conds.append("Diabetes")
            if irec.get("has_hypertension"):  conds.append("Hypertension")
            if irec.get("has_osteoporosis"):  conds.append("Osteoporosis")
            if irec.get("has_neurological"):  conds.append("Neurological condition")
            if irec.get("has_balance_issues"): conds.append("Balance issues")
            cond_str = ", ".join(conds) if conds else "None reported"
            intake_section = (
                '<div class="section">'
                f'<h2>&#9877; Patient Intake &mdash; {s.get("patient_name","")}'
                f' <a href="/intake/{s["patient_id"]}" style="font-size:0.78rem;font-weight:400;">edit &rsaquo;</a></h2>'
                '<div style="display:grid;grid-template-columns:1fr 1fr;gap:1rem;">'
                # Left: phase + limits
                f'<div style="background:{meta.get("badge_bg","#eee")};border-radius:8px;padding:0.9rem 1.1rem;">'
                f'<div style="font-size:1.1rem;font-weight:700;color:{meta.get("colour_hex","#333")};margin-bottom:0.4rem;">'
                f'{meta.get("emoji","")} {meta.get("label",phase)}</div>'
                f'<div style="font-size:0.84rem;color:#8892A8;margin-bottom:0.6rem;">{meta.get("description","")}</div>'
                '<table style="font-size:0.84rem;border-collapse:collapse;">'
                f'<tr><td style="color:#8892A8;padding-right:12px;">Rep target</td><td><b>Bend to {limits["rep_target"]:.0f}\u00b0</b></td></tr>'
                f'<tr><td style="color:#FBBF24;">&#9888; Caution</td><td>angle &lt; <b>{limits["warn_angle"]:.0f}\u00b0</b></td></tr>'
                f'<tr><td style="color:#F87171;">&#128168; Stop</td><td>angle &lt; <b>{limits["stop_angle"]:.0f}\u00b0</b></td></tr>'
                f'<tr><td style="color:#8892A8;">Health flags</td><td>{cond_str}</td></tr>'
                f'<tr><td style="color:#8892A8;">Goals</td><td>{irec.get("goals") or "&mdash;"}</td></tr>'
                '</table></div>'
                # Right: exercise plan
                '<div>'
                '<div style="font-weight:600;color:#4F8CFF;margin-bottom:0.5rem;">Recommended plan</div>'
                '<table style="font-size:0.83rem;border-collapse:collapse;width:100%;">'
                f'<tbody>{plan_rows}</tbody></table>'
                f'<div style="margin-top:0.7rem;font-size:0.78rem;color:#5A6478;">'
                f'Surgery: {irec.get("surgery_type") or "None"} &nbsp;\u2022&nbsp; '
                f'Weeks post-op: {irec.get("weeks_post_surgery") or "N/A"} &nbsp;\u2022&nbsp; '
                f'Pain level: {irec.get("pain_level") or "N/A"}/10</div>'
                '</div></div></div>'
            )
    return (
        "<!DOCTYPE html><html lang='en'><head>"
        '<meta charset="UTF-8"/>'
        f'<title>Session #{s.get("id")} &ndash; FlexFlow</title>'
        f"<style>{_CSS}</style>"
        "</head><body>"
        "<header>"
        "<h1>FlexFlow &ndash; Session Detail</h1>"
        "<span>"
        "<a href='/dashboard' class='nav-pill'>&#127968; Dashboard</a>"
        " <a href='/patients' class='nav-pill'>&#128101; Patients</a>"
        " <a href='/logout' class='nav-pill'>Log out</a>"
        "</span>"
        "</header>"
        '<div class="container">'
        '<div class="cards">'
        f'<div class="card"><div class="val" style="color:{badge_color}">{total}</div>'
        '<div class="lbl">Recovery Score</div></div>'
        f'<div class="card"><div class="val">{s.get("total_reps", 0)}</div>'
        '<div class="lbl">Total Reps</div></div>'
        f'<div class="card"><div class="val">{sets_str}</div>'
        '<div class="lbl">Sets Completed</div></div>'
        f'<div class="card"><div class="val">{float(s.get("best_angle", 0)):.1f}&deg;</div>'
        '<div class="lbl">Best Angle</div></div>'
        f'<div class="card"><div class="val">{float(s.get("stability_score", 0)):.1f}</div>'
        '<div class="lbl">Stability (0&ndash;100)</div></div>'
        "</div>"
        '<div class="section"><h2>Session Info</h2>'
        '<div class="info-grid">'
        f'<span class="lk">Patient</span><span><b>{s.get("patient_name") or "&mdash;"}</b></span>'
        f'<span class="lk">Date</span><span>{s.get("date", "&mdash;")}</span>'
        f'<span class="lk">Exercise</span><span>{s.get("exercise_type", "&mdash;")}</span>'
        f'<span class="lk">Sets</span><span>{sets_str} &nbsp;({reps_per_s} reps/set)</span>'
        f'<span class="lk">ROM Status</span><span>{rom_badge}</span>'
        f'<span class="lk">Flex Threshold</span><span>{rom_flex}&deg;</span>'
        f'<span class="lk">Extend Threshold</span><span>{rom_ext}&deg;</span>'
        f'<span class="lk">Risk Flag</span><span>{risk_badge}</span>'
        f'<span class="lk">Notes</span><span>{s.get("notes") or "&mdash;"}</span>'
        "</div></div>"
        + intake_section +
        '<div class="section"><h2>Score Breakdown</h2>'
        f'<p style="color:#8892A8;margin-bottom:3px;">Flexion &mdash; progress towards deep bend (30 pts)</p>'
        f'{_score_bar(s.get("flexion_score", 0), 30, "#4F8CFF")}'
        f'<p style="color:#8892A8;margin:10px 0 3px;">Stability &mdash; body sway &amp; alignment (30 pts)</p>'
        f'{_score_bar(stab_pts, 30, "#34D399")}'
        f'<p style="color:#8892A8;margin:10px 0 3px;">Consistency &mdash; rep timing regularity (20 pts)</p>'
        f'{_score_bar(s.get("consistency_score", 0), 20, "#8B5CF6")}'
        f'<p style="color:#8892A8;margin:10px 0 3px;">Smoothness &mdash; movement velocity control (20 pts)</p>'
        f'{_score_bar(s.get("smoothness_score", 0), 20, "#FBBF24")}'
        "</div>"
        "</div>"
        "<footer>FlexFlow &ndash; AI-Powered Home Physiotherapy Assistant</footer>"
        "</body></html>"
    )


def _render_patients_page(patients: list[dict], error: str = "") -> str:
    current_user = flask_session.get("username", "unknown")
    error_html = f'<p style="color:#F87171;margin-bottom:0.8rem;">{error}</p>' if error else ""

    # Load intake records for all patients to show phase badge
    intake_map = {}
    for pt in patients:
        rec = database.get_patient_intake(pt["id"])
        if rec:
            intake_map[pt["id"]] = rec

    def _phase_badge(pid: int) -> str:
        rec = intake_map.get(pid)
        if not rec or not rec.get("phase"):
            return ('<a href="/intake/' + str(pid) + '" '
                    'style="color:#F87171;font-size:0.8rem;font-weight:600;">'
                    '&#128203; Fill Intake</a>')
        return _phase_pill(rec["phase"])

    def _rx_count(pid: int) -> str:
        rxs = database.list_prescriptions(pid, active_only=True)
        if not rxs:
            return '<span style="color:#5A6478;font-size:0.8rem;">no Rx</span>'
        return f'<span class="zone-label zone-safe">{len(rxs)} active</span>'

    rows = "".join(
        "<tr>"
        f"<td>{pt['id']}</td>"
        f"<td><b>{pt['name']}</b></td>"
        f"<td>{pt.get('dob') or '&mdash;'}</td>"
        f"<td>{pt.get('affected_side', '&mdash;')}</td>"
        f"<td>{_phase_badge(pt['id'])}</td>"
        f"<td style='white-space:nowrap;'>"
        f"<a href='/doctor/patient/{pt['id']}' class='btn-sm' style='margin-right:4px;'>&#128196; Detail</a>"
        f"<a href='/doctor/ai-setup/{pt['id']}' class='btn-sm' "
        f"style='background:linear-gradient(135deg,#7B6FD6,#5A8FE8);border:none;color:#fff;'>&#129302; AI Setup</a>"
        f"</td>"
        f"<td>{_rx_count(pt['id'])}</td>"
        "</tr>"
        for pt in patients
    ) or '<tr><td colspan="7" style="color:#5A6478;text-align:center;">No patients yet.</td></tr>'
    return (
        "<!DOCTYPE html><html lang='en'><head>"
        '<meta charset="UTF-8"/>'
        "<title>Patients &ndash; FlexFlow</title>"
        f"<style>{_CSS}</style>"
        "</head><body>"
        "<header><h1>FlexFlow &ndash; Patient Management</h1>"
        "<span>"
        " <a href='/dashboard' class='nav-pill'>&#127968; Dashboard</a>"
        " <a href='/logout' class='nav-pill'>Log out</a></span>"
        "</header>"
        '<div class="container">'
        '<div class="section"><h2>Add New Patient</h2>'
        f"{error_html}"
        '<form method="post">'
        '<div class="grid3" style="margin-bottom:0.8rem;">'
        '<div><label class="form-label">Name *</label>'
        '<input name="name" required class="form-input" placeholder="John Doe"/></div>'
        '<div><label class="form-label">Date of Birth</label>'
        '<input name="dob" type="date" class="form-input"/></div>'
        '<div><label class="form-label">Affected Side</label>'
        '<select name="affected_side" class="form-input form-select">'
        '<option value="RIGHT">Right</option><option value="LEFT">Left</option>'
        '</select></div>'
        '</div>'
        '<button type="submit" class="btn-sm">Add Patient</button>'
        '</form></div>'
        '<div class="section"><h2>Patient List</h2>'
        '<p style="font-size:0.85rem;color:#8892A8;">Click <b>&#129302; AI Setup</b> to quickly prescribe exercises for a patient with AI.</p>'
        "<table><thead><tr><th>ID</th><th>Name</th><th>DOB</th><th>Side</th><th>Phase</th><th>Actions</th><th>Rx</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></div>"
        "</div>"
        "<footer>FlexFlow &ndash; AI-Powered Home Physiotherapy Assistant</footer>"
        "</body></html>"
    )


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.route("/login", methods=["GET", "POST"])
def login():
    if flask_session.get("user_id"):
        return redirect(url_for("doctor_dashboard"))

    error_html = ""
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if do_login(username, password):
            return redirect(url_for("doctor_dashboard"))
        error_html = '<p class="err">Invalid username or password.</p>'

    return Response(
        _LOGIN_PAGE.format(error_html=error_html),
        mimetype="text/html",
    )


@app.route("/doctor/clear-db", methods=["POST"])
@login_required
def clear_db():
    """Wipe all data from the database."""
    with database.get_db() as conn:
        for tbl in ["sessions", "prescriptions", "patient_intake", "patient_users", "patients"]:
            conn.execute(f"DELETE FROM {tbl}")
    return redirect(url_for("doctor_dashboard"))


@app.route("/logout")
def logout():
    do_logout()
    return redirect(url_for("landing"))


@app.route("/")
def landing():
    """Public landing page — pick Doctor or Patient portal."""
    # If already logged in as doctor, offer a quick link
    doc_name = flask_session.get("username")
    pat_name = flask_session.get("patient_name")
    doc_status = f"Logged in as {doc_name}" if doc_name else ""
    pat_status = f"Logged in as {pat_name}" if pat_name else ""
    return Response(_LANDING_PAGE.format(
        doc_status=doc_status,
        pat_status=pat_status,
    ), mimetype="text/html")


@app.route("/dashboard")
@login_required
def doctor_dashboard():
    patient_id = request.args.get("patient_id", type=int)
    sessions   = database.load_sessions(patient_id=patient_id, limit=200)
    patients   = _get_all_patients()
    chart_b64  = _build_trend_chart(sessions)
    # Build intake map for phase columns in session table
    all_pts = database.list_patients()
    intake_map = {pt["id"]: database.get_patient_intake(pt["id"]) for pt in all_pts}
    html = _render_dashboard(sessions, chart_b64, patients, patient_id, intake_map)
    return Response(html, mimetype="text/html")


@app.route("/report")
@login_required
def download_report():
    patient_id = request.args.get("patient_id", type=int)
    sessions = database.load_sessions(patient_id=patient_id, limit=200)
    pdf_path = report_generator.generate_pdf(sessions, patient_id=patient_id)
    return send_file(
        pdf_path,
        as_attachment=True,
        download_name="flexflow_report.pdf",
        mimetype="application/pdf",
    )


@app.route("/api/sessions")
@login_required
def api_sessions():
    patient_id = request.args.get("patient_id", type=int)
    limit = request.args.get("limit", default=100, type=int)
    return jsonify(database.load_sessions(patient_id=patient_id, limit=limit))


@app.route("/api/health")
def api_health():
    """Liveness probe used by Docker HEALTHCHECK."""
    try:
        database.load_sessions(limit=1)
        return jsonify({"status": "ok", "uptime_s": round(time.time() - _START_TIME, 1)})
    except Exception as exc:  # noqa: BLE001
        return jsonify({"status": "error", "detail": str(exc)}), 500


@app.route("/session/<int:session_id>")
@login_required
def session_detail(session_id: int):
    s = database.get_session(session_id)
    if s is None:
        return Response("<h1>Session not found</h1>", status=404, mimetype="text/html")
    return Response(_render_session_detail(s), mimetype="text/html")


@app.route("/patients", methods=["GET", "POST"])
@login_required
def patients():
    error = ""
    if request.method == "POST":
        name  = request.form.get("name", "").strip()
        dob   = request.form.get("dob", "").strip() or None
        side  = request.form.get("affected_side", "RIGHT")
        if name:
            pid = database.create_patient(name=name, dob=dob, affected_side=side)
            return redirect(url_for("doctor_ai_setup", patient_id=pid))
        error = "Patient name is required."
    pts = database.list_patients()
    return Response(_render_patients_page(pts, error), mimetype="text/html")


@app.route("/api/patients")
@login_required
def api_patients():
    return jsonify(database.list_patients())


@app.route("/intake/<int:patient_id>", methods=["GET", "POST"])
@login_required
def intake_form(patient_id: int):
    patient = database.get_patient(patient_id)
    if patient is None:
        return Response("<h1>Patient not found</h1>", status=404, mimetype="text/html")

    saved_msg = ""
    if request.method == "POST":
        data = {
            "age":                   request.form.get("age", type=int),
            "gender":                request.form.get("gender"),
            "height_cm":             request.form.get("height_cm", type=float),
            "weight_kg":             request.form.get("weight_kg", type=float),
            "occupation":            request.form.get("occupation"),
            "had_surgery":           request.form.get("had_surgery") == "1",
            "surgery_type":          request.form.get("surgery_type"),
            "surgery_date":          request.form.get("surgery_date") or None,
            "surgery_side":          request.form.get("surgery_side"),
            "current_issue":         request.form.get("current_issue"),
            "weeks_post_surgery":    request.form.get("weeks_post_surgery", type=int),
            "pain_level":            request.form.get("pain_level", type=int),
            "doctor_clearance":      request.form.get("doctor_clearance") == "1",
            "movement_restrictions": request.form.get("movement_restrictions"),
            "has_diabetes":          "has_diabetes" in request.form,
            "has_hypertension":      "has_hypertension" in request.form,
            "has_osteoporosis":      "has_osteoporosis" in request.form,
            "has_neurological":      "has_neurological" in request.form,
            "has_balance_issues":    "has_balance_issues" in request.form,
            "goals":                 ", ".join(request.form.getlist("goals")),
        }
        database.save_patient_intake(patient_id, data)
        saved_msg = "Intake saved successfully."

    intake_rec = database.get_patient_intake(patient_id)
    return Response(
        _render_intake_page(patient, intake_rec, saved_msg),
        mimetype="text/html",
    )


def _render_intake_page(patient: dict, intake_rec: "dict|None", saved_msg: str = "") -> str:
    current_user = flask_session.get("username", "unknown")
    pid = patient["id"]
    pname = patient["name"]

    # Determine current phase if intake exists
    phase_html = ""
    plan_html  = ""
    limits_html = ""
    if intake_rec and intake_rec.get("phase"):
        phase  = intake_rec["phase"]
        meta   = intake_module.PHASE_META.get(phase, {})
        limits = intake_module.get_safe_limits(phase, patient.get("affected_side", "knee").lower())
        plan   = intake_module.get_exercise_plan(phase, patient.get("affected_side", "knee").lower())

        phase_html = (
            f'<div style="margin:1.2rem 0;padding:1rem 1.4rem;background:{meta.get("badge_bg","#eee")};'
            f'border-left:5px solid {meta.get("colour_hex","#999")};border-radius:6px;">'
            f'<h3 style="margin:0 0 0.4rem;color:{meta.get("colour_hex")};">{meta.get("emoji")} {meta.get("label")}</h3>'
            f'<p style="margin:0;color:#8892A8;">{meta.get("description","")}</p>'
            '</div>'
        )

        limits_html = (
            '<div style="margin:1rem 0;padding:0.9rem 1.2rem;background:rgba(79,140,255,0.06);border:1px solid rgba(79,140,255,0.1);border-radius:12px;">'
            '<h4 style="margin:0 0 0.5rem;color:#4F8CFF;">Safe Angle Limits for Exercises</h4>'
            '<table style="font-size:0.88rem;border-collapse:collapse;">'
            '<tr><th style="text-align:left;padding:4px 12px 4px 0;color:#8892A8;">Rep Target</th>'
            f'<td style="padding:4px 0;">Bend to <b>{limits["rep_target"]:.0f}°</b> to count a rep</td></tr>'
            '<tr><th style="text-align:left;padding:4px 12px 4px 0;color:#FBBF24;">⚠ Caution</th>'
            f'<td style="padding:4px 0;">Alert if angle &lt; <b>{limits["warn_angle"]:.0f}°</b> &mdash; reduce angle</td></tr>'
            '<tr><th style="text-align:left;padding:4px 12px 4px 0;color:#F87171;">🚨 Stop</th>'
            f'<td style="padding:4px 0;">STOP if angle &lt; <b>{limits["stop_angle"]:.0f}°</b> &mdash; exceeds safe range</td></tr>'
            '</table>'
            '</div>'
        )

        if plan:
            plan_rows = "".join(
                f'<tr><td style="padding:5px 10px;">{e["name"]}</td>'
                f'<td style="padding:5px 10px;text-align:center;">{e["sets"]}</td>'
                f'<td style="padding:5px 10px;text-align:center;">{e["reps"]}</td>'
                f'<td style="padding:5px 10px;text-align:center;">{e["rest_s"]}s</td></tr>'
                for e in plan
            )
            plan_html = (
                '<div style="margin:1rem 0;">'
                '<h4 style="color:#4F8CFF;margin-bottom:0.5rem;">Recommended Exercise Plan</h4>'
                '<table style="font-size:0.88rem;border-collapse:collapse;width:100%;">'
                '<thead><tr style="background:rgba(79,140,255,0.1);">'
                '<th style="padding:6px 10px;text-align:left;color:#4F8CFF;">Exercise</th>'
                '<th style="padding:6px 10px;color:#4F8CFF;">Sets</th>'
                '<th style="padding:6px 10px;color:#4F8CFF;">Reps</th>'
                '<th style="padding:6px 10px;color:#4F8CFF;">Rest</th>'
                '</tr></thead>'
                f'<tbody>{plan_rows}</tbody>'
                '</table></div>'
            )

    def _v(field, default=""):
        """Get a field value from the current intake record."""
        if intake_rec:
            v = intake_rec.get(field)
            return v if v is not None else default
        return default

    def _chk(field):
        return 'checked' if _v(field) else ''

    def _sel(field, value):
        return 'selected' if _v(field) == value else ''

    goals_saved = (_v("goals") or "").split(", ")
    def _goal_chk(g):
        return 'checked' if g in goals_saved else ''

    surgery_options = "".join(
        f'<option value="{s}" {_sel("surgery_type", s)}>{s}</option>'
        for s in intake_module.SURGERY_TYPES
    )
    issue_options = "".join(
        f'<option value="{s}" {_sel("current_issue", s)}>{s}</option>'
        for s in intake_module.CURRENT_ISSUES
    )
    occ_options = "".join(
        f'<option value="{s}" {_sel("occupation", s)}>{s}</option>'
        for s in intake_module.OCCUPATION_OPTIONS
    )

    saved_html = f'<p style="color:#34D399;font-weight:600;">{saved_msg}</p>' if saved_msg else ''

    INP = 'class="form-input"'
    LBL = 'class="form-label"'
    SEC = 'class="form-section"'

    had_surg_val = int(_v("had_surgery", 0))
    had_surg_yes = 'selected' if had_surg_val == 1 else ''
    had_surg_no  = 'selected' if had_surg_val == 0 else ''
    doc_clr_val  = int(_v("doctor_clearance", 0))
    doc_clr_yes  = 'selected' if doc_clr_val == 1 else ''
    doc_clr_no   = 'selected' if doc_clr_val == 0 else ''

    return (
        "<!DOCTYPE html><html lang='en'><head>"
        '<meta charset="UTF-8"/>'
        '<meta name="viewport" content="width=device-width, initial-scale=1.0"/>'
        f"<title>Intake &ndash; {pname} &ndash; FlexFlow</title>"
        f"<style>{_CSS}</style>"
        "</head><body>"
        "<header><h1>FlexFlow &ndash; Patient Intake</h1>"
        "<span>"
        " <a href='/dashboard' class='nav-pill'>&#127968; Dashboard</a>"
        " <a href='/patients' class='nav-pill'>&#128101; Patients</a>"
        " <a href='/logout' class='nav-pill'>Log out</a></span>"
        "</header>"
        '<div class="container">'
        f'<div class="section"><h2>Intake Form &mdash; {pname} (ID {pid})</h2>'
        f"{saved_html}"
        f"{phase_html}"
        f"{limits_html}"
        f"{plan_html}"
        '<form method="post">'

        # --- Basic Details ---
        f'<div {SEC}>'
        '<h3>🧍 Basic Details</h3>'
        '<div class="grid3">'
        f'<div><label {LBL}>Age</label><input name="age" type="number" min="1" max="120" value="{_v("age")}" {INP}/></div>'
        f'<div><label {LBL}>Gender</label>'
        f'<select name="gender" {INP} class="form-input form-select">'
        f'<option value="" {_sel("gender","")}>Select...</option>'
        f'<option value="Male" {_sel("gender","Male")}>Male</option>'
        f'<option value="Female" {_sel("gender","Female")}>Female</option>'
        f'<option value="Other" {_sel("gender","Other")}>Other</option>'
        '</select></div>'
        f'<div><label {LBL}>Occupation</label><select name="occupation" {INP} class="form-input form-select"><option value="">Select...</option>{occ_options}</select></div>'
        f'<div><label {LBL}>Height (cm)</label><input name="height_cm" type="number" step="0.1" value="{_v("height_cm")}" {INP}/></div>'
        f'<div><label {LBL}>Weight (kg)</label><input name="weight_kg" type="number" step="0.1" value="{_v("weight_kg")}" {INP}/></div>'
        '</div></div>'

        # --- Medical Background ---
        f'<div {SEC}>'
        '<h3>🏥 Medical Background</h3>'
        f'<div><label {LBL}>Did the patient undergo surgery?</label>'
        f'<select name="had_surgery" {INP} class="form-input form-select">'
        f'<option value="0" {had_surg_no}>No</option>'
        f'<option value="1" {had_surg_yes}>Yes</option>'
        '</select></div>'
        '<div class="grid3" style="margin-top:10px;">'
        f'<div><label {LBL}>Surgery Type</label><select name="surgery_type" {INP} class="form-input form-select"><option value="">Select...</option>{surgery_options}</select></div>'
        f'<div><label {LBL}>Surgery Date</label><input name="surgery_date" type="date" value="{_v("surgery_date")}" {INP}/></div>'
        f'<div><label {LBL}>Surgery Side</label>'
        f'<select name="surgery_side" {INP} class="form-input form-select">'
        f'<option value="" {_sel("surgery_side","")}>N/A</option>'
        f'<option value="LEFT" {_sel("surgery_side","LEFT")}>Left</option>'
        f'<option value="RIGHT" {_sel("surgery_side","RIGHT")}>Right</option>'
        f'<option value="BOTH" {_sel("surgery_side","BOTH")}>Both</option>'
        '</select></div>'
        '</div>'
        f'<div style="margin-top:10px;"><label {LBL}>If no surgery — current issue</label><select name="current_issue" {INP} class="form-input form-select"><option value="">Select...</option>{issue_options}</select></div>'
        '</div>'

        # --- Recovery Stage ---
        f'<div {SEC}>'
        '<h3>⏳ Recovery Stage</h3>'
        '<div class="grid3">'
        f'<div><label {LBL}>Weeks post-surgery</label><input name="weeks_post_surgery" type="number" min="0" value="{_v("weeks_post_surgery")}" {INP}/></div>'
        f'<div><label {LBL}>Pain level (0–10)</label><input name="pain_level" type="number" min="0" max="10" value="{_v("pain_level")}" {INP}/></div>'
        f'<div><label {LBL}>Doctor clearance?</label>'
        f'<select name="doctor_clearance" {INP} class="form-input form-select">'
        f'<option value="0" {doc_clr_no}>No</option>'
        f'<option value="1" {doc_clr_yes}>Yes</option>'
        '</select></div>'
        '</div>'
        f'<div style="margin-top:10px;"><label {LBL}>Movement restrictions</label>'
        f'<input name="movement_restrictions" value="{_v("movement_restrictions")}" placeholder="e.g. No deep squats" {INP}/></div>'
        '</div>'

        # --- Health Conditions ---
        f'<div {SEC}>'
        '<h3>🩺 Health Conditions</h3>'
        '<div class="chk-group">'
        f'<label><input type="checkbox" name="has_diabetes" {_chk("has_diabetes")}/> Diabetes</label>'
        f'<label><input type="checkbox" name="has_hypertension" {_chk("has_hypertension")}/> Hypertension</label>'
        f'<label><input type="checkbox" name="has_osteoporosis" {_chk("has_osteoporosis")}/> Osteoporosis</label>'
        f'<label><input type="checkbox" name="has_neurological" {_chk("has_neurological")}/> Neurological condition</label>'
        f'<label><input type="checkbox" name="has_balance_issues" {_chk("has_balance_issues")}/> Balance issues</label>'
        '</div></div>'

        # --- Goals ---
        f'<div {SEC}>'
        '<h3>🎯 Goals</h3>'
        '<div class="chk-group">'
        + "".join(
            f'<label><input type="checkbox" name="goals" value="{g}" {_goal_chk(g)}/> {g}</label>'
            for g in intake_module.GOAL_OPTIONS
        ) +
        '</div></div>'

        # Disclaimer
        f'<p class="form-disclaimer"><b>Disclaimer:</b> {intake_module.DISCLAIMER}</p>'

        '<button type="submit" class="btn" style="margin-top:0.8rem;">&#128190;&nbsp; Save Intake</button>'
        '</form></div></div>'
        "<footer>FlexFlow &ndash; AI-Powered Home Physiotherapy Assistant</footer>"
        "</body></html>"
    )


@app.route("/api/stats")
@login_required
def api_stats():
    patient_id = request.args.get("patient_id", type=int)
    return jsonify(database.get_stats(patient_id=patient_id))


@app.route("/api/live")
@login_required
def api_live():
    """Return the current joint-tracker live state (updated every ~1 s by the tracker)."""
    state = database.get_live_state()
    if state is None:
        return jsonify({"active": False})
    state["active"] = True
    return jsonify(state)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _get_all_patients() -> list[dict]:
    """Return [{id, name}] from the patients table."""
    try:
        with database.get_db() as conn:
            rows = conn.execute(
                "SELECT id, name FROM patients ORDER BY name COLLATE NOCASE"
            ).fetchall()
        return [{"id": r["id"], "name": r["name"]} for r in rows]
    except Exception:  # noqa: BLE001
        return []


# ===========================================================================
# DOCTOR PORTAL ROUTES
# ===========================================================================

def _doc_header(current_user: str) -> str:
    return (
        "<header><h1>FlexFlow &ndash; Doctor Portal</h1>"
        "<span>"
        " <a href='/dashboard' class='nav-pill'>&#127968; Dashboard</a>"
        " <a href='/patients' class='nav-pill'>&#128101; Patients</a>"
        " <a href='/logout' class='nav-pill'>Log&nbsp;out</a></span>"
        "</header>"
    )


@app.route("/doctor/patient/<int:patient_id>")
@login_required
def doctor_patient_detail(patient_id: int):
    """Detailed patient view: intake + active prescriptions + session history."""
    with database.get_db() as conn:
        pt = conn.execute(
            "SELECT * FROM patients WHERE id=?", (patient_id,)
        ).fetchone()
    if pt is None:
        return "Patient not found", 404
    pt = dict(pt)
    intake_rec = database.get_patient_intake(patient_id)
    prescriptions = database.list_prescriptions(patient_id)
    sessions = database.load_sessions(patient_id=patient_id, limit=20)
    patient_login = database.get_patient_user_by_patient(patient_id)
    current_user = flask_session.get("username", "unknown")

    def _rx_row(rx):
        rid = rx["id"]
        status = (
            '<span class="zone-label zone-safe">Active</span>'
            if rx.get("active")
            else '<span class="zone-label zone-stop">Inactive</span>'
        )
        deact = (
            f"<form method='post' action='/doctor/rx/{rid}/deactivate' style='display:inline;'>"
            "<button class='btn-danger' style='font-size:0.78rem;'>Deactivate</button></form>"
            if rx.get("active") else ""
        )
        edit_url = f"/doctor/prescribe/{patient_id}?edit={rid}"
        return (
            f"<tr><td>{rid}</td>"
            f"<td>{rx.get('joint', '—')}</td>"
            f"<td>{rx.get('exercise_type', '—')}</td>"
            f"<td>{rx.get('sets', '—')} &times; {rx.get('reps_per_set', '—')}</td>"
            f"<td>{rx.get('frequency_per_week', '—')}&times;/wk</td>"
            f"<td>{rx.get('start_date', '—')}</td>"
            f"<td>{status}</td>"
            f"<td style='white-space:nowrap;'>"
            f"<a href='{edit_url}' class='btn-teal' style='margin-right:4px;font-size:0.78rem;'>Edit</a>"
            f"{deact}</td></tr>"
        )

    rx_rows = "".join(_rx_row(rx) for rx in prescriptions) or (
        '<tr><td colspan="8" style="color:#5A6478;text-align:center;">No prescriptions yet.</td></tr>'
    )

    def _sess_row(s):
        sid = s.get("id")
        return (
            f"<tr><td>{sid}</td><td>{s.get('started_at', '—')}</td>"
            f"<td>{s.get('joint', '—')}</td><td>{s.get('total_reps', 0)}</td>"
            f"<td><a href='/session/{sid}' style='color:#4F8CFF;'>Detail</a></td></tr>"
        )

    sess_rows = "".join(_sess_row(s) for s in sessions) or (
        '<tr><td colspan="5" style="color:#5A6478;text-align:center;">No sessions yet.</td></tr>'
    )

    login_section = (
        f"<p>Web login: <b>{patient_login['username']}</b> "
        f"<a href='/doctor/patient/{patient_id}/create-login' class='btn-teal' style='font-size:0.8rem;'>Change password</a></p>"
        if patient_login else
        f"<p style='color:#5A6478;font-size:0.9rem;'>No web login yet. "
        f"<a href='/doctor/patient/{patient_id}/create-login' class='btn-teal' style='font-size:0.8rem;'>Create login</a></p>"
    )

    body = (
        f"<div class='container'>"
        f"<div class='section'><h2>{pt['name']}</h2>"
        f"<div class='info-grid'>"
        f"<span class='lk'>DOB</span><span>{pt.get('dob','—')}</span>"
        f"<span class='lk'>Side</span><span>{pt.get('affected_side','—')}</span>"
        f"<span class='lk'>Phase</span><span>{_phase_pill(intake_rec.get('phase','') if intake_rec else '')}</span>"
        f"<span class='lk'>Notes</span><span>{pt.get('notes','—')}</span>"
        f"</div>"
        f"{login_section}"
        f"<p style='margin-top:0.8rem;'>"
        f"<a href='/intake/{patient_id}' class='btn'>&#9998; Edit Intake</a> "
        f"<a href='/doctor/prescribe/{patient_id}' class='btn-teal'>&#43; New Prescription</a> "
        f"<a href='/doctor/ai-setup/{patient_id}' class='btn' "
        f"style='background:linear-gradient(135deg,#7B6FD6,#5A8FE8);border:none;'>&#129302; AI Quick Setup</a></p>"
        f"</div>"
        f"<div class='section'><h2>Prescriptions</h2>"
        f"<div class='section-table'><table><thead><tr>"
        f"<th>ID</th><th>Joint</th><th>Exercise</th><th>Sets×Reps</th>"
        f"<th>Freq</th><th>Start</th><th>Status</th><th>Actions</th>"
        f"</tr></thead><tbody>{rx_rows}</tbody></table></div></div>"
        f"<div class='section'><h2>Recent Sessions</h2>"
        f"<div class='section-table'><table><thead><tr>"
        f"<th>ID</th><th>Date</th><th>Joint</th><th>Reps</th><th></th>"
        f"</tr></thead><tbody>{sess_rows}</tbody></table></div></div>"
        f"</div>"
    )

    return (
        "<!DOCTYPE html><html lang='en'><head>"
        '<meta charset="UTF-8"/>'
        f"<title>{pt['name']} &ndash; FlexFlow</title>"
        f"<style>{_CSS}</style>"
        "</head><body>"
        + _doc_header(current_user)
        + body
        + "<footer>FlexFlow &ndash; AI-Powered Home Physiotherapy Assistant</footer>"
        + "</body></html>"
    )


# ---------------------------------------------------------------------------
# AI Quick Setup — auto-fills intake + prescribes via Groq in one step
# ---------------------------------------------------------------------------
@app.route("/doctor/ai-setup/<int:patient_id>", methods=["GET", "POST"])
@login_required
def doctor_ai_setup(patient_id: int):
    """Minimal form: pick joint → AI fills intake + creates prescription."""
    with database.get_db() as conn:
        pt = conn.execute("SELECT * FROM patients WHERE id=?", (patient_id,)).fetchone()
    if pt is None:
        return "Patient not found", 404
    pt = dict(pt)
    current_user = flask_session.get("username", "unknown")
    result_html = ""

    if request.method == "POST":
        joint = request.form.get("joint", "knee").lower()
        phase = request.form.get("phase", "RECOVERY")
        pain  = int(request.form.get("pain_score", 4))
        issue = request.form.get("current_issue", "")
        surgery = request.form.get("surgery_type", "")
        pin   = request.form.get("pin", "1234").strip()

        # 1) Auto-fill intake
        intake_data = {
            "phase": phase,
            "pain_score": pain,
            "surgery_type": surgery or "N/A",
            "affected_joint": joint,
            "affected_side": pt.get("affected_side", "RIGHT"),
            "weeks_injured": {"ACUTE": 1, "SUB_ACUTE": 4, "RECOVERY": 8, "NON_SURGICAL": 0}.get(phase, 4),
            "current_issue": issue,
            "goals": "Improve Mobility",
            "occupation": "Other",
        }
        database.save_patient_intake(patient_id, intake_data)

        # 2) AI-draft prescription
        try:
            rx_data = groq_assistant.suggest_prescription(intake_data, joint)
        except Exception:
            rx_data = {
                "exercise_type": f"{joint}_flexion",
                "sets": 3, "reps_per_set": 10, "rest_s": 60,
                "frequency_per_week": 3,
                "notes": f"Standard {joint} rehabilitation protocol.",
                "safety_warnings": "Stop if sharp pain.",
            }

        # 3) Save prescription
        import datetime as _dt
        today = _dt.date.today().isoformat()
        end = (_dt.date.today() + _dt.timedelta(weeks=4)).isoformat()
        rx_id = database.save_prescription({
            "patient_id": patient_id,
            "doctor_id": flask_session.get("user_id"),
            "joint": joint,
            "exercise_type": rx_data.get("exercise_type", f"{joint}_flexion"),
            "sets": int(rx_data.get("sets", 3)),
            "reps_per_set": int(rx_data.get("reps_per_set", 10)),
            "rest_s": int(rx_data.get("rest_s", 60)),
            "frequency_per_week": int(rx_data.get("frequency_per_week", 3)),
            "start_date": today,
            "end_date": end,
            "notes": rx_data.get("notes", "") + (
                ("\nSafety: " + rx_data["safety_warnings"]) if rx_data.get("safety_warnings") else ""
            ),
        })

        # 4) Generate tips
        try:
            tips = groq_assistant.get_exercise_tips(
                {"joint": joint, "exercise_type": rx_data.get("exercise_type"),
                 "sets": rx_data.get("sets"), "reps_per_set": rx_data.get("reps_per_set"),
                 "notes": rx_data.get("notes")},
                phase,
            )
            database.update_prescription_tips(rx_id, "\n".join(tips))
        except Exception:
            pass

        # 5) Create / update patient login — username = name, password = PIN
        auto_uname = pt["name"].lower().replace(" ", "_")
        try:
            database.update_patient_user(patient_id, auto_uname, pin)
        except Exception:
            pass

        result_html = (
            f"<div class='alert-ok' style='background:rgba(52,211,153,0.1);border:1px solid rgba(52,211,153,0.3);"
            f"border-radius:12px;padding:1.2rem;margin-bottom:1rem;'>"
            f"<h3 style='color:#34D399;margin:0 0 0.5rem;'>&#10003; AI Setup Complete!</h3>"
            f"<p><b>Intake:</b> {phase} phase, {joint} joint, pain {pain}/10</p>"
            f"<p><b>Prescription:</b> {rx_data.get('exercise_type')} &mdash; "
            f"{rx_data.get('sets')}&times;{rx_data.get('reps_per_set')} reps, "
            f"{rx_data.get('rest_s')}s rest</p>"
            f"<p><b>Patient Login:</b> "
            f"Username: <code style='background:rgba(79,140,255,0.1);padding:2px 8px;"
            f"border-radius:4px;'>{auto_uname}</code> &nbsp; "
            f"PIN: <code style='background:rgba(79,140,255,0.1);padding:2px 8px;"
            f"border-radius:4px;'>{pin}</code></p>"
            f"<p style='margin-top:0.8rem;'>"
            f"<a href='/doctor/patient/{patient_id}' class='btn-teal'>View Patient &rarr;</a></p>"
            f"</div>"
        )

    # Joint options
    joint_opts = "".join(
        f"<option value='{j}'>{j.title()}</option>"
        for j in ["knee", "elbow", "neck"]
    )

    body = (
        f"<div class='container'><div class='section'>"
        f"<h2>&#129302; AI Quick Setup for {pt['name']}</h2>"
        f"<p style='color:#8892A8;font-size:0.88rem;margin-bottom:1rem;'>"
        f"Pick the joint &mdash; AI does the rest.</p>"
        + result_html
        + "<form method='post'><div style='display:flex;gap:1rem;flex-wrap:wrap;align-items:end;'>"
        + f"<div style='flex:1;min-width:140px;'><label class='form-label'>Joint</label>"
          f"<select name='joint' class='form-input form-select'>{joint_opts}</select></div>"
        + f"<div style='flex:1;min-width:140px;'><label class='form-label'>PIN <span class='form-hint'>patient login</span></label>"
          f"<input name='pin' type='text' value='1234' class='form-input' "
          f"placeholder='e.g. 1234' required/></div>"
        + "<div>"
          "<button type='submit' class='btn' "
          "style='background:linear-gradient(135deg,#7B6FD6,#5A8FE8);border:none;padding:0.7rem 2rem;font-size:1rem;'>"
          "&#129302; Run AI Setup</button>"
        + "</div></div></form></div></div>"
    )

    return (
        "<!DOCTYPE html><html lang='en'><head>"
        '<meta charset="UTF-8"/>'
        f"<title>AI Setup &ndash; {pt['name']} &ndash; FlexFlow</title>"
        f"<style>{_CSS}</style>"
        "</head><body>"
        + _doc_header(current_user)
        + body
        + "<footer>FlexFlow &ndash; AI-Powered Home Physiotherapy Assistant</footer>"
        + "</body></html>"
    )


@app.route("/doctor/prescribe/<int:patient_id>", methods=["GET", "POST"])
@login_required
def doctor_prescribe(patient_id: int):
    """Create (or edit) a prescription for a patient, with optional Groq AI draft."""
    with database.get_db() as conn:
        pt = conn.execute(
            "SELECT * FROM patients WHERE id=?", (patient_id,)
        ).fetchone()
    if pt is None:
        return "Patient not found", 404
    pt = dict(pt)

    edit_id = request.args.get("edit", type=int)
    existing = database.get_prescription(edit_id) if edit_id else None
    intake_rec = database.get_patient_intake(patient_id)
    current_user = flask_session.get("username", "unknown")
    doctor_id = flask_session.get("user_id", 0)

    msg = ""
    if request.method == "POST":
        data = {
            "patient_id": patient_id,
            "doctor_id": doctor_id,
            "joint": request.form.get("joint", ""),
            "exercise_type": request.form.get("exercise_type", ""),
            "sets": int(request.form.get("sets") or 3),
            "reps_per_set": int(request.form.get("reps_per_set") or 10),
            "rest_s": int(request.form.get("rest_s") or 60),
            "frequency_per_week": int(request.form.get("frequency_per_week") or 3),
            "start_date": request.form.get("start_date", ""),
            "end_date": request.form.get("end_date", ""),
            "notes": request.form.get("notes", ""),
        }
        if edit_id:
            with database.get_db() as conn:
                conn.execute(
                    """UPDATE prescriptions SET joint=:joint, exercise_type=:exercise_type,
                       sets=:sets, reps_per_set=:reps_per_set, rest_s=:rest_s,
                       frequency_per_week=:frequency_per_week, start_date=:start_date,
                       end_date=:end_date, notes=:notes WHERE id=?""",
                    (*data.values(), edit_id)
                )
        else:
            new_id = database.save_prescription(data)
            # Auto-generate Groq tips in background
            try:
                tips = groq_assistant.get_exercise_tips(
                    {**data, "notes": data["notes"]},
                    (intake_rec or {}).get("phase", "RECOVERY")
                )
                database.update_prescription_tips(new_id, "\n".join(tips))
            except Exception:  # noqa: BLE001
                pass
        return redirect(url_for("doctor_patient_detail", patient_id=patient_id))

    # Pre-fill from existing or blank
    rx = existing or {}
    v = rx.get

    def _inp(name, label, typ="text", default="", extra=""):
        val = v(name, default)
        return (
            f"<div><label class='form-label'>{label}</label>"
            f"<input name='{name}' type='{typ}' value='{val}' class='form-input' {extra}/></div>"
        )

    joint_opts = "".join(
        f"<option value='{j}' {'selected' if v('joint') == j else ''}>{j}</option>"
        for j in ["knee", "elbow", "shoulder", "hip", "ankle", "wrist"]
    )

    body = (
        f"<div class='container'>"
        f"<div class='section'>"
        f"<h2>{'Edit' if edit_id else 'New'} Prescription for {pt['name']}</h2>"
        f"<p style='font-size:0.85rem;color:#8892A8;'>Phase: {_phase_pill(intake_rec.get('phase','') if intake_rec else '')}</p>"
        + (f"<div class='info-banner' id='ai-banner' style='display:none;'>"
           f"<b>&#129302; AI Draft</b> &mdash; <span id='ai-msg'>Loading…</span></div>")
        + f"<form method='post'><div class='grid3'>"
        + f"<div><label class='form-label'>Joint</label>"
          f"<select name='joint' class='form-input form-select'>{joint_opts}</select></div>"
        + _inp("exercise_type", "Exercise Type", default=v("exercise_type", "knee_flexion"))
        + _inp("sets", "Sets", "number", v("sets", 3), "min='1' max='10'")
        + _inp("reps_per_set", "Reps per Set", "number", v("reps_per_set", 10), "min='1' max='50'")
        + _inp("rest_s", "Rest (seconds)", "number", v("rest_s", 60), "min='10' max='300'")
        + _inp("frequency_per_week", "Freq / Week", "number", v("frequency_per_week", 3), "min='1' max='7'")
        + _inp("start_date", "Start Date", "date", v("start_date", ""))
        + _inp("end_date", "End Date", "date", v("end_date", ""))
        + f"</div><div><label class='form-label'>Notes</label>"
          f"<textarea name='notes' class='form-input' rows='3'>{v('notes','')}</textarea></div>"
        + f"<div style='margin-top:0.8rem;'>"
          f"<button type='submit' class='btn'>&#128190; Save Prescription</button> "
          f"<button type='button' class='btn-teal' onclick=\"loadAIDraft({patient_id})\">&#129302; AI Draft</button> "
          f"<a href='/doctor/patient/{patient_id}' class='btn-sm'>&#8592; Back</a></div>"
        + f"</form></div></div>"
    )

    script = f"""<script>
function loadAIDraft(pid){{
  var b = document.getElementById('ai-banner');
  var m = document.getElementById('ai-msg');
  b.style.display='block'; m.textContent='Fetching suggestion…';
  fetch('/api/ai-suggest/'+pid)
    .then(r=>r.json())
    .then(d=>{{
      if(d.error){{ m.textContent='Error: '+d.error; return; }}
      m.textContent='';
      var fields=['exercise_type','sets','reps_per_set','rest_s','frequency_per_week'];
      fields.forEach(function(f){{
        var el=document.querySelector('[name="'+f+'"]');
        if(el && d[f]) el.value=d[f];
      }});
      var n=document.querySelector('[name="notes"]');
      if(n && d.notes) n.value=d.notes+(d.safety_warnings?'\\nSafety: '+d.safety_warnings:'');
      m.textContent='Fields filled from AI suggestion. Review before saving.';
    }}).catch(e=>{{ m.textContent='Network error.'; }});
}}
</script>"""

    return (
        "<!DOCTYPE html><html lang='en'><head>"
        '<meta charset="UTF-8"/>'
        f"<title>Prescribe &ndash; FlexFlow</title>"
        f"<style>{_CSS}</style>"
        "</head><body>"
        + _doc_header(current_user)
        + body
        + "<footer>FlexFlow &ndash; AI-Powered Home Physiotherapy Assistant</footer>"
        + script
        + "</body></html>"
    )


@app.route("/doctor/rx/<int:rx_id>/deactivate", methods=["POST"])
@login_required
def doctor_deactivate_rx(rx_id: int):
    rx = database.get_prescription(rx_id)
    if rx is None:
        return "Not found", 404
    database.deactivate_prescription(rx_id)
    return redirect(url_for("doctor_patient_detail", patient_id=rx["patient_id"]))


@app.route("/doctor/patient/<int:patient_id>/create-login", methods=["GET", "POST"])
@login_required
def doctor_create_patient_login(patient_id: int):
    with database.get_db() as conn:
        pt = conn.execute(
            "SELECT * FROM patients WHERE id=?", (patient_id,)
        ).fetchone()
    if pt is None:
        return "Patient not found", 404
    pt = dict(pt)
    existing = database.get_patient_user_by_patient(patient_id)
    current_user = flask_session.get("username", "unknown")
    msg = ""

    if request.method == "POST":
        uname = request.form.get("username", "").strip()
        pwd = request.form.get("password", "").strip()
        if not uname or not pwd:
            msg = "Username and password are required."
        else:
            try:
                database.update_patient_user(patient_id, uname, pwd)
                return redirect(url_for("doctor_patient_detail", patient_id=patient_id))
            except Exception as exc:  # noqa: BLE001
                msg = str(exc)

    msg_html = f"<p style='color:#F87171;margin-bottom:0.8rem;'>{msg}</p>" if msg else ""
    default_uname = existing["username"] if existing else pt["name"].lower().replace(" ", "_")

    body = (
        f"<div class='container'><div class='section'>"
        f"<h2>{'Update' if existing else 'Create'} Web Login for {pt['name']}</h2>"
        + msg_html
        + "<form method='post'>"
        + "<div class='grid3' style='margin-bottom:0.8rem;'>"
        + f"<div><label class='form-label'>Username</label>"
          f"<input name='username' class='form-input' value='{default_uname}' required/></div>"
        + "<div><label class='form-label'>Password</label>"
          "<input name='password' type='password' class='form-input' required/></div>"
        + "</div>"
        + "<button type='submit' class='btn'>&#128190; Save</button> "
        + f"<a href='/doctor/patient/{patient_id}' class='btn-sm'>&#8592; Back</a>"
        + "</form></div></div>"
    )

    return (
        "<!DOCTYPE html><html lang='en'><head>"
        '<meta charset="UTF-8"/>'
        f"<title>Patient Login &ndash; FlexFlow</title>"
        f"<style>{_CSS}</style>"
        "</head><body>"
        + _doc_header(current_user)
        + body
        + "<footer>FlexFlow &ndash; AI-Powered Home Physiotherapy Assistant</footer>"
        + "</body></html>"
    )


@app.route("/api/ai-suggest/<int:patient_id>")
@login_required
def api_ai_suggest(patient_id: int):
    """Return a Groq-generated prescription suggestion as JSON."""
    intake_rec = database.get_patient_intake(patient_id)
    if intake_rec is None:
        return jsonify({"error": "No intake on file for this patient"})
    with database.get_db() as conn:
        pt = conn.execute("SELECT * FROM patients WHERE id=?", (patient_id,)).fetchone()
    joint = (intake_rec.get("affected_joint") or "knee").lower()
    intake_dict = {
        "phase": intake_rec.get("phase", "RECOVERY"),
        "pain_score": intake_rec.get("pain_score", 4),
        "weeks_injured": intake_rec.get("weeks_injured", 4),
        "comorbidities": intake_rec.get("comorbidities", ""),
        "goals": intake_rec.get("goals", ""),
        "notes": intake_rec.get("notes", ""),
    }
    try:
        result = groq_assistant.suggest_prescription(intake_dict, joint)
        return jsonify(result)
    except Exception as exc:  # noqa: BLE001
        return jsonify({"error": str(exc)})


# ===========================================================================
# PATIENT PORTAL ROUTES
# ===========================================================================

def _patient_header(patient_name: str, extra_links: str = "") -> str:
    return (
        "<header><h1>FlexFlow &ndash; My Rehab Portal</h1>"
        f"<span>Hello, <b>{patient_name}</b>"
        " <a href='/patient/' class='nav-pill'>&#127968; Home</a>"
        " <a href='/patient/history' class='nav-pill'>&#128202; History</a>"
        + extra_links
        + " <a href='/patient/logout' class='nav-pill'>Log&nbsp;out</a></span>"
        "</header>"
    )


@app.route("/patient/login", methods=["GET", "POST"])
def patient_login():
    error = ""
    if request.method == "POST":
        if do_patient_login(
            request.form.get("username", ""),
            request.form.get("password", "")
        ):
            return redirect(request.args.get("next") or url_for("patient_home"))
        error = "Invalid name or PIN."

    error_html = f'<p class="err">{error}</p>' if error else ""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>Patient Login &ndash; FlexFlow</title>
<link href="https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&display=swap" rel="stylesheet"/>
<style>
  *{{box-sizing:border-box;margin:0;padding:0;}}
  body{{
    font-family:'Manrope',sans-serif;
    background:#050816;
    background-image:
      linear-gradient(rgba(52,211,153,0.03) 1px, transparent 1px),
      linear-gradient(90deg, rgba(52,211,153,0.03) 1px, transparent 1px);
    background-size:40px 40px;
    min-height:100vh;display:flex;align-items:center;justify-content:center;
    position:relative;
  }}
  body::before{{
    content:'';position:absolute;top:30%;left:50%;
    transform:translate(-50%,-50%);
    width:500px;height:500px;
    background:radial-gradient(circle,rgba(52,211,153,0.12) 0%,rgba(79,140,255,0.06) 40%,transparent 70%);
    pointer-events:none;
  }}
  @keyframes fadeIn{{from{{opacity:0;transform:translateY(20px);}}to{{opacity:1;transform:translateY(0);}}}}
  .card{{
    background:rgba(14,22,41,0.8);
    backdrop-filter:blur(16px);-webkit-backdrop-filter:blur(16px);
    border:1px solid rgba(255,255,255,0.08);
    border-radius:24px;padding:2.5rem;
    box-shadow:0 8px 40px rgba(0,0,0,0.4),0 0 60px rgba(52,211,153,0.06);
    width:380px;position:relative;z-index:1;
    animation:fadeIn 0.6s ease both;
  }}
  .card::before{{
    content:'';position:absolute;top:0;left:0;right:0;height:3px;
    background:linear-gradient(135deg,#3CC7A0,#5A8FE8);
    border-radius:24px 24px 0 0;
  }}
  h1{{
    text-align:center;font-size:1.5rem;margin-bottom:0.3rem;
    background:linear-gradient(135deg,#3CC7A0,#5A8FE8);
    -webkit-background-clip:text;-webkit-text-fill-color:transparent;
    font-weight:800;
  }}
  .subtitle{{text-align:center;color:#5A6478;font-size:0.85rem;margin-bottom:1.8rem;}}
  label{{display:block;margin-top:0.8rem;margin-bottom:0.3rem;
         font-size:0.82rem;color:#8892A8;font-weight:600;}}
  input{{width:100%;padding:0.6rem 0.9rem;border:1px solid rgba(255,255,255,0.1);
         border-radius:10px;font-size:0.95rem;color:#E8ECF4;
         background:#0B1226;font-family:'Manrope',sans-serif;
         transition:border-color 0.3s,box-shadow 0.3s;}}
  input:focus{{outline:none;border-color:#34D399;
              box-shadow:0 0 0 3px rgba(52,211,153,0.2);}}
  button{{width:100%;margin-top:1.2rem;padding:0.7rem;
          background:linear-gradient(135deg,#3CC7A0,#5A8FE8);
          color:white;border:none;border-radius:12px;font-size:1rem;
          font-weight:700;cursor:pointer;font-family:'Manrope',sans-serif;
          transition:box-shadow 0.3s,transform 0.3s;}}
  button:hover{{
    box-shadow:0 0 20px rgba(60,199,160,0.3),0 0 40px rgba(90,143,232,0.1);
    transform:translateY(-2px);
  }}
  .err{{color:#F87171;font-size:0.85rem;margin-bottom:0.8rem;text-align:center;}}
  .back-link{{display:block;text-align:center;margin-top:1.2rem;
              color:#5A6478;font-size:0.82rem;text-decoration:none;}}
  .back-link:hover{{color:#34D399;}}
</style></head><body>
<div class="card">
  <h1>&#127973; FlexFlow</h1>
  <p class="subtitle">Patient Portal Login</p>
  {error_html}
  <form method="post">
    <label>Name</label>
    <input name="username" type="text" autocomplete="username" required placeholder="e.g. john_doe"/>
    <label>PIN</label>
    <input name="password" type="password" autocomplete="current-password" required placeholder="Enter your PIN"/>
    <button type="submit">Sign in</button>
  </form>
  <a href="/" class="back-link">&larr; Back to portal selection</a>
</div>
</body></html>"""


@app.route("/patient/logout")
def patient_logout():
    do_patient_logout()
    return redirect(url_for("patient_login"))


@app.route("/patient/")
@patient_login_required
def patient_home():
    patient_id   = flask_session["patient_id"]
    patient_name = flask_session.get("patient_name", "Patient")
    prescriptions = database.list_prescriptions(patient_id, active_only=True)
    sessions = database.load_sessions(patient_id=patient_id, limit=5)

    rx_cards = ""
    for rx in prescriptions:
        rx_cards += (
            f"<div class='rx-card'>"
            f"<h3>&#9877; {rx.get('exercise_type','Exercise').replace('_',' ').title()} &mdash; {rx.get('joint','').title()} Joint</h3>"
            f"<div class='rx-meta'>"
            f"{rx.get('sets','?')} sets &times; {rx.get('reps_per_set','?')} reps &bull; "
            f"{rx.get('frequency_per_week','?')}&times;/week &bull; "
            f"Rest {rx.get('rest_s','?')}s &bull; "
            f"Prescribed by Dr. {rx.get('doctor_name','—')}"
            f"</div>"
            + (f"<p style='font-size:0.84rem;color:#8892A8;margin-bottom:0.6rem;'>{rx.get('notes','')}</p>" if rx.get('notes') else "")
            + f"<a href='/patient/exercise/{rx['id']}' class='btn-start'>&#9654; Start Exercise</a>"
            f"</div>"
        )
    if not rx_cards:
        rx_cards = "<p style='color:#5A6478;'>No active prescriptions. Ask your doctor to set one up.</p>"

    sess_rows = "".join(
        f"<tr><td>{s.get('date','—')[:10]}</td>"
        f"<td>{(s.get('exercise_type','—').split('_')[0]).title()}</td>"
        f"<td>{s.get('total_reps',0)}</td></tr>"
        for s in sessions
    ) or '<tr><td colspan="3" style="color:#5A6478;text-align:center;">No sessions yet. Let\'s get started!</td></tr>'

    body = (
        "<div class='container'>"
        "<div class='section'><h2>&#128218; Your Prescriptions</h2>"
        f"{rx_cards}"
        "</div>"
        "<div class='section'><h2>&#128202; Recent Sessions</h2>"
        "<div class='section-table'>"
        "<table><thead><tr><th>Date</th><th>Joint</th><th>Reps</th></tr></thead>"
        f"<tbody>{sess_rows}</tbody></table>"
        "</div></div></div>"
    )

    return (
        "<!DOCTYPE html><html lang='en'><head>"
        '<meta charset="UTF-8"/>'
        "<title>My Rehab &ndash; FlexFlow</title>"
        f"<style>{_CSS}</style>"
        "</head><body class='portal-patient'>"
        + _patient_header(patient_name)
        + body
        + "<footer>FlexFlow &ndash; AI-Powered Home Physiotherapy Assistant</footer>"
        + "</body></html>"
    )


@app.route("/patient/exercise/<int:rx_id>")
@patient_login_required
def patient_exercise(rx_id: int):
    """Full in-browser exercise page with camera, MediaPipe pose, and live tracking."""
    patient_id = flask_session["patient_id"]
    rx = database.get_prescription(rx_id)
    if rx is None or rx["patient_id"] != patient_id:
        return "Prescription not found", 404

    patient_name = flask_session.get("patient_name", "Patient")
    joint = (rx.get("joint") or "knee").lower()
    exercise_type = (rx.get("exercise_type") or "knee_flexion").replace("_", " ").title()
    tips_raw = rx.get("groq_tips") or ""
    tips = [t.strip() for t in tips_raw.split("\n") if t.strip()] if tips_raw else [
        "Move slowly and in a controlled manner.",
        "Stop if you feel sharp pain.",
        "Breathe steadily throughout.",
        "Keep your back straight.",
        "Rest fully between sets.",
    ]
    tips_html = "".join(f"<li>{t}</li>" for t in tips[:8])

    # Thresholds — load from intake safe limits if available
    intake_rec = database.get_patient_intake(patient_id)
    if intake_rec:
        phase = intake_rec.get("phase", "RECOVERY")
        limits = intake_module.get_safe_limits(phase, joint)
        ext_thresh = int(limits["extend_thr"])
        flex_thresh = int(limits["rep_target"])
    else:
        ext_thresh = 150
        flex_thresh = 90
    hysteresis = 5
    target_sets = int(rx.get("sets") or 3)
    reps_per_set = int(rx.get("reps_per_set") or 10)
    rest_s = int(rx.get("rest_s") or 60)
    rx_exercise_type = rx.get("exercise_type") or "knee_flexion"

    # Prescription data as a JSON blob for JS
    import json as _json
    rx_json = _json.dumps({
        "rx_id": rx_id,
        "joint": joint,
        "exercise_type": rx_exercise_type,
        "ext_thresh": ext_thresh,
        "flex_thresh": flex_thresh,
        "hysteresis": hysteresis,
        "target_sets": target_sets,
        "reps_per_set": reps_per_set,
        "rest_s": rest_s,
    })

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>{exercise_type} &ndash; FlexFlow</title>
<style>
{_CSS}

/* ---- Exercise page overrides ---- */
.exercise-wrap {{
  display: grid;
  grid-template-columns: 2fr 1fr;
  gap: 1.2rem;
  align-items: start;
  margin-top: 0.5rem;
}}
@media (max-width: 900px) {{
  .exercise-wrap {{ grid-template-columns: 1fr; }}
}}
.cam-panel {{
  position: relative;
  background: var(--bg-secondary);
  border: 1px solid var(--border-card);
  border-radius: var(--radius-lg);
  overflow: hidden;
  aspect-ratio: 16/9;
  box-shadow: 0 4px 30px rgba(0,0,0,0.3);
}}
.cam-panel video, .cam-panel canvas {{
  position: absolute;
  top: 0; left: 0;
  width: 100%; height: 100%;
  object-fit: cover;
}}
.cam-panel video {{ transform: scaleX(-1); }}
.cam-panel canvas {{ transform: scaleX(-1); pointer-events: none; }}
.cam-placeholder {{
  display: flex; flex-direction: column;
  align-items: center; justify-content: center;
  height: 100%; color: var(--text-muted); font-size: 0.95rem;
  text-align: center; padding: 2rem;
}}
.cam-placeholder svg {{ width: 80px; margin-bottom: 1rem; opacity: 0.3;
                        stroke: var(--neon-green); }}

/* Stats sidebar */
.stats-panel {{
  background: var(--bg-card);
  border: 1px solid var(--border-card);
  border-radius: var(--radius-lg); padding: 1.2rem 1.3rem;
  backdrop-filter: blur(12px);
  box-shadow: 0 4px 24px rgba(0,0,0,0.2);
}}
.stats-panel h3 {{
  font-size: 1rem; color: var(--neon-green); margin-bottom: 0.8rem;
  border-bottom: 1px solid rgba(255,255,255,0.06); padding-bottom: 0.4rem;
}}
.big-angle {{
  font-size: 4rem; font-weight: 800; text-align: center;
  line-height: 1; margin: 0.5rem 0; transition: color 0.3s;
}}
.big-angle.zone-safe  {{ color: var(--neon-green); }}
.big-angle.zone-warn  {{ color: var(--neon-amber); }}
.big-angle.zone-stop  {{ color: var(--neon-red); }}
.stat-grid {{
  display: grid; grid-template-columns: 1fr 1fr;
  gap: 0.5rem; margin: 0.7rem 0;
}}
.stat-box {{
  background: var(--bg-secondary); border: 1px solid var(--border-card);
  border-radius: 10px; padding: 0.6rem 0.7rem; text-align: center;
}}
.stat-box .sv {{ font-size: 1.5rem; font-weight: 700; color: var(--neon-blue); }}
.stat-box .sl {{ font-size: 0.75rem; color: var(--text-muted); text-transform: uppercase; }}
.phase-badge-live {{
  display: inline-block; padding: 3px 14px; border-radius: 14px;
  font-size: 0.82rem; font-weight: 700;
  background: rgba(52,211,153,0.12); color: var(--neon-green);
  border: 1px solid rgba(52,211,153,0.2); margin-bottom: 0.3rem;
}}
.feedback-msg {{
  text-align: center; font-size: 1.1rem; font-weight: 700;
  padding: 0.5rem; margin: 0.4rem 0; border-radius: 10px;
  transition: background 0.3s;
}}
.fb-good  {{ background: rgba(52,211,153,0.12); color: var(--neon-green); }}
.fb-warn  {{ background: rgba(251,191,36,0.12); color: var(--neon-amber); }}
.fb-stop  {{ background: rgba(248,113,113,0.12); color: var(--neon-red); }}
.fb-info  {{ background: rgba(79,140,255,0.12); color: var(--neon-blue); }}

.btn-row {{ display: flex; gap: 0.5rem; flex-wrap: wrap; margin-top: 0.8rem; }}
.btn-row button {{
  flex: 1; min-width: 100px; padding: 0.6rem 0.8rem;
  border: none; border-radius: 12px; font-size: 0.9rem;
  font-weight: 600; cursor: pointer; font-family: var(--font);
  transition: box-shadow 0.3s, transform 0.3s;
}}
.btn-start-cam {{
  background: linear-gradient(135deg, #3CC7A0, #5A8FE8); color: #fff;
}}
.btn-start-cam:hover {{
  box-shadow: 0 0 16px rgba(60,199,160,0.3);
  transform: translateY(-2px);
}}
.btn-stop-cam {{
  background: linear-gradient(135deg, #E87070, #D94F4F); color: #fff;
}}
.btn-stop-cam:hover {{
  box-shadow: 0 0 16px rgba(232,112,112,0.3);
  transform: translateY(-2px);
}}
.btn-finish {{
  background: linear-gradient(135deg, #5A8FE8, #7B6FD6); color: #fff;
}}
.btn-finish:hover {{
  box-shadow: 0 0 16px rgba(90,143,232,0.3);
  transform: translateY(-2px);
}}

/* Rest timer overlay */
.rest-overlay {{
  display: none; position: absolute; top: 0; left: 0;
  width: 100%; height: 100%;
  background: rgba(5,8,22,0.88);
  backdrop-filter: blur(8px);
  color: #fff; z-index: 10;
  flex-direction: column; align-items: center; justify-content: center;
}}
.rest-overlay.show {{ display: flex; }}
.rest-timer {{
  font-size: 5rem; font-weight: 800; line-height: 1;
  background: linear-gradient(135deg, #5A8FE8, #3CC7A0);
  -webkit-background-clip: text; -webkit-text-fill-color: transparent;
}}
.rest-label {{
  font-size: 1.2rem; margin-top: 0.5rem; color: var(--text-muted);
}}
.rest-skip {{
  margin-top: 1rem; padding: 0.5rem 1.5rem;
  background: rgba(255,255,255,0.06); color: var(--text-secondary);
  border: 1px solid rgba(255,255,255,0.12); border-radius: 12px;
  cursor: pointer; font-size: 0.9rem; font-family: var(--font);
  transition: background 0.3s, border-color 0.3s;
}}
.rest-skip:hover {{
  background: rgba(79,140,255,0.1);
  border-color: rgba(79,140,255,0.3);
}}

/* Completion screen */
.done-screen {{
  display: none; text-align: center; padding: 2rem;
}}
.done-screen.show {{ display: block; }}
.done-screen h2 {{
  background: linear-gradient(135deg, #3CC7A0, #5A8FE8);
  -webkit-background-clip: text; -webkit-text-fill-color: transparent;
  margin-bottom: 1rem; font-size: 1.6rem;
}}
</style>
</head>
<body class="portal-patient">
{_patient_header(patient_name)}

<div class="container">
<div class="section">
  <h2>{exercise_type} &mdash; {joint.title()} Joint</h2>

  <div class="exercise-wrap" id="exerciseWrap">
    <!-- Left: Camera feed with skeleton overlay -->
    <div class="cam-panel" id="camPanel">
      <div class="cam-placeholder" id="camPlaceholder">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
          <path d="M15.75 10.5l4.72-4.72a.75.75 0 011.28.53v11.38a.75.75 0 01-1.28.53l-4.72-4.72M4.5 18.75h9a2.25 2.25 0 002.25-2.25v-9a2.25 2.25 0 00-2.25-2.25h-9A2.25 2.25 0 002.25 7.5v9a2.25 2.25 0 002.25 2.25z"/>
        </svg>
        <p>Click <b>Start Camera</b> to begin your exercise session.<br/>
        Your camera feed stays in your browser &mdash; no video is uploaded.</p>
      </div>
      <video id="videoEl" autoplay playsinline style="display:none;"></video>
      <canvas id="overlayCanvas" style="display:none;"></canvas>
      <div class="rest-overlay" id="restOverlay">
        <div class="rest-label">Rest between sets</div>
        <div class="rest-timer" id="restTimer">{rest_s}</div>
        <button class="rest-skip" onclick="skipRest()">Skip &rarr;</button>
      </div>
    </div>

    <!-- Right: Stats + tips -->
    <div class="stats-panel">
      <h3>&#128202; Live Stats</h3>
      <div class="phase-badge-live" id="phaseBadge">READY</div>
      <div class="big-angle" id="angleDisplay">--&deg;</div>
      <div class="feedback-msg fb-info" id="feedbackMsg">Start camera to begin</div>
      <div class="stat-grid">
        <div class="stat-box"><div class="sv" id="repCount">0</div><div class="sl">Reps</div></div>
        <div class="stat-box"><div class="sv" id="setCount">1 / {target_sets}</div><div class="sl">Set</div></div>
        <div class="stat-box"><div class="sv" id="bestAngle">--</div><div class="sl">Best Angle</div></div>
        <div class="stat-box"><div class="sv" id="scoreDisplay">--</div><div class="sl">Score</div></div>
      </div>

      <div class="btn-row">
        <button class="btn-start-cam" id="btnStart" onclick="startCamera()">&#9654; Start Camera</button>
        <button class="btn-start-cam" id="btnAudio" onclick="toggleAudio()" style="position:absolute;top:10px;right:10px;font-size:0.75rem;padding:0.3rem 0.7rem;background:rgba(26,188,156,0.2);border:1px solid rgba(26,188,156,0.4);z-index:5;">&#128266; Audio ON</button>
        <button class="btn-stop-cam" id="btnStop" onclick="stopCamera()" style="display:none;">&#9632; Stop</button>
        <button class="btn-finish" id="btnFinish" onclick="finishSession()" style="display:none;">&#10004; Finish Session</button>
      </div>

      <div style="margin-top:1rem;">
        <p style="font-size:0.88rem;font-weight:600;margin-bottom:0.4rem;">Tips:</p>
        <ul class="tip-list">{tips_html}</ul>
        <p style="font-size:0.8rem;color:#5A6478;margin-top:0.7rem;">
          {target_sets} sets &times; {reps_per_set} reps &bull;
          Rest {rest_s}s between sets</p>
      </div>
    </div>
  </div>

  <!-- Completion screen (shown after finish) -->
  <div class="done-screen" id="doneScreen">
    <h2>&#127881; Session Complete!</h2>
    <div class="stat-grid" style="max-width:400px;margin:0 auto;">
      <div class="stat-box"><div class="sv" id="doneReps">0</div><div class="sl">Total Reps</div></div>
      <div class="stat-box"><div class="sv" id="doneSets">0</div><div class="sl">Sets</div></div>
      <div class="stat-box"><div class="sv" id="doneBest">--</div><div class="sl">Best Angle</div></div>
      <div class="stat-box"><div class="sv" id="doneScore">--</div><div class="sl">Score</div></div>
    </div>
    <p style="margin-top:1.2rem;">
      <a href="/patient/" class="btn-teal" style="padding:0.6rem 1.5rem;font-size:1rem;">&#127968; Back to Home</a>
      <a href="/patient/history" class="btn" style="padding:0.6rem 1.5rem;font-size:1rem;margin-left:0.5rem;">&#128202; View History</a>
    </p>
  </div>

</div></div>

<footer>FlexFlow &ndash; AI-Powered Home Physiotherapy Assistant</footer>

<!-- MediaPipe Pose from CDN (WASM, runs entirely in-browser) -->
<script src="https://cdn.jsdelivr.net/npm/@mediapipe/camera_utils@0.3/camera_utils.js" crossorigin="anonymous"></script>
<script src="https://cdn.jsdelivr.net/npm/@mediapipe/drawing_utils@0.3/drawing_utils.js" crossorigin="anonymous"></script>
<script src="https://cdn.jsdelivr.net/npm/@mediapipe/pose@0.5/pose.js" crossorigin="anonymous"></script>

<script>
/* ================================================================
   CONFIGURATION (injected from prescription)
   ================================================================ */
var RX = {rx_json};

/* ================================================================
   STATE
   ================================================================ */
var EXT   = RX.ext_thresh;      // 150
var FLEX  = RX.flex_thresh;     // 90
var HYST  = RX.hysteresis;      // 5
var TARGET_SETS   = RX.target_sets;
var REPS_PER_SET  = RX.reps_per_set;
var REST_SECONDS  = RX.rest_s;

var S_EXTENDED  = 'extended';
var S_FLEXING   = 'flexing';
var S_FLEXED    = 'flexed';
var S_EXTENDING = 'extending';

var state       = S_EXTENDED;
var reps        = 0;
var totalReps   = 0;
var setNumber   = 1;
var bestAngle   = 180;
var flexReached = false;
var lastAngle   = 0;
var repStartT   = null;
var repDurations = [];
var velocities  = [];
var prevAngle   = null;
var prevTime    = null;
var running     = false;
var cameraObj   = null;
var poseModel   = null;
var liveInterval = null;
var restTimerID  = null;
var angleBuffer  = [];  // smoothing buffer
var SMOOTH_WINDOW = 5;

/* ================================================================
   AUDIO FEEDBACK (beep + voice)
   ================================================================ */
var audioEnabled = true;
var audioCtx = null;
function getAudioCtx() {{
  if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
  return audioCtx;
}}
function playBeep(freq, duration) {{
  if (!audioEnabled) return;
  try {{
    var ctx = getAudioCtx();
    var osc = ctx.createOscillator();
    var gain = ctx.createGain();
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.frequency.value = freq || 880;
    gain.gain.value = 0.3;
    osc.start();
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + (duration || 0.15));
    osc.stop(ctx.currentTime + (duration || 0.15));
  }} catch(e) {{ /* ignore audio errors */ }}
}}
function playRepBeep()   {{ playBeep(880, 0.12); }}
function playSetBeep()   {{ playBeep(660, 0.15); setTimeout(function(){{ playBeep(880, 0.2); }}, 180); }}
function playFinishBeep() {{ playBeep(523, 0.15); setTimeout(function(){{ playBeep(659, 0.15); }}, 200); setTimeout(function(){{ playBeep(880, 0.25); }}, 400); }}

function speak(text) {{
  if (!audioEnabled) return;
  if (!window.speechSynthesis) return;
  var utter = new SpeechSynthesisUtterance(text);
  utter.rate = 1.1;
  utter.pitch = 1.0;
  utter.volume = 0.9;
  window.speechSynthesis.speak(utter);
}}

function toggleAudio() {{
  audioEnabled = !audioEnabled;
  var btn = document.getElementById('btnAudio');
  btn.innerHTML = audioEnabled ? '&#128266; Audio ON' : '&#128263; Audio OFF';
  btn.style.opacity = audioEnabled ? '1' : '0.5';
}}
var SMOOTH_WINDOW = 5;  // average last N frames

/* ================================================================
   ANGLE + SCORING MATH (mirrors angle_module.py + scoring.py)
   ================================================================ */
function calcAngle(A, B, C) {{
  var BA = [A[0]-B[0], A[1]-B[1]];
  var BC = [C[0]-B[0], C[1]-B[1]];
  var dot = BA[0]*BC[0] + BA[1]*BC[1];
  var magBA = Math.sqrt(BA[0]*BA[0]+BA[1]*BA[1]);
  var magBC = Math.sqrt(BC[0]*BC[0]+BC[1]*BC[1]);
  if (magBA < 1e-6 || magBC < 1e-6) return 0;
  var cos = dot / (magBA * magBC);
  cos = Math.max(-1, Math.min(1, cos));
  return Math.acos(cos) * 180 / Math.PI;
}}

function angleZone(a) {{
  if (a <= FLEX + 5)  return 'zone-safe';
  if (a >= EXT - 10)  return 'zone-warn';
  return 'zone-stop';
}}

function getFeedback(angle, speed) {{
  if (speed > 60) return ['Slow Down', 'fb-warn'];
  if (IS_NECK) {{
    if (state === S_FLEXED || (state === S_FLEXING && angle < FLEX + 5))
      return ['Good Tilt!', 'fb-good'];
    if (state === S_EXTENDING && angle < EXT - 5)
      return ['Return to Neutral', 'fb-info'];
    if (state === S_FLEXING && angle > FLEX + 10)
      return ['Tilt More', 'fb-info'];
    return ['Keep Going', 'fb-info'];
  }}
  if (state === S_FLEXED || (state === S_FLEXING && angle < FLEX + 10))
    return ['Good Form!', 'fb-good'];
  if (state === S_EXTENDING && angle < EXT - 10)
    return ['Extend Fully', 'fb-info'];
  if (state === S_FLEXING && angle > FLEX + 20)
    return ['Bend More', 'fb-info'];
  return ['Keep Going', 'fb-info'];
}}

function computeScore() {{
  // Flexion sub-score (max 30) — adjust thresholds for neck
  var fScore = 0;
  if (IS_NECK) {{
    var drop = EXT - bestAngle;  // how many degrees from neutral
    if (drop >= 30) fScore = 30;
    else if (drop >= 20) fScore = 20;
    else if (drop >= 10) fScore = 10;
  }} else {{
    if (bestAngle <= 60) fScore = 30;
    else if (bestAngle <= 90)  fScore = 20;
    else if (bestAngle <= 120) fScore = 10;
  }}

  // Consistency sub-score (max 20)
  var cScore = 20;
  if (repDurations.length >= 2) {{
    var mean = repDurations.reduce(function(a,b){{return a+b;}},0) / repDurations.length;
    var variance = repDurations.reduce(function(a,d){{return a+(d-mean)*(d-mean);}},0) / repDurations.length;
    var std = Math.sqrt(variance);
    cScore = Math.round(Math.max(0, 1 - std / 3) * 20);
  }}

  // Smoothness sub-score (max 20)
  var sScore = 20;
  if (velocities.length >= 10) {{
    var last60 = velocities.slice(-60);
    var vMean = last60.reduce(function(a,b){{return a+b;}},0) / last60.length;
    var vVar  = last60.reduce(function(a,v){{return a+(v-vMean)*(v-vMean);}},0) / last60.length;
    sScore = Math.round(Math.max(0, 1 - vVar / 2000) * 20);
  }}

  // Stability stub (max 30) — we approximate from consistency
  var stScore = Math.min(30, Math.round(cScore * 1.5));

  return {{
    recovery_score: fScore + cScore + sScore + stScore,
    flexion_score: fScore,
    consistency_score: cScore,
    smoothness_score: sScore,
    stability_score: stScore
  }};
}}

/* ================================================================
   STATE MACHINE (mirrors exercises/knee_flexion.py exactly)
   ================================================================ */
function updateStateMachine(angle) {{
  if (angle < bestAngle) bestAngle = angle;
  var h = HYST;
  var now = performance.now() / 1000;

  // Velocity for feedback
  var speed = 0;
  if (prevAngle !== null && prevTime !== null) {{
    var dt = now - prevTime;
    if (dt > 0) {{
      speed = Math.abs(angle - prevAngle) / dt;
      velocities.push(speed);
      if (velocities.length > 120) velocities.shift();
    }}
  }}
  prevAngle = angle;
  prevTime  = now;

  if (state === S_EXTENDED) {{
    if (angle < EXT - h) {{
      state = S_FLEXING;
      repStartT = now;
      flexReached = false;
    }}
  }} else if (state === S_FLEXING) {{
    if (angle < FLEX - h) {{
      state = S_FLEXED;
      flexReached = true;
    }} else if (angle > EXT + h) {{
      state = S_EXTENDED;
      repStartT = null;
    }}
  }} else if (state === S_FLEXED) {{
    if (angle > FLEX + h) {{
      state = S_EXTENDING;
    }}
  }} else if (state === S_EXTENDING) {{
    if (angle > EXT - h) {{
      state = S_EXTENDED;
      if (flexReached) {{
        reps++;
        totalReps++;
        if (repStartT !== null) {{
          repDurations.push(now - repStartT);
        }}
        repStartT = null;
        flexReached = false;

        // Audio feedback for rep
        playRepBeep();
        if (reps % 5 === 0) speak(reps + ' reps');
        else if (reps <= 3) speak('' + reps);

        // Check set completion
        if (reps >= REPS_PER_SET && setNumber < TARGET_SETS) {{
          reps = 0;
          setNumber++;
          playSetBeep();
          speak('Set complete. Take a rest.');
          startRest();
        }}
      }}
    }} else if (angle < FLEX - h) {{
      state = S_FLEXED;
    }}
  }}

  // Update UI
  lastAngle = angle;
  var zone = 'zone-safe';
  if (angle > EXT - 5) zone = 'zone-warn';
  else if (angle > 120) zone = 'zone-stop';
  else zone = 'zone-safe';
  // For knee flexion, LOWER angle = more flex = better
  if (angle < FLEX + 10) zone = 'zone-safe';
  else if (angle > EXT - 10) zone = 'zone-warn';

  document.getElementById('angleDisplay').textContent = angle.toFixed(1) + '\u00b0';
  document.getElementById('angleDisplay').className = 'big-angle ' + zone;
  document.getElementById('repCount').textContent = reps;
  document.getElementById('setCount').textContent = setNumber + ' / ' + TARGET_SETS;
  document.getElementById('bestAngle').textContent = bestAngle.toFixed(0) + '\u00b0';
  document.getElementById('phaseBadge').textContent = state.toUpperCase();

  var fb = getFeedback(angle, speed);
  var fEl = document.getElementById('feedbackMsg');
  fEl.textContent = fb[0];
  fEl.className = 'feedback-msg ' + fb[1];

  var sc = computeScore();
  document.getElementById('scoreDisplay').textContent = sc.recovery_score;
}}

/* ================================================================
   REST TIMER
   ================================================================ */
function startRest() {{
  var overlay = document.getElementById('restOverlay');
  var timerEl = document.getElementById('restTimer');
  overlay.classList.add('show');
  var remaining = REST_SECONDS;
  timerEl.textContent = remaining;
  restTimerID = setInterval(function() {{
    remaining--;
    timerEl.textContent = remaining;
    if (remaining <= 0) {{
      clearInterval(restTimerID);
      restTimerID = null;
      overlay.classList.remove('show');
      playRepBeep();
      speak('Rest over. Begin next set.');
    }}
  }}, 1000);
}}

function skipRest() {{
  if (restTimerID) clearInterval(restTimerID);
  restTimerID = null;
  document.getElementById('restOverlay').classList.remove('show');
}}

/* ================================================================
   MEDIAPIPE POSE SETUP
   ================================================================ */
function initPose() {{
  poseModel = new Pose({{
    locateFile: function(file) {{
      return 'https://cdn.jsdelivr.net/npm/@mediapipe/pose@0.5/' + file;
    }}
  }});
  poseModel.setOptions({{
    modelComplexity: 1,
    smoothLandmarks: true,
    enableSegmentation: false,
    minDetectionConfidence: 0.5,
    minTrackingConfidence: 0.5
  }});
  poseModel.onResults(onPoseResults);
}}

/* Landmark indices (MediaPipe Pose):
   7=left_ear       8=right_ear
   11=left_shoulder 12=right_shoulder
   13=left_elbow    14=right_elbow
   15=left_wrist    16=right_wrist
   23=left_hip      24=right_hip
   25=left_knee     26=right_knee
   27=left_ankle    28=right_ankle  */
var JOINT_MAP = {{
  knee: {{
    LEFT:  {{ a: 23, b: 25, c: 27, vis: [23,25,27] }},
    RIGHT: {{ a: 24, b: 26, c: 28, vis: [24,26,28] }}
  }},
  elbow: {{
    LEFT:  {{ a: 11, b: 13, c: 15, vis: [11,13,15] }},
    RIGHT: {{ a: 12, b: 14, c: 16, vis: [12,14,16] }}
  }},
  neck: {{
    // Special — uses midpoints; handled separately in onPoseResults
    LEFT:  {{ a: 0, b: 11, c: 23, vis: [0,11,12,23,24] }},
    RIGHT: {{ a: 0, b: 12, c: 24, vis: [0,11,12,23,24] }}
  }}
}};
var IS_NECK = (RX.joint === 'neck');
var JM = JOINT_MAP[RX.joint] || JOINT_MAP['knee'];

function onPoseResults(results) {{
  var canvas = document.getElementById('overlayCanvas');
  var ctx = canvas.getContext('2d');
  canvas.width  = results.image.width;
  canvas.height = results.image.height;
  ctx.clearRect(0, 0, canvas.width, canvas.height);

  if (!results.poseLandmarks) return;

  var lm = results.poseLandmarks;

  // --- Single-person confidence filter ---
  // Reject if overall landmark visibility is too low (likely background person)
  var totalVis = 0;
  for (var vi = 0; vi < lm.length; vi++) totalVis += lm[vi].visibility;
  var avgVis = totalVis / lm.length;
  if (avgVis < 0.35) return;  // skip frame — person not prominent enough

  // Draw skeleton connections
  drawConnectors(ctx, lm, POSE_CONNECTIONS, {{color: 'rgba(26,188,156,0.5)', lineWidth: 3}});
  drawLandmarks(ctx, lm, {{color: '#1abc9c', lineWidth: 1, radius: 4}});

  // Pick side with better visibility
  var leftJ  = JM.LEFT;
  var rightJ = JM.RIGHT;
  var leftVis  = leftJ.vis.reduce(function(s,i){{ return s + lm[i].visibility; }}, 0) / leftJ.vis.length;
  var rightVis = rightJ.vis.reduce(function(s,i){{ return s + lm[i].visibility; }}, 0) / rightJ.vis.length;
  var side = rightVis >= leftVis ? rightJ : leftJ;

  var ptA, ptB, ptC;
  if (IS_NECK) {{
    // Neck: A=nose(0), B=midpoint(shoulders), C=midpoint(hips)
    var nose = lm[0];
    var lSh = lm[11], rSh = lm[12];
    var lHip = lm[23], rHip = lm[24];
    if (nose.visibility < 0.4 || lSh.visibility < 0.3 || rSh.visibility < 0.3) return;
    ptA = nose;
    ptB = {{ x: (lSh.x+rSh.x)/2, y: (lSh.y+rSh.y)/2, visibility: (lSh.visibility+rSh.visibility)/2 }};
    ptC = {{ x: (lHip.x+rHip.x)/2, y: (lHip.y+rHip.y)/2, visibility: (lHip.visibility+rHip.visibility)/2 }};
  }} else {{
    ptA = lm[side.a];
    ptB = lm[side.b];
    ptC = lm[side.c];
  }}

  // Check visibility threshold
  if (ptA.visibility < 0.4 || ptB.visibility < 0.4 || ptC.visibility < 0.4) return;

  var rawAngle = calcAngle(
    [ptA.x, ptA.y],
    [ptB.x, ptB.y],
    [ptC.x, ptC.y]
  );

  // Smooth angle over last N frames to reduce jitter
  angleBuffer.push(rawAngle);
  if (angleBuffer.length > SMOOTH_WINDOW) angleBuffer.shift();
  var angle = angleBuffer.reduce(function(a,b){{return a+b;}},0) / angleBuffer.length;

  updateStateMachine(angle);

  // Draw angle arc at the vertex joint
  var bx = ptB.x * canvas.width, by = ptB.y * canvas.height;
  var zone = 'zone-safe';
  if (angle < FLEX + 10) zone = 'zone-safe';
  else if (angle > EXT - 10) zone = 'zone-warn';
  var arcColor = zone === 'zone-safe' ? '#27ae60' : zone === 'zone-warn' ? '#e67e22' : '#e74c3c';
  ctx.beginPath();
  ctx.arc(bx, by, 30, 0, 2 * Math.PI * (1 - angle / 180));
  ctx.strokeStyle = arcColor;
  ctx.lineWidth = 4;
  ctx.stroke();

  // Angle text
  ctx.font = 'bold 18px sans-serif';
  ctx.fillStyle = arcColor;
  ctx.fillText(angle.toFixed(0) + '\u00b0', bx + 35, by - 10);

  // Rep counter overlay
  ctx.font = 'bold 28px sans-serif';
  ctx.fillStyle = '#fff';
  ctx.strokeStyle = '#000';
  ctx.lineWidth = 3;
  ctx.strokeText('Reps: ' + reps + '  Set: ' + setNumber + '/' + TARGET_SETS, 20, 40);
  ctx.fillText('Reps: ' + reps + '  Set: ' + setNumber + '/' + TARGET_SETS, 20, 40);
}}

/* ================================================================
   CAMERA START / STOP
   ================================================================ */
function startCamera() {{
  try {{
    if (!poseModel) initPose();
  }} catch(e) {{
    alert('Failed to initialize pose model: ' + e.message);
    return;
  }}

  var video = document.getElementById('videoEl');
  var canvas = document.getElementById('overlayCanvas');
  var placeholder = document.getElementById('camPlaceholder');

  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {{
    alert('Camera API not available. Make sure you are using HTTPS or localhost.');
    return;
  }}

  navigator.mediaDevices.getUserMedia({{ video: {{ facingMode: 'user', width: 1280, height: 720 }} }})
    .then(function(stream) {{
      video.srcObject = stream;
      video.style.display = 'block';
      canvas.style.display = 'block';
      placeholder.style.display = 'none';
      running = true;

      document.getElementById('btnStart').style.display = 'none';
      document.getElementById('btnStop').style.display = '';
      document.getElementById('btnFinish').style.display = '';

      document.getElementById('feedbackMsg').textContent = 'Position yourself in frame';
      document.getElementById('feedbackMsg').className = 'feedback-msg fb-info';

      // Process frames
      function processFrame() {{
        if (!running) return;
        poseModel.send({{ image: video }}).then(function() {{
          requestAnimationFrame(processFrame);
        }}).catch(function(e) {{
          console.error('Pose send error:', e);
          requestAnimationFrame(processFrame);
        }});
      }}
      video.onloadeddata = function() {{
        requestAnimationFrame(processFrame);
      }};

      // Send live state to server every 1s (so doctor can see)
      liveInterval = setInterval(sendLiveState, 1000);
    }})
    .catch(function(err) {{
      alert('Camera access denied or unavailable: ' + err.message);
    }});
}}

function stopCamera() {{
  running = false;
  if (liveInterval) {{ clearInterval(liveInterval); liveInterval = null; }}
  var video = document.getElementById('videoEl');
  if (video.srcObject) {{
    video.srcObject.getTracks().forEach(function(t) {{ t.stop(); }});
    video.srcObject = null;
  }}
  video.style.display = 'none';
  document.getElementById('overlayCanvas').style.display = 'none';
  document.getElementById('camPlaceholder').style.display = '';
  document.getElementById('btnStart').style.display = '';
  document.getElementById('btnStop').style.display = 'none';

  // Clear live state on server
  fetch('/patient/api/clear-live', {{ method: 'POST' }});
}}

/* ================================================================
   SERVER COMMUNICATION
   ================================================================ */
function sendLiveState() {{
  if (!running) return;
  fetch('/patient/api/update-live', {{
    method: 'POST',
    headers: {{ 'Content-Type': 'application/json' }},
    body: JSON.stringify({{
      joint: RX.joint,
      side: 'AUTO',
      phase: state,
      angle: lastAngle,
      reps: reps,
      best_angle: bestAngle,
      set_number: setNumber,
      flex_threshold: FLEX,
      extend_threshold: EXT
    }})
  }}).catch(function() {{}});
}}

function finishSession() {{
  running = false;
  stopCamera();
  playFinishBeep();
  speak('Great job! Session complete. ' + totalReps + ' reps total.');

  var scores = computeScore();
  var metrics = {{
    total_reps: totalReps,
    best_angle: bestAngle,
    recovery_score: scores.recovery_score,
    flexion_score: scores.flexion_score,
    consistency_score: scores.consistency_score,
    smoothness_score: scores.smoothness_score,
    stability_score: scores.stability_score,
    sets_completed: setNumber,
    target_sets: TARGET_SETS,
    reps_per_set: REPS_PER_SET,
    risk_flag: bestAngle < 40 ? 1 : 0,
    exercise_type: RX.exercise_type,
    joint: RX.joint
  }};

  // Show completion screen
  document.getElementById('exerciseWrap').style.display = 'none';
  var done = document.getElementById('doneScreen');
  done.classList.add('show');
  document.getElementById('doneReps').textContent = totalReps;
  document.getElementById('doneSets').textContent = setNumber;
  document.getElementById('doneBest').textContent = bestAngle.toFixed(0) + '\u00b0';
  document.getElementById('doneScore').textContent = scores.recovery_score;

  // Save to server
  var saveStatus = document.createElement('p');
  saveStatus.style.color = '#FBBF24';
  saveStatus.textContent = 'Saving session...';
  done.appendChild(saveStatus);

  fetch('/patient/api/save-session', {{
    method: 'POST',
    headers: {{ 'Content-Type': 'application/json' }},
    credentials: 'same-origin',
    body: JSON.stringify(metrics)
  }}).then(function(r) {{
    if (!r.ok) throw new Error('HTTP ' + r.status);
    return r.json();
  }})
    .then(function(d) {{
      if (d.error) {{
        saveStatus.style.color = '#F87171';
        saveStatus.textContent = 'Save error: ' + d.error;
      }} else {{
        saveStatus.style.color = '#34D399';
        saveStatus.textContent = '\u2713 Session saved successfully (ID: ' + d.session_id + ')';
      }}
    }}).catch(function(e) {{
      saveStatus.style.color = '#F87171';
      saveStatus.textContent = 'Save failed: ' + e.message;
    }});
}}

/* Initialise pose model on page load for faster start */
initPose();
</script>
</body>
</html>"""

    return page


@app.route("/patient/history")
@patient_login_required
def patient_history():
    patient_id   = flask_session["patient_id"]
    patient_name = flask_session.get("patient_name", "Patient")
    sessions = database.load_sessions(patient_id=patient_id, limit=50)

    def _hist_row(s):
        sid = s.get("id")
        risk_cell = (
            '<span class="zone-label zone-stop">&#9888; Risk</span>'
            if s.get("risk_flag") else ""
        )
        return (
            f"<tr><td>{sid}</td><td>{s.get('started_at', '—')}</td>"
            f"<td>{s.get('joint', '—')}</td>"
            f"<td>{s.get('total_reps', 0)}</td>"
            f"<td>{risk_cell}</td></tr>"
        )

    rows = "".join(_hist_row(s) for s in sessions) or (
        '<tr><td colspan="5" style="color:#5A6478;text-align:center;">No sessions yet.</td></tr>'
    )

    body = (
        "<div class='container'><div class='section'>"
        "<h2>&#128202; My Session History</h2>"
        "<div class='section-table'>"
        "<table><thead><tr><th>ID</th><th>Date</th><th>Joint</th><th>Reps</th><th>Risk</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></div></div></div>"
    )

    return (
        "<!DOCTYPE html><html lang='en'><head>"
        '<meta charset="UTF-8"/>'
        "<title>History &ndash; FlexFlow</title>"
        f"<style>{_CSS}</style>"
        "</head><body class='portal-patient'>"
        + _patient_header(patient_name)
        + body
        + "<footer>FlexFlow &ndash; AI-Powered Home Physiotherapy Assistant</footer>"
        + "</body></html>"
    )


@app.route("/patient/api/update-live", methods=["POST"])
@patient_login_required
def patient_api_update_live():
    """Receive live state from the browser tracker and write to DB for doctor view."""
    data = request.get_json(silent=True) or {}
    database.update_live_state(data)
    return jsonify({"ok": True})


@app.route("/patient/api/clear-live", methods=["POST"])
def patient_api_clear_live():
    """Clear live state when patient stops camera."""
    database.clear_live_state()
    return jsonify({"ok": True})


@app.route("/patient/api/save-session", methods=["POST"])
@patient_login_required
def patient_api_save_session():
    """Save completed exercise session from the browser tracker."""
    data = request.get_json(silent=True) or {}
    patient_id = flask_session.get("patient_id")
    exercise_type = data.pop("exercise_type", "knee_flexion")
    data.pop("joint", None)  # not a session column
    try:
        sid = database.save_session(data, patient_id=patient_id,
                                    exercise_type=exercise_type)
        database.clear_live_state()
        return jsonify({"ok": True, "session_id": sid})
    except Exception as exc:  # noqa: BLE001
        return jsonify({"error": str(exc)}), 500


@app.route("/patient/api/live")
def patient_api_live():
    """Live tracker state — no doctor auth required (intentional, patients need this)."""
    state = database.get_live_state()
    if state is None:
        return jsonify({"active": False})
    state["active"] = True
    return jsonify(state)


# ---------------------------------------------------------------------------
# Standalone dev run
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import os as _os
    database.init_db()
    ssl_ctx = None
    cert = _os.path.join(_os.path.dirname(__file__), "cert.pem")
    key  = _os.path.join(_os.path.dirname(__file__), "key.pem")
    if _os.path.exists(cert) and _os.path.exists(key):
        ssl_ctx = (cert, key)
    app.run(host="0.0.0.0", port=config.FLASK_PORT, debug=False, ssl_context=ssl_ctx)
