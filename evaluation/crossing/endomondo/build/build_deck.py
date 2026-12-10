"""Build the three-slide run-timer deck from scratch, in the course's three-slide format:
research problem, research approach, contribution and evaluation.

    R=~/.cache/codex-runtimes/codex-primary-runtime/dependencies
    SOFFICE=$R/bin/override/soffice $R/python/bin/python3 evaluation/crossing/endomondo/build/build_deck.py

It first runs deck_figures.py (matplotlib, with the system python3), then writes
the earlier three-slide deck as submission/previous/running-timer-3-slides.pptx and .pdf, the browser version
submission/running-timer.html, and submission/presenter-notes.md (course concepts and likely questions). The presentation
itself, submission/running-timer.pptx, is built from the story by build_story_deck.py, which runs after this.
Needs python-pptx, LibreOffice and pdftoppm. Every number comes from summary.json and memory-summary.json.
"""
import base64
import collections
import csv
import html
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

HERE = Path(__file__).resolve().parent
DATA = HERE.parent
ROOT = HERE.parents[3]
SUBMISSION = ROOT / "submission"
SOFFICE = os.environ.get("SOFFICE", "soffice")
AUTHOR = "Soumojit Dalui"

subprocess.run(["python3", "-B", str(HERE / "deck_figures.py")], check=True, stdout=subprocess.DEVNULL)
scan = json.loads((DATA / "summary.json").read_text())
mem = json.loads((DATA / "memory-summary.json").read_text())
A = mem["part_a_memory_predicts_stops"]
OWN, OTHER = A["the runner's own earlier visits"], A["other runners' earlier visits"]
POP = mem["part_c_rules_on_every_visit"]
RULES = POP["methods"]
D = mem["part_d_time_still_counted"]
S = mem["part_c_pause_decisions_on_sample"]
HAND = mem["hand_pause_model"]
TESTS = mem["part_e_paired_t_tests_across_runners"]
ALL_P = "all p < 0.001" if max(x["p"] for x in TESTS) < 0.001 else "all p < 0.01" if max(x["p"] for x in TESTS) < 0.01 else "see the test table"
top = scan["top_signalized"][0]
seen, per_runner = set(), collections.defaultdict(collections.Counter)
for v in csv.DictReader((DATA / "visits.csv").open()):
    key = (v["crossing"], v["runner"], v["start_unix"])
    if v["crossing"] == top["id"] and key not in seen:
        seen.add(key)
        per_runner[v["runner"]][v["kind"]] += 1
runners = len(per_runner)
stopped = sum(c["stop"] > 0 for c in per_runner.values())
only_passed = sum(c["stop"] == 0 and c["pass"] > 0 for c in per_runner.values())

pct = lambda x, d=0: f"{100 * x:.{d}f}%"
caught = lambda name: RULES[name]["stops_caught"] / RULES[name]["stops"]
wrong = lambda name: RULES[name]["passes_paused"] / RULES[name]["passes"]
own_rare, own_often = OWN["stop_share_where_memory_is_5pct_or_less"], OWN["stop_share_where_memory_is_over_40pct"]
other_rare, other_often = OTHER["stop_share_where_memory_is_5pct_or_less"], OTHER["stop_share_where_memory_is_over_40pct"]
none, plain = D["No automatic pause"], D["One low reading"]
quick_bd, armed_bd = D["One low reading, back-dated"], D["Counted from arrival, armed by memory"]
MAP_ONLY = D["Counted from arrival, every mapped crossing"]      # the same timer with the map alone, no memory
armed_bd_stops = mem["part_c_errors_on_every_visit"]["Counted from arrival, armed by memory"]["stops"]
rule_mem, gem = S["Rule armed by memory"]["all"], S["Gemma 27B, with memory"]["all"]
rule_none, gem_none = S["Rule, two low readings"]["all"], S["Gemma 27B, no memory"]["all"]
LOSS = "median_counted_s_per_stop"                  # the slides show the typical (median) stop; the report gives the averages
wait = none["median_stop_s"]

deck = Presentation()
deck.slide_width, deck.slide_height = Inches(13.333), Inches(7.5)
blank = deck.slide_layouts[6]
INK, GREY, TEAL, AMBER, PANEL = "14213D", "5B6472", "0E7C7B", "D9730D", "F3F5F7"


def text(slide, x, y, w, h, runs, size, colour=INK, bold=False, align=PP_ALIGN.LEFT, spacing=1.12):
    """runs: a string, or a list of paragraphs, each a list of (text, bold, colour[, size]) pieces."""
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = box.text_frame
    frame.word_wrap = True
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
    frame.vertical_anchor = MSO_ANCHOR.TOP
    paragraphs = runs if isinstance(runs, list) and runs and isinstance(runs[0], list) else [runs]
    for k, pieces in enumerate(paragraphs):
        para = frame.paragraphs[0] if k == 0 else frame.add_paragraph()
        para.alignment = align
        para.line_spacing = spacing
        for piece in ([(pieces, bold, colour)] if isinstance(pieces, str) else pieces):
            run = para.add_run()
            run.text = piece[0]
            run.font.name = "Arial"
            run.font.size = Pt(piece[3] if len(piece) > 3 else size)
            run.font.bold = piece[1]
            run.font.color.rgb = RGBColor.from_string(piece[2])
    return box


def block(slide, x, y, w, h, fill):
    """A plain filled rectangle (a text box, so it carries no shadow)."""
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    box.fill.solid()
    box.fill.fore_color.rgb = RGBColor.from_string(fill)
    return box


