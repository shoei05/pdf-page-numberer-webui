from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path
from typing import Tuple, Literal, Optional

from pypdf import PdfReader, PdfWriter, Transformation
from pypdf.errors import DependencyError
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFont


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


_FONTS_REGISTERED = False


def _fonts_dir() -> Path:
    return Path(__file__).resolve().parent / "fonts"


def register_fonts() -> None:
    """
    同梱した TrueType フォントを ReportLab に登録します。
    失敗しても、処理自体は続行できるようにしています（Helvetica-Boldへフォールバック）。
    """
    global _FONTS_REGISTERED
    if _FONTS_REGISTERED:
        return

    fonts = _fonts_dir()
    try:
        pdfmetrics.registerFont(TTFont("DejaVuSans-Bold", str(fonts / "DejaVuSans-Bold.ttf")))
    except Exception:
        pass

    try:
        pdfmetrics.registerFont(TTFont("NotoSansSymbols-Bold", str(fonts / "NotoSansSymbols-Bold.ttf")))
    except Exception:
        pass

    try:
        pdfmetrics.registerFont(UnicodeCIDFont("HeiseiKakuGo-W5"))
    except Exception:
        pass

    _FONTS_REGISTERED = True


def available_fonts() -> dict[str, str]:
    """
    UI用：フォントキー -> ReportLabで使うフォント名
    """
    return {
        "dejavu_sans_bold": "DejaVuSans-Bold",
        "noto_symbols_bold": "NotoSansSymbols-Bold",
        "heisei_kakugo_w5": "HeiseiKakuGo-W5",
        "helvetica_bold": "Helvetica-Bold",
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


def _make_overlay_pdf_bytes(
    page_w: float,
    page_h: float,
    text: str,
    x: float,
    y: float,
    font_name: str,
    font_size: float,
    rgb: Tuple[float, float, float],
) -> bytes:
    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=(page_w, page_h))

    c.setFillColorRGB(*rgb)
    c.setFont(font_name, font_size)

    # x,y は「中央寄せ・ベースライン」です
    c.drawCentredString(x, y, text)

    c.showPage()
    c.save()
    return buf.getvalue()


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
        reader = PdfReader(io.BytesIO(pdf_bytes))
    except DependencyError as e:
        # 暗号化PDF（AES）の読み込み時に cryptography が無いと発生します
        raise ValueError(
            "暗号化されたPDFの処理には cryptography が必要です。依存関係を入れて再起動してください。"
        ) from e

    if reader.is_encrypted:
        # 一部のPDFは「暗号化されているが、パスワード無しで開ける（空文字で復号できる）」ことがあります。
        # その場合は空パスワードで復号して続行します。
        try:
            if int(reader.decrypt("")) == 0:
                raise ValueError("このPDFはパスワードで保護されています。解除してからお試しください。")
        except DependencyError as e:
            raise ValueError(
                "暗号化されたPDFの処理には cryptography が必要です。依存関係を入れて再起動してください。"
            ) from e

    total_pages = len(reader.pages)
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

    writer = PdfWriter()

    # メタデータの引き継ぎ（失敗しても続行）
    try:
        if reader.metadata:
            writer.add_metadata({k: str(v) for k, v in reader.metadata.items() if v is not None})
    except Exception:
        pass

    font_map = available_fonts()
    font_name = font_map.get(opt.font_key, "Helvetica-Bold")

    for i, page in enumerate(reader.pages):
        page_no = i + 1
        if page_no < opt.start_page or page_no > end_page:
            writer.add_page(page)
            continue

        # 回転が入っているPDFで、位置ズレを減らす（可能なときだけ）
        try:
            page.transfer_rotation_to_content()
        except Exception:
            pass

        # 表示領域を基準にする（cropbox）
        box = page.cropbox if hasattr(page, "cropbox") else page.mediabox
        llx = float(box.lower_left[0])
        lly = float(box.lower_left[1])
        urx = float(box.upper_right[0])
        ury = float(box.upper_right[1])
        w = urx - llx
        h = ury - lly

        x = x_frac * w
        y = y_frac * h

        idx_in_range = page_no - opt.start_page
        n_text = format_number(opt.start_number + idx_in_range, opt.number_style)
        text = _render_text(opt.text_template, n=n_text, page=page_no, total=total_pages)

        overlay_bytes = _make_overlay_pdf_bytes(
            page_w=w,
            page_h=h,
            text=text,
            x=x,
            y=y,
            font_name=font_name,
            font_size=float(opt.font_size),
            rgb=opt.color_rgb,
        )

        overlay_page = PdfReader(io.BytesIO(overlay_bytes)).pages[0]

        # cropbox が (0,0) から始まらないPDFに合わせて位置をずらす
        if llx != 0 or lly != 0:
            overlay_page.add_transformation(Transformation().translate(tx=llx, ty=lly))

        # 元ページに重ねる（上に描画）
        page.merge_page(overlay_page, over=True)
        writer.add_page(page)

    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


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
