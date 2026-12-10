"""Build the presentation from the story (submission/running-timer-story.html): the beats that carry the story, each
animation held at the moment that shows it complete, with a few words beside the ones that need them; then the field
test with runners, then the closing slide. Steps that only build up a later picture are left out, and their speaker
notes are joined to that picture's slide.

    R=~/.cache/codex-runtimes/codex-primary-runtime/dependencies
    SOFFICE=$R/bin/override/soffice NODE_PATH=$R/node/node_modules $R/python/bin/python3 \
        evaluation/crossing/endomondo/build/build_story_deck.py

It rebuilds the story (build_story.py), writes the field-test slide (field_slide.py), photographs every beat with
Playwright (story_frames.cjs), and writes submission/running-timer.pptx and .pdf with each beat's speaker note. The
scripts in submission/presenter-notes.md are replaced by these notes; its course concepts and questions are kept.
"""
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SUBMISSION = ROOT / "submission"
SOFFICE = os.environ.get("SOFFICE", "soffice")
STORY = SUBMISSION / "running-timer-story.html"
STUDY = json.loads((ROOT / "evaluation" / "study" / "study-summary.json").read_text())
E = STUDY["error_s"]
MEM = json.loads((HERE.parent / "memory-summary.json").read_text())
D, HAND = MEM["part_d_time_still_counted"], MEM["hand_pause_model"]
LLM = [v["median_s"] for v in MEM["part_c_language_models_on_every_visit"].values()]
WAIT = D["No automatic pause"]["median_stop_s"]
# (beat, the moment its animation is held at, the beats whose notes join it): 1 title, 2 the problem, 3–4 the ways we
# have, 5 the idea, 6–11 the model built up step by step, 12–14 the test and the answer, 15 thank you
PLAN = [(1, None, [1]), (2, 14.0, [2]), (4, 7.1, [3, 4]), (5, 6.5, [5]), (11, None, list(range(6, 12))),
        (14, None, [12, 13, 14]), ("field", None, []), (15, None, [15])]
INK, TEAL, AMBER, GREY = "14213D", "0E7C7B", "D9730D", "5B6472"


def words(slide, x, y, w, h, paragraphs, align=PP_ALIGN.LEFT):
    """paragraphs: a list of (text, size, colour, bold)."""
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)); frame = box.text_frame; frame.word_wrap = True
    for k, (text, size, colour, bold) in enumerate(paragraphs):
        para = frame.paragraphs[0] if k == 0 else frame.add_paragraph(); para.alignment = align; para.space_after = Pt(6)
        run = para.add_run(); run.text = text; run.font.name = "Arial"; run.font.size = Pt(size); run.font.bold = bold
        run.font.color.rgb = RGBColor.from_string(colour)


# what the held animations do not say by themselves
ASIDE = {
    2: lambda sl: words(sl, 0.45, 2.3, 2.05, 3.5, [("THE PROBLEM", 11, TEAL, True), ("A red light", 20, INK, True),
                                                  (f"I stop and wait. The timer does not know, so the whole {WAIT:.0f} s go "
                                                   "into my time and my pace looks slower.", 12.5, GREY, False)]),
    4: lambda sl: [words(sl, 10.95, y, 2.2, 0.9, [(big, 22, AMBER, True), (small, 11, GREY, False)]) for y, big, small in (
        (1.72, f"{HAND['one_pause_by_hand_s']:.0f} s lost", "phone out, unlock, find the button, tap: counted until the pause lands"),
        (3.42, f"{D['One low reading']['median_counted_s_per_stop']:.0f} s lost", "it needs two slow readings to notice the stop"),
        (5.1, f"{min(LLM):g}–{max(LLM):g} s lost", "five models; most answer RUN for too long"))],
}

FIELD_NOTE = (
    f"Then the actual evaluation, with runners at a real traffic light. {STUDY['runners']} runners each ran through the same light "
    "four times, once with each way of pausing, in a balanced order, and I timed the real wait at the curb with a "
    f"stopwatch. Pausing by hand was off by about {E['hand']['mean']:.0f} seconds, almost what the keystroke-level model "
    f"predicted. Strava’s automatic pause was off by about {E['strava']['mean']:.0f}. Nike Run Club came close, about "
    f"{E['nike']['mean']:.0f} second. My timer’s error was smaller than a stopwatch can measure: in effect it took off "
    "exactly the wait. Against Strava and pausing by hand the difference is significant; against Nike, "
    f"{STUDY['runners']} runners are not enough to tell.")

subprocess.run(["python3", "-B", str(HERE / "build_story.py")], check=True, stdout=subprocess.DEVNULL)
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    subprocess.run(["python3", "-B", str(HERE / "field_slide.py"), str(tmp / "field.html")], check=True, stdout=subprocess.DEVNULL)
    beats = ",".join(f"{b}" + (f"@{t}" if t is not None else "") for b, t, _ in PLAN if b != "field")
    subprocess.run(["node", str(HERE / "story_frames.cjs"), str(STORY), str(tmp / "frames"), str(tmp / "field.html")], check=True,
                   stdout=subprocess.DEVNULL, env={**os.environ, "STORY_BEATS": beats})
    notes = json.loads((tmp / "frames" / "notes.json").read_text())
    slides = [(tmp / "frames" / "extra-1.jpg", FIELD_NOTE, None) if b == "field" else
              (tmp / "frames" / f"beat-{b:02d}.jpg", " ".join(notes[k - 1] for k in joined), b) for b, _, joined in PLAN]

    deck = Presentation()
    deck.slide_width, deck.slide_height = Inches(13.333), Inches(7.5)
    for picture, note, beat in slides:
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        slide.shapes.add_picture(str(picture), 0, 0, width=deck.slide_width, height=deck.slide_height)
        if beat in ASIDE:
            ASIDE[beat](slide)
        slide.notes_slide.notes_text_frame.text = note
    deck.save(SUBMISSION / "running-timer.pptx")
subprocess.run([SOFFICE, "--headless", "--convert-to", "pdf", "--outdir", str(SUBMISSION), str(SUBMISSION / "running-timer.pptx")],
               check=True, stdout=subprocess.DEVNULL)

# the presenter's script: one paragraph per slide, in place of the scripts of the earlier three-slide deck
md = SUBMISSION / "presenter-notes.md"
text = md.read_text()
script = "## Script, slide by slide\n\n" + "\n\n".join(
    f"**Slide {k}.** {note}" for k, (_, note, _) in enumerate(slides, 1)) + "\n\n"
start = text.index("## Slide 1") if "## Slide 1" in text else text.index("## Script, slide by slide")
text = text[:start] + script + text[text.index("## Likely questions"):]
text = re.sub(r"The three scripts match the speaker notes inside `running-timer.pptx`\.[^\n]*",
              "The script below matches the speaker notes inside `running-timer.pptx`.", text)
md.write_text(text)
spoken = sum(len(n.split()) for _, n, _ in slides)
print(f"wrote running-timer.pptx and .pdf: {len(slides)} slides; script {spoken} words, about {spoken / 130:.1f} minutes spoken")
