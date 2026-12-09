"""Compose the opening crosswalk photo and the four run-timer displays."""
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

here = Path(__file__).resolve().parent
figures = here / "figures"
summary = json.loads((here.parent / "memory-summary.json").read_text())
times = summary["part_d_time_still_counted"]
wait = round(times["No automatic pause"]["median_stop_s"])
readings = [
    ("Left running", wait),
    ("GPS pause", round(times["One low reading"]["median_counted_s_per_stop"])),
    ("Manual pause¹", round(summary["hand_pause_model"]["counted_per_stop_s"])),
    ("Crossing memory", round(times["Counted from arrival, armed by memory"]["median_counted_s_per_stop"])),
]

panel_width, gutter, height = 596, 6, 690
width = 3 * panel_width + 2 * gutter
canvas = Image.new("RGB", (width, height + 228), "white")
panels = [
    ("teaser-crosswalk.png", 0, f"Wait at the curb · {wait} s"),
    ("teaser-walk-then-run.png", 0, "Walk across on green"),
    ("teaser-walk-then-run.png", 1, "Run on the far sidewalk"),
]
for index, (filename, side, _) in enumerate(panels):
    with Image.open(figures / filename) as source:
        half = source.width // 2
        frame = source.crop((side * half + 4, 0, (side + 1) * half - 4, source.height))
        frame = ImageOps.fit(frame, (panel_width, height), method=Image.Resampling.LANCZOS)
        canvas.paste(frame, (index * (panel_width + gutter), 0))
draw = ImageDraw.Draw(canvas)
font_dir = Path("/System/Library/Fonts/Supplemental")


def font(name, size):
    return ImageFont.truetype(str(font_dir / name), size)


ink = "#193b3c"
for index, (_, _, label) in enumerate(panels):
    x = index * (panel_width + gutter)
    draw.text((x, height + 25), label, font=font("Arial Bold.ttf", 32), fill=ink)

gap = 14
tile_width = (width - 3 * gap) // 4
for i, (method, seconds) in enumerate(readings):
    x = i * (tile_width + gap)
    y = height + 84
    fill = "#115b54" if i == 3 else "#243536"
    draw.rounded_rectangle((x, y, x + tile_width, y + 143), 17, fill=fill)
    draw.text((x + 24, y + 16), method, font=font("Arial.ttf", 35), fill="white")
    minutes, remainder = divmod(12 * 60 + seconds, 60)
    draw.text((x + 24, y + 54), f"{minutes:02}:{remainder:02}",
              font=font("DIN Alternate Bold.ttf", 75), fill="white")

canvas.save(figures / "fig-teaser.png")
