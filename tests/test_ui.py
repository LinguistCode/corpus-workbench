"""Browser test of the interface: every page and main view, in the light and the dark theme,
must load and run without a JavaScript error, and every visible text must reach the WCAG 2.1 AA
contrast ratio (SC 1.4.3: 4.5:1, or 3:1 for large text). Runs the real app on the random test
corpus in headless Chromium. Skipped when Playwright or its Chromium is not installed
(pip install playwright && python -m playwright install chromium)."""
import contextlib
import importlib
import os
import socket
import threading
import time
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

from corpus_factory import random_docs, write_index  # noqa: E402

AUDIT = "\n".join(line for line in (Path(__file__).parent / "ui" / "contrast.js").read_text(encoding="utf-8").splitlines()
                  if not line.startswith("//"))

# page -> buttons clicked in order (each runs an analysis); the query is "fear"
PAGES = [
    ("dash", []), ("kwic", []), ("freq", ["#fr-run"]), ("coll", ["#c-run"]), ("pat", ["#pt-run"]),
    ("code", []), ("kw", []), ("cmp", ["#cmp-run"]), ("time", ["#t-run", "#u-run"]), ("div", ["#dv-run"]),
    ("lex", []), ("thes", ["#th-run"]), ("subc", []), ("dup", ["#du-run"]), ("info", []), ("corpora", []), ("help", []),
]


@contextlib.contextmanager
def serve(data: Path):
    """The app on a free local port, with corpus management on (as in the desktop app)."""
    import uvicorn
    os.environ.update(CORPUS_DATA=str(data), CORPUS_CONFIG=str(data / "config"), CORPUS_JOBS="1")
    os.environ.pop("CORPUS_PASSWORD", None)
    import app.main as main
    main = importlib.reload(main)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    srv = uvicorn.Server(uvicorn.Config(main.app, host="127.0.0.1", port=port, log_level="warning"))
    th = threading.Thread(target=srv.run, daemon=True)
    th.start()
    for _ in range(100):
        if srv.started:
            break
        time.sleep(0.1)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        srv.should_exit = True
        th.join(10)
        for k in ("CORPUS_CONFIG", "CORPUS_JOBS"):
            os.environ.pop(k, None)


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    data = tmp_path_factory.mktemp("uidata")
    write_index(data / "corpora" / "rand", random_docs(), "Random corpus")
    with serve(data) as url:
        yield url


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        try:
            # CHROMIUM_PATH: a Chromium binary to use instead of Playwright's own download
            b = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or None)
        except Exception as e:  # browser binary not installed
            pytest.skip(f"Chromium for Playwright not available: {e}")
        yield b
        b.close()


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_pages_run_and_are_legible(server, browser, scheme):
    ctx = browser.new_context(viewport={"width": 1280, "height": 900}, color_scheme=scheme)
    page = ctx.new_page()
    errors, low = [], {}
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    page.on("console", lambda m: errors.append(f"console: {m.text}") if m.type == "error" else None)
    page.on("response", lambda r: errors.append(f"HTTP {r.status} {r.url}") if r.status >= 400 else None)
    # everything (fonts included) is served by the app itself: it works offline
    page.on("request", lambda r: errors.append(f"external request {r.url}") if not r.url.startswith(server) else None)

    def audit(where):
        page.mouse.move(5, 895)   # no hover state
        for o in page.evaluate(AUDIT):
            low.setdefault(f'{o["sel"]} "{o["text"]}" {o["ratio"]}:1 (needs {o["need"]})', []).append(where)

    page.goto(server + "/#kwic")
    page.wait_for_load_state("networkidle")
    page.fill("#q-basic", "fear")
    page.press("#q-basic", "Enter")
    page.wait_for_load_state("networkidle")
    page.wait_for_selector("table.kwic td.node")
    audit("kwic results")
    for name, buttons in PAGES:
        page.evaluate("p => { location.hash = p; }", name)
        page.wait_for_selector(f"#page-{name}.on")
        for sel in buttons:
            page.click(sel)
            page.wait_for_load_state("networkidle")
        page.wait_for_timeout(150)
        audit(name)
        if name == "coll":
            for v in ("network", "groups"):
                page.click(f"#c-view button[data-v={v}]")
                if v == "groups":
                    page.click("#cg-run")
                page.wait_for_load_state("networkidle")
                audit(f"coll {v}")
            page.click("#c-view button[data-v=table]")
        if name == "div":
            page.click("#dv-metric button[data-m=uber]")
            audit("div Über")
            # every label of the box plot must have an explicit fill (black-on-black regression)
            fills = page.eval_on_selector_all("#dv-plot svg text", "ts => ts.map(t => getComputedStyle(t).fill)")
            assert fills and "rgb(0, 0, 0)" not in fills
    # the Help page fits a narrow window without horizontal scrolling
    page.set_viewport_size({"width": 900, "height": 900})
    page.evaluate("location.hash = 'help'")
    page.wait_for_selector("#page-help.on")
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    ctx.close()
    assert not errors, "\n".join(errors)
    assert not low, "low contrast:\n" + "\n".join(f"{k} on {', '.join(sorted(set(v)))}" for k, v in low.items())


