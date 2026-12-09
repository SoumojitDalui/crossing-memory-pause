"""Build the run-timer research report from the crossing-memory test (needs reportlab).

    python3 evaluation/crossing/endomondo/build/report_figures.py              # matplotlib
    R=~/.cache/codex-runtimes/codex-primary-runtime/dependencies
    $R/python/bin/python3 evaluation/crossing/endomondo/build/make_report.py   # reportlab

Output: submission/running-timer-report.pdf
Every result is read from summary.json and memory-summary.json.
MY_CHECK below is the one sentence of the AI usage statement that only the author can write.
"""
import collections
import csv
import json
import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (CondPageBreak, Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

HERE = Path(__file__).resolve().parent
DATA = HERE.parent
ROOT = HERE.parents[3]
sys.dont_write_bytecode = True
sys.path.insert(0, str(DATA))
import memory_test  # noqa: E402

# How the author checked the AI-generated material. Leave empty to print a visible reminder instead.
MY_CHECK = ("I checked the AI-generated material by questioning each rule and number until I could explain it, having the "
            "model diagram compared with the analysis code, having the analysis rerun whenever a rule changed, and having "
            "claims removed where the data did not support them.")

for name, file in [("Georgia", "Georgia.ttf"), ("GeorgiaB", "Georgia Bold.ttf"), ("GeorgiaI", "Georgia Italic.ttf"),
                   ("Arial", "Arial.ttf"), ("ArialB", "Arial Bold.ttf"), ("ArialI", "Arial Italic.ttf")]:
    pdfmetrics.registerFont(TTFont(name, "/System/Library/Fonts/Supplemental/" + file))
pdfmetrics.registerFontFamily("Georgia", normal="Georgia", bold="GeorgiaB", italic="GeorgiaI", boldItalic="GeorgiaB")
pdfmetrics.registerFontFamily("Arial", normal="Arial", bold="ArialB", italic="ArialI", boldItalic="ArialB")
INK, TEAL, RULE, PALE = (colors.HexColor(c) for c in ("#193B3C", "#186961", "#B9C8BE", "#F0F4F0"))
WIDTH = letter[0] - 104

scan = json.loads((DATA / "summary.json").read_text())
import csv, statistics      # how far each stopping place is from the signal the map gave for it
MAP_D = sorted(float(r["map_m"]) for r in csv.DictReader((DATA / "crossings.csv").open()) if r["map"] == "signalized crossing" and r["map_m"])
MAP_MEDIAN, MAP_P90 = statistics.median(MAP_D), MAP_D[int(.9 * (len(MAP_D) - 1))]
mem = json.loads((DATA / "memory-summary.json").read_text())
A = mem["part_a_memory_predicts_stops"]
OWN, ALL = A["the runner's own earlier visits"], A["everyone's earlier visits"]
OTHER, FIRST = A["other runners' earlier visits"], A["other runners' visits, runner's first time here"]
POP = mem["part_c_rules_on_every_visit"]
RULES = POP["methods"]
D = mem["part_d_time_still_counted"]
S = mem["part_c_pause_decisions_on_sample"]
K = mem["constants"]
HAND = mem["hand_pause_model"]
TESTS = mem["part_e_paired_t_tests_across_runners"]
top = scan["top_signalized"][0]

# the busiest crossing, counted without repeated workouts
seen, per_runner = set(), collections.defaultdict(collections.Counter)
for v in csv.DictReader((DATA / "visits.csv").open()):
    key = (v["crossing"], v["runner"], v["start_unix"])
    if v["crossing"] == top["id"] and key not in seen:
        seen.add(key)
        per_runner[v["runner"]][v["kind"]] += 1
top_runners = len(per_runner)
top_stopped = sum(c["stop"] > 0 for c in per_runner.values())
top_only_passed = sum(c["stop"] == 0 and c["pass"] > 0 for c in per_runner.values())
top_stops = sum(c["stop"] for c in per_runner.values())
top_passes = sum(c["pass"] for c in per_runner.values())

story = []


def style(face, size, lead, after, colour=INK, before=0):
    return ParagraphStyle("s", fontName=face, fontSize=size, leading=lead, spaceAfter=after, spaceBefore=before,
                          textColor=colour)


BODY = style("Georgia", 10.5, 15.4, 7)
H1 = style("Georgia", 19, 24, 8, before=10)
H2 = style("ArialB", 11.5, 15, 4, TEAL, before=5)
CAP = style("Arial", 8.8, 12.2, 10, TEAL)
CAPC = style("Arial", 8.8, 12.2, 10, TEAL)          # under a figure, centred like the figure
CAPC.alignment = 1
STEP = ParagraphStyle("step", parent=BODY, leftIndent=16, firstLineIndent=-16, spaceAfter=4)   # a numbered step of the rule
RUST = colors.HexColor("#A74322")                   # for anything that is still a placeholder
CELL = style("Arial", 9, 12, 0)
HEAD = style("ArialB", 9, 12, 0, colors.white)
BOX = style("Arial", 8.8, 12.6, 0)
REF = style("Arial", 8.5, 11.3, 3)


MUTE = False          # True while the long working-out runs: it computes every figure but prints nothing
KEPT = {}             # tables of the long working-out by their number there, e.g. "Table 9", for the short body to print


def p(text, st=BODY):
    if not MUTE:
        story.append(Paragraph(text, st))


def h1(text):
    if not MUTE:
        story.append(CondPageBreak(112))          # a heading never sits alone at the foot of a page
        story.append(Paragraph(text, H1))


def h2(text, *following):
    if MUTE:
        return
    if not (story and getattr(story[-1], "style", None) is H1):          # straight after a section heading: already checked
        story.append(CondPageBreak(84))
    story.append(Paragraph(text, H2))
    story.extend(Paragraph(t, BODY) for t in following)


def figure(file, height, caption, *before, scale=1.0):
    if MUTE:
        return
    picture = Image(str(HERE / "figures" / file), width=WIDTH * scale, height=height * scale)
    picture.hAlign = "CENTER"
    story.append(KeepTogether(list(before) + [Spacer(1, 3), picture, Spacer(1, 5), Paragraph(caption, CAPC), Spacer(1, 2)]))


def table(rows, widths, caption=None):
    if MUTE:
        if caption:
            KEPT[" ".join(caption.split()[:2]).rstrip(".")] = (rows, widths)
        return
    data = [[Paragraph(str(c), HEAD) for c in rows[0]]] + [[Paragraph(str(c), CELL) for c in r] for r in rows[1:]]
    t = Table(data, colWidths=widths, hAlign="LEFT", repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), INK), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                           ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                           ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE]),
                           ("LINEBELOW", (0, -1), (-1, -1), 0.5, RULE)]))
    story.append(KeepTogether([t, Spacer(1, 5)] + ([Paragraph(caption, CAP)] if caption else [Spacer(1, 5)])))


def box(text):
    if MUTE:
        return
    t = Table([[Paragraph(text, BOX)]], colWidths=[WIDTH], hAlign="LEFT")
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), PALE), ("LEFTPADDING", (0, 0), (-1, -1), 10),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 10), ("TOPPADDING", (0, 0), (-1, -1), 8),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 8), ("LINEBEFORE", (0, 0), (0, -1), 2, TEAL)]))
    story.extend([t, Spacer(1, 9)])


def frame(canvas, doc):
    w, h = letter
    canvas.setFillColor(INK)
    canvas.setFont("ArialB", 9)
    canvas.drawString(52, h - 34, "RUN TIMER")
    canvas.setFont("Arial", 9)
    canvas.drawRightString(w - 52, h - 34, "CSE 518  /  Research project")
    canvas.setStrokeColor(RULE)
    canvas.line(52, h - 44, w - 52, h - 44)
    canvas.line(52, 42, w - 52, 42)
    canvas.drawString(52, 27, "Crossing memory for an automatic run timer")
    canvas.drawRightString(w - 52, 27, str(doc.page))
    if STUDY and STUDY["placeholder"]:
        canvas.setFillColor(RUST)
        canvas.setFont("ArialB", 8.5)
        canvas.drawCentredString(w / 2, h - 34, "DRAFT: the runner study values are placeholders")


def pct(x, digits=0):
    return f"{100 * x:.{digits}f}%"


def rare(block):
    return pct(block["stop_share_where_memory_is_5pct_or_less"])


def often(block):
    return pct(block["stop_share_where_memory_is_over_40pct"])


def link(url, label):
    return f'<link href="{url}" color="#186961"><u>{label}</u></link>'


def caught(name):
    r = RULES[name]
    return r["stops_caught"] / r["stops"]


def wrong(name):
    r = RULES[name]
    return r["passes_paused"] / r["passes"]


one, one_bd = D["One low reading"], D["One low reading, back-dated"]
arm, arm_bd = D["Armed by memory"], D["Armed by memory, back-dated"]
mine = D["Counted from arrival, armed by memory"]     # the timer the report argues for
gem0, gem1 = S["Gemma 27B, no memory"], S["Gemma 27B, with memory"]
rule_mem = S["Rule armed by memory"]
changed = S["how memory changed Gemma's answers"]
example_prompt = memory_test.prompt([3.0, 2.5, 0.5], (7, 31))
none = D["No automatic pause"]
med = lambda b: b["median_counted_s_per_stop"]          # the typical stop; the averages are the *_per_stop means
avg = lambda b: b["standing_counted_as_running_s_per_stop"]
hand_stop = HAND["counted_per_stop_s"]                   # by hand, the timer counts the seconds before the pause lands
MODELS = mem["part_c_language_models"]
NAMES = {"gemma3:27b": "Gemma 3 27B", "llama3.1:8b": "Llama 3.1 8B", "qwen2.5:14b": "Qwen 2.5 14B", "phi4:14b": "Phi-4 14B",
         "mistral-small:24b": "Mistral Small 24B"}
MODELS_ALL = mem["part_c_language_models_on_every_visit"]   # the same models, without memory, on every visit
EALL = mem["part_c_errors_on_every_visit"]
PLAIN = list(MODELS_ALL.values())
llm_med = sum(v["median_s"] for v in PLAIN) / len(PLAIN)
llm_avg = sum(v["mean_s"] for v in PLAIN) / len(PLAIN)
llm_best = min(MODELS_ALL.items(), key=lambda kv: kv[1]["median_s"])
LLMS = mem["part_c_seconds_lost_on_sample"]["Gemma 27B, no memory"]
LLMS_MEM = mem["part_c_seconds_lost_on_sample"]["Gemma 27B, with memory"]

MAP_ONLY = D["Counted from arrival, every mapped crossing"]      # the same timer with the map alone, no memory
ON_AVERAGE = ("still loses more than pausing by hand" if mine["standing_counted_as_running_s_per_stop"] > hand_stop + 0.3 else
              "loses less than pausing by hand" if mine["standing_counted_as_running_s_per_stop"] < hand_stop - 0.3 else
              "loses about the same as pausing by hand")
WHY_MORE = ", because it misses some stops altogether" if ON_AVERAGE.startswith("still") else ""
BASE = mem["part_a_memory_predicts_stops"]["everyone's earlier visits"]["base_stop_share"]      # share of tested visits that are stops
APP = json.loads((HERE.parent / "app-check.json").read_text())      # the app's rule against the bench, from check_app_engine.py
_MB = json.loads((HERE.parent / "map-benchmark.json").read_text())   # the benchmark on crossings taken from the map
_MEC = json.loads((HERE.parent / "map-engine-check.json").read_text())   # its own-memory row replayed through engine.js
_MBO, _MBL = _MB["rules"]["Crossing-memory pause, own memory"], _MB["at_crossings_the_runner_had_already_saved"]["Crossing-memory pause, own memory"]
APP_SAME = APP["saved"]["identical"] / APP["saved"]["visits"]
_w, _h = ImageReader(str(HERE / "figures" / "fig-app.png")).getSize()
APP_FIG = _h / _w                                                    # the picture of the app keeps its own shape
_study = ROOT / "evaluation" / "study" / "study-summary.json"          # from evaluation/study/study.py
STUDY = json.loads(_study.read_text()) if _study.exists() else None
HOLD = ' <font color="#A74322"><b>[placeholder]</b></font>' if STUDY and STUDY["placeholder"] else ""
_left = lambda c: f"{STUDY['wait_left_s'][c]['mean']:.1f} s"
# ---------------------------------------------------------------- title and abstract
p("The crossing-memory pause: a run timer that remembers the crossing", style("Georgia", 27, 32, 4))
p(f"Which way of pausing loses the least time at a red light? A comparison on public GPS recordings of {scan['runners']} runners",
  style("GeorgiaI", 13, 18, 12, TEAL))
p("Soumojit Dalui  ·  Stony Brook University  ·  CSE 518 Human–Computer Interaction", style("Arial", 9.5, 13, 12))
story.append(Paragraph("Abstract", H2))
p("A run timer keeps counting while the runner waits at a red light, so the wait ends up in the average run time. This project "
  "proposes a timer that remembers the crossings where previous runners have stopped, counts the wait from the moment "
  "the runner arrives there, and takes it back out. It runs as a web app on the phone and is tested on public recordings of "
  f"{scan['runs']:,} runs by {scan['runners']} runners. At a typical red-light stop of {none['median_stop_s']:.0f} s, a GPS "
  f"pause leaves {med(one):.0f} s on the clock and pausing by hand an estimated {hand_stop:.0f} s (keystroke-level model "
  f"and Fitts’ law). With crossings shared between runners, the crossing-memory pause leaves {med(mine):.0f} s at a typical "
  f"stop and {avg(mine)} s on average. With one runner’s own memory, as the app has it, it is ahead only at crossings "
  "already saved. Two parts of the rule were chosen on the same data."
  + (f" In a study with {STUDY['runners']} runners at one traffic light the app left {_left('app')} of the real wait on the "
     f"clock, against {_left('strava')} for Strava, {_left('nike')} for Nike Run Club and {_left('hand')} for pausing by hand.{HOLD}"
     if STUDY else " The results still need a test with runners."))
