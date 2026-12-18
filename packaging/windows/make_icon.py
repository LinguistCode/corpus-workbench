# SPDX-License-Identifier: GPL-3.0-or-later
"""Draw the app icon (a serif lambda, for lexidion) and build lexidion.ico.

The lambda is the U+03BB glyph of Gentium Book Plus Bold (SIL, Open Font Licence),
outlined into a path, so no font is needed to draw the icon.

    python packaging/windows/make_icon.py     # writes lexidion.svg and lexidion.ico here

Needs Playwright with Chromium (requirements-dev.txt), which renders each size of the
.ico from the SVG, and Pillow, which packs them.
"""
import base64
import io
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
GREEN, GOLD = "#024127", "#e8c06a"
LAMBDA = "M1243 152Q1153 85 1063.0 27.5Q973 -30 887 -30Q847 -30 817.0 0.5Q787 31 755.0 113.5Q723 196 680.0 348.0Q637 500 572 743Q517 946 473.0 1057.5Q429 1169 395.5 1217.0Q362 1265 337.5 1275.0Q313 1285 297 1285Q277 1285 237.5 1270.5Q198 1256 136 1214L95 1294Q147 1347 212.5 1396.5Q278 1446 343.5 1478.0Q409 1510 461 1510Q501 1510 529.5 1497.5Q558 1485 584.0 1445.0Q610 1405 639.5 1324.5Q669 1244 710.0 1108.5Q751 973 812 768Q895 487 957.5 333.5Q1020 180 1068 180Q1100 180 1132.0 193.5Q1164 207 1213 237ZM568 872Q498 662 457.5 465.0Q417 268 379 47Q360 45 315.0 35.0Q270 25 217.5 11.5Q165 -2 121.0 -13.5Q77 -25 59 -30L10 32Q90 134 163.5 268.5Q237 403 299.5 548.0Q362 693 410.0 829.0Q458 965 487 1070Q498 1061 511.0 1032.0Q524 1003 536.5 969.0Q549 935 557.5 907.5Q566 880 568 872Z"
BOUNDS = (10, -30, 1243, 1510)                    # glyph box in font units (2048 per em)
SIZES = (16, 24, 32, 48, 64, 128, 256)


def svg(size=256):
    """The icon as SVG. Below 32 px the lambda fills more of the square and the corners are tighter."""
    x0, y0, x1, y1 = BOUNDS
    h = 184 if size > 32 else 212                 # glyph height on the 256 grid
    k = h / (y1 - y0)
    tx, ty = 128 - k * (x0 + x1) / 2, 128 + k * (y0 + y1) / 2
    rx = 48 if size > 32 else 40
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">'
            f'<rect width="256" height="256" rx="{rx}" fill="{GREEN}"/>'
            f'<path transform="translate({tx:.2f} {ty:.2f}) scale({k:.5f} {-k:.5f})" fill="{GOLD}" d="{LAMBDA}"/></svg>')


def render(sizes=SIZES):
    from playwright.sync_api import sync_playwright
    out = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        for s in sizes:
            page.set_viewport_size({"width": s, "height": s})
            page.set_content('<style>html,body{margin:0;background:transparent}img{display:block}</style>'
                             f'<img width="{s}" height="{s}" src="data:image/svg+xml;base64,'
                             f'{base64.b64encode(svg(s).encode()).decode()}">')
            page.wait_for_function("document.images[0].complete")
            out[s] = Image.open(io.BytesIO(page.screenshot(omit_background=True))).convert("RGBA")
        browser.close()
    return out


def main():
    (HERE / "lexidion.svg").write_text(svg() + "\n", encoding="utf-8")
    imgs = render()
    big = imgs[max(SIZES)]
    big.save(HERE / "lexidion.ico", sizes=[(s, s) for s in SIZES],
             append_images=[imgs[s] for s in SIZES if s != max(SIZES)])
    print("wrote lexidion.svg and lexidion.ico", SIZES)


if __name__ == "__main__":
    main()
