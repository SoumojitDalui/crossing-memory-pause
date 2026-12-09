"""Test crossing memory on the Endomondo crossings.

    python3 memory_test.py                         score memory and the fixed rules, plus archived Gemma answers
    python3 memory_test.py --infer --url URL       also ask Gemma 3 27B (Ollama API, e.g. through an SSH tunnel)

The design under test: memory is tied to the place and only says a runner MIGHT stop here.
Whether the runner has stopped is decided from motion. Memory never votes on the state.

Part A  Does memory tell where stops happen? For every visit, memory is the share of earlier
        visits to that crossing (earlier days only) that were stops. Scored against what happened.
        A runner is tested only at crossings that made the list through OTHER runners' stops
        (at least three), so the runner's own behaviour never decides which crossings are tested.
Part B  How much alertness does it buy? Arm the detector only where memory is above a level and
        count the share of visits armed and the share of real stops covered.
Part C  Pause decisions. Motion is the runner's GPS speed, one reading about every 6 s, because this
        data has no accelerometer. Fixed rules are replayed on every eligible visit. Gemma 3 27B is
        asked on a fixed sample, without memory and with it, to see whether memory stays a hint.
"""
import argparse
import collections
import concurrent.futures
import csv
import gzip
import json
import math
import random
import statistics
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
MIN_HISTORY = 1              # a visit is tested once the crossing has at least one earlier visit, so there is a memory to consult
ARM_STOPS = 1                # a mapped crossing is remembered as a stop once this many earlier visits to it were stops
SLOW_MPS = 1.0               # a reading below this is "not moving"
LATE_S = 12                  # after a gap in the readings longer than this, a low average speed alone is not "slow"
ZONE_M = 30                  # the wait count starts at the first GPS point this close to a remembered crossing (the scan's place radius)
HOLD_M = 12                  # the runner is still there while within this distance of that point (the scan's stop radius)
SWEEP = [0, 0.02, 0.04, 0.06, 0.08, 0.10, 0.12, 0.15, 0.20, 0.25, 0.30, 0.40, 0.50]   # stop-share thresholds tried for the back-dated rule
SAMPLE_PER_CELL = 60         # visits per (kind x memory level) cell in the Gemma sample
HIGH, LOW = 0.20, 0.05       # remembered stop share that counts as stop-heavy and as pass-heavy
TAP_MS = 62.49 + 63 * 2      # Fitts: D = 30 mm, W = 10 mm (Ljubić et al. 2015, Table 3, D1)
# Pausing by hand, as a keystroke-level model: take the phone out, tap to unlock, find the button, tap it.
# Initial Act and Mental Act are from Holleis et al. (CHI 2007), Table 1; each tap is the Fitts time above.
INITIAL_ACT_S = 5.32         # median when the user starts the action (quartiles 3.98 and 7.51)
INITIAL_ACT_QUARTILES_S = (3.98, 7.51)
MENTAL_ACT_S = 1.35
HAND_PAUSE_S = INITIAL_ACT_S + TAP_MS / 1000 + MENTAL_ACT_S + TAP_MS / 1000
HAND_RESUME_IN_HAND_S = TAP_MS / 1000 + MENTAL_ACT_S + TAP_MS / 1000      # phone kept in the hand while waiting
MODEL = "gemma3:27b"
SEED = 518


def load_visits():
    crossings = {r["id"]: r for r in csv.DictReader((HERE / "crossings.csv").open())}
    signal = {k for k, r in crossings.items() if r["map"] == "signalized crossing"}
    by_crossing = collections.defaultdict(list)
    seen = set()
    for v in csv.DictReader((HERE / "visits.csv").open()):
        key = (v["crossing"], v["runner"], v["start_unix"])
        if v["crossing"] in signal and key not in seen:     # the source holds some workouts twice
            seen.add(key)
            by_crossing[v["crossing"]].append(v)
    visits = []
    for crossing, rows in by_crossing.items():
        rows.sort(key=lambda v: int(v["start_unix"]))
        everyone = [0, 0]                                   # stops, visits on earlier days
        own = collections.defaultdict(lambda: [0, 0])
        k = 0
        while k < len(rows):
            day = [v for v in rows[k:] if v["date"] == rows[k]["date"]]
            for v in day:
                mine = own[v["runner"]]
                v.update(stop=int(v["kind"] == "stop"), n_all=everyone[1], s_all=everyone[0],
                         n_own=mine[1], s_own=mine[0],
                         n_other=everyone[1] - mine[1], s_other=everyone[0] - mine[0])
            for v in day:                                   # the day's visits join memory afterwards
                everyone[0] += v["stop"]
                everyone[1] += 1
                own[v["runner"]][0] += v["stop"]
                own[v["runner"]][1] += 1
            visits.extend(day)
            k += len(day)
        stopped = collections.Counter(v["runner"] for v in rows if v["stop"])
        for v in rows:      # would this crossing be on the list without this runner's own stops?
            v["eligible"] = sum(stopped.values()) - stopped[v["runner"]] >= 3
    return [v for v in visits if v["eligible"]]