# the headline in four numbers
_BIG, _BIGT, _SMALL = style("Georgia", 23, 26, 2), style("Georgia", 23, 26, 2, TEAL), style("Arial", 8.6, 11.4, 0)
_strip = Table([[Paragraph(f"{none['median_stop_s']:.0f} s", _BIG), Paragraph(f"{med(one):.0f} s", _BIG),
                 Paragraph(f"{hand_stop:.0f} s", _BIG), Paragraph(f"{med(mine):.0f} s", _BIGT)],
                [Paragraph("timer left running", _SMALL), Paragraph("automatic GPS pause", _SMALL),
                 Paragraph("pausing by hand (estimate)", _SMALL), Paragraph("crossing-memory pause, crossings shared", _SMALL)]],
               colWidths=[WIDTH / 4] * 4, hAlign="LEFT")
_strip.setStyle(TableStyle([("BACKGROUND", (3, 0), (3, -1), PALE), ("LINEABOVE", (0, 0), (-1, 0), 0.8, INK),
                            ("LINEBELOW", (0, -1), (-1, -1), 0.5, RULE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                            ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, 0), 9),
                            ("TOPPADDING", (0, 1), (-1, 1), 0), ("BOTTOMPADDING", (0, 1), (-1, 1), 9)]))
story.extend([Spacer(1, 4), _strip, Spacer(1, 5),
              Paragraph(f"Seconds of a typical {none['median_stop_s']:.0f} s red-light wait that stay on the clock, on the recorded runs.", CAP)])
MUTE = True           # from here to the short report below, nothing is printed

# ---------------------------------------------------------------- introduction
h1("Introduction and motivation")
p("On a city run the timer has to stop at every red light. Pausing by hand means taking the phone out, finding the "
  "button and tapping it, then doing the same again on the far side of the road. Leaving the timer running adds the "
  "wait to the run, and the average pace no longer describes the running. Running apps offer automatic pause, but a "
  "pause that is decided a few seconds after the runner stops still counts those seconds as running.")
p("The idea tested here has three parts. <b>Memory.</b> A runner who repeats a route stops at the same places, so "
  "the timer keeps, for each crossing, how often earlier visits were stops. Memory is tied to the GPS position of "
  "the crossing. It only says that a stop is likely there. <b>Motion decides.</b> Whether the runner has actually "
  "stopped is read from the runner’s movement, never from memory. Where memory expects a stop the timer may act on "
  "the first sign of one, and elsewhere it waits for a second. <b>Back-dating.</b> Once a stop is confirmed, the "
  "pause starts from the moment the runner arrived, so the seconds spent deciding are given back.")
p("The main question is which way of pausing the timer loses the least time at a red light. Four ways are compared "
  "on the same stops: leaving the timer running, pausing by hand, a plain automatic pause from GPS, and the timer "
  "described above. The answer is given at the end of the validation, after four supporting questions.")
p("<b>Q1.</b> Does memory of a crossing tell where a runner is likely to stop, for the same "
  "runner and for other runners? <b>Q2.</b> Does arming the detector by memory improve the pause decision? "
  "<b>Q3.</b> Does back-dating cut the waiting time that is counted as running? <b>Q4.</b> Does a language model "
  "given the same readings and memory decide better than a fixed rule?")
p("No participants were recruited. The evaluation replays public recordings of real runs. The cost of pausing by "
  "hand, which is what the timer replaces and what every mistake falls back on, is estimated with the keystroke-level "
  "model [9, 10] and Fitts’ law [3, 4]. Figure 1 shows the main result for memory.")
figure("fig1-memory.png", WIDTH * 2.85 / 7.0,
       "Figure 1. What memory said against what happened at signalized crossings. Bars give the share of visits "
       "that were stops, grouped by the share of earlier visits to that crossing that were stops. A runner’s own "
       "history separates crossings clearly. Other runners’ history separates them less.")

# ---------------------------------------------------------------- related work
h1("Related work")
p("<b>Automatic pause.</b> Strava’s help pages describe an automatic pause for runs that stops the recording when "
  "the runner is at rest [5]. This project asks what a memory of places adds to such a pause, and measures it on "
  "recordings that are independent of any one app’s pause logic.")
p("<b>What exists already.</b> Each part of the timer proposed here, the crossing-memory pause, has been done "
  "separately. Strava reports a moving time that it calculates from an activity’s GPS locations, distance and speed "
  "[15], so standing time can be taken out after the run. Zourlidou, Sester and Hu [16] and Vlachogiannis, Moura and "
  "Macfarlane [17] learn which intersections have traffic lights or stop signs from crowdsourced GPS tracks of "
  "vehicles, for map making. Liao, Fox and Kautz use the place a person is in to help label what the person is doing "
  "[18]. I found no running app, paper or patent that uses remembered stops at a crossing to decide when a run timer "
  "pauses, or that counts the wait from the runner’s arrival. That search was short, so the claim is a new "
  "combination to my knowledge and not a new algorithm, and the gain measured for the memory part is fewer wrong "
  "pauses.")
p("<b>Recordings.</b> The FitRec project released workout records collected from the Endomondo app, with GPS "
  "tracks, timestamps and sport type for 1,104 users [1]. It was built for fitness recommendation. Its many "
  "runners on shared streets make it usable for studying stops at crossings.")
p("<b>Language models on sensor data.</b> Ji et al. report that GPT-4 can name human activities from raw inertial "
  "readings without examples [6]. That work labels a whole window after the fact. A timer needs a decision at "
  "every reading and is judged on each one.")
p("<b>Cost of acting by hand.</b> The keystroke-level model predicts how long a practised user needs for a task "
  "by adding up a time for each step [9]. Holleis et al. extended it to mobile phones and measured, among other "
  "steps, how long people take to get a phone out and ready [10]. Fitts’ law predicts the movement time to a "
  "target from its distance and width [3], and MacKenzie’s Shannon formulation is the common form in HCI [4]. "
  "Ljubić, Glavinić and Kukec fitted it to finger pointing on phones [2], and their one-thumb portrait "
  "coefficients are used here for each tap.")

# ---------------------------------------------------------------- technical part
h1("The crossing-memory timer and its test bench")
p("The system built for this project has two parts. The first is a run timer, a web app that runs the "
  "crossing-memory pause on a phone’s GPS. The second is an evaluation bench that tests the same rule on public "
  "runs: it finds crossings, builds the memory each visit would have had, replays the pause decision and scores it. "
  "Figure 2 shows the flow of the bench. Two scripts, scan.py and memory_test.py, produce every number in the "
  "validation. The bench is described first, because the rule was chosen there; the app follows.")
figure("fig2-pipeline.png", WIDTH * 1.75 / 7.0,
       "Figure 2. From public runs to scored pause decisions. Memory for a visit uses earlier days only.")

h2("Runs",
   "The source is the raw FitRec file of 253,020 workouts [1]. Each workout has 500 GPS points with timestamps. "
   "The scan keeps workouts tagged as runs that have a point at least every 12 s on median, at least 1 km of path "
   f"and an average speed between 1.5 and 6.5 m/s. That leaves {scan['runs']:,} runs by {scan['runners']} runners, "
   "with a point about every 7 s. There is no accelerometer signal in this data.")
h2("Stops and crossings",
   "A stop is three or more consecutive points within 12 m that last 12 to 300 s, or two points within 12 m that "
   "are at least 20 s apart, which is what a paused recording looks like. The runner must have been running at "
   "2 m/s or faster in the 45 s before and after. Stops within 30 m of each other form one place, and a place is "
   f"kept when at least three different runs stopped there: {scan['places_with_repeat_stops']:,} places.")
p("Any other run whose track comes within 15 m of a place has visited it. The visit is a <b>pass</b> when the "
  "runner was moving at 2 m/s or faster around the closest point and a <b>slow pass</b> otherwise. Places were "
  "checked against OpenStreetMap [7]. A place is a signalized crossing when a traffic-signal node, or a crossing "
  "tagged with signals, lies within 35 m. The map marks a crossing on the road’s centre line and a runner waits at "
  "the kerb, so the 35 m allows for the width of a junction as well as for GPS error. A tolerance that follows the "
  "width of each road would be better, but OpenStreetMap rarely records one: in central Copenhagen, taken as an "
  "example, 8% of mapped roads carry a width and half carry a lane count. The typical distance to the mapped signal "
  f"is {MAP_MEDIAN:.0f} m, and nine places in ten are within {MAP_P90:.0f} m. That gives {scan['signalized']} signalized crossings. "
  f"{scan['signalized_by_runners_seen']['5']} of them were visited by five or more runners and "
  f"{scan['signalized_by_runners_seen']['20']} by twenty or more. The busiest is on Rosenørns Allé in Copenhagen: "
  f"{top_runners} runners, {top_stopped} of whom stopped there at least once on {top_stops} runs, while "
  f"{top_only_passed} only ever ran through. The typical stop there lasted {top['median_stop_s']:g} s.")
h2("Memory",
   "Memory for a visit is what earlier visits to that crossing did: how many there were and how many were stops. Only "
   "visits on earlier days count. A crossing is <b>remembered as a stop</b> once at least one earlier visit to it was "
   "a stop. No minimum number of visits and no share threshold is used. A place enters memory in the way comMotion "
   "learned its user’s places, from repeated GPS evidence at the same spot [14]; here it is saved when a "
   "runner stops where the map shows a signalized crossing [7]. A visit is tested once the crossing has at least "
   f"{K['min_history']} earlier visit, so that there is a memory to consult. To see how much such a memory can tell, "
   "four versions of the stop share are compared: the runner’s own "
   "earlier visits, everyone’s, other runners’ only, and other runners’ only on the runner’s first visit to that "
   "crossing. The last one is the case of a newcomer helped by other people’s history.")
p("Two precautions keep the test fair. A crossing is on the list because runs stopped there, so each runner is "
  "tested only at crossings that would be on the list from other runners’ stops alone (at least three). The "
  "runner’s own behaviour then never decides which crossings are tested. The source also contains some workouts "
  "twice, and those repeats are removed.")
h2("Pause rules and back-dating",
   f"Motion is the runner’s GPS speed between consecutive points. A reading is low when it is below "
   f"{K['slow_mps']:g} m/s. Four rules are replayed. One always waits for two low readings in a row. One always "
   f"pauses on the first low reading. The third is <b>armed by memory</b>: it pauses on the first low reading "
   "at crossings remembered as a stop, and waits for two elsewhere. The "
   "fourth is a control that arms the same share of visits at random.")
SPEEDS = mem["part_b_speed_readings"]
SAVE = D["Two low readings, back-dated"]["standing_counted_as_running_s_per_stop"] - D["One low reading, back-dated"]["standing_counted_as_running_s_per_stop"]
COST = (D["One low reading, back-dated"]["running_removed_s_per_100_passes"] - D["Two low readings, back-dated"]["running_removed_s_per_100_passes"]) / 100
p(f"<b>Why {K['slow_mps']:g} m/s.</b> A comfortable adult walk is about 1.3 to 1.5 m/s [11], and people change from "
  f"walking to running at about 2 m/s [12], so a reading below {K['slow_mps']:g} m/s is slower than a walk and cannot be "
  f"running. The data agrees. Of {SPEEDS['running through']['readings']:,} readings from runners passing a crossing, "
  f"{pct(SPEEDS['running through']['share_2_mps_or_more'])} were 2 m/s or more and "
  f"{pct(SPEEDS['running through']['share_under_slow'], 1)} were below {K['slow_mps']:g} m/s; of "
  f"{SPEEDS['stopped']['readings']:,} readings taken during a stop, {pct(SPEEDS['stopped']['share_under_slow'])} were "
  f"below {K['slow_mps']:g} m/s.")
p(f"<b>Why one earlier stop is enough.</b> Signal detection theory places a decision threshold by how common the "
  f"event is and what each kind of mistake costs [13]. Horvitz makes the same argument in HCI for interfaces that act "
  f"on the user’s behalf: an automatic action should be taken only when its expected value is greater than that of "
  f"doing nothing [19]. Here, acting on the first low reading saves {SAVE:.1f} s at a real stop "
  f"and wrongly removes {COST:.2f} s at a run-through, so it pays whenever the chance of a stop is above "
  f"{pct(COST / (COST + SAVE))}. Over all tested visits {pct(BASE, 1)} "
  "are stops, which is already above that, so a share threshold would add a number to justify without changing "
  "which way the decision goes. One recorded stop at a mapped crossing is therefore taken as enough. Earlier "
  "place-learning work chose its thresholds by examining its own GPS recordings [20]; Figure 6 in the validation "
  "shows what a share threshold would have done here.")
p(f"<b>The timer that counts from arrival.</b> The final timer uses the place as well as the speed. At a crossing "
  f"remembered as a stop, a wait count starts at the first GPS point within {K['zone_m']} m of the crossing, whatever "
  "the speed. If a later reading is low, the count is kept and the whole time since arrival is taken out; if the "
  f"runner moves on without a low reading, the count is dropped and starts again from where the runner is. The count ends when the runner is more than "
  f"{K['hold_m']} m from the point of arrival. The two distances are the ones the scan already uses for a place and "
  "for standing still. Two further rules were added after the first evaluation, from the stops that version missed "
  "(see the validation). A low reading that comes just as the runner has drifted more than "
  f"{K['hold_m']} m from the point of arrival still pauses the timer, counted from the reading before it. And a saved crossing is the "
  "spot where the runner stopped together with every signal of that junction on the map, so it is recognised from any corner. "
  "At crossings not remembered as stops it waits for two low readings, back-dated, and resumes "
  "at the first reading that is not low. Figure 3 shows the whole timer. The "
  "back-dated rules described next were its earlier form and remain in the validation as supporting tests.")
