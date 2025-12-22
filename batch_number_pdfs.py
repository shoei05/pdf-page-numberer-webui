#!/usr/bin/env python3
"""Batch add page numbers (and optional headers) to PDFs.

Uses the same numbering logic as the web UI (app.pdf_numberer).
"""
from __future__ import annotations

import argparse
import io
import shutil
import subprocess
import tempfile
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional

from pypdf import PdfReader, PdfWriter

from app.pdf_numberer import NumberingOptions, add_page_numbers_to_pdf_bytes

A4_W = 595.275590551  # points
A4_H = 841.88976378
DOUBLE_A4_W = A4_W * 2
DOUBLE_A4_H = A4_H * 2
SIZE_TOL = 4.0  # points tolerance


@dataclass
class ProcessResult:
    input_path: Path
    output_path: Path
    page_count: int
    scaled_from_double_a4: bool
    added_page_numbers: bool
    added_header: bool
    skipped_reason: Optional[str] = None


def _is_double_a4(w: float, h: float) -> bool:
    return (
        abs(w - DOUBLE_A4_W) <= SIZE_TOL and abs(h - DOUBLE_A4_H) <= SIZE_TOL
    ) or (
        abs(w - DOUBLE_A4_H) <= SIZE_TOL and abs(h - DOUBLE_A4_W) <= SIZE_TOL
    )


def _decrypt_if_needed(reader: PdfReader) -> None:
    if reader.is_encrypted:
        if int(reader.decrypt("")) == 0:
            raise ValueError("Encrypted PDF is not supported without a password.")


def normalize_double_a4_to_a4(pdf_bytes: bytes) -> tuple[bytes, bool]:
    reader = PdfReader(io.BytesIO(pdf_bytes))
    _decrypt_if_needed(reader)

    writer = PdfWriter()
    scaled_any = False

    for page in reader.pages:
        box = page.cropbox if hasattr(page, "cropbox") else page.mediabox
        llx = float(box.lower_left[0])
        lly = float(box.lower_left[1])
        urx = float(box.upper_right[0])
        ury = float(box.upper_right[1])
        w = urx - llx
        h = ury - lly

        if _is_double_a4(w, h):
            page.scale_by(0.5)
            scaled_any = True
        writer.add_page(page)

    if not scaled_any:
        return pdf_bytes, False

    out = io.BytesIO()
    writer.write(out)
    return out.getvalue(), True


def repair_with_qpdf(pdf_bytes: bytes) -> tuple[bytes, bool]:
    qpdf_path = shutil.which("qpdf")
    if not qpdf_path:
        return pdf_bytes, False

    with tempfile.TemporaryDirectory() as tmp_dir:
        in_path = Path(tmp_dir) / "in.pdf"
        out_path = Path(tmp_dir) / "out.pdf"
        in_path.write_bytes(pdf_bytes)
        try:
            subprocess.run(
                [qpdf_path, "--linearize", str(in_path), str(out_path)],
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
        except Exception:
            return pdf_bytes, False
        if not out_path.exists():
            return pdf_bytes, False
        return out_path.read_bytes(), True


def compute_header_text_for_special_folders(
    rel_path: Path,
    folder3_name: Optional[str],
    folder4_name: Optional[str],
) -> Optional[str]:
    parts = rel_path.parts
    if not parts:
        return None

    if folder3_name and parts[0] == folder3_name:
        # Expect: 3_.../<univ>/<file.pdf>
        if len(parts) >= 3:
            univ = parts[1]
            stem = rel_path.stem
            stem = stem.lstrip()
            m = re.match(r"^(\d+)", stem)
            if m:
                num = m.group(1)
                return unicodedata.normalize("NFC", f"{univ} {num}")
            first_char = stem[0] if stem else ""
            if first_char:
                return unicodedata.normalize("NFC", f"{univ} {first_char}")
        return None

    if folder4_name and parts[0] == folder4_name:
        return unicodedata.normalize("NFC", rel_path.stem)

    return None


def iter_pdf_files(root: Path) -> Iterable[Path]:
    for path in root.rglob("*.pdf"):
        if path.is_file():
            yield path


def add_page_numbers(pdf_bytes: bytes) -> bytes:
    options = NumberingOptions(
        start_page=1,
        end_page=None,
        start_number=1,
        number_style="arabic",
        text_template="",
        font_key="dejavu_sans_bold",
        font_size=20.0,
        color_rgb=(0.0, 0.0, 1.0),
        x_frac=0.5000,
        y_frac=0.0061,
    )
    return add_page_numbers_to_pdf_bytes(pdf_bytes, options)


def add_header_text(pdf_bytes: bytes, header_text: str, *, x_frac: float, y_frac: float) -> bytes:
    options = NumberingOptions(
        start_page=1,
        end_page=None,
        start_number=1,
        number_style="arabic",
        text_template=header_text,
        font_key="heisei_kakugo_w5",
        font_size=20.0,
        color_rgb=(0.0, 0.0, 1.0),
        x_frac=x_frac,
        y_frac=y_frac,
    )
    return add_page_numbers_to_pdf_bytes(pdf_bytes, options)


def process_pdf(
    input_path: Path,
    output_path: Path,
    rel_path: Path,
    folder3_name: str,
    folder4_name: str,
    repair: bool,
) -> ProcessResult:
    original_bytes = input_path.read_bytes()
    if repair:
        original_bytes, _ = repair_with_qpdf(original_bytes)

    scaled_bytes, scaled = normalize_double_a4_to_a4(original_bytes)

    reader = PdfReader(io.BytesIO(scaled_bytes))
    _decrypt_if_needed(reader)
    total_pages = len(reader.pages)

    out_bytes = scaled_bytes

    added_numbers = False
    if total_pages >= 2:
        out_bytes = add_page_numbers(out_bytes)
        added_numbers = True

    header_text = compute_header_text_for_special_folders(rel_path, folder3_name, folder4_name)
    added_header = False
    if header_text:
        # Use different header positions for folder3 and folder4
        parts = rel_path.parts
        if parts and parts[0] == folder4_name:
            out_bytes = add_header_text(out_bytes, header_text, x_frac=0.5000, y_frac=0.9693)
            added_header = True
        else:
            out_bytes = add_header_text(out_bytes, header_text, x_frac=0.83, y_frac=0.9556)
            added_header = True

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(out_bytes)

    return ProcessResult(
        input_path=input_path,
        output_path=output_path,
        page_count=total_pages,
        scaled_from_double_a4=scaled,
        added_page_numbers=added_numbers,
        added_header=added_header,
    )


def _detect_special_folder(input_root: Path, prefix: str) -> Optional[str]:
    candidates = [p.name for p in input_root.iterdir() if p.is_dir() and p.name.startswith(prefix)]
    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0]
    # If multiple, pick the first in sorted order for determinism.
    return sorted(candidates)[0]


