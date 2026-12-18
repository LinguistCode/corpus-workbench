# SPDX-License-Identifier: GPL-3.0-or-later
"""Print the user manual to a standalone PDF.

    python docs/manual/build.py        # first: the HTML page
    python docs/manual/pdf.py          # then: app/static/manual/lexidion-manual.pdf

The PDF is the built page (app/static/manual/index.html) printed by headless Chromium with its print
style sheet (cover, contents, one chapter per page), with clickable links, PDF bookmarks and page
numbers. The PDF is not tracked by git: the Windows build makes it (.github/workflows/windows.yml)
and ships it with the app, and the release attaches it. Needs Playwright and its Chromium
(pip install playwright && python -m playwright install chromium) and Pillow.
"""
import argparse
import io
import sys
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import url2pathname

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
PAGE = ROOT / "app" / "static" / "manual" / "index.html"
PDF = ROOT / "app" / "static" / "manual" / "lexidion-manual.pdf"

FOOTER = """<div style="width:100%; font: 8pt Manrope, sans-serif; color:#5f6864; padding: 0 18mm;
display:flex; justify-content:space-between"><span>Lexidion Lab · User manual</span>
<span><span class="pageNumber"></span> / <span class="totalPages"></span></span></div>"""


def as_jpeg(path: Path, width: int = 1400, quality: int = 86) -> bytes:
    from PIL import Image
    with Image.open(path) as im:
        im = im.convert("RGBA")
        if im.width > width:
            im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
        flat = Image.new("RGB", im.size, "white")
        flat.paste(im, mask=im.getchannel("A"))
    buf = io.BytesIO()
    flat.save(buf, "JPEG", quality=quality, optimize=True, progressive=True)
    return buf.getvalue()


def make_pdf(out: Path = PDF) -> None:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(color_scheme="light")
        # screenshots are WebP at twice the screen resolution, and Chromium would embed them
        # losslessly (about 20 MB). Serve them to the printer as JPEG, about 200 dpi at the printed
        # width (16-17 cm): a few MB in all.
        page.route("**/img/*.webp", lambda route: route.fulfill(
            status=200, content_type="image/jpeg", body=as_jpeg(Path(url2pathname(urlparse(route.request.url).path)))))
        page.goto(PAGE.as_uri())
        # images are lazy in the browser version: load them all before printing
        page.evaluate("document.querySelectorAll('img').forEach(i => i.loading = 'eager')")
        page.wait_for_function("[...document.images].every(i => i.complete && i.naturalWidth > 0)", timeout=60_000)
        page.evaluate("document.fonts.ready")
        page.emulate_media(media="print")
        page.pdf(path=str(out), format="A4", print_background=True, outline=True, tagged=True,
                 display_header_footer=True, header_template="<span></span>", footer_template=FOOTER,
                 margin={"top": "20mm", "bottom": "18mm", "left": "18mm", "right": "18mm"})
        browser.close()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--output", type=Path, default=PDF, help="where to write the PDF")
    a = ap.parse_args(argv)
    if not PAGE.exists():
        print("build the page first: python docs/manual/build.py", file=sys.stderr)
        return 2
    make_pdf(a.output)
    print(f"wrote {a.output} ({a.output.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
