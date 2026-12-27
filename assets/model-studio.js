"use strict";
(() => {
  const API = "http://127.0.0.1:47653";
  const MAX_FILE_BYTES = 16 * 1024 * 1024;
  const CLIENT_HEADER = {"X-IAlocal-Client": "web-v1"};
  const $ = id => document.getElementById(id);
  let loaded = false;
  let loading = false;
  let importing = false;

  const escapeHtml = value => String(value ?? "").replace(/[&<>"']/g, char => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  }[char]));
  const formatBytes = value => {
    const amount = Number(value);
    if (!Number.isFinite(amount) || amount < 0) return "—";
    if (amount === 0) return "0 B";
    const units = ["B", "KiB", "MiB", "GiB", "TiB"];
    let n = amount, index = 0;
    while (n >= 1024 && index < units.length - 1) { n /= 1024; index += 1; }
    return n.toFixed(index >= 3 ? 2 : 1) + " " + units[index];
  };
  const setText = (id, value) => {
    const node = $(id);
    if (node) node.textContent = String(value ?? "—");
  };
  const setHtml = (id, value) => {
    const node = $(id);
    if (node) node.innerHTML = value;
  };
  async function request(path, options = {}) {
    const response = await fetch(API + path, {
      method: options.method || "GET",
      mode: "cors",
      credentials: "omit",
      cache: "no-store",
      headers: {...CLIENT_HEADER, ...(options.headers || {})},
      body: options.body,
      targetAddressSpace: "loopback"
    });
    let payload = {};
    try { payload = await response.json(); } catch {}
    if (!response.ok) {
      const code = payload && payload.error ? String(payload.error) : "HTTP " + response.status;
      throw new Error(code);
    }
    return payload;
  }
  function backendStateLabel(state) {
    const labels = {
      not_integrated: "Não integrado",
      blocked_for_detected_target: "Bloqueado para este alvo",
      not_validated_for_detected_target: "Não homologado",
      ready: "Homologado",
      unavailable: "Indisponível"
    };
    return labels[state] || "Estado desconhecido";
  }
  function backendStateClass(state) {
    if (state === "ready") return "ok";
    if (state === "blocked_for_detected_target") return "error";
    return "pending";
  }
  function renderHardware(payload) {
    const hardware = payload && payload.hardware && payload.hardware.hardware ? payload.hardware.hardware : {};
    const telemetry = payload && payload.resource_telemetry ? payload.resource_telemetry : {};
    const cpu = hardware.cpu || {};
    const memory = hardware.memory || telemetry.memory || {};
    const gpus = Array.isArray(hardware.gpus) ? hardware.gpus : [];
    const gpu = gpus[0] || telemetry.gpu || {};
    const vramTotal = gpu.vram_total_bytes ?? gpu.vram_bytes ?? gpu.memory_total_bytes;
    const vramUsed = gpu.vram_used_bytes ?? gpu.memory_used_bytes;
    const targetList = payload && payload.compatibility_probe && Array.isArray(payload.compatibility_probe.gpu_targets)
      ? payload.compatibility_probe.gpu_targets : [];
    const cards = [
      ["CPU", cpu.name || telemetry.cpu?.name || "Não identificado", cpu.logical_threads ? cpu.logical_threads + " threads lógicas" : "Detalhes parciais"],
      ["RAM", formatBytes(memory.total_bytes), telemetry.memory?.available_bytes != null ? formatBytes(telemetry.memory.available_bytes) + " disponíveis agora" : "Disponibilidade não reportada"],
      ["GPU", gpu.name || "Não identificada", gpu.vendor || "Fabricante não reportado"],
      ["VRAM", vramTotal != null ? formatBytes(vramTotal) : "—", vramUsed != null ? formatBytes(vramUsed) + " em uso" : "Uso não reportado"]
    ];
    setHtml("engineStudioHardware", cards.map(card =>
      '<article class="engine-studio-hardware-item"><span>' + escapeHtml(card[0]) +
      '</span><strong>' + escapeHtml(card[1]) + '</strong><small>' + escapeHtml(card[2]) + '</small></article>'
    ).join(""));
    const targets = targetList.length ? targetList.join(", ") : "Alvo ROCm não identificado";
    const detectedBy = payload?.compatibility_probe?.inferred_targets?.length
      ? " (inferido por ID PCI; confirme no sistema)" : "";
    setText("engineStudioTrainingNotice", "Alvo detectado: " + targets + detectedBy +
      ". Nenhum executor de treinamento está habilitado. A análise não carrega modelos nem reserva VRAM.");
  }
  function renderBackends(payload) {
    const training = payload && payload.training ? payload.training : {};
    const backends = training.backends || {};
    const names = {
      transformers_peft_trl: "Transformers + PEFT + TRL",
      qlora_bitsandbytes: "QLoRA + bitsandbytes",
      unsloth: "Unsloth"
    };
    const items = Object.entries(names).map(([key, label]) => {
      const backend = backends[key] || {};
      const state = backend.state || "unavailable";
      const versions = backend.installed_packages
        ? Object.entries(backend.installed_packages).filter(([, value]) => value)
          .map(([name, value]) => name + " " + value).join(" · ")
        : backend.installed_version ? "Versão instalada: " + backend.installed_version : "Versão não detectada";
      return '<article class="engine-studio-backend"><div class="engine-runtime-head"><strong>' +
        escapeHtml(label) + '</strong><span class="engine-state-pill ' +
        backendStateClass(state) + '">' + escapeHtml(backendStateLabel(state)) +
        '</span></div><p>' + escapeHtml(backend.reason || "Sem diagnóstico detalhado.") +
        '</p><small>' + escapeHtml(versions) + '</small></article>';
    });
    setHtml("engineStudioBackends", items.join(""));
  }
  function renderDatasets(payload) {
    const datasets = Array.isArray(payload?.datasets) ? payload.datasets : [];
    if (!datasets.length) {
      setHtml("engineStudioDatasets", '<div class="engine-empty">Nenhum dataset registrado. Importe um arquivo JSONL validado acima.</div>');
      return;
    }
    setHtml("engineStudioDatasets", datasets.map(item =>
      '<article class="engine-studio-dataset"><div class="engine-runtime-head"><strong>' +
      escapeHtml(item.name) + '</strong><span class="engine-tag">' + escapeHtml(item.format) +
      '</span></div><p>' + escapeHtml(item.example_count) + ' exemplos · ' +
      escapeHtml(formatBytes(item.size_bytes)) + ' · duplicatas removidas: ' +
      escapeHtml(item.duplicate_count) + '</p><small>SHA-256 ' +
      escapeHtml(String(item.sha256 || "").slice(0, 20)) + '… · ' +
      escapeHtml(item.created_at || "") + '</small><small>Licença declarada: ' +
      escapeHtml(item.license || "não informada") + ' · Origem: ' +
      escapeHtml(item.source || "não informada") + '</small><div class="engine-studio-dataset-actions"><button type="button" class="engine-link-button engine-studio-delete" data-dataset-delete="' +
      escapeHtml(item.dataset_id) + '" aria-label="Excluir dataset ' + escapeHtml(item.name) +
      '">Excluir do registro local</button></div></article>'
    ).join(""));
  }
  async function deleteDataset(datasetId, datasetName, button) {
    if (!/^[a-f0-9]{32}$/.test(String(datasetId || ""))) return;
    const confirmed = window.confirm(
      'Excluir "' + String(datasetName || "este dataset") +
      '" do registro local? Esta ação não pode ser desfeita.'
    );
    if (!confirmed) return;
    if (button) button.disabled = true;
    setText("engineStudioImportStatus", "Removendo dataset do registro local…");
    try {
      await request("/v1/engine/model-studio/datasets/delete", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({dataset_id: datasetId})
      });
      await refreshDatasets();
      setText("engineStudioImportStatus", "Dataset removido do registro local.");
    } catch (error) {
      setText("engineStudioImportStatus", "Falha ao remover dataset: " + (error.message || "erro"));
      if (button) button.disabled = false;
    }
  }
  async function refreshDatasets() {
    const payload = await request("/v1/engine/model-studio/datasets");
    renderDatasets(payload);
  }
  async function loadStudio(force = false) {
    if (loading || (loaded && !force)) return;
    loading = true;
    setText("engineStudioState", "Verificando...");
    try {
      const results = await Promise.all([
        request("/v1/engine/model-studio/status"),
        request("/v1/engine/model-studio/datasets")
      ]);
      renderHardware(results[0]);
      renderBackends(results[0]);
      renderDatasets(results[1]);
      const ready = results[0]?.training?.execution_enabled === true;
      setText("engineStudioState", ready ? "Backend homologado" : "Preparação de dados disponível");
      setHtml("engineStudioState", escapeHtml(ready ? "Backend homologado" : "Treinamento desativado"));
      loaded = true;
    } catch (error) {
      setText("engineStudioState", "Agent indisponível");
      setHtml("engineStudioHardware", '<div class="engine-empty">Não foi possível consultar o preflight local: ' +
        escapeHtml(error.message || "falha de comunicação") + '</div>');
      setHtml("engineStudioBackends", '<div class="engine-empty">A matriz de backends não foi carregada.</div>');
      setHtml("engineStudioDatasets", '<div class="engine-empty">A lista de datasets não está disponível.</div>');
    } finally {
      loading = false;
    }
  }
  async function importDataset(event) {
    event.preventDefault();
    if (importing) return;
    const form = $("engineStudioImportForm");
    const fileInput = $("engineStudioDatasetFile");
    const file = fileInput && fileInput.files ? fileInput.files[0] : null;
    if (!file) {
      setText("engineStudioImportStatus", "Selecione um arquivo JSONL.");
      return;
    }
    if (file.size < 1 || file.size > MAX_FILE_BYTES) {
      setText("engineStudioImportStatus", "Arquivo inválido. O limite é 16 MiB.");
      return;
    }
    importing = true;
    const button = $("engineStudioImportButton");
    if (button) { button.disabled = true; button.textContent = "Validando…"; }
    setText("engineStudioImportStatus", "Lendo arquivo e validando registros…");
    try {
      const rawBytes = await file.arrayBuffer();
      const content = new TextDecoder("utf-8", {fatal: true}).decode(rawBytes);
      const body = {
        name: $("engineStudioDatasetName").value.trim(),
        format: $("engineStudioFormat").value,
        source: $("engineStudioSource").value.trim(),
        license: $("engineStudioLicense").value.trim(),
        content
      };
      const result = await request("/v1/engine/model-studio/datasets", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(body)
      });
      const dataset = result.dataset || {};
      const warnings = Array.isArray(dataset.warnings) && dataset.warnings.length
        ? " Avisos: " + dataset.warnings.join(", ") + "." : "";
      setText("engineStudioImportStatus",
        "Dataset registrado: " + (dataset.example_count || 0) + " exemplos · SHA-256 " +
        String(dataset.sha256 || "").slice(0, 16) + "…" + warnings);
      form.reset();
      await refreshDatasets();
      loaded = false;
    } catch (error) {
      setText("engineStudioImportStatus", "Importação rejeitada: " + (error.message || "falha desconhecida"));
    } finally {
      importing = false;
      if (button) { button.disabled = false; button.textContent = "Validar e registrar dataset"; }
    }
  }

  document.addEventListener("click", event => {
    const tab = event.target.closest('[data-engine-tab="studio"]');
    if (tab) void loadStudio();
    const deleteButton = event.target.closest("[data-dataset-delete]");
    if (deleteButton) {
      const card = deleteButton.closest(".engine-studio-dataset");
      const nameNode = card && card.querySelector("strong");
      void deleteDataset(deleteButton.dataset.datasetDelete, nameNode ? nameNode.textContent : "", deleteButton);
    }
    const refresh = event.target.closest("#engineStudioRefreshDatasets");
    if (refresh) {
      setText("engineStudioImportStatus", "Atualizando lista…");
      void refreshDatasets().then(
        () => setText("engineStudioImportStatus", "Lista atualizada."),
        error => setText("engineStudioImportStatus", "Falha ao atualizar: " + (error.message || "erro"))
      );
    }
  });
  const form = $("engineStudioImportForm");
  if (form) form.addEventListener("submit", importDataset);
  const fileInput = $("engineStudioDatasetFile");
  if (fileInput) fileInput.addEventListener("change", () => {
    const file = fileInput.files && fileInput.files[0];
    setText("engineStudioImportStatus", file ? file.name + " · " + formatBytes(file.size) : "Nenhum arquivo selecionado.");
  });
})();