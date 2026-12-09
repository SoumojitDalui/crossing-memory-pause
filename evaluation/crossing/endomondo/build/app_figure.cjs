// Take the report's picture of the app on a laptop: the second replay, paused at the crossing saved during the first.
//
//   node app_figure.cjs APP_DIR OUT.png
//
// Needs Playwright (Chromium). The app is served from a local address so that its storage works.
const { chromium } = require("playwright");
const fs = require("fs");
const http = require("http");
const path = require("path");
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css" };

(async () => {
  const [appDir, out] = process.argv.slice(2);
  const dir = path.resolve(appDir);
  const server = http.createServer((req, res) => {
    const name = decodeURIComponent(req.url.split("?")[0]).replace(/\.\./g, "");
    fs.readFile(path.join(dir, name === "/" ? "index.html" : name), (err, data) => {
      if (err) { res.writeHead(404); return res.end(); }
      res.writeHead(200, { "Content-Type": TYPES[path.extname(name)] || "text/html", "Cache-Control": "no-store" });
      res.end(data);
    });
  });
  await new Promise(done => server.listen(0, "127.0.0.1", done));
  const browser = await chromium.launch();
  const page = await (await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 })).newPage();
  await page.goto(`http://localhost:${server.address().port}/#demo`);
  await page.waitForTimeout(2500);
  const ended = () => page.waitForFunction(() => { const s = window.CrossingApp.state(); return s && s.done; }, null, { timeout: 120000 });
  await page.selectOption("#speed", "12");
  await page.click('[data-replay="first"]');                  // the first visit saves the crossing
  await ended();
  await page.waitForTimeout(800);
  await page.selectOption("#speed", "6");
  await page.click('[data-replay="again"]');
  await page.waitForFunction(() => document.body.dataset.state === "paused", null, { timeout: 60000 });
  await page.waitForTimeout(2600);                            // a few seconds into the wait, with the map's tiles loaded
  await page.screenshot({ path: out });
  await browser.close();
  server.close();
  console.log("wrote", out);
})().catch(e => { console.error(e); process.exit(1); });
