const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.resolve(__dirname, "..");
const page = fs.readFileSync(path.join(root, "pages/codehub.html"), "utf8");
const app = fs.readFileSync(path.join(root, "assets/app.js"), "utf8");
const script = fs.readFileSync(path.join(root, "assets/codehub.js"), "utf8");
const css = fs.readFileSync(path.join(root, "assets/codehub.css"), "utf8");
const agent = fs.readFileSync(path.join(root, "agent/ialocal_agent.py"), "utf8");
const codehubRoutes = fs.readFileSync(path.join(root, "agent/backend/api/routes/codehub.py"), "utf8");
const adapter = fs.readFileSync(path.join(root, "agent/codehub.py"), "utf8");
const orchestrator = fs.readFileSync(path.join(root, "agent/codehub_orchestrator.py"), "utf8");

assert.match(page, /<!doctype html>/i, "Codehub must declare HTML5");
assert.match(page, /<html lang="pt-BR">/i, "Codehub must declare its document language");
assert.match(page, /<meta name="viewport"/i, "Codehub must include a responsive viewport");
assert.match(page, /<main\b/i, "Codehub must expose a main landmark");
assert.match(page, /<body data-page="codehub">/i, "Codehub page routing key is missing");
assert.match(page, /assets\/codehub\.css/i, "Codehub stylesheet is not referenced");
assert.match(page, /assets\/codehub\.js/i, "Codehub controller is not referenced");
assert.ok(page.indexOf("assets/codehub.js") < page.indexOf("assets/app.js"), "Codehub controller must load before app initialization");
assert.ok(page.includes("../assets/app.js?v=codehub-foundation-0.1.2&engineNav=0.1.0"), "CodeHub must load the cache-busted shared navigation renderer");
const navRendererStart = app.indexOf("function renderNavigationIcon(link)");
const navRendererEnd = app.indexOf("function renderNavigationIcons", navRendererStart + 1);
assert.ok(navRendererStart >= 0 && navRendererEnd > navRendererStart, "shared navigation must expose a reusable single-link icon renderer");
assert.ok(app.slice(navRendererStart, navRendererEnd).includes("NAV_ICONS[link.dataset.pageLink]"), "CodeHub icon rendering must resolve through the shared navigation map");
const codehubNavStart = app.indexOf("function setupCodehubNavigation(){");
const codehubNavEnd = app.indexOf("function setupEngineNavigation", codehubNavStart + 1);
assert.ok(codehubNavStart >= 0 && codehubNavEnd > codehubNavStart, "CodeHub navigation setup must exist");
const codehubNav = app.slice(codehubNavStart, codehubNavEnd);
const insertionIndex = codehubNav.indexOf('agents.insertAdjacentElement("afterend",link);');
const iconRenderIndex = codehubNav.indexOf("renderNavigationIcon(link);");
assert.ok(insertionIndex >= 0 && iconRenderIndex > insertionIndex, "the dynamically inserted CodeHub item must receive the canonical Lucide icon");

const ids = [...page.matchAll(/\bid="([^"]+)"/g)].map((match) => match[1]);
assert.equal(new Set(ids).size, ids.length, "Codehub page contains duplicate IDs");

const inputTags = [...page.matchAll(/<input\b[^>]*>/gi)].map((match) => match[0]);
for (const input of inputTags) {
  const id = input.match(/\bid="([^"]+)"/i)?.[1];
  const type = input.match(/\btype="([^"]+)"/i)?.[1] || "text";
  if (type === "checkbox") {
    assert.match(input, /\baria-label=/i, "Checkbox controls need an accessible name");
  } else {
    assert.ok(id, "Form inputs need stable IDs");
    assert.ok(page.includes('for="' + id + '"'), "Input " + id + " must have an associated label");
  }
}

