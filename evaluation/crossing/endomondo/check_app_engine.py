"""Check that the app's timer rule (timer/engine.js) makes the same pauses as the test bench on the recorded visits.

    python3 check_app_engine.py

Replays every tested visit twice: once with the bench (memory_test.py) and once with the app's rule, run by Node.
Prints how many visits get identical pauses and the headline figures from each, and writes them to app-check.json.
Needs the local data files and Node.
"""
import collections
import gzip
import json
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import memory_test as mt

visits = mt.load_visits()
by_key = {(v["crossing"], v["runner"], v["start_unix"]): v for v in visits if v["n_all"] >= mt.MIN_HISTORY}
tested, used = [], set()
with gzip.open(HERE / "visit-traces.jsonl.gz", "rt") as f:
    for line in f:
        t = json.loads(line)
        key = (t["crossing"], t["runner"], str(t["start_unix"]))
        v = by_key.get(key)
        if not v or v["kind"] != t["kind"] or key in used:
            continue
        used.add(key)
        if t["kind"] == "stop" and sum(0 <= p[0] <= t["stop_s"] for p in t["track"]) < 3:
            continue
        t.update(saved=v["s_all"] >= mt.ARM_STOPS, points=mt.decision_points(t))
        if len(t["points"]) >= 3:
            tested.append(t)


def window(t):
    lo, hi = (-14, t["stop_s"] + 14) if t["kind"] == "stop" else (-21, 21)
    return [p for p in t["track"] if lo - 8 <= p[0] <= hi]


bench = [mt.arrival_spans(t) if t["saved"] else mt.paused_spans(t["points"], 2, True) for t in tested]
with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tmp:
    json.dump([dict(saved=t["saved"], track=window(t)) for t in tested], tmp)
app = json.loads(subprocess.run(["node", str(HERE.parents[2] / "timer" / "check_engine.cjs"), tmp.name],
                                check=True, capture_output=True, text=True).stdout)
Path(tmp.name).unlink()
modes = [{s[2] for s in spans} for spans in app]            # which kind of pause the app made on each visit
app = [[s[:2] for s in spans] for spans in app]


def score(all_spans):
    left, wrong, passes = [], 0, 0
    for t, spans in zip(tested, all_spans):
        if t["kind"] == "stop":
            left.append(t["stop_s"] - sum(max(0, min(b, t["stop_s"]) - max(a, 0)) for a, b in spans))
        elif t["kind"] == "pass":
            passes += 1
            wrong += sum(b - a for a, b in spans) > 0
    return dict(median_s=statistics.median(left), mean_s=round(statistics.mean(left), 1), stops=len(left),
                passes=passes, passes_paused=wrong)


def line(r):
    return (f"median {r['median_s']:g} s, average {r['mean_s']} s left per stop over {r['stops']} stops; "
            f"{r['passes_paused']} of {r['passes']:,} run-throughs paused by mistake ({100 * r['passes_paused'] / r['passes']:.1f}%)")


same, elsewhere = collections.Counter(), 0
for t, a, b, m in zip(tested, bench, app, modes):
    equal = [list(map(float, s)) for s in a] == [list(map(float, s)) for s in b]
    same[t["saved"], equal] += 1
    elsewhere += t["saved"] and not equal and "ordinary" in m
saved, new = same[True, True] + same[True, False], same[False, True] + same[False, False]
out = dict(visits=len(tested),
           saved=dict(visits=saved, identical=same[True, True], differ_by_an_ordinary_pause_elsewhere=elsewhere),
           not_saved=dict(visits=new, identical=same[False, True]),
           bench=score(bench), app=score(app))
(HERE / "app-check.json").write_text(json.dumps(out, indent=1) + "\n")
print(f"{len(tested):,} visits replayed")
print(f"at saved crossings: identical pauses on {same[True, True]:,} of {saved:,} visits ({100 * same[True, True] / saved:.1f}%)")
print(f"  of the {same[True, False]} that differ, {elsewhere} are ordinary pauses the app makes away from the saved spot, which the bench does not replay")
print(f"at crossings not saved yet: identical pauses on {same[False, True]:,} of {new:,} visits ({100 * same[False, True] / new:.1f}%)")
print("bench:", line(out["bench"]))
print("app:  ", line(out["app"]))

# The bench rounds every speed to the nearest 0.5 m/s before the 1 m/s test, because those are the numbers the language
# model was shown. A reading of 0.75 to 1 m/s therefore counts as moving in the bench and as slow in the app. This
# replays the bench's own GPS rules with and without the rounding, to show what it changes.
def exact_points(t):
    r = mt.readings(t["track"])
    lo, hi = (-14, t["stop_s"] + 14) if t["kind"] == "stop" else (-21, 21)
    return [(r[m][0], [r[m - 2][1], r[m - 1][1], r[m][1]]) for m in range(2, len(r)) if lo <= r[m][0] <= hi]


exact = [exact_points(t) for t in tested]
out["speed_rounding"] = {}
for name, spans_of in (("Plain GPS pause", lambda t, pts: mt.paused_spans(pts, 1, False)),
                       ("Back-dated GPS pause", lambda t, pts: mt.paused_spans(pts, 1, True)),
                       ("Crossing-memory pause", lambda t, pts: mt.arrival_spans(t) if t["saved"] else mt.paused_spans(pts, 2, True))):
    rounded, plain = score([spans_of(t, t["points"]) for t in tested]), score([spans_of(t, pts) for t, pts in zip(tested, exact)])
    out["speed_rounding"][name] = dict(rounded_to_half=rounded, not_rounded=plain)
    print(f"speeds rounded, {name}: {line(rounded)}")
    print(f"   not rounded, {name}: {line(plain)}")

# The app lets a saved crossing fade while its timer paused on too small a share of the last visits. A faded crossing is
# handled as a place that is not saved, so the line comes from the map benchmark, at crossings a runner's timer had
# already saved (map_benchmark.py writes the figures under "fading"; run it first). The app's figures must be those.
import math
F = json.loads((HERE / "map-benchmark.json").read_text())["fading"]
K = json.loads(subprocess.run(["node", "-e", "console.log(JSON.stringify(require(process.argv[1]).K))", str(HERE.parents[2] / "timer" / "engine.js")],
                              check=True, capture_output=True, text=True).stdout)
print(f"fading rule: the benchmark puts break-even at {F['break_even_share_of_stops']:.4f} of visits being real stops, which shows as a pause on "
      f"{F['break_even_share_of_visits_with_a_pause']:.4f} of visits; the app uses {K['FADE_SHARE']:.4f} on the last {K['FADE_VISITS']} visits")
assert (abs(K["WRONGLY_REMOVED_S"] - F["wrongly_removed_s_per_run_through"]) < 5e-4 and abs(K["SAVED_S"] - F["saved_s_per_stop"]) < 5e-3
        and abs(K["PAUSED_AT_STOPS"] - F["timer_paused_at_stops"]) < 5e-4 and abs(K["PAUSED_AT_PASSES"] - F["timer_paused_at_run_throughs"]) < 5e-4
        and abs(K["FADE_SHARE"] - F["break_even_share_of_visits_with_a_pause"]) < 5e-4
        and K["FADE_VISITS"] == math.ceil(1 / K["FADE_SHARE"]) == F["judged_on_visits"]), "the app's fading figures no longer match the benchmark"
out["fading"] = dict(share_of_visits_with_a_pause=round(K["FADE_SHARE"], 4), judged_on_last_visits=K["FADE_VISITS"], from_benchmark=F)
(HERE / "app-check.json").write_text(json.dumps(out, indent=1) + "\n")