figure("fig-model.png", WIDTH * 754 / 1260,
       "Figure 3. How the crossing-memory pause works. Inputs are on the left, what they show is in the middle, and "
       "the timer’s states and decisions are on the right. Thin arrows carry data; thick arrows are changes of the "
       "timer’s state. While paused, the timer checks every new GPS point before it resumes.")
p("Without back-dating, a pause runs from the reading that confirmed it to the reading that showed movement again. "
  "With <b>back-dating</b>, it runs from the start of the first low reading to the start of the first moving one. "
  "The decision takes just as long, but the time spent deciding is no longer charged to the run.")
h2("The run timer app",
   "The rule is built as a working run timer in the folder timer/ of the repository. It is a web app in plain HTML "
   "and JavaScript with no build step, so it opens in a phone’s browser. The rule itself is one file, engine.js, a "
   "function that takes one GPS reading at a time and returns the timer’s state. It has no screen and no network, "
   "so the app and the checks run the very same code. The rest of the app feeds it positions from the device, one "
   f"reading every 6 s, which is the spacing the rule was tested at, and shows the result: the time with the waits "
   "taken off, the pace, the distance and the seconds of waiting removed. A street map from OpenStreetMap shows the "
   "runner’s position and route, each saved crossing with its 30 m circle and the signal the map gave for it, and, "
   "where the timer paused, the seconds it took off.")
p("The screen has three views. <b>Run</b> is the map, the clock and one button; a run from GPS ends only on a long "
  "press. <b>Demo</b> holds the replays and a run of one’s own. <b>Why</b> shows what the timer sees, a log of its "
  "decisions and the saved crossings. There is no pausing by hand in the app: the timer alone decides. The runner can overrule it: "
  "while the timer is paused, or has just let a stop count, one button does so: “not a crossing” puts the "
  "seconds back, and “this is a crossing” takes the wait off and saves the place. Memory keeps, for each crossing, "
  "the stops, the run-throughs and the day it was last seen, and one crossing can be forgotten on its own.")
_FD = _MB["fading"]
p(f"<b>Fading.</b> A saved crossing stops being used while the timer paused on fewer than {pct(_FD['break_even_share_of_visits_with_a_pause'], 1)} of the "
  f"runner’s last {_FD['judged_on_visits']} visits to it. A faded crossing is handled like a place that is not saved, so the line comes from "
  "comparing the two on the map benchmark described later, at crossings a runner’s timer had already saved: counting from "
  f"arrival saves {_FD['saved_s_per_stop']} s at a real stop and wrongly removes {_FD['wrongly_removed_s_per_run_through']} s more at a run-through, so it "
  f"pays where more than {pct(_FD['break_even_share_of_stops'], 1)} of visits are real stops. The app cannot see real stops, only its own pauses, and "
  f"the timer pauses at {pct(_FD['timer_paused_at_stops'])} of real stops and {pct(_FD['timer_paused_at_run_throughs'], 1)} of run-throughs, which turns that "
  f"line into {pct(_FD['break_even_share_of_visits_with_a_pause'], 1)} of visits with a pause. {_FD['judged_on_visits']} is the fewest visits at which a single "
  "pause falls below it. Only the latest visits count, so a crossing whose lights have gone fades within that many "
  "run-throughs, however often the runner stopped there before. It stays in memory, marked as not used, and is used again "
  "once the share is back above the line. These figures are fitted to the benchmark’s own visits, so they are a setting and "
  "not a validated result: the fading rule runs in the app only and was not part of the evaluation.")
p("A pause in the app needs readings behind it. If no GPS reading arrives for 12 s during a pause, the clock counts on "
  "and the screen says so. If the next reading shows the runner still at the crossing, that time is taken off after "
  "all; if not, the wait ends at the last reading that showed them there. A reading that comes after such a gap counts "
  "as slow only if the runner is also within 12 m of the last position, since an average speed over a gap says little.")
p("The screen also shows what the timer sees at each reading, in the three questions of Figure 3: is this a saved "
  "crossing, is this reading slow, have I moved away, and what the timer will do next. A runner would not need "
  "this; it is there so that the rule can be watched. When the runner stops at a place that is not in memory, the "
  f"app asks OpenStreetMap, through the Overpass service, whether a traffic signal or a signalized crossing lies "
  "within 35 m. If so, the timer pauses, counted from the first slow reading, and the position is saved. If not, the "
  "timer keeps running and nothing is taken off: the app pauses only at crossings. Saved crossings are kept on the device, in the browser’s own storage, "
  "and apart from that one position, and the request for the map of the area on screen, nothing leaves the phone.")
figure("fig-app.png", WIDTH * APP_FIG,
       "Figure 4. The app on a laptop during the second replay, on a later visit to a crossing it saved on the first. "
       "Left: the map with the runner’s position, the route, the saved crossing with its 30 m circle and a ring on the "
       "traffic lights the map gave; over it the clock, paused, with the button that overrules the timer. Right: the "
       "Demo view with the replays and the speed line of a run of one’s own.",
       Paragraph("Three replays are built in, so that the timer can be watched without going for a run. They feed the "
                 "app made-up runs along a real road at Stony Brook University, past a signalized junction on it: a first visit, where "
                 "on the second slow reading the app asks the map, pauses and saves the crossing; a later visit, "
                 "where it counts from the arrival and pauses on the first slow reading; and a run-through on green, "
                 "where the count is dropped. Figure 4 shows the second.", BODY))
p("A run can also be made by hand. The start and the end are placed on the map, and the way between them follows the "
  "streets, from OpenStreetMap’s walking-route service. Under the map is a line graph of the runner’s speed over the "
  "run. Each point on the line sets the speed from there on: dragging a point up makes the runner faster after it, "
  "dragging it to zero makes the runner stand still, and touching the line adds a point. Marks on the graph show when "
  "the runner reaches a signal or a saved crossing. The positions that follow from the line go to the timer as a "
  "phone’s GPS would, the line ahead of the runner can still be changed while the run plays, and a band on the graph "
  "shows where the timer was paused. This lets any case be tried: a stop at a new crossing, a second visit, a slow "
  "jog through a saved crossing, or a stop where the map shows no signal, which leaves the timer running.")
h2("Gemma 3",
   "The 27B model [8] makes the same decision from the last three speed readings in a fixed prompt, once without "
   "memory and once with the crossing’s history. It ran zero-shot through Ollama at temperature 0 with seed "
   f"{K['seed']}. No examples were given and no weights were changed. Four more models were run in the same way: "
   "Llama 3.1 8B, Qwen 2.5 14B, Phi-4 14B and Mistral Small 24B. The first RUN or PAUSE in a reply is taken as the answer, "
   "and a reply with neither counts as RUN. This is the prompt with memory:")
box(example_prompt)
p(f"Gemma was asked on a fixed sample of {mem['part_c_sample']['visits']} visits: {gem1['all']['stops']} stops, "
  f"{gem1['all']['passes']} passes and {gem1['all']['slow_passes']} slow passes, half at stop-heavy crossings "
  f"(memory {pct(K['stop_heavy'])} or more) and half at pass-heavy ones ({pct(K['pass_heavy'])} or less). That is "
  f"{mem['part_c_sample']['distinct_prompts']:,} distinct prompts. Every prompt and answer is archived, and no "
  "reply was anything other than RUN or PAUSE. The 4B model was left out because in an earlier test it answered "
  "RUN to every prompt. Without memory a prompt holds only the last three speeds, rounded to half a metre per second, so "
  f"{PLAIN[0]['distinct_prompts']:,} distinct prompts cover every one of the {POP['visits']:,} visits. All five models were "
  "therefore also scored without memory on every visit, and those are the figures in the main comparison.")
h2("Scoring",
   "A stop is caught when the method pauses during it. A pass is wrongly paused when the method pauses within "
   "about 20 s of the closest approach. Slow passes are reported separately, because a runner who slows without "
   "standing still is neither case. For time, the replay adds up the seconds of standing that were still counted "
   "as running and the seconds of running that a pause wrongly removed.")
h2("What pausing by hand costs",
   "The alternative to an automatic pause is to pause by hand, and every missed stop or wrong pause sends the "
   "runner back to it. Its cost is estimated with the keystroke-level model [9]. The times for taking the phone "
   "out and for finding the button are from the phone version of the model [10]. Each tap is a Fitts’ law movement "
   "[3, 4] with the coefficients of [2]. Reaching a 10 mm button from 30 mm away is 2 bits:")
p("T = 62.49 + 63 × log<sub>2</sub>(1 + D / W) = 62.49 + 63 × 2 = 188.49 ms per tap", style("ArialB", 11.5, 18, 8, TEAL))
table([["Step", "Time", "Source"],
       ["Take the phone out and get it ready (Initial Act)", f"{HAND['initial_act_s']} s",
        "Holleis et al. [10], median when the user starts the action; quartiles 3.98 and 7.51 s"],
       ["Tap to unlock", f"{HAND['unlock_tap_s']:.2f} s", "Fitts’ law [2–4]; the unlock itself is an assumption"],
       ["Find the pause button (Mental Act)", f"{HAND['mental_act_s']} s", "Holleis et al. [10], standard value"],
       ["Tap pause", f"{HAND['pause_tap_s']:.2f} s", "Fitts’ law [2–4]"],
       ["One pause by hand", f"{HAND['one_pause_by_hand_s']} s", "Sum"]],
      [226, 52, 230], "Table 1. Keystroke-level estimate of one pause by hand.")
p(f"A stop needs two such actions, one to pause and one to resume: {HAND['handling_per_stop_phone_pocketed_s']} s of "
  f"handling if the phone goes back in the pocket while waiting, or {HAND['handling_per_stop_phone_in_hand_s']} s if "
  "it stays in the hand. Each missed stop and each wrong pause of an automatic method is charged one hand action. "
  "Three limits apply. The Initial Act was measured in 2007 on people taking phones out of pockets and bags to "
  "make calls, not on runners. The paper has no step for unlocking, which is priced here as one tap. And the "
  "paper’s text and table attach its two Initial Act medians, 5.32 s and 3.89 s, to opposite cases; the text is "
  "followed here.")

h1("Validation")


def a_row(name, block):
    return [name, f"{block['visits']:,}", f"{block['stops']:,}", f"{block['auc']:.2f}", rare(block), often(block)]


# ---------------------------------------------------------------- validation
h2("Q1: does memory tell where a runner might stop?",
   "Table 2 scores each kind of memory against what happened. AUC is the chance that a visit that was a stop had "
   "a higher memory value than a visit that was not; 0.5 is no better than guessing.")
table([["Memory built from", "Visits", "Stops", "AUC", "Stops where memory is 5% or less", "Where memory is over 40%"],
       a_row("The runner’s own earlier visits", OWN), a_row("Everyone’s earlier visits", ALL),
       a_row("Other runners’ earlier visits", OTHER), a_row("Other runners’ visits, runner’s first time", FIRST)],
      [170, 48, 44, 40, 106, 100], "Table 2. Memory against outcome at signalized crossings.")
times = round(OWN["stop_share_where_memory_is_over_40pct"] / OWN["stop_share_where_memory_is_5pct_or_less"])
p(f"A runner’s own history is a good guide: stops are about {times} times as common where it says they are frequent "
  f"({often(OWN)}) as where it says they are rare ({rare(OWN)}). Other runners’ history "
  f"carries less ({often(OTHER)} against {rare(OTHER)}). For a newcomer only the most "
  f"stop-heavy crossings stand out, and with {FIRST['stops']} stops that estimate is rough. Stopping at a crossing "
  "is partly a habit of the runner and only partly a property of the place. Arming the detector wherever a stop has "
  f"been recorded before arms {pct(ALL['armed_at_memory']['visits_armed_share'])} of visits and "
  f"covers {pct(ALL['armed_at_memory']['stops_covered_share'])} of the stops.")


def rule_row(shown, name):
    r = RULES[name]
    return [shown, f"{r['stops_caught']} of {r['stops']} ({pct(caught(name))})",
            f"{r['passes_paused']:,} of {r['passes']:,} ({pct(wrong(name), 1)})",
            f"{r['slow_passes_paused']} of {r['slow_passes']:,}"]


h2("Q2: does memory improve the pause decision?",
   f"Table 3 replays the four rules on all {POP['visits']:,} eligible visits.")
table([["Rule", "Stops caught", "Passes wrongly paused", "Slow passes paused"],
       rule_row("Always two low readings", "Rule, two low readings"),
       rule_row("Always one low reading", "Rule, one low reading"),
       rule_row("Armed by memory", "Rule armed by memory"),
       rule_row("Armed at random (control)", "Rule armed at random")],
      [150, 120, 138, 100], "Table 3. Pause decisions from GPS speed, without back-dating.")
p(f"Waiting for two low readings is safe and misses more than half of the stops. Pausing on the first low reading "
  f"catches almost all of them and wrongly pauses {pct(wrong('Rule, one low reading'), 1)} of run-throughs. Armed "
  f"by memory, the rule catches {pct(caught('Rule armed by memory'))} of stops with "
  f"{pct(wrong('Rule armed by memory'), 1)} wrong pauses. The control that arms the same share of visits at random "
  f"catches {pct(caught('Rule armed at random'))} with {pct(wrong('Rule armed at random'), 1)}. Memory puts the "
  "quick decisions where the stops are.")

figure("fig3-waiting.png", WIDTH * 2.9 / 7.0,
       "Figure 5. Waiting time still counted as running, per stop, and running time wrongly removed on "
       "run-throughs. Back-dated rules are the dark and red bars.",
       Paragraph("Q3: does back-dating cut the waiting time?", H2),
       Paragraph(f"The {RULES['Rule, one low reading']['stops']} stops last {one['standing_s_per_stop']} s on "
                 "average. Figure 5 shows how much of that each rule still counts as running.", BODY))


def d_row(shown, name):
    b = D[name]
    return [shown, f"{b['standing_counted_as_running_s_per_stop']} s", f"{b['running_removed_s_per_100_passes']:.0f} s",
            f"{b['timer_error_s_per_100_visits']:.0f} s"]


