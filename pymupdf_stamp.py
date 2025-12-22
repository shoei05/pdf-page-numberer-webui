#!/usr/bin/env python3
"""Stamp page numbers and header text onto a PDF using PyMuPDF (fitz)."""
from __future__ import annotations

import argparse
from pathlib import Path

import fitz  # PyMuPDF


def pick_jp_font() -> tuple[str | None, fitz.Font | None]:
    candidates = [
        "/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc",
        "/System/Library/Fonts/ヒラギノ角ゴシック W5.ttc",
        "/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc",
        "/System/Library/Fonts/ヒラギノ丸ゴ ProN W4.ttc",
        "/System/Library/Fonts/ヒラギノ明朝 ProN W3.ttc",
        "/Library/Fonts/Arial Unicode.ttf",
    ]
    for path in candidates:
        p = Path(path)
        if p.exists():
            try:
                font = fitz.Font(fontfile=str(p))
                return str(p), font
            except Exception:
                continue
    return None, None


def draw_centered(page: fitz.Page, text: str, x: float, y: float, font: fitz.Font | None, fontsize: float, color: tuple[float, float, float], fontfile: str | None):
    if font:
        text_w = font.text_length(text, fontsize)
        fontname = "jpfont"
    else:
        text_w = fitz.get_text_length(text, fontsize=fontsize, fontname="helv")
        fontname = "helv"

    x0 = x - (text_w / 2.0)
    page.insert_text(
        (x0, y),
        text,
        fontsize=fontsize,
        fontname=fontname,
        fontfile=fontfile,
        color=color,
        overlay=True,
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--header-text", required=True)
    parser.add_argument("--page-num", action="store_true")
    parser.add_argument("--page-num-x", type=float, default=0.5)
    parser.add_argument("--page-num-y", type=float, default=0.0061)
    parser.add_argument("--header-x", type=float, default=0.5)
    parser.add_argument("--header-y", type=float, default=0.9693)
    parser.add_argument("--fontsize", type=float, default=20.0)
    args = parser.parse_args()

    if not args.input.exists():
        raise SystemExit(f"input not found: {args.input}")

    font_path, font = pick_jp_font()
    if font_path:
        print(f"font: {font_path}")
    else:
        print("font: built-in helv (fallback)")

    doc = fitz.open(str(args.input))
    total = len(doc)

    for i in range(total):
        page = doc[i]
        w = page.rect.width
        h = page.rect.height

        # Header (top area). y_frac is from bottom, convert to top-origin.
        header_x = w * args.header_x
        header_y = h - (h * args.header_y)
        draw_centered(page, args.header_text, header_x, header_y, font, args.fontsize, (0, 0, 1), font_path)

        if args.page_num and total >= 2:
            num_text = str(i + 1)
            num_x = w * args.page_num_x
            num_y = h - (h * args.page_num_y)
            draw_centered(page, num_text, num_x, num_y, font, args.fontsize, (0, 0, 1), font_path)

    doc.save(str(args.output))
    doc.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
