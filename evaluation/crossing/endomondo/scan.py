"""Find crossings where runners in the public Endomondo (FitRec) data sometimes stop and sometimes run through.

    python3 scan.py extract endomondoHR.json.gz CACHE      parse the runs and detect stops (all cores)
    python3 scan.py crossings CACHE OUT                    group stops, count run-throughs, check the map

Standard library only (Python 3.8+), so it runs on any machine without installing anything.

Source data: https://mcauleylab.ucsd.edu/public_datasets/gdrive/fitrec/FitRec-Project.html
(Ni, Muhlstein and McAuley, WWW 2019). Released for academic use only; do not redistribute it.
OUT receives crossing-level results only. Runner ids are replaced by running numbers and no
workout id, URL or full track is written.
"""
import ast
import collections
import csv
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
import zlib
from array import array

# ---- what counts as a run worth reading ----
MAX_MEDIAN_GAP_S = 12        # GPS points must come at least this often
MIN_PATH_M = 1000
# ---- what counts as a stop ----
STOP_RADIUS_M = 12           # points stay this close to the first one while stopped
STOP_MIN_S, STOP_MAX_S = 12, 300
PAUSE_GAP_S = 20             # two points this far apart in time at one place also count (recording paused)
EDGE_S = 90                  # ignore the first and last seconds of a workout
RUN_MPS = 2.0                # must be running in the 45 s before and after
# ---- grouping and visits ----
CLUSTER_M = 30               # stops this close together are one place
PASS_M = 15                  # a run that comes this close has visited the place
MIN_STOP_RUNS = 3            # places with fewer stopped runs are dropped
MAP_M = 35                   # a mapped crossing or signal this close names the place
TRACE_S = 120                # seconds of track kept either side of a visit, for selected crossings
M_PER_DEG = 111195.0


def parse(line):
    text = line.decode("utf-8", "replace")
    try:
        return json.loads(text.replace("'", '"'))
    except ValueError:
        try:
            return ast.literal_eval(text)
        except (ValueError, SyntaxError):
            return None


def read_run(line):
    """Return (user, start, lat, lon, ts, stops) for a usable run, else None."""
    w = parse(line)
    if not w or w.get("sport") != "run":
        return None
    lat, lon, ts = w.get("latitude"), w.get("longitude"), w.get("timestamp")
    if not lat or not lon or not ts or not (len(lat) == len(lon) == len(ts)) or len(ts) < 100:
        return None
    n = len(ts)
    gaps = [ts[k + 1] - ts[k] for k in range(n - 1)]
    if min(gaps) < 0 or statistics.median(gaps) > MAX_MEDIAN_GAP_S:
        return None
    if not all(-90 <= a <= 90 for a in lat) or not all(-180 <= b <= 180 for b in lon):
        return None
    k0 = math.cos(math.radians(lat[0]))
    x = [(b - lon[0]) * M_PER_DEG * k0 for b in lon]
    y = [(a - lat[0]) * M_PER_DEG for a in lat]
    cum = [0.0] * n
    jumps = 0
    for k in range(1, n):
        d = math.hypot(x[k] - x[k - 1], y[k] - y[k - 1])
        jumps += d > 300
        cum[k] = cum[k - 1] + d
    if cum[-1] < MIN_PATH_M or jumps > 3 or ts[-1] <= ts[0]:
        return None
    if not 1.5 <= cum[-1] / (ts[-1] - ts[0]) <= 6.5:
        return None

    stops = []
    i = 0
    while i < n - 1:
        j = i
        while j + 1 < n and math.hypot(x[j + 1] - x[i], y[j + 1] - y[i]) <= STOP_RADIUS_M:
            j += 1
        dur = ts[j] - ts[i]
        held = (j - i >= 2 and dur >= STOP_MIN_S) or (j - i == 1 and dur >= PAUSE_GAP_S)
        if held and dur <= STOP_MAX_S and ts[i] - ts[0] > EDGE_S and ts[-1] - ts[j] > EDGE_S:
            a = i
            while a > 0 and ts[i] - ts[a] < 45:
                a -= 1
            b = j
            while b < n - 1 and ts[b] - ts[j] < 45:
                b += 1
            before = (cum[i] - cum[a]) / (ts[i] - ts[a]) if ts[i] > ts[a] else 0.0
            after = (cum[b] - cum[j]) / (ts[b] - ts[j]) if ts[b] > ts[j] else 0.0
            if before >= RUN_MPS and after >= RUN_MPS:
                stops.append((sum(lat[i:j + 1]) / (j - i + 1), sum(lon[i:j + 1]) / (j - i + 1), dur, i, j))
            i = j + 1
        else:
            i += 1
    return (w.get("userId"), ts[0], array("d", lat).tobytes(), array("d", lon).tobytes(),
            array("q", ts).tobytes(), stops)


