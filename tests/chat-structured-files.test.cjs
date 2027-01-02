"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { readAppSource, readAppStyles } = require("./helpers/frontend-source.cjs");

const root = path.join(__dirname, "..");
const appSource = readAppSource();
const agentSource = fs.readFileSync(path.join(root, "agent", "ialocal_agent.py"), "utf8");
const cssSource = readAppStyles();
const pageSource = fs.readFileSync(path.join(root, "pages", "chat.html"), "utf8");
const setupSource = fs.readFileSync(path.join(root, "pages", "setup.html"), "utf8");
const installerSource = fs.readFileSync(path.join(root, "agent", "install.sh"), "utf8");
const browserInstallerSource = fs.readFileSync(path.join(root, "agent", "install-artifact-browser-runtime.sh"), "utf8");
const environmentManifest = JSON.parse(fs.readFileSync(path.join(root, "agent", "environment-manifest.json"), "utf8"));
const releaseHelperSource = fs.readFileSync(path.join(root, "agent", "install_release.py"), "utf8");
const organizationSource = fs.readFileSync(path.join(root, "agent", "model_organization.py"), "utf8");
const developmentPackSource = fs.readFileSync(path.join(root, "agent", "development_agent_pack.py"), "utf8");
const artifactValidatorSource = fs.readFileSync(path.join(root, "agent", "artifact_validator.py"), "utf8");
const artifactRuntimeSource = fs.readFileSync(path.join(root, "agent", "artifact_runtime_verifier.py"), "utf8");
const agentVersion = agentSource.match(/^VERSION = "([^"]+)"$/m)?.[1];
const installerVersion = installerSource.match(/^EXPECTED_AGENT_VERSION="([^"]+)"$/m)?.[1];
assert.ok(agentVersion, "agent version must be declared");
assert.ok(installerVersion, "installer expected version must be declared");
assert.equal(installerVersion, agentVersion, "installer and agent versions must match");
assert.equal(environmentManifest.agent_version, agentVersion,
  "environment manifest and Agent versions must match");
assert.ok(environmentManifest.agent_python_modules.includes("development_agent_pack.py"),
  "installer manifest must include the five-specialist development pack");
assert.ok(installerSource.includes('IALOCAL_AI_ROOT'));
assert.ok(installerSource.includes('Executors/Ollama/models'));
assert.ok(installerSource.includes('Providers'));
for (const module of ["adaptive_token_manager.py", "gpu_resource_manager.py", "image_generation.py", "image_model_bridge.py", "model_organization.py", "settings_store.py"]) {
  assert.ok(environmentManifest.agent_python_modules.includes(module),
    "environment manifest must declare imported module: " + module);
}
assert.ok(installerSource.includes("environment-manifest.json"),
  "installer must download the manifest from the same pinned source revision");
assert.ok(installerSource.includes('done < "$MODULE_LIST"'),
  "installer must stage every module declared by the manifest");
assert.ok(installerSource.includes("--validate-package"),
  "installer must validate the complete staged package before atomic activation");
assert.ok(installerSource.includes('--seed-ollama'));
assert.ok(agentSource.includes('import model_organization'));
assert.ok(agentSource.includes('model_organization.register_model(ai_root, model, weights_root)'));
assert.ok(organizationSource.includes('"Alibaba", "Qwen"'));
assert.ok(organizationSource.includes('"Google", "Gemma"'));
assert.ok(organizationSource.includes('"Meta", "Llama"'));
assert.ok(organizationSource.includes('"DeepSeek", "DeepSeek"'));
assert.ok(organizationSource.includes('"Nomic", "Nomic"'));
assert.ok(organizationSource.includes('metadata_only'));
assert.ok(organizationSource.includes('weights_managed_by'));

const start = appSource.indexOf("function isChatArtifactEditRequest");
const end = appSource.indexOf("const CHAT_SYSTEM_PROMPT", start);
assert.ok(start >= 0 && end > start, "artifact edit and file request classifiers must exist");
const classifierApi = new Function(appSource.slice(start, end) +
  ";return {isChatFileCreationRequest, isChatArtifactEditRequest, buildChatArtifactEditContext};")();
const classifier = classifierApi.isChatFileCreationRequest;

