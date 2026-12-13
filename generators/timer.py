"""
Countdown / Timer generator (plugin for main.py)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PIL import ImageDraw  # noqa: E402

from _common import (ease_out, finish, make_font_loader, new_layer, open_video,  # noqa: E402
                     parse_color, video_settings)

NAME = "Countdown / Timer"
DESCRIPTION = ("A big countdown (or count-up) timer.\n"
               "Output .mp4 = colored/green background, .webm / .mov = transparent.")

SETTINGS = {
    # ---- timer
    "mode": {"group": "Timer", "label": "Mode", "type": "choice",
             "choices": ["count down", "count up"], "default": "count down"},
    "start": {"group": "Timer", "label": "Time (seconds)", "type": "int", "default": 10,
              "min": 1, "max": 36000, "help": "Counts down from this value / counts up to it."},
    "format": {"group": "Timer", "label": "Format", "type": "choice",
               "choices": ["seconds", "mm:ss", "hh:mm:ss", "seconds.decimals"],
               "default": "seconds"},
    "label": {"group": "Timer", "label": "Small text above", "type": "str", "default": "",
              "help": "Optional, e.g. 'Starting in'."},
    "end_text": {"group": "Timer", "label": "Text at the end", "type": "str", "default": "",
                 "help": "Optional, e.g. 'GO!'. Empty = shows the final number."},
    "end_hold": {"group": "Timer", "label": "Hold the end for (s)", "type": "float",
                 "default": 1.0, "min": 0, "max": 60},
    # ---- style
    "text_color": {"group": "Style", "label": "Text color", "type": "color",
                   "default": "#FFFFFF"},
    "outline_width": {"group": "Style", "label": "Outline width", "type": "int", "default": 0,
                      "min": 0, "max": 60},
    "outline_color": {"group": "Style", "label": "Outline color", "type": "color",
                      "default": "#000000"},
    "font": {"group": "Style", "label": "Font", "type": "path", "default": "", "mode": "open",
             "filetypes": [["Fonts", "*.ttf *.otf *.ttc"]],
             "help": "Font file OR a font name like Impact / Arial. Empty = default bold font."},
    "max_size": {"group": "Style", "label": "Max font size", "type": "int", "default": 500,
                 "min": 10, "max": 3000, "help": "Shrinks automatically to fit the screen."},
    "pop": {"group": "Style", "label": "Pop effect each second", "type": "bool", "default": True},
    # ---- video
    **video_settings("output/countdown.mp4"),
}


def fmt(v, kind):
    if kind == "mm:ss":
        v = int(v)
        return f"{v // 60:02d}:{v % 60:02d}"
    if kind == "hh:mm:ss":
        v = int(v)
        return f"{v // 3600:02d}:{(v // 60) % 60:02d}:{v % 60:02d}"
    if kind == "seconds.decimals":
        return f"{v:.2f}"
    return str(int(v))


def run(s):
    down = s["mode"] == "count down"
    start, kind = s["start"], s["format"]
    decimals = kind == "seconds.decimals"
    fg = parse_color(s["text_color"], "Text color")
    so = parse_color(s["outline_color"], "Outline color")
    sw = s["outline_width"]
    load = make_font_loader(s["font"], bold=True)

    writer, W, H = open_video(s)
    fps = writer.fps
    probe = ImageDraw.Draw(new_layer((10, 10)))

    def fit(text, max_w, max_h, limit):
        size = limit
        for _ in range(4):
            l, t, r, b = probe.textbbox((0, 0), text, font=load(size), stroke_width=sw)
            scale = min(1.0, max_w / max(1, r - l), max_h / max(1, b - t))
            if scale > 0.995:
                break
            size = max(8, int(size * scale))
        return size

    sample = "".join("8" if c.isdigit() else c for c in fmt(start, kind))
    num_size = fit(sample, 0.85 * W, 0.5 * H, s["max_size"])
    end_text = s["end_text"].strip()
    end_size = fit(end_text, 0.85 * W, 0.5 * H, s["max_size"]) if end_text else num_size
    label = s["label"].strip()
    label_px = max(12, int(num_size * 0.2)) if label else 0

    # ---- timeline: list of (text, px)
    main_frames = int(round(start * fps))
    hold_frames = int(round(s["end_hold"] * fps))
    timeline = []
    for i in range(main_frames):
        if decimals:
            t = i / fps
            v = max(0.0, start - t) if down else min(float(start), t)
            timeline.append((fmt(v, kind), num_size))
        else:
            sec = i // fps
            frac = (i % fps) / fps
            v = start - sec if down else sec
            px = num_size
            if s["pop"]:
                px = int(num_size * (1 + 0.15 * (1 - ease_out(frac / 0.3))))
            timeline.append((fmt(v, kind), px))
    final_text = end_text or fmt(0 if down else start, kind)
    for j in range(hold_frames):
        px = end_size
        if s["pop"] and not decimals:
            px = int(end_size * (1 + 0.15 * (1 - ease_out((j / fps) / 0.3))))
        timeline.append((final_text, px))

    # ---- group identical neighbours so we render each unique frame once
    runs = []
    for item in timeline:
        if runs and runs[-1][0] == item:
            runs[-1][1] += 1
        else:
            runs.append([item, 1])

    base_h = probe.textbbox((0, 0), "8", font=load(num_size), stroke_width=sw)
    base_h = base_h[3] - base_h[1]

    def render(text, px):
        layer = new_layer((W, H), fg)
        d = ImageDraw.Draw(layer)
        cy = H / 2 + (label_px * 0.7 if label else 0)
        font = load(px)
        l, t, r, b = d.textbbox((0, 0), text, font=font, stroke_width=sw)
        d.text((W / 2 - (l + r) / 2, cy - (t + b) / 2), text, font=font, fill=fg + (255,),
               stroke_width=sw, stroke_fill=so + (255,))
        if label:
            lf = load(label_px)
            l2, t2, r2, b2 = d.textbbox((0, 0), label, font=lf, stroke_width=max(0, sw // 3))
            ly = cy - base_h / 2 - label_px * 1.1
            d.text((W / 2 - (l2 + r2) / 2, ly - (t2 + b2) / 2), label, font=lf,
                   fill=fg + (255,), stroke_width=max(0, sw // 3), stroke_fill=so + (255,))
        return layer

    print(f"{len(timeline)} frames ({len(timeline) / fps:.1f} s), {len(runs)} unique images")
    try:
        for n, ((text, px), count) in enumerate(runs, 1):
            writer.write(render(text, px), repeat=count)
            if n % 50 == 0:
                print(f"  {n}/{len(runs)}")
    finally:
        writer.close()
    finish(writer)