import * as pdfjsLib from "pkm-pdf://viewer/vendor/pdf.mjs";
import { openAnnotationPopover, openNotePopover, renderPageOverlay, scanEmbeddedAnnotations } from "./annotations.js";
import { toBasePoint, toViewPoint, transformPolygon, viewDimensions } from "./coords.js";
import { foldTr, createSearchController } from "./search.js";
import { extractSelectionPayload, openTermPopover, showSelectionToolbar } from "./selection.js";

pdfjsLib.GlobalWorkerOptions.workerSrc = "pkm-pdf://viewer/vendor/pdf.worker.mjs";

const scroller = document.getElementById("viewerScroll");
const pagesRoot = document.getElementById("pagesRoot");
const toolbar = document.getElementById("selectionToolbar");
const popoverLayer = document.getElementById("popoverLayer");
const statusEl = document.getElementById("statusMessage");
const embeddedBanner = document.getElementById("embeddedBanner");

let channel = null;
let pdfDoc = null;
let pageSlots = [];
let baseSizes = [];
let pageRotations = [];
let pageRendered = new Set();
let renderGen = 0;
const renderTasks = new Map();
let zoomRenderTimer = null;
let pageTexts = [];
let currentScale = 1.0;
let fitMode = "width";
let rotation = 0;
let spreadMode = "single";
let readingTheme = "original";
let toolMode = "select";
let docMeta = null;
let annotations = [];
let notes = [];
let labels = [];
let focusedId = 0;
let relinkId = 0;
let embeddedItems = [];
let pendingJump = null;
let trackView = false;
let stateTimer = null;
let observer = null;

function invoke(action, data = {}) {
  return new Promise((resolve) => {
    if (!channel) return resolve(null);
    channel.invoke(action, JSON.stringify(data), (res) => {
      try { resolve(JSON.parse(res).result); } catch { resolve(null); }
    });
  });
}

function applyThemeTokens(tokens) {
  const root = document.documentElement.style;
  for (const [k, v] of Object.entries(tokens || {})) {
    if (v) root.setProperty(`--${k}`, String(v));
  }
}

function hideToolbar() {
  toolbar.classList.add("hidden");
}

function closePopover() {
  popoverLayer.classList.add("hidden");
  popoverLayer.innerHTML = "";
}

function setTool(mode) {
  toolMode = mode;
  document.body.classList.toggle("tool-note", mode === "note");
  document.body.classList.toggle("tool-area", mode === "area");
}

function refreshOverlays(onlyPages = null) {
  const hits = search.getHits();
  const active = hits[search.getActiveIndex()] || null;
  const indices = onlyPages ? Array.from(onlyPages) : pageSlots.map((_, idx) => idx);
  for (const i of indices) {
    const slot = pageSlots[i];
    if (!slot || !baseSizes[i]) continue;
    renderPageOverlay(slot, {
      pageIndex: i, baseW: baseSizes[i].w, baseH: baseSizes[i].h, rotation,
      annotations, notes, searchHits: hits, activeHit: active, focusedId,
      onEditAnn: (ann, x, y) => openAnnotationPopover(popoverLayer, ann, x, y, labels, {
        close: closePopover,
        onSave: (id, labelKey, comment, tags) => invoke("updateHighlight", { id, labelKey, comment, tags }),
        onDelete: (id) => invoke("deleteHighlight", { id }),
      }),
      onEditNote: (note, x, y) => openNotePopover(popoverLayer, note, x, y, {
        close: closePopover,
        onSave: (n, text) => invoke("updateNote", { id: n.id, text }),
        onDelete: (id) => invoke("deleteNote", { id }),
      }),
    });
  }
}

function addAnnotationPages(target, ann) {
  if (!ann) return;
  if (typeof ann.page === "number" && ann.page >= 0) target.add(ann.page);
  for (const seg of (ann.segments || [])) {
    if (typeof seg.page === "number" && seg.page >= 0) target.add(seg.page);
  }
}

