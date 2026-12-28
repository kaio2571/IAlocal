#!/usr/bin/env python3
"""Real Chromium regression checks for the IA Engine Workbench layout."""

from __future__ import annotations

import json
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
VIEWPORTS = (1440, 1280, 1024, 768, 390, 320)
GIB = 1024 ** 3
MODEL_NAME = "qwen3.5:9b"

PROFILE = {
    "architecture_id": "qwen3_5",
    "architecture_family": "Qwen3.5",
    "model_class": "causal_lm",
    "confidence": "high",
    "detected_from": "browser fixture",
    "dimensions": {
        "block_count": 32,
        "embedding_length": 2560,
        "feed_forward_length": 9216,
        "vocabulary_size": 151936,
        "context_length": 12288,
        "parameter_count": 9100000000,
        "attention_heads": 32,
        "kv_heads": 8,
        "attention_head_dimension": 128,
        "full_attention_layers": 32,
        "linear_attention_layers": 0,
    },
    "traits": {
        "mixture_of_experts": False,
        "state_space_or_mamba": False,
        "linear_attention": False,
        "vision_input": False,
        "audio": False,
        "video": False,
        "diffusion": False,
    },
    "memory_profile": {
        "kv_strategy": "GQA",
        "weight_residency": "runtime dependent",
    },
    "supported_tasks": ["text-generation"],
}

MODEL = {
    "name": MODEL_NAME,
    "backend": "ollama",
    "provider": "ollama",
    "runtime": "Ollama",
    "family": "Qwen3.5",
    "parameter_size": "9B",
    "quantization": "Q4_K_M",
    "size_bytes": 5 * GIB,
    "ready": True,
    "architecture_profile": PROFILE,
}


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, _format: str, *_args: Any) -> None:
        return


def agent_payload(path: str) -> dict[str, Any]:
    if path == "/health":
        return {"status": "ok", "version": "0.31.96"}
    if path == "/v1/telemetry/resources":
        return {
            "schema_version": 1,
            "generated_at": "2026-12-27T12:00:00+00:00",
            "cpu": {"usage_percent": 18.0, "logical_threads": 12, "name": "Test CPU"},
            "memory": {
                "usage_percent": 44.0,
                "total_bytes": 16 * GIB,
                "used_bytes": 7 * GIB,
                "available_bytes": 9 * GIB,
            },
            "gpu": [{
                "vendor": "AMD",
                "name": "AMD Radeon RX 5700 XT",
                "vram_total_bytes": 8 * GIB,
                "vram_used_bytes": 2 * GIB,
                "vram_free_bytes": 6 * GIB,
                "gpu_busy_percent": 12.0,
                "temperature_celsius": 52.0,
            }],
            "scope": "local-read-only",
        }
    if path == "/v1/hardware":
        return {
            "hardware": {
                "gpus": [{
                    "vendor": "AMD",
                    "name": "AMD Radeon RX 5700 XT",
                    "vram_total_bytes": 8 * GIB,
                }]
            },
            "scope": "local-read-only",
        }
    if path == "/v1/chat/models":
        return {"online": True, "models": [MODEL]}
    if path == "/v1/chat/models/inspect":
        return {
            "model": MODEL_NAME,
            "source": "ollama_api_show",
            "status": "received",
            "architecture_profile": PROFILE,
            "execution_path": {"backend": "ollama"},
        }
    if path == "/v1/engine/model-studio/datasets":
        return {"datasets": [], "scope": "local-read-only"}
    if path == "/v1/models/gguf/runtime":
        return {"runtimes": [], "scope": "local-read-only"}
    if path == "/v1/experimental/models/status":
        return {"models": [], "scope": "local-read-only"}
    if path == "/v1/catalog/status":
        return {"status": "ok", "scope": "local-read-only"}
    if path == "/v1/settings/preferences":
        return {"exists": True, "settings": {}, "config_directory": "CI fixture"}
    return {"status": "ok", "scope": "local-read-only"}


def rect(node: Any) -> dict[str, float]:
    box = node.bounding_box()
    if box is None:
        raise AssertionError("Expected a visible element while measuring the layout")
    return {key: round(float(value), 2) for key, value in box.items()}


def assert_no_horizontal_overflow(page: Any, width: int) -> dict[str, Any]:
    page.set_viewport_size({"width": width, "height": 900})
    page.wait_for_timeout(80)
    metrics = page.evaluate(
        """() => {
          const viewport = innerWidth;
          const offenders = [...document.querySelectorAll('body *')].map(node => {
            const box = node.getBoundingClientRect();
            const style = getComputedStyle(node);
            return {
              tag: node.tagName.toLowerCase(),
              id: node.id,
              className: typeof node.className === 'string' ? node.className : '',
              left: Math.round(box.left),
              right: Math.round(box.right),
              width: Math.round(box.width),
              position: style.position
            };
          }).filter(item => item.width > 0 && item.position !== 'fixed' &&
            (item.left < -1 || item.right > viewport + 1)).slice(0, 12);
          return {
            viewport,
            document: document.documentElement.scrollWidth,
            body: document.body.scrollWidth,
            offenders
          };
        }"""
    )
    assert metrics["document"] <= width and metrics["body"] <= width, (
        f"IA Engine horizontal overflow at {width}px: {metrics}"
    )
    return metrics


