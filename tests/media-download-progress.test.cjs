"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");
const app = fs.readFileSync(path.join(root, "assets", "app.js"), "utf8");
const store = fs.readFileSync(path.join(root, "pages", "store.html"), "utf8");
const css = fs.readFileSync(path.join(root, "assets", "app.css"), "utf8");
const iconRegistryStart = app.indexOf("const LUCIDE_PATHS = {");
const iconRegistryEnd = app.indexOf("const NAV_ICONS =", iconRegistryStart);
assert.ok(iconRegistryStart >= 0 && iconRegistryEnd > iconRegistryStart,
  "Lucide registry and renderer must be present in the shared application bundle");
const iconApi = new Function(app.slice(iconRegistryStart, iconRegistryEnd) +
  "; return {LUCIDE_PATHS,lucideSvg};")();
assert.ok(iconApi.LUCIDE_PATHS.download, "the Lucide download glyph must be registered");
const downloadSvg = iconApi.lucideSvg("download", "download-dock-test-icon");
assert.match(downloadSvg, /^<svg\b/);
assert.match(downloadSvg, /<path d="M21 15v4/);
assert.ok((downloadSvg.match(/<path\b/g) || []).length >= 3,
  "download icon must contain the tray, arrow and vertical stem paths");

const downloadIconNode = {dataset:{lucide:"download"},innerHTML:""};
const iconDocument = {querySelectorAll(selector) {
  return selector === "[data-lucide]" ? [downloadIconNode] : [];
}};
const renderStart = app.indexOf("function renderNavigationIcons()");
const renderEnd = app.indexOf("\nfunction setSidebarToggleIcon", renderStart);
assert.ok(renderStart >= 0 && renderEnd > renderStart, "data-lucide renderer must be available");
const renderIcons = new Function("document","lucideSvg",
  app.slice(renderStart, renderEnd) + "; return renderNavigationIcons;") (iconDocument, iconApi.lucideSvg);
renderIcons();
assert.equal(downloadIconNode.innerHTML, iconApi.lucideSvg("download", "lucide-icon"),
  "data-lucide=download must render the registered SVG through the shared renderer");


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
assert.match(css, /\.store-download-center\s*\{[^}]*height:\s*54px/s,
  "collapsed dock height must match its 52px toggle plus borders");
assert.match(css, /\.store-download-center\.is-expanded\s*\{[^}]*height:\s*var\(--store-download-expanded-height/s,
  "expanded dock height must be driven by measured content height");
assert.match(css, /\.store-download-center\.is-expanded\s*\{[^}]*max-height:min\(560px,calc\(100dvh - 36px/s,
  "desktop panel must be capped by available viewport height, not a vh fraction");
assert.doesNotMatch(css, /max-height:min\((?:56|62)dvh/,
  "fixed viewport fractions must not determine the panel's open height");
assert.match(app, /function measureExpandedHeight\(\)[\s\S]*content\.scrollHeight/s,
  "controller must measure the actual download content before animating");
assert.match(css, /\.store-download-center\s*\{[^}]*width:\s*20vw/s,
  "collapsed download dock must occupy 20% of the viewport width");
assert.match(css, /\.store-download-center\.is-expanded\s*\{[^}]*width:\s*50vw/s,
  "expanded download panel must occupy half of the desktop viewport");
assert.match(css, /body\.download-center-expanded \.workspace\s*\{[^}]*filter:\s*blur\(/s,
  "opening the download panel must blur the complete workspace");
assert.doesNotMatch(css, /body\.download-center-expanded \.sidebar/,
  "the navigation sidebar must remain crisp");
assert.match(css, /\.store-download-toggle-open[^}]*|\.store-download-toggle-icon/s,
  "collapsed dock must expose a dedicated centered download icon");
assert.match(store, /id="storeDownloadToggle"[^>]*aria-expanded="false"[^>]*aria-controls="storeDownloadContent"/,
  "download dock must expose an accessible expansion control");
assert.doesNotMatch(store, /<section id="storeDownloadCenter"[^>]*\shidden\b/,
  "the compact download dock must remain available when there are no active jobs");
assert.match(store, /<\/main><\/div>\s*<section id="storeDownloadCenter"/,
  "download overlay must sit outside the blurred workspace");
assert.match(app, /function setupStoreDownloadOverlay\(\)/,
  "download overlay interaction controller must be initialized");
assert.match(app, /setupStoreDownloadOverlay\(\);/,
  "download overlay controller must be wired to the Store page");
assert.match(css, /\.store-download-center\s*\{[^}]*inset-block-end:/s,
  "download center must stay at the bottom edge, respecting safe-area insets");
assert.match(css, /\.store-download-center\.is-expanded\s*\{[\s\S]*?backdrop-filter:blur\(32px\)/,
  "expanded download panel must use the refined glass surface");
assert.match(css, /\.store-download-content\s*\{[\s\S]*?display:grid;[\s\S]*?gap:15px/s,
  "expanded panel content must use a consistent vertical spacing rhythm");
assert.match(css, /\.store-download-center\.is-expanded \.store-download-content\s*\{[^}]*padding:22px 24px 22px/s,
  "expanded panel must provide balanced inner padding");
assert.match(css, /\.store-download-center\.is-expanded::before/,
  "glass highlight must be clipped to the panel geometry");
assert.match(css, /\.store-download-center \.media-download-job\s*\{[\s\S]*?border-radius:11px/,
  "download job cards must match the panel's layered glass surface");
assert.match(css, /\.store-download-center \.media-download-history\s*\{[\s\S]*?padding-top:13px/,
  "history must be visually separated from the active download area");
assert.match(css, /backdrop-filter:\s*blur\(22px\)/,
  "download center must use glassmorphism blur");
assert.match(css, /@media\(prefers-reduced-transparency:reduce\)[\s\S]*?backdrop-filter:none/,
  "glass panel must become opaque when reduced transparency is requested");
assert.match(css, /prefers-reduced-motion:reduce/,
  "download dock transitions must honor reduced-motion preferences");
assert.match(css, /\.store-download-center\[hidden\]\s*\{display:none!important\}/,
  "inactive download center must remain hidden");
assert.match(css, /@media\(max-width:780px\)[\s\S]*?\.store-download-center\s*\{[\s\S]*?width:calc\(100vw - 28px\)/,
  "overlay must expand to a usable width on narrow viewports");
assert.match(store, /app\.css\?v=download-panel-glass-v1\.1\.0/,
  "Store must request the updated stylesheet instead of a cached version");
assert.match(store, /app\.js\?v=download-content-height-v1\.3\.0/,
  "Store must request the updated interaction script instead of a cached version");

class FakeClassList {
  constructor(){this.values=new Set();}
  toggle(name,force){if(force===undefined)force=!this.values.has(name);if(force)this.values.add(name);else this.values.delete(name);return force;}
  contains(name){return this.values.has(name);}
  add(name){this.values.add(name);}
  remove(name){this.values.delete(name);}
}
class FakeElement {
  constructor(){this.handlers={};this.classList=new FakeClassList();this.dataset={};this.attributes={};this.blurCount=0;this.offsetHeight=54;this.clientHeight=52;this.scrollHeight=0;this.style={values:{},setProperty(name,value){this.values[name]=value;},removeProperty(name){delete this.values[name];}};}
  addEventListener(name,handler){(this.handlers[name]??=[]).push(handler);}
  emit(name,event={}){for(const handler of this.handlers[name]||[])handler(event);}
  setAttribute(name,value){this.attributes[name]=value;}
  blur(){this.blurCount++;}
  contains(target){return target===this||target===toggle;}
}
const center=new FakeElement(),toggle=new FakeElement(),content=new FakeElement(),body={classList:new FakeClassList()};
content.scrollHeight=320;
const documentMock={body};
const elements={storeDownloadCenter:center,storeDownloadToggle:toggle,storeDownloadContent:content};
const setupOverlay=new Function("$","document",app.slice(
  app.indexOf("function setupStoreDownloadOverlay(){"),
  app.indexOf("\nfunction setupModelStore(){",app.indexOf("function setupStoreDownloadOverlay(){"))
)+"; return setupStoreDownloadOverlay;") (id=>elements[id]||null,documentMock);
setupOverlay();
assert.equal(toggle.attributes["aria-expanded"],"false");
center.emit("pointerenter",{pointerType:"mouse"});
assert.equal(center.classList.contains("is-expanded"),true,"mouse hover expands the dock");
assert.equal(body.classList.contains("download-center-expanded"),true,"expanded dock activates workspace blur");
assert.equal(toggle.attributes["aria-expanded"],"true");
assert.equal(center.style.values["--store-download-expanded-height"],"322px",
  "panel target must use the measured content height plus the 2px border");
assert.equal(center.style.values.height,undefined,
  "temporary collapsed height must be cleared after the target is measured");
toggle.emit("click");
assert.equal(center.classList.contains("is-expanded"),false,"the X control closes a panel opened only by hover");
center.emit("pointerleave");
center.emit("pointerenter",{pointerType:"mouse"});
assert.equal(center.classList.contains("is-expanded"),true,"hover can reopen the dock after manual close");
content.scrollHeight=480;
center.emit("pointerleave");
center.emit("pointerenter",{pointerType:"mouse"});
assert.equal(center.style.values["--store-download-expanded-height"],"482px",
  "reopening must remeasure content after its height changes");
center.emit("pointerleave");
assert.equal(center.classList.contains("is-expanded"),false,"leaving the dock closes it");
center.emit("pointerenter",{pointerType:"touch"});
assert.equal(center.classList.contains("is-expanded"),false,"touch pointer hover is ignored; tapping the handle controls expansion");
toggle.emit("click");
assert.equal(center.classList.contains("is-expanded"),true,"tap/click pins the panel open");
center.emit("pointerleave");
assert.equal(center.classList.contains("is-expanded"),true,"pinned panel stays open after pointer leaves");
toggle.emit("click");
assert.equal(center.classList.contains("is-expanded"),false,"second click closes a pinned panel");
assert.equal(toggle.blurCount,2,"both hover-close and pinned-close release focus from the toggle");
center.emit("pointerleave");
center.emit("pointerenter",{pointerType:"mouse"});
assert.equal(center.classList.contains("is-expanded"),true);
center.emit("keydown",{key:"Escape",preventDefault(){}});
assert.equal(center.classList.contains("is-expanded"),false,"Escape closes the panel");
center.emit("pointerleave");
center.emit("focusin");
assert.equal(center.classList.contains("is-expanded"),true,"keyboard focus reveals the panel");
center.emit("focusout",{relatedTarget:null});
assert.equal(center.classList.contains("is-expanded"),false,"leaving the panel focus closes it");

console.log("Download lifecycle progress UI tests passed.");

  "download center must use glassmorphism blur");
assert.match(css, /@media\(prefers-reduced-transparency:reduce\)[\s\S]*?backdrop-filter:none/,
  "glass panel must become opaque when reduced transparency is requested");
assert.match(css, /prefers-reduced-motion:reduce/,
  "download dock transitions must honor reduced-motion preferences");
assert.match(css, /\.store-download-center\[hidden\]\s*\{display:none!important\}/,
  "inactive download center must remain hidden");
assert.match(css, /@media\(max-width:780px\)[\s\S]*?\.store-download-center\s*\{[\s\S]*?width:calc\(100vw - 28px\)/,
  "overlay must expand to a usable width on narrow viewports");
assert.match(store, /app\.css\?v=download-content-height-v1/,
  "Store must request the updated stylesheet instead of a cached version");
assert.match(store, /app\.js\?v=download-content-height-v1\.3\.0/,
  "Store must request the updated interaction script instead of a cached version");

class FakeClassList {
  constructor(){this.values=new Set();}
  toggle(name,force){if(force===undefined)force=!this.values.has(name);if(force)this.values.add(name);else this.values.delete(name);return force;}
  contains(name){return this.values.has(name);}
  add(name){this.values.add(name);}
  remove(name){this.values.delete(name);}
}
class FakeElement {
  constructor(){this.handlers={};this.classList=new FakeClassList();this.dataset={};this.attributes={};this.blurCount=0;this.offsetHeight=54;this.clientHeight=52;this.scrollHeight=0;this.style={values:{},setProperty(name,value){this.values[name]=value;},removeProperty(name){delete this.values[name];}};}
  addEventListener(name,handler){(this.handlers[name]??=[]).push(handler);}
  emit(name,event={}){for(const handler of this.handlers[name]||[])handler(event);}
  setAttribute(name,value){this.attributes[name]=value;}
  blur(){this.blurCount++;}
  contains(target){return target===this||target===toggle;}
}
const center=new FakeElement(),toggle=new FakeElement(),content=new FakeElement(),body={classList:new FakeClassList()};
content.scrollHeight=320;
const documentMock={body};
const elements={storeDownloadCenter:center,storeDownloadToggle:toggle,storeDownloadContent:content};
const setupOverlay=new Function("$","document",app.slice(
  app.indexOf("function setupStoreDownloadOverlay(){"),
  app.indexOf("\nfunction setupModelStore(){",app.indexOf("function setupStoreDownloadOverlay(){"))
)+"; return setupStoreDownloadOverlay;") (id=>elements[id]||null,documentMock);
setupOverlay();
assert.equal(toggle.attributes["aria-expanded"],"false");
center.emit("pointerenter",{pointerType:"mouse"});
assert.equal(center.classList.contains("is-expanded"),true,"mouse hover expands the dock");
assert.equal(body.classList.contains("download-center-expanded"),true,"expanded dock activates workspace blur");
assert.equal(toggle.attributes["aria-expanded"],"true");
assert.equal(center.style.values["--store-download-expanded-height"],"322px",
  "panel target must use the measured content height plus the 2px border");
assert.equal(center.style.values.height,undefined,
  "temporary collapsed height must be cleared after the target is measured");
toggle.emit("click");
assert.equal(center.classList.contains("is-expanded"),false,"the X control closes a panel opened only by hover");
center.emit("pointerleave");
center.emit("pointerenter",{pointerType:"mouse"});
assert.equal(center.classList.contains("is-expanded"),true,"hover can reopen the dock after manual close");
content.scrollHeight=480;
center.emit("pointerleave");
center.emit("pointerenter",{pointerType:"mouse"});
assert.equal(center.style.values["--store-download-expanded-height"],"482px",
  "reopening must remeasure content after its height changes");
center.emit("pointerleave");
assert.equal(center.classList.contains("is-expanded"),false,"leaving the dock closes it");
center.emit("pointerenter",{pointerType:"touch"});
assert.equal(center.classList.contains("is-expanded"),false,"touch pointer hover is ignored; tapping the handle controls expansion");
toggle.emit("click");
assert.equal(center.classList.contains("is-expanded"),true,"tap/click pins the panel open");
center.emit("pointerleave");
assert.equal(center.classList.contains("is-expanded"),true,"pinned panel stays open after pointer leaves");
toggle.emit("click");
assert.equal(center.classList.contains("is-expanded"),false,"second click closes a pinned panel");
assert.equal(toggle.blurCount,2,"both hover-close and pinned-close release focus from the toggle");
center.emit("pointerleave");
center.emit("pointerenter",{pointerType:"mouse"});
assert.equal(center.classList.contains("is-expanded"),true);
center.emit("keydown",{key:"Escape",preventDefault(){}});
assert.equal(center.classList.contains("is-expanded"),false,"Escape closes the panel");
center.emit("pointerleave");
center.emit("focusin");
assert.equal(center.classList.contains("is-expanded"),true,"keyboard focus reveals the panel");
center.emit("focusout",{relatedTarget:null});
assert.equal(center.classList.contains("is-expanded"),false,"leaving the panel focus closes it");

console.log("Download lifecycle progress UI tests passed.");
