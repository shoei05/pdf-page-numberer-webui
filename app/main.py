from __future__ import annotations

import io
from pathlib import Path
from typing import Optional
from urllib.parse import quote

from fastapi import FastAPI, File, Form, UploadFile, Request
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.templating import Jinja2Templates

from .pdf_numberer import (
    NumberingOptions,
    add_page_numbers_to_pdf_bytes,
    hex_to_rgb01,
    register_fonts,
)

APP_DIR = Path(__file__).resolve().parent

app = FastAPI(title="PDF Page Numberer Web UI")

app.mount("/static", StaticFiles(directory=str(APP_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(APP_DIR / "templates"))


FONT_CHOICES = [
    {
        "key": "dejavu_sans_bold",
        "label": "DejaVu Sans Bold（ゴシック）",
        "note": "ふつうの数字向き。①〜⑩は表示できることが多いです。",
    },
    {
        "key": "noto_symbols_bold",
        "label": "Noto Sans Symbols Bold（①〜⑳向き）",
        "note": "①〜⑳の記号が入っています。見た目は少し記号寄りです。",
    },
    {
        "key": "heisei_kakugo_w5",
        "label": "HeiseiKakuGo-W5（日本語/CID）",
        "note": "日本語テキスト向きです（PDFビューア側でフォントが置換されることがあります）。",
    },
    {
        "key": "helvetica_bold",
        "label": "Helvetica-Bold（内蔵フォント）",
        "note": "環境に依存しにくいですが、①などが出ないことがあります。",
    },
]

def _make_content_disposition(filename: str) -> str:
    """
    ブラウザ互換のため、ASCII fallback と RFC 5987 (filename*) を両方付けます。
    """
    name = Path(filename or "").name
    name = name.replace("\r", "").replace("\n", "").replace('"', "").strip()
    if not name:
        name = "numbered.pdf"
    if not name.lower().endswith(".pdf"):
        name = f"{name}.pdf"

    ascii_fallback = name.encode("ascii", "ignore").decode("ascii").strip() or "numbered.pdf"
    ascii_fallback = ascii_fallback.replace('"', "")
    return f'attachment; filename="{ascii_fallback}"; filename*=UTF-8\'\'{quote(name)}'


@app.on_event("startup")
def _startup() -> None:
    # フォント登録は一度でよい
    register_fonts()


@app.get("/", response_class=HTMLResponse)
def index(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "font_choices": FONT_CHOICES,
        },
    )


@app.post("/api/process", response_model=None)
async def process_pdf(
    file: UploadFile = File(...),
    start_page: int = Form(1),
    end_page: Optional[int] = Form(None),
    start_number: int = Form(1),
    number_style: str = Form("arabic"),  # arabic / circled
    text_template: str = Form(""),
    font_key: str = Form("dejavu_sans_bold"),
    font_size: float = Form(18.0),
    color_hex: str = Form("#0000ff"),
    x_frac: float = Form(0.5),
    y_frac: float = Form(0.05),
) -> StreamingResponse | JSONResponse:
    try:
        pdf_bytes = await file.read()
        if not pdf_bytes:
            return JSONResponse({"error": "PDFが読み込めませんでした。"}, status_code=400)

        rgb = hex_to_rgb01(color_hex)

        opt = NumberingOptions(
            start_page=int(start_page),
            end_page=int(end_page) if end_page is not None else None,
            start_number=int(start_number),
            number_style=("circled" if number_style == "circled" else "arabic"),
            text_template=str(text_template),
            font_key=(
                font_key
                if font_key
                in {"dejavu_sans_bold", "noto_symbols_bold", "heisei_kakugo_w5", "helvetica_bold"}
                else "dejavu_sans_bold"
            ),
            font_size=float(font_size),
            color_rgb=rgb,
            x_frac=float(x_frac),
            y_frac=float(y_frac),
        )

        out_bytes = add_page_numbers_to_pdf_bytes(pdf_bytes, opt)

        headers = {"Content-Disposition": _make_content_disposition(file.filename or "numbered.pdf")}

        return StreamingResponse(io.BytesIO(out_bytes), media_type="application/pdf", headers=headers)

    except Exception as e:
        # 想定外も含めて、UIに出せる形で返す
        return JSONResponse({"error": str(e)}, status_code=400)


def run() -> None:
    import uvicorn

    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=True)


if __name__ == "__main__":
    run()