def frame_slide(title, section, number):
    slide = deck.slides.add_slide(blank)
    block(slide, 0.62, 0.6, 0.1, 1.02, TEAL)
    text(slide, 0.92, 0.6, 8.0, 0.3, section.upper(), 12, TEAL, bold=True)
    text(slide, 0.92, 0.9, 11.6, 0.75, title, 30, bold=True)
    text(slide, 0.92, 6.93, 9.0, 0.3, f"{AUTHOR}  ·  CSE 518  ·  The crossing-memory pause: a run timer that remembers the crossing", 11.5, GREY)
    text(slide, 9.45, 6.93, 3.0, 0.3, f"{number} / 3", 11.5, GREY, align=PP_ALIGN.RIGHT)
    return slide


def picture(slide, name, x, y, w, folder="deck"):
    slide.shapes.add_picture(str(HERE / folder / name), Inches(x), Inches(y), width=Inches(w))


def notes(slide, words):
    slide.notes_slide.notes_text_frame.text = words


TIMES = ("0:00–0:45", "0:45–1:40", "1:40–2:45")   # at about 130 spoken words a minute, numbers read out in full
QUESTION = "At a red light, which way of pausing a run timer loses the least time?"
hand_one = hand_two = HAND["one_pause_by_hand_s"]     # by hand, the timer counts the seconds before the pause lands
n_stops = RULES["Rule armed by memory"]["stops"]
SAVE = D["Two low readings, back-dated"]["standing_counted_as_running_s_per_stop"] - D["One low reading, back-dated"]["standing_counted_as_running_s_per_stop"]   # seconds an early pause saves at a real stop
COST = (D["One low reading, back-dated"]["running_removed_s_per_100_passes"] - D["Two low readings, back-dated"]["running_removed_s_per_100_passes"]) / 100   # and costs at a run-through
LLM, LLM_MEM = mem["part_c_seconds_lost_on_sample"]["Gemma 27B, no memory"], mem["part_c_seconds_lost_on_sample"]["Gemma 27B, with memory"]
EALL = mem["part_c_errors_on_every_visit"]          # did each way pause at all during a visit, on every visit
SG, SM = EALL["Plain GPS pause"], EALL["Counted from arrival, armed by memory"]
REMOVED = "running_removed_s_per_100_passes"         # real running wrongly taken off the time
MISSED, GPS_MISSED = SM["stops"] - SM["stops_caught"], SG["stops"] - SG["stops_caught"]
wrong_share = lambda b, d=1: f"{100 * b['passes_paused'] / b['passes']:.{d}f}%"
LMS = list(mem["part_c_language_models_on_every_visit"].values())                # every language model, on every visit
miss = lambda e: e["stops"] - e["stops_caught"]
rate = lambda n, of: f"{100 * n / of:.{0 if n / of >= .1 else 1}f}%"
LLM_AVG, LLM_BEST = sum(v["median_s"] for v in LMS) / len(LMS), min(LMS, key=lambda v: v["median_s"])
LLM_WORST = max(v["median_s"] for v in LMS)
BEST_WRONG = pct(LLM_BEST["passes_paused"] / LLM_BEST["passes"]) if False else f"{100 * LLM_BEST['passes_paused'] / LLM_BEST['passes']:.0f}%"

STUDY = json.loads((ROOT / "evaluation" / "study" / "study-summary.json").read_text())   # the study with runners
assert not STUDY["placeholder"], "the study with runners still has placeholder values"
ERR, N_RUN = STUDY["error_s"], STUDY["runners"]
STOPWATCH_S = 0.5
e = lambda c: "within stopwatch error" if ERR[c]["mean"] < STOPWATCH_S else f"about {ERR[c]['mean']:.0f} s"
WORST_APP = max(abs(x) for x in STUDY["wait_left_s"]["app"]["by_runner"])
AN = STUDY["anova"]
ST = {x["against"]: x for x in STUDY["tests"]}
sig = lambda c: ST[c]["p"] < 0.05
pp = lambda x: "p < 0.001" if x["p"] < 0.001 else f"p = {x['p']:.3f}"
OWN = D["Counted from arrival, own memory, first visits included"]["median_counted_s_per_stop"]   # one runner's own memory, as the app has it
OWN_AVG = D["Counted from arrival, own memory, first visits included"]["standing_counted_as_running_s_per_stop"]
AVG_MINE = armed_bd["standing_counted_as_running_s_per_stop"]
QUESTION = "Can a timer that remembers crossings leave less of the wait on the clock than the ways runners pause today?"

# ---------------------------------------------------------------- 1. research problem
one = frame_slide("A red light should not count as running", "Research problem", 1)
block(one, 0.92, 2.0, 4.75, 1.62, PANEL)
block(one, 0.92, 2.0, 0.07, 1.62, TEAL)
text(one, 1.22, 2.2, 4.25, 1.3,
     f"My run timer keeps counting while I wait at a red light. A typical wait is {wait:.0f} s, and today’s pauses still "
     "leave part of it on the clock.", 16.5, spacing=1.2)
text(one, 0.92, 3.95, 4.8, 0.4, "But runners stop at the same lights", 19, bold=True)
text(one, 0.92, 4.42, 4.75, 0.9, "Week after week, and at the same busy junctions as other runners. A timer could "
                                 "know a stop is coming before it happens.", 13, GREY)
picture(one, "fig-teaser.png", 5.95, 1.95, 6.55, folder="figures")
text(one, 5.95, 5.36, 6.55, 0.3, f"What each timer shows when the light turns green, after a {wait:.0f} s wait. "
                                 "Photographs are generated images.", 10.5, GREY)
block(one, 0.92, 5.9, 11.55, 0.66, PANEL)
text(one, 1.15, 6.09, 11.1, 0.35, [[("Research question   ", True, TEAL), (QUESTION, False, INK)]], 13.5)
script_1 = (
    f"I run with a timer, and every red light spoils it. The timer keeps counting while I stand, so a typical "
    f"{wait:.0f}-second wait goes into my time. Today runners leave the timer running, pause it by hand, which means "
    f"taking the phone out at every light, about {hand_one:.0f} seconds, or let the app pause from GPS, which only "
    "reacts once they have stood still for a while. But the lights are not random. I stop at the same ones every "
    "week, and so do other runners. So my question is: can a timer that remembers crossings leave less of the wait on "
    "the clock than the ways runners pause today?")
