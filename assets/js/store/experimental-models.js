// Instalador de modelos experimentais.
import {$} from "../core/dom.js";

export function setupExperimentalModels(){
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
