#!/usr/bin/env python3
"""Build a numbered contact sheet of the frame library, for picking photos to delete.

Usage: python3 scripts/contact_sheet.py [out.png] [--cols 3] [--cell 520]
Order matches framectl list (newest first) unless --chrono is passed.
"""
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
PHOTOS = ROOT / "photos"
FRAMECTL = ROOT / "server" / "framectl.py"


def listing(chrono=False):
    out = subprocess.run([sys.executable, str(FRAMECTL), "list"],
                         capture_output=True, text=True, check=True).stdout
    items = json.loads(out)
    return sorted(items, key=lambda p: p["added"]) if chrono else items


def font(size):
    for p in ("/System/Library/Fonts/Supplemental/Arial Bold.ttf",
              "/System/Library/Fonts/Helvetica.ttc"):
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                pass
    return ImageFont.load_default()


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    out_path = Path(args[0]) if args else ROOT / "cache" / "contact-sheet.png"
    cols = int(sys.argv[sys.argv.index("--cols") + 1]) if "--cols" in sys.argv else 3
    cell = int(sys.argv[sys.argv.index("--cell") + 1]) if "--cell" in sys.argv else 520
    bar = int(cell * 0.11)
    pad = 12
    items = listing(chrono="--chrono" in sys.argv)
    rows = (len(items) + cols - 1) // cols
    W = cols * cell + (cols + 1) * pad
    H = rows * (cell + bar) + (rows + 1) * pad
    sheet = Image.new("RGB", (W, H), "#111111")
    draw = ImageDraw.Draw(sheet)
    f = font(int(bar * 0.62))
    for i, item in enumerate(items, 1):
        r, c = divmod(i - 1, cols)
        x = pad + c * (cell + pad)
        y = pad + r * (cell + bar + pad)
        img = Image.open(PHOTOS / item["photo"]).convert("RGB")
        img.thumbnail((cell, cell), Image.LANCZOS)
        sheet.paste(img, (x + (cell - img.width) // 2, y + (cell - img.height) // 2))
        draw.rectangle([x, y + cell, x + cell, y + cell + bar], fill="#000000")
        label = str(i)
        tb = draw.textbbox((0, 0), label, font=f)
        draw.text((x + (cell - (tb[2] - tb[0])) / 2 - tb[0],
                   y + cell + (bar - (tb[3] - tb[1])) / 2 - tb[1]), label, font=f, fill="#ffffff")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path)
    print(out_path)
    print(f"{len(items)} photos, {cols} cols")


if __name__ == "__main__":
    main()