def read_batch(lines):
    return [r for r in map(read_run, lines) if r]


def batches(path, size=64):
    """Yield lists of raw lines that look like runs; tolerate a truncated file."""
    batch, seen = [], 0
    try:
        with gzip.open(path, "rb") as f:
            for line in f:
                seen += 1
                if b"'sport': 'run'" in line:
                    batch.append(line)
                    if len(batch) == size:
                        yield batch
                        batch = []
                if seen % 20000 == 0:
                    print(f"  read {seen} workouts", flush=True)
    except (EOFError, zlib.error, OSError) as e:
        print("  input ended early:", type(e).__name__, flush=True)
    if batch:
        yield batch
    print(f"  read {seen} workouts in total", flush=True)


def extract(source, cache):
    os.makedirs(cache, exist_ok=True)
    started = time.time()
    runs = []
    workers = max(1, (os.cpu_count() or 2) - 2)
    with multiprocessing.Pool(workers) as pool:
        for part in pool.imap_unordered(read_batch, batches(source), chunksize=1):
            runs.extend(part)
    with open(os.path.join(cache, "runs.pickle"), "wb") as f:
        pickle.dump(runs, f, protocol=4)
    print(f"runs kept {len(runs)}, runners {len({r[0] for r in runs})}, "
          f"stop events {sum(len(r[5]) for r in runs)}, {time.time() - started:.0f} s on {workers} workers", flush=True)


# ---------------------------------------------------------------- stage 2

def metres(lat1, lon1, lat2, lon2):
    return M_PER_DEG * math.hypot(lat1 - lat2, (lon1 - lon2) * math.cos(math.radians((lat1 + lat2) / 2)))


def cell(lat, lon):
    return (int(math.floor(lat / 0.0005)), int(math.floor(lon / 0.0008)))


def overpass(points):
    """Mapped crossings and traffic signals near each (id, lat, lon)."""
    query = "[out:json][timeout:90];(" + "".join(
        f'node(around:{MAP_M},{lat:.6f},{lon:.6f})["highway"~"^(traffic_signals|crossing)$"];' for _, lat, lon in points
    ) + ");out body;"
    body = urllib.parse.urlencode({"data": query}).encode()
    for attempt in range(6):
        for url in ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"):
            try:
                req = urllib.request.Request(url, data=body, headers={"User-Agent": "course-project-map-check/1.0"})
                with urllib.request.urlopen(req, timeout=120) as resp:
                    return json.load(resp)["elements"]
            except Exception:
                time.sleep(4 + 6 * attempt)
    return None


