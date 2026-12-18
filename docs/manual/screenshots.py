# SPDX-License-Identifier: GPL-3.0-or-later
"""Take the manual's screenshots from the real app, with the demo corpus.

    python docs/manual/screenshots.py            # all of them
    python docs/manual/screenshots.py kwic coll  # only those whose name starts with these

Runs the app on a temporary copy of data/corpora/us-presidents-demo (the repository's data is not
touched), in headless Chromium at 1280 × 820 CSS pixels and a device scale factor of 2, light theme,
as the desktop app shows it (corpus management on, a stand-in for the window's file dialogs).
Writes WebP images to app/static/manual/img/. Needs Playwright with its Chromium and Pillow
(requirements-dev.txt).
"""
from __future__ import annotations

import contextlib
import io
import os
import shutil
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "app" / "static" / "manual" / "img"
DEMO = ROOT / "data" / "corpora" / "us-presidents-demo"
W, H = 1280, 820


@contextlib.contextmanager
def serve(data: Path):
    import importlib

    import uvicorn
    os.environ.update(CORPUS_DATA=str(data), CORPUS_CONFIG=str(data / "config"), CORPUS_JOBS="1", CORPUS_DESKTOP="1")
    os.environ.pop("CORPUS_PASSWORD", None)
    sys.path.insert(0, str(ROOT))
    import app.main as main
    main = importlib.reload(main)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    srv = uvicorn.Server(uvicorn.Config(main.app, host="127.0.0.1", port=port, log_level="warning"))
    th = threading.Thread(target=srv.run, daemon=True)
    th.start()
    while not srv.started:
        time.sleep(0.05)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        srv.should_exit = True
        th.join(10)


def save(png: bytes, name: str):
    from PIL import Image
    im = Image.open(io.BytesIO(png)).convert("RGB")
    OUT.mkdir(parents=True, exist_ok=True)
    im.save(OUT / f"{name}.webp", "WEBP", quality=82, method=6)
    print(f"{name}.webp  {im.size[0]}×{im.size[1]}  {(OUT / f'{name}.webp').stat().st_size / 1024:.0f} KB")


class Shots:
    def __init__(self, page, base):
        self.p = page
        self.base = base

    def go(self, page_id):
        self.p.evaluate(f"setPage({page_id!r})")
        self.p.wait_for_selector(f"#page-{page_id}.on")
        self.idle()

    def idle(self):
        self.p.wait_for_load_state("networkidle")
        self.p.wait_for_function("document.getElementById('busy') ? document.getElementById('busy').hidden : true")
        self.p.wait_for_timeout(250)

    def query(self, text, qtype="simple"):
        self.p.evaluate("([t, q]) => setQuery({qtype: q, text: t})", [text, qtype])

    def shot(self, name, selector=None, full=False, clip=None):
        self.idle()
        if selector:
            loc = self.p.locator(selector).first
            loc.scroll_into_view_if_needed()
            self.p.wait_for_timeout(150)
            save(loc.screenshot(), name)
        else:
            save(self.p.screenshot(full_page=full, clip=clip), name)

    def top(self):
        self.p.evaluate("window.scrollTo(0, 0)")


def run(only: list[str]):
    from playwright.sync_api import sync_playwright
    tmp = Path(tempfile.mkdtemp(prefix="cw-shots-"))
    try:
        data = tmp / "data"
        shutil.copytree(DEMO, data / "corpora" / DEMO.name, ignore=shutil.ignore_patterns("*.inv.npy", "*.invoff.npy"))
        (data / "reference").mkdir()
        with serve(data) as base, sync_playwright() as pw:
            br = pw.chromium.launch()
            ctx = br.new_context(viewport={"width": W, "height": H}, device_scale_factor=2, color_scheme="light")
            # the desktop window exposes a native file dialog (pywebview); a stand-in shows its buttons
            ctx.add_init_script("window.pywebview = {api: {pick: async () => null}};")
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(base + "/#dash")
            page.wait_for_function("typeof S !== 'undefined' && S.info")
            s = Shots(page, base)
            for name, fn in SHOTS:
                if only and not any(name.startswith(o) for o in only):
                    continue
                fn(s)
            if errors:
                raise SystemExit("JavaScript errors:\n" + "\n".join(errors))
            br.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- the screenshots