table([["Rule", "Waiting still counted, per stop", "Running wrongly removed, per 100 passes",
        "Timer error, per 100 visits"],
       d_row("No automatic pause", "No automatic pause"), d_row("One low reading", "One low reading"),
       d_row("One low reading, back-dated", "One low reading, back-dated"),
       d_row("Armed by memory", "Armed by memory"), d_row("Armed by memory, back-dated", "Armed by memory, back-dated"),
       d_row("Counted from arrival, armed by memory", "Counted from arrival, armed by memory")],
      [158, 110, 130, 110], "Table 4. Time error of the timer. The last column adds waiting counted and running removed.")
p(f"Back-dating is what cuts the time. For the quickest rule it reduces the waiting counted from "
  f"{one['standing_counted_as_running_s_per_stop']} s to {one_bd['standing_counted_as_running_s_per_stop']} s per "
  f"stop, and it roughly halves the total timer error. Memory changes where the remaining error falls. Armed by "
  f"memory and back-dated, the timer wrongly removes {arm_bd['running_removed_s_per_100_passes']:.0f} s of running "
  f"per 100 run-throughs against {one_bd['running_removed_s_per_100_passes']:.0f} s for the always-quick rule, and "
  f"it leaves {arm_bd['standing_counted_as_running_s_per_stop']} s of each stop counted against "
  f"{one_bd['standing_counted_as_running_s_per_stop']} s. Their totals are equal. Which is better depends on "
  "whether the runner minds lost running time more than counted waiting time.")

SWEEP = mem["part_d_threshold_sweep_back_dated"]
flat = [b for b in SWEEP if b["arm_at"] <= 0.12]
best = min(SWEEP, key=lambda b: b["timer_error_s_per_100_visits"])
figure("fig4-threshold.png", WIDTH * 2.6 / 7.0,
       "Figure 6. What a share threshold would do, for the back-dated timer. At 0% every crossing is armed, which is "
       "the always-quick rule. The dashed line is the timer with no crossing armed.",
       Paragraph("The timer does not use a share threshold. Figure 6 shows what one would do: as the threshold rises, "
                 "fewer crossings are armed, more of each wait stays counted and less running is wrongly removed.", BODY))
p(f"The total timer error stays between {min(b['timer_error_s_per_100_visits'] for b in flat):.0f} and "
  f"{max(b['timer_error_s_per_100_visits'] for b in flat):.0f} s per 100 visits for every threshold up to 12%, and "
  f"rises above that, to {SWEEP[-1]['timer_error_s_per_100_visits']:.0f} s at "
  f"{pct(SWEEP[-1]['arm_at'])}. So a threshold in that range chooses which error the runner gets and not how much. "
  "That is the reason for not using one: it would be a number to defend without lowering the total error.")

figure("fig5-gemma.png", WIDTH * 2.25 / 7.0,
       f"Figure 7. Gemma 3 27B and the fixed rules on the same {mem['part_c_sample']['visits']} visits.",
       Paragraph("Q4: does a language model decide better?", H2),
       Paragraph("Figure 7 compares Gemma 3 27B with the rules on the sample.", BODY))
p(f"Gemma caught {gem0['all']['stops_caught']} of {gem0['all']['stops']} stops without memory and "
  f"{gem1['all']['stops_caught']} with it. At stop-heavy crossings memory raised its catches from "
  f"{gem0['stop-heavy memory']['stops_caught']} to {gem1['stop-heavy memory']['stops_caught']} of "
  f"{gem1['stop-heavy memory']['stops']}, and at pass-heavy ones from {gem0['pass-heavy memory']['stops_caught']} to "
  f"{gem1['pass-heavy memory']['stops_caught']}. It never paused while the two latest readings were fast, so it "
  "treated memory as a hint and not as a vote. It was, however, far more reluctant to pause than the rules: it "
  "often answered RUN after two low readings in a row. The memory-armed rule caught "
  f"{rule_mem['all']['stops_caught']} of the same {rule_mem['all']['stops']} stops.")
SHORT = {   # one-line row labels, so Table 5 stays on the page with its section
    "Share of stops caught: armed by memory vs armed at random": "Stops caught: memory vs random arming",
    "Seconds lost per stop: plain GPS pause vs back-dated on every low reading": "Seconds lost: GPS pause vs back-dated",
    "Seconds lost per stop: plain GPS pause vs back-dated, armed by memory": "Seconds lost: GPS pause vs back-dated, armed",
    "Share of run-throughs wrongly paused: every low reading vs armed by memory": "Wrong pauses: every low reading vs armed",
    "Seconds lost per stop: plain GPS pause vs counted from arrival, armed by memory": "Seconds lost: GPS pause vs from arrival",
    "Share of run-throughs wrongly paused: every low reading vs counted from arrival": "Wrong pauses: every low reading vs from arrival",
}


def test_row(x):
    show = (lambda v: pct(v, 1)) if x["unit"] == "share" else (lambda v: f"{v:.1f} s")
    return [SHORT.get(x["comparison"], x["comparison"]), show(x["mean_a"]), show(x["mean_b"]), x["runners"],
            f"t({x['df']}) = {x['t']}",
            "< 0.001" if x["p"] < 0.001 else f"{x['p']:.3f}"]


h2("Are the differences significant?",
   "Table 5 gives paired t-tests with the runner as the subject. Each runner contributes one mean per method, over "
   "that runner’s stops or run-throughs, so repeated visits by one runner do not count as separate evidence. Arming "
   "at random is taken in expectation. The null hypothesis in each row is that the two methods do not differ.")
table([["Comparison", "First", "Second", "Runners", "t", "p"]] + [test_row(x) for x in TESTS],
      [212, 52, 52, 58, 80, 54],
      "Table 5. Paired t-tests across runners. “Armed” is armed by memory; seconds lost are per stop. Runner means "
      "weight every runner equally, so they differ slightly from the per-visit figures.")
_tests = mem["part_e_paired_t_tests_across_runners"]
_weak = [x for x in _tests if x["p"] >= 0.001]
assert max(x["p"] for x in _tests) < 0.01
p(("All six differences are significant at p &lt; 0.001" if not _weak else
   f"All six differences are significant at p &lt; 0.01, and {len(_tests) - len(_weak)} of them at p &lt; 0.001")
  + ": memory catches more stops than random arming, back-dating "
  "loses fewer seconds than a plain GPS pause with or without memory, and arming by memory pauses fewer "
  "run-throughs wrongly than acting on every low reading."
  + (" The weaker ones are the comparisons that depend on which crossings are armed, because under the one-stop rule "
     "most crossings are armed and the armed and unarmed groups differ less." if _weak else ""))

h2("Against pausing by hand",
   f"A runner who pauses by hand taps pause about {HAND['one_pause_by_hand_s']:.0f} s after stopping, so about that "
   f"much of each wait is still counted, and the stop costs {HAND['handling_per_stop_phone_pocketed_s']} s of handling. "
   f"The back-dated automatic rules leave {one_bd['standing_counted_as_running_s_per_stop']} to "
   f"{arm_bd['standing_counted_as_running_s_per_stop']} s of the wait counted and need no handling at all.")
p(f"An automatic method only pays off if it rarely needs correcting. At {HAND['one_pause_by_hand_s']} s per "
  f"correction, the {gem1['all']['stops'] + gem1['all']['passes']} stops and passes of the sample cost "
  f"{S['Rule, one low reading']['all']['hand_corrections_s']:.0f} s of handling for the one-reading rule, "
  f"{rule_mem['all']['hand_corrections_s']:.0f} s for the memory-armed rule, "
  f"{S['Rule, two low readings']['all']['hand_corrections_s']:.0f} s for the two-reading rule and "
  f"{gem1['all']['hand_corrections_s']:.0f} s for Gemma with memory. Pausing every one of the "
  f"{gem1['all']['stops']} stops by hand would cost {gem1['all']['stops'] * 2 * HAND['one_pause_by_hand_s']:,.0f} s. "
  "Missed stops dominate every automatic total.")

h2("The main comparison: ways of pausing",
   "Table 6 puts the ways of pausing side by side. The plain GPS pause is the rule that pauses on a low reading without "
   "back-dating. The crossing-memory pause is the rule armed by memory with the wait counted from the runner’s arrival and taken back out. "
   "Here its memory is pooled from every runner’s earlier visits; one runner’s own memory is tested further on. The typical stop is the "
   "median over the stops; the average is the mean.")
table([["Way of pausing", "Lost at a typical stop", "Lost on average"],
       ["Timer left running", f"{med(none):.0f} s", f"{avg(none)} s"],
       ["Language model decides (average of five)", f"{llm_med:.0f} s", f"{llm_avg:.1f} s"],
       ["Plain automatic pause from GPS", f"{med(one):.0f} s", f"{avg(one)} s"],
       ["Pausing and resuming by hand (estimated)", f"{hand_stop:.0f} s", f"{hand_stop} s"],
       ["Crossing-memory pause, pooled memory (counted from arrival)", f"{med(mine):.0f} s", f"{avg(mine)} s"],
       ["Earlier form: first low reading, back-dated", f"{med(arm_bd):.0f} s", f"{avg(arm_bd)} s"],
       ["Back-dated on every low reading, no memory", f"{med(one_bd):.0f} s", f"{avg(one_bd)} s"]],
      [258, 125, 125],
      f"Table 6. Seconds of a stop still counted as running, for a typical stop of {none['median_stop_s']:.0f} s and on "
      f"average ({avg(none)} s). The by-hand row is the time for one pause from Table 1, which the timer counts before the pause lands.")
figure("fig7-main.png", WIDTH * 3.5 / 7.0,
       "Figure 8. The main comparison, with the crossing-memory pause given the pooled memory. Left: seconds of the wait still counted at each stop, for every way of pausing. "
       "Right: the share of stops each way missed and the share of run-throughs it paused by mistake. Pausing by hand "
       "is not in the right-hand chart because its mistakes were not measured.")
p(f"A plain GPS pause loses more than pausing by hand, {med(one):.0f} s against {hand_stop:.0f} s, because it "
  "needs about two readings to notice a stop: the reading in which the runner arrives still looks like movement, and "
  f"the next one confirms it. Gemma 3 27B deciding from the last three speeds loses {MODELS_ALL['gemma3:27b']['median_s']:.0f} s of a "
  "typical stop, because it keeps answering RUN after the runner has stopped. Given the crossing’s memory as well, on "
  f"the sample of {LLMS['stops']} stops, it loses {LLMS_MEM['median_s']} s against {LLMS['median_s']:.0f} s without. The crossing-memory pause loses {med(mine):.0f} s at a typical stop. Acting on "
  f"every low reading without memory loses {med(one_bd):.0f} s at a typical stop, and {avg(one_bd)} s on average, so much "
  f"of the gain over a plain pause is the effect of back-dating. Counting from arrival at a saved crossing leaves {avg(mine)} s on "
  f"average, and it lowers the cost on run-throughs: the "
  f"real running wrongly removed falls from {one_bd['running_removed_s_per_100_passes']} to "
  f"{mine['running_removed_s_per_100_passes']} s per 100 run-throughs, and the share of run-throughs wrongly paused from "
  f"{pct(one_bd['passes_paused'] / one_bd['passes'], 1)} to {pct(mine['passes_paused'] / mine['passes'], 1)} "
  "(Tables 4 and 5). The averages are higher than the typical stop because some stops are never paused before the runner "
  f"leaves, and those lose the whole wait: {one['stops_not_paused_during_the_wait']} of "
  f"{RULES['Rule armed by memory']['stops']} for the plain GPS pause and "
  f"{mine['stops_not_paused_during_the_wait']} for the timer with memory. The timer wrongly pauses "
  f"{pct(mine['passes_paused'] / mine['passes'], 1)} of run-throughs. On the average the timer ({avg(mine)} s) "
  f"{ON_AVERAGE} ({hand_stop} s). Counting from arrival at every mapped crossing, with no memory at all, leaves "
  f"{avg(MAP_ONLY)} s on average and wrongly pauses {pct(MAP_ONLY['passes_paused'] / MAP_ONLY['passes'], 1)} of "
  f"run-throughs, so in this test memory adds only the cut in wrong pauses. The hand estimate assumes the runner pauses at every stop; how often a "
  "runner forgets to pause, or pauses by accident, was not measured, and pausing by hand means handling the phone at "
  "every stop.")
table([["Language model, no memory", "Lost at a typical stop", "Lost on average", "Stops caught", "Run-throughs wrongly paused", "Unusable replies"]]
      + [[NAMES.get(k, k), f"{v['median_s']:g} s", f"{v['mean_s']} s",
          f"{v['stops_caught']} of {v['stops']}", f"{v['passes_paused']:,} of {v['passes']:,}",
          f"{v['invalid_answers']} of {v['distinct_prompts']:,}"] for k, v in MODELS_ALL.items()],
      [128, 84, 76, 70, 86, 64],
      f"Table 7. Five language models deciding RUN or PAUSE from the last three GPS speeds, without memory, on all {PLAIN[0]['stops']} stops and "
      f"{PLAIN[0]['passes']:,} run-throughs.")
p(f"Two of the five models never answered PAUSE and so lost every wait in full. {NAMES[llm_best[0]]} paused most readily and lost "
  f"{llm_best[1]['median_s']:g} s at a typical stop, but it also paused "
  f"{llm_best[1]['passes_paused']:,} of {llm_best[1]['passes']:,} run-throughs by mistake. None of the "
  f"models lost less than pausing by hand.")
