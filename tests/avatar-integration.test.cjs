"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { readAppSource } = require("./helpers/frontend-source.cjs");

const root = path.join(__dirname, "..");
const read = relative => fs.readFileSync(path.join(root, relative), "utf8");
const extractor = read("assets/avatar/avatar-extractor.mjs");
const geometryOptimizer = read("assets/avatar/avatar-geometry-optimizer.mjs");
const renderer = read("assets/avatar/avatar-renderer.mjs");
const liveMotion = read("assets/avatar/avatar-live-motion.mjs");
const avatarState = read("assets/avatar/avatar-state.mjs");
const store = read("assets/avatar/avatar-store.mjs");
const chatModule = read("assets/avatar/avatar-chat.mjs");
const coordinator = read("assets/avatar/avatar-session.mjs");
const settingsModule = read("assets/avatar/avatar-settings.mjs");
const stylesheet = read("assets/avatar/avatar.css");
const chatStylesheet = read("assets/avatar/avatar-conversation.css");
const chat = read("pages/chat.html");
const app = readAppSource();
const setup = read("pages/setup.html");
const speech = read("assets/live-speech.js");
const agent = read("agent/ialocal_agent.py");
const speechText = read("agent/speech_text.py");
const runtime = read("agent/openani_runtime.py");