def dashboard(s):
    s.go("dash")
    s.shot("dashboard")


def topbar(s):
    s.go("dash")
    s.shot("topbar", "header.appbar")


def kwic_form(s):
    s.go("kwic")
    s.p.evaluate("S.showForm = true; showKwicView()")
    s.p.click("[data-ftab=advanced]")
    s.p.click("#qtypes label:has(input[value=cql])")
    s.p.fill("#q-cql", '[lemma="freedom"] [lc="of"] [pos="NOUN"]')
    s.p.click("#ftab-advanced details.fold >> nth=1")
    s.shot("concordance-form", "#kwic-form-view .form-card")


def kwic_results(s):
    s.go("kwic")
    s.query("freedom")
    s.p.evaluate("runKwic(1)")
    s.idle()
    s.top()
    s.shot("concordance-results")
    s.p.click("[data-menu=sample]")
    s.p.click("#smp-mode [data-m=cochran]")
    s.idle()
    s.shot("concordance-sample", "#menu-sample")
    s.p.keyboard.press("Escape")
    s.p.evaluate("closeMenus()")
    s.p.click("#k-table td.node >> nth=2")
    s.p.wait_for_selector("#drawer:not([hidden])")
    s.idle()
    s.shot("context")
    s.p.click("#drawer-close")


def frequency(s):
    s.query("freedom")
    s.go("freq")
    s.p.select_option("#fr-by", "doc_attr:president")
    s.p.click("#fr-run")
    s.shot("frequency")
    s.shot("frequency-plot", "#fr-plot-card")
    s.p.select_option("#fr-by", "doc")
    s.idle()
    # the table just below the top bar: its first rows, with the plots of the documents
    s.p.evaluate("window.scrollTo(0, document.querySelector('#fr-plot-card').getBoundingClientRect().bottom + window.scrollY - 90)")
    s.shot("frequency-documents")
    s.top()
    s.p.select_option("#fr-by", "doc_attr:president")
    s.idle()
    s.p.select_option("#fr-pview", "cumulative")
    s.p.fill("#fr-pq", "terror\nhope")
    s.p.click("#fr-pgo")
    s.p.wait_for_function("document.querySelectorAll('svg.prog-plot path').length === 3")
    s.idle()
    s.shot("frequency-progression", "#fr-plot-card")
    s.p.fill("#fr-pq", "")
    s.p.select_option("#fr-pview", "barcode")
    s.idle()


def word_list(s):
    s.go("wl")
    s.p.select_option("#wl-n", "1")
    s.p.evaluate("wlSyncOpts()")
    s.p.click("#wl-run")
    s.shot("word-list")
    s.p.select_option("#wl-n", "3")
    s.p.evaluate("wlSyncOpts()")
    s.p.fill("#wl-range", "10")
    s.p.click("#wl-run")
    s.shot("word-list-ngrams")
    s.p.select_option("#wl-n", "1")
    s.p.evaluate("wlSyncOpts()")
    s.p.fill("#wl-range", "1")
    s.p.fill("#wl-min", "1")


def collocations(s):
    s.query("freedom")
    s.go("coll")
    s.shot("collocations-table")
    s.p.click("#c-view [data-v=network]")
    s.idle()
    s.p.wait_for_timeout(2500)
    s.p.click("#n-reset")
    s.p.wait_for_timeout(1500)
    # expand two collocates, to show a second level and shared collocates
    for w in ("love", "peace"):
        s.p.evaluate(f"netExpand(NET.nodes.find(n => n.label === '{w}'))")
        s.idle()
        s.p.wait_for_timeout(800)
    s.shot("collocations-network", "#c-view-network .net-wrap")
    s.p.click("#c-view [data-v=groups]")
    s.idle()
    s.shot("collocations-groups")
    s.p.click("#c-view [data-v=table]")


def patterns(s):
    s.go("pat")
    s.p.fill("#pt-lemma", "decision")
    s.p.select_option("#pt-by", index=1)
    s.p.click("#pt-run")
    s.shot("patterns")
    s.p.click("#pt-tabs [data-t=shell]")
    s.p.fill("#ps-nouns", "decision, threat, hope")
    s.p.click("#ps-run")
    s.shot("shell-nouns")
    s.p.click("#pt-tabs [data-t=comp]")


