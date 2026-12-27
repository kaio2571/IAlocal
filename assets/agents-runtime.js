(() => {
  "use strict";

  const API = "http://127.0.0.1:47653";
  const CLIENT_HEADER = "X-IAlocal-Client";
  const CLIENT_VALUE = "web-v1";
  const MINIMUM_AGENT_VERSION = "0.31.91";
  const $ = id => document.getElementById(id);
  const TEAM_MODEL_STORAGE_KEY = "ialocal.agents.shared-model.v1";
  const state = {
    busy: false,
    ready: false,
    agentVersion: "",
    selectedTeamModel: "auto",
    availableTeamModels: [],
    teamConversations: [],
    historyCursor: null,
    historyHasMore: false,
    historyTotalCount: 0,
    historyLoading: false,
    currentConversationId: "",
    currentConversation: null,
    currentConversationIsNew: true,
    activeConversationId: "",
    thinkEnabled: false,
    thinkMode: "off",
    thinkPanelOpen: false,
    stagedAttachments: [],
    uploadedStagedAttachments: [],
    historyViewOpen: false,
    artifactUrls: [],
    monitorPollTimer: null,
    pollingEnabled: false,
    pollingInFlight: false,
    currentMessage: "",
    runStartedAt: 0,
    monitorSessionId: "",
    lastMonitorUpdatedAt: "",
    monitorRecovered: false,
    cancelRequested: false,
    cancelRequestSent: false
  };

  const errors = {
    origin_or_host_not_allowed: "A origem local não foi autorizada pelo Agent.",
    client_header_required: "Atualize a interface do IAlocal para a versão atual.",
    agent_unreachable: "Não foi possível acessar o IAlocal Agent local. Verifique se o serviço está ativo.",
    agent_api_missing: "O Agent local não oferece a API de conversa compartilhada necessária. Atualize o IAlocal Agent.",
    agent_storage_permission_denied: "O Agent não tem permissão para gravar o histórico. Verifique o proprietário e as permissões da pasta de dados.",
    agent_storage_permissions_unsupported: "O sistema de arquivos não preserva as permissões privadas necessárias aos dados dos agentes.",
    agent_storage_read_only: "O armazenamento principal e o armazenamento local alternativo não estão graváveis. Verifique o espaço e as permissões do diretório pessoal.",
    agent_storage_fallback_unavailable: "Não foi possível acessar nenhum armazenamento local alternativo. Verifique o espaço livre e as permissões do diretório pessoal.",
    agent_storage_full: "Não há espaço livre ou quota disponível para persistir as conversas.",
    agent_storage_path_unavailable: "O diretório configurado para os dados do IAlocal não está disponível.",
    agent_storage_io_failed: "O armazenamento apresentou um erro de leitura ou gravação.",
    agent_team_bootstrap_failed: "Não foi possível preparar a equipe interna.",
    agent_team_already_running: "Já existe uma execução da equipe em andamento.",
    agent_team_conversation_already_running: "Esta conversa está em execução. Outras produções do histórico continuam disponíveis para exclusão.",
    agent_team_cancelled: "Execução cancelada pelo usuário. Os resultados já concluídos foram preservados.",
    agent_team_cancellation_unavailable: "O Agent não conseguiu localizar a execução ativa para interrompê-la. Atualize o Agent e tente novamente.",
    agent_team_coordinator_missing: "O Coordenador interno não está disponível. Recarregue a página para reparar a equipe.",
    agent_team_specialists_missing: "Os especialistas internos não estão disponíveis. Recarregue a página para reparar a equipe.",
    agent_team_message_too_large: "A solicitação excede o tamanho aceito. Reduza o texto e tente novamente.",
    agent_team_no_specialist_completed: "Nenhum especialista concluiu sua parte. Verifique os modelos locais disponíveis.",
    agent_team_synthesis_failed: "Os especialistas produziram relatórios, mas a síntese final não foi concluída.",
    agent_team_execution_failed: "A execução colaborativa falhou. Consulte os registros do IAlocal Agent.",
    agent_team_sessions_read_failed: "Não foi possível carregar o histórico compartilhado.",
    agent_history_delete_api_unavailable: "O Agent local não reconhece a rota de exclusão do histórico. Atualize para a versão 0.31.45 e reinicie o serviço do IAlocal Agent.",
    agent_team_conversation_not_found: "Esta conversa não existe mais.",
    agent_team_conversation_limit_reached: "Esta conversa atingiu o limite de mensagens armazenadas.",
    agent_team_conversation_storage_budget_exceeded: "O histórico desta conversa atingiu o limite seguro de armazenamento. Inicie uma nova conversa para continuar.",
    agent_auto_model_capacity_unavailable: "Não foi possível medir a memória disponível para selecionar um modelo com segurança.",
    agent_auto_model_exceeds_safe_memory_budget: "Nenhum modelo pronto cabe na memória disponível com a margem de segurança atual. Reduza o modelo/contexto ou libere memória.",
    agent_team_migration_backup_too_large: "Os dados legados excedem o limite seguro do backup; nenhuma limpeza foi iniciada.",
    ollama_unavailable: "O Ollama não está respondendo. Inicie o runtime local e tente novamente.",
    agent_ollama_model_unavailable: "Nenhum modelo Ollama pronto foi encontrado. Instale ou inicie um modelo local.",
    agent_model_not_available: "O modelo escolhido não está disponível no Ollama. Atualize a lista de modelos e escolha outro.",
    agent_selected_model_exceeds_safe_memory_budget: "O modelo escolhido não cabe no orçamento seguro de RAM/VRAM para o contexto da equipe. Escolha um modelo menor ou libere recursos.",
    invalid_agent_team_model: "A seleção de modelo é inválida. Escolha um modelo instalado ou use a seleção automática.",
    agent_auto_model_exceeds_safe_size_limit: "Nenhum modelo pronto cabe no limite da seleção automática. Escolha um modelo menor ou configure um modelo explicitamente.",
    agent_generation_timeout: "A geração local excedeu o tempo limite.",
    agent_generation_failed: "O executor local não conseguiu concluir a tarefa.",
    chat_context_budget_exceeded: "A solicitação excede a capacidade de contexto disponível. Reduza o conteúdo ou prepare um modelo com mais contexto.",
    agent_team_attachments_invalid: "A lista de anexos da equipe é inválida.",
    attachment_context_budget_exceeded: "Os anexos excedem o orçamento de contexto seguro. Nenhum conteúdo foi cortado.",
    attachment_not_found: "Um arquivo não pertence a esta conversa ou já foi removido.",
    attachment_expired: "A sessão de envio do arquivo expirou. Selecione o arquivo novamente.",
    invalid_text_encoding: "O arquivo precisa usar codificação UTF-8.",
    file_type_not_allowed: "Este formato não está habilitado para anexos.",
    file_too_large: "O arquivo excede o limite de 100 MiB.",
    conversation_storage_limit_reached: "A conversa atingiu o limite de armazenamento de 250 MiB.",
    conversation_attachment_limit_reached: "Esta conversa já atingiu o limite de 10 anexos.",
    upload_chunks_missing: "Alguns fragmentos do arquivo não chegaram ao Agent.",
    chunk_checksum_mismatch: "A integridade de um fragmento falhou. Tente enviar novamente."
  };

  function storedTeamModel() {
    try {
      return window.localStorage.getItem(TEAM_MODEL_STORAGE_KEY) || "auto";
    } catch {
      return "auto";
    }
  }

  function persistTeamModel(model) {
    try {
      window.localStorage.setItem(TEAM_MODEL_STORAGE_KEY, model);
    } catch {
      // The selector remains functional when browser storage is unavailable.
    }
  }

  function updateTeamModelHint() {
    const hint = $("agentTeamModelHint");
    if (!hint) return;
    hint.textContent = state.selectedTeamModel === "auto"
      ? "Seleção automática por capacidade · um modelo para os cinco papéis."
      : "Modelo fixado para os cinco papéis nesta execução.";
  }

  function populateTeamModelSelector(models) {
    const select = $("agentTeamModelSelect");
    if (!select) return;
    const available = (Array.isArray(models) ? models : [])
      .filter(item => item && item.ready === true && item.backend === "ollama"
        && typeof item.name === "string"
        && /^[A-Za-z0-9][A-Za-z0-9._/-]{0,127}(?::[A-Za-z0-9][A-Za-z0-9._-]{0,63})?$/.test(item.name))
      .sort((left, right) => left.name.localeCompare(right.name));
    state.availableTeamModels = available.map(item => item.name);

    const automatic = document.createElement("option");
    automatic.value = "auto";
    automatic.textContent = "Automático · melhor opção compatível";
    select.replaceChildren(automatic);
    for (const item of available) {
      const option = document.createElement("option");
      option.value = item.name;
      const size = Number(item.size_bytes);
      const sizeLabel = Number.isFinite(size) && size > 0
        ? " · " + (size / (1024 ** 3)).toFixed(1) + " GiB"
        : "";
      option.textContent = item.name + sizeLabel;
      select.append(option);
    }

    const stored = storedTeamModel();
    const validStored = stored === "auto" || state.availableTeamModels.includes(stored);
    state.selectedTeamModel = validStored ? stored : "auto";
    select.value = state.selectedTeamModel;
    if (!validStored) persistTeamModel("auto");
    updateTeamModelHint();
    select.disabled = !state.ready || !available.length;
  }

  function setNotice(message, kind = "") {
    const notice = $("agentsNotice");
    const target = $("agentsNoticeText");
    if (target) target.textContent = message;
    if (notice) notice.dataset.state = kind;
  }

  const THINK_MODE_LABELS = { off: "Desligado", normal: "Normal", deep: "Deep", extended: "Extended" };
  function renderTeamIcon(name) {
    const renderer = window.IAlocalLucideSvg;
    if (typeof renderer === "function") {
      const markup = renderer(name, "agents-team-icon");
      if (markup) {
        // Keep the same wrapper > SVG DOM used by static [data-lucide] controls.
        return '<span data-lucide="' + name + '" aria-hidden="true">' + markup + '</span>';
      }
    }
    return '<span data-lucide="' + name + '" aria-hidden="true"></span>';
  }

  const TEAM_ATTACHMENT_EXTENSIONS = new Set([
    ".txt", ".md", ".csv", ".json", ".docx", ".xlsx", ".pptx", ".pdf",
    ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".py", ".js", ".mjs",
    ".cjs", ".ts", ".tsx", ".jsx", ".html", ".htm", ".css", ".scss", ".sh",
    ".bash", ".rs", ".toml", ".yaml", ".yml", ".xml", ".sql", ".c", ".h",
    ".cc", ".cpp", ".hpp", ".java", ".go", ".rb", ".php", ".swift", ".kt", ".kts"
  ]);
  const TEAM_MAX_FILE_BYTES = 100 * 1024 * 1024;
  const TEAM_MAX_ATTACHMENTS = 10;

  function renderThinkControl() {
    const button = $("agentTeamThinkToggle");
    const panel = $("agentTeamThinkPanel");
    const label = $("agentTeamThinkModeLabel");
    const mode = state.thinkEnabled && ["normal", "deep", "extended"].includes(state.thinkMode)
      ? state.thinkMode : "off";
    if (button) {
      button.classList.toggle("is-active", mode !== "off");
      button.classList.toggle("is-menu-open", state.thinkPanelOpen);
      button.setAttribute("aria-pressed", String(mode !== "off"));
      button.setAttribute("aria-expanded", String(state.thinkPanelOpen));
      button.setAttribute("aria-label", "Modo Think " + THINK_MODE_LABELS[mode] + ". Abrir opções de raciocínio.");
      button.title = "Modo Think: " + THINK_MODE_LABELS[mode] + ".";
    }
    if (label) label.textContent = THINK_MODE_LABELS[mode];
    if (panel) panel.hidden = !state.thinkPanelOpen;
    document.querySelectorAll("#agentTeamThinkPanel [data-think-mode]").forEach(option => {
      option.setAttribute("aria-pressed", String(option.dataset.thinkMode === mode));
    });
  }

  async function loadThinkPreferences() {
    try {
      const data = await request("/v1/settings/preferences");
      const preferences = data.settings && typeof data.settings === "object" ? data.settings : {};
      const mode = ["normal", "deep", "extended"].includes(preferences.think_mode)
        ? preferences.think_mode : "normal";
      state.thinkEnabled = preferences.chat_think_enabled === true;
      state.thinkMode = state.thinkEnabled ? mode : "off";
    } catch {
      state.thinkEnabled = false;
      state.thinkMode = "off";
    }
    renderThinkControl();
  }

  async function selectThinkMode(mode) {
    if (!Object.prototype.hasOwnProperty.call(THINK_MODE_LABELS, mode) || state.busy) return;
    const patch = mode === "off"
      ? { chat_think_enabled: false }
      : { think_mode: mode, chat_think_enabled: true };
    try {
      await request("/v1/settings/preferences", { method: "POST", body: JSON.stringify(patch) });
      state.thinkEnabled = mode !== "off";
      state.thinkMode = mode;
      state.thinkPanelOpen = false;
      renderThinkControl();
      setNotice(
        mode === "off" ? "Think desligado para as próximas execuções."
          : "Think " + THINK_MODE_LABELS[mode] + " selecionado para os cinco papéis da equipe.",
        "ok"
      );
    } catch (error) {
      setNotice(error.message || "Não foi possível salvar o modo Think.", "error");
    }
  }

  function formatTeamFileSize(value) {
    const bytes = Math.max(0, Number(value) || 0);
    if (bytes < 1024) return bytes + " B";
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(bytes < 10 * 1024 ? 1 : 0) + " KB";
    return (bytes / (1024 * 1024)).toFixed(1) + " MB";
  }

  function createTeamConversationId() {
    if (!window.crypto || typeof window.crypto.getRandomValues !== "function") {
      throw new Error("Este navegador não oferece geração segura de identificadores para a conversa local.");
    }
    const bytes = new Uint8Array(16);
    window.crypto.getRandomValues(bytes);
    return Array.from(bytes, value => value.toString(16).padStart(2, "0")).join("");
  }

  function getConversationAttachmentIds() {
    const ids = new Set();
    const messages = Array.isArray(state.currentConversation?.messages) ? state.currentConversation.messages : [];
    for (const message of messages) {
      for (const attachment of Array.isArray(message?.attachments) ? message.attachments : []) {
        const id = String(attachment?.attachment_id || attachment?.id || "");
        if (id) ids.add(id);
      }
    }
    return ids;
  }

  function renderTeamAttachmentList() {
    const target = $("agentTeamAttachmentList");
    if (!target) return;
    target.replaceChildren();
    target.hidden = state.stagedAttachments.length === 0;
    for (const file of state.stagedAttachments) {
      const row = document.createElement("div");
      row.className = "agents-attachment-chip";
      const icon = document.createElement("span");
      icon.className = "agents-attachment-chip-icon";
      icon.textContent = (file.name.split(".").pop() || "FILE").slice(0, 4).toUpperCase();
      const meta = document.createElement("span");
      meta.className = "agents-attachment-chip-meta";
      const name = document.createElement("strong");
      name.textContent = file.name;
      const size = document.createElement("small");
      size.textContent = formatTeamFileSize(file.size);
      meta.append(name, size);
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "agents-attachment-remove";
      remove.dataset.removeTeamAttachment = String(state.stagedAttachments.indexOf(file));
      remove.setAttribute("aria-label", "Remover " + file.name);
      remove.textContent = "×";
      row.append(icon, meta, remove);
      target.append(row);
    }
  }

  function renderTeamMessageAttachments(target, attachments) {
    if (!target) return;
    target.replaceChildren();
    const items = Array.isArray(attachments) ? attachments.filter(item => item && typeof item === "object") : [];
    target.hidden = items.length === 0;
    if (!items.length) return;
    target.className = "chat-message-attachments agents-message-attachments";
    const heading = document.createElement("div");
    heading.className = "chat-message-attachments-heading";
    heading.textContent = "Arquivos enviados";
    target.append(heading);
    for (const item of items) {
      const card = document.createElement("div");
      card.className = "chat-message-attachment-card";
      const top = document.createElement("div");
      top.className = "chat-message-attachment-top";
      const icon = document.createElement("span");
      icon.className = "chat-message-attachment-icon";
      icon.textContent = (String(item.filename || item.original_name || "FILE").split(".").pop() || "FILE").slice(0, 4).toUpperCase();
      const meta = document.createElement("span");
      meta.className = "chat-message-attachment-meta";
      const name = document.createElement("strong");
      name.className = "chat-message-attachment-name";
      name.textContent = String(item.filename || item.original_name || "Arquivo");
      const size = document.createElement("small");
      size.className = "chat-message-attachment-size";
      size.textContent = item.size_bytes ? formatTeamFileSize(item.size_bytes) : "Referência local · conteúdo privado";
      meta.append(name, size);
      const status = document.createElement("span");
      status.className = "chat-message-attachment-state";
      status.textContent = "Anexado";
      top.append(icon, meta, status);
      card.append(top);
      if (typeof item.sha256 === "string" && item.sha256) {
        const integrity = document.createElement("div");
        integrity.className = "chat-message-attachment-integrity";
        integrity.textContent = "SHA-256 · " + item.sha256.slice(0, 16) + "…";
        card.append(integrity);
      }
      target.append(card);
    }
  }

  async function readTeamUploadJson(response) {
    let payload = {};
    try { payload = await response.json(); } catch {}
    if (!response.ok) {
      const error = new Error(errorMessage(payload.error, payload.error || ("O Agent respondeu HTTP " + response.status + ".")));
      error.code = payload.error || "team_attachment_upload_failed";
      error.status = response.status;
      throw error;
    }
    return payload;
  }

  async function teamChunkSha256(buffer) {
    if (!window.crypto?.subtle) throw new Error("WebCrypto SHA-256 não está disponível para validar os anexos.");
    const digest = await window.crypto.subtle.digest("SHA-256", buffer);
    return Array.from(new Uint8Array(digest), value => value.toString(16).padStart(2, "0")).join("");
  }

  async function uploadTeamAttachment(file, conversationId) {
    const session = await request("/v1/chat/uploads/init", {
      method: "POST",
      body: JSON.stringify({ conversation_id: conversationId, filename: file.name, size_bytes: file.size })
    });
    if (!session.upload_id || !Number.isInteger(session.chunk_size) || !Number.isInteger(session.total_chunks)) {
      throw new Error("O Agent retornou um manifesto de upload inválido.");
    }
    try {
      for (let index = 0; index < session.total_chunks; index++) {
        const start = index * session.chunk_size;
        const end = Math.min(file.size, start + session.chunk_size);
        const buffer = await file.slice(start, end).arrayBuffer();
        const checksum = await teamChunkSha256(buffer);
        const url = API + "/v1/chat/uploads/" + session.upload_id + "/chunks/" + index
          + "?conversation_id=" + encodeURIComponent(conversationId);
        const response = await fetch(url, {
          method: "POST",
          mode: "cors",
          credentials: "omit",
          cache: "no-store",
          targetAddressSpace: "loopback",
          headers: {
            [CLIENT_HEADER]: CLIENT_VALUE,
            "Content-Type": "application/octet-stream",
            "X-IAlocal-Chunk-SHA256": checksum
          },
          body: buffer
        });
        await readTeamUploadJson(response);
        const percent = Math.min(100, end / file.size * 100);
        setNotice("Enviando " + file.name + " · " + percent.toFixed(1) + "%", "info");
      }
      const completed = await request("/v1/chat/uploads/" + session.upload_id + "/complete", {
        method: "POST",
        body: JSON.stringify({ conversation_id: conversationId })
      });
      if (!completed.attachment || !completed.attachment.attachment_id) {
        throw new Error("O Agent não confirmou a publicação do anexo.");
      }
      return {
        id: completed.attachment.attachment_id,
        filename: completed.attachment.original_name,
        sizeBytes: completed.attachment.size_bytes,
        sha256: completed.attachment.sha256,
        expiresAt: completed.attachment.expires_at
      };
    } catch (error) {
      try {
        await request("/v1/chat/uploads/" + session.upload_id + "/cancel", {
          method: "POST",
          body: JSON.stringify({ conversation_id: conversationId })
        });
      } catch {}
      throw error;
    }
  }

  async function uploadStagedTeamAttachments(conversationId) {
    const references = [];
    const existingIds = getConversationAttachmentIds();
    for (const file of state.stagedAttachments) {
      let uploaded = state.uploadedStagedAttachments.find(item => item.file === file)?.attachment;
      if (!uploaded) {
        uploaded = await uploadTeamAttachment(file, conversationId);
        state.uploadedStagedAttachments.push({ file, attachment: uploaded });
      }
      if (!existingIds.has(uploaded.id)) {
        references.push(uploaded);
        existingIds.add(uploaded.id);
      }
    }
    return references;
  }

  async function removeStagedTeamAttachment(index) {
    if (state.busy || !Number.isInteger(index) || index < 0 || index >= state.stagedAttachments.length) return;
    const file = state.stagedAttachments[index];
    const uploaded = state.uploadedStagedAttachments.find(item => item.file === file)?.attachment;
    if (uploaded && state.currentConversationId) {
      try {
        await request("/v1/chat/attachments/delete", {
          method: "POST",
          body: JSON.stringify({ conversation_id: state.currentConversationId, attachment_ids: [uploaded.id] })
        });
      } catch (error) {
        setNotice(error.message || "Não foi possível excluir o arquivo enviado.", "error");
        return;
      }
    }
    state.stagedAttachments.splice(index, 1);
    state.uploadedStagedAttachments = state.uploadedStagedAttachments.filter(item => item.file !== file);
    renderTeamAttachmentList();
  }

  function discardStagedTeamAttachments(previousConversationId) {
    const attachedIds = getConversationAttachmentIds();
    const unreferencedIds = state.uploadedStagedAttachments
      .map(item => item.attachment?.id)
      .filter(id => id && !attachedIds.has(id));
    state.stagedAttachments = [];
    state.uploadedStagedAttachments = [];
    renderTeamAttachmentList();
    if (previousConversationId && unreferencedIds.length) {
      void request("/v1/chat/attachments/delete", {
        method: "POST",
        body: JSON.stringify({
          conversation_id: previousConversationId,
          attachment_ids: unreferencedIds.slice(0, TEAM_MAX_ATTACHMENTS)
        })
      }).catch(() => {});
    }
  }

  function stageTeamFiles(files) {
    const currentCount = getConversationAttachmentIds().size + state.stagedAttachments.length;
    if (currentCount + files.length > TEAM_MAX_ATTACHMENTS) {
      setNotice("Cada conversa pode conter até 10 anexos.", "warn");
      return;
    }
    const accepted = [];
    for (const file of files) {
      const dot = file.name.lastIndexOf(".");
      const extension = dot >= 0 ? file.name.slice(dot).toLowerCase() : "";
      if (!TEAM_ATTACHMENT_EXTENSIONS.has(extension)) {
        setNotice("Formato não permitido: " + file.name, "warn");
        continue;
      }
      if (!file.size || file.size > TEAM_MAX_FILE_BYTES) {
        setNotice("O arquivo precisa ter conteúdo e não pode exceder 100 MiB: " + file.name, "warn");
        continue;
      }
      if (state.stagedAttachments.some(item => item.name === file.name && item.size === file.size && item.lastModified === file.lastModified)) {
        continue;
      }
      accepted.push(file);
    }
    const remaining = Math.max(0, TEAM_MAX_ATTACHMENTS - currentCount);
    state.stagedAttachments.push(...accepted.slice(0, remaining));
    renderTeamAttachmentList();
    if (accepted.length) setNotice(accepted.length + " arquivo(s) pronto(s) para envio local.", "ok");
  }

  function errorMessage(code, fallback) {
    return errors[code] || fallback || code || "Falha na conversa compartilhada.";
  }

  function setBusy(value) {
    state.busy = Boolean(value);
    if (!state.busy) {
      state.cancelRequested = false;
      state.cancelRequestSent = false;
      state.activeConversationId = "";
    }
    const button = $("agentTeamRunButton");
    if (button) {
      button.disabled = !state.ready || (state.busy && state.cancelRequested);
      button.setAttribute("aria-label", state.busy ? (state.cancelRequested ? "Cancelando execução" : "Parar execução") : "Enviar mensagem à equipe");
      button.title = state.busy ? (state.cancelRequested ? "Aguardando a parada segura" : "Parar execução") : "Enviar mensagem à equipe";
      button.innerHTML = state.busy
        ? (state.cancelRequested
          ? renderTeamIcon("loader-circle") + '<span>Cancelando…</span>'
          : renderTeamIcon("square") + '<span>Parar</span>')
        : renderTeamIcon("arrow-up") + '<span>Enviar</span>';
    }
    const prompt = $("agentTeamTask");
    if (prompt) prompt.disabled = state.busy || !state.ready;
    const modelSelect = $("agentTeamModelSelect");
    if (modelSelect) modelSelect.disabled = state.busy || !state.ready || !state.availableTeamModels.length;
    const attachmentButton = $("agentTeamAttachmentButton");
    const attachmentInput = $("agentTeamAttachmentInput");
    if (attachmentButton) attachmentButton.disabled = state.busy || !state.ready;
    if (attachmentInput) attachmentInput.disabled = state.busy || !state.ready;
    const thinkToggle = $("agentTeamThinkToggle");
    if (thinkToggle) thinkToggle.disabled = state.busy || !state.ready;
    if (state.busy && state.thinkPanelOpen) {
      state.thinkPanelOpen = false;
      renderThinkControl();
    }
    const historyToggle = $("agentTeamHistoryToggle");
    if (historyToggle) historyToggle.disabled = false;
    const newConversation = $("agentTeamNewConversation");
    if (newConversation) newConversation.disabled = state.busy;
    document.querySelectorAll("#agentTeamHistory .chat-history-open").forEach(item => {
      item.disabled = state.busy;
    });
    document.querySelectorAll("#agentTeamHistory .chat-history-delete").forEach(item => {
      item.disabled = state.busy && item.dataset.deleteTeamConversationId === state.activeConversationId;
    });
    const monitor = $("agentTeamMonitor");
    if (monitor) monitor.setAttribute("aria-busy", state.busy ? "true" : "false");
  }

  async function request(path, options = {}) {
    let response;
    try {
      response = await fetch(API + path, {
        ...options,
        mode: "cors",
        credentials: "omit",
        cache: "no-store",
        targetAddressSpace: "loopback",
        headers: {
          [CLIENT_HEADER]: CLIENT_VALUE,
          ...(options.body ? { "Content-Type": "application/json" } : {}),
          ...(options.headers || {})
        }
      });
    } catch (cause) {
      const error = new Error("Não foi possível alcançar 127.0.0.1:47653. Confirme se o IAlocal Agent está ativo e autorize o acesso à rede local.");
      error.code = "agent_unreachable";
      error.cause = cause;
      throw error;
    }
    let payload = {};
    try { payload = await response.json(); } catch {}
    if (!response.ok) {
      let code = payload.error || "";
      const isDeleteRequest = String(options.method || "GET").toUpperCase() === "DELETE";
      if (isDeleteRequest && [405, 501].includes(response.status)) {
        code = "agent_history_delete_api_unavailable";
      }
      if (path === "/health" && response.status === 404) code = "agent_api_missing";
      const fallback = payload.detail || payload.message || ("O Agent respondeu HTTP " + response.status + ".");
      const error = new Error(errorMessage(code, fallback));
      error.code = code;
      error.status = response.status;
      error.details = payload.details || null;
      error.errno = Number.isInteger(payload.errno) ? payload.errno : null;
      error.filesystemError = typeof payload.filesystem_error === "string" ? payload.filesystem_error : "";
      throw error;
    }
    return payload;
  }

  function versionAtLeast(current, minimum) {
    const parse = value => String(value || "").match(/\d+/g)?.map(Number) || [];
    const left = parse(current);
    const right = parse(minimum);
    if (!left.length || !right.length) return false;
    for (let i = 0; i < Math.max(left.length, right.length); i += 1) {
      const a = left[i] || 0;
      const b = right[i] || 0;
      if (a !== b) return a > b;
    }
    return true;
  }

  function formatTime(value) {
    if (!value) return "data indisponível";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return "data indisponível";
    return new Intl.DateTimeFormat("pt-BR", {
      dateStyle: "short", timeStyle: "short"
    }).format(date);
  }

  function stageLabel(stage) {
    const labels = {
      planning: "Planejamento",
      specialist_report: "Relatório do especialista",
      peer_review_started: "Auditoria iniciada",
      peer_review: "Revisão cruzada",
      synthesis_started: "Síntese iniciada",
      final: "Síntese do Coordenador",
      final_fallback: "Consolidação de contingência",
      final_artifact: "Artefato + síntese",
      artifact_checkpoint: "Checkpoint do artefato"
    };
    return labels[stage] || "Mensagem da equipe";
  }

  function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, character => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
    }[character]));
  }

  function appendTeamInlineMarkdown(parent, text) {
    const source = String(text || "");
    const tokenPattern = /\[([^\]]+)\]\(([^)\s]+)\)|\x60([^\x60]+)\x60|\*\*([^*]+)\*\*|~~([^~]+)~~|\*([^*]+)\*/g;
    let offset = 0;
    let match;
    while ((match = tokenPattern.exec(source)) !== null) {
      if (match.index > offset) parent.append(document.createTextNode(source.slice(offset, match.index)));
      let node = null;
      if (match[1] !== undefined) {
        try {
          const url = new URL(match[2], window.location.href);
          if (["http:", "https:", "mailto:"].includes(url.protocol)) {
            node = document.createElement("a");
            node.textContent = match[1];
            node.href = url.href;
            if (url.origin !== window.location.origin) {
              node.target = "_blank";
              node.rel = "noopener noreferrer";
            }
          }
        } catch {}
      } else if (match[3] !== undefined) {
        node = document.createElement("code");
        node.textContent = match[3];
      } else if (match[4] !== undefined) {
        node = document.createElement("strong");
        node.textContent = match[4];
      } else if (match[5] !== undefined) {
        node = document.createElement("del");
        node.textContent = match[5];
      } else if (match[6] !== undefined) {
        node = document.createElement("em");
        node.textContent = match[6];
      }
      if (node) parent.append(node);
      else parent.append(document.createTextNode(match[0]));
      offset = match.index + match[0].length;
    }
    if (offset < source.length) parent.append(document.createTextNode(source.slice(offset)));
  }

  function renderTeamMarkdown(target, content) {
    if (!target) return;
    const lines = String(content ?? "").replace(/\r\n?/g, "\n").split("\n");
    target.replaceChildren();
    let index = 0;
    while (index < lines.length) {
      const line = lines[index];
      if (!line.trim()) { index += 1; continue; }

      const fence = line.match(/^\s*\x60{3}([A-Za-z0-9_+-]*)\s*$/);
      if (fence) {
        const codeLines = [];
        index += 1;
        while (index < lines.length && !/^\s*\x60{3}\s*$/.test(lines[index])) {
          codeLines.push(lines[index]);
          index += 1;
        }
        if (index < lines.length) index += 1;
        const pre = document.createElement("pre");
        const code = document.createElement("code");
        if (fence[1]) code.className = "language-" + fence[1].slice(0, 32);
        code.textContent = codeLines.join("\n");
        pre.append(code);
        target.append(pre);
        continue;
      }

      const heading = line.match(/^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$/);
      if (heading) {
        const element = document.createElement("h" + heading[1].length);
        appendTeamInlineMarkdown(element, heading[2]);
        target.append(element);
        index += 1;
        continue;
      }

      const unordered = line.match(/^\s*[-*+]\s+(.+)$/);
      const ordered = line.match(/^\s*\d+[.)]\s+(.+)$/);
      if (unordered || ordered) {
        const list = document.createElement(ordered ? "ol" : "ul");
        const itemPattern = ordered ? /^\s*\d+[.)]\s+(.+)$/ : /^\s*[-*+]\s+(.+)$/;
        while (index < lines.length) {
          const item = lines[index].match(itemPattern);
          if (!item) break;
          const li = document.createElement("li");
          appendTeamInlineMarkdown(li, item[1]);
          list.append(li);
          index += 1;
        }
        target.append(list);
        continue;
      }

      if (/^\s*>\s?/.test(line)) {
        const quote = document.createElement("blockquote");
        while (index < lines.length && /^\s*>\s?/.test(lines[index])) {
          const paragraph = document.createElement("p");
          appendTeamInlineMarkdown(paragraph, lines[index].replace(/^\s*>\s?/, ""));
          quote.append(paragraph);
          index += 1;
        }
        target.append(quote);
        continue;
      }

      const paragraphLines = [];
      while (index < lines.length && lines[index].trim()
        && !/^\s*\x60{3}/.test(lines[index])
        && !/^\s{0,3}#{1,6}\s+/.test(lines[index])
        && !/^\s*[-*+]\s+/.test(lines[index])
        && !/^\s*\d+[.)]\s+/.test(lines[index])
        && !/^\s*>\s?/.test(lines[index])) {
        paragraphLines.push(lines[index]);
        index += 1;
      }
      const paragraph = document.createElement("p");
      paragraphLines.forEach((part, partIndex) => {
        if (partIndex) paragraph.append(document.createElement("br"));
        appendTeamInlineMarkdown(paragraph, part);
      });
      target.append(paragraph);
    }
  }

  function teamSessionIsActive(status) {
    return ["planning", "executing", "reviewing", "synthesizing"].includes(String(status || ""));
  }

  function teamProgressText(session) {
    const participants = Array.isArray(session.participants) ? session.participants : [];
    const completed = participants.filter(item => item.status === "completed").length;
    const running = participants.filter(item => item.status === "running").length;
    const failed = participants.filter(item => item.status === "failed").length;
    if (session.status === "planning") return "Coordenador está analisando o pedido e distribuindo as tarefas.";
    if (session.status === "executing") {
      return completed + "/" + participants.length + " especialistas concluídos" +
        (running ? " · " + running + " em execução" : "") +
        (failed ? " · " + failed + " com falha" : "") + ".";
    }
    if (session.status === "reviewing") return "Auditor está revisando os relatórios e verificando riscos.";
    if (session.status === "synthesizing") return "Coordenador está consolidando relatórios e revisão cruzada.";
    if (session.status === "failed") return "A execução foi encerrada com falha.";
    if (session.status === "cancelled") return "Execução cancelada · resultados concluídos preservados.";
    if (session.status === "partial") return "A equipe concluiu com resultados parciais.";
    return "Execução concluída.";
  }


  function renderTeamLiveProgress(session) {
    renderTeamTokenRate(session);
    const target = $("agentTeamLiveProgress");
    if (!target) return;
    const status = String(session.status || "planning");
    const participants = Array.isArray(session.participants) ? session.participants : [];
    const messages = Array.isArray(session.messages) ? session.messages : [];
    const reviews = Array.isArray(session.reviews) ? session.reviews : [];
    const stages = new Set(messages.map(item => item.stage));
    const specialistsDone = ["reviewing", "synthesizing", "completed", "partial", "failed"].includes(status)
      || (status === "cancelled" && participants.length > 0
        && participants.every(item => ["completed", "failed"].includes(item.status)));
    const completed = participants.filter(item => item.status === "completed").length;
    const running = participants.filter(item => item.status === "running").length;
    const failed = participants.filter(item => item.status === "failed").length;
    const queued = participants.filter(item => item.status === "queued").length;
    const review = reviews[reviews.length - 1] || null;
    const reviewStarted = status === "reviewing" || stages.has("peer_review_started");
    const reviewDone = Boolean(review && ["completed", "unverified", "failed"].includes(review.status))
      || stages.has("peer_review") || ["synthesizing", "completed", "partial"].includes(status);
    const synthesisStarted = status === "synthesizing" || stages.has("synthesis_started");
    const synthesisDone = ["completed", "partial"].includes(status)
      || stages.has("final") || stages.has("final_fallback") || stages.has("final_artifact");

    const phaseState = (done, active, stopped = false, failed = false) => {
      if (failed) return ["Falhou", "failed"];
      if (stopped && !done) return ["Interrompido", "cancelled"];
      if (done) return ["Concluído", "completed"];
      if (active) return ["Em andamento", "active"];
      return ["Na fila", "queued"];
    };
    const planningDone = stages.has("planning") || specialistsDone;
    const phases = [
      {
        title: "Coordenador · Planejamento",
        detail: planningDone
          ? "Plano definido e tarefas distribuídas."
          : "Analisando o pedido e organizando as atribuições.",
        state: phaseState(planningDone, status === "planning", status === "cancelled", status === "failed" && !planningDone)
      },
      {
        title: "Especialistas · Execução colaborativa",
        detail: participants.length
          ? completed + "/" + participants.length + " concluídos"
            + (running ? " · " + running + " em execução" : "")
            + (queued ? " · " + queued + " na fila" : "")
            + (failed ? " · " + failed + " com falha" : "")
          : "Aguardando a distribuição das tarefas.",
        state: phaseState(specialistsDone, status === "executing", status === "cancelled", status === "failed")
      },
      {
        title: "Auditor · Revisão cruzada",
        detail: review?.summary || (reviewStarted
          ? "Verificando os relatórios e os critérios de aceitação."
          : "Aguardando os relatórios dos especialistas."),
        state: phaseState(reviewDone, status === "reviewing", status === "cancelled", status === "failed" && reviewStarted && !reviewDone)
      },
      {
        title: "Coordenador · Síntese final",
        detail: synthesisDone
          ? "Consolidação final registrada."
          : (synthesisStarted
            ? "Reunindo os resultados para entregar a resposta."
            : "Aguardando a revisão cruzada."),
        state: phaseState(synthesisDone, status === "synthesizing", status === "cancelled", status === "failed" && synthesisStarted && !synthesisDone)
      }
    ];

    target.replaceChildren();
    const intro = document.createElement("p");
    intro.className = "agents-team-live-summary";
    intro.textContent = teamProgressText(session);
    target.append(intro);

    for (const phase of phases) {
      const card = document.createElement("article");
      card.className = "agents-team-live-phase is-" + phase.state[1];
      const copy = document.createElement("div");
      copy.className = "agents-team-live-phase-copy";
      const heading = document.createElement("strong");
      heading.textContent = phase.title;
      const detail = document.createElement("small");
      detail.textContent = phase.detail;
      copy.append(heading, detail);
      const badge = document.createElement("span");
      badge.className = "agents-team-live-phase-state is-" + phase.state[1];
      badge.textContent = phase.state[0];
      card.append(copy, badge);
      target.append(card);
    }
  }

  async function sendTeamCancellation(sessionId) {
    if (!sessionId || !state.cancelRequested || state.cancelRequestSent) return;
    state.cancelRequestSent = true;
    try {
      const result = await request(
        "/v1/agents/team/sessions/" + encodeURIComponent(sessionId) + "/cancel",
        { method: "POST", body: JSON.stringify({}) }
      );
      const status = $("agentTeamStatus");
      if (result.status === "cancelling") {
        if (status) status.textContent = "Parada solicitada · aguardando as inferências já iniciadas terminarem.";
        setNotice("Parada solicitada. A equipe vai preservar o que já concluiu e não iniciará novas fases.", "warn");
      } else {
        if (status) status.textContent = "A execução terminou antes de a parada ser aplicada.";
      }
    } catch (error) {
      state.cancelRequested = false;
      state.cancelRequestSent = false;
      setBusy(true);
      const status = $("agentTeamStatus");
      if (status) status.textContent = "Não foi possível solicitar a parada. A execução continua ativa.";
      setNotice(error.message || errorMessage("agent_team_cancellation_unavailable"), "error");
    }
  }

  function cancelTeamRun() {
    if (!state.busy || state.cancelRequested) return;
    state.cancelRequested = true;
    setBusy(true);
    const status = $("agentTeamStatus");
    if (status) status.textContent = "Parada solicitada · finalizando somente as inferências já iniciadas.";
    setNotice("Interrupção cooperativa solicitada. As etapas seguintes serão interrompidas e os resultados concluídos serão preservados.", "warn");
    if (state.monitorSessionId) void sendTeamCancellation(state.monitorSessionId);
  }
  function setTeamMonitorVisible(visible) {
    const section = $("agentTeamProgress");
    const workbench = $("agentTeamConsole");
    const shouldShow = Boolean(visible);
    if (section) section.hidden = !shouldShow;
    if (workbench) workbench.classList.toggle("has-team-progress", shouldShow);
  }

  function renderTeamProgress(session) {
    const section = $("agentTeamProgress");
    const target = $("agentTeamProgressList");
    const summary = $("agentTeamProgressSummary");
    const detailsButton = $("agentTeamDetailsToggle");
    const emptyState = $("agentTeamProgressEmpty");
    if (!section || !target) return;

    const participants = Array.isArray(session.participants) ? session.participants : [];
    const reviews = Array.isArray(session.reviews) ? session.reviews : [];
    const review = reviews.find(item => item.agent || item.agent_id) || null;
    const active = teamSessionIsActive(session.status);
    const hasSessionDetails = Boolean(
      session.message || session.final_output || participants.length || reviews.length || active ||
      session.plan?.assignments?.length || session.messages?.length ||
      session.errors?.length || session.recovered_errors?.length || session.artifacts?.length
    );

    // Only show the right dock for an actual team execution/session. The idle
    // conversation keeps the full Chat column and does not reserve empty space.
    setTeamMonitorVisible(hasSessionDetails);
    target.hidden = !hasSessionDetails;
    if (emptyState) emptyState.hidden = true;
    if (detailsButton) detailsButton.hidden = !hasSessionDetails;
    target.replaceChildren();
    if (summary) summary.textContent = teamProgressText(session);
    if (!hasSessionDetails) return;
    renderTeamLiveProgress(session);

    const coordinatorStatus = session.status === "planning" ? "Planejando"
      : session.status === "synthesizing" ? "Consolidando"
      : ["completed", "partial"].includes(session.status) ? "Concluído"
      : ["failed", "cancelled"].includes(session.status) ? "Interrompido"
      : "Orquestrando";
    const coordinatorClass = session.status === "failed" ? "failed"
      : session.status === "cancelled" ? "cancelled"
      : ["completed", "partial"].includes(session.status) ? "completed"
      : "running";
    const items = [{
      name: "Coordenador",
      role: "Planejamento e síntese",
      status: coordinatorStatus,
      statusClass: coordinatorClass
    }];

    for (const participant of participants) {
      const status = session.status === "cancelled" && participant.status === "queued"
        ? ["Interrompido", "cancelled"]
        : ({
          queued: ["Na fila", "queued"],
          running: ["Trabalhando", "running"],
          completed: ["Concluído", "completed"],
          failed: ["Falhou", "failed"]
        }[participant.status] || ["Aguardando", "queued"]);
      items.push({
        name: participant.name || "Especialista",
        role: participant.role || "Especialista",
        status: status[0],
        statusClass: status[1]
      });
    }

    const auditorStatus = review?.status === "completed" ? ["Concluído", "completed"]
      : review?.status === "failed" ? ["Falhou", "failed"]
      : session.status === "reviewing" ? ["Revisando", "running"]
      : session.status === "cancelled" ? ["Interrompido", "cancelled"]
      : ["Aguardando", "queued"];
    items.push({
      name: review?.agent || "Auditor",
      role: "Revisão cruzada",
      status: auditorStatus[0],
      statusClass: auditorStatus[1]
    });

    for (const item of items) {
      const card = document.createElement("article");
      card.className = "agents-team-progress-item";
      card.setAttribute("role", "listitem");
      const copy = document.createElement("div");
      copy.className = "agents-team-progress-copy";
      const name = document.createElement("strong");
      name.textContent = item.name;
      const role = document.createElement("small");
      role.textContent = item.role;
      copy.append(name, role);
      const badge = document.createElement("span");
      badge.className = "agents-team-progress-state is-" + item.statusClass;
      badge.textContent = item.status;
      card.append(copy, badge);
      target.append(card);
    }
  }

  function stopTeamMonitorPolling() {
    state.pollingEnabled = false;
    if (state.monitorPollTimer !== null) {
      clearInterval(state.monitorPollTimer);
      state.monitorPollTimer = null;
    }
  }

  async function pollTeamMonitor() {
    if (!state.pollingEnabled || state.pollingInFlight) return;
    state.pollingInFlight = true;
    try {
      const data = await request("/v1/agents/team/sessions");
      if (!state.pollingEnabled) return;
      const sessions = Array.isArray(data.sessions) ? data.sessions : [];
      let candidate = state.monitorSessionId
        ? sessions.find(item => item.id === state.monitorSessionId)
        : null;
      if (!candidate) {
        candidate = sessions.find(item => {
          const messagePreview = String(item.message || "");
          // The sessions index deliberately truncates prompts to 280 chars.
          // Treat that stored preview as a prefix, not as the full user message.
          if (!messagePreview || !state.currentMessage.startsWith(messagePreview)) return false;
          const created = Date.parse(item.created_at || "");
          return !Number.isFinite(created) || created >= state.runStartedAt - 15000;
        });
      }
      if (!candidate || !candidate.id) return;
      state.monitorSessionId = candidate.id;
      if (candidate.conversation_id) {
        state.activeConversationId = String(candidate.conversation_id);
        renderTeamHistory(state.teamConversations);
      }
      if (state.cancelRequested && !state.cancelRequestSent) void sendTeamCancellation(candidate.id);
      const updatedAt = String(candidate.progress_revision ?? candidate.updated_at ?? candidate.finished_at ?? candidate.created_at ?? "");
      if (updatedAt && updatedAt === state.lastMonitorUpdatedAt) return;

      const full = await request("/v1/agents/team/sessions/" + encodeURIComponent(candidate.id));
      if (!state.pollingEnabled) return;
      const session = full.session || {};
      state.lastMonitorUpdatedAt = String(session.progress_revision ?? session.updated_at ?? session.finished_at ?? session.created_at ?? updatedAt);
      if (session.conversation_id) {
        state.activeConversationId = String(session.conversation_id);
        renderTeamHistory(state.teamConversations);
      }
      renderTeamSession(session);
      const status = $("agentTeamStatus");
      if (status && teamSessionIsActive(session.status)) {
        status.textContent = teamProgressText(session);
      } else if (state.monitorRecovered) {
        if (status) status.textContent = session.status === "cancelled"
          ? "Execução recuperada · cancelamento concluído."
          : (session.status === "partial"
            ? "Execução recuperada · resultado parcial disponível."
            : (session.status === "failed" ? "Execução recuperada · falha registrada." : "Execução recuperada e concluída."));
        stopTeamMonitorPolling();
        state.monitorRecovered = false;
        setBusy(false);
        void loadTeamHistory();
      }
      state.pollFailures = 0;
    } catch {
      // The POST remains authoritative; transient polling failures must not interrupt generation.
      // Sem POST (execução recuperada), avise depois de falhas repetidas.
      state.pollFailures = (state.pollFailures || 0) + 1;
      if (state.monitorRecovered && state.pollFailures === 5) {
        setNotice("Sem resposta do Agent. Verifique se ele está ativo; o acompanhamento continua tentando.", "error");
      }
    } finally {
      state.pollingInFlight = false;
    }
  }

  function startTeamMonitorPolling(message, sessionId = "", recovered = false) {
    stopTeamMonitorPolling();
    state.currentMessage = message;
    state.runStartedAt = Date.now();
    state.monitorSessionId = sessionId || "";
    state.lastMonitorUpdatedAt = "";
    state.monitorRecovered = Boolean(recovered);
    state.pollingEnabled = true;
    void pollTeamMonitor();
    state.monitorPollTimer = setInterval(() => { void pollTeamMonitor(); }, 1200);
  }

  function revokeArtifactUrls() {
    for (const url of state.artifactUrls) URL.revokeObjectURL(url);
    state.artifactUrls = [];
  }

  function artifactFilename(value) {
    const name = String(value || "artifact.html").replace(/[^A-Za-z0-9._-]+/g, "-").replace(/^\.+/, "");
    return name.slice(0, 100) || "artifact.html";
  }

  function buildArtifactPreview(content) {
    const policy = "default-src 'none'; script-src 'none'; script-src-attr 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:; connect-src 'none'; media-src 'none'; object-src 'none'; frame-src 'none'; child-src 'none'; worker-src 'none'; manifest-src 'none'; form-action 'none'; base-uri 'none'; navigate-to 'none'";
    if (typeof DOMParser === "undefined") {
      return '<!doctype html><html lang="pt-BR"><body><p>Prévia estática indisponível neste navegador.</p></body></html>';
    }

    // DOMParser creates an inert document. All executable or externally connected
    // elements/attributes are removed before the result enters the sandboxed iframe.
    const parsed = new DOMParser().parseFromString(String(content || ""), "text/html");
    parsed.querySelectorAll(
      "script, iframe, frame, frameset, fencedframe, portal, object, embed, link, base, form, meta[http-equiv], foreignObject"
    ).forEach(node => node.remove());

    for (const element of parsed.querySelectorAll("*")) {
      for (const attribute of [...element.attributes]) {
        const name = attribute.name.toLowerCase();
        const value = String(attribute.value || "").trim();
        if (
          name.startsWith("on")
          || ["srcdoc", "action", "formaction", "form", "target", "autofocus", "srcset"].includes(name)
        ) {
          element.removeAttribute(attribute.name);
          continue;
        }
        if (name === "href" || name === "xlink:href") {
          if (!value.startsWith("#")) element.removeAttribute(attribute.name);
          continue;
        }
        if (name === "src") {
          if (!/^data:image\/(?:png|jpeg|gif|webp);base64,/i.test(value)) {
            element.removeAttribute(attribute.name);
          }
        }
      }
      if (/^(INPUT|BUTTON|SELECT|TEXTAREA|OPTION)$/.test(element.tagName)) {
        element.setAttribute("disabled", "");
        element.removeAttribute("name");
      }
    }

    const runtimeHead =
      '<meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="' + policy + '">' +
      '<meta name="viewport" content="width=1600,initial-scale=1">' +
      '<style>html{position:relative!important;box-sizing:border-box!important;width:1600px!important;height:900px!important;min-width:1600px!important;min-height:900px!important;margin:0!important;overflow:hidden!important}body{position:fixed!important;inset:0!important;box-sizing:border-box!important;width:100vw!important;height:100vh!important;min-width:100vw!important;min-height:100vh!important;margin:0!important;overflow:hidden!important;background-position:center center!important;background-size:cover!important;background-repeat:no-repeat!important}</style>';
    let head = parsed.head;
    if (!head) {
      head = parsed.createElement("head");
      parsed.documentElement.insertBefore(head, parsed.body || null);
    }
    head.insertAdjacentHTML("afterbegin", runtimeHead);
    return "<!doctype html>\n" + parsed.documentElement.outerHTML;
  }

  function openArtifactPreview(artifact, trigger) {
    const existing = document.querySelector(".agents-team-preview-dialog");
    if (existing) existing.close();

    const filename = artifactFilename(artifact.filename);
    const dialog = document.createElement("dialog");
    dialog.className = "library-preview-dialog agents-team-preview-dialog";
    dialog.setAttribute("aria-labelledby", "agentsArtifactPreviewTitle");

    const header = document.createElement("header");
    header.className = "library-preview-dialog-header";
    const heading = document.createElement("div");
    heading.className = "library-preview-dialog-heading";
    const title = document.createElement("h2");
    title.id = "agentsArtifactPreviewTitle";
    title.textContent = filename;
    const subtitle = document.createElement("span");
    const isHtml = /\.html?$/i.test(filename) || String(artifact.mime_type || "").toLowerCase().includes("text/html");
    subtitle.textContent = isHtml
      ? "Prévia estática isolada · scripts e rede bloqueados"
      : "Conteúdo do arquivo · visualização local";
    heading.append(title, subtitle);

    const close = document.createElement("button");
    close.type = "button";
    close.className = "library-preview-dialog-close";
    close.setAttribute("aria-label", "Fechar prévia");
    close.textContent = "Fechar";
    close.addEventListener("click", () => dialog.close());
    header.append(heading, close);

    const stage = document.createElement("div");
    stage.className = "library-preview-dialog-stage";
    stage.setAttribute("aria-label", "Visualização ampliada do arquivo");
    const canvas = document.createElement("div");
    canvas.className = "library-preview-dialog-canvas";
    let frame = null;
    if (isHtml) {
      frame = document.createElement("iframe");
      frame.className = "library-preview-dialog-frame";
      frame.width = "1600";
      frame.height = "900";
      frame.title = "Pré-visualização estática isolada de " + filename;
      frame.setAttribute("sandbox", "");
      frame.setAttribute("referrerpolicy", "no-referrer");
      frame.setAttribute("loading", "eager");
      frame.srcdoc = buildArtifactPreview(artifact.content);
      canvas.appendChild(frame);
    } else {
      const source = document.createElement("pre");
      source.className = "agents-team-preview-source";
      source.textContent = String(artifact.content || "");
      canvas.appendChild(source);
    }
    stage.appendChild(canvas);
    dialog.append(header, stage);

    dialog.addEventListener("click", event => {
      if (event.target === dialog) dialog.close();
    });
    dialog.addEventListener("cancel", event => {
      event.preventDefault();
      dialog.close();
    });
    dialog.addEventListener("close", () => {
      dialog.remove();
      if (trigger?.isConnected) trigger.focus({ preventScroll: true });
    }, { once: true });

    document.body.appendChild(dialog);
    dialog.showModal();
    close.focus({ preventScroll: true });
  }

  function renderTeamArtifacts(artifacts, workspaceState) {
    revokeArtifactUrls();
    const previousDialog = document.querySelector(".agents-team-preview-dialog");
    if (previousDialog) previousDialog.close();
    const section = $("agentTeamArtifacts");
    const target = $("agentTeamArtifactList");
    if (!section || !target) return;
    target.replaceChildren();
    const items = Array.isArray(artifacts) ? artifacts : [];
    const valid = items.filter(item => item && typeof item.content === "string" && item.content.length > 0);
    const hasWorkspace = workspaceState && typeof workspaceState === "object";
    section.hidden = valid.length === 0 && !hasWorkspace;
    if (hasWorkspace) {
      const status = document.createElement("p");
      status.className = "agents-team-artifact-workspace-status";
      const revision = Number.isInteger(workspaceState.revision) ? workspaceState.revision : 0;
      const previewStatus = String(workspaceState.preview_status || "awaiting_structure");
      const previewText = previewStatus === "renderable"
        ? "prévia estática disponível"
        : (previewStatus === "blocked"
          ? "prévia bloqueada pela inspeção estrutural"
          : "aguardando estrutura suficiente para pré-visualização");
      status.textContent = "Workspace salvo · revisão " + revision + " · " + previewText + ". Scripts e rede permanecem bloqueados.";
      target.append(status);
    }
    for (const artifact of valid) {
      const filename = artifactFilename(artifact.filename);
      const card = document.createElement("article");
      card.className = "agents-team-artifact-card";

      const open = document.createElement("button");
      open.type = "button";
      open.className = "agents-team-attachment";
      open.setAttribute("aria-haspopup", "dialog");
      open.setAttribute("aria-label", "Abrir pré-visualização de " + filename);

      const icon = document.createElement("span");
      icon.className = "agents-team-attachment-icon";
      icon.setAttribute("aria-hidden", "true");
      icon.textContent = (filename.split(".").pop() || "FILE").slice(0, 4).toUpperCase();
      const copy = document.createElement("span");
      copy.className = "agents-team-attachment-copy";
      const title = document.createElement("strong");
      title.textContent = filename;
      const metadata = document.createElement("small");
      metadata.textContent = [
        String(artifact.language || "arquivo").toUpperCase(),
        Number.isFinite(Number(artifact.size_bytes)) ? formatArtifactSize(artifact.size_bytes) : "",
        "Revisão " + String(artifact.workspace_revision ?? artifact.revision ?? "—"),
        "Prévia estática isolada",
        "Clique para visualizar"
      ].filter(Boolean).join(" · ");
      copy.append(title, metadata);
      const openHint = document.createElement("span");
      openHint.className = "agents-team-attachment-open";
      openHint.setAttribute("aria-hidden", "true");
      openHint.textContent = "Visualizar ↗";
      open.append(icon, copy, openHint);
      open.addEventListener("click", () => openArtifactPreview(artifact, open));

      const download = document.createElement("a");
      download.className = "agents-team-artifact-download";
      download.textContent = "Baixar";
      download.download = filename;
      download.setAttribute("aria-label", "Baixar " + filename);
      const blob = new Blob([artifact.content], { type: artifact.mime_type || "text/html;charset=utf-8" });
      const objectUrl = URL.createObjectURL(blob);
      state.artifactUrls.push(objectUrl);
      download.href = objectUrl;

      card.append(open, download);
      target.append(card);
    }
  }

  function formatArtifactSize(value) {
    const bytes = Math.max(0, Number(value) || 0);
    if (bytes < 1024) return bytes + " B";
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(bytes < 10 * 1024 ? 1 : 0) + " KB";
    return (bytes / (1024 * 1024)).toFixed(1) + " MB";
  }
  function renderTeamGenerationDetails(session) {
    const button = $("agentTeamDetailsToggle");
    const content = $("agentTeamDetailsContent");
    const subtitle = $("agentTeamDetailsSubtitle");
    if (!button || !content) return;
    const previouslyOpen = new Set(
      [...content.querySelectorAll("details[open][data-detail-key]")].map(item => item.dataset.detailKey)
    );

    const participants = Array.isArray(session.participants) ? session.participants : [];
    const reviews = Array.isArray(session.reviews) ? session.reviews : [];
    const messages = Array.isArray(session.messages) ? session.messages : [];
    const errors = Array.isArray(session.errors) ? session.errors : [];
    const recovered = Array.isArray(session.recovered_errors) ? session.recovered_errors : [];
    const artifacts = Array.isArray(session.artifacts) ? session.artifacts : [];
    const plan = session.plan && typeof session.plan === "object" ? session.plan : {};
    const assignments = Array.isArray(plan.assignments) ? plan.assignments : [];
    const hasDetails = Boolean(
      participants.length || assignments.length || reviews.length || messages.length ||
      errors.length || recovered.length || artifacts.length || session.planner_metrics
    );
    button.hidden = !hasDetails;
    button.setAttribute("aria-expanded", $("agentTeamDetailsDialog")?.open ? "true" : "false");
    if (subtitle) {
      const statusLabels = {
        planning: "Planejamento",
        executing: "Execução",
        reviewing: "Auditoria",
        synthesizing: "Consolidação",
        completed: "Concluída",
        partial: "Concluída parcialmente",
        failed: "Interrompida"
      };
      subtitle.textContent = [
        statusLabels[session.status] || "Execução",
        formatTime(session.finished_at || session.created_at),
        participants.length + (participants.length === 1 ? " agente especialista" : " agentes especialistas")
      ].filter(Boolean).join(" · ");
    }

    content.replaceChildren();

    const makeSection = (title, description = "", options = {}) => {
      const section = document.createElement(options.collapsible ? "details" : "section");
      section.className = "agents-team-details-section" + (options.className ? " " + options.className : "");
      if (options.collapsible) {
        section.dataset.detailKey = "section:" + title;
        section.open = Boolean(options.open || previouslyOpen.has(section.dataset.detailKey));
      }
      const heading = options.collapsible ? document.createElement("summary") : document.createElement("h3");
      heading.textContent = title;
      section.append(heading);
      if (description) {
        const note = document.createElement("p");
        note.className = "agents-team-details-note";
        note.textContent = description;
        section.append(note);
      }
      content.append(section);
      return section;
    };
    const addField = (parent, label, value) => {
      if (value === undefined || value === null || value === "") return;
      if (typeof value === "object" && !Array.isArray(value) && Object.keys(value).length === 0) return;
      const row = document.createElement("div");
      row.className = "agents-team-details-field";
      const key = document.createElement("strong");
      key.textContent = label;
      const text = document.createElement("span");
      text.textContent = typeof value === "string" ? value : JSON.stringify(value, null, 2);
      row.append(key, text);
      parent.append(row);
    };
    const addMarkdown = (parent, label, value, className = "") => {
      if (value === undefined || value === null || value === "") return;
      const wrap = document.createElement("div");
      wrap.className = "agents-team-details-report" + (className ? " " + className : "");
      if (label) {
        const heading = document.createElement("strong");
        heading.textContent = label;
        wrap.append(heading);
      }
      const body = document.createElement("div");
      body.className = "agents-team-details-prose";
      renderTeamMarkdown(body, String(value));
      wrap.append(body);
      parent.append(wrap);
    };
    const addArray = (parent, label, values) => {
      if (!Array.isArray(values) || !values.length) return;
      const group = document.createElement("div");
      group.className = "agents-team-details-array";
      const heading = document.createElement("strong");
      heading.textContent = label;
      const list = document.createElement("ul");
      for (const value of values) {
        const item = document.createElement("li");
        item.textContent = typeof value === "string" ? value : JSON.stringify(value);
        list.append(item);
      }
      group.append(heading, list);
      parent.append(group);
    };
    const statusLabel = status => ({
      queued: "Na fila",
      running: "Em execução",
      completed: "Concluído",
      failed: "Falhou",
      unverified: "Não verificado",
      approve: "Aprovado",
      revise: "Precisa de ajustes",
      blocked: "Bloqueado"
    }[String(status || "")] || String(status || "Não informado"));
    const statusClass = status => ({
      completed: "is-completed",
      approve: "is-completed",
      running: "is-running",
      revise: "is-warning",
      blocked: "is-failed",
      failed: "is-failed",
      unverified: "is-warning"
    }[String(status || "")] || "is-neutral");

    const overview = makeSection("Visão geral da execução", "", { className: "is-overview" });
    const overviewGrid = document.createElement("div");
    overviewGrid.className = "agents-team-details-overview-grid";
    addField(overviewGrid, "Solicitação", String(session.message || ""));
    addField(overviewGrid, "Objetivo planejado", String(plan.objective || ""));
    addField(overviewGrid, "Estado", statusLabel(session.status));
    addField(overviewGrid, "Origem do planejamento", String(session.plan_source || "Não informada"));
    addField(overviewGrid, "Modelo compartilhado", String(session.shared_model || session.model_execution?.shared_model || session.coordinator_model || ""));
    addField(overviewGrid, "Escolha do modelo", session.model_execution?.selection_mode === "manual" ? "Manual" : "Automática");
    addField(overviewGrid, "Papéis configurados", String(session.model_execution?.configured_roles || ""));
    addField(overviewGrid, "Modo de execução", session.execution_mode === "hybrid_dag" ? "Híbrido (DAG)" : session.execution_mode === "sequential" ? "Sequencial" : "");
    addField(overviewGrid, "Think", session.think_enabled === true ? "Ativado · perfil compartilhado" : "Desativado");
    addField(overviewGrid, "Arquivos de entrada", String(Array.isArray(session.input_attachments) ? session.input_attachments.length : 0));
    addField(overviewGrid, "Concorrência efetiva", session.parallelism?.effective ? String(session.parallelism.effective) : "");
    addField(overviewGrid, "Início", formatTime(session.created_at));
    addField(overviewGrid, "Conclusão", formatTime(session.finished_at));
    overview.append(overviewGrid);

    const namesById = new Map(participants.map(item => [String(item.agent_id || ""), String(item.name || "Especialista")]));

    const coordinatorSection = makeSection("Coordenador · planejamento e síntese", "Organização do trabalho e consolidação da resposta.", { collapsible: true });
    addField(coordinatorSection, "Objetivo", String(plan.objective || ""));
    addField(coordinatorSection, "Origem do plano", String(session.plan_source || ""));
    addField(coordinatorSection, "Modelo usado", String(session.coordinator_model || session.planner_metrics?.selected_model || ""));
    addField(coordinatorSection, "Execução de planejamento", String(session.planner_metrics?.planner_run_id || ""));
    addField(coordinatorSection, "Execução de síntese", String(session.coordinator_run_id || ""));
    addField(coordinatorSection, "Métricas de planejamento", session.planner_metrics || {});
    addField(coordinatorSection, "Métricas de síntese", session.coordinator_metrics || {});
    if (session.synthesis_error) addMarkdown(coordinatorSection, "Falha de síntese", session.synthesis_error);

    const planSection = makeSection("Plano distribuído", assignments.length + " tarefa(s) distribuída(s)", { collapsible: true });
    const planGrid = document.createElement("div");
    planGrid.className = "agents-team-details-plan-grid";
    for (const assignment of assignments) {
      const card = document.createElement("article");
      card.className = "agents-team-details-plan-card";
      const name = document.createElement("strong");
      name.textContent = namesById.get(String(assignment.agent_id || "")) || "Agente atribuído";
      const task = document.createElement("p");
      task.textContent = String(assignment.task || "Tarefa não especificada");
      card.append(name, task);
      if (assignment.depends_on?.length) {
        const dependencyNames = assignment.depends_on.map(id => namesById.get(String(id)) || String(id));
        addField(card, "Dependências", dependencyNames.join(", "));
      }
      addField(card, "Entregável esperado", assignment.deliverable);
      addArray(card, "Critérios de aceitação", assignment.acceptance_criteria);
      planGrid.append(card);
    }
    if (!assignments.length) {
      const note = document.createElement("p");
      note.className = "agents-team-details-empty";
      note.textContent = "O plano detalhado não foi registrado nesta sessão.";
      planGrid.append(note);
    }
    planSection.append(planGrid);

    const agentsSection = makeSection("Contribuições dos agentes", participants.length + " especialista(s)", { className: "is-agent-list" });
    const agentGrid = document.createElement("div");
    agentGrid.className = "agents-team-details-agent-list";
    for (const participant of participants) {
      const agent = document.createElement("details");
      agent.className = "agents-team-details-agent";
      agent.dataset.detailKey = "agent:" + String(participant.agent_id || participant.name || "specialist");
      agent.open = previouslyOpen.has(agent.dataset.detailKey);
      const summary = document.createElement("summary");
      const head = document.createElement("span");
      head.className = "agents-team-details-agent-head";
      const name = document.createElement("strong");
      name.textContent = String(participant.name || "Especialista");
      const role = document.createElement("small");
      role.textContent = String(participant.role || "Especialista");
      head.append(name, role);
      const badge = document.createElement("span");
      badge.className = "agents-team-details-status " + statusClass(participant.status);
      badge.textContent = statusLabel(participant.status);
      summary.append(head, badge);
      agent.append(summary);

      const body = document.createElement("div");
      body.className = "agents-team-details-agent-body";
      addMarkdown(body, "Tarefa atribuída", participant.task);
      const dependencyNames = Array.isArray(participant.depends_on)
        ? participant.depends_on.map(id => namesById.get(String(id)) || String(id))
        : [];
      addField(body, "Dependências", dependencyNames.join(", "));
      addMarkdown(body, "Entregável esperado", participant.deliverable);
      addArray(body, "Critérios de aceitação", participant.acceptance_criteria);
      addField(body, "Modelo utilizado", participant.model);
      addField(body, "Identificador da execução", participant.run_id);
      addField(body, "Métricas de inferência", participant.metrics || {});
      addField(body, "Rodadas de revisão", participant.revision_count ? String(participant.revision_count) : "");

      const artifact = artifacts.find(item => String(item.source_agent_id || "") === String(participant.agent_id || ""));
      if (artifact) {
        addField(body, "Arquivo entregue", String(artifact.filename || "Arquivo") + " · " + formatArtifactSize(artifact.size_bytes));
        addField(body, "Validação do arquivo", String(artifact.validation?.status || "Não informada"));
        addMarkdown(body, "Entrega", "O conteúdo completo foi preservado no anexo da mensagem do chat.");
      } else if (participant.output) {
        addMarkdown(body, "Relatório produzido", String(participant.output).slice(0, 24000));
      }
      if (participant.error) addMarkdown(body, "Falha registrada", participant.error);
      if (participant.error_details && Object.keys(participant.error_details).length) {
        addField(body, "Diagnóstico técnico", participant.error_details);
      }
      agent.append(body);
      agentGrid.append(agent);
    }
    if (!participants.length) {
      const note = document.createElement("p");
      note.className = "agents-team-details-empty";
      note.textContent = "Nenhum especialista foi registrado nesta sessão.";
      agentGrid.append(note);
    }
    agentsSection.append(agentGrid);

    const auditSection = makeSection("Revisão do Auditor", reviews.length + " revisão(ões)", { collapsible: true });
    if (reviews.length) {
      for (const review of reviews) {
        const card = document.createElement("article");
        card.className = "agents-team-details-review";
        const header = document.createElement("div");
        header.className = "agents-team-details-review-head";
        const name = document.createElement("strong");
        name.textContent = String(review.agent || "Auditor");
        const verdict = document.createElement("span");
        verdict.className = "agents-team-details-status " + statusClass(review.verdict || review.status);
        verdict.textContent = statusLabel(review.verdict || review.status);
        header.append(name, verdict);
        card.append(header);
        addField(card, "Modelo utilizado", review.model);
        addField(card, "Identificador da execução", review.run_id);
        addField(card, "Métricas", review.metrics || {});
        addMarkdown(card, "Resumo", review.summary);
        if (review.revision_run_id) {
          addField(card, "Modelo da reauditoria", review.revision_model);
          addField(card, "Identificador da reauditoria", review.revision_run_id);
          addField(card, "Métricas da reauditoria", review.revision_metrics || {});
        }
        if (Array.isArray(review.findings) && review.findings.length) {
          for (const finding of review.findings) {
            const findingCard = document.createElement("div");
            findingCard.className = "agents-team-details-finding";
            addField(findingCard, "Severidade", finding.severity);
            addField(findingCard, "Achado", finding.title);
            addMarkdown(findingCard, "Evidência", finding.evidence);
            addMarkdown(findingCard, "Recomendação", finding.recommendation);
            card.append(findingCard);
          }
        }
        addArray(card, "Correções obrigatórias", review.must_fix);
        if (review.error) addMarkdown(card, "Falha da auditoria", review.error);
        if (review.revision_output) addMarkdown(card, "Reauditoria", String(review.revision_output).slice(0, 12000));
        auditSection.append(card);
      }
    } else {
      const note = document.createElement("p");
      note.className = "agents-team-details-empty";
      note.textContent = "Ainda não há parecer registrado pelo Auditor.";
      auditSection.append(note);
    }

    const artifactSection = makeSection("Arquivos e validações", artifacts.length + " arquivo(s)", { collapsible: true });
    if (artifacts.length) {
      for (const artifact of artifacts) {
        const row = document.createElement("article");
        row.className = "agents-team-details-artifact";
        addField(row, "Arquivo", String(artifact.filename || "Arquivo"));
        addField(row, "Origem", String(artifact.source_agent || "Equipe"));
        addField(row, "Tamanho", formatArtifactSize(artifact.size_bytes));
        addField(row, "Validação estática", String(artifact.validation?.status || "Não informada"));
        const runtime = artifact.validation?.runtime && typeof artifact.validation.runtime === "object"
          ? artifact.validation.runtime
          : (session.artifact_runtime_validation && typeof session.artifact_runtime_validation === "object"
            ? session.artifact_runtime_validation : null);
        const runtimeStatusLabels = {
          passed: "Aprovado · Chromium",
          failed: "Reprovado · Chromium",
          unavailable: "Indisponível · não executado",
          not_required: "Não exigido para este artefato"
        };
        addField(
          row,
          "Teste funcional Chromium",
          runtime ? (runtimeStatusLabels[runtime.status] || String(runtime.status || "Não informado")) : "Não executado / sem evidência"
        );
        if (runtime) {
          const runtimeArtifactHashes = runtime.artifact_hashes && typeof runtime.artifact_hashes === "object"
            ? runtime.artifact_hashes : {};
          const runtimeArtifactHash = runtimeArtifactHashes[String(artifact.artifact_id || "")] || "";
          if (runtime.files_sha256) addField(row, "Hash do pacote testado", runtime.files_sha256);
          addField(row, "Hash do arquivo testado", runtimeArtifactHash || "Não informado");
          addField(
            row,
            "Hash corresponde ao arquivo entregue",
            runtimeArtifactHash ? (runtimeArtifactHash === artifact.sha256 ? "Sim" : "Não") : "Não comprovado"
          );
          addField(row, "Duração dos testes", Number.isFinite(Number(runtime.duration_ms)) ? Number(runtime.duration_ms) + " ms" : "Não informada");
          if (runtime.checks && typeof runtime.checks === "object") {
            const checks = Object.entries(runtime.checks).map(([name, result]) => name + ": " + String(result));
            addArray(row, "Checks executados", checks);
          }
          if (Array.isArray(runtime.findings) && runtime.findings.length) {
            addArray(row, "Falhas e achados do Chromium", runtime.findings.map(item =>
              [item.severity, item.code, item.detail].filter(Boolean).join(" · ")
            ));
          }
        }
        addField(row, "SHA-256 do arquivo", artifact.sha256);
        artifactSection.append(row);
      }
    } else {
      const note = document.createElement("p");
      note.className = "agents-team-details-empty";
      note.textContent = "Nenhum arquivo foi entregue nesta execução.";
      artifactSection.append(note);
    }

    const errorsSection = makeSection("Falhas e recuperações", (errors.length + recovered.length) + " registro(s)", { collapsible: true });
    for (const [label, collection] of [["Falhas", errors], ["Recuperações", recovered]]) {
      if (!collection.length) continue;
      const group = document.createElement("div");
      group.className = "agents-team-details-error-group";
      const title = document.createElement("strong");
      title.textContent = label;
      group.append(title);
      for (const item of collection) {
        const row = document.createElement("pre");
        row.textContent = JSON.stringify(item, null, 2);
        group.append(row);
      }
      errorsSection.append(group);
    }
    if (!errors.length && !recovered.length) {
      const note = document.createElement("p");
      note.className = "agents-team-details-empty";
      note.textContent = "Nenhuma falha registrada.";
      errorsSection.append(note);
    }

    const metricsSection = makeSection("Métricas e configuração", "Informações técnicas da execução", { collapsible: true });
    const metrics = {
      parallelism: session.parallelism || {},
      execution_mode: session.execution_mode || "",
      model_execution: session.model_execution || {},
      shared_model: session.shared_model || "",
      planner_metrics: session.planner_metrics || {},
      coordinator_metrics: session.coordinator_metrics || {},
      model_selection_policy: session.model_selection_policy || "",
      coordinator_model: session.coordinator_model || "",
      coordinator_run_id: session.coordinator_run_id || "",
      synthesis_retry: session.synthesis_retry || "",
      finalization_mode: session.finalization_mode || ""
    };
    const metricsPre = document.createElement("pre");
    metricsPre.textContent = JSON.stringify(metrics, null, 2);
    metricsSection.append(metricsPre);

    const resourceLifecycle = session.resource_lifecycle && typeof session.resource_lifecycle === "object"
      ? session.resource_lifecycle : null;
    if (resourceLifecycle) {
      const formatResourceBytes = value => {
        if (value === null || value === undefined || value === "") return "Não informado";
        const bytes = Number(value);
        if (!Number.isFinite(bytes) || bytes < 0) return "Não informado";
        if (bytes >= 1024 ** 3) return (bytes / (1024 ** 3)).toFixed(2) + " GiB";
        if (bytes >= 1024 ** 2) return (bytes / (1024 ** 2)).toFixed(1) + " MiB";
        if (bytes >= 1024) return (bytes / 1024).toFixed(1) + " KiB";
        return bytes + " B";
      };
      const resourceStatusLabels = {
        unloaded_verified: "Descarregado · ausência confirmada em /api/ps",
        unload_not_verified: "Ainda aparece como residente no Ollama",
        unload_verification_unavailable: "Não foi possível confirmar o estado final",
        unload_deferred_or_failed: "Descarregamento falhou ou foi adiado",
        no_model_loaded: "Nenhum modelo chegou a ser carregado"
      };
      const resourceSection = makeSection(
        "Ciclo de memória e GPU",
        "Medições do Ollama e do sistema. Offload solicitado e ocupação real são exibidos separadamente.",
        { collapsible: true, open: true }
      );
      addField(resourceSection, "Modelo compartilhado", resourceLifecycle.model || "Não carregado");
      addField(resourceSection, "Estado de liberação", resourceStatusLabels[resourceLifecycle.status] || resourceLifecycle.status || "Não informado");
      addField(resourceSection, "Presença antes do unload", resourceLifecycle.resident_before_unload === true ? "Residente" : resourceLifecycle.resident_before_unload === false ? "Não residente" : "Desconhecida");
      addField(resourceSection, "Presença após o unload", resourceLifecycle.resident_after_unload === false ? "Não residente · confirmado" : resourceLifecycle.resident_after_unload === true ? "Ainda residente" : "Desconhecida");
      addField(resourceSection, "Verificação", resourceLifecycle.verification_source || "Não disponível");
      if (resourceLifecycle.unload_error) addField(resourceSection, "Falha do unload", resourceLifecycle.unload_error);

      const appendMemorySnapshot = (label, snapshot) => {
        if (!snapshot || typeof snapshot !== "object") return;
        const card = document.createElement("article");
        card.className = "agents-team-resource-snapshot";
        const heading = document.createElement("strong");
        heading.textContent = label;
        card.append(heading);
        const ram = snapshot.system_ram || {};
        addField(card, "RAM disponível", formatResourceBytes(ram.available_bytes));
        addField(card, "RAM total", formatResourceBytes(ram.total_bytes));
        const runner = snapshot.ollama_runner_processes || {};
        addField(card, "RSS dos runners Ollama", formatResourceBytes(runner.rss_total_bytes));
        addField(card, "Processos runner", typeof runner.count === "number" && Number.isFinite(runner.count) ? String(runner.count) : "Não identificado");
        const serverCgroup = snapshot.ollama_server_cgroup || {};
        addField(card, "Cgroup Ollama (uso atual)", formatResourceBytes(serverCgroup.current_bytes));
        const models = snapshot.ollama_models || {};
        addField(card, "Modelo mantido na RAM (estimativa /api/ps)", formatResourceBytes(models.host_resident_model_bytes));
        resourceSection.append(card);
      };
      appendMemorySnapshot("Antes da liberação", resourceLifecycle.memory_before_unload);
      appendMemorySnapshot("Após a liberação", resourceLifecycle.memory_after_unload);

      const placement = resourceLifecycle.placement_before_unload || {};
      const placementCard = document.createElement("article");
      placementCard.className = "agents-team-resource-snapshot";
      const placementHeading = document.createElement("strong");
      placementHeading.textContent = "Distribuição de memória do modelo";
      placementCard.append(placementHeading);
      addField(placementCard, "Offload observado na VRAM", placement.gpu_offload_percent === undefined ? "Não medido" : Number(placement.gpu_offload_percent).toFixed(1) + "%");
      addField(placementCard, "Residência no host", placement.host_resident_percent === undefined ? "Não medida" : Number(placement.host_resident_percent).toFixed(1) + "%");
      addField(placementCard, "VRAM ocupada pelo modelo", formatResourceBytes(placement.model_vram_bytes));
      addField(placementCard, "Memória do modelo no host", formatResourceBytes(placement.model_host_bytes));
      resourceSection.append(placementCard);

      const inferences = Array.isArray(resourceLifecycle.inferences) ? resourceLifecycle.inferences : [];
      if (inferences.length) {
        const stages = document.createElement("div");
        stages.className = "agents-team-resource-stages";
        const stagesHeading = document.createElement("strong");
        stagesHeading.textContent = "Medição por inferência";
        stages.append(stagesHeading);
        for (const [index, inference] of inferences.entries()) {
          const item = document.createElement("article");
          item.className = "agents-team-resource-inference";
          const title = document.createElement("strong");
          title.textContent = "Etapa " + (index + 1) + " · " + String(inference.model || "Modelo");
          item.append(title);
          const options = inference.request_options || {};
          const observed = inference.ollama_model_placement || {};
          addField(item, "Pedido ao backend", inference.gpu_offload_requested ? "num_gpu = -1 · offload máximo solicitado" : ("num_gpu = " + (options.num_gpu ?? "automático")));
          addField(item, "VRAM real observada", observed.available ? formatResourceBytes(observed.model_vram_bytes) : "Não disponível");
          addField(item, "Percentual GPU real", observed.gpu_offload_percent === undefined ? "Não medido" : Number(observed.gpu_offload_percent).toFixed(1) + "%");
          const ramBefore = inference.memory_before?.system_ram?.available_bytes;
          const ramAfter = inference.memory_after?.system_ram?.available_bytes;
          addField(item, "RAM disponível (antes → depois)", formatResourceBytes(ramBefore) + " → " + formatResourceBytes(ramAfter));
          stages.append(item);
        }
        resourceSection.append(stages);
      }
    }
  }

  function teamSessionThroughput(session) {
    let outputTokens = 0;
    let generationNanoseconds = 0;
    const fallbackRates = [];
    const addMetrics = metrics => {
      if (!metrics || typeof metrics !== "object") return;
      const summary = metrics.generation_summary;
      if (summary && typeof summary === "object") {
        addMetrics(summary);
        return;
      }
      const count = Number(metrics.eval_count);
      const duration = Number(metrics.eval_duration_ns);
      if (Number.isFinite(count) && count > 0 && Number.isFinite(duration) && duration > 0) {
        outputTokens += count;
        generationNanoseconds += duration;
        return;
      }
      const fallback = Number(metrics.observed_output_tokens_per_second);
      if (Number.isFinite(fallback) && fallback > 0) fallbackRates.push(fallback);
    };
    const lifecycleSummary = session.resource_lifecycle?.generation_summary;
    const lifecycleInferences = Array.isArray(session.resource_lifecycle?.inferences)
      ? session.resource_lifecycle.inferences : [];
    if (lifecycleSummary && Number(lifecycleSummary.eval_count) > 0
        && Number(lifecycleSummary.eval_duration_ns) > 0) {
      addMetrics(lifecycleSummary);
    } else if (lifecycleInferences.length) {
      for (const inference of lifecycleInferences) addMetrics(inference?.generation_metrics);
    } else {
      addMetrics(session.planner_metrics);
      addMetrics(session.coordinator_metrics);
      for (const participant of Array.isArray(session.participants) ? session.participants : []) {
        addMetrics(participant.metrics);
      }
      for (const review of Array.isArray(session.reviews) ? session.reviews : []) {
        addMetrics(review.metrics);
        addMetrics(review.revision_metrics);
      }
    }
    const measured = generationNanoseconds > 0
      ? outputTokens / (generationNanoseconds / 1_000_000_000)
      : (fallbackRates.length ? fallbackRates.reduce((sum, value) => sum + value, 0) / fallbackRates.length : 0);
    return {
      tokens_per_second: Number.isFinite(measured) && measured > 0 ? measured : 0,
      output_tokens: outputTokens,
      measured_stages: fallbackRates.length + (generationNanoseconds > 0 ? 1 : 0)
    };
  }

  function renderTeamTokenRate(session) {
    const throughput = teamSessionThroughput(session);
    const rateNode = $("agentTeamTokenRate");
    if (!rateNode) return;
    rateNode.hidden = throughput.tokens_per_second <= 0;
    rateNode.textContent = throughput.tokens_per_second > 0
      ? throughput.tokens_per_second.toFixed(1) + " tok/s média · etapas medidas"
      : "";
    rateNode.title = throughput.output_tokens > 0
      ? throughput.output_tokens.toLocaleString("pt-BR") + " tokens de saída medidos"
      : "Velocidade observada informada pelo runtime local";
  }

  function renderTeamSession(session) {
    if (!session || !session.id) return;
    const result = $("agentTeamResult");
    const output = $("agentTeamOutput");
    const meta = $("agentTeamMeta");
    const timeline = $("agentTeamTimeline");
    const heading = $("agentTeamResultTitle");
    const userMessage = $("agentTeamUserMessage");
    const userPrompt = $("agentTeamUserPrompt");
    const welcome = $("agentTeamWelcome");
    if (!result || !output || !meta || !timeline) return;
    const monitor = $("agentTeamMonitor");
    const followOutput = !monitor || monitor.scrollHeight - monitor.scrollTop - monitor.clientHeight < 120;

    if (userPrompt) userPrompt.textContent = String(session.message || "Tarefa da equipe");
    if (userMessage) userMessage.hidden = false;
    renderTeamMessageAttachments($("agentTeamUserAttachments"), session.input_attachments);
    if (welcome) welcome.hidden = true;
    const sessionActive = teamSessionIsActive(session.status);
    result.hidden = false;
    const liveProgress = $("agentTeamLiveProgress");
    if (liveProgress) liveProgress.hidden = !sessionActive;
    output.hidden = sessionActive;
    renderTeamProgress(session);
    if (sessionActive) {
      output.textContent = "";
    } else if (session.status === "cancelled") {
      const finalText = session.final_output || "Execução cancelada pelo usuário. Os resultados já concluídos foram preservados em Detalhes da geração.";
      renderTeamMarkdown(output, finalText);
    } else if (session.status === "failed") {
      const finalText = session.final_output || "A equipe não conseguiu concluir esta execução. Consulte Detalhes da geração para ver as etapas e falhas registradas.";
      renderTeamMarkdown(output, finalText);
    } else {
      const finalText = session.final_output || (
        session.status === "partial"
          ? "A equipe concluiu parte do trabalho. Consulte Detalhes da geração para ver o que foi preservado."
          : "A equipe não produziu uma resposta final."
      );
      renderTeamMarkdown(output, finalText);
    }
    renderTeamArtifacts(session.artifacts, session.artifact_workspace);
    renderTeamGenerationDetails(session);

    if (heading) {
      heading.textContent = teamSessionIsActive(session.status)
        ? "Equipe em execução"
        : (session.status === "cancelled" ? "Execução cancelada"
          : (session.status === "partial" ? "Resultado parcial da equipe" : "Resultado da equipe"));
    }

    meta.textContent = "";
    renderTeamTokenRate(session);

    const participants = Array.isArray(session.participants) ? session.participants : [];
    timeline.replaceChildren();
    const messages = Array.isArray(session.messages) ? session.messages : [];
    for (const entry of messages) {
      const card = document.createElement("article");
      card.className = "agents-team-event";
      const top = document.createElement("div");
      top.className = "agents-team-event-head";
      const sender = document.createElement("strong");
      sender.textContent = entry.from_agent || "IAlocal";
      const stage = document.createElement("span");
      stage.textContent = stageLabel(entry.stage);
      top.append(sender, stage);
      const content = document.createElement("p");
      content.textContent = String(entry.content || "").slice(0, 24000);
      card.append(top, content);
      timeline.append(card);
    }

    for (const participant of participants.filter(item => item.status !== "completed")) {
      const card = document.createElement("article");
      card.className = "agents-team-event is-warning";
      const top = document.createElement("div");
      top.className = "agents-team-event-head";
      const sender = document.createElement("strong");
      sender.textContent = participant.name || "Especialista";
      const stage = document.createElement("span");
      stage.textContent = "Falha parcial";
      top.append(sender, stage);
      const content = document.createElement("p");
      content.textContent = participant.error || "O especialista não concluiu sua tarefa.";
      card.append(top, content);
      timeline.append(card);
    }

    const count = $("agentTeamTimelineCount");
    if (count) {
      const eventCount = messages.length + participants.filter(item => item.status !== "completed").length;
      count.textContent = eventCount + (eventCount === 1 ? " evento registrado" : " eventos registrados");
    }
    if (followOutput && monitor) monitor.scrollTop = monitor.scrollHeight;
  }

  function renderTeamHistory(conversations) {
    const list = $("agentTeamHistory");
    if (!list) return;
    const query = String($("agentTeamHistorySearch")?.value || "").trim().toLocaleLowerCase("pt-BR");
    const ordered = (Array.isArray(conversations) ? conversations : [])
      .slice()
      .sort((a, b) => Date.parse(b.updated_at || b.created_at || 0) - Date.parse(a.updated_at || a.created_at || 0));
    list.replaceChildren();
    const count = $("agentTeamHistoryCount");
    if (count) count.textContent = String(ordered.length);
    const viewCount = $("agentTeamHistoryViewCount");
    const totalCount = state.historyTotalCount || ordered.length;
    if (viewCount) viewCount.textContent = String(totalCount);
    const moreButton = $("agentTeamHistoryLoadMore");
    if (moreButton) {
      moreButton.hidden = !state.historyHasMore;
      moreButton.disabled = state.historyLoading || state.busy;
      moreButton.textContent = state.historyLoading ? "Carregando…" : "Carregar mais conversas";
    }
    if (count) count.textContent = String(totalCount);
    const visible = ordered.filter(conversation => {
      const preview = String(conversation.last_user_message || conversation.last_message || "");
      return !query || (String(conversation.title || "") + " " + preview)
        .toLocaleLowerCase("pt-BR").includes(query);
    });
    if (!visible.length) {
      const empty = document.createElement("div");
      empty.className = "chat-history-empty";
      empty.textContent = ordered.length
        ? "Nenhuma conversa corresponde à busca."
        : "As produções da equipe aparecerão aqui depois da primeira execução.";
      list.append(empty);
      return;
    }

    for (const conversation of visible) {
      const conversationId = String(conversation.id || "");
      const titleText = String(conversation.title || "Conversa da equipe").slice(0, 120);
      const row = document.createElement("article");
      row.className = "chat-history-entry" + (conversationId && conversationId === state.currentConversationId ? " is-current" : "");

      const open = document.createElement("button");
      open.type = "button";
      open.className = "chat-history-open";
      open.dataset.teamConversationId = conversationId;
      open.disabled = state.busy;
      if (conversationId && conversationId === state.currentConversationId) open.setAttribute("aria-current", "true");

      const title = document.createElement("strong");
      title.className = "chat-history-title";
      title.textContent = titleText;
      const preview = document.createElement("span");
      preview.className = "chat-history-preview";
      const previewText = String(conversation.last_user_message || conversation.last_message || "Conversa sem mensagem")
        .replace(/\s+/g, " ").trim();
      preview.textContent = previewText.length > 180 ? previewText.slice(0, 177) + "…" : previewText;
      const meta = document.createElement("span");
      meta.className = "chat-history-meta";
      const status = conversation.last_status === "partial" ? "Resultado parcial"
        : conversation.last_status === "failed" ? "Interrompida"
        : conversation.last_status === "cancelled" ? "Cancelada"
        : ["planning", "executing", "reviewing", "synthesizing"].includes(conversation.last_status)
          ? "Em andamento" : "Concluída";
      const executionCount = Number(conversation.execution_count || 0);
      const messageCount = Number(conversation.message_count || 0);
      meta.textContent = [
        formatTime(conversation.updated_at || conversation.created_at),
        status,
        executionCount + (executionCount === 1 ? " execução" : " execuções"),
        messageCount + (messageCount === 1 ? " mensagem" : " mensagens")
      ].join(" · ");
      open.append(title, preview, meta);

      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "chat-history-delete";
      remove.dataset.deleteTeamConversationId = conversationId;
      remove.setAttribute("aria-label", "Excluir conversa " + titleText);
      remove.title = "Excluir conversa e produções associadas";
      remove.textContent = "×";
      remove.disabled = state.busy && conversationId === state.activeConversationId;

      row.append(open, remove);
      list.append(row);
    }
  }

  function renderTeamConversationHistory(conversation, latestExecutionId = "") {
    const target = $("agentTeamConversationHistory");
    if (!target) return;
    target.replaceChildren();
    const messages = Array.isArray(conversation?.messages) ? conversation.messages : [];
    const previous = latestExecutionId ? messages.filter(item => item && item.execution_id !== latestExecutionId) : messages;
    for (const message of previous) {
      if (!message || !["user", "assistant"].includes(message.role)) continue;
      const article = document.createElement("article");
      article.className = "chat-message " + (message.role === "user" ? "user agents-chat-user-message" : "assistant agents-chat-assistant-message");
      const meta = document.createElement("div");
      meta.className = "chat-message-meta";
      meta.textContent = message.role === "user" ? "Você" : "Equipe";
      const bubble = document.createElement("div");
      bubble.className = "chat-bubble" + (message.role === "assistant" ? " agents-team-assistant-bubble" : "");
      if (message.role === "assistant") renderTeamMarkdown(bubble, String(message.content || ""));
      else bubble.textContent = String(message.content || "");
      article.append(meta, bubble);
      if (message.role === "user") {
        const attachments = document.createElement("div");
        attachments.className = "chat-message-attachments agents-message-attachments";
        renderTeamMessageAttachments(attachments, message.attachments);
        article.append(attachments);
      }
      target.append(article);
    }
    target.hidden = target.childElementCount === 0;
  }

  function setHistoryNotice(message, kind = "info") {
    const target = $("agentTeamHistoryNotice");
    if (!target) return;
    target.textContent = String(message || "");
    target.hidden = !message;
    target.dataset.state = kind;
  }

  function syncHistoryLayout() {
    const compact = window.matchMedia("(max-width: 1100px)").matches;
    const view = $("agentTeamHistoryView");
    const container = view?.parentElement;
    document.body.classList.toggle("agents-history-full-width", compact);
    if (!view || !container) return;

    // Resolve the target from the actual container content box. Pixel sizing
    // avoids percentage resolution against a nested flex/grid track, which
    // previously left the tablet panel at exactly half the available width.
    const containerStyle = window.getComputedStyle(container);
    const containerRect = container.getBoundingClientRect();
    const horizontalPadding =
      (Number.parseFloat(containerStyle.paddingLeft) || 0)
      + (Number.parseFloat(containerStyle.paddingRight) || 0);
    const availableWidth = Math.max(0, containerRect.width - horizontalPadding);
    const targetWidth = availableWidth;

    // History lives in the Chat main column, beside the persistent team dock.
    // It uses the full main-column track at every viewport size.
    view.style.setProperty("transition", "none", "important");
    view.style.setProperty("width", targetWidth.toFixed(2) + "px", "important");
    view.style.setProperty("max-width", "none", "important");
    view.style.setProperty("flex", "0 0 auto", "important");
    view.style.setProperty("min-width", "0", "important");
    view.style.setProperty("align-self", "stretch", "important");
    view.style.setProperty("box-sizing", "border-box", "important");
    view.style.setProperty("margin-inline", "0", "important");
  }

  function setHistoryView(open) {
    syncHistoryLayout();
    const chatPanel = $("agentTeamChatPanel");
    const view = $("agentTeamHistoryView");
    const button = $("agentTeamHistoryToggle");
    if (!chatPanel || !view || !button) return;
    state.historyViewOpen = Boolean(open);
    chatPanel.hidden = state.historyViewOpen;
    view.hidden = !state.historyViewOpen;
    button.setAttribute("aria-pressed", String(state.historyViewOpen));
    button.classList.toggle("is-active", state.historyViewOpen);
    if (state.historyViewOpen) {
      renderTeamHistory(state.teamConversations);
      document.title = "IAlocal — Histórico de agentes";
    } else {
      document.title = "IAlocal — Agentes";
    }
  }

  async function loadTeamHistory({ openLatest = false, append = false } = {}) {
    try {
      const base = "/v1/agents/team/conversations?limit=50";
      const url = append && state.historyCursor
        ? base + "&cursor=" + encodeURIComponent(state.historyCursor)
        : base;
      const data = await request(url);
      const page = Array.isArray(data.conversations) ? data.conversations : [];
      if (append) {
        const byId = new Map(state.teamConversations.map(item => [String(item.id || ""), item]));
        for (const item of page) byId.set(String(item.id || ""), item);
        state.teamConversations = Array.from(byId.values());
      } else {
        state.teamConversations = page;
      }
      state.historyCursor = data.next_cursor || null;
      state.historyHasMore = Boolean(data.has_more);
      state.historyTotalCount = Number.isFinite(Number(data.total_count))
        ? Number(data.total_count) : state.teamConversations.length;
      renderTeamHistory(state.teamConversations);
      const latest = state.teamConversations[0];
      // Resume automatically only an execution that is still running. A finished
      // historical conversation must wait for explicit selection from History.
      if (openLatest && latest && teamSessionIsActive(latest.last_status)) {
        await openTeamConversation(latest.id);
      }
      if (data.storage?.fallback_active) {
        setNotice("O armazenamento principal está somente para leitura. As conversas e execuções da equipe estão sendo salvas automaticamente no armazenamento local do usuário.", "warn");
      }
    } catch (error) {
      if (!append) {
        state.teamConversations = [];
        state.historyCursor = null;
        state.historyHasMore = false;
        state.historyTotalCount = 0;
      }
      renderTeamHistory(state.teamConversations);
      setNotice(error.message || errorMessage("agent_team_sessions_read_failed"), "warn");
    }
  }

  async function loadMoreTeamHistory() {
    if (!state.historyHasMore || state.historyLoading || state.busy) return;
    state.historyLoading = true;
    renderTeamHistory(state.teamConversations);
    try {
      await loadTeamHistory({ append: true });
    } finally {
      state.historyLoading = false;
      renderTeamHistory(state.teamConversations);
    }
  }

  async function openTeamConversation(conversationId) {
    if (!conversationId || state.busy) return;
    setTeamMonitorVisible(false);
    try {
      const data = await request("/v1/agents/team/conversations/" + encodeURIComponent(conversationId));
      const conversation = data.conversation || {};
      discardStagedTeamAttachments(state.currentConversationId);
      state.currentConversationId = conversation.id || conversationId;
      state.currentConversation = conversation;
      state.currentConversationIsNew = false;
      const executionIds = Array.isArray(conversation.execution_ids) ? conversation.execution_ids : [];
      const latestExecutionId = executionIds.length ? executionIds[executionIds.length - 1] : "";
      renderTeamConversationHistory(conversation, latestExecutionId);
      renderTeamHistory(state.teamConversations);
      if (latestExecutionId) {
        const saved = await request("/v1/agents/team/sessions/" + encodeURIComponent(latestExecutionId));
        const session = saved.session || {};
        renderTeamSession(session);
        if (teamSessionIsActive(session.status)) {
          state.activeConversationId = state.currentConversationId;
          startTeamMonitorPolling(session.message || "", session.id, true);
          setBusy(true);
          renderTeamHistory(state.teamConversations);
          const status = $("agentTeamStatus");
          if (status) status.textContent = teamProgressText(session);
        } else if (session.status === "partial" || session.status === "failed" || session.status === "cancelled") {
          setNotice(
            session.status === "partial" ? "Conversa recuperada com uma execução parcial."
              : (session.status === "cancelled" ? "Conversa recuperada; a execução foi cancelada e os resultados parciais foram preservados."
                : "Conversa recuperada; a última execução foi interrompida."),
            "warn"
          );
        } else {
          setNotice("Conversa e histórico da equipe recuperados.", "ok");
        }
      } else {
        $("agentTeamWelcome").hidden = true;
        $("agentTeamUserMessage").hidden = true;
        $("agentTeamResult").hidden = true;
        const liveProgress = $("agentTeamLiveProgress");
        if (liveProgress) liveProgress.hidden = true;
        $("agentTeamOutput").hidden = false;
        setTeamMonitorVisible(false);
        setNotice("Conversa carregada. Envie uma nova mensagem para continuar.", "ok");
      }
      setHistoryView(false);
    } catch (error) {
      renderTeamConversationHistory(state.currentConversation, "");
      setNotice(error.message || "Não foi possível abrir esta conversa.", "error");
    }
  }

  function startNewTeamConversation() {
    if (state.busy) return;
    stopTeamMonitorPolling();
    discardStagedTeamAttachments(state.currentConversationId);
    state.currentConversationId = "";
    state.currentConversation = null;
    state.currentConversationIsNew = true;
    state.activeConversationId = "";
    renderTeamHistory(state.teamConversations);
    renderTeamConversationHistory(null);
    $("agentTeamWelcome").hidden = false;
    $("agentTeamUserMessage").hidden = true;
    $("agentTeamResult").hidden = true;
    const liveProgress = $("agentTeamLiveProgress");
    if (liveProgress) liveProgress.hidden = true;
    $("agentTeamOutput").hidden = false;
    setTeamMonitorVisible(false);
    $("agentTeamTask").value = "";
    $("agentTeamTimeline").replaceChildren();
    $("agentTeamTimelineCount").textContent = "Aguardando eventos";
    $("agentTeamStatus").textContent = "Nova conversa pronta. O próximo envio iniciará outro projeto.";
    renderTeamArtifacts([]);
    $("agentTeamDetailsContent").replaceChildren();
    $("agentTeamDetailsToggle").hidden = true;
    const detailsDialog = $("agentTeamDetailsDialog");
    if (detailsDialog?.open) detailsDialog.close();
    setHistoryView(false);
  }

  async function deleteTeamConversation(conversationId) {
    if (!conversationId) return;
    if (state.busy && conversationId === state.activeConversationId) {
      const message = "Esta conversa está em execução e não pode ser removida agora. As outras produções continuam disponíveis.";
      setHistoryNotice(message, "warn");
      setNotice(message, "warn");
      return;
    }
    const conversation = state.teamConversations.find(item => item.id === conversationId);
    const title = String(conversation?.title || "esta conversa");
    if (!window.confirm("Excluir \"" + title + "\" e todas as execuções e artefatos associados? Esta ação não pode ser desfeita.")) return;
    setHistoryNotice("Excluindo produção e registros associados…", "info");
    const remove = document.querySelector('#agentTeamHistory .chat-history-delete[data-delete-team-conversation-id="' + conversationId + '"]');
    if (remove) {
      remove.disabled = true;
      remove.textContent = "…";
      remove.setAttribute("aria-busy", "true");
      remove.setAttribute("aria-label", "Excluindo conversa " + title);
    }
    try {
      const result = await request("/v1/agents/team/conversations/" + encodeURIComponent(conversationId), { method: "DELETE" });
      if (result.success !== true || result.deleted_conversation_id !== conversationId) {
        throw new Error("O Agent não confirmou a exclusão desta conversa.");
      }
      state.teamConversations = state.teamConversations.filter(item => item.id !== conversationId);
      if (state.currentConversationId === conversationId) startNewTeamConversation();
      renderTeamHistory(state.teamConversations);
      const successMessage = "Produção e histórico excluídos. As demais conversas, os agentes e as memórias gerais foram preservados.";
      setHistoryNotice(successMessage, "success");
      setNotice(successMessage, "ok");
    } catch (error) {
      // A transport error can arrive after the Agent has already removed the
      // record. Re-read the authoritative list before showing a failed deletion.
      try {
        const latest = await request("/v1/agents/team/conversations");
        const refreshed = Array.isArray(latest.conversations) ? latest.conversations : [];
        state.teamConversations = refreshed;
        renderTeamHistory(refreshed);
        if (!refreshed.some(item => item && item.id === conversationId)) {
          if (state.currentConversationId === conversationId) startNewTeamConversation();
          const successMessage = "Produção removida. O histórico foi sincronizado com o Agent.";
          setHistoryNotice(successMessage, "success");
          setNotice(successMessage, "ok");
          return;
        }
      } catch {
        // Keep the original deletion error when the list cannot be refreshed.
      }
      if (remove) {
        remove.disabled = state.busy && conversationId === state.activeConversationId;
        remove.textContent = "×";
        remove.removeAttribute("aria-busy");
        remove.setAttribute("aria-label", "Excluir conversa " + title);
      }
      const failureMessage = error.errno === 5
        ? "O sistema de arquivos retornou EIO (errno 5) durante a exclusão. O item da conversa permanece listado, mas alguns arquivos associados podem ter sido removidos. Verifique a integridade e a montagem do disco antes de tentar novamente."
        : (error.message || "Não foi possível excluir esta produção. O registro foi mantido.");
      setHistoryNotice(failureMessage, "error");
      setNotice(failureMessage, "error");
    }
  }

  // A conexão com o POST caiu, mas o Agent pode continuar executando.
  async function resumeAfterDisconnect(message) {
    try {
      let id = state.monitorSessionId;
      if (!id) {
        const data = await request("/v1/agents/team/sessions");
        const found = (Array.isArray(data.sessions) ? data.sessions : []).find(item =>
          item.message && message.startsWith(String(item.message))
          && !(Date.parse(item.created_at || "") < state.runStartedAt - 15000));
        id = found?.id || "";
      }
      if (!id) return false;
      const saved = await request("/v1/agents/team/sessions/" + encodeURIComponent(id));
      const session = saved.session || {};
      const active = teamSessionIsActive(session.status);
      if (!active && !["completed", "partial"].includes(session.status)) return false;
      renderTeamSession(session);
      if (active) startTeamMonitorPolling(message, id, true);
      setNotice(active
        ? "A conexão caiu, mas a equipe continua trabalhando. Acompanhando a execução."
        : "A conexão caiu, mas a execução terminou e foi recuperada.", "warn");
      return true;
    } catch {
      return false;
    }
  }

  async function runTeam(event) {
    event.preventDefault();
    if (state.busy) {
      cancelTeamRun();
      return;
    }
    if (!state.ready) return;
    const prompt = $("agentTeamTask");
    const message = prompt.value.trim();
    if (!message) return;
    const modelSelect = $("agentTeamModelSelect");
    const selectedModel = String(modelSelect?.value || state.selectedTeamModel || "auto");
    if (selectedModel !== "auto" && !state.availableTeamModels.includes(selectedModel)) {
      setNotice("O modelo selecionado deixou de estar disponível. Atualize a página e escolha outro.", "warn");
      return;
    }
    state.selectedTeamModel = selectedModel;
    const status = $("agentTeamStatus");
    const output = $("agentTeamOutput");
    const result = $("agentTeamResult");
    const welcome = $("agentTeamWelcome");
    const userMessage = $("agentTeamUserMessage");
    const userPrompt = $("agentTeamUserPrompt");
    const resultTitle = $("agentTeamResultTitle");
    let conversationId = state.currentConversationId || "";
    // A client-generated ID is required before the first attachment upload.
    // Text-only first turns let the Agent create its own canonical conversation ID.
    if (!conversationId && state.stagedAttachments.length) {
      conversationId = createTeamConversationId();
      state.currentConversationId = conversationId;
      state.currentConversationIsNew = true;
    }
    prompt.value = "";
    prompt.style.height = "auto";
    if (userPrompt) userPrompt.textContent = message;
    if (userMessage) userMessage.hidden = false;
    if (welcome) welcome.hidden = true;
    setHistoryView(false);
    setBusy(true);
    state.activeConversationId = conversationId;
    if (status) status.textContent = "Aguardando o Coordenador iniciar a execução…";
    startTeamMonitorPolling(message, "", false);
    renderTeamHistory(state.teamConversations);
    if (resultTitle) resultTitle.textContent = "Equipe em execução";
    if (result) result.hidden = false;
    const liveProgress = $("agentTeamLiveProgress");
    if (liveProgress) liveProgress.hidden = false;
    if (output) {
      output.hidden = true;
      output.textContent = "";
    }
    renderTeamLiveProgress({ status: "planning", participants: [], reviews: [], messages: [] });
    $("agentTeamTimeline").replaceChildren();
    const timelineCount = $("agentTeamTimelineCount");
    if (timelineCount) timelineCount.textContent = "Execução em andamento";
    const monitor = $("agentTeamMonitor");
    if (monitor) monitor.scrollTop = monitor.scrollHeight;
    let resumed = false;
    try {
      const uploadedReferences = await uploadStagedTeamAttachments(conversationId);
      if (uploadedReferences.length) {
        renderTeamMessageAttachments($("agentTeamUserAttachments"), uploadedReferences.map(item => ({
          attachment_id: item.id, filename: item.filename, size_bytes: item.sizeBytes, sha256: item.sha256
        })));
      }
      if (state.cancelRequested) {
        stopTeamMonitorPolling();
        prompt.value = message;
        if (result) result.hidden = true;
        if (status) status.textContent = "Execução cancelada antes de começar.";
        setNotice("Envio cancelado. A equipe não foi iniciada.", "warn");
        return;
      }
      const requestBody = {
        message,
        model: selectedModel,
        new_conversation: state.currentConversationIsNew,
        think: state.thinkEnabled
      };
      if (conversationId) requestBody.conversation_id = conversationId;
      if (uploadedReferences.length) requestBody.attachments = uploadedReferences.map(item => item.id);
      const data = await request("/v1/agents/team/run", {
        method: "POST",
        body: JSON.stringify(requestBody)
      });
      stopTeamMonitorPolling();
      const session = data.session || {};
      state.currentConversationId = String(data.conversation_id || session.conversation_id || conversationId || "");
      state.currentConversationIsNew = false;
      state.activeConversationId = state.currentConversationId;
      state.stagedAttachments = [];
      state.uploadedStagedAttachments = [];
      renderTeamAttachmentList();
      renderTeamSession(session);
      if (state.currentConversationId) {
        // A execução já terminou: uma falha ao recarregar não pode virar falha da equipe.
        try {
          const conversationData = await request("/v1/agents/team/conversations/" + encodeURIComponent(state.currentConversationId));
          state.currentConversation = conversationData.conversation || null;
          renderTeamConversationHistory(state.currentConversation, session.id || "");
          renderTeamHistory(state.teamConversations);
        } catch {}
      }
      const usedFallback = session.finalization_mode === "fallback_reports";
      if (status) status.textContent = session.status === "cancelled"
        ? "Execução cancelada · resultados parciais preservados."
        : (usedFallback
          ? "Síntese do Coordenador indisponível · resultados e relatórios dos especialistas preservados."
          : (session.status === "partial"
            ? "Concluída com falhas parciais · consulte a revisão e os especialistas."
            : "Equipe concluída · relatórios, revisão e síntese persistidos."));
      await loadTeamHistory();
      const containsArtifact = session.finalization_mode === "coordinator_model_with_artifact";
      setNotice(
        usedFallback
          ? "O Coordenador não concluiu a síntese. Os relatórios dos especialistas foram preservados."
          : (containsArtifact
            ? "Conversa concluída. A síntese e o artefato completo do Engenheiro foram preservados."
            : (session.status === "partial"
              ? "A equipe concluiu parcialmente. Consulte a revisão e as falhas registradas."
              : "Execução concluída e salva no histórico local.")),
        usedFallback || session.status === "partial" ? "warn" : "ok"
      );
    } catch (error) {
      stopTeamMonitorPolling();
      if (error.code === "agent_team_cancelled") {
        let cancelledSession = null;
        let cancelSessionId = state.monitorSessionId || String(error.details?.session_id || "");
        if (!cancelSessionId) {
          try {
            const data = await request("/v1/agents/team/sessions");
            const candidate = (Array.isArray(data.sessions) ? data.sessions : []).find(item =>
              item.message === message && Date.parse(item.created_at || "") >= state.runStartedAt - 15000
            );
            cancelSessionId = candidate?.id || "";
          } catch {}
        }
        if (cancelSessionId) {
          state.monitorSessionId = cancelSessionId;
          try {
            const saved = await request("/v1/agents/team/sessions/" + encodeURIComponent(cancelSessionId));
            cancelledSession = saved.session || null;
          } catch {}
        }
        if (cancelledSession) {
          renderTeamSession(cancelledSession);
          state.currentConversationId = String(cancelledSession.conversation_id || state.currentConversationId || "");
          state.currentConversationIsNew = false;
          state.stagedAttachments = [];
          state.uploadedStagedAttachments = [];
          renderTeamAttachmentList();
          if (state.currentConversationId) {
            try {
              const conversationData = await request("/v1/agents/team/conversations/" + encodeURIComponent(state.currentConversationId));
              state.currentConversation = conversationData.conversation || null;
              renderTeamConversationHistory(state.currentConversation, cancelledSession.id || "");
            } catch {}
          }
        }
        if (status) status.textContent = "Execução cancelada · resultados parciais preservados.";
        await loadTeamHistory();
        setNotice("Execução cancelada. Os resultados já concluídos foram preservados em Detalhes da geração.", "warn");
      } else if (!error.status && await resumeAfterDisconnect(message)) {
        resumed = state.pollingEnabled;
      } else {
        if (status) status.textContent = "A execução encontrou uma falha. Verificando resultados parciais salvos…";
        if (output) {
          output.hidden = false;
          output.textContent = "A equipe não conseguiu concluir esta execução. Os registros disponíveis serão mostrados em Detalhes da geração.";
        }
        prompt.value = message;
        await loadTeamHistory({ openLatest: true });
        if (state.teamConversations[0]?.last_status !== "partial") {
          setNotice(error.message || errorMessage("agent_team_execution_failed"), "error");
        }
      }
    } finally {
      if (!resumed) {
        stopTeamMonitorPolling();
        setBusy(false);
      }
      renderTeamHistory(state.teamConversations);
    }
  }

  async function initialize() {
    document.title = "IAlocal — Agentes";

    const form = $("agentTeamRunForm");
    if (!form) return;
    form.addEventListener("submit", runTeam);
    const attachmentButton = $("agentTeamAttachmentButton");
    const attachmentInput = $("agentTeamAttachmentInput");
    const attachmentList = $("agentTeamAttachmentList");
    if (attachmentButton && attachmentInput) {
      attachmentButton.addEventListener("click", () => attachmentInput.click());
      attachmentInput.addEventListener("change", () => {
        const files = Array.from(attachmentInput.files || []);
        attachmentInput.value = "";
        if (files.length) stageTeamFiles(files);
      });
    }
    if (attachmentList) {
      attachmentList.addEventListener("click", event => {
        const remove = event.target.closest("[data-remove-team-attachment]");
        if (remove) void removeStagedTeamAttachment(Number(remove.dataset.removeTeamAttachment));
      });
    }
    const thinkToggle = $("agentTeamThinkToggle");
    const thinkPanel = $("agentTeamThinkPanel");
    if (thinkToggle && thinkPanel) {
      thinkToggle.addEventListener("click", () => {
        if (state.busy || !state.ready) return;
        state.thinkPanelOpen = !state.thinkPanelOpen;
        renderThinkControl();
      });
      thinkPanel.addEventListener("click", event => {
        const option = event.target.closest("[data-think-mode]");
        if (option) void selectThinkMode(option.dataset.thinkMode);
      });
      document.addEventListener("click", event => {
        if (state.thinkPanelOpen && !event.target.closest("#agentTeamThinkControl")) {
          state.thinkPanelOpen = false;
          renderThinkControl();
        }
      });
      document.addEventListener("keydown", event => {
        if (event.key === "Escape" && state.thinkPanelOpen) {
          state.thinkPanelOpen = false;
          renderThinkControl();
          thinkToggle.focus();
        }
      });
      renderThinkControl();
    }
    const modelSelect = $("agentTeamModelSelect");
    if (modelSelect) {
      modelSelect.addEventListener("change", () => {
        const selected = String(modelSelect.value || "auto");
        if (selected !== "auto" && !state.availableTeamModels.includes(selected)) {
          modelSelect.value = state.selectedTeamModel;
          return;
        }
        state.selectedTeamModel = selected;
        persistTeamModel(selected);
        updateTeamModelHint();
      });
    }
    const prompt = $("agentTeamTask");
    if (prompt) {
      const resizePrompt = () => {
        prompt.style.height = "auto";
        prompt.style.height = Math.min(prompt.scrollHeight, 160) + "px";
      };
      prompt.addEventListener("input", resizePrompt);
      prompt.addEventListener("keydown", event => {
        if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
          event.preventDefault();
          if (typeof form.requestSubmit === "function") form.requestSubmit();
        }
      });
      resizePrompt();
    }
    $("agentTeamHistory").addEventListener("click", event => {
      const remove = event.target.closest("button[data-delete-team-conversation-id]");
      if (remove) {
        event.preventDefault();
        event.stopPropagation();
        void deleteTeamConversation(remove.dataset.deleteTeamConversationId);
        return;
      }
      const item = event.target.closest("button[data-team-conversation-id]");
      if (item) void openTeamConversation(item.dataset.teamConversationId);
    });
    $("agentTeamHistorySearch").addEventListener("input", () => renderTeamHistory(state.teamConversations));
    $("agentTeamHistoryLoadMore")?.addEventListener("click", () => { void loadMoreTeamHistory(); });
    $("agentTeamNewConversation").addEventListener("click", startNewTeamConversation);
    $("agentTeamHistoryToggle").addEventListener("click", () => setHistoryView(true));
    $("agentTeamHistoryBack").addEventListener("click", () => setHistoryView(false));
    window.addEventListener("resize", syncHistoryLayout, { passive: true });
    const historyContainer = $("agentTeamHistoryView")?.parentElement;
    if (historyContainer && "ResizeObserver" in window && !state.historyLayoutObserver) {
      state.historyLayoutObserver = new ResizeObserver(syncHistoryLayout);
      state.historyLayoutObserver.observe(historyContainer);
    }
    syncHistoryLayout();
    const detailsDialog = $("agentTeamDetailsDialog");
    const detailsToggle = $("agentTeamDetailsToggle");
    const detailsClose = $("agentTeamDetailsClose");
    if (detailsToggle && detailsDialog) {
      detailsToggle.addEventListener("click", () => {
        if (!detailsDialog.open) detailsDialog.showModal();
        detailsToggle.setAttribute("aria-expanded", "true");
      });
      detailsDialog.addEventListener("close", () => {
        detailsToggle.setAttribute("aria-expanded", "false");
        if (detailsToggle.isConnected && !detailsToggle.hidden) detailsToggle.focus({ preventScroll: true });
      });
      detailsDialog.addEventListener("click", event => {
        if (event.target === detailsDialog) detailsDialog.close();
      });
    }
    if (detailsClose && detailsDialog) detailsClose.addEventListener("click", () => detailsDialog.close());
    setBusy(false);
    setNotice("Verificando conexão e versão do IAlocal Agent…");
    try {
      const health = await request("/health");
      state.agentVersion = String(health.version || "");
      if (!versionAtLeast(state.agentVersion, MINIMUM_AGENT_VERSION)) {
        throw new Error(
          "Agent local " + (state.agentVersion || "sem versão identificada") +
          " incompatível. Atualize para a versão " + MINIMUM_AGENT_VERSION +
          " ou superior e recarregue esta página."
        );
      }
      await loadThinkPreferences();
      setNotice("Conexão confirmada · preparando a equipe interna…");
      const bootstrap = await request("/v1/agents/team/bootstrap", {
        method: "POST",
        body: JSON.stringify({})
      });
      const models = await request("/v1/chat/models");
      const readyModels = Array.isArray(models.models)
        ? models.models.filter(item => item && item.ready === true && item.backend === "ollama")
        : [];
      populateTeamModelSelector(readyModels);
      if (!models.online || !readyModels.length) {
        $("agentTeamAvailability").textContent = "Equipe preparada. Inicie ou instale um modelo no Ollama para conversar.";
        $("agentTeamStatus").textContent = "Aguardando um modelo local pronto.";
        setNotice("Papéis internos prontos. Nenhum modelo Ollama está pronto para inferência.", "warn");
      } else {
        state.ready = true;
        const modelSelect = $("agentTeamModelSelect");
        if (modelSelect) {
          modelSelect.disabled = state.busy || !state.availableTeamModels.length;
        }
        $("agentTeamAvailability").textContent = "Equipe pronta · um modelo compartilhado, cinco papéis em sequência.";
        $("agentTeamStatus").textContent = "A equipe está pronta para receber sua solicitação.";
        const removed = Number(bootstrap.removed_legacy_count) || 0;
        const cleanup = removed ? " " + removed + " perfil(is) legado(s) removido(s)." : "";
        setNotice("Equipe pronta · cinco papéis internos sincronizados." + cleanup, "ok");
        await loadTeamHistory({ openLatest: true });
      }
      if (!state.monitorRecovered) setBusy(false);
    } catch (error) {
      state.ready = false;
      $("agentTeamAvailability").textContent = "A equipe ainda não está disponível.";
      $("agentTeamStatus").textContent = "Não foi possível preparar a equipe de agentes.";
      setNotice(error.message || errorMessage(error.code, "Não foi possível preparar os agentes locais."), "error");
      setBusy(false);
    }
  }

  window.IAlocalAgents = { initialize };
})();