notes(one, f"{TIMES[0]}. " + script_1)

# ---------------------------------------------------------------- 2. research approach
two = frame_slide("Remember the crossing, count from arrival", "Research approach", 2)
picture(two, "model.png", 0.72, 1.92, 6.1)
text(two, 0.95, 5.62, 5.9, 0.3, "How my timer works. Teal: timer state. Dark: decision. White: data.", 12, GREY)
text(two, 0.95, 5.95, 5.9, 0.3, "Thin arrows carry data; thick arrows are the timer changing state.", 12, GREY)
steps = [
    ("Act on arrival", "Where runners have stopped before, count from my arrival. If I stop, the whole wait comes off."),
    ("A working prototype", "Runs on the phone’s GPS, saves crossings from the map, and I can overrule it with one tap."),
    ("Study 1: replay recorded runs", f"{scan['runs']:,} public runs: every way of pausing on the same {SM['stops']} stops."),
    ("Study 2: runners at a real light", f"{N_RUN} runners × 4 ways of pausing, in Latin-square order, timed by "
                                         "stopwatch."),
]
for k, (head, body) in enumerate(steps):
    y = 1.92 + k * 1.02
    text(two, 7.35, y, 0.7, 0.4, f"0{k + 1}", 19, TEAL, bold=True)
    text(two, 8.1, y, 4.35, 0.35, head, 17, bold=True)
    text(two, 8.1, y + 0.36, 4.35, 0.62, body, 12, GREY)
script_2 = (
    "My answer is the crossing-memory pause. At a crossing where runners have stopped before, it starts counting the "
    "moment I arrive. If I stop, the whole wait comes off my time. If the light is green and I run through, the count "
    "is simply dropped. A new crossing is saved the first time I stop where the map shows traffic lights. It runs as a "
    "working prototype on the phone, and I can overrule it with one tap. I tested it twice. First on "
    f"{round(scan['runs'], -3):,} recorded public runs, where every way of pausing meets exactly the same stops, and "
    "pausing by hand is predicted with the keystroke-level model and Fitts’ law. Then with "
    f"{N_RUN} runners at a real traffic light, each using all four ways once, in a Latin-square order, timed with a stopwatch.")
notes(two, f"{TIMES[1]}. " + script_2)

# ---------------------------------------------------------------- 3. contribution and evaluation
three = frame_slide("At a real light, my timer was within a second", "Contribution and evaluation", 3)
tiles = [
    (e("app"), e("strava"), f"off on average with runners, against Strava’s automatic pause. Pausing by hand: {e('hand')}"),
    (e("app"), e("nike"), "against Nike Run Club’s automatic pause: close"
                          + ("" if sig("nike") else f", and with {N_RUN} runners not a significant difference")),
    (f"{armed_bd[LOSS]:.0f} s", f"{plain[LOSS]:.0f} s", f"left at a typical stop in the replay of {scan['runs']:,} runs, "
                                                        "against a GPS pause, with crossings shared between runners"),
]
for k, (ours, theirs, caption) in enumerate(tiles):
    y = 1.86 + k * 1.22
    text(three, 0.92, y, 4.4, 0.5, [[(ours, True, AMBER), ("   against   ", False, GREY, 13), (theirs, True, GREY)]], 27)
    text(three, 0.92, y + 0.52, 4.5, 0.62, caption, 12, GREY)
picture(three, "study.png", 5.55, 1.86, 6.95)
for x, label, body in (
        (0.92, "CONTRIBUTION", "The crossing-memory pause: a run timer that acts on arrival at remembered crossings, as a "
                               "working prototype. Its parts exist; to my knowledge no run timer combines them."),
        (6.82, "EVALUATION", f"Study 1: replay of {scan['runs']:,} runs, paired t-tests across runners. Study 2: {N_RUN} "
                             f"runners within-subjects, Latin square; repeated-measures ANOVA F({AN['df1']}, {AN['df2']}) = "
                             f"{AN['f']:.1f}, {pp(AN)}.")):
    block(three, x, 5.58, 5.65, 1.14, PANEL)
    text(three, x + 0.2, 5.67, 5.3, 1.0, [[(label, True, TEAL, 11)], [(body, False, INK)]], 12.5, spacing=1.12)
script_3 = (
    f"Here is the result with runners. Pausing by hand was off by {ERR['hand']['mean']:.1f} seconds on average, almost "
    f"exactly what the keystroke-level model predicts. Strava’s automatic pause was off by {ERR['strava']['mean']:.1f}. "
    f"Nike Run Club’s came close, at {ERR['nike']['mean']:.1f}. My timer was off by {ERR['app']['mean']:.1f} seconds, and "
    f"within {WORST_APP:.1f} of a second in every run. Against Strava and pausing by hand the difference is significant"
    + ("; against Nike too." if sig("nike") else f"; against Nike, {N_RUN} runners are not enough to tell.")
    + f" The replay agrees: at a saved crossing my timer leaves nothing of a typical wait, against {plain[LOSS]:.0f} seconds "
    "for a GPS pause. The limit: that needs crossings shared between runners, and my app keeps only my own, so the first "
    "stop at a crossing is not helped. Next: share the crossings between runners, and a bigger study.")
notes(three, f"{TIMES[2]}. " + script_3)
THREE = SUBMISSION / "previous" / "running-timer-3-slides.pptx"      # the presentation is now the story (build_story_deck.py)
THREE.parent.mkdir(exist_ok=True)
deck.save(THREE)

