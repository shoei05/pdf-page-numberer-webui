from __future__ import annotations

import re
from pathlib import Path

try:
    import streamlit as st
except ModuleNotFoundError as e:  # pragma: no cover
    raise SystemExit(
        "Streamlit が入っていません。`uv sync --extra streamlit` を実行してから\n"
        "`uv run streamlit run streamlit_app.py` で起動してください。"
    ) from e

from app.pdf_numberer import NumberingOptions, add_page_numbers_to_pdf_bytes, hex_to_rgb01


FONT_CHOICES: list[dict[str, str]] = [
    {
        "key": "dejavu_sans_bold",
        "label": "DejaVu Sans Bold（ゴシック）",
    },
    {
        "key": "noto_symbols_bold",
        "label": "Noto Sans Symbols Bold（①〜⑳向き）",
    },
    {
        "key": "heisei_kakugo_w5",
        "label": "HeiseiKakuGo-W5（日本語/CID）",
    },
    {
        "key": "helvetica_bold",
        "label": "Helvetica-Bold（内蔵フォント）",
    },
]


def _has_non_ascii(s: str) -> bool:
    return bool(re.search(r"[^\x00-\x7F]", s or ""))


def _output_filename(original: str) -> str:
    name = Path(original or "numbered.pdf").name
    name = name.strip() or "numbered.pdf"
    if not name.lower().endswith(".pdf"):
        name = f"{name}.pdf"
    return name


st.set_page_config(page_title="PDF Page Numberer", layout="centered")
st.title("PDF Page Numberer（Streamlit）")

st.caption("FastAPI版と同じ処理で、Streamlitからも番号入りPDFを作れます。")

uploaded = st.file_uploader("PDF", type=["pdf"])

col_a, col_b = st.columns(2)
with col_a:
    start_page = int(st.number_input("開始ページ", min_value=1, value=1, step=1))
with col_b:
    end_last = st.checkbox("終了ページ: 最後まで", value=True)
    end_page = None
    if not end_last:
        end_page = int(st.number_input("終了ページ", min_value=1, value=start_page, step=1))

col_c, col_d = st.columns(2)
with col_c:
    start_number = int(st.number_input("開始番号", min_value=1, value=1, step=1))
with col_d:
    number_style = st.selectbox("表記", options=["arabic", "circled"], format_func=lambda v: "①②③…" if v == "circled" else "1,2,3…")

text_template = st.text_input(
    "フリーテキスト（固定文字/テンプレート）",
    placeholder="例: 資料１（固定） / 資料{n} / p.{page} / {total}",
)
st.caption("置換：{n}=連番、{page}=元のページ番号、{total}=総ページ数（{n}が無い場合は固定文字）")

default_font = "heisei_kakugo_w5" if _has_non_ascii(text_template) else "dejavu_sans_bold"
font_key = st.selectbox(
    "フォント",
    options=[f["key"] for f in FONT_CHOICES],
    index=[f["key"] for f in FONT_CHOICES].index(default_font),
    format_func=lambda k: next((f["label"] for f in FONT_CHOICES if f["key"] == k), k),
)

col_e, col_f = st.columns(2)
with col_e:
    font_size = float(st.number_input("文字サイズ", min_value=6.0, max_value=96.0, value=18.0, step=1.0))
with col_f:
    color_hex = st.color_picker("色", value="#0000ff")

st.subheader("位置（割合）")
st.caption("x: 左→右（0〜1） / y: 下→上（0〜1）")
col_g, col_h = st.columns(2)
with col_g:
    x_frac = float(st.slider("x", min_value=0.0, max_value=1.0, value=0.5, step=0.001))
with col_h:
    y_frac = float(st.slider("y", min_value=0.0, max_value=1.0, value=0.05, step=0.001))

generate = st.button("番号入りPDFを作る", type="primary", disabled=uploaded is None)

if generate:
    if uploaded is None:
        st.error("PDFを選んでください。")
        st.stop()

    try:
        rgb = hex_to_rgb01(color_hex)
        opt = NumberingOptions(
            start_page=start_page,
            end_page=end_page,
            start_number=start_number,
            number_style="circled" if number_style == "circled" else "arabic",
            text_template=text_template,
            font_key=font_key,
            font_size=font_size,
            color_rgb=rgb,
            x_frac=x_frac,
            y_frac=y_frac,
        )

        with st.spinner("作成しています…"):
            out_bytes = add_page_numbers_to_pdf_bytes(uploaded.getvalue(), opt)

        st.success("できました。")
        st.download_button(
            "ダウンロード",
            data=out_bytes,
            file_name=_output_filename(uploaded.name),
            mime="application/pdf",
        )

    except Exception as e:
        st.error(str(e))

