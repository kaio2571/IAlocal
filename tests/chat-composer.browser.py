#!/usr/bin/env python3
"""Chromium smoke tests for the real IAlocal chat composer at desktop and mobile viewports."""

from __future__ import annotations

import json
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
VIEWPORTS = (1440, 1280, 1201, 1151, 1150, 1024, 781, 720, 560, 390, 320)


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, _format: str, *_args: Any) -> None:
        return


def fulfill_external_assets(route: Any) -> None:
    """Keep the UI test deterministic: third-party rendering libraries are not under test."""
    content_type = "text/css" if route.request.url.lower().split("?", 1)[0].endswith(".css") else "application/javascript"
    route.fulfill(status=200, content_type=content_type, body="/* external dependency omitted in local UI smoke test */")


def measure_composer(page: Any, width: int) -> dict[str, Any]:
    page.set_viewport_size({"width": width, "height": 900})
    metrics = page.evaluate(
        """() => {
          const rect = selector => {
            const node = document.querySelector(selector);
            if (!node) throw new Error("Missing composer element: " + selector);
            const r = node.getBoundingClientRect();
            return {x:r.x, y:r.y, right:r.right, bottom:r.bottom, width:r.width, height:r.height};
          };
          const composer = document.querySelector(".chat-composer");
          return {
            viewportWidth: window.innerWidth,
            documentScrollWidth: document.documentElement.scrollWidth,
            composer: rect(".chat-composer"),
            composerClientWidth: composer.clientWidth,
            composerScrollWidth: composer.scrollWidth,
            primary: rect(".chat-composer-primary-tools"),
            response: rect(".chat-composer-response-tools"),
            model: rect("#chatModelPickerButton"),
            attachment: rect("#chatAttachmentButton"),
            think: rect("#chatThinkToggle"),
            voice: rect("#chatAutoSpeakToggle"),
            send: rect("#chatSendButton")
          };
        }"""
    )

    assert metrics["composerScrollWidth"] <= metrics["composerClientWidth"], (
        f"Composer overflows at {width}px: {metrics}"
    )
    assert metrics["documentScrollWidth"] <= width, (
        f"Page has horizontal overflow at {width}px: {metrics}"
    )

    if width > 1150:
        assert abs(metrics["primary"]["y"] - metrics["response"]["y"]) <= 2, (
            f"Desktop groups should share one toolbar row at {width}px: {metrics}"
        )
        assert metrics["response"]["x"] >= metrics["primary"]["right"] - 1, (
            f"Desktop toolbar groups overlap at {width}px: {metrics}"
        )
    else:
        assert metrics["response"]["y"] >= metrics["primary"]["bottom"] - 1, (
            f"Constrained-width toolbar groups should stack at {width}px: {metrics}"
        )

    inner_right = metrics["composer"]["right"]
    for name in ("model", "attachment", "think", "voice", "send"):
        assert metrics[name]["x"] >= metrics["composer"]["x"] - 1, (
            f"{name} escapes composer left edge at {width}px: {metrics}"
        )
        assert metrics[name]["right"] <= inner_right + 1, (
            f"{name} escapes composer right edge at {width}px: {metrics}"
        )

    boxes = [metrics[name] for name in ("think", "voice", "send")]
    for index, current in enumerate(boxes):
        for other in boxes[index + 1 :]:
            overlaps = (
                current["x"] < other["right"]
                and current["right"] > other["x"]
                and current["y"] < other["bottom"]
                and current["bottom"] > other["y"]
            )
            assert not overlaps, f"Response controls overlap at {width}px: {metrics}"

    return metrics


def main() -> int:
    artifacts = ROOT / "artifacts"
    artifacts.mkdir(exist_ok=True)

    handler = partial(QuietHandler, directory=str(ROOT))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_address[1]}"

    results: list[dict[str, Any]] = []
    page_errors: list[str] = []
    local_asset_status: dict[str, int] = {}

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(
                viewport={"width": 1440, "height": 900},
                device_scale_factor=1,
                reduced_motion="reduce",
            )
            context.add_init_script(
                "try { localStorage.clear(); sessionStorage.clear(); } catch (_) {}"
            )
            page = context.new_page()
            page.route("https://cdn.jsdelivr.net/**", fulfill_external_assets)
            page.on("pageerror", lambda error: page_errors.append(str(error)))
            page.on(
                "response",
                lambda response: local_asset_status.update(
                    {response.url.split("/")[-1].split("?", 1)[0]: response.status}
                    if "/assets/app." in response.url
                    else {}
                ),
            )

            response = page.goto(f"{base_url}/pages/chat.html", wait_until="domcontentloaded", timeout=30000)
            assert response and response.status == 200, "Chat page failed to load"
            page.locator(".chat-composer-primary-tools").wait_for(state="visible", timeout=10000)
            page.locator(".chat-composer-response-tools").wait_for(state="visible", timeout=10000)
            page.locator("#chatThinkToggle").wait_for(state="visible", timeout=10000)

            for width in VIEWPORTS:
                metrics = measure_composer(page, width)
                results.append(metrics)
                page.screenshot(
                    path=str(artifacts / f"chat-composer-{width}.png"),
                    full_page=True,
                    animations="disabled",
                )

            # Verify actual client-side state changes without requiring an installed Agent.
            page.set_viewport_size({"width": 1440, "height": 900})
            think = page.locator("#chatThinkToggle")
            assert think.get_attribute("aria-pressed") == "false"
            think.click()
            assert think.get_attribute("aria-pressed") == "true", "Think did not activate"
            assert "is-active" in (think.get_attribute("class") or ""), "Think active styling did not update"
            think.click()
            assert think.get_attribute("aria-pressed") == "false", "Think did not deactivate"

            model_button = page.locator("#chatModelPickerButton")
            model_button.click()
            assert model_button.get_attribute("aria-expanded") == "true", "Model picker did not open"
            assert not page.locator("#chatModelPickerPanel").is_hidden(), "Model picker panel stayed hidden"
            page.keyboard.press("Escape")
            assert model_button.get_attribute("aria-expanded") == "false", "Escape did not close model picker"
            assert model_button.evaluate("(node) => document.activeElement === node"), (
                "Closing the model picker must restore focus to its trigger"
            )

            assert "Voz desligada" in page.locator("#chatAutoSpeakToggle").inner_text()
            assert page.locator("#chatAutoSpeakToggle").get_attribute("aria-pressed") == "false"

            assert local_asset_status.get("app.css") == 200, f"Chat stylesheet did not load: {local_asset_status}"
            assert local_asset_status.get("app.js") == 200, f"Chat application script did not load: {local_asset_status}"
            assert not page_errors, f"Uncaught browser errors: {page_errors}"

            print(
                json.dumps(
                    {
                        "result": "PASS",
                        "browser": "Chromium",
                        "viewports": list(VIEWPORTS),
                        "think_toggle": "PASS",
                        "model_picker_escape_and_focus_restore": "PASS",
                        "local_assets": local_asset_status,
                        "page_errors": page_errors,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
