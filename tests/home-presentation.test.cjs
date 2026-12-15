"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");
const html = fs.readFileSync(path.join(root, "index.html"), "utf8");
const css = fs.readFileSync(path.join(root, "assets", "home.css"), "utf8");
const app = fs.readFileSync(path.join(root, "assets", "app.js"), "utf8");

assert.match(html, /<body data-page="home">/);
assert.match(html, /<main class="content home-content">/);
assert.equal((html.match(/<h1\b/g) || []).length, 1, "home must contain exactly one title");
assert.match(html, /<h1 id="pageHeading">\s*<span class="home-title-line">Sob seu controle\.<\/span>\s*<\/h1>/);
assert.doesNotMatch(html, /<h1[^>]*>[\s\S]*?IA local\./, "the visible hero title must no longer include IA local");
assert.match(html, /<section class="home-hero" aria-labelledby="pageHeading">/);
assert.equal((html.match(/class="home-button home-button-primary"/g) || []).length, 1, "home must contain one primary action");
assert.match(html, /<a class="home-button home-button-primary" href="pages\/store\.html">Explorar modelos<\/a>/);
const main = html.slice(html.indexOf('<main class="content home-content">'), html.indexOf("</main>"));
assert.equal((main.match(/<a\b/g) || []).length, 1, "the landing content must expose only the model-store action");
assert.doesNotMatch(main, /pageDescription|home-visual|home-capabilities|home-process|home-environment|home-reach|home-divider|home-footer|scanButton|copyInstall|clearButton/);
assert.match(html, /assets\/home\.css\?v=home-background-0\.1\.1/);
assert.match(html, /href="pages\/store\.html"/);

const videoPosition = html.indexOf('id="homeIntroVideo"');
const titlePosition = html.indexOf('<h1 id="pageHeading">');
assert(videoPosition >= 0 && videoPosition < titlePosition, "the intro video must appear above the hero title");
assert.match(html, /<video id="homeIntroVideo"[^>]*autoplay[^>]*muted[^>]*playsinline/, "the intro video must start with muted autoplay");
assert.match(html, /<source src="HeyGen%20Video_original\.mp4" type="video\/mp4">/);
assert.match(html, /id="homeIntroVideoStart"[^>]*hidden/);
assert.match(html, /id="homeIntroVideoSound"[^>]*hidden/);
assert.doesNotMatch(html, /<video[^>]*\bloop(?:[=\s>])/i, "the intro video must not loop");
assert.match(html, /video\.muted = true/);
assert.match(html, /video\.muted = false/);
assert.match(html, /video\.volume = 1/);
assert.match(html, /video\.play\(\)/);
assert.match(html, /addEventListener\("ended"/);
assert.match(html, /playbackFinished = true/);
assert.match(html, /startAutomatically\(\)/);
assert.match(html, /Only show a start button if the browser blocks even muted autoplay/);
assert.match(html, /Ativar som/);
assert.doesNotMatch(html, /Reproduzir apresentação com som/);

assert.equal((css.match(/\.\.\/background\.webp/g) || []).length, 2, "desktop and mobile heroes must use the uploaded background.webp");
assert.doesNotMatch(css, /Futuristic%20Neural%20Circuit%20Chip\.png/, "the previous hero image must no longer be referenced");
assert.match(css, /font-family:"Orbitron",sans-serif/, "only the homepage headline should use the locally bundled Orbitron family");
assert.match(css, /font-weight:600/, "the homepage headline should use Orbitron SemiBold");
assert.match(css, /url\("fonts\/Orbitron-SemiBold\\.woff2"\)/, "Orbitron must load from the repository-local WOFF2 asset");
assert.match(css, /font-display:swap/, "the local display font should not block initial text rendering");
assert.match(css, /min-height:100vh/, "desktop hero must fill the visible workspace");
assert.match(css, /min-height:calc\(100dvh - 56px\)/, "mobile hero must account for the mobile navigation strip");
assert.match(css, /background-size:cover/, "the generated image must cover the hero");
const desktopPanelStart = css.indexOf("@media(min-width:781px){");
const desktopPanelEnd = css.indexOf(".home-hero-copy{", desktopPanelStart);
assert(desktopPanelStart >= 0 && desktopPanelEnd > desktopPanelStart, "desktop hero black panel must be defined above the hero copy");
const desktopPanelCss = css.slice(desktopPanelStart, desktopPanelEnd);
assert.match(desktopPanelCss, /width:38%;/, "desktop hero black panel must extend by five percentage points");
assert(desktopPanelCss.includes("background:linear-gradient(90deg,#000 0%,#000 86.8421%,transparent 100%);"), "the original 33% must remain solid black and only the added 5% must fade to transparent");
assert.match(css, /\.home-hero-copy\{position:relative;z-index:1;/, "hero content must render above the black panel");
assert.doesNotMatch(css, /radial-gradient|box-shadow|backdrop-filter|filter:\s*blur/i, "home hero must avoid decorative glow and glass effects");
assert.match(css, /\.home-button:focus-visible/);
assert.match(css, /@media\(max-width:780px\)/);
assert.match(css, /@media\(max-width:420px\)/);
assert.match(css, /@media\(prefers-reduced-motion:reduce\)/);
assert.match(css, /\.home-intro-video/);
const videoCss = css.slice(css.indexOf(".home-intro-video video{"), css.indexOf(".home-video-start{"));
assert.match(videoCss, /border:0;/, "the video frame must not display a border");
assert.doesNotMatch(videoCss, /border:\s*1px/, "the video frame must not retain a visible border");
assert.match(css, /\.home-video-start/);
assert.match(css, /\.home-video-sound/);

assert.match(app, /home:\["Início","IA local\. Sob seu controle\."/);
assert.match(app, /function setupHome\(payload\)/, "home inventory initialization must remain compatible with the simplified markup");

console.log("Home intro video hero tests passed.");
