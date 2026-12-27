// SVG alinti katmani (highlight / underline / area), sayfa notlari, popover'lar ve gomulu PDF alintisi tarama.
import { toViewPoint, transformPolygon, viewDimensions } from "./coords.js";

const SVG_NS = "http://www.w3.org/2000/svg";

function svgEl(tag, attrs = {}) {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, String(v));
  return el;
}

function hexAlpha(hex, alpha) {
  const m = /^#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(hex || "#f59e0b");
  if (!m) return `rgba(245, 158, 11, ${alpha})`;
  return `rgba(${parseInt(m[1], 16)}, ${parseInt(m[2], 16)}, ${parseInt(m[3], 16)}, ${alpha})`;
}

export function clampPopover(el, x, y) {
  const rect = el.getBoundingClientRect();
  const maxX = Math.max(8, window.innerWidth - (rect.width || 290) - 12);
  const maxY = Math.max(8, window.innerHeight - (rect.height || 200) - 12);
  el.style.left = `${Math.max(8, Math.min(x, maxX))}px`;
  el.style.top = `${Math.max(8, Math.min(y, maxY))}px`;
}

export function renderPageOverlay(slot, ctx) {
  const { pageIndex, baseW, baseH, rotation = 0, annotations, notes, searchHits, activeHit, focusedId, onEditAnn, onEditNote } = ctx;
  const { w: viewW, h: viewH } = viewDimensions(baseW, baseH, rotation);
  let svg = slot.querySelector(".pkm-overlay");
  if (!svg) {
    svg = svgEl("svg", { class: "pkm-overlay" });
    slot.appendChild(svg);
  }
  svg.setAttribute("viewBox", `0 0 ${viewW} ${viewH}`);
  svg.innerHTML = "";

  // Arama eslesmeleri
  for (const hit of searchHits) {
    if (hit.page !== pageIndex) continue;
    const isActive = hit === activeHit;
    for (const r of hit.rects) {
      svg.appendChild(svgEl("rect", {
        class: isActive ? "pkm-search-rect active" : "pkm-search-rect",
        x: r[0], y: r[1], width: Math.max(1, r[2]), height: Math.max(1, r[3]), rx: 1.5,
      }));
    }
  }

  // Kalici alintilar (satir bazli poligon: komsu vurgusuz metni bloklamaz!)
  for (const ann of annotations) {
    if (ann.status === "orphaned") continue;
    for (const seg of ann.segments || []) {
      if (seg.page !== pageIndex || !seg.polygons?.length) continue;
      for (const poly of seg.polygons) {
        const viewPoly = transformPolygon(poly, baseW, baseH, rotation, false);
        const pts = viewPoly.map((p) => `${p[0]},${p[1]}`).join(" ");
        const xs = viewPoly.map((p) => p[0]);
        const ys = viewPoly.map((p) => p[1]);
        const minX = Math.min(...xs), maxX = Math.max(...xs);
        const minY = Math.min(...ys), maxY = Math.max(...ys);

        if (ann.kind === "underline") {
          const bxs = poly.map((p) => p[0]);
          const bys = poly.map((p) => p[1]);
          const p1 = toViewPoint(Math.min(...bxs), Math.max(...bys) - 1, baseW, baseH, rotation);
          const p2 = toViewPoint(Math.max(...bxs), Math.max(...bys) - 1, baseW, baseH, rotation);
          svg.appendChild(svgEl("line", {
            x1: p1[0], y1: p1[1], x2: p2[0], y2: p2[1],
            stroke: ann.color, "stroke-width": 2.2,
          }));
          const hit = svgEl("polygon", { class: "pkm-hit", points: pts, fill: "transparent" });
          hit.addEventListener("click", (e) => { e.stopPropagation(); onEditAnn(ann, e.clientX, e.clientY); });
          svg.appendChild(hit);
        } else if (ann.kind === "area") {
          const rect = svgEl("rect", {
            class: "pkm-hit", x: minX, y: minY, width: Math.max(4, maxX - minX), height: Math.max(4, maxY - minY),
            fill: hexAlpha(ann.color, 0.14), stroke: ann.color, "stroke-width": 1.8, rx: 3,
          });
          rect.addEventListener("click", (e) => { e.stopPropagation(); onEditAnn(ann, e.clientX, e.clientY); });
          svg.appendChild(rect);
        } else {
          const pg = svgEl("polygon", { class: "pkm-hit", points: pts, fill: hexAlpha(ann.color, 0.34) });
          pg.addEventListener("click", (e) => { e.stopPropagation(); onEditAnn(ann, e.clientX, e.clientY); });
          svg.appendChild(pg);
        }

        if (focusedId && ann.id === focusedId) {
          svg.appendChild(svgEl("rect", {
            class: "pkm-focus-ring",
            x: minX - 2, y: minY - 2, width: maxX - minX + 4, height: maxY - minY + 4, rx: 3,
          }));
        }
      }
    }
  }

  // Sayfa notlari
  slot.querySelectorAll(".pkm-note-pin").forEach((n) => n.remove());
  for (const note of notes) {
    if (note.page !== pageIndex) continue;
    const [vx, vy] = toViewPoint(note.x, note.y, baseW, baseH, rotation);
    const pin = document.createElement("div");
    pin.className = "pkm-note-pin";
    pin.textContent = "✎";
    pin.title = note.text;
    pin.style.left = `${(vx / viewW) * 100}%`;
    pin.style.top = `${(vy / viewH) * 100}%`;
    pin.addEventListener("click", (e) => { e.stopPropagation(); onEditNote(note, e.clientX, e.clientY); });
    slot.appendChild(pin);
  }
}

