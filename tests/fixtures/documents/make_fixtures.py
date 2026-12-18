# SPDX-License-Identifier: GPL-3.0-or-later
"""Make the document fixtures of tests/test_documents.py with real libraries (python-docx,
python-pptx, openpyxl) and LibreOffice (PDF). Run with PYTHONPATH=/tmp/ooxml."""
import subprocess
import sys
from pathlib import Path

import docx
import openpyxl
from pptx import Presentation
from pptx.util import Inches

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)

# ---- docx: paragraphs, a heading, a table, a line break, a tab, accents, an empty paragraph
d = docx.Document()
d.add_heading("Les Misérables", level=1)
d.add_paragraph("Victor Hugo wrote this novel in exile. It was published in 1862.")
d.add_paragraph("")
p = d.add_paragraph("First line")
p.add_run().add_break()
p.add_run("second line\tafter a tab.")
t = d.add_table(rows=2, cols=2)
t.cell(0, 0).text = "Cell A1"
t.cell(0, 1).text = "Cell B1"
t.cell(1, 0).text = "Cell A2"
t.cell(1, 1).text = "Cell B2"
d.add_paragraph("Après le tableau, une phrase en français : « déjà vu ».")
d.add_paragraph("This long paragraph wraps over several lines of the page, so that the text layer of the "
                "PDF has one line per printed line, and the reader must join them again into one paragraph "
                "with a space between the lines, as it was written in the document before it was printed.")
d.add_page_break()
d.add_paragraph("A paragraph on the second page.")
sec = d.sections[0]
sec.header.paragraphs[0].text = "HEADER TEXT"
sec.footer.paragraphs[0].text = "FOOTER TEXT"
d.save(out / "novel.docx")

# ---- pptx: two slides, title + body with two paragraphs; notes left out
pr = Presentation()
s1 = pr.slides.add_slide(pr.slide_layouts[1])
s1.shapes.title.text = "Corpus linguistics"
body = s1.placeholders[1].text_frame
body.text = "Frequency and dispersion"
body.add_paragraph().text = "Collocations and keywords"
s1.notes_slide.notes_text_frame.text = "SPEAKER NOTES"
s2 = pr.slides.add_slide(pr.slide_layouts[5])
s2.shapes.title.text = "Second slide"
tb = s2.shapes.add_textbox(Inches(1), Inches(2), Inches(5), Inches(1))
tb.text_frame.text = "A text box on slide two."
pr.save(out / "talk.pptx")

# ---- xlsx: two sheets; text cells, numbers, a date, a formula; sheet order
wb = openpyxl.Workbook()
ws = wb.active
ws.title = "Responses"
ws.append(["id", "answer", "score"])
ws.append([1, "I liked the course very much.", 4.5])
ws.append([2, "Too long, but useful.", 3])
ws["D2"] = "=B2"        # a formula (no cached value written by openpyxl)
ws2 = wb.create_sheet("Notes")
ws2["A1"] = "Second sheet text."
import datetime
ws2["A2"] = datetime.date(2024, 5, 1)
wb.save(out / "survey.xlsx")

# ---- pdf: from the docx with LibreOffice
subprocess.run(["soffice", "--headless", "--convert-to", "pdf", "--outdir", str(out), str(out / "novel.docx")],
               check=True, capture_output=True, timeout=180)
print(sorted(p.name for p in out.iterdir()))
