"""Build the scrollable story version of the presentation (standard library only).

    python3 evaluation/crossing/endomondo/build/build_story.py

Reads summary.json, memory-summary.json and visits.csv, fills story_template.html with the
figures and writes submission/running-timer-story.html: one self-contained page, no network needed.
"""
import collections
import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parent
OUT = HERE.parents[3] / "submission" / "running-timer-story.html"
AUTHOR = "Soumojit Dalui"

scan = json.loads((DATA / "summary.json").read_text())
mem = json.loads((DATA / "memory-summary.json").read_text())
OWN = mem["part_a_memory_predicts_stops"]["the runner's own earlier visits"]
RULES = mem["part_c_rules_on_every_visit"]
D = mem["part_d_time_still_counted"]
S = mem["part_c_pause_decisions_on_sample"]
HAND = mem["hand_pause_model"]
KEY = "standing_counted_as_running_s_per_stop"

top = scan["top_signalized"][0]                       # the busiest crossing, shown as the example
seen, per_runner = set(), collections.defaultdict(collections.Counter)
for v in csv.DictReader((DATA / "visits.csv").open()):
    key = (v["crossing"], v["runner"], v["start_unix"])
    if v["crossing"] == top["id"] and key not in seen:
        seen.add(key)
        per_runner[v["runner"]][v["kind"]] += 1
caught = lambda name: RULES["methods"][name]["stops_caught"] / RULES["methods"][name]["stops"]

# Strava Engineering, "Improving Auto-Pause for Everyone", 16 Dec 2014: its GPS-based pause for runners sometimes took
# 5 s or more of standing still to pause, and in its average case 7 s of each 20-second stop were still counted.
NAMES = {"gemma3:27b": "Gemma 3 27B", "llama3.1:8b": "Llama 3.1 8B", "qwen2.5:14b": "Qwen 2.5 14B", "phi4:14b": "Phi-4 14B",
         "mistral-small:24b": "Mistral Small 24B"}
SAMPLE_GPS, SAMPLE_MINE = S["Rule, one low reading"]["all"], mem["part_c_arrival_timer_on_sample"]
SAMPLE_QUICK = mem["part_c_backdated_rule_on_sample"]     # a GPS pause back-dated after one slow reading, with no memory
ALLM = mem["part_c_language_models_on_every_visit"]       # the five language models, without memory, on every visit
EALL = mem["part_c_errors_on_every_visit"]                # did each way pause at all during a visit, on every visit
GEMMA = ALLM["gemma3:27b"]
both = lambda e: dict(missed=e["stops"] - e["stops_caught"], stops=e["stops"], wrong=e["passes_paused"], passes=e["passes"])
QUICK, MINE = D["One low reading, back-dated"], D["Counted from arrival, armed by memory"]
MINE_STOPS = mem["part_c_errors_on_every_visit"]["Counted from arrival, armed by memory"]["stops"]
STRAVA = dict(notice_s=5, lost_s=7, stop_s=20)

