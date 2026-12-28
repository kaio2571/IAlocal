from __future__ import annotations

from pathlib import Path

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
CODEHUB_URL = (ROOT / "pages" / "codehub.html").as_uri()


def main() -> None:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={"width": 1280, "height": 900},
            java_script_enabled=False,
        )
        page = context.new_page()
        page.goto(CODEHUB_URL, wait_until="load")

        inspect_model = page.locator("#codehubInspectModel")
        inspect_prompt = page.locator("#codehubInspectPrompt")
        assert inspect_model.count() == 1, "CodeHub model selector must exist"
        assert inspect_prompt.count() == 1, "CodeHub inspection prompt must exist"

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

        for _ in range(80):
            page.keyboard.press("Tab")
            if page.evaluate("document.activeElement && document.activeElement.id") == "codehubInspectPrompt":
                break
        else:
            raise AssertionError("CodeHub inspection prompt is not reachable through keyboard Tab navigation")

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

    print("CodeHub CSS Chromium checks passed: inherited font, 11px control size, keyboard focus ring.")


if __name__ == "__main__":
    main()