def keywords(s):
    s.go("kw")
    s.p.select_option("#kw-focus", label="president: Obama")
    s.p.select_option("#kw-reftype", "subcorpus")
    s.p.select_option("#kw-refsub", label="president: Bush")
    s.p.click("#kw-run")
    s.shot("keywords")


def compare(s):
    s.query("freedom")
    s.go("cmp")
    s.p.click("#cmp-run")
    s.shot("compare-groups", full=True)


def correspondence(s):
    s.go("ca")
    s.p.select_option("#cor-by", "attr:year")
    s.p.click("#cor-run")
    s.idle()
    s.shot("correspondence-analysis", ".cor-top")
    s.shot("correspondence-clustering", "#cor-dendro-card")


def over_time(s):
    s.query("freedom")
    s.go("time")
    s.p.select_option("#t-attr", "year")
    s.idle()
    s.p.select_option("#t-band", "president")
    s.p.click("#t-run")
    s.idle()
    s.shot("over-time")
    s.p.click("#u-run")
    s.idle()
    s.shot("fluctuation", "#u-chart-card")


def diversity(s):
    s.go("div")
    s.p.select_option("#dv-by", index=1)
    s.p.click("#dv-run")
    s.idle()
    s.shot("lexical-diversity")
    s.shot("lexical-diversity-plot", "#dv-plot-card")


def lexicons(s):
    s.p.evaluate("""api('/api/lexicons', {name: 'Security words',
        text: 'security\\nthreat\\nterror*\\ndanger\\nattack\\nenemy\\nfear\\nsafe\\nsafety\\ndefend\\nprotect'})""")
    s.go("lex")
    s.p.evaluate("lexEnter('lex')")
    s.idle()
    s.p.select_option("#lx-by", index=1)
    s.p.click("#lx-run")
    s.shot("lexicons")


def similar(s):
    s.go("thes")
    s.p.fill("#th-lemma", "freedom")
    s.p.select_option("#th-by", index=1)
    s.p.select_option("#th-pos", "N")
    s.p.fill("#th-min", "5")
    s.p.fill("#th-top", "15")
    s.p.click("#th-run")
    s.shot("similar-words")


def coding(s):
    s.query("freedom")
    s.p.evaluate("""(async () => {
      const dims = [{name: 'Sense', categories: [{name: 'political liberty'}, {name: 'freedom from (want, fear…)'}, {name: 'other'}]},
                    {name: 'Agent', categories: [{name: 'America / Americans'}, {name: 'other nations'}, {name: 'unspecified'}]}];
      const p = await api('/api/coding', {...queryBody(), name: 'freedom: sense and agent', sample_size: 60, seed: 2026,
                                          max_per_doc: 0, dimensions: dims, coder: 'A'});
      const pr = await api(`/api/coding/${p.id}?corpus=${S.corpus}`);
      const D = pr.dimensions;
      for (let i = 0; i < 24; i++) {
        await api(`/api/coding/${p.id}/code`, {corpus: S.corpus, coder: 'A', line: i, dim: D[0].id, cat: D[0].categories[i % 5 === 3 ? 1 : i % 7 === 5 ? 2 : 0].id});
        await api(`/api/coding/${p.id}/code`, {corpus: S.corpus, coder: 'A', line: i, dim: D[1].id, cat: D[1].categories[i % 3].id});
      }
    })()""")
    s.go("code")
    s.idle()
    s.p.click("#cd-lines tbody tr:nth-child(2) td.cats[data-d='0'] .cat-pick")
    s.shot("coding")
    s.p.keyboard.press("Escape")
    s.p.click("#cd-tabs [data-t=analyse]")
    s.p.select_option("#ca-kind", "crosstab")
    s.idle()
    s.p.click("#ca-run")
    s.shot("coding-analyse")
    s.p.click("#cd-tabs [data-t=code]")
    # a reading project: passages over sentences of the first document (codes entered for illustration)
    pid = s.p.evaluate("""(async () => {
      const dims = [{name: 'Stance', categories: [{name: 'threat'}, {name: 'resolve'}, {name: 'hope'}]},
                    {name: 'Addressee', categories: [{name: 'the nation'}, {name: 'the world'}]}];
      const p = await api('/api/reading', {corpus: S.corpus, name: 'Stance in speeches', mode: 'random', n: 12, seed: 7, dimensions: dims, coder: 'A'});
      const pr = await api(`/api/coding/${p.id}?corpus=${S.corpus}`);
      const D = pr.dimensions, d = await api(`/api/reading/${p.id}/doc/0?corpus=${S.corpus}&coder=A`), st = d.sent, a = d.start;
      const mark = (i, j, codes, extra = {}) => api(`/api/reading/${p.id}/mark`, {corpus: S.corpus, coder: 'A', what: 'segment', doc: d.doc, s: a + st[i], e: a + st[j], codes, ...extra});
      await mark(2, 6, {[D[0].id]: D[0].categories[1].id, [D[1].id]: D[1].categories[0].id});
      await mark(3, 4, {[D[0].id]: D[0].categories[0].id});
      await mark(8, 9, {[D[0].id]: D[0].categories[0].id, [D[1].id]: D[1].categories[1].id});
      await api(`/api/reading/${p.id}/mark`, {corpus: S.corpus, coder: 'A', what: 'highlight', doc: d.doc, s: a + st[10], e: a + st[11], color: 'yellow', note: 'check the date'});
      return p.id;
    })()""")
    s.p.evaluate(f"loadProjects('{pid}')")
    s.idle()
    s.p.wait_for_selector("#rd-list .rd-item")
    s.p.click("#rd-list .rd-item:first-child")
    s.shot("coding-reading")


