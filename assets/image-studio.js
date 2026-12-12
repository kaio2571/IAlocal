(() => {
  "use strict";
  const AGENT = "http://127.0.0.1:47653";
  const CLIENT_HEADER = "X-IAlocal-Client";
  const CLIENT_VALUE = "web-v1";
  const $ = (id) => document.getElementById(id);
  const status = $("imageBackendStatus");
  const checkpoint = $("imageCheckpoint");
  const library = $("imageModelLibrary");
  const generate = $("imageGenerate");
  const jobStatus = $("imageJobStatus");
  const preview = $("imagePreview");
  const runtimeState = $("imageRuntimeManagerStatus");
  const runtimeStart = $("imageRuntimeStart");
  const runtimeStop = $("imageRuntimeStop");
  const runtimeRestart = $("imageRuntimeRestart");
  const sdCppState = $("sdCppRuntimeStatus");
  const sdCppPrerequisites = $("sdCppPrerequisites");
  const sdCppPackageCommand = $("sdCppPackageCommand");
  const sdCppBuild = $("sdCppBuild");
  const sdCppStart = $("sdCppStart");
  const sdCppStop = $("sdCppStop");
  const sdCppRestart = $("sdCppRestart");
  const sdCppRefresh = $("sdCppRefresh");
  let active = false;
  let currentObjectUrl = "";
  let availableChoices = [];
  const IMAGE_SETTINGS_PENDING_KEY = "ialocal.settings.pending.v1";
  const LEGACY_IMAGE_SETTINGS_PENDING_KEY = "ialocal.image-studio.settings.pending.v1";
  const IMAGE_SETTINGS_MIRROR_KEY = "ialocal.image-generation.mirror.v1";
  const DEFAULT_IMAGE_PREFERENCES = {
    chat_model:"auto",chat_edit_strength:"0.30",
    chat_width:512,chat_height:512,chat_steps:20,chat_cfg:7,chat_seed:0,chat_negative_prompt:"",
    studio_model:"auto",studio_prompt:"",studio_negative_prompt:"",
    studio_width:512,studio_height:512,studio_steps:20,studio_cfg:7,studio_seed:0
  };
  let imagePreferences = {...DEFAULT_IMAGE_PREFERENCES};
  let settingsWriteQueue = Promise.resolve();
  let preferredStudioModel = "auto";

  function normalizeImagePreferences(value) {
    const source=value&&typeof value==="object"&&!Array.isArray(value)?value:{};
    const next={...DEFAULT_IMAGE_PREFERENCES};
    const modelPattern=/^[A-Za-z0-9_./:%|+@ -]{1,512}$/;
    for(const key of ["chat_model","studio_model"])
      if(typeof source[key]==="string"&&(source[key]==="auto"||modelPattern.test(source[key])))next[key]=source[key];
    if(["0.30","0.42","0.60"].includes(source.chat_edit_strength))next.chat_edit_strength=source.chat_edit_strength;
    for(const key of ["chat_width","chat_height","studio_width","studio_height"]){const n=Number(source[key]);if(Number.isInteger(n)&&n>=256&&n<=1536&&n%64===0)next[key]=n;}
    for(const key of ["chat_steps","studio_steps"]){const n=Number(source[key]);if(Number.isInteger(n)&&n>=1&&n<=50)next[key]=n;}
    for(const key of ["chat_cfg","studio_cfg"]){const n=Number(source[key]);if(Number.isFinite(n)&&n>=1&&n<=20)next[key]=n;}
    for(const key of ["chat_seed","studio_seed"]){const n=Number(source[key]);if(Number.isInteger(n)&&n>=0&&n<=4294967295)next[key]=n;}
    for(const key of ["studio_prompt","studio_negative_prompt","chat_negative_prompt"]){const limit=key==="studio_prompt"?4000:2000;if(typeof source[key]==="string"&&source[key].length<=limit)next[key]=source[key];}
    return next;
  }

  function normalizeImagePreferencesPatch(value) {
    if(!value||typeof value!=="object"||Array.isArray(value))return {};
    const normalized=normalizeImagePreferences(value);
    const patch={};
    for(const key of Object.keys(value)){
      if(Object.prototype.hasOwnProperty.call(DEFAULT_IMAGE_PREFERENCES,key))patch[key]=normalized[key];
    }
    return patch;
  }

  function readImagePreferencesMirror() {
    try{return normalizeImagePreferencesPatch(JSON.parse(localStorage.getItem(IMAGE_SETTINGS_MIRROR_KEY)||"null"));}
    catch{return {};}
  }

  function readPendingImagePreferences() {
    let shared={};
    try{shared=JSON.parse(localStorage.getItem(IMAGE_SETTINGS_PENDING_KEY)||"{}")||{};}catch{}
    let legacy={};
    try{legacy=JSON.parse(localStorage.getItem(LEGACY_IMAGE_SETTINGS_PENDING_KEY)||"{}")||{};}catch{}
    const sharedPatch=normalizeImagePreferencesPatch(shared?.image_generation);
    const legacyPatch=normalizeImagePreferencesPatch(legacy);
    return {...legacyPatch,...sharedPatch};
  }

  function writePendingImagePreferences(patch) {
    let root={};
    try{root=JSON.parse(localStorage.getItem(IMAGE_SETTINGS_PENDING_KEY)||"{}")||{};}catch{}
    if(!root||typeof root!=="object"||Array.isArray(root))root={};
    root.image_generation={...readPendingImagePreferences(),...normalizeImagePreferencesPatch(patch)};
    try{
      localStorage.setItem(IMAGE_SETTINGS_PENDING_KEY,JSON.stringify(root));
      localStorage.removeItem(LEGACY_IMAGE_SETTINGS_PENDING_KEY);
    }catch{}
  }

  function clearPendingImagePreferences(savedPatch) {
    let root={};
    try{root=JSON.parse(localStorage.getItem(IMAGE_SETTINGS_PENDING_KEY)||"{}")||{};}catch{}
    if(!root||typeof root!=="object"||Array.isArray(root))root={};
    const pending=normalizeImagePreferencesPatch(root.image_generation);
    for(const [key,value] of Object.entries(savedPatch||{})){
      if(JSON.stringify(pending[key])===JSON.stringify(value))delete pending[key];
    }
    if(Object.keys(pending).length)root.image_generation=pending;
    else delete root.image_generation;
    try{
      if(Object.keys(root).length)localStorage.setItem(IMAGE_SETTINGS_PENDING_KEY,JSON.stringify(root));
      else localStorage.removeItem(IMAGE_SETTINGS_PENDING_KEY);
      localStorage.removeItem(LEGACY_IMAGE_SETTINGS_PENDING_KEY);
    }catch{}
  }

  function writeImagePreferencesMirror(value) {
    try{localStorage.setItem(IMAGE_SETTINGS_MIRROR_KEY,JSON.stringify(normalizeImagePreferences(value)));}catch{}
  }

  function collectStudioPreferences() {
    return {
      studio_model:checkpoint?.value||preferredStudioModel||"auto",
      studio_prompt:$("imagePrompt")?.value||"",
      studio_negative_prompt:$("imageNegativePrompt")?.value||"",
      studio_width:Number($("imageWidth")?.value||imagePreferences.studio_width),
      studio_height:Number($("imageHeight")?.value||imagePreferences.studio_height),
      studio_steps:Number($("imageSteps")?.value||imagePreferences.studio_steps),
      studio_cfg:Number($("imageCfg")?.value||imagePreferences.studio_cfg),
      studio_seed:Number($("imageSeed")?.value||imagePreferences.studio_seed)
    };
  }

  function setPersistenceStatus(message, ok) {
    const target=$("imageSettingsPersistence");
    if(!target)return;
    target.textContent=message;
    target.dataset.state=ok?"ok":"error";
  }

  async function loadImagePreferences() {
    const pendingPatch=readPendingImagePreferences();
    try {
      const data=await request("/v1/settings/preferences");
      const server=normalizeImagePreferences(data.settings?.image_generation);
      // The browser mirror is a recovery source only when the durable Agent
      // file is absent or has been recovered from corruption.
      const recoveryPatch=(!data.exists||data.recovered)?readImagePreferencesMirror():{};
      const restorePatch={...recoveryPatch,...pendingPatch};
      if(Object.keys(restorePatch).length){
        const saved=await request("/v1/settings/preferences",{method:"POST",body:JSON.stringify({image_generation:restorePatch})});
        imagePreferences=normalizeImagePreferences(saved.settings?.image_generation);
        clearPendingImagePreferences(restorePatch);
      }else{
        imagePreferences=server;
      }
      writeImagePreferencesMirror(imagePreferences);
      preferredStudioModel=imagePreferences.studio_model;
      setPersistenceStatus("Configurações de geração salvas neste computador.",true);
    } catch(error) {
      imagePreferences=normalizeImagePreferences({...readImagePreferencesMirror(),...pendingPatch});
      preferredStudioModel=imagePreferences.studio_model;
      setPersistenceStatus("Agent indisponível · configurações mantidas temporariamente neste navegador.",false);
    }
    applyStudioPreferences();
  }

  function applyStudioPreferences() {
    const values={
      imagePrompt:imagePreferences.studio_prompt,
      imageNegativePrompt:imagePreferences.studio_negative_prompt,
      imageWidth:String(imagePreferences.studio_width),
      imageHeight:String(imagePreferences.studio_height),
      imageSteps:String(imagePreferences.studio_steps),
      imageCfg:String(imagePreferences.studio_cfg),
      imageSeed:String(imagePreferences.studio_seed)
    };
    for(const [id,value] of Object.entries(values)){const node=$(id);if(node)node.value=value;}
  }

  function persistImagePreferences(patch) {
    const normalizedPatch=normalizeImagePreferencesPatch(patch);
    if(!Object.keys(normalizedPatch).length)return;
    imagePreferences=normalizeImagePreferences({...imagePreferences,...normalizedPatch});
    preferredStudioModel=imagePreferences.studio_model;
    writeImagePreferencesMirror(imagePreferences);
    writePendingImagePreferences(normalizedPatch);
    settingsWriteQueue=settingsWriteQueue.catch(()=>{}).then(async()=>{
      const patchNow=readPendingImagePreferences();
      if(!Object.keys(patchNow).length)return;
      try{
        const data=await request("/v1/settings/preferences",{method:"POST",body:JSON.stringify({image_generation:patchNow})});
        imagePreferences=normalizeImagePreferences(data.settings?.image_generation);
        writeImagePreferencesMirror(imagePreferences);
        clearPendingImagePreferences(patchNow);
        setPersistenceStatus("Configurações de geração salvas neste computador.",true);
      }catch(error){
        setPersistenceStatus("Não foi possível gravar no Agent · cópia temporária neste navegador.",false);
      }
    });
    return settingsWriteQueue;
  }

  function bindPreferencePersistence() {
    for(const id of ["imagePrompt","imageNegativePrompt","imageWidth","imageHeight","imageSteps","imageCfg","imageSeed"]){
      const node=$(id);
      node?.addEventListener("change",()=>persistImagePreferences(collectStudioPreferences()));
    }
    checkpoint?.addEventListener("change",()=>{
      preferredStudioModel=checkpoint.value||"auto";
      persistImagePreferences({studio_model:preferredStudioModel});
    });
  }

  async function request(path, options = {}) {
    const response = await fetch(AGENT + path, {
      ...options,
      headers: {
        [CLIENT_HEADER]: CLIENT_VALUE,
        ...(options.body ? { "Content-Type": "application/json" } : {}),
        ...(options.headers || {})
      }
    });
    const contentType = response.headers.get("Content-Type") || "";
    if (!response.ok) {
      let detail = "Falha na comunicação com o IAlocal Agent.";
      if (contentType.includes("application/json")) {
        const payload = await response.json().catch(() => ({}));
        const rawError = typeof payload.error === "string" ? payload.error : "";
        const separator = rawError.indexOf(":");
        const errorCode = separator < 0 ? rawError : rawError.slice(0, separator);
        const errorDetail = separator < 0 ? "" : rawError.slice(separator + 1).trim();
        const errors = {
          sd_cpp_build_start_failed: "O systemd recusou iniciar o serviço de compilação Vulkan.",
          sd_cpp_build_prerequisites_missing: "Dependências de compilação Vulkan ausentes. Consulte os requisitos exibidos no Estúdio.",
          sd_cpp_vulkan_device_not_found: "O executor foi compilado, mas não detectou um dispositivo Vulkan.",
          sd_cpp_not_built: "stable-diffusion.cpp ainda não foi compilado.",
          sd_cpp_service_unit_conflict: "A unidade systemd já existe e não pertence ao IAlocal.",
          sd_cpp_model_selection_unavailable: "O modelo selecionado não está mais disponível no catálogo do executor.",
          sd_cpp_unavailable: "O backend stable-diffusion.cpp não está respondendo.",
          sd_cpp_external_server_not_managed: "Há um servidor Vulkan externo ativo. O IAlocal não o adotará nem criará uma segunda unidade automática."
        };
        detail = errors[errorCode] || rawError || detail;
        if (errorDetail && errors[errorCode]) detail += " Detalhe: " + errorDetail;
      }
      throw new Error(detail);
    }
    return contentType.includes("application/json") ? response.json() : response.blob();
  }

  function setStatus(message, state = "") {
    status.textContent = message;
    status.dataset.state = state;
  }

  function runtimeReason(reason) {
    const messages = {
      comfyui_installation_not_found: "Instalação do ComfyUI não encontrada. Instale o executor local primeiro.",
      comfyui_configured_path_invalid: "O caminho configurado não contém uma instalação válida do ComfyUI.",
      comfyui_python_torch_missing: "PyTorch não está funcional no Python encontrado. O IAlocal não modifica esse ambiente automaticamente.",
      comfyui_python_not_found: "Interpretador Python do ComfyUI não encontrado.",
      comfyui_required_cli_flags_missing: "Esta versão do ComfyUI não aceita os argumentos necessários para inicialização segura.",
      systemd_user_unavailable: "O systemd do usuário não está disponível nesta sessão.",
      comfyui_service_unit_conflict: "Já existe uma unidade com este nome que não pertence ao IAlocal."
    };
    return messages[reason] || "O runtime do ComfyUI ainda não está pronto.";
  }

  function renderRuntime(runtime = {}) {
    if (runtimeState) {
      if (runtime.available) {
        runtimeState.textContent = runtime.managed
          ? (runtime.autostart_enabled ? "ComfyUI ativo · inicialização no login habilitada." : "ComfyUI ativo · serviço administrado pelo IAlocal.")
          : "ComfyUI ativo externamente · o IAlocal não altera esse processo.";
        runtimeState.dataset.state = "ok";
      } else if (runtime.state === "starting" || runtime.service_active) {
        runtimeState.textContent = "ComfyUI iniciando. Aguardando a API local responder…";
        runtimeState.dataset.state = "pending";
      } else if (runtime.can_start) {
        runtimeState.textContent = "Instalação detectada · pronto para iniciar e habilitar no próximo login.";
        runtimeState.dataset.state = "ready";
      } else {
        runtimeState.textContent = runtimeReason(runtime.reason);
        runtimeState.dataset.state = "error";
      }
    }
    const showStart = runtime.can_start && !runtime.service_active &&
      (!runtime.available || !runtime.managed || !runtime.autostart_enabled);
    if (runtimeStart) {
      runtimeStart.hidden = !showStart;
      runtimeStart.textContent = runtime.available ? "Habilitar início automático" : "Iniciar e habilitar";
      runtimeStart.disabled = active || !showStart;
    }
    if (runtimeStop) {
      runtimeStop.hidden = !runtime.managed || !runtime.service_active;
      runtimeStop.disabled = active || !runtime.managed || !runtime.service_active;
    }
    if (runtimeRestart) {
      runtimeRestart.hidden = !runtime.managed || !runtime.service_active;
      runtimeRestart.disabled = active || !runtime.managed || !runtime.service_active;
    }
  }

  function sdCppReason(runtime = {}) {
    const reasons = {
      sd_cpp_build_prerequisites_missing: "Faltam dependências para compilar o backend Vulkan.",
      sd_cpp_not_built: "stable-diffusion.cpp ainda não foi compilado neste computador.",
      sd_cpp_vulkan_device_not_found: "O executável existe, mas não identificou um dispositivo Vulkan.",
      sd_cpp_service_unit_conflict: "A unidade stable-diffusion.cpp já existe e não pertence ao IAlocal.",
      sd_cpp_build_unit_conflict: "A unidade de build já existe e não pertence ao IAlocal.",
      sd_cpp_external_server_not_managed: "Há um servidor Vulkan externo ativo; o IAlocal não o adotará nem criará uma unidade duplicada.",
      systemd_user_unavailable: "O systemd do usuário não está disponível nesta sessão."
    };
    return reasons[runtime.reason] || "Runtime Vulkan aguardando configuração.";
  }

  function renderSdCppRuntime(runtime = {}) {
    if (sdCppState) {
      let message = "";
      let state = "";
      if (runtime.available) {
        message = runtime.managed
          ? (runtime.autostart_enabled
            ? "stable-diffusion.cpp ativo · autostart habilitado."
            : "stable-diffusion.cpp ativo · serviço administrado pelo IAlocal.")
          : "stable-diffusion.cpp ativo externamente · não será adotado nem configurado para início automático pelo IAlocal.";
        if (runtime.vulkan_device?.description) message += " · " + runtime.vulkan_device.description;
        state = "ok";
      } else if (runtime.build_active || runtime.build_status === "queued" || runtime.build_status === "building") {
        message = "Compilação Vulkan em execução. Acompanhe em Atualizar diagnóstico ou pelo journal do build.";
        state = "pending";
      } else if (runtime.binary_ready && runtime.can_start) {
        message = "Executável compilado · dispositivo Vulkan detectado · pronto para iniciar.";
        state = "ready";
      } else if (runtime.can_build) {
        message = "Pré-requisitos encontrados. Compile o executor Vulkan para ativar este backend.";
        state = "ready";
      } else if (runtime.missing_dependencies?.includes("vulkan-gpu")) {
        message = "vulkaninfo não identificou uma GPU Vulkan de hardware. Confira o driver/Mesa RADV e o dispositivo, não apenas os headers do SDK.";
        state = "error";
      } else if (runtime.missing_dependencies?.length) {
        message = "Dependências ausentes: " + runtime.missing_dependencies.join(", ") + ".";
        state = "error";
      } else {
        message = sdCppReason(runtime);
        state = "error";
      }
      if (runtime.build_status === "failed" && runtime.build_error) {
        message += " Última compilação: " + runtime.build_error;
        if (runtime.build_diagnostic) message += " · " + runtime.build_diagnostic;
        state = "error";
      }
      sdCppState.textContent = message;
      sdCppState.dataset.state = state;
    }

    if (sdCppPrerequisites) {
      const checks = Array.isArray(runtime.prerequisite_checks) ? runtime.prerequisite_checks : [];
      sdCppPrerequisites.replaceChildren();
      for (const check of checks) {
        const line = document.createElement("div");
        line.className = "image-runtime-check";
        line.textContent = (check.ok ? "✓ " : "• ") + check.name + (check.ok ? "" : " · ausente");
        line.dataset.state = check.ok ? "ok" : "missing";
        sdCppPrerequisites.append(line);
      }
      if (!checks.length) sdCppPrerequisites.textContent = runtime.available ? "Backend em execução." : "Verificando dependências…";
    }

    if (sdCppPackageCommand) {
      const show = Array.isArray(runtime.missing_dependencies) &&
        runtime.missing_dependencies.some(name => name !== "vulkan-gpu");
      sdCppPackageCommand.hidden = !show;
      sdCppPackageCommand.textContent = show
        ? "Comando sugerido para Arch Linux (execução manual):\n" + String(runtime.arch_package_command || "")
        : "";
    }

    if (sdCppBuild) {
      sdCppBuild.hidden = !runtime.can_build || runtime.binary_ready || runtime.build_active;
      sdCppBuild.disabled = active || !runtime.can_build || runtime.build_active;
    }
    const showStart = window.IAlocalChatImageGeneration.canShowStableDiffusionCppStart(runtime);
    if (sdCppStart) {
      sdCppStart.hidden = !showStart;
      sdCppStart.textContent = runtime.available ? "Habilitar início automático" : "Iniciar e habilitar";
      sdCppStart.disabled = active || !showStart;
    }
    if (sdCppStop) {
      sdCppStop.hidden = !runtime.managed || !runtime.service_active;
      sdCppStop.disabled = active || !runtime.managed || !runtime.service_active;
    }
    if (sdCppRestart) {
      sdCppRestart.hidden = !runtime.managed || !runtime.service_active;
      sdCppRestart.disabled = active || !runtime.managed || !runtime.service_active;
    }
  }

  async function sdCppRequest(action) {
    return request("/v1/images/sd-cpp/" + action, {
      method: "POST",
      body: JSON.stringify({})
    });
  }

  async function runSdCppAction(action) {
    if (active) return;
    active = true;
    generate.disabled = true;
    jobStatus.textContent = action === "build" ? "Iniciando compilação Vulkan…" :
      action === "start" ? "Iniciando servidor Vulkan…" :
      action === "stop" ? "Parando servidor Vulkan…" : "Reiniciando servidor Vulkan…";
    try {
      await sdCppRequest(action);
      if (action === "build") {
        jobStatus.textContent = "Build iniciado em segundo plano. A compilação usa um job CMake, MemoryHigh de 6 GiB e MemoryMax de 8 GiB. Consulte o estado no Estúdio ou journalctl --user -u ialocal-sd-cpp-build.service.";
      } else if (action === "start" || action === "restart") {
        let ready = false;
        for (let attempt = 0; attempt < 90; attempt += 1) {
          await new Promise(resolve => window.setTimeout(resolve, 2000));
          const runtime = await request("/v1/images/sd-cpp/runtime");
          renderSdCppRuntime(runtime);
          if (runtime.available) {
            ready = true;
            break;
          }
          if (!runtime.service_active && !runtime.can_start) {
            throw new Error(sdCppReason(runtime));
          }
          jobStatus.textContent = "Aguardando o servidor Vulkan… (" + ((attempt + 1) * 2) + " s)";
        }
        if (!ready) throw new Error("stable-diffusion.cpp não respondeu em até 3 minutos. Consulte journalctl --user -u ialocal-sd-cpp.service.");
        jobStatus.textContent = "Backend Vulkan pronto.";
      } else {
        jobStatus.textContent = "Servidor Vulkan parado.";
      }
      await refresh();
    } catch (error) {
      jobStatus.textContent = error.message || "Falha ao controlar stable-diffusion.cpp.";
      jobStatus.dataset.state = "error";
      await refresh();
    } finally {
      active = false;
      await refresh();
    }
  }

  async function runtimeRequest(action) {
    return request("/v1/images/runtime/" + action, {
      method: "POST",
      body: JSON.stringify({})
    });
  }

  async function runRuntimeAction(action) {
    if (active) return;
    active = true;
    generate.disabled = true;
    renderRuntime({ state: "starting", service_active: true });
    jobStatus.textContent = action === "start" ? "Iniciando ComfyUI…" :
      action === "stop" ? "Parando ComfyUI…" : "Reiniciando ComfyUI…";
    try {
      await runtimeRequest(action);
      if (action === "start" || action === "restart") {
        let ready = false;
        for (let attempt = 0; attempt < 90; attempt += 1) {
          await new Promise(resolve => window.setTimeout(resolve, 2000));
          const runtime = await request("/v1/images/runtime");
          renderRuntime(runtime);
          if (runtime.available) {
            ready = true;
            break;
          }
          if (!runtime.service_active && !runtime.can_start) {
            throw new Error(runtimeReason(runtime.reason));
          }
          jobStatus.textContent = "Aguardando o ComfyUI ficar pronto… (" + ((attempt + 1) * 2) + " s)";
        }
        if (!ready) throw new Error("O ComfyUI não respondeu em até 3 minutos. Consulte o journal do serviço ialocal-comfyui.");
      }
      await refresh();
      jobStatus.textContent = action === "stop" ? "ComfyUI parado." : "ComfyUI pronto.";
    } catch (error) {
      jobStatus.textContent = error.message || "Falha ao controlar o ComfyUI.";
      jobStatus.dataset.state = "error";
      await refresh();
    } finally {
      active = false;
      await refresh();
    }
  }

  async function refresh() {
    generate.disabled = true;
    const selectedValue = checkpoint.value || preferredStudioModel;
    const choices = [];
    let comfyRuntime = null;
    let sdCppRuntime = null;
    let sdCppCatalog = null;
    let catalog = { models: [] };

    try {
      catalog = await request("/v1/images/library");
    } catch (error) {
      catalog = { models: [] };
    }

    try {
      comfyRuntime = await request("/v1/images/runtime");
      renderRuntime(comfyRuntime);
      if (comfyRuntime.available) {
        const models = await request("/v1/images/models");
        const comfyChoices = window.IAlocalChatImageGeneration.buildAvailableModels(
          models.checkpoints || [], catalog.models || []
        );
        choices.push(...comfyChoices);
      }
    } catch (error) {
      renderRuntime({ reason: "systemd_user_unavailable", state: "error" });
    }

    try {
      sdCppRuntime = await request("/v1/images/sd-cpp/runtime");
      renderSdCppRuntime(sdCppRuntime);
      if (sdCppRuntime.available) {
        const modelCatalog = await request("/v1/images/sd-cpp/models");
        sdCppCatalog = modelCatalog;
        choices.push(...window.IAlocalChatImageGeneration.buildStableDiffusionCppModels(modelCatalog));
      }
    } catch (error) {
      renderSdCppRuntime({ reason: "systemd_user_unavailable", state: "error" });
    }

    availableChoices = choices;
    checkpoint.replaceChildren();
    if (choices.length) {
      const comfyChoices = choices.filter(item => item.model_type !== "stable-diffusion.cpp");
      const stableChoices = choices.filter(item => item.model_type === "stable-diffusion.cpp");
      if (comfyChoices.length) {
        const group = document.createElement("optgroup");
        group.label = "ComfyUI";
        for (const item of comfyChoices) {
          const option = document.createElement("option");
          option.value = item.value;
          option.textContent = item.label || item.name;
          group.append(option);
        }
        checkpoint.append(group);
      }
      if (stableChoices.length) {
        const group = document.createElement("optgroup");
        group.label = "stable-diffusion.cpp · Vulkan";
        for (const item of stableChoices) {
          const option = document.createElement("option");
          option.value = item.value;
          option.textContent = item.label || item.name;
          group.append(option);
        }
        checkpoint.append(group);
      }
      checkpoint.value=choices.some(item=>item.value===preferredStudioModel)
        ?preferredStudioModel
        :choices.some(item=>item.value===selectedValue)?selectedValue:choices[0].value;
      setStatus(
        "Modelos locais disponíveis · " + comfyChoices.length + " ComfyUI · " +
        stableChoices.length + " Vulkan.",
        "ok"
      );
      generate.disabled = false;
    } else {
      checkpoint.add(new Option("Nenhum modelo visual pronto", ""));
      if (sdCppRuntime?.available && sdCppCatalog?.compatibility_schema_version !== 1) {
        setStatus("Atualize o IAlocal Agent para validar a arquitetura dos checkpoints Vulkan.", "error");
        jobStatus.textContent = "O catálogo Vulkan deste Agent não fornece o contrato de compatibilidade de arquitetura. Nenhum checkpoint será oferecido por segurança.";
      } else if (sdCppRuntime?.available && Number(sdCppCatalog?.unsupported_files_total) > 0) {
        const examples = (sdCppCatalog.unsupported_files || []).slice(0, 3)
          .map(item => String(item.name || "arquivo") + ": " + String(item.reason || "não compatível"))
          .join(" · ");
        setStatus("Nenhum checkpoint compatível foi identificado. " + Number(sdCppCatalog.unsupported_files_total) + " arquivo(s) ignorado(s).", "error");
        jobStatus.textContent = examples;
      } else if (sdCppRuntime?.can_build) {
        setStatus("O backend Vulkan pode ser compilado. Use o painel stable-diffusion.cpp.", "pending");
      } else if (sdCppRuntime?.can_start) {
        setStatus("O backend Vulkan está pronto para iniciar. Inicie-o para carregar os modelos.", "pending");
      } else if (comfyRuntime?.can_start) {
        setStatus("ComfyUI encontrado e pronto para iniciar. Inicie-o para carregar os modelos.", "pending");
      } else {
        setStatus("Nenhum executor visual pronto. Consulte os diagnósticos acima.", "error");
      }
    }

    library.replaceChildren();
    for (const item of catalog.models || []) {
      const row = document.createElement("div");
      row.className = "image-model-row";
      const description = document.createElement("span");
      let sharingStatus = " · formato não suportado";
      if (item.supported) {
        if (item.format === "checkpoints") {
          if (item.comfyui_activated && item.sd_cpp_activated) {
            sharingStatus = " · compartilhado com ComfyUI e Vulkan";
          } else if (item.comfyui_activated) {
            sharingStatus = " · ComfyUI conectado; falta índice Vulkan";
          } else if (item.sd_cpp_activated) {
            sharingStatus = " · Vulkan conectado; falta ComfyUI";
          } else {
            sharingStatus = " · pronto para conectar";
          }
        } else {
          sharingStatus = item.comfyui_activated ? " · compartilhado com ComfyUI" : " · pronto para conectar";
        }
      }
      description.textContent = item.name + " · " + item.format + sharingStatus;
      row.append(description);
      if (item.supported && !item.activated) {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = item.comfyui_activated || item.sd_cpp_activated
          ? "Completar compartilhamento"
          : "Compartilhar com os executores";
        button.dataset.modelId = item.model_id;
        row.append(button);
      }
      library.append(row);
    }
    if (!library.childElementCount) {
      const empty = document.createElement("p");
      empty.textContent = "Os modelos do catálogo aparecem aqui quando estão disponíveis para compartilhar com os executores.";
      library.append(empty);
    }
  }

  async function showImage(image) {
    const query = new URLSearchParams({
      filename: image.filename,
      subfolder: image.subfolder || "",
      type: "output"
    });
    const blob = await request("/v1/images/view?" + query.toString());
    if (currentObjectUrl) URL.revokeObjectURL(currentObjectUrl);
    currentObjectUrl = URL.createObjectURL(blob);
    const element = document.createElement("img");
    element.alt = "Imagem gerada localmente pelo IAlocal";
    element.src = currentObjectUrl;
    preview.replaceChildren(element);
  }

  async function poll(promptId, backend) {
    const maxAttempts = backend.startsWith("stable-diffusion.cpp") ? 900 : 180;
    for (let attempt = 0; attempt < maxAttempts; attempt += 1) {
      await new Promise((resolve) => window.setTimeout(resolve, 2000));
      const result = await request("/v1/images/history/" + encodeURIComponent(promptId));
      if (result.status === "completed" && result.images && result.images.length) {
        await showImage(result.images[0]);
        jobStatus.textContent = "Imagem gerada com sucesso · " + backend + ".";
        jobStatus.dataset.state = "ok";
        return;
      }
      if (result.status === "failed") throw new Error(result.error || "Falha na geração.");
      if (attempt % 5 === 0) jobStatus.textContent = "Gerando via " + backend + "… (" + ((attempt + 1) * 2) + " s)";
    }
    throw new Error("Tempo limite de acompanhamento atingido. Consulte o log do backend local.");
  }

  generate.addEventListener("click", async () => {
    if (active) return;
    const prompt = $("imagePrompt").value.trim();
    persistImagePreferences(collectStudioPreferences());
    if (!prompt) {
      jobStatus.textContent = "Informe um prompt antes de gerar.";
      jobStatus.dataset.state = "error";
      return;
    }
    active = true;
    generate.disabled = true;
    jobStatus.textContent = "Enviando para o ComfyUI…";
    jobStatus.dataset.state = "";
    try {
      const selected = availableChoices.find(item => item.value === checkpoint.value);
      if (!selected) throw new Error("Selecione um modelo visual disponível.");
      const parameters = {
        prompt,
        negative_prompt: $("imageNegativePrompt").value,
        width: Number($("imageWidth").value),
        height: Number($("imageHeight").value),
        steps: Number($("imageSteps").value),
        cfg: Number($("imageCfg").value),
        seed: Number($("imageSeed").value)
      };
      const useVulkan = selected.model_type === "stable-diffusion.cpp";
      const payload = useVulkan
        ? { ...parameters, backend: "stable-diffusion.cpp", model: selected.model }
        : {
            ...parameters,
            backend: "comfyui",
            model_type: selected.model_type,
            ...(selected.model_type === "diffusers" ? { model: selected.model } : { checkpoint: selected.name })
          };
      const backend = useVulkan ? "stable-diffusion.cpp · Vulkan" : "ComfyUI";
      const result = await request("/v1/images/generate", {
        method: "POST",
        body: JSON.stringify(payload)
      });
      await poll(result.prompt_id, backend);
    } catch (error) {
      jobStatus.textContent = error.message;
      jobStatus.dataset.state = "error";
    } finally {
      active = false;
      generate.disabled = !checkpoint.value;
    }
  });

  $("imageRefresh").addEventListener("click", refresh);
  runtimeStart?.addEventListener("click", () => runRuntimeAction("start"));
  runtimeStop?.addEventListener("click", () => runRuntimeAction("stop"));
  runtimeRestart?.addEventListener("click", () => runRuntimeAction("restart"));
  sdCppBuild?.addEventListener("click", () => runSdCppAction("build"));
  sdCppStart?.addEventListener("click", () => runSdCppAction("start"));
  sdCppStop?.addEventListener("click", () => runSdCppAction("stop"));
  sdCppRestart?.addEventListener("click", () => runSdCppAction("restart"));
  sdCppRefresh?.addEventListener("click", refresh);
  library.addEventListener("click", async (event) => {
    const button = event.target.closest("button[data-model-id]");
    if (!button) return;
    button.disabled = true;
    try {
      await request("/v1/images/activate", {
        method: "POST",
        body: JSON.stringify({ model_id: button.dataset.modelId })
      });
      const [comfyRuntime, sdCppRuntime] = await Promise.all([
        request("/v1/images/runtime").catch(() => null),
        request("/v1/images/sd-cpp/runtime").catch(() => null)
      ]);
      if (comfyRuntime?.managed && comfyRuntime.service_active) {
        await runtimeRequest("restart");
      }
      if (sdCppRuntime?.managed && sdCppRuntime.service_active) {
        await sdCppRequest("restart");
      }
      setStatus("Modelo compartilhado por symlink, sem duplicar os pesos. Atualizando catálogos dos executores…", "ok");
      await refresh();
    } catch (error) {
      setStatus(error.message, "error");
      button.disabled = false;
    }
  });
  window.addEventListener("beforeunload", () => {
    if (currentObjectUrl) URL.revokeObjectURL(currentObjectUrl);
  });
  void loadImagePreferences().then(()=>{bindPreferencePersistence();return refresh();});
})();
