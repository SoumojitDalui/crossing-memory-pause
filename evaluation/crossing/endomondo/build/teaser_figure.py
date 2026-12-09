"""Draw the picture at the top of the report: one wait at a red light, and how much of it each way of pausing leaves
on the clock (needs matplotlib).

    python3 evaluation/crossing/endomondo/build/teaser_figure.py

The four numbers are read from memory-summary.json, the same values the report prints. Writes build/figures/fig-teaser.png.
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle

HERE = Path(__file__).resolve().parent
mem = json.loads((HERE.parent / "memory-summary.json").read_text())
D = mem["part_d_time_still_counted"]
WAIT = round(D["No automatic pause"]["median_stop_s"])
ROWS = [  # name, seconds of the wait still counted at a typical stop, the note inside the bar, is it this project's
    ("Timer left running", WAIT, "the whole wait\ncounts as running", False),
    ("Automatic GPS pause", round(D["One low reading"]["median_counted_s_per_stop"]), "reacts after the runner\nhas stood still", False),
    ("Pausing by hand (estimate)", round(mem["hand_pause_model"]["counted_per_stop_s"]), "phone out, unlock,\nfind the button, tap", False),
    ("Crossing-memory pause", round(D["Counted from arrival, armed by memory"]["median_counted_s_per_stop"]),
     "knows the crossing: counts from\narrival, takes the whole wait back", True),
]
INK, TEAL, RUST, RUN, OFF, LINE, ROAD = "#193B3C", "#186961", "#A74322", "#C5D3CC", "#EAF1ED", "#B9C8BE", "#DCE3DE"
plt.rcParams.update({"font.family": "Arial", "font.size": 8.5, "text.color": INK})

W, H = 7.0, 2.95                                   # inches
X0, X1, Y0, Y1 = -42.0, 75.0, 0.0, 9.4             # the drawing's own units: x is seconds around the wait
fig = plt.figure(figsize=(W, H), dpi=300)
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(X0, X1); ax.set_ylim(Y0, Y1); ax.axis("off")
IX, IY = (X1 - X0) / W, (Y1 - Y0) / H              # one inch, in the drawing's units
BEFORE, AFTER = -14.0, WAIT + 14.0                 # the stretch of running shown on each side of the wait


def person(x, y, running, colour=INK):
    """A small figure with its hips at (x, y); the pose is given in inches."""
    if running:
        limbs = [[(0, 0), (0.035, 0.21)],                                   # body, leaning forward
                 [(0.03, 0.18), (0.10, 0.11), (0.15, 0.17)], [(0.03, 0.18), (-0.05, 0.11), (-0.11, 0.15)],   # arms
                 [(0, 0), (0.09, -0.09), (0.06, -0.22)], [(0, 0), (-0.05, -0.11), (-0.15, -0.11)]]           # legs
        head = (0.05, 0.285)
    else:
        limbs = [[(0, 0), (0, 0.21)], [(0, 0.18), (-0.05, 0.03)], [(0, 0.18), (0.05, 0.03)],
                 [(0, 0), (-0.035, -0.22)], [(0, 0), (0.035, -0.22)]]
        head = (0, 0.285)
    for limb in limbs:
        ax.plot([x + a * IX for a, _ in limb], [y + b * IY for _, b in limb], color=colour, linewidth=2.0,
                solid_capstyle="round", solid_joinstyle="round", zorder=5)
    ax.scatter([x + head[0] * IX], [y + head[1] * IY], s=34, color=colour, zorder=5, linewidths=0)


def traffic_light(x, y):
    """A signal on a pole with its foot at (x, y); the red lamp is lit."""
    w, h = 0.12 * IX, 0.30 * IY
    ax.plot([x, x], [y, y + 0.36 * IY], color=INK, linewidth=1.6, zorder=4)
    ax.add_patch(FancyBboxPatch((x - w / 2, y + 0.30 * IY), w, h, boxstyle=f"round,pad=0,rounding_size={0.03 * IX}",
                                facecolor=INK, edgecolor="none", zorder=5, mutation_aspect=IY / IX))
    for k, lamp in enumerate(("#D8432B", "#5E6F6C", "#5E6F6C")):
        ax.scatter([x], [y + (0.545 - 0.085 * k) * IY], s=15, color=lamp, zorder=6, linewidths=0)


# ---- the scene: running, waiting at a red light, running again
ROAD_Y = 6.55
ax.add_patch(Rectangle((0, 0.75), WAIT, 7.95, facecolor="#FBF1EC", edgecolor="none", zorder=0))      # the wait, top to bottom
ax.add_patch(Rectangle((BEFORE, ROAD_Y - 0.32), AFTER - BEFORE, 0.32, facecolor=ROAD, edgecolor="none", zorder=1))
for k in range(5):                                                                                  # the crossing's stripes
    ax.add_patch(Rectangle((WAIT + 0.7 + k * 1.15, ROAD_Y - 0.27), 0.6, 0.22, facecolor="white", edgecolor="none", zorder=2))
person(BEFORE + 6.0, ROAD_Y + 0.22 * IY, True)
person(WAIT - 3.2, ROAD_Y + 0.22 * IY, False)
person(AFTER - 5.0, ROAD_Y + 0.22 * IY, True)
traffic_light(WAIT + 0.1, ROAD_Y)
ax.text(BEFORE + 6.0, 8.95, "running", ha="center", va="center", fontsize=8.5)
ax.text(WAIT / 2, 8.95, f"waiting at a red light, {WAIT} s", ha="center", va="center", fontsize=8.5, fontweight="bold", color=RUST)
ax.text(AFTER - 5.0, 8.95, "running", ha="center", va="center", fontsize=8.5)
for x, word in ((0, "arrives"), (WAIT, "green")):
    ax.plot([x, x], [0.75, 5.55], color=RUST, linewidth=0.7, linestyle=(0, (2, 2)), zorder=1)
    ax.text(x, 5.72, word, ha="center", va="bottom", fontsize=7.2, color=RUST)

# ---- one bar for each way of pausing: what its clock does with that stretch of time
ax.text(AFTER + 1.3, 5.72, "wait left on the clock", ha="left", va="bottom", fontsize=7.2)
for k, (name, counted, note, mine) in enumerate(ROWS):
    y, h = 4.6 - k * 1.08, 0.78
    ax.text(BEFORE - 1.2, y + h / 2, name, ha="right", va="center", fontsize=8.8, fontweight="bold" if mine else "normal",
            color=TEAL if mine else INK)
    ax.add_patch(Rectangle((BEFORE, y), -BEFORE, h, facecolor=RUN, edgecolor="none", zorder=2))
    ax.add_patch(Rectangle((WAIT, y), AFTER - WAIT, h, facecolor=RUN, edgecolor="none", zorder=2))
    if counted:
        ax.add_patch(Rectangle((0, y), counted, h, facecolor=RUST, edgecolor="none", zorder=2))
    if counted < WAIT:
        ax.add_patch(Rectangle((counted, y), WAIT - counted, h, facecolor=OFF, edgecolor=TEAL, linewidth=0.8, hatch="////", zorder=2))
    ax.text(AFTER + 9.5, y + h / 2, note, ha="left", va="center", fontsize=7.2, linespacing=1.25,
            color=TEAL if mine else "#4F6360", zorder=6)
    ax.text(AFTER + 1.3, y + h / 2, f"{counted} s", ha="left", va="center", fontsize=15, fontfamily="Georgia",
            color=TEAL if mine else INK)

# ---- what the colours mean
for x, face, edge, hatch, word in ((BEFORE, RUN, "none", None, "running, counted"), (BEFORE + 22, RUST, "none", None, "waiting, still counted"),
                                   (BEFORE + 48, OFF, TEAL, "////", "waiting, taken off")):
    ax.add_patch(Rectangle((x, 0.02), 2.2, 0.3, facecolor=face, edgecolor=edge, linewidth=0.6, hatch=hatch, zorder=2))
    ax.text(x + 3.0, 0.17, word, ha="left", va="center", fontsize=7.2)

fig.savefig(HERE / "figures" / "fig-teaser.png")
print("drew fig-teaser.png:", ", ".join(f"{name} {counted} s" for name, counted, _, _ in ROWS))