def assert_toolbar_has_no_collisions(page: Any) -> dict[str, Any]:
    metrics = page.locator(".engine-workspace-toolbar").evaluate(
        """toolbar => {
          const box = node => {
            const r = node.getBoundingClientRect();
            return {left:r.left, right:r.right, top:r.top, bottom:r.bottom};
          };
          const main = toolbar.querySelector('.engine-workspace-toolbar-main');
          const actions = toolbar.querySelector('.engine-workspace-toolbar-actions');
          const a = box(main), b = box(actions);
          const intersects = a.left < b.right - 1 && a.right > b.left + 1 &&
            a.top < b.bottom - 1 && a.bottom > b.top + 1;
          const controls = [...actions.children].filter(node => {
            const r = node.getBoundingClientRect();
            return r.width > 0 && r.height > 0;
          }).map(node => ({label:node.textContent.trim(), ...box(node)}));
          const collisions = [];
          for (let i = 0; i < controls.length; i++) {
            for (let j = i + 1; j < controls.length; j++) {
              const x = controls[i], y = controls[j];
              if (x.left < y.right - 1 && x.right > y.left + 1 &&
                  x.top < y.bottom - 1 && x.bottom > y.top + 1) {
                collisions.push([x.label, y.label]);
              }
            }
          }
          return {main:a, actions:b, height:toolbar.getBoundingClientRect().height,
            mainActionOverlap:intersects, actionCollisions:collisions};
        }"""
    )
    assert not metrics["mainActionOverlap"] and not metrics["actionCollisions"], (
        f"IA Engine workspace toolbar elements overlap at 1280px: {metrics}"
    )
    return metrics


