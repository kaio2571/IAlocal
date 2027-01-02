#!/usr/bin/env python3
"""Chromium checks for the IA Engine: models, datasets, computer and failure states."""
from __future__ import annotations

import json
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
GIB = 1024 ** 3
VIEWPORTS = (1440, 1280, 1024, 768, 390, 320)
HOSTILE = "<img src=x onerror=window.__xss=1>:latest"
PROFILE = {
    "architecture_id": "qwen35", "architecture_family": "hybrid_mamba_transformer", "confidence": "high",
    "dimensions": {
        "block_count": 32, "embedding_length": 4096, "feed_forward_length": 12288, "context_length": 262144,
        "parameter_count": 9653104368, "attention_heads": 16, "kv_heads": 4,
        "layer_types": (["linear_attention"] * 3 + ["full_attention"]) * 8,
    },
    "traits": {"state_space_or_mamba": True}, "memory_profile": {},
}


def model(name: str, size: float) -> dict[str, Any]:
    return {"name": name, "backend": "ollama", "ready": True, "size_bytes": int(size * GIB), "quantization": "Q4_K_M"}


class Agent:
    """Small stand-in for the local Agent, with a real dataset list."""

    def __init__(self) -> None:
        self.online = True
        self.datasets: list[dict[str, Any]] = []
        self.posts: list[tuple[str, dict[str, Any]]] = []
        self.reject_next = False

    def reply(self, method: str, url: str, body: str | None) -> tuple[int, dict[str, Any]]:
        parts = urlsplit(url)
        if parts.path == "/health":
            return 200, {"version": "0.31.96"}
        if parts.path == "/v1/telemetry/resources":
            return 200, {
                "cpu": {"name": "Test CPU", "usage_percent": 18, "logical_threads": 12},
                "memory": {"total_bytes": 16 * GIB, "used_bytes": 4 * GIB},
                "gpu": [{"name": "RX 5700 XT", "vram_total_bytes": 8 * GIB, "vram_used_bytes": 2 * GIB, "gpu_busy_percent": 12}],
            }
        if parts.path == "/v1/chat/models":
            return 200, {"online": True, "models": [model("qwen3.5:9b", 6), model("llama3.3:70b", 40), model(HOSTILE, 1)]}
        if parts.path == "/v1/chat/models/inspect":
            name = parse_qs(parts.query)["model"][0]
            return 200, {"model": name, "status": "received", "architecture_profile": PROFILE if name == "qwen3.5:9b" else None}
        if parts.path == "/v1/engine/model-studio/datasets" and method == "GET":
            return 200, {"datasets": self.datasets}
        if parts.path.startswith("/v1/engine/model-studio/datasets"):
            payload = json.loads(body or "{}")
            self.posts.append((parts.path, payload))
            if self.reject_next:
                self.reject_next = False
                return 400, {"error": "dataset_invalid_json_line"}
            if parts.path.endswith("/delete"):
                self.datasets = [item for item in self.datasets if item["dataset_id"] != payload["dataset_id"]]
                return 200, {"dataset": {}}
            created = {"dataset_id": "a" * 32, "name": payload["name"], "format": "chatml", "example_count": 2, "duplicate_count": 1, "size_bytes": 900}
            self.datasets.append(created)
            return 201, {"dataset": created}
        return 200, {}


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_args: Any) -> None:
        return