SG, SM, SQ = EALL["Plain GPS pause"], EALL["Counted from arrival, armed by memory"], EALL["Back-dated GPS pause"]
p(f"Counting both kinds of error on all {SG['stops']} stops and {SG['passes']:,} run-throughs gives a different order. A stop counts as "
  "missed when the timer never pauses during the visit, however late. The plain GPS pause missed "
  f"{SG['stops'] - SG['stops_caught']} stops ({pct((SG['stops'] - SG['stops_caught']) / SG['stops'], 1)}) and wrongly paused "
  f"{SG['passes_paused']} run-throughs ({pct(SG['passes_paused'] / SG['passes'], 1)}); the timer with crossing memory missed "
  f"{SM['stops'] - SM['stops_caught']} and wrongly paused {SM['passes_paused']} ({pct(SM['passes_paused'] / SM['passes'], 1)}). "
  "The GPS pause rarely fails to pause but "
  f"pauses late. The rule back-dated on every low reading missed {SQ['stops'] - SQ['stops_caught']} stops and wrongly paused "
  f"{SQ['passes_paused']} run-throughs ({pct(SQ['passes_paused'] / SQ['passes'], 1)}). The timer pauses early where it pauses, but it missed "
  f"{SM['stops'] - SM['stops_caught']} of {SM['stops']} stops ({pct((SM['stops'] - SM['stops_caught']) / SM['stops'])}), "
  f"{(SM['stops'] - SM['stops_caught']) - (SG['stops'] - SG['stops_caught'])} more than the GPS pause, at crossings it does not remember, to avoid "
  f"{SG['passes_paused'] - SM['passes_paused']} wrong pauses. Errors of pausing by hand were not measured: the "
  "keystroke-level estimate gives the time of a successful pause only.")

OWNM, POOLW = D["Counted from arrival, own memory, first visits included"], D["Counted from arrival, pooled memory, first visits included"]
h2("One runner’s own memory",
   "The main comparison gives the timer a memory pooled from every runner’s earlier visits, and leaves out the first "
   "visit anyone made to a crossing. The app on one phone has less: its memory starts empty and holds only the crossings "
   f"where its own runner was paused. To see what that costs, every visit was replayed again in the order it happened, "
   f"first visits included: {OWNM['visits']:,} visits with {OWNM['stops']} stops. Each runner’s memory started empty and a "
   "crossing entered it when the timer itself paused there. "
   f"Only {OWNM['stops_at_a_crossing_already_saved']} of the {OWNM['stops']} stops ({pct(OWNM['stops_at_a_crossing_already_saved'] / OWNM['stops'])}) "
   f"were at a crossing the runner had already saved. The timer then left {OWNM['median_counted_s_per_stop']:g} s at a typical stop and "
   f"{OWNM['standing_counted_as_running_s_per_stop']} s on average, and never paused during {OWNM['stops_not_paused_during_the_wait']} stops "
   f"({pct(OWNM['stops_not_paused_during_the_wait'] / OWNM['stops'])}); it wrongly paused {pct(OWNM['passes_paused'] / OWNM['passes'], 1)} of run-throughs. "
   f"With the pooled memory on the same visits the figures are {POOLW['median_counted_s_per_stop']:g} s, {POOLW['standing_counted_as_running_s_per_stop']} s, "
   f"{POOLW['stops_not_paused_during_the_wait']} stops and {pct(POOLW['passes_paused'] / POOLW['passes'], 1)}. "
   f"So at a typical stop a single runner’s memory is better than a plain GPS pause ({med(one):.0f} s) and than pausing by hand "
   f"({hand_stop:.0f} s), but on average it is worse than by hand, because first stops at a crossing are not helped. The result of the main "
   "comparison depends on memory being shared between runners, which the app does not do.")
assert OWNM["median_counted_s_per_stop"] < hand_stop and OWNM["standing_counted_as_running_s_per_stop"] > hand_stop, "the own-memory sentence above no longer holds"
MAPB = json.loads((HERE.parent / "map-benchmark.json").read_text())
MR, MC, MS = MAPB["rules"], MAPB["counts"], MAPB["scan"]
_mp, _mm, _mh = MR["Crossing-memory pause, pooled memory"], MR["Crossing timer, map alone"], MR["Back-dated GPS pause, no memory"]
_quiet = lambda r: pct(r["passes_paused_where_nobody_stops"] / r["passes_where_nobody_stops"], 1)
h2("A benchmark that does not start from stops",
   "Every crossing in the tests above is a place where at least three runs stopped, so none of them is a crossing that "
   "runners simply run through. To remove that selection the crossings were taken from the map instead. For the "
   f"{MS['squares_asked']} busiest quarter-degree squares of the data, which hold {pct(MC['scored'] and 27738 / MS['runs'])} of the runs, "
   f"OpenStreetMap was asked for every traffic-signal node: {MS['signal_nodes']:,} nodes, grouped into {MS['crossings_on_the_map']:,} crossings. "
   f"A run visits a crossing when its track comes within {MS['constants']['visit_m']} m of one of its signals, and the visit is a stop "
   f"when the run stopped within {MS['constants']['map_m']} m of one. A run that comes back to a crossing after more than "
   f"{MS['constants']['away_s']} s away from it visits it again, so every encounter is its own visit. Runs visited {MC['crossings']:,} crossings, and at "
   f"{MC['crossings_where_nobody_stops']:,} of them ({pct(MC['crossings_where_nobody_stops'] / MC['crossings'])}) no run ever stopped. "
   f"That gives {MC['scored']:,} scored visits: {_mp['stops']:,} stops and {_mp['passes']:,} run-throughs, first visits included. "
   "The crossing timers are the app’s rule written again in Python; they differ only in what is saved. Every way of pausing "
   "reads speed the same way here: not rounded, and after a gap of more than 12 s a reading is slow only if the runner is also "
   "within 12 m of the last position. The own-memory row was also replayed through the app’s own code, engine.js, with the same "
   f"memory, and made identical pauses on {_MEC['identical']:,} of {_MEC['visits']:,} visits ({pct(_MEC['identical'] / _MEC['visits'], 1)}).")
table([["Way of pausing", "Left at a typical stop", "On average", "Stops never paused", "Run-throughs paused by mistake", "… where nobody ever stops"]]
      + [[name + (" (the app’s rule)" if "own" in name else ""), f"{r['median_counted_s_per_stop']:g} s", f"{r['standing_counted_as_running_s_per_stop']} s",
          f"{r['stops_never_paused']:,} ({pct(r['stops_never_paused'] / r['stops'])})",
          f"{r['passes_paused']:,} ({pct(r['passes_paused'] / r['passes'], 1)})", _quiet(r)] for name, r in MR.items()],
      [150, 62, 56, 82, 92, 66],
      f"Table 8. Every way of pausing on visits to crossings taken from the map: {_mp['stops']:,} stops and {_mp['passes']:,} run-throughs. "
      f"The last column is the share of the {_mp['passes_where_nobody_stops']:,} run-throughs at crossings where no run ever stopped.")
_mo = MR["Crossing-memory pause, own memory"]
_all = lambda r: f"{round(r['timing_error_s'], -2):,.0f} s"
_gr = MAPB["gps_pauses_with_speeds_rounded"]["Back-dated GPS pause, no memory"]
_wrong = lambda r: pct(r["passes_paused"] / r["passes"], 1)
_err = lambda r: r["timing_error_s"]
_L = MAPB["at_crossings_the_runner_had_already_saved"]
_lo, _lg, _lp = _L["Crossing-memory pause, own memory"], _L["Back-dated GPS pause, no memory"], _L["Plain GPS pause"]
_lm, _lq = _L["Crossing timer, map alone"], _L["Crossing-memory pause, pooled memory"]
assert _err(_mp) < _err(_mm) < _err(_mo) and abs(_err(_mo) - _err(_mh)) / _err(_mh) < 0.03 and _err(_lo) < _err(_lg), "the map-benchmark paragraphs below no longer hold"
p(f"The app keeps one runner’s own memory, so that row is the app’s rule, without its fading and its overrule buttons. It leaves {_mo['median_counted_s_per_stop']:g} s at a typical stop and "
  f"{_mo['standing_counted_as_running_s_per_stop']} s on average, more than the same timer with the map alone ({_mm['standing_counted_as_running_s_per_stop']} s) and more "
  f"than a back-dated GPS pause with no memory and no map ({_mh['standing_counted_as_running_s_per_stop']} s), because it never pauses at "
  f"{pct(_mo['stops_never_paused'] / _mo['stops'])} of stops: a crossing has to be stopped at once before it is saved. Adding up every "
  "second of timing error over all these visits, the wait left on at stops plus the running wrongly taken off at stops and at "
  f"run-throughs, gives about {_all(_mp)} for pooled memory, {_all(_mm)} for the map alone, {_all(_mo)} for own memory and {_all(_mh)} for the "
  "back-dated GPS pause. So with pooled memory the timer has the least error of all; with the memory the phone really has it comes out "
  "level with the back-dated GPS pause and behind the map alone. The result is sensitive to how a GPS pause reads a slow reading, and that "
  "favours the GPS pause: scored as the main bench reads speed, rounded to half a metre per second, the back-dated GPS pause totals "
  f"{_all(_gr)}, with {pct(_gr['passes_paused'] / _gr['passes'], 1)} of run-throughs paused by mistake instead of {_wrong(_mh)}.")
p(f"Later visits are where memory pays. At crossings the runner’s own timer had already saved, {_lo['stops']:,} stops and {_lo['passes']:,} "
  f"run-throughs, own memory leaves {_lo['median_counted_s_per_stop']:g} s at a typical stop and {_lo['standing_counted_as_running_s_per_stop']} s on average, against "
  f"{_lg['median_counted_s_per_stop']:g} s and {_lg['standing_counted_as_running_s_per_stop']} s for the back-dated GPS pause, and it pauses fewer run-throughs by mistake, "
  f"{pct(_lo['passes_paused'] / _lo['passes'], 1)} against {pct(_lg['passes_paused'] / _lg['passes'], 1)}. Added up it is ahead of the back-dated GPS pause, "
  f"{_all(_lo)} against {_all(_lg)}. The same timer with the map alone does as well there ({_all(_lm)}), since a saved crossing now covers the "
  "junction’s signals; what own memory avoids is counting from arrival at the many crossings where the runner never stops.")
p(f"What memory does give is fewer wrong pauses: {_wrong(_mo)} of run-throughs with own memory and {_wrong(_mp)} with pooled memory, "
  f"against {_wrong(_mm)} for the map alone and {_wrong(_mh)} for the back-dated GPS pause, and at the crossings where nobody ever stops "
  f"{_quiet(_mo)} against {_quiet(_mm)}. With pooled memory the timer also still leaves {_mp['median_counted_s_per_stop']:g} s at a typical stop. "
  "A second taken off inside any recorded stop of the run counts as waiting taken off, also when it belongs to another stop a few "
  "seconds away. Three cautions apply to the total. It counts a second of waiting left on the same as a second of running taken off. It only covers "
  "visits to mapped signals, which cuts both ways: the back-dated GPS pause is not scored for pausing anywhere else a runner slows, and "
  "the crossing timers are not scored for the waits they leave on at places without mapped signals, where they never pause "
  f"({scan['places_map_checked'] - scan['signalized']:,} of the {scan['places_map_checked']:,} places where runs stopped repeatedly have none; how many of those "
  "stops are traffic waits was not examined). And the crossing timers get the map’s answer at once, every time; in the app the map "
  "service has to be reached, and when it is not, the timer does not pause and the crossing is not saved, which affects first stops. The public map "
  "servers were overloaded when this was run, so only the busiest squares were fetched; the scan resumes from there.")
_slow = lambda r: f"{pct(r['slow_encounters_paused'] / r['slow_encounters'])} of them and took off {r['removed_s_per_slow_encounter']} s per visit on average"
p(f"Not every visit is a stop or a run-through. On {MC['slow']:,} more visits the runner was slow on average, under 2 m/s, with no stop "
  "found. That shows neither steady running nor standing, so these visits are scored as neither. On the "
  f"{_mp['slow_encounters']:,} of them with enough readings, the pooled-memory timer paused on {_slow(_mp)}, the back-dated GPS pause on "
  f"{_slow(_mh)}, and the map alone on {_slow(_mm)}. The data cannot say whether those seconds were standing, so the error rates in "
  "Table 8 do not cover these visits.")
RC = json.loads((HERE.parent / "rule-changes.json").read_text())      # from rule_changes.py
_rc = RC["rule"]["crossings already saved"]["own memory"]
_rca, _rcp = RC["rule"]["all visits"]["own memory"], RC["rule"]["all visits"]["pooled memory"]
h2("Two changes from the stops the first version missed",
   "The first version of the rule kept a count at a saved crossing only if a low reading came while the runner was still within "
   f"{K['hold_m']} m of the point of arrival, and it saved one spot per crossing, where the runner had stopped. On the map benchmark, with "
   f"each runner’s own memory, it never paused at {RC['never_paused_by_the_first_version']} of the {RC['stops_at_a_crossing_already_saved']:,} stops "
   f"at crossings already saved ({pct(RC['never_paused_by_the_first_version'] / RC['stops_at_a_crossing_already_saved'])}). Sorting those stops by "
   "cause gave three groups: " + "; ".join(f"{n} where {why}" for why, n in RC["why"].items()) + ". The first two suggested the two rules "
   "added to the timer: a low reading at a saved crossing always pauses, counted from the reading before it if the runner has drifted; and a "
   "saved crossing covers the whole junction. The third group cannot be seen with GPS.")
table([["Rule, own memory", "Left on average, crossings already saved", "Stops never paused there", "All timing error, all visits"]]
      + [[name, f"{_rc[name]['standing_counted_as_running_s_per_stop']} s", f"{_rc[name]['stops_never_paused']} ({pct(_rc[name]['stops_never_paused'] / _rc[name]['stops'], 1)})",
          f"{_rca[name]['timing_error_s']:,} s"] for name in _rc],
      [170, 130, 104, 104],
      "Table 9. The own-memory timer on the map benchmark with neither, one and both of the two changes (rule_changes.py).")
