"""Stop-independent benchmark: every way of pausing, on visits to crossings taken from the map.

    python3 map_benchmark.py out            # reads out/map-crossings.json and out/map-visits-NN.jsonl.gz

The main bench (memory_test.py) only knows crossings where at least three runs stopped. Here the crossings come from
OpenStreetMap (scan_map.py), so most of them are places where nobody ever stops, and every visit counts, the first
ones too. That is the setting in which memory has something to do: it leaves alone the crossings people run through.

The crossing timers are the app's rule (timer/engine.js) written again in Python: at a saved place the wait is counted
from arrival and kept once a reading is slow (if the runner has drifted from where they arrived, from the reading
before the slow one); anywhere else the second slow reading in a row pauses only if the map shows traffic lights
within MAP_M. A saved crossing is the spot of the stop together with that junction's signals. They differ only in
what is saved:
  pooled memory     the crossings where any runner stopped on an earlier day
  own memory        the crossings where this runner's own timer paused before
  map alone         every signal node on the map, with no memory
  no memory         nothing: only the second slow reading at a mapped crossing
The GPS pauses are the same functions as in the main bench, but every way of pausing here reads speed the same way:
not rounded, and after a gap of more than LATE seconds a reading is slow only if the runner is also within HOLD of
the last position. (The main bench rounds speeds to 0.5 m/s; the GPS pauses scored that way are written out as well,
under gps_pauses_with_speeds_rounded.) Every encounter of a run with a crossing is its own visit, in the order they
happened. Writes out/map-benchmark.json and the same summary as map-benchmark.json next to this file, which is what
check_app_engine.py, the report and the presenter notes read. Standard library only.
"""
import collections
import gzip
import json
import math
import multiprocessing
import os
import statistics
import sys

import memory_test as mt
from scan import MAP_M

SLOW, ZONE, HOLD = mt.SLOW_MPS, mt.ZONE_M, mt.HOLD_M
LATE = 12                                                    # engine.js LATE_S: after a longer gap, slow also needs "still in the same place"
RULES = ("Timer left running", "Plain GPS pause", "Back-dated GPS pause, no memory", "Crossing timer, no memory",
         "Crossing-memory pause, own memory", "Crossing-memory pause, pooled memory", "Crossing timer, map alone")


def dist(a, b):
    return math.hypot(a[1] - b[1], a[2] - b[2])


def near(p, places, limit):
    return any(math.hypot(p[1] - x, p[2] - y) <= limit for x, y in places)


def timer(track, saved, nodes):
    """The app's rule over one visit. Returns the paused spans and the place it would newly save, if any."""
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
                anchor[2] = anchor[2] or slow                # kept once a reading is slow
            else:
                if anchor[2]:
                    spans.append((anchor[0], anchor[3]))
                    anchor = None
                    arrive(q)
                elif slow and near(prev, saved, ZONE):       # drifted from where I arrived, but stopped here all the same
                    anchor = [prev[0], prev, True, q[0]]
                else:
                    anchor = None
                    arrive(q)
        elif pause is not None:                              # paused at a crossing that was not saved when I stopped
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
                    ok = near(q, nodes, MAP_M)               # the map shows traffic lights here
                    asked = (q, ok)
                    if ok:
                        pause = since
                        saved.append((q[1], q[2]))           # the app saves the spot where I stand ...
                        saved.extend(nodes)                  # ... and the signals of that junction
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


def readings(v):
    """What the GPS pauses see of one visit: mt.decision_points, with each speed read as the crossing timers read it."""
    r = []
    for a, b in zip(v["track"], v["track"][1:]):
        dt = b[0] - a[0]
        if dt > 0:
            moved = dist(a, b)
            r.append((b[0], SLOW if dt > LATE and moved > HOLD else moved / dt))
    lo, hi = (-14, v["stop_s"] + 14) if v["kind"] == "stop" else (-21, 21)
    return [(r[m][0], [r[m - 2][1], r[m - 1][1], r[m][1]]) for m in range(2, len(r)) if lo <= r[m][0] <= hi]


GPS = ("Plain GPS pause", "Back-dated GPS pause, no memory")


