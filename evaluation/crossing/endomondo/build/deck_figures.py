"""Draw the four graphics used on the three slides (needs matplotlib).

    python3 evaluation/crossing/endomondo/build/deck_figures.py

Reads memory-summary.json. Writes build/deck/*.png at the size they are placed on the slides.
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Ellipse, FancyBboxPatch, Polygon

HERE = Path(__file__).resolve().parent
OUT = HERE / "deck"
OUT.mkdir(exist_ok=True)
INK, GREY, GRID, BLUE, RED, SOFT = "#14213D", "#5B6472", "#E9ECF0", "#0E7C7B", "#D9730D", "#C9CED6"   # navy, teal, amber
plt.rcParams.update({"font.family": "Arial", "font.size": 12, "text.color": INK, "axes.edgecolor": "#B4BAC4",
                     "axes.labelcolor": GREY, "xtick.color": GREY, "ytick.color": INK, "axes.linewidth": 1.0})
mem = json.loads((HERE.parent / "memory-summary.json").read_text())
D = mem["part_d_time_still_counted"]
HAND = mem["hand_pause_model"]
A = mem["part_a_memory_predicts_stops"]["the runner's own earlier visits"]
RULES = mem["part_c_rules_on_every_visit"]["methods"]
S = mem["part_c_pause_decisions_on_sample"]
LOSS = "median_counted_s_per_stop"                  # the slides show the typical (median) stop; the report gives the averages
stop_s = D["No automatic pause"]["median_stop_s"]


def bare(ax):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.tick_params(length=0)


def bars(ax, rows, xmax, unit=" s", digits=0):
    """rows: (label, value, colour, note[, extra]). Drawn top to bottom with the total at the bar end.
    extra is a second, hatched segment added to the bar (the resume when pausing by hand)."""
    for i, (label, value, colour, note, *more) in enumerate(rows):
        y = len(rows) - 1 - i
        ax.barh(y, value, height=0.44, color=colour)
        if more:
            ax.barh(y, more[0], left=value, height=0.44, color="white", edgecolor=colour, hatch="////", linewidth=1.2)
            value += more[0]
        ax.text(value + xmax * 0.012, y, f"{value:.{digits}f}{unit}", va="center", fontsize=15, fontweight="bold",
                color=INK if colour in (SOFT, GREY) else colour)
        if note:
            ax.text(value + xmax * 0.135, y, note, va="center", fontsize=10.5, color=GREY)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([r[0] for r in reversed(rows)], fontsize=12.5)
    ax.set_xlim(0, xmax)
    ax.set_ylim(-0.55, len(rows) - 0.45)
    ax.grid(axis="x", color=GRID, linewidth=1)
    ax.set_axisbelow(True)
    bare(ax)
    ax.spines["left"].set_visible(False)


# ---------- slide 1: what happens to a 30-second wait today ----------
fig, ax = plt.subplots(figsize=(6.6, 3.3))
bars(ax, [("Timer left running", stop_s, SOFT, ""),
          ("Automatic pause from GPS", D["One low reading"][LOSS], GREY, ""),
          ("Paused by hand", HAND["one_pause_by_hand_s"], GREY, "counted before the pause lands")], 40)
ax.set_xticks([0, 10, 20, 30])
ax.set_xlabel(f"Seconds lost at a typical {stop_s:.0f}-second wait")
fig.tight_layout()
fig.savefig(OUT / "problem.png", dpi=220)
plt.close(fig)

# ---------- slide 2: one stop, as the timer sees it (illustration) ----------
fig, ax = plt.subplots(figsize=(6.2, 3.7))
t = [-26, -2, 0, 30, 33, 50]
v = [3.1, 3.1, 0, 0, 3.1, 3.1]
ax.fill_between(t, v, -0.85, color="#EEF6F5", zorder=0)
ax.plot(t, v, color=BLUE, linewidth=2.2, zorder=1)
readings = list(range(-24, 49, 6))
speed = lambda x: 3.1 if x <= -2 or x >= 33 else 0.0 if 0 <= x <= 30 else (3.1 * (-x) / 2 if x < 0 else 3.1 * (x - 30) / 3)
values = [sum(speed(x - k * 0.5) for k in range(12)) / 12 for x in readings]
ax.scatter(readings, values, s=52, facecolors="white", edgecolors=GREY, linewidths=1.6, zorder=3)
ax.axvspan(0, 6, color=RED, alpha=0.10, linewidth=0)
ax.axvline(0, color=INK, linewidth=1.2, linestyle=(0, (4, 3)))
ax.text(-0.8, 3.72, "runner stops", ha="right", fontsize=11.5)
ax.scatter([6], [values[readings.index(6)]], marker="x", s=150, color=RED, linewidths=3, zorder=5)
ax.scatter([12], [values[readings.index(12)]], marker="s", s=85, color=INK, zorder=5)
ax.annotate("", xy=(0.4, 1.25), xytext=(6, 1.25), arrowprops=dict(arrowstyle="-|>", color=RED, linewidth=1.8))
ax.text(6.8, 1.25, "counted from arrival", va="center", fontsize=11.5, color=RED)
ax.text(6.9, 0.3, "with memory: kept once\na reading is slow", va="bottom", fontsize=10.5, color=RED)
ax.text(13.2, -0.52, "without: wait for a second", va="center", fontsize=10.5, color=INK)
ax.set_xlim(-26, 50)
ax.set_ylim(-0.85, 4.1)
ax.set_yticks([0, 3.1])
ax.set_yticklabels(["standing", "running"], fontsize=11.5)
ax.set_xticks([-20, -10, 0, 10, 20, 30, 40])
ax.set_xlabel("Seconds around one stop at a crossing")
ax.grid(axis="y", color=GRID, linewidth=1)
ax.set_axisbelow(True)
bare(ax)
fig.tight_layout()
fig.savefig(OUT / "approach.png", dpi=220)
plt.close(fig)

# ---------- slide 2: the model, in three columns (the story and the report show the same model with its rules) ----------
fig = plt.figure(figsize=(6.3, 3.62))
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(0, 6.3)
ax.set_ylim(3.62, 0)
ax.axis("off")
BW, BH, COL, ROW = 1.72, 0.5, [0.16, 2.16, 4.16], [0.32, 0.98, 1.64, 2.30, 2.96]      # box size, column lefts, row tops (inches)
for x, head in zip(COL, ("INPUTS", "EVIDENCE", "TIMER")):
    ax.text(x, 0.17, head, fontsize=8.5, fontweight="bold", color=GREY)


def node(col, y, label, kind):
    face, edge, ink = {"data": ("#FFFFFF", SOFT, INK), "memory": ("#FFFFFF", RED, INK), "state": (BLUE, "none", "#FFFFFF"),
                       "decision": (INK, "none", "#FFFFFF")}[kind]
    ax.add_patch(FancyBboxPatch((COL[col], y), BW, BH, boxstyle=f"round,pad=0,rounding_size={0.22 if kind == 'state' else 0.09}",
                                facecolor=face, edgecolor=edge, linewidth=1.6 if kind == "memory" else 1.1))
    ax.text(COL[col] + BW / 2, y + BH / 2, label, ha="center", va="center", fontsize=10, fontweight="bold", color=ink)


def wire(points, colour=GREY, width=1.3, head=0.1, dashed=False):
    (x0, y0), (x1, y1) = points[-2], points[-1]
    d = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** .5
    ux, uy = (x1 - x0) / d, (y1 - y0) / d
    line = points[:-1] + [(x1 - ux * head * .7, y1 - uy * head * .7)]
    ax.plot(*zip(*line), color=colour, linewidth=width, solid_capstyle="butt", solid_joinstyle="miter", linestyle=(0, (4, 3)) if dashed else "-")
    ax.add_patch(Polygon([(x1, y1), (x1 - ux * head - uy * head * .5, y1 - uy * head + ux * head * .5),
                          (x1 - ux * head + uy * head * .5, y1 - uy * head - ux * head * .5)], closed=True, color=colour, linewidth=0))


mid = lambda r: ROW[r] + BH / 2
node(0, ROW[0], "Crossing memory", "memory")
node(0, ROW[2], "GPS point", "data")
node(0, ROW[1], "OpenStreetMap", "memory")
node(1, ROW[0], "A saved crossing?", "memory")
node(1, ROW[1], "Is this reading slow?", "data")
node(1, ROW[3], "Have I moved away?", "data")
for r, (label, kind) in enumerate([("Running", "state"), ("Pause", "decision"), ("Paused", "state"),
                                   ("Resume", "decision"), ("Running again", "state")]):
    node(2, ROW[r], label, kind)
    if r:
        wire([(COL[2] + BW / 2, ROW[r - 1] + BH), (COL[2] + BW / 2, ROW[r] - 0.02)], INK, 2.6, 0.13)
L1, L2, R1, R2, G1, G2 = COL[0] + BW, COL[1] - 0.02, COL[1] + BW, COL[2] - 0.02, COL[0] + BW + 0.14, COL[1] + BW + 0.08
wire([(L1, mid(0) - 0.06), (L2, mid(0) - 0.06)])                                          # memory -> a saved crossing?
wire([(L1, mid(1) - 0.12), (L1 + 0.07, mid(1) - 0.12), (L1 + 0.07, mid(0) + 0.12), (L2, mid(0) + 0.12)])   # map -> a saved crossing?
wire([(L1, mid(2) - 0.1), (G1, mid(2) - 0.1), (G1, mid(1)), (L2, mid(1))])               # GPS -> slow?
wire([(L1, mid(2) + 0.1), (G1, mid(2) + 0.1), (G1, mid(3)), (L2, mid(3))])               # GPS -> moved away?
wire([(R1, mid(0)), (G2, mid(0)), (G2, mid(1) - 0.12), (R2, mid(1) - 0.12)])             # often a stop? -> when to pause
wire([(R1, mid(1) + 0.04), (R2, mid(1) + 0.04)])                                         # slow? -> when to pause
wire([(R1, mid(1) + 0.17), (G2 + 0.08, mid(1) + 0.17), (G2 + 0.08, mid(3) - 0.13), (R2, mid(3) - 0.13)])   # slow? -> when to resume
wire([(R1, mid(3) + 0.08), (R2, mid(3) + 0.08)])                                         # moved away? -> when to resume
E = COL[2] + BW
wire([(E, mid(3)), (E + 0.14, mid(3)), (E + 0.14, mid(2)), (E + 0.02, mid(2))], INK, 2.6, 0.13)   # not yet: stay paused
ax.text(E + 0.2, (mid(2) + mid(3)) / 2, "not yet", rotation=90, ha="left", va="center", fontsize=8.5, fontweight="bold")
wire([(COL[2], ROW[1] + 0.05), (COL[2] - 0.1, ROW[1] + 0.05), (COL[2] - 0.1, 0.25), (0.06, 0.25), (0.06, mid(0)), (COL[0] - 0.02, mid(0))], RED, 1.3, 0.1, dashed=True)   # from the pause decision, over the top
ax.text(0.2, mid(4), "dashed: a stop is saved in memory", fontsize=8.5, fontweight="bold", color=RED, va="center")
fig.savefig(OUT / "model.png", dpi=220)
plt.close(fig)

# ---------- slide 3: the one comparison, four ways of pausing ----------
armed = D["Counted from arrival, armed by memory"]
fig, ax = plt.subplots(figsize=(7.0, 3.8))
LMS = list(mem["part_c_language_models_on_every_visit"].values())                # every language model, on every stop
LLM_AVG, LLM_BEST = sum(v["median_s"] for v in LMS) / len(LMS), min(LMS, key=lambda v: v["median_s"])
bars(ax, [("Timer left running", stop_s, SOFT, "the whole wait"),
          (f"Language models, average of {len(LMS)}", LLM_AVG, GREY, f"best {LLM_BEST['median_s']:g} s, worst {max(v['median_s'] for v in LMS):g} s"),
          ("Automatic pause from GPS", D["One low reading"][LOSS], GREY, "two readings to notice"),
          ("Paused by hand", HAND["one_pause_by_hand_s"], GREY, "counted before the pause lands"),
          ("Back-dated GPS pause", D["One low reading, back-dated"][LOSS], GREY, "takes the wait back, no memory"),
          ("Crossing-memory pause", armed[LOSS], RED, "with fewer wrong pauses")], 44)
ax.set_xticks([0, 10, 20])
ax.set_xlabel(f"Seconds lost at a typical {stop_s:.0f}-second wait")
fig.tight_layout()
fig.savefig(OUT / "result.png", dpi=220)
plt.close(fig)

# ---------- slide 3: the study with runners, four ways of pausing at a real light ----------
study = json.loads((HERE.parents[2] / "study" / "study-summary.json").read_text())
E = study["error_s"]
fig, ax = plt.subplots(figsize=(7.0, 3.3))
bars(ax, [("Paused by hand", E["hand"]["mean"], GREY, ""),
          ("Strava, automatic pause", E["strava"]["mean"], GREY, ""),
          ("Nike Run Club, automatic pause", E["nike"]["mean"], GREY, ""),
          ("Crossing-memory pause", E["app"]["mean"], RED, "")], 9, digits=1)
ax.set_xticks([0, 2, 4, 6, 8])
ax.set_xlabel(f"Seconds off on average · {study['runners']} runners at a real traffic light")
fig.tight_layout()
fig.savefig(OUT / "study.png", dpi=220)
plt.close(fig)

print("wrote", *(p.name for p in sorted(OUT.glob("*.png"))))
