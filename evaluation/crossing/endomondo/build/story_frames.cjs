// Photograph every beat of the story (submission/running-timer-story.html) as a slide picture, with its speaker note.
//
//   node story_frames.cjs STORY.html OUT_DIR [extra.html ...]
//
// Writes OUT_DIR/beat-01.jpg … and OUT_DIR/notes.json. The page is scrolled to each beat in turn and photographed
// once its animation has settled; the story's own controls (hint, progress bar, play buttons) are hidden.
// Any extra.html is photographed the same way, as extra-1.jpg, ….
// STORY_BEATS="1,2@14,4@7" photographs only those beats; "@t" holds that beat's animation still at t seconds into its
// scene, so the picture shows the scene complete rather than wherever the loop happened to be.
const { chromium } = require("playwright");
const fs = require("fs"), path = require("path");
const [story, out, ...extra] = process.argv.slice(2);
const HIDE = ".hint,.progress,.meta,#ctl,.notes{display:none!important}";

(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await chromium.launch();
  const page = await (await browser.newContext({ viewport: { width: 1600, height: 900 }, deviceScaleFactor: 2 })).newPage();
  const url = "file://" + path.resolve(story);
  await page.goto(url); await page.waitForTimeout(800);
  const notes = await page.evaluate(() => [...document.querySelectorAll("[data-stop]")].map(s => s.dataset.note || ""));
  await page.addStyleTag({ content: HIDE });
  const want = (process.env.STORY_BEATS || notes.map((_, k) => k + 1).join(",")).split(",").map(x => x.split("@").map(Number));
  for (const [i, at] of want) {                               // scroll to each beat in turn, as the presenter does
    await page.evaluate(k => { const b = document.querySelectorAll("[data-stop]")[k];
      window.scrollTo(0, b.getBoundingClientRect().top + window.scrollY); window.dispatchEvent(new Event("scroll")); }, i - 1);
    await page.waitForTimeout(2600);                         // the scene's own transition
    if (!Number.isNaN(at) && at !== undefined) {               // hold the animation at a chosen moment of its scene
      await page.evaluate(t => { S.tau = t; setPlaying(false); }, at);
      await page.waitForTimeout(900);
    } else await page.waitForTimeout(1900);
    await page.screenshot({ path: path.join(out, `beat-${String(i).padStart(2, "0")}.jpg`), type: "jpeg", quality: 88 });
    process.stdout.write(i + " ");
  }
  for (let k = 0; k < extra.length; k++) {
    await page.goto("file://" + path.resolve(extra[k])); await page.waitForTimeout(1500);
    await page.screenshot({ path: path.join(out, `extra-${k + 1}.jpg`), type: "jpeg", quality: 90 });
  }
  fs.writeFileSync(path.join(out, "notes.json"), JSON.stringify(notes, null, 1));
  await browser.close();
  console.log("\nwrote", notes.length, "beats and", extra.length, "extra slides");
})();
