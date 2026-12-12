(() => {
  "use strict";

  const BASE = "http://127.0.0.1:47653";
  const HEADERS = { "X-IAlocal-Client": "web-v1" };
  const $ = (id) => document.getElementById(id);
  const state = {
    agents: [],
    models: [],
    selectedId: "",
    editingId: "",
    online: false,
    polling: new Set()
  };

  function setNotice(message, kind = "") {
    const node = $("agentsNoticeText");
    const banner = $("agentsNotice");
    if (node) node.textContent = message;
    if (banner) banner.dataset.state = kind;
  }

  async function request(path, options = {}) {
    const response = await fetch(BASE + path, {
      ...options,
      mode: "cors",
      credentials: "omit",
      cache: "no-store",
      targetAddressSpace: "loopback",
      headers: {
        ...HEADERS,
        ...(options.body ? { "Content-Type": "application/json" } : {}),
        ...(options.headers || {})
      }
    });
    let data = {};
    try { data = await response.json(); } catch {}
    if (!response.ok) {
      const messages = {
        ollama_unavailable: "O Ollama local está offline. Inicie o executor e atualize esta página.",
        agent_model_not_available: "O modelo selecionado não está mais instalado no Ollama.",
        agent_not_found: "Este perfil não existe mais. Atualize a lista de agentes.",
        agent_has_pending_tasks: "Este agente ainda tem tarefas pendentes. Aguarde a conclusão antes de alterar o modelo ou excluir o perfil.",
        agent_disabled: "Este agente está desativado. Edite o perfil para ativá-lo.",
        invalid_agent_task: "Escreva uma tarefa válida antes de executar.",
        agent_runtime_restarted: "A tarefa foi interrompida porque o Agent foi reiniciado. Envie-a novamente."
      };
      const error = new Error(messages[data.error] || data.error || ("Falha do Agent (HTTP " + response.status + ")."));
      error.status = response.status;
      error.code = data.error || "";
      throw error;
    }
    return data;
  }

  function makeText(tag, className, value) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    node.textContent = value == null ? "" : String(value);
    return node;
  }

  function renderModels(preferred = "") {
    const select = $("agentModel");
    if (!select) return;
    const previous = preferred || select.value;
    select.replaceChildren(new Option("Selecione um modelo instalado", ""));
    for (const model of state.models) {
      const option = new Option(model.name + (model.size_bytes ? " · " + formatBytes(model.size_bytes) : ""), model.name);
      select.append(option);
    }
    select.value = state.models.some(item => item.name === previous) ? previous : (state.models[0]?.name || "");
    select.disabled = !state.online || !state.models.length;
    const modelHint = $("agentModelHint");
    if (modelHint) {
      modelHint.textContent = state.online
        ? state.models.length + " modelo(s) disponíveis no Ollama. Os pesos são compartilhados entre os agentes."
        : "O Ollama precisa estar ativo para selecionar um modelo.";
    }
    const submit = $("agentProfileSubmit");
    if (submit && !state.editingId) submit.disabled = !state.online || !state.models.length;
  }

  function formatBytes(value) {
    const bytes = Number(value) || 0;
    if (bytes < 1024 ** 3) return (bytes / 1024 ** 2).toFixed(0) + " MiB";
    return (bytes / 1024 ** 3).toFixed(1) + " GiB";
  }

  function formatDate(value) {
    if (!value) return "—";
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? "—" : date.toLocaleString("pt-BR");
  }

  function statusLabel(status) {
    return ({
      queued: "Na fila",
      running: "Executando",
      completed: "Concluída",
      failed: "Falhou"
    })[status] || String(status || "Desconhecido");
  }

  function renderRuntime(runtime = {}) {
    const target = $("agentsRuntime");
    if (!target) return;
    const count = Number(runtime.agent_count) || 0;
    const pending = Number(runtime.pending_tasks) || 0;
    const running = runtime.active_run_id ? " · 1 tarefa em execução" : "";
    target.textContent = state.online
      ? count + " perfil(is) · " + pending + " tarefa(s) aguardando" + running + " · sem teto fixo de perfis"
      : "Agent conectado · Ollama offline · os perfis continuam salvos.";
    target.dataset.state = state.online ? "ok" : "warn";
  }

  function renderAgents() {
    const list = $("agentsList");
    if (!list) return;
    list.replaceChildren();
    if (!state.agents.length) {
      list.append(makeText("p", "agents-empty", "Nenhum perfil criado ainda. Crie o primeiro agente ao lado."));
      return;
    }
    for (const agent of state.agents) {
      const card = document.createElement("article");
      card.className = "agent-profile-card" + (agent.id === state.selectedId ? " is-selected" : "");
      const main = document.createElement("button");
      main.type = "button";
      main.className = "agent-profile-select";
      main.dataset.agentAction = "select";
      main.dataset.agentId = agent.id;
      main.append(
        makeText("strong", "agent-profile-name", agent.name),
        makeText("span", "agent-profile-purpose", agent.purpose),
        makeText("small", "agent-profile-model", (agent.model || "Sem modelo") + (agent.enabled ? " · ativo" : " · desativado"))
      );
      const actions = document.createElement("div");
      actions.className = "agent-profile-actions";
      const edit = makeText("button", "agent-action-button", "Editar");
      edit.type = "button";
      edit.dataset.agentAction = "edit";
      edit.dataset.agentId = agent.id;
      const remove = makeText("button", "agent-action-button agent-action-danger", "Excluir");
      remove.type = "button";
      remove.dataset.agentAction = "delete";
      remove.dataset.agentId = agent.id;
      actions.append(edit, remove);
      card.append(main, actions);
      list.append(card);
    }
  }

  function resetProfileForm() {
    state.editingId = "";
    $("agentProfileForm")?.reset();
    if ($("agentContextTokens")) $("agentContextTokens").value = "4096";
    if ($("agentOutputTokens")) $("agentOutputTokens").value = "1024";
    if ($("agentTemperature")) $("agentTemperature").value = "0.2";
    const submit = $("agentProfileSubmit");
    if (submit) submit.textContent = "Criar agente";
    $("agentProfileCancel")?.setAttribute("hidden", "");
    renderModels();
  }

  function loadProfileIntoForm(agent) {
    if (!agent) return;
    state.editingId = agent.id;
    $("agentName").value = agent.name || "";
    $("agentPurpose").value = agent.purpose || "";
    $("agentInstructions").value = agent.instructions || "";
    renderModels(agent.model);
    $("agentModel").value = agent.model;
    $("agentContextTokens").value = String(agent.context_tokens || 4096);
    $("agentOutputTokens").value = String(agent.output_tokens || 1024);
    $("agentTemperature").value = String(agent.temperature ?? 0.2);
    const submit = $("agentProfileSubmit");
    if (submit) submit.textContent = "Salvar alterações";
    $("agentProfileCancel")?.removeAttribute("hidden");
    setNotice("Editando o perfil " + agent.name + ". Alterações não apagam a memória existente.", "info");
    $("agentName")?.focus();
  }

  function renderSelectedAgent() {
    const panel = $("agentExecutionPanel");
    const agent = state.agents.find(item => item.id === state.selectedId);
    if (!panel) return;
    if (!agent) {
      panel.hidden = true;
      return;
    }
    panel.hidden = false;
    $("agentSelectedName").textContent = agent.name;
    $("agentSelectedMeta").textContent = agent.purpose + " · " + agent.model;
    $("agentTaskInput").disabled = !agent.enabled;
    $("agentRunButton").disabled = !state.online || !agent.enabled;
    void loadRuns(agent.id);
  }

  function renderRunCard(run) {
    const card = document.createElement("article");
    card.className = "agent-run-card";
    const heading = document.createElement("div");
    heading.className = "agent-run-heading";
    heading.append(
      makeText("strong", "", statusLabel(run.status)),
      makeText("time", "agent-run-time", formatDate(run.created_at))
    );
    const task = makeText("p", "agent-run-task", run.input_preview || "Tarefa enviada");
    card.append(heading, task);
    if (run.output_preview) card.append(makeText("p", "agent-run-output", run.output_preview));
    if (run.error) card.append(makeText("p", "agent-run-error", run.error));
    return card;
  }

  async function loadRuns(agentId) {
    const list = $("agentRuns");
    if (!list || !agentId) return;
    try {
      const data = await request("/v1/agents/runs?agent_id=" + encodeURIComponent(agentId) + "&limit=30");
      if (state.selectedId !== agentId) return;
      list.replaceChildren();
      if (!data.runs?.length) {
        list.append(makeText("p", "agents-empty", "Este agente ainda não recebeu tarefas."));
        return;
      }
      for (const run of data.runs) {
        list.append(renderRunCard(run));
        // Resume observing durable queued/running jobs after a browser reload.
        if (run.status === "queued" || run.status === "running") {
          void pollRun(run.id, agentId);
        }
      }
    } catch (error) {
      list.replaceChildren(makeText("p", "agent-run-error", error.message));
    }
  }

  async function pollRun(runId, agentId) {
    if (state.polling.has(runId)) return;
    state.polling.add(runId);
    try {
      while (true) {
        await new Promise(resolve => window.setTimeout(resolve, 1400));
        const data = await request("/v1/agents/runs/" + encodeURIComponent(runId));
        if (data.status === "completed") {
          const result = $("agentTaskResult");
          if (result && state.selectedId === agentId) {
            result.hidden = false;
            result.replaceChildren(
              makeText("h3", "", "Resposta do agente"),
              makeText("pre", "agent-result-content", data.output || "")
            );
          }
          setNotice("Tarefa concluída por " + (data.agent_name || "seu agente") + ".", "success");
          break;
        }
        if (data.status === "failed") {
          setNotice("A execução terminou com erro: " + (data.error || "falha não identificada") + ".", "error");
          break;
        }
        if (data.status === "queued") setNotice("Tarefa na fila local. Será executada quando o executor estiver disponível.", "info");
        else setNotice("O agente " + (data.agent_name || "") + " está trabalhando na tarefa.", "info");
      }
    } catch (error) {
      setNotice(error.message, "error");
    } finally {
      state.polling.delete(runId);
      await loadRuns(agentId);
      await refreshRuntime();
    }
  }

  async function refreshRuntime() {
    try {
      const data = await request("/v1/agents");
      state.agents = Array.isArray(data.agents) ? data.agents : [];
      state.models = Array.isArray(data.models) ? data.models : [];
      state.online = data.ollama_online === true;
      if (!state.agents.some(item => item.id === state.selectedId)) state.selectedId = "";
      renderRuntime(data.runtime || {});
      renderModels();
      renderAgents();
      renderSelectedAgent();
    } catch (error) {
      state.online = false;
      renderModels();
      renderAgents();
      setNotice(error.message || "Não foi possível conectar ao Agent local.", "error");
      renderRuntime({});
    }
  }

  async function saveProfile(event) {
    event.preventDefault();
    const payload = {
      action: state.editingId ? "update" : "create",
      name: $("agentName").value.trim(),
      purpose: $("agentPurpose").value.trim(),
      instructions: $("agentInstructions").value.trim(),
      model: $("agentModel").value,
      context_tokens: Number($("agentContextTokens").value),
      output_tokens: Number($("agentOutputTokens").value),
      temperature: Number($("agentTemperature").value)
    };
    if (payload.output_tokens >= payload.context_tokens) {
      setNotice("A reserva de saída precisa ser menor que a janela de contexto escolhida.", "error");
      return;
    }
    if (state.editingId) payload.agent_id = state.editingId;
    const button = $("agentProfileSubmit");
    button.disabled = true;
    try {
      const data = await request("/v1/agents", { method: "POST", body: JSON.stringify(payload) });
      const agent = data.agent;
      state.selectedId = agent.id;
      resetProfileForm();
      await refreshRuntime();
      state.selectedId = agent.id;
      renderAgents();
      renderSelectedAgent();
      setNotice("Perfil " + agent.name + " salvo no workspace persistente.", "success");
    } catch (error) {
      setNotice(error.message, "error");
    } finally {
      button.disabled = !state.online || !state.models.length;
    }
  }

  async function runTask(event) {
    event.preventDefault();
    const agent = state.agents.find(item => item.id === state.selectedId);
    const task = $("agentTaskInput").value.trim();
    if (!agent || !task) return;
    const button = $("agentRunButton");
    button.disabled = true;
    $("agentTaskResult").hidden = true;
    try {
      const data = await request("/v1/agents", {
        method: "POST",
        body: JSON.stringify({ action: "run", agent_id: agent.id, task })
      });
      $("agentTaskInput").value = "";
      setNotice("Tarefa adicionada à fila persistente do agente " + agent.name + ".", "info");
      await loadRuns(agent.id);
      await refreshRuntime();
      void pollRun(data.run.id, agent.id);
    } catch (error) {
      setNotice(error.message, "error");
    } finally {
      button.disabled = !state.online || !agent.enabled;
    }
  }

  $("agentsRefresh")?.addEventListener("click", () => void refreshRuntime());
  $("agentProfileForm")?.addEventListener("submit", saveProfile);
  $("agentProfileCancel")?.addEventListener("click", () => {
    resetProfileForm();
    setNotice("Edição cancelada. O perfil existente não foi alterado.");
  });
  $("agentTaskForm")?.addEventListener("submit", runTask);
  $("agentsList")?.addEventListener("click", async (event) => {
    const button = event.target.closest("button[data-agent-action]");
    if (!button) return;
    const id = button.dataset.agentId;
    const action = button.dataset.agentAction;
    const agent = state.agents.find(item => item.id === id);
    if (!agent) return;
    if (action === "select") {
      state.selectedId = id;
      $("agentTaskResult").hidden = true;
      renderAgents();
      renderSelectedAgent();
    } else if (action === "edit") {
      loadProfileIntoForm(agent);
    } else if (action === "delete") {
      if (!window.confirm("Excluir o perfil " + agent.name + " e sua memória isolada? O histórico de execuções será preservado.")) return;
      button.disabled = true;
      try {
        await request("/v1/agents", {
          method: "POST",
          body: JSON.stringify({ action: "delete", agent_id: id })
        });
        if (state.selectedId === id) state.selectedId = "";
        if (state.editingId === id) resetProfileForm();
        await refreshRuntime();
        setNotice("Perfil excluído. O histórico de tarefas foi preservado.", "success");
      } catch (error) {
        setNotice(error.message, "error");
        button.disabled = false;
      }
    }
  });

  resetProfileForm();
  void refreshRuntime();
})();
