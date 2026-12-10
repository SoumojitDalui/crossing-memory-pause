/* The run timer's screen. The rule itself is in engine.js; this file feeds it GPS readings, asks the map when I stop at
   a new place, keeps the saved crossings, and shows the run: the map, the clock, and why the timer did what it did. */
(function () {
  "use strict";
  const { K, metres, reach, createTimer } = CrossingTimer, Demo = CrossingDemo, Plan = window.CrossingPlan, Visits = window.CrossingVisits;
  const $ = s => document.querySelector(s), $$ = s => Array.from(document.querySelectorAll(s));
  const OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter", "https://overpass.private.coffee/api/interpreter"];
  const OSM_API = "https://api.openstreetmap.org/api/0.6/map.json";   // OpenStreetMap's own server, asked when no Overpass server answers
  const KEY = { gps: "crossing-memory.gps.v1", demo: "crossing-memory.demo.v1" };
  const RUNS_KEY = "crossing-memory.runs.v1";                 // the results of my finished GPS runs, newest first
  const STUDY = new URLSearchParams(location.search).has("study");   // the link given to a participant: only the Run view
  if (STUDY) document.body.dataset.study = "";
  const GOOD_M = 40;                                          // a GPS position is used when it is accurate to this or better
  const VIEWS = ["run", "demo", "why"];
  const calm = matchMedia("(prefers-reduced-motion: reduce)"), wide = matchMedia("(min-width: 1000px)");
  const kept = {};                                            // the saved crossings of each kind, also held here in case the browser stores nothing
  let kind = "demo", memory = recall("demo"), run = null, speed = 6;
  let problem = null;                                         // why a run could not start or had to end: { pill, text }, shown until the next start
  let pastRuns = (() => { try { return JSON.parse(localStorage.getItem(RUNS_KEY) || "[]"); } catch (e) { return []; } })();
  function keepRun(v) {                                       // a finished GPS run is kept on this phone, so the next start cannot lose it
    pastRuns.unshift({ at: Date.now(), elapsed: Math.round(v.elapsed), time: Math.round(v.moving), off: Math.round(v.paused),
      km: +(v.distance / 1000).toFixed(2), crossings: run.book.waits(), log: run.notes.slice() });
    pastRuns = pastRuns.slice(0, 30);
    try { localStorage.setItem(RUNS_KEY, JSON.stringify(pastRuns)); } catch (e) { /* private window: kept for this page only */ }
  }
  function useMemory(which) {                                 // whose saved crossings are on screen: my GPS runs', or the demo's
    if (kind === which) return;
    kind = which; memory = recall(kind);
    mapSaved(); Plan.refresh();
  }
  let frozen = false;                                         // a replay held still
  let forgotten = null;                                       // the crossings just forgotten, kept for Undo
  const asking = new Set();                                   // map questions of the run in progress, so they can be dropped when it ends
  const overruled = { at: -1e9 };                             // when I last tapped the overrule button: a second tap straight after does nothing

  // ---------------------------------------------------------------- memory: the saved crossings
  function load(which) { try { return JSON.parse(localStorage.getItem(KEY[which]) || "[]"); } catch (e) { return []; } }
  function recall(which) { return kept[which] || (kept[which] = load(which)); }
  function store(which) { try { localStorage.setItem(KEY[which], JSON.stringify(recall(which))); } catch (e) { /* private window: memory lasts for this page only */ } }

  // ---------------------------------------------------------------- the map service: are there traffic lights here?
  const signalled = tags => tags.highway === "traffic_signals" || tags.crossing === "traffic_signals" || tags["crossing:signals"] === "yes";
  function nearestSignal(nodes, p) {
    let best = null;
    for (const n of nodes) {
      const d = metres(p, n);
      if (d <= K.MAP_M && signalled(n.tags || {}) && (!best || d < best.d)) best = { d, lat: n.lat, lon: n.lon };
    }
    return best;
  }
  function junction(nodes, signal) {                          // the signals of the junction that `signal` belongs to: each within JOIN_M of another
    const lights = nodes.filter(n => signalled(n.tags || {})).map(n => ({ lat: n.lat, lon: n.lon }));
    const found = [{ lat: signal.lat, lon: signal.lon }];
    for (let grew = true; grew;) {
      grew = false;
      for (const n of lights) if (!found.some(f => metres(f, n) < 0.5) && found.some(f => metres(f, n) <= K.JOIN_M)) { found.push(n); grew = true; }
    }
    return found;
  }
  const timerCrossing = c => ({ lat: c.lat, lon: c.lon, id: c.id, points: c.points || [] });   // a saved crossing as the timer takes it
  async function askServer(url, query, group) {
    const stop = new AbortController(), timer = setTimeout(() => stop.abort(), kind === "demo" ? 3000 : 9000);
    if (group) group.add(stop);
    try {
      const reply = await fetch(url, { method: "POST", body: "data=" + encodeURIComponent(query), signal: stop.signal,
        headers: { "Content-Type": "application/x-www-form-urlencoded" } });
      if (!reply.ok) throw new Error("status " + reply.status);
      const answer = await reply.json();                      // a busy server sends a page of text, which fails here
      if (answer.remark || !Array.isArray(answer.elements)) throw new Error("no answer");
      return answer.elements;
    } finally { clearTimeout(timer); if (group) group.delete(stop); }
  }
  const askAny = (query, group) => Promise.any(OVERPASS.map(url => askServer(url, query, group)));   // every server is asked; the first real answer is used
  async function askOsm(p, radius, group) {                   // everything OpenStreetMap has in a small box around me; the lights are picked out of it
    const stop = new AbortController(), timer = setTimeout(() => stop.abort(), 9000);
    if (group) group.add(stop);
    try {
      const dLat = radius / 111195, dLon = dLat / Math.cos(p.lat * Math.PI / 180);
      const box = [p.lon - dLon, p.lat - dLat, p.lon + dLon, p.lat + dLat].map(v => v.toFixed(6)).join(",");
      const reply = await fetch(`${OSM_API}?bbox=${box}`, { signal: stop.signal });
      if (!reply.ok) throw new Error("status " + reply.status);
      const answer = await reply.json();
      if (!Array.isArray(answer.elements)) throw new Error("no answer");
      return answer.elements.filter(e => e.type === "node" && e.tags);
    } finally { clearTimeout(timer); if (group) group.delete(stop); }
  }
  // The lights around a place. The Overpass servers are asked first; they are public and often busy, so if none has
  // answered after 4 s, or all have failed, OpenStreetMap's own server is asked as well. The first real answer is used.
  function askAround(p, radius, group) {
    const query = `[out:json][timeout:10];node(around:${radius},${p.lat.toFixed(6)},${p.lon.toFixed(6)})["highway"~"^(traffic_signals|crossing)$"];out body;`;
    const overpass = askAny(query, group);
    const patience = new Promise(resolve => setTimeout(resolve, 4000));
    const osm = Promise.race([overpass.then(() => new Promise(() => {}), () => null), patience]).then(() => askOsm(p, radius, group));
    return Promise.any([overpass, osm]);
  }
  function knownSignals(p) {                                  // a replay or a run of my own: where the lights around are already known
    if (kind !== "demo") return null;
    const known = Demo.SIGNALS.concat(Plan.signals().map(s => ({ lat: s.lat, lon: s.lon, tags: { highway: "traffic_signals" } })));
    const signal = nearestSignal(known, p);
    if (signal || metres(p, Demo.JUNCTION) < 400 || Plan.covers(p)) return { reached: true, source: "the copy of OpenStreetMap kept in the app", signal, points: signal ? junction(known, signal) : [] };
    return null;
  }
  async function askMap(p) {
    const here = knownSignals(p);
    if (here) return here;
    // wide enough to take in the rest of the junction: lights within MAP_M of me, and those within JOIN_M of them, twice over
    for (let attempt = 0; attempt < 3; attempt++) {           // a busy map service is asked again; the pause is counted back, so a late answer costs nothing
      try {
        const nodes = await askAround(p, K.MAP_M + 2 * K.JOIN_M, asking), signal = nearestSignal(nodes, p);
        return { reached: true, source: "OpenStreetMap", signal, points: signal ? junction(nodes, signal) : [] };
      } catch (e) { /* nothing answered this time */ }
      if (!run || run.done) break;
      await new Promise(resolve => setTimeout(resolve, 1500));
    }
    return { reached: false };
  }

  // ---------------------------------------------------------------- the street map on screen
  const INK = "#14213D", TEAL = "#0E7C7B", AMBER = "#D9730D";
  const notes = { hint: null, tiles: null };                  // one note over the map: what to do now, else what went wrong
  let chart = null, drawn = null;                             // the map, and what is drawn on it
  function mapNote(which, text) {
    notes[which] = text || null;
    const el = $("#mapnote"), show = notes.hint || notes.tiles;
    el.hidden = !show;
    if (show && el.textContent !== show) el.textContent = show;
  }
  function setUpMap() {
    if (!window.L) return mapNote("tiles", "The street map did not load, so the route is drawn without streets.");
    document.body.classList.add("has-map");
    chart = L.map("map", { zoomControl: false }).setView([Demo.JUNCTION.lat, Demo.JUNCTION.lon], 17);
    L.control.zoom({ position: "bottomright" }).addTo(chart);
    const tiles = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' }).addTo(chart);
    let loaded = 0, failed = 0;
    tiles.on("tileload", () => { loaded += 1; if (notes.tiles) mapNote("tiles", null); });
    tiles.on("tileerror", () => { failed += 1; if (!loaded && failed >= 3) mapNote("tiles", "The street map is not loading. Check the connection. The route is still drawn."); });
    drawn = { saved: L.layerGroup().addTo(chart), route: L.layerGroup().addTo(chart), here: L.layerGroup().addTo(chart),
      me: null, line: null, lineKind: null, last: null, follow: true };
    chart.on("dragstart", () => {                             // I moved the map myself: it stops following me until I ask
      if (!run || run.done) {                                 // before a run: the dot stays, the map stops moving with it
        if (here.seen && document.body.dataset.view === "run") { here.follow = false; $("#recenter").hidden = false; }
        return;
      }
      drawn.follow = false; $("#recenter").hidden = false;
    });
    mapSaved();
  }
  function freeArea() {                                       // the part of the map that is not under the clock
    const wrap = $(".mapwrap").getBoundingClientRect(), c = $(".clock").getBoundingClientRect();
    if (!wide.matches || c.right <= wrap.left) return { tl: [44, 44], br: [44, 44] };
    const right = c.right - wrap.left;
    return wrap.width - right >= 300 ? { tl: [right + 44, 44], br: [56, 56] } : { tl: [44, Math.min(wrap.height - 140, c.bottom - wrap.top + 30)], br: [44, 44] };
  }
  function follow(at, animate) {                              // a replay: the whole way is on screen, so only keep me inside it
    const f = freeArea();
    chart.panInside(at, { paddingTopLeft: f.tl, paddingBottomRight: f.br, animate });
  }
  function centre(at, animate) {                              // put me in the middle of the part of the map that is not under the clock
    const f = freeArea(), size = chart.getSize(), zoom = Math.max(chart.getZoom(), 16);
    const middle = L.point((f.tl[0] + size.x - f.br[0]) / 2, (f.tl[1] + size.y - f.br[1]) / 2);
    const want = chart.project(L.latLng(at), zoom).subtract(middle.subtract(size.divideBy(2)));
    chart.setView(chart.unproject(want, zoom), zoom, { animate });
  }
  function fit(points) {
    if (!chart || points.length < 2) return;
    const f = freeArea();
    chart.fitBounds(L.latLngBounds(points.map(p => [p.lat, p.lon])), { paddingTopLeft: f.tl, paddingBottomRight: f.br, maxZoom: 18 });
  }
  function mapSaved() {                                       // the saved crossings, each with its 30 m circle and the lights the map gave
    if (!chart) return;
    drawn.saved.clearLayers();
    for (const c of memory) {
      const spots = [c].concat(c.points || []);               // where I stopped, and the lights of that junction
      if (c.off) {                                            // kept, but not used: I rarely stop here
        for (const q of spots) L.circle([q.lat, q.lon], { radius: K.ZONE_M, color: "#566072", weight: 1.2, dashArray: "3 6", fill: false, interactive: false }).addTo(drawn.saved);
        L.circleMarker([c.lat, c.lon], { radius: 5, color: "#fff", weight: 2, fillColor: "#566072", fillOpacity: 1 }).bindTooltip("Not used: I rarely stop here").addTo(drawn.saved);
        continue;
      }
      for (const q of spots) L.circle([q.lat, q.lon], { radius: K.ZONE_M, stroke: q === c, color: AMBER, weight: 1.5, dashArray: "6 5", fillColor: AMBER, fillOpacity: q === c ? 0.12 : 0.06, interactive: false }).addTo(drawn.saved);
      for (const q of c.points || []) if (!c.signal || metres(q, c.signal) > 0.5) L.circleMarker([q.lat, q.lon], { radius: 5, color: INK, weight: 1.5, fill: false }).bindTooltip("Lights of the same junction").addTo(drawn.saved);
      if (c.signal) {
        L.polyline([[c.lat, c.lon], [c.signal.lat, c.signal.lon]], { color: INK, weight: 1.5, dashArray: "2 4", interactive: false }).addTo(drawn.saved);
        L.circleMarker([c.signal.lat, c.signal.lon], { radius: 9, color: INK, weight: 2.5, fill: false })
          .bindTooltip(`Traffic lights on the map, ${c.signal_m} m from where I stopped`).addTo(drawn.saved);
      }
      L.circleMarker([c.lat, c.lon], { radius: 6, color: "#fff", weight: 2, fillColor: AMBER, fillOpacity: 1 })
        .bindTooltip(`Saved crossing · ${c.stops} ${c.stops === 1 ? "stop" : "stops"}`).addTo(drawn.saved);
    }
  }
  function mapStart() {                                       // a new run: clear the last route
    if (!chart) return;
    drawn.route.clearLayers();
    Object.assign(drawn, { me: null, line: null, lineKind: null, last: null, follow: true });
    $("#recenter").hidden = true;
    mapSaved();
  }
  function mapFix(fix, paused) {                              // every position: move me, and grow the route
    if (!chart) return;
    const at = [fix.lat, fix.lon], lineKind = paused ? "waited" : "ran";
    if (!drawn.me) {
      drawn.me = L.circleMarker(at, { radius: 8, color: "#fff", weight: 3, fillColor: INK, fillOpacity: 1, interactive: false }).addTo(drawn.route);
      chart.setView(at, 18, { animate: false });
    }
    if (lineKind !== drawn.lineKind) {
      drawn.line = L.polyline(drawn.last ? [drawn.last] : [], { color: paused ? AMBER : TEAL, weight: paused ? 8 : 5, opacity: 0.9, lineCap: "round", interactive: false }).addTo(drawn.route);
      drawn.lineKind = lineKind;
    }
    drawn.line.addLatLng(at);
    drawn.last = at;
    drawn.me.setLatLng(at).bringToFront();
    if (drawn.follow) { if (run.source === "gps") centre(at, true); else follow(at, false); }   // on a run of my own the map moves with me
  }
  function mapTag(p, text, kindOfTag) {                       // a label on the map where the timer decided something
    if (!chart || !p) return;
    L.tooltip({ permanent: true, direction: "right", offset: [12, 0], className: kindOfTag })
      .setLatLng([p.lat, p.lon]).setContent(text).addTo(drawn.route);
  }
  function mapEnd() { if (run) fit(run.track); }              // the run is over: show all of it

  // ---------------------------------------------------------------- the three views
  function setView(name, quiet) {
    if (!VIEWS.includes(name) || STUDY) name = "run";
    document.body.dataset.view = name;
    if (name !== "demo") sizeMap(null, false);              // a map pulled bigger in Demo goes back to its own size elsewhere
    if (!liveNow()) {                                         // before a run, the Run view shows this phone's own crossings and the Demo its own
      if (name === "run") useMemory("gps"); else if (name === "demo") useMemory("demo");
      if (name === "run" && !run && memory.length && !here.seen) fit(memory.length > 1 ? memory : [memory[0], { lat: memory[0].lat + 0.0009, lon: memory[0].lon }, { lat: memory[0].lat - 0.0009, lon: memory[0].lon }]);
    }
    if (name === "run") track();                             // the first time the Run view shows, the phone is asked where I am
    showHere();
    if (name !== "run" && !liveNow()) $("#recenter").hidden = true;
    $$(".views button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.go === name)));
    if (!quiet) { try { history.replaceState(null, "", "#" + name); } catch (e) { /* a page opened from a file */ } }
    $("main").scrollTop = 0;
    planLayer(); paint();
    requestAnimationFrame(() => {                             // the map and the graph take their new size
      if (chart) { chart.invalidateSize(); if (name === "demo" && !liveNow()) Plan.fit();   // the whole of my own run on the map as it is now
 if (run && !run.done && drawn.last && drawn.follow) { if (run.source === "gps") centre(drawn.last, false); else follow(drawn.last, false); } }
      Plan.redraw();
    });
  }

  const planLayer = () => Plan.show(document.body.dataset.view === "demo" || !!(run && run.planned));   // my own run's pins and way: in Demo, or while it plays

  // ---------------------------------------------------------------- a run
  const liveNow = () => !!(run && !run.done), liveGps = () => liveNow() && run.source === "gps";
  function begin(source, title) {
    end(true);
    problem = null; frozen = false; forgotten = null; overruled.at = -1e9;
    kind = source; memory = recall(kind);
    run = { source, title, track: [], lastReading: null, fix: null, timer: null, clock: () => Date.now() / 1000, done: false, started: null,
      back: null, accuracy: null, lost: false, unreached: null, notes: [], endedAt: 0 };
    const here = run;
    run.book = Visits.createBook({ memory: () => memory, K, reach,
      use: c => { if (here.timer && !here.timer.crossings().some(x => x.id === c.id)) here.timer.addCrossing(timerCrossing(c)); },
      drop: c => { if (here.timer) here.timer.removeCrossing(c.id); },
      changed: () => { store(kind); mapSaved(); Plan.refresh(); },
      say: text => note(here.clock(), text) });
    run.timer = createTimer({ crossings: run.book.active().map(timerCrossing), onEvent: e => react(e),
      isCrossing: () => null });                              // the map's answer comes later: see "stop" in react()
    $("#log").innerHTML = "";
    Plan.clear();
    note(null, title);
    mapStart();
    paint(); Plan.lock(); planLayer();
  }
  function stopSensors() {
    if (!run) return;
    if (run.lock) { run.lock.release().catch(() => {}); run.lock = null; }
  }
  function end(quiet) {
    if (!run) return;
    stopSensors();
    for (const a of asking) a.abort();                        // a map answer that comes after the end changes nothing
    asking.clear();
    const started = run.timer.started(), wasLive = !run.done;
    if (wasLive && started) run.timer.finish(run.clock());    // an open pause ends at the last reading that vouches for it
    if (wasLive && !quiet && started) {
      const v = run.timer.view(run.clock());
      note(run.clock(), `Run ended. Time ${clockText(v.moving)}, with ${Math.round(v.paused)} s of waiting taken off.`);
    }
    run.done = true; run.finalView = started ? run.timer.view(run.clock()) : null; run.endedAt = performance.now();
    if (wasLive && started && run.source === "gps") keepRun(run.finalView);
    if (wasLive && !quiet && started) mapEnd();
    if (wasLive && run.planned) planProgress(true);
    $$("[data-replay], #playplan").forEach(b => b.classList.remove("on"));
    $("#recenter").hidden = true;
    if (!started) { run = null; if (!quiet) $("#log").innerHTML = ""; }     // nothing was run
    if (!quiet) { showHere(); paint(); Plan.lock(); }
  }

  function onFix(fix) {                                       // a position from the device, or from a replay
    if (!run || run.done) return;
    run.fix = fix;
    const due = run.lastReading === null || fix.t - run.lastReading >= K.READING_S - 0.01;
    if (!due) return mapFix(fix, run.timer.view(fix.t).state === "paused");
    run.lastReading = fix.t;                                  // one reading every READING_S seconds, as the rule was tested
    if (run.started === null) run.started = fix.t;
    run.timer.reading(fix.t, { lat: fix.lat, lon: fix.lon });
    if (run.drop) { note(run.drop.t, "Moved on without slowing. The count is dropped."); run.drop = null; }
    const v = run.timer.view(fix.t);
    if (!v.near || v.near.d > K.ZONE_M) run.zone = null;      // clear of every saved crossing
    run.book.at(fix);
    run.track.push({ t: fix.t, lat: fix.lat, lon: fix.lon, paused: v.state === "paused" });
    mapFix(fix, v.state === "paused");
  }

  function takenBack(seconds) {                               // the moment the clock runs backwards: shown, not just done
    if (seconds >= 1) run.back = { amount: Math.round(seconds), t0: performance.now() };
    if (run.source === "gps" && navigator.vibrate) navigator.vibrate([70, 60, 70]);     // a pause I can feel without looking
  }
  // Which visits were stops and which were passes, and whether a crossing is still used, is kept by visits.js (run.book).
  function byHand(e) {                                        // I said this is a crossing, or took back my "not a crossing"
    const c = (e.undo && run.book.undo()) || run.book.byHand(e.p, e.crossing);
    run.zone = c.id;
  }
  function react(e) {                                         // what the rule just decided
    if (e.type === "arrive") {                                // said as I come up to a crossing, not again as I leave it
      const same = run.zone === e.crossing.id, closer = same && e.distance < run.zoneD;
      if (!same) note(e.t, `Saved crossing ${Math.round(e.distance)} m away. Counting the wait from now, in case I stop.`);
      else if (closer && run.drop) note(e.t, `Still moving, now ${Math.round(e.distance)} m from it. The count starts again from here.`);
      if (!same || closer) run.drop = null;
      run.said = !same || closer; run.zone = e.crossing.id; run.zoneD = e.distance;
    }
    if (e.type === "drop") run.drop = run.said ? e : null;    // said after this reading, unless the count starts again closer in
    if (e.type === "resume") {
      note(e.t, (e.mode === "saved" ? `Moved more than ${K.HOLD_M} m away.` : "The reading is no longer slow.") + ` Running again. ${Math.round(e.wait)} s of waiting is off the time.`);
      mapTag(run.waitedAt, `&minus;${Math.round(e.wait)} s`, "took");
      if (run.source === "gps" && navigator.vibrate) navigator.vibrate(120);
    }
    if (e.type === "back") { takenBack(e.seconds); note(e.t, `GPS readings are back and I am still at the crossing. The ${Math.round(e.seconds)} s without them are off the time.`); }
    if (e.type === "overruled") {                             // I said: that was not a wait at a crossing
      note(e.t, `Overruled by me: not a crossing wait. The ${Math.round(e.seconds)} s are back on the time.`);
      run.back = null;
      const out = run.book.reject(e.crossing);               // the pause comes off the visit it belonged to
      if (out && out.forgotten) note(e.t, "The crossing saved a moment ago is forgotten again.");
      mapTag(e.p, "counts", "counts");
    }
    if (e.type === "stop") {                                  // stopped at a place that is not saved: the map decides whether the timer may pause
      note(e.t, "Two slow readings in a row at a place that is not saved. Asking the map if this is a crossing.");
      const at = e.t, p = e.p, id = e.id, forRun = run;
      askMap(p).then(map => {
        if (run !== forRun || forRun.done) return;            // the run is over: a late answer changes nothing
        if (!run.timer.waiting(id)) return;                   // I have already said what this stop was: the map's answer is not counted on top
        if (!map.reached) { run.unreached = id; note(at, "The map could not be reached, so the timer keeps running here."); return run.timer.answer(id, false); }
        if (!map.signal) { note(at, `Asked ${map.source}: no traffic lights within ${K.MAP_M} m. This stop counts, and nothing is taken off.`); return run.timer.answer(id, false); }
        const { c: crossing, again } = run.book.confirm(p, map.signal, map.points);           // saved, or if one is saved here already, that one is used
        run.zone = crossing.id;
        const lights = (crossing.points || []).length;
        note(at, `Asked ${map.source}: traffic lights ${Math.round(map.signal.d)} m away. This is a crossing, and it is ${again ? "already saved" : "now saved"}${!again && lights > 1 ? `, with the ${lights} lights of this junction` : ""}.`);
        run.timer.answer(id, true);                           // now the timer may pause, counted from the first slow reading
        paint();
      });
    }
    if (e.type === "nocrossing") mapTag(e.p, e.id === run.unreached ? "not checked" : "counts", "counts");
    if (e.type === "late") {                                  // the wait is taken off after I had moved on
      if (e.by === "me") byHand(e);
      note(e.t, e.undo ? `Undone by me: that was a crossing after all. The ${Math.round(e.wait)} s I waited there are taken off again.`
        : e.by === "me" ? `Overruled by me: that was a crossing. The ${Math.round(e.wait)} s I waited there are taken off, and it is saved.`
        : `I had already moved on. The ${Math.round(e.wait)} s I waited there are taken off.`);
      mapTag(e.p, `&minus;${Math.round(e.wait)} s`, "took");
      takenBack(e.wait);
    }
    if (e.type !== "pause") return;
    run.waitedAt = e.p;
    takenBack(e.takenBack);
    if (e.undo) { byHand(e); return note(e.t, `Undone by me: this is a crossing after all. Paused again, with the ${Math.round(e.takenBack)} s since it began taken off.`); }
    if (e.mode === "saved") {
      note(e.t, e.drifted ? `Slow reading at a saved crossing, after moving on from where I arrived. Paused, and the ${Math.round(e.takenBack)} s since the reading before are taken off.`
        : `Slow reading at a saved crossing. Paused, and the ${Math.round(e.takenBack)} s since I arrived are taken off.`);
      const mine = memory.find(c => c.id === e.crossing.id);
      if (mine) run.book.pause(mine);
      return;
    }
    if (e.by === "me") {
      byHand(e);
      return note(e.t, `Overruled by me: this is a crossing. Paused, counted from the first slow reading: ${Math.round(e.takenBack)} s taken off, and it is saved.`);
    }
    note(e.t, `Paused, counted from the first slow reading: ${Math.round(e.takenBack)} s taken off.`);
  }

  // ---------------------------------------------------------------- where the positions come from
  // One stream of positions for the whole visit, as running apps have it: it starts when the Run view is first shown, puts
  // my dot on the map before any run, and a GPS run takes its readings from it.
  // `fix` is the last position good enough to time a run with; `seen` is the last of any accuracy, which only moves my dot
  const here = { watch: undefined, fix: null, seen: null, accuracy: null, lost: false, blocked: false, follow: true, dot: null, ring: null,
    heard: 0, retry: null };                                  // when the phone last gave a position, and a restart waiting to happen
  const QUIET_S = 12;                                         // the phone silent this long while the page is in view: start the stream again
  const BLOCKED = () => ({ pill: "Location blocked", text: /iPhone|iPad/.test(navigator.userAgent)
    ? "This page may not use location. In Settings, open Apps, then Safari, then Location, and choose Ask or Allow. Come back and reload."
    : "This page may not use location. Allow location for this site in the browser’s site settings, then reload." });
  function track(again) {
    if (!window.isSecureContext || !navigator.geolocation) return;
    if (here.watch !== undefined && !again) return;
    if (here.watch !== undefined) navigator.geolocation.clearWatch(here.watch);
    if (here.retry) { clearTimeout(here.retry); here.retry = null; }
    here.blocked = false; here.heard = performance.now();
    here.watch = navigator.geolocation.watchPosition(pos => {
      here.heard = performance.now();
      here.blocked = false; here.lost = false; here.accuracy = pos.coords.accuracy;
      if (problem && problem.pill === "Location blocked") problem = null;   // allowed after all
      const fix = { t: pos.timestamp / 1000, lat: pos.coords.latitude, lon: pos.coords.longitude };
      here.seen = fix;                                        // indoors the phone guesses from Wi-Fi: the dot still follows, with a wide circle
      if (pos.coords.accuracy <= GOOD_M) here.fix = fix;
      if (liveGps()) {
        run.accuracy = pos.coords.accuracy; run.lost = false;
        if (pos.coords.accuracy <= GOOD_M) onFix(fix);
      }
      showHere(); paint();
    }, err => {
      if (err.code === 1) {                                   // no permission: say so, and ask again only when Start run is pressed
        here.blocked = true; here.watch = undefined; here.fix = here.seen = null; showHere();
        if (liveGps()) return giveUp(BLOCKED(), run.before);
        if (!run) problem = BLOCKED();
        return paint();
      }
      here.lost = true;                                       // no position for now: say so, and ask the phone again
      if (liveGps()) run.lost = true;                         // if no position follows within 2 s (an error alone is passing)
      const at = performance.now();
      if (!here.retry) here.retry = setTimeout(() => { here.retry = null; if (here.heard < at && here.watch !== undefined && !here.blocked) track(true); }, 2000);
      paint();
    }, { enableHighAccuracy: true, maximumAge: 0, timeout: 20000 });
  }
  // Safari stops a stream of positions when the phone is locked or the page is put away, and does not always start it
  // again by itself; nor does it say so. So the stream is started afresh when the page comes back, and whenever the phone
  // has been silent too long while the page is in view.
  function wake() { if (here.watch !== undefined && !here.blocked && document.visibilityState === "visible") track(true); }
  addEventListener("pageshow", e => { if (e.persisted) wake(); });
  setInterval(() => { if (performance.now() - here.heard > QUIET_S * 1000) wake(); }, 3000);
  function showHere() {                                       // my dot before a run, and after one; during a run the run's own dot is me
    if (!chart) return;
    const visible = here.seen && document.body.dataset.view === "run" && !liveGps();
    if (!visible) { drawn.here.clearLayers(); here.dot = here.ring = null; return; }
    const at = [here.seen.lat, here.seen.lon], weak = here.accuracy > GOOD_M;
    if (!here.dot) {
      here.ring = L.circle(at, { radius: here.accuracy || 10, stroke: false, fillColor: TEAL, fillOpacity: 0.12, interactive: false }).addTo(drawn.here);
      here.dot = L.circleMarker(at, { radius: 8, color: "#fff", weight: 3, fillColor: TEAL, fillOpacity: 1, interactive: false }).addTo(drawn.here);
    }
    here.ring.setLatLng(at).setRadius(Math.max(5, here.accuracy || 10)).setStyle({ fillOpacity: weak ? 0.18 : 0.12 });
    here.dot.setLatLng(at).setStyle({ fillColor: weak ? "#7A8699" : TEAL });   // grey while the phone is only guessing
    if (here.follow && !run) centre(at, !!here.centred);     // the map jumps to me once, then moves with me while I wait to start
    here.centred = true;
  }
  function startGps() {
    problem = null;
    if (!window.isSecureContext) { problem = { pill: "Can’t start", text: "GPS needs this page opened over https." + (STUDY ? "" : " Open Demo to try the timer here.") }; return paint(); }
    if (!navigator.geolocation) { problem = { pill: "Can’t start", text: "This browser gives no position." + (STUDY ? "" : " Open Demo to try the timer here.") }; return paint(); }
    const before = kind;
    begin("gps", "Run with this device's GPS");
    run.before = before;
    showHere();                                               // the run's own dot takes over from here
    if (here.watch === undefined) track(true);               // not following yet, or refused before: ask again now
    else if (here.fix && Date.now() / 1000 - here.fix.t < 10) {   // a fresh position: the clock starts now, where I stand
      run.accuracy = here.accuracy;
      onFix({ t: Date.now() / 1000, lat: here.fix.lat, lon: here.fix.lon });
    }
    keepAwake();
  }
  function keepAwake() {                                      // the screen stays on during a GPS run, also after the page was hidden and shown again
    if (!navigator.wakeLock || !liveGps()) return;
    navigator.wakeLock.request("screen").then(lock => { if (liveGps()) run.lock = lock; else lock.release().catch(() => {}); }).catch(() => {});
  }
  function giveUp(text, before) {                             // the device will not give a position
    if (run.timer.started()) { end(); problem = { pill: "Run ended", text: "Location was switched off, so the run ended here." }; return paint(); }
    stopSensors();
    run = null; kind = before; memory = recall(kind);
    $("#log").innerHTML = "";
    problem = text;
    mapStart(); showHere(); paint(); Plan.lock();
  }
  const atJunction = c => metres(c, Demo.JUNCTION) < 60;      // the crossing the replays pass
  const demoSaved = () => recall("demo").some(atJunction);
  function startReplay(name) {
    if (liveGps()) return;
    if (name !== "first" && !demoSaved()) return;             // replays 2 and 3 pass the crossing that replay 1 saves
    const cleared = name === "first" && demoSaved();          // a first visit: the crossing must not be in memory yet
    if (cleared) { kept.demo = recall("demo").filter(c => !atJunction(c)); store("demo"); }
    begin("demo", "Replay " + ({ first: "1: first visit", again: "2: same crossing, another day", green: "3: green light" })[name]);
    run.replayName = name;
    if (cleared) { note(null, "Forgot the saved crossing here, so this plays as a first visit."); Plan.refresh(); }
    document.querySelector(`[data-replay="${name}"]`).classList.add("on");
    const fixes = Demo.fixes(name);
    let i = 0;
    play(() => fixes[i++] || null);
  }
  function startPlanned() {                                   // a run of my own: positions come from the speed line as it is at each moment
    if (liveGps() || !Plan.ready()) return;
    begin("demo", "My own run");
    run.planned = true; planLayer();
    $("#playplan").classList.add("on");
    const source = Plan.runner();
    play(() => source.next());
    planProgress(false); Plan.lock();
  }
  function play(next) {
    run.replay = { next, at: 0, last: performance.now(), lastT: 0 };
    run.clock = () => run.replay.at;
  }
  function stepReplay(now) {                                  // move the replay's own clock forward and hand over the positions due
    const r = run.replay, dt = Math.min(0.25, (now - r.last) / 1000);
    r.last = now;
    if (!frozen) r.at += dt * speed;
    if (r.due === undefined) r.due = r.next();
    while (r.due && r.due.t <= r.at) { onFix(r.due); r.lastT = r.due.t; r.due = r.next(); }
    if (!r.due) { r.at = r.lastT; end(); }
  }
  function planProgress(done) {                               // the speed graph shows where I am and where the timer was paused
    const now = run.clock(), v = run.timer.view(now), spans = run.timer.spans().map(s => [s.start, s.end]);
    if (v.pausedSince !== null && v.pausedSince !== undefined) spans.push([v.pausedSince, now]);
    Plan.progress(now, spans, done);
  }

  // ---------------------------------------------------------------- the screen
  const clockText = s => { s = Math.max(0, Math.round(s)); return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0"); };
  const waitText = s => { s = Math.round(s); return s < 60 ? s + " s" : clockText(s); };
  const put = (sel, text) => { const el = $(sel); if (el.textContent !== text) el.textContent = text; };
  const html = (sel, text) => { const el = $(sel); if (el.dataset.was !== text) { el.dataset.was = text; el.innerHTML = text; } };
  function note(t, text) {
    const li = document.createElement("li"), when = run && run.started !== null && t !== null ? clockText(t - run.started) : "";
    li.innerHTML = `<span>${when}</span>`; li.append(text);
    $("#log").prepend(li);
    if (run) run.notes.push((when ? when + "  " : "") + text);
  }
  function row(id, value, tone) { const el = $(id); if (el.textContent !== value) el.textContent = value; el.dataset.tone = tone || ""; }

  function paint() {
    const live = liveNow(), gps = liveGps(), now = run ? run.clock() : 0, started = !!(run && run.timer.started());
    const v = started ? (run.done ? run.finalView : run.timer.view(now)) : null;
    const state = !run ? "ready" : run.done ? "ended" : !started ? (run.source === "gps" ? "locating" : "running") : v.state;
    const body = document.body, off = v ? Math.round(v.paused) : 0;
    const unreached = !!(v && v.refused && v.stopId === run.unreached);
    body.dataset.state = state;
    if (live) body.dataset.live = run.source; else delete body.dataset.live;

    // the one thing to read at a glance: the state, then one sentence
    const finding = state === "ready" && !problem && body.dataset.view === "run" && here.watch !== undefined && !here.fix;
    const pill = state === "ready" ? (problem ? [problem.pill, "problem"] : finding ? ["Finding GPS", "note"] : ["Ready", ""]) : state === "ended" ? ["Run ended", "note"] : state === "locating" ? ["Finding GPS", "note"]
      : state === "paused" ? (v.overdue ? ["No GPS", "note"] : ["Paused", "wait"]) : v && v.asking ? ["Checking the map", "note"]
      : unreached ? ["Map not reached", "note"] : v && v.refused ? ["Not a crossing", "note"] : ["Running", "go"];
    put("#state", pill[0]); $("#state").dataset.tone = pill[1];
    let line;
    if (state === "ready") line = (problem && problem.text)   // no instructions before a run: the three buttons are explained in Why
      || (body.dataset.view === "run" && here.accuracy !== null && here.accuracy > GOOD_M ? `GPS is weak (about ${Math.round(here.accuracy)} m). Waiting for a better signal.` : "");
    else if (state === "locating") line = run.accuracy !== null && run.accuracy > GOOD_M ? `GPS is weak (about ${Math.round(run.accuracy)} m). Waiting for a better signal.`
      : run.lost ? "No position yet. Check that location is on, and move to open sky." : "Looking for your position…";
    else if (state === "ended") line = (problem && problem.text) || "";   // the pill already says "Run ended"
    else if (state === "paused" && v.overdue) line = "No good GPS reading. The timer counts on until one shows I am still here.";
    else if (gps && run.accuracy !== null && run.accuracy > GOOD_M) line = `GPS is weak (about ${Math.round(run.accuracy)} m). Waiting for a better signal.`;
    else if (gps && run.lost) line = "GPS signal lost. Waiting for it to come back.";
    else if (state === "paused") line = `Waiting at a ${v.mode === "saved" ? "saved crossing" : "crossing"}. The wait is coming off the time.`;
    else line = !v ? "" : v.anchor ? "Saved crossing here. If I stop, the wait since I arrived comes off."
      : v.asking ? "Stopped at a new place. Asking the map if it is a crossing."
      : unreached ? "Couldn’t check the map. The timer keeps running."
      : v.refused ? "Not a crossing. This stop counts."
      : run.replay ? `${run.title}, ${speed === 1 ? "in real time" : speed + " times faster"}${frozen ? ", frozen" : ""}.` : "";
    put("#line", line);
    $("#line").dataset.tone = problem && (state === "ready" || state === "ended") ? "problem" : "";
    // before a run: the crossings this phone already holds, which change how the timer acts, and a way to clear them
    const onPhone = $("#onphone"), justForgot = !!(forgotten && forgotten.kind === "gps" && !memory.length);
    onPhone.hidden = live || kind !== "gps" || !(memory.length || justForgot);
    if (!onPhone.hidden) {
      const n = justForgot ? forgotten.list.length : memory.length, words = n + (n === 1 ? " saved crossing" : " saved crossings");
      put("#onphonetext", justForgot ? `Forgot ${words}.` : `${words} on this phone.`);
      put("#onphonebutton", justForgot ? "Undo" : "Forget");
    }

    // the clock; when a wait is taken back it counts down to the new time, with the amount beside the state
    let moving = v ? v.moving : 0, chip = "";
    if (live && run.back) {
      const age = performance.now() - run.back.t0, p = Math.min(1, age / 700);
      if (!calm.matches && p < 1) moving += run.back.amount * Math.pow(2, -10 * p);
      if (age < 2600) chip = `−${run.back.amount} s`; else run.back = null;
    }
    put("#time", clockText(moving));
    const back = $("#back");
    if (chip) { if (back.hidden || back.textContent !== chip) { back.textContent = chip; back.hidden = false; } } else back.hidden = true;
    put("#pace", v && v.pace ? clockText(v.pace) : "–:––");
    put("#distance", v ? (v.distance / 1000).toFixed(2) : "0.00");
    put("#off", String(off));
    const result = $("#result");
    result.hidden = state !== "ended";
    if (state === "ended") html("#result", v.paused >= 1
      ? `<span><b>${clockText(v.elapsed)}</b> start to end</span><span><b>${waitText(v.paused)}</b> waited at ${run.book.waits()} ${run.book.waits() === 1 ? "crossing" : "crossings"}</span>`
      : `<span><b>${clockText(v.elapsed)}</b> start to end</span><span><b>0 s</b> taken off</span>`);

    // one button: start, or end what is running
    const main = $("#main"), label = gps ? (started ? "Hold to end run" : "Cancel") : live ? (run.planned ? "End my run" : "End replay")
      : run && run.done && run.source === "gps" && body.dataset.view === "run" ? "New run"
      : body.dataset.view === "run" ? "Start run" : "Play replay 1";      // outside the Run view the first step is the demo, not a GPS hunt
    put("#mainlabel", label);
    main.classList.toggle("stop", live);
    main.setAttribute("aria-label", gps && started ? "End run: press and hold" : label);
    const freeze = $("#freeze");
    freeze.disabled = !(live && run.replay);
    put("#freeze", frozen ? "Continue replay" : "Freeze replay");
    // the timer alone decides when to pause; the runner can overrule it while a pause applies or just after.
    // The study link shows no such button, so that a participant's result is the timer's own.
    const over = $("#overrule");
    let say = null;
    if (live && v && !STUDY) {
      if (state === "paused") say = ["counts", v.byMe ? "Undo · not a crossing: keep counting" : "Not a crossing: keep counting"];
      else if (v.rejected) say = ["off", "Undo · this is a crossing: take the wait off"];
      else if (v.standing) say = ["off", "This is a crossing: take the wait off"];
      else if (v.tookOff && now - v.tookOff.ended < 30) say = ["counts", `Not a crossing: put the ${Math.round(v.tookOff.seconds)} s back`];
      else if (v.leftOn && v.leftOn.seconds >= 6 && now - v.leftOn.ended < 30) say = ["off", `That was a crossing: take ${Math.round(v.leftOn.seconds)} s off`];
    }
    const sinceWord = performance.now() - overruled.at;
    over.hidden = !say;
    over.disabled = sinceWord < 1500;                         // a second tap just after the first does nothing
    if (say) { over.dataset.to = say[0]; put("#overrule", say[1]); }

    // Demo: what can be played now
    const ready = demoSaved();
    $("#demobusy").hidden = !gps;
    for (const b of $$("[data-replay]")) b.disabled = gps || (b.dataset.replay !== "first" && !ready);   // 2 and 3 pass the crossing that 1 saves
    $("#replaynote").hidden = ready || gps;
    $("#playplan").disabled = gps || !Plan.ready();        // not while the pins make no run, or the way is still being found

    // Why: what the timer sees, and its memory
    if (state === "ended") { for (const id of ["#e-saved", "#e-slow", "#e-away", "#e-decide"]) row(id, "–"); }
    else if (!v) {
      row("#e-saved", memory.length ? "waiting for a reading" : "nothing saved yet"); row("#e-slow", "waiting for a reading"); row("#e-away", "–"); row("#e-decide", "–");
    } else {
      row("#e-saved", !v.near ? "no: nothing saved yet" : v.near.d <= K.ZONE_M ? `yes, ${Math.round(v.near.d)} m away` : `no: the nearest is ${Math.round(v.near.d)} m away`, v.near && v.near.d <= K.ZONE_M ? "yes" : "");
      row("#e-slow", v.v === null ? "waiting for a second reading" : `${v.v.toFixed(1)} m/s: ${v.slow ? "slow" : "not slow"}`, v.slow ? "yes" : "");
      row("#e-away", v.anchor ? `${Math.round(v.anchor.away)} m from where I arrived` + (v.anchor.away > K.HOLD_M ? ": yes" : ": not yet") : "– (not at a saved crossing)");
      const decide = v.state === "paused" ? (v.mode === "saved" ? "stay paused until I have moved away" : "stay paused until a reading is not slow")
        : v.anchor ? "pause as soon as a reading is slow" : v.asking ? "pause if the map shows a crossing here"
        : unreached ? "keep running: the map could not be checked" : v.refused ? "keep running: this is not a crossing" : v.lowRun === 1 ? "one slow reading: if the next is slow too, ask the map" : "keep running";
      row("#e-decide", decide, v.state === "paused" ? "paused" : "");
    }
    put("#memkind", kind === "gps" ? "from my GPS runs" : "for the demo");
    put("#memcount", memory.length + (memory.length === 1 ? " saved crossing" : " saved crossings"));
    const seen = c => c.last ? new Date(c.last).toLocaleDateString(undefined, { day: "numeric", month: "short" }) : "not recorded";
    html("#memlist", memory.map((c, i) => `<li><div><b>Crossing ${i + 1}${c.off ? " · not used: I rarely stop here" : ""}</b>`
      + `<span>${c.stops} ${c.stops === 1 ? "stop" : "stops"}, ${c.passes || 0} ${c.passes === 1 ? "pass" : "passes"} · last seen ${seen(c)} · ${c.by === "me" ? "saved by hand" : `traffic lights ${c.signal_m} m away`}</span></div>`
      + `<button type="button" class="quiet" data-forget="${c.id}" aria-label="Forget crossing ${i + 1}"${live ? " disabled" : ""}>Forget</button></li>`).join(""));
    $("#forget").disabled = live || !memory.length;
    put("#runcount", pastRuns.length ? `${pastRuns.length} kept` : "");
    const day = at => new Date(at).toLocaleString(undefined, { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
    const runsHtml = pastRuns.map(r => `<li><b>${day(r.at)} · run time ${clockText(r.time)}</b>`
      + `<span>${clockText(r.elapsed)} start to end · ${r.off - (r.byHand || 0)} s waited at ${r.crossings} ${r.crossings === 1 ? "crossing" : "crossings"} · ${r.km.toFixed(2)} km</span></li>`).join("");
    if (paint.runs !== runsHtml) { paint.runs = runsHtml; $("#runlist").innerHTML = runsHtml; }
    $("#memundo").hidden = !forgotten;
    if (!chart) drawTrack();
  }

  function drawTrack() {                                      // the route without streets, when the map library did not load
    const svg = $("#track"), pts = run ? run.track : [];
    if (!pts.length && !memory.length) { svg.innerHTML = `<text x="160" y="92" text-anchor="middle" class="quiet">The route appears here during a run.</text>`; return; }
    const origin = pts[0] || memory[0], k = Math.cos(origin.lat * Math.PI / 180) * 111195;
    const xy = p => ({ x: (p.lon - origin.lon) * k, y: -(p.lat - origin.lat) * 111195 });
    const all = pts.map(xy).concat(memory.map(xy));
    const x0 = Math.min(...all.map(p => p.x)) - 45, x1 = Math.max(...all.map(p => p.x)) + 45, y0 = Math.min(...all.map(p => p.y)) - 45, y1 = Math.max(...all.map(p => p.y)) + 45;
    const scale = Math.min(320 / (x1 - x0), 180 / (y1 - y0)), ox = (320 - (x1 - x0) * scale) / 2, oy = (180 - (y1 - y0) * scale) / 2;
    const at = p => { const q = xy(p); return [(ox + (q.x - x0) * scale).toFixed(1), (oy + (q.y - y0) * scale).toFixed(1)]; };
    let out = "";
    for (const c of memory) { const [x, y] = at(c); out += `<circle cx="${x}" cy="${y}" r="${(K.ZONE_M * scale).toFixed(1)}" class="zone"/><circle cx="${x}" cy="${y}" r="3.2" class="saved"/>`; }
    for (let i = 1; i < pts.length; i++) { const [a, b] = at(pts[i - 1]), [c, d] = at(pts[i]); out += `<line x1="${a}" y1="${b}" x2="${c}" y2="${d}" class="${pts[i].paused ? "waited" : "ran"}"/>`; }
    if (pts.length) { const [x, y] = at(pts[pts.length - 1]); out += `<circle cx="${x}" cy="${y}" r="4.5" class="me"/>`; }
    svg.innerHTML = out;
  }

  function frame(now) {
    if (liveNow()) { if (run.replay) stepReplay(now); if (liveNow() && run.planned) planProgress(false); paint(); }
    requestAnimationFrame(frame);
  }

  // ---------------------------------------------------------------- controls
  // The main button starts a run. A GPS run ends only on a long press, so a brush of the screen cannot end it.
  const main = $("#main");
  let hold = null, held = false;
  const letGo = () => { if (hold) { clearTimeout(hold); hold = null; } main.classList.remove("holding"); };
  main.addEventListener("pointerdown", () => {
    held = false;
    if (!liveGps() || !run.timer.started()) return;
    main.classList.add("holding");
    hold = setTimeout(() => { hold = null; held = true; main.classList.remove("holding"); end(); }, 700);
  });
  for (const type of ["pointerup", "pointerleave", "pointercancel"]) main.addEventListener(type, letGo);
  main.addEventListener("click", e => {
    if (held) { held = false; return; }                       // the press that ended the run
    if (liveGps()) { if (!run.timer.started() || e.detail === 0) end(); return; }   // before the first position a tap cancels; from the keyboard, Enter ends; a short tap does not
    if (liveNow()) return end();
    if (run && run.done && run.source === "gps") {            // a finished run: first put it away, as a step of its own
      if (performance.now() - run.endedAt < 1500) return;     // not with the press that ended it
      if (document.body.dataset.view === "run") {
        run = null; problem = null;
        $("#log").innerHTML = "";
        here.follow = true; mapStart(); mapSaved(); showHere(); paint(); Plan.lock();
        return;
      }
    }
    if (document.body.dataset.view === "run") startGps(); else startReplay("first");
  });
  // On a phone, in Demo, the bar with the clock can be pulled down: the map gets most of the screen, so the pins of my own
  // run are easier to move. Pulling it up, or tapping the grip, brings the panel back.
  const pullable = () => document.body.dataset.view === "demo" && !wide.matches;
  const mapRoom = () => Math.max(190, $("main").clientHeight - $(".clock").offsetHeight);   // the tallest the map may get: down to the bar, which then sits on the tabs
  function sizeMap(px, settle) {
    const wrap = $(".mapwrap"), grip = $("#grip");
    if (px === null) wrap.style.removeProperty("height"); else wrap.style.height = Math.round(px) + "px";
    grip.setAttribute("aria-expanded", String(px !== null));
    grip.setAttribute("aria-label", px === null ? "Make the map bigger" : "Make the map smaller");
    if (settle && chart) { chart.invalidateSize({ pan: false }); if (!liveNow()) Plan.fit(); }
  }
  let pull = null, pulledAt = -1e9;
  const bar = $(".clock");
  bar.addEventListener("pointerdown", e => {
    if (!pullable() || e.target.closest("button:not(#grip)")) return;
    pull = { id: e.pointerId, y: e.clientY, h: $(".mapwrap").offsetHeight, moved: false };
    bar.setPointerCapture(e.pointerId);
  });
  bar.addEventListener("pointermove", e => {
    if (!pull || e.pointerId !== pull.id) return;
    const dy = e.clientY - pull.y;
    if (Math.abs(dy) > 6) pull.moved = true;
    if (!pull.moved) return;
    $(".mapwrap").style.height = Math.round(Math.max(150, Math.min(mapRoom(), pull.h + dy))) + "px";
    if (chart) chart.invalidateSize({ pan: false });
  });
  const letFall = e => {
    if (!pull || e.pointerId !== pull.id) return;
    const was = pull, wrap = $(".mapwrap");
    pull = null;
    if (!was.moved) return;                                   // a tap, not a pull: the grip's own click answers it
    pulledAt = performance.now();
    wrap.style.removeProperty("height");
    const small = wrap.offsetHeight, room = mapRoom(), now = was.h + (e.clientY - was.y);
    sizeMap(now > (small + room) / 2 ? room : null, true);    // it settles big or back at its own size, whichever is nearer
  };
  bar.addEventListener("pointerup", letFall);
  bar.addEventListener("pointercancel", letFall);
  $("#grip").addEventListener("click", () => {
    if (!pullable() || performance.now() - pulledAt < 350) return;
    sizeMap($("#grip").getAttribute("aria-expanded") === "true" ? null : mapRoom(), true);
  });
  addEventListener("resize", () => { if ($("#grip").getAttribute("aria-expanded") === "true") sizeMap(pullable() ? mapRoom() : null, true); });
  $("#speedask").addEventListener("click", e => {             // the how-to for the speed line opens and closes on its question mark
    const open = e.currentTarget.getAttribute("aria-expanded") !== "true";
    e.currentTarget.setAttribute("aria-expanded", String(open));
    $("#speedhelp").hidden = !open;
    if (open) { const m = $("main"); m.scrollTo({ top: m.scrollHeight, behavior: calm.matches ? "auto" : "smooth" }); }   // it is the last thing in the panel: bring it into view
  });
  $("#freeze").addEventListener("click", () => { if (liveNow() && run.replay) { frozen = !frozen; paint(); } });
  $("#overrule").addEventListener("click", e => {             // the runner has the last word
    if (!liveNow() || !run.timer.started() || performance.now() - overruled.at < 1500) return;
    overruled.at = performance.now();
    if (e.currentTarget.dataset.to === "counts") run.timer.notCrossing(run.clock()); else run.timer.wasCrossing(run.clock());
    paint();
  });
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") { wake(); keepAwake(); } });
  $("#recenter").addEventListener("click", () => {
    $("#recenter").hidden = true;
    if (liveNow()) { drawn.follow = true; if (drawn.last) centre(drawn.last, true); return; }
    here.follow = true; if (here.seen) centre([here.seen.lat, here.seen.lon], true);
  });
  $$(".views button").forEach(b => b.addEventListener("click", () => setView(b.dataset.go)));
  $$("[data-replay]").forEach(b => b.addEventListener("click", () => startReplay(b.dataset.replay)));
  $("#playplan").addEventListener("click", startPlanned);
  $("#speed").addEventListener("change", e => { speed = +e.target.value; });
  function forgetAll() {                                      // forgetting can be undone
    if (liveNow() || !memory.length) return;
    forgotten = { kind, list: memory.slice() };
    kept[kind] = memory = []; store(kind);
    html("#memundo", `<span>Forgot ${forgotten.list.length} ${forgotten.list.length === 1 ? "crossing" : "crossings"}.</span><button type="button" class="quiet" id="undoforget">Undo</button>`);
    mapSaved(); Plan.refresh(); paint();
  }
  function undoForget() {
    if (!forgotten) return;
    kept[forgotten.kind] = forgotten.list;
    if (kind === forgotten.kind) memory = forgotten.list;
    store(forgotten.kind); forgotten = null;
    mapSaved(); Plan.refresh(); paint();
  }
  $("#forget").addEventListener("click", forgetAll);
  $("#onphonebutton").addEventListener("click", () => { if (memory.length) forgetAll(); else undoForget(); });
  $("#memlist").addEventListener("click", e => {              // forgetting one crossing, which can also be undone
    const id = e.target.dataset && e.target.dataset.forget, i = memory.findIndex(c => c.id === id);
    if (!id || i < 0 || liveNow()) return;
    forgotten = { kind, list: memory.slice() };
    memory.splice(i, 1); store(kind);
    html("#memundo", `<span>Forgot crossing ${i + 1}.</span><button type="button" class="quiet" id="undoforget">Undo</button>`);
    mapSaved(); Plan.refresh(); paint();
  });
  $("#memundo").addEventListener("click", e => { if (e.target.id === "undoforget") undoForget(); });
  addEventListener("hashchange", () => setView(location.hash.slice(1), true));   // (the study link stays on the Run view whatever the address says)
  wide.addEventListener("change", () => setView(document.body.dataset.view, true));

  speed = +$("#speed").value;
  setUpMap();
  Plan.attach({ chart, ask: query => askAny(query), signalled, fit, saved: () => recall("demo"), running: liveNow, changed: () => paint(), hint: text => mapNote("hint", text),
    forgetRun: () => { if (run && run.done) { run = null; $("#log").innerHTML = ""; mapStart(); paint(); } } });
  const first = location.hash.slice(1);
  setView(VIEWS.includes(first) ? first : wide.matches ? "demo" : "run", true);   // a laptop opens on the demo, a phone on the run
  paint();
  requestAnimationFrame(frame);
  window.CrossingApp = { startReplay, startPlanned, setView, state: () => (run ? { done: run.done, view: run.done ? run.finalView : run.timer.started() ? run.timer.view(run.clock()) : null, saved: memory.length } : null) };
})();