def blank():
    return dict(each=[], never=0, standing=0.0, removed_at_stops=0.0, removed_on_passes=0.0, passes=0, passes_paused=0,
                passes_where_nobody_stops=0, passes_paused_where_nobody_stops=0, removed_where_nobody_stops=0.0,
                slow=0, slow_paused=0, slow_removed=0.0, stops_paused=0, passes_with_a_pause=0)


def add(row, v, spans, quiet):
    total = sum(b - a for a, b in spans)
    # A second taken off inside any recorded stop of this run is waiting taken off, not running: runs sometimes stop
    # twice within a few seconds, and the track of one visit then holds the other stop as well.
    waiting = sum(max(0, min(b, d) - max(a, c)) for a, b in spans for c, d in v.get("waits") or ([[0, v["stop_s"]]] if v["kind"] == "stop" else []))
    if v["kind"] == "stop":
        inside = sum(max(0, min(b, v["stop_s"]) - max(a, 0)) for a, b in spans)
        row["each"].append(v["stop_s"] - inside)
        row["never"] += inside == 0
        row["stops_paused"] += total > 0                     # the timer paused at all on this visit: what the app logs as a stop
        row["standing"] += v["stop_s"]
        row["removed_at_stops"] += total - waiting
    else:
        wrong = total - waiting
        row["passes"] += 1
        row["passes_paused"] += wrong > 0
        row["passes_with_a_pause"] += total > 0
        row["removed_on_passes"] += wrong
        if quiet:                                            # a crossing where no run in the data ever stopped
            row["passes_where_nobody_stops"] += 1
            row["passes_paused_where_nobody_stops"] += wrong > 0
            row["removed_where_nobody_stops"] += wrong


def score_shard(args):
    path, nodes_of = args
    by_crossing, seen, repeats = collections.defaultdict(list), set(), 0
    with gzip.open(path, "rt") as f:
        for line in f:
            v = json.loads(line)
            key = (v["crossing"], v["runner"], v["start_unix"], v.get("t", 0))
            if key in seen:                                  # the source holds some workouts twice: a visit counts once
                repeats += 1
                continue
            seen.add(key)
            by_crossing[v["crossing"]].append(v)
    rows = {name: blank() for name in RULES}
    later = {name: blank() for name in RULES}                # the same, on visits to a crossing this runner's timer had already saved
    rounded = {name: blank() for name in GPS}                # the GPS pauses with speeds rounded to 0.5 m/s, as the main bench scores them
    facts = collections.Counter(repeated_visits_left_out=repeats)
    for crossing, visits in by_crossing.items():
        nodes = nodes_of[crossing]
        visits.sort(key=lambda v: (v["start_unix"], v["runner"], v.get("t", 0)))
        quiet = not any(v["kind"] == "stop" for v in visits)
        facts["crossings"] += 1
        facts["crossings_where_nobody_stops"] += quiet
        pooled, own, today, day = [], collections.defaultdict(list), [], None
        for v in visits:
            if v["date"] != day:                             # the day's stops join the pooled memory afterwards
                for at in today:
                    if not near((0, *at), pooled, ZONE):
                        pooled.append(tuple(at))
                today, day = [], v["date"]
            if v["kind"] == "stop":
                today.append(v["at"])
            facts[v["kind"]] += 1
            lo, hi = (-14, v["stop_s"] + 14) if v["kind"] == "stop" else (-21, 21)
            track = [p for p in v["track"] if lo - 8 <= p[0] <= hi]
            mine = own[v["runner"]]
            had = bool(mine)
            junction = lambda places: places + nodes if places else places   # a saved crossing is its spots and the junction's signals
            mine_spans, new = timer(track, junction(mine), nodes) if len(track) >= 2 else ([], None)
            if new and not near((0, *new), mine, ZONE):
                mine.append(new)                             # this runner's own timer paused here: saved for next time
            spans_of = lambda points: {
                "Timer left running": [],
                "Plain GPS pause": mt.paused_spans(readings(v), 1, False),
                "Back-dated GPS pause, no memory": mt.paused_spans(readings(v), 1, True),
                "Crossing timer, no memory": timer(track, [], nodes)[0],
                "Crossing-memory pause, own memory": mine_spans,
                "Crossing-memory pause, pooled memory": timer(track, junction(pooled), nodes)[0],
                "Crossing timer, map alone": timer(track, nodes, nodes)[0]}
            if v["kind"] == "slow":                          # slow on average but no stop found: neither a stop nor a run-through,
                points = mt.decision_points(v)               # so it is scored as neither and only reported: how often, how much
                if len(points) >= 3 and len(track) >= 2:
                    facts["slow_encounters_reported"] += 1
                    for name, spans in spans_of(points).items():
                        total = sum(b - a for a, b in spans)
                        rows[name]["slow"] += 1
                        rows[name]["slow_paused"] += total > 0
                        rows[name]["slow_removed"] += total
                continue
            if v["kind"] == "stop" and sum(0 <= p[0] <= v["stop_s"] for p in v["track"]) < 3:
                continue                                     # the recording was paused; no readings during the stop
            points = mt.decision_points(v)
            if len(points) < 3:
                continue
            facts["scored"] += 1
            facts["first_visits_to_a_crossing"] += v is visits[0]
            facts["stops_where_pooled_memory_had_a_place"] += v["kind"] == "stop" and bool(pooled)
            facts["stops_where_own_memory_had_a_place"] += v["kind"] == "stop" and had
            for name, spans in spans_of(points).items():
                add(rows[name], v, spans, quiet)
                if had:
                    add(later[name], v, spans, quiet)
            add(rounded[GPS[0]], v, mt.paused_spans(points, 1, False), quiet)
            add(rounded[GPS[1]], v, mt.paused_spans(points, 1, True), quiet)
    return rows, later, rounded, facts


