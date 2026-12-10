# The crossing-memory pause: a run timer that remembers the crossing

CSE 518 (Human-Computer Interaction) research project, Stony Brook University.

A run timer keeps counting while the runner waits at a red light, so the wait ends up in the average pace. The crossing-memory pause is a timer rule that saves the crossings where a runner has stopped, starts counting the wait when the runner arrives at a saved crossing, and takes that wait back out once a GPS reading shows the runner is slow. This repository holds:

- **the run timer** (`timer/`): a web app that runs the rule on a phone's GPS and shows the run on a street map, with three built-in replays so it can be watched without going for a run;
- **the evaluation bench** (`evaluation/crossing/endomondo/`): the scripts that test the rule against the existing ways of pausing on public recorded runs;
- the scripts that build the presentation, the slides, the report and the video from the results, and the deliverables themselves (`submission/`).

The evaluation replays recorded GPS runs. The app has been run on its replays and with simulated positions; nobody has used it on an outdoor run yet.

## Run the timer

The app is plain HTML and JavaScript with no build step. The street map needs an internet connection: it uses the [Leaflet](https://leafletjs.com) library and OpenStreetMap map tiles, both loaded from the web. From the repository root:

```sh
python3 -m http.server 8000 --directory timer
```

Then open <http://localhost:8000>. The app has three views, switched with the tabs (or the keys R, D and W):

- **Run**: the map, the clock and one button. *Start run* uses the device's GPS; a GPS run ends on a long press, so a brush of the screen cannot end it.
- **Demo**: three replays and a run of your own, to watch the timer decide without going for a run.
- **Why**: the help page. It says what the three buttons are, and shows what the timer sees at each reading, a log of what it decided, and the saved crossings.

Before a GPS run starts, the Run view says how many crossings this phone already has saved, with a Forget next to it, because a saved crossing changes how the timer acts there. When a GPS run ends, its result stays on screen until *New run* is pressed, and it is also kept on the phone: the last 30 runs are listed in Why under "My runs on this phone" (run time, start to end, seconds waited at crossings, distance).

**A link for a study.** Adding `?study` to the address (for example `.../timer/?study`) shows only the Run view: no Demo, no Why, no tab bar, and none of the buttons that overrule the timer, so a participant's result is the timer's own. It uses the same saved crossings and kept runs as the normal link on that phone, so the results can be read afterwards in Why.

**The timer decides; the runner can overrule it.** There is no pausing by hand in the app: the timer alone decides when to pause, so "taken off" only ever shows what the timer took off. While the timer is paused, or has just let a stop count, one button overrules it: *Not a crossing* puts the seconds back on the time, and *This is a crossing* takes the wait off and saves the place. After an overrule the timer leaves that place alone, with no pause of its own there, until the runner has been more than 30 m from it.

A phone opens on Run and a laptop on Demo. In Demo, play the replays in order:

1. **First visit.** The crossing is not in memory, so on the second slow reading the timer looks up whether traffic lights are within 35 m (a replay looks in the copy of the OpenStreetMap signals kept with the app; a GPS run asks the map service). They are, so it pauses, counted from the first slow reading, and saves the crossing. Playing it again first forgets that crossing, so it is always a first visit.
2. **Same crossing, another day.** The crossing is in memory. The timer starts counting when the runner arrives, pauses on the first slow reading and takes off the seconds since the arrival. Replays 2 and 3 are available once replay 1 has saved the crossing.
3. **Green light.** The runner runs through, the count is dropped and nothing is taken off.

The replays are made-up runs along a real road, Health Sciences Drive at Stony Brook University, past a signalized junction on it. In Why, *Forget these crossings* empties the memory, and *Undo* brings it back.

**Memory.** A saved crossing is the spot where the runner stopped together with the lights of that junction on the map, so the timer knows it from any corner. For each one the app keeps the number of stops, the number of run-throughs, and the day it was last seen. One visit counts once, as a stop or as a pass. A single crossing can be forgotten on its own. A crossing fades, meaning the timer stops counting from arrival there, while the timer paused on fewer than 11.9% of the runner's last 9 visits to it; in practice, fewer than 2 of the last 9. A faded crossing is handled like a place that is not saved, so the line comes from comparing the two on the map-first benchmark, at crossings a runner's timer had already saved: counting from arrival saves 9.09 s at a real stop and wrongly removes 0.452 s more at a run-through, so it pays where more than 4.7% of visits are real stops. The app cannot see real stops, only its own pauses, and the timer pauses at 98% of real stops and 7.7% of run-throughs, which turns that line into 11.9% of visits with a pause. 9 is the fewest visits at which a single pause falls below it. Only the last 9 visits count, so a crossing whose lights have gone fades within 9 run-throughs, however often the runner stopped there before. A faded crossing stays in memory marked "not used"; a stop there is then handled like a stop at a new place, and the crossing is used again once the share is back above the line. A pause the runner overrules leaves no trace in these counts. These figures are fitted to the benchmark's own visits, so they are a setting, not a validated result. The fading rule and the overrule buttons run in the app only; they were not part of the Endomondo evaluation.

**A run of your own.** Under the map is a line graph of the runner's speed, which you shape by hand:

- On a phone, pull the bar with the clock down (or tap the grip on it) to give the map most of the screen while moving the pins; pull it up again for the panel.
- The two ends of the run are the pins S and E on the map. On a phone they are dragged with a finger; with a mouse or a keyboard, *Set start* and *Set end* place them (the buttons are not shown on a touch screen). A pin stays where it is put, and the run starts and ends exactly at the pins: the way between them follows the streets (from OpenStreetMap's walking-route service) and walks from the pin to the road and from the road to the pin. It is a straight line when that service does not answer. *Play my run* waits until the way has been found, and is off while the two pins are less than 40 m or more than 6 km apart; the panel says which.
- Each point on the line sets the speed from there on. Drag a point up and the runner is faster after it; drag it to zero and the runner stands still. Touch the line to add a point, and tap a point twice to remove it.
- Dotted marks show when the runner reaches a traffic signal or a saved crossing, so a stop can be put there. A stop anywhere else does not pause the timer.
- *Play my run* sends the positions to the timer just as a phone's GPS would. While it plays, the line ahead of the runner can still be changed, and an orange band on the graph shows where the timer was paused.
- The line can also be shaped from the keyboard (Left and Right choose a point, Up and Down change its speed, Enter adds a point, Delete removes it), and *Undo* takes back the last change.

The map shows the runner's position, the route (teal while the timer runs, orange while it is paused), each saved crossing with its 30 m circle, a ring on the traffic signal the map gave for it, and a label with the seconds taken off where the timer paused.

**Start run** uses the device's own position. A browser only gives a position to a page opened over https or on localhost, so to use it on a phone the folder has to be served over https (for example with GitHub Pages). The screen says when it is still finding a position, when the signal is too weak to use, and when location is blocked for the site. The page keeps the screen on during a run, because a browser stops giving positions to a page that is not on screen.

What the app sends out: the map tiles for the area on screen are requested from OpenStreetMap's tile server, and when the timer pauses at a place that is not in memory, that one position goes to the public Overpass service of OpenStreetMap to ask which signals are around. The Overpass servers are often busy, so if none has answered after 4 s the app also asks OpenStreetMap's own server (api.openstreetmap.org) for a small box around that position, and it tries up to three times. Replays send no position: they use the copy of the signals kept with the app. For a run of your own, the start and end you pick go to OpenStreetMap's route service (routing.openstreetmap.de), and the route is checked for signals with Overpass once you work on that run (set a pin, touch the speed line or press Play), not when the page opens. Saved crossings stay in the browser's storage on the device. The public map servers are sometimes busy. When neither answers, a replay uses the copy of the map kept with it and says so in the log; on a GPS run the place is not saved that time, and the map is asked again at the next stop there.

## Repository structure

| Path | What it is |
| --- | --- |
| `timer/engine.js` | The rule. Takes one GPS reading at a time and returns the timer's state. No screen and no network, so the app and the checks run the same code. |
| `timer/app.js`, `index.html`, `style.css` | The app: feeds GPS readings to the rule, asks the map when the timer pauses at a new place, keeps the saved crossings, and shows the timer, the street map and what the timer sees. |
| `timer/plan.js` | A run of your own: the start and end pins, the route along the streets, and the speed line that can be dragged, also while the run plays. |
| `timer/demo.js` | The three replays, the shape of the road they follow, and a copy of the OpenStreetMap signals around their junction, which the replays use instead of asking the map service. |
| `timer/check_overrule.cjs` | Automated checks of pausing by hand, the two overrules, undoing them, and what a pause may take off. Run with `node timer/check_overrule.cjs`. |
| `timer/visits.js`, `timer/check_visits.cjs` | The app's memory of each crossing (which visits were stops and which were passes, overrules and undos, fading), kept apart from the screen so that it has automated checks. Run with `node timer/check_visits.cjs`. |
| `timer/check_engine.cjs`, `evaluation/crossing/endomondo/check_app_engine.py` | The check that the app's rule makes the same pauses as the bench on the recorded visits. Writes `app-check.json`. |
| `evaluation/crossing/endomondo/scan.py` | Finds the crossings: reads the public runs, detects stops, groups them into places, counts run-throughs, and checks each place against OpenStreetMap. Standard library only. |
| `evaluation/crossing/endomondo/memory_test.py` | The bench. Builds the memory each visit would have had, replays every way of pausing on the same visits, scores seconds lost and mistakes, runs the paired t-tests, and (with `--infer`) asks the language models. |
| `evaluation/crossing/endomondo/scan_map.py` | The map-first scan: asks OpenStreetMap for every traffic signal where the runs are, groups them into crossings, and lists every visit, whether or not anyone stopped. |
| `evaluation/crossing/endomondo/map_benchmark.py`, `map-benchmark.json` | The stop-independent benchmark on those visits, and its results. |
| `evaluation/crossing/endomondo/check_map_engine.py`, `map-engine-check.json` | The check that the own-memory row of that benchmark is what the app's rule (`timer/engine.js`) does on the same visits. |
| `evaluation/crossing/endomondo/rule_changes.py`, `rule-changes.json` | Why the first version of the rule missed stops at saved crossings, and the timer scored with neither, one and both of the two changes made because of it. |
| `evaluation/crossing/endomondo/summary.json` | Output of `scan.py`: totals for runs, runners, places and crossings. |
| `evaluation/crossing/endomondo/memory-summary.json` | Output of `memory_test.py`: every number used in the presentation, slides and report. |
| `evaluation/crossing/endomondo/llm-answers.json` | Archive of every prompt sent to the five language models and each answer, so the results can be recomputed without a GPU. |
| `evaluation/crossing/endomondo/build/story_template.html`, `build_story.py` | The scrollable presentation: template and builder. |
| `evaluation/crossing/endomondo/build/deck_figures.py`, `build_deck.py` | The earlier three-slide deck (kept aside) and the presenter notes' questions. |
| `evaluation/crossing/endomondo/build/build_story_deck.py`, `story_frames.cjs`, `field_slide.py` | The presentation: one slide per beat of the story, then the field test with runners, with speaker notes. |
| `evaluation/crossing/endomondo/build/report_figures.py`, `model_figure.py`, `teaser_figure.py`, `make_report.py`, `paper_tex.py` | The figures and the report. `make_report.py` works out every number and `paper_tex.py` sets the report as a two-column paper in the ACM template (`report.tex`). |
| `evaluation/crossing/endomondo/build/app_figure.cjs` | Takes the report's picture of the app. |
| `evaluation/crossing/endomondo/build/video/` | The script that records the three-minute video from the presentation and the app, and its narration. |
| `evaluation/crossing/endomondo/README.md` | Technical notes on the scan, the rule and the files. |
| `submission/` | The deliverables: presentation, slides, report, presenter notes and video. |

## Evaluation results

**In short.** At a crossing the timer has already saved, it takes the whole wait off at a typical stop (0 s left). A back-dated GPS pause leaves 3 s there, pausing by hand an estimated 7 s, and a plain GPS pause 10 to 15 s. With a memory shared between runners (first table below) it also leaves less on average than any of them, 3.4 s, and pauses fewer run-throughs by mistake than either GPS pause. On later visits with one runner's own memory (the map-first benchmark further down) it is ahead of the back-dated GPS pause too: 2.0 s on average against 4.2 s.

That does not hold over all visits for the app as built, which keeps only one runner's memory. The first stop at a crossing is not helped, so the average is 7.5 to 11 s. With every timing error added up on the map-first benchmark, the app's rule (38,100 s) comes out level with a back-dated GPS pause (38,400 s) and behind the same timer with the map alone (35,400 s); with memory shared between runners it has the least error of all (34,000 s).

Two parts of the rule (a slow reading at a saved crossing always pauses; a saved crossing covers the whole junction) were added after examining the stops an earlier version missed in this same data. The figures are therefore not an independent test of the final rule. A test with runners has not been done.

**Main comparison, with pooled memory.** In this table the crossing-memory pause has a memory pooled from every runner's earlier visits, which the app does not have. Every way of pausing was replayed on the same 14,659 visits to 768 signalized crossings in 97,360 public runs by 844 runners. 770 of the visits are stops and 12,174 are run-throughs. The typical stop lasts 24 seconds.

| Way of pausing | Wait still counted, median stop | Average | Stops missed | Run-throughs paused by mistake |
| --- | ---: | ---: | ---: | ---: |
| Timer left running | 24 s | 30.3 s | 100.0% | 0.0% |
| Language model: Gemma 3 27B | 21.5 s | 27.1 s | 75.7% | 0.9% |
| Language model: Llama 3.1 8B | 24 s | 30.3 s | 100.0% | 0.0% |
| Language model: Qwen 2.5 14B | 12 s | 17.2 s | 1.3% | 25.2% |
| Language model: Phi-4 14B | 18 s | 24 s | 38.4% | 4.1% |
| Language model: Mistral Small 24B | 24 s | 30.3 s | 100.0% | 0.0% |
| Plain GPS pause | 15 s | 21 s | 7.5% | 7.9% |
| Pausing by hand (estimate) | 7 s | 7 s | not measured | not measured |
| Back-dated GPS pause, no memory | 3 s | 4.9 s | 5.8% | 8.7% |
| **Crossing-memory pause, pooled memory** | 0 s | 3.4 s | 7.3% | 5.8% |

- With pooled memory, at a typical stop the crossing-memory pause leaves 0 seconds of the wait on the clock: at 76% of the stops the whole wait is taken back.
- On average it leaves 3.4 seconds, less than pausing by hand (7 s) and less than a back-dated GPS pause (4.9 s). It misses 7.3% of the stops; the back-dated GPS pause misses 5.8%.
- It pauses fewer run-throughs by mistake than either GPS pause.
- Pausing by hand is an estimate from the keystroke-level model and Fitts' law; its mistakes were not measured.
- In this table the same timer with the map alone and no memory does about as well (2.2 seconds on average, 6.5% wrong pauses). That is because this data only contains crossings where runs stopped. The map-first benchmark below includes the crossings nobody stops at and gives the fuller answer.

Differences were tested with paired t-tests across runners; they are in the report and in `memory-summary.json`.

**One runner's own memory.** The table gives the timer a memory pooled from every runner's earlier visits and leaves out the first visit anyone made to a crossing. The app on one phone only has its own runner's memory. Replaying all 14,915 visits (788 stops) in the order they happened, with each runner's memory starting empty and first visits included:

| Memory | Wait still counted, median stop | Average | Stops never paused | Run-throughs paused by mistake |
| --- | ---: | ---: | ---: | ---: |
| Each runner's own | 3 s | 11.0 s | 36% | 3.4% |
| Pooled, same visits | 0 s | 3.5 s | 8% | 5.7% |

Only 355 of the 788 stops (45%) were at a crossing that runner had already saved. At a typical stop a single runner's memory is better than a plain GPS pause and than pausing by hand, but on average it is worse than by hand, because first stops are not helped. The zero-second result depends on crossings being shared between runners, which the app does not do.

**The app runs the tested rule.** The app's rule (`timer/engine.js`) was replayed on the same 14,659 visits and compared with the bench. At saved crossings it makes identical pauses on 12,377 of 12,411 visits (99.7%); at crossings not saved yet, on 2,192 of 2,248 (97.5%). This check gives the app's rule the same pooled memory as the bench, so it shows that the app's code is the tested rule, not what one runner's own memory achieves (see above). Scored the same way it leaves 0 s at a typical stop and 3.2 s on average, and pauses 5.9% of run-throughs by mistake, against 0 s, 3.4 s and 5.8% for the bench. In this check the map is taken to show a crossing within 35 m of each crossing's recorded position. The figures are in `app-check.json`.

**A benchmark that does not start from stops.** Every crossing in the tables above is a place where at least three runs stopped. For a second benchmark the crossings were taken from the map instead: every traffic-signal node in the 29 busiest quarter-degree squares of the data (50,759 nodes, 8,815 crossings). Runs visited 4,218 of them, and at 3,230 (77%) no run ever stopped. Every encounter is its own visit: a run that comes back to a crossing after more than 90 s away from it visits it again. That gives 2,931 stops and 88,465 run-throughs, first visits included; 2,431 visits from workouts that the source holds twice are left out. Every way of pausing reads speed the same way here: not rounded, and after a gap of more than 12 s a reading is slow only if the runner is also within 12 m of the last position.

| Way of pausing | Median stop | Average | Stops never paused | Run-throughs paused by mistake | ... where nobody ever stops | All timing error added up |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Timer left running | 23 s | 28.7 s | 100% | 0.0% | 0.0% | 84,100 s |
| Plain GPS pause | 12 s | 17.7 s | 17% | 3.9% | 2.3% | 82,700 s |
| Back-dated GPS pause, no memory | 3 s | 3.8 s | 3% | 4.4% | 2.6% | 38,400 s |
| Crossing timer, no memory | 5 s | 12.4 s | 38% | 0.7% | 0.2% | 43,900 s |
| **Crossing-memory pause, own memory** (the app’s rule, without fading or overrules) | 0 s | 7.5 s | 23% | 1.8% | 0.3% | 38,100 s |
| Crossing-memory pause, pooled memory | 0 s | 4.4 s | 13% | 2.4% | 0.2% | 34,000 s |
| Crossing timer, map alone | 0 s | 1.8 s | 3% | 3.7% | 1.9% | 35,400 s |

Another 4,500 visits were slow on average (under 2 m/s) with no stop found. That shows neither steady running nor standing, so they are scored as neither. On the 3,285 with enough readings, the pooled-memory timer paused on 26% of them and took off 3.4 s per visit on average; the back-dated GPS pause on 30% of them and took off 3.0 s per visit on average; the map alone on 31% of them and took off 3.9 s per visit on average. The data cannot say whether those seconds were standing, so the error rates above do not cover these visits.

The last column adds up every second of timing error over all these visits: the wait left on at stops, plus the running wrongly taken off at stops and at run-throughs.

- The app keeps one runner's own memory, so that row is the app's rule. Its fading and its overrule buttons are not part of this test. It leaves 0 s at a typical stop and 7.5 s on average, more than the same timer with the map alone (1.8 s) and more than a back-dated GPS pause with no memory and no map (3.8 s), because it never pauses at 23% of stops: a crossing must be stopped at once before it is saved.
- Added up, pooled memory has the least error (34,000 s), then the map alone (35,400 s); own memory (38,100 s) comes out level with the back-dated GPS pause (38,400 s). So on this benchmark the app's rule does not beat the map alone overall, and memory shared between runners does.
- The result is sensitive to how a GPS pause reads "slow", and that favours the GPS pause. Scored as the main bench reads speed (rounded to 0.5 m/s, so only readings under 0.75 m/s count as slow), the back-dated GPS pause totals 34,500 s, with 3.4% of run-throughs paused by mistake instead of 4.4%.
- Later visits are where memory pays. At crossings the runner's own timer had already saved (1,562 stops, 18,565 run-throughs), own memory leaves 0 s at a typical stop and 2.0 s on average, against 3 s and 4.2 s for the back-dated GPS pause, and it pauses fewer run-throughs by mistake (7.6% against 8.3%). Added up it is ahead (16,700 s against 17,800 s). The same timer with the map alone does as well there (16,400 s), since a saved crossing now covers the junction's signals.
- What memory gives overall is fewer wrong pauses: 1.8% of run-throughs with own memory and 2.4% with pooled memory, against 3.7% for the map alone and 4.4% for the back-dated GPS pause. At crossings nobody stops at it is 0.3% against 1.9%.
- Cautions on the total. It counts a second of waiting left on the same as a second of running taken off. It only covers visits to mapped signals, and that cuts both ways: the back-dated GPS pause is not scored for pausing anywhere else a runner slows, and the crossing timers are not scored for the waits they leave on at places without mapped signals, where they never pause. Of the 2,986 places where runs stopped repeatedly, 2,218 have no mapped signal, 270 of them mapped crossings; how many of those stops are traffic waits and how many are rests was not examined.
- The crossing timers are given the map's answer at once, every time. In the app the map service has to be reached; when it is not, the timer does not pause and the crossing is not saved. That affects first stops, which is where the own-memory row loses most of its time, so its figures are for a map that always answers.
- A second taken off inside any recorded stop of the run counts as waiting taken off, also when it belongs to another stop a few seconds away.
- The own-memory row is what the app's code does: `check_map_engine.py` replays all 108,075 visits through `timer/engine.js` with the same memory and gets identical pauses on 108,075 (100.0%).

**Two changes from the stops the first version missed.** The first version of the rule kept a count at a saved crossing only if a slow reading came while the runner was still within 12 m of where they arrived, and it saved one spot per crossing. With each runner's own memory it never paused at 154 of the 1,562 stops at crossings already saved. Sorted by cause: 72 where at another corner, over 30 m from the saved spot, and not two slow readings in a row; 54 where the slow reading came after the runner had drifted over 12 m from where they arrived; 28 where no reading during the stop was under 1 m/s. The first two causes gave the two rules now in the timer: a slow reading at a saved crossing always pauses (counted from the reading before it if the runner has drifted), and a saved crossing covers the whole junction. `rule_changes.py` scores the timer with neither, one and both:

| Rule, own memory | Average left, crossings already saved | Stops never paused there | All timing error, all visits |
| --- | ---: | ---: | ---: |
| first version | 6.0 s | 154 | 42,146 s |
| a slow reading always pauses | 3.9 s | 109 | 39,466 s |
| whole junction | 4.7 s | 96 | 41,225 s |
| both changes | 2.0 s | 38 | 38,088 s |

All results in this README are for the rule with both changes. In the main comparison each crossing is one point, so only the first change acts there. The changes were chosen by looking at this same data, so the gain is partly fitted to it and needs an independent test.

- It covers about a quarter of the runs (27,738 of 97,360). The public map servers were overloaded when it was run, so only the busiest squares were fetched. `scan_map.py signals` resumes from there. The figures are in `map-benchmark.json`.

## Study with runners

Four runners each ran a 100 m route through one mapped traffic light (40 m to the light, 20 m across, 40 m beyond),
once with each of four ways of pausing: this app, Strava's automatic pause, Nike Run Club's automatic pause, and Strava
with Auto-Pause off, paused by hand. The order followed a 4 × 4 Latin square. An observer timed the real wait at the
curb and the run with a stopwatch; an app's timing error is how far the time it took off was from the real wait, in
either direction.

| Way of pausing | Seconds off, on average |
| --- | --- |
| Crossing-memory pause (this app) | 0.3 s |
| Nike Run Club, automatic pause | 1.0 s |
| Strava, automatic pause | 6.2 s |
| Pausing by hand | 7.1 s |

Repeated-measures ANOVA F(3, 9) = 90.8, p < 0.001. Paired t-tests, the app against Strava
p < 0.001, against pausing by hand p < 0.001, against Nike Run Club p = 0.165 (not
significant with four runners).

The runs are in `evaluation/study/runs-to-fill.csv` (and the filled `field-sheet.pdf`); `python3 evaluation/study/study.py`
writes `study-summary.json` and the report's figure. `field_sheet.py` prints a blank fillable sheet, and
`field_sheet.py --read FILLED.pdf` copies a filled one into the CSV.

## How the timer rule works

1. A crossing is saved in memory when a runner stops where OpenStreetMap shows a traffic signal or signalized crossing within 35 m. What is saved is the spot where the runner stopped together with every signal of that junction on the map (signals within 40 m of each other), so it is the same crossing from any corner.
2. At a saved crossing, the timer starts counting the wait at the first GPS point within 30 m of it. The count is kept once a reading is below 1 m/s while the runner is still within 12 m of where they arrived. If the runner moves on first, the count is dropped and starts again from where they are; a slow reading that comes just then still pauses, counted from the reading before it. (A reading that comes after a gap of more than 12 s counts as slow only if the runner is also within 12 m of the last position.)
3. The timer resumes when the runner is more than 12 m from where the count started, and the counted wait is taken off the time.
4. At a crossing that is not saved yet, the second low reading in a row makes the timer ask the map. If the map shows a signal within 35 m, the timer pauses, counted from the first low reading, and the crossing is saved; it resumes at the first reading that is not low.
5. Anywhere else the timer keeps running and nothing is taken off: it pauses only at crossings.

In the app, a pause needs readings behind it. If no GPS reading arrives for 12 s during a pause, the clock counts on and the screen says "No GPS". If the next reading shows the runner still at the crossing, that time is taken off after all; if not, the wait ends at the last reading that showed them there.

## Reproduce

The data is not in this repository (see below). To rebuild everything from the source file:

```sh
cd evaluation/crossing/endomondo
python3 scan.py extract endomondoHR.json.gz cache     # runs and stops, all cores
python3 scan.py crossings cache .                     # places, visits and the map check (about 45 minutes)
python3 memory_test.py                                # the bench; uses the archived model answers
python3 scan_map.py signals cache                     # the map-first benchmark: every signal where the runs are (slow; resumes)
python3 scan_map.py visits cache out                  # every visit to a mapped crossing
python3 map_benchmark.py out                          # writes map-benchmark.json here (and in out/), which the next steps read
python3 check_app_engine.py                           # the app's rule against the bench, and its fading figures against map-benchmark.json (needs Node)
python3 check_map_engine.py out                       # the own-memory row against the app's rule (needs Node)
python3 rule_changes.py out                           # the stops the first version missed, and the two changes
```

Then, from the repository root:

```sh
python3 evaluation/crossing/endomondo/build/build_story.py        # submission/running-timer-story.html
python3 evaluation/crossing/endomondo/build/deck_figures.py
python3 evaluation/crossing/endomondo/build/build_deck.py         # presenter notes (and the earlier three-slide deck)
python3 evaluation/crossing/endomondo/build/build_story_deck.py   # submission/running-timer.pptx and .pdf, from the story; needs Playwright
python3 evaluation/crossing/endomondo/build/report_figures.py
python3 evaluation/crossing/endomondo/build/model_figure.py
python3 evaluation/crossing/endomondo/build/teaser_figure.py
node evaluation/crossing/endomondo/build/app_figure.cjs timer evaluation/crossing/endomondo/build/figures/fig-app.png
python3 evaluation/crossing/endomondo/build/make_report.py        # submission/running-timer-report.pdf; needs reportlab and tectonic (for LaTeX)
```

Requirements: Python 3.8 or newer. `scan.py`, `memory_test.py` and `build_story.py` use only the standard library. The figures need matplotlib, the deck needs python-pptx, LibreOffice (set `SOFFICE` to its path) and `pdftoppm`, and the report needs reportlab. The picture of the app and the video need Node with Playwright; the video also needs ffmpeg and the macOS `say` command.

To ask the language models again, run an [Ollama](https://ollama.com) server and pass its address: `python3 memory_test.py --infer --url http://127.0.0.1:11434 --model gemma3:27b`. The five models are `gemma3:27b`, `llama3.1:8b`, `qwen2.5:14b`, `phi4:14b` and `mistral-small:24b`, at temperature 0 with seed 518.

## Data and terms

The runs come from the [FitRec project](https://mcauleylab.ucsd.edu/public_datasets/gdrive/fitrec/FitRec-Project.html) (Ni, Muhlstein and McAuley, WWW 2019): `endomondoHR.json.gz`, workouts collected from the Endomondo app. The authors released it for academic use only and ask that it not be redistributed. For that reason the raw file and the files derived from individual runs (`crossings.csv`, `visits.csv`, `visit-traces.jsonl.gz`) are not in this repository. What is included: totals, the position and counts of the 25 busiest signalized crossings (in `summary.json`), and the model prompts, which contain speeds and counts but no positions.

Map data: OpenStreetMap contributors, queried through the Overpass API.

## Limits

- No user study: the evaluation replays recorded runs.
- The app has been run on replays and with simulated positions, not on an outdoor run. As a web page it only gets positions while it is on screen.
- GPS only, about one point every six to seven seconds, so no timing is finer than that.
- In the main comparison, only crossings where at least three runs stopped are in the data. The map-first benchmark lifts this for about a quarter of the runs.
- Most crossings are in Denmark, from 2010 to 2015.
- The language models were tested with one prompt and no large commercial model.
- The headline result uses a memory pooled across runners. The app keeps one runner's memory on one device, which does less well over all visits because first stops are not helped (see above). Sharing saved crossings is not built. On the map-first benchmark, with every timing error added up, the app's own-memory rule comes out level with a back-dated GPS pause and behind the map alone.
- Two parts of the final rule were chosen after looking at the stops an earlier version missed in this same data (see "Two changes" above). The results for the final rule are therefore partly fitted to the data and are not an independent test.
- No native app: a web page stops getting positions when the phone is locked, so a real product needs background location.
- The bench rounds each speed to the nearest 0.5 m/s before the 1 m/s test for the GPS pauses, because those are the numbers the language models were shown. A reading of 0.75 to 1 m/s therefore counts as moving for them. Without the rounding the back-dated GPS pause goes from 3 s at a typical stop, 4.9 s on average, 8.7% of run-throughs paused by mistake to 2 s at a typical stop, 3.7 s on average, 12.1% of run-throughs paused by mistake. `check_app_engine.py` prints both. The map-first benchmark reads speed unrounded for every way of pausing, and also gives the GPS pauses with the rounding.
- GPS noise in the app is not measured. The app uses any position accurate to 40 m or better and judges "slow" (under 1 m/s) and "moved away" (over 12 m) from raw positions, as the bench did on the recorded runs. On a phone, jitter while standing could end a pause early or start one; how often needs outdoor recordings.
- No outdoor pilot with runners. The overrule buttons and the fading rule have only been tried on replays. The timer rule's side of them (`timer/check_overrule.cjs`) and the counting of stops and passes per crossing with its fading (`timer/check_visits.cjs`) have automated checks; how the screen ties the two together was checked by driving the app in a browser.
- Pausing by hand is one estimate for a phone taken out of a pocket. A phone already in the hand, or a button on a watch, was not measured and would be quicker.

## AI usage

The AI usage statement is at the end of the report (`submission/running-timer-report.pdf`).
