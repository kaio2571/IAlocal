#!/usr/bin/env python3
"""Chromium V2 regression checks for the local storage explorer."""
from __future__ import annotations
import json
import threading
from datetime import datetime, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
VIEWPORTS = (1440, 960, 768, 620, 390, 320)
GIB = 1024 ** 3

class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, _format: str, *_args: Any) -> None:
        return

def assert_no_horizontal_overflow(page: Any, width: int) -> dict[str, Any]:
    page.set_viewport_size({"width": width, "height": 900})
    metrics = page.evaluate(
        """() => ({
          viewport: innerWidth,
          document: document.documentElement.scrollWidth,
          body: document.body.scrollWidth,
          summaryColumns: getComputedStyle(document.querySelector('.storage-overview-summary')).gridTemplateColumns.split(' ').length,
          partitionColumns: getComputedStyle(document.querySelector('.storage-disk-partitions')).gridTemplateColumns.split(' ').length,
          offenders: [...document.querySelectorAll('body *')].map(node => {
            const rect = node.getBoundingClientRect();
            return {tag:node.tagName.toLowerCase(),id:node.id,className:typeof node.className==='string'?node.className:'',
              left:Math.round(rect.left),right:Math.round(rect.right),width:Math.round(rect.width)};
          }).filter(node => node.width>0 && (node.left < -1 || node.right > innerWidth + 1)).slice(0,12)
        })"""
    )
    assert metrics["document"] <= width and metrics["body"] <= width, (
        f"Horizontal overflow at {width}px: {metrics}"
    )
    return metrics

