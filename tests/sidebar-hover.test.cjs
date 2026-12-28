"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");
const app = fs.readFileSync(path.join(root, "assets", "app.js"), "utf8");
const css = fs.readFileSync(path.join(root, "assets", "app.css"), "utf8");
const designTokens = fs.readFileSync(path.join(root, "assets", "design-tokens.css"), "utf8");

const start = app.indexOf("function setupSidebar(){");
const end = app.indexOf("\nfunction shellMarkup", start);
assert.ok(start >= 0 && end > start, "shared sidebar setup must exist");
const setup = app.slice(start, end);

assert.match(app, /SIDEBAR_PIN_KEY\s*=\s*"ialocal\.sidebar\.pinned-open\.v1"/);
assert.match(setup, /let pinnedExpanded=false/);
assert.match(setup, /sidebar\.addEventListener\("pointerenter"/);
assert.match(setup, /sidebar\.addEventListener\("pointerleave"/);
assert.match(setup, /event\.pointerType==="touch"/);
assert.match(setup, /keyboardNavigation/);
assert.match(setup, /sidebar\.addEventListener\("focusin"/);
assert.match(setup, /sidebar\.addEventListener\("focusout"/);
assert.match(setup, /saveLocalPreference\("sidebar_pinned_open",pinnedExpanded\)/);

assert.match(css, /\.brand-mark\{[^}]*width:56px[^}]*height:30px[^}]*overflow:hidden/);
assert.match(css, /\.brand-mark \.brand-logo\{[^}]*width:174px[^}]*height:174px/);
assert.match(css, /\.brand-mark \.brand-logo\{[^}]*top:50%;left:calc\(50% - 3px\)/, "the geometric mark crop must preserve optical centering within the source image");
assert.match(css, /@media\(min-width:781px\)\{body\.sidebar-collapsed \.sidebar-brand \.brand-mark\{margin-inline:auto;transform:translateX\(7px\)\}\}/, "the collapsed sidebar logo viewport must align with the full sidebar center");
assert.match(css, /body\.sidebar-collapsed \.app-shell\{grid-template-columns:var\(--sidebar-small\)/);
assert.match(css, /body\.sidebar-collapsed \.nav-label\{opacity:0;visibility:hidden/);
assert.match(css, /body\.sidebar-collapsed \.nav-group\{margin-top:22px\}/, "collapsed groups must preserve expanded-state vertical spacing");
assert.match(css, /\.app-shell\{[^}]*transition:grid-template-columns var\(--ui-motion-enter\) var\(--ui-motion-ease\)/);
assert.match(css, /\.nav-link\{[^}]*padding var\(--ui-motion-base\) ease,gap var\(--ui-motion-enter\) var\(--ui-motion-ease\)/);
assert.match(designTokens, /--ui-motion-enter:\s*240ms/);
assert.match(designTokens, /--ui-motion-base:\s*200ms/);
assert.match(css, /body\.sidebar-collapsed \.nav-text\{max-width:0;opacity:0;visibility:hidden/);
assert.match(css, /@media\(max-width:780px\)/);
assert.match(css, /\.sidebar\.open\{transform:translateX\(0\)\}/);

const pages = [
  "index.html",
  "pages/agents.html",
  "pages/chat.html",
  "pages/executors.html",
  "pages/hardware.html",
  "pages/library.html",
  "pages/model.html",
  "pages/models.html",
  "pages/overview.html",
  "pages/setup.html",
  "pages/software.html",
  "pages/storage.html",
  "pages/store.html"
];
const expectedNavigation = ["home","overview","models","store","agents","chat","executors","hardware","storage","library","software","setup"];
const navIcons = app.match(/const NAV_ICONS = \{([\s\S]*?)\n\};/);
const lucideIcons = app.match(/const LUCIDE_PATHS = \{([\s\S]*?)\n\};/);
assert.ok(navIcons && lucideIcons, "local navigation and Lucide icon maps must exist");
for (const match of navIcons[1].matchAll(/:\s*"([^"]+)"/g)) {
  const name = match[1];
  assert.ok(lucideIcons[1].includes(name + ":") || lucideIcons[1].includes('"' + name + '":'), "NAV_ICONS entry must resolve locally: " + name);
}
assert.match(app, /agents:\s*"users"/, "Agents should use the Lucide users icon");
assert.match(app, /users:\s*'<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"\/>/, "Lucide users path must be bundled locally");
assert.match(app, /function setupAgentsPage\(\)/, "Agents page must have explicit initialization");
assert.match(app, /if\(page==="agents"\)\{setupAgentsPage\(\);return;\}/, "Agents page must bypass unrelated inventory fallback states");

assert.ok(app.includes('codehub: "workflow"'), "CodeHub should use the balanced workflow glyph in the shared sidebar");
assert.ok(app.includes('workflow: \'<rect x="3"'), "the CodeHub workflow glyph must be bundled locally");
const navIconRendererStart = app.indexOf("function renderNavigationIcon(link)");
const navIconRendererEnd = app.indexOf("function renderNavigationIcons", navIconRendererStart + 1);
assert.ok(navIconRendererStart >= 0 && navIconRendererEnd > navIconRendererStart, "shared single-link navigation icon renderer must exist");
const navIconRenderer = app.slice(navIconRendererStart, navIconRendererEnd);
assert.ok(navIconRenderer.includes("NAV_ICONS[link.dataset.pageLink]"), "single-link renderer must use the canonical navigation icon map");
assert.ok(navIconRenderer.includes('lucideSvg(name, "lucide-icon")'), "single-link renderer must use the bundled Lucide SVG path");
const codehubNavigationStart = app.indexOf("function setupCodehubNavigation(){");
const codehubNavigationEnd = app.indexOf("function setupEngineNavigation", codehubNavigationStart + 1);
assert.ok(codehubNavigationStart >= 0 && codehubNavigationEnd > codehubNavigationStart, "CodeHub navigation setup must be isolated for regression checks");
const codehubNavigation = app.slice(codehubNavigationStart, codehubNavigationEnd);
const codehubInsertionIndex = codehubNavigation.indexOf('agents.insertAdjacentElement("afterend",link);');
const codehubIconRenderIndex = codehubNavigation.indexOf("renderNavigationIcon(link);");
assert.ok(codehubInsertionIndex >= 0 && codehubIconRenderIndex > codehubInsertionIndex, "the dynamically inserted CodeHub item must render through the shared single-link helper");
const codehubPage = fs.readFileSync(path.join(root, "pages", "codehub.html"), "utf8");
assert.match(codehubPage, /data-page-link="codehub"[^>]*title="Codehub"/, "the CodeHub page must expose its own navigation item");
assert.ok(codehubPage.includes("../assets/app.js?v=codehub-foundation-0.1.2&engineNav=0.1.0"), "the CodeHub page must bust the shared script cache after an icon change");

let sharedAppVersion = null;
for (const file of pages) {
  const html = fs.readFileSync(path.join(root, file), "utf8");
  assert.match(html, /id="sidebar"/, file + " must expose the shared sidebar");
  const brandAssetPath = file === "index.html" ? "Minimalist%20iA%20Geometric%20Logo.png" : "../Minimalist%20iA%20Geometric%20Logo.png";
  assert.ok(html.includes('<span class="brand-mark"><img class="brand-logo" src="' + brandAssetPath + '" alt="Símbolo geométrico iA"></span>'), file + " must use the geometric iA logo instead of the legacy text mark");
  assert.ok(html.includes("sidebarBrand=geometric-logo-centered-0.3.0"), file + " must bust the sidebar CSS cache");
  const navigation = [...html.matchAll(/data-page-link="([^"]+)"/g)].map(match => match[1]);
  assert.deepEqual(navigation, expectedNavigation, file + " must expose identical ordered navigation destinations");
  assert.match(html, /data-page-link="agents"[^>]*title="Agentes"/, file + " must expose the Agents destination with the short label");
  const scriptMatch = html.match(/(?:\.\.\/)?assets\/app\.js\?v=([a-z0-9.-]+)/);
  assert.ok(scriptMatch, file + " must load the versioned shared application script");
  if (sharedAppVersion === null) sharedAppVersion = scriptMatch[1];
  assert.equal(scriptMatch[1], sharedAppVersion, file + " must use the same application asset version");
}
assert.equal(sharedAppVersion, "nanbeige43-catalog-0.1.1", "the shared application cache must be invalidated after the navigation renderer changes");

console.log("Sidebar hover and responsive navigation tests passed.");
