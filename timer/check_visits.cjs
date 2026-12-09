// Checks of the app's memory of each crossing (visits.js): stops and passes, overrules and undos, fading.
// Run with:   node timer/check_visits.cjs
// It prints one line per check and exits with an error if any fails.
const assert = require("assert");
const { K, reach } = require("./engine.js");
const { createBook } = require("./visits.js");

const HERE = { x: 100, y: 0 }, FAR = { x: 500, y: 0 };
const crossing = (more) => Object.assign({ id: "c1", x: 100, y: 0, stops: 0, passes: 0, recent: [] }, more);
function book(memory) {
  const timer = [], log = [];
  let clock = 0;
  const b = createBook({ memory: () => memory, K, reach, use: c => timer.push("+" + c.id), drop: c => timer.push("-" + c.id), say: t => log.push(t), now: () => ++clock });
  b.active();
  return { b, timer, log, memory };
}
const figures = c => [c.stops, c.passes, c.recent.map(e => e.s).join("")];
const NEEDED = Math.ceil(K.FADE_SHARE * K.FADE_VISITS);      // the pauses in the last FADE_VISITS visits that keep a crossing in use
let passed = 0;
function check(name, body) { body(); passed += 1; console.log("ok  " + name); }

check("a visit without a pause is a pass, once I have left", () => {
  const { b, memory } = book([crossing()]);
  b.at(HERE); assert.deepStrictEqual(figures(memory[0]), [0, 0, ""]);
  b.at(FAR); assert.deepStrictEqual(figures(memory[0]), [0, 1, "0"]);
});
check("a visit with pauses is one stop, however many pauses", () => {
  const { b, memory } = book([crossing()]);
  b.at(HERE); b.pause(memory[0]); b.pause(memory[0]); b.at(FAR);
  assert.deepStrictEqual(figures(memory[0]), [1, 0, "1"]); assert.strictEqual(b.waits(), 1);
});
check("a pause I overrule while I am there leaves a pass", () => {
  const { b, memory } = book([crossing()]);
  b.at(HERE); b.pause(memory[0]); b.reject(memory[0]);
  assert.deepStrictEqual(figures(memory[0]), [0, 0, ""]);
  b.at(FAR); assert.deepStrictEqual(figures(memory[0]), [0, 1, "0"]); assert.strictEqual(b.waits(), 0);
});
check("a pause I overrule after leaving turns that visit into a pass, and undoing it into a stop again", () => {
  const { b, memory } = book([crossing()]);
  b.at(HERE); b.pause(memory[0]); b.at(FAR);
  b.reject(memory[0]); assert.deepStrictEqual(figures(memory[0]), [0, 1, "0"]);
  b.undo(); assert.deepStrictEqual(figures(memory[0]), [1, 0, "1"]);
});
check("two pauses, leave, overrule one, undo: still one visit and one stop", () => {
  const { b, memory } = book([crossing()]);
  b.at(HERE); b.pause(memory[0]); b.pause(memory[0]); b.at(FAR);
  b.reject(memory[0]); assert.deepStrictEqual(figures(memory[0]), [1, 0, "1"]);
  b.undo(); assert.deepStrictEqual(figures(memory[0]), [1, 0, "1"]);
  assert.strictEqual(b.visits().length, 1); assert.strictEqual(b.waits(), 1);
});
check("an overrule after I have come back goes to the visit the pause belonged to", () => {
  const { b, memory } = book([crossing()]);
  b.at(HERE); b.pause(memory[0]); b.at(FAR); b.at(HERE);              // a second visit has begun
  b.reject(memory[0]); assert.deepStrictEqual(figures(memory[0]), [0, 1, "0"]);
  b.at(FAR); assert.deepStrictEqual(figures(memory[0]), [0, 2, "00"]);
});
check("'that was a crossing' after a pass turns that visit into a stop, not into a second visit", () => {
  const { b, memory } = book([crossing()]);
  b.at(HERE); b.at(FAR); b.byHand(HERE);
  assert.deepStrictEqual(figures(memory[0]), [1, 0, "1"]); assert.strictEqual(b.visits().length, 1);
});
check("a stop the map confirms at a new place saves a crossing; overruling it forgets it; undoing brings it back", () => {
  const { b, timer, memory } = book([]);
  b.at(HERE); const { c, again } = b.confirm(HERE, { d: 11.2, lat: 1, lon: 2 });
  assert.strictEqual(again, false); assert.deepStrictEqual(figures(c), [1, 0, "1"]); assert.strictEqual(c.signal_m, 11); assert.deepStrictEqual(timer, ["+" + c.id]);
  assert.strictEqual(b.reject(null).forgotten, true); assert.strictEqual(memory.length, 0); assert.strictEqual(timer.pop(), "-" + c.id);
  assert.strictEqual(b.undo(), c); assert.deepStrictEqual(figures(memory[0]), [1, 0, "1"]); assert.strictEqual(timer.pop(), "+" + c.id);
});
check("a saved crossing is its spot and the junction's signals: another corner of it is the same crossing", () => {
  const { b, memory } = book([]);
  b.at(HERE); const { c } = b.confirm(HERE, { d: 9, lat: 1, lon: 2 }, [{ x: 105, y: 5 }, { x: 150, y: 0 }]);
  b.at(FAR); b.at({ x: 170, y: 0 });                                  // 70 m from where I stopped, 20 m from a signal of that junction
  assert.strictEqual(b.visits().length, 2); assert.strictEqual(b.visits()[1].id, c.id);
  const { c: same, again } = b.confirm({ x: 170, y: 0 }, { d: 20, lat: 1, lon: 2 }, [{ x: 150, y: 0 }]);
  assert.strictEqual(again, true); assert.strictEqual(same, c); assert.strictEqual(memory.length, 1); assert.deepStrictEqual(figures(c).slice(0, 2), [2, 0]);
});
check("a stop at a place that is already saved uses that crossing", () => {
  const { b, memory } = book([crossing()]);
  b.at(HERE); const { c, again } = b.confirm({ x: 110, y: 0 }, { d: 5, lat: 1, lon: 2 });
  assert.strictEqual(again, true); assert.strictEqual(c, memory[0]); assert.strictEqual(memory.length, 1);
});
check("a crossing fades once the timer paused on too few of the last visits, and the timer is told", () => {
  const { b, timer, log, memory } = book([crossing({ stops: 10, recent: Array(NEEDED).fill(1) })]);       // however many stops long ago
  for (let i = 0; i < K.FADE_VISITS - NEEDED; i++) { b.at(HERE); b.at(FAR); }
  assert.strictEqual(memory[0].off, false, "enough stops are still among the last visits");
  b.at(HERE); b.at(FAR);                                              // one more pass pushes a stop out of the last visits
  assert.strictEqual(memory[0].off, true); assert.deepStrictEqual(timer, ["-c1"]); assert.strictEqual(b.share(memory[0]).visits, K.FADE_VISITS);
  assert.ok(/rarely stop/.test(log.join(" ")));
});
check("a faded crossing is used again only when the share is back above the line", () => {
  const { b, timer, memory } = book([crossing({ recent: Array(K.FADE_VISITS).fill(0), passes: K.FADE_VISITS })]);
  assert.strictEqual(memory[0].off, true); assert.strictEqual(b.active().length, 0);
  for (let n = 1; n <= NEEDED; n++) {
    b.at(HERE); b.confirm(HERE, { d: 5, lat: 1, lon: 2 }); b.at(FAR);
    assert.strictEqual(memory[0].off, n < NEEDED, `after ${n} stops in the last ${K.FADE_VISITS} visits`);
  }
  assert.deepStrictEqual(timer, ["+c1"]);
});
check("a stop at a faded crossing that I overrule leaves it as it was", () => {
  const { b, timer, memory } = book([crossing({ recent: Array(K.FADE_VISITS).fill(0).map((x, i) => (i >= K.FADE_VISITS - (NEEDED - 1) ? 1 : 0)), passes: K.FADE_VISITS })]);   // one pause short
  assert.strictEqual(memory[0].off, true);
  const before = figures(memory[0]);
  b.at(HERE); b.confirm(HERE, { d: 5, lat: 1, lon: 2 }); assert.strictEqual(memory[0].off, false, "this stop brings it back");
  b.reject(memory[0]); assert.strictEqual(memory[0].off, true); assert.deepStrictEqual(figures(memory[0]), before);
  assert.deepStrictEqual(timer, ["+c1", "-c1"]);
});
check("a memory kept by an earlier version of the app is read as it is", () => {
  const { b, memory } = book([crossing({ stops: 2, passes: 1, recent: [1, 0, 1], off: true })]);
  assert.strictEqual(memory[0].off, false); assert.deepStrictEqual(b.share(memory[0]), { stops: 2, visits: 3 });
});
check("between two crossings whose zones overlap, a pause counts for the one it was at, and each visit once", () => {
  const two = [crossing(), crossing({ id: "c2", x: 140 })];
  const { b } = book(two);
  b.at({ x: 118, y: 0 });                                             // 18 m from c1, 22 m from c2: the visit is to c1
  b.pause(two[1]);                                                    // the timer paused at c2
  b.at({ x: 135, y: 0 }); b.at(FAR);                                  // out of c1's zone, on through c2's, and away
  assert.deepStrictEqual(figures(two[0]), [0, 1, "0"]); assert.deepStrictEqual(figures(two[1]), [1, 0, "1"]);
});
console.log(`${passed} checks passed`);
