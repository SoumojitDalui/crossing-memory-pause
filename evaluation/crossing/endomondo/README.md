# Crossings where runners sometimes stop: Endomondo scan

This folder holds crossing-level results from scanning the public Endomondo workout collection for places where runners stopped on some runs and ran straight through on others.

## Source and terms

The data are `endomondoHR.json.gz` (2.0 GB, 253,020 workouts from 1,104 users) from the [FitRec project](https://mcauleylab.ucsd.edu/public_datasets/gdrive/fitrec/FitRec-Project.html) of Ni, Muhlstein and McAuley (WWW 2019). The authors released it for academic use only and ask that it not be redistributed. The raw file is not kept here. The files below are derived from it, so keep them local as well, especially visit-traces.jsonl.gz.

Each workout has 500 GPS points with timestamps, about one point every 7 s for a typical run. There is no accelerometer signal.

## What the scan does

scan.py uses only the Python standard library.

1. **Runs.** It keeps workouts tagged `run` with a GPS point at least every 12 s on median, at least 1 km of path and an average speed between 1.5 and 6.5 m/s. That leaves 97,360 runs from 844 runners.
2. **Stops.** A stop is three or more consecutive points within 12 m lasting 12 to 300 s, or two points within 12 m that are at least 20 s apart (a paused recording). The runner must have been running at 2 m/s or faster in the 45 s before and after, and the first and last 90 s of a workout are ignored. This finds 61,935 stops.
3. **Places.** Stops within 30 m of each other form one place. A place is kept when at least three different runs stopped there: 3,211 places.
4. **Visits.** Any other run whose track comes within 15 m of a place has visited it. The visit is a pass when the runner was moving at 2 m/s or faster around the closest point, and slow otherwise.
5. **Map check.** 2,986 places with at least three passes, or with two or more runners who stopped, were checked against OpenStreetMap. A place is a signalized crossing when a traffic-signal node or a crossing tagged with signals lies within 35 m, and an unsignalized crossing when only a plain crossing node does.

## Results

- 1,038 places are mapped crossings: 768 signalized and 270 unsignalized.
- At the signalized crossings there are 5,285 stops, 34,751 passes and 4,857 slow passes. The median stop lasts 26 s.
- 759 signalized crossings have at least three stops and at least three passes.
- Different runners at the same signalized crossing: 200 crossings were visited by five or more runners, 80 by ten or more and 24 by twenty or more. Two or more runners stopped at 298 of them, three or more at 109, five or more at 18 and ten at one.
- At crossings visited by five or more runners, the share of visits that are stops has a median of 11% and ranges from 2% to 62%.
- The busiest crossing is X00001 on Rosenørns Allé in Copenhagen: 228 visits between 2012 and 2015 by 36 runners. Ten of them stopped at least once, 24 only ever ran through, and the median stop was 32 s.

## The bench: memory_test.py

memory_test.py replays every way of pausing on the same visits. Motion is the runner's GPS speed between consecutive points; a reading is low when it is below 1 m/s.

The source holds some workouts twice, so repeats are dropped. Each runner is tested only at crossings that would be on the list from other runners' stops alone (at least three), so a runner's own behaviour never decides which crossings are tested. A visit is tested once its crossing has at least 1 earlier visit. That leaves 14,659 visits: 770 stops and 12,174 run-throughs, the rest slow passes.

**Memory.** For each visit, memory is what happened at that crossing on earlier days only. A crossing is remembered as a stop once at least 1 earlier visit to it was a stop. There is no minimum number of visits and no share threshold.

**The crossing-memory pause** (`arrival_spans`). At a remembered crossing the wait count starts at the first GPS point within 30 m. It is kept once a reading is low while the runner is still within 12 m of that point, and dropped otherwise. The pause ends at the last point within 12 m. At other crossings the timer uses `paused_spans` with two low readings, back-dated.

**The ways it is compared with.** Timer left running; a plain GPS pause (pause on a low reading, no back-dating); a GPS pause back-dated after one low reading, with no memory; five language models answering RUN or PAUSE from the last three speeds; and pausing by hand, estimated with the keystroke-level model and Fitts' law.

**Results.**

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

The row "Counted from arrival, every mapped crossing" in memory-summary.json is the same timer with the map alone: 2.2 s on average, 6.5% of run-throughs paused by mistake.

## The map-first benchmark: scan_map.py and map_benchmark.py

The scan above lists a place only if at least three runs stopped there. `scan_map.py` starts from the map instead. `signals` asks OpenStreetMap for every traffic-signal node in the quarter-degree squares where runs are, busiest first, and saves its progress so it can be stopped and resumed. `visits` groups nodes within 40 m into crossings and lists every visit: a run visits a crossing when its track comes within 20 m of one of its signals, and the visit is a stop when the run stopped within 35 m of one. `map_benchmark.py` then replays every way of pausing on those visits; the crossing timers are the app's rule written again in Python, differing only in what is saved (pooled memory, the runner's own memory, the map alone, or nothing).

