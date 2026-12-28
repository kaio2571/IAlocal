#!/usr/bin/env python3
"""Chromium matrix for first-party IAlocal page foundations and responsive overflow."""

from __future__ import annotations

import json
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "artifacts" / "design-system-visual"
VIEWPORTS = (320, 768, 1440)
SCREENSHOT_WIDTHS = {320, 1440}


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, _format: str, *_args: object) -> None:
        pass


def collect_pages() -> list[str]:
    pages = ["index.html"]
    pages.extend(
        f"pages/{path.name}"
        for path in sorted((ROOT / "pages").glob("*.html"))
    )
    if len(pages) != 16:
        raise AssertionError(f"Expected 16 first-party pages, found {len(pages)}")
    return pages


def main() -> int:
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    handler = partial(QuietHandler, directory=str(ROOT))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_port}"
    results: list[dict[str, object]] = []
    failures: list[str] = []

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            try:
                for relative in collect_pages():
                    expected_page_id = (
                        "home" if relative == "index.html"
                        else Path(relative).stem
                    )
                    for width in VIEWPORTS:
                        page = browser.new_page(
                            viewport={"width": width, "height": 900},
                            color_scheme="dark",
                            reduced_motion="reduce",
                        )
                        page.set_default_timeout(12_000)
                        url = f"{base_url}/{relative}"
                        try:
                            response = page.goto(url, wait_until="domcontentloaded", timeout=20_000)
                            if response is None or not response.ok:
                                raise AssertionError(
                                    f"navigation failed: HTTP {response.status if response else 'no response'}"
                                )

                            page.wait_for_function(
                                "() => getComputedStyle(document.documentElement)"
                                ".getPropertyValue('--ui-canvas').trim() !== ''",
                                timeout=8_000,
                            )
                            metrics = page.evaluate(
                                """() => {
                                  const root = getComputedStyle(document.documentElement);
                                  const body = getComputedStyle(document.body);
                                  const sheets = Array.from(document.styleSheets);
                                  return {
                                    pageId: document.body.getAttribute('data-page'),
                                    canvas: root.getPropertyValue('--ui-canvas').trim(),
                                    font: body.fontFamily,
                                    viewportWidth: window.innerWidth,
                                    documentWidth: document.documentElement.scrollWidth,
                                    bodyWidth: document.body.scrollWidth,
                                    appCssLoaded: sheets.some(s => s.href && s.href.includes('/assets/app.css'))
                                  };
                                }"""
                            )
                            if metrics["pageId"] != expected_page_id:
                                raise AssertionError(
                                    f"data-page mismatch: expected {expected_page_id}, got {metrics['pageId']}"
                                )
                            if not metrics["canvas"]:
                                raise AssertionError("canonical canvas token is unavailable")
                            if "system-ui" not in str(metrics["font"]) and "Geist" not in str(metrics["font"]):
                                raise AssertionError(f"shared font stack is not active: {metrics['font']}")
                            if not metrics["appCssLoaded"]:
                                raise AssertionError("shared app.css was not loaded")
                            if (
                                int(metrics["documentWidth"]) > width + 2
                                or int(metrics["bodyWidth"]) > width + 2
                            ):
                                raise AssertionError(
                                    f"horizontal document overflow: document={metrics['documentWidth']}, "
                                    f"body={metrics['bodyWidth']}, viewport={width}"
                                )

                            result = {
                                "page": relative,
                                "viewport": width,
                                "pageId": metrics["pageId"],
                                "canvas": metrics["canvas"],
                                "font": metrics["font"],
                                "documentWidth": metrics["documentWidth"],
                            }
                            results.append(result)

                            if width in SCREENSHOT_WIDTHS:
                                page.screenshot(
                                    path=str(ARTIFACTS / f"{Path(relative).stem}-{width}.png"),
                                    full_page=True,
                                    animations="disabled",
                                )
                        except Exception as exc:  # preserve every page/viewport failure
                            failures.append(f"{relative} @ {width}px: {type(exc).__name__}: {exc}")
                        finally:
                            page.close()
            finally:
                browser.close()
    finally:
        server.shutdown()
        server.server_close()

    report = {
        "pages": len(collect_pages()),
        "viewports": list(VIEWPORTS),
        "checks": len(results),
        "failures": failures,
        "results": results,
    }
    (ARTIFACTS / "report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if failures:
        return 1
    print(f"Design system Chromium matrix: PASS ({len(results)} page/viewport checks)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
