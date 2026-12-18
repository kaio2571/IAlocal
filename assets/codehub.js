(() => {
  "use strict";
  const API = "http://127.0.0.1:47653";
  const CLIENT_HEADER = "X-IAlocal-Client";
  const CLIENT_VALUE = "web-v1";
  const SESSION_HEADER = "X-IAlocal-Codehub-Session";
  let sessionToken = "";
  let selectedProjectId = "";
  let selectedWorktreeId = null;
  let selectedWorktreePurpose = null;
  let busy = false;
  const $ = (id) => document.getElementById(id);
  const escapeHTML = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[char]);
  const shortHash = (value) => String(value || "").slice(0, 12) || "—";
  const formatDate = (value) => {
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? "—" : date.toLocaleString();
  };

  function notice(message, kind = "info") {
    const target = $("codehubNotice");
    if (!target) return;
    target.textContent = message;
    target.dataset.kind = kind;
  }
  function setConnection(online, label) {
    const status = $("codehubConnectionStatus");
    const dot = $("codehubStatusDot");
    if (status) status.textContent = label;
    if (dot) dot.classList.toggle("online", Boolean(online));
  }
  async function decodeResponse(response) {
    let body = {};
    try { body = await response.json(); } catch { body = {}; }
    if (!response.ok) {
      const error = new Error(body.detail || body.error || ("HTTP " + response.status));
      error.status = response.status;
      error.code = body.error || "request_failed";
      throw error;
    }
    return body;
  }
  async function openSession() {
    const response = await fetch(API + "/v1/codehub/session", {
      method: "POST",
      headers: { "Content-Type": "application/json", [CLIENT_HEADER]: CLIENT_VALUE },
      body: "{}",
      cache: "no-store"
    });
    const body = await decodeResponse(response);
    if (typeof body.token !== "string" || body.token.length < 32) {
      throw new Error("O agente não forneceu uma sessão Codehub válida.");
    }
    sessionToken = body.token;
  }
  async function request(path, options = {}, retry = true) {
    if (!sessionToken) await openSession();
    const method = options.method || "GET";
    const headers = {
      [CLIENT_HEADER]: CLIENT_VALUE,
      [SESSION_HEADER]: sessionToken,
      ...(options.body !== undefined ? { "Content-Type": "application/json" } : {}),
      ...(options.headers || {})
    };
    const response = await fetch(API + path, {
      method, headers,
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
      cache: "no-store"
    });
    if (response.status === 401 && retry) {
      sessionToken = "";
      await openSession();
      return request(path, options, false);
    }
    return decodeResponse(response);
  }
  function setBusy(value) {
    busy = Boolean(value);
    document.querySelectorAll(".codehub-page button").forEach((button) => {
      if (button.dataset.keepEnabled === "true") return;
      button.disabled = busy || button.dataset.originalDisabled === "true";
    });
  }
  async function runAction(action, successMessage) {
    if (busy) return;
    setBusy(true);
    try {
      const result = await action();
      if (successMessage) notice(successMessage, "success");
      return result;
    } catch (error) {
      notice(error.message || "Não foi possível concluir a operação.", "error");
      if (error.code === "git_not_installed") setConnection(false, "Git não encontrado");
      return null;
    } finally {
      setBusy(false);
      updateStageButton();
      updateInspectionButton();
    }
  }
  function renderProjects(projects) {
    const target = $("codehubProjectList");
    if (!target) return;
    if (!projects.length) {
      target.innerHTML = '<div class="codehub-empty">Nenhum projeto registrado. Adicione um checkout Git acima.</div>';
      return;
    }
    target.innerHTML = projects.map((project) =>
      '<button type="button" class="codehub-project-card' +
      (project.project_id === selectedProjectId ? " active" : "") +
      '" data-codehub-project="' + escapeHTML(project.project_id) + '">' +
      '<span class="codehub-project-glyph">⌘</span><span class="codehub-project-copy">' +
      '<strong>' + escapeHTML(project.name) + '</strong><small>' + escapeHTML(project.root_path) +
      '</small></span><span class="codehub-project-arrow">›</span></button>'
    ).join("");
  }
  async function loadProjects(preferredId = selectedProjectId) {
    const previousId = selectedProjectId;
    const result = await request("/v1/codehub/projects");
    const projects = Array.isArray(result.projects) ? result.projects : [];
    if (preferredId && projects.some((item) => item.project_id === preferredId)) selectedProjectId = preferredId;
    else if (projects.length) selectedProjectId = projects[0].project_id;
    else selectedProjectId = "";
    if (selectedProjectId !== previousId) selectedWorktreeId = null;
    renderProjects(projects);
    if (selectedProjectId) await loadProject(selectedProjectId, selectedWorktreeId);
    else showEmptyState();
    return projects;
  }
  function showEmptyState() {
    const empty = $("codehubEmptyState");
    const detail = $("codehubProjectDetail");
    if (empty) empty.hidden = false;
    if (detail) detail.hidden = true;
    selectedWorktreeId = null;
    selectedWorktreePurpose = null;
    updateInspectionButton();
  }
  function renderChanges(changes, truncated) {
    const target = $("codehubChanges");
    if (!target) return;
    if (!changes.length) {
      target.innerHTML = '<div class="codehub-empty">Working tree limpo. Nenhuma alteração pendente.</div>';
      if (truncated) target.insertAdjacentHTML("beforeend", '<small class="codehub-muted">A listagem de alterações foi limitada.</small>');
      return;
    }
    target.innerHTML = changes.map((change) =>
      '<label class="codehub-change-row"><input type="checkbox" class="codehub-change-check" value="' +
      escapeHTML(change.path) + '" aria-label="Selecionar ' + escapeHTML(change.path) + '">' +
      '<span class="codehub-change-status">' + escapeHTML(change.status.trim() || "??") +
      '</span><span class="codehub-change-path">' + escapeHTML(change.path) + '</span></label>'
    ).join("");
    if (truncated) target.insertAdjacentHTML("beforeend", '<small class="codehub-muted">Exibindo as primeiras 200 alterações. Para árvores maiores, use Git diretamente.</small>');
  }
  function renderBranches(branches) {
    const target = $("codehubBranches");
    if (!target) return;
    target.innerHTML = branches.length
      ? branches.map((branch) => '<span class="codehub-chip">' + escapeHTML(branch) + '</span>').join("")
      : '<span class="codehub-muted">Nenhuma branch local.</span>';
  }
  function renderWorkspaceSelector(workspace, managed) {
    const target = $("codehubActiveWorktree");
    if (!target) return;
    const currentId = workspace?.worktree_id || "";
    const options = ['<option value="">Checkout principal</option>'];
    for (const item of managed || []) {
      const label = (item.purpose === "recovery" ? "Recuperação · " : "") +
        (item.branch_name || "HEAD detached") + " · " + item.path;
      options.push('<option value="' + escapeHTML(item.worktree_id) + '">' + escapeHTML(label) + '</option>');
    }
    target.innerHTML = options.join("");
    target.value = currentId;
    selectedWorktreeId = currentId || null;
    selectedWorktreePurpose = workspace?.purpose || null;
    updateInspectionButton();
  }

  function renderWorktrees(worktrees, managed) {
    const target = $("codehubWorktrees");
    if (!target) return;
    const known = new Map((managed || []).map((item) => [item.path, item]));
    if (!worktrees.length) {
      target.innerHTML = '<div class="codehub-empty">Nenhuma worktree encontrada.</div>';
      return;
    }
    target.innerHTML = worktrees.map((item) => {
      const record = known.get(item.worktree || "");
      const branch = item.branch || (item.detached ? "HEAD detached" : "worktree");
      const purpose = record?.purpose === "recovery" ? "Recuperação" : record ? "Gerenciada" : "Existente";
      return '<div class="codehub-record"><div class="codehub-record-main"><strong>' +
        escapeHTML(branch) + '</strong><small>' + escapeHTML(item.worktree || "") +
        '</small></div><div class="codehub-record-meta"><span>' + purpose +
        '</span><code>' + escapeHTML(shortHash(item.HEAD)) + '</code></div></div>';
    }).join("");
  }
  function renderCheckpoints(checkpoints) {
    const target = $("codehubCheckpoints");
    if (!target) return;
    if (!checkpoints.length) {
      target.innerHTML = '<div class="codehub-empty">Ainda não há checkpoints para este projeto.</div>';
      return;
    }
    target.innerHTML = checkpoints.map((item) =>
      '<div class="codehub-record"><div class="codehub-record-main"><strong>' +
      escapeHTML(formatDate(item.created_at)) + '</strong><small>' +
      escapeHTML(item.branch_name || "HEAD") + " · " + escapeHTML(shortHash(item.base_sha)) +
      '</small></div><button class="secondary-button compact" type="button" data-restore-checkpoint="' +
      escapeHTML(item.checkpoint_id) + '">Recuperar em nova worktree</button></div>'
    ).join("");
  }
  function renderCommits(commits) {
    const target = $("codehubCommits");
    if (!target) return;
    if (!commits.length) {
      target.innerHTML = '<div class="codehub-empty">Nenhum commit encontrado.</div>';
      return;
    }
    target.innerHTML = commits.map((item) =>
      '<div class="codehub-commit"><span class="codehub-commit-node"></span>' +
      '<div class="codehub-commit-main"><strong>' + escapeHTML(item.subject) +
      '</strong><small>' + escapeHTML(item.author) + " · " + escapeHTML(formatDate(item.date)) +
      '</small></div><code title="' + escapeHTML(item.sha) + '">' +
      escapeHTML(item.short_sha) + '</code></div>'
    ).join("");
  }
  function renderEvents(events) {
    const target = $("codehubEvents");
    if (!target) return;
    if (!events.length) {
      target.innerHTML = '<div class="codehub-empty">Nenhuma operação registrada.</div>';
      return;
    }
    target.innerHTML = events.map((item) =>
      '<div class="codehub-record"><div class="codehub-record-main"><strong>' +
      escapeHTML(item.event_type.replaceAll("_", " ")) + '</strong><small>' +
      escapeHTML(formatDate(item.created_at)) + '</small></div><code>#' +
      escapeHTML(item.event_id) + '</code></div>'
    ).join("");
  }
  function renderApprovals(approvals) {
    const target = $("codehubApprovalsList");
    if (!target) return;
    if (!approvals.length) {
      target.innerHTML = '<div class="codehub-empty">Nenhum pedido de aprovação pendente.</div>';
      return;
    }
    target.innerHTML = approvals.map((item) => {
      const scope = item.scope || {};
      const tools = Array.isArray(scope.tool_ids) ? scope.tool_ids : [];
      return '<article class="codehub-approval-card">' +
        '<div class="codehub-approval-copy"><strong>' + escapeHTML(item.summary || "Operação CodeHub") + '</strong>' +
        '<small>Expira em ' + escapeHTML(formatDate(item.expires_at)) + '</small></div>' +
        '<dl class="codehub-approval-scope">' +
        '<div><dt>Task</dt><dd><code>' + escapeHTML(scope.task_id || "—") + '</code></dd></div>' +
        '<div><dt>Projeto</dt><dd><code>' + escapeHTML(scope.project_id || "—") + '</code></dd></div>' +
        '<div><dt>Worktree</dt><dd><code>' + escapeHTML(scope.worktree_id || "—") + '</code></dd></div>' +
        '<div><dt>Snapshot / HEAD</dt><dd><code>' + escapeHTML(scope.snapshot_id || "—") + '</code></dd></div>' +
        '<div class="wide"><dt>Ferramentas autorizadas</dt><dd>' +
        (tools.length ? tools.map((tool) => '<code>' + escapeHTML(tool) + '</code>').join(" ") : "Nenhuma") +
        '</dd></div></dl>' +
        '<div class="codehub-approval-actions">' +
        '<button type="button" class="secondary-button" data-codehub-approval="deny" data-approval-request="' +
        escapeHTML(item.request_id) + '">Negar</button>' +
        '<button type="button" class="primary-button" data-codehub-approval="approve" data-approval-request="' +
        escapeHTML(item.request_id) + '">Aprovar operação</button>' +
        '</div></article>';
    }).join("");
  }
  async function loadApprovals() {
    const result = await request("/v1/codehub/approvals/pending");
    const approvals = Array.isArray(result.approvals) ? result.approvals : [];
    renderApprovals(approvals);
    return approvals;
  }

  function updateInspectionButton() {
    const button = $("codehubInspectButton");
    const model = $("codehubInspectModel");
    const prompt = $("codehubInspectPrompt");
    const help = $("codehubInspectHelp");
    if (!button) return;
    const worktreeReady = Boolean(selectedWorktreeId && selectedWorktreePurpose === "development");
    const modelReady = Boolean(model?.value);
    const promptReady = Boolean(prompt?.value.trim());
    button.disabled = busy || !selectedProjectId || !worktreeReady || !modelReady || !promptReady;
    if (help) {
      if (!selectedProjectId) help.textContent = "Selecione um projeto.";
      else if (!selectedWorktreeId || !worktreeReady) help.textContent = "Selecione ou crie uma worktree de desenvolvimento limpa; o checkout principal e worktrees de recuperação não são aceitos.";
      else if (!modelReady) help.textContent = "Nenhum modelo Ollama disponível para inspeção.";
      else if (!promptReady) help.textContent = "Descreva o que o modelo deve investigar.";
      else help.textContent = "Inspeção read-only limitada à worktree selecionada; nenhuma alteração será aplicada.";
    }
  }

  async function loadAgentModels() {
    const select = $("codehubInspectModel");
    if (!select) return [];
    try {
      const result = await request("/v1/codehub/agent/models");
      const models = Array.isArray(result.models) ? result.models.filter((name) => typeof name === "string" && name) : [];
      select.innerHTML = models.length
        ? models.map((name) => '<option value="' + escapeHTML(name) + '">' + escapeHTML(name) + '</option>').join("")
        : '<option value="">Ollama indisponível ou sem modelos</option>';
      select.disabled = models.length === 0;
      if (models.length) {
        const preferred = models.find((name) => /qwen3/i.test(name)) || models[0];
        select.value = preferred;
      }
      updateInspectionButton();
      return models;
    } catch {
      select.innerHTML = '<option value="">Não foi possível consultar o Ollama</option>';
      select.disabled = true;
      updateInspectionButton();
      return [];
    }
  }

  function showInspectionResult(result) {
    const panel = $("codehubInspectResult");
    const answer = $("codehubInspectAnswer");
    const meta = $("codehubInspectMeta");
    if (!panel || !answer || !meta) return;
    const task = result.task || {};
    answer.textContent = result.answer || "O modelo não retornou uma resposta final.";
    meta.textContent = [
      "Modelo: " + (result.model || "—"),
      "Branch: " + (task.branch || "—"),
      "HEAD: " + (task.base_commit || "—"),
      "Chamadas read-only: " + String(result.tool_calls ?? 0),
      "Task: " + (task.task_id || "—"),
      "Nenhum arquivo foi alterado."
    ].join(" · ");
    panel.hidden = false;
  }

  function updateStageButton() {
    const button = $("codehubStageSelected");
    if (!button) return;
    const count = document.querySelectorAll(".codehub-change-check:checked").length;
    button.disabled = busy || count === 0;
    button.textContent = count ? ("Adicionar " + count + " ao stage") : "Adicionar ao stage";
  }
  function renderProject(data) {
    const project = data.project || {};
    const git = data.git || {};
    $("codehubEmptyState").hidden = true;
    $("codehubProjectDetail").hidden = false;
    $("codehubProjectName").textContent = project.name || "Projeto";
    $("codehubProjectPath").textContent = data.workspace?.path || project.root_path || "";
    $("codehubCurrentBranch").textContent = git.branch || "(detached)";
    renderWorkspaceSelector(data.workspace || {}, data.managed_worktrees || []);
    $("codehubHead").textContent = shortHash(git.head);
    $("codehubHead").title = git.head || "";
    $("codehubChangeCount").textContent = String((git.changes || []).length) + (git.changes_truncated ? "+" : "");
    $("codehubGitStatus").textContent = git.status || "Working tree limpo.";
    renderChanges(git.changes || [], Boolean(git.changes_truncated));
    renderBranches(git.branches || []);
    renderWorktrees(git.worktrees || [], data.managed_worktrees || []);
    renderCheckpoints(data.checkpoints || []);
    renderCommits(git.commits || []);
    renderEvents(data.events || []);
    document.querySelectorAll(".codehub-project-card").forEach((node) => {
      node.classList.toggle("active", node.dataset.codehubProject === selectedProjectId);
    });
    updateStageButton();
  }
  async function loadProject(projectId, worktreeId = selectedWorktreeId) {
    let query = "?project_id=" + encodeURIComponent(projectId);
    if (worktreeId) query += "&worktree_id=" + encodeURIComponent(worktreeId);
    const data = await request("/v1/codehub/project" + query);
    renderProject(data);
    return data;
  }
  async function refreshAll() {
    const status = await request("/v1/codehub/status");
    const git = status.status || {};
    if (!git.available) {
      setConnection(false, "Git não instalado");
      notice("O Git não foi encontrado neste computador. Instale o Git para utilizar o Codehub.", "error");
      return;
    }
    setConnection(true, "Agente local · " + (git.version || "Git disponível"));
    await loadProjects(selectedProjectId);
  }

  async function setupCodehubPage() {
    if (document.body.dataset.page !== "codehub") return;
    try {
      await refreshAll();
      await loadApprovals();
      await loadAgentModels();
    } catch {
      setConnection(false, "Agente local indisponível");
      notice("Não foi possível conectar ao IAlocal Agent. Verifique se o serviço está ativo e se o navegador está autorizado.", "error");
    }
    $("codehubRegisterForm")?.addEventListener("submit", (event) => {
      event.preventDefault();
      const rootPath = $("codehubRootPath").value.trim();
      if (!rootPath) return;
      runAction(async () => {
        const result = await request("/v1/codehub/projects/register", { method: "POST", body: { root_path: rootPath } });
        if (result?.project?.project_id) {
          $("codehubRootPath").value = "";
          selectedProjectId = result.project.project_id;
          selectedWorktreeId = null;
          await loadProjects(selectedProjectId);
        }
        return result;
      }, "Repositório adicionado ao Codehub.");
    });
    $("codehubRefreshProjects")?.addEventListener("click", () => runAction(
      () => loadProjects(selectedProjectId), "Lista de projetos atualizada."
    ));
    $("codehubRefreshApprovals")?.addEventListener("click", () => runAction(
      () => loadApprovals(), "Pedidos de aprovação atualizados."
    ));
    $("codehubInspectModel")?.addEventListener("change", updateInspectionButton);
    $("codehubInspectPrompt")?.addEventListener("input", updateInspectionButton);
    $("codehubInspectButton")?.addEventListener("click", () => {
      if (!selectedProjectId || !selectedWorktreeId || selectedWorktreePurpose !== "development") return;
      const model = $("codehubInspectModel")?.value || "";
      const prompt = $("codehubInspectPrompt")?.value.trim() || "";
      if (!model || !prompt) return;
      const resultPanel = $("codehubInspectResult");
      if (resultPanel) resultPanel.hidden = true;
      const help = $("codehubInspectHelp");
      if (help) help.textContent = "Inspeção em andamento; o Agent está consultando somente a worktree selecionada…";
      runAction(async () => {
        const result = await request("/v1/codehub/agent/inspect", {
          method: "POST",
          body: {
            project_id: selectedProjectId,
            worktree_id: selectedWorktreeId,
            model,
            prompt
          }
        });
        showInspectionResult(result);
        return result;
      }, "Inspeção concluída. Nenhum arquivo foi alterado.");
    });
    $("codehubApprovalsList")?.addEventListener("click", (event) => {
      const button = event.target.closest("[data-codehub-approval]");
      if (!button) return;
      const requestId = button.dataset.approvalRequest;
      const approved = button.dataset.codehubApproval === "approve";
      if (!requestId || !["approve", "deny"].includes(button.dataset.codehubApproval)) return;
      const card = button.closest(".codehub-approval-card");
      const summary = card?.querySelector(".codehub-approval-copy strong")?.textContent || "operação CodeHub";
      const action = approved ? "Aprovar" : "Negar";
      const detail = approved
        ? "A aprovação autoriza somente as ferramentas, tarefa, worktree e snapshot exibidos. Ela não é transferível para outro estado."
        : "A operação será negada. Nenhuma permissão será concedida.";
      if (!window.confirm(action + " " + summary + "?\n\n" + detail)) return;
      runAction(async () => {
        const result = await request("/v1/codehub/approvals/decide", {
          method: "POST",
          body: { request_id: requestId, approved }
        });
        await loadApprovals();
        return result;
      }, approved ? "Aprovação registrada para o escopo exibido." : "Pedido negado.");
    });
    $("codehubRefreshProject")?.addEventListener("click", () => {
      if (selectedProjectId) runAction(() => loadProject(selectedProjectId, selectedWorktreeId), "Estado Git atualizado.");
    });
    $("codehubActiveWorktree")?.addEventListener("change", (event) => {
      const nextId = event.target.value || null;
      if (nextId === selectedWorktreeId || !selectedProjectId) return;
      selectedWorktreeId = nextId;
      runAction(() => loadProject(selectedProjectId, selectedWorktreeId), "Workspace Git selecionado.");
    });
    $("codehubProjectList")?.addEventListener("click", (event) => {
      const button = event.target.closest("[data-codehub-project]");
      if (!button || button.dataset.codehubProject === selectedProjectId) return;
      selectedProjectId = button.dataset.codehubProject;
      selectedWorktreeId = null;
      runAction(() => loadProjects(selectedProjectId), "Projeto selecionado.");
    });
    $("codehubChanges")?.addEventListener("change", updateStageButton);
    $("codehubStageSelected")?.addEventListener("click", () => {
      const paths = [...document.querySelectorAll(".codehub-change-check:checked")].map((node) => node.value);
      if (!selectedProjectId || !paths.length) return;
      runAction(async () => {
        const result = await request("/v1/codehub/files/stage", {
          method: "POST", body: { project_id: selectedProjectId, paths, worktree_id: selectedWorktreeId }
        });
        await loadProject(selectedProjectId);
        return result;
      }, "Arquivos selecionados adicionados ao stage.");
    });
    $("codehubCommitForm")?.addEventListener("submit", (event) => {
      event.preventDefault();
      const message = $("codehubCommitMessage").value.trim();
      if (!selectedProjectId || !message) return;
      runAction(async () => {
        const result = await request("/v1/codehub/commits/create", {
          method: "POST", body: { project_id: selectedProjectId, message, worktree_id: selectedWorktreeId }
        });
        $("codehubCommitMessage").value = "";
        await loadProject(selectedProjectId);
        return result;
      }, "Commit criado. Hooks do repositório não foram executados.");
    });
    $("codehubWorktreeForm")?.addEventListener("submit", (event) => {
      event.preventDefault();
      const branchName = $("codehubBranchName").value.trim();
      if (!selectedProjectId || !branchName) return;
      runAction(async () => {
        const result = await request("/v1/codehub/worktrees/create", {
          method: "POST", body: { project_id: selectedProjectId, branch_name: branchName, base_worktree_id: selectedWorktreeId }
        });
        $("codehubBranchName").value = "";
        selectedWorktreeId = result.worktree_id;
        await loadProject(selectedProjectId, selectedWorktreeId);
        notice("Worktree criada em " + result.path, "success");
        return result;
      });
    });
    $("codehubCreateCheckpoint")?.addEventListener("click", () => {
      if (!selectedProjectId) return;
      runAction(async () => {
        const result = await request("/v1/codehub/checkpoints/create", {
          method: "POST", body: { project_id: selectedProjectId, worktree_id: selectedWorktreeId }
        });
        await loadProject(selectedProjectId);
        return result;
      }, "Checkpoint salvo e verificado.");
    });
    $("codehubCheckpoints")?.addEventListener("click", (event) => {
      const button = event.target.closest("[data-restore-checkpoint]");
      if (!button || !selectedProjectId) return;
      const checkpointId = button.dataset.restoreCheckpoint;
      if (!window.confirm("Recuperar este checkpoint em uma nova worktree? O checkout original não será alterado.")) return;
      runAction(async () => {
        const result = await request("/v1/codehub/checkpoints/restore", {
          method: "POST", body: { project_id: selectedProjectId, checkpoint_id: checkpointId }
        });
        selectedWorktreeId = result.worktree_id;
        await loadProject(selectedProjectId, selectedWorktreeId);
        notice("Checkpoint recuperado em " + result.path, "success");
        return result;
      });
    });
  }
  window.setupCodehubPage = setupCodehubPage;
})();
