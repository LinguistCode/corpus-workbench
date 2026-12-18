// SPDX-License-Identifier: GPL-3.0-or-later
// User manual: search over the sections and highlighting of the current chapter in the contents.
// The search index (one entry per heading of level 1-3: id, title, chapter, text) is embedded in
// the page by docs/manual/build.py, so everything works offline.
(function () {
  "use strict";
  const INDEX = JSON.parse(document.getElementById("search-index").textContent);
  const input = document.getElementById("search");
  const results = document.getElementById("results");
  const tocList = document.getElementById("toc-list");

  const toc = document.getElementById("toc");

  // Inside the application the manual is shown in an iframe, where a fragment jump (a link to
  // #id, location.hash, scrollIntoView) would also scroll the application's page. Internal links
  // therefore scroll this window only; the application calls manualGoTo to open a section.
  function goTo(id, push = true) {
    const e = document.getElementById(id);
    if (!e) return false;
    window.scrollTo(0, e.getBoundingClientRect().top + window.scrollY - 16);
    if (push && location.hash !== "#" + id) history.pushState(null, "", "#" + id);
    return true;
  }
  window.manualGoTo = id => goTo(id, false);
  document.addEventListener("click", ev => {
    const a = ev.target.closest('a[href^="#"]');
    if (!a || ev.defaultPrevented || ev.button || ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.altKey) return;
    if (goTo(decodeURIComponent(a.getAttribute("href").slice(1)))) ev.preventDefault();
  });

  const fold = s => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  const esc = s => s.replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const DOCS = INDEX.map(e => ({ ...e, ft: fold(e.t), fx: fold(e.x) }));

  function mark(text, terms) {
    // highlight on the folded text, keeping the original characters (same length after folding
    // for Latin letters with diacritics, which is what the manual contains)
    const f = fold(text);
    if (f.length !== text.length) return esc(text);
    const spans = [];
    terms.forEach(t => { let i = f.indexOf(t); while (i >= 0) { spans.push([i, i + t.length]); i = f.indexOf(t, i + t.length); } });
    spans.sort((a, b) => a[0] - b[0]);
    let out = "", pos = 0;
    spans.forEach(([a, b]) => { if (a < pos) return; out += esc(text.slice(pos, a)) + "<mark>" + esc(text.slice(a, b)) + "</mark>"; pos = b; });
    return out + esc(text.slice(pos));
  }

  function snippet(e, terms) {
    const i = Math.max(0, Math.min(...terms.map(t => { const k = e.fx.indexOf(t); return k < 0 ? Infinity : k; })));
    if (!isFinite(i)) return e.x.slice(0, 140);
    const a = Math.max(0, i - 50);
    return (a > 0 ? "…" : "") + e.x.slice(a, a + 160) + "…";
  }

  function search(q) {
    const terms = fold(q).split(/\s+/).filter(t => t.length > 1);
    if (!terms.length) { results.hidden = true; tocList.hidden = false; return; }
    const hits = [];
    DOCS.forEach(e => {
      let score = 0;
      for (const t of terms) {
        const inTitle = e.ft.includes(t), inText = e.fx.includes(t);
        if (!inTitle && !inText) return;
        // a word in the title counts most, then how often the word occurs in the section (capped)
        score += (inTitle ? 10 : 0) + (inText ? Math.min(5, e.fx.split(t).length - 1) : 0);
      }
      hits.push([score, e]);
    });
    hits.sort((a, b) => b[0] - a[0]);
    results.innerHTML = hits.length
      ? hits.slice(0, 40).map(([, e]) => `<a href="#${e.id}"><b>${mark(e.t, terms)}</b><span>${esc(e.c)} · ${mark(snippet(e, terms), terms)}</span></a>`).join("")
      : '<div class="none">No section contains all these words.</div>';
    results.hidden = false;
    tocList.hidden = true;
  }
  input.addEventListener("input", () => search(input.value));
  input.addEventListener("keydown", ev => {
    if (ev.key === "Escape") { input.value = ""; search(""); }
    if (ev.key === "Enter") { const a = results.querySelector("a"); if (a) goTo(a.getAttribute("href").slice(1)); }
  });
  results.addEventListener("click", ev => { if (ev.target.closest("a")) { input.blur(); } });

  // current chapter in the contents
  const links = new Map();
  tocList.querySelectorAll("a").forEach(a => links.set(a.getAttribute("href").slice(1), a));
  const headings = [...document.querySelectorAll(".content h1[id], .content h2[id]")];
  let current = null;
  function update() {
    let h = headings[0];
    for (const x of headings) { if (x.getBoundingClientRect().top < 80) h = x; else break; }
    if (!h || h === current) return;
    current = h;
    tocList.querySelectorAll("a.on").forEach(a => a.classList.remove("on"));
    tocList.querySelectorAll("li.open").forEach(li => li.classList.remove("open"));
    const chapter = h.closest(".chapter").querySelector("h1").id;
    const ca = links.get(chapter);
    if (ca) { ca.parentElement.classList.add("open"); }
    const a = links.get(h.id) || ca;
    if (a) {
      a.classList.add("on");
      const r = a.getBoundingClientRect(), t = toc.getBoundingClientRect();
      // scroll the contents panel itself: scrollIntoView would also scroll the application's page
      if (r.top < t.top + 90) toc.scrollTop -= t.top + 90 - r.top;
      else if (r.bottom > t.bottom) toc.scrollTop += r.bottom - t.bottom + 8;
    }
  }
  let pending = false;
  document.addEventListener("scroll", () => { if (!pending) { pending = true; requestAnimationFrame(() => { pending = false; update(); }); } }, { passive: true });
  window.addEventListener("hashchange", update);
  update();
})();
