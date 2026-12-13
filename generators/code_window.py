"""
Code Window generator (plugin for main.py)

PNG  -> transparent / colored background
MP4  -> green screen background with typing animation
"""
import os
import sys

from PIL import Image, ImageColor, ImageDraw, ImageFilter, ImageFont
from pygments import lex
from pygments.lexers import TextLexer, get_lexer_by_name, get_lexer_for_filename
from pygments.token import Token

# --------------------------------------------------------------------------- #
# Theme (dark, close to the screenshot)
# --------------------------------------------------------------------------- #
THEME = {
    "body": (24, 24, 24),
    "titlebar": (42, 42, 42),
    "title_text": (225, 225, 225),
    "gutter": (110, 118, 129),
    "default": (212, 212, 212),
    "highlight_bg": (31, 58, 82),
    "highlight_bar": (59, 130, 246),
    "cursor": (230, 230, 230),
    "lights": [(255, 95, 86), (255, 189, 46), (39, 201, 63)],
}

COLORS = [  # first match wins
    (Token.Comment, (106, 153, 85)),
    (Token.Literal.String, (230, 200, 120)),
    (Token.Literal.Number, (181, 206, 168)),
    (Token.Keyword.Type, (78, 201, 176)),
    (Token.Keyword.Constant, (86, 156, 214)),
    (Token.Keyword, (86, 176, 255)),
    (Token.Name.Class, (78, 201, 176)),
    (Token.Name.Decorator, (220, 220, 170)),
    (Token.Name.Function, (220, 220, 170)),
    (Token.Name.Builtin, (78, 201, 176)),
    (Token.Name.Namespace, (78, 201, 176)),
    (Token.Operator.Word, (197, 134, 192)),
    (Token.Operator, (212, 212, 212)),
    (Token.Punctuation, (212, 212, 212)),
]


def token_color(ttype):
    for t, c in COLORS:
        if ttype in t:
            return c
    return THEME["default"]


DEMO_CODE = '''// WeaponDef.java, inside the class
    /** Up to 3 effects applied when the weapon hits a mob. */
    public List<AbilityLevel> onHit = new ArrayList<>();
    /** One right-click ability (or null), with a cooldown. */
    public AbilityLevel onUse = null;
    /** Crafting recipe: 9 item ids for the 3x3 grid, left to right, top to bottom ("" = empty).
     * Empty list = no recipe. */
    public List<String> recipe = new ArrayList<>();
    public Item baseItem() {
        ResourceLocation rl = ResourceLocation.tryParse(base);
        return rl == null ? Items.AIR : BuiltInRegistries.ITEM.get(rl);
    }
}'''

FONT_CANDIDATES = [
    "C:/Windows/Fonts/consola.ttf",
    "C:/Windows/Fonts/CascadiaMono.ttf",
    "/System/Library/Fonts/Menlo.ttc",
    "/Library/Fonts/JetBrainsMono-Regular.ttf",
    "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "DejaVuSansMono.ttf",
]
TITLE_FONT_CANDIDATES = [
    "C:/Windows/Fonts/segoeuib.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "DejaVuSans-Bold.ttf",
]


def load_font(candidates, size, explicit=None):
    for path in ([explicit] if explicit else []) + candidates:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            continue
    return ImageFont.load_default()


