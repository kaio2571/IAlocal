"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { readAppSource } = require("./helpers/frontend-source.cjs");

const root = path.join(__dirname, "..");
const read = name => fs.readFileSync(path.join(root, name), "utf8");
const html = read("pages/chat.html");
const app = readAppSource();
const avatar = read("assets/avatar/avatar-chat.mjs");
const css = read("assets/avatar/avatar-conversation.css");

for (const id of [
  "avatarConversationMode",
  "avatarConversationTitle",
  "avatarConversationClose",
  "avatarConversationStage",
  "ialocalAvatarCanvas",
  "avatarConversationStatus",
  "avatarConversationLoading",
  "avatarConversationLoadingTitle",
  "avatarConversationLoadingText",
  "chatAvatarOpenButton",
  "chatMessages",
  "chatForm"
]) {
  assert.ok(html.includes('id="' + id + '"'), "Chat must include " + id);
}

assert.doesNotMatch(html, /id="chatAvatarToggle"/,
  "the permanent floating-avatar toggle must remain removed");
assert.doesNotMatch(html, /avatarConversationMessagesHost|avatarConversationComposerHost/,
  "the avatar window must not create alternate message or composer hosts");
assert.match(html, /<aside id="avatarConversationMode"/,
  "the avatar must mount as a side panel, not a modal dialog");
assert.doesNotMatch(html, /role="dialog"\s+aria-modal="true"/,
  "the avatar window must not make the rest of the application inert");
assert.match(html, /aria-label="Mostrar avatar"/);
assert.match(html, /avatar-conversation\.css\?v=0\.4\.1/);
assert.match(html, /avatar-chat\.mjs\?v=0\.11\.2/);

