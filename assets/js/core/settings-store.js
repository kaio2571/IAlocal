// Preferências locais: leitura, sincronização com o Agent e espelho no navegador.
import {
  CHAT_AUTO_SPEAK_KEY,
  CHAT_FONT_SIZE_KEY,
  CHAT_IMAGE_EDIT_STRENGTH_KEY,
  CHAT_IMAGE_MODEL_KEY,
  CHAT_THINK_KEY,
  DEFAULT_CHAT_FONT_SIZE,
  IMAGE_GENERATION_MIRROR_KEY,
  LEGACY_IMAGE_STUDIO_PENDING_KEY,
  LOCAL_SETTINGS_PENDING_KEY,
  LOCAL_SETTINGS_URL,
  SIDEBAR_PIN_KEY
} from "./config.js";
import {$} from "./dom.js";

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
export let localSettings = {...DEFAULT_LOCAL_SETTINGS};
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
export function getImageGenerationSettings(){return normalizeImageGenerationSettings(localSettings.image_generation);}
export function saveImageGenerationSettings(patch){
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
export async function loadLocalSettings(){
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
export function saveLocalPreference(key,value){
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
export function getChatFontSize(){
  if(localSettingsLoaded)return localSettings.chat_font_size;
  return readLegacyLocalSettings().chat_font_size;
}
export function applyChatFontSize(value=getChatFontSize()){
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