def main() -> int:
    artifacts = ROOT / "artifacts"
    artifacts.mkdir(exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(ROOT)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    origin = f"http://127.0.0.1:{server.server_address[1]}"
    agent = Agent()
    errors: list[str] = []
    cors = {"Access-Control-Allow-Origin": origin, "Access-Control-Allow-Headers": "*", "Access-Control-Allow-Methods": "*"}

    def handle(route: Any) -> None:
        request = route.request
        if not agent.online:
            route.abort()
        elif request.method == "OPTIONS":
            route.fulfill(status=204, headers=cors)
        else:
            status, payload = agent.reply(request.method, request.url, request.post_data)
            route.fulfill(status=status, headers=cors, json=payload)

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
            page.route("http://127.0.0.1:47653/**", handle)
            page.on("pageerror", lambda error: errors.append(str(error)))

            # Modelos: seleção pelo endereço, estimativa e anatomia.
            page.goto(f"{origin}/pages/engine.html?modelo=qwen3.5:9b")
            detail = page.locator("#engineModelDetail")
            expect(detail.locator("h2")).to_have_text("qwen3.5:9b")
            expect(detail).to_contain_text("9,7 bilhões")
            expect(detail).to_contain_text("Cabe na GPU")
            expect(detail.locator(".engine-layer-strip i")).to_have_count(32)
            expect(detail.locator(".engine-layer-strip i.is-full")).to_have_count(8)
            detail.get_by_role("button", name="Rede interna").click()
            expect(detail.locator(".engine-step h4")).to_have_text("Rede interna")
            expect(detail.locator(".engine-step")).to_contain_text("12.288")
            page.screenshot(path=str(artifacts / "engine-models.png"), full_page=True)

            # Busca, modelo grande demais e nome hostil tratado como texto.
            page.get_by_label("Buscar modelo instalado").fill("llama")
            expect(page.locator(".engine-model-row")).to_have_count(1)
            page.locator(".engine-model-row").click()
            expect(detail).to_contain_text("Não deve caber")
            expect(detail).to_contain_text("não informou sua estrutura")
            assert "modelo=llama3.3" in page.url, page.url
            page.get_by_label("Buscar modelo instalado").fill("onerror")
            page.locator(".engine-model-row").click()
            expect(detail.locator("h2")).to_have_text(HOSTILE)
            assert page.evaluate("window.__xss") is None, "model names must never run as markup"

            # Abas por teclado e endereço.
            page.locator("#engineTab-modelos").focus()
            page.keyboard.press("ArrowRight")
            expect(page.locator("#engineTab-dados")).to_be_focused()
            expect(page.locator("#enginePanel-dados")).to_be_visible()
            expect(page.locator("#enginePanel-modelos")).to_be_hidden()
            assert page.url.endswith("#dados"), page.url

            # Dados: erro preserva o formulário, importação e exclusão confirmada.
            expect(page.locator("#engineDatasetList")).to_contain_text("Nenhum conjunto importado")
            page.locator("#engineDatasetFile").set_input_files({"name": "exemplos.jsonl", "mimeType": "application/jsonl", "buffer": b'{"messages":[]}'})
            expect(page.locator("#engineDatasetName")).to_have_value("exemplos")
            agent.reject_next = True
            page.locator("#engineDatasetSubmit").click()
            expect(page.locator("#engineDatasetStatus")).to_contain_text("não é JSON válido")
            expect(page.locator("#engineDatasetName")).to_have_value("exemplos")
            page.locator("#engineDatasetSubmit").click()
            expect(page.locator("#engineDatasetStatus")).to_contain_text("2 exemplos")
            expect(page.locator(".engine-dataset")).to_have_count(1)
            page.get_by_role("button", name="Excluir exemplos").click()
            page.get_by_role("button", name="Cancelar").click()
            expect(page.locator(".engine-dataset")).to_have_count(1)
            page.get_by_role("button", name="Excluir exemplos").click()
            page.locator("#engineDatasetDelete button[value=delete]").click()
            expect(page.locator(".engine-dataset")).to_have_count(0)
            assert [path.rsplit("/", 1)[-1] for path, _ in agent.posts] == ["datasets", "datasets", "delete"], agent.posts

            # Computador.
            page.locator("#engineTab-computador").click()
            expect(page.locator("#engineResources")).to_contain_text("25%")
            expect(page.locator("#engineRuntimes")).to_contain_text("Ativo")

            # Sem transbordo horizontal em nenhuma aba.
            for width in VIEWPORTS:
                page.set_viewport_size({"width": width, "height": 900})
                for tab in ("modelos", "dados", "computador"):
                    page.locator(f"#engineTab-{tab}").click()
                    overflow = page.evaluate("document.documentElement.scrollWidth - innerWidth")
                    assert overflow <= 0, f"{tab} overflows by {overflow}px at {width}px"

            # Abrir a página no celular não pode rolar sozinha.
            page.set_viewport_size({"width": 390, "height": 844})
            page.goto(f"{origin}/pages/engine.html?modelo=qwen3.5:9b#modelos")
            expect(detail.locator("h2")).to_have_text("qwen3.5:9b")
            assert page.evaluate("scrollY") == 0, "the page must open at the top"

            # Agent desligado: mensagem clara e nenhuma leitura inventada.
            agent.online = False
            page.goto(f"{origin}/pages/engine.html")
            expect(page.locator("#engineModelList")).to_contain_text("Não foi possível conectar")
            page.locator("#engineTab-computador").click()
            expect(page.locator("#engineResources")).to_contain_text("Não foi possível conectar")
            assert "0%" not in page.locator("#enginePanel-computador").inner_text()
            assert not errors, errors
            browser.close()
        print("IA Engine Chromium checks passed.")
        return 0
    finally:
        server.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