function applyAnnotationDelta(data) {
  const dirtyPages = new Set();
  const remAnns = new Set(data.removeAnnotationIds || []);
  if (remAnns.size) {
    annotations = annotations.filter((a) => {
      if (!remAnns.has(a.id)) return true;
      addAnnotationPages(dirtyPages, a);
      return false;
    });
  }
  for (const ann of (data.upsertAnnotations || [])) {
    const idx = annotations.findIndex((a) => a.id === ann.id);
    if (idx >= 0) {
      addAnnotationPages(dirtyPages, annotations[idx]);
      annotations[idx] = ann;
    } else {
      annotations.push(ann);
    }
    addAnnotationPages(dirtyPages, ann);
  }
  const remNotes = new Set(data.removeNoteIds || []);
  if (remNotes.size) {
    notes = notes.filter((n) => {
      if (!remNotes.has(n.id)) return true;
      if (typeof n.page === "number" && n.page >= 0) dirtyPages.add(n.page);
      return false;
    });
  }
  for (const note of (data.upsertNotes || [])) {
    const idx = notes.findIndex((n) => n.id === note.id);
    if (idx >= 0) {
      if (typeof notes[idx].page === "number" && notes[idx].page >= 0) dirtyPages.add(notes[idx].page);
      notes[idx] = note;
    } else {
      notes.push(note);
    }
    if (typeof note.page === "number" && note.page >= 0) dirtyPages.add(note.page);
  }
  if (dirtyPages.size) refreshOverlays(dirtyPages);
}

async function ensureAllPageTexts() {
  if (!pdfDoc) return;
  for (let i = 0; i < pdfDoc.numPages; i++) {
    if (pageTexts[i]) continue;
    const page = await pdfDoc.getPage(i + 1);
    const vp = page.getViewport({ scale: 1, rotation: (pageRotations[i] + rotation) % 360 });
    const tc = await page.getTextContent();
    let folded = "";
    const items = [];
    for (const item of tc.items) {
      if (!item.str) continue;
      const tx = pdfjsLib.Util.transform(vp.transform, item.transform);
      const h = Math.max(6, Math.hypot(tx[2], tx[3]) || item.height || 10);
      const w = Math.max(2, (item.width || 0) * vp.scale);
      const f = foldTr(item.str);
      items.push({ start: folded.length, end: folded.length + f.length, rect: [tx[4], tx[5] - h, w, h] });
      folded += f + " ";
    }
    pageTexts[i] = { folded, items };
  }
}

function scrollToPageRect(pageIdx, rect) {
  const slot = pageSlots[pageIdx];
  if (!slot) return;
  const top = slot.offsetTop + (rect ? rect[1] * currentScale - 60 : 0);
  scroller.scrollTo({ top: Math.max(0, top), left: 0 });
}

const search = createSearchController({
  get pageTexts() { return pageTexts; },
  get pageCount() { return pdfDoc ? pdfDoc.numPages : 0; },
  ensureAllPageTexts,
  scrollToPageRect,
  onSearchUpdated: (hits, activeIndex) => {
    refreshOverlays();
    if (channel && channel.onSearchMetrics) {
      channel.onSearchMetrics(activeIndex, hits.length);
    }
  },
});

function computeScale() {
  if (!baseSizes.length) return 1.0;
  const viewSizes = baseSizes.map((s) => viewDimensions(s.w, s.h, rotation));
  const maxW = Math.max(...viewSizes.map((s) => s.w));
  const maxH = Math.max(...viewSizes.map((s) => s.h));
  const isSpread = spreadMode !== "single";
  const availW = Math.max(240, scroller.clientWidth - (isSpread ? 56 : 48));
  const availH = Math.max(240, scroller.clientHeight - 40);
  const divisor = isSpread ? 2 : 1;
  if (fitMode === "width") return Math.max(0.25, Math.min(4.0, (availW / divisor) / maxW));
  if (fitMode === "page") return Math.max(0.25, Math.min(4.0, Math.min((availW / divisor) / maxW, availH / maxH)));
  return currentScale;
}

function cancelAllRenders() {
  clearTimeout(zoomRenderTimer);
  zoomRenderTimer = null;
  renderGen++;
  for (const task of renderTasks.values()) {
    try { task.cancel(); } catch {}
  }
  renderTasks.clear();
  pageRendered.clear();
}

