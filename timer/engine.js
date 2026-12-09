/* The crossing-memory pause as a rule that takes one GPS reading at a time.
   It has no screen and no network, so the app and the checks run the very same code.

   The model:
     inputs    the saved crossings (memory), the map, and a GPS reading: a position and a time
     evidence  is a saved crossing within ZONE_M?   is this reading slow (speed under SLOW_MPS)?   have I moved HOLD_M away?
     timer     running -> pause -> paused -> resume -> running

   A saved crossing is the spot where I stopped together with every signal of that junction on the map, so it is
   the same crossing whichever corner I come to.
   The timer pauses only at a crossing. Pause, either of:
     at a saved crossing: the wait is counted from the first reading within ZONE_M of it (the arrival) and is kept
       once a reading is slow while still within HOLD_M of that arrival point. If I move on first, the count is dropped
       and starts again from where I am; a slow reading then still pauses, counted from the reading before it
     at a crossing that is not saved yet: on the second slow reading in a row the map is asked whether a signalized
       crossing is here (isCrossing); if it is, the wait is counted from the first slow reading
   Anywhere else the timer keeps running, and nothing is taken off.
   Resume:
     at a saved crossing: once I am more than HOLD_M from the arrival point
     at a crossing that was not saved yet: at the first reading that is not slow

   The runner has the last word:
     hold / release        pause and resume by hand (the app does not offer this: there the timer alone decides)
     notCrossing           "that was not a crossing": the time the timer took off comes back
     wasCrossing           "that was a crossing": the wait the timer left on is taken off
   After either overrule, and after I resume by hand, the timer leaves that place alone (no pause of its own there)
   until I have been more than ZONE_M from it.
*/
(function (root) {
  "use strict";
  // A saved crossing fades (the app stops counting from arrival there) while the timer paused on fewer than FADE_SHARE
  // of my last FADE_VISITS visits to it. A faded crossing is handled as a place that is not saved, so the line comes from
  // comparing the two on the map benchmark, at crossings a runner's timer had already saved: counting from arrival saves
  // SAVED_S at a real stop and wrongly removes WRONGLY_REMOVED_S more at a run-through, so it pays where real stops are
  // more than their ratio of the visits. The app cannot see real stops, only its own pauses, and the timer pauses at
  // PAUSED_AT_STOPS of real stops and PAUSED_AT_PASSES of run-throughs; FADE_SHARE is the share of visits with a pause
  // that a crossing at break-even would show. FADE_VISITS is the fewest visits at which one pause falls below it.
  // The figures are fitted to that benchmark and the fading rule itself was not evaluated. check_app_engine.py reads them
  // from map-benchmark.json and fails if they differ.
  const WRONGLY_REMOVED_S = 0.452, SAVED_S = 9.09, PAUSED_AT_STOPS = 0.978, PAUSED_AT_PASSES = 0.077;
  const BREAK_EVEN = WRONGLY_REMOVED_S / (WRONGLY_REMOVED_S + SAVED_S), FADE_SHARE = BREAK_EVEN * PAUSED_AT_STOPS + (1 - BREAK_EVEN) * PAUSED_AT_PASSES;
  const K = { SLOW_MPS: 1.0, ZONE_M: 30, HOLD_M: 12, MAP_M: 35, JOIN_M: 40, READING_S: 6, LATE_S: 12, UNDO_S: 30,
    WRONGLY_REMOVED_S, SAVED_S, PAUSED_AT_STOPS, PAUSED_AT_PASSES, BREAK_EVEN, FADE_SHARE, FADE_VISITS: Math.ceil(1 / FADE_SHARE) };
  const EARTH_M = 6371008.8, RAD = Math.PI / 180;

  // Distance in metres between two points. A point is {lat, lon} in degrees, or {x, y} already in metres.
  function metres(a, b) {
    if (a.x !== undefined) return Math.hypot(a.x - b.x, a.y - b.y);
    const x = (b.lon - a.lon) * RAD * Math.cos((a.lat + b.lat) / 2 * RAD), y = (b.lat - a.lat) * RAD;
    return EARTH_M * Math.hypot(x, y);
  }

  // How far a place is from a saved crossing: from the nearest of its points. A crossing is {lat, lon} (or {x, y}), the
  // spot where I stopped, with `points`: the junction's signals. A plain position has no points.
  function reach(c, p) {
    let d = metres(c, p);
    for (const q of c.points || []) d = Math.min(d, metres(q, p));
    return d;
  }

  // options.crossings   the saved crossings
  // options.isCrossing  (p, id) -> true or false if the map's answer is known at once; anything else means the answer
  //                     comes later, through answer(id, yes). Without it every stop counts as being at a crossing.
  // options.onEvent     told what the rule decides
  function createTimer(options) {
    const o = options || {};
    const crossings = (o.crossings || []).slice();           // memory: the positions of the saved crossings
    const say = o.onEvent || function () {};
    let start = null, prev = null, state = "running";
    let anchor = null;                                       // at a saved crossing: where and when I arrived
    let pause = null, lowRun = 0, since = null;
    let asked = null, ids = 0;                               // a stop at a place not in memory: the question put to the map
    let muted = null;                                        // the crossing, or the spot, where I overruled the timer or resumed by hand: left alone until I leave
    let lastAuto = null, lastStop = null;                    // the last pause the timer made, and the last stop it let count
    let rejected = null;                                     // the pause I last overruled, kept so that the overrule can be undone in full
    let resumedAt = -Infinity;                               // when I last resumed by hand: a later count never reaches back before it
    const open = {};                                         // questions the map has not answered yet
    const spans = [], legs = [];                             // finished pauses, and every step between two readings
    let seen = { v: null, slow: false, near: null };

    function nearest(p) {
      let best = null;
      for (const c of crossings) { const d = reach(c, p); if (!best || d < best.d) best = { crossing: c, d }; }
      return best;
    }
    function arrive(t, p) {                                  // evidence: is this a saved crossing?
      if (muted && reach(muted, p) > K.ZONE_M) muted = null;
      const n = nearest(p);
      if (!n || n.d > K.ZONE_M || n.crossing === muted || (muted && reach(muted, p) <= K.ZONE_M)) return;
      anchor = { t, p, crossing: n.crossing, confirmed: false, last: t };
      lowRun = 0; closeQuestion(t);
      say({ type: "arrive", t, p, crossing: n.crossing, distance: n.d });
    }

    function wonder(t, p) {                                  // I have stopped at a place that is not saved: is it a crossing on the map?
      const q = asked = { id: ++ids, p, since, end: null, verdict: null };
      open[q.id] = q;
      say({ type: "stop", t, p, id: q.id, since });
      const verdict = o.isCrossing ? o.isCrossing(p, q.id) : true;
      if (verdict === true || verdict === false) answer(q.id, verdict, t);
    }
    function answer(id, yes, t) {                            // the map's answer, at once or later
      const q = open[id];
      if (!q) return;
      delete open[id];
      q.verdict = !!yes;
      const now = t !== undefined ? t : prev ? prev.t : q.since;
      if (!yes) return say({ type: "nocrossing", t: now, p: q.p, id: q.id });   // not a crossing: the timer keeps running
      if (q.end === null && asked === q && state === "running" && !anchor) { // still standing there: pause, counted from the first slow reading
        state = "paused"; pause = { mode: "ordinary", start: q.since };
        say({ type: "pause", mode: "ordinary", t: now, p: q.p, start: q.since, takenBack: now - q.since });
      } else if (q.end !== null && q.end > q.since) {        // I had moved on before the answer came: the wait is taken off afterwards
        const span = { start: q.since, end: q.end, mode: "ordinary" }, n = nearest(q.p);
        spans.push(span); lastAuto = { span, p: q.p, crossing: n && n.d <= K.ZONE_M ? n.crossing : null };
        say({ type: "late", t: now, p: q.p, wait: q.end - q.since });
      }
    }
    function closeQuestion(end) {                            // the slow stretch is over
      if (asked && asked.verdict === null) asked.end = end;
      asked = null;
    }

    // ---- the runner's own word
    function hold(t) {                                       // I pause the timer myself
      if (start === null || state === "paused") return false;
      closeQuestion(t); anchor = null; lowRun = 0;
      state = "paused"; pause = { mode: "manual", start: t };
      say({ type: "pause", mode: "manual", t, p: prev.p, start: t, takenBack: 0 });
      return true;
    }
    function release(t) {                                    // and start it again
      if (!pause || pause.mode !== "manual") return false;
      spans.push({ start: pause.start, end: t, mode: "manual" });
      say({ type: "resume", mode: "manual", t, p: prev.p, wait: t - pause.start });
      state = "running"; pause = null; lowRun = 0; resumedAt = t;
      const n = nearest(prev.p);
      muted = n && n.d <= K.ZONE_M ? n.crossing : prev.p;    // no pause of the timer's own here straight after mine, saved crossing or not
      return true;
    }
    function notCrossing(t) {                                // "that was not a crossing": the time the timer took off comes back
      const here = () => { const n = prev && nearest(prev.p); return n && n.d <= K.ZONE_M ? n.crossing : null; };
      if (pause && pause.mode !== "manual") {                // the pause is still on: end it, and count the wait after all
        const gave = t - pause.start, crossing = pause.mode === "saved" ? pause.crossing : here();
        rejected = { start: pause.start, p: prev.p, at: t, open: true, mode: pause.mode, crossing, hold: anchor ? anchor.p : prev.p };
        muted = crossing || prev.p; anchor = null; pause = null; state = "running"; lowRun = 0; asked = null; lastAuto = null;
        say({ type: "overruled", to: "counts", t, p: prev.p, seconds: gave, crossing });
        return true;
      }
      if (lastAuto) {                                        // the pause has ended: its wait goes back on the time
        const i = spans.indexOf(lastAuto.span);
        if (i >= 0) spans.splice(i, 1);
        muted = lastAuto.crossing || lastAuto.p;
        if (anchor && !anchor.confirmed && (anchor.crossing === muted || reach(muted, anchor.p) <= K.ZONE_M)) anchor = null;
        rejected = { span: lastAuto.span, p: lastAuto.p, at: t, open: false, crossing: lastAuto.crossing };
        say({ type: "overruled", to: "counts", t, p: lastAuto.p, seconds: lastAuto.span.end - lastAuto.span.start, crossing: lastAuto.crossing });
        lastAuto = null;
        return true;
      }
      return false;
    }
    function wasCrossing(t) {                                // "that was a crossing": the wait the timer left on is taken off
      if (start === null || state === "paused") return null;
      if (rejected && t - rejected.at > K.UNDO_S) rejected = null;      // too late to undo: this tap is about the stop I am at now
      if (rejected) {                                        // undoing my own "not a crossing": the same wait comes off again
        const back = rejected;
        rejected = null;
        if (muted === back.crossing || muted === back.p) muted = null;
        if (!back.open) {                                    // the pause had ended: its span goes back, for the same crossing
          spans.push(back.span); lastAuto = { span: back.span, p: back.p, crossing: back.crossing };
          say({ type: "late", by: "me", undo: true, t, p: back.p, wait: back.span.end - back.span.start, crossing: back.crossing });
          return back.p;
        }
        if (metres(prev.p, back.hold) <= K.HOLD_M) {         // I am still standing there: the same pause again, under the same rule
          if (asked) delete open[asked.id];
          asked = null; lastStop = null; lowRun = 0;
          state = "paused"; pause = { mode: back.mode, start: back.start, crossing: back.crossing, byMe: true };
          anchor = back.mode === "saved" ? { t: back.start, p: back.hold, crossing: back.crossing, confirmed: true, last: prev.t } : null;
          say({ type: "pause", mode: back.mode, by: "me", undo: true, t, p: back.p, start: back.start, takenBack: t - back.start, crossing: back.crossing });
          return back.p;
        }
        // I have moved on since: the wait goes back as far as the timer saw me stand there
        // (I stood on there after my overrule if the slow readings ran straight on from it, at the same spot)
        const stoodOn = lastStop && lastStop.since <= back.at && lastStop.end > back.at && metres(lastStop.p, back.hold) <= K.HOLD_M;
        const end = stoodOn ? lastStop.end : back.at, span = { start: back.start, end, mode: back.mode };
        if (stoodOn) { if (lastStop.id) delete open[lastStop.id]; lastStop = null; }
        spans.push(span); lastAuto = { span, p: back.p, crossing: back.crossing };
        say({ type: "late", by: "me", undo: true, t, p: back.p, wait: end - back.start, crossing: back.crossing });
        return back.p;
      }
      if (lowRun >= 1 && since !== null) {                   // I am still standing here: pause now, counted from the first slow reading
        const from = since, at = asked ? asked.p : prev.p;
        if (asked) delete open[asked.id];
        asked = null; anchor = null; lastStop = null;
        state = "paused"; pause = { mode: "ordinary", start: from, byMe: true };
        say({ type: "pause", mode: "ordinary", by: "me", t, p: at, start: from, takenBack: t - from });
        return at;
      }
      if (lastStop && lastStop.end > lastStop.since) {       // I have moved on: the wait there is taken off afterwards
        const span = { start: lastStop.since, end: lastStop.end, mode: "ordinary" }, at = lastStop.p;
        if (lastStop.id) delete open[lastStop.id];           // the map's answer for this stop is no longer wanted
        spans.push(span); lastAuto = { span, p: at, crossing: null }; lastStop = null;
        say({ type: "late", by: "me", t, p: at, wait: span.end - span.start });
        return at;
      }
      return null;
    }

    function reading(t, p) {
      if (start === null) { start = t; prev = { t, p }; seen.near = nearest(p); arrive(t, p); return view(t); }
      const dt = t - prev.t;
      if (dt <= 0) return view(t);
      const d = metres(prev.p, p), v = d / dt, before = prev.t;
      // evidence: is this reading slow? After a gap in the readings a low average speed is not enough: I must also be where I was.
      const slow = v < K.SLOW_MPS && !(dt > K.LATE_S && d > K.HOLD_M);
      const late = pause && pause.mode !== "manual" && dt > K.LATE_S ? dt - K.LATE_S : 0;   // readings had stopped coming during a pause
      legs.push({ t0: before, t1: t, d });
      if (pause && pause.mode === "manual") {                // paused by hand: nothing is decided until I resume
        prev = { t, p }; seen = { v, slow, near: nearest(p) };
        return view(t);
      }
      if (anchor) {
        if (metres(p, anchor.p) <= K.HOLD_M) {               // evidence: have I moved away? not yet
          anchor.last = t;
          if (slow && !anchor.confirmed) {                   // decision: pause, and count the wait from my arrival
            anchor.confirmed = true; state = "paused"; pause = { mode: "saved", start: anchor.t, crossing: anchor.crossing }; rejected = null;
            say({ type: "pause", mode: "saved", t, p, start: anchor.t, takenBack: t - anchor.t, crossing: anchor.crossing });
          }
        } else {                                             // moved away
          if (anchor.confirmed) {                            // decision: resume; the wait ends at the last reading that was still here
            const span = { start: anchor.t, end: anchor.last, mode: "saved" };
            spans.push(span); lastAuto = { span, p: anchor.p, crossing: anchor.crossing };
            state = "running"; pause = null;
            say({ type: "resume", mode: "saved", t, p, wait: anchor.last - anchor.t });
            anchor = null; arrive(t, p);
          } else {
            // I had drifted from where I arrived before this reading. If it is slow and the reading before was still at the
            // crossing, I have stopped here all the same: pause, counted from that reading.
            const was = slow ? nearest(prev.p) : null;
            if (was && was.d <= K.ZONE_M && was.crossing !== muted && !(muted && reach(muted, prev.p) <= K.ZONE_M)) {
              anchor = { t: before, p: prev.p, crossing: was.crossing, confirmed: true, last: t };
              state = "paused"; pause = { mode: "saved", start: before, crossing: was.crossing }; rejected = null;
              say({ type: "pause", mode: "saved", drifted: true, t, p, start: before, takenBack: t - before, crossing: was.crossing });
            } else {
              say({ type: "drop", t, p, crossing: anchor.crossing });   // never slow: the count is dropped
              anchor = null; arrive(t, p);
            }
          }
        }
      } else if (state === "paused") {                       // paused at a crossing that was not saved when I stopped
        if (!slow) {
          const span = { start: pause.start, end: before, mode: "ordinary" }, n = nearest(p);
          spans.push(span); lastAuto = { span, p: prev.p, crossing: n && n.d <= K.ZONE_M ? n.crossing : null };
          state = "running";
          say({ type: "resume", mode: "ordinary", t, p, wait: before - pause.start });
          pause = null; lowRun = 0; asked = null;
          arrive(t, p);
        }
      } else {
        if (slow) {
          lowRun += 1;
          if (lowRun === 1) since = Math.max(before, resumedAt);
          // decision: on the second slow reading, pause if the map shows a crossing here; asked again if I have shuffled on to another spot
          const overruled = muted && reach(muted, p) <= K.ZONE_M;          // I said this place is not a crossing: the map is not asked again here
          if (lowRun >= 2 && !overruled && (!asked || (asked.verdict === false && metres(asked.p, p) > K.HOLD_M))) wonder(t, p);
        } else {
          if (lowRun >= 1) lastStop = { since, end: before, p: asked ? asked.p : prev.p, id: asked ? asked.id : null };   // a stop that counted
          lowRun = 0; closeQuestion(before);
        }
        if (state === "running") arrive(t, p);
      }
      if (late && pause && state === "paused") say({ type: "back", t, p, seconds: late });   // and I am still here: that time comes off after all
      prev = { t, p };
      seen = { v, slow, near: nearest(p) };
      return view(t);
    }

    function offParts(now) {                                 // the stretches of time taken off, in order, none overlapping
      const parts = spans.map(s => [s.start, s.end]);
      if (pause) {                                           // one I made by hand runs to now; the timer's own only while readings keep coming:
        // once one is LATE_S overdue nothing shows I am still standing, so the clock counts on (view().overdue says so)
        const until = pause.mode === "manual" || !prev ? now : Math.min(now, prev.t + K.LATE_S);
        parts.push([pause.start, until]);
      }
      parts.sort((a, b) => a[0] - b[0]);
      const out = [];
      for (const [a, b] of parts) {
        if (b <= a) continue;
        const top = out[out.length - 1];
        if (top && a <= top[1]) top[1] = Math.max(top[1], b); else out.push([a, b]);
      }
      return out;
    }
    const sum = parts => parts.reduce((total, [a, b]) => total + b - a, 0);   // the time taken off: every second once, even where two pauses overlap
    function view(now) {
      if (start === null) return { state: "ready", elapsed: 0, moving: 0, paused: 0, distance: 0, saved: crossings.length, anchor: null, near: null, v: null, slow: false, lowRun: 0, mode: null, pausedSince: null, asking: false, refused: false,
        stopId: null, standing: false, tookOff: null, leftOn: null, overdue: 0, byHand: 0, byMe: false, rejected: null };
      const parts = offParts(now), elapsed = now - start, paused = sum(parts), moving = Math.max(0, elapsed - paused);
      let distance = 0;                                      // between two readings, the share of the distance for the time the timer was running: an estimate
      for (const leg of legs) {
        let off = 0;
        for (const [a, b] of parts) off += Math.max(0, Math.min(b, leg.t1) - Math.max(a, leg.t0));
        distance += leg.d * (1 - Math.min(1, off / (leg.t1 - leg.t0)));
      }
      return {
        state, mode: pause ? pause.mode : null, pausedSince: pause ? pause.start : null, elapsed, moving, paused, distance,
        pace: distance > 20 ? moving / (distance / 1000) : null,                 // seconds per kilometre
        v: seen.v, slow: seen.slow, lowRun,
        asking: !!(asked && asked.verdict === null),                             // stopped, and the map has not answered yet
        refused: !!(asked && asked.verdict === false),                           // stopped, and the map shows no crossing here
        stopId: asked ? asked.id : null,
        overdue: pause && pause.mode !== "manual" && prev && now - prev.t > K.LATE_S ? now - prev.t : 0,   // paused, but no reading for this long
        byHand: spans.reduce((sum, s) => sum + (s.mode === "manual" ? s.end - s.start : 0), 0) + (pause && pause.mode === "manual" ? Math.max(0, now - pause.start) : 0),
        byMe: !!(pause && pause.byMe),                                           // this pause is my own word, not the timer's
        rejected: rejected && now - rejected.at <= K.UNDO_S ? { at: rejected.at, seconds: rejected.open ? rejected.at - rejected.start : rejected.span.end - rejected.span.start } : null,
        standing: state === "running" && lowRun >= 1,                            // slow just now, and the timer is counting
        tookOff: lastAuto ? { ended: lastAuto.span.end, seconds: lastAuto.span.end - lastAuto.span.start } : null,
        leftOn: lastStop ? { ended: lastStop.end, seconds: lastStop.end - lastStop.since } : null,
        near: seen.near ? { d: seen.near.d, crossing: seen.near.crossing } : null,
        anchor: anchor ? { since: anchor.t, away: prev ? metres(prev.p, anchor.p) : 0, confirmed: anchor.confirmed, counted: now - anchor.t } : null,
        saved: crossings.length,
      };
    }

    // Close a pause that is still open when the recording ends, the way the test bench does.
    function finish(now) {                                   // a pause by hand runs to the end of the run, if the app gives its time
      if (anchor && anchor.confirmed) spans.push({ start: anchor.t, end: anchor.last, mode: "saved" });
      else if (pause && pause.mode !== "saved" && prev) spans.push({ start: pause.start, end: pause.mode === "manual" && now !== undefined ? now : prev.t, mode: pause.mode });
      anchor = null; pause = null; state = "running";
      return spans.filter(s => s.end > s.start);
    }

    return {
      reading, view, finish, answer, hold, release, notCrossing, wasCrossing,
      waiting: id => !!open[id],                             // is the map's answer to this question still wanted?
      addCrossing(c) { crossings.push(c); if (prev) seen.near = nearest(prev.p); return c; },
      removeCrossing(id) {                                   // forgotten, or no longer used
        const i = crossings.findIndex(c => c.id === id);
        if (i < 0) return;
        if (anchor && anchor.crossing === crossings[i] && !anchor.confirmed) anchor = null;
        crossings.splice(i, 1);
        if (prev) seen.near = nearest(prev.p);
      },
      crossings: () => crossings.slice(),
      spans: () => spans.slice(),
      started: () => start !== null,
    };
  }

  const api = { K, metres, reach, createTimer };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.CrossingTimer = api;
})(typeof self !== "undefined" ? self : this);