p(f"With both changes the stops never paused at saved crossings fall from {_rc['first version']['stops_never_paused']} to {_rc['both changes']['stops_never_paused']}, and "
  f"over all visits the total timing error falls from {_rca['first version']['timing_error_s']:,} to {_rca['both changes']['timing_error_s']:,} s with own memory and from "
  f"{_rcp['first version']['timing_error_s']:,} to {_rcp['both changes']['timing_error_s']:,} s with pooled memory. The price is more wrong pauses: "
  f"{pct(_rca['both changes']['passes_paused'] / _rca['both changes']['passes'], 1)} of run-throughs against {pct(_rca['first version']['passes_paused'] / _rca['first version']['passes'], 1)} "
  "with own memory. All results in this report are for the rule with both changes; the main comparison saves one point per crossing, so "
  "only the first change acts there. The changes were chosen by looking at this same data, so the gain is partly fitted to it and "
  "needs an independent test.")
h2("Does the app run the tested rule?",
   "The bench scores a whole recorded visit after the fact, and the app has to decide at each reading as it arrives, "
   "so the app’s rule was written again, as engine.js. To check that it is the tested rule, check_app_engine.py "
   f"replays all {APP['visits']:,} tested visits through engine.js and compares its pauses with the bench’s. At saved "
   f"crossings the two make identical pauses on {APP['saved']['identical']:,} of {APP['saved']['visits']:,} visits "
   f"({pct(APP_SAME, 1)}). Of the {APP['saved']['visits'] - APP['saved']['identical']} that differ, "
   f"{APP['saved']['differ_by_an_ordinary_pause_elsewhere']} are ordinary pauses that the app makes away from the saved "
   "spot, which the bench does not replay. In this check the map is taken to show a crossing within 35 m of the "
   "crossing’s recorded position. At crossings not saved yet they agree on "
   f"{APP['not_saved']['identical']:,} of {APP['not_saved']['visits']:,} ({pct(APP['not_saved']['identical'] / APP['not_saved']['visits'], 1)}). "
   "The check gives the app’s rule the same pooled memory as the bench, so it shows that the app’s code is the tested rule and "
   "not what one runner’s own memory achieves. "
   f"Scored in the same way, the app’s rule leaves {APP['app']['median_s']:g} s at a typical stop and "
   f"{APP['app']['mean_s']} s on average, against {APP['bench']['median_s']:g} and {APP['bench']['mean_s']} s for the bench, and pauses "
   f"{pct(APP['app']['passes_paused'] / APP['app']['passes'], 1)} of run-throughs by mistake, against "
   f"{pct(APP['bench']['passes_paused'] / APP['bench']['passes'], 1)}.")
_sr = APP["speed_rounding"]
_gps = lambda r: f"{r['median_s']:g} s at a typical stop, {r['mean_s']} s on average and {pct(r['passes_paused'] / r['passes'], 1)} of run-throughs paused by mistake"
p("One difference is in how speed is read. The bench rounds each speed to the nearest half metre per second before the "
  "1 m/s test, because those are the numbers the language models were shown, so a reading of 0.75 to 1 m/s counts as "
  "moving in the bench and as slow in the app. Replayed without the rounding, the crossing-memory pause is unchanged: "
  f"{_gps(_sr['Crossing-memory pause']['not_rounded'])}. The GPS pauses it is compared with pause more readily: the back-dated GPS pause "
  f"goes from {_gps(_sr['Back-dated GPS pause']['rounded_to_half'])} to {_gps(_sr['Back-dated GPS pause']['not_rounded'])}.")
p("The app itself was run in two ways. The three replays were played in a browser, and gave the pauses described "
  "above. The path from the device’s GPS was driven with the browser’s simulated location, moving one position a "
  "second in real time along the second replay with the crossing already saved: the timer started counting on "
  "arrival, paused at the first slow reading and took 30 s off a 27 s wait and the slowing before it. The app has "
  "not been used on an outdoor run.")

# ---------------------------------------------------------------- discussion
h1("Discussion and future work")
p("<b>What the results suggest for the design.</b> Keep a memory of each crossing and use it only to decide how "
  "quickly to trust a sign of stopping. Build it first from the runner’s own visits, which predict stops well. "
  "Share it between runners with care, because other people’s stops are a weak guide to a newcomer’s. Back-date "
  "every confirmed pause, since that is where most of the counted waiting time is recovered. A fixed rule is "
  "enough for the decision. The language model respected the roles of memory and motion but did not decide better.")
p("<b>Weaknesses.</b> A stop is inferred from GPS points about seven seconds apart. It shows that a runner stood "
  "still, not why, and the timing figures are limited by that spacing because the stops and the decisions come "
  "from the same readings. A stop is counted from the first GPS point at the place where the runner waits, which can "
  "be a few seconds before the runner is standing still, so the absolute seconds are on the high side; every "
  "method is scored on the same stops. The timer that counts from arrival decides that the runner is still there "
  "with the same 12 m test that defines a stop in the data, so its figures are somewhat flattering. Only crossings where at least three runs stopped are listed, so crossings where nobody "
  "stops are missing. That is why counting from arrival at every mapped crossing does about as well here as the "
  "timer with memory: the test cannot show what the memory is for, which is leaving out mapped crossings where "
  "nobody stops. The benchmark on crossings taken from the map, in the validation, lifts this limit for about a quarter of the runs. Most shared crossings are in Denmark, from 2010 to 2015. Gemma was tested with one prompt "
  "and one model size. The hand-pause estimate rests on a 2007 measurement that did not involve runners. The app "
  "has been run on replays and with simulated positions only. As a web page it gets positions only while it is on "
  "screen, so it keeps the screen on during a run; a real product would need to run in the background.")
h2("Future work: adding the accelerometer",
   "The largest limit of this study is the motion signal. GPS gives one point about every six or seven seconds, "
   "and a stop can only be recognized after one or two such readings, so every timing figure here has a floor of "
   "about six seconds. A phone’s accelerometer is sampled many times a second and registers the loss of a running "
   "stride directly. Used with crossing memory it could confirm a stop within a second or two and place the "
   "back-dated pause at the last stride. The roles would stay the same: memory says where a stop is likely, and "
   "the accelerometer, in place of GPS speed, says whether it has happened.")
p("This was not tested, and no claim about the accelerometer is made here. No public dataset was found that has "
  "many runners with both accelerometer and GPS on shared streets. The sets that were checked have one signal "
  "without the other, only a handful of people, or cyclists in place of runners. Testing the idea needs new "
  "recordings: runs on a route with traffic lights, with the phone logging accelerometer and GPS together and "
  "each stop marked by a button press, so that stops are known to the second.")
p("<b>Other next steps.</b> Add the direction of approach and the time of day to the memory, which may explain "
  "why the same crossing stops some runners and not others. Give the rule separate thresholds for pausing and "
  "resuming. Try the language model with a few worked examples.")
p("<b>What this project could not do.</b> Three things are left as future work because they are outside what a course "
  "project without participants can show. First, the app is a web page, so it stops getting positions when the phone "
  "is locked; a real product needs a native app that receives location in the background. Second, the timer has not been "
  "tried outdoors by runners: a pilot on a route with traffic lights, with each stop marked by hand, would show whether "
  "the pauses match what runners expect, and would test the overrule buttons and the fading rule, which were not "
  "evaluated here. Third, pausing by hand is one estimate for a phone taken out of a pocket; the time with the phone "
  "already in the hand, or with a button on a watch, was not measured and would be shorter. Sharing saved crossings "
  "between runners, which the main comparison assumes, is also not built.")

# ---------------------------------------------------------------- conclusion
h1("Conclusion")
_avg = mine["standing_counted_as_running_s_per_stop"]
_level = "level with" if abs(_avg - hand_stop) <= 0.3 else "less than" if _avg < hand_stop else "more than"
_share = lambda b: pct(b["passes_paused"] / b["passes"], 1)
p(f"At a crossing it has saved, the crossing-memory pause loses the least at a typical red light. With a memory pooled from all "
  f"runners, at a typical stop of {none['median_stop_s']:.0f} s "
  f"on public recordings of {scan['runners']} runners it left {med(mine):.0f} s on the clock, against the {hand_stop:.0f} s "
  f"estimated for pausing by hand and {med(one):.0f} s for a plain automatic pause from GPS. The reason is that at a saved "
  f"crossing it counts the wait from the runner’s arrival and takes it back out, so at "
  f"{pct(mine['stops_with_nothing_left'] / SM['stops'])} of the stops nothing was left. On average it left {avg(mine)} s, "
  f"{_level} pausing by hand ({hand_stop} s) and with no phone to handle; it missed "
  f"{SM['stops'] - SM['stops_caught']} of {SM['stops']} stops. It wrongly paused {_share(mine)} of run-throughs, fewer than "
  f"the plain GPS pause ({_share(one)}) or back-dating on every low reading without memory ({_share(one_bd)}), which left "
  f"{med(one_bd):.0f} s at a typical stop and {avg(one_bd)} s on average. In this data the same timer with the map alone did about as well, because "
  "every crossing tested is one where runs stopped. On the second benchmark, with crossings taken from the map and each "
  f"runner’s own memory, as the app has it, the timer left {_mo['standing_counted_as_running_s_per_stop']} s on average, more than a map-only timer "
  f"({_mm['standing_counted_as_running_s_per_stop']} s) or a back-dated GPS pause ({_mh['standing_counted_as_running_s_per_stop']} s), because the first stop at a "
  "crossing is not helped. With every timing error added up it came out level with the back-dated GPS pause and behind the map alone, and "
  "with pooled memory ahead of both. At crossings that runner’s timer had already "
  f"saved it left {_MBL['median_counted_s_per_stop']:g} s at a typical stop and {_MBL['standing_counted_as_running_s_per_stop']} s on average, ahead of the GPS pause. "
  "Two parts of the rule came from examining the stops an earlier version missed in this same data, so these figures still need an "
  "independent test; a study with runners on a route with known signals, against the pause of existing running apps, is the next step. Remembering is possible because stops repeat: a memory of each crossing "
  "told where a runner was likely to stop, strongly from the runner’s own history and weakly from other runners’. "
  "Arming the timer by that memory caught more stops than arming at random for the same number of wrong pauses, and "
  "a language model given the same readings did not match a simple rule. The rule runs as a web app on a phone’s GPS "
  f"and makes the same pauses as the test on {pct(APP_SAME, 1)} of the recorded visits to saved crossings; it has not yet "
  "been taken on a run. Finer timing needs a faster motion signal than GPS, which is the next thing to test.")

# ---------------------------------------------------------------- back matter
# ================================================================ the short report
# Everything above this line still runs, so every figure and every check is worked out as before, but it prints nothing.
# What is printed is the body below. Its sections follow the course's report template.
MUTE = False
_missed = lambda e: pct((e["stops"] - e["stops_caught"]) / e["stops"], 1)
_paused = lambda e: pct(e["passes_paused"] / e["passes"], 1)
_llm_missed = [(v["stops"] - v["stops_caught"]) / v["stops"] for v in PLAIN]
_llm_wrong = [v["passes_paused"] / v["passes"] for v in PLAIN]
_llm_med = f"{min(v['median_s'] for v in PLAIN):g} to {max(v['median_s'] for v in PLAIN):g} s"
_map_m = MS["constants"]["map_m"]
_tt = lambda x: f"t({x['df']}) = {x['t']}, p " + ("&lt; 0.001" if x["p"] < 0.001 else f"= {x['p']:.3f}")
assert "plain GPS pause vs counted from arrival" in TESTS[4]["comparison"] and "wrongly paused" in TESTS[5]["comparison"]
# the rule's constants, read from the app's own code so that the report cannot drift from it
import re
_EK = {k: float(v) for k, v in re.findall(r"\b([A-Z]+_(?:MPS|M|S)): ([\d.]+)", (ROOT / "timer" / "engine.js").read_text())}
assert _EK["ZONE_M"] == K["zone_m"] and _EK["HOLD_M"] == K["hold_m"] and _EK["MAP_M"] == _map_m and _EK["SLOW_MPS"] == 1
_FADE = APP["fading"]
_e = lambda k: f"{_EK[k]:g}"

h1("Introduction and motivation")
p("A wait at a red light should not count as running, but a run timer counts it. On the recorded runs used here a "
  f"typical wait is {none['median_stop_s']:.0f} s. Runners deal with this in three ways "
  "today: they leave the timer running, pause it by hand, or let the app pause when GPS shows no movement [5]. Pausing "
  "by hand means taking the phone out at every light. A GPS pause only reacts after the runner has stood still for a "
  "while, and the seconds before that stay on the clock.")
p("The idea of this project is that runners stop at the same lights, week after week. A timer that remembers the "
  "crossings where previous runners have stopped does not have to wait for proof of a stop: it can start counting the moment "
  "the runner arrives, and take the whole wait back out if the runner does stop. It is called the crossing-memory pause "
  "here, and Figure 1 shows it at work.")
p("The report makes four contributions: the rule, written out so that it can be rebuilt; a web app that runs it on a "
  f"phone’s GPS; a comparison on {scan['runs']:,} public runs against a timer left running, a GPS pause, pausing by "
  "hand (keystroke-level model and Fitts’ law) and five language models; and a controlled experiment with runners "
  "against two running apps.")
figure("fig-app.png", WIDTH * APP_FIG,
       "Figure 1. The app, paused at a crossing it saved on an earlier visit. The wait is counted from the arrival and "
       "taken off the time.", scale=0.62)

h1("Related work")
p("<b>Pausing a run.</b> Running apps pause from GPS speed [5], and Strava also works out a moving time after the run "
  "[14]. Both react to a stop that has already happened. The alternative, pausing by hand, is interaction in motion: "
  "Marshall, Dancu and Mueller describe how using a device while moving costs both interaction performance and safe "
  "movement [20], Seuter and colleagues measured how interacting with a phone, a watch or glasses changes the running "
  "movement itself [21], and selecting a touchscreen target gets harder even at walking pace [22, 23]. An automatic "
  "pause avoids this by acting on context instead of on input, which Schmidt calls implicit interaction [24].")
