// Run the app's timer rule over recorded visits and print the pauses it makes, one line of JSON per visit.
//
//   node check_engine.cjs visits.json
//
// visits.json is a list of {saved, track}: `saved` says whether the crossing was already in memory, and `track` is a list
// of [seconds, metres east, metres north] measured from the crossing. Used by check_app_engine.py, which compares the
// result with the test bench. The map is taken to show a crossing within MAP_M of the crossing's recorded position.
// For the map benchmark (check_map_engine.py) `saved` is instead the list of saved places, [east, north] each, and
// `nodes` the map's signals of that junction: the map then shows a crossing within MAP_M of a signal, and a pause it
// confirms saves the place with the junction's signals, as the app does.
const fs = require("fs");
const { createTimer, K } = require("./engine.js");

const visits = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const out = visits.map(v => {
  if (Array.isArray(v.saved)) {
    const near = (p, places, limit) => places.some(([x, y]) => Math.hypot(p.x - x, p.y - y) <= limit);
    const timer = createTimer({ crossings: v.saved.map(([x, y]) => ({ x, y })), isCrossing: p => {
      const yes = near(p, v.nodes, K.MAP_M);
      if (yes) timer.addCrossing({ x: p.x, y: p.y, points: v.nodes.map(([x, y]) => ({ x, y })) });   // the spot, and the junction's signals
      return yes;
    } });
    for (const [t, x, y] of v.track) timer.reading(t, { x, y });
    return timer.finish().map(s => [s.start, s.end, s.mode]);
  }
  const timer = createTimer({ crossings: v.saved ? [{ x: 0, y: 0 }] : [], isCrossing: p => Math.hypot(p.x, p.y) <= K.MAP_M });
  for (const [t, x, y] of v.track) timer.reading(t, { x, y });
  return timer.finish().map(s => [s.start, s.end, s.mode]);
});
process.stdout.write(JSON.stringify(out));
