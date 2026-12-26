"""Make the DocStress social preview image (1280 x 640): docs/docstress/social-preview.png.

    python scripts/make_docstress_social_preview.py [--url https://pouyapd.github.io/DocStress/]

The right side is the real fact x edit matrix of the browser demo (precomputed sample run of the
Arden HX-200 suite, naive baseline), captured at twice the pixel density. Nothing in it is drawn
or edited. The left side is the name, one sentence and the four stages in the interface's own
colours and font. Without ``--url`` it uses the local build in ``frontend/dist-docstress-browser``.
Needs ``playwright`` with Chromium.
"""

from __future__ import annotations

import argparse
import base64
import shutil
from pathlib import Path

from e2e_docstress import BROWSER_DIST, ROOT, _serve_static

OUT = ROOT / "docs" / "docstress" / "social-preview.png"
ICON = ROOT / "frontend" / "public" / "docstress.svg"

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><style>
@font-face {{ font-family: Inter; src: url(data:font/woff2;base64,{font}); font-weight: 100 900; }}
* {{ box-sizing: border-box; margin: 0; }}
body {{ width: 1280px; height: 640px; overflow: hidden; background: #0f1115; color: #e9ebf0;
  font-family: Inter, "Segoe UI", sans-serif; display: flex; }}
.left {{ width: 520px; padding: 64px 0 56px 64px; display: flex; flex-direction: column; }}
.name {{ display: flex; align-items: center; gap: 18px; font-size: 44px; font-weight: 700;
  letter-spacing: -0.02em; }}
.name img {{ width: 60px; height: 60px; }}
h1 {{ margin-top: 44px; font-size: 45px; line-height: 1.16; font-weight: 700;
  letter-spacing: -0.025em; }}
p {{ margin-top: 24px; font-size: 23px; line-height: 1.45; color: #a6adba; }}
.url {{ margin-top: auto; font-size: 22px; font-weight: 600; color: #8b92ff; }}
.right {{ flex: 1; position: relative; }}
.card {{ position: absolute; left: 36px; top: 64px; width: 800px; height: 640px; overflow: hidden;
  background: #15171c; border: 1px solid #353a45; border-radius: 18px 0 0 0;
  padding: 28px 0 0 30px; }}
.card h2 {{ font-size: 23px; font-weight: 650; }}
.key {{ display: flex; gap: 20px; margin: 14px 0 18px; font-size: 19px; color: #a6adba; }}
.key span {{ display: flex; align-items: center; gap: 8px; }}
.key i {{ width: 17px; height: 17px; border-radius: 4px; }}
.card img {{ display: block; width: {width}px; }}
</style></head><body>
<div class="left">
  <div class="name"><img src="data:image/svg+xml;base64,{icon}" alt="">DocStress</div>
  <h1>Stress tests for document question answering</h1>
  <p>Edit the documents in known ways. Check every answer. Trace each failure to its stage.</p>
  <div class="url">pouyapd.github.io/DocStress</div>
</div>
<div class="right"><div class="card">
  <h2>Where a RAG system fails, fact by edit</h2>
  <div class="key"><span><i style="background:#338ced"></i>Extraction</span>
    <span><i style="background:#e76624"></i>Retrieval</span>
    <span><i style="background:#00a888"></i>Answer</span>
    <span><i style="background:#d28e05"></i>Citation</span></div>
  <img src="data:image/png;base64,{matrix}" alt="">
</div></div></body></html>"""


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def main() -> int:
    from playwright.sync_api import sync_playwright

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", help="a deployed demo; default: the local build")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    server = site = None
    url = args.url
    if not url:
        server, url, site = _serve_static(BROWSER_DIST)
    fonts = sorted(BROWSER_DIST.glob("assets/inter-latin-wght*.woff2"))
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page(
                viewport={"width": 1600, "height": 1100}, device_scale_factor=2, color_scheme="dark"
            )
            page.goto(f"{url}#/failures")
            page.get_by_role("button", name="Fact × edit matrix").click(timeout=60_000)
            table = page.locator(".ds-matrix").first
            table.wait_for()
            page.wait_for_timeout(500)
            box = table.bounding_box()
            matrix = table.screenshot()
            card = browser.new_page(viewport={"width": 1280, "height": 640})
            card.set_content(
                PAGE.format(
                    font=b64(fonts[0].read_bytes()) if fonts else "",
                    icon=b64(ICON.read_bytes()),
                    matrix=b64(matrix),
                    width=round(box["width"] * 1.0) if box else 700,
                )
            )
            card.wait_for_timeout(300)
            card.screenshot(path=str(args.out))
            browser.close()
    finally:
        if server:
            server.shutdown()
        if site:
            shutil.rmtree(site, ignore_errors=True)
    print(f"wrote {args.out} ({args.out.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
