import re
from io import BytesIO

import pandas as pd
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
from reportlab.lib.units import cm
from reportlab.pdfbase.pdfmetrics import stringWidth

from .branding import BRAND_GOLD_HEX, BRAND_BLACK_HEX, BRAND_BLACK_2_HEX, BRAND_WHITE_HEX, BRAND_SOFT_HEX
from .transforms import shrink_dedup_fields_for_pdf

BRAND_GOLD = colors.HexColor(BRAND_GOLD_HEX)
BRAND_BLACK = colors.HexColor(BRAND_BLACK_HEX)
BRAND_BLACK_2 = colors.HexColor(BRAND_BLACK_2_HEX)
BRAND_WHITE = colors.HexColor(BRAND_WHITE_HEX)
BRAND_SOFT = colors.HexColor(BRAND_SOFT_HEX)

def _safe_para(text: str, style):
    text = "" if text is None else str(text)
    text = text.replace("\n", "<br/>")
    return Paragraph(text, style)

def _draw_cover(canvas, doc, brand_title: str, report_title: str, mode_label: str, meta_lines: list[str]):
    canvas.saveState()
    w, h = doc.pagesize

    # fundo preto
    canvas.setFillColor(BRAND_BLACK)
    canvas.rect(0, 0, w, h, stroke=0, fill=1)

    # faixa dourada topo
    canvas.setFillColor(BRAND_GOLD)
    canvas.rect(0, h - 2.2*cm, w, 2.2*cm, stroke=0, fill=1)

    # cartão meta
    card_x = 1.6*cm
    card_w = w - 3.2*cm
    card_h = 6.2*cm
    card_y = 2.2*cm
    canvas.setFillColor(BRAND_BLACK_2)
    canvas.roundRect(card_x, card_y, card_w, card_h, 14, stroke=0, fill=1)

    # brand title (preto sobre dourado)
    canvas.setFillColor(BRAND_BLACK)
    canvas.setFont("Helvetica-Bold", 12)
    canvas.drawString(1.6*cm, h - 1.35*cm, brand_title)

    # título
    canvas.setFillColor(BRAND_WHITE)
    canvas.setFont("Helvetica-Bold", 26)
    canvas.drawString(1.6*cm, h - 3.4*cm, report_title)

    # modo
    canvas.setFillColor(BRAND_GOLD)
    canvas.setFont("Helvetica-Bold", 12)
    canvas.drawString(1.6*cm, h - 4.2*cm, f"Modo: {mode_label}")

    # meta
    canvas.setFillColor(BRAND_WHITE)
    canvas.setFont("Helvetica", 10)
    y = card_y + card_h - 1.1*cm
    for line in meta_lines[:10]:
        plain = re.sub(r"<.*?>", "", line)
        canvas.drawString(card_x + 1.0*cm, y, plain[:140])
        y -= 0.62*cm
        if y < card_y + 0.8*cm:
            break

    canvas.setFillColor(BRAND_SOFT)
    canvas.setFont("Helvetica", 9)
    canvas.drawString(1.6*cm, 1.2*cm, "Relatório gerado automaticamente • Uso interno/confidencial")
    canvas.restoreState()

def _header_footer(canvas, doc, brand_title: str):
    canvas.saveState()
    w, h = doc.pagesize

    canvas.setFillColor(BRAND_BLACK_2)
    canvas.rect(0, h - 0.9*cm, w, 0.9*cm, stroke=0, fill=1)
    canvas.setStrokeColor(BRAND_GOLD)
    canvas.setLineWidth(2)
    canvas.line(0, h - 0.9*cm, w, h - 0.9*cm)

    canvas.setFillColor(BRAND_WHITE)
    canvas.setFont("Helvetica-Bold", 10)
    canvas.drawString(1.2*cm, h - 0.6*cm, brand_title)

    page = canvas.getPageNumber()
    canvas.setFillColor(BRAND_WHITE)
    canvas.setFont("Helvetica", 9)
    footer_left = "Gerado automaticamente"
    footer_right = f"Página {page - 1}"

    canvas.drawString(1.2*cm, 0.75*cm, footer_left)
    tw = stringWidth(footer_right, "Helvetica", 9)
    canvas.drawString(w - 1.2*cm - tw, 0.75*cm, footer_right)
    canvas.restoreState()

def build_session_pdf_bytes_premium(
    brand_title: str,
    report_title: str,
    meta_lines: list[str],
    df_out: pd.DataFrame,
    mode_label: str,
) -> bytes:
    buf = BytesIO()
    pagesize = landscape(A4)

    doc = SimpleDocTemplate(
        buf,
        pagesize=pagesize,
        leftMargin=1.2*cm,
        rightMargin=1.2*cm,
        topMargin=1.4*cm,
        bottomMargin=1.2*cm,
        title=report_title,
    )

    styles = getSampleStyleSheet()
    body = ParagraphStyle(
        "BodyBrand",
        parent=styles["BodyText"],
        textColor=BRAND_WHITE,
        fontName="Helvetica",
        fontSize=8,
        leading=10,
    )

    story = []
    story.append(Spacer(1, 1))
    story.append(PageBreak())

    if df_out is None or df_out.empty:
        story.append(Paragraph("Nenhum registro para exportar (filtros retornaram vazio).", body))
    else:
        is_dedup = ("protocolos" in df_out.columns and "qtd_protocolos" in df_out.columns)
        df_render = shrink_dedup_fields_for_pdf(df_out) if is_dedup else df_out

        headers = list(df_render.columns)

        if is_dedup and len(headers) == 5:
            col_widths = [7.5*cm, 2.4*cm, 10.3*cm, 6.0*cm, 6.0*cm]
            rows_per_page = 14
        elif len(headers) == 4 and ("protocolo" in headers):
            col_widths = [6.0*cm, 3.0*cm, 9.0*cm, 8.0*cm]
            rows_per_page = 22
        else:
            col_widths = None
            rows_per_page = 18

        def table_data(df_slice: pd.DataFrame):
            data = [[Paragraph(f"<b>{h}</b>", body) for h in headers]]
            for _, row in df_slice.iterrows():
                data.append([_safe_para(row[h], body) for h in headers])
            return data

        total_rows = len(df_render)
        start = 0
        while start < total_rows:
            end = min(start + rows_per_page, total_rows)
            df_slice = df_render.iloc[start:end]

            tbl = Table(table_data(df_slice), colWidths=col_widths, repeatRows=1)
            tbl.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), BRAND_GOLD),
                ("TEXTCOLOR", (0, 0), (-1, 0), BRAND_BLACK),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),

                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#3A3A3A")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ("BACKGROUND", (0, 1), (-1, -1), BRAND_BLACK),
            ]))

            for r in range(1, len(df_slice) + 1):
                if r % 2 == 0:
                    tbl.setStyle(TableStyle([("BACKGROUND", (0, r), (-1, r), BRAND_BLACK_2)]))

            story.append(tbl)

            start = end
            if start < total_rows:
                story.append(PageBreak())

    def on_first_page(canvas, d):
        _draw_cover(canvas, d, brand_title, report_title, mode_label, meta_lines)

    def on_later_pages(canvas, d):
        _header_footer(canvas, d, brand_title)

    doc.build(story, onFirstPage=on_first_page, onLaterPages=on_later_pages)
    return buf.getvalue()
