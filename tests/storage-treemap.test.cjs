"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");
const html = fs.readFileSync(path.join(root, "pages", "storage.html"), "utf8");
const app = fs.readFileSync(path.join(root, "assets", "app.js"), "utf8");
const css = fs.readFileSync(path.join(root, "assets", "app.css"), "utf8");
const agent = fs.readFileSync(path.join(root, "agent", "ialocal_agent.py"), "utf8");

for (const id of ["storageDiskList", "storageTreemap", "storageBreadcrumb", "storageEntryList", "storageBrowseStatus"]) {
  assert.ok(html.includes('id="' + id + '"'), "storage page must expose " + id);
}
assert.match(app, /\/v1\/storage\/overview/);
assert.match(app, /\/v1\/storage\/browse\?path=/);
assert.match(app, /data-storage-open=/);
assert.match(app, /storage-partition-segment/);
assert.match(app, /storage-partition-card/);
assert.match(app, /data-storage-volume-path=/);
assert.match(app, /partition_size_bytes/);
assert.match(app, /function storageVolumeForPath\(/);
assert.match(app, /function storagePathMatchesMountpoint\(/);
assert.doesNotMatch(app, /renderStorageVolumes|storageVolumeList/);
assert.match(app, /flex-basis:\x27\+pct\.toFixed\(4\)\+\x27%/);
assert.match(app, /window\.setInterval\(refreshStorageExplorer,10000\)/);
assert.match(app, /storageCurrentPath\.replace/);
assert.match(css, /\.storage-treemap/);
assert.match(css, /\.storage-map-tile\.is-directory/);
assert.match(css, /\.storage-partition-segment/);
assert.match(css, /\.storage-disk-card/);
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
console.log("Storage treemap regression checks passed.");
