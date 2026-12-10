"""Print the one-page field sheet for the study with runners: setup, how to time a run, and a row for every run in the
order of runs-to-fill.csv. Needs reportlab.

    python3 evaluation/study/field_sheet.py      # writes field-sheet.pdf next to this file
"""
import csv
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

HERE = Path(__file__).resolve().parent
INK, TEAL, PALE, RULE = colors.HexColor("#14213D"), colors.HexColor("#0E7C7B"), colors.HexColor("#EEF3F1"), colors.HexColor("#B9C8BE")
st = lambda size, lead, bold=False, colour=INK: ParagraphStyle("s", fontName="Helvetica-Bold" if bold else "Helvetica",
                                                               fontSize=size, leading=lead, textColor=colour)
TITLE, HEAD, BODY, CELL, CELLB = st(16, 20, True), st(9.5, 12, True, TEAL), st(8.8, 11.6), st(9, 11), st(9, 11, True)

rows = list(csv.DictReader((HERE / "runs-to-fill.csv").read_text().splitlines()))
story = [Paragraph("Run timer study · field sheet", TITLE), Spacer(1, 4),
         Paragraph("Date ______________ &nbsp;&nbsp; Crossing ________________________ &nbsp;&nbsp; Phone ______________ "
                   "&nbsp;&nbsp; Observer ______________", BODY), Spacer(1, 8)]
setup = [
    "<b>Before the first runner.</b> Same phone for every run, location on. Open the app’s study link and walk through the "
    "crossing once, waiting at the light, so the app saves it. In Strava set Auto-Pause on; in Nike Run Club set Auto-Pause on.",
    "<b>By hand</b> means Strava with Auto-Pause <b>off</b>: the runner taps pause on stopping at the curb and resume on stepping off.",
    "<b>Timing, one stopwatch with laps, held by the observer at the light.</b> Start when the runner signals that they pressed "
    "Start. Lap when they stop at the curb. Lap when they step off on green. Stop when they signal that they pressed Stop. "
    "Lap 2 is the real wait; the total is start to end.",
    "<b>Write down</b> lap 2 in seconds, the total, and the run time the app shows on its result screen (Strava: Moving Time).",
]
story += [Paragraph(t, BODY) for t in setup] + [Spacer(1, 8)]

data = [[Paragraph(h, CELLB) for h in ("Runner", "Run", "Use", "Real wait<br/>lap 2 (s)", "Start to end<br/>total (m:ss)",
                                       "App’s run time<br/>(m:ss)", "Notes")]]
for r in rows:
    data.append([Paragraph(r["runner"], CELLB), Paragraph(r["order"], CELL), Paragraph(r["how"], CELL), "", "", "", ""])
t = Table(data, colWidths=[46, 30, 230, 74, 84, 84, 170], rowHeights=[28] + [21.5] * len(rows), repeatRows=1)
style = [("GRID", (0, 0), (-1, -1), 0.5, RULE), ("BACKGROUND", (0, 0), (-1, 0), PALE), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
         ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]
for i in range(1, len(rows) + 1):
    if rows[i - 1]["order"] == "1" and i > 1:
        style.append(("LINEABOVE", (0, i), (-1, i), 1.4, INK))     # a new runner
t.setStyle(TableStyle(style))
story += [t, Spacer(1, 6), Paragraph("Run order follows a 4 × 4 Latin square, so each way of pausing comes first, second, "
                                     "third and fourth once. Afterwards, type the numbers into runs-to-fill.csv.", BODY)]
doc = SimpleDocTemplate(str(HERE / "field-sheet.pdf"), pagesize=landscape(letter), leftMargin=36, rightMargin=36, topMargin=30,
                        bottomMargin=28, title="Run timer study: field sheet")
doc.build(story)
print("wrote field-sheet.pdf")