# --------------------------------------------------------------------------- #
# Window renderer
# --------------------------------------------------------------------------- #
class CodeWindow:
    def __init__(self, code, lang=None, filename=None, title="", font_path=None,
                 font_size=20, scale=2, highlight=None, min_width=640):
        self.s = scale
        self.code = code.replace("\t", "    ").rstrip("\n")
        self.title = title
        self.highlight = highlight  # 1-based line number or None

        self.font = load_font(FONT_CANDIDATES, font_size * scale, font_path)
        self.tfont = load_font(TITLE_FONT_CANDIDATES, int(font_size * 0.9 * scale))
        self.cw = self.font.getlength("M")
        self.line_h = int(font_size * 1.6 * scale)
        self.title_h = 52 * scale
        self.pad_top = 18 * scale
        self.pad_bottom = 28 * scale

        self.lines = self._tokenize(lang, filename)
        self.n_lines = len(self.lines)
        self.max_cols = max((sum(len(t) for t, _ in ln) for ln in self.lines), default=1)
        self.total_chars = sum(sum(len(t) for t, _ in ln) + 1 for ln in self.lines)

        digits = max(2, len(str(self.n_lines)))
        self.gutter_w = int(digits * self.cw + 44 * scale)
        self.code_x = self.gutter_w + 10 * scale
        w = int(self.code_x + self.max_cols * self.cw + 44 * scale)
        self.W = max(w, min_width * scale)
        self.H = self.title_h + self.pad_top + self.n_lines * self.line_h + self.pad_bottom
        self.W += self.W % 2
        self.H += self.H % 2
        self.radius = 14 * scale

    def _tokenize(self, lang, filename):
        try:
            if lang:
                lexer = get_lexer_by_name(lang)
            elif filename:
                lexer = get_lexer_for_filename(filename)
            else:
                lexer = TextLexer()
        except Exception:
            lexer = TextLexer()
        lines, cur = [], []
        for ttype, value in lex(self.code, lexer):
            color = token_color(ttype)
            parts = value.split("\n")
            for i, part in enumerate(parts):
                if i > 0:
                    lines.append(cur)
                    cur = []
                if part:
                    cur.append((part, color))
        lines.append(cur)
        # lexers add a trailing newline -> drop the extra empty line
        while len(lines) > 1 and not lines[-1]:
            lines.pop()
        return lines

    def mask(self):
        k = 4
        big = Image.new("L", (self.W * k, self.H * k), 0)
        ImageDraw.Draw(big).rounded_rectangle(
            [0, 0, big.width - 1, big.height - 1], self.radius * k, fill=255)
        return big.resize((self.W, self.H), Image.LANCZOS)

    def render(self, chars=None, cursor=False):
        """Render the window. chars = how many characters are typed (None = all)."""
        s = self.s
        # draw at 4x for the round traffic lights, then downscale just that bit
        img = Image.new("RGBA", (self.W, self.H), THEME["body"] + (255,))
        d = ImageDraw.Draw(img)
        d.rectangle([0, 0, self.W, self.title_h], fill=THEME["titlebar"])

        # traffic lights (supersampled for smooth circles)
        k = 4
        lights = Image.new("RGBA", (self.W * k // 4, self.title_h * k), (0, 0, 0, 0))
        ld = ImageDraw.Draw(lights)
        cy = self.title_h * k // 2
        r = 6 * s * k
        for i, col in enumerate(THEME["lights"]):
            cx = (26 * s + i * 22 * s) * k
            ld.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col + (255,))
        lights = lights.resize((lights.width // k, self.title_h), Image.LANCZOS)
        img.alpha_composite(lights, (0, 0))

        if self.title:
            d.text((26 * s + 3 * 22 * s + 6 * s, self.title_h // 2), self.title,
                   font=self.tfont, fill=THEME["title_text"], anchor="lm")

        remaining = chars if chars is not None else 10 ** 9
        top = self.title_h + self.pad_top
        last_xy = (self.code_x, top)
        for i, line in enumerate(self.lines):
            if remaining < 0:
                break
            y = top + i * self.line_h
            if self.highlight == i + 1:
                d.rectangle([0, y, self.W, y + self.line_h], fill=THEME["highlight_bg"])
                d.rectangle([0, y, 4 * s, y + self.line_h], fill=THEME["highlight_bar"])
            d.text((self.gutter_w - 18 * s, y + self.line_h // 2), str(i + 1),
                   font=self.font, fill=THEME["gutter"], anchor="rm")
            x = self.code_x
            for text, color in line:
                if remaining <= 0:
                    break
                shown = text[: int(remaining)]
                d.text((x, y + self.line_h // 2), shown, font=self.font,
                       fill=color, anchor="lm")
                x += self.cw * len(shown)
                remaining -= len(text)
            last_xy = (x, y)
            remaining -= 1  # newline

        if cursor:
            x, y = last_xy
            d.rectangle([x + 1 * s, y + 4 * s, x + 3 * s, y + self.line_h - 4 * s],
                        fill=THEME["cursor"])
        return img


# --------------------------------------------------------------------------- #
# Compose on a background
# --------------------------------------------------------------------------- #
def parse_bg(value):
    v = value.strip().lower()
    if v in ("transparent", "none", "alpha"):
        return None
    if v in ("green", "greenscreen", "chroma"):
        return (0, 255, 0)
    return ImageColor.getrgb(value)[:3]


def compose(win_img, mask, bg, padding, shadow):
    W, H = win_img.size
    cw, ch = W + 2 * padding, H + 2 * padding
    canvas = Image.new("RGBA", (cw, ch), (bg + (255,)) if bg else (0, 0, 0, 0))

    if shadow:
        a = Image.new("L", (cw, ch), 0)
        a.paste(mask.point(lambda v: int(v * 0.6)), (padding, padding + padding // 5))
        a = a.filter(ImageFilter.GaussianBlur(padding // 4))
        sh = Image.new("RGBA", (cw, ch), (0, 0, 0, 255))
        sh.putalpha(a)
        canvas = Image.alpha_composite(canvas, sh)

    w = win_img.copy()
    w.putalpha(mask)
    canvas.alpha_composite(w, (padding, padding))
    return canvas


# --------------------------------------------------------------------------- #
# Plugin interface (this is what main.py reads)
# --------------------------------------------------------------------------- #
NAME = "Code Window (image / green-screen video)"
DESCRIPTION = ("Makes a macOS-style code window.\n"
               "Output ending in .png = image, .mp4 = green-screen typing video.")

SETTINGS = {
    # ---- general
    "input_file": {"group": "General", "label": "Input code file", "type": "path", "default": "",
                   "help": "Path to the code file. Empty = built-in demo code."},
    "output_file": {"group": "General", "label": "Output file", "type": "path",
                    "default": "output/code_window.png",
                    "help": "Ends with .png = image, .mp4 = video (green screen)."},
    "lang": {"group": "General", "label": "Language", "type": "str", "default": "",
             "help": "e.g. java, python, js. Empty = detect from file name."},
    "title": {"group": "General", "label": "Window title", "type": "str", "default": "",
              "help": "Empty = use the file name."},
    # ---- look
    "bg": {"group": "Look", "label": "Background", "type": "str", "default": "auto",
           "help": "auto (png: transparent, mp4: green) | transparent | green | #hex | color name"},
    "padding": {"group": "Look", "label": "Padding around window", "type": "int",
                "default": 40, "min": 0, "max": 500},
    "shadow": {"group": "Look", "label": "Drop shadow", "type": "choice",
               "choices": ["auto", "on", "off"], "default": "auto",
               "help": "auto = on for images, off for videos (cleaner green key)."},
    "font": {"group": "Look", "label": "Font file (.ttf)", "type": "path", "default": "",
             "help": "Empty = auto-detect a monospace font."},
    "font_size": {"group": "Look", "label": "Font size", "type": "int", "default": 20,
                  "min": 6, "max": 120},
    "scale": {"group": "Look", "label": "Resolution scale", "type": "int", "default": 2,
              "min": 1, "max": 6, "help": "2 = crisp, 3 = very sharp (bigger files)."},
    "highlight": {"group": "Look", "label": "Highlight line #", "type": "int", "default": 0,
                  "min": 0, "help": "0 = no highlight."},
    # ---- video
    "typing": {"group": "Video", "label": "Typing animation", "type": "bool", "default": True},
    "cps": {"group": "Video", "label": "Typing speed (chars/s)", "type": "float",
            "default": 45, "min": 1},
    "fps": {"group": "Video", "label": "FPS", "type": "int", "default": 30, "min": 1, "max": 120},
    "duration": {"group": "Video", "label": "Length if no typing (s)", "type": "float",
                 "default": 4, "min": 0.1},
    "hold_start": {"group": "Video", "label": "Hold at start (s)", "type": "float",
                   "default": 0.6, "min": 0},
    "hold_end": {"group": "Video", "label": "Hold at end (s)", "type": "float",
                 "default": 2.0, "min": 0},
}


def run(s):
    if s["input_file"]:
        with open(s["input_file"], "r", encoding="utf-8") as f:
            code = f.read()
        filename = os.path.basename(s["input_file"])
    else:
        code, filename = DEMO_CODE, "WeaponDef.java"

    out_path = s["output_file"] or "output/code_window.png"
    ext = os.path.splitext(out_path)[1].lower()
    is_video = ext in (".mp4", ".mov", ".mkv", ".avi")
    if ext not in (".png", ".mp4", ".mov", ".mkv", ".avi"):
        raise ValueError(f"Output file must end in .png or .mp4 (got '{ext}')")
    out_dir = os.path.dirname(out_path)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)

    bg_val = (s["bg"] or "auto").strip()
    if bg_val.lower() == "auto":
        bg = (0, 255, 0) if is_video else None
    else:
        bg = parse_bg(bg_val)
    if is_video and bg is None:
        print("Videos can't be transparent in mp4 - using green screen instead.")
        bg = (0, 255, 0)

    shadow = {"on": True, "off": False}.get(s["shadow"], not is_video)
    scale = s["scale"]
    pad = s["padding"] * scale

    win = CodeWindow(code, lang=s["lang"] or None, filename=filename,
                     title=s["title"] or filename, font_path=s["font"] or None,
                     font_size=s["font_size"], scale=scale,
                     highlight=s["highlight"] or None)
    mask = win.mask()

    if not is_video:
        out = compose(win.render(), mask, bg, pad, shadow)
        out.save(out_path)
        print(f"Saved image: {out_path}  ({out.width}x{out.height}, "
              f"{'transparent' if bg is None else 'bg ' + str(bg)})")
        return

    import imageio
    import numpy as np

    def frame(chars, cursor):
        im = compose(win.render(chars, cursor), mask, bg, pad, shadow).convert("RGB")
        w, h = im.size
        if w % 2 or h % 2:  # h264 needs even dimensions
            im = im.crop((0, 0, w - w % 2, h - h % 2))
        return np.asarray(im)

    fps = s["fps"]
    writer = imageio.get_writer(out_path, fps=fps, codec="libx264", pixelformat="yuv420p",
                                macro_block_size=1, ffmpeg_params=["-crf", "12"])
    n = 0
    try:
        if not s["typing"]:
            f = frame(None, False)
            for _ in range(int(s["duration"] * fps)):
                writer.append_data(f)
                n += 1
        else:
            start_f = frame(0, True)
            for _ in range(int(s["hold_start"] * fps)):
                writer.append_data(start_f)
                n += 1
            typing_frames = max(1, int(win.total_chars / s["cps"] * fps))
            for i in range(typing_frames + 1):
                chars = min(win.total_chars, i * s["cps"] / fps)
                blink = (i // (fps // 2 or 1)) % 2 == 0
                writer.append_data(frame(chars, blink or i < typing_frames))
                n += 1
            end_f = frame(None, False)
            for _ in range(int(s["hold_end"] * fps)):
                writer.append_data(end_f)
                n += 1
    finally:
        writer.close()
    print(f"Saved video: {out_path}  ({n} frames, {n / fps:.1f}s, green screen #00FF00)")