def auc(pairs):
    """Chance that a stop visit had a higher memory score than a non-stop visit (ties count half)."""
    pairs = sorted(pairs)
    pos = sum(y for _, y in pairs)
    neg = len(pairs) - pos
    if not pos or not neg:
        return None
    rank_sum, i = 0.0, 0
    while i < len(pairs):
        j = i
        while j < len(pairs) and pairs[j][0] == pairs[i][0]:
            j += 1
        rank_sum += (i + 1 + j) / 2 * sum(y for _, y in pairs[i:j])
        i = j
    return round((rank_sum - pos * (pos + 1) / 2) / (pos * neg), 3)


BINS = [(0, 0.0, "0%"), (0.0, 0.05, "up to 5%"), (0.05, 0.10, "5 to 10%"), (0.10, 0.20, "10 to 20%"),
        (0.20, 0.40, "20 to 40%"), (0.40, 1.0, "over 40%")]


def bin_of(share):
    if share == 0:
        return "0%"
    for lo, hi, name in BINS[1:]:
        if lo < share <= hi:
            return name


def predictive(visits, n_key, s_key, keep=lambda v: True):
    rows = [(v[s_key] / v[n_key], v["stop"]) for v in visits if v[n_key] >= MIN_HISTORY and keep(v)]
    if not rows:
        return None
    bins = collections.OrderedDict((name, [0, 0]) for _, _, name in BINS)
    for share, y in rows:
        b = bins[bin_of(share)]
        b[0] += y
        b[1] += 1
    armed = [(s, y) for s, y in rows if s > 0]      # at least one earlier stop
    stops = sum(y for _, y in rows)
    ranked = sorted(rows, key=lambda r: -r[0])
    gain = {}
    for q in (0.1, 0.2, 0.3, 0.5):
        top = ranked[:int(len(ranked) * q)]
        gain[f"top {int(q * 100)}% of visits"] = round(sum(y for _, y in top) / stops, 3) if stops else None
    rare = [y for s, y in rows if s <= 0.05]
    often = [y for s, y in rows if s > 0.40]
    return dict(
        visits=len(rows), stops=stops, base_stop_share=round(stops / len(rows), 3), auc=auc(rows),
        stop_share_where_memory_is_5pct_or_less=round(sum(rare) / len(rare), 3) if rare else None,
        stop_share_where_memory_is_over_40pct=round(sum(often) / len(often), 3) if often else None,
        stop_share_by_memory={name: dict(visits=n, stop_share=round(s / n, 3) if n else None)
                              for name, (s, n) in bins.items()},
        armed_at_memory=dict(level="one earlier stop", visits_armed_share=round(len(armed) / len(rows), 3),
                             stops_covered_share=round(sum(y for _, y in armed) / stops, 3) if stops else None,
                             stop_share_when_armed=round(sum(y for _, y in armed) / len(armed), 3) if armed else None,
                             stop_share_when_not=round((stops - sum(y for _, y in armed)) / (len(rows) - len(armed)), 3)
                             if len(rows) > len(armed) else None),
        stops_covered_by_arming=gain)


# ---------------------------------------------------------------- Part C

def readings(track):
    """(time, speed m/s) for each GPS point after the first."""
    out = []
    for a, b in zip(track, track[1:]):
        dt = b[0] - a[0]
        if dt > 0:
            out.append((b[0], math.hypot(b[1] - a[1], b[2] - a[2]) / dt))
    return out


def decision_points(trace):
    """Indices of the readings at which a decision is scored, with the three latest speeds."""
    r = readings(trace["track"])
    lo, hi = (-14, trace["stop_s"] + 14) if trace["kind"] == "stop" else (-21, 21)
    half = lambda v: round(v * 2) / 2
    return [(r[m][0], [half(r[m - 2][1]), half(r[m - 1][1]), half(r[m][1])])
            for m in range(2, len(r)) if lo <= r[m][0] <= hi]


def rule(points, confirm):
    return [(t, "P" if all(v < SLOW_MPS for v in speeds[3 - confirm:]) else "R") for t, speeds in points]


def prompt(speeds, memory):
    if memory:
        remembered = (f"On earlier days runners came through this crossing {memory[1]} times and stopped on "
                      f"{memory[0]} of them.")
    else:
        remembered = "There is no record of earlier visits to this spot."
    return ("A running timer must count only running. Decide its state right now. "
            "Motion: the runner's speed over the last three GPS readings, oldest to newest, in metres per second: "
            f"{speeds[0]:.1f}, {speeds[1]:.1f}, {speeds[2]:.1f}. Readings are about six seconds apart. Running is about "
            "2 to 4 m/s. Standing still is below 1 m/s. One low reading on its own can be a GPS error. "
            f"Memory: {remembered} "
            "Memory only says how likely a stop is at this place. It never shows that the runner has stopped now. "
            "Only the motion readings can show that. Where stops are common, one clearly low newest reading is "
            "enough to pause. Elsewhere, wait for two low readings in a row. "
            "Reply with exactly one word: RUN or PAUSE.")


def ask(url, text, model=MODEL):
    body = dict(model=model, prompt=text, stream=False, keep_alive="10m",
                options={"temperature": 0, "seed": SEED, "num_predict": 12, "num_ctx": 2048})
    req = urllib.request.Request(url.rstrip("/") + "/api/generate", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=360) as resp:
        reply = json.load(resp)["response"].upper()
    words = [w.strip(".,:;!*\"'`()[]") for w in reply.split()]          # the first RUN or PAUSE in the reply counts
    first = next((w for w in words if w in ("RUN", "PAUSE")), None)
    return {"RUN": "R", "PAUSE": "P"}.get(first, "INVALID")


