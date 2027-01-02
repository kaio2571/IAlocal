// Catálogo e downloads de modelos de mídia.
import {$} from "../core/dom.js";
import {ensureMediaAgentVersion} from "../inventory/inventory-store.js";
import {MEDIA_MODEL_CATALOG} from "./media-catalog-data.js";
import {
  createStoreModelCard,
  formatBytes,
  formatStoreCardMemory,
  getModelCompatibilityGuidance,
  getModelRuntimeGuidance,
  storeCardStatusTitle
} from "./model-card.js";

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

export function setupMediaModelCatalog(){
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
