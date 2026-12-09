"""Is the own-memory row of the map benchmark what the app's code does?

    python3 check_map_engine.py out          # needs Node and out/map-visits-NN.jsonl.gz

map_benchmark.py scores the app's rule as written again in Python. This replays the same visits, with the same memory
(each runner's own, saved when their timer pauses at a mapped crossing), through the app's own rule, timer/engine.js,
and compares the pauses. Fading and the overrule buttons are not part of either. Writes out/map-engine-check.json and
copies the summary into map-engine-check.json next to this file.
"""
import collections
import gzip
import json
import os
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

import map_benchmark as mb
import memory_test as mt

HERE = Path(__file__).resolve().parent


def cases(path, nodes_of):
    by_crossing, seen = collections.defaultdict(list), set()
    with gzip.open(path, "rt") as f:
        for line in f:
            v = json.loads(line)
            key = (v["crossing"], v["runner"], v["start_unix"], v.get("t", 0))
            if key not in seen:
                seen.add(key)
                by_crossing[v["crossing"]].append(v)
    out = []
    for crossing, visits in by_crossing.items():
        nodes = nodes_of[crossing]
        visits.sort(key=lambda v: (v["start_unix"], v["runner"], v.get("t", 0)))
        own = collections.defaultdict(list)
        for v in visits:
            lo, hi = (-14, v["stop_s"] + 14) if v["kind"] == "stop" else (-21, 21)
            track = [p for p in v["track"] if lo - 8 <= p[0] <= hi]
            mine = own[v["runner"]]
            if len(track) < 2:
                continue
            known = mine + nodes if mine else mine           # a saved crossing is its spots and the junction's signals
            spans, new = mb.timer(track, known, nodes)
            scored = (v["kind"] != "slow" and len(mt.decision_points(v)) >= 3
                      and not (v["kind"] == "stop" and sum(0 <= p[0] <= v["stop_s"] for p in v["track"]) < 3))
            out.append(dict(saved=[list(m) for m in known], nodes=[list(n) for n in nodes], track=track, bench=spans,
                            kind=v["kind"], stop_s=v["stop_s"], scored=scored))
            if new and not mb.near((0, *new), mine, mb.ZONE):
                mine.append(new)
    return out


def score(rows, key):
    left, wrong, passes, never = [], 0, 0, 0
    for c in rows:
        spans = c[key]
        if c["kind"] == "stop":
            inside = sum(max(0, min(b, c["stop_s"]) - max(a, 0)) for a, b in spans)
            left.append(c["stop_s"] - inside)
            never += inside == 0
        else:
            passes += 1
            wrong += sum(b - a for a, b in spans) > 0
    return dict(stops=len(left), passes=passes, median_s=statistics.median(left), mean_s=round(statistics.mean(left), 1),
                stops_never_paused=never, passes_paused=wrong)


def main(out):
    listed = json.load(open(os.path.join(out, "map-crossings.json")))
    nodes_of = {c["id"]: [tuple(n) for n in c["nodes"]] for c in listed["crossings"]}
    same = total = 0
    scored = []
    for name in sorted(f for f in os.listdir(out) if f.startswith("map-visits-") and f.endswith(".jsonl.gz")):
        rows = cases(os.path.join(out, name), nodes_of)
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tmp:
            json.dump([dict(saved=c["saved"], nodes=c["nodes"], track=c["track"]) for c in rows], tmp)
        app = json.loads(subprocess.run(["node", str(HERE.parents[2] / "timer" / "check_engine.cjs"), tmp.name],
                                        check=True, capture_output=True, text=True).stdout)
        Path(tmp.name).unlink()
        for c, spans in zip(rows, app):
            c["app"] = [s[:2] for s in spans]
            total += 1
            same += [list(map(float, s)) for s in c["app"]] == [list(map(float, s)) for s in c["bench"]]
            if c["scored"]:
                scored.append(c)
    result = dict(visits=total, identical=same, scored_visits=len(scored), bench=score(scored, "bench"), app=score(scored, "app"))
    for path in (os.path.join(out, "map-engine-check.json"), HERE / "map-engine-check.json"):
        Path(path).write_text(json.dumps(result, indent=1) + "\n")
    print(f"own memory, map benchmark: identical pauses on {same:,} of {total:,} visits ({100 * same / total:.1f}%)")
    for who in ("bench", "app"):
        r = result[who]
        print(f"{who:5s}: median {r['median_s']:g} s, average {r['mean_s']} s over {r['stops']:,} stops, never paused {r['stops_never_paused']:,}; "
              f"{r['passes_paused']:,} of {r['passes']:,} run-throughs paused by mistake")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(HERE / "out"))
