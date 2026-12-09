"""Draw the report figures for the crossing-memory test (needs matplotlib).

    python3 evaluation/crossing/endomondo/build/report_figures.py

Reads memory-summary.json and summary.json. Writes build/figures/fig1 to fig5 as PNG.
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Patch

HERE = Path(__file__).resolve().parent
DATA = HERE.parent
OUT = HERE / "figures"
OUT.mkdir(exist_ok=True)
INK, TEAL, RUST, SAGE, RULE_LINE, PALE = "#193B3C", "#315D59", "#A74322", "#77928A", "#B9C8BE", "#F0F4F0"
plt.rcParams.update({"font.family": "Arial", "font.size": 9, "text.color": INK, "axes.edgecolor": RULE_LINE,
                     "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": INK, "axes.linewidth": 0.8})
memory = json.loads((DATA / "memory-summary.json").read_text())
scan = json.loads((DATA / "summary.json").read_text())
A = memory["part_a_memory_predicts_stops"]
D = memory["part_d_time_still_counted"]
C = memory["part_c_pause_decisions_on_sample"]


def clean(ax):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.tick_params(length=0)


# ---------- Figure 1: what memory said against what happened ----------
bins = list(A["the runner's own earlier visits"]["stop_share_by_memory"])
own = [100 * A["the runner's own earlier visits"]["stop_share_by_memory"][b]["stop_share"] for b in bins]
other = [100 * A["other runners' earlier visits"]["stop_share_by_memory"][b]["stop_share"] for b in bins]
fig, ax = plt.subplots(figsize=(7.0, 2.85))
x = range(len(bins))
ax.bar([i - 0.2 for i in x], own, width=0.38, color=TEAL)
ax.bar([i + 0.2 for i in x], other, width=0.38, color=SAGE)
for i in x:
    ax.text(i - 0.2, own[i] + 0.6, f"{own[i]:.0f}%", ha="center", fontsize=8.5, fontweight="bold")
    ax.text(i + 0.2, other[i] + 0.6, f"{other[i]:.0f}%", ha="center", fontsize=8.5)
ax.set_xticks(list(x))
ax.set_xticklabels(bins)
ax.set_xlabel("Share of earlier visits to this crossing that were stops (the memory)")
ax.set_ylabel("Visits that were stops")
ax.set_ylim(0, 34)
ax.set_yticks([0, 10, 20, 30])
ax.set_yticklabels(["0%", "10%", "20%", "30%"])
ax.legend(handles=[Patch(color=TEAL, label="memory from the runner's own visits"),
                   Patch(color=SAGE, label="memory from other runners' visits")], frameon=False, loc="upper left")
ax.grid(axis="y", color=PALE, linewidth=0.8)
ax.set_axisbelow(True)
clean(ax)
fig.tight_layout()
fig.savefig(OUT / "fig1-memory.png", dpi=300)
plt.close(fig)

# ---------- Figure 2: the pipeline ----------
fig, ax = plt.subplots(figsize=(7.0, 1.75))
ax.set_xlim(0, 100)
ax.set_ylim(0, 25)
ax.axis("off")
boxes = [("Public runs", f"{scan['runs']:,} runs\n{scan['runners']} runners\nGPS point about every 7 s", PALE, INK),
         ("Crossings", f"{scan['signalized']} signalized crossings\nwhere runners stopped\non some runs, not others", PALE, INK),
         ("Memory", "for each visit: share of\nearlier visits here\nthat were stops", INK, "#FFFFFF"),
         ("Replay and score", "GPS movement decides\nstops caught, wrong pauses,\nwaiting time still counted", PALE, INK)]
width, gap = 21.4, 4.8
for i, (head, body, fill, colour) in enumerate(boxes):
    x0 = i * (width + gap)
    ax.add_patch(FancyBboxPatch((x0, 2), width, 21, boxstyle="round,pad=0,rounding_size=1.2", linewidth=0.8,
                                edgecolor=RULE_LINE if fill == PALE else INK, facecolor=fill))
    ax.text(x0 + width / 2, 18.4, head, ha="center", va="center", fontsize=9.5, fontweight="bold", color=colour)
    ax.text(x0 + width / 2, 9.6, body, ha="center", va="center", fontsize=8.0, color=colour, linespacing=1.45)
    if i < len(boxes) - 1:
        ax.add_patch(FancyArrowPatch((x0 + width + 0.6, 12.5), (x0 + width + gap - 0.6, 12.5), arrowstyle="-|>",
                                     mutation_scale=11, linewidth=1.2, color=TEAL))
fig.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=0.01)
fig.savefig(OUT / "fig2-pipeline.png", dpi=300)
plt.close(fig)

# ---------- Figure 3: waiting time still counted ----------
rows = [("No automatic pause", SAGE), ("Two low readings", SAGE), ("Armed by memory", SAGE), ("One low reading", SAGE),
        ("Two low readings, back-dated", TEAL), ("Armed by memory, back-dated", RUST), ("One low reading, back-dated", TEAL)]
fig, ax = plt.subplots(figsize=(7.0, 2.9))
for i, (name, colour) in enumerate(rows):
    y = len(rows) - 1 - i
    value = D[name]["standing_counted_as_running_s_per_stop"]
    ax.barh(y, value, height=0.62, color=colour)
    ax.text(value + 0.4, y, f"{value:.1f} s", va="center", fontsize=8.5, fontweight="bold")
    ax.text(46.5, y, f"{D[name]['running_removed_s_per_100_passes']:.0f} s", va="center", ha="right", fontsize=8.5)
ax.text(46.5, len(rows) - 0.35, "running wrongly removed\nper 100 run-throughs", ha="right", va="bottom", fontsize=8, color=SAGE)
ax.set_yticks(range(len(rows)))
ax.set_yticklabels([name for name, _ in reversed(rows)])
ax.set_xlim(0, 47)
ax.set_xticks([0, 10, 20, 30])
ax.set_ylim(-0.6, len(rows) + 0.5)
ax.set_xlabel(f"Seconds of waiting still counted as running, per stop "
              f"(a stop lasts {D['No automatic pause']['standing_s_per_stop']:.1f} s on average)")
ax.grid(axis="x", color=PALE, linewidth=0.8)
ax.set_axisbelow(True)
clean(ax)
fig.tight_layout()
fig.savefig(OUT / "fig3-waiting.png", dpi=300)
plt.close(fig)

# ---------- Figure 4: the trade-off as the memory threshold moves ----------
SWEEP = memory["part_d_threshold_sweep_back_dated"]
never = D["Two low readings, back-dated"]
xs = [100 * b["arm_at"] for b in SWEEP]
fig, axes = plt.subplots(1, 2, figsize=(7.0, 2.6), sharex=True)
for ax, key, colour, title in (
        (axes[0], "standing_counted_as_running_s_per_stop", TEAL, "Waiting still counted, seconds per stop"),
        (axes[1], "running_removed_s_per_100_passes", RUST, "Running wrongly removed, seconds per 100 run-throughs")):
    ys = [b[key] for b in SWEEP]
    ax.axhline(never[key], color=SAGE, linewidth=0.9, linestyle=(0, (4, 3)))
    ax.text(50, never[key], "no crossing armed ", ha="right", va="bottom" if ax is axes[0] else "top", fontsize=7.5, color=SAGE)
    ax.plot(xs, ys, color=colour, linewidth=1.8, marker="o", markersize=3.6, zorder=3)

    ax.annotate(f"every crossing armed: {ys[0]:.0f} s", (0, ys[0]), xytext=(7, -5 if ax is axes[0] else 2),
                textcoords="offset points", fontsize=7.5, color=SAGE, va="top" if ax is axes[0] else "bottom")
    ax.set_title(title, fontsize=8.5, loc="left", color=INK)
    ax.set_ylim(0, max(ys + [never[key]]) * 1.18)
    ax.set_xlim(-1.5, 51.5)
    ax.set_xticks([0, 10, 20, 30, 40, 50])
    ax.set_xticklabels([f"{v}%" for v in (0, 10, 20, 30, 40, 50)])
    ax.grid(axis="y", color=PALE, linewidth=0.8)
    ax.set_axisbelow(True)
    clean(ax)
fig.supxlabel("Memory threshold: share of earlier visits that were stops, at or above which one low reading is enough",
              fontsize=8.5, color=INK)
fig.tight_layout()
fig.savefig(OUT / "fig4-threshold.png", dpi=300)
plt.close(fig)

# ---------- Figure 5: Gemma against the rules on the same sample ----------
order = [("Rule, one low reading", SAGE), ("Rule armed by memory", TEAL), ("Rule, two low readings", SAGE),
         ("Gemma 27B, with memory", RUST), ("Gemma 27B, no memory", RUST)]
fig, ax = plt.subplots(figsize=(7.0, 2.25))
for i, (name, colour) in enumerate(order):
    y = len(order) - 1 - i
    s = C[name]["all"]
    ax.barh(y, s["stops_caught"], height=0.6, color=colour, alpha=1 if "no memory" not in name else 0.55)
    ax.text(s["stops_caught"] + 1.5, y, f"{s['stops_caught']} of {s['stops']}", va="center", fontsize=8.5, fontweight="bold")
    ax.text(168, y, f"{s['passes_paused']} of {s['passes']}", va="center", ha="right", fontsize=8.5)
ax.text(168, len(order) - 0.4, "run-throughs\nwrongly paused", ha="right", va="bottom", fontsize=8, color=SAGE)
ax.set_yticks(range(len(order)))
ax.set_yticklabels([name for name, _ in reversed(order)])
ax.set_xlim(0, 170)
ax.set_xticks([0, 30, 60, 90, 120])
ax.set_ylim(-0.6, len(order) + 0.45)
ax.set_xlabel("Real stops caught, out of 120")
ax.grid(axis="x", color=PALE, linewidth=0.8)
ax.set_axisbelow(True)
clean(ax)
fig.tight_layout()
fig.savefig(OUT / "fig5-gemma.png", dpi=300)
plt.close(fig)
# ---------- Figure 7: the main comparison, as the presentation shows it ----------
LM = memory["part_c_language_models_on_every_visit"]
EV = memory["part_c_errors_on_every_visit"]
HAND = memory["hand_pause_model"]
NAMES = {"gemma3:27b": "Gemma 3 27B", "llama3.1:8b": "Llama 3.1 8B", "qwen2.5:14b": "Qwen 2.5 14B", "phi4:14b": "Phi-4 14B",
         "mistral-small:24b": "Mistral Small 24B"}
KEY = "standing_counted_as_running_s_per_stop"
box = lambda name: dict(D[name]["spread_counted_s_per_stop"], mean=D[name][KEY])
share = lambda e: ((e["stops"] - e["stops_caught"]) / e["stops"], e["passes_paused"] / e["passes"])
mine = "Counted from arrival, armed by memory"
ways = ([("Timer left running", box("No automatic pause"), (1.0, 0.0))]
        + [(NAMES.get(k, k), dict(v["spread"], mean=v["mean_s"]), share(v)) for k, v in LM.items()]
        + [("Plain GPS pause", box("One low reading"), share(EV["Plain GPS pause"])),
           ("By hand (estimate)", dict(q1=HAND["counted_per_stop_quartiles_s"][0], median=HAND["counted_per_stop_s"],
                                       q3=HAND["counted_per_stop_quartiles_s"][1], mean=HAND["counted_per_stop_s"]), None),
           ("Back-dated GPS pause", box("One low reading, back-dated"), share(EV["Back-dated GPS pause"])),
           ("Crossing memory, pooled", box(mine), share(EV[mine]))])
fig, (left, right) = plt.subplots(1, 2, figsize=(7.0, 3.5), gridspec_kw={"width_ratios": [1.75, 1]})
for i, (name, b, _) in enumerate(ways):
    y, colour = len(ways) - 1 - i, RUST if i == len(ways) - 1 else TEAL
    if "p5" in b:
        left.plot([b["p5"], min(b["p95"], 70)], [y, y], color=colour, linewidth=0.9)
    left.barh(y, b["q3"] - b["q1"], left=b["q1"], height=0.5, color=colour, alpha=0.28, edgecolor=colour, linewidth=0.8)
    left.plot([b["median"]] * 2, [y - 0.32, y + 0.32], color=colour, linewidth=2.2)
    left.scatter([b["mean"]], [y], marker="D", s=13, color=colour, zorder=3)
    left.text(72, y, f"{round(b['median'], 1):g} s", va="center", fontsize=8, fontweight="bold", color=colour)
left.set_yticks(range(len(ways)))
left.set_yticklabels([w[0] for w in reversed(ways)], fontsize=8)
left.set_xlim(0, 82)
left.set_xticks([0, 10, 20, 30, 40, 50, 60, 70])
left.set_xlabel("Seconds of the wait still counted, per stop\n(box: middle half of stops; line: median; diamond: average; whisker: 5% to 95%)", fontsize=7.5)
left.grid(axis="x", color=PALE, linewidth=0.8)
left.set_axisbelow(True)
clean(left)
measured = [w for w in ways if w[2] is not None]
for i, (name, _, (missed, wrong)) in enumerate(measured):
    y, colour = len(measured) - 1 - i, RUST if i == len(measured) - 1 else TEAL
    right.barh(y + 0.19, 100 * missed, height=0.34, color=colour)
    right.barh(y - 0.19, 100 * wrong, height=0.34, color="white", edgecolor=colour, hatch="////", linewidth=0.8)
    right.text(100 * missed + 2, y + 0.19, f"{100 * missed:.0f}%", va="center", fontsize=7, color=INK)
    right.text(100 * wrong + 2, y - 0.19, f"{100 * wrong:.1f}%" if wrong < 0.1 else f"{100 * wrong:.0f}%", va="center", fontsize=7, color=INK)
right.set_yticks(range(len(measured)))
right.set_yticklabels([w[0] for w in reversed(measured)], fontsize=8)
right.set_xlim(0, 118)
right.set_xticks([0, 50, 100])
right.set_xticklabels(["0%", "50%", "100%"])
right.set_xlabel("Stops missed (solid),\nrun-throughs paused\nby mistake (hatched)", fontsize=7.5)
right.grid(axis="x", color=PALE, linewidth=0.8)
right.set_axisbelow(True)
clean(right)
fig.tight_layout()
fig.savefig(OUT / "fig7-main.png", dpi=300)
plt.close(fig)

print("wrote", *(p.name for p in sorted(OUT.glob("*.png"))))