assert.equal(classifier("me gere uma calculadora"), true);
assert.equal(classifier("me crie um jogo da cobrinha"), true);
assert.equal(classifier("crie um arquivo HTML para mim"), true);
assert.equal(classifier("gere um script Python"), true);
assert.equal(classifier("explique como funciona uma calculadora"), false);
assert.equal(classifier("qual é a fórmula da relatividade?"), false);

// Contextual edits must stay on the structured-file route, including Portuguese contractions.
const previousHtmlArtifact = [{
  role: "assistant",
  files: [{ filename: "jogo-da-velha.html", language: "html", content: "<!doctype html><html></html>" }]
}];
assert.equal(classifier("adicione um menu nele", previousHtmlArtifact), true);
assert.equal(classifier("edite o arquivo jogo-da-velha.html", previousHtmlArtifact), true);
assert.equal(classifier("editar o código anterior", previousHtmlArtifact), true);
assert.equal(classifier("melhore a responsividade desse arquivo", previousHtmlArtifact), true);
assert.equal(classifier("deixe mais polido", previousHtmlArtifact), true);
assert.equal(classifier("edite o arquivo", []), false);
const editContext = classifierApi.buildChatArtifactEditContext(
  "edite o arquivo jogo-da-velha.html",
  previousHtmlArtifact,
  {filename:"jogo-da-velha.html",content:"<!doctype html><html></html>"},
  "<!doctype html><html><body>unsaved edit</body></html>",
  previousHtmlArtifact[0].files
);
assert.equal(editContext.length, 1);
assert.equal(editContext[0].editable, true);
assert.equal(editContext[0].content, "<!doctype html><html><body>unsaved edit</body></html>");
const multiFileHistory = [{
  role:"assistant",
  generatedAt:123,
  files:[
    {filename:"index.html",language:"html",content:"<h1>Old</h1>"},
    {filename:"style.css",language:"css",content:"body{}"}
  ]
}];
const scopedContext = classifierApi.buildChatArtifactEditContext("edite index.html",multiFileHistory);
assert.equal(scopedContext[0].editable, true);
assert.equal(scopedContext[1].editable, false);
assert.equal(classifierApi.buildChatArtifactEditContext("edite missing.html",multiFileHistory), null);
const staleEditorContext = classifierApi.buildChatArtifactEditContext(
  "edite index.html",
  multiFileHistory,
  {filename:"index.html",content:"old artifact version"},
  "must not reuse stale editor data"
);
assert.equal(staleEditorContext[0].content, "<h1>Old</h1>");
const earlierArtifact = [{
  role:"assistant",
  generatedAt:100,
  files:[{filename:"index.html",language:"html",content:"<h1>Earlier revision</h1>"}]
}];
const laterArtifact = {
  role:"assistant",
  generatedAt:200,
  files:[{filename:"index.html",language:"html",content:"<h1>Latest revision</h1>"}]
};
const selectedEarlier = classifierApi.buildChatArtifactEditContext(
  "edite index.html",
  [...earlierArtifact,laterArtifact],
  earlierArtifact[0].files[0],
  null,
  earlierArtifact[0].files
);
assert.equal(selectedEarlier[0].content,"<h1>Earlier revision</h1>");

const accentedHistory = [{
  role:"assistant",
  files:[{filename:"ação.html",language:"html",content:"<html></html>"}]
}];
const accentedTarget = classifierApi.buildChatArtifactEditContext("edite ação.html",accentedHistory);
assert.equal(accentedTarget[0].editable,true);
assert.equal(classifier("adicione um menu nela", previousHtmlArtifact), true);
assert.equal(classifier("coloque uma tela de regras nesse jogo", previousHtmlArtifact), true);
assert.equal(classifier("mude a cor do botão no arquivo anterior", previousHtmlArtifact), true);
const flappyBirdHistory = [
  {role:"user",content:"Crie um jogo estilo Flappy Bird completo em um único arquivo HTML."},
  ...previousHtmlArtifact
];
assert.equal(classifier("o passarinho está caindo muito rápido",flappyBirdHistory),true);
assert.equal(classifier("o botão não funciona",previousHtmlArtifact),true);
assert.equal(classifier("por que o passarinho cai tão rápido?",flappyBirdHistory),false);
assert.equal(classifier("como funciona a gravidade do jogo?",flappyBirdHistory),false);
assert.equal(classifier("insira um placar no projeto", previousHtmlArtifact), true);
assert.equal(classifier("me explique como esse jogo funciona", previousHtmlArtifact), false);
assert.equal(classifier("adicione um menu nele"), false);

