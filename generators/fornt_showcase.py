"""
Font Showcase generator (plugin for main.py)

Writes your text in EVERY font installed on the computer, one after another,
as a video (default: green background, 10 seconds total).
"""
import os
import random
import sys

from PIL import Image, ImageColor, ImageDraw, ImageFont

NAME = "Font Showcase"
DESCRIPTION = ("Shows your text in every installed font, one after another.\n"
               "The video length is the TOTAL length: all fonts are spread evenly over it.")

SETTINGS = {
    # ---- text
    "text": {"group": "Text", "label": "Text", "type": "str", "default": "Hello World!",
             "help": "Use \\n for a new line."},
    "text_color": {"group": "Text", "label": "Text color", "type": "color", "default": "#FFFFFF"},
    "max_font_size": {"group": "Text", "label": "Max font size", "type": "int", "default": 220,
                      "min": 8, "max": 1000,
                      "help": "The text is shrunk automatically if it doesn't fit the screen."},
    "show_name": {"group": "Text", "label": "Show font name", "type": "bool", "default": False,
                  "help": "Writes the font's name small at the bottom."},
    # ---- video
    "output_file": {"group": "Video", "label": "Output file", "type": "path",
                    "default": "output/fonts.mp4", "mode": "save",
                    "filetypes": [["MP4 video", "*.mp4"]]},
    "bg_color": {"group": "Video", "label": "Background color", "type": "color",
                 "default": "#00FF00", "help": "Default is pure green (#00FF00) for chroma key."},
    "duration": {"group": "Video", "label": "Length (seconds)", "type": "float",
                 "default": 10, "min": 0.5, "help": "Total video length."},
    "fps": {"group": "Video", "label": "FPS", "type": "int", "default": 30, "min": 1, "max": 120},
    "width": {"group": "Video", "label": "Width (px)", "type": "int", "default": 1920,
              "min": 160, "max": 7680},
    "height": {"group": "Video", "label": "Height (px)", "type": "int", "default": 1080,
               "min": 90, "max": 4320},
    # ---- which fonts
    "order": {"group": "Fonts", "label": "Order", "type": "choice",
              "choices": ["alphabetical", "random"], "default": "alphabetical"},
    "only_regular": {"group": "Fonts", "label": "Only regular styles", "type": "bool",
                     "default": False, "help": "Skips Bold / Italic / Light ... variants."},
    "skip_missing": {"group": "Fonts", "label": "Skip fonts that can't draw the text",
                     "type": "bool", "default": True,
                     "help": "E.g. fonts without accented letters or symbol-only fonts."},
    "skip_names": {"group": "Fonts", "label": "Skip names containing", "type": "str",
                   "default": "wingding,webding,marlett,mdl2,holomdl,segoeicons",
                   "help": "Comma separated, not case sensitive."},
    "extra_folder": {"group": "Fonts", "label": "Extra font folder", "type": "path",
                     "default": "", "mode": "folder",
                     "help": "Optional: another folder with .ttf / .otf files to include."},
    "max_fonts": {"group": "Fonts", "label": "Max number of fonts", "type": "int",
                  "default": 0, "min": 0, "help": "0 = all of them."},
}

FONT_EXTS = (".ttf", ".otf", ".ttc")
REGULAR_STYLES = {"regular", "book", "roman", "normal"}
UI_FONTS = [
    "C:/Windows/Fonts/segoeui.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "DejaVuSans.ttf",
]


# --------------------------------------------------------------------------- #
def parse_color(value, what):
    v = (value or "").strip()
    if v.lower() in ("green", "greenscreen", "chroma"):
        return (0, 255, 0)
    try:
        return ImageColor.getrgb(v)[:3]
    except ValueError:
        raise ValueError(f"{what}: '{value}' is not a valid color (use a name or #RRGGBB)")


