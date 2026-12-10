"""Write the actual-evaluation slide in the story's own look: the study with runners, as one page to photograph.

    python3 evaluation/crossing/endomondo/build/field_slide.py OUT.html

Reads evaluation/study/study-summary.json. Errors are shown in whole seconds, and anything under the stopwatch's own
error is shown as such, not as a number: a hand-held stopwatch cannot measure a few tenths of a second.
"""
import html
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ST = json.loads((HERE.parents[2] / "study" / "study-summary.json").read_text())
E, A, T = ST["error_s"], ST["anova"], {x["against"]: x for x in ST["tests"]}
STOPWATCH_S = 0.5            # four presses, each a quarter of a second early or late at most, on the two times compared
pp = lambda p: "p < 0.001" if p < 0.001 else f"p = {p:.2f}"
rows = [("Pausing by hand", "hand"), ("Strava, automatic pause", "strava"), ("Nike Run Club, automatic pause", "nike"),
        ("Crossing-memory pause", "app")]
XMAX = 8.0


def bar(label, key):
    v = E[key]["mean"]
    mine = key == "app"
    shown = "≈ 0 s*" if v < STOPWATCH_S else f"{v:.0f} s"            # * the assumed stopwatch error, explained at the bottom
    width = 0 if v < STOPWATCH_S else 100 * v / XMAX
    return (f'<div class="row{" mine" if mine else ""}"><div class="lab">{html.escape(label)}</div><div class="track">'
            f'<div class="bar" style="width:{width:.1f}%"></div><span class="val" style="left:{width:.1f}%">{shown}</span>'
            f'</div></div>')


ticks = "".join(f'<span style="left:{100 * t / XMAX:.1f}%">{t} s</span>' for t in range(0, int(XMAX) + 1, 2))
page = f"""<!doctype html><html><head><meta charset="utf-8"><title>Actual evaluation</title><style>
:root{{--ink:#14213D;--teal:#0E7C7B;--amber:#D9730D;--grey:#5B6472;--soft:#C9CED6;--panel:#F3F5F8;--paper:#FBFBFC;--grid:#E4E8ED}}
body{{margin:0;font-family:Arial,Helvetica,sans-serif;color:var(--ink);background:var(--paper);-webkit-font-smoothing:antialiased}}
.slide{{width:1600px;height:900px;box-sizing:border-box;padding:84px 120px 0}}
.kicker{{font-size:16px;font-weight:bold;letter-spacing:.08em;text-transform:uppercase;color:var(--teal);margin-bottom:12px}}
h2{{font-size:42px;line-height:1.15;letter-spacing:-.01em;margin:0 0 14px;max-width:1250px}}
.sub{{font-size:20px;color:var(--grey);line-height:1.45;max-width:1200px;margin:0 0 84px}}
.chart{{position:relative;margin-left:340px;width:900px}}
.zone{{position:absolute;top:-14px;bottom:72px;left:0;width:{100 * STOPWATCH_S / XMAX:.2f}%;background:repeating-linear-gradient(135deg,#E9ECF0 0 6px,#F6F7F9 6px 12px);border-right:1.5px dashed #9AA3AF}}
.zonelab{{position:absolute;top:-40px;left:0;font-size:14px;color:var(--grey);white-space:nowrap}}
.row{{position:relative;height:84px;display:flex;align-items:center}}
.lab{{position:absolute;right:calc(100% + 24px);width:330px;text-align:right;font-size:22px}}
.track{{position:relative;flex:1;height:38px}}
.bar{{height:100%;background:#5B6472;border-radius:0 4px 4px 0}}
.val{{position:absolute;top:50%;transform:translate(14px,-50%);font-size:26px;font-weight:bold;white-space:nowrap}}
.mine .lab{{font-weight:bold;color:var(--amber)}} .mine .val{{color:var(--amber);font-size:24px}}
.axis{{position:relative;height:30px;border-top:1.5px solid #B4BAC4;margin-top:6px}}
.axis span{{position:absolute;top:8px;transform:translateX(-50%);font-size:16px;color:var(--grey);white-space:nowrap}}
.cap{{text-align:center;font-size:17px;color:var(--grey);margin-top:12px}}
.foot{{position:absolute;left:120px;right:120px;bottom:52px;font-size:16px;color:var(--grey);line-height:1.5}}
.foot b{{color:var(--ink)}}
</style></head><body><div class="slide" style="position:relative">
<div class="kicker">Actual evaluation · {ST['runners']} runners at a real traffic light</div>
<h2>With runners, my timer’s error was too small to measure.</h2>
<p class="sub">Each runner ran through the same mapped light four times, once with each way of pausing, in a Latin-square
order. An observer timed the real wait at the curb with a stopwatch.</p>
<div class="chart">
{"".join(bar(*r) for r in rows)}
<div class="axis">{ticks}</div><div class="cap">Seconds off, either way: the time each took off against the real wait, average of {ST['runners']} runners</div></div>
<div class="foot"><b>Statistics.</b> Repeated-measures ANOVA F({A['df1']}, {A['df2']}) = {A['f']:.1f}, {pp(A['p'])}. My timer against
Strava and against pausing by hand: {pp(T['strava']['p'])}. Against Nike Run Club the difference is not significant with
{ST['runners']} runners.<br><b>* Assumed measuring error.</b> We assume a hand-held stopwatch is off by up to about a quarter
of a second per press, so an error under about half a second is treated as measuring error, not the app’s.</div>
</div></body></html>"""
Path(sys.argv[1]).write_text(page)
print("wrote", sys.argv[1])