assert.ok(appSource.includes('const CHAT_FILES_STREAM_URL = "http://127.0.0.1:47653/v1/chat/files/stream"'));
assert.ok(appSource.includes("fetch(CHAT_FILES_STREAM_URL"));
assert.ok(appSource.includes("fetch(CHAT_STREAM_URL"));
assert.ok(appSource.includes("function readEventStream"));
const runtimeFrameStart=appSource.indexOf("function extractRuntimeEventFrames");
const runtimeFrameEnd=appSource.indexOf("function isChatFileCreationRequest",runtimeFrameStart);
assert.ok(runtimeFrameStart>=0&&runtimeFrameEnd>runtimeFrameStart,"runtime NDJSON frame parser must exist");
const extractRuntimeEventFrames=new Function(appSource.slice(runtimeFrameStart,runtimeFrameEnd)+";return extractRuntimeEventFrames;")();
const eventA=JSON.stringify({type:"output",content:"texto com } e { dentro da string"});
const eventB=JSON.stringify({type:"complete",result:{success:true}});
assert.deepEqual(extractRuntimeEventFrames(eventA+"\n"+eventB,true).frames,[eventA,eventB]);
assert.deepEqual(extractRuntimeEventFrames(eventA+eventB,true).frames,[eventA,eventB]);
const partial=extractRuntimeEventFrames(eventA.slice(0,-3),false);
assert.equal(partial.frames.length,0);
assert.equal(partial.remainder,eventA.slice(0,-3));
assert.throws(()=>extractRuntimeEventFrames(eventA+" lixo",true),/evento inválido/);

assert.ok(appSource.includes("agentStreamingReady"));
assert.ok(appSource.includes("versionParts[1]>=9"));
assert.ok(appSource.includes('modelActivityLabel="Planejando a solução"'));
assert.ok(appSource.includes('modelActivityLabel="Montando os arquivos"'));
assert.ok(appSource.includes('Conferindo os arquivos gerados'));
assert.ok(agentSource.includes("ollama_model_is_loaded"));
assert.ok(agentSource.includes("on_metrics=file_metrics"));
assert.ok(agentSource.includes('emit({"type": "thinking"})'), "structured file generation must send a lightweight Think activity marker");
assert.ok(!agentSource.includes('emit({"type": "thinking", "content": chunk})'), "structured generation must not stream internal Think text to the UI");
assert.ok(agentSource.includes("first_activity_ms"));
assert.ok(agentSource.includes("observed_output_tokens_per_second"));
assert.ok(agentSource.includes("chat_streaming.LiveGenerationMetrics()"),
  "the Agent must create one live generation metrics tracker per streamed request");
assert.ok(agentSource.includes('"estimated_eval_count"'),
  "the NDJSON metrics allowlist must expose the estimated token count");
assert.ok(agentSource.includes('"estimated_output_tokens_per_second"'),
  "the NDJSON metrics allowlist must expose the estimated output throughput");
assert.ok(agentSource.includes("observe_content_characters(received_chars)"),
  "structured file generation must emit token estimates as generated content arrives");
assert.ok(agentSource.includes("observe_text(delta)"),
  "normal chat streaming must emit token estimates from received model text");