async function renderSlot(pageIdx) {
  if (!pdfDoc || pageRendered.has(pageIdx)) return;
  const slot = pageSlots[pageIdx];
  if (!slot) return;
  const myGen = renderGen;
  const prevTask = renderTasks.get(pageIdx);
  if (prevTask) {
    try { prevTask.cancel(); } catch {}
    renderTasks.delete(pageIdx);
  }
  pageRendered.add(pageIdx);
  const page = await pdfDoc.getPage(pageIdx + 1);
  if (myGen !== renderGen) {
    pageRendered.delete(pageIdx);
    return;
  }
  const vp = page.getViewport({ scale: currentScale, rotation: (pageRotations[pageIdx] + rotation) % 360 });
  const dpr = window.devicePixelRatio || 1;
  // Ayrik canvas: eski goruntu CSS ile olcekli kalir, eszamanli iki render ayni baglama hic dokunmaz.
  const canvas = document.createElement("canvas");
  canvas.width = Math.floor(vp.width * dpr);
  canvas.height = Math.floor(vp.height * dpr);
  const task = page.render({ canvasContext: canvas.getContext("2d"), viewport: vp, transform: [dpr, 0, 0, dpr, 0, 0] });
  renderTasks.set(pageIdx, task);
  try {
    await task.promise;
  } catch (err) {
    if (err?.name === "RenderingCancelledException") {
      if (myGen === renderGen) pageRendered.delete(pageIdx);
      return;
    }
    throw err;
  } finally {
    if (renderTasks.get(pageIdx) === task) renderTasks.delete(pageIdx);
  }
  if (myGen !== renderGen) return;
  const oldCanvas = slot.querySelector("canvas");
  if (oldCanvas) oldCanvas.replaceWith(canvas);
  else slot.prepend(canvas);

  const tlDiv = document.createElement("div");
  tlDiv.className = "textLayer";
  pdfjsLib.setLayerDimensions(tlDiv, vp);
  const tl = new pdfjsLib.TextLayer({ textContentSource: page.streamTextContent(), container: tlDiv, viewport: vp });
  await tl.render();
  if (myGen !== renderGen) return;
  const oldTl = slot.querySelector(".textLayer");
  if (oldTl) oldTl.replaceWith(tlDiv);
  else slot.appendChild(tlDiv);
  refreshOverlays(new Set([pageIdx]));
}

function resizeSlots() {
  if (!pdfDoc) return;
  for (let i = 0; i < pageSlots.length; i++) {
    const slot = pageSlots[i];
    const sz = viewDimensions(baseSizes[i].w, baseSizes[i].h, rotation);
    slot.style.width = `${Math.round(sz.w * currentScale)}px`;
    slot.style.height = `${Math.round(sz.h * currentScale)}px`;
    slot.dataset.scale = String(currentScale);
  }
  refreshOverlays();
  reportMetrics();
}

function rerenderVisible() {
  cancelAllRenders();
  renderVisible();
}

function layoutPages() {
  if (!pdfDoc) return;
  currentScale = computeScale();
  resizeSlots();
  rerenderVisible();
}

function renderVisible() {
  const top = scroller.scrollTop - scroller.clientHeight;
  const bottom = scroller.scrollTop + scroller.clientHeight * 2;
  for (let i = 0; i < pageSlots.length; i++) {
    const s = pageSlots[i];
    if (s.offsetTop + s.offsetHeight >= top && s.offsetTop <= bottom) renderSlot(i);
  }
}

function topViewState() {
  if (!pageSlots.length) return null;
  const viewTop = scroller.scrollTop + 4;
  const viewMid = scroller.scrollTop + scroller.clientHeight / 2;
  let topPage = 0, seenPage = 0;
  for (let i = 0; i < pageSlots.length; i++) {
    const s = pageSlots[i];
    if (s.offsetTop <= viewTop) topPage = i;
    if (s.offsetTop <= viewMid) seenPage = i;
  }
  const slot = pageSlots[topPage];
  const yPt = Math.max(0, (scroller.scrollTop - slot.offsetTop) / currentScale);
  return { page: topPage, x: 0, y: yPt, zoom: currentScale, seenPage };
}

function reportMetrics() {
  if (!channel || !pdfDoc) return;
  const st = topViewState();
  channel.onPageMetrics(st ? st.seenPage : 0, pdfDoc.numPages, currentScale);
}

function scheduleReadingState() {
  if (!trackView || !channel || !pdfDoc) return;
  clearTimeout(stateTimer);
  stateTimer = setTimeout(() => {
    const st = topViewState();
    if (st) channel.onReadingState(st.page, st.x, st.y, st.zoom, st.seenPage);
  }, 400);
}

