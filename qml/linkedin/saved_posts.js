// LinkedIn "Kaydedilenler" sayfasindan gorunur gonderileri okur (WebEngineView.runJavaScript ile calisir).
// Bir tetiklemede: (1) metni tam acilmis gonderileri dondurur, (2) acilmamislarin "...daha fazla"
// dugmesine tiklar (bir sonraki tetiklemede okunur), (3) tiklanacak dugme kalmadiysa asagi kaydirir.
// LinkedIn sayfa yapisini degistirdiginde YALNIZCA asagidaki SELECTORS guncellenir.
(function () {
    var SELECTORS = {
        // Her gonderi kapsayicisi; URN bu ozniteliklerden birinde ya da icindeki bir baglantida bulunur.
        post: "[data-chameleon-result-urn], [data-urn*='urn:li:activity:'], li.reusable-search__result-container",
        urnAttributes: ["data-chameleon-result-urn", "data-urn"],
        urnLink: "a[href*='urn:li:activity:']",
        // Yazar baglantisi (kisi /in/ ya da sirket /company/); adi, gizli erisilebilirlik metni olmayan ilk span'da.
        author: ".entity-result__content-actor a[href*='/in/'], .entity-result__content-actor a[href*='/company/'], .update-components-actor__meta-link",
        authorName: "span:not(.visually-hidden) > span:not(.visually-hidden)",
        text: ".entity-result__content-summary, .entity-result__summary, .update-components-text, .feed-shared-inline-show-more-text",
        seeMore: "button.reusable-search-show-more-link, button.see-more, button.feed-shared-inline-show-more-text__see-more-less-toggle",
        reshareNote: ".entity-result__content-inner-container--reshare-note, .update-components-mini-update-v2__reshared-content-note",
        previewTitle: ".entity-result__content-embedded-object-title, .update-components-article__title, .entity-result__embedded-object-title",
        loadMore: "button.scaffold-finite-scroll__load-button"
    };
    var URN_RE = /urn:li:activity:\d+/;

    function textOf(root, selector) {
        var node = root.querySelector(selector);
        return node ? (node.innerText || node.textContent || "").trim() : "";
    }

    function urnOf(node) {
        for (var i = 0; i < SELECTORS.urnAttributes.length; i++) {
            var match = URN_RE.exec(node.getAttribute(SELECTORS.urnAttributes[i]) || "");
            if (match) return match[0];
        }
        var link = node.querySelector(SELECTORS.urnLink);
        var linkMatch = link ? URN_RE.exec(link.getAttribute("href") || "") : null;
        return linkMatch ? linkMatch[0] : "";
    }

    // Yazar bolumundeki ilk adli baglanti: once ic ice span, yoksa gizli erisilebilirlik metni haric ilk dolu satir.
    // (Sirket gonderilerinde ilk baglanti metinsiz logo olabilir.)
    function authorOf(node) {
        var links = node.querySelectorAll(SELECTORS.author);
        for (var i = 0; i < links.length; i++) {
            var nested = links[i].querySelector(SELECTORS.authorName);
            var name = nested ? (nested.textContent || "").trim() : visibleText(links[i]);
            if (name) return { name: name, url: links[i].href };
        }
        return { name: "", url: links.length ? links[0].href : "" };
    }

    function visibleText(link) {
        var copy = link.cloneNode(true);
        var hidden = copy.querySelectorAll(".visually-hidden");
        for (var i = 0; i < hidden.length; i++) hidden[i].remove();
        var lines = (copy.textContent || "").split("\n");
        for (var j = 0; j < lines.length; j++) {
            if (lines[j].trim()) return lines[j].trim();
        }
        return "";
    }

    function linksOf(node) {
        var anchors = node.querySelectorAll("a[href]");
        var result = [];
        for (var i = 0; i < anchors.length; i++) result.push(anchors[i].href);
        return result;
    }

    var posts = [];
    var clicked = 0;
    var nodes = document.querySelectorAll(SELECTORS.post);
    for (var i = 0; i < nodes.length; i++) {
        var node = nodes[i];
        var urn = urnOf(node);
        if (!urn) continue;
        // Ayni dugme acilinca "daha az"a donusebilir: her gonderi yalnizca bir kez acilir.
        var seeMore = node.querySelector(SELECTORS.seeMore);
        if (seeMore && seeMore.offsetParent !== null && !node.hasAttribute("data-pkm-expanded")
                && seeMore.getAttribute("aria-expanded") !== "true") {
            node.setAttribute("data-pkm-expanded", "1");
            seeMore.click();
            clicked++;
            continue;
        }
        var author = authorOf(node);
        posts.push({
            urn: urn,
            author: author.name,
            author_url: author.url,
            text: textOf(node, SELECTORS.text),
            reshare_note: textOf(node, SELECTORS.reshareNote),
            links: linksOf(node),
            preview_title: textOf(node, SELECTORS.previewTitle)
        });
    }
    var loadMore = document.querySelector(SELECTORS.loadMore);
    var canLoadMore = !!(loadMore && !loadMore.disabled && loadMore.offsetParent !== null);
    var scroller = document.scrollingElement || document.documentElement;
    // Liste sonu sinyali: sayfa dibinde ve "daha fazla sonuc" dugmesi yok.
    var atBottom = !canLoadMore && scroller.scrollTop + window.innerHeight >= scroller.scrollHeight - 4;
    if (clicked === 0) {
        if (canLoadMore) loadMore.click();
        window.scrollBy(0, Math.round(window.innerHeight * 0.8));
    }
    return { posts: posts, clicked: clicked, atBottom: atBottom, canLoadMore: canLoadMore };
})();
