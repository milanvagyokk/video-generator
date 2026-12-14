"""
Chroma Key Remover (plugin for main.py) - turns a green-screen image / video transparent.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from _common import ALPHA_EXTS, VideoWriter, even, parse_color, save_still, setting  # noqa: E402

NAME = "Chroma Key Remover"
DESCRIPTION = ("Removes the green (or any) background from a picture or a video.\n"
               "Images -> transparent .png.   Videos -> transparent .webm or .mov (audio is not kept).")

IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".bmp")
VIDEO_IN = (".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v")

SETTINGS = {
    "input_file": setting("path", "Input file (image or video)", "", "Files", mode="open",
                          filetypes=[["Images and videos",
                                      "*.png *.jpg *.jpeg *.webp *.bmp *.mp4 *.mov *.mkv *.webm *.avi *.m4v"]]),
    "output_file": setting("path", "Output file", "", "Files", mode="save",
                           filetypes=[["PNG image", "*.png"], ["WebM (transparent)", "*.webm"],
                                      ["MOV ProRes 4444 (transparent)", "*.mov"]],
                           help="Empty = automatic (output/<name>_keyed.png or .webm)."),
    "key_color": setting("color", "Color to remove", "#00FF00", "Key",
                         help="Green screen = #00FF00. Blue screen = #0000FF."),
    "similarity": setting("int", "Similarity", 40, "Key", min=0, max=100,
                          help="Higher = removes more shades close to the key color."),
    "smoothness": setting("int", "Edge smoothness", 15, "Key", min=0, max=100,
                          help="Higher = softer edges."),
    "despill": setting("int", "Despill (remove green glow)", 60, "Key", min=0, max=100),
}


def key_frame(rgb, key, sim, smooth, spill):
    f = rgb.astype(np.float32) / 255.0
    k = np.array(key, dtype=np.float32) / 255.0

    def cbcr(a):
        r, g, b = a[..., 0], a[..., 1], a[..., 2]
        return (-0.168736 * r - 0.331264 * g + 0.5 * b, 0.5 * r - 0.418688 * g - 0.081312 * b)

    cb, cr = cbcr(f)
    kcb, kcr = cbcr(k.reshape(1, 1, 3))
    dist = np.sqrt((cb - kcb) ** 2 + (cr - kcr) ** 2)
    alpha = np.clip((dist - sim / 100.0 * 0.5) / max(smooth / 100.0 * 0.5, 1e-4), 0.0, 1.0)

    if spill > 0:
        ch = int(np.argmax(k))
        others = [i for i in range(3) if i != ch]
        if k[ch] > 0.5 and k[ch] >= 1.2 * max(k[others[0]], k[others[1]], 1e-3):
            limit = np.maximum(f[..., others[0]], f[..., others[1]])
            f[..., ch] += (np.minimum(f[..., ch], limit) - f[..., ch]) * (spill / 100.0)

    out = np.dstack([np.clip(f, 0, 1) * 255.0, alpha * 255.0]).astype(np.uint8)
    return out


def run(s):
    src = s["input_file"]
    if not src or not os.path.isfile(src):
        raise ValueError("Please choose an input image or video file.")
    key = parse_color(s["key_color"], "Color to remove")
    ext = os.path.splitext(src)[1].lower()
    is_image = ext in IMAGE_EXTS
    if not is_image and ext not in VIDEO_IN:
        raise ValueError(f"Unsupported input type '{ext}'.")

    out = s["output_file"].strip()
    if not out:
        stem = os.path.splitext(os.path.basename(src))[0]
        out = os.path.join("output", stem + "_keyed" + (".png" if is_image else ".webm"))
    oext = os.path.splitext(out)[1].lower()
    if is_image and oext != ".png":
        raise ValueError("For images the output file must end in .png")
    if not is_image and oext not in ALPHA_EXTS:
        raise ValueError("For videos the output must end in .webm or .mov (mp4 can't be transparent)")

    args = (key, s["similarity"], s["smoothness"], s["despill"])
    if is_image:
        rgb = np.asarray(Image.open(src).convert("RGB"))
        save_still(out, Image.fromarray(key_frame(rgb, *args), "RGBA"))
        return

    import imageio_ffmpeg
    reader = imageio_ffmpeg.read_frames(src, pix_fmt="rgb24")
    meta = next(reader)
    W, H = meta["size"]
    fps = meta.get("fps") or 30
    est = int((meta.get("duration") or 0) * fps)
    w2, h2 = even(W), even(H)
    writer = VideoWriter(out, (w2, h2), fps)
    print(f"Video {W}x{H} @ {fps:.2f} fps, about {est or '?'} frames")
    try:
        for i, raw in enumerate(reader):
            arr = np.frombuffer(raw, np.uint8).reshape(H, W, 3)[:h2, :w2]
            rgba = key_frame(arr, *args)
            writer.write(Image.fromarray(rgba, "RGBA"))
            if (i + 1) % 60 == 0:
                print(f"  {i + 1}/{est or '?'} frames")
    finally:
        reader.close()
        writer.close()
    print(f"Saved video: {out}  ({writer.count} frames, transparent)")