function attachSlotHandlers(slot, pageIdx) {
  let dragStart = null;
  let draftEl = null;

  slot.addEventListener("click", (e) => {
    if (toolMode !== "note") return;
    const rect = slot.getBoundingClientRect();
    const xPt = (e.clientX - rect.left) / currentScale;
    const yPt = (e.clientY - rect.top) / currentScale;
    const base = baseSizes[pageIdx];
    const [bx, by] = base ? toBasePoint(xPt, yPt, base.w, base.h, rotation) : [xPt, yPt];
    setTool("select");
    openNotePopover(popoverLayer, { id: 0, page: pageIdx, x: bx, y: by, text: "" }, e.clientX, e.clientY, {
      close: closePopover,
      onSave: (n, text) => invoke("addNote", { page: n.page, x: n.x, y: n.y, text }),
      onDelete: () => {},
    });
  });

  slot.addEventListener("pointerdown", (e) => {
    if (toolMode !== "area") return;
    const rect = slot.getBoundingClientRect();
    dragStart = { x: (e.clientX - rect.left) / currentScale, y: (e.clientY - rect.top) / currentScale };
    const svg = slot.querySelector(".pkm-overlay");
    if (svg) {
      draftEl = document.createElementNS("http://www.w3.org/2000/svg", "rect");
      draftEl.setAttribute("class", "pkm-area-draft");
      svg.appendChild(draftEl);
    }
    e.preventDefault();
  });

  slot.addEventListener("pointermove", (e) => {
    if (!dragStart || !draftEl) return;
    const rect = slot.getBoundingClientRect();
    const x = (e.clientX - rect.left) / currentScale;
    const y = (e.clientY - rect.top) / currentScale;
    draftEl.setAttribute("x", String(Math.min(dragStart.x, x)));
    draftEl.setAttribute("y", String(Math.min(dragStart.y, y)));
    draftEl.setAttribute("width", String(Math.abs(x - dragStart.x)));
    draftEl.setAttribute("height", String(Math.abs(y - dragStart.y)));
  });

  slot.addEventListener("pointerup", (e) => {
    if (!dragStart) return;
    const rect = slot.getBoundingClientRect();
    const x = (e.clientX - rect.left) / currentScale;
    const y = (e.clientY - rect.top) / currentScale;
    const start = dragStart;
    dragStart = null;
    if (draftEl) { draftEl.remove(); draftEl = null; }
    setTool("select");
    const minX = Math.min(start.x, x), maxX = Math.max(start.x, x);
    const minY = Math.min(start.y, y), maxY = Math.max(start.y, y);
    if (maxX - minX < 8 || maxY - minY < 8) return;
    const base = baseSizes[pageIdx];
    const corners = [[minX, minY], [maxX, minY], [maxX, maxY], [minX, maxY]];
    const basePoly = base ? transformPolygon(corners, base.w, base.h, rotation, true) : corners;
    invoke("addHighlight", {
      kind: "area", labelKey: "important", quote: `[Alan · s.${pageIdx + 1}]`,
      segments: [{ page: pageIdx, start: 0, end: 0, text: "", polygons: [basePoly] }],
    });
  });
}

