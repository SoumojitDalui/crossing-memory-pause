"""Print the one-page field sheet for the study with runners: setup, how to time a run, and a row for every run in the
order of runs-to-fill.csv. Every box is a form field, so the sheet can be filled in on a phone or laptop as well as on
paper. Needs reportlab.

    python3 evaluation/study/field_sheet.py                    # writes field-sheet.pdf next to this file
    python3 evaluation/study/field_sheet.py --read FILLED.pdf  # copies a filled-in sheet's values into runs-to-fill.csv

The fields are named after the run, e.g. "P2-3 wait", "P2-3 total", "P2-3 app", "P2-3 notes", so the filled values can be
read back into runs-to-fill.csv.
"""
import csv
import io
import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

HERE = Path(__file__).resolve().parent
INK, TEAL, PALE, RULE = colors.HexColor("#14213D"), colors.HexColor("#0E7C7B"), colors.HexColor("#EEF3F1"), colors.HexColor("#B9C8BE")
BODY = ParagraphStyle("b", fontName="Helvetica", fontSize=8.8, leading=11.6, textColor=INK)
rows = list(csv.DictReader((HERE / "runs-to-fill.csv").read_text().splitlines()))

if sys.argv[1:2] == ["--read"]:                              # a filled-in sheet back into the CSV
    from pypdf import PdfReader
    got = {k: (v.get("/V") or "").strip() for k, v in (PdfReader(sys.argv[2]).get_fields() or {}).items()}
    for r in rows:
        key = f"{r['runner']}-{r['order']}"
        r["real_wait_s"], r["start_to_end"], r["app_time"], r["notes"] = (got.get(f"{key} {f}", "") for f in ("wait", "total", "app", "notes"))
    out = io.StringIO(); w = csv.DictWriter(out, fieldnames=list(rows[0].keys()), lineterminator="\n"); w.writeheader(); w.writerows(rows)
    (HERE / "runs-to-fill.csv").write_text(out.getvalue())
    print(sum(1 for r in rows if r["real_wait_s"] and r["start_to_end"] and r["app_time"]), "of", len(rows), "runs filled in;",
          "crossing:", got.get("crossing") or "–", "· date:", got.get("date") or "–")
    sys.exit()

PW, PH = landscape(letter)
X0 = 36
COLS = [("Runner", 46), ("Run", 30), ("Use", 230), ("Real wait (s)", 78), ("Start to end (m:ss)", 86),
        ("App time (m:ss)", 92), ("Notes", 156)]
SUB = {"Real wait (s)": "curb to step-off", "Start to end (m:ss)": "stopwatch total", "App time (m:ss)": "run time on its result"}
FIELD = {"Real wait (s)": "wait", "Start to end (m:ss)": "total", "App time (m:ss)": "app", "Notes": "notes"}
HEAD_H, ROW_H = 30, 22

c = canvas.Canvas(str(HERE / "field-sheet.pdf"), pagesize=(PW, PH))
c.setTitle("Run timer study: field sheet")
form = c.acroForm
box = dict(borderWidth=0, fillColor=colors.white, textColor=INK, fontName="Helvetica", fontSize=10, forceBorder=False)

y = PH - 44
c.setFillColor(INK); c.setFont("Helvetica-Bold", 16); c.drawString(X0, y, "Run timer study · field sheet")
y -= 26
x = X0
for label, width in (("Date", 90), ("Crossing", 230), ("Phone", 110), ("Observer", 120)):
    c.setFont("Helvetica", 9); c.drawString(x, y + 4, label)
    lx = x + c.stringWidth(label, "Helvetica", 9) + 5
    c.setStrokeColor(RULE); c.line(lx, y + 1, lx + width, y + 1)
    form.textfield(name=label.lower(), x=lx, y=y + 1, width=width, height=14, **box)
    x = lx + width + 18

setup = [
    "<b>Before the first runner.</b> Same phone for every run, location on. Open the app’s study link and walk through the "
    "crossing once, waiting at the light, so the app saves it. This is done once, not for each runner. In Strava set "
    "Auto-Pause on; in Nike Run Club set Auto-Pause on.",
    "<b>By hand</b> means Strava with Auto-Pause <b>off</b>: the runner taps pause on stopping at the curb and resume on stepping off.",
    "<b>Timing, the same on every run, whichever app.</b> One stopwatch with laps, held by the observer at the light: start "
    "when the runner signals that they pressed Start, lap when they stop at the curb, lap when they step off on green, stop "
    "when they signal that they pressed Stop. The second lap is the <b>real wait</b>; the total is <b>start to end</b>. "
    "Every app is scored against the real wait of its own run, so it is needed on every run.",
    "<b>If the light is green</b> when the runner arrives, there is no wait to measure: wait for the next red or repeat the run, "
    "and say so in Notes.",
]
y -= 12
for t in setup:
    p = Paragraph(t, BODY); w, h = p.wrap(PW - 2 * X0, 200); y -= h; p.drawOn(c, X0, y); y -= 3

# the table
y -= 10
top = y
width = sum(w for _, w in COLS)
c.setFillColor(PALE); c.rect(X0, top - HEAD_H, width, HEAD_H, stroke=0, fill=1)
x = X0
for label, w in COLS:
    c.setFillColor(INK); c.setFont("Helvetica-Bold", 9); c.drawString(x + 5, top - 13, label)
    if label in SUB:
        c.setFont("Helvetica", 7.5); c.setFillColor(TEAL); c.drawString(x + 5, top - 24, SUB[label])
    x += w
y = top - HEAD_H
for r in rows:
    if r["order"] == "1" and r is not rows[0]:
        c.setStrokeColor(INK); c.setLineWidth(1.4); c.line(X0, y, X0 + width, y); c.setLineWidth(0.5)
    x = X0
    for label, w in COLS:
        if label == "Runner":
            c.setFillColor(INK); c.setFont("Helvetica-Bold", 9); c.drawString(x + 5, y - 14, r["runner"])
        elif label == "Run":
            c.setFont("Helvetica", 9); c.drawString(x + 5, y - 14, r["order"])
        elif label == "Use":
            c.setFont("Helvetica", 8.6); c.drawString(x + 5, y - 14, r["how"])
        else:
            form.textfield(name=f"{r['runner']}-{r['order']} {FIELD[label]}", tooltip=f"{r['runner']}, run {r['order']}: {label}",
                           x=x + 2, y=y - ROW_H + 3, width=w - 4, height=ROW_H - 6, **box)
        x += w
    y -= ROW_H
# grid
c.setStrokeColor(RULE); c.setLineWidth(0.5)
c.rect(X0, y, width, top - y, stroke=1, fill=0)
x = X0
for _, w in COLS[:-1]:
    x += w; c.line(x, y, x, top)
yy = top - HEAD_H
c.line(X0, yy, X0 + width, yy)
for r in rows[1:]:
    yy -= ROW_H
    if r["order"] != "1":
        c.line(X0, yy, X0 + width, yy)
c.setFillColor(INK); c.setFont("Helvetica", 8.8)
c.drawString(X0, y - 16, "Run order follows a 4 × 4 Latin square, so each way of pausing comes first, second, third and fourth once.")
c.showPage(); c.save()
print("wrote field-sheet.pdf")