assert.match(avatar, /const overlay = \$\('avatarConversationMode'\)/);
assert.match(avatar, /const stage = \$\('avatarConversationStage'\)/);
assert.match(avatar, /const canvas = \$\('ialocalAvatarCanvas'\)/);
assert.match(avatar, /const available = Boolean\(settings\.enabled === true && renderer && renderer\.loaded && overlay &&\s*stage && canvas\)/);
assert.match(avatar, /function setPanelLoadState\(state/);
assert.match(avatar, /await firstPosePromise/);
assert.match(avatar, /Number\(applied\.boneCount\) < 1/);
assert.match(avatar, /setPanelLoadState\('error'/);
assert.match(avatar, /function openImmersive\(\)/);
assert.match(avatar, /setPanelLoadState\('loading'/);
assert.match(avatar, /overlay\.hidden = false/);
assert.match(avatar, /overlay\.setAttribute\('aria-hidden', 'false'\)/);
assert.match(avatar, /setVisible\(true\)/);
assert.match(avatar, /function closeImmersive\(options = \{\}\)/);
assert.match(avatar, /overlay\.hidden = true/);
assert.match(avatar, /overlay\.setAttribute\('aria-hidden', 'true'\)/);
assert.match(avatar, /runCleanup\('live pose'/);
assert.match(avatar, /runCleanup\('renderer visibility'/);
assert.doesNotMatch(avatar, /moveNodeToHost|restoreNode|messagesPlaceholder|composerPlaceholder/,
  "opening the avatar must not move or reparent Chat elements");
assert.doesNotMatch(avatar, /chatMessages|chatForm|chatPanel|avatarConversationMessagesHost|avatarConversationComposerHost/,
  "the avatar renderer must not depend on Chat history or composer DOM");
assert.doesNotMatch(avatar, /appShell\.inert|runtimeDock\.inert|avatar-conversation-open|handleOverlayKeydown/,
  "the avatar panel must not block, lock, or trap the rest of the interface");
assert.match(avatar, /const canControl = settings\.enabled === true && settings\.aiControl === true &&\s*visible === true/);
assert.match(avatar, /payload\.avatar_control = canControl/);
assert.match(avatar, /const canControlGestures = settings\.enabled === true && settings\.gestureControl === true &&\s*visible === true/);
assert.match(avatar, /payload\.avatar_gesture_control = canControlGestures/);
assert.match(avatar, /gestureControl: true/);
assert.match(avatar, /function startOpenAni\(\)/);
assert.match(avatar, /new AvatarSessionCoordinator\(/);
assert.match(avatar, /session\.queueSpeechChunk\(/);
assert.match(avatar, /queueOpenAniSpeechChunk/);
assert.match(avatar, /event\.type === 'avatar_gesture'/);
assert.match(avatar, /scheduleOpenAniGesture/);
assert.match(avatar, /openAniPendingGestures/);
assert.match(avatar, /OpenANI indisponível/);
assert.match(avatar, /pose de referência permanece oculta/);
assert.doesNotMatch(avatar, /VRMA|vrma-fallback|stopChatBodyAnimation|syncChatBodyAnimation|bodyAnimation/);
assert.doesNotMatch(avatar, /localStorage|sessionStorage|CHAT_HISTORY_KEY/);

assert.match(app, /function createAvatarConversationAction\(\)/);
assert.match(app, /button\.className="chat-avatar-open-button"/);
assert.match(app, /window\.IAlocalAvatar\?\.open/);
assert.match(app, /window\.addEventListener\("ialocal-avatar-availability"/);
assert.match(app, /document\.getElementById\("chatAvatarOpenButton"\)/);
assert.match(app, /updateAvatarConversationActions\(window\.IAlocalAvatar\?\.available===true\)/);
assert.match(app, /const latestMessageIndex=state\.messages\.length-1/);
assert.match(app, /const isLatestAssistantResponse=messageIndex===latestMessageIndex/);
assert.match(app, /if\s*\(isLatestAssistantResponse\)\s*header\.appendChild\(createAvatarConversationAction\(\)\)/);
assert.doesNotMatch(app, /avatar-conversation-open|avatarDialog/,
  "the Chat must not retain modal-only Escape or scroll behavior for the avatar");
assert.match(html, /role="group" aria-label="Ações da conversa"/);
assert.match(html, /chat-header-action-avatar/);
assert.match(html, /chat-header-action-history/);
assert.match(html, /chat-header-action-new/);
const chatAutoFollowStart = app.indexOf("function scrollChatToLatest(force=false){");
const chatAutoFollowEnd = app.indexOf("\n  window.addEventListener(\"scroll\"", chatAutoFollowStart);
assert.ok(chatAutoFollowStart >= 0 && chatAutoFollowEnd > chatAutoFollowStart,
  "Chat auto-follow must remain defined independently of avatar visibility");
const chatAutoFollow = app.slice(chatAutoFollowStart, chatAutoFollowEnd);
assert.match(chatAutoFollow, /followLatestDuringGeneration/,
  "the Chat must preserve its regular follow-latest preference");
assert.doesNotMatch(chatAutoFollow, /immersive|avatar-conversation-open/,
  "the non-modal avatar must not change the Chat scroll contract");

assert.doesNotMatch(app, /article\.appendChild\(avatarAction\)/);

assert.match(css, /position:fixed/);
assert.match(css, /top:clamp\(108px,20vh,184px\)/);
assert.match(css, /right:24px/);
assert.match(css, /width:min\(400px,calc\(100vw - 36px\)\)/);
assert.match(css, /height:min\(44vh,480px\)/);
assert.match(css, /width:min\(500px,calc\(100vw - 28px\)\)/);
assert.match(avatar, /function syncAvatarPanelToResourceMonitor\(\)/);
assert.match(avatar, /const panelWidth = monitorRect\.width/);
assert.match(avatar, /const panelLeft = monitorRect\.left/);
assert.match(avatar, /data-resource-fan-compact/);
assert.match(avatar, /monitor\.dataset\.placement === 'side'/);
assert.doesNotMatch(avatar, /window\.addEventListener\('scroll', queueAvatarPanelGeometrySync/);
assert.match(css, /\.avatar-conversation-stage\{/);
assert.match(css, /\.avatar-conversation-canvas\{/);
assert.match(css, /avatar-conversation-loading/);
assert.match(css, /data-loading="true"/);
assert.match(css, /avatar-panel-spin/);
assert.match(css, /@media\(max-width:1239px\)/);
assert.match(css, /@media\(max-width:850px\)/);
assert.match(css, /@media\(max-width:480px\)/);
assert.doesNotMatch(css, /\.avatar-conversation-mode\{[^}]*inset:0|grid-template-rows:auto minmax|avatar-conversation-chat|avatarConversationMessagesHost/);
assert.doesNotMatch(css, /transition:\s*all\b/);
assert.match(css, /prefers-reduced-motion:reduce/);
assert.match(css, /prefers-reduced-transparency/);

console.log("Non-modal avatar side-panel contracts passed.");