assert.match(app, /codehub:\["Codehub"/, "Codehub title and routing metadata are missing");
assert.match(app, /function setupCodehubNavigation/, "Shared sidebar integration is missing");
assert.match(app, /window\.setupCodehubPage/, "Codehub page initialization is not called");
assert.match(script, /X-IAlocal-Codehub-Session/, "Codehub session header is missing");
assert.match(script, /escapeHTML/, "Untrusted labels and paths must be escaped before rendering");
assert.match(script, /window\.confirm/, "Checkpoint restoration must require an explicit confirmation");
assert.doesNotMatch(script, /\beval\s*\(|new Function\s*\(/, "Dynamic code execution is forbidden");
assert.doesNotMatch(script, /shell\s*:\s*true/i, "The UI must not enable shell execution");
assert.match(css, /max-width:\s*760px/, "Codehub needs a narrow viewport layout");
assert.doesNotMatch(css, /font\s*:\s*11px\s+inherit/i,
  "the inspect fields must not use an invalid font shorthand");
assert.match(css, /\.codehub-inspect-fields select, \.codehub-inspect-fields textarea\s*\{[\s\S]*?font-family:\s*inherit;[\s\S]*?font-size:\s*11px;/,
  "inspect fields must inherit the interface font and apply the intended 11px size");
assert.match(css, /\.codehub-page input:focus-visible,[\s\S]*?\.codehub-inspect-fields textarea:focus-visible\s*\{[\s\S]*?outline:\s*2px solid/,
  "keyboard focus must remain visibly outlined on CodeHub fields");
assert.doesNotMatch(css, /transition\s*:\s*all\b/i, "Global transition: all is not allowed");
assert.match(agent, /_CODEHUB_SESSION_TTL_SECONDS\s*=\s*1800/, "Temporary Codehub sessions need a finite TTL");
assert.match(agent, /codehub_session_required/, "Codehub reads must require a session");
assert.match(agent, /route == "\/v1\/codehub\/session"/, "Session issuance must stay in the HTTP handler");
assert.match(agent, /secrets\.token_urlsafe\(48\)/, "Session tokens must be minted by the HTTP handler");
assert.match(agent, /route\.startswith\("\/v1\/codehub\/"\) and route != "\/v1\/codehub\/session" and not self\._codehub_session_valid\(\)/, "CodeHub POSTs must be authenticated before reading their bodies");
assert.match(agent, /codehub_routes\.handle_get\(/, "CodeHub GET controller dispatch is missing");
assert.match(agent, /codehub_routes\.handle_post\(/, "CodeHub POST controller dispatch is missing");
assert.match(codehubRoutes, /\/v1\/codehub\/projects\/create/, "Local repository creation route is missing");
assert.match(codehubRoutes, /\/v1\/codehub\/broker\/execute/, "Authenticated broker execution route is missing");
assert.match(codehubRoutes, /\/v1\/codehub\/agent\/models/, "Local Ollama model inventory route is missing");
assert.match(codehubRoutes, /\/v1\/codehub\/agent\/inspect/, "Read-only CodeHub model inspection route is missing");
assert.match(codehubRoutes, /approval_verifier=authority\.verify_approval_ref/, "Broker must preserve the existing approval verifier");
assert.match(orchestrator, /class CodehubTaskOrchestrator/, "Host-side CodeHub task orchestrator is missing");
assert.match(orchestrator, /CODEHUB_READ_ONLY_TOOL_IDS/, "CodeHub model task must pin its read-only tool allowlist");
assert.match(script, /\/v1\/codehub\/agent\/models/, "CodeHub UI must load the local Ollama model inventory");
assert.match(script, /\/v1\/codehub\/agent\/inspect/, "CodeHub UI must dispatch explicit read-only inspection tasks");
assert.match(page, /codehubInspectPanel/, "Model inspection panel is missing");
assert.match(page, /codehubInspectPrompt/, "Inspection prompt field is missing");
assert.match(script, /selectedWorktreePurpose === "development"/, "Model inspection must require a development worktree");
assert.match(codehubRoutes, /\/v1\/codehub\/approvals\/pending/, "Pending approval route is missing");
assert.match(codehubRoutes, /\/v1\/codehub\/approvals\/decide/, "Approval decision route is missing");
assert.match(codehubRoutes, /\/v1\/codehub\/agent\/inspect/, "CodeHub read-only model inspection route is missing");
assert.match(codehubRoutes, /\/v1\/codehub\/agent\/models/, "CodeHub Ollama model inventory route is missing");
assert.match(codehubRoutes, /CodehubTaskOrchestrator/, "Server-side CodeHub task orchestrator is missing");
assert.match(orchestrator, /finish_task\(/, "CodeHub model tasks must be closed and their grants revoked");
assert.match(script, /\/v1\/codehub\/agent\/inspect/, "CodeHub UI must call the read-only inspection endpoint");
assert.match(script, /\/v1\/codehub\/agent\/models/, "CodeHub UI must use the local Ollama model inventory");
assert.match(script, /selectedWorktreePurpose === "development"/, "Only development worktrees can enable inspection");
assert.match(page, /codehubInspectPanel/, "The read-only model inspection UI is missing");
assert.match(page, /codehubInspectPrompt/, "The inspection prompt control is missing");
assert.match(script, /\/v1\/codehub\/approvals\/pending/, "CodeHub UI must load host-created pending approvals");
assert.match(script, /\/v1\/codehub\/approvals\/decide/, "CodeHub UI must submit explicit approve/deny decisions");
assert.match(script, /window\.confirm/, "Approval decisions must require explicit user confirmation");
assert.match(script, /data-codehub-approval/, "Approval decisions must be delegated through scoped UI controls");
assert.doesNotMatch(script, /approval_ref|grant_token/, "Approval references and grant bearer tokens must never enter browser code");
assert.match(page, /codehubApprovalsPanel/, "Scoped approval review panel is missing");
assert.match(adapter, /def create_repository\(/, "Local Git repository creation service is missing");
assert.match(codehubRoutes, /\/v1\/codehub\/checkpoints\/restore/, "Checkpoint recovery route is missing");
assert.match(adapter, /subprocess\.run\(/, "Local Git adapter must use structured process invocation");
assert.match(adapter, /shell=False/, "Local Git adapter must not invoke a shell");

console.log("Codehub UI static contract tests passed.");
