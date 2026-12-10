"""Cut the screen recording of two real runs into the demo video: an introduction, then the two runs with captions,
long waits sped up and idle stretches left out. Landscape 1920 x 1080, the phone on the left, what happens on the right.

    python3 evaluation/crossing/endomondo/build/demo_video.py RECORDING.MP4 OUT.mp4 [--intro]

The introduction is recorded separately, so the title and explanation cards are left out unless --intro is given.

Needs ffmpeg and Pillow. The times below are seconds into the recording RPReplay_Final1796868438.MP4 (9 December 2026,
Circle Road at Shirley Kenny Drive): a first visit, when the crossing is not saved yet, and a second visit to it.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1920, 1080, 30
BG, INK, TEAL, AMBER, GREY = "#F7F6F2", "#14213D", "#0E7C7B", "#B8581A", "#4A5568"
FONTS = Path("/System/Library/Fonts/Supplemental")
font = lambda name, size: ImageFont.truetype(str(FONTS / name), size)
PHONE_H = 1000
PHONE_W = round(1170 * PHONE_H / 2532)
PX, PY = 190, (H - PHONE_H) // 2

INTRO = [  # (seconds, label, title, body)
    (4.5, "", "The crossing-memory pause", "A run timer that remembers the crossing\n\nSoumojit Dalui  ·  CSE 518  ·  Stony Brook University"),
    (6.5, "THE PROBLEM", "A red light should not count as running.",
     "Most run timers keep counting while you wait at the light. An automatic pause reacts late, and pausing by hand "
     "means taking out your phone at every light."),
    (6.5, "THE IDEA", "Remember where runners stop.",
     "This timer remembers crossings with traffic lights. When you arrive at one it starts counting. If you stop, the "
     "whole wait comes off your time. If the light is green, nothing changes."),
    (5.0, "WHAT FOLLOWS", "Two runs through the same light, on a real phone.",
     "Recorded on an iPhone at Circle Road and Shirley Kenny Drive, Stony Brook University.\n\n"
     "1  ·  The first visit: the crossing is not saved yet.\n2  ·  The next visit: the crossing is saved."),
]
SEGMENTS = [  # (from s, to s, speed, label, title, body)
    (0, 29, 3, "RUN 1  ·  FIRST VISIT", "Start, and run to the light.",
     "The phone has no saved crossings yet, so the timer only knows what GPS tells it."),
    (29, 46, 1, "RUN 1  ·  FIRST VISIT", "Stop at the light.",
     "After two slow readings the timer asks the map whether this is a crossing. The map shows traffic lights, so it "
     "pauses and takes back the wait since the first slow reading: −12 s."),
    (46, 118, 12, "RUN 1  ·  FIRST VISIT", "Waiting at the red light.",
     "The clock stands still. Every second of the wait comes off the time."),
    (118, 132, 1, "RUN 1  ·  FIRST VISIT", "Green: run on.",
     "The timer runs again as soon as I move away. 90 s of waiting came off, and the crossing is now saved on this phone."),
    (132, 153, 4, "RUN 1  ·  FIRST VISIT", "Run to the finish.", ""),
    (153, 160, 1, "RUN 1  ·  RESULT", "2:32 start to end. Run time 1:02.",
     "The 1 min 30 s waited at the crossing is not counted as running."),
    (258, 270, 2, "RUN 2  ·  NEXT VISIT", "A new run, same route.", "The crossing from the first run is saved on the phone."),
    (270, 286, 3, "RUN 2  ·  NEXT VISIT", "Run to the light again.", ""),
    (286, 313, 1, "RUN 2  ·  NEXT VISIT", "The crossing is saved, so the count starts on arrival.",
     "Arriving starts a count. On the first slow reading the timer pauses and takes off the whole wait since I arrived: "
     "−12 s at once, without waiting for proof of a stop."),
    (313, 340, 4, "RUN 2  ·  NEXT VISIT", "Run to the finish.", ""),
    (340, 347, 1, "RUN 2  ·  RESULT", "1:12 start to end. Run time 0:54.",
     "18 s waited at the crossing, all of it taken off."),
]
OUTRO = (6.0, "IN SHORT", "The first visit finds the light on the map.\nEvery visit after counts from arrival.",
         "Try it: soumojitdalui.github.io/crossing-memory-pause/timer")


def wrap(draw, text, f, width):
    lines = []
    for para in text.split("\n"):
        words, line = para.split(" "), ""
        for w in words:
            trial = (line + " " + w).strip()
            if draw.textlength(trial, font=f) <= width or not line:
                line = trial
            else:
                lines.append(line); line = w
        lines.append(line)
    return lines


def text_block(draw, x, y, width, label, title, body, title_size=58):
    if label:
        draw.text((x, y), label, font=font("Arial Bold.ttf", 26), fill=TEAL); y += 56
    ft = font("Arial Bold.ttf", title_size)
    for line in wrap(draw, title, ft, width):
        draw.text((x, y), line, font=ft, fill=INK); y += round(title_size * 1.2)
    y += 26
    fb = font("Arial.ttf", 36)
    for line in wrap(draw, body, fb, width):
        draw.text((x, y), line, font=fb, fill=GREY); y += 52 if line else 26
    return y


def card(path, label, title, body):
    im = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(im)
    if not label:                                            # the title card
        fz = font("Georgia Bold.ttf", 92) if (FONTS / "Georgia Bold.ttf").exists() else font("Arial Bold.ttf", 92)
        d.text((W // 2, 400), title, font=fz, fill=INK, anchor="mm")
        lines = body.split("\n")
        d.text((W // 2, 520), lines[0], font=font("Georgia Italic.ttf", 46) if (FONTS / "Georgia Italic.ttf").exists() else font("Arial Italic.ttf", 46), fill=TEAL, anchor="mm")
        d.text((W // 2, 640), lines[-1], font=font("Arial.ttf", 32), fill=GREY, anchor="mm")
        d.rectangle((W // 2 - 60, 580, W // 2 + 60, 584), fill=TEAL)
    else:
        text_block(d, 260, 330, 1400, label, title, body, title_size=72)
    im.save(path)


def panel(path, label, title, body, speed):
    im = Image.new("RGB", (W, H), BG)
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0)); sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle((PX - 6, PY - 6 + 10, PX + PHONE_W + 6, PY + PHONE_H + 6 + 10), 34, fill=(20, 33, 61, 70))
    im.paste(shadow.filter(ImageFilter.GaussianBlur(18)), (0, 0), shadow.filter(ImageFilter.GaussianBlur(18)))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((PX - 8, PY - 8, PX + PHONE_W + 8, PY + PHONE_H + 8), 30, fill="#0B1222")
    y = text_block(d, 800, 300, 960, label, title, body)
    if speed != 1:                                           # sped-up parts say so
        f = font("Arial Bold.ttf", 30); t = f"{speed}× speed"
        tw = d.textlength(t, font=f)
        d.rounded_rectangle((800, y + 30, 800 + tw + 44, y + 30 + 54), 27, fill="#E9E4DA")
        d.text((822, y + 57), t, font=f, fill=AMBER, anchor="lm")
    im.save(path)


def run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def main(src, out, intro=False):
    tmp = Path(tempfile.mkdtemp(prefix="demo-video-"))
    parts = []
    enc = ["-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(FPS)]
    for i, (sec, label, title, body) in enumerate((INTRO if intro else []) + [OUTRO]):
        png = tmp / f"card{i}.png"; card(png, label, title, body)
        mp4 = tmp / f"card{i}.mp4"
        run(["ffmpeg", "-y", "-loop", "1", "-t", str(sec), "-i", str(png), "-vf",
             f"fade=t=in:st=0:d=0.4,fade=t=out:st={sec - 0.4}:d=0.4", *enc, str(mp4)])
        parts.append(mp4)
    outro = parts.pop()
    for i, (a, b, speed, label, title, body) in enumerate(SEGMENTS):
        png = tmp / f"panel{i}.png"; panel(png, label, title, body, speed)
        mp4 = tmp / f"seg{i}.mp4"
        run(["ffmpeg", "-y", "-ss", str(a), "-to", str(b), "-i", src, "-loop", "1", "-i", str(png), "-filter_complex",
             f"[0:v]setpts=(PTS-STARTPTS)/{speed},fps={FPS},scale={PHONE_W}:{PHONE_H}:flags=lanczos[ph];"
             f"[1:v][ph]overlay={PX}:{PY}:shortest=1,format=yuv420p", "-an", *enc, str(mp4)])
        parts.append(mp4)
    parts.append(outro)
    (tmp / "list.txt").write_text("".join(f"file '{p}'\n" for p in parts))
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(tmp / "list.txt"), "-f", "lavfi", "-i",
         "anullsrc=channel_layout=stereo:sample_rate=48000", "-shortest", "-c:v", "copy", "-c:a", "aac",
         "-movflags", "+faststart", out])
    print("wrote", out)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], intro="--intro" in sys.argv[3:])