def inspect_svg_node_geometry(page: Any) -> dict[str, Any]:
    metrics = page.locator("#engineGraphNodes").evaluate(
        """root => {
          const nodes = [...root.querySelectorAll('g.engine-svg-node')];
          const cluster = root.querySelector(':scope > rect.engine-svg-cluster');
          const failures = [];
          const checked = [];
          const overlaps = (a, b) =>
            a.x < b.x + b.width - 0.5 && a.x + a.width > b.x + 0.5 &&
            a.y < b.y + b.height - 0.5 && a.y + a.height > b.y + 0.5;
          for (const node of nodes) {
            const rect = node.querySelector(':scope > rect');
            const localBounds = rect.getBBox();
            const bounds = {
              x:Number(node.dataset.nodeX) - localBounds.width / 2,
              y:Number(node.dataset.nodeY),
              width:localBounds.width,
              height:localBounds.height
            };
            const title = node.querySelector('.engine-svg-node-title');
            const badge = node.querySelector('.engine-svg-node-provenance');
            const texts = [...node.querySelectorAll(':scope > text')].map(text => ({
              className: text.getAttribute('class') || '',
              box: text.getBBox()
            }));
            if (bounds.width > 120.5 || bounds.width < 71.5 || bounds.height > 25.5 || bounds.height < 24.5) {
              failures.push({node:node.dataset.engineNode,type:'node-card-width-changed',
                width:bounds.width,height:bounds.height});
            }
            if (!title || !badge || title.getAttribute('y') !== badge.getAttribute('y')) {
              failures.push({node:node.dataset.engineNode,type:'provenance-not-inline'});
            }
            const provenance=badge?.textContent.trim();
            const accessibleLabel=node.getAttribute('aria-label')||'';
            if (!['P','C'].includes(provenance)) {
              failures.push({node:node.dataset.engineNode,type:'missing-compact-provenance-marker',
                value:provenance});
            }
            if (title?.getBBox().width <= 0) {
              failures.push({node:node.dataset.engineNode,type:'empty-node-title'});
            }
            if ((provenance==='P'&&!accessibleLabel.includes('PERFIL · NÃO MEDIDO')) ||
                (provenance==='C'&&!accessibleLabel.includes('FLUXO · CONCEITUAL'))) {
              failures.push({node:node.dataset.engineNode,type:'provenance-not-accessible',
                provenance,accessibleLabel});
            }
            for (const item of texts) {
              const b = item.box;
              if (b.x < localBounds.x + 6 || b.x + b.width > localBounds.x + localBounds.width - 5 ||
                  b.y < localBounds.y + 1 || b.y + b.height > localBounds.y + localBounds.height - 1) {
                failures.push({node:node.dataset.engineNode,type:'text-outside-card',
                  className:item.className,textBox:{x:b.x,y:b.y,width:b.width,height:b.height},
                  card:{x:localBounds.x,y:localBounds.y,width:localBounds.width,height:localBounds.height}});
              }
            }
            for (let i = 0; i < texts.length; i++) {
              for (let j = i + 1; j < texts.length; j++) {
                if (overlaps(texts[i].box, texts[j].box)) {
                  failures.push({node:node.dataset.engineNode,type:'text-overlap',
                    first:texts[i].className,second:texts[j].className});
                }
              }
            }
            checked.push(node.dataset.engineNode);
          }
          const clusterBox = cluster?.getBBox();
          const svg = document.querySelector('#engineGraphSvg');
          const view = svg?.viewBox.baseVal;
          if (view) {
            for (const node of nodes) {
              const rect = node.querySelector(':scope > rect').getBBox();
              const box = {x:Number(node.dataset.nodeX)-rect.width/2,y:Number(node.dataset.nodeY),
                width:rect.width,height:rect.height};
              if (box.x < view.x || box.y < view.y || box.x + box.width > view.x + view.width ||
                  box.y + box.height > view.y + view.height) {
                failures.push({node:node.dataset.engineNode,type:'outside-viewbox'});
              }
            }
          }
          if (!clusterBox || clusterBox.width > 380.5 || clusterBox.height > 270.5) {
            failures.push({type:'oversized-transformer-cluster',
              width:clusterBox?.width,height:clusterBox?.height});
          }
          const widths = nodes.map(node => Math.round(node.querySelector(':scope > rect').getBBox().width));
          const canvasNode = document.querySelector('#engineGraphViewport');
          const boardNode = document.querySelector('.engine-workspace-graph');
          const canvas = canvasNode?.getBoundingClientRect();
          const board = boardNode?.getBoundingClientRect();
          const boardParts = boardNode ? [...boardNode.children].map(node => ({
            className:typeof node.className === 'string' ? node.className : node.tagName,
            height:Math.round(node.getBoundingClientRect().height)
          })) : [];
          const grid=boardNode?.parentElement;
          const gridRect=grid?.getBoundingClientRect();
          const gridStyle=grid?getComputedStyle(grid):null;
          const tracks=gridStyle?(gridStyle.gridTemplateColumns.match(/[0-9.]+px/g)||[]).map(value=>parseFloat(value)):[];
          const gap=gridStyle?parseFloat(gridStyle.columnGap)||0:0;
          let graphTrackWidth=0,trackStart=gridRect?.left||0;
          for(const trackWidth of tracks){
            if(board&&board.left>=trackStart-1&&board.right<=trackStart+trackWidth+1){graphTrackWidth=trackWidth;break;}
            trackStart+=trackWidth+gap;
          }
          return {
            canvas:{width:Math.round(canvas?.width||0),height:Math.round(canvas?.height||0)},
            boardHeight:Math.round(board?.height||0),
            graphPanelWidth:Math.round(board?.width||0),
            graphTrackWidth:Math.round(graphTrackWidth),
            graphPanelWidthRatio:graphTrackWidth?(board.width/graphTrackWidth):null,
            boardParts,
            nodeCount:nodes.length,checked,failures,
            nodeWidths:widths,
            uniqueNodeWidths:[...new Set(widths)].length,
            maxNodeWidth:Math.max(0,...widths),
            maxNodeHeight:Math.max(0,...nodes.map(node=>node.querySelector(':scope > rect').getBBox().height)),
            cluster:clusterBox?{width:clusterBox.width,height:clusterBox.height}:null,
            viewBox:document.querySelector('#engineGraphSvg')?.getAttribute('viewBox')
          };
        }"""
    )
    assert metrics["nodeCount"] >= 7, f"Expected the complete macro inference graph: {metrics}"
    assert metrics["maxNodeWidth"] <= 120.5, f"Graph node cards must retain their original 120px maximum: {metrics}"
    assert min(metrics["nodeWidths"]) >= 71.5, f"Graph node cards must retain their original 72px minimum: {metrics}"
    assert metrics["maxNodeHeight"] <= 25.5, f"Half-size graph nodes must stay within 25px: {metrics}"
    assert metrics["uniqueNodeWidths"] >= 3, f"Node widths must adapt to content: {metrics}"
    assert not metrics["failures"], f"SVG graph geometry is clipped, oversized, or overlapping: {metrics}"
    return metrics

