#!/usr/bin/env python3
"""Chromium smoke tests for the real IAlocal chat composer at desktop and mobile viewports."""

from __future__ import annotations

import base64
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
            runtimePreviewOpen: document.querySelector("#chatRuntimeDock")?.hidden === false,
            primary: rect(".chat-composer-primary-tools"),
            response: rect(".chat-composer-response-tools"),
            selection: rect(".chat-model-selection-tools"),
            model: rect("#chatModelPickerButton"),
            imageTools: rect(".chat-image-model-tools"),
            imageModel: rect(".chat-image-model-picker"),
            imageStrength: rect(".chat-image-edit-strength-picker"),
            imageStudio: rect(".chat-image-studio-link"),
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

    if width > 1150 and not metrics["runtimePreviewOpen"]:
        assert abs(metrics["primary"]["y"] - metrics["response"]["y"]) <= 4, (
            f"Desktop groups should share one toolbar row when preview is closed at {width}px: {metrics}"
        )
        assert metrics["response"]["x"] >= metrics["primary"]["right"] - 1, (
            f"Desktop toolbar groups overlap at {width}px: {metrics}"
        )
    else:
        assert metrics["response"]["y"] >= metrics["primary"]["bottom"] - 1, (
            f"Constrained-width toolbar groups should stack at {width}px: {metrics}"
        )

    inner_right = metrics["composer"]["right"]
    for name in (
        "model", "imageTools", "imageModel", "imageStrength", "imageStudio",
        "attachment", "think", "voice", "send",
    ):
        assert metrics[name]["x"] >= metrics["composer"]["x"] - 1, (
            f"{name} escapes composer left edge at {width}px: {metrics}"
        )
        assert metrics[name]["right"] <= inner_right + 1, (
            f"{name} escapes composer right edge at {width}px: {metrics}"
        )

    assert metrics["imageTools"]["x"] >= metrics["selection"]["x"] - 1
    assert metrics["imageTools"]["right"] <= metrics["selection"]["right"] + 1
    for name in ("imageModel", "imageStrength", "imageStudio"):
        assert metrics[name]["x"] >= metrics["imageTools"]["x"] - 1, (
            f"{name} escapes image controls left edge at {width}px: {metrics}"
        )
        assert metrics[name]["right"] <= metrics["imageTools"]["right"] + 1, (
            f"{name} escapes image controls right edge at {width}px: {metrics}"
        )

    if metrics["runtimePreviewOpen"]:
        assert metrics["imageTools"]["y"] >= metrics["model"]["bottom"] - 1, (
            f"Image settings must move below the conversation model selector in the narrow preview column at {width}px: {metrics}"
        )
        assert metrics["attachment"]["y"] >= metrics["selection"]["bottom"] - 1, (
            f"Attachment control must sit below the model and image settings rather than competing for the same row at {width}px: {metrics}"
        )

    boxes = [metrics[name] for name in (
        "model", "imageModel", "imageStrength", "imageStudio", "attachment",
        "think", "voice", "send",
    )]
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
    console_warnings: list[str] = []
    local_asset_status: dict[str, int] = {}

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(
                viewport={"width": 1440, "height": 900},
                device_scale_factor=1,
                reduced_motion="reduce",
            )
            context.add_init_script("""(() => {
              // A deterministic minimal Markdown renderer keeps this test offline while
              // still exercising the real Chat fence renderer and code-download decorator.
              window.markdownit = (options = {}) => {
                const parser = {
                  renderer: { rules: {} },
                  disable() {},
                  render(source) {
                    const value = String(source || "");
                    const match = /```([A-Za-z0-9_+-]*)\\r?\\n([\\s\\S]*?)```/.exec(value);
                    if (!match) return "<p>" + value.replace(/&/g, "&amp;").replace(/</g, "&lt;") + "</p>";
                    const token = {info:match[1] || "",content:match[2] + "\\n"};
                    const fence = parser.renderer.rules.fence;
                    if (typeof fence !== "function") throw new Error("Chat Markdown fence renderer was not registered");
                    return fence([token],0,{highlight:options.highlight});
                  }
                };
                return parser;
              };
              try {
                localStorage.clear();
                sessionStorage.clear();
                const now = Date.now();
                localStorage.setItem("ialocal.chat.history.v1", JSON.stringify({
                  version: 1,
                  activeId: "immersive-fixture",
                  model: "qwen3:4b",
                  conversations: [{
                    id: "immersive-fixture",
                    title: "Teste do modo facial",
                    createdAt: now,
                    updatedAt: now,
                    model: "qwen3:4b",
                    messages: [
                      {role: "user", content: "Quero conversar com o rosto."},
                      {
                        role: "assistant",
                        content: "Floresta original gerada no Chat.",
                        model: "stable-diffusion.cpp · Vulkan · SD 1.x",
                        image: {filename:"sdcpp_job_19ab_00000001_0.png",subfolder:"sdcpp",type:"output"}
                      },
                      {role: "user", content: "Mostre a nova resposta."},
                      {
                        role: "assistant",
                        content: "Esta resposta pertence ao histórico normal do Chat.\\n\\n```python\\nprint('renderização segura')\\n```",
                        model: "qwen3:4b",
                        activity: [{label:"Consulta concluída",detail:"Modelo local respondeu",kind:"done"}],
                        thinking: "Resumo de raciocínio de teste."
                      }
                    ],
                    attachments: []
                  }]
                }));
              } catch (_) {}
            })();""")
            page = context.new_page()
            page.route("https://cdn.jsdelivr.net/**", fulfill_external_assets)

            avatar_store_module = """
            export const AvatarStore = {
              async getSettings() {
                return {enabled:true,followCursor:true,voiceSync:true,aiControl:true,scale:1,gazeSensitivity:1,mouthGain:1.25,frameRate:30};
              },
              async migrateLegacySource() { return {migrated:false}; },
              async getModel() { return new Blob([new Uint8Array(2048)]); },
              async getMetadata() { return {name:"chromium-avatar-fixture"}; }
            };
            """
            avatar_renderer_module = """
            export class AvatarRenderer {
              constructor(canvas, options={}) {
                this.canvas=canvas;this.fpsLimit=options.fpsLimit||30;this.loaded=false;this.visible=false;
                this.availableMorphChannels=new Set(["jawopen","eyelookupleft"]);
              }
              async load() { this.loaded=true;this.resize();return {morphChannelCount:2,morphMeshCount:1}; }
              setVisible(value) { this.visible=Boolean(value); }
              resize() {
                const rect=this.canvas.getBoundingClientRect();
                this.canvas.width=Math.max(1,Math.round(rect.width));
                this.canvas.height=Math.max(1,Math.round(rect.height));
              }
              setZoom(value) { this.zoom=value; }
              setPose(value) { this.pose=value; }
              setGaze(x,y) { this.gaze={x,y}; }
              getPoseDiagnostics() {
                return {loaded:this.loaded,morphMeshCount:1,morphChannelCount:2,invalidPoseTargetCount:0,
                  nonFiniteInfluenceCount:0,outOfRangeInfluenceCount:0,poseLagCount:0,activeInfluenceCount:0};
              }
            }
            """
            page.route("**/assets/avatar/avatar-store.mjs*", lambda route: route.fulfill(
                status=200,content_type="application/javascript",body=avatar_store_module
            ))
            page.route("**/assets/avatar/avatar-renderer.mjs*", lambda route: route.fulfill(
                status=200,content_type="application/javascript",body=avatar_renderer_module
            ))

            image_view_requests: list[str] = []
            one_pixel_png = base64.b64decode(
                "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/pYQAAAAASUVORK5CYII="
            )
            def serve_generated_image(route: Any) -> None:
                image_view_requests.append(route.request.url)
                route.fulfill(status=200,content_type="image/png",headers={"Access-Control-Allow-Origin":"*"},body=one_pixel_png)
            page.route("http://127.0.0.1:47653/v1/images/view?*",serve_generated_image)

            avatar_stream_requests: list[dict[str, Any]] = []
            def capture_avatar_control_request(route: Any) -> None:
                try:
                    payload = json.loads(route.request.post_data or "{}")
                    avatar_stream_requests.append(payload)
                except Exception:
                    avatar_stream_requests.append({})
                route.fulfill(status=204, body="")
            page.route("http://127.0.0.1:47653/v1/chat/stream", capture_avatar_control_request)
            page.on("pageerror", lambda error: page_errors.append(str(error)))
            page.on(
                "console",
                lambda message: console_warnings.append(f"{message.type}: {message.text}")
                if message.type in ("warning", "error")
                else None,
            )
            page.on(
                "response",
                lambda response: local_asset_status.update(
                    {response.url.split("/")[-1].split("?", 1)[0]: response.status}
                    if "/assets/app." in response.url or response.url.endswith("/favicon.svg")
                    else {}
                ),
            )

            resource_telemetry = {
                "schema_version": 1,
                "generated_at": "2026-12-14T19:00:00+00:00",
                "cpu": {"usage_percent": 10.0, "logical_threads": 12, "name": "Test CPU"},
                "memory": {"usage_percent": 43.0, "total_bytes": 16 * 1024**3, "used_bytes": 7 * 1024**3},
                "gpu": {"vendor": "AMD", "utilization_percent": 5.0, "temperature_celsius": 51.0},
                "fan": {"rpm": 1800, "max_rpm": 2400},
                "scope": "local-read-only",
            }
            def serve_resource_telemetry(route: Any) -> None:
                headers = {
                    "Access-Control-Allow-Origin": "*",
                    "Access-Control-Allow-Headers": "*",
                    "Access-Control-Allow-Methods": "GET, OPTIONS",
                    "Access-Control-Allow-Private-Network": "true",
                }
                if route.request.method == "OPTIONS":
                    route.fulfill(status=204, headers=headers)
                else:
                    route.fulfill(
                        status=200,
                        content_type="application/json",
                        headers=headers,
                        body=json.dumps(resource_telemetry),
                    )
            page.route("http://127.0.0.1:47653/v1/telemetry/resources", serve_resource_telemetry)

            response = page.goto(f"{base_url}/pages/chat.html", wait_until="domcontentloaded", timeout=30000)
            assert response and response.status == 200, "Chat page failed to load"
            page.locator(".chat-composer-primary-tools").wait_for(state="visible", timeout=10000)
            page.locator(".chat-composer-response-tools").wait_for(state="visible", timeout=10000)
            page.locator("#chatThinkToggle").wait_for(state="visible", timeout=10000)
            page.locator("#ialocalResourceMonitor").wait_for(state="visible", timeout=10000)
            page.wait_for_function(
                "document.querySelector('#ialocalResourceMonitor')?.dataset.state === 'online'",
                timeout=5000,
            )
            compact_fan_layout = page.locator("[data-resource-fan-compact]").evaluate("""host => {
              const gauge=host.querySelector("[data-resource-fan-gauge]");
              const ring=gauge.querySelector("[data-resource-fan-ring]");
              const hostBox=host.getBoundingClientRect();
              const gaugeBox=gauge.getBoundingClientRect();
              const dockBox=host.closest("#ialocalResourceMonitor").getBoundingClientRect();
              return {
                visible:getComputedStyle(host).visibility === "visible" && Number(getComputedStyle(host).opacity) > 0.9,
                centerDelta:Math.abs((gaugeBox.left+gaugeBox.right)/2-(dockBox.left+dockBox.right)/2),
                gapAboveDock:dockBox.top-gaugeBox.bottom,
                rpm:gauge.querySelector("[data-resource-fan-rpm]").textContent.trim(),
                percentage:gauge.querySelector("[data-resource-fan-percent]").textContent.trim(),
                iconSize:parseFloat(getComputedStyle(gauge.querySelector(".resource-monitor-fan-icon")).width),
                rpmFontSize:parseFloat(getComputedStyle(gauge.querySelector("[data-resource-fan-rpm]")).fontSize),
                percentageFontSize:parseFloat(getComputedStyle(gauge.querySelector("[data-resource-fan-percent]")).fontSize),
                dashoffset:Number(ring.getAttribute("stroke-dashoffset")),
                circumference:Number(ring.getAttribute("stroke-dasharray")),
                gaugeWidth:gaugeBox.width,
              };
            }""")
            assert compact_fan_layout["visible"], f"Collapsed fan gauge must remain visible: {compact_fan_layout}"
            assert compact_fan_layout["centerDelta"] <= 1, f"Collapsed fan gauge must be centered over the dock: {compact_fan_layout}"
            assert compact_fan_layout["gaugeWidth"] >= 160, f"Collapsed fan gauge must retain the same visual scale as the expanded gauge: {compact_fan_layout}"
            assert compact_fan_layout["iconSize"] >= 25, f"Collapsed fan icon must be visibly enlarged: {compact_fan_layout}"
            assert compact_fan_layout["rpmFontSize"] >= 12, f"Collapsed fan RPM font must be legible: {compact_fan_layout}"
            assert compact_fan_layout["percentageFontSize"] >= 9.5, f"Collapsed fan percentage font must be legible: {compact_fan_layout}"
            assert 8 <= compact_fan_layout["gapAboveDock"] <= 14, f"Collapsed fan gauge must sit above the dock on the Y axis: {compact_fan_layout}"
            assert compact_fan_layout["rpm"] == "1.800 RPM" and compact_fan_layout["percentage"] == "75% do teto", (
                f"Collapsed fan gauge must mirror the live RPM and ceiling percentage: {compact_fan_layout}"
            )
            assert abs(compact_fan_layout["dashoffset"]-compact_fan_layout["circumference"]*0.25) <= 0.1, (
                f"Collapsed fan gauge ring must mirror the expanded 75% value: {compact_fan_layout}"
            )
            resource_cards = page.locator(".resource-monitor-card").evaluate_all("""cards => cards.map(card => {
              const icon=card.querySelector(".resource-monitor-card-icon");
              const name=card.querySelector(".resource-monitor-card-heading strong");
              const value=card.querySelector("[data-resource-detail]");
              return {
                key:card.dataset.resourceCard,
                icon:icon.textContent.trim(),
                name:name.textContent.trim(),
                value:value.textContent.trim(),
                iconColor:getComputedStyle(icon).color,
                valueColor:getComputedStyle(value).color,
                childCount:card.querySelector(".resource-monitor-card-heading").children.length,
                extraDetails:card.querySelectorAll("small,p,.resource-monitor-track,[data-resource-meta]").length,
              };
            })""")
            assert [card["key"] for card in resource_cards] == ["cpu", "gpu", "memory", "temperature"], (
                f"Resource cards must have the four expected metrics: {resource_cards}"
            )
            expected_metric_cards = [
                ("CPU", "10%", "rgb(114, 170, 255)"),
                ("GPU", "5%", "rgb(182, 153, 255)"),
                ("RAM", "43%", "rgb(98, 213, 162)"),
                ("TEMP. GPU", "51°C", "rgb(255, 173, 102)"),
            ]
            for card, (name, value, accent) in zip(resource_cards, expected_metric_cards):
                assert card["name"] == name and card["value"] == value, (
                    f"Resource card must show only its short label and current value: {card}"
                )
                assert card["iconColor"] == accent and card["valueColor"] == accent, (
                    f"Resource card icon and value must share their individual accent: {card}"
                )
                assert card["childCount"] == 3 and card["extraDetails"] == 0, (
                    f"Resource card must contain only icon, name and value: {card}"
                )
            monitor_style = page.locator("#ialocalResourceMonitor").evaluate("""dock => {
              const dockStyle=getComputedStyle(dock);
              const cardStyle=getComputedStyle(dock.querySelector(".resource-monitor-card"));
              const contentStyle=getComputedStyle(dock.querySelector(".resource-monitor-content"));
              return {
                visibleClass:dock.classList.contains("is-visible"),
                dockBackground:dockStyle.backgroundColor,
                dockBackdrop:dockStyle.backdropFilter,
                dockShadow:dockStyle.boxShadow,
                cardBackground:cardStyle.backgroundColor,
                cardShadow:cardStyle.boxShadow,
                contentTransitions:contentStyle.transitionProperty,
              };
            }""")
            assert monitor_style["visibleClass"], f"Resource monitor must fade in after mounting: {monitor_style}"
            assert monitor_style["dockBackground"] == "rgb(11, 11, 11)", f"Resource monitor must use a solid black surface: {monitor_style}"
            assert monitor_style["dockBackdrop"] == "none", f"Resource monitor must not use glass blur: {monitor_style}"
            assert monitor_style["dockShadow"] == "none" and monitor_style["cardShadow"] == "none", (
                f"Resource monitor and cards must be free of glow shadows: {monitor_style}"
            )
            assert monitor_style["cardBackground"] == "rgb(16, 16, 16)", f"Resource cards must use a flat monochrome surface: {monitor_style}"
            assert "opacity" in monitor_style["contentTransitions"].split(", "), (
                f"Resource details must transition opacity on expand and collapse: {monitor_style}"
            )
            page.wait_for_function(
                "document.querySelector('#ialocalResourceMonitor')?.dataset.placement === 'side'",
                timeout=5000,
            )
            page.locator("#resourceMonitorToggle").click()
            page.wait_for_function(
                "getComputedStyle(document.querySelector('[data-resource-fan-compact]')).visibility === 'hidden'",
                timeout=3000,
            )
            fan_gauge_layout = page.locator(".resource-monitor-content [data-resource-fan-gauge]").evaluate("""gauge => {
              const panel=gauge.closest(".resource-monitor-fan-panel");
              const ring=gauge.querySelector("[data-resource-fan-ring]");
              return {
                gaugeWidth:gauge.getBoundingClientRect().width,
                contentWidth:panel.clientWidth,
                rpm:gauge.querySelector("[data-resource-fan-rpm]").textContent.trim(),
                percentage:gauge.querySelector("[data-resource-fan-percent]").textContent.trim(),
                dashoffset:Number(ring.getAttribute("stroke-dashoffset")),
                circumference:Number(ring.getAttribute("stroke-dasharray")),
              };
            }""")
            assert abs(fan_gauge_layout["gaugeWidth"]/fan_gauge_layout["contentWidth"]-0.5) <= 0.01, (
                f"GPU fan gauge must use 50% of the resource popup's content width: {fan_gauge_layout}"
            )
            assert fan_gauge_layout["rpm"] == "1.800 RPM", f"Fan gauge must show live RPM: {fan_gauge_layout}"
            assert fan_gauge_layout["percentage"] == "75% do teto", f"Fan gauge must compare RPM with the saved ceiling: {fan_gauge_layout}"
            assert abs(fan_gauge_layout["dashoffset"]-fan_gauge_layout["circumference"]*0.25) <= 0.1, (
                f"Fan progress ring must represent 75% of the selected RPM ceiling: {fan_gauge_layout}"
            )
            close_glyph_layout = page.locator(".resource-monitor-close-mark").evaluate("""glyph => {
              const glyphBox=glyph.getBoundingClientRect();
              const toggle=glyph.closest("#resourceMonitorToggle");
              const buttonBox=toggle.getBoundingClientRect();
              const dockBox=glyph.closest("#ialocalResourceMonitor").getBoundingClientRect();
              return {
                centerX: Math.abs((glyphBox.left+glyphBox.right)/2-(buttonBox.left+buttonBox.right)/2),
                centerY: Math.abs((glyphBox.top+glyphBox.bottom)/2-(buttonBox.top+buttonBox.bottom)/2),
                widthDelta: Math.abs(glyphBox.width-toggle.clientWidth),
                heightDelta: Math.abs(glyphBox.height-toggle.clientHeight),
                rightGap: window.innerWidth-dockBox.right,
                bottomGap: window.innerHeight-dockBox.bottom,
              };
            }""")
            assert close_glyph_layout["centerX"] <= 1 and close_glyph_layout["centerY"] <= 1, (
                f"Expanded close glyph must be centered inside its toggle: {close_glyph_layout}"
            )
            assert close_glyph_layout["widthDelta"] <= 1 and close_glyph_layout["heightDelta"] <= 1, (
                f"Expanded close glyph must fill the toggle content box: {close_glyph_layout}"
            )
            assert 0 <= close_glyph_layout["rightGap"] <= 30 and 0 <= close_glyph_layout["bottomGap"] <= 24, (
                f"Chat monitor must be anchored to the bottom-right corner: {close_glyph_layout}"
            )
            page.locator("#resourceMonitorToggle").click()
            page.wait_for_function(
                "getComputedStyle(document.querySelector('[data-resource-fan-compact]')).visibility === 'visible'",
                timeout=3000,
            )

            # A real fenced code block must be wrapped without moving an ancestor into itself.
            code_artifact = page.locator(".chat-code-artifact")
            assert code_artifact.count() == 1, "the assistant code block must have one downloadable artifact wrapper"
            assert code_artifact.locator(".chat-code-download").count() == 1, "the code artifact must expose one download action"
            assert code_artifact.locator("details.chat-code-preview > summary").count() == 1
            assert code_artifact.locator("details.chat-code-preview > pre > code").count() == 1, (
                "the <pre> element must remain a descendant of its own preview, not an ancestor of the wrapper"
            )

            assert code_artifact.locator(".chat-code-file-kind").count() == 1, (
                "each Markdown file card must show its extension badge"
            )
            assert code_artifact.locator(".chat-code-file-language").count() == 1, (
                "each Markdown file card must show language and line-count metadata"
            )
            assert code_artifact.locator(".chat-code-actions .chat-code-action-download svg.chat-code-action-icon-svg").count() == 1, (
                "the download action must contain exactly one official Lucide SVG icon"
            )
            assert code_artifact.locator(".chat-code-actions .chat-code-action").count() == 1, (
                "a non-HTML code card must group its download action in the aligned action area"
            )
            card_layouts = []
            for width in (1128, 390, 320):
                page.set_viewport_size({"width": width, "height": 900})
                layout = code_artifact.evaluate("""card => {
                  const toolbar=card.querySelector(".chat-code-toolbar");
                  const meta=card.querySelector(".chat-code-file-meta");
                  const actions=card.querySelector(".chat-code-actions");
                  const buttons=[...card.querySelectorAll(".chat-code-action")];
                  const rect=element=>{const r=element.getBoundingClientRect();return {x:r.x,right:r.right,y:r.y,bottom:r.bottom,width:r.width,height:r.height}};
                  return {
                    cardWidth:card.getBoundingClientRect().width,
                    cardScrollWidth:card.scrollWidth,
                    toolbar:rect(toolbar),
                    meta:rect(meta),
                    actions:rect(actions),
                    buttons:buttons.map(rect)
                  };
                }""")
                assert layout["cardScrollWidth"] <= layout["cardWidth"] + 1, (
                    f"File card must not overflow its available width at {width}px: {layout}"
                )
                assert len(layout["buttons"]) == 1 and layout["buttons"][0]["width"] > 0, (
                    f"File action must remain visible at {width}px: {layout}"
                )
                if width == 1128:
                    assert abs(layout["meta"]["y"]-layout["actions"]["y"]) <= 3, (
                        f"Desktop file metadata and actions must share one aligned row: {layout}"
                    )
                else:
                    assert layout["actions"]["y"] >= layout["meta"]["bottom"]-1, (
                        f"Compact file actions must wrap below metadata without overlap: {layout}"
                    )
                card_layouts.append({"viewport":width,**layout})
            results.append({"chat_code_card_layouts":card_layouts})
            page.set_viewport_size({"width":1440,"height":900})

            baseline_composer = measure_composer(page, 1440)
            assert not baseline_composer["runtimePreviewOpen"], (
                f"The default composer layout must be measured with the preview closed: {baseline_composer}"
            )
            results.append({**baseline_composer, "layout": "preview-closed"})

            # Markdown HTML artifacts must open the existing isolated runtime preview,
            # including sibling CSS and JavaScript fences from the same response.
            markdown_html_preview = page.evaluate(r"""async () => {
              const {attachChatCodeDownloads}=await import("../assets/js/chat/code-artifacts.js");
              const host=document.createElement("div");
              host.id="markdown-html-preview-fixture";
              document.querySelector("#chatMessages").appendChild(host);
              const sources=[
                {
                  info:'html filename="calculadora.html"',
                  content:'<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>Preview calculadora</title><link rel="stylesheet" href="styles.css"></head><body><main id="app">Calculadora local</main><script src="app.js"></script></body></html>'
                },
                {info:'css filename="styles.css"',content:'body{background:rgb(1,2,3)}'},
                {info:'javascript filename="app.js"',content:'window.__previewLoaded=true;'}
              ];
              for(const item of sources){
                const pre=document.createElement("pre");
                const code=document.createElement("code");
                code.className="language-"+item.info.split(/\s+/)[0];
                code.setAttribute("data-chat-code-info",item.info);
                code.textContent=item.content;
                pre.appendChild(code);
                host.appendChild(pre);
              }
              attachChatCodeDownloads(host);
              const previewButton=host.querySelector(".chat-generated-file-select");
              if(!previewButton)throw new Error("HTML code block did not receive a preview action");
              const previewIconCount=previewButton.querySelectorAll("svg.chat-code-action-icon-svg").length;
              const previewLabel=previewButton.textContent.trim();
              const previewBeforeContent=getComputedStyle(previewButton,"::before").content;
              const downloadIconCounts=[...host.querySelectorAll(".chat-code-action-download")].map(button=>button.querySelectorAll("svg.chat-code-action-icon-svg").length);
              previewButton.click();
              const dock=document.getElementById("chatRuntimeDock");
              const frame=document.getElementById("runtimeFrame");
              const source=frame?.getAttribute("srcdoc")||"";
              return {
                previewActionCount:host.querySelectorAll(".chat-generated-file-select").length,
                previewIconCount,
                previewLabel,
                previewBeforeContent,
                downloadIconCounts,
                dockVisible:Boolean(dock&&!dock.hidden),
                selectedFilename:document.getElementById("runtimeFileName")?.textContent||"",
                frameVisible:Boolean(frame&&!frame.hidden),
                sandbox:frame?.getAttribute("sandbox")||"",
                htmlLoaded:source.includes("Preview calculadora")&&source.includes("Calculadora local"),
                cssInlined:source.includes("body{background:rgb(1,2,3)}"),
                javascriptInlined:source.includes("window.__previewLoaded=true;")
              };
            }""")
            assert markdown_html_preview["previewIconCount"] == 1 and markdown_html_preview["previewLabel"] == "Visualizar", (
                f"The Visualizar button must contain exactly one Lucide eye icon and no duplicate glyph: {markdown_html_preview}"
            )
            assert markdown_html_preview["previewBeforeContent"] == "none", (
                f"The Visualizar button must not inherit a pseudo-element arrow: {markdown_html_preview}"
            )
            assert markdown_html_preview["downloadIconCounts"] == [1, 1, 1], (
                f"Each file download action must contain exactly one Lucide download icon: {markdown_html_preview}"
            )
            assert markdown_html_preview["previewActionCount"] == 1, (
                f"Only the HTML fence should expose a visual preview action: {markdown_html_preview}"
            )
            assert markdown_html_preview["dockVisible"] and markdown_html_preview["frameVisible"], (
                f"Clicking Visualizar must open the runtime dock and iframe: {markdown_html_preview}"
            )
            assert markdown_html_preview["selectedFilename"] == "calculadora.html", (
                f"The selected HTML filename must appear in the runtime dock: {markdown_html_preview}"
            )
            assert markdown_html_preview["sandbox"] == "allow-scripts", (
                f"The HTML preview must retain the isolated iframe sandbox: {markdown_html_preview}"
            )
            assert markdown_html_preview["htmlLoaded"] and markdown_html_preview["cssInlined"] and markdown_html_preview["javascriptInlined"], (
                f"The preview must assemble HTML and sibling CSS/JS locally: {markdown_html_preview}"
            )

            for width in VIEWPORTS:
                metrics = measure_composer(page, width)
                results.append(metrics)
                page.screenshot(
                    path=str(artifacts / f"chat-composer-{width}.png"),
                    full_page=True,
                    animations="disabled",
                )

            for width in VIEWPORTS:
                page.set_viewport_size({"width": width, "height": 900})
                page.wait_for_function("""() => {
                  const dock=document.querySelector("#ialocalResourceMonitor");
                  return dock && dock.dataset.placement === (innerWidth >= 1240 ? "side" : "center");
                }""", timeout=5000)
                compact_type = page.locator("[data-resource-fan-compact]").evaluate("""host => {
                  const gauge=host.querySelector("[data-resource-fan-gauge]");
                  const dock=host.closest("#ialocalResourceMonitor");
                  const dockRect=dock.getBoundingClientRect();
                  const composerRect=document.querySelector("#chatForm").getBoundingClientRect();
                  const style=getComputedStyle(host);
                  return {
                    visible:style.visibility === "visible" && Number(style.opacity) > 0.9,
                    visibility:style.visibility,
                    display:style.display,
                    placement:dock.dataset.placement,
                    dockBottom:dockRect.bottom,
                    composerTop:composerRect.top,
                    iconSize:parseFloat(getComputedStyle(gauge.querySelector(".resource-monitor-fan-icon")).width),
                    rpmFontSize:parseFloat(getComputedStyle(gauge.querySelector("[data-resource-fan-rpm]")).fontSize),
                    percentageFontSize:parseFloat(getComputedStyle(gauge.querySelector("[data-resource-fan-percent]")).fontSize),
                  };
                }""")
                expected_visible = width >= 1240
                assert compact_type["visible"] is expected_visible, (
                    f"Compact fan preview must adapt to {width}px: {compact_type}"
                )
                if expected_visible:
                    assert compact_type["iconSize"] >= 22 and compact_type["rpmFontSize"] >= 11, (
                        f"Desktop compact fan preview must remain legible at the current browser scale: {compact_type}"
                    )
                else:
                    assert compact_type["visibility"] == "hidden" and compact_type["display"] != "none", (
                        f"Compact fan preview must retain its layout anchor while hiding on narrow screens: {compact_type}"
                    )
                    assert compact_type["dockBottom"] <= compact_type["composerTop"] + 1, (
                        f"Centered resource dock must remain above the Chat composer: {compact_type}"
                    )

            # Pin an older generated image as the visual base for the next edit.
            page.set_viewport_size({"width": 1440, "height": 900})
            edit_reference = page.locator(".chat-image-edit-reference")
            edit_reference.wait_for(state="visible",timeout=10000)
            assert page.locator(".chat-message.assistant .chat-image-edit-reference").count()==1
            assert page.locator("#chatImageReferenceBar").is_hidden()
            assert page.locator("#chatImageEditStrengthSelect").is_disabled()
            edit_reference.click()
            page.locator("#chatImageReferenceBar").wait_for(state="visible",timeout=5000)
            assert "sdcpp_job_19ab_00000001_0.png" in page.locator("#chatImageReferenceLabel").inner_text()
            assert page.locator("#chatImageEditStrengthSelect").is_enabled()
            assert page.locator("#chatImageEditStrengthSelect").input_value()=="0.30"
            page.locator("#chatImageEditStrengthSelect").select_option("0.42")
            persisted_reference = page.evaluate("""() => {
              const history=JSON.parse(localStorage.getItem("ialocal.chat.history.v1"));
              const conversation=history.conversations.find(item=>item.id===history.activeId);
              return {reference:conversation?.imageEditReference,strength:localStorage.getItem("ialocal.chat.image_edit_strength.v1")};
            }""")
            assert persisted_reference["reference"]["filename"]=="sdcpp_job_19ab_00000001_0.png", persisted_reference
            assert persisted_reference["reference"]["backend"]=="stable-diffusion.cpp", persisted_reference
            assert persisted_reference["strength"]=="0.42", persisted_reference
            assert len(image_view_requests)==1, f"Reference image should be loaded only once: {image_view_requests}"

            # Image editing remains conversational: no manual brush or mask editor is exposed.
            assert page.locator("#chatImageMaskToggle").count()==0
            assert page.locator("#chatImageMaskEditor").count()==0
            assert page.locator("#chatImageMaskCanvas").count()==0

            page.locator("#chatImageReferenceClearButton").click()
            assert page.locator("#chatImageReferenceBar").is_hidden()
            cleared_history = page.evaluate("""() => {
              const history=JSON.parse(localStorage.getItem("ialocal.chat.history.v1"));
              return history.conversations.find(item=>item.id===history.activeId)?.imageEditReference ?? null;
            }""")
            assert cleared_history is None, f"Clearing a pinned reference must persist: {cleared_history}"
            page.locator(".chat-image-edit-reference").click()
            page.locator("#chatImageReferenceBar").wait_for(state="visible",timeout=5000)
            assert page.locator(".chat-image-edit-reference").get_attribute("aria-pressed")=="true"

            # Verify the Think popover and its four choices without requiring an installed Agent.
            think = page.locator("#chatThinkToggle")
            think_panel = page.locator("#chatThinkPanel")
            assert think.get_attribute("aria-pressed") == "false"
            assert think.get_attribute("aria-expanded") == "false"
            think.click()
            assert think.get_attribute("aria-expanded") == "true", "Think mode panel did not open"
            assert think_panel.is_visible(), "Think mode panel stayed hidden"
            assert think_panel.locator("[data-think-mode]").count() == 4, "Think must expose all four modes"
            think_panel.locator('[data-think-mode="extended"]').click()
            assert think.get_attribute("aria-pressed") == "true", "Extended did not activate Think"
            assert think.get_attribute("aria-expanded") == "false", "Selecting Extended did not close the panel"
            assert think.locator("#chatThinkModeLabel").inner_text() == "Extended", "The active Think level is not shown"
            assert think_panel.locator('[data-think-mode="extended"]').get_attribute("aria-pressed") == "true"
            assert "is-active" in (think.get_attribute("class") or ""), "Think active styling did not update"
            think.click()
            assert think_panel.is_visible(), "Think panel did not reopen"
            think_panel.locator('[data-think-mode="off"]').click()
            assert think.get_attribute("aria-pressed") == "false", "Off did not deactivate Think"
            assert think.locator("#chatThinkModeLabel").inner_text() == "Desligado", "Off state is not shown"
            assert think.get_attribute("aria-expanded") == "false", "Selecting Off did not close the panel"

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

            # The avatar opens from an assistant reply in a non-modal side panel.
            page.wait_for_function("() => window.IAlocalAvatar?.available === true", timeout=15000)
            assistant_messages = page.locator(".chat-message.assistant")
            assert assistant_messages.count() == 2, "fixture must include an older and a latest assistant response"
            avatar_actions = page.locator(".chat-message.assistant .chat-avatar-open-button")
            assert avatar_actions.count() == 1, "only one avatar action may exist in the entire conversation"
            avatar_action = avatar_actions.first
            avatar_action.wait_for(state="visible", timeout=10000)
            assert "Conversar com avatar" in avatar_action.inner_text()
            header_actions=page.locator(".chat-page-actions")
            assert header_actions.get_attribute("role")=="group"
            assert header_actions.get_attribute("aria-label")=="Ações da conversa"
            header_layout=header_actions.evaluate("""group => {
              const selectors=["#chatAvatarOpenButton","#chatHistoryButton","#chatNewButton"];
              return selectors.map(selector=>{
                const node=group.querySelector(selector),rect=node.getBoundingClientRect(),style=getComputedStyle(node);
                return {visible:!node.hidden,x:rect.x,y:rect.y,right:rect.right,bottom:rect.bottom,
                  textDecoration:style.textDecorationLine};
              });
            }""")
            assert all(item["visible"] for item in header_layout), f"Chat header actions must all be visible: {header_layout}"
            assert header_layout[0]["x"] < header_layout[1]["x"] < header_layout[2]["x"], (
                f"Chat header actions must keep a predictable left-to-right order: {header_layout}"
            )
            assert max(item["y"] for item in header_layout)-min(item["y"] for item in header_layout) <= 2, (
                f"Chat header actions must align on one row at desktop width: {header_layout}"
            )
            assert all(item["textDecoration"]=="none" for item in header_layout), (
                f"Chat header actions should render as controls, not underlined links: {header_layout}"
            )
            assert avatar_action.evaluate("(node) => node.closest('.chat-message') === document.querySelectorAll('.chat-message.assistant')[1]"), (
                "the avatar action must belong only to the newest assistant response"
            )
            assert assistant_messages.nth(0).locator(".chat-avatar-open-button").count() == 0, (
                "older assistant replies must not expose an avatar action"
            )
            message_order = assistant_messages.nth(1).evaluate("""article => {
              const selectors = [".chat-message-header",".chat-bubble",".chat-message-context",".chat-message-footer"];
              return selectors.map(selector => {
                const node = article.querySelector(selector);
                return node ? [...article.children].indexOf(node) : -1;
              });
            }""")
            assert message_order[0] < message_order[1] < message_order[2], (
                f"assistant response must precede its activity/reasoning details: {message_order}"
            )
            assert assistant_messages.nth(1).locator(".chat-message-context .chat-cognitive-panel").count() == 1
            assert assistant_messages.nth(1).locator(".chat-message-context .chat-thinking-details").count() == 1
            assert page.locator("#ialocalAvatarDock").count() == 0

            page.evaluate("""() => {
              window.__avatarMessagesNode = document.querySelector("#chatMessages");
              window.__avatarComposerNode = document.querySelector("#chatForm");
              window.__avatarMessagesParent = window.__avatarMessagesNode.parentElement;
              window.__avatarComposerParent = window.__avatarComposerNode.parentElement;
            }""")
            before_history = page.evaluate("""() => JSON.parse(localStorage.getItem("ialocal.chat.history.v1"))""")
            assert before_history["activeId"] == "immersive-fixture"
            assert len(before_history["conversations"][0]["messages"]) == 4

            # A hidden avatar must not receive Agent expression control.
            page.evaluate("""async () => {
              await fetch("http://127.0.0.1:47653/v1/chat/stream", {
                method:"POST", mode:"no-cors", headers:{"Content-Type":"text/plain"}, body:JSON.stringify({probe:"hidden"})
              });
            }""")
            assert avatar_stream_requests and avatar_stream_requests[-1].get("avatar_control") is False, (
                f"Agent avatar control must stay disabled while the panel is closed: {avatar_stream_requests}"
            )

            avatar_action.click()
            page.locator("#avatarConversationMode").wait_for(state="visible", timeout=5000)
            assert page.locator("#avatarConversationMode").get_attribute("aria-hidden") == "false"
            assert not page.locator("#chatPanel").is_hidden(), "showing the avatar must not hide the Chat panel"
            assert page.locator("#chatMessages").evaluate("(node) => node === window.__avatarMessagesNode")
            assert page.locator("#chatForm").evaluate("(node) => node === window.__avatarComposerNode")
            assert page.locator("#chatMessages").evaluate("(node) => node.parentElement === window.__avatarMessagesParent")
            assert page.locator("#chatForm").evaluate("(node) => node.parentElement === window.__avatarComposerParent")
            assert page.locator("#chatMessages").evaluate("(node) => node.parentElement.id") == "chatPanel"
            assert page.locator("#chatForm").evaluate("(node) => node.parentElement.id") == "chatPanel"
            assert page.locator("#ialocalAvatarCanvas").evaluate("(node) => node.parentElement.id") == "avatarConversationStage"
            assert not page.locator(".app-shell").evaluate("(node) => node.inert"), (
                "the side panel must not make the application inert"
            )
            assert page.locator(".chat-avatar-open-button").first.evaluate("(node) => document.activeElement === node"), (
                "showing the avatar must not steal keyboard focus from the Chat"
            )
            assert page.locator("#avatarConversationClose").get_attribute("aria-label") == "Ocultar avatar"
            panel_metrics = page.locator("#avatarConversationMode").evaluate("""node => {
              const rect=node.getBoundingClientRect();
              const stage=document.querySelector("#avatarConversationStage").getBoundingClientRect();
              const monitor=document.querySelector("#ialocalResourceMonitor");
              const monitorRect=monitor.getBoundingClientRect();
              const fanHost=document.querySelector("[data-resource-fan-compact]");
              const fan=fanHost.getBoundingClientRect();
              const referenceTop=getComputedStyle(fanHost).visibility==="hidden"?monitorRect.top:fan.top;
              return {
                x:rect.x,y:rect.y,right:rect.right,bottom:rect.bottom,width:rect.width,height:rect.height,
                centerX:(rect.left+rect.right)/2,
                monitorWidth:monitorRect.width,monitorCenterX:(monitorRect.left+monitorRect.right)/2,
                fanTop:referenceTop,stageWidth:stage.width,stageHeight:stage.height,
                documentWidth:document.documentElement.scrollWidth,viewportWidth:innerWidth,viewportHeight:innerHeight
              };
            }""")
            assert abs(panel_metrics["width"]-panel_metrics["monitorWidth"]) <= 1, (
                f"desktop avatar panel must match the resource monitor preview width: {panel_metrics}"
            )
            assert abs(panel_metrics["centerX"]-panel_metrics["monitorCenterX"]) <= 1, (
                f"desktop avatar panel must be centered on the resource monitor preview: {panel_metrics}"
            )
            assert panel_metrics["height"] >= 280 and panel_metrics["height"] <= 480, (
                f"desktop avatar panel height is outside the compact side-window range: {panel_metrics}"
            )
            assert panel_metrics["stageWidth"] > 0 and panel_metrics["stageHeight"] >= 240, (
                f"desktop avatar render stage is not usable: {panel_metrics}"
            )
            assert panel_metrics["x"] >= 0 and panel_metrics["right"] <= panel_metrics["viewportWidth"], (
                f"avatar panel must stay inside the viewport: {panel_metrics}"
            )
            assert panel_metrics["bottom"] <= panel_metrics["viewportHeight"], (
                f"avatar panel must not extend below the viewport: {panel_metrics}"
            )
            assert panel_metrics["bottom"] <= panel_metrics["fanTop"]-8, (
                f"avatar panel must not cover the compact GPU fan preview: {panel_metrics}"
            )
            assert panel_metrics["documentWidth"] <= panel_metrics["viewportWidth"], (
                f"avatar panel must not introduce horizontal page overflow: {panel_metrics}"
            )

            # The Chat remains interactive while the avatar is visible.
            think = page.locator("#chatThinkToggle")
            think_panel = page.locator("#chatThinkPanel")
            assert think.get_attribute("aria-pressed") == "false"
            think.click()
            assert think.get_attribute("aria-expanded") == "true", "Think panel must open with the avatar visible"
            think_panel.locator('[data-think-mode="deep"]').click()
            assert think.get_attribute("aria-pressed") == "true", "Chat controls must remain usable while choosing Think with the avatar visible"
            assert think.get_attribute("aria-expanded") == "false"
            think.click()
            think_panel.locator('[data-think-mode="off"]').click()
            assert think.get_attribute("aria-pressed") == "false"

            # Agent avatar control is active only while the side panel is visible.
            page.evaluate("""async () => {
              await fetch("http://127.0.0.1:47653/v1/chat/stream", {
                method:"POST", mode:"no-cors", headers:{"Content-Type":"text/plain"}, body:JSON.stringify({probe:"visible"})
              });
            }""")
            assert avatar_stream_requests[-1].get("avatar_control") is True, (
                f"Agent avatar control must activate while the panel is visible: {avatar_stream_requests}"
            )

            # Escape belongs to normal Chat controls; it must not dismiss the non-modal avatar.
            page.keyboard.press("Escape")
            assert not page.locator("#avatarConversationMode").is_hidden(), (
                "Escape must not close a non-modal avatar panel or intercept Chat shortcuts"
            )
            assert page.locator("#avatarConversationMode").get_attribute("aria-hidden") == "false"
            assert not page.locator("#chatPanel").is_hidden()

            # The explicit close button hides only the avatar and restores focus to its opener.
            page.locator("#avatarConversationClose").click()
            page.locator("#avatarConversationMode").wait_for(state="hidden", timeout=5000)
            assert page.locator("#avatarConversationMode").evaluate("(node) => node.hidden")
            assert page.locator("#avatarConversationMode").get_attribute("aria-hidden") == "true"
            assert page.locator("#avatarConversationMode").get_attribute("data-open") is None
            assert page.locator("#chatMessages").evaluate("(node) => node === window.__avatarMessagesNode")
            assert page.locator("#chatForm").evaluate("(node) => node === window.__avatarComposerNode")
            assert page.locator("#chatMessages").evaluate("(node) => node.parentElement === window.__avatarMessagesParent")
            assert page.locator("#chatForm").evaluate("(node) => node.parentElement === window.__avatarComposerParent")
            assert not page.locator("#chatPanel").is_hidden()
            assert not page.locator(".app-shell").evaluate("(node) => node.inert")
            assert page.locator(".chat-avatar-open-button").first.evaluate("(node) => document.activeElement === node"), (
                "closing the side panel must restore focus to the assistant reply action"
            )

            # The normal History store is unchanged; no duplicate conversation database is introduced.
            after_history = page.evaluate("""() => JSON.parse(localStorage.getItem("ialocal.chat.history.v1"))""")
            assert after_history["activeId"] == before_history["activeId"]
            assert after_history["conversations"][0]["messages"] == before_history["conversations"][0]["messages"]
            assert after_history["conversations"][0]["imageEditReference"]["filename"]=="sdcpp_job_19ab_00000001_0.png"

            # Check the responsive side panel on a narrow phone and close it explicitly.
            page.set_viewport_size({"width": 390, "height": 844})
            page.locator(".chat-avatar-open-button").first.click()
            page.locator("#avatarConversationMode").wait_for(state="visible", timeout=5000)
            mobile_metrics = page.locator("#avatarConversationMode").evaluate("""node => {
              const panel=node.getBoundingClientRect();
              const stage=document.querySelector("#avatarConversationStage").getBoundingClientRect();
              const monitor=document.querySelector("#ialocalResourceMonitor").getBoundingClientRect();
              const fanHost=document.querySelector("[data-resource-fan-compact]");
              const fan=fanHost.getBoundingClientRect();
              const referenceTop=getComputedStyle(fanHost).visibility==="hidden"?monitor.top:fan.top;
              return {
                panelX:panel.x,panelY:panel.y,panelRight:panel.right,panelBottom:panel.bottom,
                panelWidth:panel.width,panelHeight:panel.height,
                centerX:(panel.left+panel.right)/2,monitorWidth:monitor.width,
                monitorCenterX:(monitor.left+monitor.right)/2,fanTop:referenceTop,
                stageWidth:stage.width,stageHeight:stage.height,
                documentWidth:document.documentElement.scrollWidth,viewportWidth:innerWidth,viewportHeight:innerHeight
              };
            }""")
            assert abs(mobile_metrics["panelWidth"]-mobile_metrics["monitorWidth"]) <= 1, (
                f"mobile avatar panel must match the resource monitor preview width: {mobile_metrics}"
            )
            assert abs(mobile_metrics["centerX"]-mobile_metrics["monitorCenterX"]) <= 1, (
                f"mobile avatar panel must be centered on the resource monitor preview: {mobile_metrics}"
            )
            assert mobile_metrics["panelWidth"] >= 220 and mobile_metrics["panelHeight"] >= 205, (
                f"mobile avatar side panel must remain large enough to use: {mobile_metrics}"
            )
            assert mobile_metrics["stageWidth"] > 0 and mobile_metrics["stageHeight"] >= 180, (
                f"mobile avatar stage is not usable: {mobile_metrics}"
            )
            assert mobile_metrics["panelX"] >= 0 and mobile_metrics["panelRight"] <= mobile_metrics["viewportWidth"], (
                f"mobile avatar panel must stay within the viewport: {mobile_metrics}"
            )
            assert mobile_metrics["panelBottom"] <= mobile_metrics["viewportHeight"], (
                f"mobile avatar panel must not extend below the viewport: {mobile_metrics}"
            )
            assert mobile_metrics["panelBottom"] <= mobile_metrics["fanTop"]-8, (
                f"mobile avatar panel must not cover the compact GPU fan preview: {mobile_metrics}"
            )
            assert mobile_metrics["documentWidth"] <= mobile_metrics["viewportWidth"], (
                f"mobile avatar panel must not cause horizontal overflow: {mobile_metrics}"
            )
            page.screenshot(path=str(artifacts / "avatar-side-panel-mobile.png"),full_page=True,animations="disabled")
            page.locator("#avatarConversationClose").click()
            page.locator("#avatarConversationMode").wait_for(state="hidden", timeout=5000)

            # Intermediate desktop width: use the same centered preview geometry as the monitor.
            page.set_viewport_size({"width": 1200, "height": 900})
            page.locator(".chat-avatar-open-button").first.click()
            page.locator("#avatarConversationMode").wait_for(state="visible", timeout=5000)
            page.wait_for_function("""() => {
              const panel=document.querySelector("#avatarConversationMode");
              const monitor=document.querySelector("#ialocalResourceMonitor");
              if(!panel||!monitor)return false;
              const a=panel.getBoundingClientRect(),b=monitor.getBoundingClientRect();
              return Math.abs(a.width-b.width)<1 && Math.abs((a.left+a.right-b.left-b.right)/2)<1;
            }""", timeout=5000)
            medium_metrics=page.locator("#avatarConversationMode").evaluate("""node => {
              const panel=node.getBoundingClientRect();
              const monitor=document.querySelector("#ialocalResourceMonitor").getBoundingClientRect();
              const fanHost=document.querySelector("[data-resource-fan-compact]");
              const fan=fanHost.getBoundingClientRect();
              const referenceTop=getComputedStyle(fanHost).visibility==="hidden"?monitor.top:fan.top;
              return {width:panel.width,monitorWidth:monitor.width,
                centerX:(panel.left+panel.right)/2,monitorCenterX:(monitor.left+monitor.right)/2,
                bottom:panel.bottom,fanTop:referenceTop};
            }""")
            assert abs(medium_metrics["width"]-medium_metrics["monitorWidth"])<=1, medium_metrics
            assert abs(medium_metrics["centerX"]-medium_metrics["monitorCenterX"])<=1, medium_metrics
            assert medium_metrics["bottom"]<=medium_metrics["fanTop"]-8, medium_metrics
            page.locator("#avatarConversationClose").click()
            page.locator("#avatarConversationMode").wait_for(state="hidden", timeout=5000)

            page.set_viewport_size({"width": 1440, "height": 900})
            page.locator(".chat-avatar-open-button").first.click()
            page.locator("#avatarConversationMode").wait_for(state="visible", timeout=5000)
            page.screenshot(path=str(artifacts / "avatar-side-panel-desktop.png"),full_page=True,animations="disabled")
            page.locator("#avatarConversationClose").click()
            page.locator("#avatarConversationMode").wait_for(state="hidden", timeout=5000)

            assert local_asset_status.get("app.css") == 200, f"Chat stylesheet did not load: {local_asset_status}"
            assert local_asset_status.get("app.js") == 200, f"Chat application script did not load: {local_asset_status}"
            favicon_link = page.locator('link[rel="icon"][type="image/svg+xml"]')
            assert favicon_link.count() == 1, "Chat must declare one explicit SVG favicon"
            assert favicon_link.get_attribute("href") == "../favicon.svg"
            favicon_response = page.request.get(f"{base_url}/favicon.svg")
            assert favicon_response.status == 200, f"Chat favicon asset is unavailable: {favicon_response.status}"
            assert "image/svg+xml" in favicon_response.headers.get("content-type", "")
            assert not page_errors, f"Uncaught browser errors: {page_errors}"
            assert not any("não foi possível adicionar controles de arquivo" in item or
                           "new child is an ancestor" in item.lower() for item in console_warnings), (
                f"Chat code artifact decoration must not produce DOM hierarchy warnings: {console_warnings}"
            )
            assert not any("prefers-reduced-transparency" in item.lower() for item in console_warnings), (
                f"Chat styles must not use an unrecognized transparency media feature: {console_warnings}"
            )

            # A second tab must refresh its Library view after another tab
            # writes a file into IndexedDB and sends the content-free change signal.
            library_page = context.new_page()
            library_page.route(
                "http://127.0.0.1:47653/**",
                lambda route: route.fulfill(status=503, body="{}")
            )
            library_response = library_page.goto(
                f"{base_url}/pages/library.html", wait_until="domcontentloaded", timeout=30000
            )
            assert library_response and library_response.status == 200, "Library page failed to load"
            library_page.locator("#generatedLibraryList").wait_for(state="attached", timeout=10000)
            library_page.wait_for_function(
                "document.querySelector('#generatedLibraryCount')?.textContent !== 'Carregando arquivos…'",
                timeout=10000,
            )
            sync_filename = "cross-tab-sync-probe.py"
            sync_write = page.evaluate("""async filename => {
              const db=await new Promise((resolve,reject)=>{
                const request=indexedDB.open("ialocal.generated-library.v1",1);
                request.onsuccess=()=>resolve(request.result);
                request.onerror=()=>reject(request.error);
              });
              await new Promise((resolve,reject)=>{
                const tx=db.transaction("files","readwrite");
                tx.objectStore("files").put({
                  id:"cross-tab-sync-probe",
                  filename,
                  language:"python",
                  content:"print('cross-tab sync')",
                  conversationId:"cross-tab-test",
                  conversationTitle:"Cross-tab sync test",
                  model:"browser-test",
                  createdAt:Date.now()
                });
                tx.oncomplete=resolve;
                tx.onerror=()=>reject(tx.error);
                tx.onabort=()=>reject(tx.error);
              });
              db.close();
              const channel=new BroadcastChannel("ialocal.generated-library.sync.v1");
              channel.postMessage({type:"changed",reason:"saved",at:Date.now()});
              await new Promise(resolve=>setTimeout(resolve,80));
              channel.close();
              return true;
            }""", sync_filename)
            assert sync_write, "generated file fixture must be written to IndexedDB"
            library_page.wait_for_function(
                """filename => [...document.querySelectorAll(".library-file-name")]
                  .some(node => node.textContent === filename)""",
                arg=sync_filename,
                timeout=5000,
            )
            sync_delete = page.evaluate("""async () => {
              const db=await new Promise((resolve,reject)=>{
                const request=indexedDB.open("ialocal.generated-library.v1",1);
                request.onsuccess=()=>resolve(request.result);
                request.onerror=()=>reject(request.error);
              });
              await new Promise((resolve,reject)=>{
                const tx=db.transaction("files","readwrite");
                tx.objectStore("files").delete("cross-tab-sync-probe");
                tx.oncomplete=resolve;
                tx.onerror=()=>reject(tx.error);
                tx.onabort=()=>reject(tx.error);
              });
              db.close();
              const channel=new BroadcastChannel("ialocal.generated-library.sync.v1");
              channel.postMessage({type:"changed",reason:"deleted",at:Date.now()});
              await new Promise(resolve=>setTimeout(resolve,80));
              channel.close();
              return true;
            }""")
            assert sync_delete, "cross-tab fixture must be cleaned up"
            library_page.wait_for_function(
                """filename => ![...document.querySelectorAll(".library-file-name")]
                  .some(node => node.textContent === filename)""",
                arg=sync_filename,
                timeout=5000,
            )
            results.append({"generated_library_cross_tab_sync": "PASS"})
            library_page.close()

            print(
                json.dumps(
                    {
                        "result": "PASS",
                        "browser": "Chromium",
                        "viewports": list(VIEWPORTS),
                        "think_toggle": "PASS",
                        "model_picker_escape_and_focus_restore": "PASS",
                        "local_assets": local_asset_status,
                        "code_artifact_dom": "PASS",
                        "markdown_html_preview": markdown_html_preview,
                        "console_warnings": console_warnings,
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