def subcorpora(s):
    s.go("subc")
    s.p.evaluate("scOpen(null)")
    s.idle()
    s.p.fill("#sc-name", "Bush, first term")
    s.p.click("#sc-fields [data-attr=president] label:has-text('Bush')")
    s.p.fill("#sc-fields [data-attr=date] .lo", "2001")
    s.p.fill("#sc-fields [data-attr=date] .hi", "2004-12")
    s.p.wait_for_function("/Selection: /.test(document.querySelector('#sc-size').textContent)")
    s.shot("subcorpora")
    s.p.click("#sc-mode button[data-m=documents]")
    s.p.wait_for_selector("#sc-doc-list table")
    s.p.click("#sc-doc-tt")
    s.p.fill("#sc-doc-q", "news conference")
    s.p.wait_for_timeout(400)
    s.p.wait_for_function("/Selection: /.test(document.querySelector('#sc-size').textContent)")
    s.shot("subcorpora-documents", "#sc-editor")
    s.p.evaluate("scOpen(null)")


def duplicates(s):
    s.go("dup")
    s.p.click("#du-run")
    s.shot("duplicates")


def info(s):
    s.go("info")
    s.shot("corpus-info")
    s.shot("metadata-editor", "#info-meta")
    s.shot("matrix-export", "#mx-card")


def corpora(s):
    s.go("corpora")
    s.shot("corpora", full=True)
    s.p.click("#mg-table button:has-text('Re-annotate')")
    s.p.wait_for_selector("#mg-reann:not([hidden])")
    s.p.click("#mg-reann summary")
    s.shot("reannotate", "#mg-reann")
    s.p.click("#mg-reann-cancel")


def settings(s):
    s.go("settings")
    s.p.wait_for_selector("#st-server:not([hidden]) #mg-save")
    s.shot("settings", full=True)


def help_page(s):
    s.go("help")
    s.shot("help")


SHOTS = [("dashboard", dashboard), ("topbar", topbar), ("kwic-form", kwic_form), ("kwic-results", kwic_results),
         ("frequency", frequency), ("word-list", word_list), ("collocations", collocations), ("patterns", patterns), ("keywords", keywords),
         ("compare", compare), ("correspondence", correspondence), ("over-time", over_time), ("diversity", diversity), ("lexicons", lexicons),
         ("similar", similar), ("coding", coding), ("subcorpora", subcorpora), ("duplicates", duplicates),
         ("info", info), ("corpora", corpora), ("settings", settings)]

if __name__ == "__main__":
    run(sys.argv[1:])
