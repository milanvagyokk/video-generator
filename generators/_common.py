"""
_common.py - shared helpers for the generators (colors, fonts, easing, video writer).

Files starting with "_" are NOT shown as generators in the menu.
Keep this file in the same folder as the generators that use it.
"""
import functools
import math
import os
import sys

from PIL import Image, ImageColor, ImageDraw, ImageFont

VIDEO_EXTS = (".mp4", ".webm", ".mov")
ALPHA_EXTS = (".webm", ".mov")


# --------------------------------------------------------------------------- #
# Colors
# --------------------------------------------------------------------------- #
def parse_color(value, what="Color"):
    """'green' -> pure green (0,255,0), otherwise any CSS name or #hex."""
    v = (value or "").strip()
    if v.lower() in ("green", "greenscreen", "chroma"):
        return (0, 255, 0)
    try:
        return ImageColor.getrgb(v)[:3]
    except ValueError:
        raise ValueError(f"{what}: '{value}' is not a valid color (use a name or #RRGGBB)")


def new_layer(size, color=(255, 255, 255)):
    """Transparent RGBA image that already 'knows' its color (avoids dark edges)."""
    return Image.new("RGBA", size, tuple(color) + (0,))


def setting(kind, label, default, group="Settings", **options):
    """Build one generator setting specification."""
    spec = {"group": group, "label": label, "type": kind, "default": default}
    spec.update(options)
    return spec


def font_setting():
    """Standard font picker shared by generators."""
    return setting(
        "path", "Font", "", "Style", mode="open",
        filetypes=[["Fonts", "*.ttf *.otf *.ttc"]],
        help="Font file OR a font name like Impact / Arial. Empty = default bold font.",
    )


def save_still(path, image):
    """Save an image, creating its parent directory when needed."""
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    image.save(path)


def aa_shape_layer(size, scale=3):
    """Create a transparent, supersampled layer and its drawing context."""
    scale = max(1, int(scale))
    big_size = (int(size[0]) * scale, int(size[1]) * scale)
    layer = Image.new("RGBA", big_size, (0, 0, 0, 0))
    return layer, ImageDraw.Draw(layer)


def aa_done(layer, size):
    """Downsample a supersampled layer to its final size."""
    return layer.resize(size, Image.LANCZOS)


def blit(target, source, position):
    """Alpha-composite one layer onto another at the given position."""
    target.alpha_composite(source, dest=position)


def even(n):
    n = int(n)
    return n + n % 2


