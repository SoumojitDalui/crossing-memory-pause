// Record the video's picture: the presentation and the app, one step at a time, each held for as long as its narration.
//
//   node record.cjs STORY.html APP_DIR narration.json durations.json OUT_DIR [only_first_n]
//
// narration.json lists the steps. A step shows either a stop of the presentation ("show": "story", "stop": n, counted
// from 1) or the app ("show": "app", with an optional "replay" to play and its "speed"). durations.json has the seconds
// of each step's narration. Writes OUT_DIR/timeline.json: the recorded video and when each narration should start.
// Needs Playwright (Chromium).
const { chromium } = require("playwright");
const fs = require("fs");
const http = require("http");
const path = require("path");

const SETTLE = 0.9;   // seconds for a scroll or a page change before the narration starts
const GAP = 0.45;     // seconds of quiet after each narration
const ZOOM = 1.18;    // the app is shown a little larger, so it fills the picture
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css" };

function serve(dir) {                                          // the app needs a web address for its storage to work
  const server = http.createServer((req, res) => {
    const file = path.join(dir, path.normalize(decodeURIComponent(req.url.split("?")[0])).replace(/^(\.\.[\/\\])+/, ""));
    fs.readFile(file.endsWith(path.sep) || file === dir ? path.join(dir, "index.html") : file, (err, data) => {
      if (err) { res.writeHead(404); return res.end(); }
      res.writeHead(200, { "Content-Type": TYPES[path.extname(file)] || "text/html", "Cache-Control": "no-store" });
      res.end(data);
    });
  });
  return new Promise(done => server.listen(0, "127.0.0.1", () => done(server)));
}

(async () => {
  const [story, appDir, stepsFile, durationsFile, outDir, firstN] = process.argv.slice(2);
  let steps = JSON.parse(fs.readFileSync(stepsFile, "utf8")), durations = JSON.parse(fs.readFileSync(durationsFile, "utf8"));
  if (firstN) steps = steps.slice(0, +firstN);
  const server = await serve(path.resolve(appDir));
  const storyUrl = "file://" + path.resolve(story), appUrl = `http://localhost:${server.address().port}/`;
  const size = { width: 1920, height: 1080 };
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: size, recordVideo: { dir: outDir, size } });
  const page = await context.newPage();
  const wait = s => page.waitForTimeout(Math.round(s * 1000));
  const t0 = Date.now(), now = () => (Date.now() - t0) / 1000;
  const starts = [];
  let where = null;
  for (let i = 0; i < steps.length; i++) {
    const step = steps[i];
    let settle = SETTLE;
    if (step.show === "story") {
      if (where !== "story") { await page.goto(storyUrl + (step.stop > 1 ? "#" + step.stop : "")); settle = i ? 1.4 : 1.8; }
      else await page.evaluate(k => { const s = document.querySelectorAll("[data-stop]")[k];
        window.scrollTo({ top: s.getBoundingClientRect().top + window.scrollY + 4, behavior: "smooth" }); }, step.stop - 1);
    } else {
      if (where !== "app") { await page.goto(appUrl); await page.addStyleTag({ content: `html{zoom:${ZOOM}} #map{height:300px !important} footer{margin-top:70px}` });   // enlarged, with the map sized so the whole screen fits
        await page.evaluate(() => window.dispatchEvent(new Event("resize"))); }
      if (step.replay) {
        await page.selectOption("#speed", String(step.speed || 6));
        await page.click(`[data-replay="${step.replay}"]`);
        settle = 0.3;
      }
    }
    where = step.show;
    starts.push(now() + settle);
    const until = now() + settle + durations[i] + GAP;
    if (step.replay) {                                         // stay until the replay has ended and its result has been on screen
      await page.waitForFunction(() => window.CrossingApp.state().done, null, { timeout: 180000 });
      await wait(1.6);
    }
    if (now() < until) await wait(until - now());
  }
  await wait(2.6);                                             // hold the last screen so the video does not end mid-fade
  const total = now();
  await context.close();
  const video = await page.video().path();
  await browser.close();
  server.close();
  fs.writeFileSync(path.join(outDir, "timeline.json"), JSON.stringify({ video, starts, total }, null, 1));
  console.log(`recorded ${steps.length} steps, ${total.toFixed(1)} s -> ${video}`);
})().catch(e => { console.error(e); process.exit(1); });