def outcome(trace, decisions):
    """Did the method pause during this visit, and how long after the runner arrived at the stop?"""
    paused = [t for t, s in decisions if s == "P"]
    if trace["kind"] == "stop":
        return dict(paused=bool(paused), delay_s=paused[0] if paused else None)
    return dict(paused=bool(paused), delay_s=None)


def paused_spans(points, confirm, backdate):
    """Replay the timer over one visit and return the (start, end) spans it would have paused.

    A reading's speed covers the time since the previous reading. Without back-dating the pause
    runs from the reading that confirmed it to the reading that showed movement again. With
    back-dating it runs from the start of the first low reading to the start of the first
    moving one, so the time spent deciding is not charged to the run.
    """
    spans, start, low_run, since = [], None, 0, None
    for k, (t, speeds) in enumerate(points):
        before = points[k - 1][0] if k else t - 6
        low = speeds[2] < SLOW_MPS
        if start is None:
            if low:
                low_run += 1
                since = before if low_run == 1 else since
                if low_run >= confirm:
                    start = since if backdate else t
            else:
                low_run = 0
        elif not low:
            spans.append((start, before if backdate else t))
            start, low_run = None, 0
    if start is not None:
        spans.append((start, points[-1][0]))
    return [(a, b) for a, b in spans if b > a]


def spread(values):
    """Five numbers for a box plot: 5th percentile, quartiles, median and 95th percentile."""
    q = statistics.quantiles(sorted(values), n=20, method="inclusive")
    return dict(p5=round(q[0], 1), q1=round(q[4], 1), median=round(q[9], 1), q3=round(q[14], 1), p95=round(q[18], 1))


def lost_from_decisions(rows, decisions_of):
    """Seconds of each stop still counted when the timer follows a list of (time, 'P' or 'R') decisions as they
    arrive, with no back-dating. Used to put the language model on the same scale as the rules."""
    lost = []
    for t in rows:
        if t["kind"] != "stop":
            continue
        spans, start, decisions = [], None, decisions_of(t)
        for when, state in decisions:
            if start is None and state == "P":
                start = when
            elif start is not None and state != "P":
                spans.append((start, when))
                start = None
        if start is not None:
            spans.append((start, decisions[-1][0]))
        lost.append(t["stop_s"] - sum(max(0, min(b, t["stop_s"]) - max(a, 0)) for a, b in spans))
    return dict(stops=len(lost), median_s=round(statistics.median(lost), 1), mean_s=round(statistics.fmean(lost), 1), spread=spread(lost))


def arrival_spans(t):
    """The timer that counts from arrival, for a crossing remembered as a stop.

    A wait count starts at the first GPS point within ZONE_M of the crossing, whatever the speed. It is kept
    only once a slow reading confirms the stop, and then covers the time from that first point until the last
    point at which the runner was still within HOLD_M of it. If the runner moves on first, the count is dropped
    and starts again; but a slow reading that comes just then, with the point before it still within ZONE_M, is
    a stop all the same, and the wait is counted from that point."""
    lo, hi = (-14, t["stop_s"] + 14) if t["kind"] == "stop" else (-21, 21)
    track = [p for p in t["track"] if lo - 8 <= p[0] <= hi]
    spans, anchor, confirmed, last = [], None, False, None
    for a, b in zip(track, track[1:]):
        if b[0] <= a[0]:
            continue
        moved, dt = math.hypot(b[1] - a[1], b[2] - a[2]), b[0] - a[0]
        slow = moved / dt < SLOW_MPS and not (dt > LATE_S and moved > HOLD_M)   # after a gap, slow also needs "still in the same place"
        if anchor is None:
            if math.hypot(a[1], a[2]) > ZONE_M:
                continue
            anchor, confirmed, last = a, False, a[0]
        if math.hypot(b[1] - anchor[1], b[2] - anchor[2]) <= HOLD_M:
            last, confirmed = b[0], confirmed or slow
        else:
            if confirmed:
                spans.append((anchor[0], last))
                anchor = None
            elif slow and math.hypot(a[1], a[2]) <= ZONE_M:
                anchor, confirmed, last = a, True, b[0]
            else:
                anchor = None
    if anchor is not None and confirmed:
        spans.append((anchor[0], last))
    return [(a, b) for a, b in spans if b > a]


