"""Creates PDF and DOCX copies of the two demo reports (to demonstrate upload/extraction of those formats)."""
from pathlib import Path

import pymupdf
from docx import Document

D = Path(__file__).resolve().parent.parent / "data" / "sample_8d_reports"
for name in ("QM-2026-001_ABC_8D", "QM-2026-004_SIGMA_8D"):
    text = (D / f"{name}.txt").read_text(encoding="utf-8")
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_textbox(pymupdf.Rect(50, 50, 545, 800), text, fontsize=9)
    pdf.save(D / f"{name}.pdf")
    doc = Document()
    for line in text.splitlines():
        doc.add_paragraph(line)
    doc.save(D / f"{name}.docx")
    print("wrote", name)
