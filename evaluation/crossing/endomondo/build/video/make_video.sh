#!/bin/bash
# Build the three-minute video: speak each line of narration.json, record the presentation and the app holding every
# step for the length of its line, and put the two together.
#
#   NODE_PATH=/path/to/node_modules ./make_video.sh [first_n_steps]
#
# Needs macOS `say`, ffmpeg, Node with Playwright (Chromium), and python3. VOICE and RATE can be set in the environment.
# Writes submission/running-timer-video.mp4 and, next to it, a silent copy for recording your own voice over.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../../../../.." && pwd)"
WORK="$HERE/work"
STORY="$ROOT/submission/running-timer-story.html"
APP="$ROOT/timer"
VOICE="${VOICE:-Samantha}"
RATE="${RATE:-172}"
FIRST="${1:-}"
mkdir -p "$WORK"
find "$WORK" -maxdepth 1 -type f \( -name 'line-*.aiff' -o -name '*.webm' -o -name 'timeline.json' -o -name 'durations.json' \) -delete

# 1. one audio file per step, and how long each lasts
python3 - "$HERE/narration.json" "$WORK" "$VOICE" "$RATE" <<'PY'
import json, subprocess, sys
lines, work, voice, rate = [step["say"] for step in json.load(open(sys.argv[1]))], sys.argv[2], sys.argv[3], sys.argv[4]
durations = []
for i, line in enumerate(lines):
    out = f"{work}/line-{i:02d}.aiff"
    subprocess.run(["say", "-v", voice, "-r", rate, "-o", out, line], check=True)
    seconds = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", out],
                                   check=True, capture_output=True, text=True).stdout)
    durations.append(round(seconds, 2))
json.dump(durations, open(f"{work}/durations.json", "w"))
print("narration:", round(sum(durations), 1), "s in", len(durations), "lines;", sum(len(l.split()) for l in lines), "words")
PY

# 2. the picture
node "$HERE/record.cjs" "$STORY" "$APP" "$HERE/narration.json" "$WORK/durations.json" "$WORK" $FIRST

# 3. narration placed at each step's start, then both into one file
python3 - "$WORK" "$ROOT/submission" <<'PY'
import json, subprocess, sys
work, out = sys.argv[1], sys.argv[2]
t = json.load(open(f"{work}/timeline.json"))
cut = max(0.0, t["starts"][0] - 0.3)                     # drop the moment before the page has loaded
n = len(t["starts"])
inputs, parts = [], []
for i, start in enumerate(t["starts"]):
    inputs += ["-i", f"{work}/line-{i:02d}.aiff"]
    ms = int(round((start - cut) * 1000))
    parts.append(f"[{i + 1}:a]adelay={ms}|{ms}[a{i}]")
mix = ";".join(parts) + ";" + "".join(f"[a{i}]" for i in range(n)) + f"amix=inputs={n}:normalize=0,apad[voice]"
picture = ["-ss", f"{cut:.2f}", "-i", t["video"]]
encode = ["-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p", "-r", "30", "-movflags", "+faststart"]
subprocess.run(["ffmpeg", "-y", "-v", "error", *picture, *inputs, "-filter_complex", mix, "-map", "0:v", "-map", "[voice]",
                *encode, "-c:a", "aac", "-b:a", "160k", "-shortest", f"{out}/running-timer-video.mp4"], check=True)
subprocess.run(["ffmpeg", "-y", "-v", "error", *picture, "-an", *encode, f"{out}/running-timer-video-silent.mp4"], check=True)
length = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f"{out}/running-timer-video.mp4"],
                        check=True, capture_output=True, text=True).stdout.strip()
print("wrote running-timer-video.mp4,", length, "s")
PY
