"""Map-first scan: the crossings come from OpenStreetMap, not from where runs stopped.

    python3 scan_map.py signals cache            # ask the map for every traffic signal where the runs are
    python3 scan_map.py visits cache out         # every visit of a run to a mapped crossing, with its track

The first scan (scan.py) lists a place only if at least three runs stopped there, so every crossing it tests is one
where people stop. This scan starts from the map instead. A crossing is a group of signal nodes; a run visits it when
its track comes within VISIT_M of one of them, whether or not anyone ever stopped there. A visit is a stop when the
run has a stop (the same definition as scan.py) within MAP_M of one of the crossing's signals. A run that comes back
to a crossing after more than AWAY_S away from it visits it again: every encounter is its own visit.

Needs cache/runs.pickle from `scan.py extract`. Standard library only. Writes, in `out`:
  map-crossings.json   one entry per crossing: position and its signal nodes
  map-visits-NN.jsonl.gz   one line per visit: runner, date, kind, stop length, the track around it in metres, and
                           every recorded stop of that run inside the track (`waits`, in seconds from the visit)
"""
import collections
import datetime
import gzip
import json
import math
import multiprocessing
import os
import pickle
import statistics
import sys
import time
import urllib.parse
import urllib.request
from array import array

from scan import M_PER_DEG, MAP_M, RUN_MPS, metres

VISIT_M = 20          # a run that comes this close to a mapped signal has visited that crossing
JOIN_M = 40           # signal nodes this close together are one crossing
CELL_DEG = 0.25       # the map is asked in squares of this size
MIN_RUNS = 20         # ... where at least this many runs have points
MAX_CELLS = 700
BEFORE_S = 40         # seconds of track kept before and after a visit
AWAY_S = 90           # back at a crossing after this long with no point near it: a new visit
SERVERS = ("https://overpass-api.de/api/interpreter", "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
           "https://overpass.private.coffee/api/interpreter", "https://overpass.kumi.systems/api/interpreter")


def load_runs(cache):
    with open(os.path.join(cache, "runs.pickle"), "rb") as f:
        raw = pickle.load(f)
    raw.sort(key=lambda r: (r[1], r[0]))
    number, runs = {}, []
    for user, start, lat, lon, ts, stops in raw:
        number.setdefault(user, len(number) + 1)
        runs.append((number[user], start, array("d", lat), array("d", lon), array("q", ts), stops))
    return runs


# ---------------------------------------------------------------- 1. the signals
def ask(query):
    body = urllib.parse.urlencode({"data": query}).encode()
    for attempt in range(5):
        for url in SERVERS:
            try:
                req = urllib.request.Request(url, data=body, headers={"User-Agent": "course-project-map-check/1.0"})
                with urllib.request.urlopen(req, timeout=150) as resp:
                    answer = json.load(resp)
                if "remark" not in answer:
                    return answer["elements"]
            except Exception:
                pass
            time.sleep(2 + 4 * attempt)
    return None


def signals(cache):
    runs = load_runs(cache)
    cells = collections.Counter()
    for _, _, lat, lon, _, _ in runs:
        cells.update({(math.floor(lat[k] / CELL_DEG), math.floor(lon[k] / CELL_DEG)) for k in range(0, len(lat), 15)})
    busy = [c for c, n in cells.most_common(MAX_CELLS) if n >= MIN_RUNS]
    covered = sum(cells[c] for c in busy) / sum(cells.values())
    print(f"runs {len(runs)}; squares with runs {len(cells)}; asked {len(busy)} (at least {MIN_RUNS} runs each), "
          f"covering {covered:.1%} of run-squares", flush=True)
    path = os.path.join(cache, "signals.json")
    done = json.load(open(path)) if os.path.exists(path) else dict(cells={}, failed=[])
    for n, (a, b) in enumerate(busy):
        key = f"{a},{b}"
        if key in done["cells"]:
            continue
        box = f"({a * CELL_DEG:.4f},{b * CELL_DEG:.4f},{(a + 1) * CELL_DEG:.4f},{(b + 1) * CELL_DEG:.4f})"
        found = ask(f'[out:json][timeout:120];(node["highway"="traffic_signals"]{box};'
                    f'node["highway"="crossing"]["crossing"="traffic_signals"]{box};node["crossing:signals"="yes"]{box};);out skel;')
        if found is None:
            done["failed"].append(key)
        else:
            done["cells"][key] = [[e["id"], e["lat"], e["lon"]] for e in found if "lat" in e]
            done["failed"] = [k for k in done["failed"] if k != key]
        if n % 10 == 9 or n == len(busy) - 1:
            json.dump(done, open(path, "w"))
            print(f"  squares {n + 1} of {len(busy)}; signal nodes so far {sum(map(len, done['cells'].values()))}; "
                  f"failed {len(done['failed'])}", flush=True)
        time.sleep(1.0)
    done["asked"], done["covered"], done["runs_per_square"] = len(busy), covered, MIN_RUNS
    json.dump(done, open(path, "w"))
    print(f"signal nodes {sum(map(len, done['cells'].values()))} in {len(done['cells'])} squares; failed {len(done['failed'])}", flush=True)