data = dict(
    author=AUTHOR, strava=STRAVA,
    hand=dict(initial=HAND["initial_act_s"], tap=HAND["unlock_tap_s"], mental=HAND["mental_act_s"],
              one=HAND["one_pause_by_hand_s"], total=HAND["one_pause_by_hand_s"]),   # by hand, the timer counts the seconds before the pause lands
    lost=dict(none=D["No automatic pause"][KEY], gps=D["One low reading"][KEY], hand=HAND["one_pause_by_hand_s"],
              armed=D["Counted from arrival, armed by memory"][KEY], quick=D["One low reading, back-dated"][KEY]),
    own_typical=D["Counted from arrival, own memory, first visits included"]["median_counted_s_per_stop"],   # one runner's own memory
    typical=dict(stop=D["No automatic pause"]["median_stop_s"], gps=D["One low reading"]["median_counted_s_per_stop"],   # medians per stop
                 armed=D["Counted from arrival, armed by memory"]["median_counted_s_per_stop"], quick=D["One low reading, back-dated"]["median_counted_s_per_stop"]),
    llm=dict(lost=GEMMA["median_s"],                                                          # one language model, on every stop
             lost_memory=mem["part_c_seconds_lost_on_sample"]["Gemma 27B, with memory"]["median_s"],
             stops=GEMMA["stops"]),
    model=dict(min_history=mem["constants"]["min_history"], slow_mps=mem["constants"]["slow_mps"],
               zone_m=mem["constants"]["zone_m"], hold_m=mem["constants"]["hold_m"],    # the settings shown on the model diagram
               save_s=round(D["Two low readings, back-dated"][KEY] - D["One low reading, back-dated"][KEY], 1),
               cost_s=round((D["One low reading, back-dated"]["running_removed_s_per_100_passes"]
                             - D["Two low readings, back-dated"]["running_removed_s_per_100_passes"]) / 100, 2)),
    wrong=dict(gps=D["One low reading"]["passes_paused"] / D["One low reading"]["passes"],          # share of run-throughs wrongly paused
               mine=D["Counted from arrival, armed by memory"]["passes_paused"] / D["Counted from arrival, armed by memory"]["passes"],
               llm=GEMMA["passes_paused"] / GEMMA["passes"],
               passes=D["One low reading"]["passes"]),
    llm_mean=GEMMA["mean_s"],
    test=next(dict(t=x["t"], df=x["df"]) for x in mem["part_e_paired_t_tests_across_runners"] if "counted from arrival, armed" in x["comparison"]),
    box=dict(none=dict(D["No automatic pause"]["spread_counted_s_per_stop"], mean=D["No automatic pause"][KEY]),            # five-number summaries for the box plot
             gps=dict(D["One low reading"]["spread_counted_s_per_stop"], mean=D["One low reading"][KEY]),
             mine=dict(D["Counted from arrival, armed by memory"]["spread_counted_s_per_stop"], mean=D["Counted from arrival, armed by memory"][KEY]),
             quick=dict(QUICK["spread_counted_s_per_stop"], mean=QUICK[KEY]),
             hand=dict(q1=HAND["counted_per_stop_quartiles_s"][0], median=HAND["counted_per_stop_s"], q3=HAND["counted_per_stop_quartiles_s"][1], mean=HAND["counted_per_stop_s"])),
    llms=[dict(name=NAMES.get(k, k), mean=v["mean_s"], wrong=v["passes_paused"] / v["passes"],
               caught=v["stops_caught"], stops=v["stops"], **v["spread"])
          for k, v in ALLM.items()],
    # both kinds of error on the same sample of visits, in the row order of the box plot
    errors=[dict(missed=GEMMA["stops"], stops=GEMMA["stops"], wrong=0, passes=GEMMA["passes"])]
           + [both(v) for v in ALLM.values()]
           + [both(EALL["Plain GPS pause"]),
              dict(missed=None, wrong=None),          # by hand: the estimate times a successful pause, it does not observe errors
              both(EALL["Back-dated GPS pause"]),
              both(EALL["Counted from arrival, armed by memory"])],
    # what memory changes against the back-dated GPS pause: real running time wrongly taken off, and run-throughs wrongly paused
    removed=dict(quick=QUICK["running_removed_s_per_100_passes"], mine=MINE["running_removed_s_per_100_passes"]),
    wrong_all=dict(quick=QUICK["passes_paused"] / QUICK["passes"], mine=MINE["passes_paused"] / MINE["passes"]),
    test_wrong=next(dict(t=x["t"], df=x["df"]) for x in mem["part_e_paired_t_tests_across_runners"]
                    if "wrongly paused: every low reading vs counted from arrival" in x["comparison"]),
    sample=dict(stops=GEMMA["stops"], passes=GEMMA["passes"]),      # the error counts now cover every stop and every run-through
    crossing=dict(runners=len(per_runner), stopped=sum(c["stop"] > 0 for c in per_runner.values()),
                  passed=sum(c["stop"] == 0 and c["pass"] > 0 for c in per_runner.values())),
    counts=dict(runs=scan["runs"], runners=scan["runners"], signalized=scan["signalized"], visits=RULES["visits"],
                stops=RULES["methods"]["Rule armed by memory"]["stops"]),
    own_bins=[[label, b["stop_share"]] for label, b in OWN["stop_share_by_memory"].items()],
    own_rare=OWN["stop_share_where_memory_is_5pct_or_less"], own_often=OWN["stop_share_where_memory_is_over_40pct"],
    caught_mem=caught("Rule armed by memory"), caught_rand=caught("Rule armed at random"),
    arm_stops=mem["constants"]["arm_stops"],
    nothing_left=MINE["stops_with_nothing_left"] / MINE_STOPS,      # share of stops at which the whole wait is taken back
    map_only=dict(mean=D["Counted from arrival, every mapped crossing"][KEY],
                  wrong=D["Counted from arrival, every mapped crossing"]["passes_paused"] / D["Counted from arrival, every mapped crossing"]["passes"]),
    sweep=[[b["arm_at"], b[KEY]] for b in mem["part_d_threshold_sweep_back_dated"]],
    sweep_typical=[[b["arm_at"], b["median_counted_s_per_stop"]] for b in mem["part_d_threshold_sweep_back_dated"]],
    gemma=dict(rule=S["Rule armed by memory"]["all"]["stops_caught"], rule_no_memory=S["Rule, two low readings"]["all"]["stops_caught"],
               wrong=[S[k]["all"]["passes_paused"] for k in ("Rule, two low readings", "Rule armed by memory", "Gemma 27B, no memory", "Gemma 27B, with memory")],
               passes=S["Rule armed by memory"]["all"]["passes"], with_memory=S["Gemma 27B, with memory"]["all"]["stops_caught"],
               no_memory=S["Gemma 27B, no memory"]["all"]["stops_caught"], of=S["Rule armed by memory"]["all"]["stops"]),
)
page = (HERE / "story_template.html").read_text(encoding="utf-8")
assert page.count("/*__DATA__*/null") == 1
OUT.write_text(page.replace("/*__DATA__*/null", json.dumps(data, ensure_ascii=False)), encoding="utf-8")
print("wrote", OUT.relative_to(HERE.parents[3]), f"- {OUT.stat().st_size // 1024} KB")
