#!/usr/bin/env python3
"""Chromium V2 integration test for the persistent Ollama model-download queue."""

from __future__ import annotations

import json
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
JOB_ID = "a" * 32
MODEL = "qwen3:4b"


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, _format: str, *_args: Any) -> None:
        return


def main() -> int:
    state: dict[str, Any] = {
        "status": "running",
        "job_id": JOB_ID,
        "model": MODEL,
        "updated_at": "2026-12-10T12:00:00+00:00",
        "cancel_requests": [],
        "pull_requests": [],
        "installed": set(),
        "history_cleared": False,
        "clear_requests": [],
        "history_cleared": False,
        "clear_requests": [],
    }

    static_server = ThreadingHTTPServer(
        ("127.0.0.1", 0), partial(QuietHandler, directory=str(ROOT))
    )
    server_thread = threading.Thread(target=static_server.serve_forever, daemon=True)
    server_thread.start()
    base_url = f"http://127.0.0.1:{static_server.server_address[1]}"

    browser_errors: list[str] = []

    def json_result(route: Any, payload: dict[str, Any], status: int = 200) -> None:
        route.fulfill(
            status=status,
            content_type="application/json",
            headers={
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
                "Access-Control-Allow-Headers": "Content-Type, X-IAlocal-Client",
                "Access-Control-Allow-Private-Network": "true",
                "Cache-Control": "no-store",
            },
            body=json.dumps(payload),
        )

    def queue_snapshot() -> dict[str, Any]:
        current = {
            "job_id": state["job_id"],
            "model": state["model"],
            "status": state["status"],
            "stage": state["status"],
            "stage_label": {
                "running": "Baixando modelo",
                "cancelling": "Cancelando download",
                "cancelled": "Download cancelado",
                "completed": "Download concluído",
            }.get(state["status"], state["status"]),
            "updated_at": state["updated_at"],
            "progress_scope": "digest",
            "digest": "sha256:" + "c" * 64,
            "completed": 64 * 1024 * 1024,
            "total": 128 * 1024 * 1024,
            "is_installed": state["status"] == "completed",
        }
        active = [current] if state["status"] in {"running", "cancelling"} else []
        history = [] if state["history_cleared"] else ([current] if state["status"] not in {"running", "cancelling"} else [])
        return {"online": True, "jobs": active, "history": history}

    def agent_route(route: Any) -> None:
        request = route.request
        path = urlparse(request.url).path
        method = request.method.upper()

        if method == "OPTIONS":
            route.fulfill(
                status=204,
                headers={
                    "Access-Control-Allow-Origin": "*",
                    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
                    "Access-Control-Allow-Headers": "Content-Type, X-IAlocal-Client",
                    "Access-Control-Allow-Private-Network": "true",
                },
            )
            return

        if path == "/v1/hardware":
            json_result(route, {
                "generated_at": "2026-12-10T12:00:00+00:00",
                "hardware": {
                    "cpu": {"name": "Chromium CI", "logical_threads": 4},
                    "memory": {
                        "total_bytes": 8 * 1024**3,
                        "available_bytes": 6 * 1024**3,
                    },
                    "gpus": [],
                    "disks": [],
                },
            })
            return

        if path == "/v1/chat/models":
            models = [
                {
                    "name": name,
                    "ready": True,
                    "size_bytes": 512 * 1024**2,
                    "family": "Qwen",
                }
                for name in sorted(state["installed"])
            ]
            json_result(route, {
                "online": True,
                "models": models,
                "agent": {"version": "0.31.18"},
            })
            return

        if path == "/v1/models/downloads/clear-history" and method == "POST":
            state["clear_requests"].append(json.loads(request.post_data or "{}"))
            state["history_cleared"] = True
            json_result(route, {
                "ollama": {"deleted": 1, "preserved_active": 0, "skipped": 0},
                "media": {"deleted": 0, "removed_logs": 0, "preserved_active": 0,
                          "preserved_attention": 0, "skipped": 0},
                "deleted": 1,
                "preserved_active": 0,
            })
            return

        if path == "/v1/models/downloads/clear-history" and method == "POST":
            state["clear_requests"].append(json.loads(request.post_data or "{}"))
            state["history_cleared"] = True
            json_result(route, {
                "ollama": {"deleted": 1, "preserved_active": 0, "skipped": 0},
                "media": {"deleted": 0, "removed_logs": 0, "preserved_active": 0,
                          "preserved_attention": 0, "skipped": 0},
                "deleted": 1,
                "preserved_active": 0,
            })
            return

        if path == "/v1/models/pulls" and method == "GET":
            json_result(route, queue_snapshot())
            return

        if path == "/v1/models/pulls/cancel" and method == "POST":
            payload = json.loads(request.post_data or "{}")
            state["cancel_requests"].append(payload)
            if payload.get("job_id") != state["job_id"]:
                json_result(route, {"error": "ollama_download_not_found"}, 404)
                return
            state["status"] = "cancelled"
            state["updated_at"] = "2026-12-10T12:00:02+00:00"
            json_result(route, {
                "job_id": JOB_ID,
                "model": MODEL,
                "status": "cancelled",
                "error": "cancelled_by_user",
            })
            return

        if path == "/v1/models/pull" and method == "POST":
            payload = json.loads(request.post_data or "{}")
            model = str(payload.get("model") or "")
            state["pull_requests"].append(payload)
            if model != MODEL:
                json_result(route, {"error": "unexpected_model"}, 400)
                return
            state["job_id"] = "b" * 32
            state["model"] = model
            state["status"] = "completed"
            state["updated_at"] = "2026-12-10T12:00:04+00:00"
            state["installed"].add(model)
            events = [
                {"type": "job", "job_id": state["job_id"], "model": model, "status": "running"},
                {
                    "type": "progress", "status": "downloading model layer",
                    "digest": "sha256:" + "d" * 64, "progress_scope": "digest",
                    "completed": 128 * 1024, "total": 256 * 1024,
                },
                {
                    "type": "complete",
                    "job_id": state["job_id"],
                    "result": {"model": model, "status": "success"},
                },
            ]
            route.fulfill(
                status=200,
                content_type="application/x-ndjson; charset=utf-8",
                headers={
                    "Access-Control-Allow-Origin": "*",
                    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
                    "Access-Control-Allow-Headers": "Content-Type, X-IAlocal-Client",
                    "Access-Control-Allow-Private-Network": "true",
                    "Cache-Control": "no-store",
                },
                body="".join(json.dumps(event) + "\n" for event in events),
            )
            return

        if path == "/v1/inventory":
            json_result(route, {
                "hardware": {"cpu": {}, "memory": {}, "gpus": [], "disks": []},
                "models": [],
                "executors": [],
                "summary": {"models": 0},
                "generated_at": "2026-12-10T12:00:00+00:00",
            })
            return

        if path == "/v1/catalog/status":
            json_result(route, {"status": "ready", "sources": [], "active_job": None})
            return

        if path == "/v1/catalog/models":
            json_result(route, {"models": [], "total": 0, "limit": 50, "offset": 0})
            return

        if path == "/v1/models/media/downloads":
            json_result(route, {"jobs": [], "attention": [], "history": []})
            return

        if path == "/v1/models/media/installed":
            json_result(route, {"items": [], "jobs": []})
            return

        if path == "/health":
            json_result(route, {"status": "ok"})
            return

        json_result(route, {})

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(
                viewport={"width": 1440, "height": 900},
                reduced_motion="reduce",
            )
            context.route("http://127.0.0.1:47653/**", agent_route)
            context.route("https://**/*", lambda route: route.fulfill(
                status=200, content_type="application/javascript", body="/* offline test */"
            ))
            page = context.new_page()
            page.on("pageerror", lambda error: browser_errors.append(str(error)))
            page.on("dialog", lambda dialog: dialog.accept())
            page.goto(base_url + "/pages/store.html", wait_until="domcontentloaded")
            page.locator("#storeDownloadToggle").focus()
            page.locator("#storeDownloadToggle").press("Enter")
            page.locator("#ollamaDownloadJobs .media-download-job").filter(
                has_text=MODEL
            ).wait_for(state="visible", timeout=10000)

            active_card = page.locator("#ollamaDownloadJobs .media-download-job").filter(
                has_text=MODEL
            )
            assert active_card.locator("button", has_text="Cancelar").is_visible()

            active_card.locator("button", has_text="Cancelar").click()
            page.locator("#ollamaDownloadHistoryDetails").wait_for(state="visible", timeout=5000)
            page.locator("#ollamaDownloadHistoryDetails").evaluate("(node) => { node.open = true; }")
            history_row = page.locator("#ollamaDownloadHistory .media-download-history-row").filter(
                has_text=MODEL
            )
            history_row.wait_for(state="visible", timeout=5000)
            assert history_row.locator("button", has_text="Retomar").is_visible()
            assert state["cancel_requests"] == [{"job_id": JOB_ID}]

            history_row.locator("button", has_text="Retomar").click()
            page.get_by_text("instalado e confirmado pelo Ollama", exact=False).wait_for(
                state="visible", timeout=10000
            )
            assert state["pull_requests"] == [{"model": MODEL}]
            assert MODEL in state["installed"]
            # Seed a terminal media record so the unified action must refresh both ledgers.
            page.route("http://127.0.0.1:47653/v1/models/media/downloads", lambda route: json_result(
                route, {"jobs": [], "attention": [], "history": [{
                    "job_id": "c" * 32, "category": "image", "model_id": "flux-1-dev",
                    "model": "FLUX Dev", "status": "failed", "updated_at": "2026-12-10T12:00:00+00:00"
                }]}
            ))

            page.locator("#clearDownloadHistory").click()
            page.get_by_text("Histórico limpo", exact=False).wait_for(state="visible", timeout=5000)
            page.locator("#ollamaDownloadHistoryDetails").wait_for(state="hidden", timeout=5000)
            assert state["clear_requests"] == [{}]
            assert MODEL in state["installed"], "clearing the history must not uninstall model weights"
            assert not browser_errors, "Browser runtime errors: " + "; ".join(browser_errors)

            artifacts = ROOT / "artifacts"
            artifacts.mkdir(exist_ok=True)
            page.screenshot(path=str(artifacts / "ollama-download-queue.png"), full_page=True)
            context.close()
            browser.close()
    finally:
        static_server.shutdown()
        static_server.server_close()

    print("Ollama persistent queue Chromium V2 checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
