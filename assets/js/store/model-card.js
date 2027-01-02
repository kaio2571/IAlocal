// Cartões, compatibilidade e orientação de modelos.
import {lucideSvg} from "../core/icons.js";
import {MODEL_BRAND_ICONS, MODEL_BRAND_MONOGRAMS} from "./catalog-data.js";

export function appendModelBrandFallback(mark,brand){const key=String(brand||"").toLowerCase();const fallback=document.createElement("span");fallback.className="model-brand-monogram";fallback.textContent=MODEL_BRAND_MONOGRAMS[key]||key.slice(0,2).toUpperCase()||"?";mark.replaceChildren(fallback);}
export function appendModelBrandVisual(mark,brand){const key=String(brand||"").toLowerCase();const source=MODEL_BRAND_ICONS[key];if(!source){appendModelBrandFallback(mark,key);return;}const logo=document.createElement("img");logo.className="model-brand-logo";logo.alt="";logo.loading="lazy";logo.decoding="async";logo.dataset.localBrandAsset=key;logo.addEventListener("error",()=>appendModelBrandFallback(mark,key),{once:true});logo.src=source;mark.replaceChildren(logo);}

export function formatBytes(value){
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

export function getModelCompatibilityGuidance(result,requirements={},confidence="catalog_reference"){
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
export function appendModelGuidanceMeta(container,guidance,runtimeMessage=""){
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

export function formatStoreCardMemory(value,estimated=false){
 const number=Number(value);
 if(!Number.isFinite(number)||number<=0)return "Não informada";
 return (estimated?"~":"")+number.toLocaleString("pt-BR",{maximumFractionDigits:1})+" GB";
}
export function storeCardStatusTitle(guidance,runtimeMessage=""){
 return [
  guidance&&guidance.reason,
  guidance&&guidance.pressure,
  guidance&&guidance.processingLabel?"Processamento: "+guidance.processingLabel:"",
  guidance&&guidance.confidenceLabel,
  runtimeMessage
 ].filter(Boolean).join("\n");
}
export function createStoreModelCard(options={}){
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

export function getModelRuntimeGuidance(kind,item,state={},environment={}){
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