assert.ok(appSource.includes("window.clearInterval(progressTimer)"));
assert.ok(appSource.includes('event.type==="delta"'));
assert.ok(agentSource.includes('route in {"/v1/chat/stream", "/v1/chat/files/stream"}'));
assert.ok(appSource.includes("function renderGeneratedFiles"));
assert.ok(appSource.includes("function isChatArtifactEditRequest"));
assert.ok(appSource.includes("gameFeedbackIntent"));
assert.ok(appSource.includes("ollama_duplicate_file_name"));
assert.ok(appSource.includes("ollama_single_file_limit_exceeded"));
assert.ok(appSource.includes("function buildChatArtifactEditContext"));
assert.ok(appSource.includes("chat_artifact_edits"));
assert.ok(appSource.includes("requestPayload.artifact_context=artifactEditContext"));
assert.ok(appSource.includes('edit_mode!=="surgical"'));
assert.ok(appSource.includes("result.file_edits"));
assert.ok(appSource.includes('kicker.textContent=file.edit?.mode==="surgical"?"ARQUIVO ATUALIZADO":"ARQUIVO GERADO"'));
assert.ok(appSource.includes("window.crypto?.subtle"));
assert.ok(appSource.includes("if(activeRevision)setRuntimeArtifact(activeRevision,files)"));
assert.ok(appSource.includes("runtimeEditor&&!runtimeEditor.hidden?runtimeEditor.value:null,selectedRuntimeFiles"));
assert.ok(appSource.includes('artifact_patch_anchor_ambiguous'));
assert.ok(appSource.includes('artifact_patch_validation_failed'));
assert.ok(appSource.includes("renderGeneratedFiles(bubble,item.files"));
assert.ok(appSource.includes('typeof file.content==="string"&&file.content.trim()'));
assert.ok(appSource.includes("normalized.files=files"));
assert.ok(appSource.includes('new Blob([String(content??"")],{type:'));
assert.ok(appSource.includes("Baixar arquivo"));
assert.ok(appSource.includes("Código-fonte"));

assert.ok(appSource.includes("function buildGeneratedPreviewDocument"));
assert.ok(appSource.includes("function findGeneratedAsset"));
assert.ok(pageSource.includes('sandbox="allow-scripts"'));
assert.ok(appSource.includes("runtimeFrame.srcdoc=buildGeneratedPreviewDocument(file,selectedRuntimeFiles)"));
assert.ok(appSource.includes('script-src \'unsafe-inline\'; style-src \'unsafe-inline\''));
assert.ok(appSource.includes("connect-src 'none'"));
assert.ok(appSource.includes("form-action 'none'"));
assert.ok(appSource.includes('querySelectorAll("script[src]")'));
assert.ok(appSource.includes("link[rel~="));
assert.ok(appSource.includes('chat-message-generated-files'));
assert.ok(pageSource.includes('chat-runtime-dock'));
assert.ok(pageSource.includes('Execução em tempo real'));
assert.ok(appSource.includes("CHAT_EXECUTE_URL"));
assert.ok(appSource.includes("Executar Python"));
assert.ok(appSource.includes("ialocal:select-artifact"));


