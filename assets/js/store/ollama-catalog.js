// Catálogo Ollama e pacote de desenvolvimento.
import {CHAT_MODELS_URL, MODEL_PULL_URL} from "../core/config.js";
import {$} from "../core/dom.js";
import {DEVELOPMENT_AGENT_PACK_MODELS, MODEL_FAMILY_BRANDS, MODEL_STORE_CATALOG} from "./catalog-data.js";
import {
  createStoreModelCard,
  formatBytes,
  formatStoreCardMemory,
  getModelCompatibilityGuidance,
  getModelRuntimeGuidance,
  storeCardStatusTitle
} from "./model-card.js";
import {consumeOllamaPullStream, ollamaPullErrorMessage, renderOllamaPullProgress} from "./ollama-pull.js";
import {setupStoreDownloadOverlay} from "./download-dock.js";

export function setupModelStore(){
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
  const listeners=new Set();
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
    listeners.forEach(listener=>listener());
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
  // Contrato para outras seções da Loja que instalam pela mesma fila do Ollama.
  return {
    pullModel,
    subscribe(listener){listeners.add(listener);return ()=>listeners.delete(listener);},
    getState:()=>({
      canPull:pullSupported&&ollamaOnline&&!pulling,
      blockedReason:pulling?"Aguarde o download atual terminar.":!agentAvailable?"Conecte o IAlocal Agent para baixar."
        :!pullSupported?"Atualize o IAlocal Agent na página Configuração.":"Inicie o Ollama na página Configuração.",
      isInstalled:name=>installed.has(name),
      pullStatus:name=>ollamaStates.get(name)?.status||""
    })
  };
}
