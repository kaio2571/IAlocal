// Geração, edição e referência de imagens.
import {CHAT_IMAGE_BASE_URL, CHAT_IMAGE_MODEL_KEY} from "../core/config.js";
import {safeGet} from "../core/dom.js";
import {getImageGenerationSettings, saveImageGenerationSettings} from "../core/settings-store.js";

export function installChatImages(chat){
  const {input,imageModelSelect,imageModelStatus,imageEditStrengthSelect,imageReferenceBar,
    imageReferenceLabel,imageReferenceClearButton,state}=chat;
  Object.assign(chat,{imageReferenceAvailable,updateChatImageReferenceBar,isImageGenerationRequest,
    getImageEditSource,imageModelSelection,getImageEditModelHint,imageReferenceKey,imageJsonRequest,
    renderGeneratedChatImage,refreshImageModels,ensureImageRuntime});
  let imageBackendAvailable=false;
  chat.imageGenerationReady=false;
  chat.imageRuntimeCanStart=false;
  let imageRuntimeState="unknown";
  let imageCppBackendAvailable=false;
  chat.imageCppRuntimeCanStart=false;
  let imageCppRuntimeCanBuild=false;
  let imageCppRuntimeState="unknown";
  chat.availableImageModels=[];
  const chatImageObjectUrls=new Map();
  const chatImagePendingLoads=new Map();
  Object.assign(chat,{chatImageObjectUrls});

  function imageReferenceAvailable(){
    const api=window.IAlocalChatImageGeneration;
    return api?.normalizeImageEditSource(chat.pinnedChatImageReference)||
      api?.getImageEditSource(state.messages)||null;
  }
  function updateChatImageReferenceBar(){
    if(!imageReferenceBar)return;
    const reference=window.IAlocalChatImageGeneration?.normalizeImageEditSource(chat.pinnedChatImageReference);
    imageReferenceBar.hidden=!reference;
    if(imageReferenceLabel&&reference){
      imageReferenceLabel.textContent="Referência ativa · "+reference.filename;
      imageReferenceLabel.title="O próximo pedido de edição usará exatamente este arquivo como imagem-base.";
    }
    if(input)input.placeholder=reference
      ?"Descreva o que deseja alterar nesta imagem…"
      :"Escreva sua mensagem…";
    if(imageEditStrengthSelect)imageEditStrengthSelect.disabled=chat.busy||!imageReferenceAvailable();
  }
  function setChatImageEditReference(image,modelHint=""){
    const reference=window.IAlocalChatImageGeneration?.normalizeImageEditSource(image,modelHint);
    if(!reference)return;
    chat.pinnedChatImageReference=reference;
    chat.activeConversation.imageEditReference=reference;
    chat.saveChatState(state);
    updateChatImageReferenceBar();
    chat.renderMessages();
    chat.setNotice("Imagem selecionada como referência. O próximo pedido usará esta cena como base.");
    chat.updateSendState();
    input.focus();
  }
  function clearChatImageEditReference(){
    chat.pinnedChatImageReference=null;
    chat.activeConversation.imageEditReference=null;
    chat.saveChatState(state);
    updateChatImageReferenceBar();
    chat.renderMessages();
    chat.setNotice("Seleção fixa removida. A imagem mais recente da conversa poderá ser usada automaticamente.");
    chat.updateSendState();
    input.focus();
  }
  function isImageGenerationRequest(value,messages=state.messages){
    return window.IAlocalChatImageGeneration?.isGenerationRequest(value,messages,chat.pinnedChatImageReference)===true;
  }
  function getImageEditSource(value,messages=state.messages){
    const api=window.IAlocalChatImageGeneration;
    return api?.isImageEditRequest(value,messages,chat.pinnedChatImageReference)===true
      ?api.getImageEditSource(messages,chat.pinnedChatImageReference):null;
  }
  function imageModelSelection(){
    return window.IAlocalChatImageGeneration?.resolveModelSelection(imageModelSelect?.value||"auto",chat.availableImageModels)||null;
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
        window.IAlocalChatImageGeneration.normalizeImageEditSource(chat.pinnedChatImageReference)&&
        imageReferenceKey(reference)===imageReferenceKey(chat.pinnedChatImageReference)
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
    chat.imageRuntimeCanStart=false;
    chat.imageCppRuntimeCanStart=false;
    imageCppRuntimeCanBuild=false;
    try{
      const runtime=await imageJsonRequest("/runtime");
      chat.imageRuntimeCanStart=runtime.can_start===true;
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
        diagnostics.push(chat.imageRuntimeCanStart
          ?"ComfyUI encontrado e pronto para iniciar."
          :imageRuntimeReason(runtime.reason));
      }
    }catch(error){
      diagnostics.push(error.message||"ComfyUI indisponível.");
    }
    try{
      const runtime=await imageJsonRequest("/sd-cpp/runtime");
      imageCppBackendAvailable=runtime.available===true;
      chat.imageCppRuntimeCanStart=runtime.can_start===true;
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

    chat.availableImageModels=choices;
    imageModelSelect.replaceChildren(new Option("Automático","auto"));
    for(const item of chat.availableImageModels){
      const option=document.createElement("option");
      option.value=item.value;
      option.textContent=item.experimental?item.label:item.label||item.name;
      imageModelSelect.appendChild(option);
    }
    const saved=getImageGenerationSettings().chat_model||safeGet(CHAT_IMAGE_MODEL_KEY)||"auto";
    imageModelSelect.value=chat.availableImageModels.some(item=>item.value===saved)?saved:"auto";
    chat.imageGenerationReady=chat.availableImageModels.length>0;
    imageModelSelect.disabled=!chat.imageGenerationReady||chat.busy;
    if(imageModelStatus){
      const backends=[...new Set(chat.availableImageModels.map(item=>
        item.model_type==="stable-diffusion.cpp"?"Vulkan":"ComfyUI"
      ))];
      imageModelStatus.textContent=chat.imageGenerationReady
        ? "Local · "+chat.availableImageModels.length+" modelo(s) · "+backends.join(" + ")
        :diagnostics.length?diagnostics.join(" ")
          :imageCppRuntimeCanBuild?"Vulkan pronto para compilar"
            :chat.imageCppRuntimeCanStart?"Vulkan pronto para iniciar"
              :chat.imageRuntimeCanStart?"ComfyUI pronto para iniciar":"Offline";
      imageModelStatus.title=(chat.imageGenerationReady
        ?"Modelos visuais locais disponíveis via "+backends.join(" e ")+". O backend é selecionado independentemente do modelo conversacional."
        :"")+ (diagnostics.length?" "+diagnostics.join(" "):"");
    }
    chat.updateSendState();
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
      (!selectedImage&&chat.imageCppRuntimeCanStart&&!chat.imageGenerationReady));
    if(preferStable){
      let runtime=await imageJsonRequest("/sd-cpp/runtime");
      if(!runtime.available){
        if(!runtime.binary_ready){
          throw new Error(stableDiffusionCppRuntimeReason(runtime));
        }
        if(!runtime.can_start)throw new Error(stableDiffusionCppRuntimeReason(runtime));
        chat.setThinking(true,"Iniciando stable-diffusion.cpp com Vulkan…");
        chat.setCognitiveStatus("Inicializando executor visual","stable-diffusion.cpp · Vulkan · systemd --user","active");
        chat.setNotice("O IAlocal está iniciando o servidor Vulkan local. A geração começará após a API e os modelos ficarem prontos.");
        await imageJsonRequest("/sd-cpp/start",{method:"POST",body:"{}"});
        let ready=false;
        for(let attempt=0;attempt<90;attempt+=1){
          await new Promise(resolve=>window.setTimeout(resolve,2000));
          if(chat.generationController?.signal.aborted)throw new DOMException("Geração cancelada.","AbortError");
          runtime=await imageJsonRequest("/sd-cpp/runtime");
          imageCppBackendAvailable=runtime.available===true;
          chat.imageCppRuntimeCanStart=runtime.can_start===true;
          imageCppRuntimeState=runtime.state||"unknown";
          if(runtime.available){ready=true;break;}
          if(attempt%5===0){
            chat.setThinking(true,"Aguardando a API Vulkan · "+((attempt+1)*2)+" s");
            chat.setNotice("stable-diffusion.cpp está iniciando e carregando o runtime Vulkan.");
          }
        }
        if(!ready)throw new Error("stable-diffusion.cpp não respondeu em até 3 minutos. Consulte journalctl --user -u ialocal-sd-cpp.service.");
      }else if(runtime.can_start&&(!runtime.managed||!runtime.autostart_enabled)){
        try{
          chat.setThinking(true,"Habilitando a inicialização automática do backend Vulkan…");
          await imageJsonRequest("/sd-cpp/start",{method:"POST",body:"{}"});
        }catch(error){
          chat.setNotice("O backend Vulkan já está ativo. Não foi possível registrar o autostart: "+(error.message||"verifique o systemd")+".");
        }
      }
      await refreshImageModels();
      let selected=selectedImage
        ?chat.availableImageModels.find(item=>item.value===selectedImage.value)
        :null;
      if(!selected){
        selected=chat.availableImageModels.find(item=>item.model_type==="stable-diffusion.cpp")||null;
        if(selected)imageModelSelect.value=selected.value;
      }
      if(!selected)throw new Error("Vulkan está ativo, mas nenhum checkpoint compatível foi encontrado. Conecte um modelo no Estúdio.");
      return selected;
    }

    let runtime=await imageJsonRequest("/runtime");
    chat.imageRuntimeCanStart=runtime.can_start===true;
    if(!runtime.available){
      if(!runtime.can_start){
        if(preferComfyUi)throw new Error("A edição de uma imagem existente requer o ComfyUI local. Instale ou habilite o ComfyUI na página Configuração/Estúdio.");
        throw new Error(imageRuntimeReason(runtime.reason));
      }
      chat.setThinking(true,"Iniciando o ComfyUI local supervisionado…");
      chat.setCognitiveStatus("Inicializando executor visual","ComfyUI · systemd --user · 127.0.0.1:8188","active");
      chat.setNotice("O IAlocal está iniciando o ComfyUI local. A geração começará quando o backend e os modelos estiverem prontos.");
      await imageJsonRequest("/runtime/start",{method:"POST",body:"{}"});
      let ready=false;
      for(let attempt=0;attempt<90;attempt+=1){
        await new Promise(resolve=>window.setTimeout(resolve,2000));
        if(chat.generationController?.signal.aborted)throw new DOMException("Geração cancelada.","AbortError");
        runtime=await imageJsonRequest("/runtime");
        imageBackendAvailable=runtime.available===true;
        chat.imageRuntimeCanStart=runtime.can_start===true;
        imageRuntimeState=runtime.state||"unknown";
        if(runtime.available){ready=true;break;}
        if(runtime.state==="blocked"||runtime.state==="not_found")throw new Error(imageRuntimeReason(runtime.reason));
      }
      if(!ready)throw new Error("O ComfyUI não respondeu em até 3 minutos. Consulte o journal ialocal-comfyui.service.");
    }else if(runtime.can_start&&(!runtime.managed||!runtime.autostart_enabled)){
      try{
        await imageJsonRequest("/runtime/start",{method:"POST",body:"{}"});
      }catch(error){
        chat.setNotice("O ComfyUI já está ativo, mas o autostart não pôde ser habilitado: "+(error.message||"verifique o systemd")+".");
      }
    }
    await refreshImageModels();
    const selected=selectedImage
      ?chat.availableImageModels.find(item=>item.value===selectedImage.value)
      :null;
    const finalSelection=selected||(preferComfyUi
      ?chat.availableImageModels.find(item=>item.model_type==="checkpoint"||item.model_type==="diffusers")
      :window.IAlocalChatImageGeneration.resolveModelSelection(imageModelSelect?.value||"auto",chat.availableImageModels));
    if(!finalSelection)throw new Error(preferComfyUi
      ?"ComfyUI está ativo, mas não há checkpoint ou modelo Diffusers disponível para editar a imagem. Conecte um modelo pelo Estúdio."
      :"ComfyUI está ativo, mas nenhum checkpoint compatível está disponível. Abra o Estúdio e conecte um modelo.");
    return finalSelection;
  }
  if(imageModelSelect){
    imageModelSelect.addEventListener("change",()=>{
      saveImageGenerationSettings({chat_model:imageModelSelect.value||"auto"});
      chat.updateSendState();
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
}
