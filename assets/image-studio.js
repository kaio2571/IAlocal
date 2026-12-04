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
  let active = false;
  let currentObjectUrl = "";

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
        detail = payload.error || detail;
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
    try {
      const runtime = await request("/v1/images/runtime");
      renderRuntime(runtime);
      if (!runtime.available) {
        setStatus(
          runtime.can_start
            ? "ComfyUI parado. O IAlocal encontrou uma instalação compatível e pode iniciá-la automaticamente."
            : runtimeReason(runtime.reason),
          runtime.can_start ? "pending" : "error"
        );
        checkpoint.replaceChildren(new Option(
          runtime.can_start ? "Aguardando inicialização" : "Backend indisponível", ""
        ));
        return;
      }
      const models = await request("/v1/images/models");
      const catalog = await request("/v1/images/library");
      checkpoint.replaceChildren();
      for (const name of models.checkpoints || []) {
        const option = document.createElement("option");
        option.value = "checkpoint|" + name;
        option.textContent = "Checkpoint · " + name;
        checkpoint.append(option);
      }
      for (const item of catalog.models || []) {
        if (item.format === "diffusers" && item.activated) {
          const option = document.createElement("option");
          option.value = "diffusers|" + item.model_id;
          option.textContent = "Diffusers · " + item.name;
          checkpoint.append(option);
        }
      }
      library.replaceChildren();
      for (const item of catalog.models || []) {
        const row = document.createElement("div");
        row.className = "image-model-row";
        const description = document.createElement("span");
        description.textContent = item.name + " · " + item.format + (item.activated ? " · ativado" : item.supported ? " · pronto para ativar" : " · formato ainda não suportado");
        row.append(description);
        if (item.supported && !item.activated) {
          const button = document.createElement("button");
          button.type = "button";
          button.textContent = "Conectar ao ComfyUI";
          button.dataset.modelId = item.model_id;
          row.append(button);
        }
        library.append(row);
      }
      if (!checkpoint.options.length) {
        checkpoint.add(new Option("Nenhum checkpoint encontrado", ""));
        setStatus("ComfyUI conectado, mas nenhum checkpoint foi encontrado.", "error");
      } else {
        setStatus("ComfyUI conectado · " + checkpoint.options.length + " checkpoint(s) disponível(is).", "ok");
        generate.disabled = false;
      }
    } catch (error) {
      renderRuntime({ reason: "systemd_user_unavailable", state: "error" });
      setStatus(error.message + " Verifique se o IAlocal Agent está ativo.", "error");
      checkpoint.replaceChildren(new Option("Não foi possível carregar modelos", ""));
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
    element.alt = "Imagem gerada localmente pelo ComfyUI";
    element.src = currentObjectUrl;
    preview.replaceChildren(element);
  }

  async function poll(promptId) {
    for (let attempt = 0; attempt < 180; attempt += 1) {
      await new Promise((resolve) => window.setTimeout(resolve, 2000));
      const result = await request("/v1/images/history/" + encodeURIComponent(promptId));
      if (result.status === "completed" && result.images && result.images.length) {
        await showImage(result.images[0]);
        jobStatus.textContent = "Imagem gerada com sucesso.";
        jobStatus.dataset.state = "ok";
        return;
      }
      if (result.status === "failed") throw new Error(result.error || "Falha na geração.");
      jobStatus.textContent = "Gerando… (" + (attempt + 1) + ")";
    }
    throw new Error("Tempo limite de acompanhamento atingido. Verifique a fila no ComfyUI.");
  }

  generate.addEventListener("click", async () => {
    if (active) return;
    const prompt = $("imagePrompt").value.trim();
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
      const [modelType, modelName] = checkpoint.value.split("|", 2);
      const result = await request("/v1/images/generate", {
        method: "POST",
        body: JSON.stringify({
          prompt,
          model_type: modelType,
          ...(modelType === "diffusers" ? { model: modelName } : { checkpoint: modelName }),
          negative_prompt: $("imageNegativePrompt").value,
          width: Number($("imageWidth").value),
          height: Number($("imageHeight").value),
          steps: Number($("imageSteps").value),
          cfg: Number($("imageCfg").value),
          seed: Number($("imageSeed").value)
        })
      });
      await poll(result.prompt_id);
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
  library.addEventListener("click", async (event) => {
    const button = event.target.closest("button[data-model-id]");
    if (!button) return;
    button.disabled = true;
    try {
      await request("/v1/images/activate", {
        method: "POST",
        body: JSON.stringify({ model_id: button.dataset.modelId })
      });
      const runtime = await request("/v1/images/runtime");
      if (runtime.managed && runtime.service_active) {
        setStatus("Modelo conectado. Reiniciando o ComfyUI supervisionado para carregar os novos caminhos…", "pending");
        await runtimeRequest("restart");
        let restartedReady = false;
        for (let attempt = 0; attempt < 90; attempt += 1) {
          await new Promise(resolve => window.setTimeout(resolve, 2000));
          const current = await request("/v1/images/runtime");
          renderRuntime(current);
          if (current.available) {
            restartedReady = true;
            break;
          }
        }
        if (!restartedReady) throw new Error("O modelo foi conectado, mas o ComfyUI não voltou a responder. Consulte o journal do serviço ialocal-comfyui.");
        setStatus("Modelo conectado. ComfyUI atualizado com os caminhos compartilhados.", "ok");
      } else {
        setStatus("Modelo conectado. Reinicie o ComfyUI externo para carregar a configuração gerada.", "ok");
      }
      await refresh();
    } catch (error) {
      setStatus(error.message, "error");
      button.disabled = false;
    }
  });
  window.addEventListener("beforeunload", () => {
    if (currentObjectUrl) URL.revokeObjectURL(currentObjectUrl);
  });
  refresh();
})();
