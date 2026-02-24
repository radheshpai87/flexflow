"""
report_generator.py
-------------------
Generates a PDF session report using ReportLab.
"""

import logging
import os
import tempfile
from datetime import datetime

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
)

import config

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _risk_recommendation(sessions: list[dict]) -> str:
    """Generate a plain-text recommendation based on the latest session."""
    if not sessions:
        return "No session data available yet."

    latest = sessions[-1]
    notes = []

    score = latest.get("recovery_score", 0)
    if score >= 70:
        notes.append("Excellent progress! Continue current exercise intensity.")
    elif score >= 40:
        notes.append("Good progress. Focus on completing full range-of-motion reps.")
    else:
        notes.append("Early stage recovery. Prioritise slow, controlled movements.")

    if latest.get("risk_flag", False):
        notes.append(
                    "RISK: Stability issue detected. Consider reducing session duration "
        )

    best_angle = latest.get("best_angle", 180)
    if best_angle > 120:
        notes.append("Aim to increase knee flexion beyond 120° for functional recovery.")
    elif best_angle > 90:
        notes.append("Good flexion range. Work towards reaching 90° consistently.")
    else:
        notes.append("Excellent flexion depth achieved – maintain this range.")

    return "  ".join(notes)


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def generate_pdf(
    sessions: list[dict],
    output_path: str | None = None,
    patient_id: int | None = None,
) -> str:
    """
    Generate a PDF report for all sessions.

    Args:
        sessions:    list of session dicts from database.load_sessions()
        output_path: path to write PDF; defaults to a temp file in config.REPORT_DIR
        patient_id:  optional patient ID to include in the report header

    Returns:
        Absolute path to the generated PDF.

    Raises:
        RuntimeError: if ReportLab fails to build the document.
    """
    if output_path is None:
        os.makedirs(config.REPORT_DIR, exist_ok=True)
        fd, output_path = tempfile.mkstemp(
            suffix=".pdf", prefix="rehabai_report_", dir=config.REPORT_DIR
        )
        os.close(fd)

    logger.debug("Generating PDF report -> %s", output_path)

    doc = SimpleDocTemplate(
        output_path,
        pagesize=A4,
        rightMargin=2 * cm,
        leftMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
    )

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "Title",
        parent=styles["Title"],
        textColor=colors.HexColor("#1a5276"),
        fontSize=22,
        spaceAfter=6,
    )

    heading_style = ParagraphStyle(
        "Heading2",
        parent=styles["Heading2"],
        textColor=colors.HexColor("#1f618d"),
        fontSize=14,
        spaceBefore=12,
        spaceAfter=4,
    )

    normal = styles["Normal"]
    risk_style = ParagraphStyle(
        "Risk",
        parent=normal,
        textColor=colors.red,
        fontName="Helvetica-Bold",
    )

    story = []

    # ----- Title -----
    patient_label = f" | Patient ID: {patient_id}" if patient_id is not None else ""
    story.append(Paragraph("RehabAI - Physiotherapy Session Report", title_style))
    story.append(Paragraph(
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}{patient_label}",
        normal,
    ))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#1a5276")))
    story.append(Spacer(1, 0.4 * cm))

    if not sessions:
        story.append(Paragraph("No sessions recorded yet.", normal))
        doc.build(story)
        return output_path

    # ----- Latest Session Metrics -----
    latest = sessions[-1]
    story.append(Paragraph("Latest Session Metrics", heading_style))

    table_data = [
        ["Metric", "Value"],
        ["Date", latest.get("date", "—")],
        ["Total Reps", str(latest.get("total_reps", 0))],
        ["Best Knee Flexion", f"{latest.get('best_angle', 0):.1f}°"],
        ["Stability Score", f"{latest.get('stability_score', 0):.1f} / 100"],
        ["Recovery Score", f"{latest.get('recovery_score', 0)} / 100"],
        ["Risk Flag", "YES - RISK" if latest.get("risk_flag") else "No"],
    ]

    tbl = Table(table_data, colWidths=[8 * cm, 8 * cm])
    tbl.setStyle(TableStyle([
        ("BACKGROUND",   (0, 0), (-1, 0), colors.HexColor("#1f618d")),
        ("TEXTCOLOR",    (0, 0), (-1, 0), colors.white),
        ("FONTNAME",     (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE",     (0, 0), (-1, -1), 11),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#eaf4fb"), colors.white]),
        ("GRID",         (0, 0), (-1, -1), 0.5, colors.HexColor("#aed6f1")),
        ("ALIGN",        (1, 1), (1, -1), "CENTER"),
        ("TOPPADDING",   (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING",(0, 0), (-1, -1), 5),
    ]))
    story.append(tbl)
    story.append(Spacer(1, 0.4 * cm))

    # ----- Risk assessment -----
    if latest.get("risk_flag", False):
        story.append(Paragraph("RISK: Stability Issue Detected", risk_style))
        story.append(Spacer(1, 0.2 * cm))

    # ----- Session history table -----
    if len(sessions) > 1:
        story.append(Paragraph("Session History", heading_style))
        hist_data = [["Date", "Reps", "Best Angle", "Stability", "Recovery", "Risk"]]
        for s in sessions[-10:]:   # last 10
            hist_data.append([
                s.get("date", "—"),
                str(s.get("total_reps", 0)),
                f"{s.get('best_angle', 0):.1f}°",
                f"{s.get('stability_score', 0):.0f}",
                f"{s.get('recovery_score', 0)}",
                "RISK" if s.get("risk_flag") else "OK",
            ])
        col_w = [4.5 * cm, 2 * cm, 2.8 * cm, 2.5 * cm, 2.8 * cm, 1.4 * cm]
        htbl = Table(hist_data, colWidths=col_w)
        htbl.setStyle(TableStyle([
            ("BACKGROUND",   (0, 0), (-1, 0), colors.HexColor("#1f618d")),
            ("TEXTCOLOR",    (0, 0), (-1, 0), colors.white),
            ("FONTNAME",     (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE",     (0, 0), (-1, -1), 9),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#eaf4fb"), colors.white]),
            ("GRID",         (0, 0), (-1, -1), 0.4, colors.HexColor("#aed6f1")),
            ("ALIGN",        (1, 0), (-1, -1), "CENTER"),
            ("TOPPADDING",   (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING",(0, 0), (-1, -1), 4),
        ]))
        story.append(htbl)
        story.append(Spacer(1, 0.4 * cm))

    # ----- Recommendations -----
    story.append(Paragraph("Recommendations", heading_style))
    rec_text = _risk_recommendation(sessions)
    story.append(Paragraph(rec_text, normal))
    story.append(Spacer(1, 0.4 * cm))

    # ----- Footer -----
    story.append(HRFlowable(width="100%", thickness=0.5, color=colors.grey))
    story.append(Paragraph(
        "RehabAI – AI-Powered Home Physiotherapy Assistant  |  Report auto-generated",
        ParagraphStyle("footer", parent=normal, fontSize=8, textColor=colors.grey),
    ))

    try:
        doc.build(story)
    except Exception as exc:
        logger.error("PDF generation failed: %s", exc)
        raise RuntimeError(f"Failed to generate PDF: {exc}") from exc

    logger.info("PDF report saved to %s", output_path)
    return output_path