export function openAnnotationPopover(layer, ann, x, y, labels, callbacks) {
  layer.innerHTML = "";
  const title = document.createElement("div");
  title.className = "popover-title";
  title.textContent = `${ann.label} · Sayfa ${(ann.page ?? 0) + 1}`;
  layer.appendChild(title);

  const swatchRow = document.createElement("div");
  swatchRow.className = "popover-row";
  let selectedLabel = ann.labelKey;
  for (const lbl of labels) {
    const dot = document.createElement("div");
    dot.className = "swatch";
    dot.style.background = lbl.color;
    dot.title = lbl.name;
    if (lbl.key === selectedLabel) dot.style.outline = "2px solid #ffffff";
    dot.addEventListener("click", () => {
      selectedLabel = lbl.key;
      swatchRow.querySelectorAll(".swatch").forEach((s) => (s.style.outline = ""));
      dot.style.outline = "2px solid #ffffff";
    });
    swatchRow.appendChild(dot);
  }
  layer.appendChild(swatchRow);

  const comment = document.createElement("textarea");
  comment.className = "pkm-textarea";
  comment.placeholder = "Yorum ekle... (Ctrl+Enter kaydet)";
  comment.value = ann.comment || "";
  layer.appendChild(comment);

  const tagsInput = document.createElement("input");
  tagsInput.className = "pkm-input";
  tagsInput.placeholder = "Etiketler (virgülle ayır)...";
  tagsInput.value = (ann.tags || []).join(", ");
  layer.appendChild(tagsInput);

  const actions = document.createElement("div");
  actions.className = "popover-actions";
  const delBtn = document.createElement("button");
  delBtn.className = "pkm-btn pkm-btn-danger";
  delBtn.textContent = "Sil";
  delBtn.addEventListener("click", () => { callbacks.onDelete(ann.id); callbacks.close(); });
  const saveBtn = document.createElement("button");
  saveBtn.className = "pkm-btn pkm-btn-primary";
  saveBtn.textContent = "Kaydet";
  const save = () => {
    const tags = tagsInput.value.split(",").map((t) => t.trim()).filter(Boolean);
    callbacks.onSave(ann.id, selectedLabel, comment.value, tags);
    callbacks.close();
  };
  saveBtn.addEventListener("click", save);
  comment.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) save();
    if (e.key === "Escape") callbacks.close();
  });
  tagsInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") save();
    if (e.key === "Escape") callbacks.close();
  });
  actions.append(delBtn, saveBtn);
  layer.appendChild(actions);

  layer.classList.remove("hidden");
  clampPopover(layer, x + 8, y + 8);
  setTimeout(() => comment.focus(), 10);
}

export function openNotePopover(layer, note, x, y, callbacks) {
  layer.innerHTML = "";
  const title = document.createElement("div");
  title.className = "popover-title";
  title.textContent = note.id ? `Sayfa Notu · Sayfa ${note.page + 1}` : `Yeni Not · Sayfa ${note.page + 1}`;
  layer.appendChild(title);

  const textarea = document.createElement("textarea");
  textarea.className = "pkm-textarea";
  textarea.placeholder = "Notunu yaz... (Ctrl+Enter kaydet)";
  textarea.value = note.text || "";
  layer.appendChild(textarea);

  const actions = document.createElement("div");
  actions.className = "popover-actions";
  if (note.id) {
    const delBtn = document.createElement("button");
    delBtn.className = "pkm-btn pkm-btn-danger";
    delBtn.textContent = "Sil";
    delBtn.addEventListener("click", () => { callbacks.onDelete(note.id); callbacks.close(); });
    actions.appendChild(delBtn);
  }
  const cancelBtn = document.createElement("button");
  cancelBtn.className = "pkm-btn pkm-btn-ghost";
  cancelBtn.textContent = "İptal";
  cancelBtn.addEventListener("click", callbacks.close);
  const saveBtn = document.createElement("button");
  saveBtn.className = "pkm-btn pkm-btn-primary";
  saveBtn.textContent = "Kaydet";
  const save = () => {
    const txt = textarea.value.trim();
    if (txt) callbacks.onSave(note, txt);
    callbacks.close();
  };
  saveBtn.addEventListener("click", save);
  textarea.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) save();
    if (e.key === "Escape") callbacks.close();
  });
  actions.append(cancelBtn, saveBtn);
  layer.appendChild(actions);

  layer.classList.remove("hidden");
  clampPopover(layer, x + 8, y + 8);
  setTimeout(() => textarea.focus(), 10);
}

export async function scanEmbeddedAnnotations(pdfDoc, existingCount) {
  const found = [];
  const limit = Math.min(pdfDoc.numPages, 200);
  for (let i = 1; i <= limit; i++) {
    const page = await pdfDoc.getPage(i);
    const annots = await page.getAnnotations({ intent: "display" });
    const vp = page.getViewport({ scale: 1 });
    for (const a of annots) {
      if (!["Highlight", "Underline"].includes(a.subtype) || !a.rect) continue;
      const [x0, y0, x1, y1] = vp.convertToViewportRectangle(a.rect);
      const minX = Math.min(x0, x1), maxX = Math.max(x0, x1);
      const minY = Math.min(y0, y1), maxY = Math.max(y0, y1);
      const comment = (a.contentsObj?.str || a.contents || "").trim();
      if (!comment && maxX - minX < 2) continue;
      found.push({
        kind: a.subtype === "Underline" ? "underline" : "highlight",
        labelKey: "important",
        quote: comment || `[PDF ${a.subtype} s.${i}]`,
        comment,
        segments: [{
          page: i - 1, start: 0, end: 0, text: comment,
          polygons: [[[minX, minY], [maxX, minY], [maxX, maxY], [minX, maxY]]],
        }],
      });
    }
  }
  return existingCount > 0 && found.length === 0 ? [] : found;
}
