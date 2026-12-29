"""Convert photos into the 13.3" Spectra 6 panel's native 4bpp buffer.

Panel native resolution is 1200x1600 (portrait). Buffer layout matches the
Seeed_GFX EPaper sprite: row-major, 2 pixels per byte, left pixel in the
high nibble, using Seeed_GFX color codes.
"""

from pathlib import Path

import epaper_dithering as epd
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps

try:
    import pillow_heif

    pillow_heif.register_heif_opener()
except ImportError:
    pass

PANEL_W, PANEL_H = 1200, 1600
BUFFER_SIZE = PANEL_W * PANEL_H // 2

BLACK, WHITE, YELLOW, RED, BLUE, GREEN = range(6)
SEEED_CODES = np.array([0xF, 0x0, 0xB, 0x6, 0xD, 0x2], dtype=np.uint8)

# Measured Spectra 6 colors (epdoptimize; its white and black match our own panel readings).
COLOR_NAMES = ["black", "white", "yellow", "red", "blue", "green"]
MEASURED = np.array(
    [[31, 34, 38], [185, 199, 201], [193, 187, 30], [98, 32, 30], [35, 63, 142], [53, 86, 58]],
    dtype=np.float32,
)

# Dither target: the measured colors rescaled so the panel's black and white become 0 and 255,
# the way the eye adapts to the panel's own white. Unlike ideal RGB it keeps the inks' real
# relative hue and darkness (blue and red are dark); unlike the raw readings it does not turn
# light blues and cyans into white.
DITHER_PALETTE = np.clip((MEASURED - MEASURED[0]) * 255 / (MEASURED[1] - MEASURED[0]), 0, 255).astype(int)

DITHER_MODES = {m.name.lower(): m for m in epd.DitherMode}

DEFAULTS = {
    "orientation": "landscape",
    "landscape_rotation": 90,
    "portrait_rotation": 0,
    "fit": "smart",
    "sharpness": 1.2,
    "dither": "burkes",
    "saturation": 1.4,
    "exposure": 1.0,
    "shadows": 0.3,
    "highlights": 0.3,
    "tone": "auto",
    "gamut": "auto",
    "palette": DITHER_PALETTE.tolist(),
}

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif", ".bmp", ".tif", ".tiff"}


def palette(cfg):
    colors = {name: tuple(int(c) for c in rgb) for name, rgb in zip(COLOR_NAMES, cfg["palette"])}
    return epd.ColorPalette(colors=colors, accent="red", scheme=epd.ColorScheme.BWGBRY)


def _canvas_size(cfg):
    if cfg["orientation"] == "landscape":
        return PANEL_H, PANEL_W
    return PANEL_W, PANEL_H


def _fit(img, size, mode):
    w, h = size
    src_landscape = img.width >= img.height
    dst_landscape = w >= h
    if mode == "cover" or (mode == "smart" and src_landscape == dst_landscape):
        return ImageOps.fit(img, size, Image.Resampling.LANCZOS, centering=(0.5, 0.4))
    background = ImageOps.fit(img, size, Image.Resampling.BILINEAR).filter(ImageFilter.GaussianBlur(40))
    background = ImageEnhance.Brightness(background).enhance(0.85)
    fg = ImageOps.contain(img, size, Image.Resampling.LANCZOS)
    background.paste(fg, ((w - fg.width) // 2, (h - fg.height) // 2))
    return background


def prepare(path, cfg=None):
    """Return the enhanced RGB image at frame orientation, before dithering."""
    cfg = {**DEFAULTS, **(cfg or {})}
    img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    img = _fit(img, _canvas_size(cfg), cfg["fit"])
    return ImageEnhance.Sharpness(img).enhance(cfg["sharpness"])


def dither(img, cfg=None):
    """Tone-map into the panel's range, then error-diffuse in OKLab with serpentine scan.

    Saturation, shadow lift, highlight compression, dynamic-range fit (tone) and gamut
    compression all happen inside epaper_dithering. Returns a uint8 index array (H, W).
    """
    cfg = {**DEFAULTS, **(cfg or {})}
    out = epd.dither_image(
        img, palette(cfg), mode=DITHER_MODES[cfg["dither"]], serpentine=True,
        exposure=cfg["exposure"], saturation=cfg["saturation"], shadows=cfg["shadows"],
        highlights=cfg["highlights"], tone=cfg["tone"], gamut=cfg["gamut"],
    )
    return np.asarray(out, dtype=np.uint8)


def to_panel(indices, cfg=None):
    """Rotate frame-oriented indices into the panel's native 1200x1600 layout."""
    cfg = {**DEFAULTS, **(cfg or {})}
    if cfg["orientation"] == "landscape":
        k = 1 if cfg["landscape_rotation"] == 90 else 3
        indices = np.rot90(indices, k=k)
    elif cfg["portrait_rotation"] == 180:
        indices = np.rot90(indices, k=2)
    assert indices.shape == (PANEL_H, PANEL_W), indices.shape
    return np.ascontiguousarray(indices)


def pack(panel_indices):
    codes = SEEED_CODES[panel_indices]
    return ((codes[:, 0::2] << 4) | codes[:, 1::2]).astype(np.uint8).tobytes()


def preview(indices, cfg=None):
    """What the frame will look like, using the measured (real-world) panel colors."""
    return Image.fromarray(MEASURED.astype(np.uint8)[indices], "RGB")


def draw_battery_badge(indices, percent):
    """Overlay a small battery icon in the bottom-right corner of frame-oriented indices."""
    img = Image.fromarray(indices, "L")
    d = ImageDraw.Draw(img)
    w, h = img.size
    x1, y1 = w - 24, h - 24
    x0, y0 = x1 - 64, y1 - 30
    d.rectangle([x0 - 4, y0 - 4, x1 + 10, y1 + 4], fill=WHITE)
    d.rectangle([x0, y0, x1, y1], outline=BLACK, width=3)
    d.rectangle([x1, y0 + 9, x1 + 6, y1 - 9], fill=BLACK)
    fill_w = max(4, int((x1 - x0 - 8) * percent / 100))
    color = RED if percent < 25 else YELLOW if percent < 50 else GREEN
    d.rectangle([x0 + 4, y0 + 4, x0 + 4 + fill_w, y1 - 4], fill=color)
    return np.asarray(img)


def render_file(path, cfg=None):
    """Full pipeline: returns frame-oriented palette indices."""
    return dither(prepare(path, cfg), cfg)


def is_image(path: Path):
    return path.suffix.lower() in IMAGE_EXTS and not path.name.startswith(".")


if __name__ == "__main__":
    import sys
    import time

    src, out = sys.argv[1], Path(sys.argv[2] if len(sys.argv) > 2 else "preview.png")
    t = time.time()
    idx = render_file(src)
    data = pack(to_panel(idx))
    preview(idx).save(out)
    out.with_suffix(".bin").write_bytes(data)
    print(f"{len(data)} bytes, {time.time() - t:.2f}s -> {out}")
