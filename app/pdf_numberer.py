from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Tuple, Literal, Optional

import fitz  # PyMuPDF


NumberStyle = Literal["arabic", "circled"]
FontKey = Literal[
    "dejavu_sans_bold",
    "noto_symbols_bold",
    "heisei_kakugo_w5",
    "helvetica_bold",
]


@dataclass(frozen=True)
class NumberingOptions:
    # 1始まり（inclusive）
    start_page: int = 1
    # 1始まり（inclusive）。None のときは最後まで
    end_page: Optional[int] = None
    start_number: int = 1
    number_style: NumberStyle = "arabic"
    # 高度オプション：出力する文字列のテンプレート
    # 例: "Page {n} / {total}"（{n}=連番、{page}=元のページ番号、{total}=総ページ数）
    # 空欄のときは従来通り、番号だけを出力します
    text_template: str = ""
    font_key: FontKey = "dejavu_sans_bold"
    font_size: float = 18.0
    color_rgb: Tuple[float, float, float] = (0.0, 0.0, 1.0)  # 青
    # 位置は「ページ幅に対する割合」「ページ高さに対する割合（下から）」で受け取る
    x_frac: float = 0.5
    y_frac: float = 0.05


@dataclass(frozen=True)
class ResolvedFont:
    fontname: str
    fontfile: str | None
    font: fitz.Font | None


_FONTS_REGISTERED = False
_FONT_CACHE: dict[str, ResolvedFont] = {}


def _fonts_dir() -> Path:
    return Path(__file__).resolve().parent / "fonts"


def _packaged_font_path(filename: str) -> Path | None:
    path = _fonts_dir() / filename
    return path if path.exists() else None


def _pick_jp_font_path() -> Path | None:
    candidates = [
        "/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc",
        "/System/Library/Fonts/ヒラギノ角ゴシック W5.ttc",
        "/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc",
        "/System/Library/Fonts/ヒラギノ丸ゴ ProN W4.ttc",
        "/System/Library/Fonts/ヒラギノ明朝 ProN W3.ttc",
        "/System/Library/Fonts/AppleGothic.ttf",
        "/System/Library/Fonts/AppleSDGothicNeo.ttc",
        "/Library/Fonts/Arial Unicode.ttf",
        "C:/Windows/Fonts/meiryo.ttc",
        "C:/Windows/Fonts/msgothic.ttc",
        "C:/Windows/Fonts/msmincho.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
    ]
    for cand in candidates:
        p = Path(cand)
        if not p.exists():
            continue
        try:
            fitz.Font(fontfile=str(p))
        except Exception:
            continue
        return p
    return None


def _resolve_font(font_key: FontKey) -> ResolvedFont:
    cached = _FONT_CACHE.get(font_key)
    if cached:
        return cached

    fontname = "helv"
    fontfile: str | None = None
    font: fitz.Font | None = None

    if font_key == "helvetica_bold":
        fontname = "helvb"
    elif font_key == "dejavu_sans_bold":
        path = _packaged_font_path("DejaVuSans-Bold.ttf")
        if path:
            fontfile = str(path)
            try:
                font = fitz.Font(fontfile=fontfile)
                fontname = "custom_dejavu"
            except Exception:
                fontfile = None
                font = None
                fontname = "helv"
    elif font_key == "noto_symbols_bold":
        path = _packaged_font_path("NotoSansSymbols-Bold.ttf")
        if path:
            fontfile = str(path)
            try:
                font = fitz.Font(fontfile=fontfile)
                fontname = "custom_noto_symbols"
            except Exception:
                fontfile = None
                font = None
                fontname = "helv"
    elif font_key == "heisei_kakugo_w5":
        path = _pick_jp_font_path()
        if path:
            fontfile = str(path)
            try:
                font = fitz.Font(fontfile=fontfile)
                fontname = "custom_jp"
            except Exception:
                fontfile = None
                font = None
                fontname = "helv"
        else:
            fallback = _packaged_font_path("DejaVuSans-Bold.ttf")
            if fallback:
                fontfile = str(fallback)
                try:
                    font = fitz.Font(fontfile=fontfile)
                    fontname = "custom_dejavu"
                except Exception:
                    fontfile = None
                    font = None
                    fontname = "helv"

    resolved = ResolvedFont(fontname=fontname, fontfile=fontfile, font=font)
    _FONT_CACHE[font_key] = resolved
    return resolved


def register_fonts() -> None:
    """
    PyMuPDF 用のフォントをプリロードします。
    失敗しても処理自体は続行できるようにしています（built-in フォールバック）。
    """
    global _FONTS_REGISTERED
    if _FONTS_REGISTERED:
        return

    # 代表的な同梱フォントだけ先にロードしておく
    _resolve_font("dejavu_sans_bold")
    _resolve_font("noto_symbols_bold")

    _FONTS_REGISTERED = True