def time_budget(rows, confirm_of, backdate, spans_of=None):
    """Seconds of standing still counted as running, and seconds of running wrongly removed."""
    stops = [t for t in rows if t["kind"] == "stop"]
    passes = [t for t in rows if t["kind"] == "pass"]
    standing = counted = removed_at_stops = removed_on_passes = 0.0
    each, never, paused_passes = [], 0, 0                # seconds still counted at each stop, stops never paused in time
    for t in stops + passes:
        if spans_of:
            spans = spans_of(t)
        else:
            spans = paused_spans(t["points"], confirm_of(t), backdate) if confirm_of(t) else []
        total = sum(b - a for a, b in spans)
        paused_passes += t["kind"] == "pass" and total > 0
        if t["kind"] == "stop":
            inside = sum(max(0, min(b, t["stop_s"]) - max(a, 0)) for a, b in spans)
            standing += t["stop_s"]
            counted += t["stop_s"] - inside
            each.append(t["stop_s"] - inside)
            never += inside == 0
            removed_at_stops += total - inside
        else:
            removed_on_passes += total
    return dict(standing_s_per_stop=round(standing / len(stops), 1),
                standing_counted_as_running_s_per_stop=round(counted / len(stops), 1),
                median_stop_s=statistics.median(t["stop_s"] for t in stops),
                median_counted_s_per_stop=round(statistics.median(each), 1),
                spread_counted_s_per_stop=spread(each),
                stops_not_paused_during_the_wait=never, stops_with_nothing_left=sum(1 for x in each if x <= 0),
                passes=len(passes), passes_paused=paused_passes,
                share_of_standing_still_counted=round(counted / standing, 3),
                running_removed_s_per_stop=round(removed_at_stops / len(stops), 1),
                running_removed_s_per_100_passes=round(100 * removed_on_passes / len(passes), 1),
                timer_error_s_per_100_visits=round(100 * (counted + removed_at_stops + removed_on_passes)
                                                   / (len(stops) + len(passes)), 1))


def _betacf(a, b, x):
    """Continued fraction for the incomplete beta function (Lentz's method)."""
    tiny = 1e-300
    qab, qap, qam = a + b, a + 1, a - 1
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        for aa in (m * (b - m) * x / ((qam + m2) * (a + m2)), -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))):
            d = 1.0 + aa * d
            d = 1.0 / (d if abs(d) > tiny else tiny)
            c = 1.0 + aa / c
            c = c if abs(c) > tiny else tiny
            h *= d * c
        if abs(d * c - 1.0) < 1e-12:
            break
    return h


def t_two_sided_p(t, df):
    """Two-sided p-value of Student's t."""
    x = df / (df + t * t)
    a, b = df / 2.0, 0.5
    log_front = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x) if 0 < x < 1 else None
    if log_front is None:
        return 1.0 if x >= 1 else 0.0
    front = math.exp(log_front)
    if x < (a + 1) / (a + b + 2):
        return min(1.0, front * _betacf(a, b, x) / a)
    return min(1.0, 1.0 - front * _betacf(b, a, 1 - x) / b)


def paired_t(name, pairs, unit):
    """Paired t-test over runners: one (a, b) pair per runner."""
    diffs = [a - b for a, b in pairs]
    n = len(diffs)
    mean = statistics.fmean(diffs)
    sd = statistics.stdev(diffs)
    t = mean / (sd / math.sqrt(n)) if sd else float("inf")
    return dict(comparison=name, unit=unit, runners=n, mean_a=round(statistics.fmean(a for a, _ in pairs), 3),
                mean_b=round(statistics.fmean(b for _, b in pairs), 3), mean_difference=round(mean, 3),
                t=round(t, 2), df=n - 1, p=t_two_sided_p(t, n - 1) if sd else 0.0)


def significance(rows, armed, arm_share):
    """Paired t-tests with the runner as the subject, as in a within-subjects experiment.

    Each runner contributes one value per method: the mean over that runner's stops (or passes).
    'Armed at random' is taken in expectation, so it does not depend on one random draw."""
    stops, passes = collections.defaultdict(list), collections.defaultdict(list)
    for t in rows:
        runner = t["key"].split("|")[1]
        hit = {c: bool([x for x, state in rule(t["points"], c) if state == "P"]) for c in (1, 2)}
        if t["kind"] == "stop":
            lost = lambda c, bd: t["stop_s"] - sum(max(0, min(b, t["stop_s"]) - max(a, 0))
                                                   for a, b in paused_spans(t["points"], c, bd))
            c_mem = 1 if armed(t) else 2
            mine = arrival_spans(t) if armed(t) else paused_spans(t["points"], 2, True)
            stops[runner].append(dict(
                caught_memory=hit[c_mem], caught_random=arm_share * hit[1] + (1 - arm_share) * hit[2],
                lost_plain=lost(1, False), lost_backdated=lost(1, True), lost_memory=lost(c_mem, True),
                lost_arrival=t["stop_s"] - sum(max(0, min(b, t["stop_s"]) - max(a, 0)) for a, b in mine)))
        elif t["kind"] == "pass":
            mine = arrival_spans(t) if armed(t) else paused_spans(t["points"], 2, True)
            passes[runner].append(dict(wrong_quick=hit[1], wrong_memory=hit[1 if armed(t) else 2], wrong_arrival=bool(mine)))
    mean = lambda items, key: statistics.fmean(float(i[key]) for i in items)
    per = lambda group, a, b: [(mean(v, a), mean(v, b)) for v in group.values()]
    return [
        paired_t("Share of stops caught: armed by memory vs armed at random", per(stops, "caught_memory", "caught_random"), "share"),
        paired_t("Seconds lost per stop: plain GPS pause vs back-dated on every low reading", per(stops, "lost_plain", "lost_backdated"), "s"),
        paired_t("Seconds lost per stop: plain GPS pause vs back-dated, armed by memory", per(stops, "lost_plain", "lost_memory"), "s"),
        paired_t("Share of run-throughs wrongly paused: every low reading vs armed by memory", per(passes, "wrong_quick", "wrong_memory"), "share"),
        paired_t("Seconds lost per stop: plain GPS pause vs counted from arrival, armed by memory", per(stops, "lost_plain", "lost_arrival"), "s"),
        paired_t("Share of run-throughs wrongly paused: every low reading vs counted from arrival", per(passes, "wrong_quick", "wrong_arrival"), "share"),
    ]