def crossings(cache, out):
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(cache, "runs.pickle"), "rb") as f:
        raw = pickle.load(f)
    raw.sort(key=lambda r: (r[1], r[0]))
    runner_number = {}
    runs = []
    for user, start, lat, lon, ts, stops in raw:
        runner_number.setdefault(user, len(runner_number) + 1)
        runs.append((runner_number[user], start, array("d", lat), array("d", lon), array("q", ts), stops))
    del raw
    print(f"runs {len(runs)}, runners {len(runner_number)}", flush=True)

    # 1. group stop events into places
    places = []                       # [lat, lon, [(run index, duration, lat, lon, i, j)]]
    grid = collections.defaultdict(list)
    for r, run in enumerate(runs):
        for lat, lon, dur, i, j in run[5]:
            key = cell(lat, lon)
            best = None
            for da in (-1, 0, 1):
                for db in (-1, 0, 1):
                    for p in grid.get((key[0] + da, key[1] + db), ()):
                        d = metres(lat, lon, places[p][0], places[p][1])
                        if d <= CLUSTER_M and (best is None or d < best[0]):
                            best = (d, p)
            if best is None:
                places.append([lat, lon, [(r, dur, lat, lon, i, j)]])
                grid[key].append(len(places) - 1)
            else:
                places[best[1]][2].append((r, dur, lat, lon, i, j))
    kept = []
    for lat0, lon0, members in places:
        if len({m[0] for m in members}) >= MIN_STOP_RUNS:
            kept.append(dict(lat=statistics.fmean(m[2] for m in members), lon=statistics.fmean(m[3] for m in members),
                             stops={}, passes={}, slow={}))
            for r, dur, _, _, i, j in members:
                old = kept[-1]["stops"].get(r)
                if old is None or dur > old[0]:
                    kept[-1]["stops"][r] = (dur, i, j)
    print(f"stop events {sum(len(p[2]) for p in places)}, places {len(places)}, "
          f"places with at least {MIN_STOP_RUNS} stopped runs {len(kept)}", flush=True)
    del places, grid

    # 2. which other runs came through each place, and how fast
    index = collections.defaultdict(list)
    for p, place in enumerate(kept):
        key = cell(place["lat"], place["lon"])
        for da in (-1, 0, 1):
            for db in (-1, 0, 1):
                index[(key[0] + da, key[1] + db)].append(p)
    for r, (runner, start, lat, lon, ts, stops) in enumerate(runs):
        near = {}
        for k in range(len(ts)):
            hit = index.get(cell(lat[k], lon[k]))
            if hit:
                for p in hit:
                    near.setdefault(p, []).append(k)
        for p, ks in near.items():
            place = kept[p]
            if r in place["stops"]:
                continue
            scale = math.cos(math.radians(place["lat"]))
            best = None
            for k in ks:
                for a, b in ((k - 1, k), (k, k + 1)):
                    if a < 0 or b >= len(ts):
                        continue
                    ax, ay = (lon[a] - place["lon"]) * M_PER_DEG * scale, (lat[a] - place["lat"]) * M_PER_DEG
                    bx, by = (lon[b] - place["lon"]) * M_PER_DEG * scale, (lat[b] - place["lat"]) * M_PER_DEG
                    dx, dy = bx - ax, by - ay
                    length = dx * dx + dy * dy
                    t = 0.0 if length == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / length))
                    d = math.hypot(ax + t * dx, ay + t * dy)
                    if best is None or d < best[0]:
                        best = (d, a)
            if best and best[0] <= PASS_M:
                a, b = max(0, best[1] - 3), min(len(ts) - 1, best[1] + 4)
                path = sum(metres(lat[k], lon[k], lat[k + 1], lon[k + 1]) for k in range(a, b))
                speed = path / (ts[b] - ts[a]) if ts[b] > ts[a] else 0.0
                place["passes" if speed >= RUN_MPS else "slow"][r] = best[1]
        if r and r % 20000 == 0:
            print(f"  matched {r} runs", flush=True)

    def runners(place, kind):
        return {runs[r][0] for r in place[kind]}

    for place in kept:
        place["n_stop"], place["n_pass"], place["n_slow"] = len(place["stops"]), len(place["passes"]), len(place["slow"])
        place["runners_stop"] = len(runners(place, "stops"))
        place["runners_pass"] = len(runners(place, "passes"))
        place["runners"] = len(runners(place, "stops") | runners(place, "passes") | runners(place, "slow"))
        place["runners_both"] = len(runners(place, "stops") & runners(place, "passes"))
        place["median_stop_s"] = statistics.median(v[0] for v in place["stops"].values())

    # 3. ask OpenStreetMap what is there
    wanted = sorted((p for p in kept if p["n_pass"] >= 3 or p["runners_stop"] >= 2),
                    key=lambda p: (-p["runners_stop"], -min(p["n_stop"], p["n_pass"])))[:6000]
    print(f"places sent to the map check {len(wanted)}", flush=True)
    for p in kept:
        p["map"], p["map_m"] = "not checked", ""
    failed = 0
    for start in range(0, len(wanted), 100):
        group = wanted[start:start + 100]
        found = overpass([(k, p["lat"], p["lon"]) for k, p in enumerate(group)])
        if found is None:
            failed += len(group)
            for p in group:
                p["map"] = "lookup failed"
            continue
        for p in group:
            best = None
            for e in found:
                d = metres(p["lat"], p["lon"], e["lat"], e["lon"])
                if d <= MAP_M:
                    tags = e.get("tags", {})
                    signal = tags.get("highway") == "traffic_signals" or tags.get("crossing") == "traffic_signals" \
                        or tags.get("crossing:signals") == "yes"
                    kind = "signalized crossing" if signal else "unsignalized crossing"
                    rank = (0 if signal else 1, d)
                    if best is None or rank < best[0]:
                        best = (rank, kind, d)
            p["map"], p["map_m"] = (best[1], round(best[2])) if best else ("nothing mapped", "")
        time.sleep(1.5)
        if (start // 100) % 10 == 9:
            print(f"  map check {start + 100} of {len(wanted)}", flush=True)

    # 4. write crossing-level results
    kept.sort(key=lambda p: (-p["runners_stop"], -min(p["n_stop"], p["n_pass"])))
    for number, p in enumerate(kept, 1):
        p["id"] = f"X{number:05d}"
    fields = ["id", "lat", "lon", "map", "map_m", "n_stop", "n_pass", "n_slow", "runners", "runners_stop",
              "runners_pass", "runners_both", "median_stop_s"]
    with open(os.path.join(out, "crossings.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for p in kept:
            w.writerow(dict(p, lat=round(p["lat"], 5), lon=round(p["lon"], 5)))

    mapped = [p for p in kept if "crossing" in p["map"]]
    day = lambda r: datetime.datetime.fromtimestamp(runs[r][1], datetime.timezone.utc).strftime("%Y-%m-%d")
    with open(os.path.join(out, "visits.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["crossing", "runner", "date", "start_unix", "kind", "stop_s"])
        for p in mapped:
            rows = [(r, "stop", v[0]) for r, v in p["stops"].items()] + [(r, "pass", "") for r in p["passes"]] \
                + [(r, "slow", "") for r in p["slow"]]
            for r, kind, stop_s in sorted(rows, key=lambda row: runs[row[0]][1]):
                w.writerow([p["id"], f"r{runs[r][0]:04d}", day(r), runs[r][1], kind, stop_s])

    # the track around each visit, for crossings with both behaviours, as metres east/north of the crossing
    chosen = [p for p in mapped if p["n_stop"] >= 3 and p["n_pass"] >= 3]
    with gzip.open(os.path.join(out, "visit-traces.jsonl.gz"), "wt") as f:
        for p in chosen:
            scale = math.cos(math.radians(p["lat"]))
            visits = [(r, "stop", v[1]) for r, v in p["stops"].items()] + [(r, "pass", k) for r, k in p["passes"].items()] \
                + [(r, "slow", k) for r, k in p["slow"].items()]
            for r, kind, k in sorted(visits, key=lambda row: runs[row[0]][1]):
                runner, start, lat, lon, ts, _ = runs[r]
                t0 = ts[k]
                track = [[ts[m] - t0, round((lon[m] - p["lon"]) * M_PER_DEG * scale, 1),
                          round((lat[m] - p["lat"]) * M_PER_DEG, 1)]
                         for m in range(len(ts)) if abs(ts[m] - t0) <= TRACE_S]
                stop = p["stops"].get(r)
                f.write(json.dumps(dict(crossing=p["id"], runner=f"r{runner:04d}", date=day(r), start_unix=start,
                                        kind=kind, stop_s=stop[0] if stop else None, track=track)) + "\n")

    def shared(rows, key, n):
        return sum(p[key] >= n for p in rows)

    signal = [p for p in mapped if p["map"] == "signalized crossing"]
    summary = dict(
        runs=len(runs), runners=len(runner_number), places_with_repeat_stops=len(kept),
        places_map_checked=len(wanted), map_lookups_failed=failed,
        mapped_crossings=len(mapped), signalized=len(signal),
        signalized_with_3_stops_and_3_passes=sum(p["n_stop"] >= 3 and p["n_pass"] >= 3 for p in signal),
        signalized_by_runners_who_stopped={str(n): shared(signal, "runners_stop", n) for n in (1, 2, 3, 5, 10)},
        signalized_by_runners_seen={str(n): shared(signal, "runners", n) for n in (1, 2, 3, 5, 10, 20)},
        mapped_by_runners_who_stopped={str(n): shared(mapped, "runners_stop", n) for n in (1, 2, 3, 5, 10)},
        traced_crossings=len(chosen),
        top_signalized=[{k: (round(p[k], 5) if k in ("lat", "lon") else p[k]) for k in fields}
                        for p in sorted(signal, key=lambda p: (-p["runners_stop"], -p["runners"], -p["n_stop"]))[:25]])
    with open(os.path.join(out, "summary.json"), "w") as f:
        json.dump(summary, f, indent=2)
    print(json.dumps({k: v for k, v in summary.items() if k != "top_signalized"}, indent=1), flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "extract":
        extract(sys.argv[2], sys.argv[3])
    elif len(sys.argv) == 4 and sys.argv[1] == "crossings":
        crossings(sys.argv[2], sys.argv[3])
    else:
        sys.exit(__doc__)
