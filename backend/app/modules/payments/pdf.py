"""ReportLab PDF receipt renderer for B07."""

from __future__ import annotations

from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from app.core.money import format_money
from app.modules.payments.schemas import ReceiptResponse


def render_receipt_pdf(receipt: ReceiptResponse) -> bytes:
    """Render an official Equb payment receipt PDF in memory."""
    buf = BytesIO()
    pdf = canvas.Canvas(buf, pagesize=A4)
    width, height = A4

    pdf.setTitle(f"Receipt {receipt.receipt_no}")
    y = height - 28 * mm

    pdf.setFont("Helvetica-Bold", 18)
    pdf.setFillColor(colors.HexColor("#111827"))
    pdf.drawString(22 * mm, y, receipt.group_name)
    y -= 8 * mm

    pdf.setFont("Helvetica-Bold", 12)
    pdf.setFillColor(colors.HexColor("#047857"))
    pdf.drawString(22 * mm, y, f"OFFICIAL PAYMENT RECEIPT  #{receipt.receipt_no}")
    y -= 6 * mm

    pdf.setStrokeColor(colors.HexColor("#D1D5DB"))
    pdf.setLineWidth(1)
    pdf.line(22 * mm, y, width - 22 * mm, y)
    y -= 10 * mm

    rows = [
        ("Receipt No", receipt.receipt_no),
        ("Issued At (UTC)", receipt.issued_at.strftime("%Y-%m-%d %H:%M:%S UTC")),
        ("Member", f"#{receipt.member_no} — {receipt.member_name}"),
        ("Round", f"Round {receipt.round_no}"),
        ("Paid On", receipt.paid_on.isoformat()),
        ("Method", receipt.method.replace("_", " ").title()),
        ("Reference", receipt.reference or "N/A"),
        ("Principal Applied", f"{format_money(receipt.principal_amount)} {receipt.currency}"),
        ("Penalty Applied", f"{format_money(receipt.penalty_amount)} {receipt.currency}"),
        ("Total Amount", f"{format_money(receipt.amount)} {receipt.currency}"),
    ]

    pdf.setFillColor(colors.HexColor("#111827"))
    for label, value in rows:
        is_total = label == "Total Amount"
        pdf.setFont("Helvetica-Bold" if is_total else "Helvetica", 11 if is_total else 10)
        pdf.drawString(24 * mm, y, f"{label}:")
        pdf.setFont("Helvetica-Bold" if is_total else "Helvetica", 11 if is_total else 10)
        pdf.drawRightString(width - 24 * mm, y, value)
        y -= 8 * mm

    y -= 4 * mm
    pdf.setStrokeColor(colors.HexColor("#D1D5DB"))
    pdf.line(22 * mm, y, width - 22 * mm, y)
    y -= 8 * mm

    pdf.setFont("Helvetica-Oblique", 8.5)
    pdf.setFillColor(colors.HexColor("#6B7280"))
    pdf.drawString(
        22 * mm,
        y,
        f"Payment ID: {receipt.payment_id} | Issued By User: {receipt.issued_by}",
    )

    pdf.showPage()
    pdf.save()
    return buf.getvalue()
