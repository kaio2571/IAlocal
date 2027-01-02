// Modelos: seletor, disponibilidade e troca.
import {
  CHAT_BACKEND_PREFERENCE_KEY,
  CHAT_MODELS_URL,
  CHAT_MODEL_READINESS_GRACE_MS,
  CHAT_MODEL_SWITCH_URL,
  EXPERIMENTAL_MODELS_STATUS_URL
} from "../core/config.js";
import {$, bytes, safeGet, safeSet} from "../core/dom.js";
import {setAgentStatus} from "../shell/agent-status.js";

export function installChatModels(chat){
  const {select,refresh,runtime,attachmentInput,attachmentButton,state,chatBackendLabel}=chat;
  Object.assign(chat,{renderModelPicker,loadModels});
  const modelPicker=$("chatModelPicker"),modelPickerButton=$("chatModelPickerButton"),modelPickerPanel=$("chatModelPickerPanel");
  const modelPickerCurrent=$("chatModelPickerCurrent"),modelPickerList=$("chatModelPickerList");
  const modelPickerSearch=$("chatModelSearch"),modelPickerCount=$("chatModelPickerCount"),modelPickerEmpty=$("chatModelPickerEmpty");
  Object.assign(chat,{modelPickerButton,modelPickerPanel,modelPickerCurrent});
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
    const filtered=chat.availableModels.filter(item=>(String(item.label||"")+" "+String(item.name||"")+" "+chatBackendLabel(item)).toLocaleLowerCase("pt-BR").includes(query));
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
      option.disabled=(!item.ready&&!canStartRustingStrata)||chat.busy||chat.modelSwitching;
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
      status.textContent=chat.switchingModelName===item.name?"Iniciando…"
        :selected&&item.ready?"Selecionado"
          :item.ready?"Disponível"
            :canStartRustingStrata?"Iniciar":(item.availability_status||"Indisponível");
      option.append(info,status);
      option.addEventListener("click",()=>{
        if(chat.busy||chat.modelSwitching)return;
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
    if(modelPickerCount)modelPickerCount.textContent=chat.availableModels.length+" modelo(s) local(is)";
    if(modelPickerEmpty){
      modelPickerEmpty.textContent=chat.availableModels.length?"Nenhum modelo corresponde à busca.":"Nenhum modelo local encontrado. Atualize a lista ou instale um modelo pela Loja.";
      modelPickerEmpty.hidden=filtered.length>0&&chat.availableModels.length>0;
    }
    if(modelPickerButton)modelPickerButton.disabled=chat.busy||chat.modelSwitching;
    const currentModel=chat.availableModels.find(item=>item.name===select.value);
    const currentIsSpecialized=currentModel?.backend==="llama.cpp"||currentModel?.backend==="rustingstrata"||currentModel?.backend==="agent-pack";
    if(attachmentButton)attachmentButton.disabled=chat.busy||!chat.ollamaOnline||!chat.agentStreamingReady||currentIsSpecialized;
    if(attachmentInput)attachmentInput.disabled=chat.busy||!chat.ollamaOnline||!chat.agentStreamingReady||currentIsSpecialized;
    if(modelPickerCurrent){
      modelPickerCurrent.textContent=currentModel
        ?(currentModel.label||currentModel.name)+" · "+chatBackendLabel(currentModel)
        :(chat.availableModels.length?"Selecione um modelo":"Nenhum modelo disponível");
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
    if(chat.chatModelsLoading)return;
    chat.chatModelsLoading=true;
    let shouldRenderPicker=!background;
    const pickerScrollTop=modelPickerList?.scrollTop||0;
    if(!background){
      refresh.disabled=true;
      runtime.className="status";
      runtime.textContent="Verificando executores locais";
      chat.setNotice("Consultando modelos disponíveis no computador…");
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
      const previousReadyStrata=chat.availableModels.find(item=>item?.backend==="rustingstrata"&&item.ready===true);
      const preserveLastStrataReadiness=(expectedPid=null)=>{
        const cached=chat.lastRustingStrataReady;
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
            chat.lastRustingStrataReady={
              name:apiStrata.name,
              serverPid:pid,
              confirmedAt:Date.now(),
              model:{...apiStrata}
            };
          }
        }else if(installedStrataCandidate.server_running&&installedStrataCandidate.server_pid){
          const sameServer=Boolean(
            chat.lastRustingStrataReady&&
            chat.lastRustingStrataReady.name===installedStrataCandidate.name&&
            chat.lastRustingStrataReady.serverPid===installedStrataCandidate.server_pid
          );
          if(!(sameServer&&preserveLastStrataReadiness(installedStrataCandidate.server_pid))){
            chat.lastRustingStrataReady=null;
            if(apiStrata)nextModels[strataIndex]=installedStrataCandidate;
            else nextModels.push(installedStrataCandidate);
          }
        }else{
          chat.lastRustingStrataReady=null;
          if(apiStrata)nextModels[strataIndex]=installedStrataCandidate;
          else nextModels.push(installedStrataCandidate);
        }
      }else if(!strataStatus.reachable){
        const sameModel=Boolean(
          previousReadyStrata&&
          chat.lastRustingStrataReady&&
          chat.lastRustingStrataReady.name===previousReadyStrata.name
        );
        if(!(sameModel&&preserveLastStrataReadiness())){
          chat.lastRustingStrataReady=null;
          if(apiStrata?.ready!==true&&strataIndex>=0)nextModels.splice(strataIndex,1);
        }
      }else{
        // The status endpoint responded and did not verify the managed runtime
        // or model. A previously ready entry must not override this hard state.
        chat.lastRustingStrataReady=null;
        if(strataIndex>=0)nextModels.splice(strataIndex,1);
      }
      const modelListChanged=JSON.stringify(nextModels)!==JSON.stringify(chat.availableModels);
      if(modelListChanged)shouldRenderPicker=true;
      chat.availableModels=nextModels;
      chat.ollamaOnline=Boolean(data.online);
      chat.attachmentSupportReady=data.capabilities?.chat_attachments===true;
      chat.binaryUploadReady=data.capabilities?.chat_binary_uploads===true;
      chat.artifactEditSupportReady=data.capabilities?.chat_artifact_edits===true;
      const versionParts=String(data.agent?.version||"0").split(".").map(part=>Number.parseInt(part,10)||0);
      chat.agentStreamingReady=versionParts[0]>0||(versionParts[0]===0&&versionParts[1]>=9);
      setAgentStatus(true,data.agent?.version||"","Linux");
      if(!background||modelListChanged){
        select.replaceChildren();
        if(chat.availableModels.length){
          for(const item of chat.availableModels){
            const option=document.createElement("option");
            option.value=item.name;
            option.textContent=(item.label||item.name)+" · "+chatBackendLabel(item)+(item.ready?"":" · indisponível");
            option.disabled=item.ready!==true;
            select.appendChild(option);
          }
          const preference=safeGet(CHAT_BACKEND_PREFERENCE_KEY);
          const preferred=chat.availableModels.find(item=>item.ready&&(
            preference==="rustingstrata"?item.backend==="rustingstrata":
            preference==="agent-pack"?item.backend==="agent-pack":
            preference==="ollama"?item.backend!=="llama.cpp"&&item.backend!=="rustingstrata"&&item.backend!=="agent-pack":
            preference==="llama.cpp"?item.backend==="llama.cpp":
            item.backend==="llama.cpp"
          ))||
            chat.availableModels.find(item=>item.name==="qwen3.5:9b"&&item.ready)||
            chat.availableModels.find(item=>item.ready)||chat.availableModels[0];
          const saved=chat.availableModels.find(item=>item.name===state.model&&item.ready);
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
      const llamaAvailable=chat.availableModels.some(item=>item.backend==="llama.cpp"&&item.ready);
      const rustingstrataAvailable=chat.availableModels.some(item=>item.backend==="rustingstrata"&&item.ready);
      const availableBackends=[
        chat.ollamaOnline?"Ollama":"",
        llamaAvailable?"llama.cpp":"",
        rustingstrataAvailable?"RustingStrata":"",
      ].filter(Boolean);
      runtime.className="status "+(availableBackends.length?"ok":"warn");
      runtime.textContent=availableBackends.length?availableBackends.join(" + "):"Executores offline";
      if(!background){
        if(!chat.ollamaOnline&&rustingstrataAvailable){
          chat.setNotice("RustingStrata está conectado ao Chat pela API OpenAI local. O Ollama pode permanecer offline.");
        }else if(!chat.ollamaOnline&&llamaAvailable){
          chat.setNotice("O executor llama.cpp está ativo e passou no teste de inferência local. O Ollama pode permanecer offline.");
        }else if(!chat.ollamaOnline){
          chat.setNotice("O agente está conectado, mas nenhum executor de conversa validado está respondendo. Inicie um runtime na página Modelos.");
        }else if(!chat.agentStreamingReady){
          chat.setNotice("Atualize o IAlocal Agent para a versão 0.9.0 na página Configuração para habilitar o streaming e a geração longa.");
        }else if(!chat.availableModels.some(item=>item.ready)){
          chat.setNotice("O Ollama está ativo, mas nenhum modelo de conversa está pronto. Inicie um runtime instalado ou baixe um modelo pela Loja.");
        }else if((chat.activeConversation.attachments.length||chat.stagedAttachments.length)&&!chat.attachmentSupportReady){
          chat.setNotice("O Agent conectado (v"+String(data.agent?.version||"versão desconhecida")+") não anunciou suporte a anexos. Atualize o IAlocal Agent na página Configuração.");
        }else{
          const selectedModel=chat.availableModels.find(item=>item.name===select.value);
          chat.setNotice("Conectado ao executor local "+chatBackendLabel(selectedModel)+". As mensagens não passam por serviços externos.");
        }
      }
      if(!background||modelListChanged)chat.saveChatState(state);
    }catch(error){
      if(background)return;
      chat.ollamaOnline=false;chat.availableModels=[];chat.binaryUploadReady=false;chat.artifactEditSupportReady=false;
      select.replaceChildren();
      const option=document.createElement("option");
      option.value="";option.textContent="Agente local indisponível";select.appendChild(option);
      runtime.className="status warn";runtime.textContent="Agente offline";
      setAgentStatus(false,"","","Agente offline");
      chat.setNotice("Não foi possível conectar ao IAlocal Agent. Atualize ou inicie o agente local antes de conversar. ("+(error.message||"erro de conexão")+")");
      shouldRenderPicker=true;
    }finally{
      chat.chatModelsLoading=false;
      if(!background)refresh.disabled=false;
      chat.updateSendState();
      if(shouldRenderPicker){
        renderModelPicker();
        if(background&&modelPickerList)modelPickerList.scrollTop=pickerScrollTop;
      }
    }
  }
  async function applyChatModelSelection(nextModel){
    const previousModel=String(state.model||"");
    const requested=String(nextModel||"");
    const selected=chat.availableModels.find(item=>item.name===requested);
    const canStartRustingStrata=selected?.backend==="rustingstrata"&&selected.ready!==true&&
      selected.server_running!==true&&selected.availability_status==="Inicie na Loja";
    if(!requested||(requested===previousModel&&selected?.ready===true)){select.value=previousModel||requested;return;}
    if(chat.busy||chat.modelSwitching){select.value=previousModel;return;}
    if(!selected||!(selected.ready===true||canStartRustingStrata)){select.value=previousModel;return;}

    chat.modelSwitching=true;
    chat.switchingModelName=requested;
    chat.updateSendState();
    renderModelPicker();
    chat.setNotice(canStartRustingStrata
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
        chat.availableModels=chat.availableModels.map(item=>item.name===requested?readyModel:item);
        const nativeOption=Array.from(select.options).find(item=>item.value===requested);
        if(nativeOption){
          nativeOption.value=activeModelName;
          nativeOption.disabled=false;
          nativeOption.textContent=(readyModel.label||readyModel.name)+" · RustingStrata";
        }
      }
      select.value=activeModelName;
      chat.saveChatState(state);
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
      chat.setNotice((selected.backend==="agent-pack"?"Equipe de desenvolvimento selecionada. Os cinco especialistas serão carregados sob demanda. ":"Modelo selecionado. ")+released+" runner(s) Ollama liberado(s)"+
        (stopped.length?" · "+stopped.join(" e ")+" encerrado(s)":"")+
        (started.length?" · "+started.join(" e ")+" iniciado(s) e API confirmada":"")+
        ". Recursos anteriores verificados."+memoryNote);
      if(canStartRustingStrata)closeModelPicker({restoreFocus:true});
    }catch(error){
      state.model=previousModel;
      select.value=previousModel;
      chat.saveChatState(state);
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
      chat.setNotice("A troca não foi concluída. "+reason+
        " A seleção anterior foi preservada; confirme o estado do runtime antes de continuar.");
    }finally{
      chat.modelSwitching=false;
      chat.switchingModelName="";
      chat.updateSendState();
      renderModelPicker();
    }
  }
  select.addEventListener("change",()=>{void applyChatModelSelection(select.value);});
  refresh.addEventListener("click",()=>{void loadModels();void chat.refreshImageModels();});
}