# ---------------------------------------------------------------- 2. the crossings and the visits
def fine(lat, lon):
    return (int(math.floor(lat / 0.0005)), int(math.floor(lon / 0.0008)))


def crossings_from(nodes):
    """Group signal nodes that lie within JOIN_M of each other into one crossing."""
    parent = list(range(len(nodes)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    grid = collections.defaultdict(list)
    for i, (_, lat, lon) in enumerate(nodes):
        grid[fine(lat, lon)].append(i)
    for i, (_, lat, lon) in enumerate(nodes):
        a, b = fine(lat, lon)
        for da in (-1, 0, 1):
            for db in (-1, 0, 1):
                for j in grid.get((a + da, b + db), ()):
                    if j > i and metres(lat, lon, nodes[j][1], nodes[j][2]) <= JOIN_M:
                        parent[find(j)] = find(i)
    groups = collections.defaultdict(list)
    for i in range(len(nodes)):
        groups[find(i)].append(i)
    out = []
    for members in groups.values():
        lat = statistics.fmean(nodes[i][1] for i in members)
        lon = statistics.fmean(nodes[i][2] for i in members)
        out.append(dict(lat=lat, lon=lon, nodes=[(nodes[i][1], nodes[i][2]) for i in members]))
    out.sort(key=lambda c: (c["lat"], c["lon"]))
    for n, c in enumerate(out, 1):
        c["id"] = f"M{n:06d}"
    return out


GRID, CROSSINGS, RUNS = None, None, None


def visits_of(span):
    """Every visit to a mapped crossing made by the runs in [lo, hi)."""
    lo, hi = span
    out = []
    for r in range(lo, hi):
        runner, start, lat, lon, ts, stops = RUNS[r]
        n = len(ts)
        close = collections.defaultdict(dict)                # crossing -> {index of a point near it: distance}
        for k in range(n):
            a, b = fine(lat[k], lon[k])
            for da in (-1, 0, 1):
                for db in (-1, 0, 1):
                    for c, nlat, nlon in GRID.get((a + da, b + db), ()):
                        scale = math.cos(math.radians(nlat))
                        d = None
                        for p, q in ((k - 1, k), (k, k + 1)):
                            if p < 0 or q >= n:
                                continue
                            ax, ay = (lon[p] - nlon) * M_PER_DEG * scale, (lat[p] - nlat) * M_PER_DEG
                            bx, by = (lon[q] - nlon) * M_PER_DEG * scale, (lat[q] - nlat) * M_PER_DEG
                            dx, dy = bx - ax, by - ay
                            length = dx * dx + dy * dy
                            t = 0.0 if length == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / length))
                            e = math.hypot(ax + t * dx, ay + t * dy)
                            d = e if d is None or e < d else d
                        if d is not None and d <= VISIT_M and d < close[c].get(k, 1e9):
                            close[c][k] = d
        stopped = collections.defaultdict(list)              # crossing -> every stop there: (duration, first index, lat, lon)
        for slat, slon, dur, i, j in stops:
            a, b = fine(slat, slon)
            near = None
            for da in (-1, 0, 1):
                for db in (-1, 0, 1):
                    for c, nlat, nlon in GRID.get((a + da, b + db), ()):
                        d = metres(slat, slon, nlat, nlon)
                        if d <= MAP_M and (near is None or d < near[0]):
                            near = (d, c)
            if near:
                stopped[near[1]].append((dur, i, slat, slon))
        day = datetime.datetime.fromtimestamp(start, datetime.timezone.utc).strftime("%Y-%m-%d")
        for c in set(close) | set(stopped):
            place = CROSSINGS[c]
            scale = math.cos(math.radians(place["lat"]))
            xy = lambda la, lo_: (round((lo_ - place["lon"]) * M_PER_DEG * scale, 1), round((la - place["lat"]) * M_PER_DEG, 1))
            waits = [(ts[i] - BEFORE_S, ts[i] + dur + BEFORE_S) for dur, i, _, _ in stopped.get(c, ())]
            episodes = [("stop", i, dur, xy(slat, slon)) for dur, i, slat, slon in stopped.get(c, ())]
            groups, group = [], []                           # stretches of the run near this crossing, AWAY_S or more apart
            for k in sorted(close.get(c, ())):
                if group and ts[k] - ts[group[-1]] > AWAY_S:
                    groups.append(group)
                    group = []
                group.append(k)
            if group:
                groups.append(group)
            for group in groups:                             # a stretch that holds no stop is a run-through (or a slow one)
                if any(a <= ts[group[-1]] and ts[group[0]] <= b for a, b in waits):
                    continue
                k = min(group, key=lambda m: close[c][m])
                a, b = max(0, k - 3), min(n - 1, k + 4)
                path = sum(metres(lat[m], lon[m], lat[m + 1], lon[m + 1]) for m in range(a, b))
                speed = path / (ts[b] - ts[a]) if ts[b] > ts[a] else 0.0
                episodes.append(("pass" if speed >= RUN_MPS else "slow", k, None, None))
            for kind, k, stop_s, at in sorted(episodes, key=lambda e: e[1]):
                t0, last = ts[k], (stop_s + BEFORE_S if kind == "stop" else BEFORE_S)
                track = [[ts[m] - t0, *xy(lat[m], lon[m])] for m in range(n) if -BEFORE_S <= ts[m] - t0 <= last]
                # every stop of this run that falls inside the track, here or anywhere near: seconds in them are waiting, not running
                waits = [[ts[i] - t0, ts[i] - t0 + dur] for _, _, dur, i, _ in stops if ts[i] - t0 + dur >= -BEFORE_S and ts[i] - t0 <= last]
                out.append(dict(crossing=place["id"], runner=f"r{runner:04d}", date=day, start_unix=start, t=t0 - ts[0], kind=kind,
                                stop_s=stop_s, at=at, waits=waits, track=track))
    return lo, out