def main() -> int:
    (ROOT / "artifacts").mkdir(exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(ROOT)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    origin = f"http://127.0.0.1:{server.server_address[1]}"
    calls: list[str] = []
    now = datetime.now(timezone.utc).isoformat()
    disks = [
        {"name":"sda","path":"/dev/sda","model":"KINGSTON SA400S37240G","transport":"sata","size_bytes":int(223.57*GIB),
         "partitions":[
            {"name":"sda1","filesystem":"vfat","size_bytes":1*GIB,"mountpoints":["/boot"],"primary_mountpoint":"/boot"},
            {"name":"sda2","filesystem":"ext4","size_bytes":32*GIB,"mountpoints":["/"],"primary_mountpoint":"/"},
            {"name":"sda3","filesystem":"ext4","size_bytes":int(190.57*GIB),"mountpoints":["/home"],"primary_mountpoint":"/home"}]},
        {"name":"sdb","path":"/dev/sdb","model":"MCR-BM200-240","transport":"sata","size_bytes":int(223.57*GIB),
         "partitions":[{"name":"sdb1","filesystem":"ext4","size_bytes":int(223.57*GIB),"mountpoints":["/mnt/AILocal"],"primary_mountpoint":"/mnt/AILocal"}]}
    ]
    volumes = [
        {"mountpoint":"/boot","mountpoints":["/boot"],"disk_name":"sda","partition_name":"sda1","partition_size_bytes":1*GIB,"filesystem":"vfat","total_bytes":1*GIB,"used_bytes":int(.16*GIB),"free_bytes":int(.84*GIB)},
        {"mountpoint":"/","mountpoints":["/"],"disk_name":"sda","partition_name":"sda2","partition_size_bytes":32*GIB,"filesystem":"ext4","total_bytes":32*GIB,"used_bytes":int(27.37*GIB),"free_bytes":int(4.63*GIB)},
        {"mountpoint":"/home","mountpoints":["/home"],"disk_name":"sda","partition_name":"sda3","partition_size_bytes":int(190.57*GIB),"filesystem":"ext4","total_bytes":int(190.57*GIB),"used_bytes":int(97.23*GIB),"free_bytes":int(93.34*GIB)},
        {"mountpoint":"/mnt/AILocal","mountpoints":["/mnt/AILocal"],"disk_name":"sdb","partition_name":"sdb1","partition_size_bytes":int(223.57*GIB),"filesystem":"ext4","total_bytes":int(223.57*GIB),"used_bytes":int(113.5*GIB),"free_bytes":int(110.07*GIB)}
    ]
    overview = {"generated_at":now,"disks":disks,"volumes":volumes,"scope":"local-read-only"}

    def agent_mock(route: Any) -> None:
        request=route.request
        url=urlsplit(request.url)
        cors={"Access-Control-Allow-Origin":origin,"Access-Control-Allow-Methods":"GET, OPTIONS",
              "Access-Control-Allow-Headers":"Content-Type, X-IAlocal-Client","Access-Control-Max-Age":"600"}
        if request.method.upper()=="OPTIONS":
            route.fulfill(status=204,headers=cors,body="")
            return
        calls.append(url.path)
        if request.method.upper()=="GET" and url.path=="/v1/storage/overview":
            payload: Any=overview
        elif request.method.upper()=="GET" and url.path=="/v1/storage/browse":
            path=parse_qs(url.query).get("path",["/"])[0]
            if path=="/mnt/AILocal":
                entries=[
                    {"name":"AI","kind":"directory","size_bytes":int(82*GIB),"size_complete":True},
                    {"name":"Models","kind":"directory","size_bytes":int(24*GIB),"size_complete":True},
                    {"name":"catalog.sqlite3","kind":"file","size_bytes":44*1024*1024,"size_complete":True},
                    {"name":"current","kind":"symlink","size_bytes":0,"size_complete":True}]
            elif path=="/mnt/AILocal/AI":
                entries=[
                    {"name":"Cache","kind":"directory","size_bytes":int(18*GIB),"size_complete":True},
                    {"name":"Runtime","kind":"directory","size_bytes":int(12*GIB),"size_complete":False},
                    {"name":"README.md","kind":"file","size_bytes":2048,"size_complete":True}]
            else:
                entries=[
                    {"name":"home","kind":"directory","size_bytes":int(10*GIB),"size_complete":True},
                    {"name":"usr","kind":"directory","size_bytes":int(8*GIB),"size_complete":True},
                    {"name":"var","kind":"directory","size_bytes":int(4*GIB),"size_complete":True},
                    {"name":"vmlinuz","kind":"file","size_bytes":18*1024*1024,"size_complete":True}]
            payload={"path":path,"root":"/","entries":entries,"truncated":False,"generated_at":now,"scope":"local-read-only"}
        else:
            route.fulfill(status=404,headers=cors,body='{"error":"not_found"}')
            return
        route.fulfill(status=200,headers={**cors,"Content-Type":"application/json"},body=json.dumps(payload))

    try:
        with sync_playwright() as playwright:
            browser=playwright.chromium.launch()
            context=browser.new_context(viewport={"width":1440,"height":900})
            inventory={"mode":"agent","data":{"generated_at":now,
                "agent":{"version":"0.29.8","platform":{"system":"Linux","distribution":"Arch Linux"}},
                "models":[]},"scanned_at":now}
            context.add_init_script("localStorage.setItem('ialocal.inventory.v1', "+json.dumps(json.dumps(inventory))+");")
            page=context.new_page()
            page.route("http://127.0.0.1:47653/**",agent_mock)
            errors: list[str]=[]
            page.on("pageerror",lambda error:errors.append(str(error)))
            response=page.goto(f"{origin}/pages/storage.html",wait_until="domcontentloaded",timeout=30000)
            assert response and response.status==200,"Storage page must load"
            page.locator("#storageDiskList .storage-disk-card").first.wait_for(timeout=15000)
            page.locator("#storageCurrentTitle").wait_for(timeout=10000)

            assert page.locator("#storageOverviewSummary .storage-stat-card").count()==4
            assert page.locator("#storageDiskList .storage-disk-card").count()==2
            assert page.locator("#storageDiskList .storage-partition-card").count()==4
            assert page.locator("#storageDiskList .storage-partition-progress[role='progressbar']").count()==4
            disk_visual = page.locator("#storageDiskList .storage-disk-card").first.evaluate("""node => {
              const card = getComputedStyle(node);
              const partition = getComputedStyle(node.querySelector('.storage-partition-card'));
              const track = getComputedStyle(node.querySelector('.storage-disk-track'));
              return {diskRadius:card.borderRadius,partitionRadius:partition.borderRadius,
                partitionMinHeight:partition.minHeight,trackHeight:track.height,
                partitionBackground:partition.backgroundColor};
            }""")
            assert disk_visual["diskRadius"] == "15px", f"Disk visual treatment missing: {disk_visual}"
            assert disk_visual["partitionRadius"] == "12px", f"Partition visual treatment missing: {disk_visual}"
            assert disk_visual["partitionMinHeight"] == "176px", f"Partition cards must keep aligned height: {disk_visual}"
            assert disk_visual["trackHeight"] == "19px", f"Partition distribution track styling missing: {disk_visual}"
            assert page.locator("#storageTreemap .storage-map-tile").count()>=3
            assert page.locator("#storageEntryList .storage-entry-row").count()>=3
            assert page.locator("#storageEntryCount").inner_text().endswith("itens")
            page.screenshot(path=str(ROOT/"artifacts"/"storage-explorer-desktop.png"),full_page=True,animations="disabled")

            page.get_by_role("button",name="Explorar sdb1 em /mnt/AILocal").click()
            page.get_by_role("heading",name="AILocal").wait_for(timeout=10000)
            assert page.locator("#storageBreadcrumb button").count()==1
            assert page.locator("#storageTreemap").evaluate("(node) => getComputedStyle(node).position") == "relative"
            assert page.locator("#storageTreemap .storage-map-tile").evaluate_all("(nodes) => nodes.every(node => getComputedStyle(node).position === 'absolute')")
            proportionality = page.evaluate("""() => {
              const area = name => {
                const node = document.querySelector('#storageTreemap [data-storage-open="' + name + '"]');
                if (!node) return 0;
                const rect = node.getBoundingClientRect();
                return rect.width * rect.height;
              };
              return {ai:area('AI'), models:area('Models')};
            }""")
            measured_ratio = proportionality["ai"] / proportionality["models"]
            assert abs(measured_ratio - (82 / 24)) < 0.08, (
                f"Treemap rectangles must preserve measured size ratio 82:24, got {measured_ratio:.3f}"
            )
            page.locator('.storage-map-tile[data-storage-open="AI"]').click()
            page.get_by_role("heading",name="AI").wait_for(timeout=10000)
            page.locator("#storageBreadcrumb button").nth(1).wait_for(timeout=10000)
            assert page.locator("#storageBreadcrumb button").count()==2
            page.locator("#storageUpButton").click()
            page.get_by_role("heading",name="AILocal").wait_for(timeout=10000)

            viewport_metrics=[assert_no_horizontal_overflow(page,width) for width in VIEWPORTS]
            assert viewport_metrics[-2]["summaryColumns"]==2,f"Mobile summary must use two columns: {viewport_metrics[-2]}"
            assert viewport_metrics[-2]["partitionColumns"]==1,f"Mobile partitions must stack: {viewport_metrics[-2]}"
            page.set_viewport_size({"width":390,"height":844})
            page.screenshot(path=str(ROOT/"artifacts"/"storage-explorer-mobile.png"),full_page=True,animations="disabled")
            assert not errors,f"Storage explorer JavaScript errors: {errors}"
            assert "/v1/storage/overview" in calls and "/v1/storage/browse" in calls
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
    print("Storage explorer Chromium responsive and navigation checks passed.")
    return 0

if __name__=="__main__":
    raise SystemExit(main())
