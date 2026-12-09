"""Draw the timer's model for the report from the drawing the story uses, so the two cannot drift apart (needs matplotlib).

    python3 evaluation/crossing/endomondo/build/model_figure.py

Reads the model drawing in story_template.html and memory-summary.json. Writes build/figures/fig-model.png.
"""
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Polygon

HERE = Path(__file__).resolve().parent
mem = json.loads((HERE.parent / "memory-summary.json").read_text())
K, MINE = mem["constants"], mem["part_d_time_still_counted"]["Counted from arrival, armed by memory"]
FILL = dict(minh=K["min_history"], arm=K["arm_stops"], slow=f"{K['slow_mps']:g}", zone=K["zone_m"], hold=K["hold_m"],
            t_armed=f"{MINE['median_counted_s_per_stop']:.0f}", wait=f"{MINE['median_stop_s']:.0f}")
INK, GREY, TEAL, AMBER, SOFT = "#14213D", "#5B6472", "#0E7C7B", "#D9730D", "#C9CED6"
SIZE = dict(pk=12.5, pt=18, ps=15, pv=19)                       # the story's type sizes, in drawing units
COLOUR = dict(pk=TEAL, pt=INK, ps=GREY, pv=INK)
plt.rcParams.update({"font.family": "Arial", "mathtext.fontset": "custom", "mathtext.it": "Arial:italic", "mathtext.rm": "Arial"})

drawing = re.search(r'<svg viewBox="0 0 (\d+) (\d+)" role="img" aria-label="The model in three columns.*?</svg>',
                    (HERE / "story_template.html").read_text(encoding="utf-8"), re.S)
W, H = int(drawing[1]), int(drawing[2])
root = ET.fromstring(drawing[0])
WIDTH_IN = 7.0
f = WIDTH_IN * 72 / W                                           # drawing units to points
fig = plt.figure(figsize=(WIDTH_IN, WIDTH_IN * H / W))
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(0, W)
ax.set_ylim(H, 0)
ax.axis("off")
style = lambda e: dict(p.split(":", 1) for p in e.get("style", "").split(";") if ":" in p)
classes = lambda e: e.get("class", "").split()


def words(e):
    """The text of one line, with its numbers filled in; variables in italics, source marks left to the report's text."""
    out = e.text or ""
    for span in e:
        c = classes(span)
        if "lv3" not in c:
            inner = str(FILL[span.get("data-f")]) if span.get("data-f") else (span.text or "")
            out += f"$\\mathit{{{inner}}}$" if "var" in c and not ({"pv", "pt"} & set(classes(e))) else inner
        out += span.tail or ""
    return out


for parent in root:
    if parent.tag == "defs":
        continue
    for e in parent.iter():
        c, s = classes(e), style(e)
        if e.tag == "rect":
            x, y, w, h = (float(e.get(k)) for k in ("x", "y", "width", "height"))
            face = INK if "dark" in c else e.get("fill", "#FFFFFF")
            edge = AMBER if "prior" in c else SOFT if "pbox" in c and "dark" not in c else "none"
            ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={e.get('rx', 0)}", facecolor=face,
                                        edgecolor=edge, linewidth=(2.4 if "prior" in c else 1.6) * f))
        elif e.tag == "path" and e.get("d"):
            pts, x, y = [], 0.0, 0.0
            for cmd, rest in re.findall(r"([MHV])([^MHV]*)", e.get("d")):
                n = [float(v) for v in re.findall(r"-?\d+(?:\.\d+)?", rest)]
                x, y = (n[0], n[1]) if cmd == "M" else (n[0], y) if cmd == "H" else (x, n[0])
                pts.append((x, y))
            thick, dashed = "st" in c, bool(e.get("stroke-dasharray"))
            colour = AMBER if dashed else INK if thick else GREY
            width, head = (4, 15) if thick else (2.2, 12)
            (x0, y0), (x1, y1) = pts[-2], pts[-1]
            d = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** .5
            ux, uy = (x1 - x0) / d, (y1 - y0) / d
            pts[-1] = (x1 - ux * head * .7, y1 - uy * head * .7)      # the line stops inside the arrowhead
            ax.plot(*zip(*pts), color=colour, linewidth=width * f, solid_capstyle="butt", solid_joinstyle="miter",
                    linestyle=(0, (3.2, 2.3)) if dashed else "-")
            ax.add_patch(Polygon([(x1, y1), (x1 - ux * head - uy * head * .5, y1 - uy * head + ux * head * .5),
                                  (x1 - ux * head + uy * head * .5, y1 - uy * head - ux * head * .5)], closed=True, color=colour, linewidth=0))
        elif e.tag == "text":
            kind = next(k for k in c if k in SIZE)
            ax.text(float(e.get("x")), float(e.get("y")), words(e), fontsize=SIZE[kind] * f, va="baseline", ha={"middle": "center", "end": "right"}.get(e.get("text-anchor"), "left"),
                    color=s.get("fill", COLOUR[kind]), fontweight="bold" if kind != "ps" or s.get("font-weight") == "bold" else "normal")

out = HERE / "figures" / "fig-model.png"
fig.savefig(out, dpi=300)
print("wrote", out.name)
