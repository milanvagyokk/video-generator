"""
Lower Third generator (plugin for main.py) - the animated name tag used in interviews / vlogs.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PIL import Image, ImageChops, ImageDraw  # noqa: E402

from _common import (clamp, ease_in, ease_out, finish, make_font_loader,  # noqa: E402
                     new_layer, open_video, parse_color, video_settings)

NAME = "Lower Third (name tag)"
DESCRIPTION = ("An animated name tag that slides / wipes / fades in, stays, and goes out.\n"
               "Output .mp4 = colored/green background, .webm / .mov = transparent.")

SETTINGS = {
    # ---- text
    "name": {"group": "Text", "label": "Name", "type": "str", "default": "John Doe"},
    "subtitle": {"group": "Text", "label": "Subtitle", "type": "str",
                 "default": "Video Creator", "help": "Optional second line (job, channel, place...)."},
    "font": {"group": "Text", "label": "Font", "type": "path", "default": "", "mode": "open",
             "filetypes": [["Fonts", "*.ttf *.otf *.ttc"]],
             "help": "Font file OR a font name like Impact / Arial. Empty = default font."},
    "size": {"group": "Text", "label": "Size (%)", "type": "int", "default": 100,
             "min": 30, "max": 400},
    # ---- colors
    "accent_color": {"group": "Colors", "label": "Accent bar", "type": "color",
                     "default": "#3B82F6"},
    "box_color": {"group": "Colors", "label": "Box color", "type": "color",
                  "default": "#111827"},
    "box_opacity": {"group": "Colors", "label": "Box opacity (%)", "type": "int",
                    "default": 100, "min": 0, "max": 100,
                    "help": "Keep 100 with a green background (otherwise green shines through)."},
    "name_color": {"group": "Colors", "label": "Name color", "type": "color",
                   "default": "#FFFFFF"},
    "subtitle_color": {"group": "Colors", "label": "Subtitle color", "type": "color",
                       "default": "#D1D5DB"},
    "roundness": {"group": "Colors", "label": "Corner roundness", "type": "int",
                  "default": 12, "min": 0, "max": 80},
    # ---- layout / animation
    "position": {"group": "Animation", "label": "Position", "type": "choice",
                 "choices": ["bottom-left", "bottom-center", "bottom-right",
                             "top-left", "top-center", "top-right"], "default": "bottom-left"},
    "margin": {"group": "Animation", "label": "Margin from the edge", "type": "int",
               "default": 90, "min": 0, "max": 600, "help": "In pixels at 1080p."},
    "animation": {"group": "Animation", "label": "Animation", "type": "choice",
                  "choices": ["slide", "wipe", "fade"], "default": "slide"},
    "in_time": {"group": "Animation", "label": "Animate in (s)", "type": "float",
                "default": 0.7, "min": 0.05},
    "out_time": {"group": "Animation", "label": "Animate out (s)", "type": "float",
                 "default": 0.6, "min": 0.05},
    # ---- video
    **video_settings("output/lower_third.mp4", duration=6),
}


def build_card(s, H):
    unit = (H / 1080.0) * s["size"] / 100.0
    name_font = make_font_loader(s["font"], bold=True)(max(8, round(56 * unit)))
    sub_font = make_font_loader(s["font"], bold=False)(max(8, round(34 * unit)))
    name, sub = s["name"].strip(), s["subtitle"].strip()

    probe = ImageDraw.Draw(new_layer((10, 10)))
    nw = probe.textlength(name, font=name_font) if name else 0
    sw = probe.textlength(sub, font=sub_font) if sub else 0
    n_asc, n_desc = name_font.getmetrics()
    s_asc, s_desc = sub_font.getmetrics()
    n_h = n_asc + n_desc if name else 0
    s_h = s_asc + s_desc if sub else 0

    pad_x, pad_y = round(38 * unit), round(22 * unit)
    bar_w = max(2, round(12 * unit))
    gap = round(4 * unit) if (name and sub) else 0
    w = int(bar_w + pad_x * 2 + max(nw, sw, 60 * unit))
    h = int(pad_y * 2 + n_h + gap + s_h)

    # ---- background (accent bar + box), supersampled for smooth corners
    k = 3
    radius = round(s["roundness"] * unit) * k
    big = (w * k, h * k)
    full = Image.new("L", big, 0)
    ImageDraw.Draw(full).rounded_rectangle([0, 0, big[0] - 1, big[1] - 1], radius, fill=255)
    left = Image.new("L", big, 0)
    ImageDraw.Draw(left).rectangle([0, 0, bar_w * k - 1, big[1]], fill=255)
    bar_mask = ImageChops.multiply(full, left)
    box_mask = ImageChops.multiply(full, ImageChops.invert(left))
    op = s["box_opacity"] / 100.0
    box_mask = box_mask.point([int(i * op) for i in range(256)])

    accent = parse_color(s["accent_color"], "Accent color")
    boxc = parse_color(s["box_color"], "Box color")
    bg = new_layer(big, accent)
    bg.putalpha(bar_mask)
    box = new_layer(big, boxc)
    box.putalpha(box_mask)
    bg.alpha_composite(box)
    card = bg.resize((w, h), Image.LANCZOS)

    # ---- text
    x = bar_w + pad_x
    if name:
        c = parse_color(s["name_color"], "Name color")
        layer = new_layer((w, h), c)
        ImageDraw.Draw(layer).text((x, pad_y + n_asc), name, font=name_font,
                                   fill=c + (255,), anchor="ls")
        card.alpha_composite(layer)
    if sub:
        c = parse_color(s["subtitle_color"], "Subtitle color")
        layer = new_layer((w, h), c)
        ImageDraw.Draw(layer).text((x, pad_y + n_h + gap + s_asc), sub, font=sub_font,
                                   fill=c + (255,), anchor="ls")
        card.alpha_composite(layer)
    return card


def progress(t, D, t_in, t_out):
    if t < t_in:
        return ease_out(t / t_in)
    if t > D - t_out:
        return 1 - ease_in((t - (D - t_out)) / t_out)
    return 1.0


def run(s):
    if not s["name"].strip() and not s["subtitle"].strip():
        raise ValueError("Please type a name or a subtitle.")
    writer, W, H = open_video(s)
    fps, D = writer.fps, s["duration"]
    t_in, t_out = s["in_time"], s["out_time"]
    if t_in + t_out > D:  # shrink so both fit
        f = D / (t_in + t_out)
        t_in, t_out = t_in * f, t_out * f

    card = build_card(s, H)
    cw, ch = card.size
    margin = round(s["margin"] * H / 1080.0)
    vert, horiz = s["position"].split("-")
    x0 = {"left": margin, "center": (W - cw) // 2, "right": W - margin - cw}[horiz]
    y0 = margin if vert == "top" else H - margin - ch

    def frame(p):
        layer = new_layer((W, H), (255, 255, 255))
        if p <= 0.001:
            return layer
        anim = s["animation"]
        if anim == "fade":
            a = card.getchannel("A").point([int(i * clamp(p)) for i in range(256)])
            c = card.copy()
            c.putalpha(a)
            layer.alpha_composite(c, (x0, y0))
        elif anim == "wipe":
            vis = max(1, round(cw * p))
            if horiz == "left":
                box = (0, 0, vis, ch)
                pos = (x0, y0)
            elif horiz == "right":
                box = (cw - vis, 0, cw, ch)
                pos = (x0 + cw - vis, y0)
            else:
                lft = (cw - vis) // 2
                box = (lft, 0, lft + vis, ch)
                pos = (x0 + lft, y0)
            layer.alpha_composite(card.crop(box), pos)
        else:  # slide
            x, y = x0, y0
            if horiz == "left":
                x = round(x0 - (x0 + cw) * (1 - p))
            elif horiz == "right":
                x = round(x0 + (W - x0) * (1 - p))
            else:
                y = round(y0 + (H - y0) * (1 - p)) if vert == "bottom" \
                    else round(y0 - (y0 + ch) * (1 - p))
            # alpha_composite needs the card fully inside the layer -> crop the overflow
            sx, sy = max(0, -x), max(0, -y)
            ex, ey = min(cw, W - x), min(ch, H - y)
            if ex > sx and ey > sy:
                layer.alpha_composite(card.crop((sx, sy, ex, ey)), (x + sx, y + sy))
        return layer

    total = max(1, int(round(D * fps)))
    ps = [round(progress(i / fps, D, t_in, t_out), 4) for i in range(total)]
    runs = []
    for p in ps:
        if runs and runs[-1][0] == p:
            runs[-1][1] += 1
        else:
            runs.append([p, 1])
    print(f"{total} frames ({D:.1f} s), card {cw}x{ch}px")
    try:
        for p, count in runs:
            writer.write(frame(p), repeat=count)
    finally:
        writer.close()
    finish(writer)