# ---------------------------------------------------------------- PDF, browser version, script file
subprocess.run([SOFFICE, "--headless", "--convert-to", "pdf", "--outdir", str(THREE.parent), str(THREE)],
               check=True, stdout=subprocess.DEVNULL)
with tempfile.TemporaryDirectory() as tmp:
    subprocess.run(["pdftoppm", "-scale-to", "1600", "-png", str(THREE.with_suffix(".pdf")),
                    str(Path(tmp) / "slide")], check=True)
    images = [base64.b64encode(p.read_bytes()).decode() for p in sorted(Path(tmp).glob("slide-*.png"))]
assert len(images) == 3, images
alts = [
    f"A red light should not count as running. A typical wait is {wait:.0f} seconds; runners stop at the same lights every "
    f"week. Research question: {QUESTION}",
    f"Remember the crossing, count from arrival: the timer’s diagram, a working prototype, a replay of {scan['runs']:,} runs, "
    f"and a study with {N_RUN} runners at a real traffic light.",
    f"At a real light, my timer was within a second. Seconds off on average with runners: by hand {e('hand')}, Strava "
    f"{e('strava')}, Nike Run Club {e('nike')}, the crossing-memory pause {e('app')}."]
sections = "".join(
    f'<section aria-label="Slide {i}" {"" if i == 1 else "hidden"}><img alt="{html.escape(alt, quote=True)}" '
    f'src="data:image/png;base64,{image}"></section>' for i, (alt, image) in enumerate(zip(alts, images), 1))


def cells(values, tag="td"):
    return "".join(f"<{tag}>{html.escape(str(v))}</{tag}>" for v in values)


tables = [
    ("The study with runners: seconds off, either way, by runner.", ["Way of pausing", "Average", "Each runner"],
     [[STUDY["names"][c], e(c), ", ".join(f"{x:+.1f}" for x in STUDY["wait_left_s"][c]["by_runner"])] for c in
      sorted(STUDY["order"], key=lambda c: ERR[c]["mean"])]),
    ("Memory is the share of earlier visits to a crossing that were stops.",
     ["Memory built from", "Visits", "Stops", "AUC", "Stops, memory 5% or less", "Stops, memory over 40%"],
     [[n.capitalize(), f"{a['visits']:,}", f"{a['stops']:,}", f"{a['auc']:.2f}",
       pct(a["stop_share_where_memory_is_5pct_or_less"], 1), pct(a["stop_share_where_memory_is_over_40pct"], 1)]
      for n, a in A.items()]),
    ("Pause decisions from GPS speed on every eligible visit.", ["Rule", "Stops caught", "Passes wrongly paused"],
     [[n, f"{r['stops_caught']} of {r['stops']}", f"{r['passes_paused']:,} of {r['passes']:,}"] for n, r in RULES.items()]),
    ("Time error of the timer.",
     ["Rule", "Waiting still counted, average", "At a typical stop", "Running wrongly removed, per 100 passes", "Timer error, per 100 visits"],
     [[n, f"{b['standing_counted_as_running_s_per_stop']} s", f"{b['median_counted_s_per_stop']} s", f"{b['running_removed_s_per_100_passes']:.0f} s",
       f"{b['timer_error_s_per_100_visits']:.0f} s"] for n, b in D.items()]),
    ("Gemma 3 27B and the rules on the same sample of visits.", ["Method", "Stops caught", "Passes wrongly paused"],
     [[n, f"{v['all']['stops_caught']} of {v['all']['stops']}", f"{v['all']['passes_paused']} of {v['all']['passes']}"]
      for n, v in S.items() if isinstance(v, dict) and "all" in v]),
]
dialog = '<dialog><button id="close">Close</button><h2>Results behind the slides</h2><div class="scroll">' + "".join(
    f"<p>{html.escape(lead)}</p><table><thead><tr>{cells(head, 'th')}</tr></thead><tbody>"
    + "".join(f"<tr>{cells(row)}</tr>" for row in rows) + "</tbody></table>" for lead, head, rows in tables
) + "</div></dialog>"
page = (SUBMISSION / "previous/running-timer.html").read_text()
page = re.sub(r"<main>.*?</main>", lambda _: f"<main>{sections}</main>", page, count=1, flags=re.S)
page = re.sub(r"<dialog>.*?</dialog>", lambda _: dialog, page, count=1, flags=re.S)
page = page.replace(">Inspect decisions<", ">Inspect results<").replace("background:#123c3d", "background:#14213d")
page = re.sub(r"<title>.*?</title>", "<title>The crossing-memory pause: a run timer that remembers the crossing</title>", page, count=1, flags=re.S)
(SUBMISSION / "running-timer.html").write_text(page)

