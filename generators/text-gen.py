"""
Animated Text generator (plugin for main.py) - titles, captions, intros.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PIL import ImageDraw  # noqa: E402

from _common import (clamp, ease_in_out, ease_out, ease_out_back, finish,  # noqa: E402
                     make_font_loader, new_layer, open_video, parse_color, video_settings)

NAME = "Animated Text"
DESCRIPTION = ("Titles / captions with an animation: typewriter, fade, slide up, pop, word by word.\n"
               "Output .mp4 = colored/green background, .webm / .mov = transparent.")

SETTINGS = {
    # ---- text
    "text": {"group": "Text", "label": "Text", "type": "str", "default": "Welcome to my channel!",
             "help": "Use \\n for a new line."},
    "effect": {"group": "Text", "label": "Effect", "type": "choice",
               "choices": ["typewriter", "fade", "slide up", "pop", "word by word"],
               "default": "typewriter"},
    "align": {"group": "Text", "label": "Alignment", "type": "choice",
              "choices": ["center", "left"], "default": "center"},
    # ---- style
    "text_color": {"group": "Style", "label": "Text color", "type": "color",
                   "default": "#FFFFFF"},
    "outline_width": {"group": "Style", "label": "Outline width", "type": "int", "default": 0,
                      "min": 0, "max": 40},
    "outline_color": {"group": "Style", "label": "Outline color", "type": "color",
                      "default": "#000000"},
    "font": {"group": "Style", "label": "Font", "type": "path", "default": "", "mode": "open",
             "filetypes": [["Fonts", "*.ttf *.otf *.ttc"]],
             "help": "Font file OR a font name like Impact / Arial. Empty = default font."},
    "bold": {"group": "Style", "label": "Bold (when using a font name)", "type": "bool",
             "default": True},
    "max_size": {"group": "Style", "label": "Max font size", "type": "int", "default": 160,
                 "min": 10, "max": 2000, "help": "Shrinks automatically to fit the screen."},
    # ---- timing
    "in_time": {"group": "Timing", "label": "Animate in (s)", "type": "float", "default": 1.5,
                "min": 0.05, "help": "For typewriter / word by word: how long the whole text "
                                     "takes to appear."},
    "fade_out": {"group": "Timing", "label": "Fade out at the end", "type": "bool",
                 "default": True},
    "out_time": {"group": "Timing", "label": "Fade out time (s)", "type": "float",
                 "default": 0.5, "min": 0.05},
    "cursor": {"group": "Timing", "label": "Blinking cursor (typewriter)", "type": "bool",
               "default": True},
    # ---- video
    **video_settings("output/text_animation.mp4", duration=5),
}


def run(s):
    text = (s["text"] or "").replace("\\n", "\n")
    if not text.strip():
        raise ValueError("Please type some text.")
    fg = parse_color(s["text_color"], "Text color")
    so = parse_color(s["outline_color"], "Outline color")
    sw = s["outline_width"]
    eff, align = s["effect"], s["align"]
    load = make_font_loader(s["font"], bold=s["bold"])

    writer, W, H = open_video(s)
    fps, D = writer.fps, s["duration"]
    t_in = min(s["in_time"], D)
    t_out = min(s["out_time"], D)
    probe = ImageDraw.Draw(new_layer((10, 10)))
    lines = text.split("\n")

    # ---- fit the text to the frame
    def block_size(size):
        f = load(size)
        asc, desc = f.getmetrics()
        wmax = max(probe.textlength(l, font=f) for l in lines) + 2 * sw
        return wmax, int((asc + desc) * 1.15) * len(lines)

    size = s["max_size"]
    for _ in range(5):
        bw, bh = block_size(size)
        scale = min(1.0, 0.88 * W / max(1, bw), 0.80 * H / max(1, bh))
        if scale > 0.995:
            break
        size = max(8, int(size * scale))

    # ---- layout: where does every line / word go?
    def layout(font, cx, cy):
        asc, desc = font.getmetrics()
        lh = int((asc + desc) * 1.15)
        widths = [probe.textlength(l, font=font) for l in lines]
        bw = max(widths)
        left = cx - bw / 2
        top = cy - lh * len(lines) / 2
        out = []
        for i, l in enumerate(lines):
            x = left + ((bw - widths[i]) / 2 if align == "center" else 0)
            base = top + i * lh + (lh - (asc + desc)) / 2 + asc
            words = [(m.group(), x + probe.textlength(l[:m.start()], font=font))
                     for m in re.finditer(r"\S+", l)]
            out.append({"text": l, "x": x, "y": base, "words": words})
        return out, lh

    def put(d, txt, x, y, font, alpha):
        a = int(255 * clamp(alpha))
        if a <= 0 or not txt:
            return
        d.text((x, y), txt, font=font, fill=fg + (a,), anchor="ls",
               stroke_width=sw, stroke_fill=so + (a,))

    n_words = sum(len(l.split()) for l in lines) or 1
    total_chars = sum(len(l) for l in lines) + len(lines) - 1

    def render(p, m, cursor):
        layer = new_layer((W, H), fg)
        d = ImageDraw.Draw(layer)
        font = load(size)
        cx, cy = W / 2, H / 2

        if eff == "typewriter":
            items, lh = layout(font, cx, cy)
            remaining = int(round(p * total_chars))
            end_x, end_y = items[0]["x"], items[0]["y"]
            for it in items:
                n = max(0, min(len(it["text"]), remaining))
                prefix = it["text"][:n]
                put(d, prefix, it["x"], it["y"], font, m)
                end_x = it["x"] + probe.textlength(prefix, font=font)
                end_y = it["y"]
                if remaining < len(it["text"]):
                    break
                remaining -= len(it["text"]) + 1
            if cursor:
                cw = max(3, int(size * 0.06))
                a = int(255 * clamp(m))
                d.rectangle([end_x + cw, end_y - size * 0.85, end_x + cw * 2, end_y + size * 0.15],
                            fill=fg + (a,))

        elif eff == "fade":
            items, _ = layout(font, cx, cy)
            for it in items:
                put(d, it["text"], it["x"], it["y"], font, ease_in_out(p) * m)

        elif eff == "slide up":
            e = ease_out(p)
            items, _ = layout(font, cx, cy + (1 - e) * 0.08 * H)
            for it in items:
                put(d, it["text"], it["x"], it["y"], font, e * m)

        elif eff == "pop":
            sc = 0.5 + 0.5 * ease_out_back(p)
            f2 = load(max(6, int(size * sc)))
            items, _ = layout(f2, cx, cy)
            for it in items:
                put(d, it["text"], it["x"], it["y"], f2, clamp(p * 2) * m)

        else:  # word by word
            items, _ = layout(font, cx, cy)
            t_eff = p * t_in
            wa = min(0.45, t_in)  # how long a single word takes to appear
            idx = 0
            for it in items:
                for word, wx in it["words"]:
                    start = idx * (t_in - wa) / max(1, n_words - 1)
                    wp = ease_out((t_eff - start) / wa)
                    put(d, word, wx, it["y"] + (1 - wp) * 0.04 * H, font, wp * m)
                    idx += 1
        return layer

    total = max(1, int(round(D * fps)))
    keys = []
    for i in range(total):
        t = i / fps
        p = round(clamp(t / t_in), 4)
        m = 1.0
        if s["fade_out"] and t > D - t_out:
            m = round(1 - ease_in_out((t - (D - t_out)) / t_out), 4)
        cur = bool(s["cursor"]) and eff == "typewriter" and (p < 1 or int(t * 2) % 2 == 0)
        keys.append((p, m, cur))
    runs = []
    for k in keys:
        if runs and runs[-1][0] == k:
            runs[-1][1] += 1
        else:
            runs.append([k, 1])
    print(f"{total} frames ({D:.1f} s), font size {size}px, {len(runs)} unique images")
    try:
        for n, ((p, m, cur), count) in enumerate(runs, 1):
            writer.write(render(p, m, cur), repeat=count)
            if n % 50 == 0:
                print(f"  {n}/{len(runs)}")
    finally:
        writer.close()
    finish(writer)