p("<b>Places and stops from GPS.</b> Learning a person’s places from GPS traces goes back to comMotion and to Ashbrook "
  "and Starner [13, 19], and Liao, Fox and Kautz tie activity recognition to places [17]. Li and colleagues define a "
  "stay point as a stay within a distance for at least a given time [25], which is the form of the stop used in this "
  "report. Traffic lights have been recognised from many drivers’ tracks [15, 16], and waits at junctions have been "
  "measured from the GPS traces of cyclists [26]. The closest work is CrossTime [27], a phone app that detects a "
  "pedestrian waiting at a crossing from GPS, the accelerometer and open map data. Its purpose is to measure waits for "
  "the city, not to take them off a run’s time. Language models have also been tried as activity recognisers from "
  "sensor readings [6]. To my knowledge no run timer combines a memory of crossings with counting the wait from "
  "arrival.")

h1("The crossing-memory timer")
h2("What the timer reads and keeps",
   "The timer reads GPS readings, each a position and a time. The speed of a reading is the distance from the reading "
   f"before it divided by the time between them. A reading is <b>slow</b> when that speed is under {_e('SLOW_MPS')} m/s, "
   f"which is slower than a walk [11, 12]. After a gap in the readings of more than {_e('LATE_S')} s a low average speed "
   f"is not enough, and the reading is slow only if the runner is also within {_e('HOLD_M')} m of the last position. The "
   "timer keeps one thing between runs, its memory: a list of saved crossings. A saved crossing is the spot where the "
   "runner stopped together with the position of every traffic signal of that junction, so that waiting at another "
   "corner is still the same crossing. The distance to a crossing is the distance to the nearest of those points.")
h2("The rule",
   "The timer pauses only at a crossing with traffic lights. At every reading it does one of these things (Figure 2). "
   "The distances and times are the ones in the app’s code.")
for _n, _step in enumerate([
    f"<b>Arrive.</b> The first reading within {_e('ZONE_M')} m of a saved crossing starts a count at that reading’s time, "
    "whatever the speed. The clock keeps running.",
    f"<b>Pause.</b> If a reading is slow while the runner is still within {_e('HOLD_M')} m of the point of arrival, the "
    "timer pauses and the whole time since arrival comes off. If the runner has drifted further than that when the slow "
    "reading comes, the timer still pauses, counted from the reading before it.",
    "<b>Drop.</b> If the runner moves on without a slow reading, the count is dropped and nothing comes off. This is a "
    "green light.",
    f"<b>Resume.</b> The pause ends when a reading is more than {_e('HOLD_M')} m from where the count started. The wait "
    "taken off runs to the last reading that was still there.",
    "<b>A crossing not saved yet.</b> The second slow reading in a row makes the timer ask the map. If OpenStreetMap [7] "
    f"shows a traffic signal within {_e('MAP_M')} m, the timer pauses, counted back to the first slow reading, and saves "
    f"the crossing with every signal of the junction (signals within {_e('JOIN_M')} m of each other). If the map shows "
    "none, the timer keeps running: a stop to tie a shoe is not taken off. A pause made this way ends at the first "
    "reading that is not slow.",
], 1):
    p(f"{_n}. {_step}", STEP)
h2("When the timer is wrong",
   "The runner can overrule the timer with one button. “Not a crossing” puts back the time a pause took off and leaves "
   f"that place alone until the runner is more than {_e('ZONE_M')} m away. “That was a crossing” takes off a wait the "
   f"timer let count, and saves the place. Either can be undone within {_e('UNDO_S')} s. This keeps the automation in the "
   "runner’s hands, in the way of a mixed-initiative interface [18]. There is no pause button: the timer alone starts "
   "and ends pauses. A saved crossing also fades. The app notes at each visit whether the timer paused, and stops "
   f"using a crossing while it paused on fewer than {pct(_FADE['share_of_visits_with_a_pause'])} of the last "
   f"{_FADE['judged_on_last_visits']} visits, the share below which a crossing takes off more running by mistake than "
   "waiting. Fading runs in the app only and was not evaluated.")
figure("fig-model.png", WIDTH * 754 / 1260,
       "Figure 2. The rule as a diagram: what comes in, what the timer keeps, and what it decides.", scale=0.74)
h2("The app",
   "The rule runs as a single web page with no server and no account. One file holds the rule and nothing else; it "
   "takes readings and gives back the state of the clock, so the same file runs on the phone and in the tests. A second "
   "file counts visits to each crossing, and a third draws the screen. Positions come from the browser’s location "
   "service at its highest accuracy. Signals are asked from OpenStreetMap through the Overpass service, with "
   "OpenStreetMap’s own server as a fallback. Saved crossings and the last 30 runs stay in the phone’s storage. "
   "The screen has three views: Run (the map, the clock and one button), Demo (three ready-made replays and a run the "
   "user draws) and Why (what the timer saw at each reading and what it did). A separate link shows only the Run view, "
   "for study participants.")

h1("Validation")
h2("Recorded runs: method",
   "The first test replays the public Endomondo collection [1]: "
   f"{scan['runs']:,} runs by {scan['runners']} runners, GPS only, about one point every six seconds. A stop is a stay "
   "within 12 m for 12 to 300 s by a runner who was running before and after. A crossing is a place where at least three "
   f"runs stopped and where OpenStreetMap shows a signal within {_map_m} m: {scan['signalized']} crossings, with "
   f"{SM['stops']} stops and {SM['passes']:,} run-throughs tested. Every way of pausing is replayed on the same visits. "
   "Three things are measured: the seconds of the wait still counted (at a typical stop, which is the median, and on "
   "average), the stops never paused, and the run-throughs paused by mistake. In the main comparison the timer’s memory "
   "is pooled: it holds the crossings where any runner stopped on an earlier day.",
   "Pausing by hand is estimated, not measured, with the keystroke-level model [9, 10] and Fitts’ law [2–4] (Table 1). "
   "Five language models (Gemma 3 27B [8], Llama 3.1 8B, Qwen 2.5 14B, Phi-4 14B and Mistral Small 24B) were given the "
   "last three GPS speeds at each reading and asked to answer RUN or PAUSE, without memory. To check that the app runs "
   "the tested rule, the app’s own rule file was replayed on the same visits: it makes identical pauses on "
   f"{pct(APP_SAME, 1)} of the visits to saved crossings and on "
   + (f"all {_MEC['visits']:,}" if _MEC["identical"] == _MEC["visits"] else f"{_MEC['identical']:,} of the {_MEC['visits']:,}")
   + " visits of the second benchmark below.")
table(*KEPT["Table 1"], "Table 1. Keystroke-level estimate of one pause by hand. That much of each wait is counted before the pause lands.")

h2("Recorded runs: the main comparison",
   f"A plain GPS pause leaves {med(one):.0f} s of a typical stop on the clock (Table 2, Figure 3), more than pausing by "
   f"hand, because it needs about two readings to notice a stop. The language models leave {_llm_med}. The "
   f"crossing-memory pause leaves {med(mine):.0f} s at a typical stop and {avg(mine)} s on average; the average is above "
   f"zero because it never pauses at {SM['stops'] - SM['stops_caught']} of the {SM['stops']} stops.")
table([["Way of pausing", "Left at a typical stop", "Left on average", "Stops never paused", "Run-throughs paused by mistake"],
       ["Timer left running", f"{med(none):.0f} s", f"{avg(none)} s", "100%", "0%"],
       ["Language models (five)", _llm_med, f"{min(v['mean_s'] for v in PLAIN)} to {max(v['mean_s'] for v in PLAIN)} s",
        f"{pct(min(_llm_missed))} to {pct(max(_llm_missed))}", f"{pct(min(_llm_wrong))} to {pct(max(_llm_wrong))}"],
       ["Plain GPS pause", f"{med(one):.0f} s", f"{avg(one)} s", _missed(SG), _paused(SG)],
       ["Pausing by hand (estimate)", f"{hand_stop:.0f} s", f"{hand_stop} s", "not measured", "not measured"],
       ["Back-dated GPS pause (takes the wait back)", f"{med(one_bd):.0f} s", f"{avg(one_bd)} s", _missed(SQ), _paused(SQ)],
       ["Crossing-memory pause, pooled memory", f"{med(mine):.0f} s", f"{avg(mine)} s", _missed(SM), _paused(SM)]],
      [190, 80, 74, 74, 90],
      f"Table 2. Every way of pausing on the same {SM['stops']} stops and {SM['passes']:,} run-throughs.")
p(f"A back-dated GPS pause, which takes the wait back after one slow reading and has no memory, leaves {med(one_bd):.0f} s "
  f"at a typical stop and {avg(one_bd)} s on average, so much of the gain over a plain pause comes from taking the wait "
  f"back. What the memory adds is counting from arrival and fewer wrong pauses: {_paused(SM)} of run-throughs against "
  f"{_paused(SQ)}. In paired t-tests across runners the crossing-memory pause leaves fewer seconds than the plain GPS pause "
  f"({_tt(TESTS[4])}) and makes fewer wrong pauses than pausing on every slow reading ({_tt(TESTS[5])}).")
figure("fig7-main.png", WIDTH * 3.5 / 7.0,
       "Figure 3. Left: seconds of the wait still counted at a stop, each language model shown on its own. Right: stops "
       "missed and run-throughs paused by mistake.", scale=0.92)
h2("Recorded runs: one runner’s own memory, and crossings taken from the map",
   "The app on one phone has only its own runner’s memory, which starts empty, so the first stop at a crossing is not "
   f"helped. On the same data with first visits included it leaves {OWNM['median_counted_s_per_stop']:g} s at a typical "
   f"stop and {OWNM['standing_counted_as_running_s_per_stop']} s on average, against {POOLW['median_counted_s_per_stop']:g} s "
   f"and {POOLW['standing_counted_as_running_s_per_stop']} s with pooled memory. A second benchmark takes the crossings from "
   f"the map instead of from where runs stopped: {MC['crossings']:,} crossings, at "
   f"{pct(MC['crossings_where_nobody_stops'] / MC['crossings'])} of which no run ever stopped, with {_mp['stops']:,} stops "
   f"and {_mp['passes']:,} run-throughs (Table 3). Its last column adds the wait left on at stops to the running wrongly "
   "taken off.")
p("With pooled memory the timer has the least error. With one runner’s own memory it is level with the back-dated GPS "
  f"pause and behind the map alone, because it never pauses at {pct(_mo['stops_never_paused'] / _mo['stops'])} of stops. "
  "Later visits are where memory pays: at crossings the runner’s own timer had already saved, it leaves "
  f"{_lo['median_counted_s_per_stop']:g} s at a typical stop and {_lo['standing_counted_as_running_s_per_stop']} s on "
  f"average, against {_lg['median_counted_s_per_stop']:g} s and {_lg['standing_counted_as_running_s_per_stop']} s for the "
  f"back-dated GPS pause, with fewer wrong pauses ({pct(_lo['passes_paused'] / _lo['passes'], 1)} against "
  f"{pct(_lg['passes_paused'] / _lg['passes'], 1)}).")
_MAPNAME = {"Plain GPS pause": "Plain GPS pause", "Back-dated GPS pause, no memory": "Back-dated GPS pause",
            "Crossing-memory pause, own memory": "Crossing-memory pause, own memory (the app’s rule)",
            "Crossing-memory pause, pooled memory": "Crossing-memory pause, pooled memory",
            "Crossing timer, map alone": "Crossing-memory pause, map alone"}
table([["Way of pausing", "Typical stop", "Average", "Stops never paused", "Wrong pauses", "All timing error"]]
      + [[shown, f"{MR[name]['median_counted_s_per_stop']:g} s", f"{MR[name]['standing_counted_as_running_s_per_stop']} s",
          pct(MR[name]['stops_never_paused'] / MR[name]['stops']), pct(MR[name]['passes_paused'] / MR[name]['passes'], 1),
          _all(MR[name])] for name, shown in _MAPNAME.items()],
      [186, 62, 56, 74, 62, 68],
      "Table 3. Ways of pausing on visits to crossings taken from the map.")
_why = list(RC["why"].items())
assert len(_why) == 3 and _why[0][0].startswith("at another corner") and "drifted" in _why[1][0]
p(f"Two parts of the rule came out of this benchmark. A first version never paused at {_rc['first version']['stops_never_paused']} "
  f"of the {RC['stops_at_a_crossing_already_saved']:,} stops at crossings a runner had already saved, mostly because the "
  f"runner waited at another corner of the junction ({_why[0][1]}) or drifted before the slow reading came ({_why[1][1]}). "
  "Saving the whole junction and pausing on a slow reading after a drift bring that down to "
  f"{_rc['both changes']['stops_never_paused']} stops, and the average left from "
  f"{_rc['first version']['standing_counted_as_running_s_per_stop']} to "
  f"{_rc['both changes']['standing_counted_as_running_s_per_stop']} s. All results here are for the rule with both. They "
  "were chosen on this same data, so the gain is partly fitted to it.")