# --------------------------------------------------------------------------- #
# Easing
# --------------------------------------------------------------------------- #
def clamp(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def ease_out(t):
    t = clamp(t)
    return 1 - (1 - t) ** 3


def ease_in(t):
    t = clamp(t)
    return t ** 3


def ease_in_out(t):
    t = clamp(t)
    return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def ease_out_back(t, s=1.70158):
    t = clamp(t)
    return 1 + (s + 1) * (t - 1) ** 3 + s * (t - 1) ** 2


# --------------------------------------------------------------------------- #
# Fonts
# --------------------------------------------------------------------------- #
FONT_EXTS = (".ttf", ".otf", ".ttc")

FALLBACKS_BOLD = [
    "C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "DejaVuSans-Bold.ttf",
]
FALLBACKS_REGULAR = [
    "C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "DejaVuSans.ttf",
]


def font_dirs():
    if sys.platform.startswith("win"):
        return [os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"),
                os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Fonts")]
    if sys.platform == "darwin":
        return ["/System/Library/Fonts", "/Library/Fonts", os.path.expanduser("~/Library/Fonts")]
    return ["/usr/share/fonts", "/usr/local/share/fonts",
            os.path.expanduser("~/.fonts"), os.path.expanduser("~/.local/share/fonts")]


@functools.lru_cache(maxsize=1)
def installed_font_files():
    files = []
    for base in font_dirs():
        if os.path.isdir(base):
            for root, _d, names in os.walk(base):
                files += [os.path.join(root, n) for n in names if n.lower().endswith(FONT_EXTS)]
    return files


def _norm(s):
    return "".join(ch for ch in s.lower() if ch.isalnum())


def resolve_font(spec, bold=True):
    """
    spec = path to a font file, OR a font name like 'Impact' / 'Segoe UI' / 'Arial',
    OR empty for a good default. Returns a path that PIL can open.
    """
    spec = (spec or "").strip()
    if spec and os.path.isfile(spec):
        return spec
    if spec:
        q = _norm(spec)
        matches = [p for p in installed_font_files() if q and q in _norm(os.path.basename(p))]
        if matches:
            def score(p):
                n = _norm(os.path.basename(p))
                is_bold = n.endswith(("bold", "bd", "b")) or "bold" in n
                is_odd = any(x in n for x in ("italic", "oblique", "light", "thin", "black",
                                             "condensed", "narrow"))
                return (is_odd, (not is_bold) if bold else is_bold, len(n))
            return sorted(matches, key=score)[0]
    for p in (FALLBACKS_BOLD if bold else FALLBACKS_REGULAR):
        try:
            ImageFont.truetype(p, 20)
            return p
        except Exception:
            continue
    return None


def make_font_loader(spec, bold=True):
    """Returns load(size) -> ImageFont, with caching."""
    path = resolve_font(spec, bold)

    @functools.lru_cache(maxsize=256)
    def load(size):
        size = max(1, int(size))
        if path is None:
            return ImageFont.load_default()
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            return ImageFont.load_default()

    load.path = path
    return load


# --------------------------------------------------------------------------- #
# Video output
# --------------------------------------------------------------------------- #
class VideoWriter:
    """
    Writes RGBA frames (PIL images).
      .mp4  -> composited on the background color (green by default)
      .webm -> transparent (VP9 + alpha)
      .mov  -> transparent (ProRes 4444, best for Premiere / DaVinci / Final Cut)
    """

    def __init__(self, path, size, fps, bg=(0, 255, 0)):
        import imageio_ffmpeg

        ext = os.path.splitext(path)[1].lower()
        if ext not in VIDEO_EXTS:
            raise ValueError("Output file must end in .mp4 (colored background), "
                             ".webm or .mov (transparent)")
        folder = os.path.dirname(path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        self.path, self.size, self.fps, self.bg = path, size, fps, tuple(bg)
        self.alpha = ext in ALPHA_EXTS
        self.count = 0

        if ext == ".mp4":
            kw = dict(pix_fmt_in="rgb24", pix_fmt_out="yuv420p", codec="libx264",
                      output_params=["-crf", "14"])
        elif ext == ".webm":
            kw = dict(pix_fmt_in="rgba", pix_fmt_out="yuva420p", codec="libvpx-vp9",
                      output_params=["-crf", "18", "-b:v", "0", "-auto-alt-ref", "0"])
        else:
            kw = dict(pix_fmt_in="rgba", pix_fmt_out="yuva444p10le", codec="prores_ks",
                      output_params=["-profile:v", "4444"])
        self._gen = imageio_ffmpeg.write_frames(
            path, size, fps=fps, quality=None, macro_block_size=1, **kw)
        self._gen.send(None)

    def _to_bytes(self, layer):
        if layer.size != self.size:
            layer = layer.resize(self.size)
        if self.alpha:
            return layer.convert("RGBA").tobytes()
        base = Image.new("RGBA", self.size, self.bg + (255,))
        base.alpha_composite(layer.convert("RGBA"))
        return base.convert("RGB").tobytes()

    def write(self, layer, repeat=1):
        data = self._to_bytes(layer)
        for _ in range(max(1, repeat)):
            self._gen.send(data)
            self.count += 1

    def close(self):
        try:
            self._gen.close()
        except Exception:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


# --------------------------------------------------------------------------- #
# Ready-made settings blocks
# --------------------------------------------------------------------------- #
def video_settings(default_output, duration=None):
    """The 'Video' group shared by the generators."""
    s = {
        "output_file": {
            "group": "Video", "label": "Output file", "type": "path",
            "default": default_output, "mode": "save",
            "filetypes": [["MP4 video (colored background)", "*.mp4"],
                          ["WebM (transparent)", "*.webm"],
                          ["MOV ProRes 4444 (transparent)", "*.mov"]],
            "help": ".mp4 = background color   |   .webm / .mov = TRANSPARENT background"},
        "bg_color": {
            "group": "Video", "label": "Background color", "type": "color", "default": "#00FF00",
            "help": "Only used for .mp4. Default is pure green (#00FF00) for chroma key."},
    }
    if duration is not None:
        s["duration"] = {"group": "Video", "label": "Length (seconds)", "type": "float",
                         "default": duration, "min": 0.2}
    s.update({
        "fps": {"group": "Video", "label": "FPS", "type": "int", "default": 30,
                "min": 1, "max": 120},
        "width": {"group": "Video", "label": "Width (px)", "type": "int", "default": 1920,
                  "min": 160, "max": 7680},
        "height": {"group": "Video", "label": "Height (px)", "type": "int", "default": 1080,
                   "min": 90, "max": 4320},
    })
    return s


def open_video(s):
    """Create a VideoWriter from the shared 'Video' settings. Returns (writer, W, H)."""
    W, H = even(s["width"]), even(s["height"])
    bg = parse_color(s["bg_color"], "Background color")
    w = VideoWriter(s["output_file"], (W, H), s["fps"], bg)
    return w, W, H


def finish(writer, extra=""):
    path = writer.path
    kind = "transparent" if writer.alpha else "bg #%02X%02X%02X" % writer.bg
    print(f"Saved video: {path}  ({writer.count} frames, {writer.count / writer.fps:.1f}s, "
          f"{kind}){extra}")


def write_timeline(writer, total, render, key_fn=None):
    """Render a timeline, repeating frames with adjacent matching keys."""
    if total <= 0:
        return

    start = 0
    previous_key = key_fn(0) if key_fn else 0
    repeats = 1
    for i in range(1, total):
        frame_key = key_fn(i) if key_fn else i
        if frame_key == previous_key:
            repeats += 1
            continue
        writer.write(render(start), repeat=repeats)
        start, previous_key, repeats = i, frame_key, 1
    writer.write(render(start), repeat=repeats)