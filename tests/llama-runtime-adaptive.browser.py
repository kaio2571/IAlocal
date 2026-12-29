#!/usr/bin/env python3
"""Chromium V2 verification for adaptive llama.cpp runtime orchestration.

The browser uses a deterministic mock of the loopback Agent HTTP boundary.
This verifies UI sequencing and safety guards, not a physical GGUF inference.
"""
from __future__ import annotations

import json
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
QWEN_RELATIVE = "Qwen3-Coder-Next-F16/Qwen3-Coder-Next-00001-of-00004.gguf"
QWEN_PATH = "/mnt/AILocal/AI/Models/" + QWEN_RELATIVE
OTHER_RELATIVE = "Other/tiny.gguf"
OTHER_PATH = "/mnt/AILocal/AI/Models/" + OTHER_RELATIVE


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, _format: str, *_args: Any) -> None:
        return


def main() -> int:
    artifacts = ROOT / "artifacts"
    artifacts.mkdir(exist_ok=True)

    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(ROOT)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    origin = f"http://127.0.0.1:{server.server_address[1]}"

    state: dict[str, Any] = {
        "state": "not_built",
        "binary_ready": False,
        "pinned_revision_ready": False,
        "build_active": False,
        "build_status": "not_built",
        "build_backend": "cpu",
        "build_error": "",
        "build_log_tail": "",
        "qwen3next_patch_ready": False,
        "vulkan_ready": True,
        "vulkan_devices": ["AMD Radeon RX 5700 XT (RADV NAVI10)"],
        "memory": {"total_bytes": 16 * 1024**3, "available_bytes": 11 * 1024**3},
        "prerequisite_checks": [],
        "can_build": True,
        "can_start": False,
        "can_switch_model": False,
        "can_stop": False,
        "can_smoke_test": False,
        "server_healthy": False,
        "managed": True,
        "service_active": False,
        "available": False,
        "last_model": "",
        "last_smoke_test": {"status": "not_run"},
        "reason": "",
    }
    calls: list[dict[str, Any]] = []
    build_status_polls = 0
    page_errors: list[str] = []
    console_errors: list[str] = []
    http_errors: list[str] = []

    local_settings = {
        "chat_font_size": 13,
        "chat_think_enabled": False,
        "chat_auto_speak": False,
        "sidebar_pinned_open": False,
        "gpu_power_percent": None,
    }

    inventory = {
        "agent": {
            "name": "IAlocal Agent",
            "version": "0.31.11",
            "platform": {"distribution": "Arch Linux", "system": "Linux"},
        },
        "summary": {
            "managed_by_ialocal": 1,
            "origin_unverified": 0,
        },
        "models": [
            {
                "source": "model-file",
                "name": "Qwen3-Coder-Next-00001-of-00004.gguf",
                "relative_path": QWEN_RELATIVE,
                "path": QWEN_PATH,
                "size_bytes": 45 * 1024**3,
            },
            {
                "source": "model-file",
                "name": "tiny.gguf",
                "relative_path": OTHER_RELATIVE,
                "path": OTHER_PATH,
                "size_bytes": 1024,
            },
        ],
    }

    def cors_headers() -> dict[str, str]:
        return {
            "Access-Control-Allow-Origin": origin,
            "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type, X-IAlocal-Client",
            "Access-Control-Allow-Private-Network": "true",
            "Access-Control-Max-Age": "600",
            "Vary": "Origin",
        }

    def json_response(route: Any, payload: dict[str, Any], status: int = 200) -> None:
        route.fulfill(
            status=status,
            headers={**cors_headers(), "Content-Type": "application/json; charset=utf-8"},
            body=json.dumps(payload, ensure_ascii=False),
        )

    def runtime_status() -> dict[str, Any]:
        return dict(state)

    def agent_mock(route: Any) -> None:
        nonlocal build_status_polls
        request = route.request
        parsed = urlsplit(request.url)
        method = request.method.upper()
        path_name = parsed.path

        if method == "OPTIONS":
            route.fulfill(status=204, headers=cors_headers(), body="")
            return

        if path_name == "/v1/inventory" and method == "GET":
            json_response(route, inventory)
            return

        if path_name == "/v1/settings/preferences":
            if method == "GET":
                json_response(route, {
                    "schema_version": 1,
                    "settings": dict(local_settings),
                    "exists": True,
                    "recovered": False,
                    "storage": "local-agent",
                    "config_directory": "/tmp/ialocal-agent/config",
                    "settings_file": "/tmp/ialocal-agent/config/preferences.json",
                })
                return
            if method == "POST":
                patch = request.post_data_json
                assert isinstance(patch, dict), patch
                local_settings.update(patch)
                json_response(route, {
                    "schema_version": 1,
                    "settings": dict(local_settings),
                    "exists": True,
                    "recovered": False,
                    "storage": "local-agent",
                    "config_directory": "/tmp/ialocal-agent/config",
                    "settings_file": "/tmp/ialocal-agent/config/preferences.json",
                })
                return

        if path_name == "/v1/models/gguf/runtime" and method == "GET":
            # Keep the mock build active long enough to assert that the browser
            # renders changing compiler output before the build completes.
            if state["build_active"]:
                build_status_polls += 1
                if build_status_polls == 1:
                    state["build_log_tail"] = "[15/16] Linking CXX executable bin/llama-server"
                else:
                    state.update({
                        "build_active": False,
                        "binary_ready": True,
                        "pinned_revision_ready": True,
                        "binary_upstream_commit": "4ce0974e706b419540b3b3e94d08210963761654",
                        "build_status": "built",
                        "build_backend": "vulkan",
                        "qwen3next_patch_ready": True,
                        "state": "built",
                        "build_log_tail": (
                            "[15/16] Linking CXX executable bin/llama-server\n"
                            "[16/16] Build and binary validation complete"
                        ),
                    })
            # The first status poll after start observes a healthy loopback server.
            if state["service_active"] and state["state"] == "starting":
                state.update({
                    "state": "running",
                    "server_healthy": True,
                    "available": True,
                    "can_start": False,
                    "can_switch_model": True,
                    "can_stop": True,
                    "can_smoke_test": True,
                })
            json_response(route, runtime_status())
            return

        if path_name == "/v1/models/gguf/runtime/build" and method == "POST":
            calls.append({"action": "build"})
            build_status_polls = 0
            state.update({
                "build_active": True,
                "build_status": "building",
                "state": "building",
                "build_log_tail": "Configuring Vulkan build\n[14/16] Linking CXX shared library",
            })
            json_response(route, {"status": "queued", "build_active": True}, 202)
            return

        if path_name == "/v1/models/gguf/runtime/recommend" and method == "POST":
            body = request.post_data_json
            assert body.get("model_path") == QWEN_PATH, body
            assert body.get("context_size") == 2048, body
            calls.append({"action": "recommend", "body": body})
            json_response(route, {
                "recommendation": {
                    "mode": "automatic",
                    "profile_id": "qwen3next-vulkan-moe-cache",
                    "context_size": 2048,
                    "gpu_layers": 4,
                    "moe_cache_mib": 256,
                    "moe_cache_cpu_share": 0.0,
                    "moe_cache_host_mib": 0,
                    "capacity_status": "pass",
                    "reason": "Vulkan, VRAM e pré-flight aprovados no fixture.",
                    "estimate_only": True,
                    "requires_host_measurement": True,
                },
                "capacity": {
                    "status": "pass",
                    "context_size": 2048,
                    "gpu_layers": 4,
                    "moe_cache_mib": 256,
                    "moe_cache_cpu_share": 0.0,
                    "moe_cache_host_mib": 0,
                    "vram_available_bytes": 8 * 1024**3,
                    "gpu_memory_required_estimate_bytes": 2 * 1024**3,
                    "execution_profile": "qwen3next_mmap_cpu_moe_demand_paged",
                },
                "prerequisites": {"vulkan_ready": True},
            })
            return

        if path_name == "/v1/models/gguf/runtime/start" and method == "POST":
            body = request.post_data_json
            assert body.get("model_path") == QWEN_PATH, body
            assert body.get("context_size") == 2048, body
            assert body.get("gpu_layers") == 4, body
            assert body.get("moe_cache_mib") == 256, body
            assert body.get("moe_cache_cpu_share") == 0.0, body
            assert body.get("moe_cache_host_mib") == 0, body
            calls.append({"action": "start", "body": body})
            state.update({
                "state": "starting",
                "service_active": True,
                "server_healthy": False,
                "available": False,
                "managed": True,
                "last_model": QWEN_RELATIVE,
                "last_smoke_test": {"status": "not_run"},
            })
            json_response(route, {"state": "starting", "available": False}, 202)
            return

        if path_name == "/v1/models/gguf/runtime/smoke-test" and method == "POST":
            assert state["server_healthy"] and state["last_model"] == QWEN_RELATIVE
            calls.append({"action": "smoke-test"})
            state.update({
                "last_smoke_test": {"status": "passed", "instruction_followed": True},
                "can_smoke_test": True,
                "can_stop": True,
            })
            json_response(route, {
                "status": "passed",
                "model_relative_path": QWEN_RELATIVE,
                "instruction_followed": True,
            })
            return

        if path_name == "/v1/models/gguf/runtime/stop" and method == "POST":
            calls.append({"action": "stop"})
            state.update({
                "state": "stopped",
                "service_active": False,
                "server_healthy": False,
                "available": False,
                "can_start": True,
                "can_switch_model": False,
                "can_stop": False,
                "can_smoke_test": False,
                "last_smoke_test": {"status": "not_run"},
            })
            json_response(route, {"state": "stopped", "available": False})
            return

        json_response(route, {"error": "unexpected_mock_route", "path": path_name}, 404)

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(
                viewport={"width": 1440, "height": 900},
                device_scale_factor=1,
                has_touch=True,
                reduced_motion="reduce",
            )
            seeded_inventory = {
  "agent": {
    "name": "IAlocal Agent",
    "version": "0.31.10",
    "platform": {"distribution": "Arch Linux", "system": "Linux"}
  },
  "summary": {"managed_by_ialocal": 1, "origin_unverified": 0},
  "models": [
    {
      "source": "model-file",
      "name": "Qwen3-Coder-Next-00001-of-00004.gguf",
      "relative_path": "Qwen3-Coder-Next-F16/Qwen3-Coder-Next-00001-of-00004.gguf",
      "path": "/mnt/AILocal/AI/Models/Qwen3-Coder-Next-F16/Qwen3-Coder-Next-00001-of-00004.gguf",
      "size_bytes": 45 * 1024 ** 3
    },
    {
      "source": "model-file",
      "name": "tiny.gguf",
      "relative_path": "Other/tiny.gguf",
      "path": "/mnt/AILocal/AI/Models/Other/tiny.gguf",
      "size_bytes": 1024
    }
  ]
}
            inventory_json = json.dumps(
                {
                    "mode": "agent",
                    "scanned_at": datetime.now(timezone.utc).isoformat(),
                    "data": seeded_inventory,
                },
                ensure_ascii=False,
            )
            context.add_init_script(
                "localStorage.setItem('ialocal.inventory.v1', "
                + json.dumps(inventory_json) + ");"
            )
            page = context.new_page()
            page.route("http://127.0.0.1:47653/**", agent_mock)
            page.on("pageerror", lambda error: page_errors.append(str(error)))
            page.on(
                "console",
                lambda message: console_errors.append(
                    f"{message.text} @ {(message.location or {}).get('url', 'unknown')}"
                ) if message.type == "error" else None,
            )
            page.on(
                "response",
                lambda response: http_errors.append(
                    f"{response.status} {response.url}"
                ) if response.status >= 400 else None,
            )

            response = page.goto(f"{origin}/pages/models.html", wait_until="domcontentloaded", timeout=30000)
            assert response and response.status == 200, "Models page failed to load"
            page.get_by_label("Modelo GGUF").wait_for(state="visible", timeout=10000)
            model_select = page.locator("#llamaModelSelect")
            assert model_select.input_value() == QWEN_PATH, "Qwen3-Coder-Next should be the default GGUF candidate"

            details = page.locator("#llamaAdvancedDetails")
            summary = page.locator("#llamaAdvancedSummary")
            assert not details.evaluate("(node) => node.open"), "Advanced controls must start collapsed"
            assert summary.inner_text() == "Mostrar detalhes"

            # Keyboard activation follows the native disclosure contract.
            summary.focus()
            page.keyboard.press("Enter")
            assert details.evaluate("(node) => node.open"), "Enter must open advanced details"
            page.wait_for_function(
                "() => document.querySelector('#llamaAdvancedSummary')?.textContent === 'Ocultar detalhes'"
            )
            page.keyboard.press("Enter")
            assert not details.evaluate("(node) => node.open")
            page.wait_for_function(
                "() => document.querySelector('#llamaAdvancedSummary')?.textContent === 'Mostrar detalhes'"
            )

            # Touch activation is exercised on the same native disclosure.
            summary.tap()
            assert details.evaluate("(node) => node.open"), "Touch must open advanced details"
            page.wait_for_function(
                "() => document.querySelector('#llamaAdvancedSummary')?.textContent === 'Ocultar detalhes'"
            )
            manual_toggle = page.get_by_label("Ajustar parâmetros manualmente (desativa a seleção automática do perfil)")
            assert manual_toggle.is_visible()
            assert page.locator("#llamaManualProfileFields").evaluate("(node) => node.disabled")
            manual_toggle.check()
            page.wait_for_function(
                "() => document.querySelector('#llamaManualProfileFields')?.disabled === false",
                timeout=5000,
            )
            assert page.get_by_role("button", name="Carregar com parâmetros manuais").is_visible()
            manual_toggle.uncheck()
            page.wait_for_function(
                "() => document.querySelector('#llamaManualProfileFields')?.disabled === true",
                timeout=5000,
            )
            summary.tap()
            assert not details.evaluate("(node) => node.open")

            # The primary button orchestrates build → recommendation → start → health → smoke test.
            primary = page.get_by_role("button", name="Preparar e carregar modelo")
            assert primary.is_enabled()
            primary.click()
            page.wait_for_function(
                "() => document.querySelector('#llamaRuntimeBuildOutput')?.textContent.includes('[15/16] Linking CXX executable bin/llama-server')",
                timeout=10000,
            )
            page.wait_for_function(
                "() => document.querySelector('#llamaRuntimeBuildOutput')?.textContent.includes('[16/16] Build and binary validation complete')",
                timeout=10000,
            )
            page.wait_for_function(
                "() => (document.querySelector('#llamaRuntimeState')?.textContent || '').startsWith('Modelo carregado · inferência validada')",
                timeout=30000,
            )
            page.wait_for_function(
                "() => { const button = document.querySelector('#llamaRuntimeAutoLoadButton'); const details = document.querySelector('#llamaRuntimeDetails'); return button && !button.disabled && details?.textContent.includes('Smoke test: PASS'); }",
                timeout=10000,
            )
            assert page.locator("#llamaRuntimeState").inner_text().startswith(
                "Modelo carregado · inferência validada"
            ), (
                "Runtime automation did not validate inference. "
                f"state={page.locator('#llamaRuntimeState').inner_text()!r}; "
                f"details={page.locator('#llamaRuntimeDetails').inner_text()!r}; "
                f"calls={calls!r}"
            )
            assert [item["action"] for item in calls] == ["build", "recommend", "start", "smoke-test"], calls
            assert "Qwen3-Next · Vulkan experimental" in page.locator("#llamaRuntimeProfileSummary").inner_text()
            details_report = page.locator("#llamaRuntimeDetails")
            # Diagnostics live inside the intentionally collapsed advanced disclosure.
            details_text = details_report.text_content() or ""
            assert "Smoke test: PASS" in details_text, (
                "Persisted inference status disappeared from the diagnostics DOM. "
                f"details={details_text!r}; mock_status={state!r}; calls={calls!r}"
            )

            # Opening the disclosure must make the persisted result visible to the user.
            summary.tap()
            assert details.evaluate("(node) => node.open"), "Advanced diagnostics should open on touch"
            visible_details = details_report.inner_text()
            assert "Smoke test: PASS" in visible_details, (
                "Advanced diagnostics did not expose the persisted smoke-test result. "
                f"details={visible_details!r}; mock_status={state!r}; calls={calls!r}"
            )

            # A user-triggered refresh must reconstruct the same persisted success from Agent state.
            page.get_by_role("button", name="Atualizar estado").click()
            page.wait_for_function(
                "() => document.querySelector('#llamaRuntimeDetails')?.textContent.includes('Smoke test: PASS')",
                timeout=10000,
            )
            refreshed_details = details_report.inner_text()
            assert "Smoke test: PASS" in refreshed_details, (
                "Explicit status refresh lost the persisted smoke-test result. "
                f"details={refreshed_details!r}; mock_status={state!r}; calls={calls!r}"
            )

            # Responsive layout: no page-level horizontal overflow at desktop, tablet and mobile.
            responsive: list[dict[str, int]] = []
            for width in (1440, 768, 390, 320):
                page.set_viewport_size({"width": width, "height": 900})
                metrics = page.evaluate(
                    """() => ({
                      viewport: innerWidth,
                      document: document.documentElement.scrollWidth,
                      body: document.body.scrollWidth
                    })"""
                )
                assert metrics["document"] <= width and metrics["body"] <= width, (
                    f"Horizontal overflow at {width}px: {metrics}"
                )
                responsive.append(metrics)
                if width == 390:
                    page.screenshot(path=str(artifacts / "llama-runtime-390.png"), full_page=True)

            # The UI must not silently switch away from a running GGUF.
            model_select.select_option(OTHER_PATH)
            page.wait_for_function(
                "() => document.querySelector('#llamaRuntimeAutoLoadButton')?.disabled === true",
                timeout=10000,
            )
            assert [item["action"] for item in calls] == ["build", "recommend", "start", "smoke-test"], (
                "Selecting a different GGUF must not cause an implicit start or switch"
            )

            # Explicitly return to the active model and explicitly unload it.
            model_select.select_option(QWEN_PATH)
            page.get_by_role("button", name="Descarregar modelo").click()
            page.get_by_text("Compilado · parado", exact=True).wait_for(timeout=10000)
            assert [item["action"] for item in calls][-1] == "stop"
            assert not page_errors, f"Unhandled browser errors: {page_errors}"
            assert not console_errors, (
                f"Browser console errors: {console_errors}; HTTP error responses: {http_errors}"
            )

            (artifacts / "llama-runtime-browser-v2.json").write_text(
                json.dumps(
                    {
                        "result": "PASS",
                        "flow": [item["action"] for item in calls],
                        "responsive": responsive,
                        "page_errors": page_errors,
                        "console_errors": console_errors,
                        "physical_inference": "NOT_TESTED_MOCKED_AGENT_BOUNDARY",
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
