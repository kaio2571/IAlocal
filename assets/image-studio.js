(() => {
  "use strict";
  const AGENT = "http://127.0.0.1:47653";
  const CLIENT_HEADER = "X-IAlocal-Client";
  const CLIENT_VALUE = "web-v1";
  const $ = (id) => document.getElementById(id);
  const status = $("imageBackendStatus");
  const checkpoint = $("imageCheckpoint");
  const generate = $("imageGenerate");
  const jobStatus = $("imageJobStatus");
  const preview = $("imagePreview");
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

  async function refresh() {
    generate.disabled = true;
    try {
      const health = await request("/v1/images/status");
      if (!health.available) {
        setStatus("ComfyUI indisponível. Inicie o serviço local em 127.0.0.1:8188.", "error");
        checkpoint.innerHTML = '<option value="">Backend indisponível</option>';
        return;
      }
      const models = await request("/v1/images/models");
      checkpoint.replaceChildren();
      for (const name of models.checkpoints || []) {
        const option = document.createElement("option");
        option.value = name;
        option.textContent = name;
        checkpoint.append(option);
      }
      if (!checkpoint.options.length) {
        checkpoint.add(new Option("Nenhum checkpoint encontrado", ""));
        setStatus("ComfyUI conectado, mas nenhum checkpoint foi encontrado.", "error");
      } else {
        setStatus("ComfyUI conectado · " + checkpoint.options.length + " checkpoint(s) disponível(is).", "ok");
        generate.disabled = false;
      }
    } catch (error) {
      setStatus(error.message + " Verifique se o Agent está ativo e se o ComfyUI está em execução.", "error");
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
      const result = await request("/v1/images/generate", {
        method: "POST",
        body: JSON.stringify({
          prompt,
          negative_prompt: $("imageNegativePrompt").value,
          checkpoint: checkpoint.value,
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
  window.addEventListener("beforeunload", () => {
    if (currentObjectUrl) URL.revokeObjectURL(currentObjectUrl);
  });
  refresh();
})();
