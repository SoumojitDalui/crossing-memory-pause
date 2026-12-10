"""Build the presentation from the story (submission/running-timer-story.html): one slide for every beat of the story,
exactly as it looked when presented, then the field test with runners, then the closing slide.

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
from pptx.util import Inches

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SUBMISSION = ROOT / "submission"
SOFFICE = os.environ.get("SOFFICE", "soffice")
STORY = SUBMISSION / "running-timer-story.html"
STUDY = json.loads((ROOT / "evaluation" / "study" / "study-summary.json").read_text())
E = STUDY["error_s"]

FIELD_NOTE = (
    f"Last, I tested it with runners at a real traffic light. {STUDY['runners']} runners each ran through the same light "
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
    subprocess.run(["node", str(HERE / "story_frames.cjs"), str(STORY), str(tmp / "frames"), str(tmp / "field.html")], check=True,
                   stdout=subprocess.DEVNULL)
    notes = json.loads((tmp / "frames" / "notes.json").read_text())
    slides = [(tmp / "frames" / f"beat-{i:02d}.jpg", n) for i, n in enumerate(notes, 1)]
    slides.insert(len(slides) - 1, (tmp / "frames" / "extra-1.jpg", FIELD_NOTE))       # the field test, before the thank-you

    deck = Presentation()
    deck.slide_width, deck.slide_height = Inches(13.333), Inches(7.5)
    for picture, note in slides:
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        slide.shapes.add_picture(str(picture), 0, 0, width=deck.slide_width, height=deck.slide_height)
        slide.notes_slide.notes_text_frame.text = note
    deck.save(SUBMISSION / "running-timer.pptx")
subprocess.run([SOFFICE, "--headless", "--convert-to", "pdf", "--outdir", str(SUBMISSION), str(SUBMISSION / "running-timer.pptx")],
               check=True, stdout=subprocess.DEVNULL)

# the presenter's script: one paragraph per slide, in place of the scripts of the earlier three-slide deck
md = SUBMISSION / "presenter-notes.md"
text = md.read_text()
script = "## Script, slide by slide\n\n" + "\n\n".join(
    f"**Slide {k}.** {note}" for k, (_, note) in enumerate(slides, 1)) + "\n\n"
start = text.index("## Slide 1") if "## Slide 1" in text else text.index("## Script, slide by slide")
text = text[:start] + script + text[text.index("## Likely questions"):]
text = re.sub(r"The three scripts match the speaker notes inside `running-timer.pptx`\.[^\n]*",
              "The script below matches the speaker notes inside `running-timer.pptx`, one slide for each beat of the story.", text)
md.write_text(text)
words = sum(len(n.split()) for _, n in slides)
print(f"wrote running-timer.pptx and .pdf: {len(slides)} slides; script {words} words, about {words / 130:.1f} minutes spoken")
