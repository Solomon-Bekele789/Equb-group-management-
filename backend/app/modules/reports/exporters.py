"""PDF (ReportLab) and XLSX (openpyxl) renderers for B16 reports."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from app.modules.reports.schemas import ReportPayloadResponse

_ETHIOPIC_FONT_NAME = "NotoSansEthiopic"
_FONT_SEARCH_PATHS = [
    Path(__file__).resolve().parents[4]
    / "frontend"
    / "public"
    / "fonts"
    / "NotoSansEthiopic-Regular.ttf",
    Path(__file__).resolve().parents[4]
    / "mobile"
    / "assets"
    / "fonts"
    / "NotoSansEthiopic-Regular.ttf",
]


def _resolve_font_name() -> str:
    if _ETHIOPIC_FONT_NAME in pdfmetrics.getRegisteredFontNames():
        return _ETHIOPIC_FONT_NAME
    for candidate in _FONT_SEARCH_PATHS:
        if candidate.exists():
            try:
                pdfmetrics.registerFont(TTFont(_ETHIOPIC_FONT_NAME, str(candidate)))
                return _ETHIOPIC_FONT_NAME
            except OSError:
                continue
    return "Helvetica"


def render_report_pdf(report: ReportPayloadResponse) -> bytes:
    """Render any tabular report payload into a clean landscape A4 PDF."""
    buf = BytesIO()
    page_size = landscape(A4)
    pdf = canvas.Canvas(buf, pagesize=page_size)
    width, height = page_size
    font_name = _resolve_font_name()
    bold_font = "Helvetica-Bold" if font_name == "Helvetica" else font_name

    pdf.setTitle(f"{report.group_name} - {report.report_type}")

    def _draw_header(y_pos: float) -> float:
        pdf.setFont(bold_font, 14)
        pdf.setFillColor(colors.HexColor("#0F6B4F"))
        pdf.drawString(16 * mm, y_pos, f"{report.group_name} — {report.report_type.upper()}")
        y_pos -= 6 * mm
        pdf.setFont(font_name, 9)
        pdf.setFillColor(colors.HexColor("#5A6670"))
        pdf.drawString(
            16 * mm,
            y_pos,
            f"Generated: {report.generated_at.strftime('%Y-%m-%d %H:%M UTC')} | "
            f"Currency: {report.currency} | Rows: {len(report.rows)}",
        )
        y_pos -= 6 * mm
        col_count = max(1, len(report.columns))
        col_w = (width - 32 * mm) / col_count
        pdf.setFont(bold_font, 8.5)
        pdf.setFillColor(colors.HexColor("#1B1F23"))
        for idx, col in enumerate(report.columns):
            pdf.drawString(16 * mm + idx * col_w, y_pos, str(col)[:24])
        y_pos -= 3 * mm
        pdf.setStrokeColor(colors.HexColor("#D5DBE0"))
        pdf.line(16 * mm, y_pos, width - 16 * mm, y_pos)
        return y_pos - 5 * mm

    y = _draw_header(height - 16 * mm)
    col_count = max(1, len(report.columns))
    col_w = (width - 32 * mm) / col_count
    pdf.setFont(font_name, 8)

    for row in report.rows:
        if y < 18 * mm:
            pdf.showPage()
            y = _draw_header(height - 16 * mm)
            pdf.setFont(font_name, 8)
        for idx, col in enumerate(report.columns):
            val = row.get(col, "")
            pdf.drawString(16 * mm + idx * col_w, y, str(val if val is not None else "")[:28])
        y -= 5 * mm

    if report.summary:
        y -= 4 * mm
        if y < 18 * mm:
            pdf.showPage()
            y = height - 20 * mm
        pdf.setFont(bold_font, 9)
        summary_text = " | ".join(f"{k}: {v}" for k, v in report.summary.items())
        pdf.drawString(16 * mm, y, summary_text[:140])

    pdf.showPage()
    pdf.save()
    return buf.getvalue()


def render_report_xlsx(report: ReportPayloadResponse) -> bytes:
    """Render any tabular report payload into an Excel XLSX workbook."""
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = report.report_type[:31]

    ws.append([report.group_name, report.report_type.upper(), report.currency])
    ws.append([])
    ws.append(list(report.columns))
    for row in report.rows:
        ws.append([_cell_val(row.get(col)) for col in report.columns])

    if report.summary:
        ws.append([])
        ws.append(["Summary"])
        for k, v in report.summary.items():
            ws.append([str(k), _cell_val(v)])

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _cell_val(val: Any) -> str | int | float:
    if val is None:
        return ""
    if isinstance(val, (int, float)):
        return val
    return str(val)
