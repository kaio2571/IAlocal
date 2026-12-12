"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const root = path.join(__dirname, "..");
const html = fs.readFileSync(path.join(root, "pages", "storage.html"), "utf8");
const app = fs.readFileSync(path.join(root, "assets", "app.js"), "utf8");
const css = fs.readFileSync(path.join(root, "assets", "storage.css"), "utf8");
const agent = fs.readFileSync(path.join(root, "agent", "ialocal_agent.py"), "utf8");

for (const id of [
  "storageDiskList", "storageTreemap", "storageBreadcrumb", "storageEntryList",
  "storageBrowseStatus", "storageOverviewSummary", "storageEntryCount", "storageUpdatedAt"
]) {
  assert.ok(html.includes('id="' + id + '"'), "storage page must expose " + id);
}
assert.match(html, /storage-explorer-ux-0\.5\.0/);
assert.match(html, /Discos e modelos/);
assert.match(app, /\/v1\/storage\/overview/);
assert.match(app, /\/v1\/storage\/browse\?path=/);
assert.match(app, /data-storage-open=/);
assert.match(app, /storage-partition-segment/);
assert.match(app, /storage-partition-card/);
assert.match(app, /data-storage-volume-path=/);
assert.match(app, /partition_size_bytes/);
assert.match(app, /function storageVolumeForPath\(/);
assert.match(app, /function storagePathMatchesMountpoint\(/);
assert.match(app, /function renderStorageOverviewSummary\(/);
assert.match(app, /storageOverviewSummary/);
assert.match(app, /aria-valuenow=/);
assert.match(app, /storage-entry-main/);
assert.doesNotMatch(app, /renderStorageVolumes|storageVolumeList/);
assert.match(app, /function storageSquarify\(/);
assert.match(app, /data-storage-area-percent=/);
assert.match(app, /weightBytes/);
assert.doesNotMatch(app, /flex-basis:\x27\+pct\.toFixed\(4\)\+\x27%/);
assert.match(app, /window\.setInterval\(refreshStorageExplorer,10000\)/);
assert.match(app, /storageCurrentPath\.replace/);
assert.match(css, /\.storage-overview-summary/);
assert.match(css, /\.storage-stat-card/);
assert.match(css, /\.storage-partition-progress/);
assert.match(css, /\.storage-disk-card\{\s*gap:16px/);
assert.match(css, /\.storage-partition-card\{\s*position:relative/);
assert.match(css, /min-height:176px/);
assert.match(css, /\.storage-partition-open:focus-visible/);
assert.match(css, /@media\(max-width:620px\)/);
assert.match(css, /\.storage-treemap\{position:relative;display:block/);
assert.match(css, /\.storage-map-tile\{position:absolute/);
assert.doesNotMatch(css, /flex-wrap:wrap;gap:8px;width:100%/);
assert.match(css, /\.storage-map-tile\.is-directory/);
assert.match(css, /\.storage-partition-segment/);
assert.match(css, /\.storage-entry-row/);
assert.match(css, /@media\(max-width:620px\)/);
assert.match(css, /prefers-reduced-motion:reduce/);
assert.doesNotMatch(css, /\.storage-volume-list/);
assert.match(agent, /def collect_storage_overview\(/);
assert.match(agent, /def _valid_storage_mountpoints\(/);
assert.match(agent, /mountpoint_aliases/);
assert.match(agent, /partition_size_bytes/);
assert.match(agent, /def browse_storage_directory\(/);
assert.match(agent, /def _storage_directory_size\(/);
assert.match(agent, /storage_symlink_not_followed/);
assert.match(agent, /elif route == "\/v1\/storage\/overview":/);
assert.match(agent, /elif route == "\/v1\/storage\/browse":/);
console.log("Storage explorer visual and regression checks passed.");
