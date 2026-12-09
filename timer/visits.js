/* The app's memory of each saved crossing: which visits were stops and which were passes, and whether the crossing
   is still used. It has no screen and no network, so check_visits.cjs can test it.

   One visit to a crossing counts once: as a stop if the timer paused there on that visit, otherwise as a pass once I
   have left. A visit keeps its identity, so when I overrule a pause, or undo that, the change goes to the visit the
   pause belonged to, also after I have left it or come back.

   Fading: a crossing stops being used (the timer no longer counts from arrival there) while the timer paused on fewer
   than K.FADE_SHARE of my last K.FADE_VISITS visits to it. That is worked out from those visits each time, so a pause
   I overrule leaves no trace, and a faded crossing is used again only when the share is back above the line.
*/
(function (root) {
  "use strict";

  // options.memory   () -> the list of saved crossings; this book changes the crossings in it, and adds and removes them
  // options.K, options.reach   the timer's figures, and its distance from a place to a crossing (the nearest of its points)
  // options.use(c), options.drop(c)   the timer starts, or stops, counting from arrival at c
  // options.changed()   memory has changed: store it, draw it
  // options.say(text)   for the log
  // options.now()   the time, for "last seen"
  function createBook(options) {
    const o = options, K = o.K, reach = o.reach;
    const list = () => o.memory(), find = id => list().find(c => c.id === id);
    const say = o.say || function () {}, changed = o.changed || function () {}, now = o.now || Date.now;
    let visit = null, last = null;                           // the visit under way, and the one before it
    let paused = null, rejected = null;                      // the visit of the timer's latest pause, and the one whose pause I last overruled
    let made = null, dropped = null;                         // the crossing saved on this run by the stop I am at; one my overrule has just forgotten
    const all = [], side = new Map();                        // every visit of this run; visits to a second crossing whose zone I am also in
    const inUse = new Set();

    // My latest visits to a crossing, oldest first: {s: 1} for a stop, {s: 0} for a pass. The fading rule looks at the
    // last FADE_VISITS of them; a few more are kept, so that taking one back (an overrule) shows the visit before again.
    function entries(c) {
      if (!Array.isArray(c.recent)) c.recent = [];
      for (let i = 0; i < c.recent.length; i++) if (typeof c.recent[i] === "number") c.recent[i] = { s: c.recent[i] };
      return c.recent;
    }
    function share(c) { const r = entries(c).slice(-K.FADE_VISITS); return { stops: r.reduce((a, e) => a + e.s, 0), visits: r.length }; }
    function faded(c) { const s = share(c); return s.visits >= K.FADE_VISITS && s.stops / s.visits < K.FADE_SHARE; }
    function sync(c) {                                       // the timer uses a crossing exactly while it is in memory and not faded
      const off = faded(c), known = list().includes(c), was = !!c.off;
      c.off = off;
      const s = share(c), n = list().indexOf(c) + 1;
      if (known && !off && !inUse.has(c.id)) {
        inUse.add(c.id); if (o.use) o.use(c);
        if (was) say(`I stop at crossing ${n} often enough again (${s.stops} of my last ${s.visits} visits), so the timer counts from arrival there again.`);
      } else if ((off || !known) && inUse.has(c.id)) {
        inUse.delete(c.id); if (o.drop) o.drop(c);
        if (off) say(`I rarely stop at crossing ${n} now (${s.stops} of my last ${s.visits} visits), so the timer no longer counts from arrival there.`);
      }
    }
    function active() {                                      // the crossings the timer starts a run with
      inUse.clear();
      for (const c of list()) { c.off = faded(c); if (!c.off) inUse.add(c.id); }
      return list().filter(c => !c.off);
    }

    // What a visit counts as follows from the visit alone; the crossing's figures are brought into line with it.
    function settle(v) {
      const c = find(v.id);
      if (!c) return;
      const want = v.pauses > 0 ? "stop" : v.closed ? "pass" : null;
      if (want !== v.counted) {
        if (v.counted === "stop") c.stops = Math.max(0, (c.stops || 0) - 1);
        if (v.counted === "pass") c.passes = Math.max(0, (c.passes || 0) - 1);
        if (want === "stop") c.stops = (c.stops || 0) + 1;
        if (want === "pass") c.passes = (c.passes || 0) + 1;
        const r = entries(c), i = v.entry ? r.indexOf(v.entry) : -1;
        if (!want) { if (i >= 0) r.splice(i, 1); v.entry = null; }
        else if (i >= 0) v.entry.s = want === "stop" ? 1 : 0;
        else { v.entry = { s: want === "stop" ? 1 : 0 }; r.push(v.entry); while (r.length > 3 * K.FADE_VISITS) r.shift(); }
        v.counted = want;
        c.last = now();
      }
      sync(c);
      changed();
    }
    function open(c) { const v = { id: c.id, pauses: 0, closed: false, counted: null, entry: null }; all.push(v); return v; }
    function near(p) {                                       // the saved crossing I am at, used or not
      let here = null;
      for (const c of list()) if (reach(c, p) <= K.ZONE_M && (!here || reach(c, p) < reach(here, p))) here = c;
      return here;
    }

    function at(p) {                                         // every reading: have I left the crossing I was at, or come to one?
      for (const id of [...side.keys()]) { const c = find(id); if (!c || reach(c, p) > K.ZONE_M) side.delete(id); }
      const mine = visit && find(visit.id);
      if (visit && (!mine || reach(mine, p) > K.ZONE_M)) {   // I have left it: a visit without a pause was a pass
        visit.closed = true; settle(visit);
        last = visit; visit = null;
      }
      if (visit) return;
      const here = near(p);
      if (!here) return;
      visit = side.get(here.id) || open(here);               // a visit already begun by a pause there carries on
      side.delete(here.id);
      if (visit.closed) { visit.closed = false; settle(visit); }
    }
    function visitAt(c) {                                    // the visit a pause at c belongs to
      if (visit && visit.id === c.id) return visit;
      if (!visit) return (visit = open(c));
      if (!side.has(c.id)) { const v = open(c); v.closed = true; side.set(c.id, v); }   // I am inside another crossing's zone as well
      return side.get(c.id);
    }
    function pause(c) {                                      // the timer paused at c
      const v = visitAt(c);
      v.pauses += 1; paused = v; rejected = null;
      settle(v);
      return v;
    }
    function create(p, more) {
      const where = p.x !== undefined ? { x: p.x, y: p.y } : { lat: p.lat, lon: p.lon };
      const c = Object.assign({ id: "c" + now().toString(36) + (list().length + 1) }, where, { stops: 0, passes: 0, recent: [], last: now() }, more);
      list().push(c); made = c.id;
      return c;
    }
    // The map shows a crossing where I have stopped: it is saved, with the signals of that junction (`points`), or the
    // saved one here is used. A crossing saved before the app kept junctions gets its signals now.
    function confirm(p, signal, points) {
      let c = near(p);
      const again = !!c;
      if (!c) c = create(p, signal ? { signal_m: Math.round(signal.d), signal: { lat: signal.lat, lon: signal.lon }, points: points || [] } : { signal_m: null, points: points || [] });
      else if (points && points.length && !(c.points && c.points.length)) { c.points = points; if (inUse.has(c.id)) { inUse.delete(c.id); if (o.drop) o.drop(c); } }
      pause(c);
      return { c, again };
    }
    function restore() {                                     // the crossing my overrule had forgotten comes back as it was
      const c = dropped;
      dropped = null; list().push(c); made = c.id;
      return c;
    }
    function byHand(p, named) {                              // I said: this is, or that was, a crossing
      let c = named && find(named.id);
      if (!c && dropped && (named ? dropped.id === named.id : reach(dropped, p) <= K.ZONE_M)) c = restore();
      if (!c) c = near(p);
      if (!c) c = create(p, { signal_m: null, by: "me" });
      const v = visit && visit.id === c.id ? visit : last && last.id === c.id ? last : visitAt(c);   // also the visit I have just left
      v.pauses += 1; paused = v; rejected = null;
      settle(v);
      return c;
    }
    function reject(crossing) {                              // I said the timer's latest pause was not a wait at a crossing
      let v = paused;
      if (crossing && (!v || v.id !== crossing.id)) v = [visit, last].concat([...side.values()]).find(x => x && x.id === crossing.id && x.pauses > 0) || null;
      if (!v || v.pauses === 0) return null;
      v.pauses -= 1; rejected = v; paused = null;
      settle(v);
      const c = find(v.id);
      if (c && made === c.id && !c.stops && !c.passes) {     // it was saved by this very stop: it goes again, kept aside in case I undo
        list().splice(list().indexOf(c), 1); dropped = c; made = null;
        sync(c); changed();
        return { c, forgotten: true };
      }
      return { c, forgotten: false };
    }
    function undo() {                                        // I took that back: the pause belongs to its visit again
      const v = rejected;
      if (!v) return null;
      if (dropped && dropped.id === v.id) restore();
      rejected = null;
      if (!find(v.id)) return null;
      v.pauses += 1; paused = v;
      settle(v);
      return find(v.id);
    }
    return { at, pause, confirm, byHand, reject, undo, active, faded, share,
      waits: () => all.filter(v => v.pauses > 0 && find(v.id)).length,             // the crossings I waited at on this run
      visits: () => all.slice() };
  }

  const api = { createBook };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.CrossingVisits = api;
})(typeof self !== "undefined" ? self : this);