def main(out):
    listed = json.load(open(os.path.join(out, "map-crossings.json")))
    nodes_of = {c["id"]: [tuple(n) for n in c["nodes"]] for c in listed["crossings"]}
    shards = sorted(os.path.join(out, f) for f in os.listdir(out) if f.startswith("map-visits-") and f.endswith(".jsonl.gz"))
    total, after, facts = {name: blank() for name in RULES}, {name: blank() for name in RULES}, collections.Counter()
    coarse = {name: blank() for name in GPS}
    with multiprocessing.Pool(min(len(shards), max(1, (os.cpu_count() or 2) - 2))) as pool:
        for rows, later, rounded, part in pool.imap_unordered(score_shard, [(s, nodes_of) for s in shards]):
            facts.update(part)
            for into, got in ((total, rows), (after, later), (coarse, rounded)):
                for name, row in got.items():
                    for key, value in row.items():
                        into[name][key] = into[name][key] + value
    result = {}
    for name, r in total.items():
        each, stops, passes = r["each"], len(r["each"]), r["passes"]
        ordered = sorted(each)
        result[name] = dict(
            stops=stops, passes=passes,
            median_counted_s_per_stop=round(statistics.median(each), 1), standing_counted_as_running_s_per_stop=round(sum(each) / stops, 1),
            spread_counted_s_per_stop=dict(p5=ordered[int(0.05 * (stops - 1))], q1=ordered[int(0.25 * (stops - 1))],
                                           q3=ordered[int(0.75 * (stops - 1))], p95=ordered[int(0.95 * (stops - 1))]),
            stops_never_paused=r["never"], stops_with_nothing_left=sum(1 for x in each if x <= 0),
            # every second of timing error: the wait left on at stops, plus the running taken off at stops and at run-throughs
            timing_error_s=round(sum(each) + r["removed_at_stops"] + r["removed_on_passes"]),
            passes_paused=r["passes_paused"], share_of_passes_paused=round(r["passes_paused"] / passes, 4),
            running_removed_s_per_100_passes=round(100 * r["removed_on_passes"] / passes, 1),
            running_removed_s_per_stop=round(r["removed_at_stops"] / stops, 1),
            passes_where_nobody_stops=r["passes_where_nobody_stops"],
            passes_paused_where_nobody_stops=r["passes_paused_where_nobody_stops"],
            running_removed_s_per_100_passes_where_nobody_stops=round(100 * r["removed_where_nobody_stops"] / max(1, r["passes_where_nobody_stops"]), 1),
            slow_encounters=r["slow"], slow_encounters_paused=r["slow_paused"],
            removed_s_per_slow_encounter=round(r["slow_removed"] / max(1, r["slow"]), 1))
    brief = lambda rows: {name: dict(
        stops=len(r["each"]), passes=r["passes"], median_counted_s_per_stop=round(statistics.median(r["each"]), 1),
        standing_counted_as_running_s_per_stop=round(sum(r["each"]) / len(r["each"]), 1), stops_never_paused=r["never"],
        passes_paused=r["passes_paused"], running_removed_s_per_100_passes=round(100 * r["removed_on_passes"] / r["passes"], 1),
        running_removed_s_per_stop=round(r["removed_at_stops"] / len(r["each"]), 1),
        timing_error_s=round(sum(r["each"]) + r["removed_at_stops"] + r["removed_on_passes"])) for name, r in rows.items()}
    saved_before = brief(after)
    # When should a saved crossing stop being used? If it fades, the app falls back to the timer with no memory there.
    # On the visits to crossings a runner's timer had already saved: what own memory saves at a stop against that
    # fallback, and what it wrongly removes at a run-through. Memory pays where the share of stops is above the ratio.
    own_, bare = after["Crossing-memory pause, own memory"], after["Crossing timer, no memory"]
    saved_s = (sum(bare["each"]) + bare["removed_at_stops"] - sum(own_["each"]) - own_["removed_at_stops"]) / len(own_["each"])
    wrong_s = (own_["removed_on_passes"] - bare["removed_on_passes"]) / own_["passes"]
    even = wrong_s / (wrong_s + saved_s)                     # the share of visits that are real stops at which the two break even
    # The app does not know which visits were real stops. It logs a visit as a stop when its timer paused there, which
    # it also does on some run-throughs and fails to do at some stops. So the line the app can use is the share of
    # visits with a pause that a crossing at break-even would show.
    at_stops, at_passes = own_["stops_paused"] / len(own_["each"]), own_["passes_with_a_pause"] / own_["passes"]
    logged = even * at_stops + (1 - even) * at_passes
    fading = dict(saved_s_per_stop=round(saved_s, 2), wrongly_removed_s_per_run_through=round(wrong_s, 3), break_even_share_of_stops=round(even, 4),
                  timer_paused_at_stops=round(at_stops, 3), timer_paused_at_run_throughs=round(at_passes, 3),
                  break_even_share_of_visits_with_a_pause=round(logged, 4), judged_on_visits=math.ceil(1 / logged))
    summary = dict(fading=fading, at_crossings_the_runner_had_already_saved=saved_before, gps_pauses_with_speeds_rounded=brief(coarse), scan={k: v for k, v in listed.items() if k != "crossings"}, counts=dict(facts), rules=result,
                   median_stop_s=statistics.median(total["Timer left running"]["each"]),
                   constants=dict(slow_mps=SLOW, zone_m=ZONE, hold_m=HOLD, map_m=MAP_M, late_s=LATE))
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "map-benchmark.json")
    for path in (os.path.join(out, "map-benchmark.json"), here):   # the copy next to this file is the one the checks, the report and the notes read
        with open(path, "w") as f:
            json.dump(summary, f, indent=1)
    print(json.dumps(dict(counts=dict(facts)), indent=1))
    for name, r in saved_before.items():
        print(f"SAVED BEFORE {name:40s} median {r['median_counted_s_per_stop']} mean {r['standing_counted_as_running_s_per_stop']} never {r['stops_never_paused']} of {r['stops']} "
              f"wrong {r['passes_paused']} of {r['passes']} removed/100 {r['running_removed_s_per_100_passes']} at stops {r['running_removed_s_per_stop']}")
    for name, r in summary["gps_pauses_with_speeds_rounded"].items():
        print(f"ROUNDED {name:40s} median {r['median_counted_s_per_stop']} mean {r['standing_counted_as_running_s_per_stop']} never {r['stops_never_paused']} "
              f"wrong {r['passes_paused']} of {r['passes']} error {r['timing_error_s']}")
    for name, r in result.items():
        print(f"{name:40s} error {r['timing_error_s']:6d} s  median {r['median_counted_s_per_stop']:5.1f} s  mean {r['standing_counted_as_running_s_per_stop']:5.1f} s  "
              f"never paused {r['stops_never_paused']:6d} of {r['stops']}  wrong {r['passes_paused']:7d} of {r['passes']} ({r['share_of_passes_paused']:.1%})  "
              f"slow encounters paused {r['slow_encounters_paused']} of {r['slow_encounters']}, {r['removed_s_per_slow_encounter']} s each")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
