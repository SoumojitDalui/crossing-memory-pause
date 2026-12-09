// Checks of the runner's own word on the timer rule: pause by hand, the two overrules, undoing them, and the limits
// on what a pause may take off. Run with:   node timer/check_overrule.cjs
// It prints one line per check and exits with an error if any fails. (The replay of recorded visits against the
// test bench is a separate check: evaluation/crossing/endomondo/check_app_engine.py.)
const assert = require("assert");
const { createTimer, K } = require("./engine.js");

// A runner on a straight line: step(d) is one reading, 6 s later and d metres further on.
function runner(crossings, isCrossing) {
  const events = [], t = createTimer({ crossings, isCrossing, onEvent: e => events.push(e) });
  let x = 0, s = 0;
  t.reading(0, { x: 0, y: 0 });
  return { t, events, step(d, n = 1) { for (let i = 0; i < n; i++) { x += d; s += 6; t.reading(s, { x, y: 0 }); } return s; }, now: () => s,
    off: () => t.view(s).paused, state: () => t.view(s).state, last: type => events.filter(e => e.type === type).pop() };
}
const saved = () => [{ x: 100, y: 0, id: "c1" }];
let passed = 0;
function check(name, body) { body(); passed += 1; console.log("ok  " + name); }

check("a saved crossing pauses on the first slow reading, counted from the arrival", () => {
  const r = runner(saved(), () => null);
  r.step(18, 5); r.step(2); r.step(0);
  assert.strictEqual(r.state(), "paused"); assert.strictEqual(r.off(), 12);
});
check("a slow reading at a saved crossing pauses even after I have drifted from where I arrived, counted from the reading before", () => {
  const events = [], t = createTimer({ crossings: saved(), onEvent: e => events.push(e) });
  let at = 0;
  for (const x of [0, 18, 36, 54, 72, 78, 83]) { t.reading(at, { x, y: 0 }); at += 2; }   // readings 2 s apart: I arrive at 72 m and keep moving
  t.reading(at, { x: 84.5, y: 0 });                                    // slow, but 12.5 m from where I arrived
  const v = t.view(at), paused = events.filter(e => e.type === "pause").pop();
  assert.strictEqual(v.state, "paused"); assert.strictEqual(v.mode, "saved"); assert.strictEqual(v.pausedSince, at - 2);
  assert.strictEqual(paused.drifted, true); assert.strictEqual(paused.crossing.id, "c1");
});
check("a saved crossing is its spot and the junction's signals: I am counted from arrival at any corner of it", () => {
  const r = runner([{ x: 100, y: 0, id: "c1", points: [{ x: 160, y: 0 }, { x: 175, y: 0 }] }], () => null);
  r.step(18, 8);                                                      // 144 m on: 44 m past the spot where I once stopped, 16 m from one of its signals
  assert.ok(r.t.view(r.now()).anchor, "counting from arrival"); assert.strictEqual(r.last("arrive").crossing.id, "c1");
  r.step(2); assert.strictEqual(r.state(), "paused"); assert.strictEqual(r.t.view(r.now()).mode, "saved");
});
check("'not a crossing' puts the time back, and the timer stays overruled while I stand there", () => {
  const r = runner(saved(), () => null);
  r.step(18, 5); r.step(2); r.step(0);
  assert.ok(r.t.notCrossing(r.now())); assert.strictEqual(r.off(), 0);
  r.step(0, 4); assert.strictEqual(r.state(), "running"); assert.strictEqual(r.off(), 0);
});
check("undoing 'not a crossing' takes the whole wait off again, not just the seconds since", () => {
  const r = runner(saved(), () => null);
  r.step(18, 5); r.step(2); r.step(0); r.step(0);                      // 18 s into the wait
  const before = r.off();
  r.t.notCrossing(r.now()); r.step(0);
  assert.ok(r.t.view(r.now()).rejected, "the undo is on offer");
  r.t.wasCrossing(r.now());
  assert.strictEqual(r.state(), "paused"); assert.strictEqual(r.off(), before + 6);
});
check("an undone pause at a saved crossing is the same kind of pause: one fast reading does not end it, moving away does", () => {
  const r = runner(saved(), () => null);
  r.step(18, 5); r.step(2); r.step(0);
  r.t.notCrossing(r.now()); r.step(0); r.t.wasCrossing(r.now());
  assert.strictEqual(r.t.view(r.now()).mode, "saved");
  r.step(8); assert.strictEqual(r.state(), "paused", "8 m in 6 s is not slow, but I have not moved 12 m away");
  r.step(13); assert.strictEqual(r.state(), "running");
});
check("an undo after I have moved on still takes the rejected wait off, and is then used up", () => {
  const r = runner(saved(), () => null);
  r.step(18, 5); r.step(2); r.step(0); const waited = r.off();
  r.t.notCrossing(r.now()); r.step(0); r.step(14);                    // stood 6 s more, then moved 14 m: still inside the 30 m
  assert.ok(r.t.view(r.now()).rejected);
  r.t.wasCrossing(r.now());
  assert.ok(r.off() >= waited, "at least the rejected wait is off again"); assert.strictEqual(r.t.view(r.now()).rejected, null);
  assert.strictEqual(r.state(), "running");
});
check("an undo offer runs out after UNDO_S seconds; a later tap then means the stop I am at", () => {
  const r = runner(saved(), () => null);
  r.step(18, 5); r.step(2); r.step(0);
  r.t.notCrossing(r.now()); r.step(0, 7);                             // 42 s later, still standing
  assert.strictEqual(r.t.view(r.now()).rejected, null);
  r.t.wasCrossing(r.now());
  assert.strictEqual(r.t.view(r.now()).mode, "ordinary"); assert.ok(r.off() < 48, "counted from the stop I am at, not from the old arrival");
});
check("time paused by hand is reported apart from waits the timer took off", () => {
  const r = runner(saved(), () => null);
  r.step(18, 2); r.t.hold(r.now()); r.step(0); r.t.release(r.now()); r.step(18, 3); r.step(2); r.step(0); r.step(13);
  const v = r.t.view(r.now()); assert.strictEqual(v.byHand, 6); assert.ok(v.paused - v.byHand > 0);
});
check("an undo is still on offer after I have run more than 30 m on, until UNDO_S has passed", () => {
  const r = runner(saved(), () => null);
  r.step(18, 5); r.step(2); r.step(0); const waited = r.off();
  r.t.notCrossing(r.now()); r.step(18, 3);                             // 54 m on, 18 s later
  assert.ok(r.t.view(r.now()).rejected, "still on offer");
  r.t.wasCrossing(r.now());
  assert.strictEqual(r.off(), waited); assert.strictEqual(r.state(), "running");
  const late = runner(saved(), () => null);
  late.step(18, 5); late.step(2); late.step(0); late.t.notCrossing(late.now()); late.step(18, 6);   // 36 s later
  assert.strictEqual(late.t.view(late.now()).rejected, null); late.t.wasCrossing(late.now()); assert.strictEqual(late.off(), 0);
});
check("an undo after I have moved on restores that pause's own wait, not a later stop nearby", () => {
  const r = runner(saved(), () => null);
  r.step(18, 5); r.step(2); r.step(0); const waited = r.off(), at = r.now();          // paused at the saved crossing
  r.t.notCrossing(at); r.step(18); r.step(0, 2); r.step(18);                         // ran 18 m on, stood there 12 s, ran on
  r.t.wasCrossing(r.now() + 1);
  assert.strictEqual(r.off(), waited, "only the rejected wait is back: not the running to the second spot, nor the standing there");
});
check("a place I resumed at by hand stays left alone even if the map then saves a crossing there", () => {
  const r = runner([], () => null);
  r.step(18, 2); r.step(0, 2); const id = r.last("stop").id;                          // stopped; the map has been asked
  r.t.hold(r.now()); r.t.release(r.now() + 1);
  r.t.addCrossing({ x: 36, y: 0, id: "late" }); r.t.answer(id, true);                // the answer comes after my Resume
  const off = r.off(); r.step(0, 3);
  assert.strictEqual(r.state(), "running"); assert.strictEqual(r.off(), off);
});
check("a short pause between two readings takes off its share of the distance, not all of it", () => {
  const r = runner([], () => null);
  r.t.reading(60, { x: 180, y: 0 });                                                 // one reading a minute later, 180 m on
  r.t.hold(70); r.t.release(72); r.t.reading(120, { x: 360, y: 0 });                  // 2 s paused by hand inside the next minute
  const v = r.t.view(120);
  assert.strictEqual(v.paused, 2); assert.ok(Math.abs(v.distance - (180 + 180 * 58 / 60)) < 1e-9);
});
check("overruling again after an undo of an ended pause still names the crossing", () => {
  const r = runner(saved(), () => null);
  r.step(18, 5); r.step(2); r.step(0); r.step(13);
  r.t.notCrossing(r.now()); r.t.wasCrossing(r.now()); r.t.notCrossing(r.now());
  assert.strictEqual(r.last("overruled").crossing.id, "c1"); assert.strictEqual(r.off(), 0);
});
check("overruling a pause that has ended removes its wait, cancels the new count, and can be undone", () => {
  const r = runner(saved(), () => null);
  r.step(18, 5); r.step(2); r.step(0); r.step(13);                     // moved on 13 m: resumed, still inside the 30 m
  const waited = r.off(); assert.ok(waited > 0);
  r.t.notCrossing(r.now()); assert.strictEqual(r.off(), 0);
  r.step(0, 3); assert.strictEqual(r.state(), "running"); assert.strictEqual(r.off(), 0);
  r.t.wasCrossing(r.now()); assert.strictEqual(r.off(), waited);
});
check("a rejected late pause names the crossing that was saved for it", () => {
  const r = runner([], () => null);
  r.step(18, 3); r.step(0, 2); const id = r.last("stop").id; r.step(18, 2);
  r.t.addCrossing({ x: 54, y: 0, id: "new" }); r.t.answer(id, true);
  assert.strictEqual(r.off(), 12);
  r.t.notCrossing(r.now());
  assert.strictEqual(r.last("overruled").crossing.id, "new"); assert.strictEqual(r.off(), 0);
});
check("'this is a crossing' while the map is asked closes the question, so the map's answer is not counted on top", () => {
  const r = runner([], () => null);
  r.step(18, 3); r.step(0, 2); const id = r.last("stop").id;
  assert.ok(r.t.waiting(id)); r.t.wasCrossing(r.now()); assert.ok(!r.t.waiting(id));
  const off = r.off(); r.t.answer(id, true); assert.strictEqual(r.off(), off); assert.strictEqual(r.state(), "paused");
});
check("'that was a crossing' after moving on takes the wait off once, whatever the map then says", () => {
  const r = runner([], () => null);
  r.step(18, 3); r.step(0, 2); const id = r.last("stop").id; r.step(18);
  r.t.wasCrossing(r.now()); const off = r.off(); assert.strictEqual(off, 12);
  r.t.answer(id, true); assert.strictEqual(r.off(), off);
});
check("a stop the map refuses counts, and nothing is taken off", () => {
  const r = runner([], () => false);
  r.step(18, 3); r.step(0, 4); assert.strictEqual(r.state(), "running"); assert.strictEqual(r.off(), 0);
  assert.ok(r.t.view(r.now()).refused);
});
check("pause and resume by hand take off exactly the time between them", () => {
  const r = runner([], () => null);
  r.step(18, 2); r.t.hold(r.now()); r.step(0, 3); r.t.release(r.now() + 2);
  assert.strictEqual(r.t.view(r.now() + 2).paused, 20);
});
check("after I resume by hand at a place that is not saved, the timer does not pause there again until I leave", () => {
  const r = runner([], () => true);
  r.step(18, 2); r.t.hold(r.now()); r.step(0); r.t.release(r.now());
  r.step(0, 4); assert.strictEqual(r.state(), "running", "standing on after my Resume: still counting");
  r.step(18, 3); r.step(0, 3); assert.strictEqual(r.state(), "paused", "a stop somewhere else is the timer's to pause again");
});
check("time is never taken off twice where a pause by hand and a later one meet", () => {
  const r = runner([], () => true);
  r.step(18, 2); r.step(0); const held = r.now(); r.t.hold(held); r.t.release(held + 2);   // resumed 2 s after the last reading
  r.step(0, 2); assert.strictEqual(r.state(), "running");
  r.t.wasCrossing(r.now());                                                        // "this is a crossing": counted back, but not past my Resume
  const v = r.t.view(r.now());
  assert.strictEqual(v.state, "paused"); assert.strictEqual(v.paused, r.now() - held);
});
check("a pause of the timer's own stops taking time off when readings stop coming", () => {
  const r = runner(saved(), () => null);
  r.step(18, 5); r.step(2); r.step(0);
  assert.strictEqual(r.t.view(r.now() + 8).paused, 20); assert.strictEqual(r.t.view(r.now() + 8).overdue, 0);   // a reading a little late changes nothing
  const v = r.t.view(r.now() + 600);
  assert.strictEqual(v.paused, 12 + K.LATE_S); assert.strictEqual(v.overdue, 600);                             // and the view says the pause has no readings behind it
  r.t.finish(r.now() + 600); assert.strictEqual(r.t.view(r.now() + 600).paused, 12);
});
check("when readings come back and I am still at the crossing, the time without them is taken off, and the app is told", () => {
  const r = runner(saved(), () => null);
  r.step(18, 5); r.step(2); r.step(0);
  r.t.reading(r.now() + 60, { x: 92, y: 0 });
  assert.strictEqual(r.last("back").seconds, 60 - K.LATE_S); assert.strictEqual(r.t.view(r.now() + 60).paused, 72);
});
check("after a gap, a pause at a crossing not saved yet goes on only if I am still in the same place", () => {
  const still = runner([], () => true), moved = runner([], () => true);
  for (const r of [still, moved]) { r.step(18, 3); r.step(0, 3); assert.strictEqual(r.state(), "paused"); }
  still.t.reading(still.now() + 40, { x: 54 + 5, y: 0 });               // 5 m in 40 s: still here
  assert.strictEqual(still.t.view(still.now() + 40).state, "paused"); assert.strictEqual(still.last("back").seconds, 40 - K.LATE_S);
  moved.t.reading(moved.now() + 40, { x: 54 + 30, y: 0 });              // 30 m in 40 s averages 0.75 m/s, but I am not where I was
  const v = moved.t.view(moved.now() + 40);
  assert.strictEqual(v.state, "running"); assert.strictEqual(moved.last("back"), undefined); assert.strictEqual(v.paused, 18);
});
check("when readings come back and I have moved on, the wait ends at the last reading that showed me there", () => {
  const r = runner(saved(), () => null);
  r.step(18, 5); r.step(2); r.step(0);
  r.t.reading(r.now() + 60, { x: 300, y: 0 });
  assert.strictEqual(r.last("back"), undefined); assert.strictEqual(r.t.view(r.now() + 60).paused, 12);
});
check("a pause by hand runs on until I resume or the run ends", () => {
  const r = runner([], () => null);
  r.step(18, 2); r.t.hold(r.now()); assert.strictEqual(r.t.view(r.now() + 90).paused, 90);
  r.t.finish(r.now() + 90); assert.strictEqual(r.t.view(r.now() + 90).paused, 90);
});
check("the fading figures follow from the benchmark figures", () => {
  const even = K.WRONGLY_REMOVED_S / (K.WRONGLY_REMOVED_S + K.SAVED_S);
  assert.ok(Math.abs(K.FADE_SHARE - (even * K.PAUSED_AT_STOPS + (1 - even) * K.PAUSED_AT_PASSES)) < 1e-12);
  assert.strictEqual(K.FADE_VISITS, Math.ceil(1 / K.FADE_SHARE));
  assert.ok(1 / K.FADE_VISITS < K.FADE_SHARE && 1 / (K.FADE_VISITS - 1) >= K.FADE_SHARE, "one pause falls below the line at exactly this many visits");
});
console.log(`${passed} checks passed`);
