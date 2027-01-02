// Catálogo universal.
import {$} from "../core/dom.js";
import {
  createStoreModelCard,
  formatStoreCardMemory,
  getModelCompatibilityGuidance,
  getModelRuntimeGuidance,
  storeCardStatusTitle
} from "./model-card.js";

export function setupUniversalCatalog(){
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