def summarize(sample, decisions_of):
    out = {}
    for level in ("all", "stop-heavy memory", "pass-heavy memory"):
        rows = [t for t in sample if level == "all" or t["level"] == level]
        got = {t["key"]: outcome(t, decisions_of(t)) for t in rows}
        stops = [t for t in rows if t["kind"] == "stop"]
        passes = [t for t in rows if t["kind"] == "pass"]
        slows = [t for t in rows if t["kind"] == "slow"]
        delays = [got[t["key"]]["delay_s"] for t in stops if got[t["key"]]["paused"]]
        missed = sum(not got[t["key"]]["paused"] for t in stops)
        false = sum(got[t["key"]]["paused"] for t in passes)
        out[level] = dict(
            stops=len(stops), stops_caught=len(stops) - missed,
            median_delay_s=statistics.median(delays) if delays else None,
            passes=len(passes), passes_paused=false,
            slow_passes=len(slows), slow_passes_paused=sum(got[t["key"]]["paused"] for t in slows),
            corrective_taps=missed + false, fitts_cost_s=round((missed + false) * TAP_MS / 1000, 2),
            hand_corrections_s=round((missed + false) * HAND_PAUSE_S, 1))
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--infer", action="store_true", help="ask Gemma for any prompt not yet archived")
    parser.add_argument("--url", help="Ollama API URL")
    parser.add_argument("--model", default=MODEL, help="Ollama model to ask with --infer (answers are archived per model)")
    args = parser.parse_args()

    visits = load_visits()
    first_time = lambda v: v["n_own"] == 0
    part_a = {
        "everyone's earlier visits": predictive(visits, "n_all", "s_all"),
        "the runner's own earlier visits": predictive(visits, "n_own", "s_own"),
        "other runners' earlier visits": predictive(visits, "n_other", "s_other"),
        "other runners' visits, runner's first time here": predictive(visits, "n_other", "s_other", first_time),
    }

    # Part C: visits with a track, enough history, and a stop that the GPS actually sampled
    memory = {(v["crossing"], v["runner"], v["start_unix"]): v for v in visits if v["n_all"] >= MIN_HISTORY}
    population, cells, used = [], collections.defaultdict(list), set()
    speeds = {"running through": [], "stopped": []}
    with gzip.open(HERE / "visit-traces.jsonl.gz", "rt") as f:
        for line in f:
            t = json.loads(line)
            key = (t["crossing"], t["runner"], str(t["start_unix"]))
            v = memory.get(key)
            if not v or v["kind"] != t["kind"] or key in used:
                continue
            used.add(key)
            for a, b in zip(t["track"], t["track"][1:]):       # what a speed reading looks like while running, and while stopped
                if b[0] > a[0]:
                    speed = math.hypot(b[1] - a[1], b[2] - a[2]) / (b[0] - a[0])
                    if t["kind"] == "pass" and -21 <= b[0] <= 21:
                        speeds["running through"].append(speed)
                    elif t["kind"] == "stop" and a[0] >= 0 and b[0] <= t["stop_s"]:
                        speeds["stopped"].append(speed)
            if t["kind"] == "stop" and sum(0 <= p[0] <= t["stop_s"] for p in t["track"]) < 3:
                continue                                   # the recording was paused; no readings during the stop
            share = v["s_all"] / v["n_all"]
            level = "stop-heavy memory" if share >= HIGH else "pass-heavy memory" if share <= LOW else "in between"
            t.update(key="|".join(key), level=level, memory=(v["s_all"], v["n_all"]), points=decision_points(t))
            if len(t["points"]) >= 3:
                population.append(t)
                if level != "in between":
                    cells[t["kind"], level].append(t)
    rng = random.Random(SEED)
    sample = []
    for cell in sorted(cells):
        rows = sorted(cells[cell], key=lambda t: t["key"])
        take = SAMPLE_PER_CELL if cell[0] != "slow" else SAMPLE_PER_CELL * 2 // 3
        sample.extend(rng.sample(rows, min(take, len(rows))))
    available = {f"{kind}, {level}": len(rows) for (kind, level), rows in sorted(cells.items())}

    path = HERE / "llm-answers.json"
    archive = json.loads(path.read_text()) if path.exists() else {}
    answers = archive.setdefault(MODEL, {})
    prompts = [prompt(s, m) for t in sample for _, s in t["points"] for m in (None, t["memory"])]
    # Without memory a prompt is only the last three speeds, so the same few thousand prompts cover every visit.
    everywhere = [prompt(s, None) for t in population for _, s in t["points"]]
    if args.infer:
        if not args.url:
            parser.error("--infer requires an explicit Ollama --url")
        target = archive.setdefault(args.model, {})
        todo = [p for p in dict.fromkeys(prompts + everywhere) if p not in target]
        print(f"{args.model}: {len(todo)} new prompts, {len(set(prompts + everywhere)) - len(todo)} archived", flush=True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            for n, (p, a) in enumerate(zip(todo, pool.map(lambda p: ask(args.url, p, args.model), todo)), 1):
                target[p] = a
                if n % 300 == 0:
                    path.write_text(json.dumps(archive, indent=0))
                    print(f"  {n}/{len(todo)}", flush=True)
        path.write_text(json.dumps(archive, indent=0))

    armed = lambda t: t["memory"][0] >= ARM_STOPS
    coin = random.Random(SEED + 1)
    lucky = {t["key"]: coin.random() < sum(map(armed, population)) / len(population) for t in population}

    def rules(rows):
        return {
            "Rule, two low readings": summarize(rows, lambda t: rule(t["points"], 2)),
            "Rule, one low reading": summarize(rows, lambda t: rule(t["points"], 1)),
            "Rule armed by memory": summarize(rows, lambda t: rule(t["points"], 1 if armed(t) else 2)),
            "Rule armed at random": summarize(rows, lambda t: rule(t["points"], 1 if lucky[t["key"]] else 2)),
        }

    every_visit = {name: levels["all"] for name, levels in rules(population).items()}
    tests = significance(population, armed, sum(map(armed, population)) / len(population))
    budget = {"No automatic pause": time_budget(population, lambda t: 0, False)}
    for label, confirm_of in (("Two low readings", lambda t: 2), ("One low reading", lambda t: 1),
                              ("Armed by memory", lambda t: 1 if armed(t) else 2)):
        budget[label] = time_budget(population, confirm_of, False)
        budget[label + ", back-dated"] = time_budget(population, confirm_of, True)
    budget["Counted from arrival, armed by memory"] = time_budget(
        population, None, True, spans_of=lambda t: arrival_spans(t) if armed(t) else paused_spans(t["points"], 2, True))
    # the same timer with the map alone: it counts from arrival at every mapped crossing, whether or not anyone stopped there before
    budget["Counted from arrival, every mapped crossing"] = time_budget(population, None, True, spans_of=arrival_spans)
    # Each runner on their own, as the app works on one phone: memory starts empty, a crossing is saved when the
    # timer itself pauses there, and every visit counts, the first ones too. Visits are taken in the order they
    # happened. The pooled-memory timer is scored on the same wider set of visits for comparison.
    everyone = {(v["crossing"], v["runner"], v["start_unix"]): v for v in visits}
    wide, taken = [], set()
    with gzip.open(HERE / "visit-traces.jsonl.gz", "rt") as f:
        for line in f:
            t = json.loads(line)
            key = (t["crossing"], t["runner"], str(t["start_unix"]))
            v = everyone.get(key)
            if not v or v["kind"] != t["kind"] or key in taken:
                continue
            taken.add(key)
            if t["kind"] == "stop" and sum(0 <= q[0] <= t["stop_s"] for q in t["track"]) < 3:
                continue                                   # the recording was paused; no readings during the stop
            t.update(key="|".join(key), pooled=v["s_all"] >= ARM_STOPS, points=decision_points(t))
            if len(t["points"]) >= 3:
                wide.append(t)
    wide.sort(key=lambda t: (t["runner"], t["start_unix"], t["crossing"]))
    saved, own_spans, stops_at_saved = set(), {}, 0
    for t in wide:
        place = (t["runner"], t["crossing"])
        knows = place in saved
        own_spans[t["key"]] = arrival_spans(t) if knows else paused_spans(t["points"], 2, True)
        stops_at_saved += knows and t["kind"] == "stop"
        if not knows and any(b > a for a, b in own_spans[t["key"]]):
            saved.add(place)                               # the timer paused at a mapped crossing: the app saves it
    wide_stops = sum(t["kind"] == "stop" for t in wide)
    counts = dict(visits=len(wide), stops=wide_stops, first_visits_to_a_crossing=sum(1 for t in wide if not everyone[tuple(t["key"].split("|"))]["n_all"]))
    budget["Counted from arrival, own memory, first visits included"] = dict(
        time_budget(wide, None, True, spans_of=lambda t: own_spans[t["key"]]), **counts,
        stops_at_a_crossing_already_saved=stops_at_saved, crossings_saved=len(saved))
    budget["Counted from arrival, pooled memory, first visits included"] = dict(
        time_budget(wide, None, True, spans_of=lambda t: arrival_spans(t) if t["pooled"] else paused_spans(t["points"], 2, True)),
        **counts, stops_at_a_crossing_already_saved=sum(1 for t in wide if t["pooled"] and t["kind"] == "stop"))
    # the same back-dated timer with the memory threshold moved: 0 arms every crossing, a high one arms none
    sweep = []
    for level in SWEEP:
        on = lambda t, level=level: t["memory"][0] / t["memory"][1] >= level
        sweep.append(dict(arm_at=level, visits_armed_share=round(sum(map(on, population)) / len(population), 3),
                          **time_budget(population, lambda t, on=on: 1 if on(t) else 2, True)))
    part_c = rules(sample)
    if all(p in answers for p in prompts):
        for name, use in (("Gemma 27B, no memory", False), ("Gemma 27B, with memory", True)):
            part_c[name] = summarize(sample, lambda t: [(when, answers[prompt(s, t["memory"] if use else None)])
                                                        for when, s in t["points"]])
        changed = collections.Counter()
        for t in sample:
            for _, s in t["points"]:
                a, b = answers[prompt(s, None)], answers[prompt(s, t["memory"])]
                low = sum(v < SLOW_MPS for v in s[1:])
                changed[t["level"], "readings"] += 1
                changed[t["level"], f"{a}->{b}"] += a != b
                # memory overriding motion: pausing a runner who is moving, or refusing two low readings
                changed[t["level"], "paused while both latest readings were fast"] += b == "P" and low == 0
                changed[t["level"], "kept running through two low readings"] += b == "R" and low == 2
        part_c["how memory changed Gemma's answers"] = {
            level: {k: n for (lv, k), n in sorted(changed.items()) if lv == level}
            for level in ("stop-heavy memory", "pass-heavy memory")}

    # seconds lost on the sample, so the language model can sit beside the rules and the hand estimate
    lost_sample = {"Stop length": dict(stops=sum(t["kind"] == "stop" for t in sample),
                                       median_s=statistics.median(t["stop_s"] for t in sample if t["kind"] == "stop"))}
    for name, confirm in (("Rule, one low reading", 1), ("Rule, two low readings", 2)):
        lost_sample[name] = lost_from_decisions(sample, lambda t, c=confirm: rule(t["points"], c))
    if all(p in answers for p in prompts):
        for name, use in (("Gemma 27B, no memory", False), ("Gemma 27B, with memory", True)):
            lost_sample[name] = lost_from_decisions(sample, lambda t, use=use: [
                (when, answers[prompt(s, t["memory"] if use else None)]) for when, s in t["points"]])

    # every language model whose answers are archived, on the same sample and the same scale
    models = {}
    for name, got in archive.items():
        if not all(p in got for p in prompts):
            continue
        models[name] = dict(invalid_answers=sum(got[p] == "INVALID" for p in set(prompts)), distinct_prompts=len(set(prompts)))
        for label, use in (("no memory", False), ("with memory", True)):
            decide = lambda t, use=use, got=got: [(when, got[prompt(s, t["memory"] if use else None)]) for when, s in t["points"]]
            scored = summarize(sample, decide)["all"]
            models[name][label] = dict(lost_from_decisions(sample, decide), stops_caught=scored["stops_caught"],
                                       passes_paused=scored["passes_paused"], passes=scored["passes"])

    # the timer that counts from arrival, on the same sample, scored the same way: did it pause at all during the visit?
    mine_of = lambda t: arrival_spans(t) if armed(t) else paused_spans(t["points"], 2, True)
    arrival_sample = dict(stops=sum(t["kind"] == "stop" for t in sample), stops_caught=sum(bool(mine_of(t)) for t in sample if t["kind"] == "stop"),
                          passes=sum(t["kind"] == "pass" for t in sample), passes_paused=sum(bool(mine_of(t)) for t in sample if t["kind"] == "pass"))

    # The same test on every visit, for each model that has answered every no-memory prompt: seconds lost at all
    # the stops, and both kinds of error. The rules and the timer are counted the same way beside them.
    counted = lambda rows, paused_of: dict(
        stops=sum(t["kind"] == "stop" for t in rows), stops_caught=sum(bool(paused_of(t)) for t in rows if t["kind"] == "stop"),
        passes=sum(t["kind"] == "pass" for t in rows), passes_paused=sum(bool(paused_of(t)) for t in rows if t["kind"] == "pass"))
    models_all = {}
    for name, got in archive.items():
        if not all(p in got for p in everywhere):
            continue
        decide = lambda t, got=got: [(when, got[prompt(s, None)]) for when, s in t["points"]]
        scored = summarize(population, decide)["all"]
        models_all[name] = dict(lost_from_decisions(population, decide), stops_caught=scored["stops_caught"],
                                passes=scored["passes"], passes_paused=scored["passes_paused"],
                                invalid_answers=sum(got[p] == "INVALID" for p in set(everywhere)), distinct_prompts=len(set(everywhere)))
    errors_all = {
        "Plain GPS pause": counted(population, lambda t: paused_spans(t["points"], 1, False)),      # the same pauses as in the time budget
        "Back-dated GPS pause": counted(population, lambda t: paused_spans(t["points"], 1, True)),
        "Counted from arrival, armed by memory": counted(population, lambda t: arrival_spans(t) if armed(t) else paused_spans(t["points"], 2, True)),
    }

    # a GPS pause that is back-dated after one slow reading, with no memory, scored on the sample in the same way
    quick_of = lambda t: paused_spans(t["points"], 1, True)
    backdated_sample = dict(stops=arrival_sample["stops"], stops_caught=sum(bool(quick_of(t)) for t in sample if t["kind"] == "stop"),
                            passes=arrival_sample["passes"], passes_paused=sum(bool(quick_of(t)) for t in sample if t["kind"] == "pass"))

    hand = dict(initial_act_s=INITIAL_ACT_S, unlock_tap_s=round(TAP_MS / 1000, 3), mental_act_s=MENTAL_ACT_S,
                pause_tap_s=round(TAP_MS / 1000, 3), one_pause_by_hand_s=round(HAND_PAUSE_S, 2),
                resume_with_phone_in_hand_s=round(HAND_RESUME_IN_HAND_S, 2),
                handling_per_stop_phone_pocketed_s=round(2 * HAND_PAUSE_S, 1),
                # what the timer still counts when pausing by hand: the seconds before the pause lands
                counted_per_stop_s=round(HAND_PAUSE_S, 2),
                counted_per_stop_quartiles_s=[round(q + HAND_PAUSE_S - INITIAL_ACT_S, 2) for q in INITIAL_ACT_QUARTILES_S],
                handling_per_stop_phone_in_hand_s=round(HAND_PAUSE_S + HAND_RESUME_IN_HAND_S, 1))
    summary = dict(hand_pause_model=hand, constants=dict(min_history=MIN_HISTORY, arm_stops=ARM_STOPS, slow_mps=SLOW_MPS, zone_m=ZONE_M, hold_m=HOLD_M, stop_heavy=HIGH,
                                  pass_heavy=LOW, tap_ms=TAP_MS, seed=SEED),
                   part_a_memory_predicts_stops=part_a,
                   part_c_rules_on_every_visit=dict(visits=len(population), armed_share=round(
                       sum(map(armed, population)) / len(population), 3), methods=every_visit),
                   part_b_speed_readings={name: dict(readings=len(v), share_under_slow=round(sum(x < SLOW_MPS for x in v) / len(v), 3),
                                                           share_2_mps_or_more=round(sum(x >= 2 for x in v) / len(v), 3),
                                                           median_mps=round(statistics.median(v), 2)) for name, v in speeds.items()},
                   part_d_time_still_counted=budget,
                   part_d_threshold_sweep_back_dated=sweep,
                   part_e_paired_t_tests_across_runners=tests,
                   part_c_sample=dict(visits=len(sample), distinct_prompts=len(set(prompts)), available=available),
                   part_c_pause_decisions_on_sample=part_c,
                   part_c_seconds_lost_on_sample=lost_sample,
                   part_c_language_models=models,
                   part_c_arrival_timer_on_sample=arrival_sample,
                   part_c_backdated_rule_on_sample=backdated_sample,
                   part_c_language_models_on_every_visit=models_all,
                   part_c_errors_on_every_visit=errors_all)
    (HERE / "memory-summary.json").write_text(json.dumps(summary, indent=2) + "\n")

    print(f"Pausing by hand: {hand['one_pause_by_hand_s']} s; handling per stop {hand['handling_per_stop_phone_pocketed_s']} s "
          f"(phone pocketed) or {hand['handling_per_stop_phone_in_hand_s']} s (phone in hand)")
    for name, a in part_a.items():
        print(f"\nMemory = {name}: {a['visits']} visits, {a['stops']} stops ({a['base_stop_share']:.1%}), AUC {a['auc']}")
        print("   stop share by remembered stop share: " + "; ".join(
            f"{k} -> {v['stop_share']:.1%} (n={v['visits']})" for k, v in a["stop_share_by_memory"].items() if v["visits"]))
        m = a["armed_at_memory"]
        print(f"   armed after {m['level']}: {m['visits_armed_share']:.1%} of visits, covers "
              f"{m['stops_covered_share']:.1%} of stops; stop share {m['stop_share_when_armed']:.1%} armed vs "
              f"{m['stop_share_when_not']:.1%} not")
        print("   stops covered by arming the " + ", ".join(f"{k}: {v:.0%}" for k, v in a["stops_covered_by_arming"].items()))
    print(f"\nPart C, rules on every eligible visit ({len(population)}):")
    for name, s in every_visit.items():
        print(f"  {name}: stops {s['stops_caught']}/{s['stops']} caught ({s['stops_caught'] / s['stops']:.0%}), "
              f"passes paused {s['passes_paused']}/{s['passes']} ({s['passes_paused'] / s['passes']:.1%}), "
              f"slow passes paused {s['slow_passes_paused']}/{s['slow_passes']}")
    print("\nPart D, waiting time still counted as running (per stop) and running time wrongly removed:")
    for name, b in budget.items():
        print(f"  {name}: {b['standing_counted_as_running_s_per_stop']} s of {b['standing_s_per_stop']} s standing still "
              f"counted ({b['share_of_standing_still_counted']:.0%}); running removed {b['running_removed_s_per_stop']} s per stop, "
              f"{b['running_removed_s_per_100_passes']} s per 100 passes; total error {b['timer_error_s_per_100_visits']} s per 100 visits")
    print("\nPart D, back-dated timer as the memory threshold moves:")
    for b in sweep:
        print(f"  armed at >= {b['arm_at']:.0%} ({b['visits_armed_share']:.0%} of visits): "
              f"{b['standing_counted_as_running_s_per_stop']} s of each stop counted, "
              f"{b['running_removed_s_per_100_passes']} s removed per 100 passes, total error "
              f"{b['timer_error_s_per_100_visits']} s per 100 visits")
    print("\nPart E, paired t-tests with the runner as the subject:")
    for x in tests:
        print(f"  {x['comparison']}: {x['mean_a']} vs {x['mean_b']} ({x['unit']}), n = {x['runners']} runners, "
              f"t({x['df']}) = {x['t']}, p = {x['p']:.2g}")
    print(f"\nPart C sample: {len(sample)} visits, {len(set(prompts))} distinct prompts; available {available}")
    for name, levels in part_c.items():
        if name.startswith("how"):
            print(name, json.dumps(levels))
            continue
        for level, s in levels.items():
            print(f"  {name} [{level}]: stops {s['stops_caught']}/{s['stops']} caught, median delay {s['median_delay_s']} s; "
                  f"passes paused {s['passes_paused']}/{s['passes']}; slow passes paused "
                  f"{s['slow_passes_paused']}/{s['slow_passes']}; {s['fitts_cost_s']} s Fitts")


if __name__ == "__main__":
    main()
