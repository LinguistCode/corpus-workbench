"""Browser test of the interface: every page and main view, in the light and the dark theme,
must load and run without a JavaScript error, and every visible text must reach the WCAG 2.1 AA
contrast ratio (SC 1.4.3: 4.5:1, or 3:1 for large text). Runs the real app on the random test
corpus in headless Chromium. Skipped when Playwright or its Chromium is not installed
(pip install playwright && python -m playwright install chromium)."""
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
    ("lex", []), ("thes", ["#th-run"]), ("subc", []), ("dup", ["#du-run"]), ("info", []), ("help", []),
]


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    import uvicorn
    data = tmp_path_factory.mktemp("uidata")
    write_index(data / "corpora" / "rand", random_docs(), "Random corpus")
    os.environ["CORPUS_DATA"] = str(data)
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
    yield f"http://127.0.0.1:{port}"
    srv.should_exit = True
    th.join(10)


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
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
