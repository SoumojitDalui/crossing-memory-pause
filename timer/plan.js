/* My own run: a start and an end on the map, and a line graph of my speed that I shape by hand.

   Each point on the line sets my speed from there on. The speed holds until the next point and changes over the last
   RAMP seconds before it. Dragging a point up makes me faster after it; dragging it to zero makes me stand still.
   Touching the line adds a point. While the run plays, the part of the line still ahead can be changed, and the
   runner on the map follows it. The positions made here go to the timer exactly as a replay's or the phone's would. */
(function (root) {
  "use strict";
  const { metres } = root.CrossingTimer, Demo = root.CrossingDemo;
  const $ = s => document.querySelector(s);
  const VMAX = 6, RAMP = 3, GAP = 4, STEADY = 3.1, NEAR_M = 35, LOOK_M = 45, LONGEST_M = 6000;
  const ROUTER = "https://routing.openstreetmap.de/routed-foot/route/v1/foot/";     // walking routes on OpenStreetMap data
  const M = { l: 34, r: 40, t: 24, b: 26 };                  // margins of the graph: speed on the left, pace on the right
  const M_PER_DEG = 111195;

  let app = null, layer = null, g = null;                    // the app's hooks, my drawings on the map, the graph's geometry
  const plan = {
    start: null, end: null, route: [], arc: [0], length: 0, how: "road",
    points: [{ t: 0, v: STEADY }],                           // the speed line
    signals: [], signalsFromMap: false, places: [],          // lights along the route; lights and saved crossings on the graph
    sim: { T: 0, reaches: true, path: [0] }, view: 60,
    placing: null, asked: 0, routing: 0, drag: null, tap: null, live: null,
    sel: 0, focus: false, history: [], lastTag: null, lastAt: 0,
  };
  const KEEP = "crossing-memory.plan.v1";                    // my run is kept in this browser, so a reload does not lose it
  function keep() { try { localStorage.setItem(KEEP, JSON.stringify({ start: plan.start, end: plan.end, route: plan.route, how: plan.how, points: plan.points })); } catch (e) { /* nothing is stored: the run lasts for this page */ } }
  function kept() {
    try {
      const k = JSON.parse(localStorage.getItem(KEEP) || "null");
      return k && k.route && k.route.length > 1 && k.points && k.points.length && k.points[0].t === 0 ? k : null;
    } catch (e) { return null; }
  }
  const clock = s => { s = Math.max(0, Math.round(s)); return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0"); };
  const busy = () => !!(plan.live && !plan.live.done);       // a run of mine is playing
  const floor = () => busy() ? Math.ceil(plan.live.now + RAMP + 1) : 0;   // while it plays, only what is still ahead can change

  // ---------------------------------------------------------------- the route
  function setRoute(line, how, quiet) {                      // quiet: restored when the page opens, so nothing is sent yet
    plan.route = line; plan.how = how; plan.arc = [0];
    for (let i = 1; i < line.length; i++) plan.arc.push(plan.arc[i - 1] + metres(line[i - 1], line[i]));
    plan.length = plan.arc[plan.arc.length - 1];
    plan.live = null;
    app.forgetRun();                                         // the last run was on another route: its drawing goes
    locate(); simulate(); fitView(); drawMap(); draw(); keep();
    plan.checked = false;
    findSignals(!quiet);
  }
  function wake() { if (!plan.checked) findSignals(true); }  // I have started working on my run: now its route may be checked against the map
  function pointAt(s) {                                      // the position s metres along the route
    const A = plan.arc, R = plan.route;
    s = Math.max(0, Math.min(plan.length, s));
    let i = 0;
    while (i < A.length - 2 && A[i + 1] < s) i++;
    const span = A[i + 1] - A[i] || 1, k = (s - A[i]) / span;
    return { lat: R[i].lat + k * (R[i + 1].lat - R[i].lat), lon: R[i].lon + k * (R[i + 1].lon - R[i].lon) };
  }
  function arcOf(p) {                                        // how far along the route a place is, and how far off it
    let best = { d: Infinity, s: 0 };
    for (let s = 0; s <= plan.length; s += 3) { const d = metres(pointAt(s), p); if (d < best.d) best = { d, s }; }
    return best;
  }
  const tell = () => { if (app && app.changed) app.changed(); };   // the app's Play button follows whether there is a way to play
  async function findRoute() {
    const a = plan.start, b = plan.end, mine = ++plan.asked, turn = ++plan.routing;
    plan.finding = true; draw(); tell();
    try {
      const stop = new AbortController(), timer = setTimeout(() => stop.abort(), 7000);
      const reply = await fetch(`${ROUTER}${a.lon.toFixed(6)},${a.lat.toFixed(6)};${b.lon.toFixed(6)},${b.lat.toFixed(6)}?overview=full&geometries=geojson`, { signal: stop.signal });
      clearTimeout(timer);
      const line = (await reply.json()).routes[0].geometry.coordinates.map(c => ({ lat: c[1], lon: c[0] }));
      if (mine !== plan.asked || turn !== plan.routing) return;
      if (line.length < 2) throw new Error("no route");
      // the streets' way begins and ends on a road; my run begins and ends where I put the pins, so it walks to and from the road
      const full = [a].concat(line.filter((q, k) => (k > 0 || metres(a, q) > 3) && (k < line.length - 1 || metres(b, q) > 3)), [b]);
      plan.finding = false;
      setRoute(full, "streets");
    } catch (e) {                                            // no answer: a straight line
      if (mine === plan.asked && turn === plan.routing) { plan.finding = false; setRoute([a, b], "straight"); }
    } finally { if (mine === plan.asked) { plan.finding = false; draw(); tell(); } }
  }
  async function findSignals(online) {                       // the traffic lights along the route, to mark on the graph
    const mine = plan.asked, step = Math.max(15, plan.length / 60), along = [];
    for (let s = 0; s <= plan.length; s += step) { const p = pointAt(s); along.push(p.lat.toFixed(5), p.lon.toFixed(5)); }
    plan.signals = Demo.SIGNALS.filter(n => arcOf(n).d <= NEAR_M).map(n => ({ lat: n.lat, lon: n.lon }));
    plan.signalsFromMap = false;
    locate(); simulate(); draw();
    if (!online || plan.how === "road") return;              // the replays' own road needs no lookup: its lights are kept with the app
    plan.checked = true;
    try {
      const nodes = await app.ask(`[out:json][timeout:10];node(around:${LOOK_M},${along.join(",")})["highway"~"^(traffic_signals|crossing)$"];out body;`);
      if (mine !== plan.asked) return;
      plan.signals = nodes.filter(n => app.signalled(n.tags || {})).map(n => ({ lat: n.lat, lon: n.lon }));
      plan.signalsFromMap = true;
    } catch (e) { /* the map service is busy: only the lights kept with the replays are marked */ }
    locate(); simulate(); draw();
  }
  function locate() {                                        // where the lights and the saved crossings sit along the route
    const found = [];
    for (const c of app.saved()) { const a = arcOf(c); if (a.d <= NEAR_M) found.push({ s: a.s, kind: "saved" }); }
    for (const n of plan.signals) { const a = arcOf(n); if (a.d <= NEAR_M && !found.some(f => Math.abs(f.s - a.s) < 40)) found.push({ s: a.s, kind: "signal" }); }
    plan.places = found.sort((a, b) => a.s - b.s);
  }

  // ---------------------------------------------------------------- the speed line
  function speedAt(t) {
    const P = plan.points;
    let i = 0;
    while (i < P.length - 1 && P[i + 1].t <= t) i++;
    const next = P[i + 1];
    if (next) { const r = Math.min(RAMP, next.t - P[i].t); if (t > next.t - r) return P[i].v + (next.v - P[i].v) * (t - (next.t - r)) / r; }
    return P[i].v;
  }
  function runUntil() {                                      // standing still at the end of the line: the run stops soon after
    const last = plan.points[plan.points.length - 1];
    return last.v < 0.3 ? last.t + 30 : 4 * 3600;
  }
  function simulate() {                                      // where I am at each second, if the whole line is followed
    const path = [], limit = runUntil();
    let s = 0, t = 0;
    while (s < plan.length && t < limit) { path.push(s); s += speedAt(t + 0.5); t += 1; }
    path.push(Math.min(s, plan.length));
    plan.sim = { T: t, reaches: s >= plan.length, path };
    for (const place of plan.places) { const k = path.findIndex(d => d >= place.s); place.t = k < 0 ? null : k; }
    if (!plan.drag) {                                        // the time axis keeps still while a point is being dragged
      const last = plan.points[plan.points.length - 1].t, now = busy() ? plan.live.now + 45 : 0;
      plan.view = Math.ceil(Math.max(Math.min(t, last + 90), last + 12, now, 40) * 1.04 / 10) * 10;
    }
  }
  // The run itself: one position a second, taken from the line as it is at that moment.
  function runner() {
    const drift = Demo.wobble(51);
    plan.routing += 1;                                       // the run follows the route as it is now; a lookup still under way is dropped
    plan.saying = false; draw();
    let s = 0, t = 0, done = false;
    return { next() {
      if (done) return null;
      const p = pointAt(s), d = drift();
      const fix = { t, lat: p.lat + d.n / M_PER_DEG, lon: p.lon + d.e / (M_PER_DEG * Math.cos(p.lat * Math.PI / 180)) };
      if (s >= plan.length || t >= runUntil()) done = true;
      s = Math.min(plan.length, s + speedAt(t + 0.5)); t += 1;
      return fix;
    } };
  }
  // Changes to the line can be undone, one step at a time.
  function remember(tag) {
    const now = performance.now();
    if (tag && plan.lastTag === tag && now - plan.lastAt < 800) { plan.lastAt = now; return; }   // one held key is one step
    plan.lastTag = tag || null; plan.lastAt = now;
    plan.history.push(JSON.stringify(plan.points));
    if (plan.history.length > 40) plan.history.shift();
  }
  function undo() {
    if (!plan.history.length || busy()) return;
    plan.points = JSON.parse(plan.history.pop());
    plan.sel = Math.min(plan.sel, plan.points.length - 1); plan.lastTag = null; plan.live = null;
    simulate(); draw(); keep();
  }

  // ---------------------------------------------------------------- the graph
  function draw() {
    const svg = $("#speedgraph");
    if (!svg || !app) return;
    const W = Math.max(260, Math.round(svg.clientWidth || 600)), H = 220;
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    g = { W, H, x0: M.l, x1: W - M.r, y0: M.t, y1: H - M.b };
    const X = t => g.x0 + t / plan.view * (g.x1 - g.x0), Y = v => g.y1 - v / VMAX * (g.y1 - g.y0);
    const P = plan.points, live = plan.live, T = plan.sim.T, n = v => v.toFixed(1);
    let out = `<rect x="${g.x0}" y="${g.y0}" width="${g.x1 - g.x0}" height="${g.y1 - g.y0}" class="plot"/>`;
    if (T < plan.view) out += `<rect x="${n(X(T))}" y="${g.y0}" width="${n(g.x1 - X(T))}" height="${g.y1 - g.y0}" class="after"/>`;
    if (live) for (const [a, b] of live.spans) if (b > a) out += `<rect x="${n(X(a))}" y="${g.y0}" width="${n(Math.max(1.5, X(Math.min(b, plan.view)) - X(a)))}" height="${g.y1 - g.y0}" class="off"/>`;
    for (let v = 0; v <= VMAX; v += 2) {
      out += `<line x1="${g.x0}" x2="${g.x1}" y1="${n(Y(v))}" y2="${n(Y(v))}" class="grid"/><text x="${g.x0 - 6}" y="${n(Y(v) + 4)}" text-anchor="end">${v}</text>`;
      if (v) out += `<text x="${g.x1 + 6}" y="${n(Y(v) + 4)}">${clock(1000 / v)}</text>`;
    }
    out += `<text x="${g.x0 - 6}" y="${g.y0 - 9}" text-anchor="end">m/s</text><text x="${g.x1 + 6}" y="${g.y0 - 9}">/km</text>`;
    const step = [10, 15, 30, 60, 120, 300, 600, 1200].find(k => plan.view / k <= (W < 420 ? 5 : 8)) || 1800;
    for (let t = 0; t <= plan.view; t += step) out += `<text x="${n(X(t))}" y="${g.y1 + 16}" text-anchor="middle">${clock(t)}</text>`;
    out += `<line x1="${g.x0}" x2="${g.x1}" y1="${n(Y(1))}" y2="${n(Y(1))}" class="slow"/><text x="${g.x0 + 6}" y="${n(Y(1) + 14)}" class="inplot slowtext">slow below 1 m/s</text>`;
    let lastLabel = -99;
    for (const place of plan.places) {
      if (place.t === null || place.t > plan.view) continue;
      const x = X(place.t), label = place.kind === "saved" ? "saved crossing" : "lights";
      out += `<line x1="${n(x)}" x2="${n(x)}" y1="${g.y0}" y2="${g.y1}" class="place ${place.kind}"/>`;
      if (x - lastLabel > 84) { const left = x > g.x1 - 96; out += `<text x="${n(left ? x - 5 : x + 5)}" y="${g.y0 + 14}" text-anchor="${left ? "end" : "start"}" class="inplot placetext ${place.kind}">${label}</text>`; lastLabel = x; }
    }
    if (T <= plan.view) {
      const x = X(T), left = x - g.x0 > 60;
      out += `<line x1="${n(x)}" x2="${n(x)}" y1="${g.y0}" y2="${g.y1}" class="finish"/><text x="${n(left ? x - 5 : x + 5)}" y="${g.y1 - 7}" text-anchor="${left ? "end" : "start"}" class="inplot">${plan.sim.reaches ? "end" : "stops here"}</text>`;
    }
    let d = `M${n(X(0))} ${n(Y(P[0].v))}`;
    for (let i = 1; i < P.length; i++) { const r = Math.min(RAMP, P[i].t - P[i - 1].t); d += ` L${n(X(P[i].t - r))} ${n(Y(P[i - 1].v))} L${n(X(P[i].t))} ${n(Y(P[i].v))}`; }
    d += ` L${n(X(plan.view))} ${n(Y(P[P.length - 1].v))}`;
    out += `<path d="${d}" class="speed"/><path d="${d}" class="hit"/>`;       // the wide unseen line is what a finger touches
    if (live) out += `<line x1="${n(X(Math.min(live.now, plan.view)))}" x2="${n(X(Math.min(live.now, plan.view)))}" y1="${g.y0 - 4}" y2="${g.y1}" class="now"/>`;
    const lock = floor();
    P.forEach((p, i) => {
      const x = n(X(p.t)), y = n(Y(p.v)), locked = p.t < lock;
      if (plan.focus && plan.sel === i) out += `<circle cx="${x}" cy="${y}" r="13" class="ring"/>`;
      out += `<circle cx="${x}" cy="${y}" r="8" class="handle${locked ? " locked" : ""}${plan.drag && plan.drag.i === i ? " held" : ""}"/>`;
      if (!locked) out += `<circle cx="${x}" cy="${y}" r="20" class="grab" data-i="${i}"/>`;
    });
    if (plan.drag || plan.focus) {
      const p = P[plan.drag ? plan.drag.i : Math.min(plan.sel, P.length - 1)];
      const x = Math.max(g.x0 + 4, Math.min(X(p.t), g.x1 - 170)), y = Y(p.v) < g.y0 + 34 ? Y(p.v) + 28 : Y(p.v) - 16;
      out += `<text x="${n(x)}" y="${n(y)}" class="readout">${describe(p)}</text>`;
    }
    svg.innerHTML = out;
    const km = (plan.length / 1000).toFixed(2), kind = plan.how === "straight" ? ", straight line: the route service did not answer" : "";
    if (!plan.saying) $("#planfacts").textContent = plan.bad || (plan.finding ? "Finding the way along the streets…"
      : `${km} km${kind} · ${clock(T)}${plan.sim.reaches ? "" : ", stops before the end"}`);
    const running = app.running();
    for (const id of ["#setstart", "#setend", "#resetspeed"]) $(id).disabled = running || (id !== "#resetspeed" && !app.chart);
    $("#undospeed").disabled = !plan.history.length || busy();
    $("#setstart").classList.toggle("on", plan.placing === "start");
    $("#setend").classList.toggle("on", plan.placing === "end");
  }
  const describe = p => `${clock(p.t)} · ${p.v.toFixed(1)} m/s` + (p.v >= 1 ? ` · ${clock(1000 / p.v)} /km` : p.v === 0 ? " · standing still" : " · slow");
  function say(text) { plan.saying = true; $("#planfacts").textContent = text; setTimeout(() => { plan.saying = false; }, 0); }

  // touching, dragging and the keyboard
  function touches(svg) {
    const at = e => { const r = svg.getBoundingClientRect(); return { x: (e.clientX - r.left) * g.W / r.width, y: (e.clientY - r.top) * g.H / r.height }; };
    const toT = x => (x - g.x0) / (g.x1 - g.x0) * plan.view, toV = y => (g.y1 - y) / (g.y1 - g.y0) * VMAX;
    const part = e => { const c = e.target && e.target.classList; return !c ? null : c.contains("grab") ? "grab" : c.contains("hit") ? "hit" : null; };
    svg.addEventListener("touchstart", e => { if (part(e)) e.preventDefault(); }, { passive: false });   // a finger on the line shapes it; anywhere else it scrolls the page
    svg.addEventListener("pointerdown", e => {
      if (!g || plan.drag) return;                           // a second finger does not take the drag over
      const what = part(e), P = plan.points, p = at(e);
      let i = -1, added = false;
      if (what === "grab") i = +e.target.dataset.i;
      else if (what === "hit") {                             // touching the line: a new point there
        let t = Math.round(toT(p.x));
        if (t < floor()) t = floor();                        // while playing: just ahead of where I am
        const before = P.filter(q => q.t <= t).length - 1, prev = P[before], next = P[before + 1];
        if (t < prev.t + GAP) t = prev.t + GAP;
        if (next && t > next.t - GAP) return;                // no room between two points
        remember();
        i = before + 1;
        P.splice(i, 0, { t, v: Math.round(speedAt(t) * 10) / 10 });
        added = true;
      } else return;
      if (plan.live && plan.live.done) plan.live = null;     // a change after a run: its marks are cleared
      plan.drag = { i, x: p.x, y: p.y, moved: false, added, id: e.pointerId, kept: added };
      plan.sel = i;
      try { svg.setPointerCapture(e.pointerId); } catch (err) { /* older browsers */ }
      e.preventDefault();
      requestAnimationFrame(draw);                           // not at once: the touched line must still be there when the touch itself arrives, or the page scrolls
    });
    svg.addEventListener("pointermove", e => {
      const drag = plan.drag;
      if (!drag || e.pointerId !== drag.id) return;
      const p = at(e), P = plan.points, q = P[drag.i];
      if (!drag.moved && Math.hypot(p.x - drag.x, p.y - drag.y) < 4) return;
      if (!drag.kept) { remember(); drag.kept = true; }
      drag.moved = true;
      const v = Math.max(0, Math.min(VMAX, toV(p.y)));
      q.v = v < 0.15 ? 0 : Math.round(v * 10) / 10;
      if (drag.i > 0) {
        const prev = P[drag.i - 1], next = P[drag.i + 1];
        const low = Math.max(prev.t + GAP, floor()), high = next ? next.t - GAP : plan.view - 2;
        if (high >= low) q.t = Math.max(low, Math.min(high, Math.round(toT(p.x))));
      }
      simulate(); draw();
    });
    const release = e => {                                   // the finger lifts, or the gesture is taken away: either way the drag ends cleanly
      const drag = plan.drag;
      if (!drag || (e && e.pointerId !== undefined && e.pointerId !== drag.id)) return;
      if (e && e.type === "lostpointercapture" && e.target !== svg) return;   // the line handing the finger over to the graph is not the end of the drag
      plan.drag = null;
      const now = performance.now();
      if (!drag.moved && !drag.added) {                      // a tap on a point; two quick taps remove it
        if (plan.tap && plan.tap.i === drag.i && now - plan.tap.at < 400 && drag.i > 0 && plan.points[drag.i].t >= floor()) {
          remember(); plan.points.splice(drag.i, 1); plan.sel = drag.i - 1; plan.tap = null;
        } else plan.tap = { i: drag.i, at: now };
      } else plan.tap = null;
      simulate(); draw(); keep();
    };
    for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) svg.addEventListener(type, release);
    root.addEventListener("blur", () => release());

    svg.addEventListener("focus", () => { plan.focus = true; plan.sel = Math.min(plan.sel, plan.points.length - 1); draw(); });
    svg.addEventListener("blur", () => { plan.focus = false; draw(); });
    svg.addEventListener("keydown", e => {
      const P = plan.points, i = Math.min(plan.sel, P.length - 1), q = P[i], open = k => P[k].t >= floor();
      if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
        const dir = e.key === "ArrowLeft" ? -1 : 1;
        if (!e.shiftKey) plan.sel = Math.max(0, Math.min(P.length - 1, i + dir));
        else if (i > 0 && open(i)) {                         // with Shift: earlier or later
          const t = q.t + dir, next = P[i + 1];
          if (t >= Math.max(P[i - 1].t + GAP, floor()) && (!next || t <= next.t - GAP)) { remember("t" + i); q.t = t; }
        }
      } else if (e.key === "ArrowUp" || e.key === "ArrowDown") {
        if (open(i)) { remember("v" + i); q.v = Math.max(0, Math.min(VMAX, Math.round((q.v + (e.shiftKey ? 0.5 : 0.1) * (e.key === "ArrowUp" ? 1 : -1)) * 10) / 10)); }
      } else if (e.key === "Enter" || e.key === "+") {
        const next = P[i + 1], t = Math.max(next ? Math.round((q.t + next.t) / 2) : q.t + 10, q.t + GAP, floor());
        if (!next || t <= next.t - GAP) { remember(); P.splice(i + 1, 0, { t, v: Math.round(speedAt(t) * 10) / 10 }); plan.sel = i + 1; }
      } else if (e.key === "Delete" || e.key === "Backspace") {
        if (i > 0 && open(i)) { remember(); P.splice(i, 1); plan.sel = i - 1; }
      } else return;
      e.preventDefault();
      if (plan.live && plan.live.done) plan.live = null;
      simulate(); draw(); keep();
      const now = plan.points[plan.sel];
      $("#planlive").textContent = `Point ${plan.sel + 1} of ${plan.points.length}: ${describe(now).replace(/ · /g, ", ").replace("m/s", "metres a second")}.`;
    });
  }

  // ---------------------------------------------------------------- the start and the end on the map
  function pin(which) {
    const L = root.L, marker = L.marker([plan[which].lat, plan[which].lon], { draggable: !app.running(), zIndexOffset: 500, keyboard: false,
      icon: L.divIcon({ className: "", html: `<div class="pinbox"><div class="pin ${which}">${which === "start" ? "S" : "E"}</div></div>`, iconSize: [44, 44], iconAnchor: [22, 22] }) });
    marker.on("dragend", () => { const at = marker.getLatLng(); moveEnd(which, { lat: at.lat, lon: at.lng }); });
    return marker.bindTooltip(which === "start" ? "Start of my own run" : "End of my own run");
  }
  function drawMap() {
    if (!app.chart) return;
    layer.clearLayers();
    root.L.polyline(plan.route.map(p => [p.lat, p.lon]), { color: "#14213D", weight: 4, opacity: 0.45, dashArray: "2 8", lineCap: "round", interactive: false }).addTo(layer);
    pin("start").addTo(layer); pin("end").addTo(layer);
  }
  function judge() {                                         // can a run be made between the two pins as they stand?
    const far = metres(plan.start, plan.end);
    return far < 40 ? "The start and the end are too close. Put them at least 40 m apart."
      : far > LONGEST_M ? `The start and the end are ${(far / 1000).toFixed(1)} km apart. Move one closer: a run here is up to ${LONGEST_M / 1000} km.` : null;
  }
  function moveEnd(which, at) {                              // a pin goes where I put it; the way is found once the two make a run
    plan[which] = at;
    plan.bad = judge();
    if (!plan.bad) return findRoute();
    plan.asked += 1; plan.finding = false;                   // a lookup under way was for the pins as they were
    setRoute([plan.start, plan.end], "none", true);          // both pins stay on the map, so the other one can be found and moved
    tell();
  }
  function fitView() { if (!app.running()) app.fit(plan.route); }
  function place(which) {                                    // choosing where the run starts or ends: the next tap on the map sets it
    plan.placing = which;
    if (app.chart) app.chart.getContainer().classList.toggle("placing", !!which);
    const touch = matchMedia("(pointer: coarse)").matches;   // on a phone the hint sits on a small map: only what a finger needs
    const how = !which ? null : `Tap the map where my run should ${which === "start" ? "start" : "end"}.`
      + (touch ? "" : " On a keyboard: the arrow keys move the map, Enter puts it at the cross. Esc cancels.");
    app.hint(how);
    draw();
    if (how) say(how);
  }

  // ---------------------------------------------------------------- what the app calls
  function attach(hooks) {
    app = hooks;
    if (app.chart) {
      layer = root.L.layerGroup().addTo(app.chart);
      app.chart.on("click", e => {
        if (!plan.placing || app.running()) return;
        const which = plan.placing;
        place(null);
        moveEnd(which, { lat: e.latlng.lat, lon: e.latlng.lng });
      });
    }
    const choose = which => () => { if (!app.running() && app.chart) place(plan.placing === which ? null : which); };
    $("#setstart").addEventListener("click", choose("start"));
    $("#setend").addEventListener("click", choose("end"));
    $("#resetspeed").addEventListener("click", () => { if (app.running()) return; remember(); plan.points = [{ t: 0, v: STEADY }]; plan.sel = 0; plan.live = null; simulate(); draw(); keep(); });
    $("#undospeed").addEventListener("click", undo);
    document.addEventListener("keydown", e => {              // placing a pin without a pointer: move the map under the cross, then Enter
      if (!plan.placing || !app.chart) return;
      const step = { ArrowLeft: [-60, 0], ArrowRight: [60, 0], ArrowUp: [0, -60], ArrowDown: [0, 60] }[e.key];
      if (e.key === "Escape") return place(null);
      if (step) { e.preventDefault(); return app.chart.panBy(step, { animate: false }); }
      if (e.key !== "Enter" || app.running()) return;
      e.preventDefault();                                    // not a second press of the Set button
      const which = plan.placing, c = app.chart.getCenter();
      place(null);
      moveEnd(which, { lat: c.lat, lon: c.lng });
    }, true);
    touches($("#speedgraph"));
    root.addEventListener("resize", draw);
    const mine = kept(), road = Demo.road();                 // my last run, or to begin with the road of the replays
    if (mine) { plan.start = mine.start; plan.end = mine.end; plan.points = mine.points; plan.bad = judge(); setRoute(mine.route, mine.how, true); }
    else { plan.start = road[0]; plan.end = road[road.length - 1]; setRoute(road, "road", true); }
    for (const id of ["#setstart", "#setend", "#playplan", "#speedgraph"]) $(id).addEventListener("pointerdown", wake);
    $("#speedgraph").addEventListener("keydown", wake);
  }
  // While a run of mine plays: where it is now, and where the timer has been paused.
  function progress(now, spans, done) {
    const was = plan.live, key = Math.floor(now) + "|" + spans.length + "|" + (spans.length ? Math.round(spans[spans.length - 1][1]) : "") + "|" + done;
    plan.live = { now, spans, done, key };
    if (!done && !plan.drag && now > plan.view - 15) simulate();        // the time axis moves on with me
    if (!was || was.key !== key) draw();
  }
  function clear() { if (plan.live) { plan.live = null; draw(); } }
  function refresh() { if (!app) return; locate(); simulate(); draw(); }             // the saved crossings changed
  function show(on) {                                        // my own run's way and pins are drawn in the Demo view, and while it plays
    if (!app || !app.chart || !layer) return;
    if (on && !app.chart.hasLayer(layer)) layer.addTo(app.chart);
    if (!on && app.chart.hasLayer(layer)) { if (plan.placing) place(null); layer.remove(); }
  }
  function lock() { if (!app) return; if (app.running() && plan.placing) place(null); drawMap(); draw(); }   // a run began or ended

  const look = () => ({ view: plan.view, T: plan.sim.T, reaches: plan.sim.reaches, length: plan.length, how: plan.how,   // for the checks
    points: plan.points.map(p => ({ t: p.t, v: p.v })), places: plan.places.map(p => ({ kind: p.kind, t: p.t })), margins: M });
  root.CrossingPlan = { attach, runner, progress, clear, refresh, lock, show, look, redraw: draw, fit: fitView,
    ready: () => !plan.bad && !plan.finding && plan.length >= 30, signals: () => plan.signals,
    covers: p => plan.signalsFromMap && arcOf(p).d <= LOOK_M - NEAR_M };       // every light within reach of this spot on my route is known
})(typeof self !== "undefined" ? self : this);