def start_worker(grid, crossings, runs):
    global GRID, CROSSINGS, RUNS
    GRID, CROSSINGS, RUNS = grid, crossings, runs


def visits(cache, out):
    os.makedirs(out, exist_ok=True)
    started = time.time()
    runs = load_runs(cache)
    found = json.load(open(os.path.join(cache, "signals.json")))
    nodes = list({n[0]: tuple(n) for cell in found["cells"].values() for n in cell}.values())
    places = crossings_from(nodes)
    grid = collections.defaultdict(list)
    for c, place in enumerate(places):
        for lat, lon in place["nodes"]:
            grid[fine(lat, lon)].append((c, lat, lon))
    print(f"runs {len(runs)}; signal nodes {len(nodes)}; crossings {len(places)}", flush=True)
    workers = max(1, (os.cpu_count() or 2) - 2)
    spans = [(lo, min(len(runs), lo + 400)) for lo in range(0, len(runs), 400)]
    counts, seen = collections.Counter(), set()
    shards = [gzip.open(os.path.join(out, f"map-visits-{n:02d}.jsonl.gz"), "wt") for n in range(16)]
    with multiprocessing.Pool(workers, initializer=start_worker, initargs=(dict(grid), places, runs)) as pool:
        for lo, rows in pool.imap_unordered(visits_of, spans, chunksize=1):
            for v in rows:
                counts[v["kind"]] += 1
                seen.add(v["crossing"])
                shards[int(v["crossing"][1:]) % 16].write(json.dumps(v) + "\n")      # one crossing is always in one file
    for f in shards:
        f.close()
    scale = lambda p: math.cos(math.radians(p["lat"]))
    listed = [dict(id=p["id"], lat=round(p["lat"], 5), lon=round(p["lon"], 5),
                   nodes=[[round((lo - p["lon"]) * M_PER_DEG * scale(p), 1), round((la - p["lat"]) * M_PER_DEG, 1)] for la, lo in p["nodes"]])
              for p in places if p["id"] in seen]
    json.dump(dict(crossings=listed, runs=len(runs), runners=len({r[0] for r in runs}), signal_nodes=len(nodes),
                   crossings_on_the_map=len(places), crossings_visited=len(listed), visits=dict(counts),
                   squares_asked=found.get("asked"), squares_failed=len(found.get("failed", [])),
                   constants=dict(visit_m=VISIT_M, join_m=JOIN_M, map_m=MAP_M, cell_deg=CELL_DEG, min_runs=MIN_RUNS, away_s=AWAY_S)),
              open(os.path.join(out, "map-crossings.json"), "w"))
    print(f"crossings visited {len(listed)} of {len(places)}; visits {dict(counts)}; {time.time() - started:.0f} s on {workers} workers", flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "signals":
        signals(sys.argv[2])
    elif len(sys.argv) == 4 and sys.argv[1] == "visits":
        visits(sys.argv[2], sys.argv[3])
    else:
        sys.exit(__doc__)