async function loadDocument(payload) {
  cancelAllRenders();
  trackView = false;
  hideToolbar();
  closePopover();
  search.clear();
  embeddedBanner.classList.add("hidden");
  if (!docMeta || docMeta.documentId !== payload.documentId) rotation = 0;
  docMeta = payload;
  annotations = payload.annotations || [];
  notes = payload.notes || [];
  labels = payload.labels || [];
  if (payload.theme) applyThemeTokens(payload.theme);
  pagesRoot.innerHTML = "";
  pageSlots = [];
  baseSizes = [];
  pageRotations = [];
  pageTexts = [];
  pageRendered.clear();
  if (!payload.documentId || !payload.pdfUrl) {
    pdfDoc = null;
    return;
  }
  statusEl.textContent = "PDF yükleniyor...";
  statusEl.classList.remove("hidden");
  try {
    pdfDoc = await pdfjsLib.getDocument({
      url: payload.pdfUrl,
      cMapUrl: "pkm-pdf://viewer/vendor/cmaps/",
      cMapPacked: true,
      standardFontDataUrl: "pkm-pdf://viewer/vendor/standard_fonts/",
    }).promise;
  } catch (err) {
    statusEl.textContent = "PDF açılamadı: " + (err?.message || err);
    return;
  }
  statusEl.classList.add("hidden");
  for (let i = 1; i <= pdfDoc.numPages; i++) {
    const p = await pdfDoc.getPage(i);
    const vp = p.getViewport({ scale: 1 });
    baseSizes.push({ w: vp.width, h: vp.height });
    pageRotations.push(p.rotate || 0);
    const slot = document.createElement("div");
    slot.className = "page-slot";
    slot.dataset.page = String(i - 1);
    attachSlotHandlers(slot, i - 1);
    pagesRoot.appendChild(slot);
    pageSlots.push(slot);
  }
  fitMode = "width";
  layoutPages();
  if (pendingJump) {
    applyJump(pendingJump);
    pendingJump = null;
  } else if (payload.readingState?.hasState) {
    const rs = payload.readingState;
    if (rs.zoom > 0.2) { fitMode = "custom"; currentScale = rs.zoom; layoutPages(); }
    const slot = pageSlots[Math.min(rs.page || 0, pageSlots.length - 1)];
    if (slot) scroller.scrollTop = slot.offsetTop + (rs.y || 0) * currentScale;
  }
  setTimeout(() => { trackView = true; }, 600);
  scanEmbeddedAnnotations(pdfDoc, annotations.length).then((items) => {
    embeddedItems = items;
    if (items.length > 0) {
      document.getElementById("embeddedBannerText").textContent = `Bu PDF'te ${items.length} gömülü alıntı bulundu.`;
      embeddedBanner.classList.remove("hidden");
    }
  }).catch(() => {});
}

function applyJump(target) {
  if (!pdfDoc) { pendingJump = target; return; }
  if (target.find) {
    search.run(target.find);
    return;
  }
  const idx = Math.min(target.page || 0, pageSlots.length - 1);
  const base = baseSizes[idx];
  const [vx, vy] = base ? toViewPoint(target.x || 0, target.y || 0, base.w, base.h, rotation) : [target.x || 0, target.y || 0];
  scrollToPageRect(idx, [vx, vy, 10, 10]);
}

function applyRotation() {
  if (!pdfDoc) return;
  const prevPage = topViewState()?.page || 0;
  const activeQuery = search.getQuery();
  rotation = (rotation + 90) % 360;
  pageTexts = [];
  layoutPages();
  scrollToPageRect(Math.max(0, Math.min(prevPage, pageSlots.length - 1)), null);
  if (activeQuery) search.run(activeQuery);
}

function handleCommand(raw) {
  const msg = JSON.parse(raw);
  switch (msg.cmd) {
    case "zoomIn": fitMode = "custom"; currentScale = Math.min(4.0, currentScale * 1.18); layoutPages(); break;
    case "zoomOut": fitMode = "custom"; currentScale = Math.max(0.25, currentScale / 1.18); layoutPages(); break;
    case "fitWidth": fitMode = "width"; layoutPages(); break;
    case "fitPage": fitMode = "page"; layoutPages(); break;
    case "goToPage": scrollToPageRect(Math.max(0, Math.min(Number(msg.page || 0), pageSlots.length - 1)), null); break;
    case "rotate":
      applyRotation();
      break;
    case "setSpread":
      spreadMode = msg.mode || "single";
      document.body.classList.remove("spread-single", "spread-odd", "spread-even");
      document.body.classList.add(`spread-${spreadMode}`);
      fitMode = "width";
      layoutPages();
      break;
    case "setReadingTheme":
      readingTheme = msg.theme || "original";
      document.body.classList.remove("theme-original", "theme-sepia", "theme-dark");
      document.body.classList.add(`theme-${readingTheme}`);
      break;
    case "setTool": setTool(msg.mode || "select"); break;
    case "setRelinkMode": relinkId = Number(msg.id || 0); break;
    case "search": search.run(msg.query || ""); break;
    case "searchNext": search.next(); break;
    case "searchPrev": search.prev(); break;
    case "clearSearch": search.clear(); break;
    case "jump": applyJump(msg); break;
    case "focusAnnotation": focusedId = Number(msg.id || 0); refreshOverlays(); break;
    default: break;
  }
}

