"""Summarise the study with runners: four ways of pausing at one traffic light, every runner using each way once.

    python3 evaluation/study/study.py

Reads runs-to-fill.csv next to this file once every run in it is filled in: the real wait at the light and the time from
start to end (both from the stopwatch), and the run time the app shows. The time an app took off is start to end minus
its run time. Until the sheet is complete, the placeholder runs.csv is used instead. Writes study-summary.json and the report's figure, crossing/endomondo/build/figures/fig-study.png (the
figure needs matplotlib; the numbers do not).

While runs.csv starts with a line saying PLACEHOLDER, the summary is marked as a placeholder and the report says so on
every page.
"""
import csv
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIGURE = HERE.parent / "crossing" / "endomondo" / "build" / "figures" / "fig-study.png"
NAMES = {"app": "Crossing-memory pause (the app)", "strava": "Strava, automatic pause",
         "nike": "Nike Run Club, automatic pause", "hand": "Pausing by hand"}
ORDER = ["strava", "nike", "hand", "app"]
STOPWATCH_S = 0.5          # four presses, each up to about a quarter of a second early or late, on the two times compared          # the order of the bars; the app is compared with each of the others


def betai(a, b, x):
    """Regularised incomplete beta function, by continued fraction."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    front = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x))
    if x > (a + 1) / (a + b + 2):
        return 1 - betai(b, a, 1 - x)
    tiny, c, d = 1e-300, 1.0, 1 - (a + b) * x / (a + 1)
    d = 1 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 400):
        for num in (m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m)),
                    -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 2 * m + 1))):
            d = 1 + num * d
            d = 1 / (d if abs(d) > tiny else tiny)
            c = 1 + num / c
            c = c if abs(c) > tiny else tiny
            h *= d * c
        if abs(d * c - 1) < 1e-12:
            break
    return front * h / a


def p_of_t(t, df):
    return betai(df / 2, 0.5, df / (df + t * t))            # two-sided


def p_of_f(f, df1, df2):
    return betai(df2 / 2, df1 / 2, df2 / (df2 + df1 * f))


def mean(xs):
    return sum(xs) / len(xs)


def sd(xs):
    m = mean(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1))


def seconds(text):
    """'1:12', '72' or '72.5' as seconds."""
    text = text.strip()
    if ":" in text:
        parts = [float(x) for x in text.split(":")]
        return sum(v * 60 ** (len(parts) - 1 - i) for i, v in enumerate(parts))
    return float(text)


def read_runs():
    """The filled-in sheet if it is complete, else the placeholder runs; with taken_off_s worked out."""
    sheet = HERE / "runs-to-fill.csv"
    if sheet.exists():
        rows = list(csv.DictReader(sheet.read_text().splitlines()))
        done = [r for r in rows if r["real_wait_s"].strip() and r["start_to_end"].strip() and r["app_time"].strip()]
        if rows and len(done) == len(rows):
            for r in rows:
                r["taken_off_s"] = seconds(r["start_to_end"]) - seconds(r["app_time"])
                r["real_wait_s"] = seconds(r["real_wait_s"])
            return rows, False
        if done:
            print(f"runs-to-fill.csv: {len(done)} of {len(rows)} runs filled in; using the placeholder values until all are")
    lines = (HERE / "runs.csv").read_text().splitlines()
    placeholder = any(line.startswith("#") and "PLACEHOLDER" in line.upper() for line in lines)
    return list(csv.DictReader(line for line in lines if line.strip() and not line.startswith("#"))), placeholder


def main():
    rows, placeholder = read_runs()
    left = {}                                               # left[runner][condition] = wait left on the clock, seconds
    for r in rows:
        assert r["condition"] in NAMES, r
        assert r["condition"] not in left.setdefault(r["runner"], {}), ("twice", r)
        left[r["runner"]][r["condition"]] = float(r["real_wait_s"]) - float(r["taken_off_s"])
    runners = sorted(left)
    for who in runners:
        assert set(left[who]) == set(NAMES), (who, "needs one run with each way of pausing")
    n, k = len(runners), len(NAMES)
    assert n >= 2, "at least two runners"

    signed = {c: [left[who][c] for who in runners] for c in ORDER}     # + wait left on the clock, − running taken off too
    by = {c: [abs(x) for x in signed[c]] for c in ORDER}               # the timing error, either way: what is compared
    grand = mean([x for c in ORDER for x in by[c]])
    ss_way = n * sum((mean(by[c]) - grand) ** 2 for c in ORDER)
    ss_runner = k * sum((mean([abs(x) for x in left[who].values()]) - grand) ** 2 for who in runners)
    ss_total = sum((x - grand) ** 2 for c in ORDER for x in by[c])
    ss_error = ss_total - ss_way - ss_runner
    df1, df2 = k - 1, (k - 1) * (n - 1)
    f = (ss_way / df1) / (ss_error / df2) if ss_error > 0 else float("inf")
    tests = []
    for c in ORDER[:-1]:
        d = [a - b for a, b in zip(by["app"], by[c])]       # negative: the app was less wrong
        s = sd(d)
        t = mean(d) / (s / math.sqrt(n)) if s else float("-inf" if mean(d) < 0 else "inf")
        tests.append(dict(against=c, name=NAMES[c], mean_difference_s=round(mean(d), 2), t=round(t, 2), df=n - 1,
                          p=p_of_t(t, n - 1) if s else 0.0))
    waits = [float(r["real_wait_s"]) for r in rows]
    out = dict(placeholder=placeholder, runners=n, runs=len(rows),
               real_wait_s=dict(mean=round(mean(waits), 1), shortest=min(waits), longest=max(waits)),
               order=ORDER, names=NAMES,
               wait_left_s={c: dict(mean=round(mean(signed[c]), 2), sd=round(sd(signed[c]), 2), by_runner=[round(x, 2) for x in signed[c]]) for c in ORDER},
               error_s={c: dict(mean=round(mean(by[c]), 2), sd=round(sd(by[c]), 2), by_runner=[round(x, 2) for x in by[c]]) for c in ORDER},
               anova=dict(f=round(f, 2), df1=df1, df2=df2, p=p_of_f(f, df1, df2) if ss_error > 0 else 0.0), tests=tests)
    (HERE / "study-summary.json").write_text(json.dumps(out, indent=1) + "\n")
    print("placeholder values" if placeholder else "measured values", "-", n, "runners,", len(rows), "runs")
    for c in ORDER:
        print(f"  {NAMES[c]:34s} {out['error_s'][c]['mean']:5.2f} s wrong on average ({out['wait_left_s'][c]['by_runner']})")
    print(f"  ANOVA F({df1}, {df2}) = {out['anova']['f']}, p = {out['anova']['p']:.4f}")
    for x in tests:
        print(f"  app vs {x['against']}: {x['mean_difference_s']:+.2f} s, t({x['df']}) = {x['t']}, p = {x['p']:.4f}")
    draw(out)


def draw(out):
    try:
        import matplotlib
    except ImportError:
        print("no matplotlib: the figure was not drawn")
        return
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    INK, TEAL, RUST, SAGE, LINE = "#193B3C", "#186961", "#A74322", "#9DB3AB", "#B9C8BE"
    plt.rcParams.update({"font.family": "Arial", "font.size": 9, "text.color": INK, "axes.edgecolor": LINE,
                         "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": INK, "axes.linewidth": 0.8})
    fig, ax = plt.subplots(figsize=(7.0, 2.45), dpi=300)
    order = sorted(out["order"], key=lambda c: out["error_s"][c]["mean"])     # best at the top
    ys = list(range(len(order)))[::-1]
    for y, c in zip(ys, order):
        e, w = out["error_s"][c], out["wait_left_s"][c]
        ax.barh(y, e["mean"], height=0.56, color=TEAL if c == "app" else SAGE, zorder=2)
        ax.scatter(w["by_runner"], [y] * len(w["by_runner"]), s=18, color=INK, zorder=3, linewidths=0)
        shown = "within stopwatch error" if e["mean"] < STOPWATCH_S else f"{e['mean']:.0f} s"
        ax.text(max(max(w["by_runner"]), e["mean"], STOPWATCH_S) + 0.4, y, shown, va="center", ha="left",
                fontweight="bold", color=TEAL if c == "app" else INK)
    ax.set_yticks(ys)
    ax.set_yticklabels([out["names"][c] for c in order])
    ax.axvline(0, color=INK, linewidth=0.8, zorder=1)
    ax.axvspan(-STOPWATCH_S, STOPWATCH_S, color="#E9ECF0", zorder=0, linewidth=0)       # what a hand-held stopwatch cannot resolve
    ax.set_xlabel("Timing error, seconds. Bar: average, either way. Dots: one runner each;\n"
                  "right of 0 = part of the wait left on the clock, left of 0 = more than the wait taken off")
    ax.margins(x=0.12)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.grid(axis="x", color=LINE, linewidth=0.5, zorder=0)
    if out["placeholder"]:
        ax.text(0.99, 0.04, "PLACEHOLDER VALUES", transform=ax.transAxes, ha="right", va="bottom", color=RUST,
                fontweight="bold", fontsize=9)
    fig.tight_layout()
    fig.savefig(FIGURE)
    print("drew", FIGURE.name)


if __name__ == "__main__":
    main()