def main() -> int:
    artifacts = ROOT / "artifacts"
    artifacts.mkdir(exist_ok=True)
    requests: list[dict[str, str]] = []
    page_errors: list[str] = []
    console_errors: list[str] = []

    server = ThreadingHTTPServer(
        ("127.0.0.1", 0),
        partial(QuietHandler, directory=str(ROOT)),
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    origin = f"http://127.0.0.1:{server.server_address[1]}"

    def agent_mock(route: Any) -> None:
        request = route.request
        parsed = urlsplit(request.url)
        path = parsed.path
        headers = {
            "Access-Control-Allow-Origin": origin,
            "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type, X-IAlocal-Client",
            "Access-Control-Allow-Private-Network": "true",
            "Access-Control-Max-Age": "600",
            "Vary": "Origin",
        }
        if request.method.upper() == "OPTIONS":
            route.fulfill(status=204, headers=headers, body="")
            return
        requests.append({"method": request.method.upper(), "path": path})
        if request.method.upper() == "GET":
            payload = agent_payload(path)
            route.fulfill(
                status=200,
                headers={**headers, "Content-Type": "application/json"},
                body=json.dumps(payload),
            )
            return
        if request.method.upper() == "POST" and path == "/v1/settings/preferences":
            route.fulfill(
                status=200,
                headers={**headers, "Content-Type": "application/json"},
                body=json.dumps({"exists": True, "settings": {}, "config_directory": "CI fixture"}),
            )
            return
        route.fulfill(
            status=405,
            headers={**headers, "Content-Type": "application/json"},
            body=json.dumps({"error": "method_not_allowed_in_browser_fixture"}),
        )

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(
                viewport={"width": 1280, "height": 900},
                device_scale_factor=1,
                reduced_motion="reduce",
            )
            context.add_init_script(
                "localStorage.clear(); sessionStorage.clear();"
            )
            page = context.new_page()
            page.route("http://127.0.0.1:47653/**", agent_mock)
            page.route(
                "https://**/*",
                lambda route: route.fulfill(
                    status=200,
                    content_type=(
                        "text/css"
                        if urlsplit(route.request.url).path.lower().endswith(".css")
                        else "application/javascript"
                    ),
                    body="/* external dependency excluded from deterministic UI smoke */",
                ),
            )
            page.on("pageerror", lambda error: page_errors.append(str(error)))
            page.on(
                "console",
                lambda message: console_errors.append(message.text)
                if message.type == "error"
                else None,
            )

            response = page.goto(
                f"{origin}/pages/engine.html",
                wait_until="domcontentloaded",
                timeout=30000,
            )
            assert response and response.status == 200, "IA Engine page failed to load"
            page.locator("#engineStartModelList [data-engine-start-model]").first.wait_for(
                state="visible", timeout=15000
            )
            model_card = page.locator(
                f'#engineStartModelList [data-engine-start-model="{MODEL_NAME}"]'
            )
            assert model_card.count() == 1, "The fixture model must appear exactly once"
            model_card.click()
            page.wait_for_function(
                "() => document.querySelector('#engineWorkspaceContent')?.hidden === false",
                timeout=10000,
            )
            page.locator("#engineGraphNodes .engine-svg-node").first.wait_for(
                state="attached", timeout=10000
            )
            page.wait_for_function(
                "() => document.querySelector('#engineGraphProvenance')?.dataset.state === 'verified'",
                timeout=10000,
            )
            page.locator("#engineWorkspaceAgentStatus[data-state='ok']").wait_for(
                state="visible", timeout=10000
            )

            page.set_viewport_size({"width": 1280, "height": 900})
            page.wait_for_timeout(120)
            toolbar_metrics = assert_toolbar_has_no_collisions(page)
            assert toolbar_metrics["height"] <= 116, (
                f"Compact workspace toolbar must stay within 116px at 1280px: {toolbar_metrics}"
            )
            graph_metrics = inspect_svg_node_geometry(page)
            rail_metrics = page.locator(".engine-workspace-structure").evaluate(
                """panel => {
                  const grid=panel.parentElement;
                  const content=panel.closest(".engine-content");
                  const workspace=content?.parentElement;
                  const details=grid.querySelector(".engine-workspace-details");
                  const graph=grid.querySelector(".engine-workspace-graph");
                  const gridRect=grid.getBoundingClientRect();
                  const contentRect=content.getBoundingClientRect();
                  const workspaceRect=workspace.getBoundingClientRect();
                  const columns=getComputedStyle(grid).gridTemplateColumns.split(" ").map(value=>parseFloat(value));
                  const previousMiddleWidth=contentRect.width-292.5-286-24;
                  const expectedGraphWidth=previousMiddleWidth*.7;
                  const expectedStructureWidth=gridRect.width*.15+227.525;
                  const expectedDetailsWidth=gridRect.width*.15+221.025;
                  const structureRect=panel.getBoundingClientRect();
                  const graphRect=graph.getBoundingClientRect();
                  const detailsRect=details.getBoundingClientRect();
                  return {
                    structureWidth:structureRect.width,
                    expectedStructureWidth,
                    detailsWidth:detailsRect.width,
                    expectedDetailsWidth,
                    gap:parseFloat(getComputedStyle(grid).columnGap),
                    middleWidth:columns[1],
                    expectedMiddleWidth:expectedGraphWidth,
                    graphWidth:graphRect.width,
                    expectedGraphWidth,
                    graphLeft:graphRect.left,
                    expectedGraphLeft:gridRect.left+expectedStructureWidth+2,
                    structureToGraphGap:graphRect.left-structureRect.right,
                    graphToDetailsGap:detailsRect.left-graphRect.right,
                    leftMargin:gridRect.left-workspaceRect.left,
                    rightMargin:workspaceRect.right-gridRect.right
                  };
                }"""
            )
            assert abs(rail_metrics["structureWidth"]-rail_metrics["expectedStructureWidth"])<=1, (
                f"Left rail must absorb the unused left side of the old graph track: {rail_metrics}"
            )
            assert abs(rail_metrics["detailsWidth"]-rail_metrics["expectedDetailsWidth"])<=1, (
                f"Right rail must absorb the unused right side of the old graph track: {rail_metrics}"
            )
            assert abs(rail_metrics["gap"]-2)<=0.1, (
                f"Grid track gap must be 2px: {rail_metrics}"
            )
            assert abs(rail_metrics["middleWidth"]-rail_metrics["expectedGraphWidth"])<=1, (
                f"Middle track must match the original graph panel width: {rail_metrics}"
            )
            assert abs(rail_metrics["graphWidth"]-rail_metrics["expectedGraphWidth"])<=1, (
                f"Central graph panel must retain its original physical width: {rail_metrics}"
            )
            assert abs(rail_metrics["graphLeft"]-rail_metrics["expectedGraphLeft"])<=1, (
                f"Central graph panel must retain its original horizontal position: {rail_metrics}"
            )
            assert abs(rail_metrics["structureToGraphGap"]-2)<=0.5, (
                f"Actual border gap from structure to graph must be 2px: {rail_metrics}"
            )
            assert abs(rail_metrics["graphToDetailsGap"]-2)<=0.5, (
                f"Actual border gap from graph to details must be 2px: {rail_metrics}"
            )
            assert 1.5<=rail_metrics["leftMargin"]<=2.5 and 1.5<=rail_metrics["rightMargin"]<=2.5, (
                f"Workspace must keep exactly 2px outer lateral margins: {rail_metrics}"
            )
            assert 0.98 <= graph_metrics["graphPanelWidthRatio"] <= 1.02, (
                f"Desktop graph must fill its recalculated track with no visible empty grid area: {graph_metrics}"
            )
            assert graph_metrics["viewBox"].split()[-2:] == ["1000", "500"], (
                f"Macro graph must use the reduced logical canvas: {graph_metrics}"
            )
            assert 588 <= graph_metrics["canvas"]["height"] <= 650 and graph_metrics["boardHeight"] >= 700, (
                f"Desktop graph board must remain compact without clipping nodes: {graph_metrics}"
            )
            graph_toggle = page.locator("#engineGraphDetailsToggle")
            assert not graph_toggle.is_disabled(), "fixture architecture profile must enable internal graph details"
            graph_toggle.click()
            page.wait_for_function(
                "() => document.querySelector('#engineGraphDetailsToggle')?.getAttribute('aria-expanded') === 'true'"
            )
            expanded_graph_metrics = inspect_svg_node_geometry(page)
            assert expanded_graph_metrics["viewBox"].split()[-2:] == ["1000", "645"], (
                f"Expanded graph must use its compact expanded bounds: {expanded_graph_metrics}"
            )
            assert 588 <= expanded_graph_metrics["canvas"]["height"] <= 650, (
                f"Expanded graph must fit the bounded desktop canvas: {expanded_graph_metrics}"
            )
            assert expanded_graph_metrics["nodeCount"] >= graph_metrics["nodeCount"] + 2, (
                f"Expanded graph must expose Attention and MLP without inflating the node cards: {expanded_graph_metrics}"
            )
            assert expanded_graph_metrics["cluster"]["height"] > graph_metrics["cluster"]["height"], (
                f"Expanded Transformer cluster must contain its internal operations: {expanded_graph_metrics}"
            )
            graph_toggle.click()
            page.wait_for_function(
                "() => document.querySelector('#engineGraphDetailsToggle')?.getAttribute('aria-expanded') === 'false'"
            )
            drag_node = page.locator('#engineGraphNodes [data-engine-node="tokenizer"]')
            drag_node.scroll_into_view_if_needed()
            before_drag = drag_node.evaluate(
                "node => ({x:Number(node.dataset.nodeX),y:Number(node.dataset.nodeY)})"
            )
            drag_box = drag_node.bounding_box()
            assert drag_box, "Tokenizer node must expose a draggable hit area"
            page.mouse.move(drag_box["x"] + drag_box["width"] / 2, drag_box["y"] + drag_box["height"] / 2)
            page.mouse.down()
            page.mouse.move(
                drag_box["x"] + drag_box["width"] / 2 + 56,
                drag_box["y"] + drag_box["height"] / 2 + 32,
                steps=6,
            )
            page.mouse.up()
            page.wait_for_function(
                """(before) => {
                  const node=document.querySelector('#engineGraphNodes [data-engine-node="tokenizer"]');
                  return node && Number(node.dataset.nodeX)>before.x+25 && Number(node.dataset.nodeY)>before.y+10;
                }""",
                arg=before_drag,
                timeout=10000,
            )
            after_drag = drag_node.evaluate(
                "node => ({x:Number(node.dataset.nodeX),y:Number(node.dataset.nodeY)})"
            )
            assert after_drag["x"] > before_drag["x"] + 25 and after_drag["y"] > before_drag["y"] + 10, (
                f"Dragging a node must change its own graph coordinates: before={before_drag} after={after_drag}"
            )
            edge_geometry = page.locator(
                '#engineGraphEdges [data-edge-from="tokenizer"][data-edge-to="embedding"]'
            ).evaluate(
                r"""edge => {
                  const values=(edge.getAttribute('d')||'').match(/-?\d+(?:\.\d+)?/g).map(Number);
                  const source=document.querySelector('#engineGraphNodes [data-engine-node="tokenizer"]');
                  const target=document.querySelector('#engineGraphNodes [data-engine-node="embedding"]');
                  return {start:values.slice(0,2),end:values.slice(-2),
                    expectedStart:[Number(source.dataset.nodeX),Number(source.dataset.nodeY)+25],
                    expectedEnd:[Number(target.dataset.nodeX),Number(target.dataset.nodeY)]};
                }"""
            )
            assert all(abs(a-b)<0.2 for a,b in zip(edge_geometry["start"],edge_geometry["expectedStart"])), (
                f"Outgoing edge must follow the dragged node: {edge_geometry}"
            )
            assert all(abs(a-b)<0.2 for a,b in zip(edge_geometry["end"],edge_geometry["expectedEnd"])), (
                f"Edge target must stay attached to the next node: {edge_geometry}"
            )
            stored_positions = page.evaluate(
                """prefix => Object.entries(localStorage)
                  .filter(([key]) => key.startsWith(prefix))
                  .map(([,value]) => JSON.parse(value))""",
                "ialocal.engine.graph-node-positions.v1:",
            )
            assert stored_positions and any(
                abs(float(entry.get("tokenizer", {}).get("x", -9999)) - after_drag["x"]) < 0.2
                for entry in stored_positions
            ), f"Dragged node positions must persist in localStorage: {stored_positions}"

            page.locator("#engineGraphZoomIn").click()
            view_before_pan = page.locator("#engineGraphSvg").evaluate(
                "svg => ({x:svg.viewBox.baseVal.x,y:svg.viewBox.baseVal.y})"
            )
            pan_point = page.locator("#engineGraphViewport").evaluate(
                """viewport => {
                  const rect=viewport.getBoundingClientRect();
                  const candidates=[];
                  for(const x of [0.02,0.05,0.12,0.25,0.5,0.75,0.88,0.95,0.98]){
                    for(const y of [0.04,0.16,0.32,0.5,0.68,0.84,0.96])candidates.push([x,y]);
                  }
                  const inspected=[];
                  for(const [rx,ry] of candidates){
                    const x=rect.left+rect.width*rx,y=rect.top+rect.height*ry;
                    const target=document.elementFromPoint(x,y);
                    const inside=!!target&&viewport.contains(target);
                    const blocked=!!target?.closest("[data-engine-node],button");
                    inspected.push({
                      x:Math.round(rx*100),y:Math.round(ry*100),
                      inside,
                      target:target?target.tagName+"."+String(target.getAttribute("class")||""):"none",
                      blocked
                    });
                    if(inside&&!blocked)return {x,y,target:inspected[inspected.length-1].target};
                  }
                  return {missing:true,viewport:{left:rect.left,top:rect.top,width:rect.width,height:rect.height},
                    candidates:inspected};
                }"""
            )
            assert pan_point and not pan_point.get("missing", False), (
                f"Graph viewport must expose a blank hit area for plane panning: {pan_point}"
            )
            page.mouse.move(pan_point["x"], pan_point["y"])
            page.mouse.down()
            page.mouse.move(pan_point["x"] + 35, pan_point["y"] + 20, steps=4)
            page.mouse.up()
            view_after_pan = page.locator("#engineGraphSvg").evaluate(
                "svg => ({x:svg.viewBox.baseVal.x,y:svg.viewBox.baseVal.y})"
            )
            assert abs(view_after_pan["x"] - view_before_pan["x"]) > 0.1 or abs(
                view_after_pan["y"] - view_before_pan["y"]
            ) > 0.1, f"Background dragging must still pan the graph plane from {pan_point}: before={view_before_pan} after={view_after_pan}"
            page.locator("#engineGraphZoomReset").click()
            page.locator('#engineGraphNodes [data-engine-node="embedding"] > rect').click()
            page.wait_for_function(
                "() => document.querySelector('#engineSelectedNode')?.textContent.trim() === 'Embedding'"
            )
            page.wait_for_function(
                "() => document.querySelector('#enginePropertiesGroups')?.textContent.includes('Rótulo complementar') && document.querySelector('#enginePropertiesGroups')?.textContent.includes('Representação')"
            )
            node_meta_in_inspector = page.locator("#enginePropertiesGroups").inner_text()
            property_groups_metrics = page.locator("#enginePropertiesGroups").evaluate(
                """root => ({
                  groups:[...root.querySelectorAll("[data-property-group]")].map(group => ({
                    title:group.querySelector("summary")?.textContent.trim(),
                    open:group.open
                  })),
                  advancedOpen:document.querySelector("#enginePropertiesAdvanced")?.open === true
                })"""
            )
            assert property_groups_metrics["groups"] and not any(
                group["open"] for group in property_groups_metrics["groups"]
            ), f"Every property subdivision must start collapsed: {property_groups_metrics}"
            assert not property_groups_metrics["advancedOpen"], (
                f"Advanced engine details must start collapsed: {property_groups_metrics}"
            )

            tree_metrics = page.locator("#engineStructureDisclosure").evaluate(
                """node => {
                  const content=node.querySelector('.engine-structure-content');
                  return {
                    clientWidth:content.clientWidth,
                    scrollWidth:content.scrollWidth,
                    groupCount:content.querySelectorAll('.engine-tree-group').length,
                    itemCount:content.querySelectorAll('.engine-tree-item').length
                  };
                }"""
            )
            assert tree_metrics["scrollWidth"] <= tree_metrics["clientWidth"], (
                f"Model tree has horizontal overflow at 1280px: {tree_metrics}"
            )
            assert tree_metrics["groupCount"] >= 2 and tree_metrics["itemCount"] >= 7, (
                f"Model structure tree did not render the complete model outline: {tree_metrics}"
            )

            details_metrics = page.locator("#engineDetailsDisclosure").evaluate(
                """node => {
                  const panel=node.querySelector('#enginePropertiesPanel');
                  return {clientWidth:panel.clientWidth,scrollWidth:panel.scrollWidth,
                    title:node.querySelector('#engineSelectedNode')?.textContent.trim()};
                }"""
            )
            assert details_metrics["scrollWidth"] <= details_metrics["clientWidth"], (
                f"Model inspector has horizontal overflow at 1280px: {details_metrics}"
            )

            dock = page.locator(".engine-workspace-bottom")
            initial_size = dock.get_attribute("data-size")
            assert initial_size == "compact", (
                f"Resource dock must open compact by default, got {initial_size!r}"
            )
            assert dock.locator("#engineWorkspaceResources .engine-workspace-resource-card").count() == 4
            workspace_spacing = page.evaluate(
                """() => {
                  const graph=document.querySelector(".engine-workspace-graph");
                  const grid=document.querySelector(".engine-workspace-main-grid");
                  const dock=document.querySelector(".engine-workspace-bottom");
                  if(!graph||!grid||!dock)return null;
                  const g=graph.getBoundingClientRect(),m=grid.getBoundingClientRect(),d=dock.getBoundingClientRect();
                  return {
                    graphToDockGap:Math.round(d.top-g.bottom),
                    gridToDockGap:Math.round(d.top-m.bottom),
                    gridHeight:Math.round(m.height),
                    graphHeight:Math.round(g.height)
                  };
                }"""
            )
            assert workspace_spacing is not None, "Workspace graph, grid and bottom dock must all be measurable"
            assert -1 <= workspace_spacing["gridToDockGap"] <= 16, (
                f"Only the workspace's normal vertical gap may remain before the dock: {workspace_spacing}"
            )
            assert workspace_spacing["graphToDockGap"] <= 16, (
                f"Large empty main-grid area between the graph and dock must be removed: {workspace_spacing}"
            )
            compact_metrics = dock.evaluate(
                """node => ({
                  height:node.getBoundingClientRect().height,
                  panelHeight:node.querySelector('#engineWorkspaceResources').getBoundingClientRect().height,
                  cards:[...node.querySelectorAll('#engineWorkspaceResources .engine-workspace-resource-card')]
                    .map(card => ({height:card.getBoundingClientRect().height,
                      label:card.querySelector('h3')?.textContent.trim(),
                      value:card.querySelector('strong')?.textContent.trim(),
                      sparklineHidden:getComputedStyle(card.querySelector('.engine-resource-sparkline')).display === 'none'}))
                })"""
            )
            assert all(card["label"] and card["value"] for card in compact_metrics["cards"]), (
                f"Compact dock must retain the four live metric labels and values: {compact_metrics}"
            )
            assert all(card["sparklineHidden"] for card in compact_metrics["cards"]), (
                f"Compact dock must suppress expanded graphs and keep the layout short: {compact_metrics}"
            )

            dock.locator('[data-engine-dock-size="expanded"]').click()
            page.wait_for_function(
                "() => document.querySelector('.engine-workspace-bottom')?.dataset.size === 'expanded'"
            )
            expanded_height = dock.evaluate("(node) => node.getBoundingClientRect().height")
            dock.locator('[data-engine-dock-size="compact"]').click()
            page.wait_for_function(
                "() => document.querySelector('.engine-workspace-bottom')?.dataset.size === 'compact'"
            )
            compact_height = dock.evaluate("(node) => node.getBoundingClientRect().height")
            reduction = 1 - compact_height / max(1, expanded_height)
            assert reduction >= 0.20, (
                "Compact mode must reclaim at least 20% of the expanded dock footprint: "
                f"compact={compact_height:.1f}px expanded={expanded_height:.1f}px "
                f"reduction={reduction:.1%}"
            )

            page.screenshot(
                path=str(artifacts / "engine-workbench-desktop.png"),
                full_page=True,
                animations="disabled",
            )

            viewport_metrics = [
                assert_no_horizontal_overflow(page, width) for width in VIEWPORTS
            ]
            page.set_viewport_size({"width": 1024, "height": 900})
            page.wait_for_timeout(120)
            tablet_graph_metrics = inspect_svg_node_geometry(page)
            assert 0.68 <= tablet_graph_metrics["graphPanelWidthRatio"] <= 0.72, (
                f"Intermediate graph panel must be 30% narrower than its column: {tablet_graph_metrics}"
            )
            assert 549 <= tablet_graph_metrics["canvas"]["height"] <= 620 and tablet_graph_metrics["boardHeight"] >= 650, (
                f"Intermediate graph board must be 40% taller without clipping: {tablet_graph_metrics}"
            )

            page.set_viewport_size({"width": 390, "height": 844})
            page.wait_for_timeout(120)
            mobile_graph_metrics = inspect_svg_node_geometry(page)
            assert mobile_graph_metrics["graphPanelWidthRatio"] >= 0.98, (
                f"Mobile graph panel must remain full width: {mobile_graph_metrics}"
            )
            assert mobile_graph_metrics["viewBox"].split()[-2:] == ["560", "500"], (
                f"Mobile graph must use the compact responsive bounds: {mobile_graph_metrics}"
            )
            assert 280 <= mobile_graph_metrics["canvas"]["height"] <= 360 and mobile_graph_metrics["boardHeight"] <= 600, (
                f"Mobile graph board must shrink without cutting off the node flow: {mobile_graph_metrics}"
            )
            mobile_layout = page.locator(".engine-workspace-main-grid").evaluate(
                """node => ({
                  columns:getComputedStyle(node).gridTemplateColumns.split(' ').length,
                  rows:getComputedStyle(node).gridTemplateRows.split(' ').length,
                  graphTop:node.querySelector('.engine-workspace-graph').getBoundingClientRect().top,
                  structureTop:node.querySelector('.engine-workspace-structure').getBoundingClientRect().top,
                  detailsTop:node.querySelector('.engine-workspace-details').getBoundingClientRect().top
                })"""
            )
            assert mobile_layout["columns"] == 1, (
                f"Mobile Workbench columns must stack: {mobile_layout}"
            )
            assert (
                mobile_layout["graphTop"] < mobile_layout["structureTop"] <
                mobile_layout["detailsTop"]
            ), f"Mobile Workbench order must remain graph → structure → details: {mobile_layout}"
            page.screenshot(
                path=str(artifacts / "engine-workbench-mobile.png"),
                full_page=True,
                animations="disabled",
            )

            assert not page_errors, f"IA Engine JavaScript errors: {page_errors}"
            assert not console_errors, f"IA Engine browser console errors: {console_errors}"
            forbidden_mutations = [
                request for request in requests
                if request["method"] not in ("GET", "POST")
            ]
            assert not forbidden_mutations, (
                f"Unexpected Agent methods in the smoke fixture: {forbidden_mutations}"
            )
            assert all(
                request["method"] != "POST" or request["path"] == "/v1/settings/preferences"
                for request in requests
            ), f"Workbench must not invoke runtime or model mutations: {requests}"

            report = {
                "result": "PASS",
                "page": "IA Engine",
                "browser": "Chromium",
                "model_fixture": MODEL_NAME,
                "desktop_viewport": 1280,
                "responsive_viewports": list(VIEWPORTS),
                "toolbar": toolbar_metrics,
                "graph_svg": graph_metrics,
                "graph_svg_expanded": expanded_graph_metrics,
                "graph_svg_mobile": mobile_graph_metrics,
                "node_meta_in_inspector": node_meta_in_inspector,
                "model_tree": tree_metrics,
                "inspector": details_metrics,
                "dock": {
                    "default_size": initial_size,
                    "compact": compact_metrics,
                    "expanded_height_px": round(expanded_height, 2),
                    "compact_height_px": round(compact_height, 2),
                    "height_reduction_percent": round(reduction * 100, 2),
                },
                "mobile_layout": mobile_layout,
                "agent_requests": requests,
                "page_errors": page_errors,
                "console_errors": console_errors,
            }
            (artifacts / "ia-engine-workbench-browser.json").write_text(
                json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            print(json.dumps(report, ensure_ascii=False, indent=2))
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
