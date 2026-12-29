#!/usr/bin/env python3
"""Renumber every photo in the frame library to 1..N (chronological by added time).

Renames files in place inside photos/whatsapp and the photos/icloud symlink target,
so the frame keeps showing them. Prints the old->new mapping.

Usage: python3 scripts/renumber_photos.py [--dry-run]
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PHOTOS = ROOT / "photos"
FRAMECTL = ROOT / "server" / "framectl.py"


def listing():
    out = subprocess.run([sys.executable, str(FRAMECTL), "list"],
                         capture_output=True, text=True, check=True).stdout
    return sorted(json.loads(out), key=lambda p: p["added"])


def main():
    dry = "--dry-run" in sys.argv
    items = listing()
    mapping = []
    # two-phase: park on temp names first so 1.jpg can never collide with a real name
    for i, item in enumerate(items, 1):
        src = PHOTOS / item["photo"]
        tmp = src.with_name(f".renumber-{i}{src.suffix}")
        dst = src.with_name(f"{i}{src.suffix.lower()}")
        mapping.append((item["photo"], str(dst.relative_to(PHOTOS))))
        if dry:
            continue
        if not src.exists():
            print(f"MISSING {src}", file=sys.stderr)
            continue
        if tmp.exists():
            tmp.unlink()
        src.rename(tmp)
    if not dry:
        for i, item in enumerate(items, 1):
            src = PHOTOS / item["photo"]
            tmp = src.with_name(f".renumber-{i}{src.suffix}")
            dst = src.with_name(f"{i}{src.suffix.lower()}")
            if tmp.exists():
                if dst.exists():
                    dst.unlink()
                tmp.rename(dst)
    for old, new in mapping:
        print(f"{new}\t<- {old}")


if __name__ == "__main__":
    main()