def font_dirs(extra):
    dirs = []
    if sys.platform.startswith("win"):
        dirs += [os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"),
                 os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Fonts")]
    elif sys.platform == "darwin":
        dirs += ["/System/Library/Fonts", "/Library/Fonts", os.path.expanduser("~/Library/Fonts")]
    else:
        dirs += ["/usr/share/fonts", "/usr/local/share/fonts",
                 os.path.expanduser("~/.fonts"), os.path.expanduser("~/.local/share/fonts")]
    if extra:
        dirs.append(extra)
    return dirs


def glyph_bytes(font, ch):
    img = Image.new("L", (90, 90), 0)
    ImageDraw.Draw(img).text((10, 10), ch, font=font, fill=255)
    return img.tobytes()


def can_draw(font, chars):
    """False if any character renders as the font's 'missing glyph' box."""
    try:
        missing = glyph_bytes(font, "\uffff")
        return all(glyph_bytes(font, ch) != missing for ch in chars)
    except Exception:
        return False


def scan_fonts(s, text):
    skip_terms = [t.strip().lower() for t in (s["skip_names"] or "").split(",") if t.strip()]
    chars = sorted({c for c in text if not c.isspace()})

    files = []
    for base in font_dirs(s["extra_folder"]):
        if not os.path.isdir(base):
            continue
        for root, _dirs, names in os.walk(base):
            for n in names:
                if n.lower().endswith(FONT_EXTS):
                    files.append(os.path.join(root, n))
    files.sort(key=lambda p: os.path.basename(p).lower())

    seen, faces = set(), []
    for path in files:
        max_idx = 32 if path.lower().endswith(".ttc") else 1
        for idx in range(max_idx):
            try:
                font = ImageFont.truetype(path, 40, index=idx)
                family, style = font.getname()
            except Exception:
                break  # unreadable file, or end of a font collection
            key = (family.lower(), style.lower())
            if key in seen:
                continue
            seen.add(key)
            blob = f"{family} {style} {os.path.basename(path)}".lower()
            if any(t in blob for t in skip_terms):
                continue
            if s["only_regular"] and style.lower() not in REGULAR_STYLES:
                continue
            if s["skip_missing"] and chars and not can_draw(font, chars):
                continue
            label = family if style.lower() in REGULAR_STYLES else f"{family} {style}"
            faces.append({"path": path, "index": idx, "label": label})
    return faces


def load_ui_font(size):
    for p in UI_FONTS:
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            continue
    return ImageFont.load_default()


def render_frame(face, text, W, H, bg, fg, max_size, name_font):
    d_tmp = ImageDraw.Draw(Image.new("RGB", (1, 1)))

    def load(size):
        return ImageFont.truetype(face["path"], size, index=face["index"])

    size = max_size
    font = load(size)
    for _ in range(3):  # shrink until it fits
        l, t, r, b = d_tmp.multiline_textbbox((0, 0), text, font=font, align="center")
        w, h = max(1, r - l), max(1, b - t)
        scale = min(1.0, 0.88 * W / w, 0.70 * H / h)
        if scale >= 0.995:
            break
        size = max(8, int(size * scale))
        font = load(size)
    l, t, r, b = d_tmp.multiline_textbbox((0, 0), text, font=font, align="center")
    w, h = r - l, b - t

    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    d.multiline_text(((W - w) / 2 - l, (H - h) / 2 - t), text, font=font, fill=fg, align="center")
    if name_font is not None:
        d.text((W / 2, H * 0.94), face["label"], font=name_font, fill=fg, anchor="mm")
    return img


# --------------------------------------------------------------------------- #
def run(s):
    text = (s["text"] or "Hello World!").replace("\\n", "\n")
    bg = parse_color(s["bg_color"], "Background color")
    fg = parse_color(s["text_color"], "Text color")

    out_path = s["output_file"] or "output/fonts.mp4"
    if os.path.splitext(out_path)[1].lower() not in (".mp4", ".mov", ".mkv", ".avi"):
        raise ValueError("Output file must end in .mp4")
    out_dir = os.path.dirname(out_path)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)

    W, H = s["width"] + s["width"] % 2, s["height"] + s["height"] % 2
    fps = s["fps"]
    total_frames = max(1, int(round(s["duration"] * fps)))

    print("Scanning installed fonts...")
    faces = scan_fonts(s, text)
    if not faces:
        raise RuntimeError("No usable fonts found. Try turning off 'Skip fonts that can't "
                           "draw the text' or set an extra font folder.")
    if s["order"] == "random":
        random.shuffle(faces)
    else:
        faces.sort(key=lambda f: f["label"].lower())
    if s["max_fonts"] > 0:
        faces = faces[: s["max_fonts"]]
    n = len(faces)
    print(f"{n} fonts, {total_frames} frames ({s['duration']} s at {fps} fps)")
    if n > total_frames:
        print(f"Note: more fonts than frames - about {n - total_frames} fonts will be skipped. "
              f"Increase the length / FPS or lower 'Max number of fonts'.")

    import imageio
    import numpy as np

    name_font = load_ui_font(max(14, H // 34)) if s["show_name"] else None
    writer = imageio.get_writer(out_path, fps=fps, codec="libx264", pixelformat="yuv420p",
                                macro_block_size=1, ffmpeg_params=["-crf", "14"])
    written = 0
    try:
        for i, face in enumerate(faces):
            start = round(i * total_frames / n)
            end = round((i + 1) * total_frames / n)
            repeat = end - start
            if repeat <= 0:
                continue
            try:
                frame = np.asarray(render_frame(face, text, W, H, bg, fg,
                                                s["max_font_size"], name_font))
            except Exception as e:  # a broken font shouldn't kill the whole video
                print(f"  skipped {face['label']}: {e}")
                frame = None
            if frame is None:
                if written:
                    frame = last
                else:
                    continue
            last = frame
            for _ in range(repeat):
                writer.append_data(frame)
                written += 1
            if (i + 1) % 25 == 0:
                print(f"  {i + 1}/{n} fonts")
        # pad if a few frames are missing due to skipped fonts at the very start
        while written < total_frames and written:
            writer.append_data(last)
            written += 1
    finally:
        writer.close()
    print(f"Saved video: {out_path}  ({written} frames, {written / fps:.1f}s, {n} fonts)")