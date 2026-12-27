// Dogal DOM metin secimini (cok sutunlu ve sayfa asan dahil) page-point segment listesine cevirir.
import { clampPopover } from "./annotations.js";
import { transformPolygon } from "./coords.js";

function mergeLineRects(rects) {
  if (!rects.length) return [];
  const sorted = [...rects].sort((a, b) => (Math.abs(a.y - b.y) > 4 ? a.y - b.y : a.x - b.x));
  const merged = [{ ...sorted[0] }];
  for (let i = 1; i < sorted.length; i++) {
    const cur = sorted[i];
    const prev = merged[merged.length - 1];
    if (Math.abs(cur.y - prev.y) <= 4 && cur.x <= prev.x + prev.w + 3) {
      const right = Math.max(prev.x + prev.w, cur.x + cur.w);
      const bottom = Math.max(prev.y + prev.h, cur.y + cur.h);
      prev.x = Math.min(prev.x, cur.x);
      prev.y = Math.min(prev.y, cur.y);
      prev.w = right - prev.x;
      prev.h = bottom - prev.y;
    } else {
      merged.push({ ...cur });
    }
  }
  return merged;
}

export function extractSelectionPayload(pageSlots, pageScale, baseSizes = [], rotation = 0) {
  const sel = window.getSelection();
  if (!sel || sel.isCollapsed || !sel.rangeCount) return null;
  const fullText = sel.toString().trim();
  if (!fullText) return null;
  const range = sel.getRangeAt(0);
  const segments = [];
  const rectList = Array.from(range.getClientRects()).filter((r) => r.width > 0.5 && r.height > 0.5);

  for (let pageIdx = 0; pageIdx < pageSlots.length; pageIdx++) {
    const slot = pageSlots[pageIdx];
    const slotRect = slot.getBoundingClientRect();
    const scale = Number(slot.dataset.scale || pageScale || 1);
    const localRects = rectList
      .filter((r) => r.right > slotRect.left && r.left < slotRect.right && r.bottom > slotRect.top && r.top < slotRect.bottom)
      .map((r) => ({
        x: Math.max(0, (r.left - slotRect.left) / scale),
        y: Math.max(0, (r.top - slotRect.top) / scale),
        w: r.width / scale,
        h: r.height / scale,
      }));
    if (!localRects.length) continue;
    const merged = mergeLineRects(localRects);
    const base = baseSizes[pageIdx];
    const polygons = merged.map((r) => {
      const corners = [
        [r.x, r.y],
        [r.x + r.w, r.y],
        [r.x + r.w, r.y + r.h],
        [r.x, r.y + r.h],
      ];
      return base ? transformPolygon(corners, base.w, base.h, rotation, true) : corners;
    });
    segments.push({ page: pageIdx, start: 0, end: fullText.length, text: fullText, polygons });
  }
  if (!segments.length) return null;
  const anchorRect = rectList[0];
  return { quote: fullText, segments, anchor: { x: anchorRect.left, y: anchorRect.top, bottom: anchorRect.bottom } };
}

export function showSelectionToolbar(toolbar, payload, labels, state, callbacks) {
  toolbar.innerHTML = "";
  if (state.relinkId > 0) {
    const btn = document.createElement("button");
    btn.className = "pkm-btn pkm-btn-primary";
    btn.textContent = "Buraya bağla";
    btn.addEventListener("click", () => { callbacks.onRelink(state.relinkId, payload); callbacks.hide(); });
    toolbar.appendChild(btn);
  } else {
    for (const lbl of labels) {
      const dot = document.createElement("div");
      dot.className = "swatch";
      dot.style.background = lbl.color;
      dot.title = lbl.name;
      dot.addEventListener("click", () => { callbacks.onAdd(payload, lbl.key, "highlight", false); callbacks.hide(); });
      toolbar.appendChild(dot);
    }
    const sep1 = document.createElement("div");
    sep1.className = "tb-sep";
    toolbar.appendChild(sep1);

    const ulBtn = document.createElement("button");
    ulBtn.className = "pkm-btn";
    ulBtn.textContent = "U̲";
    ulBtn.title = "Altı çizili";
    ulBtn.addEventListener("click", () => { callbacks.onAdd(payload, "important", "underline", false); callbacks.hide(); });
    toolbar.appendChild(ulBtn);

    const noteBtn = document.createElement("button");
    noteBtn.className = "pkm-btn";
    noteBtn.textContent = "Yorum";
    noteBtn.title = "Vurgula ve yorum ekle";
    noteBtn.addEventListener("click", () => { callbacks.onAdd(payload, "important", "highlight", true); callbacks.hide(); });
    toolbar.appendChild(noteBtn);

    const copyBtn = document.createElement("button");
    copyBtn.className = "pkm-btn";
    copyBtn.textContent = "Kopyala";
    copyBtn.addEventListener("click", () => { callbacks.onCopy(payload.quote); callbacks.hide(); });
    toolbar.appendChild(copyBtn);

    const termBtn = document.createElement("button");
    termBtn.className = "pkm-btn";
    termBtn.textContent = "Kelime";
    termBtn.addEventListener("click", () => { callbacks.onTerm(payload); callbacks.hide(); });
    toolbar.appendChild(termBtn);
  }

  toolbar.classList.remove("hidden");
  const topY = payload.anchor.y > 58 ? payload.anchor.y - 48 : payload.anchor.bottom + 8;
  clampPopover(toolbar, payload.anchor.x, topY);
}

export function openTermPopover(layer, payload, callbacks) {
  layer.innerHTML = "";
  const title = document.createElement("div");
  title.className = "popover-title";
  title.textContent = `Kelime: ${payload.quote}`;
  layer.appendChild(title);

  const input = document.createElement("input");
  input.className = "pkm-input";
  input.placeholder = "Türkçe anlamını girin...";
  layer.appendChild(input);

  const actions = document.createElement("div");
  actions.className = "popover-actions";
  const cancelBtn = document.createElement("button");
  cancelBtn.className = "pkm-btn pkm-btn-ghost";
  cancelBtn.textContent = "Vazgeç";
  cancelBtn.addEventListener("click", callbacks.close);
  const saveBtn = document.createElement("button");
  saveBtn.className = "pkm-btn pkm-btn-primary";
  saveBtn.textContent = "Kaydet";
  const save = () => {
    const tr = input.value.trim();
    if (tr) callbacks.onSave(payload, tr);
    callbacks.close();
  };
  saveBtn.addEventListener("click", save);
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter") save();
    if (e.key === "Escape") callbacks.close();
  });
  actions.append(cancelBtn, saveBtn);
  layer.appendChild(actions);

  layer.classList.remove("hidden");
  clampPopover(layer, payload.anchor.x, payload.anchor.bottom + 10);
  setTimeout(() => input.focus(), 10);
}
