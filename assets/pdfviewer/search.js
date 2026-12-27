// Turkce harf katlamali belge ici arama (PDF.js metin icerigi uzerinden)
export function foldTr(text) {
  return String(text || "")
    .replace(/İ/g, "i")
    .replace(/I/g, "ı")
    .toLowerCase()
    .replace(/ı/g, "i")
    .replace(/ğ/g, "g")
    .replace(/ü/g, "u")
    .replace(/ş/g, "s")
    .replace(/ö/g, "o")
    .replace(/ç/g, "c")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "");
}

export function createSearchController(state) {
  let hits = [];
  let activeIndex = -1;
  let lastQuery = "";

  function clear() {
    hits = [];
    activeIndex = -1;
    lastQuery = "";
    state.onSearchUpdated([], -1);
  }

  function findInPage(pageIdx, queryFolded) {
    const pageInfo = state.pageTexts[pageIdx];
    if (!pageInfo || !queryFolded) return [];
    const { folded, items } = pageInfo;
    const found = [];
    let pos = 0;
    while (pos <= folded.length - queryFolded.length) {
      const idx = folded.indexOf(queryFolded, pos);
      if (idx < 0) break;
      const rects = [];
      for (const item of items) {
        if (item.end <= idx || item.start >= idx + queryFolded.length) continue;
        rects.push(item.rect);
      }
      if (rects.length > 0) found.push({ page: pageIdx, rects });
      pos = idx + Math.max(1, queryFolded.length);
    }
    return found;
  }

  async function run(query) {
    lastQuery = String(query || "").trim();
    if (!lastQuery) {
      clear();
      return;
    }
    const foldedQuery = foldTr(lastQuery);
    await state.ensureAllPageTexts();
    hits = [];
    for (let i = 0; i < state.pageCount; i++) {
      hits.push(...findInPage(i, foldedQuery));
    }
    activeIndex = hits.length > 0 ? 0 : -1;
    state.onSearchUpdated(hits, activeIndex);
    if (activeIndex >= 0) {
      state.scrollToPageRect(hits[0].page, hits[0].rects[0]);
    }
  }

  function step(delta) {
    if (!hits.length) return;
    activeIndex = (activeIndex + delta + hits.length) % hits.length;
    state.onSearchUpdated(hits, activeIndex);
    const hit = hits[activeIndex];
    state.scrollToPageRect(hit.page, hit.rects[0]);
  }

  return {
    run,
    next: () => step(1),
    prev: () => step(-1),
    clear,
    getHits: () => hits,
    getActiveIndex: () => activeIndex,
    getQuery: () => lastQuery,
  };
}
