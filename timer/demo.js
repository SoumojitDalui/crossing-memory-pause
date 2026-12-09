/* Replays for trying the timer without going for a run.
   The runs are made up. They follow a real road, Health Sciences Drive at Stony Brook University, past a real signalized
   junction on it (OpenStreetMap node 2822007758). The positions are generated here, one a second, with a little
   GPS-like wobble. Road shape and signals © OpenStreetMap contributors, ODbL. */
(function (root) {
  "use strict";
  const JUNCTION = { lat: 40.9103418, lon: -73.1130291 };
  const M_PER_DEG = 111195, CRUISE = 3.1, BEFORE = 150, AFTER = 150;

  // The centre line of the road from south to north, in metres east and north of the junction.
  const ROAD = [[67.3, -148.9], [23.6, -61.3], [18.3, -50.0], [13.0, -37.5], [7.6, -23.0], [3.7, -11.8], [0, 0], [-2.7, 9.2],
    [-5.4, 20.1], [-8.1, 35.3], [-9.9, 45.7], [-11.3, 56.1], [-12.6, 67.8], [-13.2, 79.7], [-13.7, 91.6], [-13.4, 103.6],
    [-12.9, 116.0], [-12.1, 127.4], [-10.8, 139.7], [-9.5, 148.3], [-6.9, 162.7]];
  const ARC = [0];                                           // metres along the road to each of its points
  for (let i = 1; i < ROAD.length; i++) ARC.push(ARC[i - 1] + Math.hypot(ROAD[i][0] - ROAD[i - 1][0], ROAD[i][1] - ROAD[i - 1][1]));
  const AT_JUNCTION = ARC[ROAD.findIndex(p => p[0] === 0 && p[1] === 0)];

  // The point s metres along the road and `side` metres to the left of its centre line, where the footway is.
  function onRoad(s, side) {
    s = Math.max(0, Math.min(ARC[ARC.length - 1], s));
    let i = 0;
    while (i < ARC.length - 2 && ARC[i + 1] < s) i++;
    const a = ROAD[i], b = ROAD[i + 1], length = ARC[i + 1] - ARC[i], t = (s - ARC[i]) / length;
    const de = (b[0] - a[0]) / length, dn = (b[1] - a[1]) / length;
    return { e: a[0] + t * (b[0] - a[0]) - side * dn, n: a[1] + t * (b[1] - a[1]) + side * de };
  }

  // Traffic signals and signalized crossings within 400 m of the junction, copied from OpenStreetMap.
  // The replays look here instead of asking the map service, so they play the same when it is slow or cannot be reached.
  const SIGNALS = [
    { id: 2822007758, lat: 40.9103418, lon: -73.1130291, tags: { highway: "traffic_signals" } },
    { id: 13903045881, lat: 40.910523, lon: -73.113093, tags: { highway: "traffic_signals" } },
    { id: 13903045882, lat: 40.9104484, lon: -73.1132485, tags: { highway: "traffic_signals" } },
    { id: 5411198005, lat: 40.908875, lon: -73.1123701, tags: { highway: "crossing", crossing: "traffic_signals" } },
    { id: 5411198006, lat: 40.9087883, lon: -73.1123103, tags: { highway: "crossing", crossing: "traffic_signals" } },
    { id: 5997047539, lat: 40.9087467, lon: -73.1120591, tags: { highway: "crossing", crossing: "traffic_signals" } },
    { id: 13903045886, lat: 40.9090026, lon: -73.1122286, tags: { highway: "traffic_signals" } },
    { id: 13903045887, lat: 40.9087732, lon: -73.1123544, tags: { highway: "traffic_signals" } },
    { id: 13903045888, lat: 40.9087196, lon: -73.1120412, tags: { highway: "traffic_signals" } },
  ];

  const RUNS = {
    first: { title: "First time at this crossing", wait: 24, along: 0, across: 0, seed: 11 },
    again: { title: "The same crossing, another day", wait: 27, along: 3, across: -1, seed: 23 },
    green: { title: "Green light: no stop", wait: 0, along: 0, across: 1, seed: 37 },
  };

  function wobble(seed) {                                    // a slow drift of a metre or two, like a phone's GPS
    let s = seed >>> 0, e = 0, n = 0;
    const next = () => { s = (1664525 * s + 1013904223) >>> 0; return s / 4294967296 - 0.5; };
    return () => { e = 0.85 * e + 1.1 * next(); n = 0.85 * n + 1.1 * next(); return { e, n }; };
  }

  // One position a second for a whole replay: run up the road, wait at the kerb 9 m before the signal, run on.
  function fixes(name) {
    const run = RUNS[name], drift = wobble(run.seed), out = [];
    const from = AT_JUNCTION - 9 - BEFORE;                   // where on the road the replay starts
    const stopAt = BEFORE + run.along;                       // metres from the start to where I stand
    let s = 0, t = 0, waited = 0, leaving = 0;
    while (s < BEFORE + AFTER) {
      const d = drift(), p = onRoad(from + s, 4 + run.across);
      out.push({ t, lat: JUNCTION.lat + (p.n + d.n) / M_PER_DEG, lon: JUNCTION.lon + (p.e + d.e) / (M_PER_DEG * Math.cos(JUNCTION.lat * Math.PI / 180)) });
      t += 1;
      const left = stopAt - s;
      if (run.wait && left > 0.3 && !leaving) s += Math.min(left, left > 6 ? CRUISE : Math.max(0.5, CRUISE * left / 6));   // slow to a stop
      else if (run.wait && waited < run.wait && !leaving) { waited += 1; s = stopAt; }                                     // stand and wait
      else { leaving += 1; s += Math.min(CRUISE, 1.1 * leaving); }                                                        // set off again
    }
    return out;
  }

  // The stretch of road the replays use, as positions 10 m apart: the first route of a run of my own.
  function road() {
    const from = AT_JUNCTION - 9 - BEFORE, out = [];
    for (let s = 0; s <= BEFORE + AFTER; s += 10) {
      const p = onRoad(from + s, 4);
      out.push({ lat: JUNCTION.lat + p.n / M_PER_DEG, lon: JUNCTION.lon + p.e / (M_PER_DEG * Math.cos(JUNCTION.lat * Math.PI / 180)) });
    }
    return out;
  }

  root.CrossingDemo = { RUNS, SIGNALS, JUNCTION, fixes, road, wobble };
})(typeof self !== "undefined" ? self : this);
