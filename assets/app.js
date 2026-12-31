"use strict";
// Lucide Icons — ISC License. SVGs are bundled locally; no external icon requests.
const LUCIDE_PATHS = {
  house: '<path d="M15 21v-8a1 1 0 0 0-1-1h-4a1 1 0 0 0-1 1v8"/><path d="M3 10a2 2 0 0 1 .709-1.528l7-6a2 2 0 0 1 2.582 0l7 6A2 2 0 0 1 21 10v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  "layout-dashboard": '<rect width="7" height="9" x="3" y="3" rx="1"/><rect width="7" height="5" x="14" y="3" rx="1"/><rect width="7" height="9" x="14" y="12" rx="1"/><rect width="7" height="5" x="3" y="16" rx="1"/>',
  brain: '<path d="M12 18V5"/><path d="M15 13a4.17 4.17 0 01-3-4 4.17 4.17 0 01-3 4"/><path d="M17.707 6.294A3 3 0 1012 5a3 3 0 10-5.707 1.294"/><path d="M17.996 5.125a4 4 0 012.526 5.77"/><path d="M18 18a4 4 0 002-7.465"/><path d="M19.967 17.482a4 4 0 11-7.967.517 4 4 0 11-7.967-.517"/><path d="M6 18a4 4 0 01-2-7.465"/><path d="M6.004 5.125a4 4 0 00-2.526 5.77"/>',
  cpu: '<path d="M12 20v2"/><path d="M12 2v2"/><path d="M17 20v2"/><path d="M17 2v2"/><path d="M2 12h2"/><path d="M2 17h2"/><path d="M2 7h2"/><path d="M20 12h2"/><path d="M20 17h2"/><path d="M20 7h2"/><path d="M7 20v2"/><path d="M7 2v2"/><rect x="4" y="4" width="16" height="16" rx="2"/><rect x="8" y="8" width="8" height="8" rx="1"/>',
  monitor: '<rect width="20" height="14" x="2" y="3" rx="2"/><line x1="8" x2="16" y1="21" y2="21"/><line x1="12" x2="12" y1="17" y2="21"/>',
  "hard-drive": '<path d="M10 16h.01"/><path d="M2.212 11.577a2 2 0 00-.212.896V18a2 2 0 002 2h16a2 2 0 002-2v-5.527a2 2 0 00-.212-.896L18.55 5.11A2 2 0 0016.76 4H7.24a2 2 0 00-1.79 1.11z"/><path d="M21.946 12.013H2.054"/><path d="M6 16h.01"/>',
  code: '<path d="m16 18 6-6-6-6"/><path d="m8 6-6 6 6 6"/>',
  "message-circle": '<path d="M7.9 20A9 9 0 1 0 4 16.1L2 22Z"/>',
  mic: '<rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 10a7 7 0 0 0 14 0"/><path d="M12 17v5"/><path d="M8 22h8"/>',
  folder: '<path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-8l-2-2H4a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2z"/>',
  file: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/>',
  image: '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><path d="m21 15-5-5L5 21"/>',
  paperclip: '<path d="m21.44 11.05-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48"/>',
  link: '<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>',
  "refresh-cw": '<path d="M20 7v5h-5"/><path d="M4 17v-5h5"/><path d="M5.64 9A8 8 0 0 1 19.07 5.93L20 7"/><path d="M4 17l.93 1.07A8 8 0 0 0 18.36 15"/>',
  "chevron-up": '<path d="m18 15-6-6-6 6"/>',
  search: '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.35-4.35"/>',
  "arrow-up": '<path d="m5 12 7-7 7 7"/><path d="M12 19V5"/>',
  settings: '<path d="M4 21v-7"/><path d="M4 10V3"/><path d="M12 21v-9"/><path d="M12 8V3"/><path d="M20 21v-5"/><path d="M20 12V3"/><path d="M2 14h4"/><path d="M10 8h4"/><path d="M18 16h4"/>',
  "panel-left-close": '<rect width="18" height="18" x="3" y="3" rx="2"/><path d="M9 3v18"/><path d="m16 15-3-3 3-3"/>',
  "panel-left-open": '<rect width="18" height="18" x="3" y="3" rx="2"/><path d="M9 3v18"/><path d="m14 9 3 3-3 3"/>',
  "shopping-bag": '<path d="M6 7h12l1 14H5L6 7Z"/><path d="M9 7a3 3 0 0 1 6 0"/>',
  library: '<path d="m16 6 4 14"/><path d="m12 6 4 14"/><path d="M4 6h3l4 14H4z"/>',
  menu: '<path d="M4 5h16"/><path d="M4 12h16"/><path d="M4 19h16"/>',
  // Lucide 1.85.0 — pinned IARoadMap icon catalog (ISC).
  eye: '<path d="M2.062 12.348a1 1 0 0 1 0-.696 10.75 10.75 0 0 1 19.876 0 1 1 0 0 1 0 .696 10.75 10.75 0 0 1-19.876 0"/><circle cx="12" cy="12" r="3"/>',
  download: '<path d="M12 15V3"/><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5"/>',
  "user-round": '<circle cx="12" cy="8" r="5"/><path d="M20 21a8 8 0 0 0-16 0"/>',
  "scan-face": '<path d="M3 7V5a2 2 0 0 1 2-2h2"/><path d="M17 3h2a2 2 0 0 1 2 2v2"/><path d="M21 17v2a2 2 0 0 1-2 2h-2"/><path d="M7 21H5a2 2 0 0 1-2-2v-2"/><path d="M8 14s1.5 2 4 2 4-2 4-2"/><path d="M9 9h.01"/><path d="M15 9h.01"/>',
  "file-up": '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 2v7h7"/><path d="M12 18v-6"/><path d="m9 15 3-3 3 3"/>',
  "trash-2": '<path d="M3 6h18"/><path d="M8 6V4h8v2"/><path d="M19 6l-1 14H6L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/>',
  copy: '<rect width="14" height="14" x="8" y="8" rx="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/>',
  "sliders-horizontal": '<line x1="21" x2="14" y1="4" y2="4"/><line x1="10" x2="3" y1="4" y2="4"/><line x1="21" x2="12" y1="12" y2="12"/><line x1="8" x2="3" y1="12" y2="12"/><line x1="21" x2="16" y1="20" y2="20"/><line x1="12" x2="3" y1="20" y2="20"/><line x1="14" x2="14" y1="2" y2="6"/><line x1="8" x2="8" y1="10" y2="14"/><line x1="16" x2="16" y1="18" y2="22"/>',
  activity: '<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>',
  gauge: '<path d="m12 14 4-4"/><path d="M3.34 19a10 10 0 1 1 17.32 0"/><path d="M7 19h10"/>',
  wrench: '<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94z"/>',
  type: '<polyline points="4 7 4 4 20 4 20 7"/><line x1="9" x2="15" y1="20" y2="20"/><line x1="12" x2="12" y1="4" y2="20"/>',
  check: '<path d="M20 6 9 17l-5-5"/>',
  "volume-2": '<polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/><path d="M19.07 4.93a10 10 0 0 1 0 14.14"/>',
  play: '<polygon points="6 3 20 12 6 21 6 3"/>',
  square: '<rect width="18" height="18" x="3" y="3" rx="2"/>',
  "file-code": '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/><path d="m10 13-2 2 2 2"/><path d="m14 17 2-2-2-2"/>',
  "book-open": '<path d="M12 7v14"/><path d="M3 18a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h5a4 4 0 0 1 4 4 4 4 0 0 1 4-4h5a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1h-5a4 4 0 0 0-4 4 4 4 0 0 0-4-4z"/>',
  github: '<path d="M9 19c-5 1.5-5-2.5-7-3m14 6v-3.87a3.37 3.37 0 0 0-.94-2.61c3.14-.35 6.44-1.54 6.44-7A5.44 5.44 0 0 0 20 4.77 5.07 5.07 0 0 0 19.91 1S18.73.65 16 2.48a13.38 13.38 0 0 0-7 0C6.27.65 5.09 1 5.09 1A5.07 5.07 0 0 0 5 4.77a5.44 5.44 0 0 0-1.5 3.78c0 5.42 3.3 6.61 6.44 7A3.37 3.37 0 0 0 9 18.13V22"/>',
  // Lucide 1.85.0 "users" from IARoadMap-for-Projects/resources/icon-libraries/lucide/icons/users.svg.
  users: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><path d="M16 3.128a4 4 0 0 1 0 7.744"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><circle cx="9" cy="7" r="4"/>',
  x: '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
  history: '<path d="M3 12a9 9 0 1 0 2.64-6.36L3 8"/><path d="M3 3v5h5"/><path d="M12 7v5l4 2"/>',
  plus: '<path d="M12 5v14"/><path d="M5 12h14"/>',
  workflow: '<rect x="3" y="3" width="7" height="7" rx="2"/><rect x="14" y="14" width="7" height="7" rx="2"/><path d="M10 6h2a2 2 0 0 1 2 2v6"/><path d="M7 10v3a3 3 0 0 0 3 3h4"/>',
  "brain-circuit": '<path d="M12 18V5"/><path d="M15 13a4.17 4.17 0 0 1-3-4 4.17 4.17 0 0 1-3 4"/><path d="M17.7 6.3A3 3 0 1 0 12 5a3 3 0 1 0-5.7 1.3"/><path d="M18 18a4 4 0 0 0 2-7.5"/><path d="M6 18a4 4 0 0 1-2-7.5"/><circle cx="19" cy="5" r="1"/><path d="M20 5h2"/>',
  "arrow-right": '<path d="M5 12h14"/><path d="m12 5 7 7-7 7"/>',
  "arrow-left": '<path d="M19 12H5"/><path d="m12 19-7-7 7-7"/>',
  "chevron-down": '<path d="m6 9 6 6 6-6"/>',
  "shield-check": '<path d="M20 13c0 5-3.5 7.5-8 9-4.5-1.5-8-4-8-9V5l8-3 8 3z"/><path d="m9 12 2 2 4-4"/>',
  "list-checks": '<path d="m3 5 2 2 4-4"/><path d="M13 6h8"/><path d="M13 12h8"/><path d="m3 17 2 2 4-4"/><path d="M13 18h8"/>',
  "arrow-up-right": '<path d="M7 17 17 7"/><path d="M7 7h10v10"/>',
  "loader-circle": '<path d="M12 2a10 10 0 1 0 10 10"/><path d="M12 2v4"/>',
  send: '<path d="m22 2-7 20-4-9-9-4Z"/><path d="M22 2 11 13"/>'
};
function lucideSvg(name, className = "") {
  const paths = LUCIDE_PATHS[name];
  if (!paths) return "";
  const classAttr = className ? ' class="'+className+'"' : "";
  return '<svg'+classAttr+' xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">'+paths+'</svg>';
}
// Shared renderer for dynamic controls on pages whose runtime loads before app.js.
if (typeof window !== "undefined") window.IAlocalLucideSvg = lucideSvg;
const NAV_ICONS = {
  home: "house",
  overview: "layout-dashboard",
  models: "brain",
  store: "shopping-bag",
  library: "library",
  executors: "cpu",
  hardware: "monitor",
  storage: "hard-drive",
  software: "code",
  chat: "message-circle",
  setup: "settings",
  agents: "users",
  codehub: "workflow",
  engine: "cpu"
};
function renderNavigationIcon(link) {
  if (!link) return;
  const icon = link.querySelector(".nav-icon");
  const name = NAV_ICONS[link.dataset.pageLink];
  if (icon && name) {
    const markup = lucideSvg(name, "lucide-icon");
    // Preserve the static fallback if a future navigation icon key is missing.
    if (markup) icon.innerHTML = markup;
  }
}
function renderNavigationIcons() {
  document.querySelectorAll("[data-page-link]").forEach(renderNavigationIcon);
  document.querySelectorAll("[data-lucide]").forEach(node => {
    node.innerHTML = lucideSvg(node.dataset.lucide, "lucide-icon");
  });
}
function setSidebarToggleIcon(name) {
  const toggle = $("sidebarToggle");
  if (toggle) toggle.innerHTML = lucideSvg(name, "lucide-toggle-icon");
}

const AGENT_URL = "http://127.0.0.1:47653/v1/inventory";
const UNINSTALL_URL = "http://127.0.0.1:47653/v1/models/uninstall";
const GGUF_INSPECT_URL = "http://127.0.0.1:47653/v1/models/gguf/inspect";
const GGUF_INTEGRITY_URL = "http://127.0.0.1:47653/v1/models/gguf/integrity";
const GGUF_RUNTIME_URL = "http://127.0.0.1:47653/v1/models/gguf/runtime";
const GGUF_METADATA_CACHE_KEY = "ialocal.gguf-metadata.v1";
const INSTALL_COMMAND = "curl -fsSL https://raw.githubusercontent.com/kaio2571/IAlocal/main/agent/install.sh | bash";
const INVENTORY_KEY = "ialocal.inventory.v1";
const AUTO_INVENTORY_MAX_AGE_MS = 5 * 60 * 1000;
const INVENTORY_PAGES = new Set(["overview","models","executors","hardware","storage","software"]);
let inventoryScanPromise = null;
const CHAT_STATE_KEY = "ialocal.chat.v1";
const CHAT_BACKEND_PREFERENCE_KEY = "ialocal.chat.backend.v1";
const CHAT_MODELS_URL = "http://127.0.0.1:47653/v1/chat/models";
const CHAT_MODEL_SWITCH_URL = "http://127.0.0.1:47653/v1/chat/model/switch";
const EXPERIMENTAL_MODELS_STATUS_URL = "http://127.0.0.1:47653/v1/experimental/models/status";
const CHAT_MODEL_REFRESH_INTERVAL_MS = 8000;
const CHAT_MODEL_READINESS_GRACE_MS = 24000;
const CHAT_URL = "http://127.0.0.1:47653/v1/chat";
const CHAT_FILES_URL = "http://127.0.0.1:47653/v1/chat/files";
const CHAT_STREAM_URL = "http://127.0.0.1:47653/v1/chat/stream";
const CHAT_IMAGE_BASE_URL = "http://127.0.0.1:47653/v1/images";
const CHAT_IMAGE_MODEL_KEY = "ialocal.chat.image-model.v1";
const CHAT_IMAGE_EDIT_STRENGTH_KEY = "ialocal.chat.image_edit_strength.v1";
const IMAGE_GENERATION_MIRROR_KEY = "ialocal.image-generation.mirror.v1";
const CHAT_FILES_STREAM_URL = "http://127.0.0.1:47653/v1/chat/files/stream";
const CHAT_SPEECH_URL = "http://127.0.0.1:47653/v1/speech";
const CHAT_ATTACHMENTS_INGEST_URL = "http://127.0.0.1:47653/v1/chat/attachments/ingest";
const CHAT_ATTACHMENTS_DELETE_URL = "http://127.0.0.1:47653/v1/chat/attachments/delete";
const CHAT_CONTEXT_FORGET_URL = "http://127.0.0.1:47653/v1/chat/context/forget";
const CHAT_UPLOAD_INIT_URL = "http://127.0.0.1:47653/v1/chat/uploads/init";
const CHAT_UPLOADS_URL = "http://127.0.0.1:47653/v1/chat/uploads";
const VOICE_STATUS_URL = "http://127.0.0.1:47653/v1/voice/status";
const VOICE_ACTIVATE_URL = "http://127.0.0.1:47653/v1/voice/activate";
const MODEL_PULL_URL = "http://127.0.0.1:47653/v1/models/pull";
const GENERATED_LIBRARY_DB = "ialocal.generated-library.v1";
const GENERATED_LIBRARY_STORE = "files";
const CHAT_EXECUTE_URL = "http://127.0.0.1:47653/v1/runtime/execute";
const UPDATE_CHECK_URL = "http://127.0.0.1:47653/v1/update/check";
const UPDATE_APPLY_URL = "http://127.0.0.1:47653/v1/update/apply";
const UPDATE_STATUS_URL = "http://127.0.0.1:47653/v1/update/status";

function extractRuntimeEventFrames(buffer,final=false){
  const frames=[];
  let start=-1,depth=0,inString=false,escaped=false,lastComplete=0;
  for(let i=0;i<buffer.length;i++){
    const ch=buffer[i];
    if(start<0){
      if(/\s/.test(ch)){lastComplete=i+1;continue;}
      if(ch!=="{")throw new Error("Fluxo do agente contém um evento inválido perto de: "+buffer.slice(i,i+80));
      start=i;depth=1;inString=false;escaped=false;continue;
    }
    if(inString){
      if(escaped){escaped=false;continue;}
      if(ch==="\\"){escaped=true;continue;}
      if(ch==='"')inString=false;
      continue;
    }
    if(ch==='"'){inString=true;continue;}
    if(ch==="{")depth++;
    else if(ch==="}"){
      depth--;
      if(depth===0){
        frames.push(buffer.slice(start,i+1));
        start=-1;lastComplete=i+1;
      }
    }
  }
  if(final&&start>=0)throw new Error("O agente encerrou um evento JSON incompleto.");
  if(final&&start<0&&buffer.slice(lastComplete).trim())throw new Error("O agente enviou dados extras fora dos eventos JSON.");
  return {frames,remainder:start>=0?buffer.slice(start):""};
}

function isChatArtifactEditRequest(value,messages=[]){
  const text=String(value||"").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"");
  const previousMessages=messages.filter(item=>item&&typeof item==="object");
  const hasPreviousArtifact=previousMessages.some(item=>item.role==="assistant"&&Array.isArray(item.files)&&item.files.length>0);
  if(!hasPreviousArtifact)return false;
  const editAction=/\b(edite|editar|edicao|editando|deixe|deixa|torne|tornar|melhore|melhorar|corrija|corrigir|ajuste|ajustar|modifique|modificar|atualize|atualizar|adicione|adicionar|insira|inserir|inclua|incluir|coloque|colocar|remova|remover|retire|retirar|troque|trocar|substitua|substituir|mude|mudar|altere|alterar|otimize|otimizar|refatore|refatorar|implemente|implementar|conserte|consertar|arrume|arrumar)\b/.test(text);
  const refersToArtifact=/\b(ele|ela|eles|elas|nele|nela|neles|nelas|isso|esse|essa|esses|essas|aquele|aquela|aqueles|aquelas|arquivo|arquivos|codigo|projeto|jogo|site|aplicativo|app|documento|componente|tela|interface|html|script|fonte)\b/.test(text)
    ||/\b(responsiv[oa]|formatacao|layout|estilo|design|mobile|celular|desktop)\b/.test(text)
    ||/\b(?:nesse|nessa|neste|nesta|naquele|naquela|naqueles|naquelas|no|na|nos|nas|do|da|desse|dessa)\s+(?:arquivo|arquivos|pagina|codigo|projeto|jogo|site|aplicativo|app|documento|componente|tela|interface|html|script)\b/.test(text);
  const explicitEdit=/\b(edite|editar|edicao)\b/.test(text);
  const refinementIntent=/\b(polido|cirurgico|preciso|enxuto|legivel|limpo|refinado|refinamento)\b/.test(text);

  // Users often describe a defect instead of issuing an imperative:
  // "o passarinho está caindo muito rápido". Treat this as an edit only
  // when a generated artifact already exists and the conversation concerns a game.
  const historyContext=previousMessages.map(item=>{
    const files=Array.isArray(item.files)?item.files.map(file=>
      String(file?.filename||"")+" "+String(file?.content||"").slice(0,3000)
    ).join(" "):"";
    return String(item.content||"")+" "+String(item.summary||"")+" "+files;
  }).join(" ").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"");
  const gameContext=/\b(flappy|bird|passarinho|passaro|jogo|game|platformer)\b/.test(historyContext);
  const gameFeedbackSubject=/\b(passarinho|passaro|bird|personagem|jogador|player|sprite|bola|nave|gravidade|velocidade|movimento|pulo|colisao)\b/.test(text);
  const feedbackState=/\b(esta|ta|ficou|fica|continua|parece|cai|caindo|falling|falls)\b/.test(text);
  const feedbackProblem=/\b(rapido|rapidamente|fast|slow|lento|alto|baixo|forte|fraco|pesado|leve|bugado|travando|travado|errado|invertido|desproporcional|demais)\b/.test(text);
  const asksForExplanation=/^\s*(?:por que|porque|como|qual|o que|why|how|what)\b/.test(text);
  const gameFeedbackIntent=gameContext&&gameFeedbackSubject&&feedbackState&&feedbackProblem&&!asksForExplanation;

  const interfaceSubject=/\b(botao|menu|link|tela|layout|campo|formulario|cabecalho|rodape|imagem|icone|painel|modal|navegacao)\b/.test(text);
  const interfaceProblem=/\b(nao funciona|nao abre|nao responde|nao aparece|sumiu|quebrado|bugado|travando|desalinhado|cortado|invisivel|pequeno|grande|lento|errado)\b/.test(text);
  const interfaceFeedbackIntent=interfaceSubject&&interfaceProblem&&!asksForExplanation;

  return explicitEdit||(editAction&&(refersToArtifact||refinementIntent))||gameFeedbackIntent||interfaceFeedbackIntent;
}
function buildChatArtifactEditContext(value,messages=[],activeArtifact=null,activeSource=null,activeFiles=null){
  const activeMessage=activeArtifact&&Array.isArray(activeFiles)
    ?[...messages].reverse().find(item=>item?.role==="assistant"&&Array.isArray(item.files)
      &&item.files.length===activeFiles.length
      &&item.files.every((file,index)=>String(file.filename||"").toLowerCase()===String(activeFiles[index]?.filename||"").toLowerCase()
        &&String(file.content||"")===String(activeFiles[index]?.content||"")))
    :null;
  const previous=activeMessage||[...messages].reverse().find(item=>item?.role==="assistant"&&Array.isArray(item.files)&&item.files.length);
  if(!previous)return null;
  const normalizeReference=reference=>String(reference||"").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"");
  const text=normalizeReference(value);
  const filenamePattern=/(?:^|[^\p{L}\p{N}_-])([\p{L}\p{N}_-][\p{L}\p{N}_.-]*\.(?:html?|css|js|mjs|ts|tsx|jsx|py|rs|json|md|sh|txt|svg|sql|ya?ml|toml|xml))(?![\p{L}\p{N}_-])/giu;
  const mentionedNames=[...text.matchAll(filenamePattern)].map(match=>normalizeReference(match[1]));
  const knownNames=new Set(previous.files.map(file=>normalizeReference(file.filename)));
  if(mentionedNames.some(name=>!knownNames.has(name)))return null;
  const explicitTargets=previous.files.filter(file=>mentionedNames.includes(normalizeReference(file.filename)));
  const targetNames=new Set(explicitTargets.map(file=>normalizeReference(file.filename)));
  return previous.files.map(file=>{
    const filename=String(file.filename||"");
    const isActive=activeArtifact&&String(activeArtifact.filename||"").toLowerCase()===filename.toLowerCase()
      &&String(activeArtifact.content||"")===String(file.content||"");
    const content=isActive&&typeof activeSource==="string"&&!activeSource.includes("\u0000")
      ?activeSource:String(file.content||"");
    return {
      filename,
      language:String(file.language||"text"),
      content,
      editable:explicitTargets.length?targetNames.has(normalizeReference(filename)):true,
      generated_at:Number(previous.generatedAt)||null
    };
  });
}

function isChatFileCreationRequest(value,messages=[]){
  const text=String(value||"").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"");
  const action=/\b(crie|criar|gere|gerar|faca|fazer|monte|montar|desenvolva|desenvolver|escreva|escrever|construa|construir|programe|programar|produza|produzir)\b/.test(text);
  const target=/\b(arquivo|arquivos|codigo|programa|jogo|site|pagina|script|calculadora|aplicativo|app|ferramenta|projeto|html|python|javascript)\b/.test(text);
  return (action&&target)||isChatArtifactEditRequest(value,messages);
}
const CHAT_SYSTEM_PROMPT = [
  "Você é o assistente local integrado ao IAlocal.",
  "Quando o usuário solicitar a criação de um arquivo, programa, página, script ou projeto pronto para salvar, entregue o conteúdo completo de cada arquivo em seu próprio bloco de código Markdown.",
  "Na abertura de cada bloco, informe a linguagem e o nome do arquivo usando filename, por exemplo: \`\`\`html filename=\"index.html\".",
  "Para projetos com vários arquivos, use um bloco separado por arquivo e nomes distintos; explique brevemente como os arquivos se relacionam antes ou depois dos blocos.",
  "Não misture arquivos diferentes no mesmo bloco, não substitua conteúdo por reticências ou placeholders e não coloque o código integral apenas como texto corrido.",
  "É obrigatório que cada arquivo solicitado esteja realmente presente em um bloco de código. Nunca responda apenas dizendo que o código está abaixo ou que basta salvar como um nome de arquivo.",
  "Quando o usuário pedir somente uma explicação ou um pequeno trecho, responda normalmente sem criar um arquivo desnecessário."
].join("\n");
const SETUP_STATUS_URL = "http://127.0.0.1:47653/v1/setup/status";
const OLLAMA_OPTIMIZATION_URL = "http://127.0.0.1:47653/v1/ollama/optimization";
const ENVIRONMENT_STATUS_URL = "http://127.0.0.1:47653/v1/environment/status";
const GPU_POWER_URL = "http://127.0.0.1:47653/v1/settings/gpu";
const GPU_FAN_URL = "http://127.0.0.1:47653/v1/settings/gpu-fan";
const CHAT_THINK_KEY = "ialocal.chat.think";
const CHAT_AUTO_SPEAK_KEY = "ialocal.chat.auto-speak.v1";
const CHAT_FONT_SIZE_KEY = "ialocal.chat.font-size";
const SIDEBAR_PIN_KEY = "ialocal.sidebar.pinned-open.v1";
const LOCAL_SETTINGS_URL = "http://127.0.0.1:47653/v1/settings/preferences";
const LOCAL_SETTINGS_PENDING_KEY = "ialocal.settings.pending.v1";
const LEGACY_IMAGE_STUDIO_PENDING_KEY = "ialocal.image-studio.settings.pending.v1";
const DEFAULT_CHAT_FONT_SIZE = 13;
const DEFAULT_IMAGE_GENERATION_SETTINGS = Object.freeze({
  chat_model:"auto",chat_edit_strength:"0.30",
  chat_width:512,chat_height:512,chat_steps:20,chat_cfg:7,chat_seed:0,chat_negative_prompt:"",
  studio_model:"auto",studio_prompt:"",studio_negative_prompt:"",
  studio_width:512,studio_height:512,studio_steps:20,studio_cfg:7,studio_seed:0
});
function normalizeImageGenerationSettings(value){
  const source=value&&typeof value==="object"&&!Array.isArray(value)?value:{};
  const output={...DEFAULT_IMAGE_GENERATION_SETTINGS};
  const modelPattern=/^[A-Za-z0-9_./:%|+@ -]{1,512}$/;
  for(const key of ["chat_model","studio_model"])if(typeof source[key]==="string"&&(source[key]==="auto"||modelPattern.test(source[key])))output[key]=source[key];
  if(["0.30","0.42","0.60"].includes(source.chat_edit_strength))output.chat_edit_strength=source.chat_edit_strength;
  for(const key of ["chat_width","chat_height","studio_width","studio_height"]){const n=Number(source[key]);if(Number.isInteger(n)&&n>=256&&n<=1536&&n%64===0)output[key]=n;}
  for(const key of ["chat_steps","studio_steps"]){const n=Number(source[key]);if(Number.isInteger(n)&&n>=1&&n<=50)output[key]=n;}
  for(const key of ["chat_cfg","studio_cfg"]){const n=Number(source[key]);if(Number.isFinite(n)&&n>=1&&n<=20)output[key]=n;}
  for(const key of ["chat_seed","studio_seed"]){const n=Number(source[key]);if(Number.isInteger(n)&&n>=0&&n<=4294967295)output[key]=n;}
  for(const key of ["chat_negative_prompt","studio_prompt","studio_negative_prompt"]){const limit=key==="studio_prompt"?4000:2000;if(typeof source[key]==="string"&&source[key].length<=limit)output[key]=source[key];}
  return output;
}
function normalizeImageGenerationPatch(value){
  if(!value||typeof value!=="object"||Array.isArray(value))return {};
  const normalized=normalizeImageGenerationSettings(value);
  const patch={};
  for(const key of Object.keys(value)){
    if(Object.prototype.hasOwnProperty.call(DEFAULT_IMAGE_GENERATION_SETTINGS,key))patch[key]=normalized[key];
  }
  return patch;
}
function readImageGenerationMirror(){
  try{
    const parsed=JSON.parse(localStorage.getItem(IMAGE_GENERATION_MIRROR_KEY)||"null");
    return normalizeImageGenerationPatch(parsed);
  }catch{return {};}
}
function writeImageGenerationMirror(value){
  try{localStorage.setItem(IMAGE_GENERATION_MIRROR_KEY,JSON.stringify(normalizeImageGenerationSettings(value)));}catch{}
}
const DEFAULT_LOCAL_SETTINGS = Object.freeze({
  chat_font_size:DEFAULT_CHAT_FONT_SIZE,chat_think_enabled:false,think_mode:"normal",chat_auto_speak:false,
  sidebar_pinned_open:false,image_generation:DEFAULT_IMAGE_GENERATION_SETTINGS
});
let localSettings = {...DEFAULT_LOCAL_SETTINGS};
let localSettingsLoaded = false;
let localSettingsAvailable = false;
let localSettingsWriteQueue = Promise.resolve();

function readLegacyLocalSettings(){
  // Return only values explicitly saved by older clients. Including the full
  // image-generation defaults here would overwrite real Studio preferences.
  const settings={
    chat_font_size:DEFAULT_CHAT_FONT_SIZE,
    chat_think_enabled:false,
    chat_auto_speak:false,
    sidebar_pinned_open:false
  };
  try{
    const font=Number(localStorage.getItem(CHAT_FONT_SIZE_KEY));
    if(Number.isInteger(font)&&font>=12&&font<=20)settings.chat_font_size=font;
  }catch{}
  try{
    const think=localStorage.getItem(CHAT_THINK_KEY);
    if(think==="true"||think==="false")settings.chat_think_enabled=think==="true";
  }catch{}
  try{
    const autoSpeak=localStorage.getItem(CHAT_AUTO_SPEAK_KEY);
    if(autoSpeak==="true"||autoSpeak==="false")settings.chat_auto_speak=autoSpeak==="true";
  }catch{}
  try{settings.sidebar_pinned_open=localStorage.getItem(SIDEBAR_PIN_KEY)==="1";}catch{}
  const imageGeneration={};
  try{const model=localStorage.getItem(CHAT_IMAGE_MODEL_KEY);if(typeof model==="string"&&model.length<=512)imageGeneration.chat_model=model;}catch{}
  try{const strength=localStorage.getItem(CHAT_IMAGE_EDIT_STRENGTH_KEY);if(["0.30","0.42","0.60"].includes(strength))imageGeneration.chat_edit_strength=strength;}catch{}
  if(Object.keys(imageGeneration).length)settings.image_generation=imageGeneration;
  return settings;
}
function readPendingLocalSettings(){
  let parsed={};
  try{parsed=JSON.parse(localStorage.getItem(LOCAL_SETTINGS_PENDING_KEY)||"{}")||{};}catch{}
  if(!parsed||typeof parsed!=="object"||Array.isArray(parsed))parsed={};
  const pending={};
  if(Number.isInteger(parsed.chat_font_size)&&parsed.chat_font_size>=12&&parsed.chat_font_size<=20)pending.chat_font_size=parsed.chat_font_size;
  if(typeof parsed.chat_think_enabled==="boolean")pending.chat_think_enabled=parsed.chat_think_enabled;
  if(typeof parsed.chat_auto_speak==="boolean")pending.chat_auto_speak=parsed.chat_auto_speak;
  if(typeof parsed.sidebar_pinned_open==="boolean")pending.sidebar_pinned_open=parsed.sidebar_pinned_open;
  if(parsed.image_generation&&typeof parsed.image_generation==="object"&&!Array.isArray(parsed.image_generation)){
    const imagePatch=normalizeImageGenerationPatch(parsed.image_generation);
    if(Object.keys(imagePatch).length)pending.image_generation=imagePatch;
  }
  // Migrate the Studio-only queue written by earlier releases into the shared
  // queue. Values already in the shared queue win because they are newer.
  try{
    const legacyImage=JSON.parse(localStorage.getItem(LEGACY_IMAGE_STUDIO_PENDING_KEY)||"{}");
    const legacyPatch=normalizeImageGenerationPatch(legacyImage);
    if(Object.keys(legacyPatch).length){
      pending.image_generation={...legacyPatch,...(pending.image_generation||{})};
    }
  }catch{}
  return pending;
}
function writePendingLocalSettings(settings){
  try{
    if(settings&&Object.keys(settings).length)localStorage.setItem(LOCAL_SETTINGS_PENDING_KEY,JSON.stringify(settings));
    else localStorage.removeItem(LOCAL_SETTINGS_PENDING_KEY);
    localStorage.removeItem(LEGACY_IMAGE_STUDIO_PENDING_KEY);
  }catch{}
}
function syncLegacyLocalSettings(settings){
  try{localStorage.setItem(CHAT_FONT_SIZE_KEY,String(settings.chat_font_size));}catch{}
  try{localStorage.setItem(CHAT_THINK_KEY,String(settings.chat_think_enabled));}catch{}
  try{localStorage.setItem(CHAT_AUTO_SPEAK_KEY,String(settings.chat_auto_speak));}catch{}
  try{localStorage.setItem(SIDEBAR_PIN_KEY,settings.sidebar_pinned_open?"1":"0");}catch{}
  const image=normalizeImageGenerationSettings(settings.image_generation);
  try{localStorage.setItem(CHAT_IMAGE_MODEL_KEY,image.chat_model);}catch{}
  try{localStorage.setItem(CHAT_IMAGE_EDIT_STRENGTH_KEY,image.chat_edit_strength);}catch{}
  writeImageGenerationMirror(image);
}
function getImageGenerationSettings(){return normalizeImageGenerationSettings(localSettings.image_generation);}
function saveImageGenerationSettings(patch){
  if(!patch||typeof patch!=="object"||Array.isArray(patch))return;
  saveLocalPreference("image_generation",patch);
}
function setLocalSettingsStatus(message,available=false){
  const card=$("settingsPersistenceCard");
  const title=$("settingsPersistenceTitle");
  const target=$("settingsPersistenceStatus");
  const path=$("settingsPersistencePath");
  const copy=$("settingsPersistenceCopy");
  if(!target)return;
  const separator=available?message.indexOf(": "):-1;
  if(available&&separator>=0){
    const prefix=message.slice(0,separator);
    const directory=message.slice(separator+2);
    const migrated=prefix.startsWith("Preferências migradas");
    if(title)title.textContent=migrated?"Preferências migradas para este computador":"Configurações lidas do computador";
    target.textContent="Persistência local ativa · alterações gravadas pelo IAlocal Agent.";
    if(path){
      path.textContent=directory;
      path.title=directory;
      path.hidden=false;
    }
    if(copy)copy.hidden=false;
    if(card)card.dataset.state="saved";
    return;
  }
  const writePending=message.startsWith("Não foi possível gravar");
  if(title)title.textContent=writePending?"Gravação local pendente":"Agente local desconectado";
  target.textContent=message;
  if(path){
    path.textContent="As configurações estão temporariamente neste navegador.";
    path.title="";
    path.hidden=false;
  }
  if(copy)copy.hidden=true;
  if(card)card.dataset.state=writePending?"pending":"offline";
}
async function requestLocalSettings(method="GET",payload=null){
  const controller=new AbortController();
  const timeout=window.setTimeout(()=>controller.abort(),2000);
  try{
    const options={
      method,mode:"cors",credentials:"omit",cache:"no-store",signal:controller.signal,
      headers:{"X-IAlocal-Client":"web-v1"},
      targetAddressSpace:"loopback"
    };
    if(payload){
      options.headers["Content-Type"]="application/json";
      options.body=JSON.stringify(payload);
    }
    const response=await fetch(LOCAL_SETTINGS_URL,options);
    const data=await response.json();
    if(!response.ok)throw new Error(data.error||("HTTP "+response.status));
    if(!data||typeof data.settings!=="object")throw new Error("invalid_local_settings_response");
    return data;
  }finally{window.clearTimeout(timeout);}
}
function syncThinkModeControl(){
  const control=document.getElementById("thinkModeSelect");
  if(control)control.value=localSettings.think_mode||"normal";
}
async function loadLocalSettings(){
  const legacy=readLegacyLocalSettings();
  const pending=readPendingLocalSettings();
  let serverSettings=null;
  try{
    let data=await requestLocalSettings("GET");
    serverSettings=data.settings;
    let migrated=false;
    if(!data.exists||data.recovered){
      // Recover from the durable Agent file when possible, then the browser
      // mirror, legacy keys, and finally the latest offline pending changes.
      const recoveryImagePatch={
        ...readImageGenerationMirror(),
        ...(legacy.image_generation||{}),
        ...(pending.image_generation||{})
      };
      const initialPatch={...legacy,...pending};
      if(Object.keys(recoveryImagePatch).length)initialPatch.image_generation=recoveryImagePatch;
      data=await requestLocalSettings("POST",initialPatch);
      migrated=true;
    }else{
      const savedImage=normalizeImageGenerationSettings(data.settings.image_generation);
      const legacyImagePatch={};
      for(const [key,value] of Object.entries(legacy.image_generation||{})){
        // Migrate an old browser-only preference only when the Agent has no
        // non-default value for that exact field.
        if(savedImage[key]===DEFAULT_IMAGE_GENERATION_SETTINGS[key])legacyImagePatch[key]=value;
      }
      const patchToSave={...pending};
      const imagePatch={...legacyImagePatch,...(pending.image_generation||{})};
      if(Object.keys(imagePatch).length)patchToSave.image_generation=imagePatch;
      if(Object.keys(patchToSave).length){
        data=await requestLocalSettings("POST",patchToSave);
        migrated=Object.keys(legacyImagePatch).length>0;
      }
    }
    localSettings={...DEFAULT_LOCAL_SETTINGS,...data.settings,image_generation:normalizeImageGenerationSettings(data.settings.image_generation)};
    localSettingsLoaded=true;
    localSettingsAvailable=true;
    writePendingLocalSettings({});
    syncLegacyLocalSettings(localSettings);
    applyChatFontSize(localSettings.chat_font_size);
    syncThinkModeControl();
    const directory=data.config_directory||"pasta de configuração do IAlocal";
    setLocalSettingsStatus(
      (migrated?"Preferências migradas e salvas no computador: ":"Configurações salvas neste computador: ")+directory,
      true
    );
  }catch(error){
    localSettings={
      ...DEFAULT_LOCAL_SETTINGS,...(serverSettings||legacy),...pending,
      image_generation:normalizeImageGenerationSettings({
        ...(serverSettings?.image_generation||{}),
        ...(legacy.image_generation||{}),
        ...readImageGenerationMirror(),
        ...(pending.image_generation||{})
      })
    };
    localSettingsLoaded=true;
    localSettingsAvailable=false;
    syncLegacyLocalSettings(localSettings);
    applyChatFontSize(localSettings.chat_font_size);
    syncThinkModeControl();
    setLocalSettingsStatus(
      "Agente local indisponível. As alterações ficam temporariamente neste navegador e serão sincronizadas quando o Agent estiver conectado.",
      false
    );
  }
}
function saveLocalPreference(key,value){
  if(!Object.prototype.hasOwnProperty.call(DEFAULT_LOCAL_SETTINGS,key))return;
  if(key==="image_generation")value=normalizeImageGenerationPatch(value);
  if(key==="chat_font_size"&&(!Number.isInteger(value)||value<12||value>20))return;
  if(key==="think_mode"&&!["normal","deep","extended"].includes(value))return;
  if((key==="chat_think_enabled"||key==="chat_auto_speak"||key==="sidebar_pinned_open")&&typeof value!=="boolean")return;
  localSettings=key==="image_generation"
    ?{...localSettings,image_generation:{...getImageGenerationSettings(),...value}}
    :{...localSettings,[key]:value};
  localSettingsLoaded=true;
  syncLegacyLocalSettings(localSettings);
  const pending=readPendingLocalSettings();
  pending[key]=key==="image_generation"?{...(pending.image_generation||{}),...value}:value;
  writePendingLocalSettings(pending);
  if(!localSettingsAvailable)return;
  localSettingsWriteQueue=localSettingsWriteQueue.catch(()=>{}).then(async()=>{
    if(!localSettingsAvailable)return;
    const patch=readPendingLocalSettings();
    if(!Object.keys(patch).length)return;
    const card=$("settingsPersistenceCard");
    const title=$("settingsPersistenceTitle");
    const status=$("settingsPersistenceStatus");
    if(card)card.dataset.state="saving";
    if(title)title.textContent="Salvando preferências";
    if(status)status.textContent="Gravando as alterações no IAlocal Agent…";
    try{
      const data=await requestLocalSettings("POST",patch);
      localSettings={...localSettings,...data.settings,image_generation:normalizeImageGenerationSettings(data.settings.image_generation)};
      const stillPending=readPendingLocalSettings();
      for(const [pendingKey,pendingValue] of Object.entries(patch)){
        if(JSON.stringify(stillPending[pendingKey])===JSON.stringify(pendingValue))delete stillPending[pendingKey];
      }
      writePendingLocalSettings(stillPending);
      syncLegacyLocalSettings(localSettings);
      setLocalSettingsStatus("Configurações salvas neste computador: "+(data.config_directory||"pasta de configuração do IAlocal"),true);
    }catch(error){
      localSettingsAvailable=false;
      setLocalSettingsStatus("Não foi possível gravar no computador. A alteração ficou pendente neste navegador e será sincronizada quando o Agent voltar.",false);
    }
  });
}
function getChatFontSize(){
  if(localSettingsLoaded)return localSettings.chat_font_size;
  return readLegacyLocalSettings().chat_font_size;
}
function applyChatFontSize(value=getChatFontSize()){
  const size=Math.min(20,Math.max(12,Number(value)||DEFAULT_CHAT_FONT_SIZE));
  document.documentElement.style.setProperty("--ialocal-chat-font-size",size+"px");
  return size;
}
window.addEventListener("storage",event=>{
  if(event.key===CHAT_FONT_SIZE_KEY){
    const font=Number(event.newValue);
    if(Number.isInteger(font)&&font>=12&&font<=20){
      localSettings.chat_font_size=font;
      applyChatFontSize(font);
    }
  }
});
const RUNTIME_ACTION_URL = "http://127.0.0.1:47653/v1/runtime";
const API_CHECKS = [
  {name:"Ollama",base:"http://127.0.0.1:11434",endpoint:"/api/tags",parse:data=>(data.models||[]).map(m=>({name:m.name||m.model||"Modelo sem nome"}))},
  {name:"LM Studio",base:"http://127.0.0.1:1234",endpoint:"/v1/models",parse:data=>(data.data||[]).map(m=>({name:m.id||"Modelo sem nome"}))},
  {name:"LocalAI",base:"http://127.0.0.1:8080",endpoint:"/v1/models",parse:data=>(data.data||data.models||[]).map(m=>({name:m.id||m.name||String(m)}))},
  {name:"Jan",base:"http://127.0.0.1:1337",endpoint:"/v1/models",parse:data=>(data.data||[]).map(m=>({name:m.id||"Modelo sem nome"}))}
];
const $ = id => document.getElementById(id);
const page = document.body.dataset.page || "home";
const titles = {
  home:["Início","IA local. Sob seu controle.","Descubra o potencial do seu computador, explore modelos e conecte ferramentas de execução em um ambiente pensado para manter o trabalho perto de você."],
  overview:["Visão geral","Resumo do computador","Uma visão rápida dos recursos de IA encontrados nesta máquina."],
  models:["Modelos","Modelos instalados","Consulte e gerencie os modelos reconhecidos nos armazenamentos locais."],
  agents:["Agentes","Agentes especializados","Organize perfis, ferramentas e memória isolada para fluxos especializados."],
  store:["Loja","Descubra modelos","Explore modelos disponíveis no Ollama e instale-os no runtime local."],
  model:["Loja","Detalhes do modelo","Requisitos, compatibilidade, instalação e evidências do modelo selecionado."],
  library:["Biblioteca","Arquivos gerados","Reúna, pesquise, visualize o código e baixe os arquivos criados nas conversas."],
  executors:["Executores","Ferramentas de execução","Veja quais runtimes e ferramentas estão instalados ou ativos."],
  hardware:["Hardware","Recursos do computador","Processador, memória e aceleradores gráficos detectados localmente."],
  storage:["Armazenamento","Discos e modelos","Compare a capacidade dos discos, acompanhe o espaço disponível e explore o conteúdo de cada volume."],
  software:["Software","Bibliotecas e ambiente","Bibliotecas Python e informações técnicas reconhecidas pelo agente."],
  chat:["Chat","Conversa local","Converse diretamente com os modelos servidos pelo Ollama neste computador."],
  codehub:["Codehub","Projetos e repositórios Git","Gerencie projetos, branches, worktrees, histórico e recuperação em Git real."],
  engine:["IA Engine","Centro de controle do Engine","Acompanhe modelos, runtimes, recursos, contexto e execução em um único painel operacional."],
  setup:["Configuração","Preparar ambiente local","Instale, verifique e gerencie os componentes locais do IAlocal."]
};
function safeGet(key){try{return localStorage.getItem(key);}catch{return null;}}
function safeSet(key,value){try{localStorage.setItem(key,value);}catch{}}
function getSavedInventory(){
  try{const raw=safeGet(INVENTORY_KEY);return raw?JSON.parse(raw):null;}catch{return null;}
}
function saveInventory(payload){safeSet(INVENTORY_KEY,JSON.stringify(payload));}
function esc(value){return String(value??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));}
function bytes(value){
  const amount=Number(value);
  if(!Number.isFinite(amount)||amount<=0)return "—";
  let n=amount,u=["B","KiB","MiB","GiB","TiB"],i=0;
  while(n>=1024&&i<u.length-1){n/=1024;i++;}
  return n.toFixed(i===0?0:i>=3?2:1)+" "+u[i];
}
function ggufInventoryFingerprint(artifacts){
  const files=Array.isArray(artifacts)?artifacts:[];
  if(!files.length||files.some(file=>!file||!file.mtime_ns||!file.ctime_ns))return "";
  return files.map(file=>[
    String(file.name||""),String(file.size_bytes??0),
    String(file.mtime_ns),String(file.ctime_ns)
  ].join("\u001f")).sort().join("\u001e");
}
function ggufQuantizationLabel(header){
  const label=String(header?.file_type_label||"").trim();
  if(label&&label!=="UNKNOWN_OR_UNDECLARED")return label;
  if(header?.file_type!==null&&header?.file_type!==undefined&&header?.file_type!==""){
    return "Tipo GGUF não mapeado (enum "+String(header.file_type)+")";
  }
  return "Quantização não informada";
}
function readGgufMetadataCache(){
  try{
    const value=JSON.parse(safeGet(GGUF_METADATA_CACHE_KEY)||"{}");
    return value&&typeof value==="object"&&!Array.isArray(value)?value:{};
  }catch{return {};}
}
function saveGgufMetadata(relativePath,shards,header){
  const label=ggufQuantizationLabel(header);
  const fingerprint=ggufInventoryFingerprint(shards);
  if(!relativePath||!fingerprint)return label;
  const cache=readGgufMetadataCache();
  Object.defineProperty(cache,relativePath,{
    value:{fingerprint,label,inspected_at:Date.now()},
    enumerable:true,configurable:true,writable:true
  });
  const retained=Object.entries(cache)
    .filter(([,record])=>record&&typeof record==="object"&&Number(record.inspected_at)>0)
    .sort((a,b)=>Number(b[1].inspected_at)-Number(a[1].inspected_at))
    .slice(0,96);
  safeSet(GGUF_METADATA_CACHE_KEY,JSON.stringify(Object.fromEntries(retained)));
  return label;
}
function ggufMetadataLabel(model,selectedArtifact){
  const declared=String(model?.quantization||"").trim();
  if(declared)return declared;
  const artifact=selectedArtifact||model;
  const relativePath=String(artifact?.relative_path||"");
  if(!relativePath)return "Quantização não informada";
  const available=Array.isArray(model?.artifacts)?model.artifacts:[artifact];
  const filename=String(artifact?.name||"");
  const split=filename.match(/^(.*)-(\d{5})-of-(\d{5})\.gguf$/i);
  let inspectedArtifacts=[artifact];
  if(split){
    const prefix=split[1],count=Number(split[3]);
    const expected=new Set(Array.from({length:count},(_,index)=>
      prefix+"-"+String(index+1).padStart(5,"0")+"-of-"+String(count).padStart(5,"0")+".gguf"
    ).map(name=>name.toLowerCase()));
    inspectedArtifacts=available.filter(file=>expected.has(String(file?.name||"").toLowerCase()));
  }
  const record=readGgufMetadataCache()[relativePath];
  const fingerprint=ggufInventoryFingerprint(inspectedArtifacts);
  return record&&fingerprint&&record.fingerprint===fingerprint&&record.label
    ?String(record.label):"Quantização não informada";
}
function modelName(model){
  if(model.display_name)return model.display_name;
  if(model.source==="model-file"&&model.relative_path){
    const first=model.relative_path.split("/")[0];
    if(first&&first!=="."&&first!=="model")return first;
  }
  return model.name||"Modelo sem nome";
}
function modelSource(model){
  const source=String(model.source||"");
  if(source.startsWith("ollama"))return "Ollama";
  if(source==="huggingface-cache")return "Hugging Face";
  if(source==="model-file")return "Arquivo local";
  return model.family||"Modelo local";
}
function getPagePath(name){
  return name==="home"?"../index.html":name+".html";
}
function getInventory(){
  const saved=getSavedInventory();
  return saved&&saved.data?saved:null;
}
function isInventoryFresh(payload,now=Date.now()){
  if(!payload||!payload.data)return false;
  const scannedAt=Date.parse(payload.scanned_at||payload.data.generated_at||"");
  const age=now-scannedAt;
  return Number.isFinite(scannedAt)&&scannedAt>0&&age>=0&&age<AUTO_INVENTORY_MAX_AGE_MS;
}
async function fetchAgentInventory(){
  const controller=new AbortController();
  const timer=setTimeout(()=>controller.abort(),25000);
  try{
    const response=await fetch(AGENT_URL,{
      method:"GET",mode:"cors",credentials:"omit",cache:"no-store",
      headers:{"X-IAlocal-Client":"web-v1"},
      targetAddressSpace:"loopback",signal:controller.signal
    });
    if(!response.ok)throw new Error("HTTP "+response.status);
    return await response.json();
  }finally{clearTimeout(timer);}
}
async function ensureMediaAgentVersion(){
  const controller=new AbortController();
  const timer=setTimeout(()=>controller.abort(),3500);
  try{
    const response=await fetch("http://127.0.0.1:47653/health",{
      method:"GET",mode:"cors",credentials:"omit",cache:"no-store",
      headers:{"X-IAlocal-Client":"web-v1"},
      targetAddressSpace:"loopback",signal:controller.signal
    });
    if(!response.ok)throw new Error("Não foi possível verificar a versão do IAlocal Agent.");
    const data=await response.json();
    const current=String(data.version||"0").split(".").map(part=>Number(part)||0);
    const required=[0,29,8];
    const older=required.some((value,index)=>{
      for(let i=0;i<index;i++){if(current[i]!==required[i])return current[i]<required[i];}
      return (current[index]||0)<value;
    });
    if(older)throw new Error("Atualize o IAlocal Agent para a versão 0.29.8 ou superior para sincronizar as rotas e o manifesto atual de modelos especializados.");
    return data;
  }catch(error){
    if(error.name==="AbortError")throw new Error("O IAlocal Agent não respondeu à verificação de versão. Inicie ou atualize o Agent e tente novamente.");
    throw error;
  }finally{
    clearTimeout(timer);
  }
}
async function inspectApi(service){
  const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),1800);
  try{
    const response=await fetch(service.base+service.endpoint,{
      method:"GET",mode:"cors",credentials:"omit",cache:"no-store",
      targetAddressSpace:"loopback",signal:controller.signal
    });
    if(!response.ok)throw new Error("HTTP "+response.status);
    return {service,online:true,models:service.parse(await response.json())};
  }catch{return {service,online:false,models:[]};}
  finally{clearTimeout(timer);}
}
function setAgentStatus(connected,version,system,message){
  const label=connected?"Conectado":message||"Não verificado";
  const status=$("sidebarAgentStatus");
  if(status){status.className="status "+(connected?"ok":message?"warn":"");status.textContent=connected?"Online":message?"Offline":"Aguardando";}
  const versionNode=$("sidebarAgentVersion");
  if(versionNode)versionNode.textContent=connected?[version?"v"+version:"",system].filter(Boolean).join(" · "):message||"Aguardando conexão";
  const pageStatus=$("pageAgentStatus");
  if(pageStatus){pageStatus.className="status "+(connected?"ok":message?"warn":"");pageStatus.textContent=label;}
}
function setAgentScanningStatus(){
  const status=$("sidebarAgentStatus");
  if(status){status.className="status";status.textContent="Analisando";}
  const versionNode=$("sidebarAgentVersion");
  if(versionNode)versionNode.textContent="CPU · RAM · GPU · discos · modelos";
  const pageStatus=$("pageAgentStatus");
  if(pageStatus){pageStatus.className="status";pageStatus.textContent="Analisando computador";}
}
function setScanMessage(message){const node=$("scanState");if(node)node.textContent=message;}
function setPageNotice(message){const node=$("pageNotice");if(node)node.textContent=message||"";}
function setupAgentsPage(){
  if(window.IAlocalAgents&&typeof window.IAlocalAgents.initialize==="function"){
    void window.IAlocalAgents.initialize();
    return;
  }
  const notice=$("agentsNoticeText");
  if(notice)notice.textContent="O módulo da conversa compartilhada não foi carregado. Atualize a página.";
}
function setNavActive(){
  document.querySelectorAll("[data-page-link]").forEach(link=>{
    const active=link.dataset.pageLink===page;
    link.classList.toggle("active",active);
    if(active)link.setAttribute("aria-current","page");else link.removeAttribute("aria-current");
  });
}
function setupSidebar(){
  const toggle=$("sidebarToggle"),sidebar=$("sidebar"),backdrop=$("mobileBackdrop");
  if(!toggle||!sidebar||!backdrop)return;
  function mobile(){return window.matchMedia("(max-width: 780px)").matches;}
  let pinnedExpanded=false;
  pinnedExpanded=Boolean(localSettings.sidebar_pinned_open);
  let pointerInside=false,focusInside=false,keyboardNavigation=false;
  function isExpanded(){return pinnedExpanded||pointerInside||focusInside;}
  function syncDesktopSidebar(){
    if(mobile())return;
    const expanded=isExpanded();
    document.body.classList.toggle("sidebar-collapsed",!expanded);
    toggle.setAttribute("aria-expanded",String(expanded));
    toggle.setAttribute("aria-label",expanded?"Recolher menu":"Expandir menu");
    toggle.title=expanded?"Recolher menu":"Expandir menu";
    setSidebarToggleIcon(expanded?"panel-left-close":"panel-left-open");
  }
  function closeDrawer(){
    sidebar.classList.remove("open");backdrop.classList.remove("visible");
    if(mobile()){
      toggle.setAttribute("aria-expanded","false");
      toggle.setAttribute("aria-label","Abrir menu");
      toggle.title="Abrir menu";
      setSidebarToggleIcon("menu");
    }
  }
  if(mobile()){
    toggle.setAttribute("aria-expanded","false");
    toggle.setAttribute("aria-label","Abrir menu");
    toggle.title="Abrir menu";
    setSidebarToggleIcon("menu");
  }else{
    syncDesktopSidebar();
  }
  toggle.addEventListener("click",()=>{
    if(mobile()){
      const open=!sidebar.classList.contains("open");
      sidebar.classList.toggle("open",open);backdrop.classList.toggle("visible",open);
      toggle.setAttribute("aria-expanded",String(open));
      toggle.setAttribute("aria-label",open?"Fechar menu":"Abrir menu");
      toggle.title=open?"Fechar menu":"Abrir menu";
      setSidebarToggleIcon(open?"x":"menu");
    }else{
      pinnedExpanded=!isExpanded();
      pointerInside=false;focusInside=false;
      saveLocalPreference("sidebar_pinned_open",pinnedExpanded);
      syncDesktopSidebar();
    }
  });
  sidebar.addEventListener("pointerenter",event=>{
    if(mobile()||event.pointerType==="touch")return;
    pointerInside=true;
    syncDesktopSidebar();
  });
  sidebar.addEventListener("pointerleave",event=>{
    if(mobile()||event.pointerType==="touch")return;
    pointerInside=false;
    syncDesktopSidebar();
  });
  sidebar.addEventListener("focusin",()=>{
    if(mobile()||!keyboardNavigation)return;
    focusInside=true;
    syncDesktopSidebar();
  });
  sidebar.addEventListener("focusout",event=>{
    if(mobile()||!keyboardNavigation)return;
    focusInside=!!event.relatedTarget&&sidebar.contains(event.relatedTarget);
    syncDesktopSidebar();
  });
  backdrop.addEventListener("click",closeDrawer);
  sidebar.querySelectorAll("[data-page-link]").forEach(link=>link.addEventListener("click",()=>{if(mobile())closeDrawer();}));
  document.addEventListener("keydown",event=>{
    if(event.key==="Tab")keyboardNavigation=true;
    if(event.key==="Escape")closeDrawer();
  });
  document.addEventListener("pointerdown",()=>{
    keyboardNavigation=false;focusInside=false;
    if(!mobile())syncDesktopSidebar();
  });
  window.addEventListener("resize",()=>{
    if(!mobile()){
      closeDrawer();
      pointerInside=false;
      focusInside=keyboardNavigation&&sidebar.contains(document.activeElement);
      syncDesktopSidebar();
    }else{
      pointerInside=false;focusInside=false;
      setSidebarToggleIcon("menu");
    }
  });
}
function shellMarkup(pageName){
  const navItems=[
    {key:"home",label:"Início",icon:"⌂"},
    {key:"overview",label:"Visão geral",icon:"▦"},
    {key:"models",label:"Modelos",icon:"◇"},
    {key:"codehub",label:"Codehub",icon:"⌘"},
    {key:"engine",label:"IA Engine",icon:"▣"},
    {key:"executors",label:"Executores",icon:"↗"},
    {key:"hardware",label:"Hardware",icon:"▣"},
    {key:"storage",label:"Armazenamento",icon:"▱"},
    {key:"software",label:"Software",icon:"⌘"}
  ];
  return navItems.map(item=>{
    const path=item.key==="home"?"../index.html":"../pages/"+item.key+".html";
    const active=item.key===pageName;
    return '<a class="nav-link'+(active?" active":"")+'" href="'+path+'" data-page-link="'+item.key+'" title="'+item.label+'"'+(active?' aria-current="page"':'')+'><span class="nav-icon" aria-hidden="true">'+item.icon+'</span><span class="nav-text">'+item.label+'</span></a>';
  }).join("");
}
function setupCodehubNavigation(){
  const sidebar=$("sidebar");
  if(!sidebar)return;
  const existing=sidebar.querySelector('[data-page-link="codehub"]');
  if(existing){
    existing.classList.toggle("active",page==="codehub");
    if(page==="codehub")existing.setAttribute("aria-current","page");
    else existing.removeAttribute("aria-current");
    return;
  }
  const agents=sidebar.querySelector('[data-page-link="agents"]');
  if(!agents)return;
  const link=document.createElement("a");
  link.className="nav-link"+(page==="codehub"?" active":"");
  link.href=page==="home"?"pages/codehub.html":"codehub.html";
  link.dataset.pageLink="codehub";
  link.title="Codehub";
  if(page==="codehub")link.setAttribute("aria-current","page");
  link.innerHTML='<span class="nav-icon" aria-hidden="true">⌘</span><span class="nav-text">Codehub</span>';
  agents.insertAdjacentElement("afterend",link);
  // This item is created after the initial page-wide icon pass; render only this link.
  renderNavigationIcon(link);
}
function setupEngineNavigation(){
  const sidebar=$("sidebar");
  if(!sidebar)return;
  let link=sidebar.querySelector('[data-page-link="engine"]');
  if(!link){
    const anchor=sidebar.querySelector('[data-page-link="chat"]')||sidebar.querySelector('[data-page-link="agents"]');
    if(!anchor)return;
    link=document.createElement("a");
    link.className="nav-link";
    link.href=page==="home"?"pages/engine.html":"engine.html";
    link.dataset.pageLink="engine";
    link.title="IA Engine";
    link.innerHTML='<span class="nav-icon" aria-hidden="true">▣</span><span class="nav-text">IA Engine</span>';
    anchor.insertAdjacentElement("afterend",link);
  }
  link.classList.toggle("active",page==="engine");
  if(page==="engine")link.setAttribute("aria-current","page");
  else link.removeAttribute("aria-current");
  const icon=link.querySelector(".nav-icon");
  if(icon)icon.innerHTML=lucideSvg("cpu","lucide-icon");
}
function updatePageHeading(){
  const item=titles[page]||titles.home;
  const title=$("pageTitle"),description=$("pageDescription"),eyebrow=$("pageEyebrow");
  if(title)title.textContent=item[1];
  if(description)description.textContent=item[2];
  if(eyebrow)eyebrow.textContent=page==="home"?"Local AI inventory":"Inventário local / "+item[0];
  const crumb=$("breadcrumbCurrent");if(crumb)crumb.textContent=item[0];
  document.title="IAlocal — "+item[0];
}
function groupInventoryModels(models){
  const groups=new Map();
  const generic=new Set(["downloads","models","model","image","tts","weights","checkpoints","snapshots","hub","huggingface"]);
  for(const model of models||[]){
    if(model.source!=="model-file"||!model.relative_path){
      groups.set("single:"+String(model.source||"")+":"+String(model.name||""),model);
      continue;
    }
    const parts=String(model.relative_path).split("/").filter(Boolean);
    let rootIndex=parts.findIndex(part=>!generic.has(part.toLowerCase()));
    if(rootIndex<0)rootIndex=Math.max(0,parts.length-2);
    if(rootIndex>=parts.length-1&&parts.length>1)rootIndex=parts.length-2;
    const rootParts=parts.slice(0,rootIndex+1);
    const key="file-group:"+rootParts.join("/").toLowerCase();
    let group=groups.get(key);
    if(!group){
      group={...model,name:parts[rootIndex]||model.name,display_name:parts[rootIndex]||model.name,
        relative_path:rootParts.join("/"),locations:[],location_roots:[],artifacts:[],size_bytes:0,artifact_count:0,
        grouped_artifacts:true};
      groups.set(key,group);
    }
    group.artifacts.push(model);
    group.artifact_count++;
    group.size_bytes+=Number(model.size_bytes)||0;
    const fileRelative=String(model.relative_path||"");
    const fileLocations=Array.isArray(model.locations)?model.locations:[model.path].filter(Boolean);
    fileLocations.forEach(filePath=>{
      const absolute=String(filePath||"");
      const suffix="/"+fileRelative;
      if(!fileRelative||!absolute.startsWith("/")||!absolute.endsWith(suffix))return;
      const base=absolute.slice(0,-suffix.length);
      const locationRoot=(base.replace(/\/$/,"")+"/"+rootParts.join("/")).replace(/\/$/,"");
      if(!group.location_roots.includes(locationRoot))group.location_roots.push(locationRoot);
      if(!group.locations.includes(absolute))group.locations.push(absolute);
    });
    if(model.managed_by_ialocal)group.managed_by_ialocal=true;
    if(model.origin_label==="Baixado pelo IAlocal")group.origin_label=model.origin_label;
  }
  return Array.from(groups.values());
}

function llamaRuntimeFetch(path="",options={}){
  const method=options.method||"GET";
  const init={method,mode:"cors",credentials:"omit",cache:"no-store",
    headers:{"X-IAlocal-Client":"web-v1",...(method==="GET"?{}:{"Content-Type":"application/json"})},
    targetAddressSpace:"loopback"};
  if(method!=="GET")init.body=JSON.stringify(options.body||{});
  return fetch(GGUF_RUNTIME_URL+path,init).then(async response=>{
    const data=await response.json().catch(()=>({}));
    if(!response.ok)throw new Error(data.error||("HTTP "+response.status));
    return data;
  });
}
function llamaRuntimeErrorLabel(code){
  const labels={
    llama_build_prerequisites_missing:"Dependências de compilação incompletas",
    llama_memory_budget_below_safe_minimum:"RAM disponível insuficiente para reservar margem segura",
    llama_insufficient_system_memory:"O orçamento de RAM não comporta este modelo",
    llama_insufficient_vram:"A VRAM livre não comporta as camadas solicitadas",
    llama_vulkan_gpu_unavailable:"Vulkan físico não está disponível",
    llama_vulkan_build_required:"O executor precisa ser compilado com Vulkan para usar GPU",
    llama_context_exceeds_native_limit:"Contexto solicitado excede o limite declarado no GGUF",
    llama_not_built:"llama.cpp ainda não foi compilado",
    llama_runtime_revision_mismatch:"Os binários pertencem a outra revisão do llama.cpp; recompile a base fixada antes de iniciar.",
    systemd_user_unavailable:"systemd --user indisponível nesta sessão",
    llama_build_in_progress:"A compilação já está em andamento",
    llama_runtime_start_in_progress:"O runtime ainda está inicializando ou encerrando; aguarde a estabilização antes de trocar de modelo",
    llama_runtime_busy:"A fila local está cheia ou expirou; há uma execução ativa e até duas solicitações aguardando.",
    llama_qwen3next_patch_rebuild_required:"Recompile o llama.cpp para ativar o carregamento sob demanda dos especialistas Qwen3-Next",
    llama_smoke_test_timeout:"O teste de inferência excedeu o tempo limite",
    llama_smoke_test_connection_failed:"Não foi possível conectar ao servidor de inferência",
    llama_smoke_test_response_invalid:"O servidor retornou uma resposta inválida",
    llama_smoke_test_empty_response:"O servidor não gerou conteúdo",
    llama_invalid_moe_cache_mib:"O tamanho do cache MoE deve ser 0 ou entre 64 e 4096 MiB",
    llama_moe_cache_mib_below_minimum:"O cache MoE mínimo é de 64 MiB",
    llama_invalid_moe_cache_host_mib:"O cache MoE no host deve ser 0 ou entre 64 e 2048 MiB",
    llama_moe_cache_host_mib_below_minimum:"O cache MoE no host mínimo é de 64 MiB",
    llama_moe_cache_host_requires_gpu_cache:"O cache MoE no host exige o cache MoE na GPU",
    llama_invalid_moe_cache_cpu_share:"A proporção de faltas calculadas pela CPU deve estar entre 0 e 1",
    llama_invalid_speculative_mode:"Modo de speculative decoding não suportado",
    llama_speculative_mode_requires_reload:"O perfil speculative mudou. Descarregue o modelo ativo e carregue-o novamente para aplicar a nova configuração.",
    llama_moe_cache_share_requires_cache:"A proporção de CPU só pode ser definida com o cache MoE habilitado",
    llama_moe_cache_requires_gpu_layers:"O cache MoE exige pelo menos uma camada na GPU",
    llama_moe_cache_model_unsupported:"O cache experimental desta etapa só aceita Qwen3-Coder-Next/Qwen3Next com 512 especialistas",
    llama_build_failed:"A compilação do llama.cpp falhou",
    llama_expected_binary_missing:"A compilação terminou sem produzir llama-cli e llama-server executáveis",
    llama_binary_version_probe_failed:"Os binários foram gerados, mas falharam na verificação --version",
    llama_pinned_commit_verification_failed:"A fonte do llama.cpp não corresponde ao commit fixado",
    llama_source_tree_dirty:"A árvore local do llama.cpp contém alterações inesperadas",
    llama_moe_cache_source_missing:"O código-fonte do cache MoE não foi encontrado",
    llama_vulkan_build_not_selected:"O build terminou sem Vulkan, embora o pré-requisito estivesse disponível; revise o diagnóstico antes de continuar",
    llama_build_did_not_produce_binaries:"A compilação terminou sem produzir os binários esperados",
    llama_build_poll_timeout:"A compilação continua em andamento; atualize o estado para retomar o acompanhamento",
    llama_runtime_other_model_active:"Outro modelo está ativo; descarregue-o antes de selecionar outro",
    llama_active_model_requires_diagnostics:"O modelo já está carregado, mas sua validação não passou; consulte os detalhes antes de tentar novamente",
    llama_adaptive_capacity_pressure:"Mesmo após reduzir o contexto, o pré-flight ainda prevê pressão de recursos. O carregamento automático foi bloqueado para preservar o sistema",
    llama_smoke_test_not_passed:"O smoke test não confirmou inferência válida",
    llama_runtime_validation_not_persisted:"O runtime não persistiu o resultado da validação",
    llama_runtime_start_poll_timeout:"O carregamento ainda não foi confirmado; atualize o estado para retomar a verificação",
    llama_server_not_healthy:"O serviço não atingiu estado saudável",
    llama_external_server_not_managed:"Foi detectado um servidor externo não gerenciado pelo IAlocal",
  };
  const value=String(code||"runtime_error");
  if(value.startsWith("llama_smoke_test_http_"))return "Servidor de inferência respondeu HTTP "+value.slice("llama_smoke_test_http_".length);
  if(value.startsWith("llama_build_step_failed:"))return "Uma etapa da compilação falhou: "+value.slice("llama_build_step_failed:".length).replaceAll("_"," ");
  return labels[value]||value.replaceAll("_"," ");
}
function populateLlamaRuntimeModels(models){
  const select=$("llamaModelSelect");if(!select)return;
  const previous=select.value;
  const candidates=(Array.isArray(models)?models:[]).filter(item=>{
    if(item?.source!=="model-file"||typeof item.path!=="string"||typeof item.relative_path!=="string"||!String(item.name||"").toLowerCase().endsWith(".gguf"))return false;
    const shard=String(item.name).match(/-(\d{5})-of-(\d{5})\.gguf$/i);
    return !shard||shard[1]==="00001";
  }).sort((a,b)=>String(a.name).localeCompare(String(b.name),"pt-BR"));
  select.replaceChildren();
  if(!candidates.length){
    const option=document.createElement("option");option.value="";option.textContent="Nenhum GGUF reconhecido no inventário";select.appendChild(option);
    select.disabled=true;return;
  }
  candidates.forEach(item=>{
    const option=document.createElement("option");
    option.value=item.path;
    option.dataset.relativePath=item.relative_path;
    option.textContent=String(item.name)+" · "+bytes(item.size_bytes);
    option.title=item.relative_path;
    select.appendChild(option);
  });
  select.disabled=false;
  const preferred=candidates.find(item=>/qwen3[-_ ]?coder[-_ ]?next/i.test(String(item.name||"")));
  select.value=candidates.some(item=>item.path===previous)?previous:(preferred||candidates[0]).path;
}
function llamaRuntimeSelectedModel(){
  const select=$("llamaModelSelect");
  const option=select?.selectedOptions?.[0];
  return {
    path:select?.value||"",
    relativePath:option?.dataset?.relativePath||"",
    label:option?.textContent||"",
    isQwen:/qwen3[- ]?coder[- ]?next|qwen3next/i.test(option?.textContent||"")
  };
}
function llamaRuntimeManualOptions(){
  return {
    context_size:Number($("llamaContextSize")?.value||2048),
    gpu_layers:Number($("llamaGpuLayers")?.value||0),
    moe_cache_mib:Number($("llamaMoeCacheMiB")?.value||0),
    moe_cache_cpu_share:Number($("llamaMoeCacheCpuShare")?.value||0),
    moe_cache_host_mib:Number($("llamaMoeCacheHostMiB")?.value||0),
    speculative_mode:String($("llamaSpeculativeMode")?.value||"off")
  };
}
function llamaRuntimeSetBusy(value){
  window.ialocalLlamaRuntimeBusy=Boolean(value);
  document.querySelectorAll("[data-llama-runtime-action],#llamaRuntimeAutoLoadButton").forEach(button=>{
    button.disabled=Boolean(value);
  });
  const manual=$("llamaManualProfileToggle");
  if(manual)manual.disabled=Boolean(value);
  const resident=$("llamaResidentMode");
  if(resident)resident.disabled=Boolean(value);
  const model=$("llamaModelSelect");
  if(model)model.disabled=Boolean(value)||!model.value;
  const speculative=$("llamaSpeculativeMode");
  if(speculative)speculative.disabled=Boolean(value);
  const refresh=$("llamaRuntimeRefreshButton");
  if(refresh)refresh.disabled=Boolean(value);
  const fields=$("llamaManualProfileFields");
  if(fields)fields.disabled=!manual?.checked||Boolean(value);
}
function llamaRuntimeReport(text){
  const report=$("llamaRuntimeDetails");
  if(report)report.textContent=String(text||"");
}
function llamaRuntimeState(text,kind=""){
  const state=$("llamaRuntimeState");
  if(!state)return;
  state.textContent=String(text||"");
  state.className="llama-runtime-state"+(kind?" is-"+kind:"");
}
function llamaRuntimeWait(ms){
  return new Promise(resolve=>window.setTimeout(resolve,ms));
}
async function llamaRuntimeWaitForBuild(selected,onUpdate,requireVulkan=false){
  const deadline=Date.now()+45*60*1000;
  let status=await llamaRuntimeFetch();
  while(Date.now()<deadline){
    onUpdate?.(status);
    if(status.build_status==="failed"||status.build_error){
      throw new Error(status.build_error||"llama_build_failed");
    }
    const ready=Boolean(status.binary_ready);
    const revisionReady=status.pinned_revision_ready===true;
    const patchReady=!selected.isQwen||status.qwen3next_patch_ready===true;
    const backendReady=!requireVulkan||status.build_backend==="vulkan";
    if(!status.build_active&&ready&&revisionReady&&patchReady&&backendReady)return status;
    if(!status.build_active&&ready&&!revisionReady)throw new Error("llama_runtime_revision_mismatch");
    if(!status.build_active&&ready&&!patchReady)throw new Error("llama_qwen3next_patch_rebuild_required");
    if(!status.build_active&&ready&&patchReady&&!backendReady)throw new Error("llama_vulkan_build_not_selected");
    if(!status.build_active&&!ready)throw new Error(status.reason||"llama_build_did_not_produce_binaries");
    await llamaRuntimeWait(1800);
    status=await llamaRuntimeFetch();
  }
  throw new Error("llama_build_poll_timeout");
}
async function llamaRuntimeEnsureBuild(selected,status,onUpdate,manualOptions=null){
  const qwenNeedsPatch=selected.isQwen&&status.qwen3next_patch_ready!==true;
  const revisionNeedsRebuild=status.pinned_revision_ready!==true;
  const vulkanNeedsRebuild=status.vulkan_ready===true&&status.build_backend!=="vulkan";
  const needsBuild=!status.binary_ready||revisionNeedsRebuild||qwenNeedsPatch||vulkanNeedsRebuild;
  const requireVulkan=status.vulkan_ready===true;
  if(status.build_active)return llamaRuntimeWaitForBuild(selected,onUpdate,requireVulkan);
  if(!needsBuild)return status;
  if(!status.can_build)throw new Error(status.reason||"llama_build_prerequisites_missing");
  onUpdate?.({...status,state:"building"});
  await llamaRuntimeFetch("/build",{method:"POST",body:{}});
  return llamaRuntimeWaitForBuild(selected,onUpdate,requireVulkan);
}
function llamaRuntimeRecommendationText(result){
  const plan=result.recommendation||{};
  const capacity=result.capacity||{};
  const lines=[
    "Perfil automático: "+String(plan.profile_id||"não identificado"),
    "Contexto: "+String(plan.context_size||capacity.context_size||"desconhecido")+" tokens",
    "Camadas GPU: "+String(plan.gpu_layers??0),
    "Cache MoE GPU: "+String(plan.moe_cache_mib??0)+" MiB",
    "Cache MoE Host: "+String(plan.moe_cache_host_mib??capacity.moe_cache_host_mib??0)+" MiB",
    "Faltas do cache na CPU: "+(Number(plan.moe_cache_cpu_share||0)*100).toFixed(0)+"%",
    "KV Cache: "+String(capacity.kv_cache_type||"f16").toUpperCase(),
    "Flash Attention: "+String(capacity.flash_attention||"auto").toUpperCase(),
    "Batch/ubatch: "+String(capacity.batch_size??"auto")+"/"+String(capacity.ubatch_size??"auto"),
    "RADV_PERFTEST: "+String(capacity.radv_perftest||"padrão"),
    "Speculative Decoding: "+String(capacity.speculative_mode||plan.speculative_mode||"off"),
    "Reserva de speculative: "+(Number(capacity.speculative_memory_reserve_bytes||plan.speculative_memory_reserve_bytes)>0?bytes(Number(capacity.speculative_memory_reserve_bytes||plan.speculative_memory_reserve_bytes)):"nenhuma"),
    "Pré-flight: "+String(plan.capacity_status||"desconhecido").toUpperCase(),
    "Motivo: "+String(plan.reason||"não informado"),
    "Estimativa, não medição: "+(plan.estimate_only===true?"sim":"não confirmado"),
    "Medição física exigida: "+(plan.requires_host_measurement===true?"sim":"não informada")
  ];
  if(capacity.kv_cache_ram_budget_bytes>0){
    const share=Number(capacity.kv_cache_ram_share)||0.40;
    lines.push("KV Cache na RAM: "+bytes(capacity.system_ram_kv_estimate_bytes||0)+" estimados · teto de "+bytes(capacity.kv_cache_ram_budget_bytes));
    lines.push("Orçamento dinâmico: "+(share*100).toFixed(0)+"% de MemAvailable no início, limitado após pesos, buffers e reserva do sistema.");
  }
  if(capacity.kv_cache_ram_pressure===true)lines.push("Bloqueio: o KV Cache estimado excede o orçamento seguro de RAM.");
  if(capacity.resource_state)lines.push("Estado de recursos: "+String(capacity.resource_state));
  if(capacity.note)lines.push(String(capacity.note));
  return lines.join("\n");
}
function llamaRuntimeRenderRecommendation(result){
  const plan=result.recommendation||{};
  const summary=$("llamaRuntimeProfileSummary");
  if(summary){
    const name=plan.profile_id==="qwen3next-vulkan-moe-cache"
      ?"Qwen3-Next · Vulkan experimental"
      :plan.profile_id==="qwen3next-cpu-demand-paged"
        ?"Qwen3-Next · CPU demand-paged"
        :plan.profile_id==="generic-vulkan-adaptive"
          ?"GGUF · Vulkan adaptativo"
          :"GGUF · CPU";
    summary.textContent=name+" · "+String(plan.context_size||2048)+" tokens · "+
      String(plan.reason||"perfil selecionado por pré-flight local");
  }
  llamaRuntimeReport(llamaRuntimeRecommendationText(result));
}
function renderLlamaRuntimeBuildOutput(status){
  const panel=$("llamaRuntimeBuildOutputPanel");
  const output=$("llamaRuntimeBuildOutput");
  if(!panel||!output)return;
  const value=String(status.build_log_tail||"");
  const active=Boolean(status.build_active);
  panel.hidden=!value.trim()&&!active;
  const statusNode=$("llamaRuntimeBuildOutputStatus");
  if(statusNode){
    statusNode.textContent=active
      ?"Atualização automática · a cada 1,8 s"
      :status.build_status==="failed"?"Build encerrado com erro"
        :status.binary_ready?"Última compilação concluída":"Sem compilação ativa";
  }
  if(output.textContent!==value){
    const nearBottom=output.scrollHeight-output.clientHeight-output.scrollTop<72;
    output.textContent=value||"Aguardando a primeira saída do compilador…";
    if(nearBottom)output.scrollTop=output.scrollHeight;
  }
}
function renderLlamaRuntimeStatus(status){
  renderLlamaRuntimeBuildOutput(status);
  const stateNode=$("llamaRuntimeState"),details=$("llamaRuntimeDetails");
  if(!stateNode||!details)return;
  const states={not_built:"Não compilado",built:"Compilado · parado",stopped:"Compilado · parado",
    building:"Compilação em andamento",queued:"Compilação na fila",starting:"Carregando modelo",
    running:"Servidor ativo",running_external:"Servidor externo detectado",failed:"Falha na compilação",
    state_unreadable:"Estado local ilegível"};
  const inferenceValidated=Boolean(status.available&&status.last_smoke_test?.status==="passed");
  const lastWarmup=status.last_warmup||{};
  const residencyReady=Boolean(inferenceValidated&&status.resident_enabled&&lastWarmup.status==="passed");
  stateNode.textContent=(residencyReady
    ?"Modelo carregado · aquecido · residência ativa"
    :inferenceValidated
      ?"Modelo carregado · inferência validada"
      :(states[status.state]||status.state||"Estado desconhecido"))+
    (status.available?" · API local saudável":"");
  stateNode.className="llama-runtime-state"+(status.available?" is-ready":status.state==="failed"?" is-error":"");
  const memory=status.memory||{};
  const capacity=status.capacity_preflight||{};
  const checks=Array.isArray(status.prerequisite_checks)?status.prerequisite_checks:[];
  const failed=checks.filter(item=>!item.ok);
  const lastSmoke=status.last_smoke_test||{};
  const selected=llamaRuntimeSelectedModel();
  const activeManaged=Boolean(status.available&&status.managed&&status.service_active);
  const lines=[
    "Backend de compilação: "+String(status.build_backend||"não selecionado").toUpperCase(),
    "RAM disponível no momento: "+(Number(memory.available_bytes)>0?bytes(memory.available_bytes):"desconhecida"),
    "Vulkan físico: "+((status.vulkan_devices||[]).join(", ")||"não confirmado"),
    "Driver Vulkan: "+String(status.vulkan_driver_name||"não identificado"),
    "Mesa: "+String(status.vulkan_mesa_version||"versão não identificada"),
    "RADV nogttspill: "+(status.radv_nogttspill_supported?"disponível (Mesa >= 25.2)":"não disponível/não confirmado"),
    "nogttspill ativo no perfil: "+(status.radv_nogttspill_enabled?"sim":"não"),
    "Vulkan pronto: "+(status.vulkan_ready?"sim":"não"),
    "Dependências ausentes/opcionais: "+(failed.map(item=>item.name).join(", ")||"nenhuma"),
    "Estado da compilação: "+String(status.build_status||"desconhecido")+(status.build_active?" · ativo":""),
    "Último teste de inferência: "+String(lastSmoke.status||"não executado"),
    "Pré-aquecimento: "+String(lastWarmup.status||"não executado"),
    "TTFT do warm-up: "+(Number.isFinite(Number(lastWarmup.first_fragment_ms))?String(lastWarmup.first_fragment_ms)+" ms":"não medido"),
    "Residência na sessão: "+(status.resident_enabled?"habilitada":"desabilitada"),
    "Speculative Decoding ativo: "+String(status.last_speculative_mode||"off"),
    (activeManaged?"Modelo ativo: ":"Último modelo configurado: ")+String(status.last_model||"nenhum"),
    "Motivo/bloqueio: "+(status.reason?llamaRuntimeErrorLabel(status.reason):"nenhum informado")
  ];
  if(Number(capacity.kv_cache_ram_budget_bytes)>0){
    const share=Number(capacity.kv_cache_ram_share)||0.40;
    lines.push("KV Cache na RAM: "+bytes(capacity.system_ram_kv_estimate_bytes||0)+" estimados · limite "+bytes(capacity.kv_cache_ram_budget_bytes));
    lines.push("Orçamento no carregamento: "+(share*100).toFixed(0)+"% de MemAvailable, descontando pesos e reserva de segurança.");
    lines.push("Posicionamento do KV Cache: "+(capacity.kv_cache_ram_placement==="system_ram"?"RAM do sistema":"não confirmado"));
  }
  if(capacity.kv_cache_ram_pressure===true)lines.push("Pressão de KV Cache: contexto bloqueado pelo limite adaptativo.");
  if(lastSmoke.status==="passed")lines.push("Smoke test: PASS");
  if(lastWarmup.status==="passed")lines.push("Warm-up: PASS · "+String(lastWarmup.duration_ms||0)+" ms total");
  if(lastWarmup.status==="failed"&&lastWarmup.error)lines.push("Falha no warm-up: "+llamaRuntimeErrorLabel(lastWarmup.error));
  if(status.resident_enable_error)lines.push("Autoinicialização não habilitada: "+llamaRuntimeErrorLabel(status.resident_enable_error));
  if(lastSmoke.status==="failed"&&lastSmoke.error)lines.push("Falha no último teste de inferência: "+llamaRuntimeErrorLabel(lastSmoke.error));
  if(status.build_patch_version)lines.push("Patch local do loader: "+String(status.build_patch_version)+" · "+String(status.build_patch_sha256||"SHA-256 ausente"));
  if(status.build_error)lines.push("Falha registrada: "+llamaRuntimeErrorLabel(status.build_error));
  if(status.build_diagnostic)lines.push("Diagnóstico original do systemd: "+String(status.build_diagnostic).slice(0,1200));
  if(selected.isQwen&&status.qwen3next_patch_ready!==true)lines.push("Qwen3-Next: o loader com patch de especialistas sob demanda será preparado antes do carregamento");
  details.textContent=lines.join("\n");
  const build=$("llamaRuntimeBuildButton"),stop=$("llamaRuntimeStopButton");
  const smoke=$("llamaRuntimeSmokeButton"),preflight=$("llamaRuntimePreflightButton");
  const primary=$("llamaRuntimeAutoLoadButton");
  const hasModel=Boolean(selected.path);
  const busy=Boolean(window.ialocalLlamaRuntimeBusy);
  const select=$("llamaModelSelect");
  if(select)select.disabled=busy||!hasModel;
  const manualControl=$("llamaManualProfileToggle");
  if(manualControl)manualControl.disabled=busy;
  const manual=Boolean(manualControl?.checked);
  const fields=$("llamaManualProfileFields");
  if(fields)fields.disabled=!manual||busy;
  if(build)build.disabled=busy||!status.can_build;
  if(stop)stop.disabled=busy||!status.can_stop;
  if(smoke)smoke.disabled=busy||!status.can_smoke_test;
  if(preflight)preflight.disabled=busy||!hasModel;
  if(primary){
    const otherModelActive=Boolean((status.server_healthy||status.service_active)&&status.last_model&&status.last_model!==selected.relativePath);
    primary.disabled=busy||!hasModel||otherModelActive;
    primary.textContent=manual?"Carregar com parâmetros manuais":"Preparar e carregar modelo";
    primary.title=otherModelActive?"Descarregue o modelo ativo antes de selecionar outro.":"";
  }
}
let llamaRuntimeStatusRequestSerial=0;
let llamaRuntimeBackgroundPollTimer=null;
function syncLlamaRuntimeBackgroundPolling(status){
  const shouldPoll=!window.ialocalLlamaRuntimeBusy&&Boolean(
    status?.build_active||(status?.service_active&&(!status?.available||!status?.inference_validated))||(status?.resident_mode&&!status?.resident_ready)
  );
  if(shouldPoll&&!llamaRuntimeBackgroundPollTimer){
    llamaRuntimeBackgroundPollTimer=window.setInterval(()=>{
      if(document.visibilityState!=="hidden")void refreshLlamaRuntimeStatus();
    },2500);
  }else if(!shouldPoll&&llamaRuntimeBackgroundPollTimer){
    window.clearInterval(llamaRuntimeBackgroundPollTimer);
    llamaRuntimeBackgroundPollTimer=null;
  }
}
async function refreshLlamaRuntimeStatus(){
  const requestSerial=++llamaRuntimeStatusRequestSerial;
  const button=$("llamaRuntimeRefreshButton");
  if(button)button.disabled=true;
  try{
    const status=await llamaRuntimeFetch();
    if(requestSerial!==llamaRuntimeStatusRequestSerial)return null;
    renderLlamaRuntimeStatus(status);
    syncLlamaRuntimeBackgroundPolling(status);
    return status;
  }catch(error){
    if(requestSerial===llamaRuntimeStatusRequestSerial){
      llamaRuntimeState("Agente/runtime indisponível","error");
      llamaRuntimeReport(llamaRuntimeErrorLabel(error.message)+" · Confirme a conexão do IAlocal Agent.");
    }
    return null;
  }finally{
    if(button&&requestSerial===llamaRuntimeStatusRequestSerial){
      button.disabled=Boolean(window.ialocalLlamaRuntimeBusy);
    }
  }
}
async function llamaRuntimeWaitForModel(relativePath,onUpdate){
  const deadline=Date.now()+30*60*1000;
  let status=await llamaRuntimeFetch();
  while(Date.now()<deadline){
    if(status.server_healthy&&!status.managed)throw new Error("llama_external_server_not_managed");
    if(status.last_model&&status.last_model!==relativePath)throw new Error("llama_runtime_other_model_active");
    if(status.available){
      if(status.resident_mode){
        if(status.last_smoke_test?.status==="failed")throw new Error(status.last_smoke_test.error||"llama_smoke_test_not_passed");
        if(status.last_warmup?.status==="failed")throw new Error(status.last_warmup.error||"llama_warmup_failed");
        if(status.last_smoke_test?.status==="passed"&&status.last_warmup?.status==="passed")return status;
      }else{
        return status;
      }
      if(status.last_smoke_test?.status==="failed"){
        throw new Error(status.last_smoke_test.error||"llama_smoke_test_not_passed");
      }
    }
    if(status.service_active){
      onUpdate?.(status);
      await llamaRuntimeWait(2500);
      status=await llamaRuntimeFetch();
      continue;
    }
    if(status.state==="failed")throw new Error(status.reason||status.build_error||"llama_server_not_healthy");
    throw new Error("llama_server_not_healthy");
  }
  throw new Error("llama_runtime_start_poll_timeout");
}
async function llamaRuntimeRunSmokeAndConfirm(selected,residentMode){
  let status=await llamaRuntimeFetch();
  const smokePassed=status.last_smoke_test?.status==="passed";
  const warmupPassed=status.last_warmup?.status==="passed";
  if(!smokePassed||(residentMode&&!warmupPassed)){
    if(smokePassed&&residentMode&&status.last_warmup?.status==="failed"){
      const warmed=await llamaRuntimeFetch("/warmup",{method:"POST",body:{}});
      if(warmed.status!=="passed")throw new Error(warmed.error||"llama_warmup_failed");
    }else{
      const smoke=await llamaRuntimeFetch("/smoke-test",{method:"POST",body:{}});
      if(smoke.status!=="passed")throw new Error(smoke.error||"llama_smoke_test_not_passed");
      if(residentMode&&smoke.last_warmup?.status!=="passed"){
        throw new Error(smoke.last_warmup?.error||"llama_warmup_failed");
      }
    }
    status=await llamaRuntimeFetch();
  }
  if(residentMode&&!status.resident_enabled){
    const enabled=await llamaRuntimeFetch("/residency/enable",{method:"POST",body:{}});
    if(!enabled.resident_enabled)throw new Error(enabled.error||"llama_residency_enable_failed");
    status=await llamaRuntimeFetch();
  }
  if(!status.available||status.last_smoke_test?.status!=="passed"||status.last_model!==selected.relativePath){
    throw new Error("llama_runtime_validation_not_persisted");
  }
  if(residentMode&&(!status.resident_enabled||status.last_warmup?.status!=="passed")){
    throw new Error(status.resident_enable_error||"llama_residency_not_enabled");
  }
  return status;
}
async function runLlamaRuntimeWorkflow(){
  const selected=llamaRuntimeSelectedModel();
  if(!selected.path||!selected.relativePath)throw new Error("gguf_model_not_found_in_inventory");
  const speculativeMode=String($("llamaSpeculativeMode")?.value||"off");
  const manual=Boolean($("llamaManualProfileToggle")?.checked);
  const residentMode=$("llamaResidentMode")?.checked===true;
  let status=await llamaRuntimeFetch();

  if(status.server_healthy||status.service_active){
    if(!status.managed)throw new Error("llama_external_server_not_managed");
    if(status.available&&status.last_smoke_test?.status==="passed"&&String(status.last_speculative_mode||"off")!==speculativeMode){
      throw new Error("llama_speculative_mode_requires_reload");
    }
    if(status.last_model!==selected.relativePath)throw new Error("llama_runtime_other_model_active");
    if(status.available&&status.last_smoke_test?.status==="passed"){
      if(residentMode&&!status.resident_mode){
        llamaRuntimeState("Ativando residência · reaplicando perfil validado");
        await llamaRuntimeFetch("/start",{method:"POST",body:{
          model_path:selected.path,
          context_size:Number(status.last_context_size||2048),
          gpu_layers:Number(status.last_gpu_layers||0),
          moe_cache_mib:Number(status.last_moe_cache_mib||0),
          moe_cache_cpu_share:Number(status.last_moe_cache_cpu_share||0),
          moe_cache_host_mib:Number(status.last_moe_cache_host_mib||0),
          resident_mode:true,
          speculative_mode:String(status.last_speculative_mode||"off")
        }});
        status=await llamaRuntimeWaitForModel(selected.relativePath,()=>llamaRuntimeState("Recarregando modelo para residência"));
        status=await llamaRuntimeRunSmokeAndConfirm(selected,true);
      }else if(residentMode&&(!status.resident_enabled||status.last_warmup?.status!=="passed")){
        if(status.last_warmup?.status==="pending"||status.last_smoke_test?.status==="not_run"){
          llamaRuntimeState("Runtime residente · aguardando validação de inicialização");
          status=await llamaRuntimeWaitForModel(selected.relativePath,()=>llamaRuntimeState("Executando smoke test e warm-up da sessão"));
        }
        status=await llamaRuntimeRunSmokeAndConfirm(selected,true);
      }
      llamaRuntimeState(residentMode
        ?"Modelo aquecido · residência da sessão ativa"
        :"Modelo já está carregado e validado","ready");
      llamaRuntimeReport(residentMode
        ?"O modelo já estava ativo; o warm-up e a habilitação de inicialização na sessão foram confirmados."
        :"O GGUF selecionado já está ativo. Nenhuma troca ou reinicialização foi executada.");
      return status;
    }
    if(status.service_active){
      llamaRuntimeState("Runtime gerenciado já iniciou · aguardando saúde local");
      status=await llamaRuntimeWaitForModel(selected.relativePath,current=>{
        llamaRuntimeState(current.state==="starting"?"Aguardando inicialização do servidor":"Verificando saúde local");
      });
      llamaRuntimeState("Runtime saudável · validando inferência e pré-aquecimento");
      const checked=await llamaRuntimeRunSmokeAndConfirm(selected,residentMode);
      llamaRuntimeState(residentMode
        ?"Modelo aquecido · residência da sessão ativa"
        :"Modelo carregado · inferência validada","ready");
      llamaRuntimeReport("O modelo já estava iniciando. Saúde local, smoke test"+(residentMode?", warm-up e autoinicialização":"")+" foram verificados.");
      return checked;
    }
    throw new Error("llama_active_model_requires_diagnostics");
  }

  const updateBuild=status=>{
    renderLlamaRuntimeStatus(status);
    const label=status.build_active?"Preparando llama.cpp · compilação em andamento":"Verificando binários e patch do loader";
    llamaRuntimeState(label);
  };
  const manualConfig=manual?llamaRuntimeManualOptions():null;
  status=await llamaRuntimeEnsureBuild(selected,status,updateBuild,manualConfig);

  let profile;
  if(manual){
    const config=llamaRuntimeManualOptions();
    const preflight=await llamaRuntimeFetch("/preflight",{method:"POST",body:{model_path:selected.path,...config}});
    const capacity=preflight.capacity||{};
    llamaRuntimeReport(llamaRuntimeRecommendationText({
      recommendation:{
        profile_id:"manual",context_size:config.context_size,gpu_layers:config.gpu_layers,
        moe_cache_mib:config.moe_cache_mib,moe_cache_cpu_share:config.moe_cache_cpu_share,
        moe_cache_host_mib:config.moe_cache_host_mib,
        capacity_status:capacity.status,reason:"Configuração manual solicitada pelo usuário.",
        estimate_only:capacity.estimate_only===true,requires_host_measurement:true
      },capacity
    }));
    if(capacity.status!=="pass")throw new Error("llama_adaptive_capacity_pressure");
    profile=config;
  }else{
    const recommendation=await llamaRuntimeFetch("/recommend",{method:"POST",body:{model_path:selected.path,context_size:2048,speculative_mode:speculativeMode}});
    llamaRuntimeRenderRecommendation(recommendation);
    const plan=recommendation.recommendation||{};
    if(plan.capacity_status!=="pass")throw new Error("llama_adaptive_capacity_pressure");
    profile={
      context_size:Number(plan.context_size),gpu_layers:Number(plan.gpu_layers||0),
      moe_cache_mib:Number(plan.moe_cache_mib||0),moe_cache_cpu_share:Number(plan.moe_cache_cpu_share||0),
      moe_cache_host_mib:Number(plan.moe_cache_host_mib||0),
      speculative_mode:String(plan.speculative_mode||"off")
    };
  }

  llamaRuntimeState("Carregando modelo com o perfil validado…");
  await llamaRuntimeFetch("/start",{method:"POST",body:{model_path:selected.path,...profile,resident_mode:residentMode}});
  status=await llamaRuntimeWaitForModel(selected.relativePath,current=>{
    llamaRuntimeState(current.state==="starting"?"Carregando modelo · aguardando saúde local":"Aguardando o runtime local");
  });
  llamaRuntimeState(residentMode
    ?"Runtime saudável · smoke test e pré-aquecimento"
    :"Runtime saudável · executando teste de inferência");
  status=await llamaRuntimeRunSmokeAndConfirm(selected,residentMode);
  llamaRuntimeState(residentMode
    ?"Modelo carregado · aquecido · residência ativa"
    :"Modelo carregado · inferência validada","ready");
  llamaRuntimeReport([
    $("llamaRuntimeDetails")?.textContent||"",
    "",
    "Identidade: "+selected.relativePath,
    "Perfil aplicado: "+(manual?"manual":"automático"),
    "Contexto: "+profile.context_size+" tokens",
    "Camadas GPU: "+profile.gpu_layers,
    "Cache MoE: "+profile.moe_cache_mib+" MiB",
    "CPU share: "+profile.moe_cache_cpu_share,
     "Speculative Decoding: "+String(profile.speculative_mode||"off"),
    "Smoke test: PASS",
    residentMode?"Warm-up: PASS · TTFT "+String(status.last_warmup?.first_fragment_ms??"n/d")+" ms":"Residência: não solicitada",
    residentMode?"Autoinicialização na sessão: habilitada":"Autoinicialização na sessão: desabilitada",
    "Nota: aprovação de pré-flight é estimativa; desempenho, qualidade e pico de memória exigem medição no Zyphon."
  ].filter(Boolean).join("\n"));
  return status;
}
async function runLlamaRuntimeAction(action){
  const selected=llamaRuntimeSelectedModel();
  const report=$("llamaRuntimeDetails");
  const body={
    model_path:selected.path,
    ...llamaRuntimeManualOptions()
  };
  let actionFeedback="";
  let actionFailed=false;
  llamaRuntimeSetBusy(true);
  llamaRuntimeState("Executando "+action+"…");
  try{
    if(action==="build"){
      const current=await llamaRuntimeFetch();
      if(current.server_healthy||current.service_active)throw new Error("llama_runtime_active");
      await llamaRuntimeFetch("/build",{method:"POST",body:{}});
      const built=await llamaRuntimeWaitForBuild(selected,current=>{
        renderLlamaRuntimeStatus(current);
        llamaRuntimeState(current.build_active?"Preparando llama.cpp · compilação em andamento":"Validando binários e patch");
      });
      actionFeedback="Build preparado: "+String(built.build_backend||"backend não identificado").toUpperCase()+
        (selected.isQwen?" · patch Qwen3-Next "+(built.qwen3next_patch_ready?"presente":"pendente"):"");
    }else if(action==="preflight"){
      const result=Boolean($("llamaManualProfileToggle")?.checked)
        ?await llamaRuntimeFetch("/preflight",{method:"POST",body})
        :await llamaRuntimeFetch("/recommend",{method:"POST",body:{
          model_path:selected.path,context_size:2048,speculative_mode:String($("llamaSpeculativeMode")?.value||"off")
         }});
      const plan=result.recommendation||{};
      const config=result.capacity||{};
      if(plan.profile_id)llamaRuntimeRenderRecommendation(result);
      else llamaRuntimeReport(llamaRuntimeRecommendationText({
        recommendation:{
          profile_id:"manual-preflight",
          context_size:config.context_size,
          gpu_layers:config.gpu_layers,
          moe_cache_mib:config.moe_cache_mib,
          moe_cache_cpu_share:config.moe_cache_cpu_share,
          moe_cache_host_mib:config.moe_cache_host_mib,
          capacity_status:config.status,
          estimate_only:config.estimate_only,
          requires_host_measurement:true
        },capacity:config
      }));
      actionFeedback=report?.textContent||"Pré-flight concluído.";
      llamaRuntimeState("Pré-flight "+String(config.status||plan.capacity_status||"desconhecido"));
    }else if(action==="stop"){
      await llamaRuntimeFetch("/stop",{method:"POST",body:{}});
      actionFeedback="Runtime descarregado; autoinicialização na sessão também foi desabilitada.";
    }else if(action==="smoke-test"){
      const result=await llamaRuntimeFetch("/smoke-test",{method:"POST",body:{}});
      if(result.status!=="passed")throw new Error("llama_smoke_test_not_passed");
      actionFeedback="Inferência: PASS · Modelo: "+String(result.model||result.model_relative_path||"");
    }else if(action==="warmup"){
      const result=await llamaRuntimeFetch("/warmup",{method:"POST",body:{}});
      if(result.status!=="passed")throw new Error(result.error||"llama_warmup_failed");
      actionFeedback="Warm-up: PASS · TTFT "+String(result.first_fragment_ms)+" ms · duração "+String(result.duration_ms)+" ms"+(result.resident_enabled?" · residência habilitada":"");
    }
  }catch(error){
    const reason=String(error?.message||"runtime_error");
    actionFeedback="Falha: "+llamaRuntimeErrorLabel(reason)+" ["+reason+"]";
    actionFailed=true;
  }finally{
    llamaRuntimeSetBusy(false);
    const status=await refreshLlamaRuntimeStatus();
    if(report&&actionFeedback)report.textContent=[report.textContent,"Resultado da ação ("+action+"):",actionFeedback].filter(Boolean).join("\n\n");
    if(status)renderLlamaRuntimeStatus(status);
    if(actionFailed)llamaRuntimeState("Ação bloqueada/falhou","error");
  }
}
function setupLlamaRuntimePanel(){
  if(!$("llamaRuntimePanel"))return;
  const refresh=$("llamaRuntimeRefreshButton");
  if(refresh)refresh.addEventListener("click",()=>void refreshLlamaRuntimeStatus());
  for(const [id,action] of [
    ["llamaRuntimeBuildButton","build"],
    ["llamaRuntimePreflightButton","preflight"],
    ["llamaRuntimeSmokeButton","smoke-test"],
    ["llamaRuntimeWarmupButton","warmup"],
    ["llamaRuntimeStopButton","stop"]
  ]){
    const button=$(id);
    if(button)button.addEventListener("click",()=>void runLlamaRuntimeAction(action));
  }
  const primary=$("llamaRuntimeAutoLoadButton");
  if(primary)primary.addEventListener("click",async()=>{
    let failure="";
    let failureContext="";
    let completedReport="";
    llamaRuntimeSetBusy(true);
    llamaRuntimeState("Verificando capacidade e perfil de execução…");
    try{
      await runLlamaRuntimeWorkflow();
      completedReport=$("llamaRuntimeDetails")?.textContent||"";
    }catch(error){
      failure=String(error?.message||"runtime_error");
      failureContext=$("llamaRuntimeDetails")?.textContent||"";
    }finally{
      const finalStatus=await refreshLlamaRuntimeStatus();
      llamaRuntimeSetBusy(false);
      if(finalStatus){
        renderLlamaRuntimeStatus(finalStatus);
        syncLlamaRuntimeBackgroundPolling(finalStatus);
      }
      if(!failure&&completedReport){
        const current=$("llamaRuntimeDetails")?.textContent||"";
        llamaRuntimeReport([current,"Resumo da automação validada:",completedReport].filter(Boolean).join("\n\n"));
      }
      if(failure){
        const current=$("llamaRuntimeDetails")?.textContent||"";
        const diagnostics=[
          current,
          "Resultado da automação:",
          llamaRuntimeErrorLabel(failure)+" ["+failure+"]",
          finalStatus?.build_error?"Erro registrado pelo Agent: "+finalStatus.build_error:"",
          finalStatus?.build_diagnostic?"Diagnóstico do systemd: "+finalStatus.build_diagnostic:"",
          failureContext?"Contexto imediatamente anterior à falha:\n"+failureContext.slice(-5000):""
        ].filter(Boolean);
        llamaRuntimeReport(diagnostics.join("\n\n"));
        llamaRuntimeState(
          failure==="llama_adaptive_capacity_pressure"
            ?"Perfil bloqueado · estimativa ainda indica pressão de recursos"
            :failure==="llama_runtime_other_model_active"
              ?"Outro modelo está ativo · descarregue-o antes de alternar"
              :"Automação interrompida · causa preservada nos detalhes",
          "error"
        );
      }
    }
  });
  const modelSelect=$("llamaModelSelect");
  if(modelSelect)modelSelect.addEventListener("change",()=>void refreshLlamaRuntimeStatus());
  const details=$("llamaAdvancedDetails"),summary=$("llamaAdvancedSummary");
  if(details&&summary)details.addEventListener("toggle",()=>{
    summary.textContent=details.open?"Ocultar detalhes":"Mostrar detalhes";
  });
  const manual=$("llamaManualProfileToggle");
  if(manual)manual.addEventListener("change",()=>{
    const fields=$("llamaManualProfileFields");
    if(fields)fields.disabled=!manual.checked||Boolean(window.ialocalLlamaRuntimeBusy);
    const primary=$("llamaRuntimeAutoLoadButton");
    if(primary)primary.textContent=manual.checked?"Carregar com parâmetros manuais":"Preparar e carregar modelo";
    const summary=$("llamaRuntimeProfileSummary");
    if(summary)summary.textContent=manual.checked
      ?"Modo manual: contexto, GPU layers e cache MoE serão usados exatamente como configurados; KV Cache na RAM com teto adaptativo de 40%, após pré-flight."
      :"Perfil automático: contexto inicial de 2.048 tokens; KV Cache na RAM com teto dinâmico de 40% de MemAvailable. Vulkan e cache MoE só serão usados após pré-flight aprovado.";
  });
  refreshLlamaRuntimeStatus();
}
function renderModels(data){
  const target=$("modelList");if(!target)return;
  populateLlamaRuntimeModels(data.models||[]);
  const models=groupInventoryModels(data.models||[]);
  const managed=Number(data.summary?.managed_by_ialocal)||0;const unknown=Number(data.summary?.origin_unverified)||0;
  const artifacts=models.reduce((sum,item)=>sum+(item.artifact_count||0),0);
  $("modelCount").textContent=models.length+" grupos/itens · "+managed+" arquivos/itens rastreados · "+unknown+" sem origem confirmada"+(artifacts?" · "+artifacts+" arquivos agrupados":"");
  $("uninstallScopeNote").hidden=!models.some(m=>!String(m.source||"").startsWith("ollama"));
  if(!models.length){target.innerHTML='<div class="empty-state">Nenhum modelo foi encontrado nos diretórios examinados.</div>';void refreshLlamaRuntimeStatus();return;}
  target.innerHTML=models.map(model=>{
    const name=modelName(model),source=modelSource(model);
    const locations=Array.isArray(model.locations)?model.locations:[model.path].filter(Boolean);
    const pathText=locations.length?locations.join("\n"):"Localização não informada";
    const copyCount=locations.length>1?locations.length+" cópias":locations.length+" localização";
    const origin=model.origin_label||"Origem não verificada";
    const artifactDetails=model.grouped_artifacts?'<div class="model-artifact-list">'+model.artifacts.map(file=>'<div class="model-artifact-row"><span>'+esc(file.name)+' · '+esc(bytes(file.size_bytes))+'</span><button class="uninstall-button" type="button" data-remove-id="'+esc(file.relative_path||"")+'" data-remove-source="model-file" data-remove-label="'+esc(file.name)+'">Remover arquivo</button></div>').join("")+'</div>':esc(copyCount)+'<br>'+esc(pathText).replace(/\n/g,"<br>");
    const locationDetails=model.grouped_artifacts&&model.location_roots?.length?'<div class="model-location-list"><strong>Locais detectados</strong>'+model.location_roots.map(location=>'<div class="model-location-row"><span class="model-location-path" title="'+esc(location)+'">'+esc(location)+'</span><button class="uninstall-button" type="button" data-remove-id="'+esc(model.relative_path||"")+'" data-remove-source="model-file-location" data-remove-location="'+esc(location)+'" data-remove-label="'+esc(name)+'">Remover local</button></div>').join("")+'</div>':'';
    const ggufArtifact=model.grouped_artifacts?(model.artifacts||[]).find(file=>String(file.name||"").toLowerCase().endsWith(".gguf")):null;
    const ggufInspection=ggufArtifact?'<div class="model-gguf-inspection"><div class="model-gguf-actions"><button class="uninstall-button model-gguf-inspect-button" type="button" data-inspect-gguf="true" data-relative-path="'+esc(ggufArtifact.relative_path||"")+'">Inspecionar metadados GGUF</button><button class="uninstall-button model-gguf-hash-button" type="button" data-hash-gguf="true" data-relative-path="'+esc(ggufArtifact.relative_path||"")+'">Calcular SHA-256</button></div><div class="model-gguf-report" data-gguf-report hidden></div><div class="model-gguf-integrity" data-gguf-integrity hidden></div></div>':'';
    const details='<details class="model-details"><summary>Detalhes</summary><div class="model-details-content">'+esc(bytes(model.size_bytes))+' · <span data-model-quantization>'+esc(ggufMetadataLabel(model,ggufArtifact))+'</span><br>Origem: '+esc(origin)+'<br>'+ggufInspection+locationDetails+artifactDetails+'</div></details>';
    const supported=String(model.source||"").startsWith("ollama")||model.source==="huggingface-cache"||(model.source==="model-file"&&!model.grouped_artifacts);
    const id=model.source==="model-file"?(model.relative_path||""):model.name;
    const action=supported?'<button class="uninstall-button" type="button" data-remove-id="'+esc(id)+'" data-remove-source="'+esc(model.source)+'" data-remove-label="'+esc(name)+'">Remover</button>':'';
    return '<article class="model-row"><div class="model-main"><div class="model-name">'+esc(name)+'</div>'+details+'</div><div class="model-actions"><div class="model-type">'+esc(source)+'</div>'+action+'</div></article>';
  }).join("");
  void refreshLlamaRuntimeStatus();
}
function renderExecutors(data){
  const target=$("executorList");if(!target)return;
  const items=data.executors||[];$("executorCount").textContent=items.length+" encontrados";
  if(!items.length){target.innerHTML='<div class="empty-state">Nenhum executor conhecido foi detectado.</div>';return;}
  target.innerHTML=items.map(item=>{
    const status=item.running?"Em execução":item.installed?"Instalado":"Detectado";
    const version=item.version||item.binary||"";
    return '<div class="executor-row"><div><div class="executor-name">'+esc(item.name)+'</div>'+(version?'<div class="executor-meta">'+esc(version)+'</div>':'')+'</div><span class="status '+(item.running?"ok":"")+'">'+status+'</span></div>';
  }).join("");
}
function renderOverview(data){
  const models=groupInventoryModels(data.models||[]),executors=data.executors||[],hardware=data.hardware||{};
  const gpus=hardware.gpus||[],disks=hardware.disks||[];
  const target=$("overviewMetrics");if(!target)return;
  target.innerHTML=[[models.length,"Itens detectados"],[executors.length,"Executores"],[gpus.length+disks.length,"Dispositivos"]].map(([value,label])=>'<div class="stat"><div class="stat-value">'+esc(value)+'</div><div class="stat-label">'+label+'</div></div>').join("");
  const summary=$("overviewSummary");if(summary){
    const modelNames=models.slice(0,5).map(m=>modelName(m));
    summary.innerHTML='<div class="resource-row"><div><div class="resource-name">Itens de modelos detectados</div><div class="resource-meta">'+(modelNames.length?modelNames.map(esc).join(" · "):"Nenhum modelo identificado")+'</div></div><a class="text-button" href="models.html">Ver modelos</a></div>'+
      '<div class="resource-row"><div><div class="resource-name">Executores</div><div class="resource-meta">'+(executors.length?executors.map(e=>esc(e.name)).join(" · "):"Nenhum executor reconhecido")+'</div></div><a class="text-button" href="executors.html">Ver executores</a></div>'+
      '<div class="resource-row"><div><div class="resource-name">Hardware</div><div class="resource-meta">'+gpus.length+" GPU(s) · "+disks.length+" disco(s) detectado(s)"+'</div></div><a class="text-button" href="hardware.html">Ver hardware</a></div>';
  }
  const stamp=$("overviewTimestamp");if(stamp)stamp.textContent="Última análise: "+new Date(data.scanned_at||Date.now()).toLocaleString();
}
function renderHardware(data){
  const target=$("hardwareList");if(!target)return;
  const hardware=data.hardware||{},cpu=hardware.cpu||{},mem=hardware.memory||{},rows=[];
  rows.push(["Processador",(cpu.name||"Não identificado")+" · "+(cpu.logical_threads||0)+" threads · "+(cpu.architecture||"")]);
  rows.push(["Memória RAM",bytes(mem.total_bytes)+" total · "+bytes(mem.available_bytes)+" disponível"]);
  (hardware.gpus||[]).forEach((gpu,i)=>rows.push(["GPU "+(i+1),(gpu.name||"GPU não identificada")+" · "+(gpu.vendor||"")+" · VRAM "+bytes(gpu.vram_bytes)+" · "+(gpu.driver||"driver não informado")]));
  if(!rows.length){target.innerHTML='<div class="empty-state">Nenhum dado de hardware disponível.</div>';return;}
  target.innerHTML=rows.map(([label,value])=>'<div class="hardware-row"><strong>'+esc(label)+'</strong><span>'+esc(value)+'</span></div>').join("");
}
let storageRefreshTimer=null;
let storageCurrentPath="";
let storageCurrentVolume=null;
let storageCurrentSize=0;
let storageBrowseSequence=0;
async function storageRequest(url){
  const response=await fetch(url,{headers:{"X-IAlocal-Client":"web-v1"},cache:"no-store"});
  if(!response.ok)throw new Error(response.status===403?"Acesso fora dos volumes montados.":response.status===404?"O caminho não está mais disponível.":"Falha ao consultar o armazenamento ("+response.status+").");
  return response.json();
}
function renderStorageOverviewSummary(disks,volumes){
  const target=$("storageOverviewSummary");if(!target)return;
  const mounted=[...new Map((Array.isArray(volumes)?volumes:[]).map((volume,index)=>[
    String(volume.disk_name||"")+":"+String(volume.partition_name||index),volume
  ])).values()];
  const total=disks.reduce((sum,disk)=>sum+Math.max(0,Number(disk.size_bytes)||0),0);
  const used=mounted.reduce((sum,volume)=>sum+Math.max(0,Number(volume.used_bytes)||0),0);
  const free=mounted.reduce((sum,volume)=>sum+Math.max(0,Number(volume.free_bytes)||0),0);
  const stats=[
    ["Discos físicos",String(disks.length),disks.length===1?"dispositivo identificado":"dispositivos identificados"],
    ["Capacidade instalada",bytes(total),"somatório dos dispositivos"],
    ["Em uso",bytes(used),"em partições montadas"],
    ["Espaço livre",bytes(free),"em partições montadas"]
  ];
  target.innerHTML=stats.map(stat=>'<article class="storage-stat-card"><span class="storage-stat-label">'+esc(stat[0])+'</span><strong>'+esc(stat[1])+'</strong><small>'+esc(stat[2])+'</small></article>').join("");
}
function renderStorageDisks(disks){
  const target=$("storageDiskList");if(!target)return;
  const volumes=storageOverviewCache?.volumes||[];
  renderStorageOverviewSummary(disks,volumes);
  const volumeIndexFor=(diskName,partitionName)=>volumes.findIndex(volume=>volume.disk_name===diskName&&volume.partition_name===partitionName);
  target.innerHTML=disks.length?disks.map(disk=>{
    const partitions=Array.isArray(disk.partitions)?disk.partitions:[];
    const diskSize=Math.max(1,Number(disk.size_bytes)||1);
    const partitionTotal=partitions.reduce((total,part)=>total+Math.max(0,Number(part.size_bytes)||0),0);
    const unallocated=Math.max(0,(Number(disk.size_bytes)||0)-partitionTotal);
    const segments=partitions.map((part,index)=>{
      const size=Math.max(0,Number(part.size_bytes)||0);
      const percent=size/diskSize*100;
      const hue=(205+index*47)%360;
      return '<span class="storage-partition-segment" style="flex:0 0 '+percent.toFixed(6)+'%;--tile-hue:'+hue+'" title="'+esc(part.name||"Partição")+' · '+esc(bytes(size))+'" aria-hidden="true"></span>';
    }).join("")+(unallocated>0?'<span class="storage-partition-segment is-unallocated" style="flex:0 0 '+(unallocated/diskSize*100).toFixed(6)+'%" title="Espaço não particionado · '+esc(bytes(unallocated))+'" aria-hidden="true"></span>':"");
    const cards=partitions.map((part,index)=>{
      const volumeIndex=volumeIndexFor(disk.name,part.name);
      const volume=volumeIndex>=0?volumes[volumeIndex]:null;
      const paths=Array.isArray(part.mountpoints)?part.mountpoints:[];
      const mountpoint=volume?.mountpoint||part.primary_mountpoint||paths[0]||"";
      const aliases=paths.filter(path=>path&&path!==mountpoint);
      const usedPercent=volume&&volume.total_bytes?Math.min(100,Math.max(0,volume.used_bytes/volume.total_bytes*100)):0;
      const active=!!(storageCurrentVolume&&storageCurrentVolume.disk_name===disk.name&&storageCurrentVolume.partition_name===part.name);
      const hue=(205+index*47)%360;
      const pathText=mountpoint||"Não montada";
      const openButton=volume?'<button type="button" class="storage-partition-open" data-storage-volume="'+volumeIndex+'" aria-label="Explorar '+esc(part.name)+' em '+esc(mountpoint)+'"><span>Explorar</span><span aria-hidden="true">→</span></button>':'<span class="storage-partition-unmounted">Não montada</span>';
      const aliasDetails=aliases.length?'<details class="storage-mountpoint-details"><summary>Outros pontos ('+aliases.length+')</summary>'+aliases.map(path=>'<button type="button" data-storage-volume-path="'+esc(path)+'" data-storage-volume-index="'+volumeIndex+'">'+esc(path)+'</button>').join("")+'</details>':"";
      const usage=volume?'<div class="storage-partition-usage"><div class="storage-partition-usage-heading"><span>Uso do volume</span><strong>'+usedPercent.toFixed(0)+'%</strong></div><div class="storage-partition-progress" role="progressbar" aria-label="Uso de '+esc(part.name)+'" aria-valuemin="0" aria-valuemax="100" aria-valuenow="'+usedPercent.toFixed(0)+'" aria-valuetext="'+usedPercent.toFixed(1)+'% usado"><span style="width:'+usedPercent.toFixed(2)+'%"></span></div><div class="storage-partition-capacity"><span><strong>'+esc(bytes(volume.used_bytes))+'</strong> usados</span><span><strong>'+esc(bytes(volume.free_bytes))+'</strong> livres</span></div></div>':"";
      return '<article class="storage-partition-card'+(active?' is-active':'')+'"><div class="storage-partition-heading"><div class="storage-partition-ident"><span class="storage-partition-color" style="--tile-hue:'+hue+'" aria-hidden="true"></span><strong>'+esc(part.name||"Partição")+'</strong></div><span class="storage-partition-size">'+esc(bytes(part.size_bytes))+'</span></div><div class="storage-partition-meta"><span class="storage-partition-filesystem">'+esc(part.filesystem||"Sistema de arquivos não identificado")+'</span><span class="storage-partition-mountpoint">'+esc(pathText)+'</span></div>'+usage+'<div class="storage-partition-actions">'+openButton+aliasDetails+'</div></article>';
    }).join("");
    return '<article class="storage-disk-card"><div class="storage-disk-heading"><div class="storage-disk-heading-main"><span class="storage-disk-icon">'+lucideSvg("hard-drive")+'</span><div class="storage-disk-info"><strong>'+esc(disk.name||disk.path||"Disco")+'</strong><span>'+esc(disk.model||"Modelo não identificado")+' · '+esc(disk.transport||"transporte desconhecido")+'</span></div></div><div class="storage-disk-capacity"><strong>'+esc(bytes(disk.size_bytes))+'</strong><small>CAPACIDADE</small></div></div><div class="storage-disk-map-heading"><span>Distribuição das partições</span><span>'+partitions.length+' '+(partitions.length===1?"partição":"partições")+'</span></div><div class="storage-disk-track" role="img" aria-label="Distribuição proporcional das partições do disco '+esc(disk.name)+'">'+(segments||'<span class="storage-partition-segment is-unallocated" style="flex:1"></span>')+'</div><div class="storage-disk-partitions">'+(cards||'<div class="empty-state">Nenhuma partição identificada neste disco.</div>')+'</div></article>';
  }).join(""):'<div class="empty-state">Nenhum dispositivo de bloco foi identificado.</div>';

  if(!target.dataset.bound){
    target.dataset.bound="1";
    target.addEventListener("click",event=>{
      const alias=event.target.closest("[data-storage-volume-path]");
      if(alias){
        const index=Number(alias.dataset.storageVolumeIndex);
        const volume=storageOverviewCache?.volumes?.[index];
        const path=alias.dataset.storageVolumePath;
        if(volume&&path)browseStoragePath(path,volume.used_bytes,{...volume,mountpoint:path});
        return;
      }
      const button=event.target.closest("[data-storage-volume]");
      if(!button||!storageOverviewCache)return;
      const volume=storageOverviewCache.volumes[Number(button.dataset.storageVolume)];
      if(volume)browseStoragePath(volume.mountpoint,volume.used_bytes,volume);
    });
  }
}
let storageOverviewCache=null;
function storagePathMatchesMountpoint(path,mountpoint){
  const normalized=String(mountpoint||"").replace(/\/+$/,"")||"/";
  return !!path&&(path===normalized||path.startsWith(normalized==="/"?"/":normalized+"/"));
}
function storageVolumeForPath(path,fallback=storageCurrentVolume){
  const volumes=storageOverviewCache?.volumes||[];
  let best=null;
  for(const volume of volumes){
    const mountpoints=Array.isArray(volume.mountpoints)?volume.mountpoints:[volume.mountpoint];
    for(const root of mountpoints){
      if(root&&storagePathMatchesMountpoint(path,root)&&(!best||root.length>best.root.length)){
        best={volume,root};
      }
    }
  }
  return best?{...best.volume,mountpoint:best.root}:fallback;
}
async function browseStoragePath(path,sizeHint=0,volume=storageCurrentVolume){
  if(!path)return;
  volume=storageVolumeForPath(path,volume);
  const sequence=++storageBrowseSequence;
  const status=$("storageBrowseStatus");
  if(status)status.textContent="Lendo metadados das pastas…";
  try{
    const data=await storageRequest("http://127.0.0.1:47653/v1/storage/browse?path="+encodeURIComponent(path)+"&limit=250");
    if(sequence!==storageBrowseSequence)return;
    storageCurrentPath=data.path;storageCurrentSize=sizeHint||0;storageCurrentVolume=volume||storageCurrentVolume;
    renderStorageDisks(storageOverviewCache?.disks||[]);
    renderStorageDirectory(data);
  }catch(error){
    if(sequence!==storageBrowseSequence)return;
    if(status)status.textContent=error.message||"Não foi possível abrir esta localização.";
    const map=$("storageTreemap");if(map)map.innerHTML="";
    const list=$("storageEntryList");if(list)list.innerHTML="";const count=$("storageEntryCount");if(count)count.textContent="— itens";
  }
}
function storageSquarify(items){
  const valid=(Array.isArray(items)?items:[])
    .map(item=>({...item,area:Math.max(0,Number(item.weightBytes)||0)}))
    .filter(item=>item.area>0)
    .sort((a,b)=>b.area-a.area);
  const total=valid.reduce((sum,item)=>sum+item.area,0);
  if(!valid.length||total<=0)return [];
  valid.forEach(item=>{item.area=item.area/total*10000;});
  const placed=[];
  let remaining=valid.slice();
  let rect={x:0,y:0,w:100,h:100};
  const sumArea=row=>row.reduce((sum,item)=>sum+item.area,0);
  function worst(row,side){
    if(!row.length||side<=0)return Infinity;
    const sum=sumArea(row);
    let min=Infinity,max=0;
    for(const item of row){min=Math.min(min,item.area);max=Math.max(max,item.area);}
    if(min<=0||sum<=0)return Infinity;
    const side2=side*side,sum2=sum*sum;
    return Math.max(side2*max/sum2,sum2/(side2*min));
  }
  function placeRow(row){
    if(!row.length||rect.w<=0||rect.h<=0)return;
    const area=sumArea(row);
    if(rect.w>=rect.h){
      const stripWidth=Math.min(rect.w,area/rect.h);
      let cursorY=rect.y;
      for(const item of row){
        const itemHeight=stripWidth>0?item.area/stripWidth:0;
        placed.push({item,x:rect.x,y:cursorY,w:stripWidth,h:itemHeight});
        cursorY+=itemHeight;
      }
      rect={x:rect.x+stripWidth,y:rect.y,w:Math.max(0,rect.w-stripWidth),h:rect.h};
    }else{
      const stripHeight=Math.min(rect.h,area/rect.w);
      let cursorX=rect.x;
      for(const item of row){
        const itemWidth=stripHeight>0?item.area/stripHeight:0;
        placed.push({item,x:cursorX,y:rect.y,w:itemWidth,h:stripHeight});
        cursorX+=itemWidth;
      }
      rect={x:rect.x,y:rect.y+stripHeight,w:rect.w,h:Math.max(0,rect.h-stripHeight)};
    }
  }
  let row=[];
  while(remaining.length){
    const candidate=remaining[0];
    const side=Math.min(rect.w,rect.h);
    if(!row.length||worst(row.concat(candidate),side)<=worst(row,side)){
      row.push(remaining.shift());
    }else{
      placeRow(row);
      row=[];
    }
  }
  placeRow(row);
  return placed.map(part=>({...part,areaPercent:part.w*part.h/100}));
}
function renderStorageDirectory(data){
  const volume=storageCurrentVolume;
  const title=$("storageCurrentTitle"),map=$("storageTreemap"),list=$("storageEntryList"),status=$("storageBrowseStatus");
  if(title)title.textContent=data.path.split("/").filter(Boolean).pop()||data.path;
  const parent=$("storageUpButton");if(parent)parent.disabled=!volume||data.path===volume.mountpoint;
  const crumb=$("storageBreadcrumb");
  if(crumb&&volume){
    const relative=data.path===volume.mountpoint?[]:data.path.slice(volume.mountpoint.length).split("/").filter(Boolean);
    let cursor=volume.mountpoint;
    const parts=['<button type="button" data-storage-crumb="'+esc(cursor)+'">'+esc(volume.mountpoint)+'</button>'];
    relative.forEach(part=>{cursor=cursor.replace(/\/$/,"")+"/"+part;parts.push('<span aria-hidden="true">/</span><button type="button" data-storage-crumb="'+esc(cursor)+'">'+esc(part)+'</button>');});
    crumb.innerHTML=parts.join("");
    if(!crumb.dataset.bound){
      crumb.dataset.bound="1";
      crumb.addEventListener("click",event=>{const button=event.target.closest("[data-storage-crumb]");if(button)browseStoragePath(button.dataset.storageCrumb,0,storageCurrentVolume);});
    }
  }
  const entries=Array.isArray(data.entries)?data.entries:[];
  const entryCount=$("storageEntryCount");
  if(entryCount)entryCount.textContent=(data.truncated?entries.length+"+":String(entries.length))+" "+(entries.length===1?"item":"itens");
  const sum=entries.reduce((total,item)=>total+Math.max(0,Number(item.size_bytes)||0),0);
  const atRoot=!!volume&&data.path===volume.mountpoint;
  const denominator=atRoot?Math.max(1,Number(volume.total_bytes)||1):Math.max(1,Number(storageCurrentSize)||sum);
  const knownUsed=atRoot?Math.max(0,Number(volume.used_bytes)||0):denominator;
  const displayedSum=Math.min(sum,knownUsed);
  const scale=sum>knownUsed&&sum>0?knownUsed/sum:1;
  const unknown=Math.max(0,knownUsed-displayedSum);
  const free=atRoot?Math.max(0,Number(volume.free_bytes)||0):0;
  const mapItems=entries.map(item=>{
    const measured=Math.max(0,Number(item.size_bytes)||0);
    return {kind:item.kind==="directory"?"directory":item.kind==="symlink"?"symlink":"file",
      name:item.name,sizeBytes:measured,weightBytes:measured*scale,
      complete:item.size_complete!==false,item};
  }).filter(item=>item.weightBytes>0);
  if(unknown>0){
    const unknownEntries=entries.filter(item=>item.kind==="directory"&&item.size_complete===false&&!(Number(item.size_bytes)>0)).length;
    const unknownName=data.truncated?"Itens não listados":unknownEntries?"Tamanho não medido":"Não detalhado";
    mapItems.push({kind:"unknown",name:unknownName,sizeBytes:unknown,weightBytes:unknown,complete:false,
      detail:unknownEntries?unknownEntries+" diretório(s) sem medição completa":"Espaço sem detalhamento individual"});
  }
  if(free>0)mapItems.push({kind:"free",name:"Espaço livre",sizeBytes:free,weightBytes:free,complete:true,detail:"Capacidade livre no volume"});
  const layout=storageSquarify(mapItems);
  const tiles=layout.map(({item,x,y,w,h,areaPercent})=>{
    const density=areaPercent>=12?"is-large":areaPercent>=3.5?"is-medium":areaPercent>=1.1?"is-compact":"is-micro";
    const style='left:'+x.toFixed(4)+'%;top:'+y.toFixed(4)+'%;width:'+w.toFixed(4)+'%;height:'+h.toFixed(4)+'%;--tile-hue:207';
    const area='data-storage-area-bytes="'+Math.round(item.weightBytes)+'" data-storage-area-percent="'+areaPercent.toFixed(4)+'"';
    const label=item.kind==="unknown"?(item.detail||"Espaço sem detalhamento"):item.kind==="free"?"Capacidade livre":item.name;
    const detail=item.kind==="unknown"?"Área residual do volume":item.kind==="free"?"Livre":item.complete?"Tamanho medido":"Estimativa parcial";
    const titleText=esc(label)+" · "+esc(bytes(item.sizeBytes))+" · "+detail;
    if(item.kind==="directory"){
      const showName=areaPercent>=.8?esc(item.name):"";
      const showSize=areaPercent>=2.2?'<small class="storage-tile-size">'+esc(bytes(item.sizeBytes))+(item.complete?"":" · parcial")+'</small>':"";
      const showIcon=areaPercent>=2.2?'<span class="storage-tile-icon">'+lucideSvg("folder")+'</span>':"";
      const action=areaPercent>=12?'<span class="storage-tile-open">Explorar pasta <span aria-hidden="true">→</span></span>':"";
      return '<button type="button" class="storage-map-tile is-directory '+density+'" data-storage-open="'+esc(item.name)+'" data-storage-size="'+Math.round(item.sizeBytes)+'" data-storage-complete="'+item.complete+'" '+area+' style="'+style+'" title="'+titleText+'" aria-label="Abrir pasta '+esc(item.name)+', '+esc(bytes(item.sizeBytes))+'"><span class="storage-tile-kicker">PASTA</span>'+showIcon+'<strong class="storage-tile-name">'+showName+'</strong>'+showSize+action+'</button>';
    }
    if(item.kind==="file"||item.kind==="symlink"){
      const icon=areaPercent>=2.2?'<span class="storage-tile-icon">'+lucideSvg(item.kind==="symlink"?"link":"file")+'</span>':"";
      const showName=areaPercent>=1.2?esc(item.name):"";
      const showSize=areaPercent>=2.2?'<small class="storage-tile-size">'+esc(bytes(item.sizeBytes))+'</small>':"";
      return '<div class="storage-map-tile is-file '+density+'" '+area+' style="'+style+'" title="'+titleText+'"><span class="storage-tile-kicker">'+(item.kind==="symlink"?"LINK":"ARQUIVO")+'</span>'+icon+'<strong class="storage-tile-name">'+showName+'</strong>'+showSize+'</div>';
    }
    const className=item.kind==="free"?"is-free":"is-unknown";
    const showName=areaPercent>=1.2?esc(item.name):"";
    const showSize=areaPercent>=2.2?'<small class="storage-tile-size">'+esc(bytes(item.sizeBytes))+'</small>':"";
    return '<div class="storage-map-tile '+className+' '+density+'" '+area+' style="'+style+'" title="'+titleText+'"><span class="storage-tile-kicker">VOLUME</span><strong class="storage-tile-name">'+showName+'</strong>'+showSize+'</div>';
  }).join("");
  if(map){
    map.innerHTML=tiles||'<div class="storage-map-empty"><strong>Nenhum item para exibir</strong><span>Esta pasta está vazia ou não contém itens legíveis.</span></div>';
    map.setAttribute("aria-label","Treemap proporcional do conteúdo de "+data.path);
    if(!map.dataset.bound){
      map.dataset.bound="1";
      map.addEventListener("click",event=>{
        const button=event.target.closest("[data-storage-open]");
        if(!button||!storageCurrentPath)return;
        const size=Number(button.dataset.storageSize)||0;
        browseStoragePath(storageCurrentPath.replace(/\/$/,"")+"/"+button.dataset.storageOpen,button.dataset.storageComplete==="true"?size:0,storageCurrentVolume);
      });
    }
  }
  if(list){
    list.innerHTML=entries.length?entries.map(item=>{
      const directory=item.kind==="directory",symlink=item.kind==="symlink";
      const kindLabel=directory?"Pasta":symlink?"Link simbólico":"Arquivo";
      const detail=symlink?"Destino não seguido por segurança":item.size_complete===false?"Tamanho estimado":"Leitura somente · metadados";
      const sizeLabel=bytes(item.size_bytes);
      return '<div class="storage-entry-row"><span class="storage-entry-kind">'+(directory?lucideSvg("folder"):symlink?lucideSvg("link"):lucideSvg("file"))+'</span><span class="storage-entry-main"><strong class="storage-entry-name">'+esc(item.name)+'</strong><small>'+kindLabel+' · '+detail+'</small></span><span class="storage-entry-size"><strong>'+esc(sizeLabel)+'</strong><small>'+(item.size_complete===false?"Parcial":"Tamanho")+'</small></span>'+(directory?'<button type="button" class="storage-entry-open" data-storage-open="'+esc(item.name)+'" data-storage-size="'+Math.round(item.size_bytes||0)+'" data-storage-complete="'+(item.size_complete!==false)+'">Abrir <span aria-hidden="true">→</span></button>':'<span class="storage-entry-readonly">'+(symlink?"Não seguido":"Somente leitura")+'</span>')+'</div>';
    }).join(""):'<div class="storage-map-empty"><strong>Nenhum item nesta pasta</strong><span>Não há arquivos ou subpastas legíveis no caminho selecionado.</span></div>';
    if(!list.dataset.bound){
      list.dataset.bound="1";
      list.addEventListener("click",event=>{
        const button=event.target.closest("[data-storage-open]");
        if(!button||!storageCurrentPath)return;
        const size=Number(button.dataset.storageSize)||0;
        browseStoragePath(storageCurrentPath.replace(/\/$/,"")+"/"+button.dataset.storageOpen,button.dataset.storageComplete==="true"?size:0,storageCurrentVolume);
      });
    }
  }
  const partial=entries.some(item=>item.size_complete===false)||data.truncated;
  if(status)status.textContent=(partial?"Leitura parcial · itens sem tamanho concluído são agrupados na área não detalhada. ":"Leitura concluída. ")+entries.length+(entries.length===1?" item exibido.":" itens exibidos.");
  const updated=$("storageUpdatedAt");if(updated)updated.textContent="Atualizado às "+new Date(data.generated_at||Date.now()).toLocaleTimeString();
}
async function refreshStorageExplorer(){
  try{
    const overview=await storageRequest("http://127.0.0.1:47653/v1/storage/overview");
    storageOverviewCache=overview;
    renderStorageDisks(overview.disks||[]);
    if(!overview.volumes?.length){
      const map=$("storageTreemap");if(map)map.innerHTML="";
      const list=$("storageEntryList");if(list)list.innerHTML="";
      const status=$("storageBrowseStatus");if(status)status.textContent="Nenhuma partição montada de disco físico está disponível para navegação.";
      return;
    }
    let volume=overview.volumes.find(item=>storageCurrentVolume&&item.disk_name===storageCurrentVolume.disk_name&&item.partition_name===storageCurrentVolume.partition_name);
    if(!volume)volume=overview.volumes.find(item=>Array.isArray(item.mountpoints)&&item.mountpoints.includes("/"));
    if(!volume)volume=[...overview.volumes].sort((a,b)=>(Number(b.partition_size_bytes)||Number(b.total_bytes)||0)-(Number(a.partition_size_bytes)||Number(a.total_bytes)||0))[0];
    if(storageCurrentPath)volume=storageVolumeForPath(storageCurrentPath,volume);
    const path=storageCurrentPath&&storagePathMatchesMountpoint(storageCurrentPath,volume.mountpoint)?storageCurrentPath:volume.mountpoint;
    const hint=path===volume.mountpoint?volume.used_bytes:storageCurrentSize;
    await browseStoragePath(path,hint,volume);
  }catch(error){
    const status=$("storageBrowseStatus");if(status)status.textContent=error.message||"Agente local indisponível para consultar os discos.";
  }
}
function startStorageExplorer(){
  const refresh=$("storageRefreshButton");
  if(refresh&&!refresh.dataset.bound){refresh.dataset.bound="1";refresh.addEventListener("click",refreshStorageExplorer);}
  const up=$("storageUpButton");
  if(up&&!up.dataset.bound){up.dataset.bound="1";up.addEventListener("click",()=>{
    if(!storageCurrentVolume||!storageCurrentPath||storageCurrentPath===storageCurrentVolume.mountpoint)return;
    const parent=storageCurrentPath.replace(/\/$/,"").split("/").slice(0,-1).join("/")||"/";
    browseStoragePath(parent,0,storageCurrentVolume);
  });}
  if(storageRefreshTimer)clearInterval(storageRefreshTimer);
  refreshStorageExplorer();
  storageRefreshTimer=window.setInterval(refreshStorageExplorer,10000);
}
function renderStorage(data){
  const models=groupInventoryModels(data.models||[]),modelTarget=$("storageModelList");
  if(modelTarget){
    modelTarget.innerHTML=models.length?models.map(model=>{
      const locations=Array.isArray(model.locations)?model.locations:[model.path].filter(Boolean);
      return '<div class="resource-row"><div><div class="resource-name">'+esc(modelName(model))+'</div><div class="resource-meta">'+esc(bytes(model.size_bytes))+' · '+esc(modelSource(model))+'</div></div><span class="resource-value">'+locations.length+' local(is)</span></div>'+locations.map(path=>'<div class="hardware-row"><strong>Localização</strong><span>'+esc(path)+'</span></div>').join("");
    }).join(""):'<div class="empty-state">Nenhum armazenamento de modelos identificado.</div>';
  }
  startStorageExplorer();
}

function renderSoftware(data){
  const libs=data.python_libraries||[],warnings=data.warnings||[];
  const libTarget=$("pythonLibraries"),warningTarget=$("softwareWarnings");
  if(libTarget)libTarget.innerHTML=libs.length?'<div class="chips">'+libs.map(item=>'<span class="chip">'+esc(item.name||item.module)+'</span>').join("")+'</div>':'<div class="empty-state">Nenhuma biblioteca monitorada foi encontrada no interpretador do agente.</div>';
  if(warningTarget)warningTarget.innerHTML=warnings.length?warnings.map(item=>'<div class="resource-row"><span class="resource-meta">'+esc(item)+'</span></div>').join(""):'<div class="empty-state">Nenhum aviso técnico informado pelo agente.</div>';
}
function renderCurrentPage(payload){
  if(!payload||!payload.data)return;
  const pageData=$("pageData"),pageContent=$("pageContent");
  if(payload.mode!=="agent"){
    if(pageData)pageData.hidden=true;
    if(pageContent)pageContent.hidden=false;
    const note=$("pageNotice");if(note)note.textContent="O inventário completo exige o agente local. A verificação direta de APIs não fornece dados desta página.";
    return;
  }
  if(pageData)pageData.hidden=false;
  if(pageContent)pageContent.hidden=true;
  const data=payload.data;
  if(page==="overview")renderOverview(data);
  if(page==="models")renderModels(data);
  if(page==="executors")renderExecutors(data);
  if(page==="hardware")renderHardware(data);
  if(page==="storage")renderStorage(data);
  if(page==="software")renderSoftware(data);
  const info=data.agent||{},platform=info.platform||{};
  setAgentStatus(true,info.version||"",platform.distribution||platform.system||"Linux");
}
function showInventoryRequired(){
  const target=$("pageContent"),pageData=$("pageData");
  if(pageData)pageData.hidden=true;
  if(target){
    target.hidden=false;
    target.innerHTML='O inventário completo exige o IAlocal Agent local. O site tenta conectar automaticamente. Instale ou inicie o Agent e atualize a leitura.<br><a href="../index.html">Voltar ao início</a>';
  }
  setAgentStatus(false,"","","Aguardando análise");
}
function showInventoryScanning(){
  const target=$("pageContent"),pageData=$("pageData");
  if(pageData)pageData.hidden=true;
  if(target){target.hidden=false;target.textContent="Examinando este computador automaticamente. Os dados permanecem no dispositivo.";}
  setPageNotice("Leitura local em andamento…");
  setAgentScanningStatus();
}
function formatGgufValue(value){
  if(value===null||value===undefined||value==="")return "Não informado";
  return typeof value==="number"?new Intl.NumberFormat("pt-BR").format(value):String(value);
}

async function hashGgufModel(button){
  const container=button.closest(".model-gguf-inspection");
  const panel=container?.querySelector("[data-gguf-integrity]");
  const relativePath=button.dataset.relativePath||"";
  if(!panel||!relativePath)return;
  button.disabled=true;
  panel.hidden=false;
  panel.textContent="Preparando cálculo SHA-256… Os arquivos serão lidos sequencialmente, sem carregar pesos na memória.";
  const requestIntegrity=async payload=>{
    const response=await fetch(GGUF_INTEGRITY_URL,{
      method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
      headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
      targetAddressSpace:"loopback",
      body:JSON.stringify(payload)
    });
    let data={};try{data=await response.json();}catch{}
    if(!response.ok)throw new Error(data.error||("HTTP "+response.status));
    return data;
  };
  try{
    let state=await requestIntegrity({action:"start",relative_path:relativePath});
    const jobId=state.job_id||"";
    if(!jobId)throw new Error("gguf_integrity_job_id_missing");
    const cancel=document.createElement("button");
    cancel.type="button";cancel.className="uninstall-button";cancel.textContent="Cancelar cálculo";
    cancel.addEventListener("click",async()=>{
      cancel.disabled=true;
      try{await requestIntegrity({action:"cancel",job_id:jobId});}
      catch(error){panel.dataset.cancelError=String(error.message||error);}
    },{once:true});
    panel.replaceChildren();
    const status=document.createElement("div");status.className="model-gguf-state";
    const progress=document.createElement("progress");progress.max=100;progress.value=0;
    const details=document.createElement("div");details.className="model-gguf-state";
    panel.append(status,progress,details,cancel);
    while(["queued","running","cancelling"].includes(state.status)){
      status.textContent=state.status==="cancelling"?"Cancelando leitura…":"Calculando SHA-256 · "+Number(state.progress_percent||0).toFixed(1)+"%";
      progress.value=Number(state.progress_percent||0);
      details.textContent=bytes(state.progress_bytes||0)+" de "+bytes(state.total_bytes||0)+(state.current_shard?" · "+state.current_shard:"");
      await new Promise(resolve=>setTimeout(resolve,900));
      state=await requestIntegrity({action:"status",job_id:jobId});
    }
    panel.replaceChildren();
    if(state.status==="completed"&&state.result){
      const result=state.result;
      const labels={
        baseline_created:"Primeira referência local criada",
        matches_previous_baseline:"SHA-256 coincide com a referência local anterior",
        different_from_previous_baseline:"Divergência em relação à referência local anterior"
      };
      const heading=document.createElement("strong");heading.textContent=labels[result.integrity_status]||"Hash calculado";
      const note=document.createElement("div");note.className="model-gguf-state";
      note.textContent=result.integrity_status==="baseline_created"
        ?"Esta referência registra os bytes observados agora. Ela não autentica a origem do modelo."
        :result.integrity_status==="matches_previous_baseline"
          ?"Os bytes coincidem com o baseline local preservado. Isso não comprova a origem do arquivo."
          :"O baseline anterior foi preservado. Investigue a alteração antes de aceitar uma nova referência.";
      const aggregate=document.createElement("code");aggregate.textContent="SHA-256 do conjunto: "+result.aggregate_sha256;
      panel.append(heading,note,aggregate);
      for(const file of result.files||[]){
        const row=document.createElement("div");row.className="model-gguf-state";
        row.textContent=file.name+" · "+bytes(file.size_bytes)+" · SHA-256 "+file.sha256;
        panel.append(row);
      }
      const origin=document.createElement("div");origin.className="model-gguf-state";
      origin.textContent=(result.origin?.label||"Origem não verificada")+" · "+(result.origin?.meaning||"Hash local não comprova procedência.");
      panel.append(origin);
    }else{
      const error=document.createElement("div");error.className="model-gguf-error";
      error.textContent=state.status==="cancelled"?"Cálculo cancelado; nenhum novo baseline foi gravado.":("Cálculo não concluído: "+(state.error||state.status||"estado desconhecido"));
      panel.append(error);
    }
  }catch(error){
    panel.textContent="Não foi possível calcular a integridade: "+(error.message||"erro desconhecido");
  }finally{
    button.disabled=false;
  }
}

async function inspectGgufModel(button){
  const container=button.closest(".model-gguf-inspection");
  const report=container?.querySelector("[data-gguf-report]");
  const relativePath=button.dataset.relativePath||"";
  if(!report||!relativePath)return;
  button.disabled=true;
  button.textContent="Lendo cabeçalho…";
  report.hidden=false;
  report.innerHTML='<div class="model-gguf-state">Lendo somente cabeçalho e metadados GGUF; nenhum peso será carregado.</div>';
  try{
    const response=await fetch(GGUF_INSPECT_URL,{
      method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
      headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
      targetAddressSpace:"loopback",
      body:JSON.stringify({relative_path:relativePath})
    });
    let data={};try{data=await response.json();}catch{}
    if(!response.ok)throw new Error(data.error||("HTTP "+response.status));
    const header=data.header||{},runtime=data.runtime||{},preflight=data.preflight||{},shards=data.shards||[];
    const quantizationLabel=saveGgufMetadata(relativePath,shards,header);
    const card=button.closest(".model-row");
    const cardQuantization=card?.querySelector("[data-model-quantization]");
    if(cardQuantization)cardQuantization.textContent=quantizationLabel;
    const metric=(label,value)=>'<div class="model-gguf-metric"><span>'+esc(label)+'</span><strong>'+esc(formatGgufValue(value))+'</strong></div>';
    const availability=(label,path)=>'<div class="model-gguf-runtime-row"><span>'+esc(label)+'</span><strong class="'+(path?"ok":"warn")+'">'+(path?"Detectado":"Não detectado")+'</strong>'+(path?'<small>'+esc(path)+'</small>':'')+'</div>';
    const capacity=(label,value)=>'<div class="model-gguf-runtime-row"><span>'+esc(label)+'</span><strong>'+esc(value===null||value===undefined?"Não informado":value?"Cabe no limite total":"Excede o limite total")+'</strong></div>';
    const insufficient=preflight.status==="insufficient_capacity_for_full_resident_weights";
    const ram=preflight.system_ram_total_bytes?bytes(preflight.system_ram_total_bytes):"Não informado";
    const vram=preflight.gpu_vram_total_bytes?bytes(preflight.gpu_vram_total_bytes):"Não informado";
    const metrics=[
      metric("Arquitetura",header.architecture),
      metric("Versão GGUF",header.version),
      metric("Contexto nativo",header.context_length?formatGgufValue(header.context_length)+" tokens":null),
      metric("Camadas",header.block_count),
      metric("Dimensão de embedding",header.embedding_length),
      metric("Especialistas totais / ativos",header.expert_count!==null&&header.expert_count!==undefined?formatGgufValue(header.expert_count)+" / "+formatGgufValue(header.expert_used_count):null),
      metric("Cabeças de atenção",header.attention_head_count),
      metric("Tensores no primeiro shard",header.tensor_count_in_first_shard),
      metric("Tipo de arquivo GGUF",header.file_type_description||header.file_type_label||header.file_type),
      metric("Parâmetros declarados",header.parameter_count?formatGgufValue(header.parameter_count):null),
      metric("Bytes lidos no cabeçalho",bytes(header.header_bytes_read))
    ].join("");
    const shardRows=shards.map((shard,index)=>'<div class="model-gguf-shard-row"><span>'+esc(String(index+1).padStart(2,"0"))+' · '+esc(shard.name)+'</span><strong>'+esc(bytes(shard.size_bytes))+'</strong></div>').join("");
    const capacityNote=preflight.note||"A comparação não estima cache KV, memória de runtime ou fragmentação.";
    report.innerHTML=
      '<section class="model-gguf-report-section"><h4>Metadados do modelo</h4><div class="model-gguf-grid">'+metrics+'</div></section>'+
      '<section class="model-gguf-report-section"><h4>Conjunto de shards · '+esc(formatGgufValue(data.shard_count))+' arquivos · '+esc(bytes(data.total_size_bytes))+'</h4>'+shardRows+'</section>'+
      '<section class="model-gguf-report-section"><h4>Runtime llama.cpp</h4>'+availability("llama-cli",runtime.llama_cli)+availability("llama-server",runtime.llama_server)+'</section>'+
      '<section class="model-gguf-report-section"><h4>Pré-verificação de capacidade</h4>'+
      '<div class="model-gguf-runtime-row"><span>RAM total reportada</span><strong>'+esc(ram)+'</strong></div>'+
      '<div class="model-gguf-runtime-row"><span>RAM disponível</span><strong>'+esc(preflight.system_ram_available_bytes?bytes(preflight.system_ram_available_bytes):"Não informado")+'</strong></div>'+
      '<div class="model-gguf-runtime-row"><span>VRAM total reportada</span><strong>'+esc(vram)+'</strong></div>'+
      capacity("Pesos inteiros versus RAM",preflight.weights_fit_in_system_ram)+
      capacity("Pesos inteiros versus VRAM",preflight.weights_fit_in_vram)+
      '<div class="model-gguf-capacity-note '+(insufficient?"warn":"")+'">'+esc(insufficient?"Capacidade insuficiente para manter os pesos inteiros residentes na memória disponível.":preflight.status==="capacity_not_established"?"A capacidade prática ainda não foi estabelecida.":"A comparação é apenas um limite inferior; confirme KV cache e overhead antes de qualquer execução.")+' '+esc(capacityNote)+'</div></section>'+
      '<div class="model-gguf-scope"><strong>Inspeção somente leitura</strong><span>Payloads dos tensores: não lidos · Pesos carregados: não · Checksums: não calculados automaticamente · SHA-256 disponível em ação independente</span></div>';
    button.textContent="Atualizar metadados";
  }catch(error){
    report.innerHTML='<div class="model-gguf-error">Não foi possível inspecionar este conjunto: '+esc(error.message||"erro desconhecido")+'</div>';
    button.textContent="Tentar novamente";
  }finally{
    button.disabled=false;
  }
}
async function removeModel(modelId,source,displayName,button,location=null){
  let scope="somente o arquivo de pesos selecionado";
  if(source.startsWith("ollama"))scope="o modelo Ollama e blobs exclusivos; blobs compartilhados serão preservados";
  else if(source==="huggingface-cache")scope="a pasta de cache específica deste repositório Hugging Face";
  else if(source==="model-file-location")scope="somente os arquivos de modelo reconhecidos nesta pasta; configurações e outros arquivos serão preservados";
  const accepted=window.confirm('Remover "'+displayName+'" ('+source+')'+(location?' em '+location:'')+'? Será removido '+scope+'. Esta ação não pode ser desfeita.');
  if(!accepted)return;
  button.disabled=true;button.textContent="Removendo…";
  const notice=$("pageNotice");if(notice)notice.textContent="Removendo "+displayName+"…";
  try{
    const response=await fetch(UNINSTALL_URL,{
      method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
      headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
      targetAddressSpace:"loopback",
      body:JSON.stringify({source:source,model_id:modelId,confirm_model:displayName,...(location?{location}: {})})
    });
    let result={};try{result=await response.json();}catch{}
    if(!response.ok)throw new Error(result.error||("HTTP "+response.status));
    const fresh=await fetchAgentInventory();
    const payload={mode:"agent",data:fresh,scanned_at:new Date().toISOString()};
    saveInventory(payload);renderCurrentPage(payload);
    if(notice){
      if(source==="model-file-location"){
        const count=Number(result.removed_files)||0;
        const freed=bytes(result.freed_bytes);
        notice.textContent=displayName+": "+count+" arquivo(s) de modelo removido(s) · "+freed+" liberados. "+
          (result.directory_removed?"A pasta local ficou vazia e foi removida.":"A pasta foi preservada porque ainda contém configurações ou arquivos não removidos.")+
          " Inventário atualizado.";
      }else{
        notice.textContent=displayName+" foi removido. Inventário atualizado.";
      }
    }
  }catch(error){
    if(notice)notice.textContent="Não foi possível remover "+displayName+": "+(error.message||"erro de conexão");
    button.disabled=false;button.textContent="Tentar novamente";
  }
}
async function scanComputer(options={}){
  const automatic=options&&options.automatic===true;
  const redirectToOverview=options&&options.redirectToOverview!==undefined
    ?options.redirectToOverview===true:!automatic;
  if(inventoryScanPromise)return inventoryScanPromise;
  const button=$(page==="models"?"modelsRefreshButton":"scanButton"),clear=$("clearButton");
  if(button){button.disabled=true;if(page==="models")button.textContent="Atualizando…";}
  if(clear)clear.hidden=true;
  if(page==="home")setScanMessage(automatic?"Examinando o computador automaticamente…":"Examinando o computador…");
  else if(INVENTORY_PAGES.has(page))showInventoryScanning();
  else setAgentScanningStatus();

  const operation=(async()=>{
    try{
      const data=await fetchAgentInventory();
      const payload={mode:"agent",data:data,scanned_at:new Date().toISOString()};
      saveInventory(payload);
      const info=data.agent||{},platform=info.platform||{};
      setAgentStatus(true,info.version||"",platform.distribution||platform.system||"Linux");
      if(page==="home"){
        setScanMessage(automatic
          ?"Análise automática concluída. Hardware, armazenamento, executores e modelos foram identificados."
          :"Análise concluída. Inventário atualizado.");
        if(button)button.textContent="Examinar novamente";
        if(clear)clear.hidden=false;
      }else if(INVENTORY_PAGES.has(page)){
        renderCurrentPage(payload);
        setPageNotice(automatic?"Inventário atualizado automaticamente ao abrir o site.":"Inventário atualizado.");
      }
      if(redirectToOverview&&page==="home")window.location.href="pages/overview.html";
      return payload;
    }catch(error){
      setAgentStatus(false,"","","Agente não encontrado");
      if(page==="home")setScanMessage("Agente local indisponível. Verificando APIs de executores…");
      else if(INVENTORY_PAGES.has(page))setPageNotice("Agente local indisponível. Verificando APIs acessíveis…");
      const direct=await Promise.all(API_CHECKS.map(inspectApi));
      const online=direct.filter(item=>item.online).length;
      const payload={mode:"direct",data:{direct:direct},scanned_at:new Date().toISOString()};
      saveInventory(payload);
      if(online){
        if(page==="home")setScanMessage(online+" serviço(s) acessível(is). Instale o agente para inventariar discos e modelos armazenados.");
        else if(page==="executors"){
          const pageData=$("pageData"),pageContent=$("pageContent");
          if(pageData)pageData.hidden=false;
          if(pageContent)pageContent.hidden=true;
          const target=$("executorList"),active=payload.data.direct||[];
          if(target)target.innerHTML=active.map(item=>'<div class="executor-row"><div class="executor-name">'+esc(item.service.name)+'</div><span class="status '+(item.online?"ok":"")+'">'+(item.online?"API acessível":"Não detectado")+'</span></div>').join("");
          const count=$("executorCount");if(count)count.textContent=online+" APIs acessíveis";
          setPageNotice("Resultado limitado às APIs ativas. Instale o agente para obter o inventário completo.");
        }else if(INVENTORY_PAGES.has(page)){
          showInventoryRequired();
          setPageNotice("Foram encontradas APIs locais, mas o inventário completo exige o IAlocal Agent.");
        }
        if(redirectToOverview&&page==="home")window.location.href="pages/executors.html";
      }else{
        const message="Não foi possível conectar ao IAlocal Agent. Verifique se ele está instalado e em execução.";
        if(page==="home")setScanMessage(message);
        else if(INVENTORY_PAGES.has(page)){showInventoryRequired();setPageNotice(message);}
        setAgentStatus(false,"","",message);
      }
      return payload;
    }finally{
      if(button){
        button.disabled=false;
        if(page==="models")button.textContent="Atualizar inventário";
      }
      inventoryScanPromise=null;
    }
  })();
  inventoryScanPromise=operation;
  return operation;
}

function setupHome(payload){
  const button=$("scanButton"),clear=$("clearButton");
  if(button){button.textContent=payload?"Examinar novamente":"Examinar computador";button.addEventListener("click",()=>scanComputer({redirectToOverview:true}));}
  if(clear)clear.addEventListener("click",()=>{
    try{localStorage.removeItem(INVENTORY_KEY);}catch{}
    setAgentStatus(false,"","","Aguardando conexão");
    setScanMessage("Inventário removido desta sessão. Uma nova leitura será feita ao entrar novamente.");
    if(button)button.textContent="Examinar computador";
    clear.hidden=true;
  });
  if(payload&&payload.mode==="agent"){
    const info=payload.data.agent||{},platform=info.platform||{};
    setAgentStatus(true,info.version||"",platform.distribution||platform.system||"Linux");
    const scannedAt=Date.parse(payload.scanned_at||"");
    const age=Number.isFinite(scannedAt)?Math.max(0,Math.round((Date.now()-scannedAt)/60000)):null;
    setScanMessage(age===null?"Inventário disponível nesta sessão.": "Inventário local atualizado há "+age+" min. Atualize a leitura quando necessário.");
    if(clear)clear.hidden=false;
  }else if(payload&&payload.mode==="direct"){
    const online=(payload.data?.direct||[]).filter(item=>item.online).length;
    setAgentStatus(false,"","","Agente necessário");
    setScanMessage(online
      ?online+" API(s) local(is) acessível(is). O agente é necessário para inventariar discos e modelos."
      :"Agente local não detectado. A leitura completa será tentada novamente quando o inventário expirar.");
  }else{
    setAgentStatus(false,"","","Aguardando análise automática");
    setScanMessage("A leitura local começa automaticamente ao entrar no IAlocal.");
  }
}
function startAutomaticInventoryScan(payload){
  if(isInventoryFresh(payload))return false;
  if(page==="home")setScanMessage("Examinando o computador automaticamente…");
  else if(INVENTORY_PAGES.has(page))showInventoryScanning();
  else setAgentScanningStatus();
  void scanComputer({automatic:true,redirectToOverview:false});
  return true;
}
function setupCopyButton(){
  const button=$("copyInstall");
  if(!button)return;
  button.addEventListener("click",async()=>{
    try{await navigator.clipboard.writeText(INSTALL_COMMAND);button.textContent="Copiado";}catch{button.textContent="Copie o comando acima";}
  });
}
function normalizeChatMessages(items){
  return (Array.isArray(items)?items:[])
    .filter(item=>item&&["user","assistant"].includes(item.role)&&typeof item.content==="string")
    .slice(-40)
    .map(item=>{
      const normalized={
        id:typeof item.id==="string"&&/^[A-Za-z0-9_-]{1,128}$/.test(item.id)?item.id:createChatId(),
        role:item.role,content:item.content,model:item.model||"",eval_count:Number(item.eval_count)||0
      };
      if(Number.isFinite(Number(item.generatedAt))&&Number(item.generatedAt)>0)normalized.generatedAt=Number(item.generatedAt);
      if(Array.isArray(item.activity))normalized.activity=item.activity.filter(step=>step&&typeof step.label==="string").slice(-12).map(step=>({label:step.label,detail:String(step.detail||""),kind:step.kind==="done"?"done":step.kind==="error"?"error":"active"}));
      if(item.role==="user"){
        const attachments=normalizeChatAttachmentReferences(item.attachments);
        if(attachments.length)normalized.attachments=attachments;
        const attachmentContext=normalizeChatAttachmentContext(item.attachmentContext);
        if(attachmentContext)normalized.attachmentContext=attachmentContext;
      }
      if(item.role==="assistant"&&Array.isArray(item.files)){
        const files=item.files.filter(file=>file&&typeof file.filename==="string"&&typeof file.language==="string"&&typeof file.content==="string").slice(0,12)
          .map(file=>{
            const normalizedFile={filename:file.filename,language:file.language,content:file.content};
            if(file.edit&&file.edit.mode==="surgical"&&/^[a-f0-9]{64}$/.test(file.edit.base_sha256||"")&&/^[a-f0-9]{64}$/.test(file.edit.result_sha256||"")){
              normalizedFile.edit={
                mode:"surgical",base_sha256:file.edit.base_sha256,result_sha256:file.edit.result_sha256,
                operation_count:Number(file.edit.operation_count)||0,
                changes:Array.isArray(file.edit.changes)?file.edit.changes.filter(item=>typeof item==="string").slice(0,24):[]
              };
            }
            return normalizedFile;
          });
        const total=files.reduce((sum,file)=>sum+file.content.length,0);
        if(files.length&&total<=1200000)normalized.files=files;
      }
      if(item.artifactIntent===true)normalized.artifactIntent=true;
      if(typeof item.summary==="string")normalized.summary=item.summary;
      if(item.fileEditMode==="surgical")normalized.fileEditMode="surgical";
      if(typeof item.snapshotId==="string"&&/^[a-f0-9]{64}$/.test(item.snapshotId))normalized.snapshotId=item.snapshotId;
      if(item.role==="assistant"&&item.image&&window.IAlocalChatImageGeneration){
        const reference=window.IAlocalChatImageGeneration.normalizeImageEditSource(item.image,item.model||"");
        if(reference)normalized.image={
          ...reference,
          model:typeof item.image.model==="string"?item.image.model.slice(0,160):"ComfyUI",
          seed:Number.isFinite(Number(item.image.seed))?Number(item.image.seed):0
        };
      }
      if(typeof item.thinking==="string")normalized.thinking=item.thinking;
      if(item.validation&&typeof item.validation==="object")normalized.validation=item.validation;
      return normalized;
    });
}

function normalizeChatAttachmentContext(value){
  if(!value||typeof value!=="object"||Array.isArray(value))return null;
  const count=value=>Number.isFinite(Number(value))?Math.max(0,Math.floor(Number(value))):0;
  const boundedText=(value,max=160)=>typeof value==="string"?value.slice(0,max):"";
  const normalizeLocator=locator=>{
    if(!locator||typeof locator!=="object"||Array.isArray(locator))return null;
    const result={kind:boundedText(locator.kind,64)};
    if(Number.isFinite(Number(locator.start_byte)))result.startByte=count(locator.start_byte);
    if(Number.isFinite(Number(locator.end_byte)))result.endByte=count(locator.end_byte);
    return result.kind||result.startByte!==undefined||result.endByte!==undefined?result:null;
  };
  const sources=(Array.isArray(value.sources)?value.sources:[]).slice(0,10).map(source=>{
    if(!source||typeof source!=="object"||Array.isArray(source))return null;
    const filename=boundedText(source.filename,255);
    if(!filename)return null;
    const digest=typeof source.sha256==="string"&&/^[a-f0-9]{64}$/i.test(source.sha256)?source.sha256.toLowerCase():"";
    const attachmentId=typeof source.attachment_id==="string"&&/^[a-f0-9]{32}$/i.test(source.attachment_id)?source.attachment_id.toLowerCase():"";
    return {
      attachmentId,filename,processor:boundedText(source.processor,100),sha256:digest,
      coverage:boundedText(source.coverage,40)||"full",
      indexCoverage:boundedText(source.index_coverage,64),indexedBytes:count(source.indexed_bytes),
      locator:normalizeLocator(source.locator),
      segments:(Array.isArray(source.segments)?source.segments:[]).slice(0,40)
        .map(segment=>{const locator=normalizeLocator(segment?.locator);return locator?{locator}:null;}).filter(Boolean)
    };
  }).filter(Boolean);
  if(!sources.length)return null;
  return {
    mode:value.mode==="deep_inspection"?"deep_inspection":"full_context",
    coverage:boundedText(value.coverage,40)||"unknown",
    sourceBytes:count(value.source_bytes),indexedBytes:count(value.indexed_bytes),
    retrievedBytes:count(value.retrieved_bytes),retrievedSegments:count(value.retrieved_segments),
    estimatedTotalWithReserve:count(value.estimated_total_with_reserve),
    contextWindowTokens:count(value.context_window_tokens),sources
  };
}

function loadChatState(){
  try{
    const raw=safeGet(CHAT_STATE_KEY);
    const parsed=raw?JSON.parse(raw):null;
    if(parsed&&Array.isArray(parsed.messages))return {model:parsed.model||"",messages:normalizeChatMessages(parsed.messages)};
  }catch{}
  return {model:"",messages:[]};
}
function saveChatState(state){safeSet(CHAT_STATE_KEY,JSON.stringify({model:state.model,messages:state.messages.slice(-40)}));}
const CHAT_HISTORY_KEY="ialocal.chat.history.v1";
const MAX_CHAT_HISTORY_CONVERSATIONS=30;
function createChatId(){
  try{if(window.crypto&&typeof window.crypto.randomUUID==="function")return window.crypto.randomUUID();}catch{}
  return "chat-"+Date.now().toString(36)+"-"+Math.random().toString(36).slice(2,10);
}
function truncateChatTitle(value,maxLength=48){
  const text=String(value||"").replace(/\s+/g," ").trim();
  if(text.length<=maxLength)return text;
  const shortened=text.slice(0,maxLength-1).replace(/\s+\S*$/,"").trim();
  return (shortened||text.slice(0,maxLength-1).trim())+"…";
}
function deriveChatTitle(firstMessage){
  const original=String(firstMessage||"").replace(/\s+/g," ").trim().replace(/[.!?]+$/,"");
  if(!original)return "Nova conversa";
  const normalized=original.normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase();
  const actions=[
    {pattern:/\b(crie|criar|gere|gerar|faca|fazer|monte|montar|desenvolva|desenvolver|escreva|escrever|construa|construir|programe|programar|produza|produzir|implemente|implementar)\b/,label:"Criar"},
    {pattern:/\b(corrija|corrigir|conserte|consertar|resolva|resolver|depure|depurar)\b/,label:"Corrigir"},
    {pattern:/\b(melhore|melhorar|otimize|otimizar|aperfeicoe|aperfeicoar)\b/,label:"Melhorar"},
    {pattern:/\b(ajuste|ajustar|modifique|modificar|altere|alterar|mude|mudar|adicione|adicionar|remova|remover|atualize|atualizar)\b/,label:"Ajustar"},
    {pattern:/\b(explique|explicar|entenda|entender|compreenda|compreender)\b/,label:"Entender"},
    {pattern:/\b(compare|comparar)\b/,label:"Comparar"},
    {pattern:/\b(liste|listar|enumere|enumerar)\b/,label:"Listar"},
    {pattern:/\b(planeje|planejar|organize|organizar)\b/,label:"Planejar"},
    {pattern:/\b(pesquise|pesquisar|investigue|investigar)\b/,label:"Pesquisar"}
  ];
  let label="",subject="";
  for(const action of actions){
    const match=action.pattern.exec(normalized);
    if(!match)continue;
    label=action.label;
    subject=original.slice(match.index+match[0].length);
    break;
  }
  if(!label){
    const question=/^(?:como|porque|por que|o que e|qual|quais|quem|quando|onde)\b/.exec(normalized);
    if(question){
      label="Entender";
      subject=original.slice(question[0].length).replace(/^\s*(?:e|eh|funciona|funcionam|significa|sao|seria)\s+/i,"");
    }else{
      subject=original.replace(/^(?:(?:oi|ola|bom dia|boa tarde|boa noite)[,! .-]*|por favor[,: ]*|poderia me ajudar a[,: ]*|voce pode[,: ]*|quero saber[,: ]*)+/i,"").trim();
    }
  }
  subject=subject
    .replace(/^\s*(?:(?:um|uma|uns|umas|o|a|os|as|me|para mim|por favor|por gentileza)\s+)+/i,"")
    .replace(/\s+(?:por favor|por gentileza|agora)$/i,"")
    .replace(/\s+(?:em|usando|utilizando|no formato|na linguagem)\s+(?:html|htm|css|javascript|js|typescript|ts|python|py|rust|java|c\+\+|cpp|json|xml|svg)\b.*$/i,"")
    .replace(/\s+com\s+(?:html|css|javascript|js|python|rust)(?:\s*,?\s*(?:css|javascript|js|python|rust))*$/i,"")
    .replace(/\s+/g," ").trim();
  subject=subject.split(" ").filter(Boolean).slice(0,7).join(" ").replace(/[,;:]+$/,"").trim();
  if(!subject)subject=original;
  const title=(label?label+" ":"")+subject;
  return truncateChatTitle(title.charAt(0).toLocaleUpperCase("pt-BR")+title.slice(1));
}
function createChatConversation(model="",messages=[]){
  const normalizedMessages=normalizeChatMessages(messages);
  const firstUser=normalizedMessages.find(item=>item.role==="user");
  const now=Date.now();
  return {id:createChatId(),title:firstUser?deriveChatTitle(firstUser.content):"Nova conversa",createdAt:now,updatedAt:now,model:model||"",messages:normalizedMessages,attachments:[],imageEditReference:null};
}
function normalizeChatAttachmentReferences(items){
  return (Array.isArray(items)?items:[])
    .filter(item=>item&&typeof item.id==="string"&&/^[a-f0-9]{32}$/.test(item.id)&&
      typeof item.filename==="string"&&Number.isFinite(Number(item.sizeBytes))&&
      typeof item.sha256==="string"&&/^[a-f0-9]{64}$/.test(item.sha256))
    .slice(0,10)
    .map(item=>({id:item.id,filename:item.filename.slice(0,255),sizeBytes:Number(item.sizeBytes)||0,
      sha256:item.sha256,expiresAt:typeof item.expiresAt==="string"?item.expiresAt:""}));
}

function getChatConversationAttachmentReferences(conversation){
  const candidates=[
    ...(Array.isArray(conversation?.attachments)?conversation.attachments:[]),
    ...(Array.isArray(conversation?.messages)
      ?conversation.messages.flatMap(message=>message?.role==="user"&&Array.isArray(message.attachments)?message.attachments:[])
      :[])
  ];
  const seen=new Set(),unique=[];
  for(const item of candidates){
    if(!item||typeof item.id!=="string"||seen.has(item.id))continue;
    seen.add(item.id);unique.push(item);
  }
  return normalizeChatAttachmentReferences(unique);
}

function normalizeChatConversation(item){
  if(!item||typeof item!=="object")return null;
  const messages=normalizeChatMessages(item.messages);
  if(!messages.length)return null;
  const firstUser=messages.find(message=>message.role==="user");
  const createdAt=Number(item.createdAt)||Date.now();
  return {
    id:typeof item.id==="string"&&item.id?item.id:createChatId(),
    title:typeof item.title==="string"&&item.title!=="Nova conversa"?truncateChatTitle(item.title):(firstUser?deriveChatTitle(firstUser.content):"Nova conversa"),
    createdAt,updatedAt:Number(item.updatedAt)||createdAt,
    model:typeof item.model==="string"?item.model:"",
    messages,
    attachments:normalizeChatAttachmentReferences(item.attachments),
    imageEditReference:window.IAlocalChatImageGeneration?.normalizeImageEditSource(item.imageEditReference)||null
  };
}
function loadChatHistory(){
  try{
    const raw=localStorage.getItem(CHAT_HISTORY_KEY);
    const parsed=raw?JSON.parse(raw):null;
    if(parsed&&Array.isArray(parsed.conversations)){
      const conversations=parsed.conversations.map(normalizeChatConversation).filter(Boolean).sort((a,b)=>b.updatedAt-a.updatedAt).slice(0,MAX_CHAT_HISTORY_CONVERSATIONS);
      const activeId=conversations.some(item=>item.id===parsed.activeId)?parsed.activeId:(conversations[0]?.id||"");
      return {version:1,activeId,model:typeof parsed.model==="string"?parsed.model:"",conversations};
    }
  }catch{}
  // Migrate the previous single-chat sessionStorage state without discarding the existing conversation.
  const legacy=loadChatState();
  const migrated=legacy.messages.length?createChatConversation(legacy.model,legacy.messages):null;
  const history={version:1,activeId:migrated?.id||"",model:legacy.model||"",conversations:migrated?[migrated]:[]};
  if(migrated){try{localStorage.setItem(CHAT_HISTORY_KEY,JSON.stringify(history));}catch{}}
  return history;
}
function saveChatHistory(history,activeId){
  let conversations=history.conversations.filter(item=>item&&item.messages&&item.messages.length).sort((a,b)=>b.updatedAt-a.updatedAt).slice(0,MAX_CHAT_HISTORY_CONVERSATIONS);
  history.activeId=activeId||history.activeId||"";
  while(true){
    try{
      localStorage.setItem(CHAT_HISTORY_KEY,JSON.stringify({version:1,activeId:history.activeId,model:history.model||"",conversations}));
      history.conversations=conversations;
      return true;
    }catch{
      const removable=conversations.filter(item=>item.id!==activeId).sort((a,b)=>a.updatedAt-b.updatedAt)[0];
      if(!removable)return false;
      conversations=conversations.filter(item=>item.id!==removable.id);
    }
  }
}

function generatedFileHash(value){
  let hash=2166136261;
  for(let i=0;i<value.length;i++){hash^=value.charCodeAt(i);hash=Math.imul(hash,16777619);}
  return (hash>>>0).toString(16).padStart(8,"0");
}
function generatedLibraryTombstoneId(id){
  return "__ialocal_deleted_generated_file__:"+String(id||"");
}
function openGeneratedLibrary(){
  return new Promise((resolve,reject)=>{
    if(!("indexedDB" in window)){reject(new Error("Este navegador não oferece armazenamento persistente IndexedDB."));return;}
    const request=indexedDB.open(GENERATED_LIBRARY_DB,1);
    request.onupgradeneeded=()=>{
      const db=request.result;
      if(!db.objectStoreNames.contains(GENERATED_LIBRARY_STORE)){
        const store=db.createObjectStore(GENERATED_LIBRARY_STORE,{keyPath:"id"});
        store.createIndex("createdAt","createdAt",{unique:false});
      }
    };
    request.onsuccess=()=>resolve(request.result);
    request.onerror=()=>reject(request.error||new Error("Não foi possível abrir a biblioteca local."));
    request.onblocked=()=>reject(new Error("A biblioteca está sendo atualizada em outra aba. Feche abas antigas do IAlocal e tente novamente."));
  });
}
const GENERATED_LIBRARY_SYNC_CHANNEL_NAME="ialocal.generated-library.sync.v1";
const GENERATED_LIBRARY_SYNC_STORAGE_KEY="ialocal.generated-library.sync.v1";
let generatedLibrarySyncChannel=null;
function getGeneratedLibrarySyncChannel(){
  if(typeof BroadcastChannel!=="function")return null;
  if(!generatedLibrarySyncChannel){
    try{generatedLibrarySyncChannel=new BroadcastChannel(GENERATED_LIBRARY_SYNC_CHANNEL_NAME);}
    catch{generatedLibrarySyncChannel=null;}
  }
  return generatedLibrarySyncChannel;
}
function notifyGeneratedLibraryChanged(reason="updated"){
  const message={type:"changed",reason:String(reason||"updated").slice(0,32),at:Date.now(),nonce:Math.random().toString(36).slice(2)};
  const channel=getGeneratedLibrarySyncChannel();
  if(channel){
    try{channel.postMessage(message);return true;}catch{}
  }
  try{window.localStorage.setItem(GENERATED_LIBRARY_SYNC_STORAGE_KEY,JSON.stringify(message));return true;}
  catch{return false;}
}
function subscribeGeneratedLibraryChanges(listener){
  if(typeof listener!=="function")return ()=>{};
  const channel=getGeneratedLibrarySyncChannel();
  const onMessage=event=>{if(event?.data?.type==="changed")listener(event.data);};
  const onStorage=event=>{
    if(event.key!==GENERATED_LIBRARY_SYNC_STORAGE_KEY||!event.newValue)return;
    try{const message=JSON.parse(event.newValue);if(message?.type==="changed")listener(message);}catch{}
  };
  if(channel)channel.addEventListener("message",onMessage);
  else window.addEventListener("storage",onStorage);
  return ()=>{
    if(channel)channel.removeEventListener("message",onMessage);
    else window.removeEventListener("storage",onStorage);
  };
}
async function saveGeneratedFilesToLibrary(files,conversation,createdAt=Date.now(),revisionMetadata={},options={}){
  if(!Array.isArray(files)||!files.length)return 0;
  const preserveDeleted=options?.preserveDeleted===true;
  const generationTime=Number(createdAt)>0?Number(createdAt):Date.now();
  const db=await openGeneratedLibrary();
  let savedCount=0;
  try{
    const tx=db.transaction(GENERATED_LIBRARY_STORE,"readwrite"),store=tx.objectStore(GENERATED_LIBRARY_STORE);
    files.slice(0,12).forEach((file,index)=>{
      if(!file||typeof file.filename!=="string"||typeof file.content!=="string"||!file.content.trim())return;
      const filename=sanitizeChatFilename(file.filename,"txt",index),content=String(file.content);
      const id=[conversation?.id||"conversation",generationTime,index,generatedFileHash(filename+"|"+content)].join(":");
      const tombstoneId=generatedLibraryTombstoneId(id);
      const record={
        id,filename,language:String(file.language||filename.split(".").pop()||"text"),content,
        conversationId:conversation?.id||"",conversationTitle:conversation?.title||"Conversa sem título",
        model:conversation?.model||"",createdAt:generationTime,
        ...(file.edit?.mode==="surgical"?{edit:{...file.edit}}:{}),
        ...(typeof revisionMetadata.snapshotId==="string"?{snapshotId:revisionMetadata.snapshotId}:{})
      };
      const tombstoneRequest=store.get(tombstoneId);
      tombstoneRequest.onsuccess=()=>{
        if(preserveDeleted&&tombstoneRequest.result)return;
        const existingRequest=store.get(id);
        existingRequest.onsuccess=()=>{
          const existing=existingRequest.result;
          const unchanged=existing
            &&existing.filename===record.filename
            &&existing.language===record.language
            &&existing.content===record.content
            &&existing.conversationId===record.conversationId
            &&existing.conversationTitle===record.conversationTitle
            &&existing.model===record.model
            &&existing.createdAt===record.createdAt
            &&existing.snapshotId===record.snapshotId
            &&JSON.stringify(existing.edit||null)===JSON.stringify(record.edit||null);
          if(!unchanged){store.put(record);savedCount++;}
          if(!preserveDeleted)store.delete(tombstoneId);
        };
      };
    });
    await new Promise((resolve,reject)=>{
      tx.oncomplete=resolve;
      tx.onerror=()=>reject(tx.error||new Error("Falha ao salvar os arquivos na Biblioteca."));
      tx.onabort=()=>reject(tx.error||new Error("A gravação dos arquivos foi cancelada."));
    });
    if(savedCount)notifyGeneratedLibraryChanged("saved");
    return savedCount;
  }finally{db.close();}
}
async function listGeneratedLibraryFiles(){
  const db=await openGeneratedLibrary();
  try{
    const tx=db.transaction(GENERATED_LIBRARY_STORE,"readonly");
    return await new Promise((resolve,reject)=>{
      const request=tx.objectStore(GENERATED_LIBRARY_STORE).getAll();
      request.onsuccess=()=>resolve((request.result||[]).filter(file=>!file?.libraryTombstone).sort((a,b)=>(b.createdAt||0)-(a.createdAt||0)));
      request.onerror=()=>reject(request.error);
    });
  }finally{db.close();}
}
async function deleteGeneratedLibraryFile(id){
  const db=await openGeneratedLibrary();
  try{
    const tx=db.transaction(GENERATED_LIBRARY_STORE,"readwrite"),store=tx.objectStore(GENERATED_LIBRARY_STORE);
    store.put({id:generatedLibraryTombstoneId(id),libraryTombstone:true,fileId:String(id),deletedAt:Date.now()});
    store.delete(id);
    await new Promise((resolve,reject)=>{tx.oncomplete=resolve;tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error);});
    notifyGeneratedLibraryChanged("deleted");
  }finally{db.close();}
}
async function clearGeneratedLibrary(){
  const db=await openGeneratedLibrary();
  let deletedCount=0;
  try{
    const tx=db.transaction(GENERATED_LIBRARY_STORE,"readwrite"),store=tx.objectStore(GENERATED_LIBRARY_STORE);
    const request=store.getAll();
    request.onsuccess=()=>{
      for(const file of request.result||[]){
        if(!file||file.libraryTombstone)continue;
        store.put({id:generatedLibraryTombstoneId(file.id),libraryTombstone:true,fileId:String(file.id),deletedAt:Date.now()});
        store.delete(file.id);
        deletedCount++;
      }
    };
    await new Promise((resolve,reject)=>{tx.oncomplete=resolve;tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error);});
    if(deletedCount)notifyGeneratedLibraryChanged("cleared");
  }finally{db.close();}
}
async function migrateChatFilesToLibrary(){
  const history=loadChatHistory();let imported=0,historyChanged=false;
  for(const conversation of history.conversations){
    const messages=conversation.messages;
    for(let index=0;index<messages.length;index++){
      const message=messages[index];
      if(message.role!=="assistant")continue;
      if(!Array.isArray(message.files)||!message.files.length){
        const previousUser=messages.slice(0,index).reverse().find(item=>item.role==="user");
        const generatedIntent=message.artifactIntent===true
          ||!!(previousUser&&isChatFileCreationRequest(previousUser.content,messages.slice(0,index)));
        if(generatedIntent&&typeof message.content==="string"){
          const recoveredFiles=extractChatCodeArtifacts(message.content);
          if(recoveredFiles.length){
            message.artifactIntent=true;
            message.files=recoveredFiles;
            message.summary=extractChatArtifactSummary(message.content)||recoveredFiles.length+" arquivo(s) recuperado(s) desta conversa.";
            message.content=message.summary;
            historyChanged=true;
          }
        }
      }
      if(Array.isArray(message.files)&&message.files.length){
        if(!Number(message.generatedAt)){
          message.generatedAt=(Number(conversation.createdAt)||1)+index+1;
          historyChanged=true;
        }
        imported+=await saveGeneratedFilesToLibrary(message.files,conversation,message.generatedAt,{}, {preserveDeleted:true});
      }
    }
  }
  if(historyChanged)saveChatHistory(history,history.activeId);
  return imported;
}


const CHAT_CODE_FORMATS = Object.freeze({
  html:{extension:"html",mimeType:"text/html;charset=utf-8"},
  htm:{extension:"html",mimeType:"text/html;charset=utf-8"},
  css:{extension:"css",mimeType:"text/css;charset=utf-8"},
  js:{extension:"js",mimeType:"text/javascript;charset=utf-8"},
  javascript:{extension:"js",mimeType:"text/javascript;charset=utf-8"},
  mjs:{extension:"mjs",mimeType:"text/javascript;charset=utf-8"},
  ts:{extension:"ts",mimeType:"text/plain;charset=utf-8"},
  typescript:{extension:"ts",mimeType:"text/plain;charset=utf-8"},
  jsx:{extension:"jsx",mimeType:"text/javascript;charset=utf-8"},
  tsx:{extension:"tsx",mimeType:"text/plain;charset=utf-8"},
  py:{extension:"py",mimeType:"text/x-python;charset=utf-8"},
  python:{extension:"py",mimeType:"text/x-python;charset=utf-8"},
  rs:{extension:"rs",mimeType:"text/plain;charset=utf-8"},
  rust:{extension:"rs",mimeType:"text/plain;charset=utf-8"},
  sh:{extension:"sh",mimeType:"text/x-shellscript;charset=utf-8"},
  bash:{extension:"sh",mimeType:"text/x-shellscript;charset=utf-8"},
  shell:{extension:"sh",mimeType:"text/x-shellscript;charset=utf-8"},
  zsh:{extension:"zsh",mimeType:"text/x-shellscript;charset=utf-8"},
  json:{extension:"json",mimeType:"application/json;charset=utf-8"},
  yaml:{extension:"yaml",mimeType:"text/yaml;charset=utf-8"},
  yml:{extension:"yaml",mimeType:"text/yaml;charset=utf-8"},
  toml:{extension:"toml",mimeType:"text/plain;charset=utf-8"},
  md:{extension:"md",mimeType:"text/markdown;charset=utf-8"},
  markdown:{extension:"md",mimeType:"text/markdown;charset=utf-8"},
  sql:{extension:"sql",mimeType:"text/plain;charset=utf-8"},
  xml:{extension:"xml",mimeType:"application/xml;charset=utf-8"},
  svg:{extension:"svg",mimeType:"image/svg+xml;charset=utf-8"},
  c:{extension:"c",mimeType:"text/plain;charset=utf-8"},
  h:{extension:"h",mimeType:"text/plain;charset=utf-8"},
  cpp:{extension:"cpp",mimeType:"text/plain;charset=utf-8"},
  "c++":{extension:"cpp",mimeType:"text/plain;charset=utf-8"},
  java:{extension:"java",mimeType:"text/plain;charset=utf-8"},
  go:{extension:"go",mimeType:"text/plain;charset=utf-8"},
  php:{extension:"php",mimeType:"text/plain;charset=utf-8"},
  rb:{extension:"rb",mimeType:"text/plain;charset=utf-8"},
  ruby:{extension:"rb",mimeType:"text/plain;charset=utf-8"},
  swift:{extension:"swift",mimeType:"text/plain;charset=utf-8"},
  kt:{extension:"kt",mimeType:"text/plain;charset=utf-8"},
  kotlin:{extension:"kt",mimeType:"text/plain;charset=utf-8"},
  dart:{extension:"dart",mimeType:"text/plain;charset=utf-8"},
  lua:{extension:"lua",mimeType:"text/plain;charset=utf-8"},
  r:{extension:"r",mimeType:"text/plain;charset=utf-8"},
  txt:{extension:"txt",mimeType:"text/plain;charset=utf-8"},
  text:{extension:"txt",mimeType:"text/plain;charset=utf-8"}
});
function sanitizeChatFilename(value,extension,index){
  let filename=String(value||"").trim().replace(/\\/g,"/").split("/").pop()||"";
  filename=filename.replace(/[\u0000-\u001f\u007f<>:"|?*]/g,"_").replace(/^\.+/,"").trim().slice(0,100);
  if(!filename)filename=index>0?"codigo-"+(index+1):"codigo";
  if(!/\.[a-z0-9]{1,12}$/i.test(filename))filename+="."+extension;
  return filename;
}
function parseChatCodeInfo(info,index){
  const source=String(info||"").trim();
  const match=source.match(/^([^\s{]+)/);
  const language=match?match[1].toLowerCase():"";
  const format=CHAT_CODE_FORMATS[language]||{extension:"txt",mimeType:"text/plain;charset=utf-8"};
  const named=source.match(/(?:filename|file|title)\s*=\s*(?:"([^"]+)"|'([^']+)'|([^\s}]+))/i);
  const requested=named?(named[1]||named[2]||named[3]):"";
  return {
    language,
    filename:sanitizeChatFilename(requested,format.extension,index),
    mimeType:format.mimeType
  };
}
function extractChatCodeArtifacts(markdown){
  const source=String(markdown||"");
  const files=[];
  let precedingText="",lastFenceEnd=0,totalCharacters=0;
  const fencePattern=/^ {0,3}(\x60{3,}|~{3,})([^\r\n]*)\r?\n([\s\S]*?)^ {0,3}\1[ \t]*$/gm;
  for(const match of source.matchAll(fencePattern)){
    precedingText+=source.slice(lastFenceEnd,match.index);
    lastFenceEnd=match.index+match[0].length;
    const info=String(match[2]||"").trim();
    const languageToken=info.match(/^([^\s{]+)/);
    const language=languageToken?languageToken[1].toLowerCase():"";
    if(!language||["math","latex","tex","formula"].includes(language)
      ||!Object.prototype.hasOwnProperty.call(CHAT_CODE_FORMATS,language))continue;
    if((language==="txt"||language==="text")&&!/(?:filename|file|title)\s*=/i.test(info))continue;
    const details=parseChatCodeInfo(info,files.length);
    const explicitFilename=/(?:filename|file|title)\s*=/i.test(info);
    if(!explicitFilename){
      const candidates=Array.from(precedingText.matchAll(/\b([a-zA-Z0-9][a-zA-Z0-9._-]*\.([a-z0-9]{1,12}))\b/gi));
      const extension=details.filename.split(".").pop().toLowerCase();
      const exact=candidates.slice().reverse().find(candidate=>candidate[2].toLowerCase()===extension);
      if(exact)details.filename=sanitizeChatFilename(exact[1],extension,files.length);
      else if(candidates.length){
        const base=candidates[candidates.length-1][1].replace(/\.[^.]+$/,"");
        details.filename=sanitizeChatFilename(base+"."+extension,extension,files.length);
      }else if(/\bcalculadora\b/i.test(precedingText)){
        details.filename="calculadora."+extension;
      }else if(language==="html"||language==="htm"){
        details.filename=files.length?"index-"+(files.length+1)+".html":"index.html";
      }else if(language==="python"||language==="py"){
        details.filename=files.length?"main-"+(files.length+1)+".py":"main.py";
      }else if(language==="javascript"||language==="js"){
        details.filename=files.length?"script-"+(files.length+1)+".js":"script.js";
      }
    }
    const content=String(match[3]||"").replace(/\r\n?/g,"\n");
    if(!content.trim())continue;
    if(files.some(file=>file.filename.toLowerCase()===details.filename.toLowerCase()&&file.content===content))continue;
    if(files.some(file=>file.filename.toLowerCase()===details.filename.toLowerCase())){
      const dot=details.filename.lastIndexOf(".");
      const base=dot>0?details.filename.slice(0,dot):details.filename;
      const extension=dot>0?details.filename.slice(dot):"";
      let suffix=2,candidate="";
      do{candidate=base+"-"+suffix+extension;suffix++;}while(files.some(file=>file.filename.toLowerCase()===candidate.toLowerCase()));
      details.filename=sanitizeChatFilename(candidate,extension.replace(/^\./,"")||"txt",files.length);
    }
    if(files.length>=12||totalCharacters+content.length>1200000)continue;
    files.push({filename:details.filename,language:details.language||details.filename.split(".").pop()||"text",content});
    totalCharacters+=content.length;
  }
  return files;
}
function extractChatArtifactSummary(markdown){
  const source=String(markdown||"");
  const fencePattern=/^ {0,3}(\x60{3,}|~{3,})([^\r\n]*)\r?\n([\s\S]*?)^ {0,3}\1[ \t]*$/gm;
  return source.replace(fencePattern," ")
    .replace(/^\s{0,3}#{1,6}\s+/gm,"")
    .replace(/^\s*[-*+]\s+/gm,"")
    .replace(/[\*_]/g,"")
    .replace(/\x60/g,"")
    .replace(/\s+/g," ")
    .trim()
    .slice(0,900);
}

function downloadChatCodeFile(content,filename,mimeType){
  const blob=new Blob([String(content??"")],{type:mimeType||"text/plain;charset=utf-8"});
  const url=URL.createObjectURL(blob);
  const link=document.createElement("a");
  link.href=url;
  link.download=filename;
  link.hidden=true;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(()=>URL.revokeObjectURL(url),1500);
}

function findGeneratedAsset(reference,files){
  const raw=String(reference||"").trim();
  if(!raw||/^(?:[a-z][a-z0-9+.-]*:|\/\/|\/|#)/i.test(raw))return null;
  let path=raw.split(/[?#]/,1)[0];
  try{path=decodeURIComponent(path);}catch{return null;}
  const basename=path.replace(/\\/g,"/").split("/").pop().toLowerCase();
  return files.find(file=>String(file.filename||"").toLowerCase()===basename)||null;
}
function buildGeneratedPreviewDocument(file,files){
  const parsed=new DOMParser().parseFromString(String(file.content||""),"text/html");
  parsed.querySelectorAll("base,meta[http-equiv='refresh']").forEach(node=>node.remove());
  // Keep preview navigation inside its sandbox; fragment links remain usable.
  parsed.querySelectorAll("a[href]").forEach(link=>{
    const href=String(link.getAttribute("href")||"").trim();
    if(!href.startsWith("#"))link.removeAttribute("href");
  });
  // Resolve sibling assets generated in the same response, so multi-file web projects preview locally.
  parsed.querySelectorAll('link[rel~="stylesheet"][href]').forEach(link=>{
    const asset=findGeneratedAsset(link.getAttribute("href"),files);
    if(!asset||!/\.(?:css)$/i.test(asset.filename))return;
    const style=parsed.createElement("style");
    style.textContent=asset.content;
    link.replaceWith(style);
  });
  parsed.querySelectorAll("script[src]").forEach(script=>{
    const asset=findGeneratedAsset(script.getAttribute("src"),files);
    if(!asset||!/\.(?:js|mjs)$/i.test(asset.filename))return;
    const inline=parsed.createElement("script");
    if(script.type)inline.type=script.type;
    inline.textContent=asset.content;
    script.replaceWith(inline);
  });
  const policy=parsed.createElement("meta");
  policy.httpEquiv="Content-Security-Policy";
  policy.content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; media-src data: blob:; connect-src 'none'; form-action 'none'; object-src 'none'; frame-src 'none'; worker-src 'none'; manifest-src 'none'; base-uri 'none'; navigate-to 'none'";
  parsed.head.insertBefore(policy,parsed.head.firstChild);
  const referrer=parsed.createElement("meta");
  referrer.name="referrer";
  referrer.content="no-referrer";
  parsed.head.insertBefore(referrer,policy.nextSibling);
  return "<!doctype html>\n"+parsed.documentElement.outerHTML;
}
function renderGeneratedFiles(target,files,summary){
  const intro=document.createElement("p");
  intro.className="chat-files-summary";
  intro.textContent=summary||"Arquivos prontos. Selecione um para abrir no ambiente à direita.";
  target.appendChild(intro);
  const group=document.createElement("div");
  group.className="chat-generated-files";
  files.forEach((file,index)=>{
    const details=parseChatCodeInfo(file.language,index);
    const filename=sanitizeChatFilename(file.filename,details.filename.split(".").pop(),index);
    const extension=filename.split(".").pop().toLowerCase();
    const language=String(file.language||extension||"text").toUpperCase();
    const lineCount=String(file.content||"").split(/\r\n|\r|\n/).length;
    const card=document.createElement("section");
    card.className="chat-generated-file";
    card.dataset.filename=filename;
    card.dataset.fileType=extension;
    const head=document.createElement("div");
    head.className="chat-generated-file-head";
    const meta=document.createElement("div");
    meta.className="chat-generated-file-meta";
    const icon=document.createElement("span");
    icon.className="chat-generated-file-icon";
    icon.textContent=extension.slice(0,4).toUpperCase()||"FILE";
    icon.setAttribute("aria-hidden","true");
    const nameBox=document.createElement("div");
    nameBox.className="chat-generated-file-namebox";
    const kicker=document.createElement("span");
    kicker.className="chat-generated-file-kicker";
    kicker.textContent=file.edit?.mode==="surgical"?"ARQUIVO ATUALIZADO":"ARQUIVO GERADO";
    const name=document.createElement("strong");
    name.className="chat-generated-file-name";
    name.textContent=filename;
    const languageMeta=document.createElement("span");
    languageMeta.className="chat-generated-file-language";
    const editCount=Number(file.edit?.operation_count)||0;
    languageMeta.textContent=language+" · "+file.content.length.toLocaleString("pt-BR")+" caracteres · "+lineCount.toLocaleString("pt-BR")+" linhas"+(editCount?" · "+editCount.toLocaleString("pt-BR")+" alteração(ões) pontual(is)":"");
    nameBox.append(kicker,name,languageMeta);
    meta.append(icon,nameBox);
    const actions=document.createElement("div");
    actions.className="chat-generated-file-actions";
    const open=document.createElement("button");
    open.className="chat-generated-file-select";
    open.type="button";
    const openIcon=document.createElement("span");
    openIcon.className="chat-code-action-icon";
    openIcon.setAttribute("aria-hidden","true");
    openIcon.innerHTML=lucideSvg("eye","chat-code-action-icon-svg");
    const openText=document.createElement("span");
    openText.textContent="Abrir à direita";
    open.append(openIcon,openText);
    open.title="Abrir este arquivo no ambiente de execução";
    open.setAttribute("aria-label","Abrir "+filename+" no ambiente de execução");
    open.addEventListener("click",()=>{
      window.dispatchEvent(new CustomEvent("ialocal:select-artifact",{detail:{file,files}}));
      card.scrollIntoView({block:"nearest",behavior:"smooth"});
    });
    const download=document.createElement("button");
    download.className="chat-code-download";
    download.type="button";
    const downloadIcon=document.createElement("span");
    downloadIcon.className="chat-code-action-icon";
    downloadIcon.setAttribute("aria-hidden","true");
    downloadIcon.innerHTML=lucideSvg("download","chat-code-action-icon-svg");
    const downloadText=document.createElement("span");
    downloadText.textContent="Baixar arquivo";
    download.append(downloadIcon,downloadText);
    download.title="Baixar "+filename;
    download.setAttribute("aria-label","Baixar "+filename);
    download.addEventListener("click",()=>{
      downloadChatCodeFile(file.content,filename,details.mimeType);
      downloadText.textContent="Arquivo baixado";
      download.disabled=true;
      setTimeout(()=>{downloadText.textContent="Baixar arquivo";download.disabled=false;},1500);
    });
    actions.append(open,download);
    head.append(meta,actions);
    card.appendChild(head);
    const source=document.createElement("details");
    source.className="chat-code-preview";
    const label=document.createElement("summary");
    label.textContent="Código-fonte";
    const sourceMeta=document.createElement("span");
    sourceMeta.className="chat-generated-file-source-meta";
    sourceMeta.textContent=lineCount.toLocaleString("pt-BR")+" linhas";
    label.appendChild(sourceMeta);
    const pre=document.createElement("pre");
    const code=document.createElement("code");
    code.className="language-"+String(file.language||"text").toLowerCase();
    code.textContent=file.content;
    pre.appendChild(code);
    source.append(label,pre);
    card.appendChild(source);
    group.appendChild(card);
  });
  target.appendChild(group);
}
function buildJavaScriptPreviewDocument(source){
  const safeSource=String(source||"").replace(/<\/script/gi,"<\\/script");
  return '<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src \'unsafe-inline\'; style-src \'unsafe-inline\'; img-src data: blob:; connect-src \'none\'; object-src \'none\'; frame-src \'none\'; worker-src \'none\'; form-action \'none\'; base-uri \'none\'"><style>body{margin:0;padding:20px;background:#fff;color:#222;font:14px system-ui}#status{color:#666;font-size:12px}</style></head><body><div id="status">JavaScript em execução isolada</div><script>const send=(type,args)=>parent.postMessage({type:"ialocal-runtime-console",kind:type,text:args.map(x=>{try{return typeof x==="string"?x:JSON.stringify(x)}catch{return String(x)}}).join(" ")},"*");console.log=(...a)=>send("log",a);console.error=(...a)=>send("error",a);window.onerror=(m)=>send("error",[m]);</script><script>'+safeSource+'</script></body></html>';
}
function inferChatCodeDetails(code,pre,index){
  const explicitInfo=code.getAttribute("data-chat-code-info")||"";
  const languageClass=Array.from(code.classList).find(name=>name.startsWith("language-"))||"";
  const language=languageClass.replace(/^language-/,"");
  const info=explicitInfo||language;
  const details=parseChatCodeInfo(info,index);
  const filenameIsExplicit=/(?:filename|file|title)\s*=/i.test(explicitInfo);
  if(filenameIsExplicit)return details;

  const context=[];
  for(let node=pre.previousElementSibling;node;node=node.previousElementSibling){
    if(node.matches("p,h1,h2,h3,h4,h5,h6,li"))context.unshift(node.textContent||"");
  }
  const before=context.join("\n");
  const candidates=Array.from(before.matchAll(/\b([a-zA-Z0-9][a-zA-Z0-9._-]*\.([a-z0-9]{1,10}))\b/gi));
  const exact=candidates.slice().reverse().find(match=>match[2].toLowerCase()===details.filename.split(".").pop().toLowerCase());
  if(exact){
    details.filename=sanitizeChatFilename(exact[1],details.filename.split(".").pop(),index);
    return details;
  }
  const other=candidates.slice().reverse()[0];
  if(other){
    const base=other[1].replace(/\.[^.]+$/,"");
    details.filename=sanitizeChatFilename(base+"."+details.filename.split(".").pop(),details.filename.split(".").pop(),index);
    return details;
  }
  if(/\bcalculadora\b/i.test(before))details.filename="calculadora."+details.filename.split(".").pop();
  else if(details.language==="html")details.filename="index.html";
  else if(details.language==="python")details.filename="main.py";
  else if(details.language==="javascript"||details.language==="js")details.filename="script.js";
  return details;
}
const CHAT_NON_FILE_CODE_LANGUAGES=new Set(["math","latex","tex","formula"]);
function chatCodeLanguage(code){
  const info=code.getAttribute("data-chat-code-info")||"";
  const languageClass=Array.from(code.classList).find(name=>name.startsWith("language-"))||"";
  return (info.split(/\s+/)[0]||languageClass.replace(/^language-/,"")).toLowerCase();
}
function attachChatCodeDownloads(target){
  // Treat each supported fenced block as a file so HTML can be previewed
  // with sibling CSS/JS blocks from the same assistant response.
  const artifacts=Array.from(target.querySelectorAll("pre > code"))
    .filter(code=>{
      const pre=code.parentElement;
      return pre?.parentNode&&!pre.closest(".chat-code-artifact")
        &&!CHAT_NON_FILE_CODE_LANGUAGES.has(chatCodeLanguage(code));
    })
    .map((code,index)=>{
      const pre=code.parentElement;
      const details=inferChatCodeDetails(code,pre,index);
      const extension=details.filename.split(".").pop().toLowerCase();
      return {
        code,pre,details,extension,
        file:{
          filename:details.filename,
          language:details.language||extension,
          content:code.textContent
        }
      };
    });
  const responseFiles=artifacts.map(item=>item.file);
  artifacts.forEach(({code,pre,details,extension,file})=>{
    const parent=pre.parentNode;
    if(!parent)return;
    const wrapper=document.createElement("div");
    wrapper.className="chat-code-artifact";
    const toolbar=document.createElement("div");
    toolbar.className="chat-code-toolbar";
    const fileMeta=document.createElement("div");
    fileMeta.className="chat-code-file-meta";
    const fileKind=document.createElement("span");
    fileKind.className="chat-code-file-kind";
    fileKind.textContent=extension.slice(0,4).toUpperCase()||"FILE";
    fileKind.setAttribute("aria-hidden","true");
    const fileDetails=document.createElement("div");
    fileDetails.className="chat-code-file-details";
    const fileLabel=document.createElement("strong");
    fileLabel.className="chat-code-filename";
    fileLabel.textContent=details.filename;
    fileLabel.title=details.filename;
    const lineCount=String(code.textContent||"").split(/\r\n|\r|\n/).length;
    const languageLabel=String(details.language||extension||"text").toUpperCase();
    const fileLanguage=document.createElement("span");
    fileLanguage.className="chat-code-file-language";
    fileLanguage.textContent=languageLabel+" · "+lineCount.toLocaleString("pt-BR")+" linhas";
    fileDetails.append(fileLabel,fileLanguage);
    fileMeta.append(fileKind,fileDetails);
    const actions=document.createElement("div");
    actions.className="chat-code-actions";
    if(["html","htm"].includes(extension)){
      const previewButton=document.createElement("button");
      previewButton.className="chat-generated-file-select chat-code-action chat-code-action-preview";
      previewButton.type="button";
      previewButton.title="Abrir "+details.filename+" no preview local";
      previewButton.setAttribute("aria-label","Visualizar "+details.filename+" no ambiente local");
      const previewIcon=document.createElement("span");
      previewIcon.className="chat-code-action-icon";
      previewIcon.setAttribute("aria-hidden","true");
      previewIcon.innerHTML=lucideSvg("eye","chat-code-action-icon-svg");
      const previewText=document.createElement("span");
      previewText.textContent="Visualizar";
      previewButton.append(previewIcon,previewText);
      previewButton.addEventListener("click",()=>{
        window.dispatchEvent(new CustomEvent("ialocal:select-artifact",{
          detail:{file,files:responseFiles}
        }));
        const runtimeDock=document.getElementById("chatRuntimeDock");
        if(runtimeDock&&window.matchMedia("(max-width: 850px)").matches){
          runtimeDock.scrollIntoView({block:"nearest",behavior:"smooth"});
        }
      });
      actions.appendChild(previewButton);
    }
    const button=document.createElement("button");
    button.className="chat-code-download chat-code-action chat-code-action-download";
    button.type="button";
    button.title="Baixar "+details.filename;
    button.setAttribute("aria-label","Baixar "+details.filename);
    const downloadIcon=document.createElement("span");
    downloadIcon.className="chat-code-action-icon";
    downloadIcon.setAttribute("aria-hidden","true");
    downloadIcon.innerHTML=lucideSvg("download","chat-code-action-icon-svg");
    const downloadText=document.createElement("span");
    downloadText.textContent="Baixar arquivo";
    button.append(downloadIcon,downloadText);
    button.addEventListener("click",()=>{
      downloadChatCodeFile(code.textContent,details.filename,details.mimeType);
      downloadText.textContent="Download iniciado";
      button.disabled=true;
      setTimeout(()=>{downloadText.textContent="Baixar arquivo";button.disabled=false;},1400);
    });
    actions.appendChild(button);
    toolbar.append(fileMeta,actions);
    const preview=document.createElement("details");
    preview.className="chat-code-preview";
    const previewLabel=document.createElement("summary");
    previewLabel.textContent="Mostrar código";
    // Insert the wrapper beside <pre> before moving <pre> inside the preview.
    // Moving it first would make preview the parent and create an ancestor cycle.
    parent.insertBefore(wrapper,pre);
    preview.append(previewLabel,pre);
    wrapper.append(toolbar,preview);
  });
}

// Chat response renderer: Markdown + syntax highlighting + TeX/LaTeX.
// Raw HTML and remote Markdown images are disabled; KaTeX runs with trust:false.
function createChatMarkdownRenderer(){
  if(typeof window.markdownit!=="function")return null;
  const parser=window.markdownit({
    html:false,
    breaks:true,
    linkify:true,
    typographer:false,
    highlight:(code,language)=>{
      const name=String(language||"").trim().split(/\s+/)[0].toLowerCase();
      if(name&&window.hljs&&window.hljs.getLanguage(name)){
        try{return window.hljs.highlight(code,{language:name,ignoreIllegals:true}).value;}catch{}
      }
      return esc(code);
    }
  });
  parser.disable(["image"]);
  parser.renderer.rules.fence=function(tokens,index,options){
    const token=tokens[index];
    const details=parseChatCodeInfo(token.info,index);
    const languageClass=details.language?' class="language-'+esc(details.language)+'"':"";
    const highlighted=options.highlight?options.highlight(token.content,details.language,token.info):"";
    const codeHtml=highlighted||esc(token.content);
    return '<pre><code data-chat-code="true" data-chat-code-info="'+esc(token.info)+'"'+languageClass+'>'+codeHtml+'</code></pre>\n';
  };
  const defaultLinkOpen=parser.renderer.rules.link_open||
    function(tokens,index,options,env,self){return self.renderToken(tokens,index,options);};
  parser.renderer.rules.link_open=function(tokens,index,options,env,self){
    tokens[index].attrSet("target","_blank");
    tokens[index].attrSet("rel","noopener noreferrer");
    return defaultLinkOpen(tokens,index,options,env,self);
  };
  return parser;
}
function isChatMathExpression(expression){
  const value=String(expression||"").trim();
  if(!value||value.length>1600)return false;
  if(/[.!?]\s+[A-ZÁÉÍÓÚÃÕÇ]/u.test(value))return false;
  return /\\[A-Za-z]+/.test(value)||
    /[_^=<>≤≥≠≈±×÷∑∫√]/.test(value)||
    /\b(?:sin|cos|tan|log|ln|lim)\s*_?\{?/.test(value)||
    /\d\s*[+\-*/]\s*\d/.test(value);
}
function normalizeChatMath(source){
  const equations=[];
  const makePlaceholder=(expression,display)=>{
    const value=String(expression||"").trim();
    if(!value)return "";
    const token="IALOCALMATH"+String(equations.length).padStart(5,"0")+"TOKEN";
    equations.push({token,expression:value,display:Boolean(display)});
    return token;
  };
  function normalizeSegment(segment){
    segment=segment.replace(/\\begin\{(equation|align)\}([\s\S]+?)\\end\{\1\}/g,
      (_,environment,expression)=>makePlaceholder(expression,true));
    segment=segment.replace(/\$\$([\s\S]+?)\$\$/g,
      (_,expression)=>makePlaceholder(expression,true));
    segment=segment.replace(/\\\[([\s\S]+?)\\\]/g,
      (_,expression)=>makePlaceholder(expression,true));
    segment=segment.replace(/\\\(([\s\S]+?)\\\)/g,
      (_,expression)=>makePlaceholder(expression,false));
    segment=segment.replace(/(^|[^\\])\$([^\n$]+)\$/g,(full,prefix,expression)=>{
      return isChatMathExpression(expression)?prefix+makePlaceholder(expression,false):full;
    });
    segment=segment.replace(/^([ \t]*(?:(?:[-*+]|\d+\.)[ \t]+)?)\[([^\]\n]+)\]([ \t]*)$/gm,
      (full,prefix,expression,suffix)=>{
        return isChatMathExpression(expression)?prefix+makePlaceholder(expression,true)+suffix:full;
      });
    segment=segment.replace(/\(([^()\n]{2,320})\)/g,(full,expression)=>{
      return isChatMathExpression(expression)?makePlaceholder(expression,false):full;
    });
    return segment;
  }
  const chunks=String(source??"").split(/(\x60{3}[\s\S]*?\x60{3}|\x7e{3}[\s\S]*?\x7e{3}|\x60+[^\x60\n]*\x60+)/g);
  const text=chunks.map((chunk,index)=>index%2===1?chunk:normalizeSegment(chunk)).join("");
  return {text,equations};
}
function restoreChatMath(target,equations){
  if(!equations.length||!window.katex||typeof window.katex.renderToString!=="function")return;
  const lookup=new Map(equations.map(item=>[item.token,item]));
  const walker=document.createTreeWalker(target,NodeFilter.SHOW_TEXT);
  const nodes=[];
  while(walker.nextNode()){
    if(walker.currentNode.nodeValue.includes("IALOCALMATH"))nodes.push(walker.currentNode);
  }
  const tokenPattern=/IALOCALMATH\d{5}TOKEN/g;
  for(const node of nodes){
    const text=node.nodeValue;
    tokenPattern.lastIndex=0;
    let match,lastIndex=0;
    const fragment=document.createDocumentFragment();
    let changed=false;
    while((match=tokenPattern.exec(text))!==null){
      const equation=lookup.get(match[0]);
      if(!equation)continue;
      changed=true;
      if(match.index>lastIndex)fragment.appendChild(document.createTextNode(text.slice(lastIndex,match.index)));
      const holder=document.createElement(equation.display?"div":"span");
      holder.className=equation.display?"chat-math-display":"chat-math-inline";
      try{
        holder.innerHTML=window.katex.renderToString(equation.expression,{
          displayMode:equation.display,
          throwOnError:false,
          strict:"ignore",
          trust:false,
          maxExpand:1000,
          maxSize:20
        });
      }catch(error){
        holder.textContent=equation.expression;
      }
      fragment.appendChild(holder);
      lastIndex=match.index+match[0].length;
    }
    if(changed){
      if(lastIndex<text.length)fragment.appendChild(document.createTextNode(text.slice(lastIndex)));
      node.parentNode.replaceChild(fragment,node);
    }
  }
}
function renderChatMessageContent(target,content,parser,allowDownloads){
  const source=String(content??"");
  if(!parser){target.textContent=source;return;}
  let equations=[];
  try{
    const math=window.katex&&typeof window.katex.renderToString==="function"
      ?normalizeChatMath(source):{text:source,equations:[]};
    equations=math.equations;
    target.innerHTML=parser.render(math.text);
  }catch(error){
    target.textContent=source;
    return;
  }
  // A math rendering edge case must never suppress the source-file download controls.
  try{restoreChatMath(target,equations);}catch(error){}
  if(allowDownloads){
    try{attachChatCodeDownloads(target);}catch(error){
      console.warn("IAlocal: não foi possível adicionar controles de arquivo ao bloco de código.",error);
    }
  }
}
function applyReducedTransparencyPreference(){
  if(typeof window.matchMedia!=="function"||!document.documentElement)return;
  try{
    const preference=window.matchMedia("(prefers-reduced-transparency: reduce)");
    const sync=()=>document.documentElement.classList.toggle(
      "prefers-reduced-transparency",preference.matches===true
    );
    sync();
    if(typeof preference.addEventListener==="function")preference.addEventListener("change",sync);
    else if(typeof preference.addListener==="function")preference.addListener(sync);
  }catch(error){}
}
function getChatSpeechText(message){
  if(!message||message.role!=="assistant"||message.image)return "";
  const isGeneratedBundle=Array.isArray(message.files)&&message.files.length>0;
  const text=isGeneratedBundle?(message.summary||message.content):message.content;
  return typeof text==="string"?text.trim():"";
}
function canAutoSpeakChatMessage(message,enabled){
  return Boolean(enabled&&getChatSpeechText(message));
}

function formatArtifactReleaseGateDiagnostic(details){
  const root=details&&typeof details==="object"&&!Array.isArray(details)?details:{};
  const report=root.validation&&typeof root.validation==="object"?root.validation:root;
  const runtime=report.runtime&&typeof report.runtime==="object"?report.runtime:
    root.runtime&&typeof root.runtime==="object"?root.runtime:null;
  const labels={
    artifact_placeholder_or_instruction:"O código contém placeholder ou instrução incompleta",
    html_document_incomplete:"O documento HTML está incompleto",
    javascript_syntax_error:"O JavaScript contém erro de sintaxe",
    css_syntax_or_structure_invalid:"O CSS contém erro estrutural ou de sintaxe",
    bundle_dependency_missing:"Um arquivo local referenciado não foi incluído no pacote",
    bundle_javascript_not_linked:"Um arquivo JavaScript ficou sem referência no HTML",
    bundle_stylesheet_not_linked:"Uma folha CSS ficou sem referência no HTML",
    javascript_dom_id_missing:"O JavaScript referencia um ID inexistente no HTML",
    browser_external_network_dependency:"A página tentou acessar um recurso externo bloqueado pela sandbox",
    browser_local_resource_failed:"Um recurso local do pacote não foi carregado",
    browser_page_exception:"O JavaScript lançou uma exceção ao abrir a página",
    browser_console_error:"O navegador registrou um erro no console",
    browser_document_not_complete:"O documento não concluiu o carregamento",
    browser_html5_doctype_missing:"O documento não declarou DOCTYPE HTML5",
    browser_page_has_no_visible_content:"A página não apresentou conteúdo ou controles visíveis",
    browser_probe_timeout:"A execução no Chromium excedeu o tempo limite",
    browser_probe_start_failed:"Não foi possível iniciar o processo de verificação Chromium",
    browser_probe_process_failed:"O processo de verificação Chromium terminou com erro",
    browser_websocket_guard_unavailable:"A proteção de WebSocket não está disponível nesta instalação do Playwright",
    calculator_display_missing:"O verificador não identificou o visor da calculadora",
    calculator_clear_control_missing:"O verificador não identificou o botão de limpar",
    calculator_division_by_zero_unsafe:"A calculadora não apresentou erro explícito para divisão por zero",
    browser_runtime_evidence:"A execução funcional no navegador encontrou uma falha"
  };
  const messages=[];
  const seen=new Set();
  const add=item=>{
    if(!item||typeof item!=="object"||item.severity!=="error")return;
    const code=String(item.code||"artifact_validation_failed").slice(0,100);
    const filename=String(item.filename||"").replace(/[\u0000-\u001f]/g," ").slice(0,100);
    const rawDetail=String(item.detail||"").replace(/[\u0000-\u001f]+/g," ").replace(/\s+/g," ").trim();
    const detail=code==="browser_external_network_dependency"?"":rawDetail.slice(0,160);
    const label=labels[code]||("Falha de validação: "+code.replace(/_/g," "));
    const message=[label,filename?("arquivo "+filename):"",detail].filter(Boolean).join(" — ");
    if(!seen.has(message)){seen.add(message);messages.push(message);}
  };
  if(runtime&&Array.isArray(runtime.findings))runtime.findings.forEach(add);
  if(Array.isArray(report.findings)){
    report.findings.forEach(item=>{
      if(runtime&&runtime.status==="failed"&&item?.code==="artifact_browser_verification_failed")return;
      if(runtime&&runtime.status==="unavailable"&&item?.code==="artifact_browser_verification_unavailable")return;
      add(item);
    });
  }
  if(Array.isArray(report.files)){
    for(const file of report.files){
      if(!file||typeof file!=="object"||!Array.isArray(file.findings))continue;
      file.findings.forEach(item=>add({...item,filename:item?.filename||file.filename}));
    }
  }
  let result=messages.slice(0,4).join(" | ");
  if(!result)result="O Agent não forneceu achados específicos. Consulte o log do IAlocal Agent para o relatório completo.";
  
  return result;
}

function setupChat(){
  const select=$("chatModelSelect"),refresh=$("chatRefreshButton"),form=$("chatForm"),input=$("chatInput"),send=$("chatSendButton"),messagesNode=$("chatMessages"),notice=$("chatNotice"),runtime=$("chatRuntimeStatus"),newButton=$("chatNewButton"),sendLabel=$("chatSendLabel"),autoSpeakToggle=$("chatAutoSpeakToggle");
  const attachmentInput=$("chatAttachmentInput"),attachmentButton=$("chatAttachmentButton"),attachmentList=$("chatAttachmentList");
  const imageModelSelect=$("chatImageModelSelect"),imageModelStatus=$("chatImageModelStatus");
  const imageEditStrengthSelect=$("chatImageEditStrengthSelect");
  const imageReferenceBar=$("chatImageReferenceBar"),imageReferenceLabel=$("chatImageReferenceLabel");
  const imageReferenceClearButton=$("chatImageReferenceClearButton");
  if(!select||!form||!input||!send||!messagesNode)return;
  if(!imageModelSelect||!window.IAlocalChatImageGeneration)console.warn("IAlocal: controle de geração de imagens não foi carregado.");
  const chatHistory=loadChatHistory();
  let activeConversation=chatHistory.conversations.find(item=>item.id===chatHistory.activeId)||chatHistory.conversations[0]||createChatConversation(chatHistory.model||"");
  const state={model:activeConversation.model||chatHistory.model||"",messages:activeConversation.messages.slice(-40)};
  let pinnedChatImageReference=window.IAlocalChatImageGeneration?.normalizeImageEditSource(activeConversation.imageEditReference)||null;
  const chatBackendLabel=item=>item?.backend==="agent-pack"?"Equipe IAlocal · 5 especialistas":item?.backend==="llama.cpp"?"llama.cpp":item?.backend==="rustingstrata"?"RustingStrata":"Ollama";
  if(imageEditStrengthSelect){
    const savedStrength=getImageGenerationSettings().chat_edit_strength||safeGet(CHAT_IMAGE_EDIT_STRENGTH_KEY);
    imageEditStrengthSelect.value=["0.30","0.42","0.60"].includes(savedStrength)?savedStrength:"0.30";
  }
  let stagedAttachments=[];
  let generationActive=false;
  let followLatestDuringGeneration=true;
  let imageBackendAvailable=false;
  let imageGenerationReady=false;
  let imageRuntimeCanStart=false;
  let imageRuntimeState="unknown";
  let imageCppBackendAvailable=false;
  let imageCppRuntimeCanStart=false;
  let imageCppRuntimeCanBuild=false;
  let imageCppRuntimeState="unknown";
  let availableImageModels=[];
  const chatImageObjectUrls=new Map();
  const chatImagePendingLoads=new Map();
  function scrollChatToLatest(force=false){
    if(!force&&(!generationActive||!followLatestDuringGeneration))return;
    const documentHeight=Math.max(document.documentElement.scrollHeight,document.body?.scrollHeight||0);
    window.scrollTo({top:documentHeight,behavior:"auto"});
    messagesNode.scrollTop=messagesNode.scrollHeight;
  }
  window.addEventListener("scroll",()=>{
    if(!generationActive)return;
    const documentHeight=Math.max(document.documentElement.scrollHeight,document.body?.scrollHeight||0);
    followLatestDuringGeneration=(window.scrollY+window.innerHeight)>=documentHeight-180;
  },{passive:true});
  const historyButton=$("chatHistoryButton"),historyCount=$("chatHistoryCount"),historyView=$("chatHistoryView");
  const historyList=$("chatHistoryList"),historySearch=$("chatHistorySearch"),chatPanel=$("chatPanel"),chatInfo=$("chatInfo");
  async function fileToBase64(file){
    const bytes=new Uint8Array(await file.arrayBuffer());
    let binary="";
    for(let offset=0;offset<bytes.length;offset+=0x8000){
      binary+=String.fromCharCode(...bytes.subarray(offset,Math.min(offset+0x8000,bytes.length)));
    }
    return btoa(binary);
  }
  function renderChatAttachments(){
    if(!attachmentList)return;
    attachmentList.replaceChildren();
    const stored=normalizeChatAttachmentReferences(activeConversation.attachments);
    for(const item of stored){
      const chip=document.createElement("span");
      chip.className="chat-attachment-chip is-stored";
      const name=document.createElement("span");name.className="chat-attachment-name";name.textContent=item.filename;
      const stateLabel=document.createElement("small");stateLabel.textContent="Pronto para enviar";stateLabel.title="Este arquivo já está salvo no Agent e será incluído no contexto quando você enviar a próxima mensagem.";
      const remove=document.createElement("button");remove.type="button";remove.className="chat-attachment-remove";
      remove.textContent="×";remove.setAttribute("aria-label","Remover anexo "+item.filename);remove.disabled=busy;
      remove.addEventListener("click",()=>removeStoredAttachment(item.id));
      chip.append(name,stateLabel,remove);attachmentList.appendChild(chip);
    }
    for(const item of stagedAttachments){
      const chip=document.createElement("span");chip.className="chat-attachment-chip";
      const name=document.createElement("span");name.className="chat-attachment-name";name.textContent=item.name;
      const size=document.createElement("small");size.textContent=(item.size/1024).toLocaleString("pt-BR",{maximumFractionDigits:0})+" KiB · aguardando envio";
      const remove=document.createElement("button");remove.type="button";remove.className="chat-attachment-remove";
      remove.textContent="×";remove.setAttribute("aria-label","Remover arquivo "+item.name);remove.disabled=busy;
      remove.addEventListener("click",()=>{void cancelPendingUpload(item);stagedAttachments=stagedAttachments.filter(file=>file.key!==item.key);renderChatAttachments();updateSendState();});
      chip.append(name,size,remove);attachmentList.appendChild(chip);
    }
    attachmentList.hidden=stored.length===0&&stagedAttachments.length===0;
  }
  async function uploadStagedAttachmentsLegacy(files){
    if(!files.length)return [];
    const encoded=[];
    for(const file of files){
      encoded.push({filename:file.name,content_base64:await fileToBase64(file)});
    }
    const body=JSON.stringify({conversation_id:activeConversation.id,files:encoded});
    if(new TextEncoder().encode(body).length>12*1024*1024)throw new Error("O lote legado excede 12 MiB. Atualize o Agent para habilitar upload binário retomável.");
    const response=await fetch(CHAT_ATTACHMENTS_INGEST_URL,{
      method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
      headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
      targetAddressSpace:"loopback",signal:generationController?.signal,body
    });
    let result={};try{result=await response.json();}catch{}
    if(!response.ok){
      const errors={
        invalid_base64:"Um arquivo chegou em formato inválido.",
        invalid_text_encoding:"O arquivo precisa usar codificação UTF-8.",
        binary_content_not_supported:"O MVP aceita somente arquivos de texto.",
        invalid_office_container:"O arquivo DOCX/XLSX não contém um pacote Office ZIP válido.",
        file_type_not_allowed:"Este formato ainda não está habilitado para anexos.",
        file_too_large:"Um arquivo excede o limite legado de 8 MiB.",
        conversation_attachment_limit_reached:"Esta conversa já atingiu o limite de 10 anexos.",
        invalid_filename:"Um nome de arquivo não é permitido.",
        invalid_conversation_id:"A conversa atual tem um identificador inválido."
      };
      throw new Error(errors[result.error]||result.error||("Falha ao enviar anexos (HTTP "+response.status+")."));
    }
    if(!Array.isArray(result.attachments)||result.attachments.length!==files.length)throw new Error("O agente não confirmou todos os anexos.");
    return result.attachments.map(item=>({
      id:item.attachment_id,filename:item.original_name,sizeBytes:item.size_bytes,
      sha256:item.sha256,expiresAt:item.expires_at
    }));
  }
  function uploadSessionStorageKey(file){
    return "ialocal.chat.upload.v1:"+activeConversation.id+":"+file.name+":"+file.size+":"+Number(file.lastModified||0);
  }
  async function cancelPendingUpload(file){
    if(!binaryUploadReady)return;
    const storageKey=uploadSessionStorageKey(file);
    let previous=null;
    try{previous=JSON.parse(localStorage.getItem(storageKey)||"null");}catch{}
    const uploadId=String(previous?.upload_id||"");
    if(!/^[a-f0-9]{32}$/.test(uploadId))return;
    const conversationId=activeConversation.id;
    try{
      const cancelled=await fetch(CHAT_UPLOADS_URL+"/"+uploadId+"/cancel",{
        method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
        targetAddressSpace:"loopback",
        body:JSON.stringify({conversation_id:conversationId})
      });
      if(cancelled.status===409){
        const status=await fetch(CHAT_UPLOADS_URL+"/"+uploadId+"?conversation_id="+encodeURIComponent(conversationId),{
          method:"GET",mode:"cors",credentials:"omit",cache:"no-store",
          headers:{"X-IAlocal-Client":"web-v1"},targetAddressSpace:"loopback"
        });
        if(status.ok){
          const result=await status.json();
          if(result.status==="completed"&&result.attachment?.attachment_id){
            await fetch(CHAT_ATTACHMENTS_DELETE_URL,{
              method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
              headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
              targetAddressSpace:"loopback",
              body:JSON.stringify({conversation_id:conversationId,attachment_ids:[result.attachment.attachment_id]})
            });
          }
        }
      }
    }catch{}
    try{localStorage.removeItem(storageKey);}catch{}
  }
  async function uploadChunkSha256(buffer){
    const digest=await crypto.subtle.digest("SHA-256",buffer);
    return Array.from(new Uint8Array(digest),byte=>byte.toString(16).padStart(2,"0")).join("");
  }
  async function createBinaryUploadSession(file,conversationId,storageKey){
    const response=await fetch(CHAT_UPLOAD_INIT_URL,{
      method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
      headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
      targetAddressSpace:"loopback",signal:generationController?.signal,
      body:JSON.stringify({conversation_id:conversationId,filename:file.name,size_bytes:file.size})
    });
    const session=await readUploadJson(response);
    try{localStorage.setItem(storageKey,JSON.stringify({upload_id:session.upload_id}));}catch{}
    return session;
  }
  async function uploadSessionMatchesFile(session,file,conversationId){
    const received=Array.isArray(session.received_chunks)?session.received_chunks:[];
    const hashes=session.received_chunk_hashes&&typeof session.received_chunk_hashes==="object"
      ?session.received_chunk_hashes:{};
    for(const chunkIndex of received){
      const expected=hashes[String(chunkIndex)];
      if(typeof expected!=="string"||!/^[a-f0-9]{64}$/.test(expected))return false;
      const start=chunkIndex*session.chunk_size;
      const end=Math.min(file.size,start+session.chunk_size);
      if(start<0||end<=start||end>file.size)return false;
      const buffer=await file.slice(start,end).arrayBuffer();
      if(await uploadChunkSha256(buffer)!==expected)return false;
    }
    return true;
  }
  async function restartMismatchedUploadSession(session,file,conversationId,storageKey){
    if(session.status==="uploading"){
      const response=await fetch(CHAT_UPLOADS_URL+"/"+session.upload_id+"/cancel",{
        method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
        targetAddressSpace:"loopback",body:JSON.stringify({conversation_id:conversationId})
      });
      await readUploadJson(response);
    }else if(session.status==="finalizing"){
      const response=await fetch(CHAT_UPLOADS_URL+"/"+session.upload_id+"/complete",{
        method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
        targetAddressSpace:"loopback",body:JSON.stringify({conversation_id:conversationId})
      });
      const finalized=await readUploadJson(response);
      const id=finalized.attachment?.attachment_id;
      if(id&&!activeConversation.attachments.some(item=>item.id===id)){
        const deleted=await fetch(CHAT_ATTACHMENTS_DELETE_URL,{
          method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
          headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
          targetAddressSpace:"loopback",
          body:JSON.stringify({conversation_id:conversationId,attachment_ids:[id]})
        });
        if(!deleted.ok)throw new Error("Não foi possível descartar o upload anterior divergente.");
      }
    }else if(session.status==="completed"&&session.attachment?.attachment_id){
      const id=session.attachment.attachment_id;
      if(!activeConversation.attachments.some(item=>item.id===id)){
        const deleted=await fetch(CHAT_ATTACHMENTS_DELETE_URL,{
          method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
          headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
          targetAddressSpace:"loopback",
          body:JSON.stringify({conversation_id:conversationId,attachment_ids:[id]})
        });
        if(!deleted.ok)throw new Error("Não foi possível descartar o upload anterior divergente.");
      }
    }
    try{localStorage.removeItem(storageKey);}catch{}
    return createBinaryUploadSession(file,conversationId,storageKey);
  }
  async function readUploadJson(response){
    let result={};try{result=await response.json();}catch{}
    if(!response.ok){
      const errors={
        file_too_large:"O arquivo excede o limite de 100 MiB.",
        conversation_storage_limit_reached:"A conversa atingiu o limite de armazenamento de 250 MiB.",
        conversation_attachment_limit_reached:"Esta conversa já atingiu o limite de 10 anexos.",
        insufficient_storage:"O volume de armazenamento não tem espaço livre suficiente para iniciar este upload.",
        invalid_upload_chunk_size:"O fragmento enviado tem tamanho inválido.",
        chunk_checksum_mismatch:"A integridade de um fragmento falhou. Tente enviar novamente.",
        upload_chunk_integrity_mismatch:"Um fragmento armazenado não passou na verificação de integridade.",
        invalid_text_encoding:"O arquivo precisa usar codificação UTF-8.",
        invalid_office_container:"O arquivo DOCX/XLSX não contém um pacote Office ZIP válido.",
        binary_content_not_supported:"Este caminho aceita somente arquivos textuais UTF-8 ou documentos Office suportados.",
        file_type_not_allowed:"Este formato ainda não está habilitado para anexos.",
        upload_expired:"A sessão de upload expirou. Selecione o arquivo novamente.",
        upload_not_found:"A sessão de upload não foi encontrada para esta conversa."
      };
      throw new Error(errors[result.error]||result.error||("HTTP "+response.status));
    }
    return result;
  }
  async function uploadStagedAttachments(files){
    if(!files.length)return [];
    if(!binaryUploadReady)return uploadStagedAttachmentsLegacy(files);
    const uploaded=[];
    const conversationId=activeConversation.id;
    for(const file of files){
      const storageKey=uploadSessionStorageKey(file);
      let session=null;
      try{
        const previous=JSON.parse(localStorage.getItem(storageKey)||"null");
        if(previous&&/^[a-f0-9]{32}$/.test(String(previous.upload_id||""))){
          const statusUrl=CHAT_UPLOADS_URL+"/"+previous.upload_id+"?conversation_id="+encodeURIComponent(conversationId);
          const previousResponse=await fetch(statusUrl,{
            method:"GET",mode:"cors",credentials:"omit",cache:"no-store",
            headers:{"X-IAlocal-Client":"web-v1"},targetAddressSpace:"loopback",
            signal:generationController?.signal
          });
          if(previousResponse.ok)session=await previousResponse.json();
          else localStorage.removeItem(storageKey);
        }
      }catch(error){
        if(error.name==="AbortError")throw error;
        session=null;
      }
      if(!session)session=await createBinaryUploadSession(file,conversationId,storageKey);
      if(!session.upload_id||!Number.isInteger(session.chunk_size)||!Number.isInteger(session.total_chunks)){
        throw new Error("O Agent retornou um manifesto de upload inválido.");
      }
      if(!await uploadSessionMatchesFile(session,file,conversationId)){
        setNotice("O arquivo selecionado difere do upload anterior. Reiniciando a sessão para preservar a integridade…");
        session=await restartMismatchedUploadSession(session,file,conversationId,storageKey);
        if(!session.upload_id||!Number.isInteger(session.chunk_size)||!Number.isInteger(session.total_chunks)){
          throw new Error("O Agent não conseguiu reiniciar a sessão de upload.");
        }
      }
      if(session.status==="completed"&&session.attachment){
        uploaded.push({
          id:session.attachment.attachment_id,filename:session.attachment.original_name,
          sizeBytes:session.attachment.size_bytes,sha256:session.attachment.sha256,
          expiresAt:session.attachment.expires_at
        });
        continue;
      }
      const missing=Array.isArray(session.missing_chunks)
        ?session.missing_chunks.slice()
        :Array.from({length:session.total_chunks},(_,index)=>index);
      let completedBytes=Number(session.received_bytes)||0;
      const pending=missing.slice();
      let next=0,workerFailure=null;
      async function transferWorker(){
        while(next<pending.length&&!workerFailure){
          const chunkIndex=pending[next++];
          const start=chunkIndex*session.chunk_size;
          const end=Math.min(file.size,start+session.chunk_size);
          const buffer=await file.slice(start,end).arrayBuffer();
          const checksum=await uploadChunkSha256(buffer);
          const chunkUrl=CHAT_UPLOADS_URL+"/"+session.upload_id+"/chunks/"+chunkIndex+
            "?conversation_id="+encodeURIComponent(conversationId);
          const response=await fetch(chunkUrl,{
            method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
            headers:{
              "X-IAlocal-Client":"web-v1",
              "Content-Type":"application/octet-stream",
              "X-IAlocal-Chunk-SHA256":checksum
            },
            targetAddressSpace:"loopback",signal:generationController?.signal,body:buffer
          });
          const result=await readUploadJson(response);
          completedBytes=Math.min(file.size,completedBytes+(end-start));
          const percent=Math.min(100,completedBytes/file.size*100);
          setNotice("Enviando "+file.name+" · "+percent.toFixed(1)+"% · "+
            (completedBytes/1024/1024).toFixed(1)+" / "+(file.size/1024/1024).toFixed(1)+" MiB");
          updateCognitiveProgress("Upload binário",file.name+" · "+percent.toFixed(1)+"% transferido.");
        }
      }
      const workers=Array.from({length:Math.min(2,pending.length)},async()=>{
        try{await transferWorker();}catch(error){workerFailure=workerFailure||error;}
      });
      await Promise.all(workers);
      if(workerFailure)throw workerFailure;
      setNotice("Verificando integridade e finalizando "+file.name+"…");
      const completeResponse=await fetch(CHAT_UPLOADS_URL+"/"+session.upload_id+"/complete",{
        method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
        targetAddressSpace:"loopback",signal:generationController?.signal,
        body:JSON.stringify({conversation_id:conversationId})
      });
      const completed=await readUploadJson(completeResponse);
      if(!completed.attachment)throw new Error("O Agent não confirmou a publicação do anexo.");
      uploaded.push({
        id:completed.attachment.attachment_id,filename:completed.attachment.original_name,
        sizeBytes:completed.attachment.size_bytes,sha256:completed.attachment.sha256,
        expiresAt:completed.attachment.expires_at
      });
    }
    for(const file of files){
      try{localStorage.removeItem(uploadSessionStorageKey(file));}catch{}
    }
    return uploaded;
  }
  async function removeStoredAttachment(attachmentId){
    if(busy)return;
    const existing=activeConversation.attachments.find(item=>item.id===attachmentId);
    if(!existing)return;
    try{
      const response=await fetch(CHAT_ATTACHMENTS_DELETE_URL,{
        method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
        targetAddressSpace:"loopback",
        body:JSON.stringify({conversation_id:activeConversation.id,attachment_ids:[attachmentId]})
      });
      let result={};try{result=await response.json();}catch{}
      if(!response.ok)throw new Error(result.error||("HTTP "+response.status));
      activeConversation.attachments=activeConversation.attachments.filter(item=>item.id!==attachmentId);
      saveChatState(state);renderChatAttachments();updateSendState();
      setNotice("Anexo removido desta conversa e do armazenamento local.");
    }catch(error){
      setNotice("Não foi possível remover o anexo: "+(error.message||"erro de conexão")+". Ele continua vinculado à conversa.");
    }
  }
  async function forgetConversationContext(conversation){
    try{
      const response=await fetch(CHAT_CONTEXT_FORGET_URL,{
        method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
        targetAddressSpace:"loopback",
        body:JSON.stringify({conversation_id:conversation.id})
      });
      const result=await response.json().catch(()=>null);
      if(!response.ok||result?.success!==true)throw new Error(result?.error||("HTTP "+response.status));
      return true;
    }catch(error){
      console.warn("IAlocal: não foi possível apagar a memória contextual desta conversa.",error);
      return false;
    }
  }
  async function deleteConversationAttachments(conversation){
    const references=getChatConversationAttachmentReferences(conversation);
    if(!references.length)return true;
    try{
      const response=await fetch(CHAT_ATTACHMENTS_DELETE_URL,{
        method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
        targetAddressSpace:"loopback",
        body:JSON.stringify({conversation_id:conversation.id,attachment_ids:references.map(item=>item.id)})
      });
      const result=await response.json().catch(()=>null);
      if(!response.ok)throw new Error(result?.error||"HTTP "+response.status);
      const confirmedIds=new Set([
        ...(Array.isArray(result?.deleted_attachment_ids)?result.deleted_attachment_ids:[]),
        ...(Array.isArray(result?.already_absent_attachment_ids)?result.already_absent_attachment_ids:[])
      ]);
      if(!references.every(item=>confirmedIds.has(item.id))){
        throw new Error("Resposta do Agent não confirmou a exclusão de todos os anexos.");
      }
      return true;
    }catch(error){
      console.warn("IAlocal: não foi possível confirmar a exclusão dos anexos da conversa.",error);
      return false;
    }
  }
  function updateConversationHeading(){
    const heading=$("pageHeading");
    if(heading)heading.textContent=activeConversation.title||"Nova conversa";
    const description=$("pageDescription");
    if(description)description.textContent="Conversa local · histórico salvo neste navegador.";
    document.title="IAlocal — "+(activeConversation.title||"Nova conversa");
  }
  function saveChatState(currentState){
    const firstUser=currentState.messages.find(item=>item.role==="user");
    activeConversation.model=currentState.model||"";
    activeConversation.messages=currentState.messages.slice(-40);
    activeConversation.attachments=normalizeChatAttachmentReferences(activeConversation.attachments);
    activeConversation.imageEditReference=window.IAlocalChatImageGeneration?.normalizeImageEditSource(pinnedChatImageReference)||null;
    if(firstUser&&(!activeConversation.title||activeConversation.title==="Nova conversa"))activeConversation.title=deriveChatTitle(firstUser.content);
    else if(!firstUser)activeConversation.title="Nova conversa";
    activeConversation.updatedAt=Date.now();
    chatHistory.model=activeConversation.model;
    chatHistory.conversations=chatHistory.conversations.filter(item=>item.id!==activeConversation.id);
    if(activeConversation.messages.length)chatHistory.conversations.push(activeConversation);
    saveChatHistory(chatHistory,activeConversation.id);
    if(historyCount)historyCount.textContent=String(chatHistory.conversations.length);
    updateConversationHeading();
    if(historyView&&!historyView.hidden)renderChatHistory();
  }
  function showConversationView(){
    if(historyView)historyView.hidden=true;
    if(chatPanel)chatPanel.hidden=false;
    if(chatInfo)chatInfo.hidden=false;
    if(notice)notice.hidden=false;
    if(historyButton){historyButton.setAttribute("aria-pressed","false");historyButton.classList.remove("is-active");}
    updateConversationHeading();
  }
  function showHistoryView(){
    if(busy)return;
    stopSpeech();
    saveChatState(state);
    renderChatHistory();
    if(historyView)historyView.hidden=false;
    if(chatPanel)chatPanel.hidden=true;
    if(chatInfo)chatInfo.hidden=true;
    if(notice)notice.hidden=true;
    if(historyButton){historyButton.setAttribute("aria-pressed","true");historyButton.classList.add("is-active");}
    const heading=$("pageHeading");
    if(heading)heading.textContent="Histórico de conversas";
    const description=$("pageDescription");
    if(description)description.textContent="Retome uma conversa anterior ou remova registros que não precisa mais.";
    document.title="IAlocal — Histórico";
  }
  function formatHistoryDate(timestamp){
    try{return new Intl.DateTimeFormat("pt-BR",{dateStyle:"short",timeStyle:"short"}).format(new Date(timestamp));}
    catch{return new Date(timestamp).toLocaleString("pt-BR");}
  }
  function renderChatHistory(){
    if(!historyList)return;
    const query=String(historySearch?.value||"").trim().toLocaleLowerCase("pt-BR");
    const ordered=chatHistory.conversations.slice().sort((a,b)=>b.updatedAt-a.updatedAt);
    if(historyCount)historyCount.textContent=String(ordered.length);
    historyList.replaceChildren();
    const visible=ordered.filter(item=>!query||(item.title+" "+item.messages.filter(message=>message.role==="user").slice(-5).map(message=>message.content.slice(0,500)).join(" ")).toLocaleLowerCase("pt-BR").includes(query));
    if(!visible.length){
      const empty=document.createElement("div");
      empty.className="chat-history-empty";
      empty.textContent=ordered.length?"Nenhuma conversa corresponde à busca.":"Suas conversas aparecerão aqui depois da primeira mensagem.";
      historyList.appendChild(empty);
      return;
    }
    visible.forEach(conversation=>{
      const row=document.createElement("article");
      row.className="chat-history-entry"+(conversation.id===activeConversation.id?" is-current":"");
      const open=document.createElement("button");
      open.type="button";
      open.className="chat-history-open";
      open.addEventListener("click",()=>openConversation(conversation.id));
      const title=document.createElement("strong");
      title.className="chat-history-title";
      title.textContent=conversation.title;
      const lastUser=conversation.messages.slice().reverse().find(message=>message.role==="user");
      const preview=document.createElement("span");
      preview.className="chat-history-preview";
      preview.textContent=lastUser?truncateChatTitle(lastUser.content.replace(/\s+/g," ").trim(),140):"Conversa sem mensagem";
      const meta=document.createElement("span");
      meta.className="chat-history-meta";
      meta.textContent=formatHistoryDate(conversation.updatedAt)+" · "+conversation.messages.length+" mensagens"+(conversation.model?" · "+conversation.model:"");
      open.append(title,preview,meta);
      const remove=document.createElement("button");
      remove.type="button";
      remove.className="chat-history-delete";
      remove.textContent="×";
      remove.setAttribute("aria-label","Excluir conversa "+conversation.title);
      remove.title="Excluir conversa";
      remove.addEventListener("click",async event=>{
        event.stopPropagation();
        if(busy||remove.disabled||!window.confirm("Excluir a conversa “"+conversation.title+"”? Esta ação não pode ser desfeita."))return;
        remove.disabled=true;
        remove.textContent="…";
        remove.setAttribute("aria-label","Excluindo conversa "+conversation.title);
        remove.setAttribute("aria-busy","true");
        const contextForgotten=await forgetConversationContext(conversation);
        if(!contextForgotten){
          remove.disabled=false;
          remove.textContent="×";
          remove.setAttribute("aria-label","Excluir conversa "+conversation.title);
          remove.removeAttribute("aria-busy");
          setNotice("O Agent não confirmou a exclusão da memória contextual. A conversa foi mantida no histórico para evitar deixar associações órfãs.");
          if(notice)notice.hidden=false;
          return;
        }
        const attachmentsDeleted=await deleteConversationAttachments(conversation);
        if(!attachmentsDeleted){
          remove.disabled=false;
          remove.textContent="×";
          remove.setAttribute("aria-label","Excluir conversa "+conversation.title);
          remove.removeAttribute("aria-busy");
          setNotice("O Agent não confirmou a exclusão dos anexos. A conversa foi mantida no histórico; verifique o Agent e tente novamente.");
          if(notice)notice.hidden=false;
          return;
        }
        chatHistory.conversations=chatHistory.conversations.filter(item=>item.id!==conversation.id);
        if(activeConversation.id===conversation.id){
          activeConversation=createChatConversation(select.value||state.model||"");
          pinnedChatImageReference=null;
          stagedAttachments=[];renderChatAttachments();
          state.model=activeConversation.model;
          state.messages=[];
          updateChatImageReferenceBar();
          renderMessages();
          showConversationView();
        }
        saveChatHistory(chatHistory,activeConversation.id);
        renderChatHistory();
      });
      row.append(open,remove);
      historyList.appendChild(row);
    });
  }
  function openConversation(id){
    if(busy)return;
    saveChatState(state);
    const selectedConversation=chatHistory.conversations.find(item=>item.id===id);
    if(!selectedConversation)return;
    const switchingConversation=activeConversation.id!==selectedConversation.id;
    activeConversation=selectedConversation;
    pinnedChatImageReference=window.IAlocalChatImageGeneration?.normalizeImageEditSource(activeConversation.imageEditReference)||null;
    if(switchingConversation)stagedAttachments=[];
    renderChatAttachments();
    state.model=activeConversation.model||"";
    state.messages=activeConversation.messages.slice(-40);
    if(state.model&&Array.from(select.options).some(option=>option.value===state.model))select.value=state.model;
    updateChatImageReferenceBar();
    renderMessages();
    showConversationView();
    setNotice("Conversa restaurada do histórico local.");
    input.focus();
  }
  const thinkToggle=$("chatThinkToggle");
  const thinkControl=$("chatThinkControl");
  const thinkPanel=$("chatThinkPanel");
  const thinkModeLabel=$("chatThinkModeLabel");
  const thinkModeOptions=thinkPanel?Array.from(thinkPanel.querySelectorAll("[data-think-mode]")):[];
  const chatHistoryTrigger=$("chatHistoryButton");
  if(chatHistoryTrigger)chatHistoryTrigger.addEventListener("click",showHistoryView);
  if(historySearch)historySearch.addEventListener("input",renderChatHistory);
  const thinkModeLabels={off:"Desligado",normal:"Normal",deep:"Deep",extended:"Extended"};
  const thinkModeNotices={
    off:"Think desligado. As próximas mensagens usarão respostas diretas.",
    normal:"Think Normal selecionado para as próximas mensagens.",
    deep:"Think Deep selecionado para as próximas mensagens.",
    extended:"Think Extended selecionado para as próximas mensagens. O Agent ajustará o orçamento aos limites de memória e contexto."
  };
  let thinkEnabled=Boolean(localSettings.chat_think_enabled);
  let thinkPanelOpen=false;
  function selectedThinkMode(){
    if(!thinkEnabled)return "off";
    return ["normal","deep","extended"].includes(localSettings.think_mode)
      ?localSettings.think_mode
      :"normal";
  }
  function updateThinkToggle(){
    if(!thinkToggle)return;
    const mode=selectedThinkMode();
    const label=thinkModeLabels[mode]||thinkModeLabels.off;
    thinkToggle.classList.toggle("is-active",thinkEnabled);
    thinkToggle.classList.toggle("is-menu-open",thinkPanelOpen);
    thinkToggle.setAttribute("aria-pressed",String(thinkEnabled));
    thinkToggle.setAttribute("aria-expanded",String(thinkPanelOpen));
    thinkToggle.setAttribute("aria-label","Modo Think "+label+". Abrir opções de raciocínio.");
    thinkToggle.title="Modo Think: "+label+". Clique para escolher outro nível.";
    if(thinkModeLabel)thinkModeLabel.textContent=label;
    if(thinkPanel)thinkPanel.hidden=!thinkPanelOpen;
    for(const option of thinkModeOptions){
      const active=option.dataset.thinkMode===mode;
      option.setAttribute("aria-pressed",String(active));
    }
  }
  function closeThinkPanel({restoreFocus=false}={}){
    if(!thinkPanelOpen)return;
    thinkPanelOpen=false;
    updateThinkToggle();
    if(restoreFocus)thinkToggle?.focus();
  }
  function selectThinkMode(mode){
    if(!Object.prototype.hasOwnProperty.call(thinkModeLabels,mode))return;
    if(mode==="off"){
      thinkEnabled=false;
      saveLocalPreference("chat_think_enabled",false);
    }else{
      saveLocalPreference("think_mode",mode);
      thinkEnabled=true;
      saveLocalPreference("chat_think_enabled",true);
    }
    thinkPanelOpen=false;
    updateThinkToggle();
    setNotice(thinkModeNotices[mode]);
  }
  if(thinkToggle){
    updateThinkToggle();
    thinkToggle.addEventListener("click",()=>{
      thinkPanelOpen=!thinkPanelOpen;
      updateThinkToggle();
    });
    thinkPanel?.addEventListener("click",event=>{
      const option=event.target instanceof Element
        ?event.target.closest("[data-think-mode]")
        :null;
      if(option&&thinkPanel.contains(option))selectThinkMode(option.dataset.thinkMode||"");
    });
    document.addEventListener("pointerdown",event=>{
      if(thinkPanelOpen&&thinkControl&&!thinkControl.contains(event.target))closeThinkPanel();
    });
    document.addEventListener("keydown",event=>{
      if(event.key==="Escape"&&thinkPanelOpen){
        event.preventDefault();
        closeThinkPanel({restoreFocus:true});
      }
    });
  }
  const runtimeFrame=$("runtimeFrame"),runtimeEditor=$("runtimeEditor"),runtimeOutput=$("runtimeOutput"),runtimeDock=$("chatRuntimeDock");
  const runtimeFileName=$("runtimeFileName"),runtimeFileLanguage=$("runtimeFileLanguage");
  const runtimeRunButton=$("runtimeRunButton"),runtimeStatus=$("runtimeStatus");
  const runtimeInputForm=$("runtimeInputForm"),runtimeInput=$("runtimeInput"),runtimeInputSend=$("runtimeInputSend"),runtimeStopButton=$("runtimeStopButton");
  let runtimeSessionId=null;
  const runtimePlaceholder=$("runtimePlaceholder"),runtimeFooterText=$("runtimeFooterText");
  let selectedRuntimeArtifact=null,selectedRuntimeFiles=[];
  let availableModels=[],ollamaOnline=false,agentStreamingReady=false,attachmentSupportReady=false,binaryUploadReady=false,artifactEditSupportReady=false,busy=false,modelSwitching=false,thinkingNode=null,chatModelsLoading=false,lastRustingStrataReady=null,switchingModelName="";
  const modelPicker=$("chatModelPicker"),modelPickerButton=$("chatModelPickerButton"),modelPickerPanel=$("chatModelPickerPanel");
  const modelPickerCurrent=$("chatModelPickerCurrent"),modelPickerList=$("chatModelPickerList");
  const modelPickerSearch=$("chatModelSearch"),modelPickerCount=$("chatModelPickerCount"),modelPickerEmpty=$("chatModelPickerEmpty");
  function closeModelPicker({restoreFocus=false}={}){
    if(!modelPickerPanel||modelPickerPanel.hidden)return;
    modelPickerPanel.hidden=true;
    modelPickerButton?.setAttribute("aria-expanded","false");
    if(restoreFocus)modelPickerButton?.focus();
  }
  function openModelPicker(){
    if(!modelPickerPanel||!modelPickerButton||modelPickerButton.disabled)return;
    modelPickerPanel.hidden=false;
    modelPickerButton.setAttribute("aria-expanded","true");
    if(modelPickerSearch){modelPickerSearch.value="";renderModelPicker();modelPickerSearch.focus();}
  }
  function renderModelPicker(){
    if(!modelPickerList)return;
    const query=String(modelPickerSearch?.value||"").trim().toLocaleLowerCase("pt-BR");
    const filtered=availableModels.filter(item=>(String(item.label||"")+" "+String(item.name||"")+" "+chatBackendLabel(item)).toLocaleLowerCase("pt-BR").includes(query));
    modelPickerList.replaceChildren();
    filtered.forEach(item=>{
      const selected=item.name===select.value;
      const canStartRustingStrata=item.backend==="rustingstrata"&&item.ready!==true&&
        item.server_running!==true&&item.availability_status==="Inicie na Loja";
      const option=document.createElement("button");
      option.type="button";
      option.className="chat-model-option"+(selected?" is-selected":"")+
        (item.ready?"":canStartRustingStrata?" is-startable":" is-unavailable");
      option.setAttribute("role","option");
      option.setAttribute("aria-selected",String(selected));
      option.disabled=(!item.ready&&!canStartRustingStrata)||busy||modelSwitching;
      const info=document.createElement("span");
      info.className="chat-model-option-info";
      const name=document.createElement("strong");
      name.textContent=item.label||item.name||"Modelo sem nome";
      const detail=document.createElement("small");
      const metadata=[chatBackendLabel(item),item.family,Number(item.size_bytes)>0?bytes(item.size_bytes):""].filter(Boolean);
      detail.textContent=item.backend==="agent-pack"
        ?(item.availability_detail||"Pacote de cinco especialistas")
        :item.backend==="rustingstrata"&&item.readiness_cached
          ?"Última confirmação preservada · processo ativo"
          :item.backend==="rustingstrata"&&!item.ready
            ?(item.availability_detail||metadata.join(" · ")||"Instalado, mas indisponível")
            :(metadata.length?metadata.join(" · "):(item.ready?"Disponível localmente":"Instalado, mas indisponível"));
      info.append(name,detail);
      const status=document.createElement("span");
      status.className="chat-model-option-status";
      status.textContent=switchingModelName===item.name?"Iniciando…"
        :selected&&item.ready?"Selecionado"
          :item.ready?"Disponível"
            :canStartRustingStrata?"Iniciar":(item.availability_status||"Indisponível");
      option.append(info,status);
      option.addEventListener("click",()=>{
        if(busy||modelSwitching)return;
        if(!item.ready){
          if(canStartRustingStrata)void applyChatModelSelection(item.name);
          return;
        }
        select.value=item.name;
        select.dispatchEvent(new Event("change",{bubbles:true}));
        closeModelPicker({restoreFocus:true});
      });
      modelPickerList.appendChild(option);
    });
    if(modelPickerCount)modelPickerCount.textContent=availableModels.length+" modelo(s) local(is)";
    if(modelPickerEmpty){
      modelPickerEmpty.textContent=availableModels.length?"Nenhum modelo corresponde à busca.":"Nenhum modelo local encontrado. Atualize a lista ou instale um modelo pela Loja.";
      modelPickerEmpty.hidden=filtered.length>0&&availableModels.length>0;
    }
    if(modelPickerButton)modelPickerButton.disabled=busy||modelSwitching;
    const currentModel=availableModels.find(item=>item.name===select.value);
    const currentIsSpecialized=currentModel?.backend==="llama.cpp"||currentModel?.backend==="rustingstrata"||currentModel?.backend==="agent-pack";
    if(attachmentButton)attachmentButton.disabled=busy||!ollamaOnline||!agentStreamingReady||currentIsSpecialized;
    if(attachmentInput)attachmentInput.disabled=busy||!ollamaOnline||!agentStreamingReady||currentIsSpecialized;
    if(modelPickerCurrent){
      modelPickerCurrent.textContent=currentModel
        ?(currentModel.label||currentModel.name)+" · "+chatBackendLabel(currentModel)
        :(availableModels.length?"Selecione um modelo":"Nenhum modelo disponível");
    }
  }
  if(modelPickerButton)modelPickerButton.addEventListener("click",()=>{
    if(modelPickerPanel?.hidden)openModelPicker();else closeModelPicker();
  });
  if(modelPickerSearch)modelPickerSearch.addEventListener("input",renderModelPicker);
  document.addEventListener("pointerdown",event=>{
    if(modelPickerPanel&&!modelPickerPanel.hidden&&!modelPicker?.contains(event.target))closeModelPicker();
  });
  document.addEventListener("keydown",event=>{
    if(event.key==="Escape"&&modelPickerPanel&&!modelPickerPanel.hidden){event.preventDefault();closeModelPicker({restoreFocus:true});}
  });
  let generationController=null;
  const cancelGenerationButton=document.createElement("button");
  cancelGenerationButton.type="button";
  cancelGenerationButton.className="chat-cancel";
  cancelGenerationButton.textContent="Cancelar";
  cancelGenerationButton.hidden=true;
  cancelGenerationButton.addEventListener("click",()=>{if(generationController)generationController.abort();});
  form.appendChild(cancelGenerationButton);
  function setRuntimeStatus(message,kind){
    runtimeStatus.textContent=message;
    runtimeStatus.className="runtime-status"+(kind?" is-"+kind:"");
  }
  function setRuntimeArtifact(file,files){
    selectedRuntimeArtifact=file||null;
    selectedRuntimeFiles=Array.isArray(files)?files:[];
    if(!file){
      runtimeFileName.textContent="Nenhum arquivo selecionado";
      runtimeFileLanguage.textContent="Gere um arquivo para começar";
      runtimePlaceholder.hidden=false;runtimeFrame.hidden=true;runtimeEditor.hidden=true;runtimeOutput.hidden=true;
      runtimeRunButton.disabled=true;runtimeRunButton.textContent="Executar";
      setRuntimeStatus("Aguardando arquivo");
      return;
    }
    const language=String(file.language||"").toLowerCase();
    const filename=String(file.filename||"arquivo");
    const extension=filename.split(".").pop().toLowerCase();
    runtimeFileName.textContent=filename;
    runtimeFileLanguage.textContent=language.toUpperCase()+" · "+file.content.length.toLocaleString("pt-BR")+" caracteres";
    runtimePlaceholder.hidden=true;
    runtimeFrame.hidden=true;runtimeEditor.hidden=true;runtimeOutput.hidden=true;
    runtimeRunButton.disabled=false;
    runtimeFrame.removeAttribute("srcdoc");
    if(["html","htm"].includes(extension)||["html","htm"].includes(language)){
      runtimeFrame.hidden=false;
      runtimeFrame.srcdoc=buildGeneratedPreviewDocument(file,selectedRuntimeFiles);
      runtimeRunButton.textContent="Atualizar";
      setRuntimeStatus("HTML ativo","ready");
      runtimeFooterText.textContent="HTML/CSS/JS em iframe isolado; rede externa bloqueada.";
    }else if(["py","python"].includes(extension)||["python","python3","py"].includes(language)){
      runtimeEditor.hidden=false;runtimeOutput.hidden=false;
      runtimeEditor.value=file.content;
      runtimeOutput.textContent="Clique em Executar para iniciar o Python no ambiente isolado.";
      runtimeRunButton.textContent="Executar Python";
      setRuntimeStatus("Python pronto","ready");
      runtimeFooterText.textContent="Python via systemd-run: rede privada, limites de CPU/memória e diretório temporário.";
    }else if(["js","mjs"].includes(extension)||["javascript","js","node"].includes(language)){
      runtimeFrame.hidden=false;
      runtimeFrame.srcdoc=buildJavaScriptPreviewDocument(file.content);
      runtimeRunButton.textContent="Executar novamente";
      setRuntimeStatus("JavaScript ativo","ready");
      runtimeFooterText.textContent="JavaScript executado em iframe isolado; conexões externas bloqueadas.";
    }else{
      runtimeEditor.hidden=false;runtimeEditor.value=file.content;
      runtimeOutput.hidden=false;
      runtimeOutput.textContent="Não há runtime habilitado para "+language.toUpperCase()+" neste ambiente. O código pode ser visualizado e baixado.";
      runtimeRunButton.disabled=true;runtimeRunButton.textContent="Runtime indisponível";
      setRuntimeStatus("Sem executor","error");
      runtimeFooterText.textContent="Este tipo de arquivo ainda não possui executor integrado.";
    }
    document.querySelectorAll(".chat-generated-file").forEach(card=>card.classList.toggle("is-active",card.dataset.filename===filename));
  }
  async function runSelectedArtifact(){
    if(!selectedRuntimeArtifact)return;
    const language=String(selectedRuntimeArtifact.language||"").toLowerCase();
    const filename=String(selectedRuntimeArtifact.filename||"").toLowerCase();
    const isPython=["python","python3","py"].includes(language)||filename.endsWith(".py");
    if(isPython){
      runtimeRunButton.disabled=true;runtimeRunButton.textContent="Executando…";
      runtimeSessionId=null;if(runtimeInputForm)runtimeInputForm.hidden=true;if(runtimeInput)runtimeInput.value="";
      runtimeOutput.textContent="Executando em ambiente isolado…";
      setRuntimeStatus("Executando Python");
      try{
        runtimeOutput.textContent="";
        const inspectResponse=await fetch(CHAT_EXECUTE_URL.replace("/execute","/dependencies/inspect"),{
          method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
          headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
          targetAddressSpace:"loopback",body:JSON.stringify({source:runtimeEditor.value})
        });
        const dependencies=await inspectResponse.json();
        if(!inspectResponse.ok)throw new Error(dependencies.error||"Falha ao analisar dependências.");
        if(dependencies.python&&dependencies.python.length){
          const packageNames=dependencies.python.join(", ");
          if(!window.confirm("Dependências Python ausentes:\n\n"+packageNames+"\n\nInstalar em ambiente virtual isolado do IAlocal?"))throw new Error("Instalação cancelada pelo usuário.");
          setRuntimeStatus("Instalando dependências…");
          runtimeOutput.textContent="Preparando ambiente virtual isolado…\n";
          const installResponse=await fetch(CHAT_EXECUTE_URL.replace("/execute","/dependencies/install"),{
            method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
            headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
            targetAddressSpace:"loopback",body:JSON.stringify({packages:dependencies.python,approved:true})
          });
          const installation=await installResponse.json();
          if(!installResponse.ok||!installation.success)throw new Error(installation.output||installation.error||"Falha na instalação de dependências.");
          runtimeOutput.textContent="Dependências instaladas: "+packageNames+"\n\n";
        }
        if(dependencies.system&&dependencies.system.length)runtimeOutput.textContent+="Dependências do sistema detectadas (instalação manual necessária):\n"+dependencies.system.map(item=>item.module+" → "+item.package+" ("+item.manager+")\n"+item.command).join("\n")+"\n\n";
        if(dependencies.unknown&&dependencies.unknown.length)runtimeOutput.textContent+="Dependências não classificadas; nenhuma instalação automática foi feita: "+dependencies.unknown.join(", ")+"\n\n";
        const response=await fetch(CHAT_EXECUTE_URL.replace("/execute","/execute/stream"),{
          method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
          headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
          targetAddressSpace:"loopback",
          body:JSON.stringify({language:"python",source:runtimeEditor.value,model:select.value})
        });
        if(!response.ok||!response.body){
          let failure={};try{failure=await response.json();}catch{}
          const errors={python_runtime_unavailable:"Runtime Python indisponível. Atualize o IAlocal Agent e confirme que systemd-run está instalado.",invalid_runtime_request:"Código inválido ou acima do limite permitido."};
          throw new Error(errors[failure.error]||failure.error||("HTTP "+response.status));
        }
        const reader=response.body.getReader(),decoder=new TextDecoder();
        let pending="",result=null;
        const handleEvent=event=>{
          if(event.type==="output"){
            runtimeOutput.textContent=(runtimeOutput.textContent+String(event.content||"")).slice(-24000);
            runtimeOutput.scrollTop=runtimeOutput.scrollHeight;
          }else if(event.type==="input_ready"){
            runtimeSessionId=event.session_id||null;
            if(runtimeInputForm){runtimeInputForm.hidden=!runtimeSessionId;if(runtimeSessionId){runtimeInput.disabled=false;runtimeInputSend.disabled=false;runtimeInput.focus();}}
            if(runtimeSessionId)setRuntimeStatus("Terminal interativo disponível","ready");
          }else if(event.type==="status"){
            if(event.reset_output)runtimeOutput.textContent="";
            setRuntimeStatus(event.message||"Executando Python");
          }else if(event.type==="complete"){
            result=event.result||{};
          }else if(event.type==="error"){
            throw new Error(event.error||"Falha na execução Python");
          }
        };
        while(true){
          const {value,done}=await reader.read();
          pending+=decoder.decode(value||new Uint8Array(),{stream:!done});
          const parsed=extractRuntimeEventFrames(pending,done);
          pending=parsed.remainder;
          for(const frame of parsed.frames)handleEvent(JSON.parse(frame));
          if(done)break;
        }
        if(!result)throw new Error("O agente encerrou o fluxo sem retornar o resultado final.");
        runtimeSessionId=null;if(runtimeInputForm)runtimeInputForm.hidden=true;
        if(result.source&&result.source!==runtimeEditor.value){
          runtimeEditor.value=result.source;
          selectedRuntimeArtifact={...selectedRuntimeArtifact,content:result.source};
          const fileIndex=selectedRuntimeFiles.findIndex(file=>file.filename===selectedRuntimeArtifact.filename);
          if(fileIndex>=0)selectedRuntimeFiles[fileIndex]={...selectedRuntimeFiles[fileIndex],content:result.source};
        }
        if(!runtimeOutput.textContent.trim())runtimeOutput.textContent=result.output||(result.success?"(execução concluída sem saída)":"Falha sem diagnóstico textual.");
        if(result.repair?.applied&&result.repair?.validated){
          runtimeOutput.textContent+="\n\nCorreção pontual aplicada e validada.";
        }else if(result.repair?.reason==="validation_failed"){
          runtimeOutput.textContent+="\n\nA correção candidata falhou na validação. O código original foi preservado no editor.";
        }else if(result.repair?.attempted){
          runtimeOutput.textContent+="\n\nNão foi possível aplicar uma correção pontual segura. O código original foi preservado.";
        }else if(result.repair?.reason==="execution_limit"){
          runtimeOutput.textContent+="\n\nA autocorreção foi ignorada porque a execução atingiu um limite de segurança.";
        }
        setRuntimeStatus(result.success?"Execução concluída":result.execution_limit==="cpu"?"Interrompido · limite de CPU":result.execution_limit==="output_limit"?"Interrompido · limite de saída":result.execution_limit==="wall_time"||result.timed_out?"Interrompido · tempo máximo":"Código retornou erro · saída "+String(result.exit_code??"desconhecida"),result.success?"ready":"error");
      }catch(error){
        runtimeSessionId=null;if(runtimeInputForm)runtimeInputForm.hidden=true;
        runtimeOutput.textContent=error.message||"Falha ao executar Python.";
        setRuntimeStatus("Falha na execução","error");
      }finally{
        runtimeSessionId=null;if(runtimeInputForm)runtimeInputForm.hidden=true;
        runtimeRunButton.disabled=false;runtimeRunButton.textContent="Executar novamente";
      }
      return;
    }
    if(runtimeFrame&&selectedRuntimeArtifact){
      if(filename.endsWith(".html")||filename.endsWith(".htm")){
        runtimeFrame.srcdoc=buildGeneratedPreviewDocument(selectedRuntimeArtifact,selectedRuntimeFiles);
      }else if(filename.endsWith(".js")||language==="javascript"){
        runtimeFrame.srcdoc=buildJavaScriptPreviewDocument(selectedRuntimeArtifact.content);
      }
    }
  }
  const runtimeCloseButton=$("runtimeCloseButton");
  function closeRuntimeDock(){
    if(runtimeSessionId&&runtimeStopButton)runtimeStopButton.click();
    if(runtimeFrame){runtimeFrame.srcdoc="";runtimeFrame.removeAttribute("srcdoc");}
    if(runtimeInputForm)runtimeInputForm.hidden=true;
    if(runtimeOutput){runtimeOutput.textContent="";runtimeOutput.hidden=true;}
    if(runtimeEditor){runtimeEditor.value="";runtimeEditor.hidden=true;}
    if(runtimeFrame)runtimeFrame.hidden=true;
    selectedRuntimeArtifact=null;selectedRuntimeFiles=[];
    document.querySelectorAll(".chat-generated-file.is-active").forEach(card=>card.classList.remove("is-active"));
    if(runtimePlaceholder)runtimePlaceholder.hidden=false;
    if(runtimeRunButton){runtimeRunButton.disabled=true;runtimeRunButton.textContent="Executar";}
    if(runtimeFileName)runtimeFileName.textContent="Nenhum arquivo selecionado";
    if(runtimeFileLanguage)runtimeFileLanguage.textContent="Selecione um arquivo para abrir";
    if(runtimeFooterText)runtimeFooterText.textContent="Selecione um arquivo gerado para iniciar a visualização.";
    setRuntimeStatus("Aguardando arquivo");
    if(runtimeDock)runtimeDock.hidden=true;
  }
  runtimeCloseButton?.addEventListener("click",closeRuntimeDock);
  window.addEventListener("ialocal:select-artifact",event=>{
    const detail=event.detail||{};
    if(!detail.file)return;
    if(runtimeDock)runtimeDock.hidden=false;
    setRuntimeArtifact(detail.file,detail.files);
  });
  window.addEventListener("message",event=>{
    if(!runtimeFrame||event.source!==runtimeFrame.contentWindow||!event.data||event.data.type!=="ialocal-runtime-console")return;
    const line=(event.data.kind==="error"?"ERRO: ":"")+String(event.data.text||"");
    runtimeOutput.hidden=false;
    runtimeOutput.textContent=(runtimeOutput.textContent+"\n"+line).trim().slice(-24000);
  });
  runtimeRunButton?.addEventListener("click",runSelectedArtifact);
  runtimeInputForm?.addEventListener("submit",async event=>{
    event.preventDefault();
    if(!runtimeSessionId||!runtimeInput)return;
    const sessionId=runtimeSessionId,value=runtimeInput.value;
    runtimeInput.disabled=true;runtimeInputSend.disabled=true;
    try{
      const response=await fetch(CHAT_EXECUTE_URL.replace("/execute","/input"),{
        method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
        targetAddressSpace:"loopback",body:JSON.stringify({session_id:sessionId,input:value})
      });
      const data=await response.json();
      if(!response.ok||!data.success)throw new Error(data.error||"A sessão não aceita mais entradas.");
      runtimeOutput.textContent+="\n"+value+"\n";runtimeOutput.scrollTop=runtimeOutput.scrollHeight;runtimeInput.value="";
    }catch(error){setRuntimeStatus(error.message||"Falha ao enviar entrada","error");}
    finally{if(runtimeSessionId===sessionId){runtimeInput.disabled=false;runtimeInputSend.disabled=false;runtimeInput.focus();}}
  });
  runtimeStopButton?.addEventListener("click",async()=>{
    if(!runtimeSessionId)return;
    const sessionId=runtimeSessionId;runtimeStopButton.disabled=true;
    try{
      const response=await fetch(CHAT_EXECUTE_URL.replace("/execute","/stop"),{
        method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
        targetAddressSpace:"loopback",body:JSON.stringify({session_id:sessionId})
      });
      const data=await response.json();
      if(!response.ok||!data.success)throw new Error(data.error||"Não foi possível encerrar a sessão.");
      setRuntimeStatus("Encerrando execução…");
    }catch(error){setRuntimeStatus(error.message||"Falha ao encerrar","error");}
    finally{runtimeStopButton.disabled=false;}
  });
  const markdownRenderer=createChatMarkdownRenderer();
  let cognitiveEvents=[],cognitivePanel=null,cognitiveCurrent="";
  function renderCognitivePanel(){
    if(!cognitivePanel)return;
    const list=cognitivePanel.querySelector(".chat-cognitive-steps");
    list.replaceChildren();
    cognitiveEvents.slice(-12).forEach(step=>{
      const item=document.createElement("li");item.className="chat-cognitive-step is-"+step.kind;
      const label=document.createElement("strong");label.textContent=step.label;item.appendChild(label);
      if(step.detail){const detail=document.createElement("span");detail.textContent=step.detail;item.appendChild(detail);}
      list.appendChild(item);
    });
    const latest=cognitiveEvents[cognitiveEvents.length-1],state=cognitivePanel.querySelector(".chat-cognitive-state");
    if(state&&latest)state.textContent=latest.kind==="done"?"Concluído":latest.kind==="error"?"Interrompido":"Em andamento";
  }
  function beginCognitivePanel(){
    cognitiveEvents=[];cognitiveCurrent="";
    const article=document.createElement("article");article.className="chat-cognitive-panel";
    const details=document.createElement("details");details.open=true;
    const summary=document.createElement("summary");
    const heading=document.createElement("span");heading.className="chat-cognitive-heading";heading.textContent="Atividade do modelo";
    const state=document.createElement("span");state.className="chat-cognitive-state";state.textContent="Iniciando";
    summary.append(heading,state);
    const list=document.createElement("ol");list.className="chat-cognitive-steps";
    const metrics=document.createElement("div");metrics.className="chat-generation-metrics";metrics.hidden=true;
    const rateMetric=document.createElement("div");rateMetric.className="chat-generation-metric";
    const rateLabel=document.createElement("span");rateLabel.textContent="Tokens por segundo";
    const rateValue=document.createElement("strong");rateValue.className="chat-generation-token-rate";rateValue.textContent="Calculando…";
    rateMetric.append(rateLabel,rateValue);
    metrics.append(rateMetric);
    details.append(summary,list,metrics);article.appendChild(details);messagesNode.appendChild(article);cognitivePanel=article;
    scrollChatToLatest();
    setCognitiveStatus("Preparando solicitação","Validando a mensagem e selecionando o modelo local.","active");
  }
  function setCognitiveStatus(label,detail="",kind="active"){
    if(!cognitivePanel)return;
    const key=label+"|"+detail;if(key===cognitiveCurrent&&kind==="active")return;
    cognitiveCurrent=key;cognitiveEvents.push({label,detail,kind});cognitiveEvents=cognitiveEvents.slice(-12);
    renderCognitivePanel();scrollChatToLatest();
  }
  function updateCognitiveMetrics(event){
    if(!cognitivePanel||!event||typeof event!=="object")return;
    const panel=cognitivePanel.querySelector(".chat-generation-metrics");
    const rateValue=panel?.querySelector(".chat-generation-token-rate");
    if(!panel||!rateValue)return;
    const confirmedRate=Number(event.observed_output_tokens_per_second);
    const estimatedRate=Number(event.estimated_output_tokens_per_second);
    const hasConfirmedRate=event.phase==="complete"&&Number.isFinite(confirmedRate)&&confirmedRate>0;
    const hasEstimatedRate=Number.isFinite(estimatedRate)&&estimatedRate>0;
    if(hasConfirmedRate)rateValue.textContent=confirmedRate.toLocaleString("pt-BR",{maximumFractionDigits:1})+" tokens/s";
    else if(hasEstimatedRate)rateValue.textContent="~"+estimatedRate.toLocaleString("pt-BR",{maximumFractionDigits:1})+" tokens/s";
    else rateValue.textContent=event.phase==="complete"?"Não informado":"Calculando…";
    panel.dataset.state=hasConfirmedRate?"confirmed":"estimated";
    panel.hidden=false;
  }
  function updateCognitiveProgress(label,detail=""){
    if(!cognitivePanel)return;
    const last=cognitiveEvents[cognitiveEvents.length-1];
    if(last&&last.label===label&&last.kind==="active"){
      last.detail=detail;
      cognitiveCurrent=label+"|"+detail;
      const list=cognitivePanel.querySelector(".chat-cognitive-steps");
      const item=list&&list.lastElementChild;
      if(item){
        let detailNode=item.querySelector("span");
        if(!detailNode){detailNode=document.createElement("span");item.appendChild(detailNode);}
        detailNode.textContent=detail;
      }
      return;
    }
    setCognitiveStatus(label,detail,"active");
  }
  function finishCognitivePanel(label,detail="",kind="done"){
    setCognitiveStatus(label,detail,kind);
    if(cognitivePanel){const details=cognitivePanel.querySelector("details");if(details)details.open=false;}
  }
  function setNotice(message){notice.textContent=message||"";}

  function imageReferenceAvailable(){
    const api=window.IAlocalChatImageGeneration;
    return api?.normalizeImageEditSource(pinnedChatImageReference)||
      api?.getImageEditSource(state.messages)||null;
  }
  function updateChatImageReferenceBar(){
    if(!imageReferenceBar)return;
    const reference=window.IAlocalChatImageGeneration?.normalizeImageEditSource(pinnedChatImageReference);
    imageReferenceBar.hidden=!reference;
    if(imageReferenceLabel&&reference){
      imageReferenceLabel.textContent="Referência ativa · "+reference.filename;
      imageReferenceLabel.title="O próximo pedido de edição usará exatamente este arquivo como imagem-base.";
    }
    if(input)input.placeholder=reference
      ?"Descreva o que deseja alterar nesta imagem…"
      :"Escreva sua mensagem…";
    if(imageEditStrengthSelect)imageEditStrengthSelect.disabled=busy||!imageReferenceAvailable();
  }
  function setChatImageEditReference(image,modelHint=""){
    const reference=window.IAlocalChatImageGeneration?.normalizeImageEditSource(image,modelHint);
    if(!reference)return;
    pinnedChatImageReference=reference;
    activeConversation.imageEditReference=reference;
    saveChatState(state);
    updateChatImageReferenceBar();
    renderMessages();
    setNotice("Imagem selecionada como referência. O próximo pedido usará esta cena como base.");
    updateSendState();
    input.focus();
  }
  function clearChatImageEditReference(){
    pinnedChatImageReference=null;
    activeConversation.imageEditReference=null;
    saveChatState(state);
    updateChatImageReferenceBar();
    renderMessages();
    setNotice("Seleção fixa removida. A imagem mais recente da conversa poderá ser usada automaticamente.");
    updateSendState();
    input.focus();
  }
  function isImageGenerationRequest(value,messages=state.messages){
    return window.IAlocalChatImageGeneration?.isGenerationRequest(value,messages,pinnedChatImageReference)===true;
  }
  function getImageEditSource(value,messages=state.messages){
    const api=window.IAlocalChatImageGeneration;
    return api?.isImageEditRequest(value,messages,pinnedChatImageReference)===true
      ?api.getImageEditSource(messages,pinnedChatImageReference):null;
  }
  function imageModelSelection(){
    return window.IAlocalChatImageGeneration?.resolveModelSelection(imageModelSelect?.value||"auto",availableImageModels)||null;
  }
  function getImageEditModelHint(reference,messages=state.messages){
    const key=imageReferenceKey(reference);
    if(!key)return "";
    const api=window.IAlocalChatImageGeneration;
    if(!api)return "";
    for(let index=messages.length-1;index>=0;index--){
      const message=messages[index];
      if(!message||message.role!=="assistant"||!message.image)continue;
      const candidate=api.normalizeImageEditSource(message.image,message.model||"");
      if(candidate&&imageReferenceKey(candidate)===key){
        return typeof message.image.model==="string"?message.image.model.trim():"";
      }
    }
    return "";
  }
  function imageReferenceKey(image){
    return [image.filename,image.subfolder||"",image.type||"output"].join("|");
  }
  async function imageJsonRequest(path,options={}){
    const response=await fetch(CHAT_IMAGE_BASE_URL+path,{
      ...options,mode:"cors",credentials:"omit",cache:"no-store",targetAddressSpace:"loopback",
      headers:{"X-IAlocal-Client":"web-v1",...(options.body?{"Content-Type":"application/json"}:{}),...(options.headers||{})}
    });
    let payload={};
    try{payload=await response.json();}catch{}
    if(!response.ok){
      const errors={
        comfyui_unavailable:"O ComfyUI local não está respondendo. Inicie o executor em 127.0.0.1:8188.",
        comfyui_invalid_url:"O endereço configurado para o ComfyUI não passou pela validação local.",
        checkpoint_not_available:"O modelo escolhido não está carregado no ComfyUI. Atualize a lista ou conecte o modelo pelo Estúdio.",
        invalid_checkpoint:"O checkpoint selecionado não é válido.",
        invalid_image_model_type:"O tipo de modelo de imagem não é compatível com este fluxo.",
        comfyui_generation_failed:"O ComfyUI não conseguiu concluir a geração. Verifique o workflow e os logs locais.",
        invalid_image_edit_source:"A imagem de referência não está mais disponível ou não passou pela validação local.",
        image_edit_source_unavailable:"O executor que gerou a imagem-base não está disponível para recuperar a referência.",
        invalid_image_edit_strength:"A intensidade da edição está fora do intervalo permitido.",
        invalid_image_edit_dimensions:"A referência precisa ter largura e altura entre 256 e 1536 pixels, em múltiplos de 64, para este modelo.",
        invalid_image_edit_mask:"A máscara de edição não é um PNG válido ou excede o limite permitido.",
        invalid_image_edit_mask_dimensions:"A máscara precisa ter exatamente as mesmas dimensões da imagem-base.",
        comfyui_invalid_response:"O ComfyUI retornou uma resposta inválida.",
        comfyui_invalid_image_response:"O arquivo retornado não é uma imagem PNG, JPEG ou WebP válida.",
        comfyui_installation_not_found:"Não encontramos uma instalação local do ComfyUI. Instale o executor e abra o Estúdio para configurá-lo.",
        comfyui_configured_path_invalid:"O caminho configurado para o ComfyUI não existe ou não contém main.py.",
        comfyui_python_torch_missing:"O ambiente Python encontrado não possui PyTorch funcional. O IAlocal não vai alterar esse ambiente automaticamente.",
        comfyui_python_not_found:"A instalação do ComfyUI foi encontrada, mas seu interpretador Python não foi localizado.",
        comfyui_required_cli_flags_missing:"Esta versão do ComfyUI não oferece as opções de inicialização necessárias para manter o serviço em loopback.",
        systemd_user_unavailable:"O systemd do usuário não está disponível nesta sessão.",
        comfyui_service_unit_conflict:"Já existe uma unidade ialocal-comfyui.service que não foi criada pelo IAlocal. Ela não será sobrescrita."
      };
      throw new Error(errors[payload.error]||payload.error||("Falha no executor de imagens (HTTP "+response.status+")."));
    }
    return payload;
  }
  async function loadChatImageUrl(image){
    const reference=window.IAlocalChatImageGeneration?.normalizeImageReference(image);
    if(!reference)throw new Error("A referência da imagem gerada não passou pela validação.");
    const key=imageReferenceKey(reference);
    if(chatImageObjectUrls.has(key))return chatImageObjectUrls.get(key);
    if(chatImagePendingLoads.has(key))return chatImagePendingLoads.get(key);
    const pending=(async()=>{
      const query=new URLSearchParams({filename:reference.filename,subfolder:reference.subfolder,type:"output"});
      const response=await fetch(CHAT_IMAGE_BASE_URL+"/view?"+query.toString(),{
        method:"GET",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1"},targetAddressSpace:"loopback"
      });
      if(!response.ok)throw new Error("O arquivo não está mais disponível no ComfyUI.");
      const blob=await response.blob();
      if(!window.IAlocalChatImageGeneration.isSupportedImageMime(blob.type)||!blob.size||blob.size>20*1024*1024){
        throw new Error("A resposta do executor não é uma imagem permitida ou excede 20 MiB.");
      }
      const url=URL.createObjectURL(blob);
      chatImageObjectUrls.set(key,url);
      return url;
    })();
    chatImagePendingLoads.set(key,pending);
    try{return await pending;}finally{chatImagePendingLoads.delete(key);}
  }
  function renderGeneratedChatImage(target,image,modelHint=""){
    const figure=document.createElement("figure");
    figure.className="chat-generated-image";
    const preview=document.createElement("img");
    preview.alt="Imagem gerada localmente pelo IAlocal";
    preview.loading="lazy";
    preview.decoding="async";
    const status=document.createElement("span");
    status.className="chat-generated-image-status";
    status.textContent="Carregando imagem salva no executor local…";
    const actions=document.createElement("div");
    actions.className="chat-generated-image-actions";
    const reference=window.IAlocalChatImageGeneration?.normalizeImageEditSource(image,modelHint);
    if(reference){
      const isActive=Boolean(
        window.IAlocalChatImageGeneration.normalizeImageEditSource(pinnedChatImageReference)&&
        imageReferenceKey(reference)===imageReferenceKey(pinnedChatImageReference)
      );
      const edit=document.createElement("button");
      edit.type="button";
      edit.className="chat-image-edit-reference";
      edit.textContent=isActive?"Referência ativa":"Editar esta imagem";
      edit.setAttribute("aria-pressed",String(isActive));
      edit.setAttribute("aria-label",(isActive?"Referência visual ativa: ":"Selecionar como referência para edição: ")+reference.filename);
      edit.addEventListener("click",()=>setChatImageEditReference(image,modelHint));
      actions.appendChild(edit);
    }
    const download=document.createElement("a");
    download.className="chat-image-download";
    download.textContent="Baixar imagem";
    download.download=String(image.filename||"imagem-gerada.png").replace(/[^A-Za-z0-9._-]/g,"_");
    download.hidden=true;
    const studio=document.createElement("a");
    studio.className="chat-image-studio-action";
    studio.href="image-studio.html";
    studio.textContent="Abrir Estúdio";
    actions.append(download,studio);
    figure.append(preview,status,actions);
    target.appendChild(figure);
    loadChatImageUrl(image).then(url=>{
      preview.src=url;
      download.href=url;
      download.hidden=false;
      status.remove();
    }).catch(error=>{
      status.textContent=(error.message||"Imagem indisponível.")+" Verifique se a saída ainda existe no executor local.";
      status.dataset.state="error";
    });
  }
  async function refreshImageModels(){
    if(!imageModelSelect)return;
    imageModelSelect.disabled=true;
    const choices=[];
    const diagnostics=[];
    imageBackendAvailable=false;
    imageCppBackendAvailable=false;
    imageRuntimeCanStart=false;
    imageCppRuntimeCanStart=false;
    imageCppRuntimeCanBuild=false;
    try{
      const runtime=await imageJsonRequest("/runtime");
      imageRuntimeCanStart=runtime.can_start===true;
      imageRuntimeState=runtime.state||"unknown";
      imageBackendAvailable=runtime.available===true;
      if(imageBackendAvailable){
        const [backend,library]=await Promise.all([
          imageJsonRequest("/models"),
          imageJsonRequest("/library")
        ]);
        choices.push(...window.IAlocalChatImageGeneration.buildAvailableModels(
          backend.checkpoints||[],library.models||[]
        ));
      }else{
        diagnostics.push(imageRuntimeCanStart
          ?"ComfyUI encontrado e pronto para iniciar."
          :imageRuntimeReason(runtime.reason));
      }
    }catch(error){
      diagnostics.push(error.message||"ComfyUI indisponível.");
    }
    try{
      const runtime=await imageJsonRequest("/sd-cpp/runtime");
      imageCppBackendAvailable=runtime.available===true;
      imageCppRuntimeCanStart=runtime.can_start===true;
      imageCppRuntimeCanBuild=runtime.can_build===true;
      imageCppRuntimeState=runtime.state||"unknown";
      if(imageCppBackendAvailable){
        const catalog=await imageJsonRequest("/sd-cpp/models");
        if(catalog.compatibility_schema_version !== 1){
          diagnostics.push("Atualize o IAlocal Agent para a versão 0.29.8 ou superior para validar a arquitetura dos checkpoints Vulkan.");
        }else{
          const stableChoices=window.IAlocalChatImageGeneration.buildStableDiffusionCppModels(catalog);
          choices.push(...stableChoices);
          const unsupported=Number(catalog.unsupported_files_total)||0;
          if(!stableChoices.length && unsupported){
            const examples=(catalog.unsupported_files||[]).slice(0,3)
              .map(item=>String(item.name||"arquivo")+": "+String(item.reason||"não compatível"))
              .join(" · ");
            diagnostics.push(unsupported+" checkpoint(s) ignorado(s) por incompatibilidade ou arquitetura não comprovada. "+examples);
          }
        }
      }else if(runtime.can_build){
        diagnostics.push("stable-diffusion.cpp: requisitos Vulkan encontrados; compilação disponível no Estúdio.");
      }else{
        diagnostics.push(stableDiffusionCppRuntimeReason(runtime));
      }
    }catch(error){
      diagnostics.push(error.message||"Backend Vulkan indisponível.");
    }

    availableImageModels=choices;
    imageModelSelect.replaceChildren(new Option("Automático","auto"));
    for(const item of availableImageModels){
      const option=document.createElement("option");
      option.value=item.value;
      option.textContent=item.experimental?item.label:item.label||item.name;
      imageModelSelect.appendChild(option);
    }
    const saved=getImageGenerationSettings().chat_model||safeGet(CHAT_IMAGE_MODEL_KEY)||"auto";
    imageModelSelect.value=availableImageModels.some(item=>item.value===saved)?saved:"auto";
    imageGenerationReady=availableImageModels.length>0;
    imageModelSelect.disabled=!imageGenerationReady||busy;
    if(imageModelStatus){
      const backends=[...new Set(availableImageModels.map(item=>
        item.model_type==="stable-diffusion.cpp"?"Vulkan":"ComfyUI"
      ))];
      imageModelStatus.textContent=imageGenerationReady
        ? "Local · "+availableImageModels.length+" modelo(s) · "+backends.join(" + ")
        :diagnostics.length?diagnostics.join(" ")
          :imageCppRuntimeCanBuild?"Vulkan pronto para compilar"
            :imageCppRuntimeCanStart?"Vulkan pronto para iniciar"
              :imageRuntimeCanStart?"ComfyUI pronto para iniciar":"Offline";
      imageModelStatus.title=(imageGenerationReady
        ?"Modelos visuais locais disponíveis via "+backends.join(" e ")+". O backend é selecionado independentemente do modelo conversacional."
        :"")+ (diagnostics.length?" "+diagnostics.join(" "):"");
    }
    updateSendState();
  }
  function imageRuntimeReason(reason){
    const messages={
      comfyui_installation_not_found:"Instalação do ComfyUI não encontrada.",
      comfyui_configured_path_invalid:"O caminho configurado não contém uma instalação válida do ComfyUI.",
      comfyui_python_torch_missing:"PyTorch não está funcional no Python do ComfyUI; o IAlocal não altera esse ambiente automaticamente.",
      comfyui_python_not_found:"Python do ComfyUI não encontrado.",
      comfyui_required_cli_flags_missing:"Esta versão do ComfyUI não suporta os argumentos de inicialização necessários.",
      systemd_user_unavailable:"O systemd do usuário não está disponível.",
      comfyui_service_unit_conflict:"Existe uma unidade ComfyUI que não pertence ao IAlocal."
    };
    return messages[reason]||"ComfyUI ainda não está pronto.";
  }
  function stableDiffusionCppRuntimeReason(runtime={}){
    const messages={
      sd_cpp_build_prerequisites_missing:"Faltam dependências de compilação Vulkan. Abra o Estúdio para ver o diagnóstico e os pacotes necessários.",
      sd_cpp_not_built:"stable-diffusion.cpp ainda não foi compilado. Abra o Estúdio para preparar o backend Vulkan.",
      sd_cpp_vulkan_device_not_found:"O executável foi compilado, mas não detectou um dispositivo Vulkan.",
      sd_cpp_service_unit_conflict:"Existe uma unidade stable-diffusion.cpp que não pertence ao IAlocal.",
      sd_cpp_build_unit_conflict:"Existe uma unidade de build que não pertence ao IAlocal.",
      systemd_user_unavailable:"O systemd do usuário não está disponível."
    };
    if(runtime.reason&&messages[runtime.reason])return messages[runtime.reason];
    if(runtime.state==="building")return "stable-diffusion.cpp está sendo compilado.";
    if(runtime.state==="vulkan_unavailable")return "Nenhum dispositivo Vulkan foi encontrado pelo executor.";
    return "Backend stable-diffusion.cpp indisponível. Consulte o Estúdio para diagnóstico.";
  }
  async function ensureImageRuntime(selectedImage,{preferComfyUi=false}={}){
    const preferStable=!preferComfyUi&&(selectedImage?.model_type==="stable-diffusion.cpp"||
      (!selectedImage&&imageCppRuntimeCanStart&&!imageGenerationReady));
    if(preferStable){
      let runtime=await imageJsonRequest("/sd-cpp/runtime");
      if(!runtime.available){
        if(!runtime.binary_ready){
          throw new Error(stableDiffusionCppRuntimeReason(runtime));
        }
        if(!runtime.can_start)throw new Error(stableDiffusionCppRuntimeReason(runtime));
        setThinking(true,"Iniciando stable-diffusion.cpp com Vulkan…");
        setCognitiveStatus("Inicializando executor visual","stable-diffusion.cpp · Vulkan · systemd --user","active");
        setNotice("O IAlocal está iniciando o servidor Vulkan local. A geração começará após a API e os modelos ficarem prontos.");
        await imageJsonRequest("/sd-cpp/start",{method:"POST",body:"{}"});
        let ready=false;
        for(let attempt=0;attempt<90;attempt+=1){
          await new Promise(resolve=>window.setTimeout(resolve,2000));
          if(generationController?.signal.aborted)throw new DOMException("Geração cancelada.","AbortError");
          runtime=await imageJsonRequest("/sd-cpp/runtime");
          imageCppBackendAvailable=runtime.available===true;
          imageCppRuntimeCanStart=runtime.can_start===true;
          imageCppRuntimeState=runtime.state||"unknown";
          if(runtime.available){ready=true;break;}
          if(attempt%5===0){
            setThinking(true,"Aguardando a API Vulkan · "+((attempt+1)*2)+" s");
            setNotice("stable-diffusion.cpp está iniciando e carregando o runtime Vulkan.");
          }
        }
        if(!ready)throw new Error("stable-diffusion.cpp não respondeu em até 3 minutos. Consulte journalctl --user -u ialocal-sd-cpp.service.");
      }else if(runtime.can_start&&(!runtime.managed||!runtime.autostart_enabled)){
        try{
          setThinking(true,"Habilitando a inicialização automática do backend Vulkan…");
          await imageJsonRequest("/sd-cpp/start",{method:"POST",body:"{}"});
        }catch(error){
          setNotice("O backend Vulkan já está ativo. Não foi possível registrar o autostart: "+(error.message||"verifique o systemd")+".");
        }
      }
      await refreshImageModels();
      let selected=selectedImage
        ?availableImageModels.find(item=>item.value===selectedImage.value)
        :null;
      if(!selected){
        selected=availableImageModels.find(item=>item.model_type==="stable-diffusion.cpp")||null;
        if(selected)imageModelSelect.value=selected.value;
      }
      if(!selected)throw new Error("Vulkan está ativo, mas nenhum checkpoint compatível foi encontrado. Conecte um modelo no Estúdio.");
      return selected;
    }

    let runtime=await imageJsonRequest("/runtime");
    imageRuntimeCanStart=runtime.can_start===true;
    if(!runtime.available){
      if(!runtime.can_start){
        if(preferComfyUi)throw new Error("A edição de uma imagem existente requer o ComfyUI local. Instale ou habilite o ComfyUI na página Configuração/Estúdio.");
        throw new Error(imageRuntimeReason(runtime.reason));
      }
      setThinking(true,"Iniciando o ComfyUI local supervisionado…");
      setCognitiveStatus("Inicializando executor visual","ComfyUI · systemd --user · 127.0.0.1:8188","active");
      setNotice("O IAlocal está iniciando o ComfyUI local. A geração começará quando o backend e os modelos estiverem prontos.");
      await imageJsonRequest("/runtime/start",{method:"POST",body:"{}"});
      let ready=false;
      for(let attempt=0;attempt<90;attempt+=1){
        await new Promise(resolve=>window.setTimeout(resolve,2000));
        if(generationController?.signal.aborted)throw new DOMException("Geração cancelada.","AbortError");
        runtime=await imageJsonRequest("/runtime");
        imageBackendAvailable=runtime.available===true;
        imageRuntimeCanStart=runtime.can_start===true;
        imageRuntimeState=runtime.state||"unknown";
        if(runtime.available){ready=true;break;}
        if(runtime.state==="blocked"||runtime.state==="not_found")throw new Error(imageRuntimeReason(runtime.reason));
      }
      if(!ready)throw new Error("O ComfyUI não respondeu em até 3 minutos. Consulte o journal ialocal-comfyui.service.");
    }else if(runtime.can_start&&(!runtime.managed||!runtime.autostart_enabled)){
      try{
        await imageJsonRequest("/runtime/start",{method:"POST",body:"{}"});
      }catch(error){
        setNotice("O ComfyUI já está ativo, mas o autostart não pôde ser habilitado: "+(error.message||"verifique o systemd")+".");
      }
    }
    await refreshImageModels();
    const selected=selectedImage
      ?availableImageModels.find(item=>item.value===selectedImage.value)
      :null;
    const finalSelection=selected||(preferComfyUi
      ?availableImageModels.find(item=>item.model_type==="checkpoint"||item.model_type==="diffusers")
      :window.IAlocalChatImageGeneration.resolveModelSelection(imageModelSelect?.value||"auto",availableImageModels));
    if(!finalSelection)throw new Error(preferComfyUi
      ?"ComfyUI está ativo, mas não há checkpoint ou modelo Diffusers disponível para editar a imagem. Conecte um modelo pelo Estúdio."
      :"ComfyUI está ativo, mas nenhum checkpoint compatível está disponível. Abra o Estúdio e conecte um modelo.");
    return finalSelection;
  }
  function updateSendState(){
    const selected=availableModels.find(item=>item.name===select.value);
    const localModelSelected=selected?.backend==="llama.cpp";
    const rustingstrataSelected=selected?.backend==="rustingstrata";
    const agentPackSelected=selected?.backend==="agent-pack";
    const chatModelReady=Boolean(selected&&selected.ready&&(localModelSelected||rustingstrataSelected||(ollamaOnline&&agentStreamingReady)));
    const hasAttachments=stagedAttachments.length>0||normalizeChatAttachmentReferences(activeConversation.attachments).length>0;
    const attachmentGateBlocked=hasAttachments&&!attachmentSupportReady;
    const imageRequested=isImageGenerationRequest(input.value,state.messages);
    const localRuntimeRestriction=Boolean(!imageRequested&&(
      (localModelSelected&&(hasAttachments||thinkEnabled))||
      (rustingstrataSelected&&hasAttachments)||
      (agentPackSelected&&hasAttachments)
    ));
    const contentReady=Boolean(input.value.trim()||hasAttachments);
    const imageAttachmentBlocked=imageRequested&&hasAttachments;
    send.disabled=busy||modelSwitching||attachmentGateBlocked||!contentReady||
      (imageRequested?(!(imageGenerationReady||imageRuntimeCanStart||imageCppRuntimeCanStart)||imageAttachmentBlocked):(!chatModelReady||localRuntimeRestriction));
    input.disabled=busy||modelSwitching||(!chatModelReady&&!imageGenerationReady&&!imageRuntimeCanStart&&!imageCppRuntimeCanStart);
    if(attachmentGateBlocked)setNotice("Este IAlocal Agent não anunciou suporte a anexos. Atualize o Agent pela página Configuração antes de enviar arquivos.");
    else if(localRuntimeRestriction)setNotice(selected?.backend==="agent-pack"
      ?"A equipe de desenvolvimento ainda não recebe anexos nesta versão. Remova os anexos para continuar."
      :selected?.backend==="rustingstrata"
        ?"RustingStrata ainda não recebe anexos pelo adaptador do Chat. Remova os anexos ou selecione Ollama."
        :"O adaptador llama.cpp não oferece anexos nem modo de raciocínio nesta versão. Remova os anexos e desative o modo de raciocínio para continuar.");
    else if(imageAttachmentBlocked)setNotice("A geração de imagens pelo Chat é texto-para-imagem. Remova os anexos ou use o Estúdio para outro fluxo.");
    select.disabled=busy||modelSwitching||availableModels.length===0;
    if(imageModelSelect)imageModelSelect.disabled=busy||!imageGenerationReady;
    if(imageEditStrengthSelect)imageEditStrengthSelect.disabled=busy||!imageReferenceAvailable();
    if(modelPickerButton)modelPickerButton.disabled=busy||modelSwitching;
    if(modelPickerPanel&&!modelPickerPanel.hidden)renderModelPicker();
    else if(modelPickerCurrent){const current=availableModels.find(item=>item.name===select.value);modelPickerCurrent.textContent=current?.label||current?.name||(availableModels.length?"Selecione um modelo":"Nenhum modelo disponível");}
  }
  function setThinking(visible,message){
    if(!visible){
      if(thinkingNode)thinkingNode.remove();
      thinkingNode=null;
      messagesNode.setAttribute("aria-busy","false");
      return;
    }
    if(thinkingNode&&thinkingNode.isConnected){
      const currentMeta=thinkingNode.querySelector(".chat-message-meta");
      if(currentMeta&&message)currentMeta.textContent=message;
      return;
    }
    const article=document.createElement("article");
    article.className="chat-message assistant chat-thinking";
    article.setAttribute("role","status");
    article.setAttribute("aria-label","Modelo pensando");
    article.setAttribute("aria-live","polite");
    messagesNode.setAttribute("aria-busy","true");
    const meta=document.createElement("div");
    meta.className="chat-message-meta";
    meta.textContent=message||"Preparando sua solicitação…";
    const bubble=document.createElement("div");
    bubble.className="chat-bubble chat-thinking-bubble";
    const dots=document.createElement("span");
    dots.className="chat-thinking-dots";
    dots.setAttribute("aria-hidden","true");
    for(let i=0;i<3;i++){
      const dot=document.createElement("span");
      dots.appendChild(dot);
    }
    bubble.appendChild(dots);
    article.append(meta,bubble);
    messagesNode.appendChild(article);
    thinkingNode=article;
    scrollChatToLatest();
  }
  let activeSpeech=null;
  let liveSpeechSession=null;
  let speechGeneration=0;
  let autoSpeechContext=null;
  let autoSpeakEnabled=Boolean(localSettings.chat_auto_speak);

  function updateAutoSpeakToggle(){
    if(!autoSpeakToggle)return;
    autoSpeakToggle.classList.toggle("is-active",autoSpeakEnabled);
    autoSpeakToggle.setAttribute("aria-pressed",String(autoSpeakEnabled));
    autoSpeakToggle.setAttribute("aria-label",autoSpeakEnabled?"Desativar fala automática":"Ativar fala automática");
    autoSpeakToggle.title=autoSpeakEnabled?"Fala automática ligada. As novas respostas serão faladas.":"Fala automática desligada.";
    const label=autoSpeakToggle.querySelector("[data-auto-speak-label]");
    if(label)label.textContent=autoSpeakEnabled?"Voz ligada":"Voz desligada";
  }

  // Called synchronously from a user gesture (toggle or Send) to unlock browser audio playback.
  function unlockAutoSpeechContext(){
    const AudioContextClass=window.AudioContext||window.webkitAudioContext;
    if(!AudioContextClass)return Promise.reject(new Error("Este navegador não oferece suporte à reprodução de áudio."));
    if(!autoSpeechContext||autoSpeechContext.state==="closed")autoSpeechContext=new AudioContextClass();
    const context=autoSpeechContext;
    return Promise.resolve(context.resume()).then(()=>context);
  }

  async function setAutoSpeakEnabled(enabled){
    if(Boolean(enabled)===autoSpeakEnabled)return;
    if(!enabled){
      autoSpeakEnabled=false;
      saveLocalPreference("chat_auto_speak",false);
      updateAutoSpeakToggle();
      stopSpeech();
      const context=autoSpeechContext;autoSpeechContext=null;
      if(context&&context.state!=="closed"){try{await context.close();}catch{}}
      setNotice("Fala automática desligada. As próximas respostas serão apenas em texto.");
      return;
    }
    try{
      // Resume the audio context while this click still carries user activation.
      const context=await unlockAutoSpeechContext();
      if(context.state!=="running")throw new Error("O navegador não autorizou a reprodução de áudio.");
      autoSpeakEnabled=true;
      saveLocalPreference("chat_auto_speak",true);
      updateAutoSpeakToggle();
      setNotice("Fala automática ligada. As próximas respostas serão narradas pelo runtime de voz local.");
    }catch(error){
      autoSpeakEnabled=false;
      saveLocalPreference("chat_auto_speak",false);
      updateAutoSpeakToggle();
      setNotice("Não foi possível ativar a reprodução automática: "+(error.message||"áudio indisponível."));
    }
  }

  function dispatchAvatarSpeechState(type){
    try{
      window.dispatchEvent(new CustomEvent("ialocal-speech-state",{detail:{type}}));
    }catch{}
  }
  function dispatchAvatarSpeechEnvelope(samples,rate,startAt,context){
    if(!samples||!samples.length||!Number.isFinite(rate)||rate<=0||!context)return;
    const frameSamples=Math.max(1,Math.round(rate*.02)),levels=[];
    for(let offset=0;offset<samples.length&&levels.length<5000;offset+=frameSamples){
      const end=Math.min(samples.length,offset+frameSamples);let energy=0;
      for(let i=offset;i<end;i++)energy+=samples[i]*samples[i];
      const rms=Math.sqrt(energy/Math.max(1,end-offset));
      levels.push(Math.max(0,Math.min(1,(rms-.008)*5)));
    }
    if(!levels.length)return;
    const leadMs=Math.max(0,(startAt-context.currentTime)*1000);
    try{
      window.dispatchEvent(new CustomEvent("ialocal-speech-envelope",{detail:{
        scheduledAtMs:performance.now()+leadMs,
        frameDurationMs:frameSamples/rate*1000,
        levels
      }}));
    }catch{}
  }

  function stopSpeech(){
    speechGeneration++;
    const liveSession=liveSpeechSession;liveSpeechSession=null;
    if(liveSession)liveSession.cancel("speech_stopped");
    const current=activeSpeech;
    activeSpeech=null;
    if(!current)return;
    current.stopped=true;
    dispatchAvatarSpeechState("cancelled");
    try{current.controller.abort();}catch{}
    for(const source of current.nodes){try{source.stop();}catch{}}
    current.nodes.clear();
    if(!current.sharedContext){try{current.context.close();}catch{}}
    if(current.button){current.button.disabled=false;current.button.textContent="🔊 Ouvir novamente";current.button.setAttribute("aria-label","Ouvir resposta");}
  }

  async function playSpeech(message,button,options={}){
    if(activeSpeech&&activeSpeech.button===button){stopSpeech();return;}
    stopSpeech();
    const token=++speechGeneration;
    const speechText=window.IAlocalLiveSpeech&&typeof window.IAlocalLiveSpeech.cleanSpeechText==="function"
      ?window.IAlocalLiveSpeech.cleanSpeechText(message.content)
      :String(message.content||"").trim();
    if(!speechText){
      button.disabled=false;
      button.textContent="Sem texto para narrar";
      return;
    }
    const controller=new AbortController();
    const AudioContextClass=window.AudioContext||window.webkitAudioContext;
    if(!AudioContextClass){button.textContent="Áudio indisponível";return;}
    let context=null,current=null;
    const automatic=options.automatic===true;
    try{
      context=automatic?await (options.contextPromise||unlockAutoSpeechContext()):new AudioContextClass();
      if(token!==speechGeneration||(automatic&&!autoSpeakEnabled))return;
      if(!context||context.state==="closed")throw new Error("Contexto de áudio indisponível.");
      current={token,controller,context,nodes:new Set(),button,stopped:false,completed:false,started:false,nextTime:0,sharedContext:automatic};
      activeSpeech=current;
      dispatchAvatarSpeechState("preparing");
      button.disabled=false;button.textContent="⏳ Preparando áudio…";
      await context.resume();
      if(token!==speechGeneration||current.stopped)return;
      const response=await fetch(CHAT_SPEECH_URL,{
        method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
        targetAddressSpace:"loopback",signal:controller.signal,
        body:JSON.stringify({text:speechText,voice_id:"pf_dora"})
      });
      if(!response.ok){
        let detail={};try{detail=await response.json();}catch{}
        throw new Error(detail.error==="speech_not_configured"?"Nenhum runtime de voz está preparado e ativado. Instale uma voz TTS na Loja.":detail.error==="kokoro_unavailable"?"Runtime de voz local indisponível.":detail.error==="invalid_speech_text"?"A resposta não contém texto narrável após remover os emojis.":"Falha ao solicitar áudio ("+response.status+").");
      }
      if(!response.body||!response.body.getReader)throw new Error("Navegador sem suporte a áudio em fluxo.");
      const reader=response.body.getReader(),decoder=new TextDecoder();
      let pending="",receivedAudio=false;
      function consume(line){
        if(!line.trim())return;
        const event=JSON.parse(line);
        if(event.type==="error")throw new Error(event.error||"Falha na síntese de voz.");
        if(event.type!=="audio")return;
        if(token!==speechGeneration||current.stopped)return;
        const encoded=event.samples_f32le;
        const rate=Number(event.sample_rate_hz||24000);
        if(typeof encoded!=="string"||!Number.isFinite(rate)||rate<8000||rate>96000)throw new Error("Chunk de áudio inválido.");
        const binary=atob(encoded),count=Math.floor(binary.length/4);
        if(!count)return;
        const samples=new Float32Array(count),view=new DataView(new ArrayBuffer(count*4));
        for(let i=0;i<count;i++){
          const value=(binary.charCodeAt(i*4)&255)|((binary.charCodeAt(i*4+1)&255)<<8)|((binary.charCodeAt(i*4+2)&255)<<16)|((binary.charCodeAt(i*4+3)&255)<<24);
          view.setUint32(i*4,value>>>0,true);
        }
        for(let i=0;i<count;i++)samples[i]=view.getFloat32(i*4,true);
        const buffer=context.createBuffer(1,count,rate);
        buffer.copyToChannel(samples,0);
        const source=context.createBufferSource();source.buffer=buffer;source.connect(context.destination);
        current.nodes.add(source);
        source.onended=()=>{
          current.nodes.delete(source);
          if(current.completed&&!current.nodes.size){
            if(!current.sharedContext){try{context.close();}catch{}}
            if(activeSpeech===current)activeSpeech=null;
            dispatchAvatarSpeechState("complete");
          }
        };
        current.nextTime=Math.max(current.nextTime,context.currentTime+0.025);
        const scheduledAt=current.nextTime;
        source.start(scheduledAt);
        dispatchAvatarSpeechEnvelope(samples,rate,scheduledAt,context);
        if(!current.started){
          current.started=true;
          dispatchAvatarSpeechState("first_audio");
        }
        current.nextTime+=buffer.duration;
        receivedAudio=true;
        button.textContent="⏹ Parar áudio";
      }
      while(true){
        const part=await reader.read();
        if(part.done)break;
        pending+=decoder.decode(part.value,{stream:true});
        const lines=pending.split("\n");pending=lines.pop()||"";
        for(const line of lines)consume(line);
      }
      pending+=decoder.decode();
      if(pending.trim())consume(pending);
      if(!receivedAudio)throw new Error("O runtime de voz não retornou amostras de áudio.");
      current.completed=true;
      button.textContent="🔊 Reproduzir novamente";
      if(!current.nodes.size){
        if(!current.sharedContext){try{context.close();}catch{}}
        if(activeSpeech===current)activeSpeech=null;
        dispatchAvatarSpeechState("complete");
      }
    }catch(error){
      if(error.name!=="AbortError"&&token===speechGeneration){
        if(current){
          for(const source of current.nodes){try{source.stop();}catch{}}
          current.nodes.clear();
          if(!current.sharedContext){try{context.close();}catch{}}
        }else if(context&&!automatic){try{context.close();}catch{}}
        if(activeSpeech===current)activeSpeech=null;
        dispatchAvatarSpeechState("error");
        button.textContent="🔊 Tentar novamente";
        setNotice("Áudio: "+(error.message||"não foi possível reproduzir a resposta."));
      }
    }
  }
  if(autoSpeakToggle){
    updateAutoSpeakToggle();
    autoSpeakToggle.addEventListener("click",()=>{void setAutoSpeakEnabled(!autoSpeakEnabled);});
  }
  function speakCompletedAssistantMessage(message,contextPromise){
    if(!canAutoSpeakChatMessage(message,autoSpeakEnabled))return false;
    const buttons=messagesNode.querySelectorAll(".chat-message.assistant .chat-speech-button");
    const button=buttons[buttons.length-1];
    if(!button)return false;
    void playSpeech({...message,content:getChatSpeechText(message)},button,{automatic:true,contextPromise});
    return true;
  }
  function openAvatarConversation(){
    if(window.IAlocalAvatar?.open)window.IAlocalAvatar.open();
    else window.dispatchEvent(new CustomEvent("ialocal-avatar-open"));
  }
  function createAvatarConversationAction(){
    const button=document.createElement("button");
    button.type="button";
    button.className="chat-avatar-open-button";
    button.hidden=window.IAlocalAvatar?.available!==true;
    button.disabled=button.hidden;
    button.setAttribute("aria-label","Abrir modo de conversa com avatar facial");
    button.innerHTML='<span class="chat-avatar-open-icon">'+lucideSvg("scan-face")+'</span><span>Conversar com avatar</span>';
    button.addEventListener("click",openAvatarConversation);
    return button;
  }
  function updateAvatarConversationActions(available){
    const headerButton=document.getElementById("chatAvatarOpenButton");
    if(headerButton){
      headerButton.hidden=!available;
      headerButton.disabled=!available;
      headerButton.style.display=available?"":"none";
    }
    for(const button of messagesNode.querySelectorAll(".chat-avatar-open-button")){
      button.hidden=!available;
      button.disabled=!available;
    }
  }
  document.getElementById("chatAvatarOpenButton")?.addEventListener("click",openAvatarConversation);
  window.addEventListener("ialocal-avatar-availability",event=>{
    updateAvatarConversationActions(event.detail?.available===true);
  });
  updateAvatarConversationActions(window.IAlocalAvatar?.available===true);

  function formatChatAttachmentSize(bytes){
    const size=Math.max(0,Number(bytes)||0);
    if(size<1024)return size.toLocaleString("pt-BR")+" bytes";
    if(size<1024*1024)return (size/1024).toLocaleString("pt-BR",{maximumFractionDigits:1})+" KiB";
    return (size/(1024*1024)).toLocaleString("pt-BR",{maximumFractionDigits:2})+" MiB";
  }
  function renderChatMessageAttachments(target,message){
    if(!target||!message)return;
    target.querySelector(".chat-message-attachments")?.remove();
    const attachments=normalizeChatAttachmentReferences(message.attachments);
    if(!attachments.length)return;
    const context=normalizeChatAttachmentContext(message.attachmentContext);
    const section=document.createElement("section");
    section.className="chat-message-attachments";
    section.setAttribute("aria-label","Arquivos anexados à mensagem");
    const heading=document.createElement("div");
    heading.className="chat-message-attachments-heading";
    heading.textContent=attachments.length===1?"Arquivo anexado":"Arquivos anexados";
    section.appendChild(heading);
    for(const item of attachments){
      const extension=item.filename.split(".").pop().toLowerCase();
      const codeFile=new Set(["html","htm","css","scss","js","mjs","cjs","ts","tsx","jsx","py","rs","sh","bash","sql","json","xml","yaml","yml","toml","c","h","cc","cpp","hpp","java","go","rb","php","swift","kt","kts"]).has(extension);
      const source=context?.sources.find(candidate=>
        (candidate.attachmentId&&candidate.attachmentId===item.id)||
        candidate.filename.toLowerCase()===item.filename.toLowerCase()
      )||null;
      const card=document.createElement("article");
      card.className="chat-message-attachment-card";
      const top=document.createElement("div");
      top.className="chat-message-attachment-top";
      const icon=document.createElement("span");
      icon.className="chat-message-attachment-icon";
      icon.innerHTML=lucideSvg(codeFile?"file-code":"file");
      const meta=document.createElement("div");
      meta.className="chat-message-attachment-meta";
      const name=document.createElement("strong");
      name.className="chat-message-attachment-name";
      name.textContent=item.filename;
      const fileInfo=document.createElement("span");
      fileInfo.className="chat-message-attachment-size";
      fileInfo.textContent=formatChatAttachmentSize(item.sizeBytes);
      meta.append(name,fileInfo);
      const state=document.createElement("span");
      state.className="chat-message-attachment-state";
      state.textContent="Anexado";
      top.append(icon,meta,state);
      card.appendChild(top);
      const integrity=document.createElement("div");
      integrity.className="chat-message-attachment-integrity";
      integrity.textContent="SHA-256 · "+item.sha256.slice(0,16)+"…";
      card.appendChild(integrity);
      const details=document.createElement("details");
      details.className="chat-message-attachment-provenance";
      const summary=document.createElement("summary");
      summary.textContent=source?"Ver proveniência":"Ver integridade do arquivo";
      const body=document.createElement("div");
      body.className="chat-message-attachment-provenance-body";
      const addRow=(label,value,code=false)=>{
        if(value===null||value===undefined||value==="")return;
        const row=document.createElement("div");
        row.className="chat-message-attachment-provenance-row";
        const key=document.createElement("span");key.textContent=label;
        const val=code?document.createElement("code"):document.createElement("strong");
        val.textContent=String(value);
        row.append(key,val);body.appendChild(row);
      };
      if(source){
        addRow("Cobertura",source.coverage==="selected_segments"?"Segmentos selecionados":"Arquivo integral");
        addRow("Processador",source.processor);
        addRow("Modo",context.mode==="deep_inspection"?"Deep Inspection":"Full Context");
        if(source.locator){
          const locator=source.locator;
          const range=Number.isFinite(locator.startByte)&&Number.isFinite(locator.endByte)
            ?" · bytes "+locator.startByte.toLocaleString("pt-BR")+"–"+locator.endByte.toLocaleString("pt-BR"):"";
          addRow("Localizador",(locator.kind||"origem integral")+range);
        }else if(source.segments.length){
          addRow("Localizadores",source.segments.length+" segmentos recuperados");
        }
        if(source.indexCoverage)addRow("Índice",source.indexCoverage==="full_source_indexed"?"Original indexado integralmente":source.indexCoverage);
        if(context.mode==="deep_inspection"){
          addRow("Bytes indexados",formatChatAttachmentSize(source.indexedBytes||context.indexedBytes));
          addRow("Bytes recuperados",formatChatAttachmentSize(context.retrievedBytes));
          addRow("Segmentos recuperados",context.retrievedSegments);
        }
        if(context.contextWindowTokens){
          addRow("Orçamento de contexto",context.estimatedTotalWithReserve.toLocaleString("pt-BR")+
            " / "+context.contextWindowTokens.toLocaleString("pt-BR")+" tokens");
        }
      }else addRow("Proveniência","O Agent não retornou detalhes de processamento.");
      addRow("SHA-256",item.sha256,true);
      details.append(summary,body);card.appendChild(details);section.appendChild(card);
    }
    target.appendChild(section);
  }

  function renderMessages(){
    messagesNode.replaceChildren();
    if(!state.messages.length){
      setRuntimeArtifact(null,[]);
      const welcome=document.createElement("div");
      welcome.className="chat-welcome";
      welcome.innerHTML='<span class="chat-welcome-icon">'+lucideSvg("message-circle")+'</span><h2>Comece uma conversa</h2><p>Escolha um modelo local e envie sua primeira mensagem.</p>';
      messagesNode.appendChild(welcome);
      return;
    }

    const latestMessageIndex=state.messages.length-1;
    for(let messageIndex=0;messageIndex<state.messages.length;messageIndex++){
      const item=state.messages[messageIndex];
      const article=document.createElement("article");
      article.className="chat-message "+item.role;
      if(item.role==="assistant"&&Array.isArray(item.files)&&item.files.length)article.classList.add("chat-message-generated-files");
      if(item.role==="assistant"&&item.image)article.classList.add("chat-message-generated-image");

      const header=document.createElement("header");
      header.className="chat-message-header";
      const meta=document.createElement("div");
      meta.className="chat-message-meta";
      meta.textContent=item.role==="user"?"Você":(item.model||state.model||"Modelo local");
      header.appendChild(meta);

      const isLatestAssistantResponse=messageIndex===latestMessageIndex&&
        item.role==="assistant"&&!item.image&&typeof item.content==="string"&&item.content.trim().length>0;
      if(isLatestAssistantResponse)header.appendChild(createAvatarConversationAction());
      article.appendChild(header);

      const bubble=document.createElement("div");
      bubble.className="chat-bubble";
      if(item.role==="assistant"&&Array.isArray(item.files)&&item.files.length){
        renderGeneratedFiles(bubble,item.files,item.summary||item.content);
      }else{
        renderChatMessageContent(bubble,item.content,markdownRenderer,item.role==="assistant");
        if(item.role==="assistant"&&item.image)renderGeneratedChatImage(bubble,item.image,item.model||"");
      }
      article.appendChild(bubble);
      if(item.role==="user")renderChatMessageAttachments(article,item);

      const context=document.createElement("div");
      context.className="chat-message-context";
      if(item.role==="assistant"&&Array.isArray(item.activity)&&item.activity.length){
        const activity=document.createElement("section");
        activity.className="chat-cognitive-panel chat-cognitive-history";
        const details=document.createElement("details");
        const summary=document.createElement("summary");
        const heading=document.createElement("span");
        heading.className="chat-cognitive-heading";
        heading.textContent="Atividade do modelo";
        const activityState=document.createElement("span");
        activityState.className="chat-cognitive-state";
        activityState.textContent="Histórico";
        summary.append(heading,activityState);
        const list=document.createElement("ol");
        list.className="chat-cognitive-steps";
        item.activity.forEach(step=>{
          const li=document.createElement("li");
          li.className="chat-cognitive-step is-"+step.kind;
          const strong=document.createElement("strong");
          strong.textContent=step.label;
          li.appendChild(strong);
          if(step.detail){
            const span=document.createElement("span");
            span.textContent=step.detail;
            li.appendChild(span);
          }
          list.appendChild(li);
        });
        details.append(summary,list);
        activity.appendChild(details);
        context.appendChild(activity);
      }
      if(item.role==="assistant"&&typeof item.thinking==="string"&&item.thinking.trim()){
        const details=document.createElement("details");
        details.className="chat-thinking-details";
        const summary=document.createElement("summary");
        summary.textContent="Raciocínio do modelo";
        const reasoning=document.createElement("div");
        reasoning.className="chat-thinking-content";
        reasoning.textContent=item.thinking;
        details.append(summary,reasoning);
        context.appendChild(details);
      }
      if(context.childElementCount)article.appendChild(context);

      if(item.role==="assistant"&&item.validation){
        const validation=document.createElement("div");
        validation.className="chat-validation-note "+(item.validation.status==="failed"?"is-error":item.validation.status==="passed_with_warnings"?"is-warning":"is-ok");
        const findings=(item.validation.files||[]).flatMap(file=>(file.findings||[]).map(finding=>file.filename+": "+finding.code));
        validation.textContent=(item.validation.status==="failed"?"Validação estática: erros encontrados":item.validation.status==="passed_with_warnings"?"Validação estática: pontos de atenção":"Validação estática: verificações aprovadas")+
          (findings.length?" · "+findings.slice(0,6).join(" | "):"")+
          " · A validação estática não substitui testes funcionais.";
        article.appendChild(validation);
      }

      const footer=document.createElement("div");
      footer.className="chat-message-footer";
      let hasFooterContent=false;
      if(item.role==="assistant"&&getChatSpeechText(item)){
        const speechButton=document.createElement("button");
        speechButton.type="button";
        speechButton.className="chat-speech-button";
        speechButton.textContent="🔊 Ouvir";
        speechButton.setAttribute("aria-label","Ouvir resposta");
        speechButton.addEventListener("click",()=>playSpeech({...item,content:getChatSpeechText(item)},speechButton));
        footer.appendChild(speechButton);
        hasFooterContent=true;
      }
      const metricParts=[];
      if(Number.isFinite(item.observed_output_tokens_per_second)&&item.observed_output_tokens_per_second>0){
        metricParts.push(item.observed_output_tokens_per_second.toLocaleString("pt-BR",{maximumFractionDigits:1})+" tokens/s");
      }
      const gpuPlacement=item.performance&&item.performance.gpu_placement;
      if(metricParts.length){
        const metrics=document.createElement("div");
        metrics.className="chat-message-metrics";
        metrics.textContent=metricParts.join(" · ");
        if(gpuPlacement&&gpuPlacement.available===true
          &&Number.isFinite(gpuPlacement.gpu_offload_percent)){
          const residency="Residência VRAM "+gpuPlacement.gpu_offload_percent.toLocaleString("pt-BR",{maximumFractionDigits:1})+
            "% · Memória host "+Number(gpuPlacement.host_resident_percent||0).toLocaleString("pt-BR",{maximumFractionDigits:1})+"%";
          metrics.title=residency;
          metrics.setAttribute("aria-label",metrics.textContent+" · "+residency);
        }else if(gpuPlacement&&gpuPlacement.available===false){
          const residency=gpuPlacement.reason==="model_not_resident"
            ?"Residência VRAM não confirmada: o modelo já não consta como residente após a resposta."
            :"Residência VRAM não confirmada: o Ollama não forneceu dados de posicionamento verificáveis.";
          metrics.title=residency;
          metrics.setAttribute("aria-label",metrics.textContent+" · "+residency);
        }
        footer.appendChild(metrics);
        hasFooterContent=true;
      }
      if(hasFooterContent)article.appendChild(footer);
      messagesNode.appendChild(article);
    }
    scrollChatToLatest(true);
  }
  async function fetchInstalledRustingStrataCandidate(){
    try{
      const response=await fetch(EXPERIMENTAL_MODELS_STATUS_URL,{
        method:"GET",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1"},targetAddressSpace:"loopback"
      });
      if(!response.ok)return {reachable:false,candidate:null};
      const status=await response.json();
      if(status?.runtime?.installed!==true||status?.model?.verified!==true){
        return {reachable:true,candidate:null};
      }
      const filename=String(status.model.filename||"").split(/[\\/]/).pop();
      const modelId=filename.replace(/\.gguf$/i,"");
      if(!/^[A-Za-z0-9][A-Za-z0-9._:/-]{0,199}$/.test(modelId)){
        return {reachable:true,candidate:null};
      }
      const serverRunning=status.server?.running===true;
      const serverPid=Number(status.server?.pid);
      return {
        reachable:true,
        candidate:{
          name:"rustingstrata:"+modelId,
          label:"Qwen3-30B-A3B-Instruct-2507 · RustingStrata",
          size_bytes:Math.max(0,Number(status.model.size_bytes)||0),
          family:"qwen3moe",
          ready:false,
          backend:"rustingstrata",
          runtime:"RustingStrata "+String(status.runtime.version||""),
          source:"experimental-model",
          runtime_model_id:modelId,
          server_running:serverRunning,
          server_pid:serverRunning&&Number.isInteger(serverPid)&&serverPid>1?serverPid:null,
          availability_status:serverRunning?"Verificando API":"Inicie na Loja",
          availability_detail:serverRunning
            ?"Servidor ativo · aguardando a API local confirmar o modelo."
            :"Runtime e modelo instalados · servidor parado. Inicie o teste na Loja para conversar."
        }
      };
    }catch{
      return {reachable:false,candidate:null};
    }
  }
  async function loadModels({background=false}={}){
    if(chatModelsLoading)return;
    chatModelsLoading=true;
    let shouldRenderPicker=!background;
    const pickerScrollTop=modelPickerList?.scrollTop||0;
    if(!background){
      refresh.disabled=true;
      runtime.className="status";
      runtime.textContent="Verificando executores locais";
      setNotice("Consultando modelos disponíveis no computador…");
    }
    try{
      const response=await fetch(CHAT_MODELS_URL,{
        method:"GET",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1"},targetAddressSpace:"loopback"
      });
      const data=await response.json();
      if(!response.ok)throw new Error(data.error||("HTTP "+response.status));
      const strataStatus=await fetchInstalledRustingStrataCandidate();
      const installedStrataCandidate=strataStatus.candidate;
      const nextModels=Array.isArray(data.models)?data.models.slice():[];
      let strataIndex=nextModels.findIndex(item=>item?.backend==="rustingstrata");
      let apiStrata=strataIndex>=0?nextModels[strataIndex]:null;
      const previousReadyStrata=availableModels.find(item=>item?.backend==="rustingstrata"&&item.ready===true);
      const preserveLastStrataReadiness=(expectedPid=null)=>{
        const cached=lastRustingStrataReady;
        if(!cached||Date.now()-cached.confirmedAt>CHAT_MODEL_READINESS_GRACE_MS)return false;
        if(expectedPid&&cached.serverPid!==expectedPid)return false;
        const retained={
          ...cached.model,
          ready:true,
          readiness_cached:true,
          availability_status:"Conexão em verificação",
          availability_detail:"A última confirmação do modelo foi preservada temporariamente; o processo RustingStrata continua com o mesmo PID."
        };
        if(strataIndex>=0)nextModels[strataIndex]=retained;
        else{
          nextModels.push(retained);
          strataIndex=nextModels.length-1;
        }
        apiStrata=retained;
        return true;
      };

      if(installedStrataCandidate){
        if(apiStrata?.ready===true&&installedStrataCandidate.server_running){
          const pid=installedStrataCandidate.server_pid;
          if(pid){
            apiStrata.server_pid=pid;
            apiStrata.readiness_cached=false;
            lastRustingStrataReady={
              name:apiStrata.name,
              serverPid:pid,
              confirmedAt:Date.now(),
              model:{...apiStrata}
            };
          }
        }else if(installedStrataCandidate.server_running&&installedStrataCandidate.server_pid){
          const sameServer=Boolean(
            lastRustingStrataReady&&
            lastRustingStrataReady.name===installedStrataCandidate.name&&
            lastRustingStrataReady.serverPid===installedStrataCandidate.server_pid
          );
          if(!(sameServer&&preserveLastStrataReadiness(installedStrataCandidate.server_pid))){
            lastRustingStrataReady=null;
            if(apiStrata)nextModels[strataIndex]=installedStrataCandidate;
            else nextModels.push(installedStrataCandidate);
          }
        }else{
          lastRustingStrataReady=null;
          if(apiStrata)nextModels[strataIndex]=installedStrataCandidate;
          else nextModels.push(installedStrataCandidate);
        }
      }else if(!strataStatus.reachable){
        const sameModel=Boolean(
          previousReadyStrata&&
          lastRustingStrataReady&&
          lastRustingStrataReady.name===previousReadyStrata.name
        );
        if(!(sameModel&&preserveLastStrataReadiness())){
          lastRustingStrataReady=null;
          if(apiStrata?.ready!==true&&strataIndex>=0)nextModels.splice(strataIndex,1);
        }
      }else{
        // The status endpoint responded and did not verify the managed runtime
        // or model. A previously ready entry must not override this hard state.
        lastRustingStrataReady=null;
        if(strataIndex>=0)nextModels.splice(strataIndex,1);
      }
      const modelListChanged=JSON.stringify(nextModels)!==JSON.stringify(availableModels);
      if(modelListChanged)shouldRenderPicker=true;
      availableModels=nextModels;
      ollamaOnline=Boolean(data.online);
      attachmentSupportReady=data.capabilities?.chat_attachments===true;
      binaryUploadReady=data.capabilities?.chat_binary_uploads===true;
      artifactEditSupportReady=data.capabilities?.chat_artifact_edits===true;
      const versionParts=String(data.agent?.version||"0").split(".").map(part=>Number.parseInt(part,10)||0);
      agentStreamingReady=versionParts[0]>0||(versionParts[0]===0&&versionParts[1]>=9);
      setAgentStatus(true,data.agent?.version||"","Linux");
      if(!background||modelListChanged){
        select.replaceChildren();
        if(availableModels.length){
          for(const item of availableModels){
            const option=document.createElement("option");
            option.value=item.name;
            option.textContent=(item.label||item.name)+" · "+chatBackendLabel(item)+(item.ready?"":" · indisponível");
            option.disabled=item.ready!==true;
            select.appendChild(option);
          }
          const preference=safeGet(CHAT_BACKEND_PREFERENCE_KEY);
          const preferred=availableModels.find(item=>item.ready&&(
            preference==="rustingstrata"?item.backend==="rustingstrata":
            preference==="agent-pack"?item.backend==="agent-pack":
            preference==="ollama"?item.backend!=="llama.cpp"&&item.backend!=="rustingstrata"&&item.backend!=="agent-pack":
            preference==="llama.cpp"?item.backend==="llama.cpp":
            item.backend==="llama.cpp"
          ))||
            availableModels.find(item=>item.name==="qwen3.5:9b"&&item.ready)||
            availableModels.find(item=>item.ready)||availableModels[0];
          const saved=availableModels.find(item=>item.name===state.model&&item.ready);
          const savedMatchesPreference=saved&&(
            preference==="llama.cpp"?saved.backend==="llama.cpp":
            preference==="rustingstrata"?saved.backend==="rustingstrata":
            preference==="agent-pack"?saved.backend==="agent-pack":
            preference==="ollama"?saved.backend!=="llama.cpp"&&saved.backend!=="rustingstrata"&&saved.backend!=="agent-pack":false
          );
          // Preserve the selected backend while allowing newly ready runtimes to appear.
          state.model=(savedMatchesPreference?saved:preferred).name;
          select.value=state.model;
        }else{
          const option=document.createElement("option");
          option.value="";option.textContent="Nenhum modelo local encontrado";
          select.appendChild(option);state.model="";
        }
      }
      const llamaAvailable=availableModels.some(item=>item.backend==="llama.cpp"&&item.ready);
      const rustingstrataAvailable=availableModels.some(item=>item.backend==="rustingstrata"&&item.ready);
      const availableBackends=[
        ollamaOnline?"Ollama":"",
        llamaAvailable?"llama.cpp":"",
        rustingstrataAvailable?"RustingStrata":"",
      ].filter(Boolean);
      runtime.className="status "+(availableBackends.length?"ok":"warn");
      runtime.textContent=availableBackends.length?availableBackends.join(" + "):"Executores offline";
      if(!background){
        if(!ollamaOnline&&rustingstrataAvailable){
          setNotice("RustingStrata está conectado ao Chat pela API OpenAI local. O Ollama pode permanecer offline.");
        }else if(!ollamaOnline&&llamaAvailable){
          setNotice("O executor llama.cpp está ativo e passou no teste de inferência local. O Ollama pode permanecer offline.");
        }else if(!ollamaOnline){
          setNotice("O agente está conectado, mas nenhum executor de conversa validado está respondendo. Inicie um runtime na página Modelos.");
        }else if(!agentStreamingReady){
          setNotice("Atualize o IAlocal Agent para a versão 0.9.0 na página Configuração para habilitar o streaming e a geração longa.");
        }else if(!availableModels.some(item=>item.ready)){
          setNotice("O Ollama está ativo, mas nenhum modelo de conversa está pronto. Inicie um runtime instalado ou baixe um modelo pela Loja.");
        }else if((activeConversation.attachments.length||stagedAttachments.length)&&!attachmentSupportReady){
          setNotice("O Agent conectado (v"+String(data.agent?.version||"versão desconhecida")+") não anunciou suporte a anexos. Atualize o IAlocal Agent na página Configuração.");
        }else{
          const selectedModel=availableModels.find(item=>item.name===select.value);
          setNotice("Conectado ao executor local "+chatBackendLabel(selectedModel)+". As mensagens não passam por serviços externos.");
        }
      }
      if(!background||modelListChanged)saveChatState(state);
    }catch(error){
      if(background)return;
      ollamaOnline=false;availableModels=[];binaryUploadReady=false;artifactEditSupportReady=false;
      select.replaceChildren();
      const option=document.createElement("option");
      option.value="";option.textContent="Agente local indisponível";select.appendChild(option);
      runtime.className="status warn";runtime.textContent="Agente offline";
      setAgentStatus(false,"","","Agente offline");
      setNotice("Não foi possível conectar ao IAlocal Agent. Atualize ou inicie o agente local antes de conversar. ("+(error.message||"erro de conexão")+")");
      shouldRenderPicker=true;
    }finally{
      chatModelsLoading=false;
      if(!background)refresh.disabled=false;
      updateSendState();
      if(shouldRenderPicker){
        renderModelPicker();
        if(background&&modelPickerList)modelPickerList.scrollTop=pickerScrollTop;
      }
    }
  }
  async function sendMessage(){
    stopSpeech();
    const content=input.value.trim();
    const pendingFiles=stagedAttachments.slice();
    const existingAttachments=normalizeChatAttachmentReferences(activeConversation.attachments);
    if((!content&&!pendingFiles.length&&!existingAttachments.length)||busy)return;
    if((pendingFiles.length||existingAttachments.length)&&!attachmentSupportReady){
      setNotice("O Agent local não confirmou suporte a anexos. Atualize o IAlocal Agent na página Configuração e tente novamente.");
      return;
    }
    const effectiveContent=content||(pendingFiles.length||existingAttachments.length?"Analise os arquivos anexados a esta conversa.":"");
    const imageEditSource=getImageEditSource(effectiveContent,state.messages);
    const imageRequested=isImageGenerationRequest(effectiveContent,state.messages);
    const selected=availableModels.find(item=>item.name===select.value);
    const selectedBackendLabel=chatBackendLabel(selected);
    if(imageRequested){
      if(pendingFiles.length||existingAttachments.length){
        setNotice(imageEditSource
          ?"A edição da imagem de referência não aceita anexos adicionais nesta conversa. Remova os anexos e envie novamente."
          :"A geração texto-para-imagem pelo Chat não utiliza anexos. Remova-os ou use o Estúdio para fluxos de edição.");
        return;
      }
      if(!imageGenerationReady&&!imageRuntimeCanStart&&!imageCppRuntimeCanStart){
        setNotice("Nenhum backend visual local está pronto. Abra o Estúdio para preparar o ComfyUI ou compilar stable-diffusion.cpp com Vulkan.");
        return;
      }
    }else if(!selected||!selected.ready||(
      selected.backend!=="llama.cpp"&&selected.backend!=="rustingstrata"&&(!ollamaOnline||!agentStreamingReady)
    )){
      setNotice("Selecione um modelo de conversa com runtime local validado.");return;
    }
    const localModelSelected=selected?.backend==="llama.cpp";
    const rustingstrataSelected=selected?.backend==="rustingstrata";
    const agentPackSelected=selected?.backend==="agent-pack";
    if(!imageRequested&&agentPackSelected&&(pendingFiles.length||existingAttachments.length)){
      setNotice("A equipe de desenvolvimento ainda não recebe anexos nesta versão. Remova os anexos ou selecione um modelo Ollama individual.");
      return;
    }
    if(!imageRequested&&rustingstrataSelected&&(pendingFiles.length||existingAttachments.length)){
      setNotice("RustingStrata ainda não recebe anexos pelo adaptador do Chat. Selecione Ollama para analisar arquivos.");
      return;
    }
    if(!imageRequested&&localModelSelected&&(pendingFiles.length||existingAttachments.length)){
      setNotice("Este adaptador llama.cpp ainda não aceita anexos. Selecione Ollama para análise de arquivos.");return;
    }
    if(!imageRequested&&localModelSelected&&thinkEnabled){
      setNotice("O adaptador llama.cpp ainda não implementa modo de raciocínio. Desative essa opção ou selecione Ollama.");return;
    }
    if(!imageRequested)state.model=selected.name;
    const intentMessages=[...state.messages,{role:"user",content:effectiveContent}];
    const artifactEditIntent=!imageRequested&&isChatArtifactEditRequest(effectiveContent,intentMessages);
    const structuredFileIntent=!imageRequested&&(artifactEditIntent||isChatFileCreationRequest(effectiveContent,intentMessages));
    // Ollama owns structured artifact assembly and validation. Backends without
    // that contract still receive programming requests through normal chat and
    // return complete source code in Markdown code blocks.
    const fileRequested=structuredFileIntent&&!localModelSelected&&!rustingstrataSelected&&!agentPackSelected;
    const artifactEditRequested=fileRequested&&artifactEditIntent;
    const codeBlockRequested=structuredFileIntent&&!fileRequested;
    const artifactEditContext=artifactEditRequested
      ?buildChatArtifactEditContext(effectiveContent,state.messages,selectedRuntimeArtifact,
        runtimeEditor&&!runtimeEditor.hidden?runtimeEditor.value:null,selectedRuntimeFiles)
      :null;
    if(artifactEditRequested&&!artifactEditSupportReady){
      setNotice("A edição cirúrgica exige o IAlocal Agent 0.29.9 ou superior. Atualize o Agent na página Configuração antes de editar o artefato.");
      return;
    }
    if(artifactEditRequested&&(!artifactEditContext||!artifactEditContext.length)){
      setNotice("Não encontrei uma versão-base válida do arquivo gerado nesta conversa. Reabra a geração original e tente novamente.");
      return;
    }
    if(fileRequested&&(pendingFiles.length||existingAttachments.length)){setNotice("A geração e a edição estruturada de arquivos ainda não aceitam anexos como entrada. Faça primeiro a análise em uma mensagem comum.");return;}
    // Unlock the persistent browser audio context during the Send gesture.
    const speechContextPromise=!imageRequested&&autoSpeakEnabled?unlockAutoSpeechContext().catch(()=>null):null;
    let liveSpeech=null,liveSpeechQueued=false,liveSpeechFailedBeforeAudio=false,completedMessage=null,textGenerationCompleted=false,fallbackSpeechStarted=false,pendingUserMessage=null,messageAttachmentReferences=[],attachmentsMovedToMessage=false;
    messagesNode.querySelectorAll(".chat-message-error").forEach(node=>node.remove());
    pendingUserMessage={id:createChatId(),role:"user",content:effectiveContent};
    state.messages.push(pendingUserMessage);
    state.messages=state.messages.slice(-40);
    saveChatState(state);renderMessages();input.value="";
    busy=true;generationActive=true;followLatestDuringGeneration=true;scrollChatToLatest(true);
    generationController=new AbortController();cancelGenerationButton.hidden=false;
    updateSendState();sendLabel.textContent="Gerando…";
    beginCognitivePanel();
    setThinking(true,imageRequested
      ?(imageEditSource?"Preparando a edição da imagem anterior…":"Preparando a geração visual local…")
      :artifactEditRequested?"Preparando edição cirúrgica do artefato…"
      :fileRequested?"Preparando a geração dos arquivos…"
      :codeBlockRequested?"Preparando o código para resposta direta do modelo…":"Analisando sua mensagem…");
    setNotice(imageRequested
      ?(imageEditSource
        ?"Reconheci um pedido de edição visual. Vou usar a última imagem da conversa como referência."
        :"Preparando o envio do prompt ao executor visual local…")
      :artifactEditRequested
        ?"Vou editar somente os trechos necessários da versão-base, verificando âncoras e integridade antes de aceitar as mudanças."
        :fileRequested
          ?"Preparando uma geração estruturada de arquivos no Ollama local…"
          :codeBlockRequested
            ?"O pedido de programação seguirá pelo Chat normal; o modelo devolverá o código em blocos."
            :"Preparando sua solicitação para o modelo local…");
    const generationStartedAt=Date.now();
    let streamedChars=0;
    let modelActivityLabel="";
    const progressTimer=window.setInterval(()=>{
      if(streamedChars>0)return;
      const elapsed=Math.floor((Date.now()-generationStartedAt)/1000);
      const clock=String(Math.floor(elapsed/60)).padStart(2,"0")+":"+String(elapsed%60).padStart(2,"0");
      if(imageRequested){
        setThinking(true,"Aguardando a imagem ficar pronta · "+clock);
        setNotice("O gerador local continua trabalhando na imagem. Tempo decorrido: "+clock+".");
      }else if(modelActivityLabel){
        setThinking(true,modelActivityLabel+" · "+clock);
        setNotice(modelActivityLabel+". Tempo decorrido: "+clock+".");
      }else if(fileRequested){
        setThinking(true,"Preparando os arquivos · "+clock);
        setNotice("Estou preparando a geração dos arquivos. Modelos maiores podem levar mais tempo na primeira resposta.");
      }else if(codeBlockRequested){
        setThinking(true,"O modelo está preparando o código · "+clock);
        setNotice("O pedido de programação continua sendo processado pelo modelo local. Tempo decorrido: "+clock+".");
      }else{
        setThinking(true,"Preparando sua resposta · "+clock);
        setNotice("O modelo local está organizando o pedido antes de responder. A solicitação continua ativa.");
      }
    },1000);
    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
    async function readEventStream(response,onEvent,options={}){
      if(!response.ok){
        const result=await readResponse(response);
        return result;
      }
      if(!response.body||!response.body.getReader)throw new Error("Este navegador não oferece suporte ao recebimento progressivo.");
      const reader=response.body.getReader(),decoder=new TextDecoder();
      let buffer="",finalResult=null,stopAfterComplete=false;
      async function handleLine(line){
        if(!line.trim())return;
        let event;
        try{event=JSON.parse(line);}catch{throw new Error("O agente enviou um evento de geração inválido.");}
        if(event.type==="error"){
          const errors={
            rustingstrata_model_not_ready:"O modelo RustingStrata não está carregado ou não foi confirmado pelo servidor. Abra Modelos → Modelos experimentais e inicie o teste local.",
            rustingstrata_unavailable:"O servidor RustingStrata em 127.0.0.1:8087 não está respondendo. Reinicie o runtime no painel experimental.",
            rustingstrata_inference_failed:"RustingStrata recusou a inferência. Consulte os logs do runtime experimental.",
            rustingstrata_http_error:"RustingStrata retornou um erro HTTP. Consulte os logs do runtime experimental.",
            rustingstrata_empty_response:"RustingStrata encerrou a geração sem conteúdo.",
            rustingstrata_invalid_stream:"RustingStrata retornou um fluxo de eventos inválido.",
            rustingstrata_stream_incomplete:"A conexão com RustingStrata terminou antes da conclusão da resposta.",
            rustingstrata_response_too_large:"A resposta do RustingStrata ultrapassou o limite de segurança do Chat.",
            rustingstrata_file_generation_unsupported:"Geração estruturada de arquivos ainda não está habilitada no adaptador RustingStrata. Use Ollama para essa tarefa.",
            rustingstrata_attachments_unsupported:"RustingStrata ainda não oferece anexos nesta integração. Selecione Ollama para analisar arquivos.",
            llama_model_not_ready:"O modelo GGUF selecionado não está mais validado como ativo no llama.cpp. Abra Modelos, atualize o estado e valide a inferência novamente.",
            llama_model_not_validated:"O llama.cpp ainda não passou no smoke test para este GGUF. A conversa foi bloqueada.",
            llama_runtime_unavailable:"O servidor llama.cpp local não está saudável ou o serviço gerenciado deixou de responder.",
            llama_runtime_busy:"O llama.cpp está processando outra solicitação ou a fila local está cheia. Aguarde a solicitação ativa.",
            llama_chat_request_failed:"O llama.cpp não entregou uma resposta. O primeiro token pode estar demorando por leitura sob demanda; confira RAM, page faults e I/O no Zyphon.",
            llama_chat_stream_incomplete:"A conexão com o llama.cpp terminou antes da conclusão do fluxo.",
            llama_chat_empty_response:"O llama.cpp encerrou a geração sem conteúdo.",
            llama_chat_invalid_stream:"O llama.cpp retornou um fluxo de eventos inválido.",
            llama_think_unsupported:"O modo Think ainda não é implementado no adaptador llama.cpp. Desative Think para usar este backend.",
            ollama_unavailable:"O Ollama parou de responder. Inicie o runtime e tente novamente.",
            ollama_model_not_available:"O modelo não está mais disponível no Ollama. Atualize a lista de modelos.",
            invalid_chat_request:"A conversa excedeu os limites permitidos. Comece uma nova conversa.",
            invalid_file_request:"O pedido de geração de arquivos foi rejeitado pelo agente local.",
            ollama_file_generation_failed:"O Ollama não conseguiu concluir a geração estruturada. Tente novamente com um pedido menor.",
            ollama_output_token_limit:"O Ollama atingiu o orçamento de tokens de saída. O artefato ficou incompleto e não foi salvo.",
            generation_loop_detected:"O watchdog detectou repetição contínua na geração e interrompeu o processamento.",
            generation_timeout:"A geração excedeu o tempo máximo de segurança e foi interrompida.",
            generation_idle_timeout:"O Ollama ficou tempo demais sem produzir tokens. A geração foi interrompida.",
            generation_output_limit:"A geração excedeu o orçamento máximo de saída e foi interrompida.",
            ollama_invalid_file_json:"O modelo encerrou a geração com JSON incompleto. A resposta parcial não foi salva como arquivo.",
            ollama_single_file_limit_exceeded:"Você solicitou um único arquivo, mas o modelo retornou mais de um. Nenhum artefato foi salvo; tente novamente.",
            ollama_duplicate_file_name:"O modelo retornou arquivos com nomes repetidos. Nenhum artefato foi salvo; peça nomes distintos para cada arquivo.",
            ollama_invalid_artifact_edit_json:"O modelo não devolveu um plano de edição válido. O arquivo-base foi preservado.",
            artifact_edit_context_budget_exceeded:"O arquivo e o histórico excedem o orçamento seguro de contexto deste modelo. Nenhuma edição foi aplicada; selecione um trecho menor ou um modelo com mais contexto.",
            artifact_context_invalid:"A versão-base contém metadados ou conteúdo inválido. Nenhuma edição foi aplicada.",
            artifact_context_too_large:"O conjunto de arquivos excede o limite de edição segura. Nenhum arquivo foi alterado.",
            artifact_base_integrity_mismatch:"A integridade da versão-base não confere. Reabra o arquivo gerado antes de editar.",
            artifact_edit_target_not_allowed:"O modelo tentou alterar um arquivo fora do escopo autorizado. Nenhuma edição foi aplicada.",
            artifact_patch_invalid:"O plano de edição veio incompleto ou malformado. A versão-base foi preservada.",
            artifact_patch_anchor_missing:"Não foi possível localizar exatamente um dos trechos que o modelo pretendia alterar. Nenhuma edição foi aplicada.",
            artifact_patch_anchor_ambiguous:"Um trecho aparece mais de uma vez. A edição foi bloqueada para evitar alterar o local errado.",
            artifact_patch_overlap:"As alterações propostas se sobrepõem. Nenhuma edição foi aplicada.",
            artifact_patch_validation_failed:"A alteração introduziria novos erros estáticos. A versão-base foi preservada.",
            artifact_patch_too_large:"Uma operação excede o limite de edição segura. Nenhuma alteração foi aplicada.",
            artifact_edit_no_changes:"Não foi possível identificar uma alteração pontual segura. Especifique melhor o arquivo ou o trecho desejado.",
            ollama_stream_error:"O Ollama interrompeu o fluxo: "+String(event.detail||"sem diagnóstico adicional"),
            ollama_http_error:"Erro retornado pelo Ollama: "+String(event.detail||"verifique os logs locais"),
            ollama_think_unsupported:"Este modelo ou esta versão do Ollama não oferece suporte ao modo Think. Desative o Think ou selecione um modelo compatível. Detalhe: "+String(event.detail||""),
            ollama_generation_failed:"A geração foi interrompida pelo Ollama.",
            ollama_stream_incomplete:"A conexão terminou antes do Ollama confirmar a conclusão.",
            ollama_response_too_large:"A resposta excedeu o limite de segurança do IAlocal.",
            file_generation_failed:"O agente não conseguiu montar os arquivos.",
            invalid_avatar_control:"A configuração de controle facial do avatar é inválida.",
            chat_failed:"O Agent encontrou uma falha interna durante o processamento"+(event.detail?" ("+String(event.detail)+")":"")+". O texto foi mantido para nova tentativa. Consulte o log local do IAlocal Agent.",
            attachment_context_budget_exceeded:"Os anexos inteiros excedem o orçamento conservador de contexto. Nenhum conteúdo foi cortado; divida os arquivos ou envie somente os trechos necessários.",
            attachment_processing_busy:"O processamento de anexos já está ocupado por outra conversa. Tente enviar novamente em instantes.",
            attachment_not_found:"Um anexo não pertence a esta conversa ou já foi removido.",
            attachment_expired:"Um anexo expirou. Remova-o e envie o arquivo novamente.",
            attachment_integrity_mismatch:"A integridade de um anexo mudou desde o envio. O conteúdo não foi usado.",
            attachment_invalid_json:"Um arquivo JSON contém sintaxe inválida.",
            attachment_invalid_csv:"Um arquivo CSV contém estrutura inválida.",
            attachment_json_complexity_limit:"O JSON excede os limites estruturais de profundidade ou elementos do IAlocal.",
            attachment_csv_complexity_limit:"O CSV excede os limites de linhas, células ou tamanho de campo do IAlocal.",
            attachment_large_structured_file_requires_streaming_validator:"Este arquivo JSON/CSV é grande demais para a validação integral atual. O indexador não ignorou as regras estruturais; a validação em fluxo ainda está pendente.",
            attachment_index_corrupt:"O índice local do anexo está corrompido e precisa ser reconstruído.",
            attachment_index_storage_failed:"Não foi possível gravar o índice local do anexo. Verifique espaço e permissões do armazenamento.",
            attachment_index_build_failed:"O IAlocal não conseguiu concluir a indexação do anexo.",
            attachment_index_not_ready:"O índice do anexo ainda não está íntegro ou pronto para consulta.",
            attachment_index_integrity_mismatch:"A integridade do índice ou dos segmentos do anexo não confere.",
            unsafe_attachment_index:"O caminho do índice do anexo não passou na validação de segurança.",
            attachment_invalid_encoding:"O anexo contém bytes que não formam UTF-8 válido.",
            attachment_binary_content_not_supported:"Este fluxo de inspeção aceita somente arquivos textuais UTF-8.",
            attachment_processor_dependency_missing:"Este formato requer Poppler e/ou Tesseract instalados localmente. Consulte a documentação de processamento de arquivos.",
            attachment_processing_timeout:"O processamento excedeu o tempo limite de segurança. Tente um arquivo menor ou menos páginas.",
            attachment_media_parse_failed:"Não foi possível interpretar o arquivo. Verifique se ele está íntegro e não está protegido.",
            attachment_pdf_encrypted:"PDF protegido por senha não é aceito para extração.",
            attachment_pdf_page_limit:"O PDF excede o limite de páginas suportado pelo processador local.",
            attachment_pdf_no_text:"Não foi possível extrair texto deste PDF. Verifique a qualidade do scan e os idiomas OCR instalados.",
            attachment_ocr_no_text:"O OCR local não identificou texto legível nesta imagem.",
            attachment_ocr_language_missing:"Instale os dados de idioma português (por) e inglês (eng) do Tesseract para usar o OCR.",
            attachment_invalid_media_signature:"A assinatura do arquivo não corresponde à extensão informada.",
            attachment_processor_not_supported:"O formato do anexo ainda não possui um processador compatível.",
            attachments_not_supported_for_file_generation:"A geração estruturada ainda não aceita anexos como entrada."
          };
          let errorMessage=errors[event.error]||event.error||"Falha durante a geração.";
          if(event.details?.repair_attempted){
            const baseError=errors[event.error]||"A geração do arquivo não foi aprovada.";
            const initialDiagnostic=formatArtifactReleaseGateDiagnostic(event.details);
            const repairDiagnostic=event.details.repair_validation
              ?formatArtifactReleaseGateDiagnostic({validation:event.details.repair_validation}):"";
            const diagnostic=[initialDiagnostic,
              repairDiagnostic&&repairDiagnostic!==initialDiagnostic?"Falha na revalidação: "+repairDiagnostic:""
            ].filter(Boolean).join(" | ");
            errorMessage=baseError+" A tentativa controlada de reparo também falhou. "+diagnostic;
          }else if(event.error==="ollama_file_generation_failed"&&event.details){
            errorMessage="A geração não foi aprovada após a tentativa controlada de reparo. "+formatArtifactReleaseGateDiagnostic(event.details);
          }else if(event.error==="chat_artifact_release_gate_failed"||event.error==="ollama_artifact_bundle_validation_failed"||event.error==="development_pack_artifact_validation_failed"||event.error==="development_pack_artifact_repair_failed"){
            const diagnostic=formatArtifactReleaseGateDiagnostic(event.details);
            errorMessage="O artefato foi bloqueado pela validação independente. "+diagnostic;
          }else if(event.error==="chat_artifact_browser_verifier_unavailable"||event.error==="development_pack_browser_verifier_unavailable"){
            errorMessage="O verificador Chromium não está disponível para esta geração. Instale o runtime isolado do Playwright e reinicie o Agent. "+formatArtifactReleaseGateDiagnostic(event.details);
          }else if(event.error==="development_pack_specialist_failed"&&event.details){
            const details=event.details;
            const specialist=String(details.specialist||"especialista desconhecido");
            const stage=String(details.stage||"etapa não identificada");
            const model=String(details.model||"modelo não identificado");
            const cause=String(details.cause||details.cause_type||"sem diagnóstico do runtime");
            errorMessage="A equipe foi interrompida em "+stage+" ("+specialist+", "+model+"). Motivo informado pelo Ollama: "+cause;
          }else if(event.error==="development_pack_empty_specialist_response"&&event.details){
            errorMessage="O especialista "+String(event.details.specialist||"selecionado")+" encerrou a etapa sem produzir conteúdo. O pacote foi interrompido para não passar uma resposta vazia adiante.";
          }else if(event.error==="development_pack_prompt_exceeds_context"&&event.details){
            const stage=String(event.details.stage||"etapa atual");
            const context=Number(event.details.context_window_tokens)||0;
            const estimated=Number(event.details.estimated_prompt_tokens)||0;
            errorMessage="A etapa "+stage+" não cabe na janela segura de contexto do modelo ("+context.toLocaleString("pt-BR")+" tokens; estimativa do pedido: "+estimated.toLocaleString("pt-BR")+"). O pedido original foi preservado. Reduza o material solicitado ou selecione um modo Think com menor reserva de saída.";
          }
          if(event.error==="ollama_output_token_limit"&&event.details){
            const diagnostic=event.details.repair_validation||event.details;
            const limit=Number(diagnostic.output_token_limit)||0;
            const generated=Number(diagnostic.generated_tokens)||0;
            const context=Number(diagnostic.context_window_tokens)||0;
            const repairs=Number(event.details.repair_attempts)||0;
            errorMessage="A geração estruturada atingiu o limite de saída"+(limit?" ("+limit.toLocaleString("pt-BR")+" tokens)":"")+
              (generated?" após gerar "+generated.toLocaleString("pt-BR")+" tokens":"")+
              (context?" dentro de uma janela configurada de "+context.toLocaleString("pt-BR")+" tokens":"")+
              ". Isso não comprova estouro do contexto de entrada. O JSON incompleto foi descartado."+
              (repairs?" O IAlocal tentou "+repairs.toLocaleString("pt-BR")+" recuperação(ões) compacta(s), mas o limite continuou sendo atingido.":"")+
              " Reduza o escopo ou divida a entrega em etapas.";
          }
          if(event.error==="attachment_context_budget_exceeded"&&event.details){
            const estimated=Number(event.details.estimated_total_with_reserve)||0;
            const windowTokens=Number(event.details.context_window_tokens)||0;
            if(estimated>0&&windowTokens>0){
              errorMessage="O conteúdo integral dos anexos foi estimado em "+estimated.toLocaleString("pt-BR")+" tokens, mas o orçamento seguro atual é de "+windowTokens.toLocaleString("pt-BR")+" tokens. Nenhum conteúdo foi cortado. Use um modelo com maior capacidade de contexto ou envie os arquivos em partes menores.";
            }
          }
          throw new Error(errorMessage);
        }
        if(event.type==="complete")finalResult=event.result||null;
        await onEvent?.(event);
        if(event.type==="complete"&&options.stopAfterComplete===true){
          stopAfterComplete=true;
          // The avatar observer owns the cloned stream branch and continues to
          // receive the post-completion avatar_emotion event.
          void reader.cancel().catch(()=>{});
        }
      }
      try{
        while(true){
          const part=await reader.read();
          if(part.done)break;
          buffer+=decoder.decode(part.value,{stream:true});
          const lines=buffer.split("\n");buffer=lines.pop()||"";
          for(const line of lines){
            await handleLine(line);
            if(stopAfterComplete)break;
          }
          if(stopAfterComplete)break;
        }
        if(!stopAfterComplete){
          buffer+=decoder.decode();
          if(buffer.trim())await handleLine(buffer);
        }
      }catch(error){
        try{await reader.cancel();}catch{}
        throw error;
      }
      if(!finalResult)throw new Error("O agente encerrou a conexão sem confirmar a conclusão da geração.");
      return finalResult;
    }
    async function readResponse(response){
      let result={};
      try{result=await response.json();}catch{}
      if(!response.ok){
        const errors={
          rustingstrata_model_not_ready:"O modelo RustingStrata não está carregado ou não foi confirmado pelo servidor. Abra Modelos → Modelos experimentais e inicie o teste local.",
          rustingstrata_unavailable:"O servidor RustingStrata em 127.0.0.1:8087 não está respondendo. Reinicie o runtime no painel experimental.",
          rustingstrata_inference_failed:"RustingStrata recusou a inferência. Consulte os logs do runtime experimental.",
          rustingstrata_http_error:"RustingStrata retornou um erro HTTP. Consulte os logs do runtime experimental.",
          rustingstrata_empty_response:"RustingStrata encerrou a geração sem conteúdo.",
          rustingstrata_file_generation_unsupported:"Geração estruturada de arquivos ainda não está habilitada no adaptador RustingStrata. Use Ollama para essa tarefa.",
          rustingstrata_attachments_unsupported:"RustingStrata ainda não oferece anexos nesta integração. Selecione Ollama para analisar arquivos.",
          ollama_unavailable:"O Ollama parou de responder. Inicie o runtime e tente novamente.",
          ollama_model_not_available:"O modelo não está mais disponível no Ollama. Atualize a lista de modelos.",
          invalid_chat_request:"A conversa excedeu os limites permitidos. Comece uma nova conversa.",
          invalid_file_request:"O pedido de geração de arquivos foi rejeitado pelo agente local.",
          ollama_file_generation_failed:"O Ollama não conseguiu gerar os arquivos estruturados. Tente novamente ou peça um arquivo menor.",
          ollama_single_file_limit_exceeded:"Você solicitou um único arquivo, mas o modelo retornou mais de um. Nenhum artefato foi salvo; tente novamente.",
          ollama_duplicate_file_name:"O modelo retornou arquivos com nomes repetidos. Nenhum artefato foi salvo; peça nomes distintos para cada arquivo.",
          ollama_think_unsupported:"Este modelo ou esta versão do Ollama não oferece suporte ao modo Think. Desative o Think ou selecione um modelo compatível.",
          ollama_http_error:"Erro retornado pelo Ollama: "+String(result.detail||"verifique os logs locais"),
          method_not_allowed:"O IAlocal Agent precisa ser atualizado para a versão 0.9.0 para transmitir a geração em tempo real.",
          file_generation_failed:"O agente local não conseguiu montar os arquivos. Verifique os logs do IAlocal Agent.",
          python_runtime_unavailable:"Runtime Python indisponível. Atualize o IAlocal Agent 0.9.0 e verifique o systemd do usuário."
        };
        throw new Error(errors[result.error]||result.error||("HTTP "+response.status));
      }
      return result;
    }
    let flushPendingStreamRender=()=>{};
    try{
    if(imageRequested){
      const sourceBackend=imageEditSource?.backend||"";
      const runtimeSelection=imageEditSource
        ?{model_type:sourceBackend==="stable-diffusion.cpp"?"stable-diffusion.cpp":"checkpoint"}
        :imageModelSelection();
      const runtimeSelectionResult=await ensureImageRuntime(runtimeSelection,{
        preferComfyUi:Boolean(imageEditSource&&sourceBackend==="ComfyUI")
      });
      const selectedImage=imageEditSource
        ?window.IAlocalChatImageGeneration.resolveImageEditModelSelection(
          imageEditSource,getImageEditModelHint(imageEditSource),availableImageModels
        )
        :runtimeSelectionResult;
      if(!selectedImage){
        throw new Error(sourceBackend==="stable-diffusion.cpp"
          ?"O checkpoint que gerou esta imagem não está mais disponível no executor Vulkan. Reative o mesmo modelo no Estúdio antes de editar."
          :"O modelo que gerou esta imagem não está mais disponível no ComfyUI. Reative o mesmo modelo no Estúdio antes de editar.");
      }
      const imageLabel=selectedImage.label||selectedImage.name;
      const useVulkan=selectedImage.model_type==="stable-diffusion.cpp";
      const backendLabel=useVulkan?"stable-diffusion.cpp · Vulkan":"ComfyUI";
      const imagePrompt=imageEditSource
        ?"Use the supplied image as the fixed visual base. Preserve the same scene identity, spatial layout, exact placement of existing trees and objects, camera angle, framing, perspective, background, lighting, palette and recognizable details. Do not replace, rearrange, restage or redesign existing elements. Change only what is necessary for the requested edit and integrate it naturally. Keep the original scene recognizable at first glance. Requested edit: "+effectiveContent
        :effectiveContent;
      setThinking(true,(imageEditSource?"Editando imagem com ":"Enviando prompt ao executor visual · ")+imageLabel);
      setCognitiveStatus(imageEditSource?"Edição da imagem de referência":"Executor visual local",backendLabel+" · "+imageLabel,"active");
      setNotice(imageEditSource
        ?"Enviando a imagem anterior e as alterações solicitadas ao "+backendLabel+"…"
        :"Enviando o pedido ao "+backendLabel+" usando "+imageLabel+"…");
      const imagePreferences=getImageGenerationSettings();
      const generationPayload=useVulkan?{
        backend:"stable-diffusion.cpp",
        model:selectedImage.model,
        prompt:imagePrompt,
        ...(imageEditSource?{
          source_image:imageEditSource,
          edit_strength:Number(imageEditStrengthSelect?.value||0.30)
        }:{width:512,height:512}),
        negative_prompt:imagePreferences.chat_negative_prompt,
        width:imagePreferences.chat_width,height:imagePreferences.chat_height,
        steps:imagePreferences.chat_steps,cfg:imagePreferences.chat_cfg,seed:imagePreferences.chat_seed===0?-1:imagePreferences.chat_seed
      }:{
        backend:"comfyui",
        prompt:imagePrompt,
        ...(imageEditSource?{
          source_image:imageEditSource,
          edit_strength:Number(imageEditStrengthSelect?.value||0.30)
        }:{}),
        model_type:selectedImage.model_type,
        ...(selectedImage.model_type==="diffusers"?{model:selectedImage.model}:{checkpoint:selectedImage.name}),
        negative_prompt:imagePreferences.chat_negative_prompt,
        width:imagePreferences.chat_width,height:imagePreferences.chat_height,
        steps:imagePreferences.chat_steps,cfg:imagePreferences.chat_cfg,seed:imagePreferences.chat_seed
      };
      const queued=await imageJsonRequest("/generate",{
        method:"POST",signal:generationController.signal,body:JSON.stringify(generationPayload)
      });
      if(typeof queued.prompt_id!=="string"||queued.status!=="queued"){
        throw new Error(backendLabel+" não confirmou o enfileiramento da geração.");
      }
      setThinking(true,(imageEditSource?"Edição na fila · ":"Imagem na fila · ")+imageLabel);
      setCognitiveStatus(imageEditSource?"Edição visual em execução":"Geração visual em execução","Prompt aceito por "+backendLabel+" · aguardando saída.","active");
      let completedImage=null;
      const maxAttempts=useVulkan?900:180;
      for(let attempt=0;attempt<maxAttempts;attempt+=1){
        await new Promise(resolve=>window.setTimeout(resolve,2000));
        const history=await imageJsonRequest("/history/"+encodeURIComponent(queued.prompt_id),{
          method:"GET",signal:generationController.signal
        });
        if(history.status==="failed"){
          throw new Error(history.error||"O backend visual marcou a geração como falha. Consulte os logs locais.");
        }
        if(history.status==="completed"&&Array.isArray(history.images)&&history.images.length){
          const reference=window.IAlocalChatImageGeneration.normalizeImageReference(history.images[0]);
          if(!reference)throw new Error("O executor retornou uma referência de imagem inválida.");
          const query=new URLSearchParams({filename:reference.filename,subfolder:reference.subfolder,type:"output"});
          const imageResponse=await fetch(CHAT_IMAGE_BASE_URL+"/view?"+query.toString(),{
            method:"GET",mode:"cors",credentials:"omit",cache:"no-store",
            headers:{"X-IAlocal-Client":"web-v1"},targetAddressSpace:"loopback",
            signal:generationController.signal
          });
          if(!imageResponse.ok)throw new Error("O backend concluiu o job, mas o arquivo não pôde ser recuperado pelo Agent.");
          const blob=await imageResponse.blob();
          if(!window.IAlocalChatImageGeneration.isSupportedImageMime(blob.type)||!blob.size||blob.size>20*1024*1024){
            throw new Error("A saída do backend não passou pela validação de formato ou tamanho (limite de 20 MiB).");
          }
          const key=imageReferenceKey(reference);
          const previousUrl=chatImageObjectUrls.get(key);
          if(previousUrl)URL.revokeObjectURL(previousUrl);
          chatImageObjectUrls.set(key,URL.createObjectURL(blob));
          completedImage=reference;
          break;
        }
        if(attempt%5===0){
          const elapsed=(attempt+1)*2;
          setThinking(true,backendLabel+" gerando imagem · "+elapsed+" s");
          setCognitiveStatus(imageEditSource?"Edição visual em execução":"Geração visual em execução",elapsed+" s · "+imageLabel,"active");
          setNotice(backendLabel+(imageEditSource?" está editando a imagem":" está gerando a imagem")+" · "+elapsed+" s.");
        }
      }
      if(!completedImage){
        throw new Error(backendLabel+" não concluiu a geração dentro do limite de acompanhamento.");
      }
      const assistant={
        id:createChatId(),
        role:"assistant",
        content:(imageEditSource?"Imagem editada localmente com ":"Imagem gerada localmente com ")+imageLabel+" via "+backendLabel+".",
        generatedAt:Date.now(),
        model:backendLabel+" · "+imageLabel,
        image:{
          ...completedImage,model:imageLabel,seed:Number(queued.seed)||0,
          backend:useVulkan?"stable-diffusion.cpp":"ComfyUI"
        },
        activity:[...cognitiveEvents,{
          label:imageEditSource?"Edição de imagem concluída":"Geração de imagem concluída",
          detail:backendLabel+" · "+imageLabel+" · "+(imageEditSource?"dimensões da referência preservadas":"512×512"),
          kind:"done"
        }].slice(-12)
      };
      state.messages.push(assistant);
      state.messages=state.messages.slice(-40);
      pinnedChatImageReference=window.IAlocalChatImageGeneration?.normalizeImageEditSource(assistant.image,assistant.model)||null;
      activeConversation.imageEditReference=pinnedChatImageReference;
      saveChatState(state);
      updateChatImageReferenceBar();
      renderMessages();
      finishCognitivePanel(
        imageEditSource?"Imagem editada":"Imagem gerada",
        backendLabel+" · "+imageLabel+" · "+(imageEditSource?"dimensões originais preservadas":"512×512")+".",
        "done"
      );
      setNotice((imageEditSource?"Imagem editada":"Imagem gerada")+" e adicionada à conversa · "+backendLabel+" · "+imageLabel+".");
    }else if(fileRequested){
        setThinking(true,"Ollama está gerando os arquivos solicitados…");
        setNotice("O Ollama está trabalhando na geração dos arquivos. Isso pode levar alguns minutos…");
        setThinking(true,artifactEditRequested?"Ollama está analisando âncoras e preparando um patch mínimo…":"Ollama está gerando os arquivos solicitados…");
        setNotice(artifactEditRequested
          ?"O Ollama está preparando alterações localizadas. Nenhum trecho será substituído sem correspondência exata."
          :"O Ollama está trabalhando na geração dos arquivos. Isso pode levar alguns minutos…");
        const requestMessages=state.messages.slice(-39).map(item=>{
          if(item.role==="assistant"&&Array.isArray(item.files)&&item.files.length){
            if(artifactEditRequested){
              return {id:item.id,role:"assistant",content:item.summary||item.content||"Artefato anterior nesta conversa."};
            }
            const fileContext=item.files.map(file=>"\n\nArquivo anterior: "+file.filename+" ("+file.language+")\n"+"\x60\x60\x60"+(file.language||"")+"\n"+file.content+"\n"+"\x60\x60\x60").join("");
            return {id:item.id,role:"assistant",content:(item.summary||item.content||"Arquivos gerados anteriormente.")+fileContext};
          }
          return {id:item.id,role:item.role,content:item.content};
        });
        const assistantMessageId=createChatId();
        const requestPayload={
          model:selected.name,messages:requestMessages,think:thinkEnabled,
          conversation_id:activeConversation.id,assistant_message_id:assistantMessageId
        };
        if(artifactEditRequested)requestPayload.artifact_context=artifactEditContext;
        const response=await fetch(CHAT_FILES_STREAM_URL,{
          method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
          headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
          targetAddressSpace:"loopback",signal:generationController.signal,
          body:JSON.stringify(requestPayload)
        });
        const result=await readEventStream(response,event=>{
          if(event.type==="status"){
            if(event.phase==="model_loading"){
              modelActivityLabel="Preparando o modelo na memória";
            }else if(event.phase==="model_ready"){
              modelActivityLabel="Modelo pronto; organizando sua solicitação";
            }else if(event.phase==="planning_edit"){
              modelActivityLabel="Preparando as alterações do arquivo";
            }else{
              modelActivityLabel=event.message||"Preparando os arquivos";
            }
            setThinking(true,modelActivityLabel);
            setCognitiveStatus("Preparando sua solicitação",modelActivityLabel,"active");
            setNotice(modelActivityLabel+".");
          }
          if(event.type==="thinking"){
            modelActivityLabel="Planejando a solução";
            setThinking(true,"O modelo está planejando a solução…");
            setCognitiveStatus("Planejando a solução","O modelo está analisando o pedido antes de montar os arquivos.","active");
            setNotice("O modelo está trabalhando no planejamento. Os arquivos serão exibidos depois de montados e conferidos.");
          }
          if(event.type==="metrics"){
            if(event.phase==="streaming"||event.phase==="complete")updateCognitiveMetrics(event);
            if(event.phase==="first_activity"){
              modelActivityLabel="Planejando a solução";
              const elapsed=Number.isFinite(event.first_activity_ms)
                ?(event.first_activity_ms/1000).toFixed(1).replace(".",",")+" s":"";
              setThinking(true,"O modelo está planejando a solução…");
              setCognitiveStatus("Planejamento iniciado",elapsed?"O modelo começou a trabalhar após "+elapsed+".":"O modelo começou a trabalhar.","active");
              setNotice("O modelo está organizando a solução antes de montar os arquivos.");
            }else if(event.phase==="first_fragment"){
              modelActivityLabel="Montando os arquivos";
              setThinking(true,"Montando os arquivos…");
              setCognitiveStatus("Montando os arquivos","O modelo começou a produzir o conteúdo solicitado.","active");
              setNotice("O conteúdo começou a ser produzido. Vou conferir os arquivos antes de disponibilizá-los.");
            }else if(event.phase==="complete"){
              modelActivityLabel="Conferindo os arquivos";
              setThinking(true,"Conferindo os arquivos gerados…");
              setCognitiveStatus("Conferindo os arquivos","A geração terminou. Estou validando a estrutura antes de liberar os arquivos.","active");
              setNotice("O conteúdo foi gerado. Estou conferindo os arquivos antes de disponibilizá-los.");
            }
          }
          if(event.type==="progress"){
            modelActivityLabel="Montando os arquivos";
            streamedChars=Number(event.received_chars||0);
            setThinking(true,"Montando os arquivos…");
            updateCognitiveProgress("Montando os arquivos","O modelo está produzindo o conteúdo solicitado.");
            setNotice(artifactEditRequested
              ?"As alterações estão sendo preparadas. Vou conferir os trechos e a integridade antes de atualizar o arquivo."
              :"Os arquivos estão sendo montados. Vou conferir o resultado antes de disponibilizá-lo.");
          }
        });
        if(!Array.isArray(result.files)||!result.files.length||result.files.length>12)throw new Error("O agente retornou uma estrutura de arquivos inválida.");
        if(artifactEditRequested){
          if(result.edit_mode!=="surgical"||!Array.isArray(result.file_edits)||!result.file_edits.length){
            throw new Error("O agente não confirmou uma edição cirúrgica válida. A versão-base foi preservada.");
          }
          if(result.files.length!==artifactEditContext.length)throw new Error("O conjunto de arquivos retornado não corresponde à versão-base.");
          const sourceByName=new Map(artifactEditContext.map(file=>[file.filename.toLowerCase(),file]));
          for(const file of result.files){
            const base=sourceByName.get(String(file?.filename||"").toLowerCase());
            if(!base||typeof file.content!=="string")throw new Error("O conjunto de arquivos retornado diverge da versão-base.");
            const edit=file.edit;
            if(edit?.mode==="surgical"){
              if(!base.editable||!/^[a-f0-9]{64}$/.test(edit.base_sha256||"")||!/^[a-f0-9]{64}$/.test(edit.result_sha256||"")||!Number.isInteger(Number(edit.operation_count))||Number(edit.operation_count)<1){
                throw new Error("Os metadados de integridade da edição não passaram na conferência.");
              }
              if(!window.crypto?.subtle)throw new Error("Este navegador não oferece SHA-256 WebCrypto para confirmar a integridade da edição.");
              const digest=async text=>{
                const data=await window.crypto.subtle.digest("SHA-256",new TextEncoder().encode(String(text)));
                return Array.from(new Uint8Array(data),byte=>byte.toString(16).padStart(2,"0")).join("");
              };
              if(await digest(base.content)!==edit.base_sha256||await digest(file.content)!==edit.result_sha256){
                throw new Error("A integridade SHA-256 da versão-base ou do resultado não confere.");
              }
            }else if(file.content!==base.content){
              throw new Error("Um arquivo foi alterado sem uma operação cirúrgica rastreável.");
            }
          }
        }
        const files=result.files.filter(file=>
          file&&typeof file.filename==="string"&&typeof file.language==="string"&&
          typeof file.content==="string"&&file.content.trim()
        );
        if(files.length!==result.files.length)throw new Error("Um dos arquivos retornados veio sem conteúdo.");
        setCognitiveStatus("Validando arquivos","Conferindo a estrutura e os resultados da validação estática.","active");
        const assistant={
          id:result.conversation_message_id||assistantMessageId,
          role:"assistant",
          content:result.summary||String(files.length)+(artifactEditRequested?" arquivo(s) atualizado(s).":" arquivo(s) gerado(s)."),
          summary:result.summary||"",
          files,
          ...(artifactEditRequested?{fileEditMode:"surgical",snapshotId:result.snapshot_id||""}:{}),
          generatedAt:Date.now(),
          model:selected.name,
          eval_count:result.eval_count||0,
          prompt_eval_count:result.prompt_eval_count||0,
          context_plan:result.context_plan||null,
          performance:result.metrics||null,
          load_duration_ms:Number.isFinite(result.metrics?.load_duration_ms)?result.metrics.load_duration_ms:null,
          prompt_eval_duration_ms:Number.isFinite(result.metrics?.prompt_eval_duration_ms)?result.metrics.prompt_eval_duration_ms:null,
          generation_duration_ms:Number.isFinite(result.metrics?.generation_duration_ms)?result.metrics.generation_duration_ms:null,
          observed_output_tokens_per_second:Number.isFinite(result.metrics?.observed_output_tokens_per_second)?result.metrics.observed_output_tokens_per_second:null,
          thinking:result.thinking||"",
          validation:result.validation||null,
          repair:result.repair||{attempted:false,attempts:1},
          activity:[...cognitiveEvents,{label:result.repair?.attempted?"Arquivos corrigidos e revalidados":"Arquivos conferidos",detail:files.length+" arquivo(s) pronto(s) para uso.",kind:"done"}].slice(-12)
        };
        state.messages.push(assistant);
        if(artifactEditRequested&&selectedRuntimeArtifact){
          const activeRevision=files.find(file=>file.edit?.mode==="surgical"
            &&file.filename.toLowerCase()===String(selectedRuntimeArtifact.filename||"").toLowerCase());
          if(activeRevision)setRuntimeArtifact(activeRevision,files);
        }
        try{
          const libraryFiles=artifactEditRequested?files.filter(file=>file.edit?.mode==="surgical"):files;
          await saveGeneratedFilesToLibrary(libraryFiles,activeConversation,assistant.generatedAt,
            {snapshotId:assistant.snapshotId||""});
        }
        catch(error){console.warn("IAlocal: biblioteca local indisponível.",error);}
        state.messages=state.messages.slice(-40);saveChatState(state);renderMessages();
        const completedMessage=state.messages[state.messages.length-1];
        speakCompletedAssistantMessage(completedMessage,speechContextPromise);
        const validation=result.validation||{};
        const validationText=validation.status==="failed"?"Validação encontrou erros":validation.status==="passed_with_warnings"?"Validação encontrou pontos de atenção":"Verificações estáticas aprovadas";
        finishCognitivePanel(artifactEditRequested?"Edição cirúrgica concluída":"Geração concluída",
          artifactEditRequested?(result.operation_count||0)+" operação(ões) pontual(is) em "+result.file_edits.length+" arquivo(s) · "+validationText+"."
            :files.length+" arquivo(s) · "+validationText+".","done");
        const generationSpeed=Number.isFinite(result.metrics?.observed_output_tokens_per_second)
          ?Math.round(result.metrics.observed_output_tokens_per_second):0;
        const performanceNote=generationSpeed>0
          ?" · ritmo médio "+generationSpeed.toLocaleString("pt-BR")+" tokens/s":"";
        setNotice(artifactEditRequested
          ?"Arquivo atualizado · "+(result.operation_count||0)+" alteração(ões) conferidas · "+validationText+performanceNote+"."
          :"Arquivos prontos · "+files.length+" arquivo(s) · "+validationText+performanceNote+".");
      }else{
        let uploaded=[];
        if(pendingFiles.length){
          setThinking(true,"Enviando anexos ao armazenamento local…");
          setNotice("Enviando "+pendingFiles.length+" anexo(s) ao agente local…");
          uploaded=await uploadStagedAttachments(pendingFiles.map(item=>item.file));
          if(uploaded.length!==pendingFiles.length)throw new Error("O Agent não confirmou todos os anexos enviados.");
        }
        messageAttachmentReferences=normalizeChatAttachmentReferences([...existingAttachments,...uploaded]);
        if(messageAttachmentReferences.length){
          pendingUserMessage.attachments=messageAttachmentReferences;
          activeConversation.attachments=[];
          const sentFileKeys=new Set(pendingFiles.map(item=>item.key));
          stagedAttachments=stagedAttachments.filter(item=>!sentFileKeys.has(item.key));
          attachmentsMovedToMessage=true;
          renderChatAttachments();
          saveChatState(state);
          const messageIndex=state.messages.indexOf(pendingUserMessage);
          const messageNode=messagesNode.querySelectorAll(".chat-message")[messageIndex];
          if(messageNode)renderChatMessageAttachments(messageNode,pendingUserMessage);
        }
        if(autoSpeakEnabled&&speechContextPromise&&window.IAlocalLiveSpeech){
          try{
            liveSpeech=window.IAlocalLiveSpeech.createSession({
              url:CHAT_SPEECH_URL,
              contextPromise:speechContextPromise,
              generationSignal:generationController.signal,
              maxQueuedSegments:4,
              maxAudioAheadSeconds:7,
              onStatus:event=>{
                if(event.type==="first_audio"){
                  setNotice("Resposta sendo narrada enquanto o modelo continua gerando o texto.");
                }else if(event.type==="error"){
                  if(liveSpeechSession===liveSpeech)liveSpeechSession=null;
                  liveSpeechFailedBeforeAudio=event.metrics?.first_audio_ms===null;
                  if(textGenerationCompleted&&liveSpeechFailedBeforeAudio&&!fallbackSpeechStarted&&completedMessage){
                    fallbackSpeechStarted=true;
                    speakCompletedAssistantMessage(completedMessage,speechContextPromise);
                  }
                  setNotice("A síntese de voz encontrou uma falha. O texto continuará disponível e poderá ser reproduzido novamente.");
                }else if(event.type==="complete"){
                  if(liveSpeechSession===liveSpeech)liveSpeechSession=null;
                }
              }
            });
            liveSpeechSession=liveSpeech;
          }catch(_error){
            liveSpeech=null;
            setNotice("A voz simultânea não pôde ser iniciada. A resposta será gerada normalmente.");
          }
        }
        let pendingSpeechText="",speechPumpRunning=false,speechFinishRequested=false,speechFinishStarted=false;
        function startLiveSpeechPump(){
          if(speechPumpRunning||!liveSpeech)return;
          if(!pendingSpeechText&&(!speechFinishRequested||speechFinishStarted))return;
          speechPumpRunning=true;
          const activeSpeech=liveSpeech;
          void (async()=>{
            try{
              while(liveSpeech===activeSpeech&&pendingSpeechText){
                const part=pendingSpeechText.slice(0,1024);
                pendingSpeechText=pendingSpeechText.slice(part.length);
                await activeSpeech.pushText(part);
                if(activeSpeech.getMetrics().segments_queued>0)liveSpeechQueued=true;
              }
              if(liveSpeech===activeSpeech&&speechFinishRequested&&!speechFinishStarted){
                speechFinishStarted=true;
                void Promise.resolve(activeSpeech.finish()).then(()=>{
                  if(activeSpeech.getMetrics().segments_queued>0)liveSpeechQueued=true;
                }).catch(()=>{
                  liveSpeechFailedBeforeAudio=activeSpeech.getMetrics().first_audio_ms===null;
                  if(liveSpeechSession===activeSpeech)liveSpeechSession=null;
                  if(textGenerationCompleted&&liveSpeechFailedBeforeAudio&&!fallbackSpeechStarted&&completedMessage){
                    fallbackSpeechStarted=true;
                    speakCompletedAssistantMessage(completedMessage,speechContextPromise);
                  }
                });
              }
            }catch(_error){
              if(liveSpeech===activeSpeech){
                liveSpeechFailedBeforeAudio=activeSpeech.getMetrics().first_audio_ms===null;
                if(liveSpeechSession===activeSpeech)liveSpeechSession=null;
                activeSpeech.cancel("streaming_speech_failed");
                liveSpeech=null;
                if(textGenerationCompleted&&liveSpeechFailedBeforeAudio&&!fallbackSpeechStarted&&completedMessage){
                  fallbackSpeechStarted=true;
                  speakCompletedAssistantMessage(completedMessage,speechContextPromise);
                }
              }
              pendingSpeechText="";
            }finally{
              speechPumpRunning=false;
              if(liveSpeech&&(pendingSpeechText||(speechFinishRequested&&!speechFinishStarted))){
                startLiveSpeechPump();
              }
            }
          })();
        }
        function queueLiveSpeechText(fragment){
          if(!liveSpeech||!fragment)return;
          pendingSpeechText+=fragment;
          liveSpeechQueued=true;
          if(pendingSpeechText.length>32768){
            const activeSpeech=liveSpeech;
            liveSpeech=null;pendingSpeechText="";
            liveSpeechFailedBeforeAudio=activeSpeech.getMetrics().first_audio_ms===null;
            activeSpeech.cancel("streaming_speech_backlog_limit");
            if(textGenerationCompleted&&liveSpeechFailedBeforeAudio&&!fallbackSpeechStarted&&completedMessage){
              fallbackSpeechStarted=true;
              speakCompletedAssistantMessage(completedMessage,speechContextPromise);
            }
            return;
          }
          if(pendingSpeechText.length>=128||/[.!?][\s"'”’)}\]]*$/.test(pendingSpeechText)){
            startLiveSpeechPump();
          }
        }
        function finishLiveSpeechQueue(){
          if(!liveSpeech)return;
          speechFinishRequested=true;
          startLiveSpeechPump();
        }
        setThinking(true,"Preparando sua resposta…");
        setCognitiveStatus("Preparando sua resposta","Seu pedido foi enviado ao modelo local.","active");
        setNotice("Pedido enviado. Estou preparando sua resposta…");
        const conversationMessages=state.messages.slice(-39).map(item=>{
          if(item.role==="assistant"&&Array.isArray(item.files)&&item.files.length){
            const fence="\x60\x60\x60";
            const fileContext=item.files.map(file=>"\n\nArquivo anterior: "+file.filename+" ("+file.language+")\n"+fence+(file.language||"")+"\n"+file.content+"\n"+fence).join("");
            return {id:item.id,role:"assistant",content:String(item.content||item.summary||"Arquivos gerados anteriormente.")+fileContext};
          }
          return {id:item.id,role:item.role,content:String(item.content||"")};
        });
        const conversation=[{role:"system",content:CHAT_SYSTEM_PROMPT},...conversationMessages];
        const attachmentReferences=normalizeChatAttachmentReferences(pendingUserMessage?.attachments);
        const assistantMessageId=createChatId();
        const requestPayload={
          model:selected.name,messages:conversation,think:thinkEnabled,
          conversation_id:activeConversation.id,assistant_message_id:assistantMessageId
        };
        if(attachmentReferences.length){
          requestPayload.attachments=attachmentReferences.map(item=>item.id);
        }
        const response=await fetch(CHAT_STREAM_URL,{
          method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
          headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
          targetAddressSpace:"loopback",signal:generationController.signal,
          body:JSON.stringify(requestPayload)
        });
        let liveArticle=null,liveBubble=null,liveBubbleTextNode=null;
        let liveThinkingDetails=null,liveThinkingContent=null,liveThinkingTextNode=null;
        let streamedMetrics={},streamContentStarted=false,streamThinkActivityStarted=false;
        function ensureLiveArticle(){
          if(liveArticle)return;
          liveArticle=document.createElement("article");
          liveArticle.className="chat-message assistant chat-message-streaming";
          const meta=document.createElement("div");
          meta.className="chat-message-meta";
          meta.textContent=selected.label||selected.name;
          liveArticle.appendChild(meta);
          messagesNode.appendChild(liveArticle);
        }
        function ensureLiveBubbleText(){
          ensureLiveArticle();
          if(!liveBubble){
            liveBubble=document.createElement("div");
            liveBubble.className="chat-bubble";
            liveBubbleTextNode=document.createTextNode("");
            liveBubble.appendChild(liveBubbleTextNode);
            liveArticle.appendChild(liveBubble);
          }
          return liveBubbleTextNode;
        }
        function ensureLiveThinkingText(){
          ensureLiveArticle();
          if(!liveThinkingDetails){
            liveThinkingDetails=document.createElement("details");
            liveThinkingDetails.className="chat-thinking-details";
            const summary=document.createElement("summary");
            summary.textContent="Planejamento do modelo";
            liveThinkingContent=document.createElement("div");
            liveThinkingContent.className="chat-thinking-content";
            liveThinkingTextNode=document.createTextNode("");
            liveThinkingContent.appendChild(liveThinkingTextNode);
            liveThinkingDetails.append(summary,liveThinkingContent);
            liveArticle.appendChild(liveThinkingDetails);
          }
          return liveThinkingTextNode;
        }
        if(!window.IAlocalChatStreamBuffer?.createFrameTextBuffer){
          throw new Error("O renderizador progressivo do Chat não foi carregado.");
        }
        const streamTextBuffer=window.IAlocalChatStreamBuffer.createFrameTextBuffer({
          requestFrame:callback=>window.requestAnimationFrame(callback),
          cancelFrame:handle=>window.cancelAnimationFrame(handle),
          onFlush:batch=>{
            if(batch.thinking)ensureLiveThinkingText().appendData(batch.thinking);
            if(batch.content)ensureLiveBubbleText().appendData(batch.content);
            if(batch.thinking||batch.content)scrollChatToLatest();
          }
        });
        flushPendingStreamRender=()=>streamTextBuffer.flush();
        const result=await readEventStream(response,event=>{
          if(event.type==="attachment_context"){
            const context=event.context||{};
            const normalizedContext=normalizeChatAttachmentContext(context);
            if(normalizedContext&&pendingUserMessage){
              pendingUserMessage.attachmentContext=normalizedContext;
              saveChatState(state);
              const messageIndex=state.messages.indexOf(pendingUserMessage);
              const messageNode=messagesNode.querySelectorAll(".chat-message")[messageIndex];
              if(messageNode)renderChatMessageAttachments(messageNode,pendingUserMessage);
            }
            const sources=Array.isArray(context.sources)?context.sources:[];
            const preview=sources.map(source=>{
              const filename=String(source.filename||"arquivo");
              const processor=String(source.processor||"processador");
              const digest=String(source.sha256||"");
              const coverage=String(source.coverage||"full");
              const indexCoverage=String(source.index_coverage||"");
              const coverageLabel=coverage==="selected_segments"?"contexto parcial":"contexto integral";
              const indexLabel=indexCoverage==="full_source_indexed"?"índice integral do original":(indexCoverage?"índice "+indexCoverage:"");
              const segments=Array.isArray(source.segments)?source.segments:[];
              const locator=source.locator?.kind
                ?String(source.locator.kind)
                :(segments.length?segments.length+" segmentos · "+segments.map(segment=>{
                  const loc=segment.locator||{};
                  return "bytes "+Number(loc.start_byte||0).toLocaleString("pt-BR")+"–"+Number(loc.end_byte||0).toLocaleString("pt-BR");
                }).join(", "):coverage);
              return filename+" ("+processor+" · "+coverageLabel+(indexLabel?" · "+indexLabel:"")+" · "+locator+(digest?" · SHA-256 "+digest:"")+")";
            });
            const detail=String(context.mode||"full_context")+" · cobertura "+String(context.coverage||"unknown")+
              " · original "+Number(context.source_bytes||0).toLocaleString("pt-BR")+" bytes"+
              (context.mode==="deep_inspection"
                ?" · indexados "+Number(context.indexed_bytes||0).toLocaleString("pt-BR")+" bytes · recuperados "+
                  Number(context.retrieved_bytes||0).toLocaleString("pt-BR")+" bytes · segmentos "+Number(context.retrieved_segments||0)
                :"")+
              " · estimativa "+Number(context.estimated_total_with_reserve||0).toLocaleString("pt-BR")+
              "/"+Number(context.context_window_tokens||0)+" tokens"+
              (preview.length?" · "+preview.join("; "):"");
            setCognitiveStatus("Proveniência dos anexos",detail,"done");
            setNotice(context.mode==="deep_inspection"
              ?"Deep Inspection concluída: índice verificado no original; o modelo recebeu apenas segmentos selecionados. Cobertura parcial, sem truncamento."
              :"Anexos verificados · cobertura "+String(context.coverage||"unknown")+
                " · estimativa conservadora "+Number(context.estimated_total_with_reserve||0).toLocaleString("pt-BR")+" tokens.");
            return;
          }
          if(event.type==="status"){
            const eventBackend=event.backend==="llama.cpp"?"llama.cpp":selectedBackendLabel;
            if(event.backend)streamedMetrics.backend=eventBackend;
            if(event.phase==="deep_inspection"){
              modelActivityLabel="Lendo os anexos";
              const detail="Estou extraindo e organizando o conteúdo dos arquivos enviados.";
              setThinking(true,modelActivityLabel);
              setCognitiveStatus("Lendo os anexos",detail,"active");
              updateCognitiveProgress("Lendo os anexos",detail);
              setNotice(detail);
            }else if(event.phase==="structured_validation"){
              modelActivityLabel="Conferindo os anexos";
              const detail="Estou verificando a estrutura dos arquivos antes de enviá-los ao modelo.";
              setThinking(true,modelActivityLabel);
              setCognitiveStatus("Conferindo os anexos",detail,"active");
              setNotice(detail);
            }else if(event.phase==="queued"){
              modelActivityLabel="Aguardando o modelo ficar disponível";
              const detail="Outra solicitação está sendo processada. Seu pedido permanece na fila local.";
              setThinking(true,modelActivityLabel);
              setCognitiveStatus("Na fila de processamento",detail,"active");
              setNotice(detail);
            }else{
              const message=event.message||"Preparando sua resposta…";
              modelActivityLabel=message;
              setThinking(true,message);
              setCognitiveStatus("Preparando sua resposta",message,"active");
              setNotice(message);
            }
            return;
          }
          if(event.type==="thinking"){
            modelActivityLabel="O modelo está elaborando a resposta";
            if(event.content)streamTextBuffer.push("thinking",event.content);
            if(!streamContentStarted&&!streamThinkActivityStarted){
              streamThinkActivityStarted=true;
              setCognitiveStatus("Elaborando a resposta","O modelo está organizando as ideias antes de escrever a resposta.","active");
              setThinking(true,"O modelo está elaborando a resposta…");
              setNotice("O modelo está organizando a resposta. O texto aparecerá assim que essa etapa terminar.");
            }
          }
          if(event.type==="delta"){
            const fragment=String(event.content||"");
            if(fragment){
              if(!streamContentStarted){
                streamContentStarted=true;
                setCognitiveStatus("Escrevendo a resposta","O texto está chegando e sendo exibido em tempo real.","active");
                setThinking(false);
                modelActivityLabel="Escrevendo a resposta";
                setNotice("A resposta está sendo escrita e aparecerá aqui em tempo real.");
              }
              streamedChars+=fragment.length;
              streamTextBuffer.push("content",fragment);
              queueLiveSpeechText(fragment);
            }
          }
          if(event.type==="metrics"){
            if(event.phase==="streaming"||event.phase==="complete")updateCognitiveMetrics(event);
            streamedMetrics={...streamedMetrics,...event};
            if(event.phase==="first_activity"){
              modelActivityLabel="O modelo está elaborando a resposta";
              const seconds=Number.isFinite(event.first_activity_ms)
                ?(event.first_activity_ms/1000).toFixed(1).replace(".",",")+" s":"";
              const detail=seconds?"O modelo começou a trabalhar após "+seconds+".":"O modelo começou a elaborar a resposta.";
              setThinking(true,"O modelo está elaborando a resposta…");
              setNotice(detail);
              setCognitiveStatus("Elaborando a resposta",detail,"active");
            }else if(event.phase==="first_fragment"){
              modelActivityLabel="Escrevendo a resposta";
              const seconds=Number.isFinite(event.first_fragment_ms)
                ?(event.first_fragment_ms/1000).toFixed(1).replace(".",",")+" s":"";
              const detail=seconds?"A resposta começou após "+seconds+".":"A resposta começou a ser escrita.";
              setNotice(detail);
              setCognitiveStatus("Resposta iniciada",detail,"done");
            }else if(event.phase==="complete"){
              const details=[];
              if(Number.isFinite(event.load_duration_ms)&&event.load_duration_ms>0){
                details.push("preparação do modelo "+(event.load_duration_ms/1000).toFixed(1).replace(".",",")+" s");
              }
              if(Number.isFinite(event.first_fragment_ms)){
                details.push("primeira resposta em "+(event.first_fragment_ms/1000).toFixed(1).replace(".",",")+" s");
              }
              if(Number.isFinite(event.generation_duration_ms)){
                details.push("escrita em "+(event.generation_duration_ms/1000).toFixed(1).replace(".",",")+" s");
              }
              if(Number.isFinite(event.observed_output_tokens_per_second)&&event.observed_output_tokens_per_second>0){
                details.push("ritmo médio "+Math.round(event.observed_output_tokens_per_second).toLocaleString("pt-BR")+" tokens/s");
              }
              const placement=event.gpu_placement;
              if(placement&&placement.available===true&&Number.isFinite(placement.gpu_offload_percent)){
                details.push("residência VRAM do modelo "+placement.gpu_offload_percent.toLocaleString("pt-BR",{maximumFractionDigits:1})+"%");
              }else if(placement&&placement.available===false){
                details.push(placement.reason==="model_not_resident"
                  ?"residência VRAM não confirmada: o modelo já não consta como residente após a resposta"
                  :"residência VRAM não confirmada: dados de posicionamento indisponíveis");
              }
              const detail=details.join(" · ")||"Sua resposta foi concluída.";
              setNotice("Resposta concluída · "+detail+".");
              setCognitiveStatus("Resposta concluída",detail,"done");
            }
          }
          if(event.type==="complete"){
            streamTextBuffer.flush();
          }
        }, { stopAfterComplete: true });
        streamTextBuffer.flush();
        finishLiveSpeechQueue();
        if(typeof result.content!=="string"||!result.content.trim())throw new Error("O modelo retornou uma resposta vazia.");
        const markdownArtifacts=codeBlockRequested?extractChatCodeArtifacts(result.content):[];
        const assistantMessage={
          id:result.conversation_message_id||assistantMessageId,
          role:"assistant",
          content:result.content,
          thinking:result.thinking||"",
          model:selected.name,
          eval_count:result.eval_count||streamedMetrics.eval_count||0,
          prompt_eval_count:streamedMetrics.prompt_eval_count||0,
          context_plan:result.context_plan||null,
          performance:{...streamedMetrics},
          load_duration_ms:Number.isFinite(streamedMetrics.load_duration_ms)?streamedMetrics.load_duration_ms:null,
          prompt_eval_duration_ms:Number.isFinite(streamedMetrics.prompt_eval_duration_ms)?streamedMetrics.prompt_eval_duration_ms:null,
          generation_duration_ms:Number.isFinite(streamedMetrics.generation_duration_ms)?streamedMetrics.generation_duration_ms:null,
          observed_output_tokens_per_second:Number.isFinite(streamedMetrics.observed_output_tokens_per_second)?streamedMetrics.observed_output_tokens_per_second:null,
          queue_wait_ms:Number.isFinite(streamedMetrics.queue_wait_ms)?streamedMetrics.queue_wait_ms:null,
          first_fragment_ms:Number.isFinite(streamedMetrics.first_fragment_ms)?streamedMetrics.first_fragment_ms:null,
          activity:[...cognitiveEvents,{label:"Resposta concluída",detail:(result.eval_count||streamedMetrics.eval_count||0)+" tokens gerados.",kind:"done"}].slice(-12)
        };
        if(markdownArtifacts.length){
          assistantMessage.artifactIntent=true;
          assistantMessage.files=markdownArtifacts;
          assistantMessage.generatedAt=Date.now();
          assistantMessage.summary=extractChatArtifactSummary(result.content)||markdownArtifacts.length+" arquivo(s) gerado(s).";
          assistantMessage.content=assistantMessage.summary;
        }
        state.messages.push(assistantMessage);
        state.messages=state.messages.slice(-40);saveChatState(state);renderMessages();
        let librarySaveNotice="";
        if(markdownArtifacts.length){
          try{
            const archived=await saveGeneratedFilesToLibrary(markdownArtifacts,activeConversation,assistantMessage.generatedAt);
            librarySaveNotice=archived
              ?archived+" arquivo(s) adicionado(s) à Biblioteca local"
              :"Arquivos sincronizados com a Biblioteca local";
          }catch(error){
            console.warn("IAlocal: não foi possível persistir os arquivos gerados.",error);
            librarySaveNotice="A resposta foi salva, mas a Biblioteca não foi atualizada: "+(error.message||"falha no armazenamento local");
          }
        }
        completedMessage=state.messages[state.messages.length-1];
        textGenerationCompleted=true;
        if((!liveSpeechQueued||liveSpeechFailedBeforeAudio)&&!fallbackSpeechStarted){
          fallbackSpeechStarted=true;
          speakCompletedAssistantMessage(completedMessage,speechContextPromise);
        }
        finishCognitivePanel("Resposta concluída","Resposta recebida e salva no histórico local.","done");
        const completionSummary=[];
        if(result.eval_count||streamedMetrics.eval_count)completionSummary.push(Number(result.eval_count||streamedMetrics.eval_count).toLocaleString("pt-BR")+" tokens gerados");
        if(Number.isFinite(streamedMetrics.first_fragment_ms))completionSummary.push("primeiro fragmento "+Math.round(streamedMetrics.first_fragment_ms)+" ms");
        if(Number.isFinite(streamedMetrics.observed_output_tokens_per_second))completionSummary.push("≈"+streamedMetrics.observed_output_tokens_per_second.toLocaleString("pt-BR")+" tok/s observados");
        if(librarySaveNotice)completionSummary.push(librarySaveNotice);
        setNotice("Resposta concluída"+(completionSummary.length?" · "+completionSummary.join(" · "):"")+".");
      }
    }catch(error){
      flushPendingStreamRender();
      if(liveSpeech)liveSpeech.cancel(error.name==="AbortError"?"generation_cancelled":"generation_failed");
      finishCognitivePanel(error.name==="AbortError"?"Geração cancelada":"Falha no processamento",error.message||"A solicitação foi interrompida.","error");
      setThinking(false);
      const failedMessageIndex=state.messages.lastIndexOf(pendingUserMessage);
      if(failedMessageIndex>=0)state.messages.splice(failedMessageIndex,1);
      if(attachmentsMovedToMessage){
        activeConversation.attachments=normalizeChatAttachmentReferences([
          ...activeConversation.attachments,...messageAttachmentReferences
        ]);
        attachmentsMovedToMessage=false;
        renderChatAttachments();
      }
      saveChatState(state);renderMessages();
      input.value=content||effectiveContent;
      const failureArticle=document.createElement("article");
      failureArticle.className="chat-message assistant chat-message-error";
      failureArticle.setAttribute("role","alert");
      const failureMeta=document.createElement("div");
      failureMeta.className="chat-message-meta";
      failureMeta.textContent="Falha no envio";
      const failureBubble=document.createElement("div");
      failureBubble.className="chat-bubble chat-error-bubble";
      failureBubble.textContent=error.name==="AbortError"
        ?"Geração cancelada. O pedido foi preservado no campo de mensagem para você tentar novamente."
        :"Não foi possível concluir a solicitação: "+(error.message||"erro de conexão")+". O pedido foi preservado no campo de mensagem.";
      failureArticle.append(failureMeta,failureBubble);
      messagesNode.appendChild(failureArticle);
      scrollChatToLatest(true);
      setNotice(error.name==="AbortError"?"Geração cancelada. O pedido foi preservado para nova tentativa.":"Falha no processamento. O texto foi preservado; consulte a mensagem de erro na conversa.");
    }finally{
      flushPendingStreamRender();
      window.clearInterval(progressTimer);
      setThinking(false);
      generationController=null;cancelGenerationButton.hidden=true;
      generationActive=false;
      busy=false;sendLabel.textContent="Enviar";renderChatAttachments();updateSendState();input.focus();
    }
  }
  if(attachmentButton&&attachmentInput){
    attachmentButton.addEventListener("click",()=>attachmentInput.click());
    attachmentInput.addEventListener("change",()=>{
      const selectedFiles=Array.from(attachmentInput.files||[]);
      attachmentInput.value="";
      if(!selectedFiles.length)return;
      const allowed=new Set([".txt",".md",".csv",".json",".docx",".xlsx",".pptx",".pdf",".png",".jpg",".jpeg",".tif",".tiff",".bmp",".py",".js",".mjs",".cjs",".ts",".tsx",".jsx",".html",".htm",".css",".scss",".sh",".bash",".rs",".toml",".yaml",".yml",".xml",".sql",".c",".h",".cc",".cpp",".hpp",".java",".go",".rb",".php",".swift",".kt",".kts"]);
      const currentCount=getChatConversationAttachmentReferences(activeConversation).length+stagedAttachments.length;
      if(currentCount+selectedFiles.length>10){setNotice("Cada conversa pode conter até 10 anexos.");return;}
      const accepted=[];
      for(const file of selectedFiles){
        const extension="."+file.name.split(".").pop().toLowerCase();
        if(!allowed.has(extension)){setNotice("Formato não habilitado: "+file.name);continue;}
        const maximumFileBytes=(binaryUploadReady?100:8)*1024*1024;
        if(file.size<1||file.size>maximumFileBytes){setNotice("O arquivo deve ter entre 1 byte e "+(binaryUploadReady?"100 MiB":"8 MiB")+" neste Agent: "+file.name);continue;}
        accepted.push({key:createChatId(),name:file.name,size:file.size,file});
      }
      const storedBytes=getChatConversationAttachmentReferences(activeConversation).reduce((sum,item)=>sum+Math.max(0,Number(item.sizeBytes)||0),0);
      const stagedBytes=stagedAttachments.reduce((sum,item)=>sum+item.size,0);
      const acceptedBytes=accepted.reduce((sum,item)=>sum+item.size,0);
      if(storedBytes+stagedBytes+acceptedBytes>250*1024*1024){setNotice("A conversa pode reservar até 250 MiB em anexos.");return;}
      if(!binaryUploadReady){
        const encodedEstimate=stagedAttachments.reduce((sum,item)=>sum+4*Math.ceil(item.size/3),0)+accepted.reduce((sum,item)=>sum+4*Math.ceil(item.size/3),0)+2048;
        if(encodedEstimate>12*1024*1024){setNotice("O Agent antigo aceita até 12 MiB por lote legado. Atualize o Agent para upload binário retomável.");return;}
      }
      stagedAttachments.push(...accepted);renderChatAttachments();updateSendState();
      if(accepted.length)setNotice(accepted.length+" arquivo(s) preparado(s). Eles serão enviados somente quando você enviar a mensagem.");
    });
  }
  form.addEventListener("submit",event=>{event.preventDefault();sendMessage();});
  input.addEventListener("input",updateSendState);
  renderChatAttachments();
  input.addEventListener("keydown",event=>{if(event.key==="Enter"&&!event.shiftKey){event.preventDefault();if(!send.disabled)sendMessage();}});
  async function applyChatModelSelection(nextModel){
    const previousModel=String(state.model||"");
    const requested=String(nextModel||"");
    const selected=availableModels.find(item=>item.name===requested);
    const canStartRustingStrata=selected?.backend==="rustingstrata"&&selected.ready!==true&&
      selected.server_running!==true&&selected.availability_status==="Inicie na Loja";
    if(!requested||(requested===previousModel&&selected?.ready===true)){select.value=previousModel||requested;return;}
    if(busy||modelSwitching){select.value=previousModel;return;}
    if(!selected||!(selected.ready===true||canStartRustingStrata)){select.value=previousModel;return;}

    modelSwitching=true;
    switchingModelName=requested;
    updateSendState();
    renderModelPicker();
    setNotice(canStartRustingStrata
      ?"Validando o pacote e liberando os recursos anteriores antes de iniciar o RustingStrata…"
      :"Liberando o modelo anterior e verificando a memória…");
    try{
      const response=await fetch(CHAT_MODEL_SWITCH_URL,{
        method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
        targetAddressSpace:"loopback",
        body:JSON.stringify({model:requested})
      });
      let result={};
      try{result=await response.json();}catch{}
      if(!response.ok||result.success!==true){
        const error=new Error(result.error||("HTTP "+response.status));
        error.code=result.error||"chat_model_switch_failed";
        throw error;
      }
      const activeModelName=typeof result.model==="string"&&result.model?result.model:requested;
      state.model=activeModelName;
      if(selected.backend==="rustingstrata"){
        const readyModel={
          ...selected,
          name:activeModelName,
          ready:true,
          server_running:true,
          availability_status:"Disponível",
          availability_detail:"Servidor iniciado e API do modelo confirmada.",
          readiness_cached:false
        };
        availableModels=availableModels.map(item=>item.name===requested?readyModel:item);
        const nativeOption=Array.from(select.options).find(item=>item.value===requested);
        if(nativeOption){
          nativeOption.value=activeModelName;
          nativeOption.disabled=false;
          nativeOption.textContent=(readyModel.label||readyModel.name)+" · RustingStrata";
        }
      }
      select.value=activeModelName;
      saveChatState(state);
      safeSet(CHAT_BACKEND_PREFERENCE_KEY,selected.backend==="agent-pack"?"agent-pack":selected.backend==="llama.cpp"?"llama.cpp":selected.backend==="rustingstrata"?"rustingstrata":"ollama");
      const released=Array.isArray(result.unloaded_ollama_models)?result.unloaded_ollama_models.length:0;
      const stopped=Array.isArray(result.stopped_runtimes)?result.stopped_runtimes:[];
      const started=Array.isArray(result.started_runtimes)?result.started_runtimes:[];
      const kv=result.kv_cache||{};
      let memoryNote="";
      if(selected.backend==="llama.cpp"&&kv.placement==="system_ram"&&Number(kv.budget_bytes)>0){
        memoryNote=" KV em RAM: orçamento "+bytes(Number(kv.budget_bytes))+
          (Number(kv.estimated_bytes)>0?", estimativa "+bytes(Number(kv.estimated_bytes)):"")+".";
      }else if(selected.backend==="ollama"){
        memoryNote=" KV gerenciado pelo Ollama ("+String(kv.quantization||"configuração não lida")+
          "); a API não permite fixar sua posição em RAM.";
      }
      const afterMemory=result.memory?.after||{};
      const memoryReadout=[];
      if(Number(afterMemory.ram_available_bytes)>0)memoryReadout.push("RAM livre "+bytes(Number(afterMemory.ram_available_bytes)));
      if(Number(afterMemory.vram_available_bytes)>0)memoryReadout.push("VRAM livre "+bytes(Number(afterMemory.vram_available_bytes)));
      if(memoryReadout.length)memoryNote+=" Memória livre após a troca: "+memoryReadout.join(" · ")+".";
      setNotice((selected.backend==="agent-pack"?"Equipe de desenvolvimento selecionada. Os cinco especialistas serão carregados sob demanda. ":"Modelo selecionado. ")+released+" runner(s) Ollama liberado(s)"+
        (stopped.length?" · "+stopped.join(" e ")+" encerrado(s)":"")+
        (started.length?" · "+started.join(" e ")+" iniciado(s) e API confirmada":"")+
        ". Recursos anteriores verificados."+memoryNote);
      if(canStartRustingStrata)closeModelPicker({restoreFocus:true});
    }catch(error){
      state.model=previousModel;
      select.value=previousModel;
      saveChatState(state);
      const reasons={
        chat_runtime_generation_busy:"Existe uma geração local em andamento. O modelo anterior foi preservado.",
        chat_llama_external_runtime_active:"Há um servidor llama.cpp externo que o IAlocal não controla. Ele não foi encerrado.",
        chat_model_unload_not_confirmed:"O Ollama não confirmou a liberação do modelo anterior.",
        chat_rustingstrata_unload_not_confirmed:"RustingStrata não confirmou o encerramento do processo anterior.",
        chat_rustingstrata_external_runtime_active:"Há um servidor RustingStrata fora do controle do IAlocal. Ele não foi encerrado.",
        chat_llama_unload_not_confirmed:"llama.cpp não confirmou o encerramento do servidor anterior.",
        chat_ollama_unload_verification_unavailable:"O Ollama está respondendo, mas a lista de runners não pôde ser verificada.",
        chat_model_unload_failed:"O Ollama recusou ou não concluiu o descarregamento do runner anterior.",
        chat_rustingstrata_start_failed:"O servidor RustingStrata encerrou durante a inicialização.",
        chat_rustingstrata_readiness_timeout:"O servidor iniciou, mas a API não confirmou o modelo dentro do prazo.",
        experimental_runtime_not_installed_or_unverified:"O runtime RustingStrata não está instalado ou verificado.",
        experimental_model_not_installed_or_unverified:"O modelo RustingStrata não está instalado ou verificado.",
        experimental_server_port_in_use:"A porta do RustingStrata já está ocupada por outro processo."
      };
      const reason=reasons[error.code]||error.message||"Não foi possível confirmar a liberação e inicialização dos recursos.";
      setNotice("A troca não foi concluída. "+reason+
        " A seleção anterior foi preservada; confirme o estado do runtime antes de continuar.");
    }finally{
      modelSwitching=false;
      switchingModelName="";
      updateSendState();
      renderModelPicker();
    }
  }
  select.addEventListener("change",()=>{void applyChatModelSelection(select.value);});
  refresh.addEventListener("click",()=>{void loadModels();void refreshImageModels();});
  if(imageModelSelect){
    imageModelSelect.addEventListener("change",()=>{
      saveImageGenerationSettings({chat_model:imageModelSelect.value||"auto"});
      updateSendState();
    });
  }
  if(imageEditStrengthSelect){
    imageEditStrengthSelect.addEventListener("change",()=>{
      if(["0.30","0.42","0.60"].includes(imageEditStrengthSelect.value)){
        saveImageGenerationSettings({chat_edit_strength:imageEditStrengthSelect.value});
      }
    });
  }
  if(imageReferenceClearButton)imageReferenceClearButton.addEventListener("click",clearChatImageEditReference);
  window.addEventListener("pagehide",()=>{
    for(const url of chatImageObjectUrls.values())URL.revokeObjectURL(url);
    chatImageObjectUrls.clear();
  },{once:true});
  newButton.addEventListener("click",()=>{
    if(busy)return;
    stopSpeech();
    saveChatState(state);
    activeConversation=createChatConversation(select.value||state.model||"");
    pinnedChatImageReference=null;
    stagedAttachments=[];renderChatAttachments();
    state.model=activeConversation.model;
    state.messages=[];
    updateChatImageReferenceBar();
    renderMessages();
    showConversationView();
    setNotice("Nova conversa iniciada. As conversas anteriores continuam salvas no histórico.");
    input.focus();
  });
  renderChatHistory();
  showConversationView();
  updateChatImageReferenceBar();
  renderMessages();loadModels();void refreshImageModels();
  window.setInterval(()=>{if(!document.hidden&&!busy)void loadModels({background:true});},CHAT_MODEL_REFRESH_INTERVAL_MS);
  document.addEventListener("visibilitychange",()=>{if(!document.hidden&&!busy)void loadModels({background:true});});
  window.addEventListener("focus",()=>{if(!busy)void loadModels({background:true});});
}

function setupSetupPage(){
  const notice=$("setupNotice"),checks=$("setupChecks"),runtimeStatus=$("setupRuntimeStatus");
  const runtimeInfo=$("setupRuntimeInfo"),refresh=$("setupRefreshButton");
  const start=$("setupStartButton"),stop=$("setupStopButton"),restart=$("setupRestartButton");
  const ollamaOptimizationInfo=$("ollamaOptimizationInfo");
  const ollamaOptimizationFeedback=$("ollamaOptimizationFeedback");
  const ollamaOptimizationStatus=$("ollamaOptimizationStatus");
  const ollamaOptimizationApply=$("ollamaOptimizationApply");
  const ollamaOptimizationRestore=$("ollamaOptimizationRestore");
  const ollamaKvCacheType=$("ollamaKvCacheType");
  const ollamaNumParallel=$("ollamaNumParallel");
  const ollamaGpuOverhead=$("ollamaGpuOverhead");
  let ollamaOptimizationBusy=false;
  let ollamaSavedProfile=null,ollamaProfileManaged=false,ollamaProfileConflict=false;
  const copy=$("setupCopyInstall"),command=$("setupInstallCommand");
  const gpuStatus=$("gpuPowerStatus"),gpuValue=$("gpuPowerValue"),gpuWatts=$("gpuPowerWatts");
  const gpuRange=$("gpuPowerRange"),gpuDetail=$("gpuPowerDetail"),gpuApply=$("gpuPowerApply");
  const gpuPowerPreviewStatus=$("gpuPowerPreviewStatus");
  let gpuPowerTargetPercent=null,gpuPowerCurrentPercent=null;
  let gpuPowerHasSavedPreference=false,gpuPowerRestorePending=false;
  const gpuRefresh=$("gpuPowerRefresh"),gpuPermissionCommand=$("gpuPowerPermissionCommand");
  const gpuCopyPermission=$("gpuPowerCopyPermission");
  const gpuFanStatus=$("gpuFanStatus"),gpuFanEnabled=$("gpuFanEnabled"),gpuFanProfile=$("gpuFanProfile");
  const gpuFanMaxRpm=$("gpuFanMaxRpm"),gpuFanMaxRpmValue=$("gpuFanMaxRpmValue");
  const gpuFanRpmScaleMin=$("gpuFanRpmScaleMin"),gpuFanRpmScaleMax=$("gpuFanRpmScaleMax");
  const gpuFanRpm=$("gpuFanRpm"),gpuFanPwm=$("gpuFanPwm"),gpuFanControlTemp=$("gpuFanControlTemp");
  const gpuFanEdge=$("gpuFanEdge"),gpuFanJunction=$("gpuFanJunction"),gpuFanMemory=$("gpuFanMemory");
  const gpuFanApply=$("gpuFanApply"),gpuFanRefresh=$("gpuFanRefresh"),gpuFanDetail=$("gpuFanDetail");
  const gpuFanPermissionCommand=$("gpuFanPermissionCommand"),gpuFanCopyPermission=$("gpuFanCopyPermission");
  const gpuFanFeedback=$("gpuFanFeedback");
  let gpuFanSavedSettings=null;
  let gpuFanBusy=false,gpuFanRefreshing=false;
  const settingsPersistenceCopy=$("settingsPersistenceCopy");
  const settingsPersistencePath=$("settingsPersistencePath");
  const updateBadge=$("selfUpdateBadge"),updateInfo=$("selfUpdateInfo");
  const updateCheck=$("selfUpdateCheck"),updateApply=$("selfUpdateApply");
  let updateCommit="";
  const chatFontSizeRange=$("chatFontSizeRange");
  const chatFontSizeValue=$("chatFontSizeValue");
  const thinkModeSelect=$("thinkModeSelect");
  const thinkModeDescription=$("thinkModeDescription");
  const voiceModelSelect=$("voiceModelSelect");
  const voiceActiveStatus=$("voiceActiveStatus");
  const voiceDiagnosticStatus=$("voiceDiagnosticStatus");
  const voiceTechnicalOutput=$("voiceTechnicalOutput");
  const environmentPanel=$("environmentProvisionerPanel");
  const environmentBadge=$("environmentProvisionerStatus");
  const environmentSummary=$("environmentProvisionerSummary");
  const environmentGroups=$("environmentProvisionerGroups");
  const environmentLanguages=$("environmentProvisionerLanguages");
  const environmentExecutors=$("environmentProvisionerExecutors");
  const environmentRecommendations=$("environmentProvisionerRecommendations");
  const environmentLimitations=$("environmentProvisionerLimitations");
  const environmentRefresh=$("environmentProvisionerRefresh");
  let environmentBusy=false;

  function environmentStateLabel(state){
    const labels={
      ready:"Disponível",validated_by_ci:"Validado pela CI",provided_by_browser:"Fornecido pelo navegador",
      not_in_project:"Não utilizado neste repositório",missing:"Ausente",
      unsupported_version:"Versão incompatível",timeout:"Tempo limite",
      error:"Falha na verificação",unknown:"Não verificado",
      partial:"Parcial",blocked:"Bloqueado",compiled:"Compilado",
      build_pending:"Build pendente",installed_offline:"Instalado · offline",
      found_needs_validation:"Encontrado · validar runtime",found_python_missing:"Python ausente",
      not_prepared:"Não preparado",needs_repair:"Reparo necessário"
    };
    return labels[state]||String(state||"Desconhecido").replaceAll("_"," ");
  }

  function environmentStateClass(state){
    if(["ready","validated_by_ci","provided_by_browser","not_in_project","compiled"].includes(state))return "ok";
    if(["missing","unsupported_version","timeout","error","blocked","needs_repair","found_python_missing","found_python_config_invalid","configuration_invalid"].includes(state))return "warn";
    return "";
  }

  function environmentNode(tag,className,text){
    const node=document.createElement(tag);
    if(className)node.className=className;
    if(text!==undefined)node.textContent=String(text);
    return node;
  }

  function environmentStatusRow(parent,item){
    const row=environmentNode("details","environment-provisioner-row");
    const summary=environmentNode("summary","environment-provisioner-row-summary");
    const indicator=environmentNode("span","environment-provisioner-indicator "+environmentStateClass(item.state));
    indicator.setAttribute("aria-hidden","true");
    const copy=environmentNode("div","environment-provisioner-row-copy");
    const title=environmentNode("strong","",item.label||item.id||"Item");
    const meta=environmentNode("small","environment-provisioner-row-meta",[
      item.version||"",
      item.required?"Obrigatório":"Opcional"
    ].filter(Boolean).join(" · "));
    const status=environmentNode("span","environment-provisioner-state "+environmentStateClass(item.state),environmentStateLabel(item.state));
    const toggle=environmentNode("span","environment-provisioner-row-toggle","Detalhes");
    copy.append(title,meta);
    summary.append(indicator,copy,status,toggle);

    const detail=environmentNode("div","environment-provisioner-row-detail");
    detail.append(environmentNode("p","",item.detail||environmentStateLabel(item.state)));
    if(item.reason)detail.append(environmentNode("small","environment-provisioner-row-reason","Nota: "+item.reason));
    row.append(summary,detail);
    parent.append(row);
  }

  function renderEnvironmentProvisioner(report){
    if(!environmentPanel)return;
    environmentBadge.textContent=report.status==="ready"?"Base obrigatória pronta":"Requisitos pendentes";
    environmentBadge.className="status "+(report.status==="ready"?"ok":"warn");
    const platform=report.platform||{};
    const summary=report.summary||{};
    const requiredReady=Number(summary.required_ready||0);
    const requiredChecks=Number(summary.required_checks||0);
    const optionalReady=Number(summary.optional_ready||0);
    const optionalChecks=Number(summary.optional_checks||0);
    environmentSummary.replaceChildren();
    const summaryMetrics=[
      {
        label:(platform.distribution||platform.system||"Linux")+" · "+(platform.machine||"arquitetura desconhecida"),
        className:"environment-provisioner-summary-chip"
      },
      {
        label:"Agent "+(report.agent_version||"versão desconhecida"),
        className:"environment-provisioner-summary-chip"
      },
      {
        label:"Manifesto "+(report.manifest_version||"desconhecido"),
        className:"environment-provisioner-summary-chip"
      },
      {
        label:"Base obrigatória: "+requiredReady+"/"+requiredChecks,
        className:"environment-provisioner-summary-chip environment-provisioner-summary-chip-metric "+(requiredReady===requiredChecks?"ok":"warn")
      },
      {
        label:"Ferramentas opcionais disponíveis: "+optionalReady+"/"+optionalChecks,
        className:"environment-provisioner-summary-chip environment-provisioner-summary-chip-metric"
      }
    ];
    for(const metric of summaryMetrics)environmentSummary.append(environmentNode("span",metric.className,metric.label));

    environmentGroups.replaceChildren();
    for(const group of report.groups||[]){
      const card=environmentNode("section","environment-provisioner-group");
      const heading=environmentNode("div","environment-provisioner-group-heading");
      const title=environmentNode("h4","",group.label||group.id);
      const count=environmentNode("span","environment-provisioner-group-count",String((group.checks||[]).length)+" itens");
      const status=environmentNode("span","environment-provisioner-state "+environmentStateClass(group.state),environmentStateLabel(group.state));
      const statusGroup=environmentNode("div","environment-provisioner-group-status");
      statusGroup.append(count,status);
      heading.append(title,statusGroup);
      card.append(heading);
      if(group.description)card.append(environmentNode("p","environment-provisioner-group-description",group.description));
      for(const check of group.checks||[])environmentStatusRow(card,check);
      environmentGroups.append(card);
    }

    environmentLanguages.replaceChildren();
    for(const language of report.languages||[])environmentStatusRow(environmentLanguages,language);
    if(!report.languages?.length)environmentLanguages.append(environmentNode("p","setup-note","Nenhuma linguagem declarada no manifesto."));

    environmentExecutors.replaceChildren();
    for(const executor of report.executors||[])environmentStatusRow(environmentExecutors,executor);
    if(!report.executors?.length)environmentExecutors.append(environmentNode("p","setup-note","Nenhum executor foi consultado."));

    environmentRecommendations.replaceChildren();
    for(const recommendation of report.install_recommendations||[]){
      const card=environmentNode("div","environment-provisioner-recommendation");
      card.append(environmentNode("strong","",recommendation.label||recommendation.group||"Pacotes recomendados"));
      card.append(environmentNode("p","",recommendation.package_manager+" · execução manual após revisão"));
      const command=environmentNode("code","environment-provisioner-command",recommendation.command);
      command.setAttribute("tabindex","0");
      const copy=environmentNode("button","environment-provisioner-copy","Copiar comando");
      copy.type="button";
      copy.addEventListener("click",async()=>{
        try{
          await navigator.clipboard.writeText(recommendation.command);
          copy.textContent="Comando copiado";
        }catch{
          copy.textContent="Selecione e copie o comando";
          command.focus();
        }
        window.setTimeout(()=>{copy.textContent="Copiar comando";},1800);
      });
      card.append(command,copy);
      environmentRecommendations.append(card);
    }
    if(!report.install_recommendations?.length)environmentRecommendations.append(environmentNode("p","setup-note","Nenhum pacote adicional foi recomendado para os grupos verificados."));

    environmentLimitations.replaceChildren();
    for(const limitation of report.limitations||[])environmentLimitations.append(environmentNode("li","",limitation));
    if(!report.limitations?.length)environmentLimitations.append(environmentNode("li","","O relatório não declarou limitações adicionais."));

    environmentPanel.dataset.state=report.status==="ready"?"ready":"incomplete";
  }

  async function refreshEnvironmentProvisioner(){
    if(!environmentPanel||environmentBusy)return;
    environmentBusy=true;
    if(environmentRefresh)environmentRefresh.disabled=true;
    environmentBadge.textContent="Verificando…";
    environmentBadge.className="status";
    environmentSummary.textContent="Consultando ferramentas locais e manifesto versionado…";
    try{
      const response=await fetch(ENVIRONMENT_STATUS_URL,{
        method:"GET",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1"},targetAddressSpace:"loopback"
      });
      const data=await response.json();
      if(!response.ok)throw new Error(data.reason||data.error||("HTTP "+response.status));
      renderEnvironmentProvisioner(data);
    }catch(error){
      environmentBadge.textContent="Diagnóstico indisponível";
      environmentBadge.className="status warn";
      environmentSummary.textContent="Não foi possível consultar o provisionador local. Atualize o IAlocal Agent para a versão 0.29.0 ou superior. ("+(error.message||"falha de conexão")+")";
      environmentGroups.replaceChildren();
      environmentLanguages.replaceChildren();
      environmentExecutors.replaceChildren();
      environmentRecommendations.replaceChildren();
      environmentLimitations.replaceChildren(environmentNode("li","","O provisionador requer o Agent 0.29.0 ou superior; nenhuma instalação foi iniciada."));
    }finally{
      environmentBusy=false;
      if(environmentRefresh)environmentRefresh.disabled=false;
    }
  }

  const voiceRefreshButton=$("voiceRefreshButton");
  const voiceActivateButton=$("voiceActivateButton");
  const voiceTestButton=$("voiceTestButton");
  let voiceSnapshot=null;
  let voiceBusy=false;
  if(!notice||!checks||!runtimeInfo||!refresh)return;

  function setNotice(message){notice.textContent=message||"";}
  function setSettingsFeedback(node,message,state="unknown"){
    if(!node)return;
    node.textContent=message||"";
    node.dataset.state=state;
  }
  function updateOllamaOptimizationFeedback(){
    if(!ollamaOptimizationFeedback)return;
    if(ollamaProfileConflict){
      setSettingsFeedback(ollamaOptimizationFeedback,"Conflito detectado · o arquivo existente não pertence ao IAlocal e foi preservado.","error");
      return;
    }
    if(!ollamaSavedProfile){
      setSettingsFeedback(ollamaOptimizationFeedback,"Aguardando o diagnóstico do perfil atual.","loading");
      return;
    }
    const dirty=String(ollamaKvCacheType?.value||"q8_0")!==ollamaSavedProfile.kv_cache_type
      ||Number(ollamaNumParallel?.value||1)!==ollamaSavedProfile.num_parallel
      ||Number(ollamaGpuOverhead?.value||512)!==ollamaSavedProfile.gpu_overhead_mib;
    if(dirty){
      setSettingsFeedback(ollamaOptimizationFeedback,"Alteração pendente · aplique o perfil para gravar as opções e reiniciar o serviço do usuário.","pending");
    }else if(ollamaProfileManaged){
      setSettingsFeedback(ollamaOptimizationFeedback,"Perfil do IAlocal salvo. A confirmação das variáveis no processo está disponível nos detalhes do diagnóstico.","saved");
    }else{
      setSettingsFeedback(ollamaOptimizationFeedback,"Nenhum perfil gerenciado pelo IAlocal está aplicado.","unknown");
    }
  }
  function voiceErrorMessage(code){
    const messages={
      voice_runtime_port_conflict:"A porta local 47655 está ocupada por um runtime que o Agent não reconhece. Reinicie o serviço IAlocal Agent e execute o teste novamente; o IAlocal não encerra processos desconhecidos automaticamente.",
      speech_not_configured:"Nenhum modelo de voz está ativo. Selecione uma voz preparada.",
      speech_configuration_invalid:"A configuração ativa da voz está inválida ou aponta para arquivos ausentes.",
      speech_credentials_unavailable:"O token privado do runtime de voz não passou pela verificação. Atualize o Agent e consulte os detalhes técnicos.",
      voice_runtime_start_failed:"O processo local de voz não pôde ser iniciado. Consulte o log técnico do Agent.",
      voice_runtime_unavailable:"O runtime de voz não respondeu. Consulte o diagnóstico e o log técnico do Agent.",
      voice_runtime_rejected_request:"O runtime recusou a solicitação de síntese.",
      voice_model_not_ready:"Essa voz ainda não concluiu a preparação e o benchmark.",
      voice_runtime_artifact_missing:"Faltam arquivos do modelo ou do runtime. Prepare novamente pela Loja.",
      voice_runtime_artifact_unsafe:"Um caminho do runtime não passou pela validação de segurança."
    };
    return messages[code]||String(code||"Falha desconhecida");
  }
  function setVoiceStatus(message,kind=""){
    if(!voiceDiagnosticStatus)return;
    voiceDiagnosticStatus.textContent=message||"";
    voiceDiagnosticStatus.dataset.state=kind||"";
  }
  function updateVoiceControls(){
    if(!voiceModelSelect)return;
    const items=Array.isArray(voiceSnapshot?.items)?voiceSnapshot.items:[];
    const selected=items.find(item=>item.model_id===voiceModelSelect.value&&item.can_activate);
    const activeId=String(voiceSnapshot?.active_model_id||"");
    if(voiceActivateButton)voiceActivateButton.disabled=voiceBusy||!selected||selected.model_id===activeId;
    if(voiceTestButton)voiceTestButton.disabled=voiceBusy||!selected||selected.model_id!==activeId||voiceSnapshot?.voice?.configured!==true;
    if(voiceRefreshButton)voiceRefreshButton.disabled=voiceBusy;
    if(voiceModelSelect)voiceModelSelect.disabled=voiceBusy||!items.some(item=>item.can_activate);
  }
  async function refreshVoiceSettings(){
    if(!voiceModelSelect)return;
    if(voiceRefreshButton)voiceRefreshButton.disabled=true;
    setVoiceStatus("Verificando as vozes instaladas e o runtime local…");
    try{
      const response=await fetch(VOICE_STATUS_URL,{method:"GET",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1"},targetAddressSpace:"loopback"});
      if(response.status===404)throw new Error("Atualize o IAlocal Agent para a versão 0.25.2 para usar o seletor e o verificador de voz.");
      const data=await response.json();
      if(!response.ok)throw new Error(data.error||("HTTP "+response.status));
      voiceSnapshot=data;
      const items=Array.isArray(data.items)?data.items:[];
      const ready=items.filter(item=>item.can_activate===true);
      const previous=voiceModelSelect.value;
      voiceModelSelect.replaceChildren();
      if(!ready.length){
        const option=document.createElement("option");
        option.value="";option.textContent="Nenhum modelo preparado";
        voiceModelSelect.appendChild(option);
      }else{
        for(const item of ready){
          const option=document.createElement("option");
          option.value=item.model_id;
          option.textContent=(item.name||item.model_id)+(item.model_id===data.active_model_id?" · ativa":"");
          voiceModelSelect.appendChild(option);
        }
        voiceModelSelect.value=ready.some(item=>item.model_id===previous)?previous:
          ready.some(item=>item.model_id===data.active_model_id)?data.active_model_id:ready[0].model_id;
      }
      const voice=data.voice||{},runtime=data.runtime||{};
      if(voiceActiveStatus){
        voiceActiveStatus.textContent=voice.configured?(voice.name||voice.model_id||"Voz ativa"):"Nenhuma voz ativa";
        voiceActiveStatus.className="status "+(voice.configured?"ok":"warn");
      }
      const runtimeLabels={
        running:"Runtime em execução e autenticado",
        ready_on_demand:"Pronto para iniciar sob demanda",
        port_conflict:"Conflito na porta 47655",
        listener_unverified:"Há um processo escutando, mas ele não foi autenticado",
        credentials_invalid:"Credencial local inválida",
        model_mismatch:"Runtime respondeu com outro modelo",
        configuration_invalid:"Configuração do runtime inválida",
        not_configured:"Nenhuma voz ativa"
      };
      const runtimeLabel=runtimeLabels[runtime.state]||runtime.state||"Estado não informado";
      let summary=voice.message||"Estado da voz consultado.";
      summary+=" "+runtimeLabel+".";
      if(runtime.message)summary+=" "+runtime.message;
      if(runtime.credential_migrated)summary+=" Um token legado foi corrigido automaticamente.";
      setVoiceStatus(summary,runtime.state==="port_conflict"||runtime.state==="credentials_invalid"||voice.status==="invalid"?"warn":voice.configured?"success":"");
      if(voiceTechnicalOutput){
        voiceTechnicalOutput.textContent=JSON.stringify({
          active_model_id:data.active_model_id||null,
          voice:voice,
          runtime:runtime,
          installed:items.map(item=>({
            model_id:item.model_id,name:item.name,status:item.status,active:item.active,
            can_activate:item.can_activate,backend:item.backend,runtime_id:item.runtime_id,
            preparation_reason:item.preparation_reason
          }))
        },null,2);
      }
      updateVoiceControls();
    }catch(error){
      voiceSnapshot=null;
      voiceModelSelect.replaceChildren();
      const option=document.createElement("option");option.value="";option.textContent="Agent indisponível";voiceModelSelect.appendChild(option);
      if(voiceActiveStatus){voiceActiveStatus.textContent="Não verificado";voiceActiveStatus.className="status warn";}
      setVoiceStatus("Não foi possível consultar o runtime de voz: "+(error.message||"falha de conexão"),"warn");
      if(voiceTechnicalOutput)voiceTechnicalOutput.textContent=String(error.stack||error);
      updateVoiceControls();
    }finally{
      if(voiceRefreshButton)voiceRefreshButton.disabled=voiceBusy;
    }
  }
  async function activateSelectedVoice(){
    const modelId=voiceModelSelect?.value||"";
    if(!modelId||voiceBusy)return;
    voiceBusy=true;updateVoiceControls();
    setVoiceStatus("Validando arquivos e ativando o modelo selecionado…");
    try{
      const response=await fetch(VOICE_ACTIVATE_URL,{method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},targetAddressSpace:"loopback",
        body:JSON.stringify({model_id:modelId})});
      const data=await response.json();
      if(!response.ok)throw new Error(voiceErrorMessage(data.error||("HTTP "+response.status)));
      setVoiceStatus((data.name||modelId)+" está ativa. O runtime será iniciado na primeira síntese.","success");
      await refreshVoiceSettings();
    }catch(error){
      setVoiceStatus(error.message||"Não foi possível ativar a voz.","warn");
    }finally{
      voiceBusy=false;updateVoiceControls();
    }
  }
  async function playVoiceVerificationSample(){
    const AudioContextClass=window.AudioContext||window.webkitAudioContext;
    if(!AudioContextClass)throw new Error("Este navegador não oferece suporte ao Web Audio API.");
    const context=new AudioContextClass();
    let nextTime=0,lastEnd=0,lastRate=0,chunkCount=0,peak=0;
    try{
      const resumePromise=context.resume();
      await resumePromise;
      if(context.state!=="running")throw new Error("O navegador não autorizou a saída de áudio. Clique em Testar áudio novamente.");
      const response=await fetch(CHAT_SPEECH_URL,{method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},targetAddressSpace:"loopback",
        body:JSON.stringify({text:"Teste de voz local. Se você consegue ouvir esta frase, a síntese está funcionando.",voice_id:"pf_dora"})});
      if(!response.ok){
        let detail={};try{detail=await response.json();}catch{}
        throw new Error(voiceErrorMessage(detail.error||("HTTP "+response.status)));
      }
      if(!response.body||!response.body.getReader)throw new Error("O navegador não oferece suporte à leitura do áudio em fluxo.");
      const reader=response.body.getReader(),decoder=new TextDecoder();
      let pending="";
      function consume(line){
        if(!line.trim())return;
        const event=JSON.parse(line);
        if(event.type==="error"){
          const reason=event.error==="speech_generation_failed"&&event.detail
            ?event.error+" ("+event.detail+")":event.error;
          throw new Error(voiceErrorMessage(reason));
        }
        if(event.type!=="audio")return;
        const encoded=event.samples_f32le,rate=Number(event.sample_rate_hz||24000);
        if(typeof encoded!=="string"||!Number.isFinite(rate)||rate<8000||rate>96000)throw new Error("O runtime retornou um formato de áudio inválido.");
        const binary=atob(encoded);
        if(!binary.length||binary.length%4!==0)throw new Error("O runtime retornou uma amostra PCM incompleta.");
        const count=binary.length/4;
        const samples=new Float32Array(count),view=new DataView(new ArrayBuffer(binary.length));
        for(let i=0;i<count;i++){
          const bits=(binary.charCodeAt(i*4)&255)|((binary.charCodeAt(i*4+1)&255)<<8)|
            ((binary.charCodeAt(i*4+2)&255)<<16)|((binary.charCodeAt(i*4+3)&255)<<24);
          view.setUint32(i*4,bits>>>0,true);
        }
        for(let i=0;i<count;i++){
          const value=view.getFloat32(i*4,true);
          if(!Number.isFinite(value))throw new Error("O runtime retornou amostras inválidas.");
          samples[i]=value;peak=Math.max(peak,Math.abs(value));
        }
        const buffer=context.createBuffer(1,count,rate);
        buffer.copyToChannel(samples,0);
        const source=context.createBufferSource();source.buffer=buffer;source.connect(context.destination);
        const startAt=Math.max(nextTime,context.currentTime+0.025);
        source.start(startAt);
        nextTime=startAt+buffer.duration;
        lastEnd=nextTime;lastRate=rate;chunkCount++;
      }
      while(true){
        const part=await reader.read();
        if(part.done)break;
        pending+=decoder.decode(part.value,{stream:true});
        const lines=pending.split("\n");pending=lines.pop()||"";
        for(const line of lines)consume(line);
      }
      pending+=decoder.decode();
      if(pending.trim())consume(pending);
      if(!chunkCount||peak<0.00001)throw new Error("O runtime não produziu amostras de áudio audíveis.");
      const playbackMs=Math.max(0,(lastEnd-context.currentTime)*1000);
      await new Promise(resolve=>window.setTimeout(resolve,Math.min(12000,playbackMs+120)));
      if(context.state!=="running")throw new Error("O navegador interrompeu a saída de áudio durante o teste.");
      return {chunks:chunkCount,sampleRate:lastRate,durationSeconds:playbackMs/1000};
    }finally{
      try{await context.close();}catch{}
    }
  }
  async function testSelectedVoice(){
    const modelId=voiceModelSelect?.value||"";
    if(!modelId||modelId!==voiceSnapshot?.active_model_id||voiceBusy)return;
    voiceBusy=true;updateVoiceControls();
    setVoiceStatus("Iniciando a síntese real e validando a saída de áudio do navegador…");
    try{
      const result=await playVoiceVerificationSample();
      setVoiceStatus("Teste concluído: "+result.chunks+" bloco(s) de áudio · "+result.sampleRate+" Hz. O runtime sintetizou e o navegador reproduziu o áudio.","success");
      await refreshVoiceSettings();
    }catch(error){
      setVoiceStatus("Teste de voz falhou: "+(error.message||"erro desconhecido")+". Abra os detalhes técnicos abaixo para consultar o estado do runtime.","warn");
      await refreshVoiceSettings();
    }finally{
      voiceBusy=false;updateVoiceControls();
    }
  }
  function updateChatFontSize(){
    if(!chatFontSizeRange)return;
    const size=applyChatFontSize(chatFontSizeRange.value);
    saveLocalPreference("chat_font_size",size);
    if(chatFontSizeValue)chatFontSizeValue.textContent=size+" px";
  }
  if(chatFontSizeRange){
    chatFontSizeRange.value=String(getChatFontSize());
    applyChatFontSize(chatFontSizeRange.value);
    if(chatFontSizeValue)chatFontSizeValue.textContent=chatFontSizeRange.value+" px";
    chatFontSizeRange.addEventListener("input",updateChatFontSize);
  }
  const thinkModeDescriptions={
    normal:"Raciocínio padrão: até 2.048 tokens de saída e limite total de 10 minutos.",
    deep:"Análise mais longa: até 4.096 tokens de saída e limite total de 15 minutos.",
    extended:"Análise estendida: até 6.144 tokens de saída e limite total de 20 minutos. O Agent reduz o orçamento se RAM, contexto ou backend não comportarem o teto."
  };
  function updateThinkModeDescription(){
    if(thinkModeDescription)thinkModeDescription.textContent=thinkModeDescriptions[thinkModeSelect?.value||"normal"]||thinkModeDescriptions.normal;
  }
  if(thinkModeSelect){
    thinkModeSelect.value=localSettings.think_mode||"normal";
    updateThinkModeDescription();
    thinkModeSelect.addEventListener("change",()=>{
      saveLocalPreference("think_mode",thinkModeSelect.value);
      updateThinkModeDescription();
    });
  }
  function appendCheck(label,detail,ok){
    const row=document.createElement("div");
    row.className="setup-check";
    const indicator=document.createElement("span");
    indicator.className="setup-indicator "+(ok?"ok":"warn");
    indicator.textContent=ok?"✓":"!";
    const text=document.createElement("div");
    text.className="setup-check-text";
    const title=document.createElement("strong");
    title.textContent=label;
    const description=document.createElement("span");
    description.textContent=detail;
    text.append(title,description);
    row.append(indicator,text);
    checks.appendChild(row);
  }
  function setGpuDetail(message){if(gpuDetail)gpuDetail.textContent=message;}
  function updateGpuRangeLabel(){
    if(!gpuRange)return;
    const selected=Number(gpuRange.value);
    if(gpuValue)gpuValue.textContent=selected+"%";
    if(!gpuPowerPreviewStatus)return;
    if(!Number.isInteger(gpuPowerTargetPercent)){
      setSettingsFeedback(gpuPowerPreviewStatus,"Aguardando a leitura do limite ativo.","loading");
    }else if(selected!==gpuPowerTargetPercent){
      const driverLabel=Number.isInteger(gpuPowerCurrentPercent)
        ?" O driver informa "+gpuPowerCurrentPercent+"%."
        :" A leitura atual do driver está indisponível.";
      setSettingsFeedback(gpuPowerPreviewStatus,"Alteração pendente: "+selected+"% selecionado; "+(gpuPowerHasSavedPreference?"preferência salva: ":"referência atual: ")+gpuPowerTargetPercent+"%."+driverLabel+" Clique em Aplicar limite para solicitar a mudança.","pending");
    }else if(!gpuPowerHasSavedPreference){
      setSettingsFeedback(gpuPowerPreviewStatus,"Leitura atual do driver: "+gpuPowerTargetPercent+"%. Nenhuma preferência foi gravada ainda.","unknown");
    }else if(gpuPowerRestorePending||!Number.isInteger(gpuPowerCurrentPercent)||gpuPowerCurrentPercent!==gpuPowerTargetPercent){
      const driverLabel=Number.isInteger(gpuPowerCurrentPercent)
        ?" leitura atual do driver: "+gpuPowerCurrentPercent+"%."
        :" leitura atual do driver indisponível.";
      setSettingsFeedback(gpuPowerPreviewStatus,"Preferência de "+gpuPowerTargetPercent+"% salva, mas ainda não confirmada pelo driver;"+driverLabel,"pending");
    }else{
      setSettingsFeedback(gpuPowerPreviewStatus,"Confirmado · preferência salva e limite atual do driver em "+gpuPowerTargetPercent+"%.","saved");
    }
  }
  async function refreshGpuPower(){
    if(!gpuStatus||!gpuRange)return;
    gpuStatus.textContent="Verificando driver";gpuStatus.className="status";
    if(gpuApply)gpuApply.disabled=true;
    if(gpuRefresh)gpuRefresh.disabled=true;
    try{
      const response=await fetch(GPU_POWER_URL,{method:"GET",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1"},targetAddressSpace:"loopback"});
      const data=await response.json();
      if(!response.ok)throw new Error(data.error||("HTTP "+response.status));
      const savedPercent=Number.isInteger(data.saved_percent)?data.saved_percent:null;
      gpuPowerTargetPercent=savedPercent!==null?savedPercent:(Number.isInteger(data.current_percent)?data.current_percent:null);
      gpuPowerCurrentPercent=Number.isInteger(data.current_percent)?data.current_percent:null;
      gpuPowerHasSavedPreference=savedPercent!==null;
      gpuPowerRestorePending=data.restore_pending===true;
      if(!data.supported){
        gpuStatus.textContent=savedPercent!==null?"Limite salvo · driver indisponível":"Não disponível";
        gpuStatus.className="status warn";
        gpuRange.disabled=true;
        if(savedPercent!==null){
          if(gpuValue)gpuValue.textContent=savedPercent+"%";
          setGpuDetail("A preferência de "+savedPercent+"% está salva no computador, mas o Agent não encontrou o controle AMDGPU power1_cap para reaplicá-la. Ela será verificada novamente quando o driver estiver disponível.");
        }else{
          setGpuDetail("O driver não expôs um controle AMDGPU power1_cap compatível. Nenhum limite foi alterado.");
        }
        if(gpuWatts)gpuWatts.textContent="Controle de potência não detectado";
        setSettingsFeedback(gpuPowerPreviewStatus,
          savedPercent!==null?"Preferência de "+savedPercent+"% salva, mas o driver não disponibiliza o controle para aplicá-la.":"Controle de potência ainda não disponível no driver.",
          savedPercent!==null?"pending":"unknown");
        return;
      }
      gpuRange.min=String(Math.max(30,Number(data.min_percent)||30));
      gpuRange.max="100";
      const desiredPercent=savedPercent!==null?savedPercent:(Number(data.current_percent)||100);
      gpuRange.value=String(Math.min(100,Math.max(Number(gpuRange.min),desiredPercent)));
      gpuRange.disabled=!data.writable;
      updateGpuRangeLabel();
      updateGpuRangeLabel();
      const actualWatts=Number(data.current_watts);
      const savedLabel=savedPercent!==null?" · Salvo: "+savedPercent+"%":"";
      if(gpuWatts)gpuWatts.textContent="Atual no driver: "+actualWatts.toFixed(1)+" W"+savedLabel+
        " · Faixa: "+Number(data.min_watts).toFixed(1)+"–"+Number(data.max_watts).toFixed(1)+" W";
      if(data.restore_pending){
        gpuStatus.textContent="Salvo · aplicação pendente";
        gpuStatus.className="status warn";
      }else if(savedPercent!==null){
        gpuStatus.textContent=data.restored?"Limite restaurado":"Configuração salva neste computador";
        gpuStatus.className="status ok";
      }else{
        gpuStatus.textContent=data.writable?"AMDGPU disponível":"Permissão necessária";
        gpuStatus.className="status "+(data.writable?"ok":"warn");
      }
      if(gpuApply)gpuApply.disabled=!data.writable;
      if(data.restore_pending){
        const pendingReason=data.restore_error==="gpu_power_cap_permission_denied"
          ?"O percentual "+savedPercent+"% está salvo em preferences.json, mas o Agent ainda não tem permissão para escrever no driver. Configure a permissão dedicada ao grupo ialocal-gpu e entre novamente na sessão; ao atualizar esta página, o Agent tentará aplicar o valor salvo."
          :"O percentual "+savedPercent+"% está salvo neste computador, mas ainda não corresponde ao limite ativo do driver. O Agent tentará reaplicá-lo quando o controle estiver disponível.";
        setGpuDetail(pendingReason);
      }else if(data.restored){
        setGpuDetail("Limite restaurado automaticamente da configuração local: "+savedPercent+"% · "+actualWatts.toFixed(1)+" W. O valor será conferido novamente quando esta página for aberta.");
      }else if(savedPercent!==null){
        setGpuDetail("Configuração local e driver estão sincronizados. O alvo de "+savedPercent+"% está salvo em preferences.json e o limite atual é "+actualWatts.toFixed(1)+" W.");
      }else if(data.writable){
        setGpuDetail("Controle ativo. Ao clicar em Aplicar, o percentual escolhido será gravado no computador e restaurado automaticamente quando esta página consultar o Agent.");
      }else{
        setGpuDetail("O driver oferece o controle, mas o agente não tem permissão de escrita. Configure a permissão dedicada para o grupo ialocal-gpu; depois será necessário sair e entrar novamente na sessão.");
      }
      if(data.writable){
        if(gpuPermissionCommand)gpuPermissionCommand.hidden=true;
        if(gpuCopyPermission)gpuCopyPermission.hidden=true;
      }else{
        if(gpuPermissionCommand){gpuPermissionCommand.textContent=data.permission_setup_command||"";gpuPermissionCommand.hidden=!data.permission_setup_command;}
        if(gpuCopyPermission)gpuCopyPermission.hidden=!data.permission_setup_command;
      }
    }catch(error){
      gpuStatus.textContent="Agente indisponível";gpuStatus.className="status warn";
      gpuRange.disabled=true;
      setGpuDetail("Não foi possível consultar a configuração local da GPU: "+(error.message||"erro de conexão"));
    }finally{if(gpuRefresh)gpuRefresh.disabled=false;}
  }
  async function applyGpuPower(){
    if(!gpuRange||!gpuApply)return;
    const percent=Number(gpuRange.value);
    gpuApply.disabled=true;gpuStatus.textContent="Salvando e aplicando…";
    setSettingsFeedback(gpuPowerPreviewStatus,"Enviando "+percent+"% ao Agent e ao driver…","saving");
    try{
      const response=await fetch(GPU_POWER_URL,{method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},targetAddressSpace:"loopback",
        body:JSON.stringify({percent})});
      const data=await response.json();
      if(!response.ok){
        const messages={invalid_gpu_power_percent:"Escolha um limite entre 30% e 100%.",
          gpu_power_settings_write_failed:"Não foi possível gravar a preferência no arquivo local do Agent.",
          gpu_power_cap_permission_denied:"O limite foi recebido, mas o sistema negou a escrita no driver.",
          amd_power_cap_unavailable:"O driver AMDGPU não disponibiliza este controle.",
          gpu_power_cap_apply_failed:"O driver recusou a alteração do limite de potência."};
        throw new Error(messages[data.error]||data.error||("HTTP "+response.status));
      }
      await refreshGpuPower();
      if(data.saved&&data.applied){
        gpuPowerTargetPercent=percent;
        gpuPowerCurrentPercent=percent;
        gpuPowerHasSavedPreference=true;
        gpuPowerRestorePending=false;
        gpuStatus.textContent="Salvo e aplicado";gpuStatus.className="status ok";
        setSettingsFeedback(gpuPowerPreviewStatus,"Confirmado: "+percent+"% foi salvo e aplicado ao driver.","saved");
        setNotice("Limite de potência salvo no computador e aplicado à GPU.");
      }else if(data.saved){
        gpuPowerTargetPercent=percent;
        gpuPowerHasSavedPreference=true;
        gpuPowerRestorePending=true;
        gpuStatus.textContent="Salvo · aguardando aplicação";gpuStatus.className="status warn";
        setSettingsFeedback(gpuPowerPreviewStatus,"Preferência de "+percent+"% salva, mas o driver ainda não confirmou a aplicação.","pending");
        if(data.restore_error==="gpu_power_cap_permission_denied"){
          setGpuDetail("O limite de "+percent+"% foi salvo no computador, mas ainda não foi aplicado por falta de permissão no driver. Configure o acesso do grupo ialocal-gpu e atualize esta página para tentar novamente.");
        }else{
          setGpuDetail("O limite de "+percent+"% foi salvo no computador. A aplicação será repetida assim que o controle AMDGPU estiver disponível.");
        }
        setNotice("Preferência da GPU salva. A aplicação física ainda está pendente.");
      }else{
        throw new Error("O Agent não confirmou a persistência da configuração.");
      }
    }catch(error){
      setGpuDetail(error.message||"Não foi possível salvar o limite.");
      setSettingsFeedback(gpuPowerPreviewStatus,error.message||"Não foi possível salvar e aplicar o limite.","error");
      gpuStatus.textContent="Falha ao salvar";gpuStatus.className="status warn";
    }finally{gpuApply.disabled=gpuRange.disabled;}
  }
  function setGpuFanDetail(message){if(gpuFanDetail)gpuFanDetail.textContent=message;}
  function updateGpuFanPendingFeedback(){
    if(!gpuFanFeedback)return;
    if(!gpuFanSavedSettings){
      setSettingsFeedback(gpuFanFeedback,"Aguardando a leitura do perfil salvo pelo Agent.","loading");
      return;
    }
    const currentEnabled=Boolean(gpuFanEnabled?.checked);
    const currentProfile=String(gpuFanProfile?.value||"balanced");
    const currentMax=Number(gpuFanMaxRpm?.value);
    const maxChanged=gpuFanSavedSettings.maxRpm!==null&&Number.isFinite(currentMax)
      &&Math.round(currentMax)!==Math.round(gpuFanSavedSettings.maxRpm);
    const changed=currentEnabled!==gpuFanSavedSettings.enabled
      ||currentProfile!==gpuFanSavedSettings.profile
      ||maxChanged;
    if(changed){
      setSettingsFeedback(gpuFanFeedback,"Alterações pendentes · aplique o perfil para atualizar o controlador em segundo plano.","pending");
    }else if(gpuFanSavedSettings.restorePending){
      setSettingsFeedback(gpuFanFeedback,"Preferências salvas · ativação do controlador ainda pendente.","pending");
    }else if(gpuFanSavedSettings.supported){
      setSettingsFeedback(gpuFanFeedback,gpuFanSavedSettings.enabled
        ?"Perfil salvo · controlador térmico "+(gpuFanSavedSettings.active?"ativo":"aguardando ativação")+"."
        :"Perfil salvo · controle adaptativo desligado e modo automático do driver preservado.","saved");
    }else{
      setSettingsFeedback(gpuFanFeedback,"Leitura do controlador indisponível; nenhuma alteração foi presumida.","unknown");
    }
  }
  function updateGpuFanRpmLabel(){
    if(!gpuFanMaxRpmValue||!gpuFanMaxRpm)return;
    const value=Number(gpuFanMaxRpm.value);
    gpuFanMaxRpmValue.textContent=Number.isFinite(value)?value.toLocaleString("pt-BR")+" RPM":"— RPM";
  }
  function updateGpuFanApplyState(data){
    if(!gpuFanApply)return;
    const wantsEnabled=Boolean(gpuFanEnabled?.checked);
    gpuFanApply.disabled=gpuFanBusy||(wantsEnabled&&(!data.supported||!data.writable||!data.service_installed||(!data.service_active&&data.mode!==2)));
  }
  async function refreshGpuFan(syncControls=true){
    if(!gpuFanStatus||gpuFanRefreshing)return;
    gpuFanRefreshing=true;
    if(gpuFanRefresh)gpuFanRefresh.disabled=true;
    try{
      const response=await fetch(GPU_FAN_URL,{method:"GET",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1"},targetAddressSpace:"loopback"});
      const data=await response.json();
      if(!response.ok)throw new Error(data.error||("HTTP "+response.status));
      const sensors=data.sensors||{};
      gpuFanSavedSettings={
        enabled:data.saved_enabled===true,
        profile:String(data.saved_profile||"balanced"),
        maxRpm:data.saved_max_rpm!==null&&data.saved_max_rpm!==undefined&&Number.isFinite(Number(data.saved_max_rpm))&&Number(data.saved_max_rpm)>0
          ?Number(data.saved_max_rpm):(data.fan_max_rpm!==null&&data.fan_max_rpm!==undefined&&Number.isFinite(Number(data.fan_max_rpm))&&Number(data.fan_max_rpm)>0?Number(data.fan_max_rpm):null),
        restorePending:data.restore_pending===true,
        supported:data.supported===true,
        active:data.service_active===true
      };
      if(syncControls){
        if(gpuFanEnabled)gpuFanEnabled.checked=data.saved_enabled===true;
        if(gpuFanProfile)gpuFanProfile.value=data.saved_profile||"balanced";
      }
      const driverMaxRpm=Number(data.fan_max_rpm);
      const minimumRpm=Number(data.minimum_configurable_rpm);
      if(gpuFanMaxRpm){
        const current=Number(gpuFanMaxRpm.value);
        if(Number.isFinite(driverMaxRpm)&&driverMaxRpm>0&&Number.isFinite(minimumRpm)&&minimumRpm>0&&minimumRpm<=driverMaxRpm){
          gpuFanMaxRpm.min=String(minimumRpm);
          gpuFanMaxRpm.max=String(driverMaxRpm);
          gpuFanMaxRpm.step=String(driverMaxRpm>=2500?25:10);
          if(syncControls){
            const saved=Number(data.saved_max_rpm);
            gpuFanMaxRpm.value=String(Number.isFinite(saved)?Math.max(minimumRpm,Math.min(driverMaxRpm,saved)):driverMaxRpm);
          }else if(!Number.isFinite(current)||current<minimumRpm||current>driverMaxRpm){
            gpuFanMaxRpm.value=String(driverMaxRpm);
          }
          gpuFanMaxRpm.disabled=!data.supported;
          if(gpuFanRpmScaleMin)gpuFanRpmScaleMin.textContent=minimumRpm.toLocaleString("pt-BR")+" RPM";
          if(gpuFanRpmScaleMax)gpuFanRpmScaleMax.textContent="Máximo do driver: "+driverMaxRpm.toLocaleString("pt-BR")+" RPM";
        }else{
          gpuFanMaxRpm.disabled=true;
          if(gpuFanRpmScaleMin)gpuFanRpmScaleMin.textContent="Não informado";
          if(gpuFanRpmScaleMax)gpuFanRpmScaleMax.textContent="Limite do driver indisponível";
        }
        updateGpuFanRpmLabel();
      }
      const rpm=data.fan_rpm===null||data.fan_rpm===undefined?NaN:Number(data.fan_rpm);
      const pwm=data.pwm_percent===null||data.pwm_percent===undefined?NaN:Number(data.pwm_percent);
      const temperature=data.control_temp_c===null||data.control_temp_c===undefined?NaN:Number(data.control_temp_c);
      if(gpuFanRpm)gpuFanRpm.textContent=Number.isFinite(rpm)&&rpm>=0?rpm.toLocaleString("pt-BR")+" RPM":"— RPM";
      if(gpuFanPwm)gpuFanPwm.textContent=Number.isFinite(pwm)?pwm.toFixed(1).replace(".",",")+"%":"—";
      if(gpuFanControlTemp)gpuFanControlTemp.textContent=Number.isFinite(temperature)?temperature.toFixed(1).replace(".",",")+" °C":"— °C";
      if(gpuFanEdge)gpuFanEdge.textContent=Number.isFinite(Number(sensors.edge))?Number(sensors.edge).toFixed(1).replace(".",",")+" °C":"— °C";
      if(gpuFanJunction)gpuFanJunction.textContent=Number.isFinite(Number(sensors.junction))?Number(sensors.junction).toFixed(1).replace(".",",")+" °C":"— °C";
      if(gpuFanMemory)gpuFanMemory.textContent=Number.isFinite(Number(sensors.memory))?Number(sensors.memory).toFixed(1).replace(".",",")+" °C":"— °C";
      if(!data.supported){
        gpuFanStatus.textContent="AMDGPU sem interface compatível";gpuFanStatus.className="status warn";
        setGpuFanDetail("O driver não expõe os sensores ou os controles PWM necessários. Nenhuma alteração foi feita.");
      }else if(data.service_active){
        const atLimit=Number.isFinite(temperature)&&temperature>=90;
        gpuFanStatus.textContent=atLimit?"Teto de RPM ativo · temperatura crítica":"Controle adaptativo ativo";gpuFanStatus.className=atLimit?"status warn":"status ok";
        setGpuFanDetail(atLimit?"Temperatura crítica detectada. O teto de "+(Number(data.saved_max_rpm)||"configurado")+" RPM continua sendo respeitado; o controlador não o ultrapassa.":"Perfil "+(data.saved_profile||"balanced")+" ativo em segundo plano. Teto configurado: "+(Number(data.saved_max_rpm)||"máximo do driver")+" RPM. Controle térmico: "+(data.control_sensor||"sensor mais quente")+". O serviço continua trabalhando com a página fechada.");
      }else if(data.restore_pending){
        gpuFanStatus.textContent="Aplicação pendente";gpuFanStatus.className="status warn";
        setGpuFanDetail("O controle está salvo como ativo, mas o serviço não está em execução. Verifique as permissões do grupo ialocal-gpu e o estado de ialocal-gpu-fan.service.");
      }else if(data.mode===1){
        gpuFanStatus.textContent="Controle manual externo";gpuFanStatus.className="status warn";
        setGpuFanDetail("Outro processo deixou o driver em modo PWM manual. O IAlocal não assumirá esse controle automaticamente; restaure pwm1_enable=2 antes de ativar.");
      }else if(data.mode===0){
        gpuFanStatus.textContent="PWM desabilitado pelo driver";gpuFanStatus.className="status warn";
        setGpuFanDetail("O driver informa pwm1_enable=0. O IAlocal não assumirá o controle até que o modo automático do driver esteja disponível.");
      }else if(!data.writable){
        gpuFanStatus.textContent="Permissão necessária";gpuFanStatus.className="status warn";
        setGpuFanDetail("A ventoinha é detectada, mas o Agent não pode escrever em pwm1/pwm1_enable. Execute o helper abaixo e entre novamente na sessão.");
      }else if(!data.service_installed){
        gpuFanStatus.textContent="Atualize o Agent";gpuFanStatus.className="status warn";
        setGpuFanDetail("O hardware é compatível, mas a unidade systemd do controlador não está instalada. Atualize o IAlocal Agent para 0.31.45.");
      }else{
        gpuFanStatus.textContent="Controle automático do driver";gpuFanStatus.className="status";
        setGpuFanDetail("Sensores detectados. Ative o controlador para substituir temporariamente a curva automática do driver. Ao desativar, o modo automático é restaurado.");
      }
      if(gpuFanEnabled)gpuFanEnabled.disabled=!data.supported&&data.saved_enabled!==true;
      if(gpuFanProfile)gpuFanProfile.disabled=false;
      if(gpuFanPermissionCommand){gpuFanPermissionCommand.textContent=data.permission_setup_command||"";gpuFanPermissionCommand.hidden=Boolean(data.writable)||!data.permission_setup_command;}
      if(gpuFanCopyPermission)gpuFanCopyPermission.hidden=Boolean(data.writable)||!data.permission_setup_command;
      updateGpuFanApplyState(data);
      updateGpuFanPendingFeedback();
    }catch(error){
      gpuFanStatus.textContent="Agent indisponível";gpuFanStatus.className="status warn";
      setGpuFanDetail("Não foi possível consultar os sensores da ventoinha: "+(error.message||"erro de conexão"));
      setSettingsFeedback(gpuFanFeedback,"Falha ao consultar o controlador: "+(error.message||"erro de conexão"),"error");
      if(gpuFanApply)gpuFanApply.disabled=true;
    }finally{gpuFanRefreshing=false;if(gpuFanRefresh)gpuFanRefresh.disabled=false;}
  }
  async function applyGpuFan(){
    if(!gpuFanEnabled||!gpuFanProfile||!gpuFanApply||gpuFanBusy)return;
    gpuFanBusy=true;gpuFanApply.disabled=true;
    let failureMessage="";
    const enabled=gpuFanEnabled.checked,profile=gpuFanProfile.value;
    const fanPayload={enabled,profile};
    if(gpuFanMaxRpm&&!gpuFanMaxRpm.disabled)fanPayload.max_rpm=Number(gpuFanMaxRpm.value);
    gpuFanStatus.textContent=enabled?"Ativando controle térmico…":"Restaurando controle automático…";
    setSettingsFeedback(gpuFanFeedback,"Enviando o perfil térmico ao controlador…","saving");
    try{
      const response=await fetch(GPU_FAN_URL,{method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},targetAddressSpace:"loopback",
        body:JSON.stringify(fanPayload)});
      const data=await response.json();
      if(!response.ok){
        const messages={
          gpu_fan_permission_denied:"Permissão PWM ausente. Execute o helper de permissões e entre novamente na sessão.",
          gpu_fan_service_not_installed:"A unidade do controlador não está instalada. Atualize o Agent para 0.31.47.",
          gpu_fan_manual_control_conflict:"Outro controlador já está no modo manual. Restaure o automático antes de assumir o controle.",
          gpu_fan_driver_control_disabled:"O driver informa pwm1_enable=0. Restaure o controle automático do driver antes de ativar o gerenciador.",
          amd_gpu_fan_unavailable:"O driver AMDGPU não disponibiliza controle de ventoinha compatível.",
          amd_gpu_fan_sensor_read_failed:"Não foi possível ler sensores térmicos válidos da GPU.",
          gpu_fan_service_start_failed:"O systemd não conseguiu iniciar o controlador. Consulte o journal da unidade ialocal-gpu-fan.service.",
          gpu_fan_service_stop_failed:"Não foi possível parar o serviço. Verifique o systemd do usuário.",
          gpu_fan_service_action_failed:"Não foi possível executar a ação do systemd. Consulte o estado e o journal da unidade ialocal-gpu-fan.service.",
          gpu_fan_systemd_unavailable:"O systemd do usuário não está disponível nesta sessão.",
          invalid_gpu_fan_profile:"Selecione um perfil térmico válido.",
          invalid_gpu_fan_max_rpm:"Escolha um teto de RPM dentro da faixa informada pelo driver.",
          gpu_fan_rpm_limit_unavailable:"O driver não forneceu os limites de rotação necessários.",
          gpu_fan_rpm_sensor_unavailable:"Não foi possível confirmar a rotação pelo tacômetro. O controle manual será encerrado para não violar o teto configurado."
        };
        throw new Error(messages[data.error]||data.error||("HTTP "+response.status));
      }
      if(gpuFanEnabled)gpuFanEnabled.checked=data.saved_enabled===true;
      if(gpuFanProfile)gpuFanProfile.value=data.saved_profile||profile;
      if(gpuFanMaxRpm&&Number.isFinite(Number(data.saved_max_rpm)))gpuFanMaxRpm.value=String(data.saved_max_rpm);
      updateGpuFanRpmLabel();
      if(enabled&&data.service_active){
        setSettingsFeedback(gpuFanFeedback,"Perfil salvo e controlador adaptativo confirmado como ativo.","saved");
        setNotice("Controle térmico adaptativo ativado. O serviço permanece ativo em segundo plano.");
      }else if(!enabled){
        setSettingsFeedback(gpuFanFeedback,"Preferências salvas · controle automático original do driver restaurado.","saved");
        setNotice("Controle automático da ventoinha restaurado.");
      }else{
        setSettingsFeedback(gpuFanFeedback,"Preferências salvas, mas a ativação do controlador continua pendente.","pending");
        setNotice("Preferências salvas, mas a ativação do controlador está pendente.");
      }
    }catch(error){
      failureMessage=error&&error.message?error.message:"Não foi possível aplicar o perfil térmico.";
      await refreshGpuFan(false);
      gpuFanStatus.textContent="Falha no controlador";gpuFanStatus.className="status warn";
      setGpuFanDetail(failureMessage);
      setSettingsFeedback(gpuFanFeedback,failureMessage,"error");
    }finally{
      gpuFanBusy=false;
      if(!failureMessage)await refreshGpuFan(false);
    }
  }
  function setUpdateState(label,detail,kind=""){
    if(updateBadge){updateBadge.textContent=label;updateBadge.className="status"+(kind?" "+kind:"");}
    if(updateInfo)updateInfo.textContent=detail||"";
  }
  async function checkUpdates(){
    if(!updateCheck||!updateApply)return;
    updateCheck.disabled=true;updateApply.disabled=true;setUpdateState("Consultando","Consultando a versão mais recente do IAlocal Agent…");
    try{
      const response=await fetch(UPDATE_CHECK_URL,{method:"GET",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1"},targetAddressSpace:"loopback"});
      const payload=await response.json().catch(()=>({}));
      const data=payload&&typeof payload==="object"?payload:{};
      if(!response.ok){
        const code=String(data.error||"");
        const serverMessage=String(data.message||"");
        const diagnostic=[code,serverMessage].filter(Boolean).join(": ");
        const failure=new Error("HTTP "+response.status+(diagnostic?": "+diagnostic:""));
        failure.httpStatus=response.status;
        failure.code=code;
        throw failure;
      }
      updateCommit=data.latest_commit||"";
      const automatic=data.automatic_updates||{};
      const automaticLabel=automatic.enabled
        ? "Atualização automática ativa: verificação a cada "+String(automatic.interval_hours||12)+" horas."
        : "Agendador automático não detectado. Execute uma vez a instalação ou atualize o Agent para habilitá-lo.";
      const lastUpdate=data.last_update||{};
      if(data.update_available && ["scheduled","running"].includes(lastUpdate.status)){
        setUpdateState("Atualizando automaticamente",automaticLabel+" Commit "+String(lastUpdate.commit||updateCommit).slice(0,12)+" em processamento.","ok");
        updateApply.disabled=true;
      }else if(data.update_available){
        setUpdateState("Atualização disponível",automaticLabel+" Versão instalada: "+String(data.installed_version||data.current_version||"desconhecida")+". Nova versão do Agent: "+String(data.latest_agent_version||"disponível")+".", "warn");
        updateApply.disabled=!/^[0-9a-f]{40}$/.test(updateCommit);
      }else{
        setUpdateState("Atualizado",automaticLabel+" Versão "+String(data.installed_version||data.current_version||"do Agent")+" instalada. Mudanças apenas no site não reinstalam o Agent.","ok");
      }
    }catch(error){
      updateCommit="";
      const detail=String(error.message||"");
      if(error.httpStatus===404 || /HTTP 404|not_found/i.test(detail)){
        setUpdateState("Endpoint de atualização ausente",
          "O Agent respondeu, mas não reconheceu GET /v1/update/check. O pacote pode ter sido instalado sem que o processo ativo carregasse a nova versão. Não execute o instalador novamente ainda; confirme o serviço local e tente verificar outra vez. Diagnóstico: "+detail,
          "warn");
      }else if(/update_check_failed/i.test(detail)){
        setUpdateState("Falha na verificação",
          "O Agent reconheceu a rota de atualização, mas a consulta interna falhou. Isso não significa que o atualizador esteja ausente; não repita a instalação por causa deste erro. Diagnóstico: "+detail,
          "warn");
      }else{
        setUpdateState("Indisponível","Não foi possível consultar o GitHub ou o agente local: "+(detail||"erro de conexão"),"warn");
      }
    }finally{updateCheck.disabled=false;}
  }
  async function applyUpdate(){
    if(!updateCommit||!updateApply)return;
    if(!window.confirm("Instalar o commit "+updateCommit.slice(0,12)+" da branch main? O IAlocal Agent será reiniciado. Os modelos e arquivos de memória não serão removidos."))return;
    updateApply.disabled=true;updateCheck.disabled=true;
    setUpdateState("Preparando","Solicitando atualização segura ao agente local…");
    try{
      const response=await fetch(UPDATE_APPLY_URL,{method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},targetAddressSpace:"loopback",
        body:JSON.stringify({commit_sha:updateCommit})});
      const data=await response.json();
      if(!response.ok)throw new Error(data.error||("HTTP "+response.status));
      setUpdateState("Instalando","Commit "+updateCommit.slice(0,12)+" recebido. O agente está criando backup, validando e instalando os arquivos…");
      for(let attempt=0;attempt<90;attempt++){
        await new Promise(resolve=>window.setTimeout(resolve,2000));
        try{
          const statusResponse=await fetch(UPDATE_STATUS_URL,{method:"GET",mode:"cors",credentials:"omit",cache:"no-store",
            headers:{"X-IAlocal-Client":"web-v1"},targetAddressSpace:"loopback"});
          if(!statusResponse.ok)continue;
          const status=await statusResponse.json();
          if(status.status==="success"){
            setUpdateState("Atualização concluída","Commit "+String(status.commit||updateCommit).slice(0,12)+" instalado. Recarregando a interface…","ok");
            window.setTimeout(()=>window.location.reload(),1200);return;
          }
          if(status.status==="failed"){
            const failure=new Error(status.error||"A instalação falhou; o backup foi restaurado quando possível.");
            failure.updateFailed=true;throw failure;
          }
        }catch(error){
          if(error.updateFailed)throw error;
          // The local agent intentionally restarts during installation; network errors are expected.
        }
      }
      throw new Error("Tempo de espera excedido. Verifique o serviço ialocal-agent e o estado da atualização.");
    }catch(error){
      setUpdateState("Falha na atualização",error.message||"Não foi possível atualizar.","warn");
      updateApply.disabled=false;
    }finally{updateCheck.disabled=false;}
  }
  async function refreshStatus(){
    refresh.disabled=true;
    setNotice("Verificando o ambiente local…");
    try{
      const response=await fetch(SETUP_STATUS_URL,{
        method:"GET",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1"},targetAddressSpace:"loopback"
      });
      const data=await response.json();
      if(!response.ok)throw new Error(data.error||("HTTP "+response.status));
      const agent=data.agent||{},ollama=data.ollama||{};
      const optimization=data.optimization||{};
      const manager=ollama.manager||"missing";
      const state=ollama.state||"unknown";
      const managerLabel={user:"systemd do usuário",system:"systemd do sistema",external:"processo externo/manual",manual:"instalado, sem serviço",missing:"não instalado"};
      checks.replaceChildren();
      appendCheck("IAlocal Agent","v"+(agent.version||"desconhecida")+" · ativo e respondendo",true);
      appendCheck("Binário Ollama",ollama.binary||"Não encontrado no PATH",Boolean(ollama.binary));
      appendCheck("Runtime Ollama",ollama.online?"API local respondendo em 127.0.0.1:11434":"API local offline",Boolean(ollama.online));
      appendCheck("Inicialização automática",managerLabel[manager]||manager,
        state==="active"||ollama.enabled||manager==="external");
      runtimeStatus.className="status "+(ollama.online?"ok":"warn");
      runtimeStatus.textContent=ollama.online?"Ollama conectado":"Ollama offline";
      runtimeInfo.replaceChildren();
      const info=document.createElement("p");
      info.className="panel-description";
      info.textContent=(ollama.model_count||0)+" modelo(s) disponível(is). Serviço: "+(managerLabel[manager]||manager)+". "+(ollama.enabled?"Inicialização automática habilitada.":"");
      runtimeInfo.appendChild(info);
      if(manager==="system"){
        const note=document.createElement("p");
        note.className="setup-note";
        note.textContent="Ollama usa um serviço global existente. O IAlocal o preserva; iniciar, parar ou reiniciar esse serviço exige administração do sistema.";
        runtimeInfo.appendChild(note);
      }else if(manager==="external"||manager==="manual"){
        const note=document.createElement("p");
        note.className="setup-note";
        note.textContent="O Ollama está instalado ou respondendo, mas não há uma unidade systemd do usuário reconhecida. Execute novamente o instalador para configurar a inicialização automática.";
        runtimeInfo.appendChild(note);
      }else if(manager==="missing"){
        const note=document.createElement("p");
        note.className="setup-note";
        note.textContent="O Ollama não foi encontrado. Execute o instalador abaixo para preparar o runtime e o agente.";
        runtimeInfo.appendChild(note);
      }else if(manager==="user"&&ollama.online&&state!=="active"){
        const note=document.createElement("p");
        note.className="setup-note";
        note.textContent="Ollama está respondendo, mas a instância atual não pertence à unidade systemd. Para evitar conflito na porta local, o IAlocal não iniciará outra instância. Quando encerrar o processo manual, atualize o estado e use Iniciar.";
        runtimeInfo.appendChild(note);
      }else if(manager==="user"){
        const note=document.createElement("p");
        note.className="setup-note";
        note.textContent="Este serviço pode ser controlado diretamente por esta página. O serviço é iniciado automaticamente nos logins do usuário.";
        runtimeInfo.appendChild(note);
      }
      const controllable=manager==="user";
      const activeEnvironment=optimization.active_environment||{};
      const vulkan=optimization.vulkan||{};
      if(ollamaKvCacheType&&!ollamaKvCacheType.dataset.initialized){
        const value=activeEnvironment.OLLAMA_KV_CACHE_TYPE;
        if(["f16","q8_0","q4_0"].includes(value))ollamaKvCacheType.value=value;
        ollamaKvCacheType.dataset.initialized="true";
      }
      if(ollamaNumParallel&&!ollamaNumParallel.dataset.initialized){
        const value=activeEnvironment.OLLAMA_NUM_PARALLEL;
        if(["1","2"].includes(value))ollamaNumParallel.value=value;
        ollamaNumParallel.dataset.initialized="true";
      }
      if(ollamaGpuOverhead&&!ollamaGpuOverhead.dataset.initialized){
        const value=Number(activeEnvironment.OLLAMA_GPU_OVERHEAD);
        if(Number.isFinite(value)&&value>0){
          const mib=Math.round(value/(1024*1024));
          if(["256","384","512","768","1024"].includes(String(mib)))ollamaGpuOverhead.value=String(mib);
        }
        ollamaGpuOverhead.dataset.initialized="true";
      }
      const overheadBytes=Number(activeEnvironment.OLLAMA_GPU_OVERHEAD);
      const overheadMiB=Number.isFinite(overheadBytes)&&overheadBytes>0
        ?Math.round(overheadBytes/(1024*1024)):512;
      ollamaSavedProfile={
        kv_cache_type:String(activeEnvironment.OLLAMA_KV_CACHE_TYPE||"q8_0"),
        num_parallel:Number(activeEnvironment.OLLAMA_NUM_PARALLEL||1),
        gpu_overhead_mib:overheadMiB
      };
      ollamaProfileManaged=optimization.managed_dropin_present===true;
      ollamaProfileConflict=optimization.managed_dropin_conflict===true;
      const process=optimization.process||{};
      if(ollamaOptimizationStatus){
        const managed=optimization.managed_dropin_present===true;
        ollamaOptimizationStatus.textContent=managed?"Perfil do IAlocal instalado":vulkan.available?"RADV detectado":"Vulkan não confirmado";
        ollamaOptimizationStatus.className="status "+(managed?"ok":vulkan.available?"warn":"");
      }
      if(ollamaOptimizationInfo){
        const lines=[
          "GPU: "+((Array.isArray(vulkan.devices)&&vulkan.devices.length)?vulkan.devices.join(", "):"não detectada"),
          "Driver: "+String(vulkan.driver_name||"não identificado")+" · Mesa "+String(vulkan.mesa_version||"não identificada"),
          "RADV_PERFTEST ativo: "+String(activeEnvironment.RADV_PERFTEST||"padrão"),
          "Vulkan Ollama: "+String(activeEnvironment.OLLAMA_VULKAN||"padrão"),
          "Flash Attention: "+String(activeEnvironment.OLLAMA_FLASH_ATTENTION||"padrão"),
          "KV Cache: "+String(activeEnvironment.OLLAMA_KV_CACHE_TYPE||"F16/padrão"),
          "Paralelismo: "+String(activeEnvironment.OLLAMA_NUM_PARALLEL||"padrão"),
          "Modelos residentes: "+String(activeEnvironment.OLLAMA_MAX_LOADED_MODELS||"padrão"),
          "OLLAMA_GPU_OVERHEAD configurado (não é reserva física confirmada): "+
            (Number(activeEnvironment.OLLAMA_GPU_OVERHEAD)>0?bytes(Number(activeEnvironment.OLLAMA_GPU_OVERHEAD)):"padrão"),
          "LLAMA_ARG_FIT_TARGET: "+(activeEnvironment.LLAMA_ARG_FIT_TARGET&&activeEnvironment.LLAMA_ARG_FIT_TARGET!=="default"
            ?String(activeEnvironment.LLAMA_ARG_FIT_TARGET)+" MiB"
            :"padrão do llama.cpp"),
          "Perfil selecionado: KV "+String(ollamaKvCacheType?.value||"q8_0")+
            " · paralelismo "+String(ollamaNumParallel?.value||"1")+
            " · GPU overhead "+String(ollamaGpuOverhead?.value||"512")+" MiB/GPU"
        ];
        if(!process.readable)lines.push("Ambiente efetivo do processo: indisponível (permissão de leitura /proc ou processo ausente).");
        if(optimization.context_policy)lines.push(String(optimization.context_policy));
        if(optimization.managed_dropin_conflict)lines.push("Conflito: existe um arquivo com o nome do perfil, mas ele não pertence ao IAlocal; nada foi sobrescrito.");
        ollamaOptimizationInfo.textContent=lines.join("\n");
      }
      const profileEditable=!ollamaOptimizationBusy&&optimization.apply_supported===true&&optimization.managed_dropin_conflict!==true;
      [ollamaKvCacheType,ollamaNumParallel,ollamaGpuOverhead].forEach(control=>{if(control)control.disabled=!profileEditable;});
      if(ollamaOptimizationApply)ollamaOptimizationApply.disabled=!profileEditable;
      if(ollamaOptimizationRestore)ollamaOptimizationRestore.disabled=ollamaOptimizationBusy||optimization.apply_supported!==true||optimization.managed_dropin_present!==true;
      updateOllamaOptimizationFeedback();
      if(start)start.disabled=!controllable||state==="active"||ollama.online;
      if(stop)stop.disabled=!controllable||state!=="active";
      if(restart)restart.disabled=!controllable||state!=="active";
      setAgentStatus(true,agent.version||"","Linux");
      if(ollama.online)setNotice("Ambiente local pronto. Você já pode abrir o Chat.");
      else if(manager==="user")setNotice("O agente está ativo. Inicie o Ollama nesta página para liberar o Chat.");
      else setNotice("Agente conectado. Revise a instalação e o estado do runtime abaixo.");
    }catch(error){
      checks.replaceChildren();
      appendCheck("IAlocal Agent","Não foi possível conectar ao agente local.",false);
      runtimeStatus.className="status warn";
      runtimeStatus.textContent="Agente offline";
      runtimeInfo.replaceChildren();
      const note=document.createElement("p");
      note.className="panel-description";
      note.textContent="Execute o instalador e permita a conexão local do navegador. Depois atualize esta verificação. ("+(error.message||"falha de conexão")+")";
      runtimeInfo.appendChild(note);
      if(start)start.disabled=true;
      if(ollamaOptimizationApply)ollamaOptimizationApply.disabled=true;
      if(ollamaOptimizationRestore)ollamaOptimizationRestore.disabled=true;
      if(stop)stop.disabled=true;
      if(restart)restart.disabled=true;
      setAgentStatus(false,"","","Agente offline");
      setNotice("O IAlocal Agent não está respondendo. Instale ou atualize o ambiente abaixo.");
    }finally{
      refresh.disabled=false;
    }
  }
  async function ollamaOptimizationAction(action){
    if(!["apply","restore"].includes(action)||ollamaOptimizationBusy)return;
    const applying=action==="apply";
    const profileOptions=applying?{
      kv_cache_type:String(ollamaKvCacheType?.value||"q8_0"),
      num_parallel:Number(ollamaNumParallel?.value||1),
      gpu_overhead_mib:Number(ollamaGpuOverhead?.value||512)
    }:null;
    if(applying){
      const precision=profileOptions.kv_cache_type==="q4_0"
        ?" Q4_0 economiza mais memória, mas pode causar perda numérica mais perceptível."
        :profileOptions.kv_cache_type==="f16"
          ?" F16 mantém maior precisão, mas usa aproximadamente o dobro da memória de Q8_0."
          :" Q8_0 reduz aproximadamente pela metade o KV Cache com pequena perda de precisão.";
      const parallel=profileOptions.num_parallel===2
        ?" Duas solicitações simultâneas podem aumentar a pressão de RAM/VRAM e reduzir tokens/s por resposta."
        :" Paralelismo 1 prioriza latência e margem de memória.";
      const overhead=" OLLAMA_GPU_OVERHEAD solicitado: "+profileOptions.gpu_overhead_mib+" MiB/GPU (margem do backend, não reserva física garantida).";
      if(!window.confirm("Aplicar o perfil Ollama selecionado? O serviço do usuário será reiniciado. O tipo de KV Cache é global para todos os modelos."+precision+parallel+overhead+" Nenhuma unidade systemd global será modificada."))return;
    }
    if(!applying&&!window.confirm("Remover apenas o perfil gerenciado pelo IAlocal e restaurar as configurações anteriores do serviço Ollama?"))return;
    ollamaOptimizationBusy=true;
    setSettingsFeedback(ollamaOptimizationFeedback,applying?"Aplicando o perfil e reiniciando o serviço Ollama…":"Restaurando as configurações anteriores do Ollama…","saving");
    if(ollamaOptimizationApply)ollamaOptimizationApply.disabled=true;
    if(ollamaOptimizationRestore)ollamaOptimizationRestore.disabled=true;
    [ollamaKvCacheType,ollamaNumParallel,ollamaGpuOverhead].forEach(control=>{if(control)control.disabled=true;});
    setNotice(applying?"Aplicando perfil Vulkan/RADV ao Ollama…":"Restaurando as configurações anteriores do Ollama…");
    try{
      const response=await fetch(OLLAMA_OPTIMIZATION_URL+"/"+action,{
        method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
        targetAddressSpace:"loopback",body:JSON.stringify(profileOptions||{})
      });
      const data=await response.json().catch(()=>({}));
      if(!response.ok){
        const errors={
          ollama_service_admin_required:"Ollama usa um serviço systemd global. O IAlocal não o altera automaticamente; configure-o manualmente com privilégios administrativos.",
          ollama_user_service_not_managed:"Ollama não está sob uma unidade systemd do usuário gerenciada. Nenhuma configuração foi alterada.",
          ollama_external_process_active:"Foi detectado um processo Ollama externo/manual. Encerre-o ou gerencie o serviço antes de aplicar o perfil.",
          ollama_profile_dropin_conflict:"Já existe um drop-in com o nome reservado, mas ele não pertence ao IAlocal. Ele foi preservado.",
          ollama_profile_restart_failed:"O serviço não reiniciou com o novo perfil. A configuração anterior foi restaurada."
        };
        throw new Error(errors[data.error]||data.error||("HTTP "+response.status));
      }
      await refreshStatus();
      setSettingsFeedback(ollamaOptimizationFeedback,applying
        ?(data.restart_required
          ?"Perfil salvo · o Ollama estava inativo e usará as opções na próxima inicialização."
          :"Perfil aplicado · consulte o diagnóstico do processo para confirmar as variáveis em uso.")
        :"Perfil removido · configurações anteriores restauradas.","saved");
      setNotice(applying
        ?(data.restart_required
          ?"Perfil salvo. O Ollama estava inativo; as opções serão usadas na próxima inicialização."
          :"Perfil aplicado. Confirme no diagnóstico se o processo Ollama já está usando as novas variáveis.")
        :"Perfil removido. As configurações originais do Ollama foram restauradas.");
    }catch(error){
      await refreshStatus();
      setSettingsFeedback(ollamaOptimizationFeedback,"Não foi possível "+(applying?"aplicar":"restaurar")+" o perfil: "+(error.message||"falha de conexão"),"error");
      setNotice("Não foi possível "+(applying?"aplicar":"restaurar")+" o perfil: "+(error.message||"falha de conexão"));
    }finally{
      ollamaOptimizationBusy=false;
      await refreshStatus();
    }
  }
  async function runtimeAction(action){
    if(action==="stop"&&!window.confirm("Parar o Ollama? O Chat ficará indisponível até o runtime ser iniciado novamente."))return;
    [start,stop,restart].forEach(button=>{if(button)button.disabled=true;});
    setNotice(action==="start"?"Iniciando Ollama…":action==="stop"?"Parando Ollama…":"Reiniciando Ollama…");
    try{
      const response=await fetch(RUNTIME_ACTION_URL,{
        method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
        targetAddressSpace:"loopback",body:JSON.stringify({action})
      });
      const data=await response.json();
      if(!response.ok){
        const errors={
          user_service_not_managed:"Este Ollama não é gerenciado pelo serviço do usuário. Nenhum serviço global foi alterado.",
          runtime_action_failed:"O systemd não conseguiu executar a ação solicitada."
        };
        throw new Error(errors[data.error]||data.error||("HTTP "+response.status));
      }
      await refreshStatus();
      setNotice(action==="start"?"Ollama iniciado.":action==="stop"?"Ollama parado.":"Ollama reiniciado.");
    }catch(error){
      await refreshStatus();
      setNotice("Não foi possível executar a ação: "+(error.message||"erro de conexão"));
    }
  }
  if(copy&&command)copy.addEventListener("click",async()=>{
    try{await navigator.clipboard.writeText(command.textContent);copy.textContent="Comando copiado";}
    catch{copy.textContent="Selecione e copie o comando acima";}
  });
  refresh.addEventListener("click",()=>{void refreshStatus();void refreshEnvironmentProvisioner();});
  if(updateCheck)updateCheck.addEventListener("click",checkUpdates);
  if(updateApply)updateApply.addEventListener("click",applyUpdate);
  if(settingsPersistenceCopy&&settingsPersistencePath)settingsPersistenceCopy.addEventListener("click",async()=>{
    try{
      await navigator.clipboard.writeText(settingsPersistencePath.textContent||"");
      settingsPersistenceCopy.textContent="Caminho copiado";
    }catch{
      settingsPersistenceCopy.textContent="Não foi possível copiar";
    }
    window.setTimeout(()=>{settingsPersistenceCopy.textContent="Copiar caminho";},1800);
  });
  if(gpuRefresh)gpuRefresh.addEventListener("click",refreshGpuPower);
  if(gpuRange)gpuRange.addEventListener("input",updateGpuRangeLabel);
  if(gpuApply)gpuApply.addEventListener("click",applyGpuPower);
  if(gpuFanRefresh)gpuFanRefresh.addEventListener("click",()=>refreshGpuFan(true));
  if(gpuFanApply)gpuFanApply.addEventListener("click",applyGpuFan);
  if(gpuFanEnabled)gpuFanEnabled.addEventListener("change",()=>{updateGpuFanPendingFeedback();void refreshGpuFan(false);});
  if(gpuFanProfile)gpuFanProfile.addEventListener("change",()=>{updateGpuFanPendingFeedback();void refreshGpuFan(false);});
  if(gpuFanMaxRpm)gpuFanMaxRpm.addEventListener("input",()=>{updateGpuFanRpmLabel();updateGpuFanPendingFeedback();});
  if(gpuFanCopyPermission&&gpuFanPermissionCommand)gpuFanCopyPermission.addEventListener("click",async()=>{
    try{await navigator.clipboard.writeText(gpuFanPermissionCommand.textContent);gpuFanCopyPermission.textContent="Comando copiado";}
    catch{gpuFanCopyPermission.textContent="Selecione e copie o comando acima";}
    window.setTimeout(()=>{gpuFanCopyPermission.textContent="Copiar comando de permissão";},1800);
  });
  if(gpuCopyPermission&&gpuPermissionCommand)gpuCopyPermission.addEventListener("click",async()=>{
    try{await navigator.clipboard.writeText(gpuPermissionCommand.textContent);gpuCopyPermission.textContent="Comando copiado";}
    catch{gpuCopyPermission.textContent="Selecione e copie o comando acima";}
  });
  if(ollamaOptimizationApply)ollamaOptimizationApply.addEventListener("click",()=>ollamaOptimizationAction("apply"));
  if(ollamaOptimizationRestore)ollamaOptimizationRestore.addEventListener("click",()=>ollamaOptimizationAction("restore"));
  [ollamaKvCacheType,ollamaNumParallel,ollamaGpuOverhead].forEach(control=>{
    control?.addEventListener("change",updateOllamaOptimizationFeedback);
  });
  if(start)start.addEventListener("click",()=>runtimeAction("start"));
  if(stop)stop.addEventListener("click",()=>runtimeAction("stop"));
  if(restart)restart.addEventListener("click",()=>runtimeAction("restart"));
  if(voiceModelSelect)voiceModelSelect.addEventListener("change",updateVoiceControls);
  if(voiceRefreshButton)voiceRefreshButton.addEventListener("click",refreshVoiceSettings);
  if(voiceActivateButton)voiceActivateButton.addEventListener("click",activateSelectedVoice);
  if(voiceTestButton)voiceTestButton.addEventListener("click",testSelectedVoice);
  refreshVoiceSettings();
  refreshStatus();
  refreshEnvironmentProvisioner();
  environmentRefresh?.addEventListener("click",refreshEnvironmentProvisioner);
  checkUpdates();
  refreshGpuPower();
  void refreshGpuFan(true);
  window.setInterval(()=>{if(!document.hidden&&!gpuFanBusy)void refreshGpuFan(false);},5000);
}


const MODEL_STORE_CATALOG=[
  {name:"qwen3:0.6b",family:"Qwen",familyLabel:"Qwen 3",brand:"qwen",category:"Compacto",task:"Assistente geral",description:"Modelo ultracompacto para conversas e tarefas cotidianas.",requirements:{ramGb:2.5,vramGb:0.8,cpuFallback:true,quantization:"tag padrão do Ollama",contextTokens:4096}},
  {name:"qwen3:1.7b",family:"Qwen",familyLabel:"Qwen 3",brand:"qwen",category:"Compacto",task:"Assistente geral",description:"Boa capacidade para tarefas gerais com baixo consumo.",requirements:{ramGb:4,vramGb:1.5,cpuFallback:true,quantization:"tag padrão do Ollama",contextTokens:4096}},
  {name:"qwen3:4b",family:"Qwen",familyLabel:"Qwen 3",brand:"qwen",reasoningMode:"hybrid",category:"Equilibrado",task:"Thinking alternável · instruções · código",description:"Modelo original Qwen3 de 4B com suporte a modos Thinking e não-Thinking selecionáveis pelo template de conversa, além de instruções, análise e programação.",requirements:{ramGb:6,vramGb:3,cpuFallback:true,quantization:"tag padrão do Ollama",contextTokens:4096}},
  {name:"qwen2.5-coder:3b",family:"Qwen",familyLabel:"Qwen2.5-Coder",brand:"qwen",category:"Programação",task:"Geração e correção de código",description:"Modelo especializado em código, raciocínio de programação e reparo de erros. 32K de contexto na variante Ollama.",requirements:{ramGb:5,vramGb:2,cpuFallback:true,quantization:"tag Q4 do Ollama",contextTokens:32768}},
  {name:"starcoder2:3b",family:"BigCode",familyLabel:"StarCoder2",brand:"bigcode",category:"Programação",task:"Completar código · Fill-in-the-Middle",description:"Modelo compacto para completar trechos, funções e blocos de código; contexto de 16K.",requirements:{ramGb:5,vramGb:2,cpuFallback:true,quantization:"tag Q4 do Ollama",contextTokens:16384}},
  {name:"deepseek-coder:1.3b",family:"DeepSeek",familyLabel:"DeepSeek Coder",brand:"deepseek",category:"Programação",task:"Código com baixo consumo",description:"Modelo compacto para geração e preenchimento de código em várias linguagens; contexto de 16K.",requirements:{ramGb:3,vramGb:1.2,cpuFallback:true,quantization:"Q4_0 do Ollama",contextTokens:16384}},
  {name:"gemma3:1b",family:"Gemma",familyLabel:"Gemma 3",brand:"gemma",category:"Compacto",task:"Assistente geral",description:"Alternativa compacta para execução local.",requirements:{ramGb:3,vramGb:1,cpuFallback:true,quantization:"tag padrão do Ollama",contextTokens:4096}},
  {name:"gemma3:4b",family:"Gemma",familyLabel:"Gemma 3",brand:"gemma",category:"Multimodal",task:"Texto e visão",description:"Modelo multimodal para conversas e compreensão de imagens.",requirements:{ramGb:7,vramGb:4,cpuFallback:true,quantization:"tag padrão do Ollama",contextTokens:4096}},
  {name:"llama3.2:1b",family:"Llama",familyLabel:"Llama 3.2",brand:"llama",category:"Compacto",task:"Assistente geral",description:"Modelo pequeno para tarefas rápidas e instruções.",requirements:{ramGb:3,vramGb:1.2,cpuFallback:true,quantization:"tag padrão do Ollama",contextTokens:4096}},
  {name:"deepseek-r1:1.5b",family:"DeepSeek",familyLabel:"DeepSeek R1",brand:"deepseek",category:"Raciocínio",task:"Raciocínio",description:"Modelo destilado voltado a tarefas com etapas de raciocínio.",requirements:{ramGb:3.5,vramGb:1.5,cpuFallback:true,quantization:"tag padrão do Ollama",contextTokens:4096}},
  {name:"nomic-embed-text",family:"Nomic",familyLabel:"Nomic",brand:"nomic",category:"Embeddings",task:"Vetorização",description:"Embeddings para busca semântica e recuperação de contexto.",requirements:{ramGb:2,vramGb:0.5,cpuFallback:true,quantization:"tag padrão do Ollama",contextTokens:2048}},
  {name:"llama3.1:8b",family:"Llama",familyLabel:"Llama 3.1",brand:"llama",category:"Avançado",task:"Assistente geral",description:"Modelo de 8B com maior capacidade para instruções e análise.",requirements:{ramGb:11,vramGb:5.5,cpuFallback:true,quantization:"tag padrão do Ollama",contextTokens:4096}},
  {name:"qwen3.5:9b",family:"Qwen",familyLabel:"Qwen 3.5",brand:"qwen",category:"Avançado",task:"Raciocínio e multimodal",description:"Modelo mais capaz; a estimativa depende da variante e quantização efetivamente baixadas.",requirements:{ramGb:12,vramGb:6.5,cpuFallback:true,quantization:"tag padrão do Ollama",contextTokens:4096}},
  {name:"deepseek-r1:8b",family:"DeepSeek",familyLabel:"DeepSeek R1",brand:"deepseek",category:"Raciocínio",task:"Raciocínio",description:"Modelo destilado de maior porte para tarefas analíticas.",requirements:{ramGb:11,vramGb:5.5,cpuFallback:true,quantization:"tag padrão do Ollama",contextTokens:4096}},
  {name:"qwen3:14b",family:"Qwen",familyLabel:"Qwen 3",brand:"qwen",category:"Avançado",task:"Raciocínio e código",description:"Modelo maior para instruções complexas e programação.",requirements:{ramGb:17,vramGb:9.5,cpuFallback:true,quantization:"tag padrão do Ollama",contextTokens:4096}},
  {name:"gemma3:12b",family:"Gemma",familyLabel:"Gemma 3",brand:"gemma",category:"Avançado",task:"Texto e visão",description:"Modelo multimodal de porte elevado.",requirements:{ramGb:16,vramGb:8.5,cpuFallback:true,quantization:"tag padrão do Ollama",contextTokens:4096}},
  {name:"gpt-oss:20b",displayName:"OpenAI gpt-oss · 20B",family:"GPT-OSS",familyLabel:"OpenAI gpt-oss · 20.9B · MoE",brand:"openai",developer:"OpenAI",category:"Raciocínio avançado",task:"Raciocínio · agentes · uso de ferramentas · saídas estruturadas",description:"Modelo open-weight da OpenAI com arquitetura Transformer Mixture-of-Experts: 20,9B parâmetros totais e cerca de 3,6B ativos por token. A tag oficial do Ollama usa MXFP4 e ocupa aproximadamente 14 GB. Suporta raciocínio configurável, chamadas de ferramentas e contexto nativo de 128K. O número de parâmetros ativos não representa o tamanho dos pesos que precisam estar disponíveis na memória.",parameters:"20,9B total · 3,6B ativos/token",architecture:"Transformer MoE · 24 camadas",variant:"MXFP4 · tag oficial Ollama",downloadSizeLabel:"14 GB · MXFP4",maxContextTokens:131072,nativeContextTokens:131072,license:"Apache License 2.0",source:"https://ollama.com/library/gpt-oss",source_url:"https://openai.com/index/introducing-gpt-oss/",requirement_notes:"Estimativa conservadora baseada no checkpoint MXFP4 de 12,8 GiB. O alvo de VRAM representa residência integral dos pesos na GPU; com menos VRAM, a execução depende de offload para RAM/CPU. O catálogo inicia em 4K de contexto para reduzir o KV cache; aumentar até 128K eleva muito o consumo de memória.",requirements:{ramGb:12.8,vramGb:12.8,cpuFallback:true,quantization:"MXFP4 · tag oficial do Ollama (~14 GB)",contextTokens:4096}},
  {name:"qwen3:32b",family:"Qwen",familyLabel:"Qwen 3",brand:"qwen",category:"Muito grande",task:"Raciocínio e código",description:"Modelo de grande porte, voltado a tarefas complexas.",requirements:{ramGb:30,vramGb:20,cpuFallback:true,quantization:"tag padrão do Ollama",contextTokens:4096}},
  {name:"gemma3:27b",family:"Gemma",familyLabel:"Gemma 3",brand:"gemma",category:"Muito grande",task:"Texto e visão",description:"Modelo multimodal de grande porte.",requirements:{ramGb:26,vramGb:17,cpuFallback:true,quantization:"tag padrão do Ollama",contextTokens:4096}},
  {name:"llama3.3:70b",family:"Llama",familyLabel:"Llama 3.3",brand:"llama",category:"Muito grande",task:"Assistente geral",description:"Modelo de 70B que exige uma plataforma de memória muito maior.",requirements:{ramGb:52,vramGb:40,cpuFallback:true,quantization:"tag padrão do Ollama",contextTokens:4096}},
  {name:"hf.co/bartowski/Meta-Llama-3.1-8B-Instruct-abliterated-GGUF:Q4_K_M",displayName:"Meta-Llama 3.1 8B Instruct Abliterated · Q4_K_M",family:"Meta Llama 3.1",familyLabel:"Llama 3.1 · GGUF Q4_K_M",brand:"llama",category:"Assistente avançado",task:"Instruções e conversação",description:"Fine-tune abliterated de 8B parâmetros em GGUF Q4_K_M, publicado no Hugging Face e importado pelo Ollama via hf.co. Quantização de aproximadamente 4,92 GB.",source:"https://huggingface.co/bartowski/Meta-Llama-3.1-8B-Instruct-abliterated-GGUF",license:"Llama 3.1 Community License",requirements:{ramGb:8.5,vramGb:5.5,cpuFallback:true,quantization:"Q4_K_M · GGUF (~4,92 GB)",contextTokens:4096}},
  {name:"qwen2.5-coder:1.5b",family:"Qwen",familyLabel:"Qwen2.5-Coder · 1.5B",brand:"qwen",category:"Programação",task:"Geração, correção e compreensão de código",description:"Variante compacta do Qwen2.5-Coder para geração, raciocínio e reparo de código. Artefato Ollama publicado com 986 MB e janela máxima de 32K; a ficha usa 8K como contexto inicial conservador.",downloadSizeLabel:"986 MB · tag padrão Ollama",maxContextTokens:32768,license:"Apache License 2.0",source:"https://ollama.com/library/qwen2.5-coder",requirements:{ramGb:2.5,vramGb:1.3,cpuFallback:true,quantization:"Tag padrão do Ollama; quantização exata verificável após pull",contextTokens:8192}},
  {name:"qwen2.5-coder:7b",family:"Qwen",familyLabel:"Qwen2.5-Coder · 7B",brand:"qwen",category:"Programação",task:"Programação avançada · geração, correção e raciocínio",description:"Variante 7B para tarefas de programação mais exigentes. Artefato Ollama publicado com 4,7 GB e janela máxima de 32K; início recomendado em 8K para controlar a memória.",downloadSizeLabel:"4,7 GB · tag padrão Ollama",maxContextTokens:32768,license:"Apache License 2.0",source:"https://ollama.com/library/qwen2.5-coder",requirements:{ramGb:7.5,vramGb:5.3,cpuFallback:true,quantization:"Tag padrão do Ollama; quantização exata verificável após pull",contextTokens:8192}},
  {name:"starcoder2:7b",family:"BigCode",familyLabel:"StarCoder2 · 7B",brand:"bigcode",category:"Programação",task:"Completar código · Fill-in-the-Middle",description:"Modelo de código treinado para completar e editar trechos em múltiplas linguagens. Artefato Ollama de 4,0 GB e janela máxima de 16K; contexto inicial de 8K.",downloadSizeLabel:"4,0 GB · tag padrão Ollama",maxContextTokens:16384,license:"Apache License 2.0",source:"https://ollama.com/library/starcoder2",requirements:{ramGb:6.5,vramGb:4.6,cpuFallback:true,quantization:"Tag padrão do Ollama; quantização exata verificável após pull",contextTokens:8192}},
  {name:"granite-code:3b",family:"Granite",familyLabel:"IBM Granite Code · 3B",brand:"ibm",category:"Programação",task:"Geração, explicação e correção de código",description:"Modelo de código da IBM para geração, explicação, correção e documentação. Artefato Ollama de 2,0 GB; a página da variante publica janela de até 125K. Contexto inicial conservador de 8K.",downloadSizeLabel:"2,0 GB · tag padrão Ollama",maxContextTokens:125000,license:"Apache License 2.0",source:"https://ollama.com/library/granite-code",requirements:{ramGb:3.5,vramGb:2.5,cpuFallback:true,quantization:"Tag padrão do Ollama; quantização exata verificável após pull",contextTokens:8192}},
  {name:"yi-coder:1.5b",family:"Yi-Coder",familyLabel:"Yi-Coder · 1.5B",brand:"01ai",category:"Programação",task:"Código multilíngue · contexto longo",description:"Modelo compacto de programação com suporte declarado a 52 linguagens e janela máxima de 128K. Artefato Ollama de 866 MB; contexto inicial recomendado de 8K.",downloadSizeLabel:"866 MB · tag padrão Ollama",maxContextTokens:131072,license:"Apache License 2.0",source:"https://ollama.com/library/yi-coder",requirements:{ramGb:2.5,vramGb:1.3,cpuFallback:true,quantization:"Tag padrão do Ollama; quantização exata verificável após pull",contextTokens:8192}},
  {name:"phi4-mini:3.8b",family:"Phi",familyLabel:"Microsoft Phi-4 Mini · 3.8B",brand:"microsoft",category:"Texto e raciocínio",task:"Instruções, lógica e matemática",description:"Modelo compacto focado em seguimento de instruções, raciocínio, lógica e matemática. Artefato Ollama Q4_K_M de 2,5 GB e janela máxima de 128K; iniciar em 8K para limitar KV cache.",downloadSizeLabel:"2,5 GB · Q4_K_M",maxContextTokens:131072,license:"MIT License",source:"https://ollama.com/library/phi4-mini",requirements:{ramGb:4.5,vramGb:3,cpuFallback:true,quantization:"Q4_K_M",contextTokens:8192}},
  {name:"llama3.2:3b",family:"Llama",familyLabel:"Llama 3.2 · 3B",brand:"llama",category:"Texto e conversa",task:"Conversação multilíngue, resumo e uso de ferramentas",description:"Modelo de texto multilíngue da Meta para conversação, resumo, reescrita e uso de ferramentas. Artefato Ollama de 2,0 GB e janela máxima de 128K; contexto inicial de 8K.",downloadSizeLabel:"2,0 GB · tag padrão Ollama",maxContextTokens:131072,license:"Meta Llama 3.2 Community License",source:"https://ollama.com/library/llama3.2",requirements:{ramGb:4,vramGb:2.5,cpuFallback:true,quantization:"Tag padrão do Ollama; quantização exata verificável após pull",contextTokens:8192}},
  {name:"qwen3:8b",family:"Qwen",familyLabel:"Qwen 3 · 8B",brand:"qwen",category:"Texto e raciocínio",task:"Raciocínio, instruções e programação geral",description:"Variante densa de 8B que preenche a lacuna entre Qwen3 4B e 14B. Artefato Ollama publicado com 5,2 GB e janela máxima indicada de 40K; começar em 8K para controlar RAM e KV cache.",downloadSizeLabel:"5,2 GB · tag padrão Ollama",maxContextTokens:40960,license:"Apache License 2.0",source:"https://ollama.com/library/qwen3",requirements:{ramGb:7.5,vramGb:5.8,cpuFallback:true,quantization:"Tag padrão do Ollama; quantização exata verificável após pull",contextTokens:8192}},

  {name:"hf.co/souvik-biswas/qwen-frontend-0.8b-gguf",displayName:"Frontend-Qwen · 0.8B",family:"Qwen Frontend",familyLabel:"Frontend-Qwen · HTML / CSS / JS",brand:"qwen",category:"Frontend especializado",task:"HTML · CSS Vanilla · JavaScript Vanilla",description:"Fine-tune compacto de Qwen3.5-0.8B voltado à criação de interfaces em arquivo único: HTML semântico, CSS vanilla e JavaScript vanilla, sem depender de frameworks. GGUF Q4_K_M de 529 MB; contexto inicial conservador de 4K.",downloadSizeLabel:"529 MB · GGUF Q4_K_M",maxContextTokens:262144,license:"Apache License 2.0",source:"https://huggingface.co/souvik-biswas/qwen-frontend-0.8b-gguf",requirements:{ramGb:1.5,vramGb:0.7,cpuFallback:true,quantization:"GGUF Q4_K_M",contextTokens:4096}},
  {name:"hf.co/JetBrains/Mellum-4b-sft-python-gguf:Q8_0",displayName:"JetBrains Mellum · Python 4B",family:"Mellum Python",familyLabel:"JetBrains Mellum · 4B · Q8_0",brand:"generic",category:"Python especializado",task:"Conclusão e sugestão de código Python",description:"Modelo da JetBrains ajustado especificamente para conclusão de código Python em IDEs. A variante oficial GGUF Q8_0 tem 4,27 GB; não é um agente geral de repositório e seu principal foco é completar código com contexto local.",downloadSizeLabel:"4,27 GB · GGUF Q8_0",maxContextTokens:8192,license:"Apache License 2.0",source:"https://huggingface.co/JetBrains/Mellum-4b-sft-python-gguf",requirements:{ramGb:6.8,vramGb:4.9,cpuFallback:true,quantization:"GGUF Q8_0",contextTokens:8192}},
  {name:"sqlcoder:7b",displayName:"SQLCoder · 7B",family:"SQLCoder",familyLabel:"Defog SQLCoder · 7B",brand:"generic",category:"Banco de dados",task:"Texto para SQL · consultas analíticas",description:"Modelo ajustado especificamente para converter perguntas em linguagem natural em consultas SQL a partir de um schema fornecido. Artefato Ollama de 4,1 GB e janela publicada de 32K; contexto inicial de 8K. Gera SQL, mas não executa nem valida permissões no banco.",downloadSizeLabel:"4,1 GB · Ollama Q4",maxContextTokens:32768,license:"CC BY-SA 4.0 (pesos)",source:"https://ollama.com/library/sqlcoder",requirements:{ramGb:6.6,vramGb:4.7,cpuFallback:true,quantization:"Tag Ollama 7B · Q4",contextTokens:8192}},
  {name:"codegemma:2b",displayName:"CodeGemma · 2B",family:"CodeGemma",familyLabel:"Google CodeGemma · 2B",brand:"gemma",category:"Conclusão de código",task:"Fill-in-the-Middle · conclusão rápida",description:"Variante pré-treinada de 2B focada em preenchimento rápido de código a partir de prefixos e sufixos, além de geração de trechos. Mais indicada para autocompletar do que para tarefas longas de agente. Artefato Ollama de 1,6 GB.",downloadSizeLabel:"1,6 GB · Ollama",maxContextTokens:8192,license:"Gemma Terms of Use",source:"https://ollama.com/library/codegemma",requirements:{ramGb:3.2,vramGb:1.9,cpuFallback:true,quantization:"Tag Ollama 2B",contextTokens:8192}},
  {name:"stable-code:3b",displayName:"Stable Code · 3B",family:"Stable Code",familyLabel:"Stability AI · 3B · FIM",brand:"generic",category:"Conclusão de código",task:"Fill-in-the-Middle · edição de trechos",description:"Modelo compacto da Stability AI para conclusão de código com capacidade Fill-in-the-Middle e contexto publicado de até 16K. Útil para completar funções e editar trechos em Python, JavaScript, Java, Rust e outras linguagens. Artefato Ollama de 1,6 GB.",downloadSizeLabel:"1,6 GB · Ollama",maxContextTokens:16384,license:"Stability AI Community License",source:"https://ollama.com/library/stable-code",requirements:{ramGb:3.2,vramGb:1.9,cpuFallback:true,quantization:"Tag Ollama 3B",contextTokens:8192}},
  {name:"codeqwen:7b",displayName:"CodeQwen1.5 · 7B",family:"CodeQwen",familyLabel:"CodeQwen1.5 · 7B · 92 linguagens",brand:"qwen",category:"Programação multilíngue",task:"Geração · correção · Text-to-SQL",description:"Modelo de programação pré-treinado em 3 trilhões de tokens de código, com suporte declarado a 92 linguagens, até 64K de contexto, correção de bugs e Text-to-SQL. Artefato Ollama de 4,2 GB; contexto inicial conservador de 8K.",downloadSizeLabel:"4,2 GB · Ollama",maxContextTokens:65536,license:"Tongyi Qianwen License Agreement",source:"https://ollama.com/library/codeqwen",requirements:{ramGb:7,vramGb:4.8,cpuFallback:true,quantization:"Tag Ollama 7B",contextTokens:8192}},
  {name:"deepcoder:1.5b",displayName:"DeepCoder · 1.5B",family:"DeepCoder",familyLabel:"DeepCoder · 1.5B · Q4_K_M",brand:"generic",category:"Raciocínio de código",task:"Resolução de problemas · raciocínio sobre código",description:"Variante compacta da família DeepCoder, ajustada por reinforcement learning para resolução de problemas de programação. Tag Ollama Q4_K_M de 1,1 GB. A janela publicada chega a 128K, mas o catálogo inicia em 8K para evitar consumo excessivo de KV cache.",downloadSizeLabel:"1,1 GB · Q4_K_M",maxContextTokens:131072,license:"MIT License",source:"https://ollama.com/library/deepcoder",requirements:{ramGb:2.5,vramGb:1.3,cpuFallback:true,quantization:"Q4_K_M",contextTokens:8192}},
  {name:"magicoder:7b",displayName:"Magicoder · 7B",family:"Magicoder",familyLabel:"Magicoder · OSS-Instruct · 7B",brand:"generic",category:"Geração de código",task:"Instruções de programação · geração e explicação",description:"Modelo de programação instruído com a técnica OSS-Instruct, treinado com 75 mil exemplos sintéticos derivados de trechos de código aberto. Focado em transformar instruções em soluções de código e explicar implementações. Artefato Ollama Q4_0 de 3,8 GB e contexto de até 16K.",downloadSizeLabel:"3,8 GB · Q4_0",maxContextTokens:16384,license:"Llama 2 Community License (variante Ollama S-CL)",source:"https://ollama.com/library/magicoder",requirements:{ramGb:6.2,vramGb:4.4,cpuFallback:true,quantization:"Q4_0",contextTokens:8192}},
  {name:"hf.co/bartowski/Qwen_Qwen3-4B-Thinking-2507-GGUF:Q6_K",displayName:"Qwen3-4B-Thinking-2507 · Q6_K",family:"Qwen3 Thinking 2507",familyLabel:"Qwen3 · Thinking 2507 · 4B · GGUF Q6_K",brand:"qwen",developer:"Alibaba · Qwen",reasoningMode:"thinking",category:"Raciocínio avançado",task:"Raciocínio · matemática · ciência · programação",description:"Qwen3-4B-Thinking-2507 oficial, quantizado em GGUF Q6_K por bartowski. Modelo denso de 4,0B parâmetros para lógica, matemática, ciência, programação e uso de ferramentas. Esta variante funciona exclusivamente em modo thinking; o template de conversa já ativa o raciocínio automaticamente. O arquivo Q6_K ocupa 3,31 GB. Contexto nativo de 262.144 tokens; o catálogo inicia em 8K para controlar o consumo do KV cache. Instalação direta no Ollama pelo repositório GGUF do Hugging Face.",parameters:"4,0B",architecture:"Qwen3",variant:"Q6_K · GGUF",downloadSizeLabel:"3,31 GB · GGUF Q6_K",maxContextTokens:262144,nativeContextTokens:262144,license:"Apache-2.0",source:"https://huggingface.co/bartowski/Qwen_Qwen3-4B-Thinking-2507-GGUF",source_url:"https://huggingface.co/Qwen/Qwen3-4B-Thinking-2507",requirements:{ramGb:7,vramGb:4.8,cpuFallback:true,amdBackendUnverified:true,quantization:"GGUF Q6_K · 3,31 GB",contextTokens:8192}},
  {name:"hf.co/bartowski/Qwen_Qwen3-4B-Thinking-2507-GGUF:Q8_0",displayName:"Qwen3-4B-Thinking-2507 · Q8_0",family:"Qwen3 Thinking 2507",familyLabel:"Qwen3 · Thinking 2507 · 4B · GGUF Q8_0",brand:"qwen",developer:"Alibaba · Qwen",reasoningMode:"thinking",category:"Raciocínio avançado",task:"Raciocínio · matemática · ciência · programação",description:"Qwen3-4B-Thinking-2507 oficial, quantizado em GGUF Q8_0 por bartowski. Modelo denso de 4,0B parâmetros para lógica, matemática, ciência, programação e uso de ferramentas. Esta variante funciona exclusivamente em modo thinking; o template de conversa já ativa o raciocínio automaticamente. O arquivo Q8_0 ocupa 4,28 GB. Contexto nativo de 262.144 tokens; o catálogo inicia em 8K para controlar o consumo do KV cache. Instalação direta no Ollama pelo repositório GGUF do Hugging Face.",parameters:"4,0B",architecture:"Qwen3",variant:"Q8_0 · GGUF",downloadSizeLabel:"4,28 GB · GGUF Q8_0",maxContextTokens:262144,nativeContextTokens:262144,license:"Apache-2.0",source:"https://huggingface.co/bartowski/Qwen_Qwen3-4B-Thinking-2507-GGUF",source_url:"https://huggingface.co/Qwen/Qwen3-4B-Thinking-2507",requirements:{ramGb:8,vramGb:5.8,cpuFallback:true,amdBackendUnverified:true,quantization:"GGUF Q8_0 · 4,28 GB",contextTokens:8192}},
  {name:"hf.co/bartowski/Qwen_Qwen3-4B-Thinking-2507-GGUF:Q4_K_M","displayName":"Qwen3-4B-Thinking-2507 · Q4_K_M","family":"Qwen3 Thinking 2507","familyLabel":"Qwen3 · Thinking-2507 · 4B · GGUF Q4_K_M","brand":"qwen","developer":"Alibaba · Qwen","reasoningMode":"thinking","category":"Raciocínio avançado","task":"Raciocínio · matemática · ciência · programação","description":"Qwen3-4B-Thinking-2507 oficial, quantizado em GGUF Q4_K_M por bartowski. Modelo denso de 4,0B parâmetros. Esta variante funciona exclusivamente em modo thinking; o template ativa o raciocínio automaticamente. Arquivo de 2.50 GB. Contexto nativo de 262.144 tokens; o catálogo inicia em 8K para controlar o KV cache.","parameters":"4,0B","architecture":"Qwen3","variant":"Q4_K_M · GGUF","downloadSizeLabel":"2,50 GB · GGUF Q4_K_M","maxContextTokens":262144,"nativeContextTokens":262144,"license":"Apache-2.0","source":"https://huggingface.co/bartowski/Qwen_Qwen3-4B-Thinking-2507-GGUF","source_url":"https://huggingface.co/Qwen/Qwen3-4B-Thinking-2507","requirements":{"ramGb":6.5,"vramGb":4.2,"cpuFallback":true,"amdBackendUnverified":true,"quantization":"GGUF Q4_K_M · 2,50 GB","contextTokens":8192}},
  {name:"hf.co/bartowski/Qwen_Qwen3-4B-Thinking-2507-GGUF:Q5_K_M","displayName":"Qwen3-4B-Thinking-2507 · Q5_K_M","family":"Qwen3 Thinking 2507","familyLabel":"Qwen3 · Thinking-2507 · 4B · GGUF Q5_K_M","brand":"qwen","developer":"Alibaba · Qwen","reasoningMode":"thinking","category":"Raciocínio avançado","task":"Raciocínio · matemática · ciência · programação","description":"Qwen3-4B-Thinking-2507 oficial, quantizado em GGUF Q5_K_M por bartowski. Modelo denso de 4,0B parâmetros. Esta variante funciona exclusivamente em modo thinking; o template ativa o raciocínio automaticamente. Arquivo de 2.89 GB. Contexto nativo de 262.144 tokens; o catálogo inicia em 8K para controlar o KV cache.","parameters":"4,0B","architecture":"Qwen3","variant":"Q5_K_M · GGUF","downloadSizeLabel":"2,89 GB · GGUF Q5_K_M","maxContextTokens":262144,"nativeContextTokens":262144,"license":"Apache-2.0","source":"https://huggingface.co/bartowski/Qwen_Qwen3-4B-Thinking-2507-GGUF","source_url":"https://huggingface.co/Qwen/Qwen3-4B-Thinking-2507","requirements":{"ramGb":6.8,"vramGb":4.5,"cpuFallback":true,"amdBackendUnverified":true,"quantization":"GGUF Q5_K_M · 2,89 GB","contextTokens":8192}},
  {name:"hf.co/bartowski/Qwen_Qwen3-4B-Thinking-2507-GGUF:Q6_K_L","displayName":"Qwen3-4B-Thinking-2507 · Q6_K_L","family":"Qwen3 Thinking 2507","familyLabel":"Qwen3 · Thinking-2507 · 4B · GGUF Q6_K_L","brand":"qwen","developer":"Alibaba · Qwen","reasoningMode":"thinking","category":"Raciocínio avançado","task":"Raciocínio · matemática · ciência · programação","description":"Qwen3-4B-Thinking-2507 oficial, quantizado em GGUF Q6_K_L por bartowski. Modelo denso de 4,0B parâmetros. Esta variante funciona exclusivamente em modo thinking; o template ativa o raciocínio automaticamente. Arquivo de 3.40 GB. Contexto nativo de 262.144 tokens; o catálogo inicia em 8K para controlar o KV cache.","parameters":"4,0B","architecture":"Qwen3","variant":"Q6_K_L · GGUF","downloadSizeLabel":"3,40 GB · GGUF Q6_K_L","maxContextTokens":262144,"nativeContextTokens":262144,"license":"Apache-2.0","source":"https://huggingface.co/bartowski/Qwen_Qwen3-4B-Thinking-2507-GGUF","source_url":"https://huggingface.co/Qwen/Qwen3-4B-Thinking-2507","requirements":{"ramGb":7.2,"vramGb":4.9,"cpuFallback":true,"amdBackendUnverified":true,"quantization":"GGUF Q6_K_L · 3,40 GB","contextTokens":8192}},
  {name:"hf.co/bartowski/Qwen_Qwen3-4B-Instruct-2507-GGUF:Q4_K_M","displayName":"Qwen3-4B-Instruct-2507 · Q4_K_M","family":"Qwen3 Instruct 2507","familyLabel":"Qwen3 · Instruct-2507 · 4B · GGUF Q4_K_M","brand":"qwen","developer":"Alibaba · Qwen","reasoningMode":"non-thinking","category":"Assistente geral","task":"Instruções · compreensão · matemática · programação · ferramentas","description":"Qwen3-4B-Instruct-2507 oficial, quantizado em GGUF Q4_K_M por bartowski. Modelo denso de 4,0B parâmetros. Esta variante funciona exclusivamente em modo não-thinking; não produz blocos de raciocínio <think>. Arquivo de 2.50 GB. Contexto nativo de 262.144 tokens; o catálogo inicia em 8K para controlar o KV cache.","parameters":"4,0B","architecture":"Qwen3","variant":"Q4_K_M · GGUF","downloadSizeLabel":"2,50 GB · GGUF Q4_K_M","maxContextTokens":262144,"nativeContextTokens":262144,"license":"Apache-2.0","source":"https://huggingface.co/bartowski/Qwen_Qwen3-4B-Instruct-2507-GGUF","source_url":"https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507","requirements":{"ramGb":6.5,"vramGb":4.2,"cpuFallback":true,"amdBackendUnverified":true,"quantization":"GGUF Q4_K_M · 2,50 GB","contextTokens":8192}},
  {name:"hf.co/bartowski/Qwen_Qwen3-4B-Instruct-2507-GGUF:Q5_K_M","displayName":"Qwen3-4B-Instruct-2507 · Q5_K_M","family":"Qwen3 Instruct 2507","familyLabel":"Qwen3 · Instruct-2507 · 4B · GGUF Q5_K_M","brand":"qwen","developer":"Alibaba · Qwen","reasoningMode":"non-thinking","category":"Assistente geral","task":"Instruções · compreensão · matemática · programação · ferramentas","description":"Qwen3-4B-Instruct-2507 oficial, quantizado em GGUF Q5_K_M por bartowski. Modelo denso de 4,0B parâmetros. Esta variante funciona exclusivamente em modo não-thinking; não produz blocos de raciocínio <think>. Arquivo de 2.89 GB. Contexto nativo de 262.144 tokens; o catálogo inicia em 8K para controlar o KV cache.","parameters":"4,0B","architecture":"Qwen3","variant":"Q5_K_M · GGUF","downloadSizeLabel":"2,89 GB · GGUF Q5_K_M","maxContextTokens":262144,"nativeContextTokens":262144,"license":"Apache-2.0","source":"https://huggingface.co/bartowski/Qwen_Qwen3-4B-Instruct-2507-GGUF","source_url":"https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507","requirements":{"ramGb":6.8,"vramGb":4.5,"cpuFallback":true,"amdBackendUnverified":true,"quantization":"GGUF Q5_K_M · 2,89 GB","contextTokens":8192}},
  {name:"hf.co/bartowski/Qwen_Qwen3-4B-Instruct-2507-GGUF:Q6_K","displayName":"Qwen3-4B-Instruct-2507 · Q6_K","family":"Qwen3 Instruct 2507","familyLabel":"Qwen3 · Instruct-2507 · 4B · GGUF Q6_K","brand":"qwen","developer":"Alibaba · Qwen","reasoningMode":"non-thinking","category":"Assistente geral","task":"Instruções · compreensão · matemática · programação · ferramentas","description":"Qwen3-4B-Instruct-2507 oficial, quantizado em GGUF Q6_K por bartowski. Modelo denso de 4,0B parâmetros. Esta variante funciona exclusivamente em modo não-thinking; não produz blocos de raciocínio <think>. Arquivo de 3.31 GB. Contexto nativo de 262.144 tokens; o catálogo inicia em 8K para controlar o KV cache.","parameters":"4,0B","architecture":"Qwen3","variant":"Q6_K · GGUF","downloadSizeLabel":"3,31 GB · GGUF Q6_K","maxContextTokens":262144,"nativeContextTokens":262144,"license":"Apache-2.0","source":"https://huggingface.co/bartowski/Qwen_Qwen3-4B-Instruct-2507-GGUF","source_url":"https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507","requirements":{"ramGb":7,"vramGb":4.8,"cpuFallback":true,"amdBackendUnverified":true,"quantization":"GGUF Q6_K · 3,31 GB","contextTokens":8192}},
  {name:"hf.co/bartowski/Qwen_Qwen3-4B-Instruct-2507-GGUF:Q6_K_L","displayName":"Qwen3-4B-Instruct-2507 · Q6_K_L","family":"Qwen3 Instruct 2507","familyLabel":"Qwen3 · Instruct-2507 · 4B · GGUF Q6_K_L","brand":"qwen","developer":"Alibaba · Qwen","reasoningMode":"non-thinking","category":"Assistente geral","task":"Instruções · compreensão · matemática · programação · ferramentas","description":"Qwen3-4B-Instruct-2507 oficial, quantizado em GGUF Q6_K_L por bartowski. Modelo denso de 4,0B parâmetros. Esta variante funciona exclusivamente em modo não-thinking; não produz blocos de raciocínio <think>. Arquivo de 3.40 GB. Contexto nativo de 262.144 tokens; o catálogo inicia em 8K para controlar o KV cache.","parameters":"4,0B","architecture":"Qwen3","variant":"Q6_K_L · GGUF","downloadSizeLabel":"3,40 GB · GGUF Q6_K_L","maxContextTokens":262144,"nativeContextTokens":262144,"license":"Apache-2.0","source":"https://huggingface.co/bartowski/Qwen_Qwen3-4B-Instruct-2507-GGUF","source_url":"https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507","requirements":{"ramGb":7.2,"vramGb":4.9,"cpuFallback":true,"amdBackendUnverified":true,"quantization":"GGUF Q6_K_L · 3,40 GB","contextTokens":8192}},
  {name:"hf.co/bartowski/Qwen_Qwen3-4B-Instruct-2507-GGUF:Q8_0","displayName":"Qwen3-4B-Instruct-2507 · Q8_0","family":"Qwen3 Instruct 2507","familyLabel":"Qwen3 · Instruct-2507 · 4B · GGUF Q8_0","brand":"qwen","developer":"Alibaba · Qwen","reasoningMode":"non-thinking","category":"Assistente geral","task":"Instruções · compreensão · matemática · programação · ferramentas","description":"Qwen3-4B-Instruct-2507 oficial, quantizado em GGUF Q8_0 por bartowski. Modelo denso de 4,0B parâmetros. Esta variante funciona exclusivamente em modo não-thinking; não produz blocos de raciocínio <think>. Arquivo de 4.28 GB. Contexto nativo de 262.144 tokens; o catálogo inicia em 8K para controlar o KV cache.","parameters":"4,0B","architecture":"Qwen3","variant":"Q8_0 · GGUF","downloadSizeLabel":"4,28 GB · GGUF Q8_0","maxContextTokens":262144,"nativeContextTokens":262144,"license":"Apache-2.0","source":"https://huggingface.co/bartowski/Qwen_Qwen3-4B-Instruct-2507-GGUF","source_url":"https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507","requirements":{"ramGb":8,"vramGb":5.8,"cpuFallback":true,"amdBackendUnverified":true,"quantization":"GGUF Q8_0 · 4,28 GB","contextTokens":8192}},
  {name:"hf.co/bartowski/Qwen_Qwen3-4B-GGUF:Q4_K_M","displayName":"Qwen3-4B · Hybrid · Q4_K_M","family":"Qwen3 4B Hybrid","familyLabel":"Qwen3 · Híbrido Thinking/Não-Thinking · 4B · GGUF Q4_K_M","brand":"qwen","developer":"Alibaba · Qwen","reasoningMode":"hybrid","category":"Assistente geral","task":"Instruções · compreensão · matemática · programação · ferramentas","description":"Qwen3-4B oficial, quantizado em GGUF Q4_K_M por bartowski. Modelo denso de 4,0B parâmetros. Esta variante funciona com modos thinking e não-thinking selecionáveis; o template permite alternar o raciocínio conforme a tarefa. Arquivo de 2.50 GB. Contexto nativo de 32.768 tokens; até 131.072 com YaRN; o catálogo inicia em 8K para controlar o KV cache.","parameters":"4,0B","architecture":"Qwen3","variant":"Q4_K_M · GGUF","downloadSizeLabel":"2,50 GB · GGUF Q4_K_M","maxContextTokens":131072,"nativeContextTokens":32768,"license":"Apache-2.0","source":"https://huggingface.co/bartowski/Qwen_Qwen3-4B-GGUF","source_url":"https://huggingface.co/Qwen/Qwen3-4B","requirements":{"ramGb":6.5,"vramGb":4.2,"cpuFallback":true,"amdBackendUnverified":true,"quantization":"GGUF Q4_K_M · 2,50 GB","contextTokens":8192}},
  {name:"hf.co/bartowski/Qwen_Qwen3-4B-GGUF:Q5_K_M","displayName":"Qwen3-4B · Hybrid · Q5_K_M","family":"Qwen3 4B Hybrid","familyLabel":"Qwen3 · Híbrido Thinking/Não-Thinking · 4B · GGUF Q5_K_M","brand":"qwen","developer":"Alibaba · Qwen","reasoningMode":"hybrid","category":"Assistente geral","task":"Instruções · compreensão · matemática · programação · ferramentas","description":"Qwen3-4B oficial, quantizado em GGUF Q5_K_M por bartowski. Modelo denso de 4,0B parâmetros. Esta variante funciona com modos thinking e não-thinking selecionáveis; o template permite alternar o raciocínio conforme a tarefa. Arquivo de 2.89 GB. Contexto nativo de 32.768 tokens; até 131.072 com YaRN; o catálogo inicia em 8K para controlar o KV cache.","parameters":"4,0B","architecture":"Qwen3","variant":"Q5_K_M · GGUF","downloadSizeLabel":"2,89 GB · GGUF Q5_K_M","maxContextTokens":131072,"nativeContextTokens":32768,"license":"Apache-2.0","source":"https://huggingface.co/bartowski/Qwen_Qwen3-4B-GGUF","source_url":"https://huggingface.co/Qwen/Qwen3-4B","requirements":{"ramGb":6.8,"vramGb":4.5,"cpuFallback":true,"amdBackendUnverified":true,"quantization":"GGUF Q5_K_M · 2,89 GB","contextTokens":8192}},
  {name:"hf.co/bartowski/Qwen_Qwen3-4B-GGUF:Q6_K","displayName":"Qwen3-4B · Hybrid · Q6_K","family":"Qwen3 4B Hybrid","familyLabel":"Qwen3 · Híbrido Thinking/Não-Thinking · 4B · GGUF Q6_K","brand":"qwen","developer":"Alibaba · Qwen","reasoningMode":"hybrid","category":"Assistente geral","task":"Instruções · compreensão · matemática · programação · ferramentas","description":"Qwen3-4B oficial, quantizado em GGUF Q6_K por bartowski. Modelo denso de 4,0B parâmetros. Esta variante funciona com modos thinking e não-thinking selecionáveis; o template permite alternar o raciocínio conforme a tarefa. Arquivo de 3.31 GB. Contexto nativo de 32.768 tokens; até 131.072 com YaRN; o catálogo inicia em 8K para controlar o KV cache.","parameters":"4,0B","architecture":"Qwen3","variant":"Q6_K · GGUF","downloadSizeLabel":"3,31 GB · GGUF Q6_K","maxContextTokens":131072,"nativeContextTokens":32768,"license":"Apache-2.0","source":"https://huggingface.co/bartowski/Qwen_Qwen3-4B-GGUF","source_url":"https://huggingface.co/Qwen/Qwen3-4B","requirements":{"ramGb":7,"vramGb":4.8,"cpuFallback":true,"amdBackendUnverified":true,"quantization":"GGUF Q6_K · 3,31 GB","contextTokens":8192}},
  {name:"hf.co/bartowski/Qwen_Qwen3-4B-GGUF:Q6_K_L","displayName":"Qwen3-4B · Hybrid · Q6_K_L","family":"Qwen3 4B Hybrid","familyLabel":"Qwen3 · Híbrido Thinking/Não-Thinking · 4B · GGUF Q6_K_L","brand":"qwen","developer":"Alibaba · Qwen","reasoningMode":"hybrid","category":"Assistente geral","task":"Instruções · compreensão · matemática · programação · ferramentas","description":"Qwen3-4B oficial, quantizado em GGUF Q6_K_L por bartowski. Modelo denso de 4,0B parâmetros. Esta variante funciona com modos thinking e não-thinking selecionáveis; o template permite alternar o raciocínio conforme a tarefa. Arquivo de 3.40 GB. Contexto nativo de 32.768 tokens; até 131.072 com YaRN; o catálogo inicia em 8K para controlar o KV cache.","parameters":"4,0B","architecture":"Qwen3","variant":"Q6_K_L · GGUF","downloadSizeLabel":"3,40 GB · GGUF Q6_K_L","maxContextTokens":131072,"nativeContextTokens":32768,"license":"Apache-2.0","source":"https://huggingface.co/bartowski/Qwen_Qwen3-4B-GGUF","source_url":"https://huggingface.co/Qwen/Qwen3-4B","requirements":{"ramGb":7.2,"vramGb":4.9,"cpuFallback":true,"amdBackendUnverified":true,"quantization":"GGUF Q6_K_L · 3,40 GB","contextTokens":8192}},
  {name:"hf.co/bartowski/Qwen_Qwen3-4B-GGUF:Q8_0","displayName":"Qwen3-4B · Hybrid · Q8_0","family":"Qwen3 4B Hybrid","familyLabel":"Qwen3 · Híbrido Thinking/Não-Thinking · 4B · GGUF Q8_0","brand":"qwen","developer":"Alibaba · Qwen","reasoningMode":"hybrid","category":"Assistente geral","task":"Instruções · compreensão · matemática · programação · ferramentas","description":"Qwen3-4B oficial, quantizado em GGUF Q8_0 por bartowski. Modelo denso de 4,0B parâmetros. Esta variante funciona com modos thinking e não-thinking selecionáveis; o template permite alternar o raciocínio conforme a tarefa. Arquivo de 4.28 GB. Contexto nativo de 32.768 tokens; até 131.072 com YaRN; o catálogo inicia em 8K para controlar o KV cache.","parameters":"4,0B","architecture":"Qwen3","variant":"Q8_0 · GGUF","downloadSizeLabel":"4,28 GB · GGUF Q8_0","maxContextTokens":131072,"nativeContextTokens":32768,"license":"Apache-2.0","source":"https://huggingface.co/bartowski/Qwen_Qwen3-4B-GGUF","source_url":"https://huggingface.co/Qwen/Qwen3-4B","requirements":{"ramGb":8,"vramGb":5.8,"cpuFallback":true,"amdBackendUnverified":true,"quantization":"GGUF Q8_0 · 4,28 GB","contextTokens":8192}},
  {name:"nanbeige/Nanbeige4.3-3B:q6_k",displayName:"Nanbeige4.3 · 3B · Q6_K",family:"Nanbeige4.3",familyLabel:"Nanbeige4.3 · 3B · GGUF Q6_K",brand:"generic",developer:"Nanbeige LLM Lab",category:"Agentes e raciocínio",task:"Programação · agentes · pesquisa · uso de ferramentas",description:"Modelo agentic compacto baseado em Looped Transformer, com 3B de parâmetros não-embedding. Foi desenvolvido para programação, uso de ferramentas, tarefas profissionais, pesquisa e raciocínio. O template oferece modo Thinking e modo Non-Thinking de menor latência.",parameters:"3B · parâmetros não-embedding",architecture:"Looped Transformer",variant:"GGUF Q6_K · QAD + Online RL-QAT · KV alvo K q8_0 / V q5_1",downloadSizeLabel:"3.47 GiB · GGUF Q6_K",maxContextTokens:524288,nativeContextTokens:524288,license:"Apache-2.0",source:"https://ollama.com/nanbeige/Nanbeige4.3-3B",source_url:"https://huggingface.co/Nanbeige/Nanbeige4.3-3B-GGUF",requirement_notes:"Estimativa interna do IAlocal, não requisito oficial: checkpoint GGUF Q6_K de 3.47 GiB, runtime, ativações e contexto inicial conservador de 8K. O mantenedor recomenda Q6_K para dispositivos de 8–16 GB. A estimativa de VRAM não comprova execução AMD/Vulkan; CPU/offload permanece possível, com desempenho dependente da máquina.",requirements:{ramGb:6.5,vramGb:4.8,cpuFallback:true,amdBackendUnverified:true,quantization:"GGUF Q6_K · 3.47 GiB · KV alvo K q8_0 / V q5_1",contextTokens:8192}},
  {name:"nanbeige/Nanbeige4.3-3B:q4_k_m",displayName:"Nanbeige4.3 · 3B · Q4_K_M",family:"Nanbeige4.3",familyLabel:"Nanbeige4.3 · 3B · GGUF Q4_K_M",brand:"generic",developer:"Nanbeige LLM Lab",category:"Agentes e raciocínio",task:"Programação · agentes · pesquisa · uso de ferramentas",description:"Variante Q4_K_M do Nanbeige4.3-3B, um modelo agentic compacto baseado em Looped Transformer. Usa um checkpoint menor para reduzir a pressão de memória, preservando os recursos de Thinking, Non-Thinking e chamadas de ferramentas do modelo.",parameters:"3B · parâmetros não-embedding",architecture:"Looped Transformer",variant:"GGUF Q4_K_M · mixed precision + QAD · KV alvo K q5_1 / V q5_1",downloadSizeLabel:"2.60 GiB · GGUF Q4_K_M",maxContextTokens:524288,nativeContextTokens:524288,license:"Apache-2.0",source:"https://ollama.com/nanbeige/Nanbeige4.3-3B",source_url:"https://huggingface.co/Nanbeige/Nanbeige4.3-3B-GGUF",requirement_notes:"Estimativa interna do IAlocal, não requisito oficial: checkpoint GGUF Q4_K_M de 2.60 GiB, runtime, ativações e contexto inicial conservador de 8K. O mantenedor indica Q4_K_M para dispositivos de 8 GB ou janelas maiores. A estimativa de VRAM não comprova execução AMD/Vulkan; CPU/offload permanece possível, com desempenho dependente da máquina.",requirements:{ramGb:5,vramGb:3.5,cpuFallback:true,amdBackendUnverified:true,quantization:"GGUF Q4_K_M · 2.60 GiB · KV alvo K q5_1 / V q5_1",contextTokens:8192}}
,
  {name:"gemma4:e4b-it-q4_K_M",displayName:"Gemma 4 E4B IT · Q4_K_M",family:"Gemma 4",familyLabel:"Gemma 4 · E4B IT · Q4_K_M",brand:"google",developer:"Google DeepMind",category:"Programação e multimodal",task:"HTML · CSS · interfaces · raciocínio · visão",description:"Gemma 4 E4B IT quantizado Q4_K_M, variante multimodal com capacidade de raciocínio, programação e tarefas agênticas. Arquivo Ollama de 6,6 GB. O runtime inicia com contexto conservador para preservar margem de VRAM.",parameters:"7,52B + 478M projector",architecture:"Gemma 4 E4B",variant:"Q4_K_M",downloadSizeLabel:"6,6 GB · Q4_K_M",maxContextTokens:131072,license:"Apache-2.0",source:"https://ollama.com/library/gemma4",source_url:"https://huggingface.co/google/gemma-4-E4B-it",requirement_notes:"Estimativas internas de RAM/VRAM, não benchmark físico do Zyphon. Contexto inicial de 4K; compatibilidade AMD/Vulkan precisa ser medida.",requirements:{ramGb:10,vramGb:5.7,cpuFallback:true,amdBackendUnverified:true,quantization:"Q4_K_M · 6,6 GB",contextTokens:4096}},
  {name:"granite4.2:8b",displayName:"IBM Granite 4.2 · 8B",family:"Granite 4.2",familyLabel:"IBM Granite 4.2 · 8B · Q4",brand:"ibm",developer:"IBM Granite",category:"Programação",task:"JavaScript · correção · ferramentas · raciocínio",description:"Granite 4.2 8B no tag Ollama padrão, normalmente distribuído em Q4_K_M de aproximadamente 5,3 GB. Modelo denso com suporte a tarefas de código, chamadas de ferramentas e raciocínio estendido.",parameters:"8,79B",architecture:"Granite 4.2",variant:"Tag Ollama padrão · Q4_K_M",downloadSizeLabel:"5,3 GB · Q4_K_M",maxContextTokens:131072,license:"Apache-2.0",source:"https://ollama.com/library/granite4.2",source_url:"https://huggingface.co/ibm-granite/granite-4.2-8b",requirement_notes:"Estimativas internas de RAM/VRAM, não benchmark físico do Zyphon. Contexto inicial de 4K; backend AMD/Vulkan não validado nesta GPU.",requirements:{ramGb:8,vramGb:4.8,cpuFallback:true,amdBackendUnverified:true,quantization:"Tag Ollama padrão · Q4_K_M · ~5,3 GB",contextTokens:4096}},
  {name:"oamazonasgabriel/nemotron-nano-9b-v2:q4-km-16gbGPU",displayName:"Nemotron Nano 9B v2 · Q4_K_M comunitário",family:"Nemotron Nano 9B v2",familyLabel:"NVIDIA Nemotron Nano 9B v2 · Q4_K_M comunitário",brand:"nvidia",developer:"NVIDIA · conversão Ollama comunitária",category:"Auditoria de código",task:"Revisão · auditoria · raciocínio · segurança",description:"Conversão comunitária Q4_K_M do NVIDIA Nemotron Nano 9B v2. O preset publicado é orientado a GPU de 16 GB; não é uma quantização Ollama oficial da NVIDIA. No pacote IAlocal, a primeira execução será em CPU até validar offload parcial na RX 5700 XT.",parameters:"9B",architecture:"Nemotron Nano 9B v2",variant:"Q4_K_M · tag comunitária 16GBGPU",downloadSizeLabel:"≈6,5 GB · Q4_K_M comunitário",maxContextTokens:32768,license:"NVIDIA Open Model License",source:"https://ollama.com/oamazonasgabriel/nemotron-nano-9b-v2",source_url:"https://huggingface.co/nvidia/NVIDIA-Nemotron-Nano-9B-v2",requirement_notes:"Conversão comunitária com preset de GPU de 16 GB. O pacote IAlocal força execução CPU (num_gpu=0) até validação de um perfil AMD/Vulkan específico. Requisitos de memória são estimativas e devem ser confirmados na máquina.",requirements:{ramGb:10.8,vramGb:2,cpuFallback:true,amdBackendUnverified:true,quantization:"Q4_K_M comunitário · ~6,5 GB",contextTokens:4096}},
  {name:"qwen3.5:4b",displayName:"Qwen3.5 · 4B",family:"Qwen3.5",familyLabel:"Qwen3.5 · 4B · Q4_K_M",brand:"qwen",developer:"Alibaba · Qwen",category:"Lógica e programação",task:"Lógica · implementação · matemática · ferramentas",description:"Qwen3.5 4B, modelo multimodal compacto com raciocínio, programação, matemática e uso de ferramentas. O tag Ollama de 4B ocupa aproximadamente 3,3–4,0 GB conforme a variante publicada.",parameters:"4,21B",architecture:"Qwen3.5",variant:"Q4_K_M · Ollama",downloadSizeLabel:"3,3–4,0 GB · Q4_K_M",maxContextTokens:262144,license:"Apache-2.0",source:"https://ollama.com/library/qwen3.5",source_url:"https://huggingface.co/Qwen/Qwen3.5-4B",requirement_notes:"Estimativas internas de RAM/VRAM, não benchmark físico do Zyphon. Contexto inicial de 4K; o contexto máximo publicado não é recomendação de execução nesta máquina.",requirements:{ramGb:6,vramGb:3.5,cpuFallback:true,amdBackendUnverified:true,quantization:"Q4_K_M · qwen3.5:4b",contextTokens:4096}},
];
const DEVELOPMENT_AGENT_PACK_MODELS=[
  {name:"gemma4:e4b-it-q4_K_M",label:"Gemma 4 E4B IT"},
  {name:"granite4.2:8b",label:"Granite 4.2 8B"},
  {name:"oamazonasgabriel/nemotron-nano-9b-v2:q4-km-16gbGPU",label:"Nemotron Nano 9B v2"},
  {name:"qwen3.5:4b",label:"Qwen3.5 4B"},
  {name:"nanbeige/Nanbeige4.3-3B:q6_k",label:"Nanbeige4.3-3B Q6_K"}
];
const MODEL_FIT_LABELS=window.IAlocalMediaCompatibility?.FIT_LABELS||{green:"Compatível · estimativa",yellow:"Limitado · estimativa",red:"Incompatível · estimativa",unknown:"Não verificado"};
const MODEL_BRAND_ICONS={
qwen:"../assets/provider-icons/icons/qwen-color.svg",
"qwen-tts":"../assets/model-brands/qwen-tts.webp",
gemma:"../assets/provider-icons/icons/gemma-color.svg",
google:"../assets/provider-icons/icons/google-color.svg",
llama:"../assets/provider-icons/icons/meta-color.svg",
deepseek:"../assets/provider-icons/icons/deepseek-color.svg",
nomic:"",
piper:"../assets/model-brands/piper-tts.png",
espeak:"",
kokoro:"../assets/model-brands/kokoro.webp",
coqui:"../assets/provider-icons/icons/coqui-color.svg",
f5:"../assets/model-brands/f5-tts.webp",
"gpt-sovits":"",
cosyvoice:"",
fishaudio:"../assets/provider-icons/icons/fishaudio.svg",
stability:"../assets/provider-icons/icons/stability-color.svg",
pixart:"../assets/model-brands/pixart.webp",
playground:"../assets/model-brands/playground.webp",
luma:"../assets/provider-icons/icons/luma-color.svg",
azureai:"../assets/provider-icons/icons/azureai-color.svg",
bfl:"../assets/provider-icons/icons/bfl.svg",
microsoft:"../assets/provider-icons/icons/microsoft-color.svg",
mistral:"../assets/provider-icons/icons/mistral-color.svg",
nvidia:"../assets/provider-icons/icons/nvidia-color.svg",
ibm:"../assets/provider-icons/icons/ibm.svg",
tii:"../assets/provider-icons/icons/tii-color.svg",
baai:"../assets/provider-icons/icons/baai.svg",
allenai:"../assets/provider-icons/icons/ai2.svg",
"01ai":"",
internlm:"../assets/provider-icons/icons/internlm-color.svg",
cohere:"../assets/provider-icons/icons/cohere-color.svg",
apple:"../assets/provider-icons/icons/apple.svg",
salesforce:"",
openai:"../assets/provider-icons/icons/openai.svg",
anthropic:"../assets/provider-icons/icons/anthropic.svg",
ollama:"../assets/provider-icons/icons/ollama.svg",
huggingface:"../assets/provider-icons/icons/huggingface-color.svg",

llamaindex:"../assets/provider-icons/icons/llamaindex-color.svg",
ai2:"../assets/provider-icons/icons/ai2.svg"
};
const MODEL_BRAND_MONOGRAMS={google:"GO",microsoft:"MS",mistral:"MI",nvidia:"NV",ibm:"IBM",tii:"TII",baai:"BAAI",allenai:"AI2","01ai":"01",internlm:"IL",cohere:"CO",apple:"AP",salesforce:"SF",openai:"OA",qwen:"QW","qwen-tts":"QT",gemma:"GM",llama:"LL",deepseek:"DS",nomic:"NO",piper:"PI",espeak:"ES",kokoro:"KO",coqui:"CQ",f5:"F5","gpt-sovits":"GS",cosyvoice:"CV",fishaudio:"FA",bigcode:"BC",stability:"SD",pixart:"PA",playground:"PG",luma:"LU",azureai:"AZ",bfl:"BFL",anthropic:"AN",ollama:"OL",huggingface:"HF",llamaindex:"LI",ai2:"AI2",lmstudio:"LM",perplexity:"PE"};
const MODEL_FAMILY_BRANDS={Qwen:"qwen",Gemma:"gemma",Llama:"llama",DeepSeek:"deepseek",Nomic:"nomic",Luma:"luma","Azure AI":"azureai"};
function appendModelBrandFallback(mark,brand){const key=String(brand||"").toLowerCase();const fallback=document.createElement("span");fallback.className="model-brand-monogram";fallback.textContent=MODEL_BRAND_MONOGRAMS[key]||key.slice(0,2).toUpperCase()||"?";mark.replaceChildren(fallback);}
function appendModelBrandVisual(mark,brand){const key=String(brand||"").toLowerCase();const source=MODEL_BRAND_ICONS[key];if(!source){appendModelBrandFallback(mark,key);return;}const logo=document.createElement("img");logo.className="model-brand-logo";logo.alt="";logo.loading="lazy";logo.decoding="async";logo.dataset.localBrandAsset=key;logo.addEventListener("error",()=>appendModelBrandFallback(mark,key),{once:true});logo.src=source;mark.replaceChildren(logo);}

function formatBytes(value){
  let bytes=Number(value)||0;if(bytes<=0)return "0 B";
  const units=["B","KB","MB","GB","TB"];let index=0;
  while(bytes>=1024&&index<units.length-1){bytes/=1024;index++;}
  return bytes.toFixed(index>1?1:0)+" "+units[index];
}
function makeModelCardNavigable(card,href,label){
  if(!card||!href)return;
  card.classList.add("model-card-navigable");
  card.setAttribute("role","group");
  card.setAttribute("tabindex","0");
  card.setAttribute("aria-label","Abrir detalhes de "+String(label||"modelo")+". Pressione Enter para abrir.");
  const openDetails=()=>{window.location.href=href;};
  card.addEventListener("click",event=>{
    const target=event.target instanceof Element?event.target:null;
    if(!target||target.closest("a,button,input,select,textarea,summary,[contenteditable=true],[role=button]"))return;
    openDetails();
  });
  card.addEventListener("keydown",event=>{
    if(event.target!==card||event.key!=="Enter")return;
    event.preventDefault();
    openDetails();
  });
}

function getModelCompatibilityGuidance(result,requirements={},confidence="catalog_reference"){
  const engine=window.IAlocalMediaCompatibility;
  if(engine&&typeof engine.formatCompatibilityGuidance==="function"){
    return engine.formatCompatibilityGuidance(result,requirements,confidence);
  }
  const fit=result&&result.fit||"unknown";
  const labels={green:"Compatível · estimativa",yellow:"Limitado · estimativa",red:"Incompatível · estimativa",unknown:"Não verificado"};
  return {
    fit,statusLabel:labels[fit]||labels.unknown,
    reason:String(result&&result.reason||"Não há evidência suficiente para avaliar este modelo."),
    processingLabel:"Processamento não determinado",
    confidenceLabel:"Evidência insuficiente para confirmar os requisitos",
    pressure:""
  };
}
function appendModelGuidanceMeta(container,guidance,runtimeMessage=""){
  const meta=document.createElement("div");meta.className="model-store-guidance-meta";
  const evidence=document.createElement("p");evidence.className="model-store-guidance-evidence";
  evidence.textContent=guidance.confidenceLabel;
  meta.append(evidence);
  if(guidance.pressure){
    const pressure=document.createElement("p");pressure.className="model-store-guidance-pressure";pressure.textContent=guidance.pressure;meta.append(pressure);
  }
  if(runtimeMessage){
    const runtime=document.createElement("p");runtime.className="model-store-guidance-runtime";
    runtime.textContent=runtimeMessage;meta.append(runtime);
  }
  container.append(meta);
  return meta;
}

function formatStoreCardMemory(value,estimated=false){
 const number=Number(value);
 if(!Number.isFinite(number)||number<=0)return "Não informada";
 return (estimated?"~":"")+number.toLocaleString("pt-BR",{maximumFractionDigits:1})+" GB";
}
function storeCardStatusTitle(guidance,runtimeMessage=""){
 return [
  guidance&&guidance.reason,
  guidance&&guidance.pressure,
  guidance&&guidance.processingLabel?"Processamento: "+guidance.processingLabel:"",
  guidance&&guidance.confidenceLabel,
  runtimeMessage
 ].filter(Boolean).join("\n");
}
function createStoreModelCard(options={}){
 const fit=["green","yellow","red","unknown"].includes(String(options.fit||"").toLowerCase())?String(options.fit).toLowerCase():"unknown";
 const rawBrand=String(options.brand||"").toLowerCase();
 const brand=/^[a-z0-9-]+$/.test(rawBrand)?rawBrand:"generic";
 const card=document.createElement("article");
 const extraClass=String(options.extraClass||"").split(/\s+/).filter(value=>/^[a-z0-9_-]+$/i.test(value)).join(" ");
 card.className="model-store-card model-store-card-horizontal store-model-card fit-"+fit+" brand-"+brand+(extraClass?" "+extraClass:"");

 const identity=document.createElement("div");identity.className="model-store-horizontal-identity";
 const mark=document.createElement("span");mark.className="model-brand-mark";mark.setAttribute("aria-hidden","true");
 if(brand==="generic")appendModelBrandFallback(mark,"model");else appendModelBrandVisual(mark,brand);
 const titleWrap=document.createElement("div");titleWrap.className="model-store-title-wrap";
 const title=document.createElement("strong");title.textContent=String(options.name||"Modelo");
 const subtitle=document.createElement("span");subtitle.className="model-store-family";subtitle.textContent=String(options.subtitle||"");
 const reasoningMode=["thinking","non-thinking","hybrid"].includes(String(options.reasoningMode||""))?String(options.reasoningMode):"";
 if(reasoningMode){
  const labels={thinking:"Modo Thinking obrigatório", "non-thinking":"Modo não-Thinking", hybrid:"Thinking e não-Thinking selecionáveis"};
  const indicator=document.createElement("span");
  indicator.className="model-reasoning-indicator is-"+reasoningMode;
  indicator.setAttribute("role","img");
  indicator.setAttribute("aria-label",labels[reasoningMode]);
  indicator.title=labels[reasoningMode];
  const brainMarkup=lucideSvg("brain","model-reasoning-icon");
  indicator.innerHTML=reasoningMode==="non-thinking"
   ?brainMarkup.replace("</svg>",'<path d="m4 4 16 16"/></svg>')
   :brainMarkup;
  const titleLine=document.createElement("span");titleLine.className="model-reasoning-title";
  titleLine.append(title,indicator);
  titleWrap.append(titleLine,subtitle);
 }else{
  titleWrap.append(title,subtitle);
 }
 identity.append(mark,titleWrap);

 const specs=document.createElement("div");specs.className="model-store-card-specs";
 const addSpec=(label,value)=>{
  const item=document.createElement("div");item.className="model-store-card-spec";
  const heading=document.createElement("span");heading.textContent=label;
  const amount=document.createElement("strong");amount.textContent=String(value||"Não informada");
  item.append(heading,amount);specs.append(item);
 };
 addSpec("RAM necessária",options.ramValue);
 addSpec("GPU / VRAM",options.vramValue);

 const status=document.createElement("div");status.className="model-store-card-compatibility";
 const badge=document.createElement("span");badge.className="model-store-card-status";
 badge.textContent=String(options.statusLabel||"Não verificado");
 const statusDetails=String(options.statusTitle||"");
 if(statusDetails){badge.title=statusDetails;badge.setAttribute("aria-label",String(options.statusLabel||"Não verificado")+". "+statusDetails.replace(/\n/g," "));}
 status.append(badge);

 const actions=document.createElement("div");actions.className="model-store-card-actions";
 const details=document.createElement("a");details.className="model-store-card-details";
 details.href=String(options.detailsHref||"#");details.textContent="›";
 details.setAttribute("aria-label","Ver detalhes de "+String(options.name||"modelo"));
 actions.append(details);

 card.append(identity,specs,status,actions);
 if(options.detailsHref)makeModelCardNavigable(card,details.href,options.name||"modelo");
 return {card,identity,specs,status,badge,actions,details};
}

function getModelRuntimeGuidance(kind,item,state={},environment={}){
  const status=String(state&&state.status||"").toLowerCase();
  if(kind==="ollama"){
    if(!environment.checked)return "Verificando o Agent local e a disponibilidade do Ollama.";
    if(!environment.agentAvailable)return "Não foi possível consultar o Agent local. A instalação permanece bloqueada até a conexão ser verificada.";
    if(environment.installed)return "Instalado no Ollama e disponível para seleção no Chat.";
    if(!environment.pullSupported)return "Agent desatualizado: atualize-o para habilitar instalações gerenciadas.";
    if(!environment.ollamaOnline)return "O Ollama está offline. Inicie o runtime antes de baixar este modelo.";
    return "Executor Ollama integrado. A instalação só é confirmada após o evento final de sucesso do runtime.";
  }
  if(kind==="universal"){
    return "Download direto de um arquivo individual. Não garante o snapshot completo, a instalação ou a ativação de um executor.";
  }
  if(item&&item.downloadDisabledReason)return item.downloadDisabledReason;
  if(status==="running")return "Download em andamento. Os pesos ainda não estão disponíveis para uso.";
  if(status==="preparing")return "Os pesos foram baixados; o runtime está sendo preparado e ainda não está pronto.";
  if(status==="cancelled"||status==="interrupted")return "Download interrompido. Os arquivos parciais foram preservados; uma nova tentativa pode retomar os blocos pendentes.";
  if(status==="failed")return "A última tentativa falhou. Os arquivos parciais permanecem separados e ainda não estão prontos para uso.";
  if(status==="uninstalled")return "Modelo desinstalado; nenhuma cópia ativa foi confirmada.";
  if(status==="ready"||state&&state.ready)return "Runtime preparado, validado e ativo neste computador.";
  if(kind==="vision"){
    if(["completed","downloaded","downloaded_unprepared"].includes(status))return "Pesos GGUF e projetor mmproj baixados e verificados. Ainda estão em staging; o executor multimodal não foi ativado.";
    return "Pacote multimodal com os pesos da quantização escolhida e mmproj-BF16 para entrada de imagens. O download não instala nem ativa o executor.";
  }
  if(status==="downloaded_unprepared"||status==="downloaded"||status==="completed"){
    return kind==="tts"
      ? "Pesos baixados, mas ainda não ativados. A preparação do runtime é uma etapa separada."
      : "Arquivos baixados para staging; o executor de imagem ainda não foi integrado e validado. Download não significa geração disponível.";
  }
  if(kind==="tts"){
    return "O pacote baixa os pesos. O runtime só será considerado pronto após preparação, benchmark e ativação.";
  }
  return "O pacote baixa arquivos para staging. O executor de imagem ainda não foi integrado e validado; os arquivos não ativam geração.";
}

async function consumeOllamaPullStream(response,onEvent){
  if(!response.ok){
    let payload={};
    try{payload=await response.json();}catch{}
    const error=new Error(payload.error||("HTTP "+response.status));
    error.code=payload.error||"ollama_pull_failed";
    throw error;
  }
  if(!response.body?.getReader)throw new Error("Este navegador não oferece suporte ao recebimento progressivo do download.");
  const reader=response.body.getReader(),decoder=new TextDecoder();
  let buffer="",completed=false;
  const handleLine=async line=>{
    if(!line.trim())return;
    let event;
    try{event=JSON.parse(line);}catch{throw new Error("ollama_pull_invalid_stream");}
    if(!event||typeof event!=="object"||Array.isArray(event))throw new Error("ollama_pull_invalid_stream");
    if(event.type==="error"||event.error){
      const error=new Error(String(event.error||"ollama_pull_failed"));
      error.code=String(event.error||"ollama_pull_failed");
      throw error;
    }
    if(event.type==="complete"||String(event.status||"").toLowerCase()==="success")completed=true;
    await onEvent?.(event);
  };
  try{
    while(true){
      const part=await reader.read();
      if(part.done)break;
      buffer+=decoder.decode(part.value||new Uint8Array(),{stream:true});
      const lines=buffer.split("\n");
      buffer=lines.pop()||"";
      for(const line of lines)await handleLine(line);
      if(buffer.length>1_000_000)throw new Error("ollama_pull_response_too_large");
    }
    buffer+=decoder.decode();
    if(buffer.trim())await handleLine(buffer);
  }catch(error){
    try{await reader.cancel();}catch{}
    throw error;
  }
  if(!completed)throw new Error("ollama_pull_incomplete");
  return true;
}
function ollamaPullErrorMessage(code){
  const messages={
    ollama_unavailable:"O Ollama está offline.",
    cancelled_by_user:"Download cancelado. Os blobs parciais foram preservados para retomada.",
    ollama_pull_cancelled:"Download cancelado. Os blobs parciais foram preservados para retomada.",
    invalid_model_name:"Identificador de modelo inválido.",
    ollama_model_download_in_progress:"Este modelo já está sendo baixado em outra aba ou janela.",
    ollama_model_already_installed:"Este modelo já está instalado no Ollama.",
    ollama_pull_failed:"O Ollama não conseguiu baixar esse modelo. Verifique o identificador e a conexão.",
    ollama_pull_incomplete:"O download foi interrompido antes da confirmação.",
    ollama_pull_invalid_stream:"O Ollama retornou um fluxo de download inválido.",
    ollama_pull_response_too_large:"O Ollama retornou um evento de download acima do limite de segurança."
  };
  return messages[code]||String(code||"Falha na instalação do modelo.");
}
function renderOllamaPullProgress(event,update){
  if(event.type==="status"){
    update(String(event.status||"Conectando ao Ollama"),null);
    return;
  }
  if(event.type!=="progress")return;
  const total=Number(event.total)||0,done=Number(event.completed)||0;
  const digest=typeof event.digest==="string"?event.digest:"";
  if(event.progress_scope==="digest"&&digest&&total>0){
    const shortDigest=digest.length>20?digest.slice(0,12)+"…"+digest.slice(-6):digest;
    update(
      "Camada atual "+shortDigest+" · "+formatBytes(Math.min(done,total))+" / "+formatBytes(total),
      Math.max(0,Math.min(100,done/total*100))
    );
  }else{
    update(String(event.status||"Etapa do Ollama"),null);
  }
}

function setupStoreDownloadOverlay(){
  const center=$("storeDownloadCenter"),toggle=$("storeDownloadToggle"),content=$("storeDownloadContent");
  if(!center||!toggle||!content||center.dataset.overlayBound==="true")return;
  center.dataset.overlayBound="true";
  let hovered=false,focused=false,pinned=false,hoverSuppressed=false;
  function measureExpandedHeight(){
    const borderHeight=Math.max(0,center.offsetHeight-center.clientHeight)||2;
    const targetHeight=Math.max(54,Math.ceil(content.scrollHeight+borderHeight));
    center.style.setProperty("--store-download-expanded-height",targetHeight+"px");
  }
  function sync(){
    const expanded=hovered||focused||pinned;
    const wasExpanded=center.classList.contains("is-expanded");
    if(expanded&&!wasExpanded){
      center.style.height="54px";
      center.classList.add("is-expanded");
      measureExpandedHeight();
      void center.offsetHeight;
      center.style.removeProperty("height");
    }else if(!expanded&&wasExpanded){
      center.classList.remove("is-expanded");
    }
    document.body.classList.toggle("download-center-expanded",expanded);
    toggle.setAttribute("aria-expanded",String(expanded));
    toggle.setAttribute("aria-label",expanded?"Recolher painel de downloads":"Expandir painel de downloads");
  }
  center.addEventListener("pointerenter",event=>{
    if(event.pointerType==="touch"||hoverSuppressed)return;
    hovered=true;sync();
  });
  center.addEventListener("pointerleave",()=>{
    hovered=false;hoverSuppressed=false;sync();
  });
  center.addEventListener("focusin",()=>{focused=true;sync();});
  center.addEventListener("focusout",event=>{
    if(event.relatedTarget&&center.contains(event.relatedTarget))return;
    focused=false;sync();
  });
  toggle.addEventListener("click",()=>{
    if(pinned||hovered){
      pinned=false;hovered=false;focused=false;hoverSuppressed=true;
      toggle.blur();
    }else{
      pinned=true;hoverSuppressed=false;
    }
    sync();
  });
  center.addEventListener("keydown",event=>{
    if(event.key!=="Escape")return;
    event.preventDefault();
    pinned=false;hovered=false;focused=false;hoverSuppressed=true;
    document.activeElement?.blur?.();
    toggle.blur();sync();
  });
  if(typeof ResizeObserver==="function"){
    const observer=new ResizeObserver(()=>{
      if(center.classList.contains("is-expanded"))measureExpandedHeight();
    });
    observer.observe(content);
  }
  sync();
}

function setupModelStore(){
  const list=$("modelStoreList"),search=$("modelStoreSearch"),customForm=$("modelStoreCustomForm"),customInput=$("modelStoreCustomName"),customAccordion=$("modelStoreCustomAccordion");
  const developmentPackInstall=$("developmentAgentPackInstall"),developmentPackStatus=$("developmentAgentPackStatus");
  const notice=$("modelStoreNotice"),progress=$("modelPullProgress"),progressLabel=$("modelPullLabel"),progressBar=$("modelPullBar"),progressPercent=$("modelPullPercent"),progressTrack=$("modelPullTrack"),downloadCenter=$("storeDownloadCenter"),refresh=$("modelStoreRefresh"),cancelPull=$("modelPullCancel"),clearHistoryButton=$("clearDownloadHistory");
  if(!list||!customForm)return;
  setupStoreDownloadOverlay();
  const ollamaPullsUrl="http://127.0.0.1:47653/v1/models/pulls";
  const ollamaJobsRoot=$("ollamaDownloadJobs"),ollamaHistoryRoot=$("ollamaDownloadHistory");
  const ollamaHistoryDetails=$("ollamaDownloadHistoryDetails"),ollamaHistorySummary=$("ollamaDownloadHistorySummary");
  let installed=new Set(),pulling=false,controller=null,activeOllamaJobId="",pullSupported=false,ollamaOnline=false,modelRuntimeChecked=false,agentAvailable=false;
  let developmentPackInstalling=false,developmentPackCurrentIndex=0,developmentPackCurrentName="";
  let ollamaStates=new Map(),ollamaQueueTimer=null;
  function setNotice(message,kind=""){notice.textContent=message||"";notice.className="page-status"+(kind?" "+kind:"");}
  function updateProgress(label,percent=null){
    if(downloadCenter)downloadCenter.hidden=false;
    progress.hidden=false;progressLabel.textContent=label;
    const bounded=percent===null?null:Math.max(0,Math.min(100,percent));
    // Indeterminate progress is animated by CSS; it never claims an arbitrary 32%.
    progressBar.style.width=bounded===null?"":bounded+"%";
    progressBar.classList.toggle("is-indeterminate",bounded===null);
    if(progressPercent)progressPercent.textContent=bounded===null?"Aguardando dados reais":bounded.toFixed(1)+"%";
    if(progressTrack){
      if(bounded===null){progressTrack.removeAttribute("aria-valuenow");progressTrack.setAttribute("aria-valuetext","Aguardando dados reais do Ollama");}
      else{progressTrack.setAttribute("aria-valuenow",String(Math.round(bounded)));progressTrack.setAttribute("aria-valuetext",bounded.toFixed(1)+" por cento");}
    }
  }
  const compatibility=window.IAlocalMediaCompatibility;
  let hardwareProfile=compatibility?compatibility.normalizeHardware(null):null;
  let hardwareUpdatedAt="";
  const hardwareSummary=$("modelStoreHardwareProfile");
  function updateStoreHardware(state){
    hardwareProfile=state&&state.profile?state.profile:(compatibility?compatibility.normalizeHardware(null):null);
    hardwareUpdatedAt=state&&state.updatedAt||"";
    if(hardwareSummary){
      hardwareSummary.textContent=state&&state.available
        ?"Hardware ao vivo · "+compatibility.describeHardware(hardwareProfile)+" · atualização automática a cada 5 s. Compatibilidade estimada; inferência não testada."
        :(state&&state.message||"Hardware não verificado · conecte o IAlocal Agent.");
    }
    render();
  }
  if(compatibility){
    compatibility.subscribeHardware(updateStoreHardware);
    compatibility.startHardwareMonitor();
  }
  function renderDevelopmentPackStatus(){
    if(!developmentPackInstall||!developmentPackStatus)return;
    const installedCount=DEVELOPMENT_AGENT_PACK_MODELS.filter(model=>installed.has(model.name)).length;
    const ready=installedCount===DEVELOPMENT_AGENT_PACK_MODELS.length;
    if(developmentPackInstalling){
      developmentPackStatus.textContent="Instalando "+developmentPackCurrentIndex+"/5 · "+developmentPackCurrentName+" · "+installedCount+"/5 confirmados.";
    }else if(ready){
      developmentPackStatus.textContent="Pacote completo · os cinco modelos foram confirmados pelo inventário do Ollama. Agora selecione a equipe no Chat.";
    }else if(!agentAvailable||!pullSupported){
      developmentPackStatus.textContent="Conecte ou atualize o IAlocal Agent para habilitar a instalação sequencial.";
    }else if(!ollamaOnline){
      developmentPackStatus.textContent="Ollama offline · inicie o runtime na página Configuração.";
    }else{
      developmentPackStatus.textContent=installedCount+"/5 modelos já instalados · "+(5-installedCount)+" ainda precisam ser baixados.";
    }
    developmentPackInstall.disabled=developmentPackInstalling||pulling||ready||!pullSupported||!ollamaOnline;
    developmentPackInstall.textContent=ready?"Pacote instalado · disponível no Chat":
      developmentPackInstalling?"Instalando "+installedCount+"/5…":
      "Instalar pacote · "+(5-installedCount)+" modelos";
  }
  function render(){
    renderDevelopmentPackStatus();
    const query=String(search?.value||"").trim().toLocaleLowerCase("pt-BR");
    const filtered=MODEL_STORE_CATALOG.filter(item=>{
      const searchRequirements={...(item.requirements||{}),amdBackendUnverified:Number(item.requirements&&item.requirements.vramGb)>0};
      const result=compatibility&&hardwareProfile?compatibility.evaluateModelFit(searchRequirements,hardwareProfile):{fit:"unknown",label:"Não verificado",memory:"—",reason:"Motor de compatibilidade indisponível."};
      return (item.name+" "+item.familyLabel+" "+item.task+" "+item.description+" "+result.label+" "+result.memory).toLocaleLowerCase("pt-BR").includes(query);
    }).sort((a,b)=>{
      const aVram=Number(a.requirements?.vramGb);
      const bVram=Number(b.requirements?.vramGb);
      if(!Number.isFinite(aVram))return Number.isFinite(bVram)?1:0;
      if(!Number.isFinite(bVram))return -1;
      return aVram-bVram;
    });
    list.replaceChildren();
    if(!filtered.length){const empty=document.createElement("div");empty.className="empty-state";empty.textContent="Nenhum modelo corresponde à busca.";list.appendChild(empty);return;}
    filtered.forEach(item=>{
      const req=item.requirements||{};
      const ram=Number(req.ramGb)||0,vram=Number(req.vramGb)||0;
      const fitRequirements={...req,amdBackendUnverified:vram>0};
      const fit=compatibility&&hardwareProfile&&hardwareProfile.detected
        ?compatibility.evaluateModelFit(fitRequirements,hardwareProfile)
        :{fit:"unknown",label:"Não verificado",reason:"Conecte o IAlocal Agent para comparar os requisitos estimados com o hardware detectado.",executionMode:"unknown"};
      const guidance=getModelCompatibilityGuidance(fit,fitRequirements,"catalog_reference");
      const runtimeMessage=getModelRuntimeGuidance("ollama",item,null,{
        installed:installed.has(item.name),pullSupported,ollamaOnline,checked:modelRuntimeChecked,agentAvailable
      });
      const layout=createStoreModelCard({
        name:item.displayName||item.name,
        brand:item.brand||MODEL_FAMILY_BRANDS[item.family]||"qwen",
        reasoningMode:item.reasoningMode,
        subtitle:[item.familyLabel,item.task].filter(Boolean).join(" · "),
        fit:fit.fit,
        ramValue:formatStoreCardMemory(ram,true),
        vramValue:formatStoreCardMemory(vram,true),
        statusLabel:guidance.statusLabel,
        statusTitle:storeCardStatusTitle(guidance,runtimeMessage),
        detailsHref:"model.html?kind=ollama&id="+encodeURIComponent(item.name)
      });
      const install=document.createElement("button");
      install.type="button";install.className="model-store-install";
      const pullState=ollamaStates.get(item.name),pullStatus=pullState?.status||"";
      const pullActive=["running","cancelling"].includes(pullStatus);
      const pullRetryable=["failed","interrupted","cancelled","uninstalled"].includes(pullStatus);
      install.textContent=installed.has(item.name)?"Já instalado":pullActive?(pullStatus==="cancelling"?"Cancelando…":"Baixando…"):pullRetryable?"Retomar download":"Baixar modelo";
      install.disabled=installed.has(item.name)||pullActive||pulling||!pullSupported||!ollamaOnline;
      install.title=installed.has(item.name)?"Modelo já instalado no Ollama.":pullActive?"Existe um download em andamento para este modelo.":runtimeMessage;
      install.addEventListener("click",()=>pullModel(item.name));
      layout.actions.insertBefore(install,layout.details);
      list.appendChild(layout.card);
    });
  }
  function ollamaStatusLabel(state,isInstalled){
    if(state==="completed"&&isInstalled!==true)return "Download concluído · instalação não verificada";
    return ({
      running:"Baixando",cancelling:"Cancelando",completed:"Instalado no Ollama",
      failed:"Falha no download",cancelled:"Download cancelado",
      interrupted:"Download interrompido",uninstalled:"Modelo desinstalado"
    })[state]||state||"Estado desconhecido";
  }
  function ollamaProgressText(job){
    const total=Number(job.total)||0,done=Number(job.completed)||0;
    if(total>0)return formatBytes(done)+" / "+formatBytes(total)+" · "+(Math.min(100,done/total*100)).toFixed(1)+"% da camada atual";
    return job.stage_label||"Aguardando progresso do Ollama.";
  }
  async function cancelOllamaJob(jobId){
    if(!jobId)return;
    try{
      const response=await fetch(ollamaPullsUrl+"/cancel",{method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},targetAddressSpace:"loopback",
        body:JSON.stringify({job_id:jobId})});
      const data=await response.json();if(!response.ok)throw new Error(data.error||("HTTP "+response.status));
      setNotice(data.status==="cancelling"?"Cancelamento solicitado. O Agent está encerrando a transferência com segurança.":"A tarefa já terminou; o estado real foi atualizado.", "warn");
      await refreshOllamaQueue();
    }catch(error){setNotice(error.message||"Não foi possível cancelar o download.", "error");}
  }
  function renderOllamaQueue(data){
    const jobs=Array.isArray(data.jobs)?data.jobs:[];
    const history=Array.isArray(data.history)?data.history:[];
    ollamaStates=new Map();
    // History arrives newest-first. Insert oldest-first so the newest terminal
    // attempt wins, then let any active job override it.
    for(const item of [...history.slice().reverse(),...jobs]){
      if(item&&item.model)ollamaStates.set(item.model,item);
    }
    if(ollamaJobsRoot){
      ollamaJobsRoot.replaceChildren();
      jobs.forEach(job=>{
        const card=document.createElement("article");card.className="media-download-job";card.dataset.status=job.status||"running";
        const head=document.createElement("div");head.className="media-download-job-head";
        const name=document.createElement("strong");name.textContent=job.model||"Modelo Ollama";
        const status=document.createElement("span");status.className="media-download-job-status";status.textContent=ollamaStatusLabel(job.status,job.is_installed);
        head.append(name,status);
        const track=document.createElement("div");track.className="model-pull-track media-download-track";
        track.setAttribute("role","progressbar");track.setAttribute("aria-label","Progresso da camada atual");
        track.setAttribute("aria-valuemin","0");track.setAttribute("aria-valuemax","100");
        const bar=document.createElement("span");const total=Number(job.total)||0,done=Number(job.completed)||0;
        if(total>0){const percent=Math.min(100,done/total*100);bar.style.width=percent+"%";track.setAttribute("aria-valuenow",String(Math.round(percent)));}
        else{bar.classList.add("is-indeterminate");}
        track.append(bar);
        const detail=document.createElement("p");detail.className="media-download-job-detail";detail.textContent=ollamaProgressText(job);
        const actions=document.createElement("div");actions.className="media-download-job-actions";
        const cancel=document.createElement("button");cancel.type="button";cancel.className="chat-refresh media-download-cancel";cancel.textContent=job.status==="cancelling"?"Cancelando…":"Cancelar";
        cancel.disabled=job.status==="cancelling";cancel.addEventListener("click",()=>cancelOllamaJob(job.job_id));
        actions.append(cancel);card.append(head,track,detail,actions);ollamaJobsRoot.append(card);
      });
    }
    if(ollamaHistoryRoot&&ollamaHistoryDetails){
      ollamaHistoryRoot.replaceChildren();
      ollamaHistoryDetails.hidden=!history.length;
      if(ollamaHistorySummary)ollamaHistorySummary.textContent="Histórico Ollama · "+history.length;
      history.forEach(job=>{
        const row=document.createElement("div");row.className="media-download-history-row state-"+String(job.status||"unknown");
        const copy=document.createElement("div");copy.className="media-download-history-copy";
        const title=document.createElement("strong");title.textContent=job.model||"Modelo";
        const status=document.createElement("span");status.textContent=ollamaStatusLabel(job.status,job.is_installed);
        const detail=document.createElement("small");
        if(job.status==="cancelled")detail.textContent="Parcial preservado no armazenamento Ollama; a próxima tentativa retoma os blobs disponíveis.";
        else if(job.status==="interrupted")detail.textContent="O Agent foi reiniciado ou encerrou inesperadamente. Tente novamente para retomar.";
        else if(job.status==="uninstalled")detail.textContent="O inventário atual do Ollama confirmou que este modelo não está mais instalado.";
        else if(job.status==="failed")detail.textContent=ollamaPullErrorMessage(job.error||"ollama_pull_failed");
        else if(job.status==="completed"&&job.is_installed!==true)detail.textContent="O download foi concluído anteriormente, mas o Ollama está offline ou ainda não confirmou a instalação.";
        else detail.textContent=job.updated_at?new Date(job.updated_at).toLocaleString("pt-BR"):"";
        copy.append(title,status,detail);row.append(copy);
        if(["failed","interrupted","cancelled","uninstalled"].includes(job.status)){
          const retry=document.createElement("button");retry.type="button";retry.className="chat-refresh media-download-cancel";
          retry.textContent="Retomar";retry.addEventListener("click",()=>pullModel(job.model));row.append(retry);
        }
        ollamaHistoryRoot.append(row);
      });
    }
    if(!pulling)render();
  }
  async function refreshOllamaQueue(){
    try{
      const response=await fetch(ollamaPullsUrl,{method:"GET",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1"},targetAddressSpace:"loopback"});
      const data=await response.json();if(!response.ok)throw new Error(data.error||("HTTP "+response.status));
      renderOllamaQueue(data);
      return data;
    }catch{return null;}
  }
  async function clearRecentDownloadHistory(){
    if(!window.confirm("Apagar o histórico recente de downloads? Tarefas em andamento, modelos instalados e arquivos baixados serão preservados."))return;
    if(clearHistoryButton){clearHistoryButton.disabled=true;clearHistoryButton.textContent="Limpando…";}
    try{
      const response=await fetch("http://127.0.0.1:47653/v1/models/downloads/clear-history",{
        method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},
        targetAddressSpace:"loopback",body:"{}"
      });
      const result=await response.json();
      if(!response.ok)throw new Error(result.error||("HTTP "+response.status));
      await refreshOllamaQueue();
      const mediaRefresh = $("mediaModelSearch") ? Promise.resolve().then(() => {
        const event = new CustomEvent("ialocal:download-history-cleared",{detail:result});
        window.dispatchEvent(event);
      }) : Promise.resolve();
      await mediaRefresh;
      const mediaHistoryDetails=$("mediaDownloadHistoryDetails");
      const mediaHistory=$("mediaDownloadHistory");
      const mediaHistorySummary=$("mediaDownloadHistorySummary");
      if(mediaHistory)mediaHistory.replaceChildren();
      if(mediaHistoryDetails)mediaHistoryDetails.hidden=true;
      if(mediaHistorySummary)mediaHistorySummary.textContent="Histórico recente · 0";
      const removed=Number(result.deleted)||0;
      const active=Number(result.preserved_active)||0;
      setNotice("Histórico limpo · "+removed+" registros removidos · "+active+" downloads ativos preservados. Modelos e arquivos foram mantidos.","success");
    }catch(error){
      setNotice("Não foi possível limpar o histórico: "+(error.message||"falha no Agent"),"error");
    }finally{
      if(clearHistoryButton){clearHistoryButton.disabled=false;clearHistoryButton.textContent="Limpar histórico";}
    }
  }
  clearHistoryButton?.addEventListener("click",()=>{void clearRecentDownloadHistory();});
  async function refreshInstalled(){
    try{
      const response=await fetch(CHAT_MODELS_URL,{method:"GET",mode:"cors",credentials:"omit",cache:"no-store",headers:{"X-IAlocal-Client":"web-v1"},targetAddressSpace:"loopback"});
      const data=await response.json();if(!response.ok)throw new Error(data.error||"Agente indisponível");
      // /api/tags is authoritative while Ollama is reachable. An online empty
      // inventory must never be supplemented with stale on-disk manifests.
      installed=new Set((data.models||[]).filter(model=>model.ready!==false).map(model=>model.name));
      ollamaOnline=Boolean(data.online);agentAvailable=true;modelRuntimeChecked=true;
      const version=String(data.agent?.version||"0").split(".").map(part=>Number(part)||0);
      pullSupported=version[0]>0||version[1]>15||(version[1]===15&&version[2]>=0);
      render();
      void refreshOllamaQueue();
      if(!pullSupported)setNotice("Atualize o IAlocal Agent para a versão 0.15.0 ou superior na página Configuração para habilitar instalações.","warn");
      else if(!ollamaOnline)setNotice("O agente respondeu, mas o Ollama está offline. Inicie o runtime na página Configuração.","warn");
    }catch{agentAvailable=false;modelRuntimeChecked=true;installed.clear();render();setNotice("Não foi possível consultar o Ollama. Verifique se o IAlocal Agent e o runtime estão ativos.","warn");}
  }
  async function pullModel(rawName){
    const name=String(rawName||"").trim();
    if(!name||pulling)return false;
    if(customAccordion)customAccordion.open=true;
    if(!pullSupported){setNotice("Atualize o IAlocal Agent para a versão 0.15.0 ou superior na página Configuração.","warn");return false;}
    if(!ollamaOnline){setNotice("O Ollama está offline. Inicie o runtime na página Configuração antes de instalar modelos.","warn");return false;}
    if(!/^[A-Za-z0-9][A-Za-z0-9._/-]{0,127}(?::[A-Za-z0-9][A-Za-z0-9._-]{0,63})?$/.test(name)||name.includes("..")){
      setNotice("Identificador inválido. Informe um nome de modelo do catálogo Ollama, não uma URL ou caminho.","error");return false;
    }
    pulling=true;activeOllamaJobId="";controller=new AbortController();render();progress.hidden=false;
    if(progressTrack)progressTrack.hidden=false;
    updateProgress("Preparando instalação de "+name);
    if(cancelPull){cancelPull.hidden=false;cancelPull.disabled=true;cancelPull.textContent="Conectando…";}
    setNotice("O Agent registrará a tarefa e manterá o download mesmo que esta janela seja fechada.");
    try{
      const response=await fetch(MODEL_PULL_URL,{method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
        headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},targetAddressSpace:"loopback",
        signal:controller.signal,body:JSON.stringify({model:name})});
      await consumeOllamaPullStream(response,event=>{
        if(event.type==="job"){
          activeOllamaJobId=String(event.job_id||"");
          if(cancelPull){cancelPull.disabled=!activeOllamaJobId;cancelPull.textContent="Cancelar download";}
          void refreshOllamaQueue();
        }
        renderOllamaPullProgress(event,(label,percent)=>updateProgress(label,percent));
      });
      installed.add(name);setNotice(name+" instalado e confirmado pelo Ollama.","success");
      updateProgress("Instalação concluída",null);if(progressTrack)progressTrack.hidden=true;
      if(progressPercent)progressPercent.textContent="Concluído";
      await refreshInstalled();
      return installed.has(name);
    }catch(error){
      if(error.code==="cancelled_by_user"||error.code==="ollama_pull_cancelled"){
        updateProgress("Download cancelado · os blobs preservados podem ser retomados",null);
        setNotice("Download cancelado. O Ollama preserva os blobs já recebidos para a próxima tentativa.","warn");
      }else if(error.name==="AbortError"){
        updateProgress("Conexão visual encerrada · a tarefa permanece no Agent",null);
        setNotice("A janela deixou de acompanhar o download. A tarefa continua registrada no centro de downloads.","warn");
      }else{
        progress.hidden=error.code==="ollama_model_already_installed";
        setNotice(ollamaPullErrorMessage(error.code||error.message),error.code==="ollama_model_already_installed"?"warn":"error");
      }
      await refreshInstalled();
      return installed.has(name);
    }finally{
      pulling=false;controller=null;activeOllamaJobId="";
      if(cancelPull){cancelPull.hidden=true;cancelPull.disabled=false;cancelPull.textContent="Cancelar download";}
      render();void refreshOllamaQueue();
    }
  }
  async function installDevelopmentAgentPack(){
    if(developmentPackInstalling||pulling)return;
    if(!agentAvailable||!pullSupported||!ollamaOnline){
      renderDevelopmentPackStatus();
      setNotice("Inicie o Ollama e confirme que o IAlocal Agent está atualizado antes de instalar o pacote.","warn");
      return;
    }
    const missing=DEVELOPMENT_AGENT_PACK_MODELS.filter(model=>!installed.has(model.name));
    if(!missing.length){renderDevelopmentPackStatus();return;}
    developmentPackInstalling=true;
    try{
      for(let index=0;index<DEVELOPMENT_AGENT_PACK_MODELS.length;index++){
        const model=DEVELOPMENT_AGENT_PACK_MODELS[index];
        if(installed.has(model.name))continue;
        developmentPackCurrentIndex=index+1;
        developmentPackCurrentName=model.label;
        renderDevelopmentPackStatus();
        setNotice("Pacote de desenvolvimento · instalando "+(index+1)+"/5: "+model.label+". Os downloads são sequenciais.","warn");
        const completed=await pullModel(model.name);
        if(!completed){
          setNotice("Instalação do pacote pausada em "+model.label+". Os modelos já confirmados foram preservados; corrija a causa e retome o pacote.","error");
          break;
        }
      }
      await refreshInstalled();
      const remaining=DEVELOPMENT_AGENT_PACK_MODELS.filter(model=>!installed.has(model.name));
      if(!remaining.length){
        setNotice("Equipe de Desenvolvimento · cinco modelos instalados e confirmados. Abra o Chat e selecione o pacote.","success");
      }else if(!notice.classList.contains("error")){
        setNotice("Pacote parcialmente instalado · "+(5-remaining.length)+"/5 confirmados. Você pode retomar a instalação pela mesma opção.","warn");
      }
    }finally{
      developmentPackInstalling=false;
      developmentPackCurrentIndex=0;
      developmentPackCurrentName="";
      render();
    }
  }
  developmentPackInstall?.addEventListener("click",()=>{void installDevelopmentAgentPack();});
  search?.addEventListener("input",render);
  customForm.addEventListener("submit",event=>{event.preventDefault();pullModel(customInput.value);});
  cancelPull?.addEventListener("click",()=>{
    if(!pulling||!activeOllamaJobId)return;
    cancelPull.disabled=true;cancelPull.textContent="Cancelando…";void cancelOllamaJob(activeOllamaJobId);
  });
  refresh?.addEventListener("click",refreshInstalled);
  render();refreshInstalled();
  if(ollamaQueueTimer)clearInterval(ollamaQueueTimer);
  ollamaQueueTimer=setInterval(()=>{void refreshOllamaQueue();},2500);
}

const MEDIA_MODEL_CATALOG={
tts:[
{name:"Piper TTS · Cadu pt-BR",brand:"piper",requirements:{vramGb:0,ramGb:1.5,cpuFallback:true},downloadId:"piper-cadu-medium",downloadSizeLabel:"63,2 MB · ONNX + JSON",family:"Piper · pt_BR",level:"Básico",task:"Voz brasileira · Cadu Medium",description:"Voz brasileira Piper em qualidade média. Download restrito ao arquivo ONNX e seu JSON de configuração.",source:"https://huggingface.co/rhasspy/piper-voices",license:"MIT (repositório) · CC0 (dataset) · GPL-3.0-or-later (runtime)",installationNote:"O botão baixa somente a voz Cadu pt_BR. Depois o Agent instala o runtime Piper isolado, otimiza o grafo ONNX e executa benchmark antes de ativar."},
{name:"Piper TTS · Edresson pt-BR",brand:"piper",requirements:{vramGb:0,ramGb:1.5,cpuFallback:true},downloadId:"piper-edresson-low",downloadSizeLabel:"≈63,1 MB · ONNX + JSON",family:"Piper · pt_BR",level:"Básico",task:"Voz brasileira compacta · Edresson Low",description:"Voz brasileira Piper de menor tamanho e qualidade low, adequada a máquinas com recursos limitados. Inclui somente ONNX + JSON.",source:"https://huggingface.co/rhasspy/piper-voices",license:"CC BY 4.0 (dataset) · GPL-3.0-or-later (runtime)",installationNote:"O Agent instala o mesmo runtime Piper isolado, prepara a voz Edresson, mede o desempenho e registra o resultado no inventário."},
{name:"Piper TTS · Faber pt-BR",brand:"piper",requirements:{vramGb:0,ramGb:1.5,cpuFallback:true},downloadId:"piper-faber-medium",downloadSizeLabel:"≈63,2 MB · ONNX + JSON",family:"Piper · pt_BR",level:"Básico",task:"Voz brasileira natural · Faber Medium",description:"Voz brasileira Piper em qualidade média. O pacote é limitado aos dois artefatos necessários para execução.",source:"https://huggingface.co/rhasspy/piper-voices",license:"CC0 (dataset) · GPL-3.0-or-later (runtime)",installationNote:"O Agent instala o runtime Piper isolado, otimiza o ONNX, executa cinco medições e ativa a voz se ela passar pela preparação."},
{name:"Kokoro TTS · pf_dora",brand:"kokoro",requirements:{vramGb:1,ramGb:2.5,cpuFallback:true,amdBackendUnverified:true},downloadId:"kokoro-82m",downloadSizeLabel:"≈135,3 MiB · GGUF Q8 + voz",family:"Kokoro · 82M Q8_0",level:"Básico",task:"Voz brasileira · pf_dora",description:"Modelo Kokoro 82M quantizado Q8_0 com o pacote oficial de voz pf_dora em português brasileiro.",source:"https://huggingface.co/simonfxr/kokoro.cpp-GGUF",license:"Apache-2.0 (modelo e voice pack)",installationNote:"O Agent baixa somente o GGUF Q8 e a voz pf_dora, compila kokoro.cpp, testa CPU/Vulkan quando disponível e ativa o backend aprovado."},
{name:"Kokoro TTS · pm_alex",brand:"kokoro",requirements:{vramGb:1,ramGb:2.5,cpuFallback:true,amdBackendUnverified:true},downloadId:"kokoro-82m-pm-alex",downloadSizeLabel:"≈135,3 MiB · GGUF Q8 + voz",family:"Kokoro · 82M Q8_0",level:"Básico",task:"Voz brasileira · pm_alex",description:"Mesmo modelo Kokoro 82M Q8_0 com um pacote oficial de voz brasileira alternativo: pm_alex.",source:"https://huggingface.co/simonfxr/kokoro.cpp-GGUF",license:"Apache-2.0 (modelo e voice pack)",installationNote:"O download inclui apenas o GGUF Q8 e a voz pm_alex. O runtime é compilado e validado pelo Agent antes da ativação."},
{name:"Kokoro TTS · pm_santa",brand:"kokoro",requirements:{vramGb:1,ramGb:2.5,cpuFallback:true,amdBackendUnverified:true},downloadId:"kokoro-82m-pm-santa",downloadSizeLabel:"≈135,3 MiB · GGUF Q8 + voz",family:"Kokoro · 82M Q8_0",level:"Básico",task:"Voz brasileira · pm_santa",description:"Mesmo modelo Kokoro 82M Q8_0 com o pacote oficial de voz brasileira pm_santa.",source:"https://huggingface.co/simonfxr/kokoro.cpp-GGUF",license:"Apache-2.0 (modelo e voice pack)",installationNote:"O download inclui apenas o GGUF Q8 e a voz pm_santa. O runtime é compilado e validado pelo Agent antes da ativação."},
{name:"Qwen3-TTS 0.6B Base",brand:"qwen-tts",downloadId:"qwen3-tts-0-6b",requirements:{vramGb:0,ramGb:8,cpuFallback:true,backendUnverified:true,amdBackendUnverified:true,quantization:"Safetensors · checkpoint original"},family:"Qwen3-TTS · 12 Hz · 0.6B",level:"Avançado · download gerenciado",task:"Text-to-speech · clonagem de voz · português",description:"Modelo de geração de fala da família Qwen3-TTS, variante Base de aproximadamente 600 milhões de parâmetros. Oferece síntese multilíngue e clonagem de voz a partir de uma referência de áudio e seu texto.",source:"https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-Base",license:"Apache-2.0",developer:"Qwen Team · Alibaba",parameters:"600 milhões",architecture:"Qwen3-TTS · 12 Hz",formats:["Safetensors","PyTorch"],downloadSizeLabel:"≈2,34 GiB · modelo + tokenizer de fala",ram_recommended_gb:12,cpu_min_cores:4,installationNote:"O botão Baixar modelo transfere e verifica o snapshot oficial (pesos do modelo, tokenizer e speech tokenizer) no Hugging Face. O download não instala nem ativa um runtime: o Qwen3-TTS permanece como baixado, sem preparação automática, até a integração e validação do executor. O Kokoro continua inalterado."}
],
image:[
{name:"Stable Diffusion 1.5",brand:"stability",requirements:{"vramGb":4,"ramGb":8,"cpuFallback":true,"amdBackendUnverified":true},downloadId:"stable-diffusion-1-5",downloadSizeLabel:"4,27 GB · checkpoint EMA-only",family:"Stable Diffusion",level:"Básico",task:"Geração geral e LoRA",description:"Checkpoint EMA-only SafeTensors para geração geral e ampla compatibilidade com o ecossistema SD 1.5.",source:"https://huggingface.co/stable-diffusion-v1-5/stable-diffusion-v1-5",license:"CreativeML Open RAIL-M; revisar derivados",installationNote:"Baixa somente v1-5-pruned-emaonly.safetensors. Requer executor de difusão compatível."},
{name:"DreamShaper 8 LCM",brand:"stability",requirements:{"vramGb":4,"ramGb":8,"cpuFallback":true,"amdBackendUnverified":true},downloadId:"dreamshaper-8-lcm",downloadSizeLabel:"2,13 GB · SafeTensors",family:"DreamShaper · SD 1.5",level:"Básico",task:"Arte e geração rápida · LCM",description:"Fine-tune baseado em SD 1.5 com destilação LCM para geração com poucas etapas.",source:"https://huggingface.co/Lykon/dreamshaper-8-lcm",license:"Other · verificar os termos publicados no model card",installationNote:"Baixa o checkpoint DreamShaper8_LCM.safetensors. Use um workflow LCM e executor compatível."},
{name:"Realistic Vision V6.0",brand:"stability",requirements:{"vramGb":4,"ramGb":8,"cpuFallback":true,"amdBackendUnverified":true},downloadId:"realistic-vision-v6",downloadSizeLabel:"≈ 2,46 GB · fp16 + VAE",family:"Realistic Vision · SD 1.5",level:"Intermediário",task:"Retratos e fotorealismo",description:"Checkpoint fp16 orientado a fotografia e retratos, acompanhado do VAE recomendado para evitar artefatos.",source:"https://huggingface.co/SG161222/Realistic_Vision_V6.0_B1_noVAE",license:"CreativeML Open RAIL-M (checkpoint) · MIT (VAE)",installationNote:"Inclui checkpoint fp16 e VAE em pasta separada. Requer executor de difusão compatível com VAE externo."},
{name:"SDXL Turbo",brand:"stability",requirements:{"vramGb":7,"ramGb":11,"cpuFallback":false,"amdBackendUnverified":true},downloadId:"sdxl-turbo",family:"SDXL Turbo",level:"Básico",task:"Prototipagem rápida",description:"Variante destilada para geração em poucas etapas; qualidade depende da configuração.",source:"https://huggingface.co/stabilityai/sdxl-turbo",license:"Conferir licença Stability AI vigente"},
{name:"PixArt-Alpha",brand:"pixart",requirements:{"vramGb":8,"ramGb":12,"cpuFallback":false,"amdBackendUnverified":true},downloadId:"pixart-alpha",family:"PixArt",level:"Básico",task:"Diffusion Transformer",description:"Arquitetura alternativa compacta para geração condicionada por texto.",source:"https://github.com/PixArt-alpha/PixArt-alpha",license:"Verificar licença do código e checkpoint"},
{name:"Stable Diffusion XL 1.0",brand:"stability",requirements:{"vramGb":9,"ramGb":14,"cpuFallback":false,"amdBackendUnverified":true},downloadId:"sdxl-1-0",family:"SDXL",level:"Intermediário",task:"Alta resolução e controle",description:"Modelo versátil com ecossistema de ControlNet, LoRA e inpainting.",source:"https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0",license:"CreativeML Open RAIL++-M"},
{name:"PixArt-Sigma",brand:"pixart",requirements:{"vramGb":10,"ramGb":15,"cpuFallback":false,"amdBackendUnverified":true},downloadId:"pixart-sigma",family:"PixArt-Sigma",level:"Intermediário",task:"Alta resolução",description:"Evolução da família PixArt para geração detalhada e resoluções maiores.",source:"https://github.com/PixArt-alpha/PixArt-sigma",license:"Verificar licença do código e checkpoint"},
{name:"Playground v2.5",brand:"playground",requirements:{"vramGb":10,"ramGb":16,"cpuFallback":false,"amdBackendUnverified":true},downloadId:"playground-v2-5",family:"Playground",level:"Intermediário",task:"Estética e ilustração",description:"Modelo orientado à qualidade estética e composições artísticas.",source:"https://huggingface.co/playgroundai/playground-v2.5-1024px-aesthetic",license:"Conferir licença Playground vigente"},
{name:"FLUX.1 Schnell",brand:"bfl",requirements:{"vramGb":12,"ramGb":18,"cpuFallback":false,"amdBackendUnverified":true},downloadId:"flux-1-schnell",family:"FLUX.1",level:"Avançado",task:"Geração em poucas etapas",description:"Modelo de alta qualidade com geração em quatro etapas; exige gestão de memória.",source:"https://huggingface.co/black-forest-labs/FLUX.1-schnell",license:"Apache-2.0 para Schnell; revisar componentes"},
{name:"FLUX.1 Dev",brand:"bfl",requirements:{"vramGb":16,"ramGb":22,"cpuFallback":false,"amdBackendUnverified":true},downloadId:"flux-1-dev",family:"FLUX.1",level:"Avançado",task:"Composição e detalhamento",description:"Modelo de alta fidelidade para experimentação; não é indicado como primeira opção neste hardware.",source:"https://huggingface.co/black-forest-labs/FLUX.1-dev",license:"FLUX.1-dev Non-Commercial License"},
{name:"Stable Diffusion 3.5 Medium",brand:"stability",requirements:{"vramGb":12,"ramGb":18,"cpuFallback":false,"amdBackendUnverified":true},downloadId:"sd-3-5-medium",family:"Stable Diffusion 3.5",level:"Avançado",task:"Composição moderna",description:"Modelo de 2,5B parâmetros com maior exigência de memória e dependências.",source:"https://huggingface.co/stabilityai/stable-diffusion-3.5-medium",license:"Conferir Stability AI Community License"},
{name:"Chroma1-HD · FP8 Mixed",brand:"comfyui",requirements:{vramGb:12,ramGb:16,cpuFallback:false,amdBackendUnverified:true},downloadId:"chroma1-hd",downloadSizeLabel:"≈ 14,3 GB · Chroma FP8 + T5 FP8 + VAE",family:"Chroma1-HD · ComfyUI",level:"Avançado",task:"Text-to-image · Diffusion Transformer",description:"Bundle de difusão para ComfyUI com o modelo Chroma1-HD FP8 Mixed, encoder T5 XXL FP8 e VAE ae.safetensors. Inclui os três componentes necessários ao workflow oficial.",source:"https://huggingface.co/Comfy-Org/Chroma1-HD",license:"Apache-2.0 para Chroma1-HD; verificar licenças dos componentes auxiliares",installationNote:"O download reúne os pesos principais e os componentes T5/VAE. Os arquivos ficam em Models/Downloads/Image/chroma1-hd; a integração/ativação no ComfyUI é uma etapa separada. Requer cerca de 14,3 GB livres adicionais, ComfyUI compatível e hardware adequado; 12 GB de VRAM são uma referência conservadora."},
{name:"Chroma1-HD · GGUF Q4_K_S",brand:"comfyui",requirements:{vramGb:8,ramGb:12,cpuFallback:true,amdBackendUnverified:true,quantization:"GGUF Q4_K_S · 5,43 GB"},downloadId:"chroma1-hd-gguf-q4-ks",downloadSizeLabel:"5,43 GB · GGUF Q4_K_S (somente o transformer)",family:"Chroma1-HD · FLUX modificada",level:"Avançado",task:"Text-to-Image",parameters:"8,9 bilhões",resolution:"Até 1024 × 1024 e além · depende do workflow e da memória",architecture:"FLUX.1 Schnell modificada",description:"Modelo text-to-image de 8,9 bilhões de parâmetros, derivado da arquitetura FLUX.1 Schnell com modificações estruturais. Variante GGUF Q4_K_S de 5,43 GB, licenciada sob Apache 2.0.",source:"https://huggingface.co/silveroxides/Chroma1-HD-GGUF",license:"Apache-2.0",installationNote:"O download contém somente Chroma1-HD-Q4_K_S.gguf. Para inferência no ComfyUI também são necessários T5 XXL, VAE FLUX e o custom node ComfyUI-GGUF com o nó Unet Loader (GGUF); dependências e workflow não são instalados/ativados por este download. A referência de hardware é estimada: 8 GB de VRAM e 12 GB de RAM, com possível offload; backend AMD/Vulkan e inferência na RX 5700 XT não foram validados."}
],
vision:[
{name:"Qwen3-VL-4B-Instruct · Q4_K_M",brand:"qwen",requirements:{vramGb:5,ramGb:8,cpuFallback:true,amdBackendUnverified:true,backendUnverified:true,quantization:"Q4_K_M · contexto inicial 4K",contextTokens:4096},downloadId:"qwen3-vl-4b-q4-k-m",downloadSizeLabel:"2,50 GB + 0,84 GB mmproj · 3,34 GB total",family:"Qwen3-VL · 4B · GGUF",level:"Multimodal · recomendado para começar",task:"Q4_K_M · 2,50 GB + projetor BF16 · 0,84 GB",description:"Variante equilibrada para compreensão de imagens e texto. O pacote inclui o peso GGUF e o projetor visual mmproj-BF16 necessário para entrada de imagens.",source:"https://huggingface.co/unsloth/Qwen3-VL-4B-Instruct-GGUF",license:"Apache-2.0",parameters:"4 bilhões",architecture:"Qwen3-VL",installationNote:"Baixa Qwen3-VL-4B-Instruct-Q4_K_M.gguf e mmproj-BF16.gguf. Pacote total aproximado: 3,34 GB. O executor multimodal llama.cpp e o carregamento de imagens precisam ser integrados/validados separadamente."},
{name:"Qwen3-VL-4B-Instruct · Q5_K_M",brand:"qwen",requirements:{vramGb:6,ramGb:10,cpuFallback:true,amdBackendUnverified:true,backendUnverified:true,quantization:"Q5_K_M · contexto inicial 4K",contextTokens:4096},downloadId:"qwen3-vl-4b-q5-k-m",downloadSizeLabel:"2,89 GB + 0,84 GB mmproj · 3,73 GB total",family:"Qwen3-VL · 4B · GGUF",level:"Multimodal · qualidade superior",task:"Q5_K_M · 2,89 GB + projetor BF16 · 0,84 GB",description:"Mais precisão nos pesos em relação ao Q4_K_M, com maior consumo de memória. Inclui o projetor visual BF16 no mesmo pacote.",source:"https://huggingface.co/unsloth/Qwen3-VL-4B-Instruct-GGUF",license:"Apache-2.0",parameters:"4 bilhões",architecture:"Qwen3-VL",installationNote:"Baixa Qwen3-VL-4B-Instruct-Q5_K_M.gguf e mmproj-BF16.gguf. Pacote total aproximado: 3,73 GB. O executor multimodal e a inferência visual precisam ser integrados/validados separadamente."},
{name:"Qwen3-VL-4B-Instruct · Q8_0",brand:"qwen",requirements:{vramGb:7.5,ramGb:12,cpuFallback:true,amdBackendUnverified:true,backendUnverified:true,quantization:"Q8_0 · contexto inicial 4K",contextTokens:4096},downloadId:"qwen3-vl-4b-q8-0",downloadSizeLabel:"4,28 GB + 0,84 GB mmproj · 5,12 GB total",family:"Qwen3-VL · 4B · GGUF",level:"Multimodal · alta precisão quantizada",task:"Q8_0 · 4,28 GB + projetor BF16 · 0,84 GB",description:"Quantização de 8 bits com consumo de memória significativamente maior. Inclui o projetor visual BF16 no mesmo pacote para manter a variante completa.",source:"https://huggingface.co/unsloth/Qwen3-VL-4B-Instruct-GGUF",license:"Apache-2.0",parameters:"4 bilhões",architecture:"Qwen3-VL",installationNote:"Baixa Qwen3-VL-4B-Instruct-Q8_0.gguf e mmproj-BF16.gguf. Pacote total aproximado: 5,12 GB. A execução pode exigir offload CPU/GPU e contexto reduzido; não foi validada na RX 5700 XT."},
{name:"Qwen3-VL-4B-Instruct · BF16",brand:"qwen",requirements:{vramGb:10,ramGb:16,cpuFallback:true,amdBackendUnverified:true,backendUnverified:true,quantization:"BF16 · contexto inicial 4K",contextTokens:4096},downloadId:"qwen3-vl-4b-bf16",downloadSizeLabel:"8,05 GB + 0,84 GB mmproj · 8,89 GB total",family:"Qwen3-VL · 4B · GGUF",level:"Multimodal · precisão BF16",task:"BF16 · 8,05 GB + projetor BF16 · 0,84 GB",description:"Pesos em BF16, sem quantização de baixa precisão. É a variante de maior consumo e exige margem adicional para contexto, KV cache e runtime.",source:"https://huggingface.co/unsloth/Qwen3-VL-4B-Instruct-GGUF",license:"Apache-2.0",parameters:"4 bilhões",architecture:"Qwen3-VL",installationNote:"Baixa Qwen3-VL-4B-Instruct-BF16.gguf e mmproj-BF16.gguf. Pacote total aproximado: 8,89 GB. Requisitos de RAM/VRAM são estimativas conservadoras; a RX 5700 XT de 8 GB não comporta os pesos e o projetor integralmente na VRAM."}
]
};

function setupExperimentalModels(){
  const root=$("experimentalModelsAccordion");
  if(!root)return;
  const base="http://127.0.0.1:47653/v1/experimental/models";
  const runtimeStatus=$("experimentalRuntimeStatus");
  const modelStatus=$("experimentalModelStatus");
  const runtimeProgress=$("experimentalRuntimeProgress");
  const modelProgress=$("experimentalModelProgress");
  const runtimeProgressText=$("experimentalRuntimeProgressText");
  const modelProgressText=$("experimentalModelProgressText");
  const notice=$("experimentalModelsNotice");
  const runtimeButton=$("experimentalRuntimeInstall");
  const modelButton=$("experimentalModelDownload");
  const runtimeCancel=$("experimentalRuntimeCancel");
  const modelCancel=$("experimentalModelCancel");
  const startButton=$("experimentalModelStart");
  const stopButton=$("experimentalModelStop");
  const openButton=$("experimentalModelOpen");
  const diskStatus=$("experimentalModelDiskStatus");
  const hardwareNote=$("experimentalModelHardwareNote");
  if(!runtimeStatus||!modelStatus||!notice)return;

  let available=false;
  let lastState=null;
  let polling=false;
  const headers={"X-IAlocal-Client":"web-v1","Content-Type":"application/json"};

  function bytes(value){
    const number=Number(value)||0;
    if(number>=1024**3)return (number/1024**3).toFixed(1)+" GB";
    if(number>=1024**2)return (number/1024**2).toFixed(1)+" MB";
    if(number>=1024)return (number/1024).toFixed(0)+" KB";
    return number+" B";
  }
  function message(error){
    const text=String(error||"");
    const known={
      experimental_insufficient_disk_space:"Espaço livre insuficiente para baixar o modelo e manter a reserva de segurança.",
      experimental_download_in_progress:"Já existe uma transferência experimental em andamento.",
      experimental_runtime_not_installed_or_unverified:"Instale e valide o runtime antes de iniciar.",
      experimental_model_not_installed_or_unverified:"Baixe e valide o modelo antes de iniciar.",
      experimental_server_port_in_use:"A porta local 8087 já está ocupada.",
      experimental_download_cancelled:"Transferência cancelada. O arquivo parcial foi preservado para retomada.",
      experimental_sha256_mismatch:"A verificação SHA-256 falhou. O arquivo não foi instalado.",
      experimental_runtime_start_failed:"Não foi possível iniciar o RustingStrata.",
      experimental_runtime_exited:"O RustingStrata encerrou durante a inicialização. Consulte o log abaixo."
    };
    const key=Object.keys(known).find(item=>text.includes(item));
    return key?known[key]:text.replace(/^experimental_/,"").replaceAll("_"," ")||"Falha na operação experimental.";
  }
  function setNotice(text,kind=""){
    notice.textContent=text;
    notice.className="page-status"+(kind?" "+kind:"");
  }
  async function request(path,method="GET",payload=null){
    const options={method,headers};
    if(payload!==null)options.body=JSON.stringify(payload);
    const response=await fetch(base+path,options);
    const raw=await response.text();
    let data={};
    try{data=raw?JSON.parse(raw):{};}catch{throw new Error("Resposta inválida do IAlocal Agent.");}
    if(!response.ok)throw new Error([data.error,data.detail,data.message].filter(Boolean).join(": ")||"Falha HTTP "+response.status);
    return data;
  }
  function renderTransfer(kind,job,statusNode,progressNode,progressText){
    const active=job?.status==="running";
    const done=job?.status==="completed";
    const cancelled=job?.status==="cancelled";
    const failed=job?.status==="failed";
    const amount=Number(job?.downloaded_bytes)||0;
    const total=Number(job?.total_bytes)||0;
    const pct=total?Math.min(100,amount/total*100):0;
    const rateTimestamp=Number(job?.speed_updated_at)||0;
    const hasRate=rateTimestamp>0;
    const rateFresh=hasRate&&(Date.now()/1000-rateTimestamp)<=3.5;
    const rateBytes=rateFresh?Math.max(0,Number(job?.speed_bytes_per_second)||0):0;
    const rateLabel=hasRate
      ?(rateBytes/1_000_000).toLocaleString("pt-BR",{minimumFractionDigits:1,maximumFractionDigits:1})+" MB/s"
      :"— MB/s";
    if(progressNode){
      progressNode.hidden=!active;
      progressNode.style.width=pct.toFixed(2)+"%";
      progressNode.parentElement?.setAttribute("aria-valuenow",String(Math.round(pct)));
    }
    if(progressText)progressText.textContent=active?(bytes(amount)+" / "+bytes(total)+" · "+pct.toFixed(1)+"% · "+rateLabel):"";
    if(statusNode){
      if(done)statusNode.textContent="Instalado e verificado";
      else if(active)statusNode.textContent=job.message||"Transferindo…";
      else if(cancelled)statusNode.textContent="Cancelado · parcial preservado";
      else if(failed)statusNode.textContent="Falha: "+message(job.error||job.message);
    }
    const cancel=kind==="runtime"?runtimeCancel:modelCancel;
    if(cancel)cancel.hidden=!active;
  }
  function render(state){
    lastState=state;
    const runtimeReady=state?.runtime?.installed===true;
    const modelReady=state?.model?.verified===true;
    const runtimeJob=state?.jobs?.runtime;
    const modelJob=state?.jobs?.model;
    const busy=runtimeJob?.status==="running"||modelJob?.status==="running";
    available=true;
    runtimeStatus.textContent=runtimeReady
      ?"RustingStrata "+(state.runtime.version||"") +" · instalado e verificado"
      :"Runtime ainda não instalado";
    modelStatus.textContent=modelReady
      ?"Qwen3-30B-A3B · arquivo verificado"
      :"Qwen3-30B-A3B · ainda não instalado";
    renderTransfer("runtime",runtimeJob,runtimeStatus,runtimeProgress,runtimeProgressText);
    renderTransfer("model",modelJob,modelStatus,modelProgress,modelProgressText);
    if(runtimeReady&&runtimeJob?.status!=="running")runtimeStatus.textContent="RustingStrata "+(state.runtime.version||"1.8.5")+" · SHA-256 validado";
    if(modelReady&&modelJob?.status!=="running")modelStatus.textContent="Qwen3-30B-A3B · SHA-256 validado";
    if(runtimeButton){
      runtimeButton.disabled=busy||runtimeReady;
      runtimeButton.textContent=runtimeReady?"Runtime instalado":"Instalar RustingStrata";
    }
    if(modelButton){
      modelButton.disabled=busy||modelReady||state.storage?.enough_for_model===false;
      modelButton.textContent=modelReady?"Modelo instalado":"Baixar modelo · 11,8 GB";
    }
    if(startButton)startButton.disabled=busy||!runtimeReady||!modelReady||state.server?.running===true;
    if(stopButton)stopButton.disabled=state.server?.running!==true;
    if(openButton){
      openButton.hidden=state.server?.running!==true;
      openButton.href=state.server?.url||"http://127.0.0.1:8087";
    }
    if(diskStatus){
      diskStatus.textContent="Armazenamento experimental · "+bytes(state.storage?.free_bytes)+" livres. O arquivo exige "+bytes(state.storage?.model_download_requires_bytes||0)+" incluindo reserva.";
      diskStatus.classList.toggle("is-warning",state.storage?.enough_for_model===false);
    }
    if(hardwareNote)hardwareNote.textContent=state.hardware_note||"GPU AMD não validada nesta máquina; a primeira execução é experimental.";
    if(state.server?.running){
      setNotice("Servidor experimental ativo em 127.0.0.1:8087. O modelo não foi definido como padrão do IAlocal.","success");
    }else if(!busy){
      setNotice("Runtime e modelo são instalados separadamente. A instalação não altera o executor padrão do IAlocal.");
    }
    if(state.server?.log_tail){
      const log=$("experimentalModelLog");
      if(log){log.textContent=state.server.log_tail;log.hidden=false;}
    }
  }
  async function refresh(){
    if(polling)return;
    polling=true;
    try{
      const state=await request("/status");
      render(state);
    }catch(error){
      available=false;
      runtimeButton&&(runtimeButton.disabled=true);
      modelButton&&(modelButton.disabled=true);
      startButton&&(startButton.disabled=true);
      setNotice("IAlocal Agent indisponível. Inicie ou conecte o agente para gerenciar os componentes experimentais. "+message(error),"warning");
    }finally{polling=false;}
  }
  async function runAction(path,payload,successText){
    try{
      setNotice("Solicitação enviada ao IAlocal Agent…");
      await request(path,"POST",payload||{});
      setNotice(successText||"Operação iniciada.","success");
      await refresh();
    }catch(error){setNotice(message(error),"warning");}
  }
  runtimeButton?.addEventListener("click",()=>void runAction("/runtime/install",{},"Instalação do RustingStrata iniciada. O SHA-256 será validado antes da ativação."));
  modelButton?.addEventListener("click",()=>void runAction("/qwen3/download",{},"Download do Qwen3 iniciado. O arquivo só será liberado após a validação SHA-256."));
  runtimeCancel?.addEventListener("click",()=>void runAction("/cancel",{kind:"runtime"},"Cancelamento solicitado."));
  modelCancel?.addEventListener("click",()=>void runAction("/cancel",{kind:"model"},"Cancelamento solicitado."));
  startButton?.addEventListener("click",()=>void runAction("/start",{},"Inicialização do servidor experimental solicitada."));
  stopButton?.addEventListener("click",()=>void runAction("/stop",{},"Servidor experimental encerrado."));
  root.addEventListener("toggle",()=>{if(root.open)void refresh();});
  void refresh();
  window.setInterval(()=>{if(!document.hidden)void refresh();},2200);
}

function setupUniversalCatalog(){
const list=$("universalCatalogList"),search=$("universalCatalogSearch"),category=$("universalCatalogCategory");
const status=$("universalCatalogStatus"),scanButton=$("universalCatalogScan"),more=$("universalCatalogMore"),count=$("universalCatalogCount"),limitInput=$("universalCatalogLimit");
const summaryCount=$("universalCatalogSummaryCount"),universalAccordion=$("universalCatalogAccordion");
const progressPanel=$("universalCatalogProgress"),progressLabel=$("universalCatalogProgressLabel"),progressValue=$("universalCatalogProgressValue"),progressTrack=$("universalCatalogProgressTrack"),progressBar=$("universalCatalogProgressBar"),progressDetail=$("universalCatalogProgressDetail");
if(!list||!status||!scanButton)return;
const base="http://127.0.0.1:47653/v1/catalog";
const headers={"X-IAlocal-Client":"web-v1"};
const pageSize=50;
const compatibility=window.IAlocalMediaCompatibility;
let hardwareProfile=compatibility?compatibility.normalizeHardware(null):null;
let offset=0,total=0,loading=false,requestSequence=0,scanPolling=false,progressWasShown=false;
function updateHardware(state){hardwareProfile=state&&state.profile?state.profile:(compatibility?compatibility.normalizeHardware(null):null);}
if(compatibility){compatibility.subscribeHardware(updateHardware);compatibility.startHardwareMonitor();}
function setStatus(message,kind=""){status.textContent=message;status.className="page-status"+(kind?" "+kind:"");}
function renderScanProgress(data){
 if(!progressPanel||!progressTrack||!progressBar)return;
 const active=data?.active_job;
 const last=data?.last_job;
 if(active){
  progressWasShown=true;
  progressPanel.hidden=false;
  const progress=active.progress||{};
  const seen=Math.max(0,Number(progress.records_seen??progress.seen)||0);
  const limit=Math.max(0,Number(active.max_records)||0);
  progressTrack.classList.remove("is-complete");
  if(limit>0){
   const percent=Math.min(99,Math.max(0,Math.floor(seen/limit*100)));
   if(summaryCount)summaryCount.textContent=percent+"% · "+seen.toLocaleString("pt-BR")+"/"+limit.toLocaleString("pt-BR");
   progressTrack.classList.remove("is-indeterminate");
   progressTrack.removeAttribute("aria-valuetext");
   progressTrack.setAttribute("aria-valuenow",String(percent));
   progressBar.style.width=percent+"%";
   if(progressValue)progressValue.textContent=percent+"%";
   if(progressLabel)progressLabel.textContent=active.status==="queued"?"Preparando a extração…":"Extraindo metadados do Hugging Face";
   if(progressDetail)progressDetail.textContent=seen.toLocaleString("pt-BR")+" de "+limit.toLocaleString("pt-BR")+" modelos aceitos nesta execução · os registros são gravados em lotes.";
  }else{
   if(summaryCount)summaryCount.textContent=seen.toLocaleString("pt-BR")+" analisados · em andamento";
   progressTrack.classList.add("is-indeterminate");
   progressTrack.removeAttribute("aria-valuenow");
   progressTrack.setAttribute("aria-valuetext","Progresso indeterminado");
   progressBar.style.width="";
   if(progressValue)progressValue.textContent="Em andamento";
   if(progressLabel)progressLabel.textContent="Percorrendo o catálogo público";
   if(progressDetail)progressDetail.textContent=seen.toLocaleString("pt-BR")+" modelos aceitos até agora · esta execução não possui limite de registros.";
  }
  return;
 }
 if(!progressWasShown||!last){progressPanel.hidden=true;return;}
 const progress=last.progress||{};
 const seen=Math.max(0,Number(progress.seen??progress.records_seen)||0);
 const limit=Math.max(0,Number(last.max_records)||0);
 const completed=["completed","limited"].includes(last.status);
 progressPanel.hidden=false;
 progressTrack.classList.remove("is-indeterminate");
 progressTrack.removeAttribute("aria-valuetext");
 if(completed){
  progressTrack.classList.add("is-complete");
  progressTrack.setAttribute("aria-valuenow","100");
  progressBar.style.width="100%";
  if(progressValue)progressValue.textContent="100%";
  if(summaryCount)summaryCount.textContent=seen.toLocaleString("pt-BR")+" analisados";
  if(progressLabel)progressLabel.textContent=last.status==="limited"?"Limite da extração atingido":"Extração concluída";
  if(progressDetail)progressDetail.textContent=seen.toLocaleString("pt-BR")+" modelos analisados · "+(Number(progress.inserted)||0).toLocaleString("pt-BR")+" novos · "+(Number(progress.updated)||0).toLocaleString("pt-BR")+" atualizados.";
 }else{
  const percent=limit>0?Math.min(99,Math.max(0,Math.floor(seen/limit*100))):0;
  progressTrack.classList.remove("is-complete");
  progressBar.style.width=limit>0?percent+"%":"0%";
  if(limit>0)progressTrack.setAttribute("aria-valuenow",String(percent));else progressTrack.removeAttribute("aria-valuenow");
  if(progressValue)progressValue.textContent=limit>0?percent+"%":"Interrompida";
  if(summaryCount)summaryCount.textContent="Extração interrompida · "+seen.toLocaleString("pt-BR")+" analisados";
  if(progressLabel)progressLabel.textContent="Extração não concluída";
  if(progressDetail)progressDetail.textContent=seen.toLocaleString("pt-BR")+" modelos analisados antes da interrupção · o checkpoint foi preservado quando aplicável.";
 }
}
function setScanBusy(busy){
 scanButton.disabled=busy;
 scanButton.textContent=busy?"Coleta em andamento…":"Atualizar catálogo";
}
async function request(path,options={}){
const response=await fetch(base+path,{mode:"cors",credentials:"omit",cache:"no-store",targetAddressSpace:"loopback",...options,
headers:{...headers,...(options.headers||{})}});
let data={};try{data=await response.json();}catch{}
if(!response.ok)throw new Error(data.error||("HTTP "+response.status));
return data;
}
function formatGb(value,estimated=false){const number=Number(value);return Number.isFinite(number)&&number>0?(estimated?"~":"")+number.toFixed(1)+" GiB":"Não informado";}
function renderItems(items,append=false){
 if(!append)list.replaceChildren();
 if(!items.length&&!append){const empty=document.createElement("div");empty.className="empty-state";empty.textContent="Nenhum modelo encontrado. Inicie uma atualização do catálogo ou altere os filtros.";list.appendChild(empty);}
 for(const item of items){
  const brand=String(item.provider_brand||"").toLowerCase(),req=item.requirements||{};
  const ram=Number(item.ram_min_gb)||0,vram=Number(item.vram_min_gb)||Number(item.gpu_min_vram_gb)||0;
  const fitRequirements={ramGb:ram,vramGb:vram,cpuFallback:req.cpu_fallback===true,minCpuThreads:Number(item.cpu_min_cores)||undefined,backendUnverified:req.backend_unverified===true,amdBackendUnverified:req.amd_backend_unverified===true};
  const fit=compatibility&&hardwareProfile&&hardwareProfile.detected&&ram>0
   ?compatibility.evaluateModelFit(fitRequirements,hardwareProfile)
   :{fit:"unknown",label:"Não verificado",reason:ram>0?"Requisitos estimados disponíveis; conecte o IAlocal Agent para comparar com o hardware deste computador.":"O catálogo ainda não conseguiu estimar os requisitos de memória deste registro.",executionMode:"unknown"};
  const guidance=getModelCompatibilityGuidance(fit,fitRequirements,item.requirement_confidence||"unknown");
  const layout=createStoreModelCard({
   name:item.name||item.source_model_id,brand,extraClass:"universal-model-card",
   subtitle:[item.developer||item.namespace||"Desenvolvedor não informado",item.category||"Modelo"].filter(Boolean).join(" · "),
   fit:fit.fit,
   ramValue:formatStoreCardMemory(ram,item.requirement_confidence==="estimated"),
   vramValue:formatStoreCardMemory(vram,item.requirement_confidence==="estimated"),
   statusLabel:guidance.statusLabel,
   statusTitle:storeCardStatusTitle(guidance,getModelRuntimeGuidance("universal",item)),
   detailsHref:"model.html?kind=universal&id="+encodeURIComponent(item.source_model_id||"")+"&source="+encodeURIComponent(item.source_id||"")
  });
  const download=document.createElement("a");download.className="model-store-install";
  download.textContent="Baixar modelo";download.target="_blank";download.rel="noopener noreferrer";
  try{
   const url=new URL(item.direct_download_url||"");
   if(url.protocol==="https:"&&url.hostname==="huggingface.co"&&url.pathname.includes("/resolve/"))download.href=url.href;
   else throw Error();
  }catch{
   download.removeAttribute("href");download.setAttribute("aria-disabled","true");
   download.title="Download direto indisponível para este registro.";
  }
  layout.actions.insertBefore(download,layout.details);
  list.appendChild(layout.card);
 }
}
async function load(append=false){
if(loading)return;
loading=true;const sequence=++requestSequence;
if(!append)offset=0;
const params=new URLSearchParams({limit:String(pageSize),offset:String(offset)});
if(search?.value.trim())params.set("q",search.value.trim());
if(category?.value)params.set("category",category.value);
try{
const data=await request("/models?"+params.toString());
if(sequence!==requestSequence)return;
total=Number(data.total)||0;
renderItems(data.items||[],append);
offset+=Array.isArray(data.items)?data.items.length:0;
count.textContent=total.toLocaleString("pt-BR")+" modelos no catálogo · exibindo "+offset.toLocaleString("pt-BR");
if(summaryCount&&!scanPolling)summaryCount.textContent=total.toLocaleString("pt-BR")+" modelos catalogados";
more.hidden=offset>=total;
}catch(error){setStatus("Não foi possível consultar o catálogo local. Verifique se o IAlocal Agent está atualizado: "+(error.message||"erro de conexão"),"warn");}
finally{loading=false;}
}
async function refreshStatus(){
 try{
  const data=await request("/status");
  const sourceSummary=(data.sources||[]).map(source=>source.name+": "+(source.scan_complete?"concluído":"pendente")).join(" · ");
  const job=data.active_job;
  renderScanProgress(data);
  if(job)setStatus("Extração em andamento. Os registros analisados são gravados no SQLite em lotes. "+sourceSummary);
  else if(data.last_job?.status==="partial")setStatus("Última extração parcial. O checkpoint foi preservado e pode ser retomado. "+sourceSummary,"warn");
  else setStatus((Number(data.models)||0).toLocaleString("pt-BR")+" modelos catalogados · "+sourceSummary);
  return data;
 }catch(error){
  setStatus("Catálogo local indisponível. Atualize o IAlocal Agent para a versão 0.24.0. "+(error.message||""),"warn");
  return null;
 }
}
async function monitorScan(initial){
 let current=initial,statusFailures=0;
 while(current?.active_job){
  await new Promise(resolve=>window.setTimeout(resolve,1800));
  current=await refreshStatus();
  if(!current){statusFailures++;if(statusFailures>=4)break;continue;}
  statusFailures=0;
 }
 if(current){
  await load(false);
  if(current.last_job?.status==="partial")setStatus("Extração interrompida parcialmente. O checkpoint foi preservado para retomada.","warn");
  else if(current.last_job?.status==="limited")setStatus("Limite atingido. "+(current.models||0).toLocaleString("pt-BR")+" modelos catalogados nesta execução; os checkpoints permitem continuar depois.","success");
  else if(current.last_job?.status==="completed")setStatus("Extração concluída. "+(current.models||0).toLocaleString("pt-BR")+" modelos catalogados.","success");
 }
}
async function startScan(){
 if(scanPolling)return;
 const maxRecords=Number(limitInput?.value);
 if(!Number.isSafeInteger(maxRecords)||maxRecords<1||maxRecords>1000000){
  setStatus("Informe um limite entre 1 e 1.000.000 de modelos.","error");
  limitInput?.focus();
  return;
 }
 scanPolling=true;
 setScanBusy(true);
 progressWasShown=true;
 renderScanProgress({active_job:{status:"queued",max_records:maxRecords,progress:{records_seen:0}}});
 try{
  const started=await request("/scan",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({sources:["huggingface"],max_records:maxRecords})});
  if(started.already_running)setStatus("Já existe uma extração em andamento. Acompanhando a execução.");
  else setStatus("Extração iniciada. O catálogo anterior foi removido e será substituído pelos resultados desta coleta; os pesos dos modelos não serão baixados.");
  const current=await refreshStatus();
  if(current?.active_job)await monitorScan(current);
 }catch(error){
  if(progressPanel)progressPanel.hidden=true;
  progressWasShown=false;
  setStatus("Não foi possível iniciar a extração: "+(error.message||"erro desconhecido"),"error");
 }finally{
  scanPolling=false;
  setScanBusy(false);
 }
}
search?.addEventListener("input",()=>{window.clearTimeout(search._catalogTimer);search._catalogTimer=window.setTimeout(()=>load(false),250);});
category?.addEventListener("change",()=>load(false));
more?.addEventListener("click",()=>load(true));
scanButton.addEventListener("click",startScan);
refreshStatus().then(async data=>{
 if(data?.active_job&&universalAccordion)universalAccordion.open=true;
 await load(false);
 if(data?.active_job&&!scanPolling){
  scanPolling=true;
  setScanBusy(true);
  monitorScan(data).catch(error=>setStatus("Falha ao acompanhar a extração: "+(error.message||"erro desconhecido"),"warn"))
   .finally(()=>{scanPolling=false;setScanBusy(false);});
 }
});
}
function sortMediaModelsByCompatibility(models,hardware,evaluateModelFit){
const priority={green:0,yellow:1,red:2,unknown:3};
return (Array.isArray(models)?models:[]).map((item,index)=>({
item,result:evaluateModelFit(item.requirements||{},hardware)||{fit:"unknown"},index
})).sort((a,b)=>{
const rankA=Object.prototype.hasOwnProperty.call(priority,a.result.fit)?priority[a.result.fit]:priority.unknown;
const rankB=Object.prototype.hasOwnProperty.call(priority,b.result.fit)?priority[b.result.fit]:priority.unknown;
return rankA-rankB||a.index-b.index;
});
}

function mediaDownloadProgressModel(data={}){
 const status=String(data.status||"running");
 const number=value=>value===null||value===undefined||value===""?NaN:Number(value);
 if(status==="running"){
  const total=Math.max(0,number(data.total_bytes)||0);
  const done=Math.max(0,number(data.downloaded_bytes)||0);
  const schema=number(data.progress_schema_version)||0;
  // Pre-0.25.5 Agents estimated progress by rescanning directories. Do not
  // display those estimates as network transfer percentages.
  const raw=number(data.download_progress??(schema>=2?data.progress:undefined));
  const indeterminate=Boolean(data.progress_indeterminate)||schema<2||!Number.isFinite(raw);
  const percent=indeterminate?null:Math.max(0,Math.min(99.9,raw));
  return {visible:true,indeterminate,percent,done,total,stage:"download"};
 }
 if(status==="preparing"){
  const stage=number(data.stage_progress);
  const indeterminate=Boolean(data.progress_indeterminate)||!Number.isFinite(stage);
  return {
   visible:true,indeterminate,
   percent:indeterminate?null:Math.max(0,Math.min(99.9,stage)),
   done:0,total:0,stage:String(data.stage||"runtime")
  };
 }
 // Download is already complete in terminal and downloaded_unprepared states.
 // Preparation lifecycle weights must never masquerade as transfer percentages.
 return {visible:false,indeterminate:false,percent:null,done:0,total:0,stage:"terminal"};
}

function getMediaCatalogInstallPresentation(category,modelId,state,inventoryLoaded,inventoryError=false){
 if(category!=="tts")return {label:"Baixar modelo",disabled:false,action:"download"};
 if(!modelId)return {label:"Download indisponível",disabled:true,action:"none"};
 if(inventoryError)return {label:"Agent indisponível",disabled:true,action:"none"};
 if(!inventoryLoaded)return {label:"Verificando instalação…",disabled:true,action:"none"};
 if(!state)return {label:"Baixar modelo",disabled:false,action:"download"};
 const status=String(state.status||"").toLowerCase();
 if(state.ready||status==="ready")return {label:"Pronto para usar",disabled:true,action:"none"};
 if(status==="running")return {label:"Baixando…",disabled:true,action:"none"};
 if(status==="preparing")return {label:"Preparando…",disabled:true,action:"none"};
 if(["downloaded","completed","downloaded_unprepared"].includes(status)){
  if(state.can_prepare===false)return {label:"Baixado · runtime pendente",disabled:true,action:"none"};
  return {label:"Preparar modelo",disabled:false,action:"prepare"};
 }
 if(status==="failed")return {label:"Tentar novamente",disabled:false,action:"download"};
 if(["interrupted","cancelled","uninstalled"].includes(status))return {label:"Retomar download",disabled:false,action:"download"};
 return {label:"Baixar modelo",disabled:false,action:"download"};
}

function setupMediaModelCatalog(){
const search=$("mediaModelSearch"),targets={tts:$("ttsModelList"),image:$("imageModelList"),vision:$("visionModelList")};
const tokenInput=$("mediaDownloadToken"),notice=$("mediaDownloadNotice"),jobsRoot=$("mediaDownloadJobs"),historyRoot=$("mediaDownloadHistory"),historyDetails=$("mediaDownloadHistoryDetails"),historySummary=$("mediaDownloadHistorySummary"),installedRoot=$("mediaInstalledModels"),hardwareSummary=$("mediaHardwareProfile"),downloadsAccordion=$("mediaDownloadsAccordion"),downloadsSummaryCount=$("mediaDownloadSummaryCount");
const compatibility=window.IAlocalMediaCompatibility;
if(!targets.tts||!targets.image||!targets.vision||!compatibility)return;
const liveJobs=new Map();
const latestJobStates=new Map();
const installedMediaModels=new Map();
let installedInventoryLoaded=false;
let installedInventoryError=false;
function applyCatalogInstallState(modelId,payload){
 if(!modelId||!payload)return;
 const previous=installedMediaModels.get(modelId);
 const next={...(previous||{}),...payload,model_id:modelId,category:"tts"};
 const changed=!previous||previous.status!==next.status||previous.ready!==next.ready||previous.can_prepare!==next.can_prepare;
 installedMediaModels.set(modelId,next);
 latestJobStates.set("tts::"+modelId,next);
 if(changed)render();
}
let hardwareProfile=compatibility.normalizeHardware(null);
let hardwareState="Aguardando leitura do hardware local";
let hardwareUpdatedAt="";
let historyCount=0;
let attentionCount=0;
const pollingJobs=new Set();
function updateHardwareSummary(state){
 hardwareProfile=state&&state.profile?state.profile:compatibility.normalizeHardware(null);
 hardwareUpdatedAt=state&&state.updatedAt||"";
 hardwareState=state&&state.message||"Hardware não verificado";
 if(hardwareSummary){
  hardwareSummary.textContent=state&&state.available
   ?"Hardware ao vivo · "+compatibility.describeHardware(hardwareProfile)+" · "+new Date(hardwareUpdatedAt).toLocaleTimeString("pt-BR")+" · atualização automática a cada 5 s. Compatibilidade estimada; inferência não testada."
   :hardwareState+" · conecte ou inicie o IAlocal Agent; sem dados atuais, a compatibilidade permanece não verificada.";
 }
 render();
}
compatibility.subscribeHardware(updateHardwareSummary);
compatibility.startHardwareMonitor();
const downloadUrl="http://127.0.0.1:47653/v1/models/media/download";
const jobsUrl="http://127.0.0.1:47653/v1/models/media/downloads";
const cancelUrl="http://127.0.0.1:47653/v1/models/media/cancel";
const installedUrl="http://127.0.0.1:47653/v1/models/media/installed";
const prepareUrl="http://127.0.0.1:47653/v1/models/media/prepare";
const uninstallUrl="http://127.0.0.1:47653/v1/models/media/uninstall";
function updateDownloadSummary(){
 if(!downloadsSummaryCount)return;
 const jobs=Array.from(liveJobs.values());
 const active=jobs.filter(view=>view.state==="running"||view.state==="preparing").length;
 const pieces=[];
 if(active)pieces.push(active+" em andamento");
 if(attentionCount)pieces.push(attentionCount+" requer(em) atenção");
 if(!pieces.length&&historyCount)pieces.push("Sem downloads ativos · "+historyCount+" no histórico");
 downloadsSummaryCount.textContent=pieces.join(" · ")||"Sem downloads ativos";
}
function setDownloadNotice(message,kind=""){if(!notice)return;notice.textContent=message||"";notice.className="page-status"+(kind?" "+kind:"");}
function errorMessage(code){
 const messages={
 media_downloader_not_installed:"Atualize o IAlocal Agent pelo instalador curl para preparar o ambiente isolado de download.",
 huggingface_auth_required:"Acesso negado pelo Hugging Face. Aceite os termos do modelo e informe um token hf_ válido.",
 huggingface_repo_not_found:"O repositório Hugging Face não foi encontrado ou não está acessível.",
 huggingface_connection_failed:"Não foi possível conectar ao Hugging Face. Verifique a rede e tente novamente.",
 huggingface_metadata_incomplete:"O Hugging Face não forneceu metadados de integridade suficientes; download automático bloqueado.",
 huggingface_inspection_failed:"Falha ao consultar os metadados oficiais do modelo.",
 media_downloader_dependency_missing:"O ambiente isolado de download está sem uma dependência necessária. Atualize o Agent pelo instalador local.",
 media_model_size_out_of_policy:"O tamanho informado excede o limite de segurança de 100 GB.",
 media_download_artifacts_incomplete:"A transferência terminou, mas nem todos os arquivos esperados foram validados. Os parciais foram preservados para inspeção ou retomada.",
 media_download_storage_unsafe:"O destino ou um diretório do download contém um link simbólico ou caminho não seguro. Nenhum arquivo novo foi gravado.",
 media_download_concurrency_limit:"Já existem dois downloads em andamento. Aguarde um terminar antes de iniciar outro.",
 media_download_start_failed:"Não foi possível iniciar o processo de download.",
 insufficient_disk_space:"Espaço livre insuficiente no volume de armazenamento de modelos.",
 invalid_huggingface_token:"O token informado não tem o formato esperado.",
 media_model_not_supported:"Este item ainda não tem download automático validado."
 };
 return messages[code]||("Falha no download: "+String(code||"erro desconhecido"));
}
function terminalStatus(status){return ["completed","ready","failed","interrupted","cancelled","downloaded_unprepared","downloaded","uninstalled"].includes(status);}
function createJobView(data,itemName="",button=null){
 if(!jobsRoot||!data.job_id)return null;
 let view=liveJobs.get(data.job_id);
 if(view){if(button)view.button=button;return view;}
 const center=$("storeDownloadCenter");if(center)center.hidden=false;
 const card=document.createElement("article");card.className="media-download-job";card.dataset.jobId=data.job_id;
 const header=document.createElement("div");header.className="media-download-job-head";
 const title=document.createElement("strong");title.textContent=itemName||data.model||data.model_id||"Modelo";
 const status=document.createElement("span");status.className="media-download-job-status";
 header.append(title,status);
 const track=document.createElement("div");track.className="model-pull-track media-download-track";track.hidden=true;
 track.setAttribute("role","progressbar");track.setAttribute("aria-label","Progresso da transferência");
 track.setAttribute("aria-valuemin","0");track.setAttribute("aria-valuemax","100");
 const bar=document.createElement("span");track.appendChild(bar);
 const detail=document.createElement("p");detail.className="media-download-job-detail";
 const path=document.createElement("code");path.className="media-download-job-path";
 const cancel=document.createElement("button");cancel.type="button";cancel.className="chat-refresh media-download-cancel";cancel.textContent="Cancelar";
 const prepare=document.createElement("button");prepare.type="button";prepare.className="chat-refresh media-download-cancel";prepare.textContent="Preparar novamente";prepare.hidden=true;
 const uninstall=document.createElement("button");uninstall.type="button";uninstall.className="chat-refresh media-download-cancel";uninstall.textContent="Desinstalar";uninstall.hidden=true;
 const actions=document.createElement("div");actions.className="media-download-job-actions";actions.append(path,cancel,prepare,uninstall);
 card.append(header,track,detail,actions);jobsRoot.prepend(card);
 view={card,status,track,bar,detail,path,cancel,prepare,uninstall,button,itemName,modelId:data.model_id,category:data.category,state:"running"};liveJobs.set(data.job_id,view);
 prepare.addEventListener("click",()=>prepareVoiceModel(data.model_id,view));
 uninstall.addEventListener("click",()=>uninstallVoiceModel(data.model_id,view));
 cancel.addEventListener("click",async()=>{
  cancel.disabled=true;cancel.textContent="Cancelando…";
  try{
   const response=await fetch(cancelUrl,{method:"POST",mode:"cors",credentials:"omit",cache:"no-store",headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},targetAddressSpace:"loopback",body:JSON.stringify({job_id:data.job_id})});
   const result=await response.json();if(!response.ok)throw new Error(result.error||("HTTP "+response.status));
   updateJobView(view,result);
   await refreshDownloadCenter();
   setDownloadNotice(result.status==="cancelled"?"Download cancelado. Os arquivos parciais foram preservados para retomada.":"A tarefa terminou antes do cancelamento; o estado real foi mantido.",result.status==="cancelled"?"warn":"success");
  }catch(error){detail.textContent=error.message||"Falha ao cancelar o download.";}
  finally{cancel.disabled=false;cancel.textContent="Cancelar";}
 });
 return view;
}
function updateJobView(view,data){
 const center=$("storeDownloadCenter");if(center)center.hidden=false;
 const state=data.status||"running";
 if(data.category&&data.model_id)latestJobStates.set(data.category+"::"+data.model_id,data);
 if(data.category==="tts"&&data.model_id)applyCatalogInstallState(data.model_id,data);
 view.state=state;
 view.card.dataset.status=state;
 const labels={running:"Baixando",preparing:data.stage_label||"Preparando runtime",ready:"Pronto para usar",downloaded_unprepared:"Baixado · não ativado",completed:"Download concluído",failed:"Falha no download",interrupted:"Download interrompido",cancelled:"Download cancelado",downloaded:"Já baixado",uninstalled:"Desinstalado"};
 view.status.textContent=labels[state]||state;
 view.status.className="media-download-job-status "+(["ready","completed","downloaded"].includes(state)?"success":["failed","interrupted"].includes(state)?"error":state==="cancelled"?"cancelled":"");
 const progress=mediaDownloadProgressModel(data);
 view.track.hidden=!progress.visible;
 view.bar.style.width=!progress.visible||progress.indeterminate?"":(progress.percent||0)+"%";
 view.bar.classList.toggle("is-indeterminate",progress.visible&&progress.indeterminate);
 if(progress.visible){
  if(progress.indeterminate){
   view.track.removeAttribute("aria-valuenow");
   view.track.setAttribute("aria-valuetext",state==="preparing"?"Etapa de preparação em execução":"Aguardando dados reais da transferência");
  }else{
   view.track.setAttribute("aria-valuenow",String(Math.round(progress.percent||0)));
   view.track.setAttribute("aria-valuetext",progress.percent.toFixed(1)+" por cento");
  }
 }else{
  view.track.removeAttribute("aria-valuenow");
  view.track.removeAttribute("aria-valuetext");
 }
 if(state==="running"){
  const bytesText=progress.done>0?(progress.total>0?formatBytes(progress.done)+" / "+formatBytes(progress.total):formatBytes(progress.done)+" recebidos"):"";
  const sourceLabel=data.stage_message?" · "+data.stage_message:"";
  view.detail.textContent=progress.indeterminate
   ?"Aguardando o primeiro evento de progresso do mecanismo de download."+(bytesText?" · "+bytesText:"")+sourceLabel
   :progress.total>0
    ?bytesText+" · "+(progress.percent||0).toFixed(1)+"%"+sourceLabel
    :(progress.percent||0).toFixed(1)+"% confirmado"+sourceLabel;
 }else if(state==="preparing"){
  const stageLabel=data.stage_label||"Preparando runtime";
  const stageMessage=data.stage_message||"";
  view.detail.textContent=stageLabel+(progress.indeterminate?" · etapa em execução":" · "+(progress.percent||0).toFixed(1)+"%")+(stageMessage?" · "+stageMessage:"");
 }else if(state==="ready"){
  const runtime=data.runtime||{};
  const benchmark=runtime.benchmark||data.benchmark||{};
  const speed=runtime.optimization?.benchmark?.speedup_percent??benchmark.candidate_speedup_percent;
  view.detail.textContent="Download e preparação concluídos. Runtime "+(runtime.engine||"local")+" · backend "+(runtime.backend||"não informado")+(Number.isFinite(Number(speed))?" · ganho medido "+Number(speed).toFixed(1)+"%":"")+". Ativação confirmada.";
 }else if(state==="downloaded_unprepared"){
  view.detail.textContent="Transferência concluída. A preparação não foi concluída; os pesos foram preservados e continuam inativos. "+(data.stage_message||data.preparation_reason||"Você pode tentar preparar novamente.");
 }else if(state==="completed"||state==="downloaded"){
  view.detail.textContent="Transferência concluída. Os pesos estão preservados no armazenamento local; ainda não foram ativados por um executor.";
 }else if(state==="cancelled"){
  view.detail.textContent="Transferência cancelada. "+(Number(data.downloaded_bytes)>0?formatBytes(data.downloaded_bytes)+" preservados para retomada.":"Nenhum byte confirmado.") ;
 }else if(state==="interrupted"){
  view.detail.textContent="O processo de transferência terminou inesperadamente. "+(Number(data.downloaded_bytes)>0?formatBytes(data.downloaded_bytes)+" parciais preservados para retomada.":"Verifique a conexão e tente novamente.");
 }else if(state==="failed"){
  view.detail.textContent=errorMessage(data.error)+(Number(data.downloaded_bytes)>0?" · "+formatBytes(data.downloaded_bytes)+" parciais preservados.":"");
 }else{
  view.detail.textContent=labels[state]||state;
 }
 view.path.textContent=data.target||data.path||"";
 view.cancel.hidden=!(state==="running"||state==="preparing");
 view.cancel.disabled=false;view.cancel.textContent="Cancelar";
 view.prepare.hidden=!(state==="downloaded_unprepared"&&data.can_prepare!==false);
 view.uninstall.hidden=!(data.category==="tts"&&["ready","downloaded_unprepared","downloaded"].includes(state));
 if(view.button){
  const retry=["failed","interrupted","cancelled"].includes(state);
  view.button.disabled=!retry;
  view.button.textContent=retry?(state==="cancelled"||state==="interrupted"?"Retomar download":"Tentar novamente"):
   state==="running"?"Baixando…":state==="preparing"?"Preparando…":
   state==="ready"?"Pronto":state==="completed"||state==="downloaded"?"Baixado":
   state==="downloaded_unprepared"?"Baixado · não ativado":"Download indisponível";
 }
 updateDownloadSummary();
}
function renderDownloadHistory(items){
 if(!historyRoot||!historyDetails)return;
 historyRoot.replaceChildren();
 const records=Array.isArray(items)?items:[];
 historyCount=records.length;
 historyDetails.hidden=!records.length;
 if(historySummary)historySummary.textContent="Histórico recente · "+records.length;
 records.forEach(job=>{
  const row=document.createElement("div");row.className="media-download-history-row state-"+String(job.status||"unknown");
  const copy=document.createElement("div");copy.className="media-download-history-copy";
  const title=document.createElement("strong");title.textContent=job.model||job.model_id||"Modelo";
  const status=document.createElement("span");status.textContent=({
   completed:"Download concluído · aguardando executor",
   ready:"Pronto para usar",
   downloaded:"Já baixado",
   uninstalled:"Desinstalado",
   failed:"Falha",
   interrupted:"Interrompido",
   cancelled:"Cancelado"
  })[job.status]||job.status||"Estado desconhecido";
  const detail=document.createElement("small");
  if(job.status==="cancelled")detail.textContent="Parcial preservado · "+formatBytes(job.downloaded_bytes||0);
  else if(job.status==="failed"||job.status==="interrupted")detail.textContent=errorMessage(job.error);
  else detail.textContent=job.updated_at?new Date(job.updated_at).toLocaleString("pt-BR"):"";
  copy.append(title,status,detail);
  const path=document.createElement("code");path.textContent=job.target||"";
  row.append(copy,path);historyRoot.append(row);
 });
 updateDownloadSummary();
}
async function refreshDownloadCenter(){
 const response=await fetch(jobsUrl,{method:"GET",mode:"cors",credentials:"omit",cache:"no-store",headers:{"X-IAlocal-Client":"web-v1"},targetAddressSpace:"loopback"});
 const result=await response.json();
 if(!response.ok)throw new Error(result.error||("HTTP "+response.status));
 const jobs=Array.isArray(result.jobs)?result.jobs:[];
 const attention=Array.isArray(result.attention)?result.attention:[];
 const history=Array.isArray(result.history)?result.history:[];
 latestJobStates.clear();
 for(const job of [...history,...attention,...jobs]){
  if(job.category&&job.model_id)latestJobStates.set(job.category+"::"+job.model_id,job);
 }
 const visible=new Set();
 for(const job of [...jobs,...attention]){
  if(!job.job_id)continue;
  visible.add(job.job_id);
  const view=createJobView(job,job.model||job.model_id,null);
  if(view)updateJobView(view,job);
 }
 for(const [jobId,view] of liveJobs){
  if(!visible.has(jobId)){view.card.remove();liveJobs.delete(jobId);}
 }
 attentionCount=attention.length;
 renderDownloadHistory(history);
 for(const job of jobs){
  const view=liveJobs.get(job.job_id);
  if(view)pollJob(job,view);
 }
 updateDownloadSummary();
 render();
 return result;
}
window.addEventListener("ialocal:download-history-cleared",()=>{
 void refreshDownloadCenter().then(()=>loadInstalledModels()).catch(()=>{});
});
function sleep(ms){return new Promise(resolve=>setTimeout(resolve,ms));}
async function pollJob(job,view){
 if(!job.job_id||pollingJobs.has(job.job_id))return;
 pollingJobs.add(job.job_id);
 let current=job,retryDelay=1800,failedPolls=0;
 try{
  while(!terminalStatus(current.status||"running")){
   await sleep(retryDelay);
   try{
    const response=await fetch(jobsUrl+"/"+encodeURIComponent(current.job_id),{method:"GET",mode:"cors",credentials:"omit",cache:"no-store",headers:{"X-IAlocal-Client":"web-v1"},targetAddressSpace:"loopback"});
    const data=await response.json();
    if(!response.ok){
     const error=new Error(data.error||("HTTP "+response.status));
     error.fatal=response.status===404||response.status===403;
     throw error;
    }
    current=data;failedPolls=0;retryDelay=1800;updateJobView(view,data);
   }catch(error){
    if(error.fatal){
     current={...current,status:"interrupted",error:"media_download_not_found"};
     updateJobView(view,current);
     setDownloadNotice("O Agent não encontrou o registro desta tarefa. Atualize o inventário antes de tentar novamente.","warn");
     break;
    }
    failedPolls++;
    const backoff=Math.min(8000,1800*Math.pow(2,Math.min(failedPolls-1,2)));
    retryDelay=backoff;
    view.detail.textContent="Sem atualização no momento. Tentando reconectar; o Agent mantém o estado local do download. ("+String(error.message||"falha de conexão")+")";
   }
  }
  if(current.status==="ready"){
   setDownloadNotice((view.itemName||current.model)+" pronto para usar. Download, preparação e ativação confirmados.","success");
   await loadInstalledModels();
  }else if(current.status==="downloaded_unprepared"){
   setDownloadNotice(current.stage_message||"O download foi concluído, mas a preparação não terminou. Os pesos foram preservados e não foram ativados.","warn");
   await loadInstalledModels();
  }else if(current.status==="completed"){
   setDownloadNotice("Download concluído. O modelo foi preservado no staging; ainda não foi ativado por um executor.","success");
  }else if(current.status==="failed"||current.status==="interrupted"){
   setDownloadNotice(errorMessage(current.error)+" O conteúdo parcial foi preservado.","warn");
  }else if(current.status==="cancelled"){
   setDownloadNotice("Download cancelado. Os arquivos parciais foram preservados para retomada.","warn");
  }
  await refreshDownloadCenter();
 }finally{
  pollingJobs.delete(job.job_id);
 }
}
function createSmallStatusButton(label,handler){
 const button=document.createElement("button");button.type="button";button.className="chat-refresh media-installed-action";button.textContent=label;button.addEventListener("click",handler);return button;
}
async function prepareVoiceModel(modelId,view=null){
 if(!modelId)return;
 setDownloadNotice("Verificando os arquivos e iniciando a preparação do runtime…");
 try{
  const response=await fetch(prepareUrl,{method:"POST",mode:"cors",credentials:"omit",cache:"no-store",headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},targetAddressSpace:"loopback",body:JSON.stringify({model_id:modelId})});
  const data=await response.json();if(!response.ok)throw new Error(data.error||("HTTP "+response.status));
  applyCatalogInstallState(modelId,{...data,category:"tts"});
  if(data.already_ready){setDownloadNotice("Este runtime já está preparado e ativo.","success");await loadInstalledModels();return;}
  const jobView=view||createJobView(data,data.model||modelId,null);
  if(jobView){updateJobView(jobView,data);if(!terminalStatus(data.status))await pollJob(data,jobView);}
  await loadInstalledModels();
 }catch(error){setDownloadNotice(error.message||"Não foi possível preparar o runtime.","warn");}
}
async function uninstallVoiceModel(modelId,view=null){
 if(!modelId)return;
 if(!window.confirm("Desinstalar os pesos e os arquivos próprios deste modelo? Caches compartilhados serão preservados."))return;
 try{
  const response=await fetch(uninstallUrl,{method:"POST",mode:"cors",credentials:"omit",cache:"no-store",headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},targetAddressSpace:"loopback",body:JSON.stringify({category:"tts",model_id:modelId})});
  const data=await response.json();if(!response.ok)throw new Error(data.error||("HTTP "+response.status));
  if(view){view.card.remove();liveJobs.delete(view.card.dataset.jobId);updateDownloadSummary();}
  setDownloadNotice("Modelo desinstalado. "+(data.removed_runtime?"Runtime exclusivo removido. ":"Runtime compartilhado preservado. ")+"Caches compartilhados mantidos.","success");
  await loadInstalledModels();
  await refreshDownloadCenter();
 }catch(error){setDownloadNotice(error.message||"Não foi possível desinstalar o modelo.","warn");}
}
async function loadInstalledModels(){
 if(!installedRoot)return [];
 try{
  const response=await fetch(installedUrl,{method:"GET",mode:"cors",credentials:"omit",cache:"no-store",headers:{"X-IAlocal-Client":"web-v1"},targetAddressSpace:"loopback"});
  if(!response.ok)throw new Error("Agent indisponível");
  const data=await response.json();
  const items=Array.isArray(data.items)?data.items:[];
  const jobs=Array.isArray(data.jobs)?data.jobs:[];
  const attention=Array.isArray(data.attention)?data.attention:[];
  const history=Array.isArray(data.history)?data.history:[];
  const installedById=new Map();
  for(const item of items){if(item&&item.model_id)installedById.set(item.model_id,item);}
  const latestById=new Map();
  // Server history is newest-first. Reverse it so later writes select the newest
  // terminal attempt; attention and active jobs always take precedence.
  for(const job of [...history.slice().reverse(),...attention,...jobs]){
   if(!job||job.category!=="tts"||!job.model_id)continue;
   latestById.set(job.model_id,job);
  }
  const next=new Map(installedById);
  for(const [modelId,job] of latestById){
   if(!next.has(modelId)||["running","preparing"].includes(job.status))next.set(modelId,job);
  }
  installedMediaModels.clear();
  for(const key of Array.from(latestJobStates.keys()))if(key.startsWith("tts::"))latestJobStates.delete(key);
  for(const [modelId,item] of next){
   installedMediaModels.set(modelId,item);
   latestJobStates.set("tts::"+modelId,item);
  }
  installedInventoryLoaded=true;installedInventoryError=false;
  installedRoot.replaceChildren();
  if(!items.length){
   const pending=Array.from(next.values()).some(item=>["running","preparing"].includes(item.status));
   const retryable=Array.from(next.values()).some(item=>["failed","interrupted","cancelled","uninstalled"].includes(item.status));
   const empty=document.createElement("p");empty.className="media-installed-empty";
   empty.textContent=pending
    ?"Nenhum modelo TTS concluído ainda. A instalação está em andamento abaixo."
    :retryable
     ?"Nenhum modelo TTS instalado. Há tentativas anteriores disponíveis para retomada no histórico."
     :"Nenhum modelo TTS especializado foi instalado ainda.";
   installedRoot.appendChild(empty);
  }else{
   for(const item of items){
    const card=document.createElement("article");card.className="media-installed-item";
    const copy=document.createElement("div");copy.className="media-installed-copy";
    const title=document.createElement("strong");title.textContent=item.name||item.model_id;
    const detail=document.createElement("p");detail.className="media-installed-detail";
    const statusLabels={ready:"Pronto e ativo",downloaded_unprepared:"Baixado · não ativado",downloaded:"Baixado · aguardando preparação",preparing:"Preparando"};
    const status=document.createElement("span");status.className="media-installed-state "+(item.ready?"success":"");status.textContent=statusLabels[item.status]||item.status;
    const optimization=item.optimization||{},benchmark=optimization.benchmark||item.benchmark||{};
    const speed=benchmark.speedup_percent??benchmark.candidate_speedup_percent;
    detail.textContent=[item.backend?"Backend "+item.backend:"",optimization.applied?"Otimização aprovada":optimization.reason==="measured_gain_below_promotion_threshold"?"Mantido original (ganho abaixo do limite)":"",Number.isFinite(Number(speed))?"ganho medido "+Number(speed).toFixed(1)+"%":"",item.preparation_reason||""].filter(Boolean).join(" · ")||"Estado consultado no Agent local.";
    copy.append(title,status,detail);
    const actions=document.createElement("div");actions.className="media-installed-actions";
    if(item.can_prepare){actions.append(createSmallStatusButton("Preparar novamente",()=>prepareVoiceModel(item.model_id)));}
    actions.append(createSmallStatusButton("Desinstalar",()=>uninstallVoiceModel(item.model_id)));
    card.append(copy,actions);installedRoot.appendChild(card);
   }
  }
  // Retryable attempts are visible in the same installed-model area; the
  // persistent global history remains available in the download dock below.
  for(const item of next.values()){
   if(["failed","interrupted","cancelled","uninstalled"].includes(item.status)&&!items.some(installed=>installed.model_id===item.model_id)){
    const card=document.createElement("article");card.className="media-installed-item";
    const copy=document.createElement("div");copy.className="media-installed-copy";
    const title=document.createElement("strong");title.textContent=item.name||item.model_id;
    const status=document.createElement("span");status.className="media-installed-state";status.textContent=({failed:"Falha no download",interrupted:"Download interrompido",cancelled:"Download cancelado",uninstalled:"Modelo removido"})[item.status];
    const detail=document.createElement("p");detail.className="media-installed-detail";
    detail.textContent=item.status==="uninstalled"?"Os arquivos do modelo não estão mais presentes. Uma nova instalação pode ser iniciada.":item.error||"A tentativa anterior pode ser retomada.";
    copy.append(title,status,detail);
    const actions=document.createElement("div");actions.className="media-installed-actions";
    const retry=createSmallStatusButton("Retomar download",()=>{
     const catalogItem=MEDIA_MODEL_CATALOG.tts.find(candidate=>candidate.downloadId===item.model_id);
     if(catalogItem)startDownload(catalogItem,"tts",retry);
    });
    actions.append(retry);card.append(copy,actions);installedRoot.appendChild(card);
   }
  }
  render();
  return [...jobs,...attention,...history];
 }catch{
  installedInventoryLoaded=true;installedInventoryError=true;installedMediaModels.clear();
  for(const key of Array.from(latestJobStates.keys()))if(key.startsWith("tts::"))latestJobStates.delete(key);
  installedRoot.replaceChildren();
  const empty=document.createElement("p");empty.className="media-installed-empty";empty.textContent="Conecte o Agent para consultar os modelos instalados.";installedRoot.appendChild(empty);
  render();
  return [];
 }
}

async function startDownload(item,category,button){
 if(!item.downloadId||button.disabled)return;
 if(downloadsAccordion)downloadsAccordion.open=true;
 const center=$("storeDownloadCenter");if(center)center.hidden=false;
 button.disabled=true;button.textContent="Verificando Agent…";
 setDownloadNotice("Verificando a versão do Agent e os arquivos selecionados antes de iniciar o download.");
 try{
  await ensureMediaAgentVersion();
  button.textContent="Consultando repositório…";
  const token=String(tokenInput?.value||"").trim();
  const response=await fetch(downloadUrl,{method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
   headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},targetAddressSpace:"loopback",
   body:JSON.stringify({category,model_id:item.downloadId,hf_token:token})});
  let data={};try{data=await response.json();}catch{}
  if(!response.ok)throw new Error(errorMessage(data.error||("HTTP "+response.status))+(data.message?"\nDiagnóstico: "+String(data.message).slice(0,400):""));
  if(data.already_downloaded){
   if(category==="tts")applyCatalogInstallState(item.downloadId,{...data,category,status:"downloaded"});
   button.textContent="Baixado";button.disabled=true;
   setDownloadNotice("Este modelo já está baixado em "+(data.target||"Models/Downloads/"+category.toUpperCase())+". Consulte o estado de preparação abaixo.","success");
   if(category==="tts")await loadInstalledModels();else await refreshDownloadCenter();
   return;
  }
  if(category==="tts")applyCatalogInstallState(item.downloadId,{...data,category,status:data.status||"running"});
  button.textContent=data.already_running?"Acompanhando…":"Download iniciado…";
  const view=createJobView(data,item.name,button);if(!view)throw new Error("Painel de progresso indisponível.");
  updateJobView(view,data);
  setDownloadNotice(data.already_running?"Já existe uma tarefa para este modelo. Acompanhando o mesmo job.":"Download iniciado. O progresso será atualizado pelos bytes confirmados pelo downloader.","");
  await pollJob(data,view);
  if(category==="tts")await loadInstalledModels();
 }catch(error){
  button.disabled=false;button.textContent="Tentar novamente";
  setDownloadNotice(error.message||"Não foi possível iniciar o download.","warn");
 }
}
function render(){
  const query=String(search?.value||"").trim().toLocaleLowerCase("pt-BR");
  for(const [kind,target] of Object.entries(targets)){
   const models=sortMediaModelsByCompatibility(
    MEDIA_MODEL_CATALOG[kind],hardwareProfile,compatibility.evaluateModelFit
   ).filter(({item,result})=>{
    return (item.name+" "+item.family+" "+item.level+" "+item.task+" "+item.description+" "+result.label+" "+result.memory).toLocaleLowerCase("pt-BR").includes(query);
   });
   target.replaceChildren();
   for(const {item,result} of models){
    const req=item.requirements||{},ram=Number(req.ramGb)||0,vram=Number(req.vramGb)||0;
    const modelState=kind==="tts"?installedMediaModels.get(item.downloadId):latestJobStates.get(kind+"::"+item.downloadId);
    const guidance=getModelCompatibilityGuidance(result,req,"catalog_reference");
    const runtimeMessage=getModelRuntimeGuidance(kind,item,modelState||{});
    const layout=createStoreModelCard({
     name:item.name,brand:item.brand||"generic",extraClass:"media-model-card",
     subtitle:[item.family,item.task].filter(Boolean).join(" · "),
     fit:result.fit,
     ramValue:formatStoreCardMemory(ram,true),
     vramValue:formatStoreCardMemory(vram,true),
     statusLabel:guidance.statusLabel,
     statusTitle:storeCardStatusTitle(guidance,runtimeMessage),
     detailsHref:"model.html?kind=media&category="+encodeURIComponent(kind)+"&id="+encodeURIComponent(item.downloadId||item.name)
    });
    if(item.downloadId){
     const download=document.createElement("button");download.type="button";
     download.className="model-store-install media-model-download";
     if(kind==="tts"){
      const installState=installedMediaModels.get(item.downloadId);
      const presentation=getMediaCatalogInstallPresentation(kind,item.downloadId,installState,installedInventoryLoaded,installedInventoryError);
      download.disabled=presentation.disabled;download.textContent=presentation.label;
      download.addEventListener("click",()=>{
       const current=installedMediaModels.get(item.downloadId);
       const action=getMediaCatalogInstallPresentation(kind,item.downloadId,current,installedInventoryLoaded,installedInventoryError).action;
       if(action==="prepare")prepareVoiceModel(item.downloadId);
       else if(action==="download")startDownload(item,kind,download);
      });
     }else{
      const job=latestJobStates.get(kind+"::"+item.downloadId),state=job?.status||"";
      if(state==="running"||state==="preparing"){download.textContent=state==="preparing"?"Preparando…":"Baixando…";download.disabled=true;}
      else if(state==="downloaded_unprepared"){download.textContent="Baixado · não ativado";download.disabled=true;}
      else if(["ready","completed","downloaded"].includes(state)){download.textContent="Baixado";download.disabled=true;}
      else if(state==="cancelled"||state==="interrupted")download.textContent="Retomar download";
      else if(state==="failed")download.textContent="Tentar novamente";
      else download.textContent="Baixar modelo";
      download.addEventListener("click",()=>startDownload(item,kind,download));
     }
     layout.actions.insertBefore(download,layout.details);
    }else{
     const reason=String(item.downloadDisabledReason||"Este pacote ainda não possui manifesto de download validado no Agent.");
     const unavailable=document.createElement("button");unavailable.type="button";
     unavailable.className="model-store-install media-model-download is-unavailable";
     unavailable.textContent="Download não habilitado";unavailable.disabled=true;unavailable.title=reason;
     unavailable.setAttribute("aria-label","Download não habilitado para "+item.name+". "+reason);
     layout.actions.insertBefore(unavailable,layout.details);
     try{
      const sourceUrl=new URL(item.source||"");
      if(sourceUrl.protocol==="https:"){
       const sourceLink=document.createElement("a");
       sourceLink.className="media-model-source media-model-source-link";
       sourceLink.href=sourceUrl.href;sourceLink.target="_blank";sourceLink.rel="noopener noreferrer";
       sourceLink.textContent="Ver fonte oficial";
       sourceLink.setAttribute("aria-label","Abrir fonte oficial de "+item.name);
       layout.actions.insertBefore(sourceLink,layout.details);
      }
     }catch{/* A fonte externa só é exibida quando o catálogo fornece uma URL HTTPS válida. */}
    }
    target.appendChild(layout.card);
   }
  }
 }
 search?.addEventListener("input",render);
render();
loadInstalledModels();
(async()=>{
 try{await refreshDownloadCenter();}
 catch(error){setDownloadNotice("Não foi possível consultar o estado dos downloads: "+(error.message||"Agent indisponível"),"warn");}
})();
}

function formatModelParameterCount(value){const count=Number(value);if(!Number.isFinite(count)||count<=0)return "";if(count>=1e9)return (count/1e9).toFixed(2)+"B";if(count>=1e6)return (count/1e6).toFixed(1)+"M";if(count>=1e3)return (count/1e3).toFixed(1)+"K";return String(Math.round(count));}

function setupModelDetail(){
const root=$("modelDetailRoot"),notice=$("modelDetailNotice");if(!root||!notice)return;
const p=new URLSearchParams(location.search),kind=p.get("kind")||"universal",id=p.get("id")||"",source=p.get("source")||"",category=p.get("category")||"";
const compat=window.IAlocalMediaCompatibility;let hardware=compat?compat.normalizeHardware(null):null,current=null,currentGuidance=null,detailPullController=null,detailPullJobId="",detailQueueTimer=null;
const el=id=>document.getElementById(id),put=(id,value)=>{const n=el(id);if(n)n.textContent=value==null||value===""?"Não informado":String(value);};
const gb=v=>Number(v)>0?Number(v).toLocaleString("pt-BR",{maximumFractionDigits:1})+" GiB":"Não informado";
const kv=(k,v)=>{const d=document.createElement("div");d.className="model-detail-kv-row";const a=document.createElement("span"),b=document.createElement("strong");a.textContent=k;b.textContent=v||"Não informado";d.append(a,b);return d;};
function evaluate(item,req,confidence="unknown",runtimeMessage=""){
 const known=Number(req.ramGb)>0||Number(req.vramGb)>0;
 const result=!known
  ?{fit:"unknown",label:"Não verificado",reason:"O catálogo ainda não possui requisitos de memória validados para este modelo.",executionMode:"unknown"}
  :compat&&hardware&&hardware.detected
   ?compat.evaluateModelFit(req,hardware)
   :{fit:"unknown",label:"Não verificado",reason:"Hardware local não detectado; conecte o IAlocal Agent.",executionMode:"unknown"};
 const guidance=getModelCompatibilityGuidance(result,req,confidence);
 const box=el("modelDetailCompatibility");
 box.className="model-detail-compatibility fit-"+guidance.fit;
 put("modelDetailFitLabel","Compatibilidade: "+guidance.statusLabel);
 put("modelDetailFitReason",guidance.reason);
 put("modelDetailHardware",compat&&hardware&&hardware.detected?compat.describeHardware(hardware):"Hardware não verificado · conecte o IAlocal Agent");
 put("modelDetailRequired","RAM "+gb(req.ramGb)+" · VRAM "+gb(req.vramGb));
 box.querySelectorAll(".model-store-guidance-meta").forEach(node=>node.remove());
 const meta=appendModelGuidanceMeta(box,guidance,runtimeMessage);
 const hardwareBlock=box.querySelector(".model-detail-hardware");
 if(hardwareBlock)box.insertBefore(meta,hardwareBlock);
 return {result,guidance};
}
function render(item){
current=item;root.hidden=false;notice.hidden=true;
const brand=item.brand||item.provider_brand||"",mark=el("modelDetailBrandMark");mark.replaceChildren();if(brand)appendModelBrandVisual(mark,brand);else appendModelBrandFallback(mark,(item.developer||item.namespace||"modelo").slice(0,3));
put("modelDetailName",item.displayName||item.name||item.source_model_id);put("modelDetailCrumb",item.displayName||item.name||item.source_model_id);put("modelDetailDeveloper",item.developer||item.namespace||item.family||"Desenvolvedor não informado");put("modelDetailSubtitle",item.task||item.category||item.family||"Modelo do catálogo IAlocal");put("modelDetailDescription",item.description||"A fonte não publicou uma descrição para este modelo.");
const badges=el("modelDetailBadges");badges.replaceChildren();[item.category,item.source_name||item.source_id,item.level].filter(Boolean).forEach(v=>{const n=document.createElement("span");n.className="model-detail-badge";n.textContent=v;badges.append(n);});
const features=el("modelDetailFeatures");features.replaceChildren();[item.task,item.family,item.architecture?"Arquitetura: "+item.architecture:"",item.voice_count?Number(item.voice_count).toLocaleString("pt-BR")+" vozes oficiais disponíveis":"",item.voice_languages?.length?"Idiomas/variantes: "+item.voice_languages.join(", "):"",item.runtime_note||"",item.maxContextTokens?"Janela máxima publicada: "+Number(item.maxContextTokens).toLocaleString("pt-BR")+" tokens":"",item.downloadSizeLabel?"Download: "+item.downloadSizeLabel:"",item.installationNote||"",item.formats?.length?"Formatos: "+item.formats.join(", "):"",item.variants_count?item.variants_count+" variante(s) publicadas":""].filter(Boolean).forEach(v=>{const li=document.createElement("li");li.textContent=v;features.append(li);});if(!features.children.length){const li=document.createElement("li");li.textContent="A fonte ainda não publicou recursos detalhados.";features.append(li);}
const variants=el("modelDetailVariants");variants.replaceChildren();const variant=document.createElement("div");variant.className="model-detail-variant";variant.textContent=item.variant||item.source_model_id||item.name;variants.append(variant);
const req=item.requirements||{},ram=Number(item.ram_min_gb||req.ramGb||req.ram_gb)||0,vram=Number(item.vram_min_gb||item.gpu_min_vram_gb||req.vramGb||req.vram_gb)||0;
const fitRequirements={
 ramGb:ram,vramGb:vram,
 cpuFallback:req.cpuFallback===true||req.cpu_fallback===true,
 backendUnverified:req.backendUnverified===true||req.backend_unverified===true,
 amdBackendUnverified:req.amdBackendUnverified===true||req.amd_backend_unverified===true||(kind==="ollama"&&vram>0),
 minCpuThreads:Number(item.cpu_min_cores)||undefined,
 quantization:req.quantization||item.quantization,
 contextTokens:req.contextTokens||req.context_tokens
};
const confidence=item.requirement_confidence||((kind==="ollama"||kind==="media")?"catalog_reference":"unknown");
const runtimeMessage=kind==="universal"
 ?getModelRuntimeGuidance("universal",item)
 :kind==="media"
  ?getModelRuntimeGuidance(category==="tts"?"tts":"image",item,{})
  :"Ollama é o executor integrado para este catálogo. O estado de compatibilidade é uma estimativa; carregamento e inferência não são comprovados nesta ficha.";
currentGuidance={requirements:fitRequirements,confidence,runtimeMessage};
const evaluation=evaluate(item,fitRequirements,confidence,runtimeMessage);
const table=el("modelDetailRequirements");table.replaceChildren();[["RAM (sistema)",gb(ram),gb(item.ram_recommended_gb)],["GPU (VRAM)",gb(vram),gb(item.vram_recommended_gb||item.gpu_recommended_vram_gb)],["CPU",item.cpu_min_cores?item.cpu_min_cores+" cores/threads":"Não especificada","Não publicada"],["Processamento",evaluation.guidance.processingLabel,"Conforme backend"]].forEach(values=>{const tr=document.createElement("tr");values.forEach(v=>{const td=document.createElement("td");td.textContent=v;tr.append(td);});table.append(tr);});
put("modelDetailConfidence",evaluation.guidance.confidenceLabel+" Compatibilidade estimada; não comprova carregamento nem inferência.");
const execution=el("modelDetailExecution");execution.replaceChildren();[["Quantização",fitRequirements.quantization],["Contexto-base",fitRequirements.contextTokens?Number(fitRequirements.contextTokens).toLocaleString("pt-BR")+" tokens":""],["Dependências",item.dependencies||item.requirement_notes]].forEach(([k,v])=>execution.append(kv(k,v)));
put("modelDetailLicense",item.license||"Licença não informada pela fonte. Verifique os termos no repositório oficial antes de utilizar.");
const evidence=el("modelDetailEvidence");evidence.replaceChildren();[["Origem",item.source_name||item.source_id||item.source],["Identificador",item.source_model_id||item.name],["Confiança",item.requirement_confidence],["Método",item.requirement_calculation_method||item.requirement_notes],["Evidência",item.requirement_evidence_url||item.source_url]].forEach(([k,v])=>evidence.append(kv(k,v)));
const meta=el("modelDetailMetadata");meta.replaceChildren();[["Desenvolvedor",item.developer||item.namespace],["Parâmetros",item.parameter_count?formatModelParameterCount(item.parameter_count):item.parameters],["Arquitetura",item.architecture],["Tarefa",item.task||item.category],["Resolução",item.resolution],["Variantes",item.variants_count?String(item.variants_count):""],["Tamanho publicado",item.disk_gb?gb(item.disk_gb):""],["GPU",item.gpu_vendor]].forEach(([k,v])=>meta.append(kv(k,v)));
const button=el("modelDetailDownload"),info=el("modelDetailDownloadInfo"),token=el("modelDetailToken");button.disabled=false;button.onclick=null;button.textContent=kind==="ollama"?"Instalar no Ollama":kind==="media"?"Baixar modelo":"Baixar arquivo oficial";
if(kind==="universal"){try{const u=new URL(item.direct_download_url||"");if(u.protocol==="https:"&&u.hostname==="huggingface.co"&&u.pathname.includes("/resolve/")){button.onclick=()=>window.open(u.href,"_blank","noopener");info.textContent="Arquivo individual: "+(item.direct_download_filename||"nome não informado")+". Isto não instala o snapshot completo nem ativa o executor; modelos fragmentados podem exigir outros arquivos.";}else throw Error();}catch{button.disabled=true;info.textContent="Download direto não disponível para este registro.";}}
else if(kind==="ollama"){
const detailProgress=el("modelDetailPullProgress"),detailTrack=el("modelDetailPullTrack"),detailBar=el("modelDetailPullBar"),detailStatus=el("modelDetailPullStatus"),detailCancel=el("modelDetailPullCancel");
const detailPullsUrl="http://127.0.0.1:47653/v1/models/pulls";
const updateDetailProgress=(label,percent)=>{
 if(detailStatus)detailStatus.textContent=label;
 if(detailBar){detailBar.style.width=percent===null?"":percent+"%";detailBar.classList.toggle("is-indeterminate",percent===null);}
 if(detailTrack){
  if(percent===null){detailTrack.removeAttribute("aria-valuenow");detailTrack.setAttribute("aria-valuetext",label);}
  else{detailTrack.setAttribute("aria-valuenow",String(Math.round(percent)));detailTrack.setAttribute("aria-valuetext",percent.toFixed(1)+" por cento da camada atual");}
 }
};
async function refreshDetailPullState(){
 try{
  const response=await fetch(detailPullsUrl,{method:"GET",mode:"cors",credentials:"omit",cache:"no-store",headers:{"X-IAlocal-Client":"web-v1"},targetAddressSpace:"loopback"});
  const data=await response.json();if(!response.ok)return;
  const candidates=[...(Array.isArray(data.jobs)?data.jobs:[]),...(Array.isArray(data.history)?data.history:[])]
   .filter(job=>job&&job.model===item.name)
   .sort((a,b)=>String(b.updated_at||"").localeCompare(String(a.updated_at||"")));
  const latest=candidates[0];if(!latest)return;
  if(["running","cancelling"].includes(latest.status)){
   detailPullJobId=latest.job_id||"";
   button.disabled=true;button.textContent=latest.status==="cancelling"?"Cancelando…":"Download em andamento";
   if(detailProgress)detailProgress.hidden=false;if(detailTrack)detailTrack.hidden=false;
   if(detailCancel){detailCancel.hidden=false;detailCancel.disabled=latest.status==="cancelling";detailCancel.textContent=latest.status==="cancelling"?"Cancelando…":"Cancelar download";}
   const total=Number(latest.total)||0,done=Number(latest.completed)||0;
   if(total>0)updateDetailProgress((latest.stage_label||"Baixando")+" · "+formatBytes(done)+" / "+formatBytes(total),Math.min(100,done/total*100));
   else updateDetailProgress(latest.stage_label||"Aguardando dados de progresso",null);
  }else if(latest.status==="completed"){
    detailPullJobId="";button.textContent=latest.is_installed===true?"Instalado no Ollama":"Instalação não verificada";button.disabled=true;
    info.textContent=latest.is_installed===true
     ?"O Ollama confirmou a instalação. O estado foi reconciliado com o inventário local."
     :"O download foi concluído anteriormente, mas não há confirmação atual do Ollama. Reconecte o runtime para verificar os pesos.";
    if(detailProgress)detailProgress.hidden=true;
   }else if(["failed","interrupted","cancelled","uninstalled"].includes(latest.status)){
   detailPullJobId="";button.disabled=false;button.textContent="Retomar download";
   info.textContent=latest.status==="uninstalled"?"Este modelo não está mais instalado no Ollama.":latest.status==="cancelled"?"Download cancelado. Os blobs preservados podem ser retomados.":latest.status==="interrupted"?"O Agent foi reiniciado. A próxima tentativa retoma os blobs disponíveis.":ollamaPullErrorMessage(latest.error||"ollama_pull_failed");
   if(detailProgress)detailProgress.hidden=true;
  }
 }catch{/* The detail page remains usable when the Agent is unavailable. */}
}
detailCancel?.addEventListener("click",async()=>{
 if(!detailPullJobId)return;
 detailCancel.disabled=true;detailCancel.textContent="Cancelando…";
 try{
  const response=await fetch(detailPullsUrl+"/cancel",{method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
   headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},targetAddressSpace:"loopback",
   body:JSON.stringify({job_id:detailPullJobId})});
  const data=await response.json();if(!response.ok)throw new Error(data.error||("HTTP "+response.status));
  updateDetailProgress(data.status==="cancelling"?"Cancelando download…":"A tarefa já terminou.",null);
 }catch(error){info.textContent=error.message||"Não foi possível cancelar o download.";}
});
button.onclick=async()=>{
 button.disabled=true;button.textContent="Baixando…";
 detailPullController=new AbortController();detailPullJobId="";
 if(detailProgress)detailProgress.hidden=false;
 if(detailTrack)detailTrack.hidden=false;
 if(detailCancel){detailCancel.hidden=false;detailCancel.disabled=true;detailCancel.textContent="Conectando…";}
 updateDetailProgress("Registrando tarefa no Agent…",null);
 try{
  const response=await fetch(MODEL_PULL_URL,{method:"POST",mode:"cors",credentials:"omit",cache:"no-store",
   headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},targetAddressSpace:"loopback",
   signal:detailPullController.signal,body:JSON.stringify({model:item.name})});
  await consumeOllamaPullStream(response,event=>{
   if(event.type==="job"){
    detailPullJobId=String(event.job_id||"");
    if(detailCancel){detailCancel.disabled=!detailPullJobId;detailCancel.textContent="Cancelar download";}
   }
   renderOllamaPullProgress(event,updateDetailProgress);
  });
  button.textContent="Download concluído";button.disabled=true;
  info.textContent="Ollama confirmou a instalação. O modelo está disponível no runtime local.";
  if(detailTrack)detailTrack.hidden=true;if(detailStatus)detailStatus.textContent="Instalação concluída.";
 }catch(error){
  button.disabled=false;button.textContent="Retomar download";
  const message=(error.code==="cancelled_by_user"||error.code==="ollama_pull_cancelled")
   ?"Download cancelado. Os blobs preservados podem ser retomados."
   :error.name==="AbortError"?"A conexão visual foi encerrada. A tarefa permanece no Agent.":ollamaPullErrorMessage(error.code||error.message);
  info.textContent=message;updateDetailProgress(message,null);
 }finally{
  detailPullController=null;detailPullJobId="";
  if(detailCancel){detailCancel.hidden=true;detailCancel.disabled=false;detailCancel.textContent="Cancelar download";}
  void refreshDetailPullState();
 }
};
info.textContent="Os downloads são registrados no Agent e permanecem acompanháveis após fechar ou recarregar esta página.";
void refreshDetailPullState();
if(detailQueueTimer)clearInterval(detailQueueTimer);
detailQueueTimer=setInterval(()=>{void refreshDetailPullState();},2500);
}
else if(kind==="media"){
 if(!item.downloadId){
  const reason=String(item.downloadDisabledReason||"Este pacote ainda não possui manifesto de download validado no Agent.");
  button.disabled=true;button.textContent="Download não habilitado";
  info.replaceChildren(document.createTextNode(reason+" "));
  try{
   const sourceUrl=new URL(item.source||"");
   if(sourceUrl.protocol==="https:"){
    const sourceLink=document.createElement("a");
    sourceLink.href=sourceUrl.href;sourceLink.target="_blank";sourceLink.rel="noopener noreferrer";
    sourceLink.textContent="Ver fonte oficial";info.append(sourceLink);
   }
  }catch{/* Never expose an unvalidated non-HTTPS source as an actionable link. */}
 }else{
  info.textContent="Arquivos: "+(item.downloadSizeLabel||"tamanho verificado antes do início")+". "+(item.installationNote||runtimeMessage);
  button.onclick=async()=>{button.disabled=true;button.textContent="Verificando Agent…";try{await ensureMediaAgentVersion();button.textContent="Preparando download…";const r=await fetch("http://127.0.0.1:47653/v1/models/media/download",{method:"POST",mode:"cors",credentials:"omit",cache:"no-store",headers:{"X-IAlocal-Client":"web-v1","Content-Type":"application/json"},targetAddressSpace:"loopback",body:JSON.stringify({category,model_id:item.downloadId,hf_token:String(token?.value||"").trim()})});const data=await r.json();if(!r.ok)throw Error(data.error||"Falha ao iniciar download");button.textContent=data.already_downloaded?"Já baixado":"Download iniciado";info.textContent=data.target||"Acompanhe a transferência na seção Downloads especializados da Loja.";}catch(e){button.disabled=false;button.textContent="Tentar novamente";info.textContent=e.message||"Falha ao iniciar download";}};
 }
}
}
async function load(){if(!id){notice.textContent="Identificador do modelo ausente. Volte à Loja e selecione um card.";return;}try{
if(kind==="ollama"){const item=MODEL_STORE_CATALOG.find(v=>v.name===id);if(!item)throw Error("Modelo não encontrado no catálogo local.");render(item);}
else if(kind==="media"){const item=(MEDIA_MODEL_CATALOG[category]||[]).find(v=>(v.downloadId||v.name)===id);if(!item)throw Error("Modelo especializado não encontrado.");render(item);}
else{const url="http://127.0.0.1:47653/v1/catalog/models?limit=100&q="+encodeURIComponent(id),r=await fetch(url,{mode:"cors",credentials:"omit",cache:"no-store",headers:{"X-IAlocal-Client":"web-v1"},targetAddressSpace:"loopback"}),data=await r.json();if(!r.ok)throw Error(data.error||("HTTP "+r.status));const item=(data.items||[]).find(v=>v.source_model_id===id&&(!source||v.source_id===source));if(!item)throw Error("Modelo não encontrado no catálogo local. Verifique a conexão do Agent e a coleta do catálogo.");render(item);}
}catch(e){notice.textContent=e.message||"Não foi possível carregar os detalhes do modelo.";notice.className="page-status warn";}}
if(compat){compat.subscribeHardware(state=>{
 hardware=state&&state.profile?state.profile:compat.normalizeHardware(null);
 if(current&&currentGuidance){
  const evaluation=evaluate(current,currentGuidance.requirements,currentGuidance.confidence,currentGuidance.runtimeMessage);
  const processCell=el("modelDetailRequirements")?.querySelector("tr:nth-child(4) td:nth-child(2)");
  if(processCell)processCell.textContent=evaluation.guidance.processingLabel;
  put("modelDetailConfidence",evaluation.guidance.confidenceLabel+" Compatibilidade estimada; não comprova carregamento nem inferência.");
 }
});compat.startHardwareMonitor();}
load();
}

function setupLibrary(){
  const list=$("generatedLibraryList"),search=$("generatedLibrarySearch"),filter=$("generatedLibraryFilter");
  const sort=$("generatedLibrarySort"),count=$("generatedLibraryCount"),notice=$("generatedLibraryNotice");
  const bytesValue=$("generatedLibraryBytes"),clear=$("generatedLibraryClear");
  if(!list)return;
  let files=[];
  const collator=new Intl.Collator("pt-BR",{numeric:true,sensitivity:"base"});
  const fileName=file=>String(file.filename||"arquivo");
  const extensionOf=file=>{
    const match=fileName(file).match(/\.([^.]+)$/);
    return match?match[1].toLowerCase():"txt";
  };
  const contentOf=file=>String(file.content??"");
  const fileBytes=file=>new TextEncoder().encode(contentOf(file)).byteLength;
  const dateValue=file=>{
    const value=new Date(file.createdAt).getTime();
    return Number.isFinite(value)?value:0;
  };
  const formatSize=bytes=>{
    const value=Math.max(0,Number(bytes)||0);
    if(value<1024)return value+" B";
    const units=["KiB","MiB","GiB","TiB"];
    let size=value/1024,index=0;
    while(size>=1024&&index<units.length-1){size/=1024;index++;}
    return size.toLocaleString("pt-BR",{maximumFractionDigits:1})+" "+units[index];
  };
  function setNotice(message,kind=""){
    if(!notice)return;
    notice.textContent=message||"";
    notice.className="page-status"+(kind?" "+kind:"");
    notice.hidden=!message;
  }
  function appendDetailRow(container,label,value){
    if(!value)return;
    const row=document.createElement("div");
    row.className="library-detail-item";
    const term=document.createElement("dt");
    term.textContent=label;
    const description=document.createElement("dd");
    description.textContent=String(value);
    row.append(term,description);
    container.appendChild(row);
  }

  const HTML_PREVIEW_MAX_BYTES=256*1024;
  const HTML_PREVIEW_ASSET_MAX_BYTES=256*1024;
  const HTML_PREVIEW_VIEWPORT_WIDTH=1600;
  const HTML_PREVIEW_VIEWPORT_HEIGHT=900;
  function sanitizePreviewCss(value){
    return String(value||"")
      .replace(/@import\b[^;]*;?/gi,"")
      .replace(/(?:-webkit-)?image-set\([^)]*\)/gi,"none")
      .replace(/url\(\s*[^)]*\)/gi,"none");
  }
  function previewAttribute(attributes,name){
    const match=String(attributes||"").match(new RegExp("(?:^|\\s)"+name+"\\s*=\\s*(?:\"([^\"]*)\"|'([^']*)'|([^\\s>]+))","i"));
    return match?String(match[1]??match[2]??match[3]??"").trim():"";
  }
  function buildPreviewAssetMap(file,libraryFiles){
    const assets=new Map();
    if(!file?.conversationId)return assets;
    for(const candidate of libraryFiles||[]){
      if(!candidate||candidate.id===file.id||candidate.conversationId!==file.conversationId)continue;
      const filename=String(candidate.filename||"").replace(/\\/g,"/").split("/").pop();
      const extension=filename.match(/\.([^.]+)$/)?.[1]?.toLowerCase()||"";
      if(!filename||!["css","js","mjs"].includes(extension))continue;
      const size=new TextEncoder().encode(contentOf(candidate)).byteLength;
      if(!size||size>HTML_PREVIEW_ASSET_MAX_BYTES)continue;
      const key=filename.toLocaleLowerCase("en-US");
      if(!assets.has(key))assets.set(key,candidate);
    }
    return assets;
  }
  function resolvePreviewAsset(reference,assets,allowedExtensions){
    const raw=String(reference||"").trim();
    if(!raw||/^(?:[a-z][a-z0-9+.-]*:|\\\\|\/\/)/i.test(raw))return null;
    let decoded=raw;
    try{decoded=decodeURIComponent(raw);}catch{return null;}
    const path=decoded.split(/[?#]/,1)[0].replace(/\\/g,"/");
    const filename=path.split("/").pop();
    if(!filename||filename==="."||filename==="..")return null;
    const asset=assets?.get(filename.toLocaleLowerCase("en-US"));
    if(!asset)return null;
    const extension=String(asset.filename||"").split(".").pop().toLowerCase();
    return allowedExtensions.includes(extension)?asset:null;
  }
  function safePreviewScriptType(attributes){
    const type=previewAttribute(attributes,"type");
    return type&&/^[a-z0-9.+/-]+$/i.test(type)?' type="'+type+'"':"";
  }
  function inlineLocalPreviewAssets(source,assets){
    let remaining=HTML_PREVIEW_ASSET_MAX_BYTES;
    let prepared=String(source||"").replace(/<link\b([^>]*)>/gi,(_tag,attributes)=>{
      const rel=previewAttribute(attributes,"rel").toLowerCase().split(/\s+/);
      if(!rel.includes("stylesheet"))return "";
      const asset=resolvePreviewAsset(previewAttribute(attributes,"href"),assets,["css"]);
      if(!asset)return "";
      const css=contentOf(asset);
      const size=new TextEncoder().encode(css).byteLength;
      if(size>remaining)return "";
      remaining-=size;
      return "<style>"+sanitizePreviewCss(css).replace(/<\/style/gi,"<\\/style")+"</style>";
    });
    prepared=prepared.replace(/<script\b([^>]*)>([\s\S]*?)<\/script\s*>/gi,(_tag,attributes,inlineCode)=>{
      const src=previewAttribute(attributes,"src");
      if(!src)return "<script"+safePreviewScriptType(attributes)+">"+String(inlineCode||"").replace(/<\/script/gi,"<\\/script")+"</script>";
      const asset=resolvePreviewAsset(src,assets,["js"]);
      if(!asset)return "";
      const script=contentOf(asset);
      const size=new TextEncoder().encode(script).byteLength;
      if(size>remaining)return "";
      remaining-=size;
      return '<script type="application/x-ialocal-preview-script">'+script.replace(/<\/script/gi,"<\\/script")+"</script>";
    });
    return prepared;
  }
  function sanitizeHtmlPreviewSource(source,{interactive=false}={}){
    const activeElementPattern=interactive
      ?/<(iframe|frame|fencedframe|portal|object|embed)\b[^>]*>[\s\S]*?<\/\1\s*>/gi
      :/<(script|iframe|frame|fencedframe|portal|object|embed)\b[^>]*>[\s\S]*?<\/\1\s*>/gi;
    const activeTagPattern=interactive
      ?/<(?:iframe|frame|fencedframe|portal|object|embed|link|base)\b[^>]*\/?>/gi
      :/<(?:script|iframe|frame|fencedframe|portal|object|embed|link|base)\b[^>]*\/?>/gi;
    let safe=String(source||"")
      .replace(activeElementPattern,"")
      .replace(activeTagPattern,"")
      .replace(/<meta\b(?=[^>]*\bhttp-equiv\s*=\s*(?:"refresh"|'refresh'|refresh\b))[^>]*>/gi,"")
      .replace(/<meta\b(?=[^>]*\bhttp-equiv\s*=\s*(?:"content-security-policy"|'content-security-policy'|content-security-policy\b))[^>]*>/gi,"")
      .replace(/<meta\b(?=[^>]*\bname\s*=\s*(?:"viewport"|'viewport'|viewport\b))[^>]*>/gi,"");
    if(!interactive)safe=safe.replace(/\s+on[a-z][\w:-]*\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)/gi,"");
    const scriptBlocks=[];
    if(interactive){
      safe=safe.replace(/<script\b[^>]*>[\s\S]*?<\/script\s*>/gi,block=>{
        const token="__IALOCAL_PREVIEW_SCRIPT_BLOCK_"+scriptBlocks.length+"__";
        scriptBlocks.push(block);
        return token;
      });
    }
    safe=safe
      .replace(/(<style\b[^>]*>)([\s\S]*?)(<\/style\s*>)/gi,(_match,open,css,close)=>open+sanitizePreviewCss(css)+close)
      .replace(/\sstyle\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))/gi,(_match,doubleQuoted,singleQuoted,unquoted)=>' style="'+sanitizePreviewCss(doubleQuoted??singleQuoted??unquoted??"")+'"')
      .replace(/\s+(src|srcset|href|xlink:href|poster|data|action|formaction|background|cite|longdesc|manifest|ping|imagesrcset|imagesizes)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))/gi,(attribute,name,doubleQuoted,singleQuoted,unquoted)=>{
        const value=String(doubleQuoted??singleQuoted??unquoted??"").trim();
        return name.toLowerCase()==="src"&&/^data:image\/(?:png|jpeg|gif|webp);base64,/i.test(value)?attribute:"";
      });
    if(interactive&&scriptBlocks.length){
      safe=safe.replace(/__IALOCAL_PREVIEW_SCRIPT_BLOCK_(\d+)__/g,(_match,index)=>scriptBlocks[Number(index)]||"");
    }
    return safe;
  }
  function previewBackgroundCoverBootstrap(){
    return "(()=>{const runBundledScripts=()=>{const placeholders=[...document.querySelectorAll('script[type=\"application/x-ialocal-preview-script\"]')];for(const placeholder of placeholders){const executable=document.createElement('script');executable.textContent=placeholder.textContent;if(document.body)document.body.dataset.previewBundleSource=placeholder.textContent;try{placeholder.replaceWith(executable);}catch(error){if(document.body){document.body.dataset.previewBundleError=String(error);document.body.dataset.previewBundleSource=placeholder.textContent;}}}};const apply=()=>{const root=document.documentElement,body=document.body;if(!root||!body)return;const nodes=[body,...body.querySelectorAll('*')].slice(0,1200);let winner=null,bestArea=0;const white=value=>{const normalized=String(value||'').replace(/\\s+/g,'').toLowerCase();return !normalized||normalized==='transparent'||normalized==='rgba(0,0,0,0)'||normalized==='rgb(255,255,255)'||normalized==='rgba(255,255,255,1)';};for(const node of nodes){if(!(node instanceof Element))continue;const style=getComputedStyle(node),image=style.backgroundImage,color=style.backgroundColor;if(image==='none'&&white(color))continue;const rect=node.getBoundingClientRect(),width=Math.max(0,Math.min(rect.right,innerWidth)-Math.max(0,rect.left)),height=Math.max(0,Math.min(rect.bottom,innerHeight)-Math.max(0,rect.top)),area=width*height;if(area<innerWidth*innerHeight*.3||area<=bestArea)continue;bestArea=area;winner={node,image,color};}if(!winner)return;if(winner.node!==body&&bestArea<innerWidth*innerHeight*.98){winner.node.style.setProperty('position','fixed','important');winner.node.style.setProperty('inset','0','important');winner.node.style.setProperty('width','100vw','important');winner.node.style.setProperty('height','100vh','important');winner.node.style.setProperty('min-width','100vw','important');winner.node.style.setProperty('min-height','100vh','important');winner.node.style.setProperty('max-width','none','important');winner.node.style.setProperty('max-height','none','important');winner.node.style.setProperty('margin','0','important');winner.node.style.setProperty('box-sizing','border-box','important');winner.node.style.setProperty('background-size','cover','important');winner.node.style.setProperty('background-position','center center','important');winner.node.style.setProperty('background-repeat','no-repeat','important');}root.style.setProperty('background-image',winner.image,'important');root.style.setProperty('background-color',winner.color,'important');root.style.setProperty('background-size','cover','important');root.style.setProperty('background-position','center center','important');root.style.setProperty('background-repeat','no-repeat','important');root.style.setProperty('background-attachment','fixed','important');if(winner.node!==body){const bodyStyle=getComputedStyle(body);if(white(bodyStyle.backgroundColor))body.style.setProperty('background-color','transparent','important');if(bodyStyle.backgroundImage==='none')body.style.setProperty('background-image','none','important');}};runBundledScripts();apply();document.addEventListener('keydown',event=>{if(event.key!=='Escape'||event.defaultPrevented)return;event.preventDefault();window.parent.postMessage({type:'ialocal-preview-close'},'*');});const schedule=()=>requestAnimationFrame(()=>requestAnimationFrame(apply));if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',schedule,{once:true});else schedule();})();";
  }
  function buildHtmlPreviewDocument(source,{interactive=false,assets=new Map()}={}){
    const policy=interactive
      ?"default-src 'none'; script-src 'unsafe-inline'; script-src-attr 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; font-src data:; connect-src 'none'; media-src 'none'; object-src 'none'; frame-src 'none'; child-src 'none'; worker-src 'none'; manifest-src 'none'; form-action 'none'; base-uri 'none'; navigate-to 'none'"
      :"default-src 'none'; script-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:; connect-src 'none'; media-src 'none'; object-src 'none'; frame-src 'none'; form-action 'none'; base-uri 'none'";
    const pointerPolicy=interactive?"auto":"none";
    const selectionPolicy=interactive?"auto":"none";
    const runtimeHead='<meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="'+policy+'"><meta name="viewport" content="width=1600,initial-scale=1"><style>html{position:relative!important;box-sizing:border-box!important;width:1600px!important;height:900px!important;min-width:1600px!important;min-height:900px!important;margin:0!important;overflow:hidden!important}body{position:fixed!important;inset:0!important;box-sizing:border-box!important;width:100vw!important;height:100vh!important;min-width:100vw!important;min-height:100vh!important;margin:0!important;overflow:hidden!important;pointer-events:'+pointerPolicy+'!important;user-select:'+selectionPolicy+'!important;background-attachment:fixed!important;background-position:center center!important;background-size:cover!important;background-repeat:no-repeat!important}</style>';
    const prepared=inlineLocalPreviewAssets(source,assets);
    const safeSource=sanitizeHtmlPreviewSource(prepared,{interactive});
    const headMatch=/<head\b[^>]*>/i.exec(safeSource);
    let documentSource;
    if(headMatch){
      const position=headMatch.index+headMatch[0].length;
      documentSource=safeSource.slice(0,position)+runtimeHead+safeSource.slice(position);
    }else{
      const htmlMatch=/<html\b[^>]*>/i.exec(safeSource);
      if(htmlMatch){
        const position=htmlMatch.index+htmlMatch[0].length;
        documentSource=safeSource.slice(0,position)+"<head>"+runtimeHead+"</head>"+safeSource.slice(position);
      }else{
        documentSource='<!doctype html><html lang="pt-BR"><head>'+runtimeHead+'</head><body>'+safeSource+'</body></html>';
      }
    }
    if(interactive){
      const bootstrap="<script>"+previewBackgroundCoverBootstrap()+"</script>";
      const bodyClose=documentSource.toLowerCase().lastIndexOf("</body>");
      if(bodyClose>=0)documentSource=documentSource.slice(0,bodyClose)+bootstrap+documentSource.slice(bodyClose);
      else documentSource+=bootstrap;
    }
    return documentSource;
  }
  function readHtmlPreviewSource(file){
    const bytes=new TextEncoder().encode(contentOf(file));
    return {
      source:new TextDecoder().decode(bytes.subarray(0,HTML_PREVIEW_MAX_BYTES)),
      truncated:bytes.byteLength>HTML_PREVIEW_MAX_BYTES
    };
  }
  function createHtmlPreviewFrame(source,filename,className,loading="lazy",options={}){
    const interactive=!!options.interactive;
    const frame=document.createElement("iframe");
    frame.className=className;
    frame.width=String(HTML_PREVIEW_VIEWPORT_WIDTH);
    frame.height=String(HTML_PREVIEW_VIEWPORT_HEIGHT);
    frame.setAttribute("sandbox",interactive?"allow-scripts":"");
    frame.setAttribute("referrerpolicy","no-referrer");
    frame.setAttribute("loading",loading);
    frame.setAttribute("title","Prévia desktop 1600 por 900 de "+filename);
    frame.tabIndex=interactive?0:-1;
    frame.srcdoc=buildHtmlPreviewDocument(source,{interactive,assets:options.assets||new Map()});
    return frame;
  }
  function openHtmlPreviewFullscreen(filename,trigger,source,assets){
    if(document.querySelector(".library-preview-dialog"))return;
    const dialog=document.createElement("dialog");
    dialog.className="library-preview-dialog";
    dialog.setAttribute("aria-labelledby","libraryPreviewDialogTitle");

    const header=document.createElement("header");
    header.className="library-preview-dialog-header";
    const heading=document.createElement("div");
    heading.className="library-preview-dialog-heading";
    const title=document.createElement("h2");
    title.id="libraryPreviewDialogTitle";
    title.textContent=filename;
    const subtitle=document.createElement("span");
    subtitle.textContent="Prévia interativa · JavaScript local isolado · sem rede externa";
    heading.append(title,subtitle);

    const close=document.createElement("button");
    close.type="button";
    close.className="library-preview-dialog-close";
    close.setAttribute("aria-label","Fechar prévia");
    close.textContent="Fechar";
    close.addEventListener("click",()=>dialog.close());
    header.append(heading,close);

    const stage=document.createElement("div");
    stage.className="library-preview-dialog-stage";
    stage.setAttribute("aria-label","Visualização ampliada do arquivo");
    const canvas=document.createElement("div");
    canvas.className="library-preview-dialog-canvas";
    const frame=createHtmlPreviewFrame(source,filename,"library-preview-dialog-frame","eager",{interactive:true,assets});
    const handlePreviewMessage=event=>{
      if(event.source!==frame.contentWindow||event.data?.type!=="ialocal-preview-close")return;
      dialog.close();
    };
    window.addEventListener("message",handlePreviewMessage);
    canvas.appendChild(frame);
    stage.appendChild(canvas);
    dialog.append(header,stage);

    dialog.addEventListener("click",event=>{
      if(event.target===dialog)dialog.close();
    });
    dialog.addEventListener("close",()=>{
      window.removeEventListener("message",handlePreviewMessage);
      dialog.remove();
      if(trigger?.isConnected)trigger.focus({preventScroll:true});
    },{once:true});

    document.body.appendChild(dialog);
    dialog.showModal();
    close.focus({preventScroll:true});
  }
  function createHtmlFilePreview(file,filename,libraryFiles){
    const {source,truncated}=readHtmlPreviewSource(file);
    const assets=buildPreviewAssetMap(file,libraryFiles);
    const preview=document.createElement("section");
    preview.className="library-file-preview";
    preview.setAttribute("role","button");
    preview.tabIndex=0;
    preview.setAttribute("aria-haspopup","dialog");
    preview.setAttribute("aria-label","Ampliar prévia de "+filename+" em tela cheia");
    const heading=document.createElement("div");
    heading.className="library-file-preview-heading";
    const label=document.createElement("strong");
    label.textContent="Prévia HTML";
    const note=document.createElement("span");
    note.textContent=truncated
      ?"Miniatura limitada a 256 KiB · clique para JS local"
      :"Prévia estática · clique para executar JS local isolado";
    heading.append(label,note);
    const viewport=document.createElement("div");
    viewport.className="library-file-preview-viewport";
    const canvas=document.createElement("div");
    canvas.className="library-file-preview-canvas";
    const frame=createHtmlPreviewFrame(source,filename,"library-file-preview-frame","lazy",{assets});
    canvas.appendChild(frame);
    viewport.appendChild(canvas);
    preview.append(heading,viewport);
    const open=()=>openHtmlPreviewFullscreen(filename,preview,source,assets);
    preview.addEventListener("click",open);
    preview.addEventListener("keydown",event=>{
      if(event.key!=="Enter"&&event.key!==" ")return;
      event.preventDefault();
      open();
    });
    return preview;
  }
  function render(){
    const query=String(search?.value||"").trim().toLocaleLowerCase("pt-BR");
    const type=filter?.value||"all";
    const sortBy=sort?.value||"newest";
    const visible=files.filter(file=>{
      const extension=extensionOf(file);
      const searchable=[fileName(file),file.conversationTitle,file.model,file.language,extension]
        .filter(Boolean).join(" ").toLocaleLowerCase("pt-BR");
      return (type==="all"||extension===type)&&searchable.includes(query);
    });
    const totalBytes=files.reduce((sum,file)=>sum+fileBytes(file),0);
    visible.sort((a,b)=>{
      if(sortBy==="oldest")return dateValue(a)-dateValue(b);
      if(sortBy==="name")return collator.compare(fileName(a),fileName(b));
      if(sortBy==="largest")return fileBytes(b)-fileBytes(a);
      return dateValue(b)-dateValue(a);
    });
    const filtered=!!query||type!=="all";
    const totalLabel=files.length===1?"arquivo":"arquivos";
    count.textContent=files.length===0?"0 arquivos":filtered
      ?visible.length+" de "+files.length+" "+totalLabel
      :files.length+" "+totalLabel;
    if(bytesValue)bytesValue.textContent=formatSize(totalBytes)+" no acervo";
    if(clear)clear.disabled=files.length===0;
    list.replaceChildren();
    if(!visible.length){
      const empty=document.createElement("div");
      empty.className="empty-state library-empty-state";
      const title=document.createElement("strong");
      title.textContent=files.length?"Nenhum arquivo encontrado":"Sua biblioteca está vazia";
      const description=document.createElement("p");
      description.textContent=files.length
        ?"Ajuste a pesquisa ou o formato selecionado para encontrar seus arquivos."
        :"Os arquivos gerados nas conversas aparecerão aqui automaticamente.";
      empty.append(title,description);
      list.appendChild(empty);
      return;
    }
    visible.forEach(file=>{
      const filename=fileName(file);
      const extension=extensionOf(file);
      const size=fileBytes(file);
      const date=dateValue(file);
      const row=document.createElement("article");
      row.className="library-file-row";
      row.dataset.extension=extension;

      const main=document.createElement("div");
      main.className="library-file-main";
      const kind=document.createElement("span");
      kind.className="library-file-kind";
      kind.textContent=extension.toUpperCase();
      kind.setAttribute("aria-hidden","true");
      const info=document.createElement("div");
      info.className="library-file-info";
      const name=document.createElement("strong");
      name.className="library-file-name";
      name.textContent=filename;
      name.title=filename;
      const meta=document.createElement("p");
      meta.className="library-file-subtitle";
      const metaParts=[extension.toUpperCase(),formatSize(size)];
      if(date)metaParts.push(new Date(date).toLocaleString("pt-BR",{dateStyle:"short",timeStyle:"short"}));
      meta.textContent=metaParts.join(" · ");
      info.append(name,meta);
      main.append(kind,info);

      const actions=document.createElement("div");
      actions.className="library-file-actions";
      const download=document.createElement("button");
      download.type="button";
      download.className="library-action library-action-download";
      download.textContent="Baixar";
      download.addEventListener("click",()=>{
        downloadChatCodeFile(contentOf(file),filename,parseChatCodeInfo(file.language,0).mimeType);
        download.textContent="Baixado";
        download.disabled=true;
        window.setTimeout(()=>{download.textContent="Baixar";download.disabled=false;},1400);
      });
      const remove=document.createElement("button");
      remove.type="button";
      remove.className="library-action library-action-delete";
      remove.textContent="Excluir";
      remove.addEventListener("click",async()=>{
        if(!window.confirm("Excluir "+filename+" da biblioteca local?"))return;
        remove.disabled=true;
        try{
          await deleteGeneratedLibraryFile(file.id);
          files=files.filter(item=>item.id!==file.id);
          render();
          setNotice("Arquivo removido da biblioteca.");
        }catch(error){
          remove.disabled=false;
          setNotice(error.message||"Não foi possível excluir o arquivo.","error");
        }
      });
      actions.append(download,remove);

      const details=document.createElement("details");
      details.className="library-file-details";
      const summary=document.createElement("summary");
      summary.textContent="Mostrar detalhes";
      const detailBody=document.createElement("div");
      detailBody.className="library-file-detail-body";
      const definition=document.createElement("dl");
      definition.className="library-file-metadata";
      appendDetailRow(definition,"Conversa",file.conversationTitle);
      appendDetailRow(definition,"Modelo",file.model);
      appendDetailRow(definition,"Criado em",date?new Date(date).toLocaleString("pt-BR"):"");
      const contentHeading=document.createElement("p");
      contentHeading.className="library-content-heading";
      contentHeading.textContent="Conteúdo do arquivo";
      const pre=document.createElement("pre");
      pre.className="library-file-content";
      const code=document.createElement("code");
      code.textContent=contentOf(file);
      pre.appendChild(code);
      if(definition.childElementCount)detailBody.appendChild(definition);
      detailBody.append(contentHeading,pre);
      details.append(summary,detailBody);
      row.append(main,actions,details);
      if(extension==="html"||extension==="htm")row.appendChild(createHtmlFilePreview(file,filename,files));
      list.appendChild(row);
    });
  }
  let libraryRefreshTimer=null;
  async function refreshLibraryView(){
    try{
      files=await listGeneratedLibraryFiles();
      render();
    }catch(error){
      setNotice(error.message||"Não foi possível atualizar a Biblioteca local.","error");
    }
  }
  const unsubscribeLibraryChanges=subscribeGeneratedLibraryChanges(()=>{
    if(libraryRefreshTimer!==null)window.clearTimeout(libraryRefreshTimer);
    libraryRefreshTimer=window.setTimeout(()=>{
      libraryRefreshTimer=null;
      void refreshLibraryView();
    },90);
  });
  window.addEventListener("pagehide",()=>{
    unsubscribeLibraryChanges();
    if(libraryRefreshTimer!==null)window.clearTimeout(libraryRefreshTimer);
  },{once:true});
  async function load(){
    setNotice("Carregando arquivos da biblioteca…");
    try{
      await migrateChatFilesToLibrary();
      files=await listGeneratedLibraryFiles();
      render();
      setNotice("");
    }catch(error){
      setNotice(error.message||"Não foi possível abrir a biblioteca local.","error");
      const empty=document.createElement("div");
      empty.className="empty-state library-empty-state";
      empty.textContent="Não foi possível carregar os arquivos. Verifique o armazenamento do navegador e tente novamente.";
      list.replaceChildren(empty);
    }
  }
  search?.addEventListener("input",render);
  filter?.addEventListener("change",render);
  sort?.addEventListener("change",render);
  clear?.addEventListener("click",async()=>{
    if(!files.length||!window.confirm("Excluir todos os arquivos da biblioteca local? Essa ação não remove os arquivos dos históricos do chat."))return;
    clear.disabled=true;
    try{
      await clearGeneratedLibrary();
      files=[];
      render();
      setNotice("Biblioteca esvaziada.");
    }catch(error){
      setNotice(error.message||"Falha ao limpar a biblioteca.","error");
    }finally{
      clear.disabled=files.length===0;
    }
  });
  load();
}
const RESOURCE_MONITOR_REFRESH_INTERVAL_MS = 1250;
function setupFloatingResourceMonitor(){
  if(document.getElementById("ialocalResourceMonitor")||!["chat","agents"].includes(page))return;
  const root=document.createElement("section");
  root.id="ialocalResourceMonitor";
  root.className="resource-monitor-dock";
  root.dataset.state="connecting";
  root.setAttribute("aria-label","Monitor compartilhado de recursos do computador");
  root.innerHTML=`
    <div class="resource-monitor-fan-compact" data-resource-fan-compact aria-hidden="true"></div>
    <button id="resourceMonitorToggle" class="resource-monitor-toggle" type="button"
      aria-expanded="false" aria-controls="resourceMonitorContent" aria-label="Expandir monitor de recursos">
      <span class="resource-monitor-mark" aria-hidden="true"><span></span></span>
      <span class="resource-monitor-pill-metric" data-resource-tone="cpu"><small>CPU</small><strong data-resource-value="cpu">—</strong></span>
      <span class="resource-monitor-pill-divider" aria-hidden="true"></span>
      <span class="resource-monitor-pill-metric" data-resource-tone="gpu"><small>GPU</small><strong data-resource-value="gpu">—</strong></span>
      <span class="resource-monitor-pill-divider" aria-hidden="true"></span>
      <span class="resource-monitor-pill-metric" data-resource-tone="memory"><small>RAM</small><strong data-resource-value="memory">—</strong></span>
      <span class="resource-monitor-pill-divider" aria-hidden="true"></span>
      <span class="resource-monitor-pill-metric" data-resource-tone="temperature"><small>TEMP</small><strong data-resource-value="temperature">—</strong></span>
      <span class="resource-monitor-close-mark" aria-hidden="true">×</span>
    </button>
    <div id="resourceMonitorContent" class="resource-monitor-content" aria-live="polite">
      <header class="resource-monitor-heading">
        <div><span class="resource-monitor-kicker">RECURSOS DO SISTEMA</span><h2>Monitor em tempo real</h2></div>
        <span class="resource-monitor-live"><i></i> LOCAL</span>
      </header>
      <div class="resource-monitor-grid">
        <article class="resource-monitor-card" data-resource-card="cpu">
          <div class="resource-monitor-card-heading"><span class="resource-monitor-card-icon">C</span><strong>CPU</strong><b data-resource-detail="cpu">—</b></div>
        </article>
        <article class="resource-monitor-card" data-resource-card="gpu">
          <div class="resource-monitor-card-heading"><span class="resource-monitor-card-icon">G</span><strong>GPU</strong><b data-resource-detail="gpu">—</b></div>
        </article>
        <article class="resource-monitor-card" data-resource-card="memory">
          <div class="resource-monitor-card-heading"><span class="resource-monitor-card-icon">R</span><strong>RAM</strong><b data-resource-detail="memory">—</b></div>
        </article>
        <article class="resource-monitor-card" data-resource-card="temperature">
          <div class="resource-monitor-card-heading"><span class="resource-monitor-card-icon">°</span><strong>TEMP. GPU</strong><b data-resource-detail="temperature">—</b></div>
        </article>
      </div>
      <section class="resource-monitor-fan-panel" data-resource-card="fan" data-available="false" aria-label="Rotação da ventoinha da GPU">
        <span class="resource-monitor-fan-label">VENTOINHA GPU</span>
        <div class="resource-monitor-fan-gauge" data-resource-fan-gauge>
          <svg viewBox="0 0 120 120" role="presentation" aria-hidden="true">
            <circle class="resource-monitor-fan-track" cx="60" cy="60" r="47"></circle>
            <circle class="resource-monitor-fan-progress" data-resource-fan-ring cx="60" cy="60" r="47"
              stroke-dasharray="295.31" stroke-dashoffset="295.31"></circle>
          </svg>
          <div class="resource-monitor-fan-center">
            <svg class="resource-monitor-fan-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor"
              stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="M12 10.1c-1.2-1.4-1.8-3.2-1.2-4.9.4-1.2 1.8-1.6 2.7-.7 1.2 1.2.9 3.5-.3 5.4"></path>
              <path d="M13.8 12c1.8-.7 3.7-.4 5 .8.9.9.6 2.3-.5 2.7-1.6.6-3.7-.5-5.1-2.5"></path>
              <path d="M10.8 13.2c-.6 1.9-2 3.1-3.8 3.4-1.3.2-2.3-.9-1.8-2.1.6-1.7 2.7-2.7 5.4-2.5"></path>
              <circle cx="12" cy="12" r="1.55"></circle>
            </svg>
            <strong data-resource-fan-rpm>— RPM</strong>
            <small data-resource-fan-percent>—</small>
          </div>
        </div>
      </section>
      <footer class="resource-monitor-footer"><span data-resource-status role="status">Conectando ao IAlocal Agent…</span><span>Coleta local · somente leitura</span></footer>
    </div>`;
  document.body.appendChild(root);
  const compactFanHost=root.querySelector("[data-resource-fan-compact]");
  const expandedFanGauge=root.querySelector("[data-resource-fan-gauge]");
  const compactFanGauge=expandedFanGauge.cloneNode(true);
  compactFanGauge.classList.add("resource-monitor-fan-gauge-compact");
  compactFanGauge.removeAttribute("aria-label");
  compactFanHost.appendChild(compactFanGauge);
  window.requestAnimationFrame(()=>root.classList.add("is-visible"));

  const toggle=root.querySelector("#resourceMonitorToggle");
  const content=root.querySelector("#resourceMonitorContent");
  const composerId=page==="agents"?"agentTeamRunForm":"chatForm";
  const workbench=page==="agents"?document.getElementById("agentTeamConsole"):null;
  let hovered=false,focused=false,pinned=false,hoverSuppressed=false,refreshing=false;
  let hoverOriginRect=null,hoverHandoffRect=null;
  let pollTimer=null,requestController=null,resizeObserver=null,observedComposer=null;
  const valueNodes=new Map(Array.from(root.querySelectorAll("[data-resource-value]")).map(node=>[node.dataset.resourceValue,node]));
  const detailNodes=new Map(Array.from(root.querySelectorAll("[data-resource-detail]")).map(node=>[node.dataset.resourceDetail,node]));
  const statusNode=root.querySelector("[data-resource-status]");
  const fanCard=root.querySelector('[data-resource-card="fan"]');
  const fanGauges=Array.from(root.querySelectorAll("[data-resource-fan-gauge]"));
  const fanRings=Array.from(root.querySelectorAll("[data-resource-fan-ring]"));
  const fanRpmNodes=Array.from(root.querySelectorAll("[data-resource-fan-rpm]"));
  const fanPercentNodes=Array.from(root.querySelectorAll("[data-resource-fan-percent]"));
  const fanCircumference=2*Math.PI*47;
  const endpoint="http://127.0.0.1:47653/v1/telemetry/resources";

  function pointInsideRect(rect,x,y){
    return Boolean(rect&&Number.isFinite(x)&&Number.isFinite(y)
      &&x>=rect.left-1&&x<=rect.right+1&&y>=rect.top-1&&y<=rect.bottom+1);
  }
  function unionRects(first,second){
    if(!first)return second?{...second}:null;
    if(!second)return {...first};
    return {
      left:Math.min(first.left,second.left),
      top:Math.min(first.top,second.top),
      right:Math.max(first.right,second.right),
      bottom:Math.max(first.bottom,second.bottom)
    };
  }
  function clearHoverHandoff(){
    hoverOriginRect=null;
    hoverHandoffRect=null;
  }
  function handleHoverHandoff(event){
    if(!hoverHandoffRect||pinned||focused||event.pointerType==="touch")return;
    const currentRect=root.getBoundingClientRect();
    hoverHandoffRect=unionRects(hoverHandoffRect,currentRect);
    if(pointInsideRect(currentRect,event.clientX,event.clientY)){
      clearHoverHandoff();
      hovered=true;
      return;
    }
    if(pointInsideRect(hoverHandoffRect,event.clientX,event.clientY))return;
    clearHoverHandoff();
    hovered=false;
    hoverSuppressed=false;
    syncExpanded();
  }

  function resolveComposer(){
    const current=document.getElementById(composerId);
    if(current!==observedComposer){
      if(resizeObserver&&observedComposer)resizeObserver.unobserve(observedComposer);
      observedComposer=current;
      if(resizeObserver&&observedComposer)resizeObserver.observe(observedComposer);
    }
    return observedComposer;
  }
  function syncDockPosition(){
    // Agents initialization can replace the composer node after this dock
    // is mounted. Resolve the live element on every geometry pass instead
    // of retaining a detached node from the first render.
    const composer=resolveComposer();
    const desktopDock=window.matchMedia("(min-width: 1240px)").matches;
    const agentsDock=page==="agents"&&window.matchMedia("(min-width: 960px)").matches;
    const sidePlacement=(page==="chat"&&desktopDock)||agentsDock;
    const progressRail=page==="agents"&&workbench
      ?workbench.querySelector(".agents-team-progress-rail:not([hidden])"):null;
    const hasTeamProgress=Boolean(progressRail);
    root.dataset.placement=sidePlacement?"side":"center";
    root.dataset.agentsMode=String(page==="agents");
    root.dataset.agentsProgress=String(hasTeamProgress);

    // On active Agent sessions, fit the floating resource dock inside the
    // monitor's right-hand lane so it never spills over the conversation.
    // The lower resource lane exists only while the team rail is beside the
    // conversation. On stacked/mobile layouts, the resource dock follows the
    // same centered sizing and viewport clearance as the normal Chat page.
    const sideProgressRail=sidePlacement?progressRail:null;
    if(sideProgressRail){
      const railRect=sideProgressRail.getBoundingClientRect();
      const viewportRight=document.documentElement.clientWidth||window.innerWidth;
      const resourceWidth=Math.max(180,Math.floor(railRect.width-24));
      const endInset=Math.max(12,Math.ceil(viewportRight-railRect.right+12));
      document.body.style.setProperty("--agents-resource-monitor-width",resourceWidth+"px");
      document.body.style.setProperty("--agents-resource-monitor-end-inset",endInset+"px");
    }else if(page==="agents"){
      document.body.style.removeProperty("--agents-resource-monitor-width");
      document.body.style.removeProperty("--agents-resource-monitor-end-inset");
      document.body.style.removeProperty("--agents-resource-monitor-max-height");
      document.body.style.removeProperty("--agents-resource-monitor-rail-max-height");
    }

    const rect=composer&&composer.getBoundingClientRect();
    // Keep Chat's established visibility threshold; Agents also needs the
    // exact viewport intersection because short landscape screens can place
    // the sticky composer in the final 60px of the viewport.
    const composerInView=Boolean(rect&&rect.top>120&&rect.top<window.innerHeight-60);
    const composerVisible=Boolean(rect&&rect.bottom>0&&rect.top<window.innerHeight);
    const expandedDock=root.classList.contains("is-expanded");
    const composerClearance=12;
    // Always evaluate the dock at its natural bottom anchor first. Measuring
    // its previous inline offset can produce a false "no overlap" after a
    // resize, then move the dock back over the composer in the same pass.
    let bottom=18;
    const applyDockBottom=()=>{
      root.style.insetBlockEnd="calc("+bottom+"px + env(safe-area-inset-bottom,0px))";
    };
    applyDockBottom();
    const dockRect=root.getBoundingClientRect();
    // Include the intended 12px visual gutter. Strict rectangle intersection
    // misses the common case where the side dock starts exactly at the
    // composer's right edge, leaving two controls visually touching.
    const sideDockSharesComposerLane=Boolean(
      page==="agents"&&rect
      &&dockRect.left<rect.right+composerClearance
      &&dockRect.right>rect.left-composerClearance
    );
    const dockOverlapsComposer=Boolean(
      rect&&dockRect.left<rect.right&&dockRect.right>rect.left
      &&dockRect.top<rect.bottom&&dockRect.bottom>rect.top
    );
    const dockNearComposer=Boolean(
      rect&&dockRect.left<rect.right+composerClearance
      &&dockRect.right>rect.left-composerClearance
      &&dockRect.top<rect.bottom+composerClearance
      &&dockRect.bottom>rect.top-composerClearance
    );
    const expandedSideDockNeedsLane=Boolean(
      sideDockSharesComposerLane&&composerVisible&&expandedDock
    );
    // Move the side dock when it enters the composer's 12px clearance zone,
    // even if the two boxes only touch at one edge. This is especially
    // important on low-height landscape viewports.
    const shouldAvoid=page==="agents"
      ?dockOverlapsComposer||expandedSideDockNeedsLane||dockNearComposer||(!sidePlacement&&composerVisible)
      :composerInView&&!sidePlacement;
    if(shouldAvoid)bottom=Math.max(18,window.innerHeight-rect.top+composerClearance);
    applyDockBottom();

    if(shouldAvoid&&page==="agents"){
      const placedDockBottom=root.getBoundingClientRect().bottom;
      const currentComposerTop=composer.getBoundingClientRect().top;
      const clearanceCorrection=Math.ceil(placedDockBottom-currentComposerTop+12);
      if(clearanceCorrection>0){
        bottom+=clearanceCorrection;
        applyDockBottom();
      }
    }

    // Preserve the team's 50vh upper lane. The floating resource monitor
    // yields the lower lane and scrolls internally if its content is taller.
    if(sideProgressRail){
      const dockAfterPlacement=root.getBoundingClientRect();
      const railRect=sideProgressRail.getBoundingClientRect();
      const overlapsHorizontally=dockAfterPlacement.left<railRect.right&&dockAfterPlacement.right>railRect.left;
      if(overlapsHorizontally){
        const availableHeight=Math.max(0,Math.floor(window.innerHeight-railRect.bottom-18-16));
        document.body.style.setProperty("--agents-resource-monitor-max-height",availableHeight+"px");
      }else{
        document.body.style.removeProperty("--agents-resource-monitor-max-height");
      }
      document.body.style.removeProperty("--agents-resource-monitor-rail-max-height");
    }
  }
  let dockPositionSyncFrame=0;
  function scheduleDockPositionSync(){
    if(dockPositionSyncFrame)window.cancelAnimationFrame(dockPositionSyncFrame);
    dockPositionSyncFrame=window.requestAnimationFrame(()=>{
      dockPositionSyncFrame=window.requestAnimationFrame(()=>{
        dockPositionSyncFrame=0;
        syncDockPosition();
      });
    });
  }
  function measureExpandedHeight(){
    const borderHeight=Math.max(0,root.offsetHeight-root.clientHeight)||2;
    root.style.setProperty("--resource-monitor-expanded-height",Math.max(58,Math.ceil(content.scrollHeight+borderHeight))+"px");
  }
  function syncExpanded(){
    const expanded=hovered||focused||pinned;
    const wasExpanded=root.classList.contains("is-expanded");
    if(expanded&&!wasExpanded){
      root.style.height="58px";
      root.classList.add("is-expanded");
      measureExpandedHeight();
      void root.offsetHeight;
      root.style.removeProperty("height");
    }else if(!expanded&&wasExpanded){
      root.classList.remove("is-expanded");
    }
    toggle.setAttribute("aria-expanded",String(expanded));
    toggle.setAttribute("aria-label",expanded?"Recolher monitor de recursos":"Expandir monitor de recursos");
    if(expanded!==wasExpanded)syncDockPosition();
  }
  function closePanel(){
    clearHoverHandoff();
    pinned=false;hovered=false;focused=false;
    // Suppress hover only while the pointer is physically inside the panel.
    // Programmatic and keyboard closes must not leave hover disabled forever.
    hoverSuppressed=root.matches(":hover");
    if(document.activeElement&&root.contains(document.activeElement))document.activeElement.blur();
    syncExpanded();
  }
  root.addEventListener("pointerenter",event=>{
    if(event.pointerType==="touch"||hoverSuppressed)return;
    clearHoverHandoff();
    hoverOriginRect=root.getBoundingClientRect();
    hovered=true;syncExpanded();
  });
  root.addEventListener("pointerleave",event=>{
    // Expanding can move the dock away from the stationary pointer to clear
    // the composer. Treat the old trigger and its new position as one hover
    // region until the pointer reaches the panel or actually leaves that region.
    if(event.pointerType!=="touch"&&!pinned&&!focused
      &&pointInsideRect(hoverOriginRect,event.clientX,event.clientY)){
      const currentRect=root.getBoundingClientRect();
      if(!pointInsideRect(currentRect,event.clientX,event.clientY)){
        hoverHandoffRect=unionRects(hoverOriginRect,currentRect);
        return;
      }
    }
    clearHoverHandoff();
    hovered=false;hoverSuppressed=false;syncExpanded();
  });
  document.addEventListener("pointermove",handleHoverHandoff,{passive:true});
  root.addEventListener("focusin",()=>{clearHoverHandoff();focused=true;syncExpanded();});
  root.addEventListener("focusout",event=>{
    if(event.relatedTarget&&root.contains(event.relatedTarget))return;
    focused=false;syncExpanded();
  });
  toggle.addEventListener("click",()=>{
    if(pinned){closePanel();toggle.blur();}
    else{clearHoverHandoff();pinned=true;hoverSuppressed=false;syncExpanded();}
  });
  root.addEventListener("keydown",event=>{
    if(event.key!=="Escape")return;
    event.preventDefault();closePanel();toggle.blur();
  });
  document.addEventListener("pointerdown",event=>{
    if(!root.contains(event.target)&&root.classList.contains("is-expanded"))closePanel();
  });
  if(typeof ResizeObserver==="function"){
    resizeObserver=new ResizeObserver(()=>{
      if(root.classList.contains("is-expanded"))measureExpandedHeight();
      syncDockPosition();
    });
    resizeObserver.observe(root);
    resizeObserver.observe(content);
    resolveComposer();
    const progressRail=workbench&&workbench.querySelector(".agents-team-progress-rail");
    if(progressRail)resizeObserver.observe(progressRail);
  }
  window.addEventListener("resize",()=>{
    syncDockPosition();
    scheduleDockPositionSync();
  },{passive:true});
  window.addEventListener("scroll",scheduleDockPositionSync,{passive:true,capture:true});
  document.addEventListener("transitionend",scheduleDockPositionSync,true);
  let workbenchObserver=null;
  if(workbench&&typeof MutationObserver==="function"){
    workbenchObserver=new MutationObserver(records=>{
      const previousComposer=observedComposer;
      const currentComposer=resolveComposer();
      const composerChanged=currentComposer!==previousComposer;
      const layoutAttributeChanged=records.some(record=>record.type==="attributes");
      // Child-list changes can move the composer without resizing it (for
      // example, when conversation history is inserted above it).
      if(composerChanged||layoutAttributeChanged||records.some(record=>record.type==="childList"))scheduleDockPositionSync();
    });
    workbenchObserver.observe(workbench,{
      attributes:true,
      attributeFilter:["class"],
      childList:true,
      subtree:true
    });
    const progressRail=workbench.querySelector(".agents-team-progress-rail");
    if(progressRail)workbenchObserver.observe(progressRail,{attributes:true,attributeFilter:["hidden"]});
  }

  const readFiniteMetric=value=>{
    if(value===null||value===undefined||value===""||(typeof value!=="number"&&typeof value!=="string"))return NaN;
    return Number(value);
  };
  const formatPercent=value=>{
    const number=readFiniteMetric(value);
    return !Number.isFinite(number)||number<0||number>100
      ?"—":Math.round(number)+"%";
  };
  const formatTemperature=value=>{
    const number=readFiniteMetric(value);
    return !Number.isFinite(number)||number<0||number>150
      ?"—":number.toLocaleString("pt-BR",{maximumFractionDigits:1})+"°C";
  };
  function renderPercent(key,value){
    const text=formatPercent(value);
    valueNodes.get(key).textContent=text;
    detailNodes.get(key).textContent=text;
    const number=readFiniteMetric(value);
    const valid=Number.isFinite(number)&&number>=0&&number<=100;
    const card=root.querySelector('[data-resource-card="'+key+'"]');
    if(card)card.dataset.available=String(valid);
  }
  function renderFanSnapshot(fan){
    const rpm=readFiniteMetric(fan&&fan.rpm);
    const maxRpm=readFiniteMetric(fan&&fan.max_rpm);
    const hasRpm=Number.isFinite(rpm)&&rpm>=0;
    const hasCeiling=Number.isFinite(maxRpm)&&maxRpm>0;
    const percentage=hasRpm&&hasCeiling?(rpm/maxRpm)*100:NaN;
    const hasPercentage=Number.isFinite(percentage)&&percentage>=0;
    const rpmLabel=hasRpm?Math.round(rpm).toLocaleString("pt-BR")+" RPM":"— RPM";
    const percentageLabel=hasPercentage
      ?percentage.toLocaleString("pt-BR",{maximumFractionDigits:1})+"% do teto"
      :hasRpm?"Teto de RPM indisponível":"Tacômetro indisponível";
    const boundedPercentage=hasPercentage?Math.min(100,Math.max(0,percentage)):0;
    const dashOffset=String(fanCircumference*(1-boundedPercentage/100));
    const gaugeLabel=hasPercentage
      ?Math.round(rpm).toLocaleString("pt-BR")+" RPM, "+percentage.toLocaleString("pt-BR",{maximumFractionDigits:1})+"% do teto configurado"
      :percentageLabel;
    fanRpmNodes.forEach(node=>{node.textContent=rpmLabel;});
    fanPercentNodes.forEach(node=>{node.textContent=percentageLabel;});
    fanRings.forEach(ring=>{ring.setAttribute("stroke-dashoffset",dashOffset);});
    fanGauges.forEach(gauge=>{
      gauge.dataset.available=String(hasRpm&&hasCeiling);
      gauge.dataset.overLimit=String(hasPercentage&&percentage>100);
      gauge.setAttribute("aria-label",gaugeLabel);
    });
    fanCard.dataset.available=String(hasRpm&&hasCeiling);
    fanCard.dataset.overLimit=String(hasPercentage&&percentage>100);
  }
  function renderSnapshot(data){
    const cpu=data.cpu||{},gpu=data.gpu||null,memory=data.memory||{};
    renderPercent("cpu",cpu.usage_percent);
    renderPercent("gpu",gpu?gpu.utilization_percent:null);
    renderPercent("memory",memory.usage_percent);
    const gpuCard=root.querySelector('[data-resource-card="gpu"]');
    if(gpuCard){
      const detail=[];
      const vramUsed=readFiniteMetric(gpu&&gpu.vram_used_bytes);
      const vramTotal=readFiniteMetric(gpu&&gpu.vram_total_bytes);
      const vramFree=readFiniteMetric(gpu&&gpu.vram_available_bytes);
      const gttUsed=readFiniteMetric(gpu&&gpu.gtt_used_bytes);
      const gttTotal=readFiniteMetric(gpu&&gpu.gtt_total_bytes);
      const formatGiB=value=>(value/1073741824).toLocaleString("pt-BR",{minimumFractionDigits:2,maximumFractionDigits:2})+" GiB";
      if(Number.isFinite(vramUsed)&&vramUsed>=0&&Number.isFinite(vramTotal)&&vramTotal>0){
        detail.push("VRAM "+formatGiB(vramUsed)+" / "+formatGiB(vramTotal)+
          (Number.isFinite(vramFree)&&vramFree>=0?" · livre "+formatGiB(vramFree):""));
      }
      if(Number.isFinite(gttUsed)&&gttUsed>=0&&Number.isFinite(gttTotal)&&gttTotal>0){
        detail.push("GTT "+formatGiB(gttUsed)+" / "+formatGiB(gttTotal));
      }
      const gpuClock=readFiniteMetric(gpu&&gpu.gpu_clock_mhz);
      const memoryClock=readFiniteMetric(gpu&&gpu.memory_clock_mhz);
      if(Number.isFinite(gpuClock)&&gpuClock>0)detail.push("SCLK "+Math.round(gpuClock)+" MHz");
      if(Number.isFinite(memoryClock)&&memoryClock>0)detail.push("MCLK "+Math.round(memoryClock)+" MHz");
      const power=readFiniteMetric(gpu&&gpu.power_w);
      if(Number.isFinite(power)&&power>=0)detail.push(power.toLocaleString("pt-BR",{maximumFractionDigits:1})+" W");
      const sensors=Array.isArray(gpu&&gpu.temperature_sensors)?gpu.temperature_sensors:[];
      const memorySensor=sensors.find(sensor=>sensor&&sensor.label==="mem");
      const memoryTemperature=readFiniteMetric(memorySensor&&memorySensor.temperature_celsius);
      if(Number.isFinite(memoryTemperature)&&memoryTemperature>=0&&memoryTemperature<=150){
        detail.push("VRAM temp "+formatTemperature(memoryTemperature));
      }
      const detailText=detail.length?detail.join(" · "):"Telemetria detalhada indisponível";
      gpuCard.title=detailText;
      gpuCard.setAttribute("aria-label","GPU · "+detailText);
    }
    const rawTemperature=gpu&&gpu.temperature_celsius;
    const temperatureValue=readFiniteMetric(rawTemperature);
    const temperature=formatTemperature(rawTemperature);
    valueNodes.get("temperature").textContent=temperature;
    detailNodes.get("temperature").textContent=temperature;
    const tempCard=root.querySelector('[data-resource-card="temperature"]');
    tempCard.dataset.available=String(Number.isFinite(temperatureValue)&&temperatureValue>=0&&temperatureValue<=150);
    renderFanSnapshot(data.fan||null);
    const generated=Date.parse(data.generated_at||"");
    const time=Number.isFinite(generated)?new Date(generated).toLocaleTimeString("pt-BR"):"";
    statusNode.textContent="Atualizado"+(time?" às "+time:"")+" · Agent local";
    root.dataset.state="online";
  }
  async function refresh(){
    if(refreshing||document.hidden)return;
    refreshing=true;
    requestController=new AbortController();
    const timeout=window.setTimeout(()=>requestController&&requestController.abort(),2200);
    try{
      const response=await fetch(endpoint,{
        method:"GET",mode:"cors",credentials:"omit",cache:"no-store",signal:requestController.signal,
        headers:{"X-IAlocal-Client":"web-v1"},targetAddressSpace:"loopback"
      });
      const data=await response.json();
      if(!response.ok)throw new Error(data.error||("HTTP "+response.status));
      if(!data||data.scope!=="local-read-only"||!data.cpu||!data.memory)throw new Error("invalid_resource_telemetry");
      renderSnapshot(data);
    }catch(error){
      statusNode.textContent=error&&error.name==="AbortError"
        ?"Agent local demorou a responder":"Telemetria indisponível · verifique o Agent local";
      root.dataset.state="offline";
      for(const key of ["cpu","gpu","memory"]){
        valueNodes.get(key).textContent="—";detailNodes.get(key).textContent="—";
        const card=root.querySelector('[data-resource-card="'+key+'"]');
        if(card)card.dataset.available="false";
      }
      valueNodes.get("temperature").textContent="—";detailNodes.get("temperature").textContent="—";
      root.querySelector('[data-resource-card="temperature"]').dataset.available="false";
      renderFanSnapshot(null);
    }finally{
      window.clearTimeout(timeout);requestController=null;refreshing=false;
    }
  }
  syncDockPosition();
  scheduleDockPositionSync();
  pollTimer=window.setInterval(()=>void refresh(),RESOURCE_MONITOR_REFRESH_INTERVAL_MS);
  document.addEventListener("visibilitychange",()=>{if(!document.hidden)void refresh();});
  window.addEventListener("beforeunload",()=>{
    if(pollTimer!==null)window.clearInterval(pollTimer);
    if(requestController)requestController.abort();
    document.removeEventListener("pointermove",handleHoverHandoff);
    if(resizeObserver)resizeObserver.disconnect();
    if(workbenchObserver)workbenchObserver.disconnect();
  },{once:true});
  syncExpanded();
  void refresh();
}
async function initialize(){
  applyReducedTransparencyPreference();
  // Paint local SVGs before any network-backed preference loading can delay the UI.
  renderNavigationIcons();
  await loadLocalSettings();
  applyChatFontSize();
  setupCodehubNavigation();
  setupEngineNavigation();
  const title=titles[page]||titles.home;
  const heading=$("pageHeading");
  if(heading&&page!=="home")heading.textContent=title[1];
  const subtitle=$("pageDescription");
  if(subtitle&&page!=="home")subtitle.textContent=title[2];
  const eyebrow=$("pageEyebrow");if(eyebrow)eyebrow.textContent=page==="home"?"AMBIENTE DE IA LOCAL":"INVENTÁRIO / "+title[0].toUpperCase();
  const crumb=$("breadcrumbCurrent");if(crumb)crumb.textContent=title[0];
  document.title="IAlocal — "+title[0];
  setupSidebar();setupCopyButton();
  if(page==="chat"||page==="agents")setupFloatingResourceMonitor();
  if(page==="codehub"){if(typeof window.setupCodehubPage==="function")void window.setupCodehubPage();return;}
  if(page==="agents"){setupAgentsPage();return;}
  if(page==="engine")return;
  const payload=getInventory();
  if(page==="models"){
    const refreshButton=$("modelsRefreshButton");
    if(refreshButton)refreshButton.addEventListener("click",()=>void scanComputer({automatic:false,redirectToOverview:false}));
    setupLlamaRuntimePanel();
  }

  if(page==="setup"){setupSetupPage();startAutomaticInventoryScan(payload);return;}
  if(page==="store"){setupModelStore();setupUniversalCatalog();setupMediaModelCatalog();setupExperimentalModels();startAutomaticInventoryScan(payload);return;}
  if(page==="model"){setupModelDetail();startAutomaticInventoryScan(payload);return;}
  if(page==="library"){setupLibrary();startAutomaticInventoryScan(payload);return;}
  if(page==="chat"){setupChat();startAutomaticInventoryScan(payload);return;}
  if(page==="home"){setupHome(payload);startAutomaticInventoryScan(payload);return;}

  if(payload&&payload.mode==="agent"){
    renderCurrentPage(payload);
  }else if(payload&&payload.mode==="direct"&&page==="executors"){
    const pageData=$("pageData"),pageContent=$("pageContent");
    if(pageData)pageData.hidden=false;
    if(pageContent)pageContent.hidden=true;
    const target=$("executorList");
    const active=payload.data.direct||[];
    if(target)target.innerHTML=active.map(item=>'<div class="executor-row"><div class="executor-name">'+esc(item.service.name)+'</div><span class="status '+(item.online?"ok":"")+'">'+(item.online?"API acessível":"Não detectado")+'</span></div>').join("");
    const count=$("executorCount");if(count)count.textContent=active.filter(item=>item.online).length+" APIs acessíveis";
    const notice=$("pageNotice");if(notice)notice.textContent="Resultado limitado às APIs ativas. Instale o agente para obter o inventário completo.";
    setAgentStatus(false,"","","Agente necessário");
  }else if(payload&&payload.mode==="direct"){
    showInventoryRequired();
    setPageNotice("O inventário completo exige o IAlocal Agent; APIs acessíveis não fornecem dados de discos e modelos armazenados.");
  }else{
    showInventoryScanning();
  }
  startAutomaticInventoryScan(payload);
  const modelList=$("modelList");
  if(modelList)modelList.addEventListener("click",event=>{
    const inspectButton=event.target.closest("[data-inspect-gguf]");
    if(inspectButton){void inspectGgufModel(inspectButton);return;}
    const hashButton=event.target.closest("[data-hash-gguf]");
    if(hashButton){void hashGgufModel(hashButton);return;}
    const button=event.target.closest("[data-remove-id]");
    if(button)removeModel(button.dataset.removeId,button.dataset.removeSource,button.dataset.removeLabel,button,button.dataset.removeLocation||null);
  });
}
initialize();