assert.ok(agentSource.includes("FILE_OUTPUT_SCHEMA"));
assert.ok(agentSource.includes("_single_file_requested(normalized_messages)"));
assert.ok(agentSource.includes('"maxItems": 1'));
assert.ok(agentSource.includes("ollama_duplicate_file_name"));
assert.ok(agentSource.includes("ollama_single_file_limit_exceeded"));
assert.ok(agentSource.includes('"required": ["summary", "files"]'));
assert.ok(agentSource.includes('"required": ["filename", "language", "content"]'));
assert.ok(agentSource.includes('request_body["format"] = format_schema'));
assert.ok(agentSource.includes("_ollama_think_parameter(model, think, metadata=model_show)"));
assert.ok(agentSource.includes('request_body["think"] = effective_think'));
assert.ok(agentSource.includes("def _resolve_ollama_think_parameter"));
assert.ok(agentSource.includes('route == "/v1/settings/gpu"'));
assert.ok(agentSource.includes("gpu_power.apply"));
assert.ok(appSource.includes("CHAT_THINK_KEY"));
assert.ok(appSource.includes("think:thinkEnabled"));
assert.ok(pageSource.includes('id="chatThinkToggle"'));
assert.ok(pageSource.includes('id="chatModelPickerButton"'));
assert.ok(pageSource.includes('id="chatModelPickerPanel"'));
assert.ok(pageSource.includes('id="chatModelSearch"'));
assert.ok(pageSource.includes('id="chatModelPickerList"'));
assert.ok(pageSource.includes('id="chatRefreshButton"'));
assert.ok(pageSource.includes('class="chat-composer-actions"'));
assert.ok(pageSource.indexOf('id="chatModelPicker"')>pageSource.indexOf('id="chatForm"'));
assert.ok(appSource.includes("function renderModelPicker()"));
assert.ok(appSource.includes("item.family"));
assert.ok(appSource.includes("bytes(item.size_bytes)"));
assert.ok(appSource.includes('select.dispatchEvent(new Event("change",{bubbles:true}))'));
assert.ok(appSource.includes('event.key==="Escape"&&modelPickerPanel'));
assert.ok(cssSource.includes(".chat-model-picker-panel[hidden]{display:none}"));
assert.ok(cssSource.includes(".chat-model-option.is-selected"));
assert.ok(pageSource.includes('class="chat-composer-actions"'));
assert.ok(appSource.includes('const thinkToggle=$("chatThinkToggle")'));
assert.ok(appSource.includes('thinkToggle.classList.toggle("is-active",thinkEnabled)'));
assert.ok(appSource.includes('thinkToggle.setAttribute("aria-pressed",String(thinkEnabled))'));
assert.ok(appSource.includes('saveLocalPreference("chat_think_enabled",false)'));
assert.ok(appSource.includes('saveLocalPreference("chat_think_enabled",true)'));
const designTokens = fs.readFileSync(path.join(root, "assets", "design-tokens.css"), "utf8");
assert.ok(cssSource.includes(".chat-think-toggle.is-active .chat-think-toggle-icon{color:var(--ui-mode-thinking)}"));
assert.ok(designTokens.includes("--ui-mode-thinking: #3b82f6;"), "the shared active Think accent must remain blue");
assert.ok(setupSource.includes('id="gpuPowerRange"'));
assert.ok(appSource.includes('const CHAT_FONT_SIZE_KEY = "ialocal.chat.font-size"'));
assert.ok(appSource.includes("function applyChatFontSize"));
assert.ok(appSource.includes('chatFontSizeRange.addEventListener("input",updateChatFontSize)'));
assert.ok(setupSource.includes('id="chatFontSizeRange"'));
assert.ok(setupSource.includes('id="chatFontSizeValue"'));
assert.ok(cssSource.includes(".chat-bubble{font-size:var(--ialocal-chat-font-size,13px)}"));

assert.ok(agentSource.includes("def ollama_chat_files("));
assert.ok(agentSource.includes("format_schema=output_schema"));
assert.ok(agentSource.includes("def _resolve_chat_file_generation_pipeline("));
assert.ok(agentSource.includes('file_generation_pipeline = _resolve_chat_file_generation_pipeline(model, is_files)'));
assert.ok(!agentSource.includes("development_pack_file_generation_unsupported"),
  "the five-specialist pack must not be rejected before its structured file branch");
assert.ok(agentSource.includes("def _validate_chat_file_release("),
  "every file-generation route must pass the independent final release gate");
assert.ok(agentSource.includes("artifact_validation_is_acceptable"));
assert.ok(agentSource.includes('route == "/v1/chat/files"'));