def main() -> int:
    parser = argparse.ArgumentParser(description="Batch add page numbers to PDFs.")
    parser.add_argument("--input-root", required=True, type=Path)
    parser.add_argument("--output-root", required=True, type=Path)
    parser.add_argument(
        "--folder3-name",
        default=None,
        help="Relative folder name for special header rule (folder + first char).",
    )
    parser.add_argument(
        "--folder4-name",
        default=None,
        help="Relative folder name for special header rule (filename).",
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--repair-with-qpdf",
        action="store_true",
        help="Rewrite PDFs with qpdf before processing to avoid broken xref issues.",
    )
    parser.add_argument(
        "--include-prefix",
        default=None,
        help="Only process PDFs under this relative prefix (e.g. '4_実施状況等を取りまとめた報告書').",
    )

    args = parser.parse_args()

    input_root = args.input_root.resolve()
    output_root = args.output_root.resolve()

    folder3_name = args.folder3_name or _detect_special_folder(input_root, "3_")
    folder4_name = args.folder4_name or _detect_special_folder(input_root, "4_")
    include_prefix_parts = None
    if args.include_prefix:
        include_prefix_parts = Path(args.include_prefix).parts

    results: list[ProcessResult] = []

    for pdf_path in iter_pdf_files(input_root):
        rel_path = pdf_path.relative_to(input_root)
        out_path = output_root / rel_path
        if include_prefix_parts:
            if rel_path.parts[: len(include_prefix_parts)] != include_prefix_parts:
                results.append(
                    ProcessResult(
                        input_path=pdf_path,
                        output_path=out_path,
                        page_count=0,
                        scaled_from_double_a4=False,
                        added_page_numbers=False,
                        added_header=False,
                        skipped_reason="filtered",
                    )
                )
                continue

        if args.dry_run:
            results.append(
                ProcessResult(
                    input_path=pdf_path,
                    output_path=out_path,
                    page_count=0,
                    scaled_from_double_a4=False,
                    added_page_numbers=False,
                    added_header=False,
                    skipped_reason="dry-run",
                )
            )
            continue

        results.append(
            process_pdf(
                input_path=pdf_path,
                output_path=out_path,
                rel_path=rel_path,
                folder3_name=folder3_name or "",
                folder4_name=folder4_name or "",
                repair=args.repair_with_qpdf,
            )
        )

    # Simple summary
    total = len(results)
    numbered = sum(1 for r in results if r.added_page_numbers)
    headers = sum(1 for r in results if r.added_header)
    scaled = sum(1 for r in results if r.scaled_from_double_a4)

    print(f"Processed: {total}")
    print(f"Page numbers added (>=2 pages): {numbered}")
    print(f"Header text added (special folders): {headers}")
    print(f"Scaled from double A4: {scaled}")
    print(f"Output root: {output_root}")
    if folder3_name:
        print(f"Special folder (3_): {folder3_name}")
    if folder4_name:
        print(f"Special folder (4_): {folder4_name}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