document.addEventListener("mouseup", () => {
  if (toolMode !== "select") return;
  setTimeout(() => {
    const payload = extractSelectionPayload(pageSlots, currentScale, baseSizes, rotation);
    if (!payload) { hideToolbar(); return; }
    showSelectionToolbar(toolbar, payload, labels, { relinkId }, {
      hide: hideToolbar,
      onRelink: (id, p) => { invoke("relinkHighlight", { id, ...p }); relinkId = 0; window.getSelection()?.removeAllRanges(); },
      onAdd: async (p, labelKey, kind, openComment) => {
        const newId = await invoke("addHighlight", { ...p, labelKey, kind });
        window.getSelection()?.removeAllRanges();
        if (openComment && newId) {
          const ann = annotations.find((a) => a.id === newId) || { id: newId, labelKey, label: labelKey, page: p.segments[0].page, comment: "", tags: [] };
          openAnnotationPopover(popoverLayer, ann, p.anchor.x, p.anchor.bottom + 8, labels, {
            close: closePopover,
            onSave: (id, lk, c, t) => invoke("updateHighlight", { id, labelKey: lk, comment: c, tags: t }),
            onDelete: (id) => invoke("deleteHighlight", { id }),
          });
        }
      },
      onCopy: (txt) => invoke("copyText", { text: txt }),
      onTerm: (p) => openTermPopover(popoverLayer, p, {
        close: closePopover,
        onSave: (tp, translation) => invoke("addTerm", { word: tp.quote, translation, segments: tp.segments, contextSentence: tp.quote }),
      }),
    });
  }, 10);
});

scroller.addEventListener("scroll", () => { renderVisible(); reportMetrics(); scheduleReadingState(); }, { passive: true });
scroller.addEventListener("wheel", (e) => {
  if (!e.ctrlKey && !e.metaKey) return;
  e.preventDefault();
  if (!pdfDoc) return;
  const rect = scroller.getBoundingClientRect();
  const mx = e.clientX - rect.left;
  const my = e.clientY - rect.top;
  const contentX = scroller.scrollLeft + mx;
  const contentY = scroller.scrollTop + my;
  const oldScale = currentScale;
  fitMode = "custom";
  currentScale = Math.max(0.25, Math.min(4.0, oldScale * (e.deltaY < 0 ? 1.12 : 1 / 1.12)));
  const ratio = currentScale / oldScale;
  resizeSlots();
  scroller.scrollLeft = Math.max(0, contentX * ratio - mx);
  scroller.scrollTop = Math.max(0, contentY * ratio - my);
  clearTimeout(zoomRenderTimer);
  zoomRenderTimer = setTimeout(() => rerenderVisible(), 120);
}, { passive: false });
window.addEventListener("resize", () => { if (fitMode !== "custom") layoutPages(); });
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") { hideToolbar(); closePopover(); setTool("select"); return; }
  if (e.target.matches("input, textarea")) return;
  if ((e.ctrlKey || e.metaKey) && e.key === "0") { e.preventDefault(); fitMode = "width"; layoutPages(); }
  if ((e.ctrlKey || e.metaKey) && (e.key === "+" || e.key === "=")) { e.preventDefault(); handleCommand('{"cmd":"zoomIn"}'); }
  if ((e.ctrlKey || e.metaKey) && e.key === "-") { e.preventDefault(); handleCommand('{"cmd":"zoomOut"}'); }
});
document.addEventListener("click", (e) => {
  if (!popoverLayer.contains(e.target) && !toolbar.contains(e.target)) closePopover();
});
document.getElementById("embeddedImportBtn").addEventListener("click", () => {
  invoke("importEmbedded", { items: embeddedItems });
  embeddedBanner.classList.add("hidden");
});
document.getElementById("embeddedDismissBtn").addEventListener("click", () => embeddedBanner.classList.add("hidden"));

new QWebChannel(qt.webChannelTransport, (wc) => {
  channel = wc.objects.pkmPdf;
  channel.documentPayloadChanged.connect((raw) => loadDocument(JSON.parse(raw)));
  channel.annotationsUpdated.connect((raw) => {
    const data = JSON.parse(raw);
    if (data.delta) {
      applyAnnotationDelta(data);
      return;
    }
    annotations = data.annotations || [];
    notes = data.notes || [];
    refreshOverlays();
  });
  channel.commandSent.connect(handleCommand);
  channel.themeUpdated.connect((raw) => applyThemeTokens(JSON.parse(raw)));
  channel.onViewerReady();
});