assert.ok(cssSource.includes(".chat-generated-file{"));
assert.ok(cssSource.includes(".chat-generated-file-head{"));
assert.ok(cssSource.includes(".chat-runtime-dock{position:sticky"));
assert.ok(cssSource.includes(".chat-workbench{display:grid"));
assert.ok(pageSource.includes('id="runtimeFrame"'));
assert.ok(pageSource.includes('id="runtimeEditor"'));
assert.ok(agentVersion, "agent version must remain declared");
assert.ok(agentSource.includes('route == "/v1/runtime/input"'));
assert.ok(agentSource.includes('route == "/v1/runtime/stop"'));
assert.ok(agentSource.includes("write_runtime_input"));
assert.ok(agentSource.includes("_register_runtime_session"));
assert.ok(agentSource.includes("def execute_local_code("));
assert.ok(agentSource.includes("def repair_python_after_error("));
assert.ok(agentSource.includes('route == "/v1/runtime/execute/stream"'));
assert.ok(agentSource.includes('"type": "output"'));
assert.ok(agentSource.includes("on_output=lambda chunk"));
assert.ok(appSource.includes("/execute/stream"));
assert.ok(appSource.includes("result.repair?.applied"));
assert.ok(agentSource.includes("timeout: float | None = None"));
assert.ok(!agentSource.includes("timeout=600"));
assert.ok(!appSource.includes("620000"));
assert.ok(!appSource.includes("A geração excedeu o limite de dez minutos"));
assert.ok(appSource.includes("O modelo está elaborando a resposta…"));
assert.ok(appSource.includes("Ollama está gerando os arquivos solicitados…"));
assert.ok(appSource.includes("Montando os arquivos…"), "structured generation must explain progress without exposing raw character counts");
assert.ok(agentSource.includes("adaptive_token_manager.build_generation_options("))
assert.ok(agentSource.includes('output_tokens=max(4096, int(think_profile["output_tokens"]))') && agentSource.includes("else 4096"), "structured generation must preserve its 4096-token normal floor and apply larger Think profiles");
assert.ok(!agentSource.includes('"num_predict": -1'), "file generation must use a bounded output budget")
assert.ok(agentSource.includes('ollama_output_token_limit'));
assert.ok(agentSource.includes('route == "/v1/runtime/execute"'));
assert.ok(installerSource.includes("RuntimeDirectory=ialocal-agent"));
assert.ok(installerSource.includes("IALOCAL_AGENT_SOURCE_REF"));
assert.equal(installerVersion, agentVersion, "installer and agent versions must match");
assert.ok(installerSource.includes("SOURCE_SHA"));
assert.ok(installerSource.includes("install_release.py"));
assert.ok(releaseHelperSource.includes("RENAME_EXCHANGE"));
assert.ok(releaseHelperSource.includes("renameat2"));
assert.ok(installerSource.includes("STAGING_DIR"));
assert.ok(agentSource.includes('runtime_workdir = Path(runtime_dir) / "ialocal-agent"'));
assert.ok(agentSource.includes('"ProtectHome=read-only"'));
assert.ok(agentSource.includes("inaccessible_candidates"));
assert.ok(agentSource.includes("if path.exists()"));
assert.ok(agentSource.includes('"InaccessiblePaths=" + " ".join(inaccessible_paths)'));
assert.ok(pageSource.includes("app.js?v="));
assert.ok(pageSource.includes('id="runtimeInputForm"'));
assert.ok(pageSource.includes('id="runtimeInput"'));
assert.ok(appSource.includes('"/input"'));
assert.ok(appSource.includes('"/stop"'));
assert.ok(pageSource.includes("app.css?v="));

assert.ok(installerSource.includes('AGENT_HEALTH_URL="http://127.0.0.1:47653/health"'));
assert.ok(installerSource.includes('Origin: $AGENT_HEALTH_ORIGIN'));
assert.ok(installerSource.includes("curl --noproxy '*'"), "installer health check must bypass configured proxies");
assert.ok(installerSource.includes("for attempt in 1 2 3 4 5"), "installer health check must retry within a bounded window");

const filesBranchStart = agentSource.indexOf("                if is_files:");
const filesBranchEnd = agentSource.indexOf('                    emit({"type": "complete", "result": result})', filesBranchStart);
assert.ok(filesBranchStart >= 0 && filesBranchEnd > filesBranchStart,
  "structured file stream branch must exist");
const filesBranch = agentSource.slice(filesBranchStart, filesBranchEnd);
assert.ok(filesBranch.includes("if is_agent_pack:"),
  "the five-specialist pack must be routed through structured file generation");
assert.ok(filesBranch.includes("development_agent_pack.run_pack_files("),
  "file generation from the development pack must use the structured specialist pipeline");
assert.ok(filesBranch.includes("_validate_chat_file_release("),
  "all generated bundles must be revalidated immediately before the complete event");
assert.ok(developmentPackSource.includes("structured_output_schema"));
assert.ok(developmentPackSource.includes('generation_kwargs["format_schema"] = structured_output_schema'),
  "the final auditor must use constrained structured output");
assert.ok(agentSource.includes("def ollama_chat_files_with_repair("),
  "single-model file generation must use the bounded repair coordinator");
assert.ok(agentSource.includes("phase\": \"repairing\""),
  "single-model repair must be observable in the Chat activity timeline");
assert.ok(artifactValidatorSource.includes("def build_artifact_repair_feedback("),
  "single-model and specialist repair must share normalized validator evidence");
