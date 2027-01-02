// Página de detalhes do modelo.
import {MODEL_PULL_URL} from "../core/config.js";
import {$} from "../core/dom.js";
import {ensureMediaAgentVersion} from "../inventory/inventory-store.js";
import {MODEL_STORE_CATALOG} from "./catalog-data.js";
import {MEDIA_MODEL_CATALOG} from "./media-catalog-data.js";
import {
  appendModelBrandFallback,
  appendModelBrandVisual,
  appendModelGuidanceMeta,
  formatBytes,
  getModelCompatibilityGuidance,
  getModelRuntimeGuidance
} from "./model-card.js";
import {consumeOllamaPullStream, ollamaPullErrorMessage, renderOllamaPullProgress} from "./ollama-pull.js";

function formatModelParameterCount(value){const count=Number(value);if(!Number.isFinite(count)||count<=0)return "";if(count>=1e9)return (count/1e9).toFixed(2)+"B";if(count>=1e6)return (count/1e6).toFixed(1)+"M";if(count>=1e3)return (count/1e3).toFixed(1)+"K";return String(Math.round(count));}

export function setupModelDetail(){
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