def available_fonts() -> dict[str, str]:
    """
    UI用：フォントキー -> 内部フォント表現
    """
    return {
        "dejavu_sans_bold": "DejaVuSans-Bold.ttf",
        "noto_symbols_bold": "NotoSansSymbols-Bold.ttf",
        "heisei_kakugo_w5": "system-japanese",
        "helvetica_bold": "helvb",
    }


def format_number(n: int, style: NumberStyle) -> str:
    if style == "circled":
        # ①(1)〜⑳(20) まで。フォントによっては 11〜20 が表示できないことがあります。
        if 1 <= n <= 20:
            return chr(0x2460 + (n - 1))
        return str(n)
    return str(n)


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def _normalize_single_line(s: str) -> str:
    # PDFへの描画は1行にしておく（改行はスペースに潰す）
    s = (s or "").replace("\r\n", "\n").replace("\r", "\n").replace("\n", " ")
    return s.strip()


def _render_text(template: str, *, n: str, page: int, total: int) -> str:
    t = _normalize_single_line(template)
    if not t:
        return n
    return t.replace("{n}", n).replace("{page}", str(page)).replace("{total}", str(total))


def _text_width(text: str, font: fitz.Font | None, fontname: str, fontsize: float) -> float:
    if font is not None:
        return font.text_length(text, fontsize)
    return fitz.get_text_length(text, fontsize=fontsize, fontname=fontname)


def add_page_numbers_to_pdf_bytes(pdf_bytes: bytes, opt: NumberingOptions) -> bytes:
    register_fonts()

    if opt.start_number < 1:
        raise ValueError("開始番号は1以上にしてください。")
    if opt.start_page < 1:
        raise ValueError("開始ページは1以上にしてください。")

    # 位置の割合は 0〜1 の範囲に収める
    x_frac = _clamp(opt.x_frac, 0.0, 1.0)
    y_frac = _clamp(opt.y_frac, 0.0, 1.0)

    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    except Exception as e:
        raise ValueError("PDFが読み込めませんでした。") from e

    try:
        if doc.is_encrypted:
            # 空パスワードで開けるPDFもあるため試す
            if not doc.authenticate(""):
                raise ValueError("このPDFはパスワードで保護されています。解除してからお試しください。")

        total_pages = doc.page_count
        if total_pages == 0:
            raise ValueError("このPDFにはページがありません。")

        end_page = total_pages if opt.end_page is None else int(opt.end_page)
        if end_page < 1:
            raise ValueError("終了ページは1以上にしてください。")
        if opt.start_page > total_pages:
            raise ValueError(f"開始ページが総ページ数を超えています。（総ページ数: {total_pages}）")
        if end_page > total_pages:
            raise ValueError(f"終了ページが総ページ数を超えています。（総ページ数: {total_pages}）")
        if end_page < opt.start_page:
            raise ValueError("終了ページは開始ページ以上にしてください。")

        resolved = _resolve_font(opt.font_key)
        fontname = resolved.fontname
        fontfile = resolved.fontfile
        font = resolved.font

        for i in range(total_pages):
            page_no = i + 1
            if page_no < opt.start_page or page_no > end_page:
                continue

            page = doc[i]
            rect = page.rect
            w = rect.width
            h = rect.height

            x = rect.x0 + (x_frac * w)
            # PyMuPDF は上基準なので、下基準の y を変換する
            y = rect.y0 + (1.0 - y_frac) * h

            idx_in_range = page_no - opt.start_page
            n_text = format_number(opt.start_number + idx_in_range, opt.number_style)
            text = _render_text(opt.text_template, n=n_text, page=page_no, total=total_pages)
            if not text:
                continue

            text_w = _text_width(text, font, fontname, float(opt.font_size))
            x0 = x - (text_w / 2.0)

            page.insert_text(
                (x0, y),
                text,
                fontsize=float(opt.font_size),
                fontname=fontname,
                fontfile=fontfile,
                color=opt.color_rgb,
                overlay=True,
            )

        return doc.tobytes()
    finally:
        doc.close()


def hex_to_rgb01(hex_color: str) -> Tuple[float, float, float]:
    """
    '#0000ff' のようなカラーコードを (0〜1, 0〜1, 0〜1) に変換します。
    """
    s = (hex_color or "").strip()
    if not s.startswith("#") or len(s) != 7:
        raise ValueError("色は #RRGGBB 形式で指定してください。")

    r = int(s[1:3], 16)
    g = int(s[3:5], 16)
    b = int(s[5:7], 16)
    return (r / 255.0, g / 255.0, b / 255.0)
