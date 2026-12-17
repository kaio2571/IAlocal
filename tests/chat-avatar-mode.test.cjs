"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");
const read = name => fs.readFileSync(path.join(root, name), "utf8");
const html = read("pages/chat.html");
const app = read("assets/app.js");
const avatar = read("assets/avatar/avatar-chat.mjs");
const css = read("assets/avatar/avatar-conversation.css");

for (const id of [
  "avatarConversationMode",
  "avatarConversationTitle",
  "avatarConversationClose",
  "avatarConversationStage",
  "ialocalAvatarCanvas",
  "avatarConversationStatus",
  "avatarConversationMessagesHost",
  "avatarConversationComposerHost",
  "chatMessages",
  "chatForm",
  "chatAvatarOpenButton"
]) {
  assert.ok(html.includes('id="' + id + '"'), "Chat must include " + id);
}

assert.doesNotMatch(html, /id="chatAvatarToggle"/,
  "the permanent floating-avatar toggle must be removed from the Chat header");
assert.doesNotMatch(html, /ialocalAvatarDock/,
  "the old floating avatar dock must not be mounted in the Chat page");
assert.match(html, /role="dialog" aria-modal="true"/);
assert.match(html, /avatar-conversation\.css\?v=0\.2\.0/);
assert.match(html, /avatar-chat\.mjs\?v=[^'"]+/, "Chat must load a cache-versioned facial avatar module");
assert.ok(html.indexOf('id="avatarConversationMode"') > html.indexOf("</main></div></div>"),
  "immersive dialog must be outside the app shell so the shell can become inert");

assert.match(avatar, /const messagesNode = \$\('chatMessages'\)/);
assert.match(avatar, /const composerNode = \$\('chatForm'\)/);
assert.match(avatar, /moveNodeToHost\(messagesNode, messagesHost/);
assert.match(avatar, /moveNodeToHost\(composerNode, composerHost/);
assert.match(avatar, /runCleanup\('restore messages', \(\) => restoreNode\(messagesNode, messagesReturnPoint, chatPanel\)\)/);
assert.match(avatar, /runCleanup\('restore composer', \(\) => restoreNode\(composerNode, composerReturnPoint, chatPanel\)\)/);
assert.match(avatar, /overlay\.setAttribute\('aria-hidden', 'false'\)/);
assert.match(avatar, /overlay\.setAttribute\('aria-hidden', 'true'\)/);
assert.match(avatar, /runCleanup\('dialog hidden state'/);
assert.match(avatar, /runCleanup\('live pose'/);
assert.match(avatar, /handleOverlayKeydown/);
assert.match(avatar, /overlayOpen = Boolean\(overlay && !overlay\.hidden && overlay\.getAttribute\('aria-hidden'\) === 'false'\)/);
assert.match(avatar, /event\.key === 'Escape'/);
assert.match(avatar, /const focusTarget = previousFocus/);
assert.match(avatar, /focusTarget\?\.isConnected/);
assert.match(avatar, /focusTarget\.focus\(\)/);
assert.match(avatar, /if \(appShell\) appShell\.inert = true/);
assert.match(avatar, /if \(appShell\) appShell\.inert = previousAppShellInert/);
assert.match(avatar, /const canControl = settings\.enabled === true && settings\.aiControl === true &&\s*visible === true/);
assert.match(avatar, /payload\.avatar_control = canControl/);
assert.match(avatar, /const canControlGestures = settings\.enabled === true && settings\.gestureControl === true &&\s*visible === true/);
assert.match(avatar, /payload\.avatar_gesture_control = canControlGestures/);
assert.match(avatar, /gestureControl: true/);
assert.doesNotMatch(avatar, /VRMA|vrma-fallback|stopChatBodyAnimation|syncChatBodyAnimation|bodyAnimation/,
  "Chat must not load bundled body clips or retain a fallback animation pipeline");
assert.match(avatar, /corpo em repouso/,
  "OpenANI failure must leave the body at rest without affecting facial/voice features");

assert.match(avatar, /event\.type === 'avatar_gesture'/,
  "Agent gesture events must enter the Chat motion coordinator");
assert.match(avatar, /scheduleOpenAniGesture/);
assert.match(avatar, /openAniPendingGestures/,
  "gesture events arriving during producer startup must be bounded and buffered");
assert.match(avatar, /OpenANI indisponível \(/);
assert.match(avatar, /OpenANI indisponível/);

assert.doesNotMatch(avatar, /ialocalAvatarDock|chatAvatarToggle|resolveAvatarDockPosition/,
  "avatar module must not position or mount a floating dock");
assert.doesNotMatch(avatar, /localStorage|sessionStorage|CHAT_HISTORY_KEY/,
  "immersive mode must not introduce a second conversation store");

assert.match(app, /function createAvatarConversationAction\(\)/);
assert.match(app, /button\.className="chat-avatar-open-button"/);
assert.match(app, /window\.IAlocalAvatar\?\.open/);
assert.match(app, /window\.addEventListener\("ialocal-avatar-availability"/);
assert.match(app, /document\.getElementById\("chatAvatarOpenButton"\)/,
  "Chat must keep an avatar entry in its page header");
assert.match(app, /updateAvatarConversationActions\(window\.IAlocalAvatar\?\.available===true\)/,
  "the persistent Chat header entry must sync with avatar readiness");
assert.match(app, /const latestMessageIndex=state\.messages\.length-1/);
assert.match(app, /const isLatestAssistantResponse=messageIndex===latestMessageIndex/);
assert.match(app, /if\s*\(isLatestAssistantResponse\)\s*header\.appendChild\(createAvatarConversationAction\(\)\)/);
assert.doesNotMatch(app, /article\.appendChild\(avatarAction\)/, "avatar actions must not be added to every assistant message");
assert.match(app, /saveChatState\(state\);renderMessages\(\)/);
assert.match(app, /activeConversation\.messages=currentState\.messages\.slice\(-40\)/);
assert.match(app, /saveChatHistory\(chatHistory,activeConversation\.id\)/);
assert.match(app, /const immersive=document\.body\.classList\.contains\("avatar-conversation-open"\)/,
  "stream auto-follow must keep scrolling within the moved message list while immersive mode is open");

assert.match(css, /position:fixed/);
assert.match(css, /grid-template-rows:auto minmax\(280px,62vh\)/);
assert.match(css, /\.avatar-conversation-stage/);
assert.match(css, /#avatarConversationClose/);
assert.match(css, /#avatarConversationMessagesHost \.chat-messages/);
assert.match(css, /#avatarConversationComposerHost \.chat-composer/);
assert.match(css, /@media\(max-width:560px\)/);
assert.match(css, /prefers-reduced-motion:reduce/);
assert.match(css, /:root\.prefers-reduced-transparency/);
assert.doesNotMatch(css, /transition:\s*all\b/);

console.log("Immersive facial chat mode contracts passed.");
