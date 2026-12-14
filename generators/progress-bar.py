"""
Circular Progress (ring) generator (plugin for main.py)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import math  # noqa: E402

from PIL import ImageDraw  # noqa: E402

from _common import (aa_done, aa_shape_layer, blit, clamp, ease_in_out, ease_out, finish,  # noqa: E402
                     font_setting, make_font_loader, new_layer, open_video, parse_color,
                     setting, video_settings, write_timeline)

NAME = "Circular Progress"
DESCRIPTION = ("A ring that fills up with a percentage in the middle.\n"
               "Output .mp4 = colored/green background, .webm / .mov = transparent.")

SETTINGS = {
    "label": setting("str", "Text under the number", "", "Text"),
    "show_percent": setting("bool", "Show percentage", True, "Text"),
    "from_percent": setting("int", "Start at (%)", 0, "Text", min=0, max=100),
    "to_percent": setting("int", "End at (%)", 100, "Text", min=0, max=100),
    "ring_color": setting("color", "Ring color", "#22C55E", "Style"),
    "track_color": setting("color", "Empty track color", "#FFFFFF", "Style"),
    "track_opacity": setting("int", "Track opacity (%)", 25, "Style", min=0, max=100),
    "text_color": setting("color", "Text color", "#FFFFFF", "Style"),
    "font": font_setting(),
    "diameter": setting("int", "Diameter (% of screen height)", 60, "Style", min=10, max=100),
    "thickness": setting("int", "Thickness (% of diameter)", 9, "Style", min=1, max=40),
    "round_caps": setting("bool", "Round ends", True, "Style"),
    "easing": setting("choice", "Easing", "ease in-out", "Timing",
                      choices=["linear", "ease in-out", "ease out"]),
    "delay": setting("float", "Delay before start (s)", 0.3, "Timing", min=0),
    **video_settings("output/circular_progress.mp4", duration=5),
}


def run(s):
    writer, W, H = open_video(s)
    fps, D = writer.fps, s["duration"]
    ring = parse_color(s["ring_color"], "Ring color")
    trk = parse_color(s["track_color"], "Track color")
    fg = parse_color(s["text_color"], "Text color")
    dia = int(H * s["diameter"] / 100)
    th = max(2, int(dia * s["thickness"] / 100))
    pad = th
    size = (dia + 2 * pad, dia + 2 * pad)
    k = 3
    load = make_font_loader(s["font"], bold=True)
    big_font, small_font = load(int(dia * 0.26)), load(int(dia * 0.09))
    ease = {"linear": lambda x: x, "ease in-out": ease_in_out, "ease out": ease_out}[s["easing"]]
    a, b, delay = s["from_percent"], s["to_percent"], s["delay"]

    def value_at(i):
        return a + (b - a) * ease(clamp((i / fps - delay) / max(0.1, D - delay - 0.5)))

    def render(i):
        v = value_at(i)
        big, d = aa_shape_layer(size, k)
        box = [pad * k + th * k // 2, pad * k + th * k // 2,
               (pad + dia) * k - th * k // 2, (pad + dia) * k - th * k // 2]
        d.ellipse(box, outline=trk + (int(255 * s["track_opacity"] / 100),), width=th * k)
        if v > 0.05:
            end = -90 + 360 * v / 100.0
            d.arc(box, -90, end, fill=ring + (255,), width=th * k)
            if s["round_caps"]:
                r = (dia * k - th * k) / 2
                cx = cy = (pad + dia / 2) * k
                for ang in (-90, end):
                    x = cx + r * math.cos(math.radians(ang))
                    y = cy + r * math.sin(math.radians(ang))
                    d.ellipse([x - th * k / 2, y - th * k / 2, x + th * k / 2, y + th * k / 2],
                              fill=ring + (255,))
        card = aa_done(big, size)
        layer = new_layer((W, H), fg)
        blit(layer, card, (W - size[0]) // 2, (H - size[1]) // 2)
        td = ImageDraw.Draw(layer)
        cy = H / 2 - (dia * 0.05 if s["label"].strip() else 0)
        if s["show_percent"]:
            td.text((W / 2, cy), f"{int(round(v))}%", font=big_font, fill=fg + (255,), anchor="mm")
        if s["label"].strip():
            td.text((W / 2, cy + dia * 0.2), s["label"], font=small_font, fill=fg + (255,),
                    anchor="mm")
        return layer

    total = max(1, int(round(D * fps)))
    write_timeline(writer, total, render, lambda i: round(value_at(i) * 4))
    finish(writer)