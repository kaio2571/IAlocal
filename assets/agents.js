/* SPDX-License-Identifier: GPL-2.0-only */
(() => {
  "use strict";

  const API = "http://127.0.0.1:47653/v1";
  const CLIENT_HEADER = "X-IAlocal-Client";
  const CLIENT_VALUE = "web-v1";
  const $ = (id) => document.getElementById(id);
  let agents = [];
  let models = [];
  let selectedAgentId = null;
  let online = false;
  let busy = false;
  let initialized = false;

  const errorMessages = {
    agent_registry_failed: "Não foi possível ler o registro de agentes.",
    agent_create_failed: "Não foi possível criar este agente.",
    agent_run_failed: "Não foi possível iniciar o agente.",
    agent_generation_failed: "O modelo não conseguiu concluir a resposta.",
    agent_empty_response: "O modelo terminou sem retornar uma resposta.",
    agent_not_found: "Este agente não foi encontrado. Atualize a lista.",
    agent_limit_reached: "O limite inicial de 32 agentes foi atingido.",
    invalid_agent_id: "Identificador do agente inválido.",
    invalid_name: "Informe um nome válido para o agente.",
    invalid_model: "O modelo selecionado não é válido.",
    invalid_instructions: "As instruções estão vazias ou são muito longas.",
    invalid_message: "Escreva uma mensagem válida.",
    ollama_unavailable: "O Ollama está desligado ou não respondeu. Inicie o serviço local.",
    ollama_model_not_available: "O modelo selecionado não está instalado no Ollama.",
    ollama_no_chat_model_available: "Nenhum modelo de conversa está instalado. Instale um modelo de texto na Loja; embeddings não conversam.",
    ollama_timeout: "O modelo demorou além do limite de execução.",
    invalid_request_size: "A solicitação ultrapassou o limite permitido."
  };

  function setNotice(message, kind = "info") {
    const node = $("agentsNoticeText");
    const container = $("agentsNotice");
    if (node) node.textContent = message;
    if (container) {
      container.dataset.kind = kind;
      container.classList.toggle("is-error", kind === "error");
      container.classList.toggle("is-success", kind === "success");
    }
  }

  function setRunState(message, state = "ready") {
    const node = $("agentRunState");
    if (!node) return;
    node.textContent = message;
    node.dataset.state = state;
  }

  async function request(path, options = {}, timeoutMs = 180000) {
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), timeoutMs);
    const headers = { [CLIENT_HEADER]: CLIENT_VALUE };
    if (options.body !== undefined) headers["Content-Type"] = "application/json";
    try {
      const response = await fetch(API + path, {
        method: options.method || "GET",
        headers,
        body: options.body === undefined ? undefined : JSON.stringify(options.body),
        mode: "cors",
        credentials: "omit",
        cache: "no-store",
        signal: controller.signal,
        targetAddressSpace: "loopback"
      });
      let data;
      try {
        data = await response.json();
      } catch {
        throw new Error("invalid_server_response");
      }
      if (!response.ok) throw new Error(data?.error || ("http_" + response.status));
      return data;
    } catch (error) {
      if (error?.name === "AbortError") throw new Error("ollama_timeout");
      if (error instanceof TypeError) throw new Error("ollama_unavailable");
      throw error;
    } finally {
      window.clearTimeout(timeout);
    }
  }

  function explainError(error) {
    const code = String(error?.message || "agent_run_failed");
    return errorMessages[code] || (
      code.startsWith("http_") ? "O serviço local retornou um erro (" + code.slice(5) + ")." :
      code === "invalid_server_response" ? "O serviço local retornou uma resposta inválida." :
      "Falha na comunicação com o serviço local."
    );
  }

  function formatBytes(value) {
    let size = Number(value) || 0;
    if (size <= 0) return "";
    const units = ["B", "KB", "MB", "GB", "TB"];
    let index = 0;
    while (size >= 1024 && index < units.length - 1) {
      size /= 1024;
      index++;
    }
    return size.toFixed(index >= 2 ? 1 : 0) + " " + units[index];
  }

  function selectedAgent() {
    return agents.find((item) => item.id === selectedAgentId) || null;
  }

  function canRun(agent) {
    if (!online || !agent) return false;
    if (agent.model === "auto") return models.length > 0;
    return models.some((model) => model.name === agent.model);
  }

  function renderModelOptions() {
    const select = $("agentModel");
    if (!select) return;
    const previous = select.value || "auto";
    select.replaceChildren();
    const auto = document.createElement("option");
    auto.value = "auto";
    auto.textContent = "Automático — menor modelo instalado";
    select.append(auto);
    for (const model of models) {
      const option = document.createElement("option");
      option.value = model.name;
      const size = formatBytes(model.size_bytes);
      option.textContent = size ? model.name + " · " + size : model.name;
      select.append(option);
    }
    select.value = models.some((model) => model.name === previous) ? previous : "auto";
  }

  function renderAgentList() {
    const host = $("agentList");
    if (!host) return;
    host.replaceChildren();
    if (!agents.length) {
      const empty = document.createElement("p");
      empty.className = "agent-muted";
      empty.textContent = "Nenhum agente criado.";
      host.append(empty);
      return;
    }
    for (const agent of agents) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "agent-list-item" + (agent.id === selectedAgentId ? " is-active" : "");
      button.setAttribute("aria-pressed", String(agent.id === selectedAgentId));
      const avatar = document.createElement("span");
      avatar.className = "agent-list-avatar";
      avatar.textContent = (agent.name || "A").trim().slice(0, 1).toUpperCase();
      const copy = document.createElement("span");
      copy.className = "agent-list-copy";
      const name = document.createElement("strong");
      name.textContent = agent.name || "Agente sem nome";
      const meta = document.createElement("small");
      const historyCount = Array.isArray(agent.history) ? agent.history.length : 0;
      meta.textContent = (agent.model === "auto" ? "Modelo automático" : agent.model) + " · " + historyCount + " mensagens";
      copy.append(name, meta);
      const indicator = document.createElement("span");
      indicator.className = "agent-list-indicator";
      indicator.setAttribute("aria-hidden", "true");
      button.append(avatar, copy, indicator);
      button.addEventListener("click", () => {
        selectedAgentId = agent.id;
        renderAgentList();
        renderActiveAgent();
      });
      host.append(button);
    }
  }

  function renderMessages(history) {
    const host = $("agentMessages");
    if (!host) return;
    host.replaceChildren();
    if (!Array.isArray(history) || history.length === 0) {
      const empty = document.createElement("div");
      empty.className = "agent-empty-state";
      const icon = document.createElement("span");
      icon.className = "agent-empty-icon";
      icon.textContent = "✳";
      const title = document.createElement("h3");
      title.textContent = "Comece uma conversa";
      const description = document.createElement("p");
      description.textContent = "Envie uma tarefa ou pergunta. As próximas mensagens serão adicionadas à memória deste agente.";
      empty.append(icon, title, description);
      host.append(empty);
      return;
    }
    for (const message of history) {
      if (!message || !["user", "assistant"].includes(message.role) || typeof message.content !== "string") continue;
      const article = document.createElement("article");
      article.className = "agent-message agent-message-" + message.role;
      const label = document.createElement("span");
      label.className = "agent-message-label";
      label.textContent = message.role === "user" ? "Você" : (selectedAgent()?.name || "Agente");
      const content = document.createElement("p");
      content.className = "agent-message-content";
      content.textContent = message.content;
      article.append(label, content);
      host.append(article);
    }
    host.scrollTop = host.scrollHeight;
  }

  function renderActiveAgent() {
    const agent = selectedAgent();
    const name = $("agentActiveName");
    const meta = $("agentActiveMeta");
    const send = $("agentSend");
    const input = $("agentMessage");
    if (!agent) {
      if (name) name.textContent = "Nenhum agente selecionado";
      if (meta) meta.textContent = "Crie ou selecione um agente";
      if (send) send.disabled = true;
      renderMessages([]);
      return;
    }
    if (name) name.textContent = agent.name;
    if (meta) {
      const modelLabel = agent.model === "auto" ? "Automático" : agent.model;
      meta.textContent = modelLabel + " · memória isolada";
    }
    if (send) send.disabled = busy || !canRun(agent);
    if (input) input.disabled = busy || !canRun(agent);
    renderMessages(agent.history || []);
    setRunState(busy ? "Processando…" : (canRun(agent) ? "Pronto" : (online ? "Sem modelo" : "Aguardando Ollama")), busy ? "busy" : (canRun(agent) ? "ready" : "offline"));
  }

  function setBusy(value) {
    busy = Boolean(value);
    const send = $("agentSend");
    const create = $("agentCreateSubmit");
    const input = $("agentMessage");
    if (send) send.disabled = busy || !canRun(selectedAgent());
    if (create) create.disabled = busy;
    if (input) input.disabled = busy || !online;
    const refresh = $("agentRefresh");
    if (refresh) refresh.disabled = busy;
  }

  async function loadAgents({ preserveSelection = true } = {}) {
    try {
      const data = await request("/agents", {}, 12000);
      agents = Array.isArray(data.agents) ? data.agents : [];
      models = Array.isArray(data.models) ? data.models : [];
      online = data.online === true;
      if (!agents.length) selectedAgentId = null;
      else if (!preserveSelection || !agents.some((item) => item.id === selectedAgentId)) selectedAgentId = agents[0].id;
      renderModelOptions();
      renderAgentList();
      renderActiveAgent();
      if (!online) {
        setNotice("Agente preparado. O Ollama ainda não está disponível; inicie o runtime para conversar.", "error");
      } else if (!models.length) {
        setNotice("Ollama conectado, mas nenhum modelo de texto está instalado. Instale um modelo na Loja.", "error");
      } else {
        setNotice("Agente local pronto. Perfis e histórico ficam salvos no dispositivo.", "success");
      }
    } catch (error) {
      online = false;
      renderActiveAgent();
      setNotice(explainError(error) + " Verifique se o IAlocal Agent está ativo.", "error");
      const host = $("agentList");
      if (host) {
        host.replaceChildren();
        const message = document.createElement("p");
        message.className = "agent-muted";
        message.textContent = "Não foi possível carregar os agentes.";
        host.append(message);
      }
    }
  }

  async function createAgent(event) {
    event.preventDefault();
    const name = $("agentName")?.value?.trim() || "";
    const model = $("agentModel")?.value || "auto";
    const instructions = $("agentInstructions")?.value?.trim() || "";
    const submit = $("agentCreateSubmit");
    if (submit) submit.disabled = true;
    try {
      const data = await request("/agents/create", {
        method: "POST",
        body: { name, model, instructions }
      }, 15000);
      if (!data.agent?.id) throw new Error("agent_create_failed");
      agents.push({ ...data.agent, history: [] });
      selectedAgentId = data.agent.id;
      $("agentName").value = "";
      const details = $("agentCreateDetails");
      if (details) details.open = false;
      renderAgentList();
      renderActiveAgent();
      setNotice("Agente “" + data.agent.name + "” criado e salvo localmente.", "success");
    } catch (error) {
      setNotice(explainError(error), "error");
    } finally {
      if (submit) submit.disabled = false;
    }
  }

  async function sendMessage(event) {
    event.preventDefault();
    const agent = selectedAgent();
    const input = $("agentMessage");
    const message = input?.value?.trim() || "";
    if (!agent || !message || busy) return;
    if (!online) {
      setNotice("O Ollama não está disponível. Inicie o runtime antes de enviar uma tarefa.", "error");
      return;
    }
    if (!models.length) {
      setNotice("Instale um modelo de conversa na Loja antes de enviar uma tarefa.", "error");
      return;
    }
    if (!canRun(agent)) {
      setNotice("O modelo definido neste agente não está instalado. Edite o perfil ou crie outro agente com um modelo disponível.", "error");
      return;
    }
    setBusy(true);
    setRunState("Processando…", "busy");
    setNotice("O agente está analisando sua mensagem e usando a memória desta instância.", "info");
    try {
      const result = await request("/agents/run", {
        method: "POST",
        body: { agent_id: agent.id, message }
      }, 240000);
      const target = agents.find((item) => item.id === agent.id);
      if (target) {
        target.history = Array.isArray(result.history) ? result.history : [
          ...(target.history || []),
          { role: "user", content: message },
          { role: "assistant", content: result.reply || "" }
        ];
      }
      if (input) input.value = "";
      renderAgentList();
      renderActiveAgent();
      const modelName = result.model || agent.model;
      setNotice("Resposta concluída usando " + modelName + ".", "success");
      setRunState("Concluído", "ready");
    } catch (error) {
      setNotice(explainError(error), "error");
      setRunState("Falha", "offline");
    } finally {
      setBusy(false);
      renderActiveAgent();
    }
  }

  function setup() {
    if (initialized) return;
    initialized = true;
    $("agentCreateForm")?.addEventListener("submit", createAgent);
    $("agentMessageForm")?.addEventListener("submit", sendMessage);
    $("agentRefresh")?.addEventListener("click", () => void loadAgents());
    $("agentMessage")?.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
        event.preventDefault();
        $("agentMessageForm")?.requestSubmit();
      }
    });
    $("agentCreateDetails")?.addEventListener("toggle", (event) => {
      if (event.currentTarget.open) $("agentName")?.focus();
    });
    void loadAgents({ preserveSelection: false });
  }

  window.setupIAlocalAgents = setup;
})();