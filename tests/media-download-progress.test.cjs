"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");
const app = fs.readFileSync(path.join(root, "assets", "app.js"), "utf8");
const store = fs.readFileSync(path.join(root, "pages", "store.html"), "utf8");
const css = fs.readFileSync(path.join(root, "assets", "app.css"), "utf8");

const start = app.indexOf("function mediaDownloadProgressModel(data={}){");
const end = app.indexOf("\nfunction setupMediaModelCatalog(){", start);
assert.ok(start >= 0 && end > start, "download progress model must be a pure top-level helper");
const model = new Function(app.slice(start, end) + "; return mediaDownloadProgressModel;")();

assert.deepEqual(model({
  status:"running", total_bytes:1000, downloaded_bytes:420,
  download_progress:42, progress:42, progress_schema_version:2, progress_indeterminate:false, overall_progress:14.7
}), {visible:true,indeterminate:false,percent:42,done:420,total:1000,stage:"download"});

const waiting = model({status:"running",total_bytes:1000,downloaded_bytes:0,progress:0,progress_schema_version:2,progress_indeterminate:true});
assert.equal(waiting.visible,true);
assert.equal(waiting.indeterminate,true);
assert.equal(waiting.percent,null);

const legacyAgent = model({status:"running",total_bytes:1000,downloaded_bytes:730,progress:73,progress_indeterminate:false});
assert.equal(legacyAgent.indeterminate,true, "legacy filesystem-size estimates must not be displayed as transfer progress");
assert.equal(legacyAgent.percent,null);

const preparingUnknown = model({status:"preparing",stage_progress:null,overall_progress:55,progress_indeterminate:true});
assert.equal(preparingUnknown.visible,true);
assert.equal(preparingUnknown.indeterminate,true);
assert.equal(preparingUnknown.percent,null);

const preparingStage = model({status:"preparing",stage_progress:18,overall_progress:57,progress_indeterminate:false});
assert.equal(preparingStage.percent,18, "runtime preparation uses only the current stage percentage");

for (const status of ["downloaded_unprepared","completed","ready","downloaded","failed","interrupted","cancelled"]) {
  const view = model({status,overall_progress:37.5,progress:100,stage_progress:100});
  assert.equal(view.visible,false, status + " must not display an active progress bar");
}

assert.match(app, /result\.attention/);
assert.match(app, /result\.history/);
assert.match(app, /mediaDownloadHistoryDetails/);
assert.match(app, /Retomar download/);
assert.match(app, /downloaded_unprepared/);
assert.match(store, /id="mediaDownloadHistory"/);
assert.match(css, /\.media-download-history-row/);
assert.match(app, /progressBar\.style\.width=bounded===null\?"":bounded\+"%"/,
  "Ollama indeterminate state must not fabricate a 32% width");
assert.match(css, /\.store-download-center\s*\{[^}]*position:\s*fixed/s,
  "download center must remain anchored to the viewport while the store scrolls");
assert.match(css, /\.store-download-center\s*\{[^}]*inset-inline-start:\s*50%/s,
  "desktop download center must be horizontally centered");
assert.match(css, /\.store-download-center\s*\{[^}]*width:\s*50vw/ s,
  "desktop download center must occupy half of the viewport width");
assert.match(css, /\.store-download-center\s*\{[^}]*inset-block-end:/s,
  "download center must stay at the bottom edge, respecting safe-area insets");
assert.match(css, /backdrop-filter:\s*blur\(20px\)/,
  "download center must use glassmorphism blur");
assert.match(css, /\.store-download-center\[hidden\]\s*\{display:none!important\}/,
  "inactive download center must remain hidden");
assert.match(css, /@media\(max-width:780px\)[\s\S]*?\.store-download-center\s*\{[\s\S]*?width:calc\(100vw - 24px\)/,
  "overlay must expand to a usable width on narrow viewports");
assert.match(store, /app\.css\?v=download-glass-overlay-0\.1\.0/,
  "Store must request the updated stylesheet instead of a cached version");
console.log("Download lifecycle progress UI tests passed.");
