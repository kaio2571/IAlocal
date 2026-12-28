from __future__ import annotations

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import threading

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    server = ThreadingHTTPServer(
        ("127.0.0.1", 0),
        partial(SimpleHTTPRequestHandler, directory=str(ROOT)),
    )
    server.daemon_threads = True
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(
                viewport={"width": 1280, "height": 900},
                java_script_enabled=False,
            )
            page = context.new_page()
            page.goto(
                f"http://127.0.0.1:{server.server_port}/pages/codehub.html",
                wait_until="load",
            )

            inspect_model = page.locator("#codehubInspectModel")
            inspect_prompt = page.locator("#codehubInspectPrompt")
            assert inspect_model.count() == 1, "CodeHub model selector must exist"
            assert inspect_prompt.count() == 1, "CodeHub inspection prompt must exist"

            # The project detail is intentionally hidden until a repository is
            # selected. Reveal it only in this isolated CSS test so the real
            # controls can be measured without changing production behavior.
            page.locator("#codehubEmptyState").evaluate("element => { element.hidden = true; }")
            page.locator("#codehubProjectDetail").evaluate("element => { element.hidden = false; }")

            model_typography = inspect_model.evaluate(
                """element => {
                  const style = getComputedStyle(element);
                  return {
                    fontSize: style.fontSize,
                    fontFamily: style.fontFamily,
                    bodyFontFamily: getComputedStyle(document.body).fontFamily
                  };
                }"""
            )
            assert model_typography["fontSize"] == "11px", model_typography
            assert model_typography["fontFamily"] == model_typography["bodyFontFamily"], model_typography

            tab_state = page.evaluate(
                """() => {
                  const focusables = [...document.querySelectorAll(
                    "a,button,input,select,textarea,[tabindex]"
                  )].filter(element =>
                    element.tabIndex >= 0 &&
                    !element.disabled &&
                    element.getClientRects().length > 0 &&
                    getComputedStyle(element).visibility !== "hidden"
                  );
                  const target = document.querySelector("#codehubInspectPrompt");
                  return {
                    focusables: focusables.map(element => ({
                      id: element.id,
                      tag: element.tagName,
                      tabIndex: element.tabIndex
                    })),
                    target: target ? {
                      tabIndex: target.tabIndex,
                      disabled: target.disabled,
                      rectCount: target.getClientRects().length,
                      visibility: getComputedStyle(target).visibility
                    } : null
                  };
                }"""
            )
            assert tab_state["target"] is not None, tab_state
            assert tab_state["target"]["tabIndex"] >= 0, tab_state
            assert not tab_state["target"]["disabled"], tab_state
            assert tab_state["target"]["rectCount"] > 0, tab_state

            active_trace = []
            reached = False
            max_tabs = max(80, len(tab_state["focusables"]) + 12)
            for _ in range(max_tabs):
                page.keyboard.press("Tab")
                active = page.evaluate(
                    """() => {
                      const element = document.activeElement;
                      return {
                        id: element && element.id || "",
                        tag: element && element.tagName || "",
                        className: element && typeof element.className === "string" ?
                          element.className : ""
                      };
                    }"""
                )
                active_trace.append(active)
                if active["id"] == "codehubInspectPrompt":
                    reached = True
                    break

            assert reached, {
                "message": "CodeHub inspection prompt is not reachable through keyboard Tab navigation",
                "target": tab_state["target"],
                "focusables": tab_state["focusables"],
                "activeTrace": active_trace[-25:],
            }

            focus_style = inspect_prompt.evaluate(
                """element => {
                  const style = getComputedStyle(element);
                  return {
                    matchesFocusVisible: element.matches(":focus-visible"),
                    outlineStyle: style.outlineStyle,
                    outlineWidth: style.outlineWidth,
                    outlineOffset: style.outlineOffset
                  };
                }"""
            )
            assert focus_style["matchesFocusVisible"], focus_style
            assert focus_style["outlineStyle"] == "solid", focus_style
            assert focus_style["outlineWidth"] == "2px", focus_style
            assert focus_style["outlineOffset"] == "2px", focus_style

            context.close()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        server_thread.join(timeout=2)

    print("CodeHub CSS Chromium checks passed: inherited font, 11px control size, keyboard Tab and focus ring.")


if __name__ == "__main__":
    main()
