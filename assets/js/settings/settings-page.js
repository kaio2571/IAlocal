// Controlador da Configuração: runtime, perfil Ollama e instalação dos painéis.
import {OLLAMA_OPTIMIZATION_URL, RUNTIME_ACTION_URL, SETUP_STATUS_URL} from "../core/config.js";
import {$, bytes} from "../core/dom.js";
import {setAgentStatus} from "../shell/agent-status.js";
import {installEnvironmentSettings} from "./environment.js";
import {installVoiceSettings} from "./voice.js";
import {installAppearanceSettings} from "./appearance.js";
import {installGpuPowerSettings} from "./gpu-power.js";
import {installGpuFanSettings} from "./gpu-fan.js";
import {installUpdateSettings} from "./updates.js";

export function setupSetupPage(){
  // Estado e operações compartilhados entre os recursos desta página.
  const setup={};
  Object.assign(setup,{setNotice,setSettingsFeedback});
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
  const settingsPersistenceCopy=$("settingsPersistenceCopy");
  const settingsPersistencePath=$("settingsPersistencePath");
  if(!notice||!checks||!runtimeInfo||!refresh)return;
  installEnvironmentSettings(setup);
  installVoiceSettings(setup);
  installAppearanceSettings(setup);
  installGpuPowerSettings(setup);
  installGpuFanSettings(setup);
  installUpdateSettings(setup);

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
  refresh.addEventListener("click",()=>{void refreshStatus();void setup.refreshEnvironmentProvisioner();});
  if(settingsPersistenceCopy&&settingsPersistencePath)settingsPersistenceCopy.addEventListener("click",async()=>{
    try{
      await navigator.clipboard.writeText(settingsPersistencePath.textContent||"");
      settingsPersistenceCopy.textContent="Caminho copiado";
    }catch{
      settingsPersistenceCopy.textContent="Não foi possível copiar";
    }
    window.setTimeout(()=>{settingsPersistenceCopy.textContent="Copiar caminho";},1800);
  });
  if(ollamaOptimizationApply)ollamaOptimizationApply.addEventListener("click",()=>ollamaOptimizationAction("apply"));
  if(ollamaOptimizationRestore)ollamaOptimizationRestore.addEventListener("click",()=>ollamaOptimizationAction("restore"));
  [ollamaKvCacheType,ollamaNumParallel,ollamaGpuOverhead].forEach(control=>{
    control?.addEventListener("change",updateOllamaOptimizationFeedback);
  });
  if(start)start.addEventListener("click",()=>runtimeAction("start"));
  if(stop)stop.addEventListener("click",()=>runtimeAction("stop"));
  if(restart)restart.addEventListener("click",()=>runtimeAction("restart"));
  setup.refreshVoiceSettings();
  refreshStatus();
  setup.refreshEnvironmentProvisioner();
  setup.environmentRefresh?.addEventListener("click",setup.refreshEnvironmentProvisioner);
  setup.checkUpdates();
  setup.refreshGpuPower();
  void setup.refreshGpuFan(true);
  window.setInterval(()=>{if(!document.hidden&&!setup.gpuFanBusy)void setup.refreshGpuFan(false);},5000);
}
