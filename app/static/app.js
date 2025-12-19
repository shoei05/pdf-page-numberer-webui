(() => {
  const $ = (id) => document.getElementById(id);

  const pdfFile = $("pdfFile");
  const paperPreset = $("paperPreset");
  const startPage = $("startPage");
  const endPage = $("endPage");
  const startNumber = $("startNumber");
  const numberStyle = $("numberStyle");
  const textTemplate = $("textTemplate");
  const fontKey = $("fontKey");
  const fontSize = $("fontSize");
  const colorHex = $("colorHex");
  const posReadout = $("posReadout");
  const generateBtn = $("generateBtn");
  const statusEl = $("status");
  const downloadLink = $("downloadLink");
  const resetBottomCenter = $("resetBottomCenter");
  const resetTopRight = $("resetTopRight");
  const fontNote = $("fontNote");

  const canvas = $("previewCanvas");
  const ctx = canvas.getContext("2d");

  const presets = {
    a4p: { name: "A4 縦", wmm: 210, hmm: 297 },
    a4l: { name: "A4 横", wmm: 297, hmm: 210 },
    b5p: { name: "B5 縦", wmm: 182, hmm: 257 },
    b5l: { name: "B5 横", wmm: 257, hmm: 182 },
    letterp: { name: "Letter 縦", wmm: 216, hmm: 279 },
    letterl: { name: "Letter 横", wmm: 279, hmm: 216 },
  };

  const fontChoices = window.__FONT_CHOICES__ || [];

  // 位置は「割合」で持つ（0〜1）。y は下からの割合。
  let xFrac = 0.5;
  let yFrac = 0.05;

  // 描画用（CSSピクセル）
  let cssW = 700;
  let cssH = 700;
  let dpr = window.devicePixelRatio || 1;

  // ドラッグ用
  let dragging = false;
  let dragDx = 0;
  let dragDy = 0;

  function templateUsesNumber() {
    const tpl = ((textTemplate && textTemplate.value) ? textTemplate.value : "").trim();
    return tpl.includes("{n}");
  }

  function templateHasNonAscii() {
    const tpl = ((textTemplate && textTemplate.value) ? textTemplate.value : "").trim();
    return tpl !== "" && /[^\x00-\x7F]/.test(tpl);
  }

  function maybeAutoSelectJapaneseFont() {
    if (!textTemplate) return;
    if (!templateHasNonAscii()) return;

    // 日本語などが含まれる場合、デフォルトフォントだと豆腐になることが多いので自動で切り替える
    if (fontKey.value !== "heisei_kakugo_w5") {
      fontKey.value = "heisei_kakugo_w5";
      updateFontNote();
    }
  }

  function updateNumberingControlsEnabled() {
    if (!textTemplate) return;
    const tpl = (textTemplate.value || "").trim();
    const fixedTextMode = tpl !== "" && !templateUsesNumber();

    startNumber.disabled = fixedTextMode;
    numberStyle.disabled = fixedTextMode;

    if (fixedTextMode) {
      // 文字表示に関係しない入力は、見た目を安定させるために値を固定
      startNumber.value = startNumber.value || "1";
      if (!numberStyle.value) numberStyle.value = "arabic";
    }
  }

  function getPreset() {
    return presets[paperPreset.value] || presets.a4p;
  }

  function getPreviewText() {
    maybeAutoSelectJapaneseFont();
    updateNumberingControlsEnabled();

    const nRaw = parseInt(startNumber.value || "1", 10);
    const n = Number.isFinite(nRaw) ? Math.max(1, nRaw) : 1;

    let nText = String(n);
    if (numberStyle.value === "circled") {
      if (1 <= n && n <= 20) nText = String.fromCharCode(0x2460 + (n - 1));
    }

    const tpl = ((textTemplate && textTemplate.value) ? textTemplate.value : "").trim();
    if (!tpl) return nText;

    const pageRaw = parseInt(startPage.value || "1", 10);
    const pageNo = Number.isFinite(pageRaw) ? Math.max(1, pageRaw) : 1;

    return tpl
      .replace(/\r\n/g, "\n")
      .replace(/\r/g, "\n")
      .replace(/\n/g, " ")
      .trim()
      .split("{n}").join(nText)
      .split("{page}").join(String(pageNo))
      .split("{total}").join("?");
  }

  function updateFontNote() {
    const key = fontKey.value;
    const found = fontChoices.find((f) => f.key === key);
    fontNote.textContent = found ? found.note : "";
  }

  function resizeCanvas() {
    const preset = getPreset();

    // キャンバスの表示幅（CSS）を、右カラム内でなるべく大きく
    const maxW = Math.min(760, canvas.parentElement.clientWidth);
    cssW = Math.max(420, maxW);
    cssH = Math.round(cssW * (preset.hmm / preset.wmm));

    // CSSサイズ
    canvas.style.width = `${cssW}px`;
    canvas.style.height = `${cssH}px`;

    // 内部解像度（にじみ防止）
    dpr = window.devicePixelRatio || 1;
    canvas.width = Math.floor(cssW * dpr);
    canvas.height = Math.floor(cssH * dpr);

    ctx.setTransform(dpr, 0, 0, dpr, 0, 0); // 以後は CSSピクセルで描く
    draw();
  }

  function clamp(v, lo, hi) {
    return Math.max(lo, Math.min(hi, v));
  }

  function drawGrid(preset) {
    // 背景
    ctx.clearRect(0, 0, cssW, cssH);
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, cssW, cssH);

    const pxPerMm = cssW / preset.wmm;
    const stepMm = 10;
    const stepPx = stepMm * pxPerMm;

    // 10mmごと
    ctx.lineWidth = 1;
    for (let x = 0; x <= cssW + 0.1; x += stepPx) {
      const k = Math.round(x / stepPx);
      ctx.strokeStyle = (k % 5 === 0) ? "#e1e6ee" : "#edf1f6"; // 50mmごとを少し濃く
      ctx.beginPath();
      ctx.moveTo(x + 0.5, 0);
      ctx.lineTo(x + 0.5, cssH);
      ctx.stroke();
    }
    for (let y = 0; y <= cssH + 0.1; y += stepPx) {
      const k = Math.round(y / stepPx);
      ctx.strokeStyle = (k % 5 === 0) ? "#e1e6ee" : "#edf1f6";
      ctx.beginPath();
      ctx.moveTo(0, y + 0.5);
      ctx.lineTo(cssW, y + 0.5);
      ctx.stroke();
    }

    // 中心線
    ctx.strokeStyle = "#d2d9e3";
    ctx.beginPath();
    ctx.moveTo(cssW / 2 + 0.5, 0);
    ctx.lineTo(cssW / 2 + 0.5, cssH);
    ctx.stroke();

    ctx.beginPath();
    ctx.moveTo(0, cssH / 2 + 0.5);
    ctx.lineTo(cssW, cssH / 2 + 0.5);
    ctx.stroke();
  }

  function drawTextBox() {
    const preset = getPreset();
    const text = getPreviewText();
    const size = clamp(parseFloat(fontSize.value || "18"), 6, 96);
    const color = colorHex.value || "#0000ff";

    const x = xFrac * cssW;
    const y = (1.0 - yFrac) * cssH; // 下からの割合 -> 上からの座標

    ctx.font = `700 ${size}px sans-serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "alphabetic";

    const m = ctx.measureText(text);
    const width = m.width;
    const ascent = (m.actualBoundingBoxAscent !== undefined) ? m.actualBoundingBoxAscent : size * 0.8;
    const descent = (m.actualBoundingBoxDescent !== undefined) ? m.actualBoundingBoxDescent : size * 0.2;

    const left = x - width / 2;
    const top = y - ascent;
    const right = x + width / 2;
    const bottom = y + descent;

    // 枠（薄い青）
    ctx.strokeStyle = "rgba(0, 90, 255, 0.35)";
    ctx.lineWidth = 2;
    ctx.strokeRect(left, top, right - left, bottom - top);

    // 影っぽい下地（読みやすさ）
    ctx.fillStyle = "rgba(255, 255, 255, 0.85)";
    ctx.fillRect(left - 2, top - 2, (right - left) + 4, (bottom - top) + 4);

    // 文字
    ctx.fillStyle = color;
    ctx.fillText(text, x, y);

    // つまみ（小さい丸）
    ctx.beginPath();
    ctx.arc(x, y, 4, 0, Math.PI * 2);
    ctx.fillStyle = "rgba(0, 90, 255, 0.45)";
    ctx.fill();

    // 位置表示
    const xmm = xFrac * preset.wmm;
    const ymm = yFrac * preset.hmm;
    posReadout.textContent =
      `左から ${xmm.toFixed(1)}mm / 下から ${ymm.toFixed(1)}mm（割合: x=${xFrac.toFixed(4)}, y=${yFrac.toFixed(4)}）`;

    return { left, top, right, bottom, x, y, ascent, descent, width };
  }

  function draw() {
    const preset = getPreset();
    drawGrid(preset);
    window.__lastBox__ = drawTextBox();
  }

  function setBottomCenter() {
    xFrac = 0.5;
    yFrac = 0.05;
    draw();
  }

  function setTopRight() {
    // 右上は少し内側
    xFrac = 0.9;
    yFrac = 0.9;
    draw();
  }

  function canvasPointFromEvent(ev) {
    const r = canvas.getBoundingClientRect();
    const x = ev.clientX - r.left;
    const y = ev.clientY - r.top;
    return { x, y };
  }

  function updateFracFromXY(x, y) {
    xFrac = clamp(x / cssW, 0, 1);
    yFrac = clamp((cssH - y) / cssH, 0, 1);
  }

  function clampBoxCenter(x, y, box) {
    // 枠がキャンバスから出ないように、中心位置を制限
    const halfW = box.width / 2;
    const minX = halfW + 4;
    const maxX = cssW - halfW - 4;

    const minY = box.ascent + 4;
    const maxY = cssH - box.descent - 4;

    return {
      x: clamp(x, minX, maxX),
      y: clamp(y, minY, maxY),
    };
  }

  canvas.addEventListener("mousedown", (ev) => {
    const p = canvasPointFromEvent(ev);
    const box = window.__lastBox__;
    if (!box) return;

    // 枠の中だけドラッグ開始
    if (p.x >= box.left && p.x <= box.right && p.y >= box.top && p.y <= box.bottom) {
      dragging = true;
      dragDx = box.x - p.x;
      dragDy = box.y - p.y;
      ev.preventDefault();
    }
  });

  window.addEventListener("mousemove", (ev) => {
    if (!dragging) return;
    const p = canvasPointFromEvent(ev);
    const box = window.__lastBox__;
    if (!box) return;

    let x = p.x + dragDx;
    let y = p.y + dragDy;

    const clamped = clampBoxCenter(x, y, box);
    x = clamped.x;
    y = clamped.y;

    updateFracFromXY(x, y);
    draw();
  });

  window.addEventListener("mouseup", () => {
    dragging = false;
  });

  canvas.addEventListener("mouseleave", () => {
    dragging = false;
  });

  canvas.addEventListener("dblclick", () => {
    setBottomCenter();
  });

  resetBottomCenter.addEventListener("click", setBottomCenter);
  resetTopRight.addEventListener("click", setTopRight);

  // 入力変更でプレビュー更新
  [paperPreset, startPage, endPage, startNumber, numberStyle, fontSize, colorHex, fontKey, textTemplate].forEach((el) => {
    el.addEventListener("change", () => {
      if (el === paperPreset) resizeCanvas();
      maybeAutoSelectJapaneseFont();
      updateFontNote();
      updateNumberingControlsEnabled();

      // ①を選んだときは、フォントをそれっぽいものに寄せる
      if (el === numberStyle && !numberStyle.disabled && numberStyle.value === "circled") {
        if (fontKey.value === "dejavu_sans_bold" || fontKey.value === "helvetica_bold") {
          fontKey.value = "noto_symbols_bold";
          updateFontNote();
        }
      }

      draw();
    });
    el.addEventListener("input", () => draw());
  });

  // 生成
  async function generate() {
    downloadLink.style.display = "none";
    downloadLink.href = "#";
    downloadLink.download = "numbered.pdf";
    statusEl.textContent = "";

    const f = pdfFile.files && pdfFile.files[0];
    if (!f) {
      statusEl.textContent = "PDFを選んでください。";
      return;
    }

    maybeAutoSelectJapaneseFont();
    updateNumberingControlsEnabled();

    const startPageRaw = parseInt(startPage.value || "1", 10);
    const startPageNum = Number.isFinite(startPageRaw) ? Math.max(1, startPageRaw) : 1;
    const endPageRaw = (endPage.value || "").trim();
    const endPageParsed = endPageRaw === "" ? null : parseInt(endPageRaw, 10);
    const endPageNum =
      endPageParsed === null ? null : (Number.isFinite(endPageParsed) ? Math.max(1, endPageParsed) : null);
    if (endPageNum !== null && endPageNum < startPageNum) {
      statusEl.textContent = "終了ページは開始ページ以上にしてください。";
      return;
    }

    const fd = new FormData();
    fd.append("file", f);
    fd.append("start_page", String(startPageNum));
    if (endPageNum !== null) fd.append("end_page", String(endPageNum));
    fd.append("start_number", String(parseInt(startNumber.value || "1", 10)));
    fd.append("number_style", numberStyle.value);
    fd.append("text_template", (textTemplate && textTemplate.value) ? textTemplate.value : "");
    fd.append("font_key", fontKey.value);
    fd.append("font_size", String(parseFloat(fontSize.value || "18")));
    fd.append("color_hex", colorHex.value || "#0000ff");
    fd.append("x_frac", String(xFrac));
    fd.append("y_frac", String(yFrac));

    generateBtn.disabled = true;
    statusEl.textContent = "作成しています…";

    try {
      const res = await fetch("/api/process", { method: "POST", body: fd });

      const ct = res.headers.get("content-type") || "";
      if (!res.ok) {
        if (ct.includes("application/json")) {
          const j = await res.json();
          statusEl.textContent = j.error ? `失敗しました：${j.error}` : "失敗しました。";
        } else {
          statusEl.textContent = "失敗しました。";
        }
        generateBtn.disabled = false;
        return;
      }

      const blob = await res.blob();
      const url = URL.createObjectURL(blob);

      downloadLink.href = url;
      let originalName = (f.name || "numbered.pdf").split(/[\\/]/).pop() || "numbered.pdf";
      if (!originalName.toLowerCase().endsWith(".pdf")) originalName = `${originalName}.pdf`;
      downloadLink.download = originalName;
      downloadLink.style.display = "inline-block";
      statusEl.textContent = "できました。ダウンロードして確認してください。";

    } catch (e) {
      statusEl.textContent = "通信で失敗しました。もう一度試してください。";
    } finally {
      generateBtn.disabled = false;
    }
  }

  generateBtn.addEventListener("click", generate);

  // 初期表示
  updateFontNote();
  updateNumberingControlsEnabled();
  resizeCanvas();
  setBottomCenter();

  // 画面サイズが変わったとき
  window.addEventListener("resize", () => {
    resizeCanvas();
  });
})();