assert.match(extractor, /fbx-payload/);
assert.match(extractor, /head_lod0_ORIGINAL/);
assert.match(extractor, /eyeLeft_ORIGINAL/);
assert.match(extractor, /eyeRight_ORIGINAL/);
assert.match(extractor, /teeth_ORIGINAL/);
assert.match(extractor, /GLTFExporter/);
assert.match(extractor, /compactMorphSafeGeometry/);
assert.match(extractor, /compactMorphSafeGeometry\(mesh\.geometry\)/);
assert.match(extractor, /for \(const slot of \[/);
assert.ok(extractor.includes("material[slot] = null"));
assert.match(geometryOptimizer, /geometry\.setIndex\(indexed\.indices\)/);
assert.match(extractor, /morphTargetAssignments/);
assert.match(extractor, /avatar_extracted_model_too_large:/);
assert.match(extractor, /morphTargetDictionary/);
assert.match(extractor, /PHOTO_SKIN_DATA/);
assert.match(extractor, /DENTAL_ALBEDO_DATA/);
assert.match(extractor, /naturalWidth \|\| dentalImage\.width/);
assert.match(extractor, /eyeTexture\.wrapT = THREE\.ClampToEdgeWrapping/);
assert.match(extractor, /options\.side === undefined \? THREE\.DoubleSide : options\.side/);
assert.match(extractor, /material\.alphaTest = 0\.01/);
assert.match(renderer, /alpha:\s*true/);
assert.match(renderer, /setClearColor\(0x000000,\s*0\)/);
assert.match(renderer, /GLTFLoader/);
assert.match(renderer, /VRMLoaderPlugin/);
assert.match(renderer, /this\.forwardSign = nextVrm/);
assert.match(renderer, /center\.z \+ this\.forwardSign/);
assert.match(renderer, /getNormalizedBoneNode\('hips'\)/);
assert.match(renderer, /hipsPosition\.x/);
assert.match(renderer, /registerVrmSemanticChannels/);
assert.match(renderer, /setLivePose\(input = \{\}\)/);
assert.match(renderer, /getNormalizedBoneNode\(name\)/);
assert.match(renderer, /setNormalizedPose\(pose\)/);
assert.match(renderer, /mapOpenAniFaceToVrm/);
assert.match(chatModule, /function startOpenAni\(\)/);
assert.match(chatModule, /new AvatarSessionCoordinator\(/);
assert.match(chatModule, /session\.setConversationState\(/);
assert.match(chatModule, /session\.queueSpeechChunk\(/);
assert.doesNotMatch(chatModule, /handleOverlayKeydown|document\.addEventListener\(['"]keydown['"],\s*handleOverlayKeydown/,
  "the non-modal avatar panel must not trap focus or globally intercept Chat keyboard shortcuts");
assert.match(chatModule, /overlay\.style\.display = 'none'/);
assert.match(chatModule, /overlay\.style\.removeProperty\('display'\)/);
const closeImplementation = chatModule.slice(
  chatModule.indexOf("function closeImmersive"),
  chatModule.indexOf("function isEngaged")
);
const closePanelIndex = closeImplementation.indexOf("overlay.hidden = true");
const livePoseCleanupIndex = closeImplementation.indexOf("runCleanup('live pose'");
assert.ok(closePanelIndex >= 0 && livePoseCleanupIndex > closePanelIndex,
  "side panel must hide before renderer pose cleanup");
assert.match(closeImplementation, /const runCleanup = \(label, operation\)/);
assert.match(closeImplementation, /runCleanup\('renderer visibility'/);
assert.doesNotMatch(closeImplementation, /messagesNode|composerNode|chatPanel|restoreNode/,
  "closing the avatar panel must not mutate Chat DOM");
const stopOpenAniImplementation = chatModule.slice(
  chatModule.indexOf("async function stopOpenAni"),
  chatModule.indexOf("function queueOpenAniSpeechChunk")
);
assert.doesNotMatch(stopOpenAniImplementation, /renderer\.clearLivePose\(\)/,
  "OpenANI teardown must not duplicate renderer pose cleanup");


assert.match(chatModule, /queueOpenAniSpeechChunk/);
assert.match(coordinator, /this\.request\('\/avatar'/);
assert.match(coordinator, /this\.request\('\/speech/);
assert.match(speech, /onAudioChunk/);
assert.match(agent, /import openani_runtime/);
assert.match(agent, /\/v1\/avatar\/openani\/avatar/);
assert.match(agent, /\/v1\/avatar\/openani\/sample/);
assert.match(agent, /\/v1\/avatar\/openani\/speech/);
assert.match(liveMotion, /OPENANI_ARKIT_CHANNELS/);
assert.match(liveMotion, /normalizeOpenAniRotations/);
assert.match(renderer, /applyVrmPose/);
assert.match(renderer, /this\.vrm\.update\(delta\)/);
assert.doesNotMatch(renderer, /VRMAnimationLoaderPlugin|createVRMAnimationClip|AnimationMixer|vrmaRuntimePromise|loadAnimation\(|playAnimation\(/);
assert.doesNotMatch(chat, /@pixiv\/three-vrm-animation/);
assert.match(store, /VRMC_vrm/);
assert.match(store, /extensions\.VRM/);
assert.match(store, /inspectAvatarContainer/);
assert.match(settingsModule, /exportAvatarBackup/);
assert.match(settingsModule, /avatarBackupButton/);
assert.match(settingsModule, /const isVrm = \/\\.vrm\$\/i\.test\(file\.name\)/);
const avatarSourceInput = setup.match(/<input id="avatarSourceInput"[^>]*>/)?.[0] || "";
for (const acceptedType of [".vrm", ".glb", ".html", ".htm", "model/gltf-binary", "text/html"]) {
  assert.ok(avatarSourceInput.includes(acceptedType), "the avatar importer must accept " + acceptedType);
}
assert.match(setup, /avatarBackupButton/);
assert.match(chat, /@pixiv\/three-vrm/);
assert.match(renderer, /morphTargetInfluences/);
assert.ok(renderer.includes("getPoseDiagnostics()"));
assert.ok(renderer.includes("outOfRangeInfluenceCount"));
assert.ok(renderer.includes("poseLagCount"));
assert.match(renderer, /get hasLiveBodyPose\(\)\s*\{\s*return this\.liveBonePose\.size > 0;/,
  "renderer must distinguish generative body motion from face-only pose");
assert.match(renderer, /get hasLivePose\(\)\s*\{\s*return this\.hasLiveBodyPose \|\| this\.liveFacePose\.size > 0;/);
assert.doesNotMatch(chatModule, /VRMA|vrma-fallback|bodyAnimation|resolveAvatarChatBodyAnimation|loadChatBodyAnimation|syncChatBodyAnimation/,
  "Chat must not contain the removed clip fallback pipeline");
assert.match(chatModule, /pose de referência permanece oculta/);

assert.ok(renderer.includes("availableMorphChannels"));
assert.ok(renderer.includes("outOfRangeInfluenceCount"));
assert.match(renderer, /clearModel\(\)/);
assert.match(renderer, /const textures = new Set\(\)/);
assert.match(renderer, /for \(const texture of textures\) texture\.dispose\(\)/);
assert.match(store, /face-glb-v1/);
assert.match(store, /const LEGACY_KEY = 'metahuman-v9'/);
assert.match(store, /migrateLegacySource\(/);
assert.ok(store.includes("export async function isValidGlbContainer"));
assert.ok(store.includes("isValidModel(blob)"));
assert.ok(store.includes("inspectAvatarContainer(existingModel)"));
assert.ok(store.includes("await inspectAvatarContainer(blob)"));
assert.match(store, /await saveModel\(extracted\.blob, extracted\.metadata\);\s*await remove\(\[LEGACY_KEY\]\)/);
assert.match(store, /legacySource\.text\(\)/);
assert.match(settingsModule, /migrateLegacySource\(/);
assert.match(settingsModule, /result\.morphMeshCount/);
assert.ok(settingsModule.includes("const count = Number(result && result.morphChannelCount)"));
assert.ok(settingsModule.includes("Não foi possível reabrir o avatar"));
assert.doesNotMatch(settingsModule, /result\.meshCount/);
assert.match(chatModule, /migrateLegacySource\(/);
assert.match(settingsModule, /extractFaceFromHtml/);
assert.match(settingsModule, /const isGlb = \/\\.glb\$\/i.test\(file.name\)/);
assert.match(settingsModule, /AvatarStore\.isValidModel\(blob\)/);
assert.match(settingsModule, /uniqueMorphChannelCount/);
assert.match(settingsModule, /import\(['"]\.\/avatar-renderer\.mjs\?v=[^'"]+['"]\)/);
assert.match(settingsModule, /import\(['"]\.\/avatar-extractor\.mjs\?v=0\.3\.2['"]\)/);
assert.match(chatModule, /avatar-extractor\.mjs\?v=0\.3\.2/);
assert.doesNotMatch(settingsModule, /^import .*avatar-renderer\.mjs/m);
assert.match(settingsModule, /avatarPreviewCanvas/);
assert.match(settingsModule, /avatarFrameRate/);
assert.ok(settingsModule.includes("AvatarStore.getModel()"));
assert.ok(chatModule.includes("AvatarStore.getModel()"));
assert.ok(settingsModule.includes("avatar-state.mjs?v=0.4.0"));
assert.ok(chatModule.includes("avatar-state.mjs?v=0.4.0"));
const settingsRendererVersion = settingsModule.match(/avatar-renderer\.mjs\?v=([^'"]+)/)?.[1];
const chatRendererVersion = chatModule.match(/avatar-renderer\.mjs\?v=([^'"]+)/)?.[1];
assert.ok(settingsRendererVersion, "settings must load a versioned avatar renderer");
assert.equal(chatRendererVersion, settingsRendererVersion, "Chat and settings must use the same avatar renderer revision");
assert.doesNotMatch(settingsModule, /AVATAR_ANIMATIONS|VRMA_|avatarAnimation|renderer\.loadAnimation|renderer\.playAnimation/);
assert.doesNotMatch(settingsModule, /AVATAR_PREVIEW_STAGES|PREVIEW_AUDIO_LEVELS|avatarFaceStageButtons|avatarSpeechStageButtons|avatarSpeechPreviewToggle|renderPreviewStage/);
assert.match(settingsModule, /resolveAvatarGazeTarget/);
assert.match(settingsModule, /function applyPreviewGaze/);
assert.match(settingsModule, /renderer\.setZoom\(settings\.scale\)/);
assert.match(settingsModule, /cursorEnabled: previewPointerMoved && !previewPointerOverControls/);
assert.doesNotMatch(settingsModule, /elapsed \/ 85/);
assert.doesNotMatch(settingsModule, /const EXPRESSIONS = Object\.freeze/);
assert.match(settingsModule, /aiControl: true/);
assert.match(settingsModule, /avatarAiControl/);
assert.match(chatModule, /AvatarRenderer/);
assert.match(chatModule, /await import\(['"]\.\/avatar-renderer\.mjs\?v=[^'"]+['"]\)/);
assert.doesNotMatch(chatModule, /^import .*avatar-renderer\.mjs/m);
assert.ok(avatarState.includes("resolveAvatarFaceState"));
assert.ok(avatarState.includes("AVATAR_PREVIEW_STAGES"));
assert.match(avatarState, /thinking_and_speaking/);
assert.ok(avatarState.includes("composeAvatarFacePose"));
assert.ok(avatarState.includes("inspectAvatarFacePose"));
assert.ok(chatModule.includes("generationState"));
assert.match(chatModule, /api\.setLivePose = input/);
assert.match(chatModule, /renderer\.setLivePose\(pose\)/);
assert.match(chatModule, /avatar-renderer\.mjs\?v=0\.5\.7/);
assert.ok(chatModule.includes("speechState"));
assert.match(chatModule, /eventType === 'draining'/);
assert.ok(chatModule.includes("verifyFaceRuntime"));
assert.ok(chatModule.includes("resolveAvatarGazeTarget"));
assert.ok(chatModule.includes("getAvatarBounds"));
assert.ok(chatModule.includes("pointerOverControls"));
assert.ok(chatModule.includes("protectedPointerSelector"));
assert.ok(chatModule.includes("followCursor: false"));
assert.ok(chatModule.includes("knownChannels = new Set(renderer.availableMorphChannels)"));
assert.ok(chatModule.includes("renderer.setZoom(settings.scale)"));
assert.ok(chatModule.includes("const poseCheck = inspectAvatarFacePose(pose, knownChannels)"));
assert.doesNotMatch(chatModule, /knownChannels = new Set\(poseChannels\)/);
assert.ok(avatarState.includes("isAvatarEngaged"));
assert.ok(avatarState.includes("mode: 'attentive'"));
assert.ok(avatarState.includes("overlapArea"));
assert.ok(chatModule.includes("renderCheck.poseLagCount"));
assert.ok(chatModule.includes("outOfRangeInfluences"));
assert.ok(chatModule.includes("ialocal-speech-state"));
assert.ok(chatModule.includes("ialocal-speech-envelope"));
assert.match(chatModule, /watchAgentStream/);
assert.match(chatModule, /avatar_expression/);
assert.match(chatModule, /resolveAvatarPreviewStage/);
assert.match(chatModule, /FACE_STATE_POSES\[previewStage\.expression\]/);
assert.match(chatModule, /payload\.avatar_control = canControl/);
assert.doesNotMatch(chatModule, /avatar_pose|avatar_emotion|avatar_channels|poseChannels/);
assert.doesNotMatch(chatModule, /sanitizeAgentFacePose/);
assert.ok(avatarState.includes("RESERVED_AGENT_CHANNELS"));
assert.doesNotMatch(chatModule, /const RESERVED_AGENT_CHANNELS = new Set/);
assert.ok(avatarState.includes("maxActive"));
assert.match(avatarState, /anger:/);
assert.match(chatModule, /queueAudioEnvelope/);
assert.match(chatModule, /setGaze/);
assert.match(chatModule, /migrateLegacySource\(/);
assert.match(speech, /onAudioEnvelope/);
assert.match(speech, /emit\(\{type:"draining"\}\)/);
assert.ok(speech.includes("stripEmojiClusters"));
assert.ok(speech.includes("isEmojiCluster"));
assert.ok(speech.includes("EMOJI_PRESENTATION_RE"));
assert.ok(speechText.includes("def normalize_speech_text"));
assert.ok(agent.includes("from speech_text import normalize_speech_text"));
assert.ok(agent.includes("text = normalize_speech_text(raw_text)"));
assert.match(speech, /emitAudioEnvelope\(samples,rate,start\)/);
assert.match(app, /if\(event\.type==="complete"\)\{[\s\S]{0,100}streamTextBuffer\.flush\(\)/,
  "the visible text buffer must flush as soon as the stream completes");
assert.match(app, /finishLiveSpeechQueue\(\)/,
  "live speech must drain independently after the text stream");

assert.match(app, /async function readEventStream\(response,onEvent,options=\{\}\)/);
assert.match(app, /stopAfterComplete=true/);
assert.ok(app.includes("void reader.cancel().catch(()=>{})"), "main reader must cancel after complete while the cloned avatar observer continues");
assert.match(agent, /def ollama_avatar_expression\(/);
assert.match(agent, /"type": "avatar_expression"/);
assert.match(agent, /AVATAR_EXPRESSION_MODES = \(/);
assert.match(agent, /sanitize_avatar_expression/);
assert.doesNotMatch(agent, /ollama_avatar_pose|avatar_pose|avatar_channels|Morph Target pose/);
assert.match(agent, /if \(avatar_control or avatar_gesture_control\) and isinstance\(result, dict\)/);
assert.match(agent, /if avatar_control:/);
assert.match(agent, /if avatar_gesture_control:/);
assert.match(agent, /def latest_user_message_text\(/);
assert.match(agent, /def resolve_avatar_gesture_intent\(/);
assert.match(agent, /options=\{"temperature": 0, "num_predict": 24\}/);
assert.match(agent, /def ollama_avatar_motion_intent\(/);
assert.match(agent, /AVATAR_AUTO_GESTURES = \(/);
assert.match(agent, /"type": "avatar_gesture"/);
assert.match(agent, /def heuristic_avatar_motion_intent\(/);
assert.match(runtime, /def inspect_openani_rig\(/);
assert.match(chat, /avatar-chat\.mjs\?v=[^'"]+/, "Chat must load a cache-versioned avatar module");
assert.match(chatModule, /gestureControl: true/);
assert.match(chatModule, /payload\.avatar_gesture_control = canControlGestures/);
assert.match(setup, /avatar-settings\.mjs\?v=[^'"]+/, "Settings must load a cache-versioned avatar module");
assert.match(chat, /assets\/avatar\/avatar-chat\.mjs/);
for (const icon of ["user-round", "scan-face", "file-up", "trash-2", "sliders-horizontal", "activity", "gauge", "wrench"]) {
  assert.ok(app.includes('"'+icon+'":') || app.includes('  '+icon+':'), "local icon map must render setup icon "+icon);
}
assert.doesNotMatch(chat, /chatAvatarToggle/, "the always-visible floating-avatar toggle must be removed from the Chat header");
assert.match(chat, /<aside id="avatarConversationMode"/);
assert.match(chat, /id="avatarConversationClose"/);
assert.match(chat, /id="avatarConversationStage"/);
assert.doesNotMatch(chat, /role="dialog"\s+aria-modal="true"/);
assert.doesNotMatch(chat, /avatarConversationMessagesHost|avatarConversationComposerHost/,
  "Chat must not mount alternate history or composer hosts for the avatar");
assert.match(chat, /avatar-conversation\.css/);
assert.doesNotMatch(chat, /ialocalAvatarDock/);
assert.doesNotMatch(chat, /avatar-integration\.js/);
assert.doesNotMatch(chat, /ialocalAvatarFrame/);
assert.equal(fs.existsSync(path.join(root, "assets/avatar/avatar-integration.js")), false, "legacy iframe integration must be removed from the repository");
assert.match(setup, /avatarPreviewCanvas/);
assert.match(setup, /avatar-settings\.mjs/);
assert.match(setup, /avatarFollowCursor/);
assert.doesNotMatch(setup, /avatarAnimation|avatar-animation-library|07 CLIPES|three-vrm-animation|VRMA_/);
assert.doesNotMatch(setup, /avatarFaceStageButtons|avatarSpeechStageButtons|avatarSpeechPreviewToggle|09 ESTADOS|11 COMBINAÇÕES|data-avatar-expression/);
assert.match(setup, /avatarAiControl/);
assert.match(stylesheet, /#ialocalAvatarCanvas/);
assert.ok(chatStylesheet.includes(".avatar-conversation-stage"));
assert.match(chatStylesheet, /#avatarConversationClose/);
assert.ok(chatStylesheet.includes("width:min(400px,calc(100vw - 36px))"));
assert.ok(chatStylesheet.includes("width:min(500px,calc(100vw - 28px))"));
assert.ok(chatStylesheet.includes("height:min(44vh,480px)"));
assert.match(chatModule, /function syncAvatarPanelToResourceMonitor\(\)/);
assert.match(chatModule, /const panelWidth = monitorRect\.width/);
assert.match(chatModule, /const panelLeft = monitorRect\.left/);
assert.match(chatModule, /observeResourceMonitorGeometry\(\)/);
assert.doesNotMatch(chatStylesheet, /avatar-conversation-chat|avatarConversationMessagesHost/);
assert.doesNotMatch(chatStylesheet, /ialocalAvatarDock/);
assert.doesNotMatch(chatModule, /ialocalAvatarDock|chatAvatarToggle|resolveAvatarDockPosition/);
assert.match(setup, /Acompanhar o cursor/);
assert.match(setup, /durante análise e fala, mantém o olhar frontal/);
assert.match(stylesheet, /#avatarPreviewCanvas/);
assert.match(setup, /assets\/avatar\/avatar\.css\?v=0\.6\.3/,
  "setup must request the refreshed facial settings stylesheet");
assert.ok(stylesheet.includes("--avatar-accent:var(--ui-text);"), "avatar accent must use the shared neutral text token");
assert.ok(read("assets/design-tokens.css").includes("--ui-text: #f4f4f4;"), "shared avatar accent token must remain neutral white");
assert.ok(stylesheet.includes("background:var(--ui-surface);"), "fallback panels must use the shared surface token");
assert.ok(read("assets/design-tokens.css").includes("--ui-surface: #111111;"), "shared fallback surface must remain neutral and legible");
assert.doesNotMatch(setup, /avatar-animation-library|avatar-animation-grid/);
assert.doesNotMatch(stylesheet, /avatar-animation/);
assert.match(setup, /avatar-range-grid/);
assert.doesNotMatch(stylesheet, /#(?:8dbaff|74a9f0|7899ca|c8e0ff)/i, "blue accents must not remain in the avatar settings");
for (const selector of [
  /#avatarSettings \.avatar-preview-card,\s*#avatarSettings \.avatar-controls-card/,
  /backdrop-filter:blur\(10px\) saturate\(100%\)/,
  /\.avatar-preview-stage\{/,
  /\.avatar-setting-check:focus-within/,
  /\.avatar-setting-range input\[type="range"\]::-webkit-slider-thumb/,
  /\.avatar-range-grid/,
  /@media\(prefers-reduced-transparency:reduce\)/,
  /@media\(prefers-reduced-motion:reduce\)/,
  /@media\(max-width:360px\)/
]) {
  assert.match(stylesheet, selector, "avatar visual contract must include " + selector);
}
assert.doesNotMatch(stylesheet, /transition:\s*all\b/,
  "avatar visual transitions must target specific properties");

console.log("VRM and facial avatar contract tests passed.");