It was run on the 29 busiest squares (28% of the runs), because the public map servers were overloaded: 8,815 crossings on the map, 4,218 visited, 3,230 of them never stopped at, 2,931 stops and 88,465 run-throughs scored. Every encounter is its own visit: a run that comes back to a crossing after more than 90 s away visits it again. Visits from workouts that the source holds twice (2,431) are counted once. Every way of pausing reads speed unrounded, and after a gap of more than 12 s a reading is slow only if the runner is also within 12 m of the last position. A saved crossing is the spot of the stop together with that junction's signals. With one runner's own memory, which is the app's rule without its fading and overrules, the timer leaves 0 s at a typical stop and 7.5 s on average, misses 23% of stops and wrongly pauses 1.8% of run-throughs. With pooled memory: 0 s, 4.4 s, 13%, 2.4%. The same timer with the map alone: 0 s, 1.8 s, 3%, 3.7%. A back-dated GPS pause: 3 s, 3.8 s, 3%, 4.4%. With every timing error added up (wait left on, plus running wrongly taken off): pooled memory 34,000 s, the map alone 35,400 s, own memory 38,100 s, the back-dated GPS pause 38,400 s. Scored with speeds rounded to 0.5 m/s, as the main bench reads them, the back-dated GPS pause totals 34,500 s (`gps_pauses_with_speeds_rounded`). At crossings the runner's own timer had already saved (1,562 stops), own memory leaves 0 s at a typical stop and 2.0 s on average, against 3 s and 4.2 s for the back-dated GPS pause (`at_crossings_the_runner_had_already_saved`). `check_map_engine.py` replays all 108,075 visits through `timer/engine.js` with the same own memory: identical pauses on 100.0% (`map-engine-check.json`). `rule_changes.py` sorts by cause the 154 stops at saved crossings that the first version of the rule never paused at, and scores the timer with neither, one and both of the two changes made because of them (`rule-changes.json`); the changes were chosen on this same data. Visits that were slow on average with no stop found (4,500, of which 3,285 have enough readings) are scored as neither a stop nor a run-through; how often each way of pausing paused on them is reported separately. All rows are in `map-benchmark.json`. `check_app_engine.py` also replays the bench's GPS rules with and without the bench's rounding of speeds to 0.5 m/s (`speed_rounding` in `app-check.json`). The per-visit files it reads are derived from individual runs and are not in the repository.

## The app's rule against the bench: check_app_engine.py

The app in `timer/` has its own copy of the rule, `timer/engine.js`, because it has to decide at each reading as it arrives, where the bench scores a whole visit afterwards. `check_app_engine.py` replays every tested visit through both and compares the pauses. The app pauses only where the map shows a crossing, and in this check the map is taken to show one within 35 m of the crossing's recorded position. At saved crossings the pauses are identical on 12,377 of 12,411 visits (99.7%); 32 of the 34 that differ are pauses the app makes a little away from the saved spot, which the bench does not replay. At crossings not saved yet they are identical on 2,192 of 2,248 (97.5%). The check gives the app's rule the same pooled memory as the bench. Scored the same way, the app's rule leaves 0 s at a typical stop and 3.2 s on average and pauses 5.9% of run-throughs by mistake, against 0 s, 3.4 s and 5.8% for the bench. It needs Node and the local data files.

## Files

| File | Contents | In the repository |
| --- | --- | --- |
| summary.json | Totals from the scan and the 25 signalized crossings with the most runners who stopped | yes |
| memory-summary.json | Every result of the bench | yes |
| llm-answers.json | Every prompt and each model's answer | yes |
| app-check.json | The app's rule against the bench, from check_app_engine.py | yes |
| map-benchmark.json | The stop-independent benchmark, from map_benchmark.py | yes |
| out/map-crossings.json, out/map-visits-NN.jsonl.gz | Crossings from the map and every visit to them | no, derived from the data |
| crossings.csv | One row per place: position, map result and counts | no, derived from the data |
| visits.csv | One row per visit: runner number, date, kind and stop length | no, derived from the data |
| visit-traces.jsonl.gz | The track within 120 s of each visit, relative to the crossing | no, derived from the data |

Runner numbers replace the Endomondo user ids. No workout id, URL or whole track is stored.

## Limits

- A place enters the list only if at least three runs stopped there. Crossings where nobody stopped are missing.
- A stop is inferred from GPS points about seven seconds apart. It says the runner stood still, not why, and it cannot time the stop to the second.
- The timer decides that the runner is still there with the same 12 m test that defines a stop in the data, so its figures are somewhat flattering.
- Most shared crossings are in Denmark, where the app was based, and the runs date from 2010 to 2015.

## Building the deliverables

- `build/build_story.py` fills `build/story_template.html` and writes `submission/running-timer-story.html`, one self-contained page.
- `build/deck_figures.py` and `build/build_deck.py` write the three slides (`.pptx`, `.pdf`, `.html`) and `submission/presenter-notes.md`.
- `build/report_figures.py`, `build/model_figure.py`, `build/teaser_figure.py` and `build/make_report.py` write `submission/running-timer-report.pdf`. `model_figure.py` redraws the model diagram from the story template, so the report and the presentation show the same diagram.
- `build/app_figure.cjs` takes the report's picture of the app (Node with Playwright).
- `build/video/record.cjs` records the presentation and the app step by step, following `build/video/narration.json`, and `build/video/make_video.sh` adds the narration.

## Reproduce

```sh
python3 scan.py extract endomondoHR.json.gz cache
python3 scan.py crossings cache .
python3 memory_test.py
python3 check_app_engine.py
```

The first step uses all cores and took 71 s on 46 workers. The second is dominated by the map check, about 45 minutes. The third takes about 20 seconds with the archived model answers.