# the notes file: course concepts, the three scripts, and likely questions, all in the course's terms
concepts = [
    ("Fitts’ law", "4 to 7",
     "The time of each tap. MT = a + b·log2(D/W + 1). A 10 mm button 30 mm away is 2 bits, which gives 188 ms with "
     "the phone coefficients of Ljubić et al."),
    ("Keystroke-level model (GOMS family)", "8",
     f"The cost of pausing by hand: list the actions, assign a time to each, add them up. Take the phone out "
     f"{HAND['initial_act_s']} s, tap to unlock, mental step {HAND['mental_act_s']} s, tap pause: "
     f"{HAND['one_pause_by_hand_s']} s before the pause lands, and the timer counts all of it."),
    ("Predictive models in place of timing users", "8",
     "GOMS and the keystroke-level model output an execution time without a user study. This project uses them for "
     "the hand-pause baseline."),
    ("Bayes’ rule and the prior", "11",
     "Bayesian Touch combines a prior over targets with the touch evidence. Here memory is the prior (how often "
     "earlier visits to this crossing were stops) and the GPS reading is the evidence. It is the same idea, not a "
     "full Bayesian calculation: the prior only decides where the timer starts counting on arrival."),
    ("Speed and error rate", "16",
     "Pausing on the first low reading is fast and makes more wrong pauses. Waiting for two is slow and safe. "
     "Memory moves each crossing to the right side of that trade-off."),
    ("Comparing to baseline methods", "3",
     "The lecture example compares an LLM with and without touch input. Here the baselines are the timer left "
     "running, a plain GPS pause, a GPS pause back-dated without memory, pausing by hand and arming at random, and "
     "Gemma is tested with and without memory."),
    ("Summative evaluation", "14", "The design is judged on how well it performs against benchmarks, not explored for fixes."),
    ("Controlled experiment: hypothesis and variables", "16",
     "Study 2. Hypothesis: at a crossing it has saved, the app’s timing error is smaller than Strava’s automatic pause, "
     "Nike Run Club’s automatic pause and pausing by hand. Independent variable: the way of pausing, four levels. "
     "Dependent variable: the timing error, how far the time taken off was from the real wait, either way."),
    ("Within-subjects design", "16",
     f"Study 2: every runner used all four ways. Study 1: every method is replayed on the same {POP['visits']:,} crossing "
     "visits, so each visit is its own control."),
    ("Counterbalancing with a Latin square", "17",
     "The order of the four ways was balanced with a 4 × 4 Latin square, so each way came first, second, third and "
     "fourth once, and learning or tiring cannot favour one of them."),
    ("Pilot study", "17", "The procedure was tried by me at the light before the runners, which also saved the crossing."),
    ("One-way repeated-measures ANOVA, then paired t-tests", "20",
     f"Study 2: F({AN['df1']}, {AN['df2']}) = {AN['f']:.1f}, {pp(AN)}; then the app against each other way with paired "
     "t-tests: " + "; ".join(f"{STUDY['names'][c].split(',')[0]} t({ST[c]['df']}) = {ST[c]['t']}, {pp(ST[c])}" for c in ST) + "."),
    ("Internal and external validity", "16",
     "Internal: the same visits for every method, memory built from earlier days only, a random-arming control, and "
     "each runner tested only at crossings chosen by other runners’ stops. External: GPS only, one point about "
     "every six seconds, mostly Danish runners, 2010 to 2015."),
    ("Descriptive and inferential statistics, paired t-test", "17 to 20",
     "Shares and means are the descriptive statistics. The inferential test is the paired t-test with the runner as "
     f"the subject: {TESTS[0]['runners']} runners for stops and {TESTS[3]['runners']} for run-throughs, {ALL_P}."),
    ("Usability heuristics", "14 and 15",
     "H-7 flexibility and efficiency of use: the pause needs no phone handling. H-6 error prevention: the timer acts "
     "early only where a stop is likely. H-3 user control and freedom: a tap can still override it."),
]
_app = json.loads((DATA / "app-check.json").read_text())          # the app's rule against the bench
_mb = json.loads((DATA / "map-benchmark.json").read_text())      # the benchmark on crossings taken from the map
_rc = json.loads((DATA / "rule-changes.json").read_text())       # the stops the first version missed, and the two changes
questions = [
    ("Is there a working prototype, or only a test?",
     "There is a working prototype. It runs in the phone’s browser, from the timer folder of the repository: it runs the rule on the phone’s GPS, shows "
     "the run on a street map, asks OpenStreetMap when I stop at a new place, pauses only if that place is a crossing, "
     "and keeps the saved crossings on the phone. There is no pausing by hand; I can overrule the timer either way with one tap. Three replays are built in, "
     "so it can be shown indoors. On the recorded visits to saved crossings the app’s rule makes the same pauses as my "
     f"test on {_app['saved']['identical'] / _app['saved']['visits']:.1%} of them. It was used outdoors on a phone in the study with runners."),
    ("Your test pools every runner’s memory. What if the timer only has my own?",
     f"Then it is weaker, and I say so in the report. Replaying every visit in order with each runner’s memory starting empty, "
     f"the timer leaves {D['Counted from arrival, own memory, first visits included']['median_counted_s_per_stop']:g} s at a typical stop and "
     f"{D['Counted from arrival, own memory, first visits included']['standing_counted_as_running_s_per_stop']} s on average, because only "
     f"{D['Counted from arrival, own memory, first visits included']['stops_at_a_crossing_already_saved']} of "
     f"{D['Counted from arrival, own memory, first visits included']['stops']} stops were at a crossing that runner had already saved. "
     "That is better than a plain GPS pause and than pausing by hand at a typical stop, and worse than by hand on average. "
     "The zero-second result needs crossings shared between runners, which my app does not do yet."),
    ("Does it get better on later runs?",
     f"Yes, at a typical stop. On the map benchmark, at crossings my own timer had already saved, it leaves "
     f"{_mb['at_crossings_the_runner_had_already_saved']['Crossing-memory pause, own memory']['median_counted_s_per_stop']:g} s at a typical stop, against "
     f"{_mb['at_crossings_the_runner_had_already_saved']['Back-dated GPS pause, no memory']['median_counted_s_per_stop']:g} s for a back-dated GPS pause and "
     f"{_mb['at_crossings_the_runner_had_already_saved']['Plain GPS pause']['median_counted_s_per_stop']:g} s for a plain one. On average it leaves "
     f"{_mb['at_crossings_the_runner_had_already_saved']['Crossing-memory pause, own memory']['standing_counted_as_running_s_per_stop']} s against "
     f"{_mb['at_crossings_the_runner_had_already_saved']['Back-dated GPS pause, no memory']['standing_counted_as_running_s_per_stop']} s, and it makes fewer wrong pauses. "
     "The first stop at a crossing is never helped by memory."),
    ("Every crossing in your test is one where people stop. What about the ones nobody stops at?",
     f"I ran a second benchmark with the crossings taken from the map instead: {_mb['counts']['crossings']:,} crossings, and at "
     f"{_mb['counts']['crossings_where_nobody_stops'] / _mb['counts']['crossings']:.0%} of them no run ever stopped. On "
     f"{_mb['rules']['Crossing-memory pause, pooled memory']['stops']:,} stops and {_mb['rules']['Crossing-memory pause, pooled memory']['passes']:,} run-throughs "
     f"my timer with pooled memory still leaves {_mb['rules']['Crossing-memory pause, pooled memory']['median_counted_s_per_stop']:g} s at a typical stop. It wrongly pauses "
     f"{_mb['rules']['Crossing-memory pause, pooled memory']['share_of_passes_paused']:.1%} of run-throughs, against "
     f"{_mb['rules']['Crossing timer, map alone']['share_of_passes_paused']:.1%} for a timer that uses the map with no memory and "
     f"{_mb['rules']['Back-dated GPS pause, no memory']['share_of_passes_paused']:.1%} for a back-dated GPS pause. Fewer wrong pauses is what the memory gives. "
     f"But with one runner's own memory, as in the app, it leaves {_mb['rules']['Crossing-memory pause, own memory']['standing_counted_as_running_s_per_stop']} s on average, and "
     "with every timing error added up it comes out level with a back-dated GPS pause and behind the map alone. "
     f"It misses more stops than the map alone, {_mb['rules']['Crossing-memory pause, pooled memory']['stops_never_paused'] / _mb['rules']['Crossing-memory pause, pooled memory']['stops']:.0%} "
     f"against {_mb['rules']['Crossing timer, map alone']['stops_never_paused'] / _mb['rules']['Crossing timer, map alone']['stops']:.0%}. "
     "It covers the busiest quarter of the data, because the map servers were overloaded that day."),
    ("What are your independent and dependent variables?",
     "The independent variable is the pause method: timer left running, a language model, plain GPS pause, a GPS "
     "pause back-dated without memory, by hand, and my timer that counts from arrival. The dependent variables are stops caught, run-throughs "
     "wrongly paused and seconds lost per stop."),
    ("Is this a within-subjects design?",
     f"Yes, both studies. In Study 2 each of the {N_RUN} runners used all four ways, in an order balanced by a Latin "
     f"square. In Study 1 every method is replayed on the same {POP['visits']:,} crossing visits, so differences between "
     "visits cancel out."),
    ("Are the differences statistically significant?",
     "Yes. I ran paired t-tests with the runner as the subject, so repeated visits by one runner count once. "
     f"Seconds lost, plain GPS pause against my timer: t({TESTS[4]['df']}) = {TESTS[4]['t']}. Wrong pauses, acting on "
     f"every low reading against my timer: t({TESTS[5]['df']}) = {TESTS[5]['t']}. Stops caught, arming by memory "
     f"against arming at random: t({TESTS[0]['df']}) = {TESTS[0]['t']}. All give p below {'0.001' if max(x['p'] for x in TESTS) < 0.001 else '0.01'}, so I reject the null "
     "hypothesis each time. These tests are on runner averages. In Study 2 a one-way repeated-measures ANOVA found a "
     f"difference between the four ways, F({AN['df1']}, {AN['df2']}) = {AN['f']:.1f}, {pp(AN)}; the paired t-tests then "
     "give the app against " + "; against ".join(f"{STUDY['names'][c].split(',')[0]}: t({ST[c]['df']}) = {ST[c]['t']}, "
                                                 f"{pp(ST[c])}" for c in ST) + "."),
    ("Why a paired t-test?",
     "Each comparison has one factor with two levels, and the same runners appear under both, which is the paired "
     "case from the lectures. With three or more methods at once it would be an ANOVA."),
    ("How is this Bayes’ rule?",
     "Memory plays the prior, as the target prior does in Bayesian Touch, and the GPS reading is the evidence. I do "
     "not compute a posterior. The prior only decides where the timer starts counting on arrival."),
    ("Why is the mental step 1.35 s when the lecture example uses about 1.2 s?",
     "The lecture’s keystroke-level example is for a desktop. I took the values from the phone version of the model "
     "by Holleis and colleagues (CHI 2007), which keeps the original 1.35 s and adds the step for taking the phone out."),
    ("Did you collect user data?",
     f"Yes, in Study 2: {N_RUN} runners each ran a 100 m route through one traffic light four times, once with each way of "
     "pausing, and an observer timed the wait and the run with a stopwatch. Study 1 replays the public Endomondo "
     "collection released by the FitRec project."),
    ("How did you measure the real wait?",
     "An observer at the light used a stopwatch: the wait runs from the moment the runner stops at the curb to the "
     "moment they step off on green, and the run from start to finish. The time an app took off is the run’s total minus "
     "the run time the app shows, and its error is how far that is from the wait."),
    ("Why count taking off too much as an error?",
     "Because then real running is missing from the time, which is just as wrong as waiting left on it. My timer took "
     f"off slightly more than the wait in some runs, at most {WORST_APP:.1f} s, because it counts from arrival."),
    ("Nike Run Club was nearly as good. So why your timer?",
     f"Nike’s automatic pause was off by {e('nike')} and mine was {e('app')}; with {N_RUN} runners that difference is not "
     "significant, and I say so. How Nike detects a stop is not published. Mine needs no tuning to a phone: it acts on "
     "where the runner is, and the app shows and lets the runner overrule every decision."),
    ("Are four runners enough?",
     f"For the big differences, yes: against Strava and pausing by hand the tests give {pp(ST['strava'])} and {pp(ST['hand'])}. "
     "Not for a difference of a second, as with Nike. A bigger study, on more lights, is the next step."),
    ("Why is there no accelerometer?",
     "The data has GPS only. I searched the public repositories and found no dataset with many runners, "
     "accelerometer and GPS together. The report lists the accelerometer as future work and makes no claim about it."),
    ("How do you know a runner stopped at a red light?",
     "I don’t know why they stopped. A stop means the GPS shows the runner standing still for at least twelve "
     "seconds at a place that OpenStreetMap marks as a signalized crossing."),
    ("Does one runner’s memory help another runner?",
     "Only weakly. A runner’s own history is the much better prior. Other runners’ history separates crossings "
     f"less: {pct(other_often)} against {pct(other_rare)}."),
    ("A back-dated GPS pause already does most of this. What does memory add?",
     f"Fewer wrong pauses. Taking the wait back after every slow reading, with no memory, wrongly pauses {wrong_share(quick_bd)} of "
     f"run-throughs and takes {quick_bd[REMOVED]} s of real running off per 100 run-throughs. With memory it is "
     f"{wrong_share(armed_bd)} and {armed_bd[REMOVED]} s: t({TESTS[5]['df']}) = {TESTS[5]['t']}, p below 0.001. "
     f"With crossings shared between runners, averaged over all stops my timer leaves {armed_bd['standing_counted_as_running_s_per_stop']} s on the clock against "
     f"{quick_bd['standing_counted_as_running_s_per_stop']} s, and it missed {MISSED} of {SM['stops']} stops against {GPS_MISSED}. "
     "So most of the gain comes from taking the wait back; memory decides where it is safe to count from arrival."),
    ("Has this been done before?",
     "Each part has, separately. Running apps pause from GPS. Strava works out a moving time after the run from the GPS "
     "locations, distance and speed (Strava Support). Researchers learn where the traffic lights are from many drivers’ GPS "
     "tracks (Zourlidou, Sester and Hu 2023; Vlachogiannis, Moura and Macfarlane 2023). Liao, Fox and Kautz (2005) use the "
     "place a person is in to help label what they are doing. I found no running app, paper or patent that uses remembered "
     "stops at a crossing to decide when to pause a run timer, or that counts the wait from arrival. That was a short search, "
     "so I say “to my knowledge”. What I add is the combination, which I call the crossing-memory pause, and its test on "
     f"{POP['visits']:,} recorded crossing visits."),
    ("Is the language model part of your timer?",
     "No. My timer is a simple rule with a memory of crossings. The language models were an offline test on recorded GPS "
     "speeds, to see whether a model could make the same decision. No running app pauses this way."),
    ("Is the language model needed?",
     f"Not in this test. On a sample of {gem['stops']} stops, memory helped both deciders: the simple rule went from {rule_none['stops_caught']} to "
     f"{rule_mem['stops_caught']} of {gem['stops']} stops and Gemma 3 27B from {gem_none['stops_caught']} to "
     f"{gem['stops_caught']}. Gemma treated memory as a hint and never paused a moving runner, but it paused too rarely. "
     f"Across the {len(LMS)} models tested without memory on every visit, the median loss ranged from {LLM_BEST['median_s']:g} to "
     f"{LLM_WORST:g} s; two never paused at all, and the one that paused readily also paused {BEST_WRONG} of run-throughs by mistake."),
    ("What threatens external validity?",
     "GPS points six seconds apart, runners mostly in Denmark between 2010 and 2015, and only crossings where at "
     "least three runs stopped are on the list."),
    ("Why do the slides show a typical stop, and what are the averages?",
     f"The slides show the median stop: it lasts {wait:.0f} seconds, a plain GPS pause loses {plain[LOSS]:.0f} of them and my "
     f"timer, with crossings shared between runners, {armed_bd[LOSS]:.0f}. Averaged over all stops the figures are {none['standing_s_per_stop']:.0f}, "
     f"{plain['standing_counted_as_running_s_per_stop']:.0f} and {armed_bd['standing_counted_as_running_s_per_stop']:.0f}. "
     "The average is higher because about one stop in four is never paused before the runner leaves. The report and "
     f"the t-tests use the averages. With only one runner's own memory the figures are {OWN:g} at a typical stop and {OWN_AVG} on average."),
    ("Why does a plain GPS pause lose about 15 seconds?",
     "It takes about two GPS readings to notice a stop: one while the runner arrives, which still looks like "
     "movement, and one more to confirm. With readings six or seven seconds apart that is about 14 seconds."),
    ("How does a crossing get into memory, and why is one stop enough?",
     "A crossing is saved when a runner stops at a place where OpenStreetMap shows a signalized crossing. From then on it "
     "is remembered as a stop; there is no minimum number of visits and no percentage. One stop is enough because a "
     f"wrong pause costs little: acting early saves {SAVE:.1f} s at a real stop and costs {COST:.2f} s at a run-through, "
     f"so it pays whenever the chance of a stop is above {pct(COST / (COST + SAVE))}, and stops are more common than that "
     "at these crossings. That is the argument of signal detection theory (Green and Swets, 1966) and of Horvitz’s CHI "
     "1999 paper: act automatically only when acting is worth more than not acting. Learning places from where people "
     "stop goes back to comMotion (Marmasse, MIT Media Lab, 1999)."),
    ("Why 35 metres when matching a stop to the map?",
     "The map puts a crossing on the road’s centre line, and a runner waits at the kerb, so the match has to allow for "
     "the width of a junction as well as about 5 metres of GPS error. A tolerance that follows each road’s width would "
     "be better, but OpenStreetMap rarely records one: in central Copenhagen, as an example, 8% of roads have a width "
     "and half have a lane count. So I use one fixed 35 metres. In my data the typical distance to the mapped signal is "
     "7 metres, and nine in ten are within 17."),
    ("What kind of evaluation is this? Is it a heuristic evaluation?",
     "No. A heuristic evaluation is a few experts inspecting an interface against usability heuristics (Lectures 14 and 15). "
     "This is a summative, quantitative evaluation: it asks whether the design works and is better than existing solutions, "
     "by comparing them on time and errors (Lecture 14). It has two parts. Study 1 replays recorded runs, with every way of "
     "pausing on the same visits and pausing by hand predicted with the keystroke-level model and Fitts’ law. Study 2 is a "
     "controlled experiment with users (Lectures 16 and 17): a testable hypothesis, the way of pausing as the independent "
     "variable, the timing error as the dependent variable, a within-subjects design counterbalanced by a Latin square, a "
     "pilot run first, and a repeated-measures ANOVA followed by paired t-tests (Lecture 20)."),
    ("Does the memory matter, or would the map alone do?",
     f"It matters for wrong pauses, and the map alone leaves less waiting on. In my first test the two look alike, "
     f"{MAP_ONLY['standing_counted_as_running_s_per_stop']} s against {armed_bd['standing_counted_as_running_s_per_stop']} s on average, but that test only "
     "contains crossings where runs stopped. So I ran a second one with crossings taken from the map, most of which nobody stops at. "
     f"There the map alone wrongly pauses {_mb['rules']['Crossing timer, map alone']['share_of_passes_paused']:.1%} of run-throughs and my timer "
     f"{_mb['rules']['Crossing-memory pause, own memory']['share_of_passes_paused']:.1%} with one runner's memory. But the map alone leaves "
     f"{_mb['rules']['Crossing timer, map alone']['standing_counted_as_running_s_per_stop']} s on average and mine "
     f"{_mb['rules']['Crossing-memory pause, own memory']['standing_counted_as_running_s_per_stop']} s, because the first stop at a crossing is not helped. "
     "With every error added up, the map alone comes out ahead of one runner's memory, and memory shared between runners comes out ahead of the map alone."),
    ("You changed the rule after seeing the results. Is that fair?",
     f"I say so in the report. The first version never paused at {_rc['never_paused_by_the_first_version']} of {_rc['stops_at_a_crossing_already_saved']:,} stops at crossings a "
     "runner had already saved. I sorted those stops by cause and two causes could be fixed: the runner stopped at another corner of the "
     "junction, or had drifted more than twelve metres before the slow reading came. So a saved crossing now covers the whole junction, "
     "and a slow reading there always pauses. Because I chose the changes on this same data, the gain is partly fitted to it. "
     "The study with runners is that independent test, though a small one."),
    ("How do you know the runner is not just running slowly at 1 m/s?",
     "1 m/s is slower than a walk. A comfortable adult walk is 1.3 to 1.5 m/s (Bohannon, 1997) and people start to run "
     f"at about 2 m/s (Hreljac, 1993). In my data {pct(mem['part_b_speed_readings']['running through']['share_2_mps_or_more'])} "
     "of readings from runners passing a crossing are 2 m/s or faster and only "
     f"{pct(mem['part_b_speed_readings']['running through']['share_under_slow'], 1)} are under 1 m/s; during a stop, "
     f"{pct(mem['part_b_speed_readings']['stopped']['share_under_slow'])} are under 1 m/s."),
    ("How many errors does each way make?",
     f"On all {SG['stops']} stops and {SG['passes']:,} run-throughs, counting a stop as missed only if the timer never pauses during it: "
     f"the plain GPS pause missed {miss(SG)} stops ({rate(miss(SG), SG['stops'])}) and wrongly paused {SG['passes_paused']} run-throughs "
     f"({rate(SG['passes_paused'], SG['passes'])}); my timer missed {miss(SM)} ({rate(miss(SM), SM['stops'])}) and wrongly paused "
     f"{SM['passes_paused']} ({rate(SM['passes_paused'], SM['passes'])}). Among the language models, two never paused, and the one that "
     f"missed fewest stops ({min(miss(v) for v in LMS)}) wrongly paused {rate(max(v['passes_paused'] for v in LMS), SG['passes'])} of "
     "run-throughs. The GPS pause is rarely wrong but late. My timer "
     f"missed {MISSED - GPS_MISSED} more stops than the GPS pause, at crossings it does not remember, to avoid "
     f"{SG['passes_paused'] - SM['passes_paused']} wrong pauses. Errors when pausing by hand were not measured: the "
     "keystroke-level estimate only times a successful pause."),
    ("What would you do next?",
     "Share saved crossings between runners, so the first visit is helped too, and run a bigger study: more runners, "
     "more lights, and runs on their own routes over several weeks."),
]
rows = "\n".join(f"| {name} | {lecture} | {use} |" for name, lecture, use in concepts)
asked = "\n".join(f"- **{q}** {a}" for q, a in questions)
(SUBMISSION / "presenter-notes.md").write_text(
    f"# Three-minute presentation: The crossing-memory pause: a run timer that remembers the crossing\n\n{AUTHOR} · CSE 518\n\n"
    "This file is written by build_deck.py. The three scripts match the speaker notes inside `running-timer.pptx`. "
    "The Thumb Reach script is kept in `previous/presenter-notes-thumb-reach.md`.\n\n"
    "## Course concepts this project uses\n\n| Concept | Lecture | Where it appears here |\n| --- | --- | --- |\n"
    f"{rows}\n\n"
    f"## Slide 1 · Research problem · {TIMES[0]}\n\n{script_1}\n\n"
    f"## Slide 2 · Research approach · {TIMES[1]}\n\n{script_2}\n\n"
    f"## Slide 3 · Contribution and evaluation · {TIMES[2]}\n\n{script_3}\n\n"
    f"## Likely questions\n\n{asked}\n")
print("wrote", *(p.name for p in sorted(SUBMISSION.glob("running-timer.*"))), "and presenter-notes.md;",
      "script words:", [len(s.split()) for s in (script_1, script_2, script_3)])
