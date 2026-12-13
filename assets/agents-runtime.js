(() => {
  "use strict";

  const API = "http://127.0.0.1:47653";
  const CLIENT_HEADER = "X-IAlocal-Client";
  const CLIENT_VALUE = "web-v1";
  const MINIMUM_AGENT_VERSION = "0.31.29";
  const $ = id => document.getElementById(id);
  const state = {
    agents: [], models: [], selected: null, editingId: null, busy: false,
    registryPath: "Agents/Registry/", agentVersion: "", teamSessions: []
  };

  const errors = {
    origin_or_host_not_allowed: "A origem local não foi autorizada pelo Agent.",
    client_header_required: "Atualize a interface do IAlocal para a versão atual.",
    agent_unreachable: "Não foi possível acessar o Agent local. Verifique se o serviço está ativo e se o navegador autorizou o acesso à rede local.",
    agent_api_missing: "O Agent local respondeu, mas não oferece a API de agentes necessária. Atualize o IAlocal Agent para a versão 0.31.29 ou superior.",
    agent_preset_install_failed: "Não foi possível instalar os cinco perfis predefinidos.",
    agent_storage_permission_denied: "O Agent não tem permissão para gravar no armazenamento configurado. Verifique o proprietário e as permissões da pasta de dados do IAlocal.",
    agent_storage_permissions_unsupported: "O sistema de arquivos não permite ajustar as permissões privadas dos agentes. Use um volume que preserve permissões POSIX ou configure-o com diretórios 0700 e arquivos 0600.",
    agent_storage_permissions_not_enforced: "O armazenamento não confirmou as permissões privadas necessárias aos dados dos agentes. A gravação foi interrompida para proteger suas informações.",
    agent_storage_read_only: "O armazenamento configurado está montado somente para leitura. Remonte a unidade com escrita habilitada.",
    agent_storage_full: "Não há espaço livre ou quota disponível para criar os agentes.",
    agent_storage_path_unavailable: "O diretório configurado para os dados do IAlocal não está disponível.",
    agent_storage_io_failed: "O armazenamento apresentou um erro de leitura ou gravação. Consulte o registro do IAlocal Agent para o diagnóstico local.",
    agent_registry_read_failed: "Não foi possível ler o registro persistente de agentes.",
    ollama_unavailable: "O Ollama não está respondendo. Inicie o runtime local e tente novamente.",
    agent_ollama_model_unavailable: "Nenhum modelo Ollama pronto foi encontrado. Instale ou inicie um modelo local.",
    agent_model_not_available: "O modelo salvo neste perfil não está disponível. Escolha outro modelo nas configurações.",
    agent_not_found: "Este agente não existe mais no registro local.",
    agent_tool_not_authorized: "O modelo solicitou uma ferramenta que não foi autorizada neste perfil. A execução foi bloqueada.",
    agent_tool_unavailable: "Uma ferramenta autorizada não está disponível neste Agent.",
    agent_memory_disabled: "A memória está desativada neste perfil.",
    agent_model_invalid_action_json: "O modelo não retornou uma chamada de agente válida. Tente novamente ou selecione outro modelo.",
    agent_model_invalid_action: "O modelo retornou uma ação incompatível com o protocolo deste agente.",
    agent_tool_budget_exhausted: "O agente atingiu o orçamento de chamadas de ferramenta sem concluir a resposta.",
    agent_generation_timeout: "A geração local excedeu o tempo limite.",
    agent_generation_failed: "O executor local não conseguiu concluir a tarefa.",
    chat_context_budget_exceeded: "A tarefa, as instruções e a memória excedem o contexto configurado. Aumente o contexto ou reduza o conteúdo enviado.",
    agent_profile_required: "Preencha o nome e as instruções do agente.",
    agent_storage_limit_reached: "O armazenamento de agentes atingiu o limite de segurança para este arquivo.",
    invalid_agent_request: "Algum campo do pedido de agente é inválido.",
    agent_team_already_running: "Já existe uma execução colaborativa em andamento. Aguarde a conclusão antes de iniciar outra.",
    agent_team_coordinator_missing: "O perfil Coordenador não foi encontrado. Reinstale os agentes predefinidos.",
    agent_team_specialists_missing: "A equipe precisa do Coordenador e de pelo menos dois especialistas.",
    agent_team_message_too_large: "O pedido excede o tamanho aceito pela equipe. Reduza o texto e tente novamente.",
    agent_team_no_specialist_completed: "Nenhum especialista conseguiu concluir sua parte. Verifique os modelos disponíveis e tente novamente.",
    agent_team_synthesis_failed: "Os especialistas produziram relatórios, mas o Coordenador não conseguiu consolidar a resposta.",
    agent_team_execution_failed: "A execução colaborativa falhou. Consulte os detalhes do IAlocal Agent.",
    agent_team_sessions_read_failed: "Não foi possível carregar o histórico de conversas da equipe."
  };

  function setNotice(message, kind = "") {
    const notice = $("agentsNotice");
    const target = $("agentsNoticeText");
    if (target) target.textContent = message;
    if (notice) notice.dataset.state = kind;
  }

  function errorMessage(code, fallback) {
    return errors[code] || fallback || code || "Falha na operação do agente.";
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
      const detail = cause && cause.message ? " (" + cause.message + ")" : "";
      const error = new Error(
        "Não foi possível alcançar 127.0.0.1:47653. Confirme se o IAlocal Agent está ativo e autorize o acesso à rede local para https://kaio2571.github.io." + detail
      );
      error.code = "agent_unreachable";
      error.cause = cause;
      throw error;
    }
    let payload = {};
    try { payload = await response.json(); } catch {}
    if (!response.ok) {
      let code = payload.error || "";
      if (path === "/v1/agents" && response.status === 404) code = "agent_api_missing";
      const fallback = payload.detail || payload.message || ("O Agent respondeu HTTP " + response.status + " para " + path + ".");
      const error = new Error(errorMessage(code, fallback));
      error.code = code;
      error.status = response.status;
      throw error;
    }
    return payload;
  }

  function versionAtLeast(current, minimum) {
    const parse = value => String(value || "").match(/\d+/g)?.map(Number) || [];
    const left = parse(current);
    const right = parse(minimum);
    if (!left.length || !right.length) return false;
    for (let index = 0; index < Math.max(left.length, right.length); index += 1) {
      const a = left[index] || 0;
      const b = right[index] || 0;
      if (a !== b) return a > b;
    }
    return true;
  }

  function setBusy(busy) {
    state.busy = busy;
    const run = $("agentRunButton");
    const save = $("agentSaveButton");
    const create = $("agentNewButton");
    const refresh = $("agentRefreshButton");
    if (run) run.disabled = busy;
    if (save) save.disabled = busy;
    if (create) create.disabled = busy;
    if (refresh) refresh.disabled = busy;
    const teamRun = $("agentTeamRunButton");
    if (teamRun) teamRun.disabled = busy || state.agents.length < 3;
    for (const id of ["agentEditButton", "agentDeleteButton", "agentClearMemoryButton", "agentCancelEdit", "agentEmptyCreateButton", "agentInstallPresetsButton"]) {
      const control = $(id);
      if (control) control.disabled = busy;
    }
    document.querySelectorAll(".agents-live-card").forEach(card => { card.disabled = busy; });
  }

  function formatTime(value) {
    if (!value) return "Data indisponível";
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString("pt-BR");
  }

  function renderModelOptions(selected = "auto") {
    const select = $("agentModel");
    if (!select) return;
    select.replaceChildren(new Option("Automático · primeiro modelo pronto", "auto"));
    for (const model of state.models) {
      const option = new Option(model.name + (model.family ? " · " + model.family : ""), model.name);
      select.append(option);
    }
    if (selected && selected !== "auto" && !state.models.some(item => item.name === selected)) {
      const offline = new Option(selected + " · não disponível", selected);
      offline.dataset.offline = "true";
      select.append(offline);
    }
    select.value = selected || "auto";
  }

  async function loadModels() {
    try {
      const data = await request("/v1/chat/models");
      state.models = (Array.isArray(data.models) ? data.models : [])
        .filter(item => item && item.ready === true && item.backend !== "llama.cpp")
        .sort((a, b) => String(a.name).localeCompare(String(b.name)));
      renderModelOptions($("agentModel")?.value || "auto");
      const status = $("agentModelAvailability");
      if (status) status.textContent = state.models.length
        ? state.models.length + " modelo(s) Ollama prontos para execução."
        : "Nenhum modelo Ollama pronto. Prepare o Ollama e um modelo local para executar.";
      return true;
    } catch (error) {
      state.models = [];
      renderModelOptions("auto");
      const status = $("agentModelAvailability");
      if (status) status.textContent = "Não foi possível consultar os modelos locais.";
      return false;
    }
  }

  function renderAgentList() {
    const list = $("agentList");
    if (!list) return;
    list.replaceChildren();
    if (!state.agents.length) {
      const empty = document.createElement("div");
      empty.className = "agents-empty-small";
      empty.textContent = "Nenhum perfil criado. Use “Novo agente” para começar.";
      list.append(empty);
    } else {
      for (const agent of state.agents) {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "agents-live-card" + (state.selected?.id === agent.id ? " is-active" : "");
        button.dataset.agentId = agent.id;
        button.disabled = state.busy;
        const initial = document.createElement("span");
        initial.className = "agents-live-avatar";
        initial.textContent = (agent.name || "A").trim().slice(0, 1).toUpperCase();
        const copy = document.createElement("span");
        copy.className = "agents-live-card-copy";
        const name = document.createElement("strong");
        name.textContent = agent.name || "Agente sem nome";
        const role = document.createElement("small");
        role.textContent = agent.role || "Sem especialidade definida";
        const model = document.createElement("small");
        model.className = "agents-live-card-model";
        model.textContent = agent.model === "auto" ? "Modelo automático" : (agent.model || "Modelo não definido");
        copy.append(name, role, model);
        const indicator = document.createElement("span");
        indicator.className = "agents-live-indicator";
        indicator.title = "Perfil salvo";
        button.append(initial, copy, indicator);
        list.append(button);
      }
    }
    const count = $("agentCount");
    if (count) count.textContent = state.agents.length + (state.agents.length === 1 ? " agente" : " agentes");
    const teamRun = $("agentTeamRunButton");
    if (teamRun) teamRun.disabled = state.busy || state.agents.length < 3;
    const teamHint = $("agentTeamAvailability");
    if (teamHint) teamHint.textContent = state.agents.length >= 3
      ? "Equipe pronta · Coordenador + especialistas disponíveis."
      : "Instale o Coordenador e pelo menos dois especialistas para habilitar a equipe.";
  }

  function emptyProfile() {
    return {
      name: "", description: "", role: "Assistente especializado",
      instructions: "Ajude o usuário com precisão. Declare incertezas e não invente resultados.",
      model: "auto", temperature: 0.2, context_tokens: 4096, output_tokens: 1024,
      memory_enabled: true, tools: []
    };
  }

  function showEditor(profile, editingId = null) {
    state.editingId = editingId;
    $("agentEmptyState").hidden = true;
    $("agentExecution").hidden = true;
    $("agentEditor").hidden = false;
    $("agentEditorTitle").textContent = editingId ? "Configurar agente" : "Novo agente";
    $("agentEditorMode").textContent = editingId ? "EDITAR PERFIL" : "NOVO PERFIL";
    $("agentName").value = profile.name || "";
    $("agentRole").value = profile.role || "";
    $("agentDescription").value = profile.description || "";
    $("agentInstructions").value = profile.instructions || "";
    renderModelOptions(profile.model || "auto");
    $("agentTemperature").value = String(profile.temperature ?? 0.2);
    $("agentContextTokens").value = String(profile.context_tokens || 4096);
    $("agentOutputTokens").value = String(profile.output_tokens || 1024);
    $("agentMemoryEnabled").checked = profile.memory_enabled !== false;
    const selected = new Set(Array.isArray(profile.tools) ? profile.tools : []);
    document.querySelectorAll('input[name="agentTool"]').forEach(input => {
      input.checked = selected.has(input.value);
    });
    syncMemoryToolInputs();
    $("agentSaveButton").textContent = editingId ? "Salvar alterações" : "Criar agente";
    $("agentName").focus();
  }

  function syncMemoryToolInputs() {
    const enabled = $("agentMemoryEnabled")?.checked !== false;
    document.querySelectorAll('input[name="agentTool"][value="memory_search"],input[name="agentTool"][value="remember"]').forEach(input => {
      input.disabled = !enabled;
      if (!enabled) input.checked = false;
    });
  }

  function showEmptyState() {
    state.editingId = null;
    $("agentEmptyState").hidden = false;
    $("agentEditor").hidden = true;
    $("agentExecution").hidden = true;
  }

  function toolNames(tools) {
    const labels = {
      system_status: "Hardware",
      model_inventory: "Modelos",
      memory_search: "Busca de memória",
      remember: "Salvar memória"
    };
    return (Array.isArray(tools) ? tools : []).map(tool => labels[tool] || tool);
  }

  function renderSelected() {
    const agent = state.selected;
    if (!agent) return showEmptyState();
    $("agentEmptyState").hidden = true;
    $("agentEditor").hidden = true;
    $("agentExecution").hidden = false;
    $("agentSelectedName").textContent = agent.name;
    const model = agent.model === "auto" ? "Automático (Ollama)" : agent.model;
    const tools = toolNames(agent.tools);
    $("agentSelectedMeta").textContent = [agent.role, model, tools.length ? tools.join(" · ") : "Sem ferramentas adicionais"].join(" · ");
    renderAgentList();
  }

  function renderMemory(memory) {
    const list = $("agentMemoryList");
    if (!list) return;
    list.replaceChildren();
    const facts = Array.isArray(memory?.facts) ? memory.facts : [];
    if (!facts.length) {
      const empty = document.createElement("p");
      empty.textContent = "Nenhum fato salvo. Habilite “Salvar memória” para permitir que o agente guarde informações.";
      list.append(empty);
      return;
    }
    for (const fact of facts) {
      const item = document.createElement("div");
      item.className = "agents-memory-item";
      item.textContent = fact.text || "";
      list.append(item);
    }
  }

  function renderRuns(runs) {
    const list = $("agentRunsList");
    if (!list) return;
    list.replaceChildren();
    if (!Array.isArray(runs) || !runs.length) {
      const empty = document.createElement("p");
      empty.textContent = "Nenhuma execução registrada.";
      list.append(empty);
      return;
    }
    for (const run of runs) {
      const item = document.createElement("article");
      item.className = "agents-run-history-item";
      const heading = document.createElement("strong");
      heading.textContent = formatTime(run.finished_at || run.started_at);
      const input = document.createElement("p");
      input.textContent = run.input || "";
      const output = document.createElement("small");
      output.textContent = run.status === "completed" ? String(run.output || "").slice(0, 240) : "Execução interrompida";
      item.append(heading, input, output);
      list.append(item);
    }
  }

  async function openAgent(agentId) {
    try {
      const data = await request("/v1/agents/" + encodeURIComponent(agentId));
      state.selected = data.agent || null;
      renderSelected();
      renderMemory(data.memory || {});
      renderRuns(data.runs || []);
      $("agentRunOutput").textContent = "Pronto para receber uma tarefa.";
      $("agentToolsUsed").replaceChildren();
      $("agentResultModel").textContent = "";
      $("agentRunStatus").textContent = "Pronto para executar.";
      setNotice("Agente carregado. O perfil e a memória ficam isolados no workspace local.", "ok");
    } catch (error) {
      setNotice(error.message || "Não foi possível abrir este agente.", "error");
    }
  }

  async function refreshRegistry(preferredId = state.selected?.id || "") {
    try {
      const data = await request("/v1/agents");
      state.agents = Array.isArray(data.agents) ? data.agents : [];
      state.registryPath = data.registry_path || "Agents/Registry/";
      $("agentsRegistryPath").textContent = state.registryPath;
      renderAgentList();
      const nextId = state.agents.some(item => item.id === preferredId)
        ? preferredId : state.agents[0]?.id || "";
      if (nextId) await openAgent(nextId);
      else {
        state.selected = null;
        showEmptyState();
      }
      setNotice(state.agents.length
        ? state.agents.length + " perfil(is) carregado(s) do registro persistente."
        : "Registro vazio. Crie seu primeiro agente.", "ok");
      await loadTeamHistory();
    } catch (error) {
      setNotice(error.message || "O registro de agentes não pôde ser lido. Verifique se o IAlocal Agent está ativo.", "error");
      throw error;
    }
  }

  async function saveProfile(event) {
    event.preventDefault();
    if (state.busy) return;
    const tools = Array.from(document.querySelectorAll('input[name="agentTool"]:checked')).map(input => input.value);
    const payload = {
      name: $("agentName").value,
      role: $("agentRole").value,
      description: $("agentDescription").value,
      instructions: $("agentInstructions").value,
      model: $("agentModel").value || "auto",
      temperature: Number($("agentTemperature").value),
      context_tokens: Number($("agentContextTokens").value),
      output_tokens: Number($("agentOutputTokens").value),
      memory_enabled: $("agentMemoryEnabled").checked,
      tools
    };
    setBusy(true);
    try {
      let data;
      if (state.editingId) {
        data = await request("/v1/agents/" + state.editingId + "/update", {
          method: "POST", body: JSON.stringify(payload)
        });
      } else {
        data = await request("/v1/agents", { method: "POST", body: JSON.stringify(payload) });
      }
      const savedId = data.agent?.id || state.editingId;
      state.editingId = null;
      await refreshRegistry(savedId);
      setNotice("Perfil salvo no workspace persistente.", "ok");
    } catch (error) {
      setNotice(error.message || "Não foi possível salvar este agente.", "error");
    } finally {
      setBusy(false);
    }
  }

  function renderToolCalls(calls) {
    const target = $("agentToolsUsed");
    target.replaceChildren();
    if (!Array.isArray(calls) || !calls.length) return;
    const heading = document.createElement("strong");
    heading.textContent = "Ferramentas utilizadas";
    target.append(heading);
    for (const call of calls) {
      const item = document.createElement("span");
      item.className = "agents-tool-chip";
      item.textContent = call.tool || "Ferramenta";
      target.append(item);
    }
  }

  async function runAgent(event) {
    event.preventDefault();
    if (!state.selected || state.busy) return;
    const message = $("agentTask").value.trim();
    if (!message) return;
    setBusy(true);
    $("agentRunButton").disabled = true;
    $("agentRunStatus").textContent = "Agente executando · aguardando resposta do modelo local…";
    $("agentRunOutput").textContent = "O modelo está trabalhando. O resultado será exibido assim que a execução terminar.";
    $("agentToolsUsed").replaceChildren();
    try {
      const data = await request("/v1/agents/" + state.selected.id + "/run", {
        method: "POST", body: JSON.stringify({ message })
      });
      const run = data.run || {};
      $("agentRunOutput").textContent = run.output || "O agente não retornou conteúdo.";
      $("agentResultModel").textContent = run.model || "";
      $("agentRunStatus").textContent = "Concluído · " + formatTime(run.finished_at);
      $("agentTask").value = "";
      renderToolCalls(run.tools_used || []);
      renderMemory(data.memory || {});
      const history = await request("/v1/agents/" + state.selected.id + "/runs");
      renderRuns(history.runs || []);
      setNotice("Execução concluída e registrada no histórico local.", "ok");
    } catch (error) {
      $("agentRunStatus").textContent = "Não foi possível concluir a execução.";
      $("agentRunOutput").textContent = error.message || "Falha na execução local.";
      setNotice(error.message || "Falha na execução do agente.", "error");
    } finally {
      setBusy(false);
    }
  }

  async function clearMemory() {
    if (!state.selected || state.busy) return;
    if (!window.confirm("Limpar toda a memória persistente deste agente? O histórico de execuções será mantido.")) return;
    setBusy(true);
    try {
      const data = await request("/v1/agents/" + state.selected.id + "/memory/clear", {
        method: "POST", body: JSON.stringify({})
      });
      renderMemory(data.memory || {});
      setNotice("Memória deste agente limpa. O histórico de execuções foi preservado.", "ok");
    } catch (error) {
      setNotice(error.message || "Não foi possível limpar a memória.", "error");
    } finally {
      setBusy(false);
    }
  }

  async function deleteAgent() {
    if (!state.selected || state.busy) return;
    if (!window.confirm("Excluir o perfil, a memória e o histórico deste agente? Esta ação não pode ser desfeita.")) return;
    const id = state.selected.id;
    setBusy(true);
    try {
      await request("/v1/agents/" + id + "/delete", { method: "POST", body: JSON.stringify({}) });
      state.selected = null;
      await refreshRegistry("");
      setNotice("Agente e dados isolados removidos do workspace.", "ok");
    } catch (error) {
      setNotice(error.message || "Não foi possível excluir este agente.", "error");
    } finally {
      setBusy(false);
    }
  }

  async function installPredefinedAgents() {
    if (state.busy) return;
    setBusy(true);
    setNotice("Instalando os agentes predefinidos no workspace local…");
    try {
      const result = await request("/v1/agents/presets/install", {
        method: "POST", body: JSON.stringify({})
      });
      await refreshRegistry();
      const count = Number(result.installed_count) || 0;
      setNotice(
        count
          ? count + " agente(s) predefinido(s) instalado(s). Os cinco perfis estão disponíveis no registro local."
          : "Os cinco agentes predefinidos já estão instalados. Nenhum perfil duplicado foi criado.",
        "ok"
      );
    } catch (error) {
      setNotice(error.message || errorMessage("agent_preset_install_failed"), "error");
    } finally {
      setBusy(false);
    }
  }

  function stageLabel(stage) {
    const labels = {
      planning: "Planejamento",
      specialist_report: "Relatório do especialista",
      peer_review: "Revisão cruzada",
      final: "Síntese do Coordenador",
      final_fallback: "Consolidação de contingência",
      final_artifact: "Artefato + síntese"
    };
    return labels[stage] || "Mensagem da equipe";
  }

  function renderTeamSession(session) {
    if (!session || !session.id) return;
    const result = $("agentTeamResult");
    const output = $("agentTeamOutput");
    const meta = $("agentTeamMeta");
    const timeline = $("agentTeamTimeline");
    const heading = $("agentTeamResultTitle");
    if (!result || !output || !meta || !timeline) return;
    result.hidden = false;
    output.textContent = session.final_output || "A equipe não produziu uma síntese final.";
    if (heading) {
      heading.textContent = session.finalization_mode === "fallback_reports"
        ? "Resposta preservada dos especialistas"
        : (session.status === "partial" ? "Resultado parcial" : "Resposta da equipe");
    }
    const participants = Array.isArray(session.participants) ? session.participants : [];
    const completed = participants.filter(item => item.status === "completed").length;
    const parallel = session.parallelism || {};
    meta.textContent = [
      participants.length + " especialistas",
      completed + " relatórios concluídos",
      "concorrência: " + (parallel.effective || 1),
      session.finalization_mode === "fallback_reports"
        ? "consolidação de contingência"
        : (session.finalization_mode === "coordinator_model_with_artifact"
          ? "artefato do Engenheiro preservado"
          : "síntese do Coordenador"),
      formatTime(session.finished_at || session.created_at)
    ].join(" · ");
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
  }

  function renderTeamHistory(sessions) {
    const list = $("agentTeamHistory");
    if (!list) return;
    list.replaceChildren();
    if (!Array.isArray(sessions) || !sessions.length) {
      const empty = document.createElement("p");
      empty.textContent = "As conversas colaborativas concluídas aparecerão aqui.";
      list.append(empty);
      return;
    }
    for (const session of sessions) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "agents-team-history-item";
      button.dataset.teamSessionId = session.id || "";
      const heading = document.createElement("strong");
      heading.textContent = String(session.message || "Conversa da equipe").slice(0, 100);
      const detail = document.createElement("small");
      detail.textContent = [
        session.status === "partial" ? "Resultado parcial" : "Concluída",
        formatTime(session.finished_at || session.created_at),
        Array.isArray(session.participants) ? session.participants.length + " especialistas" : ""
      ].filter(Boolean).join(" · ");
      button.append(heading, detail);
      list.append(button);
    }
  }

  async function loadTeamHistory({ openLatest = false } = {}) {
    try {
      const data = await request("/v1/agents/team/sessions");
      state.teamSessions = Array.isArray(data.sessions) ? data.sessions : [];
      renderTeamHistory(state.teamSessions);
      if (openLatest && state.teamSessions.length) {
        const latest = state.teamSessions[0];
        const saved = await request("/v1/agents/team/sessions/" + encodeURIComponent(latest.id));
        const session = saved.session || {};
        renderTeamSession(session);
        if (session.status === "partial" || session.finalization_mode === "fallback_reports") {
          $("agentTeamStatus").textContent = "Sessão parcial recuperada · relatórios e revisões carregados do histórico.";
          setNotice(
            "A equipe terminou parcialmente. Os relatórios preservados foram recuperados do histórico local.",
            "warn"
          );
        }
      }
    } catch {
      state.teamSessions = [];
      renderTeamHistory([]);
    }
  }

  async function openTeamSession(sessionId) {
    if (!sessionId || state.busy) return;
    try {
      const data = await request("/v1/agents/team/sessions/" + encodeURIComponent(sessionId));
      renderTeamSession(data.session || {});
      const session = data.session || {};
      setNotice(
        session.status === "partial" ? "Conversa anterior carregada com resultados parciais." : "Conversa colaborativa carregada do histórico local.",
        session.status === "partial" ? "warn" : "ok"
      );
    } catch (error) {
      setNotice(error.message || "Não foi possível abrir esta conversa da equipe.", "error");
    }
  }

  async function runTeam(event) {
    event.preventDefault();
    if (state.busy || state.agents.length < 3) return;
    const message = $("agentTeamTask").value.trim();
    if (!message) return;
    const status = $("agentTeamStatus");
    const output = $("agentTeamOutput");
    const result = $("agentTeamResult");
    setBusy(true);
    if (status) status.textContent = "Coordenador planejando · avaliando especialistas e recursos locais…";
    if (output) output.textContent = "A equipe está preparando o plano de trabalho.";
    if (result) result.hidden = false;
    $("agentTeamTimeline").replaceChildren();
    try {
      const selected = $("agentTeamParallelism").value || "auto";
      const data = await request("/v1/agents/team/run", {
        method: "POST",
        body: JSON.stringify({
          message,
          max_parallel: selected === "auto" ? "auto" : Number(selected)
        })
      });
      const session = data.session || {};
      renderTeamSession(session);
      const usedFallback = session.finalization_mode === "fallback_reports";
      if (status) status.textContent = usedFallback
        ? "Síntese do Coordenador indisponível · resposta e relatórios dos especialistas preservados."
        : (session.status === "partial"
          ? "Concluída com falhas parciais · consulte a revisão e os especialistas."
          : "Equipe concluída · relatórios, revisão e síntese persistidos.");
      $("agentTeamTask").value = "";
      await loadTeamHistory();
      const containsArtifact = session.finalization_mode === "coordinator_model_with_artifact";
      setNotice(
        usedFallback
          ? "O Coordenador não concluiu a síntese. O IAlocal preservou e reuniu os relatórios para você."
          : (containsArtifact
            ? "Conversa concluída. A síntese e o HTML completo do Engenheiro foram preservados."
            : (session.status === "partial"
              ? "A equipe concluiu parcialmente. Consulte a revisão e as falhas registradas."
              : "Conversa colaborativa concluída e salva no histórico local.")),
        usedFallback || session.status === "partial" ? "warn" : "ok"
      );
    } catch (error) {
      if (status) status.textContent = "A execução encontrou uma falha. Verificando se há relatórios parciais salvos…";
      if (output) output.textContent = error.message || "Falha na execução da equipe.";
      await loadTeamHistory({ openLatest: true });
      if (state.teamSessions[0]?.status === "partial") {
        setNotice(
          "A execução encontrou uma falha, mas os relatórios parciais salvos foram recuperados do histórico.",
          "warn"
        );
      } else {
        setNotice(error.message || "Falha na execução colaborativa.", "error");
      }
    } finally {
      setBusy(false);
    }
  }

  async function initialize() {
    const agentList = $("agentList");
    if (!agentList) return;
    $("agentNewButton").addEventListener("click", () => showEditor(emptyProfile()));
    $("agentEmptyCreateButton").addEventListener("click", () => showEditor(emptyProfile()));
    $("agentInstallPresetsButton").addEventListener("click", installPredefinedAgents);
    $("agentRefreshButton").addEventListener("click", async () => {
      setBusy(true);
      try { await loadModels(); await refreshRegistry(); }
      catch (error) { setNotice(error.message || "Não foi possível atualizar o registro.", "error"); }
      finally { setBusy(false); }
    });
    $("agentEditor").addEventListener("submit", saveProfile);
    $("agentMemoryEnabled").addEventListener("change", syncMemoryToolInputs);
    $("agentCancelEdit").addEventListener("click", () => {
      if (state.selected) renderSelected();
      else showEmptyState();
    });
    $("agentEditButton").addEventListener("click", () => {
      if (state.selected) showEditor(state.selected, state.selected.id);
    });
    $("agentRunForm").addEventListener("submit", runAgent);
    $("agentTeamRunForm").addEventListener("submit", runTeam);
    $("agentTeamHistory").addEventListener("click", event => {
      const item = event.target.closest("button[data-team-session-id]");
      if (item) void openTeamSession(item.dataset.teamSessionId);
    });
    $("agentClearMemoryButton").addEventListener("click", clearMemory);
    $("agentDeleteButton").addEventListener("click", deleteAgent);
    agentList.addEventListener("click", event => {
      const card = event.target.closest("button[data-agent-id]");
      if (card) void openAgent(card.dataset.agentId);
    });

    setNotice("Verificando versão e conexão com o IAlocal Agent…");
    try {
      const health = await request("/health");
      state.agentVersion = String(health.version || "");
      if (!versionAtLeast(state.agentVersion, MINIMUM_AGENT_VERSION)) {
        setNotice(
          "Agent local " + (state.agentVersion || "sem versão identificada") +
          " incompatível. É necessária a versão " + MINIMUM_AGENT_VERSION +
          " ou superior para o workspace de agentes, os cinco perfis e a orquestração colaborativa. Atualize o Agent e recarregue esta página.",
          "error"
        );
        return;
      }
    } catch (error) {
      setNotice(error.message || errorMessage("agent_unreachable"), "error");
      return;
    }

    setNotice("Conexão confirmada · Agent " + state.agentVersion + ". Carregando modelos e registro…");
    const modelsReady = await loadModels();
    try {
      await refreshRegistry();
      if (!state.agents.length) {
        setNotice("Registro vazio. Instalando os cinco agentes predefinidos…");
        const seeded = await request("/v1/agents/presets/install", {
          method: "POST", body: JSON.stringify({})
        });
        await refreshRegistry();
        setNotice(
          (Number(seeded.installed_count) || 0) + " agentes predefinidos instalados no workspace local.",
          "ok"
        );
      }
      if (!modelsReady || !state.models.length) {
        setNotice(
          "Registro disponível. Prepare um modelo Ollama para habilitar a execução dos agentes.",
          "warn"
        );
      }
    } catch (error) {
      setNotice(error.message || "O registro local não pôde ser carregado.", "error");
    }
  }

  window.IAlocalAgents = { initialize };
})();