assert.ok(developmentPackSource.includes("artifact_validator.build_artifact_repair_feedback("),
  "the five-specialist pipeline must use shared repair evidence normalization");
assert.ok(developmentPackSource.includes("artifact_validator.validate_artifact_bundle"));
assert.ok(developmentPackSource.includes("development_pack_artifact_validation_failed"),
  "failed artifact validation must block delivery");
assert.ok(artifactValidatorSource.includes('--input-type=module'),
  "browser JavaScript must be parsed as an ES module");
assert.ok(artifactValidatorSource.includes('module=not (lang == "cjs" or suffix == ".cjs")'),
  "CommonJS artifacts must retain CommonJS syntax validation");
assert.ok(artifactValidatorSource.includes("javascript_dom_id_missing"));
assert.ok(artifactValidatorSource.includes("bundle_stylesheet_not_linked"));
assert.ok(artifactValidatorSource.includes("css_syntax_or_structure_invalid"));
assert.ok(artifactValidatorSource.includes("artifact_placeholder_or_instruction"));
assert.ok(artifactValidatorSource.includes("def prefers_single_html_output("));
assert.ok(artifactValidatorSource.includes("def artifact_validation_is_acceptable("));
assert.ok(artifactValidatorSource.includes("def contains_javascript_syntax_error("),
  "nested JavaScript parser diagnostics must remain detectable");
assert.ok(artifactValidatorSource.includes("[:640]"),
  "repair feedback must retain actionable parser diagnostics");
assert.ok(artifactValidatorSource.includes("single_html_contract_violated"));
assert.ok(agentSource.includes("artifact_runtime_verifier.verify_artifact_bundle("));
assert.ok(agentSource.includes("chat_artifact_browser_verifier_unavailable"));
assert.ok(agentSource.includes("max_repair_attempts = 2"));
assert.ok(agentSource.includes("artifact_validator.contains_javascript_syntax_error(error_details)"));
assert.ok(agentSource.includes("ollama_chat_file_edits("));
assert.ok(agentSource.includes('"strategy": "surgical_patch"'));
assert.ok(agentSource.includes("partial_artifact_discarded"));
assert.ok(artifactRuntimeSource.includes("def tic_tac_toe_requested("));
assert.ok(artifactRuntimeSource.includes("tic_tac_toe=payload.get(\"tic_tac_toe\") is True"));
assert.ok(agentSource.includes("data-game-reset"));
assert.ok(developmentPackSource.includes("data-game-reset"));
assert.ok(agentSource.includes("max_generation_attempts = 1 + max_repair_attempts"),
  "single-model artifact repair must permit at most two bounded evidence-guided retries");
assert.ok(agentSource.includes('"attempt": int(feedback.get("repair_attempt", 1))'));
assert.ok(agentSource.includes('"max_attempts": int(feedback.get("max_repair_attempts", 2))'));
assert.match(agentSource, /"ollama_artifact_bundle_validation_failed",\s*"chat_artifact_release_gate_invalid_result"/,
  "streaming must preserve the original artifact validation error code");
assert.ok(developmentPackSource.includes("runtime_verifier=runtime_verifier"));
assert.ok(developmentPackSource.includes("merge_runtime_report"));
assert.ok(artifactRuntimeSource.includes("def runtime_verification_required("));
assert.ok(artifactRuntimeSource.includes("blockedbyclient"));
assert.ok(environmentManifest.agent_python_modules.includes("artifact_runtime_verifier.py"));
assert.ok(environmentManifest.agent_support_files.includes("install-artifact-browser-runtime.sh"));
assert.ok(browserInstallerSource.includes("playwright==1.66.1"));
assert.ok(artifactValidatorSource.includes("def _html5_external_check("));
assert.ok(environmentManifest.agent_version === "0.31.96");
assert.ok(installerSource.includes('EXPECTED_AGENT_VERSION="0.31.96"'));
assert.equal(installerVersion, "0.31.96", "installer version must match the Agent module");
assert.equal(agentVersion, "0.31.96");
assert.equal(environmentManifest.manifest_version, "1.1.19");

console.log("Structured file generation frontend contract tests passed.");