if STUDY:
    _sig = lambda x: x["p"] < 0.05
    _pp = lambda x: "p &lt; 0.001" if x["p"] < 0.001 else f"p = {x['p']:.3f}"
    _an, _ts = STUDY["anova"], STUDY["tests"]
    _won = [x for x in _ts if _sig(x) and x["mean_difference_s"] < 0]          # where the app left significantly less
    _short = {"strava": "Strava", "nike": "Nike Run Club", "hand": "pausing by hand"}
    _list = lambda xs: xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]
    h2("A controlled experiment with runners")
    if STUDY["placeholder"]:
        box('<font color="#A74322"><b>Placeholder values.</b> The experiment has not been run yet. Every number in this '
            "part, and Figure 4, is made up to show the layout, and will be replaced by the measured runs.</font>")
    p("The replay cannot show whether the timer works on a phone at a real light, so it was also tested with runners. "
      "<b>Hypothesis.</b> At a crossing it has saved, the app leaves less of the wait on the clock than the automatic pause "
      "of Strava, the automatic pause of Nike Run Club, and pausing by hand. <b>Variables.</b> The independent variable is "
      "the way of pausing, with these four levels. The dependent variable is the wait left on the clock: the real wait, "
      "timed with a stopwatch by an observer at the light, minus the time the app took off.")
    p(f"<b>Protocol.</b> {STUDY['runners']} runners each ran a short route through one traffic light that OpenStreetMap has "
      "mapped, starting and finishing 50 m from it, once with each way of pausing. This is a within-subjects design, with "
      f"the order balanced by a 4 × 4 Latin square, {STUDY['runs']} runs in all. Every run used the same phone, and one "
      "earlier pass had saved the crossing in the app. The procedure was first tried in a pilot run by the author. The real "
      f"wait was {STUDY['real_wait_s']['mean']:.0f} s on average ({STUDY['real_wait_s']['shortest']:.0f} to "
      f"{STUDY['real_wait_s']['longest']:.0f} s).{HOLD}")
    p(f"<b>Result.</b> The app left {_left('app')} of the wait on the clock on average, against {_left('strava')} for Strava, "
      f"{_left('nike')} for Nike Run Club and {_left('hand')} for pausing by hand (Figure 4). A one-way repeated-measures "
      f"ANOVA {'found' if _sig(_an) else 'did not find'} a difference between the four ways, F({_an['df1']}, {_an['df2']}) = "
      f"{_an['f']}, {_pp(_an)}. In paired t-tests the app against "
      + "; against ".join(f"{_short[x['against']]}: t({x['df']}) = {str(x['t']).replace('-', '−')}, {_pp(x)}" for x in _ts) + ". "
      + ("The hypothesis holds for these runners at this light." if len(_won) == len(_ts) else
         f"The hypothesis holds against {_list([_short[x['against']] for x in _won])} only." if _won else
         "The hypothesis is not supported by these runs.") + HOLD)
    figure("fig-study.png", WIDTH * 2.25 / 7.0,
           "Figure 4. The wait left on the clock in the experiment with runners, by way of pausing."
           + (" Placeholder values." if STUDY["placeholder"] else ""))

h1("Discussion and future work")
p("Three lessons came out of the project. First, most of the gain over a plain GPS pause comes from taking the wait "
  "back, which needs no memory; what the memory adds is the last seconds and fewer wrong pauses. Second, a memory has "
  "to be filled before it helps: with one runner’s own memory the first stop at every crossing is lost, and the best "
  "result needs crossings shared between runners, which the app does not do. Third, looking at the stops the rule "
  "missed, one by one, improved it more than any tuning of its distances. The timer’s strength is that it is simple "
  "enough to explain on its own screen, and that the app makes the same pauses that were tested. Its weaknesses are in "
  "the evidence: two parts of the rule were fitted to the same recorded runs that test it, GPS there "
  "gives one reading about every six seconds, pausing by hand is an estimate, and the runs are mostly from Denmark, "
  "2010 to 2015. "
  + (f"The experiment is small: {STUDY['runners']} runners, one traffic light, one phone, and always a crossing already "
     "saved. " if STUDY else "Nobody has used the timer on a run. ")
  + "Future work is to share saved crossings between runners, to use the phone’s motion sensor to see the moment a "
  "runner stops, and to follow runners on their own routes for several weeks, where first visits count too.")

h1("Conclusions")
p("At a crossing it has saved, the crossing-memory pause leaves the least waiting on the clock at a typical red light: "
  f"{med(mine):.0f} s, against {hand_stop:.0f} s estimated for pausing by hand and {med(one):.0f} s for a GPS pause, with "
  "fewer wrong pauses than a back-dated GPS pause. That holds with crossings shared between runners, and on later "
  "visits with one runner’s own memory. Over all visits with one runner’s memory, as the app works today, it is no "
  "better than the back-dated GPS pause, because the first stop at a crossing is not helped."
  + (f" With runners at a real light the app left {_left('app')} of the wait on the clock, less than either running app "
     f"and less than pausing by hand.{HOLD}" if STUDY and all(STUDY['wait_left_s']['app']['mean'] < STUDY['wait_left_s'][c]['mean']
                                                             for c in ('strava', 'nike', 'hand')) else "")
  + " A timer that knows where a runner stops can act before the stop is proven.")

story.append(CondPageBreak(190))
h1("Acknowledgements, AI usage and references")
p("<b>Acknowledgements.</b> Course context: X. Bi, CSE 518. The app is in timer/ and the code of the bench, the "
  "crossing-level results and the archived model answers are in evaluation/crossing/endomondo of the repository. The Endomondo data was released for "
  "academic use only and is not redistributed.", REF)
check = MY_CHECK or ('<font color="#A74322"><i>[Before submitting: add one sentence here on how you checked or '
                     "revised the AI-generated material.]</i></font>")
p("<b>AI usage statement.</b> I used OpenAI Codex (desktop app, model gpt-6.2-astra) in the early stages and "
  "Anthropic Claude Code (Claude Fable 5.2) for the rest of this project. They searched for datasets, wrote the "
  "scanning and scoring code and the app, ran the analysis, and drafted the slides, the video and this report. The five language "
  "models under test (Gemma 3 27B, Llama 3.1 8B, Qwen 2.5 14B, Phi-4 14B and Mistral Small 24B, run with Ollama) wrote "
  "none of the project. The project idea, the choice of public "
  "recordings and performance models over a user study, the design in which memory only flags a likely stop and motion "
  "decides, the rule that a crossing is saved when a runner stops where the map shows signals, the decision to leave the accelerometer out because the data lacks it, and the idea of giving back "
  f"the waiting time were mine. {check}", REF)
story.append(Spacer(1, 4))
for ref in [
    "[1] J. Ni, L. Muhlstein and J. McAuley. Modeling Heart Rate and Activity Data for Personalized Fitness "
    "Recommendation. Proceedings of The Web Conference (WWW), 2019. Data: "
    + link("https://mcauleylab.ucsd.edu/public_datasets/gdrive/fitrec/FitRec-Project.html", "FitRec project page") + ".",
    "[2] S. Ljubić, V. Glavinić and M. Kukec. Finger-Based Pointing Performance on Mobile Touchscreen Devices: "
    "Fitts’ Law Fits. Universal Access in Human–Computer Interaction, LNCS 9175, 2015, pp. 318–329. Table 3. "
    + link("https://doi.org/10.1007/978-3-319-20678-3_31", "doi:10.1007/978-3-319-20678-3_31") + ".",
    "[3] P. M. Fitts. The information capacity of the human motor system in controlling the amplitude of movement. "
    "Journal of Experimental Psychology 47(6), 1954, pp. 381–391.",
    "[4] I. S. MacKenzie. Fitts’ law as a research and design tool in human-computer interaction. Human–Computer "
    "Interaction 7(1), 1992, pp. 91–139.",
    "[5] Strava Support. Auto-Pause. "
    + link("https://support.strava.com/en-us/articles/15402141-auto-pause", "support.strava.com") + ". Read "
    "November 2026.",
    "[6] S. Ji, X. Zheng and C. Wu. HARGPT: Are LLMs Zero-Shot Human Activity Recognizers? "
    + link("https://arxiv.org/abs/2403.02727", "arXiv:2403.02727") + ", 2024.",
    "[7] OpenStreetMap contributors. Map data queried through the Overpass API; crossing tags as described at "
    + link("https://wiki.openstreetmap.org/wiki/Tag:highway%3Dcrossing", "wiki.openstreetmap.org") + ".",
    "[8] Gemma Team, Google DeepMind. Gemma 3 Technical Report. "
    + link("https://arxiv.org/abs/2503.19786", "arXiv:2503.19786") + ", 2025.",
    "[9] S. K. Card, T. P. Moran and A. Newell. The keystroke-level model for user performance time with "
    "interactive systems. Communications of the ACM 23(7), 1980, pp. 396–410.",
    "[10] P. Holleis, F. Otto, H. Hussmann and A. Schmidt. Keystroke-Level Model for Advanced Mobile Phone "
    "Interaction. CHI 2007, pp. 1505–1514. Table 1. "
    + link("https://doi.org/10.1145/1240624.1240851", "doi:10.1145/1240624.1240851") + ".",
    "[11] R. W. Bohannon. Comfortable and maximum walking speed of adults aged 20–79 years: reference values and "
    "determinants. Age and Ageing 26(1), 1997, pp. 15–19. "
    + link("https://doi.org/10.1093/ageing/26.1.15", "doi:10.1093/ageing/26.1.15") + ".",
    "[12] A. Hreljac. Preferred and energetically optimal gait transition speeds in human locomotion. Medicine and "
    "Science in Sports and Exercise 25(10), 1993, pp. 1158–1162.",
    "[13] N. Marmasse. comMotion: a context-aware communication system. Master’s thesis, Program in Media Arts and "
    "Sciences, Massachusetts Institute of Technology, 1999. Section on location learning. "
    + link("https://www.media.mit.edu/speech/papers/1999/marmasse_thesis99_commotion.pdf", "media.mit.edu") + ".",
    "[14] Strava Support. Moving Time, Speed, and Pace Calculations. "
    + link("https://support.strava.com/en-us/articles/15401804-moving-time-speed-and-pace-calculations", "support.strava.com")
    + ". Read November 2026.",
    "[15] S. Zourlidou, M. Sester and S. Hu. Recognition of Intersection Traffic Regulations from Crowdsourced Data. "
    "ISPRS International Journal of Geo-Information 12(1), 2023, article 4. "
    + link("https://doi.org/10.3390/ijgi12010004", "doi:10.3390/ijgi12010004") + ".",
    "[16] D. M. Vlachogiannis, S. Moura and J. Macfarlane. Intersense: An XGBoost model for traffic regulator "
    "identification at intersections through crowdsourced GPS data. Transportation Research Part C: Emerging "
    "Technologies, 2023, article 104112. "
    + link("https://doi.org/10.1016/j.trc.2023.104112", "doi:10.1016/j.trc.2023.104112") + ".",
    "[17] L. Liao, D. Fox and H. Kautz. Location-Based Activity Recognition. Advances in Neural Information "
    "Processing Systems 18 (NIPS 2005).",
    "[18] E. Horvitz. Principles of Mixed-Initiative User Interfaces. CHI ’99, pp. 159–166. "
    + link("https://www.erichorvitz.com/chi99horvitz.pdf", "erichorvitz.com") + ".",
    "[19] D. Ashbrook and T. Starner. Using GPS to learn significant locations and predict movement across multiple "
    "users. Personal and Ubiquitous Computing 7(5), 2003, pp. 275–286.",
    "[20] J. Marshall, A. Dancu and F. Mueller. Interaction in Motion: Designing Truly Mobile Interaction. DIS 2016, "
    "pp. 215–228. " + link("https://doi.org/10.1145/2901790.2901844", "doi:10.1145/2901790.2901844") + ".",
    "[21] M. Seuter, M. Pfeiffer, G. Bauer, K. Zentgraf and C. Kray. Running with Technology: Evaluating the Impact of "
    "Interacting with Wearable Devices on Running Movement. Proceedings of the ACM on Interactive, Mobile, Wearable and "
    "Ubiquitous Technologies 1(3), 2017. " + link("https://doi.org/10.1145/3130966", "doi:10.1145/3130966") + ".",
    "[22] B. Schildbach and E. Rukzio. Investigating selection and reading performance on a mobile phone while walking. "
    "MobileHCI 2010, pp. 93–102. " + link("https://doi.org/10.1145/1851600.1851619", "doi:10.1145/1851600.1851619") + ".",
    "[23] J. Bergstrom-Lehtovirta, A. Oulasvirta and S. Brewster. The effects of walking speed on target acquisition on a "
    "touchscreen interface. MobileHCI 2011, pp. 143–146. "
    + link("https://doi.org/10.1145/2037373.2037396", "doi:10.1145/2037373.2037396") + ".",
    "[24] A. Schmidt. Implicit human computer interaction through context. Personal Technologies 4(2–3), 2000, "
    "pp. 191–199. " + link("https://doi.org/10.1007/BF01324126", "doi:10.1007/BF01324126") + ".",
    "[25] Q. Li, Y. Zheng, X. Xie, Y. Chen, W. Liu and W.-Y. Ma. Mining user similarity based on location history. "
    "ACM SIGSPATIAL GIS 2008. " + link("https://doi.org/10.1145/1463434.1463477", "doi:10.1145/1463434.1463477") + ".",
    "[26] C. Poliziani, F. Rupi, J. Schweizer, M. Saracco and D. Capuano. Cyclist’s waiting time estimation at "
    "intersections, a case study with GPS traces from Bologna. Transportation Research Procedia 62, 2022, pp. 325–332. "
    + link("https://doi.org/10.1016/j.trpro.2022.02.041", "doi:10.1016/j.trpro.2022.02.041") + ".",
    "[27] L. Ciabattini, A. Esposito, Y. Moghbelan, M. Forlesi, J. Bruno, I. Zyrianoff, L. Gigli and L. Bononi. "
    "CrossTime: A Mobile Application for Smarter Pedestrian Navigation and Traffic Light Awareness. IEEE International "
    "Conference on Mobile Data Management (MDM), 2025. "
    + link("https://doi.org/10.1109/MDM65600.2025.00054", "doi:10.1109/MDM65600.2025.00054") + ".",
]:
    p(ref, REF)

out = ROOT / "submission" / "running-timer-report.pdf"
doc = SimpleDocTemplate(str(out), pagesize=letter, leftMargin=52, rightMargin=52, topMargin=58, bottomMargin=56,
                        title="The crossing-memory pause: a run timer that remembers the crossing",
                        subject="CSE 518 research project report")
doc.build(story, onFirstPage=frame, onLaterPages=frame)
print("wrote", out.relative_to(ROOT), "-", doc.page, "pages")
print("busiest crossing:", top["id"], top_runners, "runners,", top_stopped, "stopped,", top_only_passed, "only passed,",
      top_stops, "stop runs,", top_passes, "passes")