VERT = """<doc filename="Bush/2001/a.txt">
<s>
We\tPP\twe-d
fear\tVVP\tfear-v
nothing\tNN\tnothing-n
<g/>
.\tSENT\t.-x
</s>
</doc>
"""


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_first_run_create_corpus(browser, tmp_path, scheme):
    """No corpus yet: the app opens on the Corpora page; importing a vertical file from the form
    runs a task, shows its progress and log, and opens the new corpus. A failed task shows its
    error. Everything stays legible."""
    data = tmp_path / "data"
    data.mkdir()
    vert = tmp_path / "speeches.vert"
    vert.write_text(VERT, encoding="utf-8")
    bad = tmp_path / "empty.vert"
    bad.write_text("<doc>\n</doc>\n", encoding="utf-8")
    with serve(data) as server:
        ctx = browser.new_context(viewport={"width": 1280, "height": 900}, color_scheme=scheme)
        page = ctx.new_page()
        errors, low = [], {}
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.on("console", lambda m: errors.append(f"console: {m.text}") if m.type == "error" else None)

        def audit(where):
            page.mouse.move(5, 895)
            for o in page.evaluate(AUDIT):
                low.setdefault(f'{o["sel"]} "{o["text"]}" {o["ratio"]}:1 (needs {o["need"]})', []).append(where)

        page.goto(server + "/#kwic")
        page.wait_for_selector("#page-corpora.on")          # redirected: there is no corpus
        assert page.is_visible("#mg-first")
        audit("first run")
        page.click("[data-mgtab=vertical]")
        page.fill("#mg-in-vert", str(bad))
        page.fill("#mg-name", "Broken")
        page.click("#mg-go")
        page.wait_for_selector(".mg-job.failed .mg-error")
        assert page.inner_text(".mg-job.failed .mg-error") == "No tokens found"
        page.fill("#mg-in-vert", str(vert))
        page.wait_for_function("document.querySelector('#mg-inspect-vert').textContent.includes('tt-en')")
        page.fill("#mg-name", "Speeches")
        page.click("#mg-go")
        page.wait_for_selector(".mg-job.done")
        page.wait_for_function("document.querySelector('#corpus').value === 'speeches'")
        page.click(".mg-job.done button:has-text('Details')")
        page.wait_for_selector(".mg-job.done .mg-log")
        assert "Done: 1 documents, 4 tokens" in page.inner_text(".mg-job.done .mg-log")
        audit("tasks")
        assert page.is_hidden("#mg-first")
        # rename, then the corpus is usable on the other pages
        page.click("#mg-table button:has-text('Rename')")
        page.fill(".mg-rename", "My speeches")
        page.click("#mg-table button:has-text('Save')")
        page.wait_for_selector("#mg-table td:has-text('My speeches')")
        page.evaluate("location.hash = 'dash'")
        page.wait_for_selector("#page-dash.on")
        assert "My speeches" in page.inner_text("#dash-corpus")
        # delete asks first, then leaves no corpus
        page.evaluate("location.hash = 'corpora'")
        page.wait_for_selector("#page-corpora.on")
        page.click("#mg-table button:has-text('Delete')")
        audit("delete confirmation")
        page.click("#mg-table .mg-danger-solid")
        page.wait_for_selector("#mg-table td.empty")
        assert not (data / "corpora" / "speeches").exists()
        ctx.close()
    assert not errors, "\n".join(errors)
    assert not low, "low contrast:\n" + "\n".join(f"{k} on {', '.join(sorted(set(v)))}" for k, v in low.items())


def _self_test_state(page):
    import json

    from app.desktop import SELF_TEST_JS
    return json.loads(page.evaluate(SELF_TEST_JS))


def test_window_self_test_check(browser, tmp_path):
    """The state read by the Windows app's --self-test (app.desktop.SELF_TEST_JS) is reachable from
    the page: corpus count, shown page and local fonts, with and without a corpus. (S is a top-level
    const of app.js, not a property of window: a check through window.S always read -1.)"""
    def wait_state(url, n):
        ctx = browser.new_context()
        page = ctx.new_page()
        page.goto(url)
        deadline = time.time() + 30
        while True:
            st = _self_test_state(page)
            if st["page"] and st["corpora"] == n and st["fonts"] == "loaded" or time.time() > deadline:
                break
            time.sleep(0.2)
        ctx.close()
        return st

    # own servers: serve() reloads app.main, whose module globals the module-wide server shares
    one = tmp_path / "one"
    write_index(one / "corpora" / "rand", random_docs(), "Random corpus")
    with serve(one) as url:
        st = wait_state(url + "/", 1)
    assert st["page"] and st["corpora"] == 1
    assert st["fonts"] == "loaded" and st["manrope"] is True
    assert st["bridge"] is False                            # no pywebview in a plain browser
    empty = tmp_path / "empty"
    empty.mkdir()
    with serve(empty) as url:
        st = wait_state(url + "/", 0)
    assert st["page"] == "page-corpora" and st["corpora"] == 0 and st["fonts"] == "loaded"
