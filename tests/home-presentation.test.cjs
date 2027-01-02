"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { readAppSource, readModule } = require("./helpers/frontend-source.cjs");

const root = path.join(__dirname, "..");
const html = fs.readFileSync(path.join(root, "index.html"), "utf8");
const css = fs.readFileSync(path.join(root, "assets", "home.css"), "utf8");
const app = readAppSource();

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
assert.match(html, /assets\/home\.css\?v=home-miniAI-openbar-0\.2\.0/);
assert.match(html, /href="pages\/store\.html"/);

const videoPosition = html.indexOf('id="homeIntroVideo"');
const titlePosition = html.indexOf('<h1 id="pageHeading">');
assert(titlePosition >= 0 && videoPosition > titlePosition, "keyboard and reading order must follow the visual title-before-video composition");
assert.match(html, /<video id="homeIntroVideo"[^>]*autoplay[^>]*muted[^>]*playsinline/, "the intro video must start with muted autoplay");
assert.match(html, /<source src="HeyGen%20Video_original\.mp4" type="video\/mp4">/);
assert.match(html, /id="homeIntroVideoStart"[^>]*hidden/);
assert.match(html, /id="homeIntroVideoSound"[^>]*hidden/);
assert.doesNotMatch(html, /<video[^>]*\bloop(?:[=\s>])/i, "the intro video must not loop");
const homeVideo = readModule("js/features/home-video.js");
assert.match(html, /<script type="module" src="assets\/js\/features\/home-video\.js"><\/script>/, "the intro video controller must load as its own module");
assert.doesNotMatch(html, /<script>/, "the home page must not carry inline scripts");
assert.match(homeVideo, /video\.muted = true/);
assert.match(homeVideo, /video\.muted = false/);
assert.match(homeVideo, /video\.volume = 1/);
assert.match(homeVideo, /video\.play\(\)/);
assert.match(homeVideo, /addEventListener\("ended"/);
assert.match(homeVideo, /playbackFinished = true/);
assert.match(homeVideo, /startAutomatically\(\)/);
assert.match(homeVideo, /Only show a start button if the browser blocks even muted autoplay/);
assert.match(html, /Ativar som/);
assert.doesNotMatch(html, /Reproduzir apresentação com som/);

assert.equal((css.match(/\.\.\/background\.webp/g) || []).length, 1, "the hero must retain the repository background asset exactly once");
assert.match(css, /background-size:cover/, "the existing hero background must continue covering the hero");
assert.match(css, /body\[data-page="home"\] \.topbar\{[\s\S]*border-radius:999px/, "desktop navigation must use the restrained Openbar-style pill");
assert.match(css, /backdrop-filter:blur\(16px\)/, "the desktop navigation pill must retain its subtle glass surface");
assert.match(css, /grid-template-areas:"title media" "action media"/, "desktop hero must pair copy and media in a two-column composition");
assert.match(css, /\.home-intro-video\{[\s\S]*grid-area:media/, "the existing introduction video must occupy the media panel");
assert.match(css, /\.home-hero h1\{[\s\S]*grid-area:title/, "the current title must remain the primary hero element");
assert.match(css, /\.home-button\{[\s\S]*grid-area:action/, "the current model-store action must remain the primary CTA");
assert.match(css, /border-radius:22px/, "the media panel must use the miniAI glass card radius");
assert.match(css, /background:rgba\(19,20,23,\.62\)/, "the media panel must use a restrained dark glass surface");
assert.match(css, /\.home-button:focus-visible/);
assert.match(css, /@media\(max-width:1050px\)/);
assert.match(css, /@media\(max-width:780px\)/);
assert.match(css, /grid-template-areas:"title" "media" "action"/, "mobile hero must stack title, video and action");
assert.match(css, /@media\(max-width:420px\)/);
assert.match(css, /@media\(prefers-reduced-motion:reduce\)/);
assert.doesNotMatch(css, /radial-gradient|drop-shadow/i, "the homepage must avoid decorative glow effects");
assert.match(css, /\.home-intro-video video\{/);
const videoCss = css.slice(css.indexOf(".home-intro-video video{"), css.indexOf(".home-button{"));
assert.match(videoCss, /border:0;/, "the video itself must remain frameless inside the glass media card");
assert.doesNotMatch(videoCss, /border:\s*1px/, "the video itself must not gain a second visible border");
assert.match(css, /\.home-video-start/);
assert.match(css, /\.home-video-sound/);

assert.match(app, /home:\["Início","IA local\. Sob seu controle\."/);
assert.match(app, /function setupHome\(payload\)/, "home inventory initialization must remain compatible with the simplified markup");

console.log("Home intro video hero tests passed.");
