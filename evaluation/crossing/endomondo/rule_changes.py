"""Why the first version of the timer missed stops at crossings it had saved, and what two changes to the rule do.

    python3 rule_changes.py out          # needs out/map-visits-NN.jsonl.gz from scan_map.py

The first version of the rule kept a count at a saved crossing only if a slow reading came while the runner was still
within HOLD of the point of arrival, and it saved one spot per crossing: where the runner had stopped. On the map
benchmark, with each runner's own memory, it never paused at about one stop in ten at crossings already saved. This
script sorts those stops by cause, and then scores the timer with and without the two changes that the causes suggest:
  slow reading always pauses   at a saved crossing a slow reading pauses even if the runner has drifted HOLD from
                               where they arrived; the wait is then counted from the reading before
  whole junction               a saved crossing is the spot together with every signal of that junction on the map
The rule with both is the one in timer/engine.js and map_benchmark.py; the script checks that its own copy with both
switches on makes the same pauses as map_benchmark.timer. The changes were chosen by looking at this same data, so the
gain measured here is not an independent test. Writes rule-changes.json next to this file. Standard library only.
"""
import collections
import gzip
import itertools
import json
import math
import os
import statistics
import sys
from pathlib import Path

import map_benchmark as mb
import memory_test as mt

HERE = Path(__file__).resolve().parent
SLOW, ZONE, HOLD, LATE, MAP_M = mb.SLOW, mb.ZONE, mb.HOLD, mb.LATE, mb.MAP_M
dist, near = mb.dist, mb.near


def timer(track, saved, nodes, always, junction):
    """map_benchmark.timer with its two later rules behind switches."""
    saved = list(saved)
    spans, anchor, pause, low, since, asked, new = [], None, None, 0, None, None, None

    def arrive(p):
        nonlocal anchor, low, asked
        if saved and near(p, saved, ZONE):
            anchor, low, asked = [p[0], p, False, p[0]], 0, None

    prev = track[0]
    arrive(prev)
    for q in track[1:]:
        dt = q[0] - prev[0]
        if dt <= 0:
            continue
        moved = dist(prev, q)
        slow, before = moved / dt < SLOW and not (dt > LATE and moved > HOLD), prev[0]
        if anchor:
            if dist(q, anchor[1]) <= HOLD:
                anchor[3] = q[0]
                anchor[2] = anchor[2] or slow
            elif anchor[2]:
                spans.append((anchor[0], anchor[3]))
                anchor = None
                arrive(q)
            elif always and slow and near(prev, saved, ZONE):
                anchor = [prev[0], prev, True, q[0]]
            else:
                anchor = None
                arrive(q)
        elif pause is not None:
            if not slow:
                spans.append((pause, before))
                pause, low, asked = None, 0, None
                arrive(q)
        else:
            if slow:
                low += 1
                if low == 1:
                    since = before
                if low >= 2 and (asked is None or (not asked[1] and dist(asked[0], q) > HOLD)):
                    ok = near(q, nodes, MAP_M)
                    asked = (q, ok)
                    if ok:
                        pause = since
                        saved.append((q[1], q[2]))
                        if junction:
                            saved.extend(nodes)
                        new = new or (q[1], q[2])
            else:
                low, asked = 0, None
            if pause is None:
                arrive(q)
        prev = q
    if anchor and anchor[2]:
        spans.append((anchor[0], anchor[3]))
    elif pause is not None:
        spans.append((pause, prev[0]))
    return [(a, b) for a, b in spans if b > a], new


VARIANTS = {"first version": (False, False), "a slow reading always pauses": (True, False),
            "whole junction": (False, True), "both changes": (True, True)}


def cause(v, track, had, nodes):
    """Why the first version never paused during this stop."""
    slow = []
    for a, b in zip(track, track[1:]):
        dt = b[0] - a[0]
        if dt > 0 and 0 < b[0] <= v["stop_s"] + 6:
            d = dist(a, b)
            slow.append(d / dt < SLOW and not (dt > LATE and d > HOLD))
    longest = max((sum(1 for _ in g) for k, g in itertools.groupby(slow) if k), default=0)
    away = min(math.hypot(v["at"][0] - x, v["at"][1] - y) for x, y in had)
    if not any(slow):
        return "no reading during the stop was under 1 m/s"
    if away > ZONE:
        return "at another corner, over 30 m from the saved spot, and not two slow readings in a row"
    return "the slow reading came after the runner had drifted over 12 m from where they arrived"


def main(out):
    listed = json.load(open(os.path.join(out, "map-crossings.json")))
    nodes_of = {c["id"]: [tuple(n) for n in c["nodes"]] for c in listed["crossings"]}
    rows = {(m, k, part): mb.blank() for m in ("own memory", "pooled memory") for k in VARIANTS for part in ("all visits", "crossings already saved")}
    causes, same, compared = collections.Counter(), 0, 0
    inside = lambda spans, v: sum(max(0, min(b, v["stop_s"]) - max(a, 0)) for a, b in spans)
    for name in sorted(f for f in os.listdir(out) if f.startswith("map-visits-") and f.endswith(".jsonl.gz")):
        by, seen = collections.defaultdict(list), set()
        with gzip.open(os.path.join(out, name), "rt") as f:
            for line in f:
                v = json.loads(line)
                key = (v["crossing"], v["runner"], v["start_unix"], v.get("t", 0))
                if key not in seen:
                    seen.add(key)
                    by[v["crossing"]].append(v)
        for crossing, visits in by.items():
            nodes = nodes_of[crossing]
            visits.sort(key=lambda v: (v["start_unix"], v["runner"], v.get("t", 0)))
            quiet = not any(v["kind"] == "stop" for v in visits)
            own = {k: collections.defaultdict(list) for k in VARIANTS}
            pooled, today, day = [], [], None
            for v in visits:
                if v["date"] != day:
                    for at in today:
                        if not near((0, *at), pooled, ZONE):
                            pooled.append(tuple(at))
                    today, day = [], v["date"]
                if v["kind"] == "stop":
                    today.append(v["at"])
                lo, hi = (-14, v["stop_s"] + 14) if v["kind"] == "stop" else (-21, 21)
                track = [p for p in v["track"] if lo - 8 <= p[0] <= hi]
                scored = (v["kind"] != "slow" and len(mt.decision_points(v)) >= 3
                          and not (v["kind"] == "stop" and sum(0 <= p[0] <= v["stop_s"] for p in v["track"]) < 3))
                had = list(own["first version"][v["runner"]])    # "already saved" means the same visits for every version
                for k, (always, junction) in VARIANTS.items():
                    mine = own[k][v["runner"]]
                    known = (mine + nodes) if (junction and mine) else mine
                    spans, new = timer(track, known, nodes, always, junction) if len(track) >= 2 else ([], None)
                    if k == "both changes" and len(track) >= 2:
                        compared += 1
                        same += spans == mb.timer(track, known, nodes)[0]
                    if new and not near((0, *new), mine, ZONE):
                        mine.append(new)
                    pool = (pooled + nodes) if (junction and pooled) else pooled
                    shared = timer(track, pool, nodes, always, junction)[0] if len(track) >= 2 else []
                    if not scored:
                        continue
                    for m, sp in (("own memory", spans), ("pooled memory", shared)):
                        mb.add(rows[m, k, "all visits"], v, sp, quiet)
                        if had:
                            mb.add(rows[m, k, "crossings already saved"], v, sp, quiet)
                    if k == "first version" and had and v["kind"] == "stop" and inside(spans, v) == 0:
                        causes[cause(v, track, had, nodes)] += 1
    assert same == compared, f"this script's rule with both changes differs from map_benchmark.timer on {compared - same} visits"
    table = {}
    for (m, k, part), r in rows.items():
        e = r["each"]
        table.setdefault(part, {}).setdefault(m, {})[k] = dict(
            stops=len(e), passes=r["passes"], median_counted_s_per_stop=statistics.median(e), standing_counted_as_running_s_per_stop=round(sum(e) / len(e), 1),
            stops_never_paused=r["never"], passes_paused=r["passes_paused"], running_removed_s_per_100_passes=round(100 * r["removed_on_passes"] / r["passes"], 1),
            timing_error_s=round(sum(e) + r["removed_at_stops"] + r["removed_on_passes"]))
    first = table["crossings already saved"]["own memory"]["first version"]
    result = dict(stops_at_a_crossing_already_saved=first["stops"], never_paused_by_the_first_version=first["stops_never_paused"],
                  why=dict(causes.most_common()), rule=table, visits_checked_against_map_benchmark=compared)
    (HERE / "rule-changes.json").write_text(json.dumps(result, indent=1) + "\n")
    print(f"stops at a crossing already saved: {first['stops']:,}; the first version never paused at {first['stops_never_paused']}")
    for why, n in causes.most_common():
        print(f"  {n:4d}  {why}")
    for part, by_memory in table.items():
        print(part)
        for m, by_rule in by_memory.items():
            for k, r in by_rule.items():
                print(f"  {m:14s} {k:30s} median {r['median_counted_s_per_stop']:4.1f}  mean {r['standing_counted_as_running_s_per_stop']:5.1f}  never {r['stops_never_paused']:4d} of {r['stops']}  "
                      f"wrong {r['passes_paused']:5d} of {r['passes']}  total {r['timing_error_s']:6d} s")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(HERE / "out"))
