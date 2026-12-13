(() => {
  "use strict";

  const API = "http://127.0.0.1:47653";
  const CLIENT_HEADER = "X-IAlocal-Client";
  const CLIENT_VALUE = "web-v1";
  const MINIMUM_AGENT_VERSION = "0.31.33";
  const $ = id => document.getElementById(id);
  const state = {
    busy: false,
    ready: false,
    agentVersion: "",
    teamSessions: [],
    artifactUrls: []
  };

  const errors = {
    origin_or_host_not_allowed: "A origem local não foi autorizada pelo Agent.",
    client_header_required: "Atualize a interface do IAlocal para a versão atual.",
    agent_unreachable: "Não foi possível acessar o IAlocal Agent local. Verifique se o serviço está ativo.",
    agent_api_missing: "O Agent local não oferece a API de conversa compartilhada necessária. Atualize o IAlocal Agent.",
    agent_storage_permission_denied: "O Agent não tem permissão para gravar o histórico. Verifique o proprietário e as permissões da pasta de dados.",
    agent_storage_permissions_unsupported: "O sistema de arquivos não preserva as permissões privadas necessárias aos dados dos agentes.",
    agent_storage_read_only: "O armazenamento configurado está montado somente para leitura.",
    agent_storage_full: "Não há espaço livre ou quota disponível para persistir as conversas.",
    agent_storage_path_unavailable: "O diretório configurado para os dados do IAlocal não está disponível.",
    agent_storage_io_failed: "O armazenamento apresentou um erro de leitura ou gravação.",
    agent_team_bootstrap_failed: "Não foi possível preparar a equipe interna.",
    agent_team_already_running: "Já existe uma execução da equipe em andamento.",
    agent_team_coordinator_missing: "O Coordenador interno não está disponível. Recarregue a página para reparar a equipe.",
    agent_team_specialists_missing: "Os especialistas internos não estão disponíveis. Recarregue a página para reparar a equipe.",
    agent_team_message_too_large: "A solicitação excede o tamanho aceito. Reduza o texto e tente novamente.",
    agent_team_no_specialist_completed: "Nenhum especialista concluiu sua parte. Verifique os modelos locais disponíveis.",
    agent_team_synthesis_failed: "Os especialistas produziram relatórios, mas a síntese final não foi concluída.",
    agent_team_execution_failed: "A execução colaborativa falhou. Consulte os registros do IAlocal Agent.",
    agent_team_sessions_read_failed: "Não foi possível carregar o histórico compartilhado.",
    ollama_unavailable: "O Ollama não está respondendo. Inicie o runtime local e tente novamente.",
    agent_ollama_model_unavailable: "Nenhum modelo Ollama pronto foi encontrado. Instale ou inicie um modelo local.",
    agent_model_not_available: "O modelo local escolhido internamente não está disponível.",
    agent_generation_timeout: "A geração local excedeu o tempo limite.",
    agent_generation_failed: "O executor local não conseguiu concluir a tarefa.",
    chat_context_budget_exceeded: "A solicitação excede a capacidade de contexto disponível. Reduza o conteúdo ou prepare um modelo com mais contexto."
  };

  function setNotice(message, kind = "") {
    const notice = $("agentsNotice");
    const target = $("agentsNoticeText");
    if (target) target.textContent = message;
    if (notice) notice.dataset.state = kind;
  }

  function errorMessage(code, fallback) {
    return errors[code] || fallback || code || "Falha na conversa compartilhada.";
  }

  function setBusy(value) {
    state.busy = Boolean(value);
    const button = $("agentTeamRunButton");
    if (button) {
      button.disabled = state.busy || !state.ready;
      button.innerHTML = state.busy
        ? '<span data-lucide="loader-circle" aria-hidden="true"></span>Equipe trabalhando…'
        : '<span data-lucide="send" aria-hidden="true"></span>Enviar para a equipe';
    }
    if (window.lucide && typeof window.lucide.createIcons === "function") {
      window.lucide.createIcons();
    }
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
      if (path === "/health" && response.status === 404) code = "agent_api_missing";
      const fallback = payload.detail || payload.message || ("O Agent respondeu HTTP " + response.status + ".");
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
      peer_review: "Revisão cruzada",
      final: "Síntese do Coordenador",
      final_fallback: "Consolidação de contingência",
      final_artifact: "Artefato + síntese"
    };
    return labels[stage] || "Mensagem da equipe";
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
    const policy = '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src \'unsafe-inline\'; style-src \'unsafe-inline\'; img-src data: blob:; font-src data:; media-src data: blob:; connect-src \'none\'; form-action \'none\'; frame-src \'none\'; object-src \'none\'; base-uri \'none\'">';
    const source = String(content || "");
    if (/<head\b[^>]*>/i.test(source)) {
      return source.replace(/<head\b[^>]*>/i, match => match + policy);
    }
    return policy + source;
  }

  function renderTeamArtifacts(artifacts) {
    revokeArtifactUrls();
    const section = $("agentTeamArtifacts");
    const target = $("agentTeamArtifactList");
    if (!section || !target) return;
    target.replaceChildren();
    const items = Array.isArray(artifacts) ? artifacts : [];
    const valid = items.filter(item => item && typeof item.content === "string" && item.content.length > 0);
    section.hidden = valid.length === 0;
    for (const artifact of valid) {
      const card = document.createElement("article");
      card.className = "agents-team-artifact-card";

      const heading = document.createElement("div");
      heading.className = "agents-team-artifact-heading";
      const title = document.createElement("strong");
      title.textContent = artifact.filename || "Artefato gerado";
      const validation = document.createElement("span");
      validation.className = "agents-team-artifact-validation";
      validation.textContent = "Validação estática: " + String(artifact.validation?.status || "não informada");
      heading.append(title, validation);

      const metadata = document.createElement("p");
      metadata.className = "agents-team-artifact-meta";
      metadata.textContent = [
        String(artifact.language || "arquivo"),
        Number.isFinite(Number(artifact.size_bytes)) ? Number(artifact.size_bytes) + " bytes" : "",
        artifact.sha256 ? "SHA-256 " + String(artifact.sha256).slice(0, 16) : "",
        artifact.source_agent || "Equipe"
      ].filter(Boolean).join(" · ");

      const actions = document.createElement("div");
      actions.className = "agents-team-artifact-actions";
      const download = document.createElement("a");
      download.className = "agents-team-artifact-download";
      download.textContent = "Baixar " + artifactFilename(artifact.filename);
      download.download = artifactFilename(artifact.filename);
      const blob = new Blob([artifact.content], { type: artifact.mime_type || "text/html;charset=utf-8" });
      const objectUrl = URL.createObjectURL(blob);
      state.artifactUrls.push(objectUrl);
      download.href = objectUrl;
      actions.append(download);

      const preview = document.createElement("iframe");
      preview.className = "agents-team-artifact-preview";
      preview.title = "Pré-visualização isolada de " + artifactFilename(artifact.filename);
      preview.setAttribute("sandbox", "allow-scripts");
      preview.setAttribute("referrerpolicy", "no-referrer");
      preview.setAttribute("loading", "lazy");
      preview.srcdoc = buildArtifactPreview(artifact.content);

      const sourceDetails = document.createElement("details");
      sourceDetails.className = "agents-team-artifact-source";
      const summary = document.createElement("summary");
      summary.textContent = "Ver código-fonte";
      const pre = document.createElement("pre");
      pre.textContent = artifact.content;
      sourceDetails.append(summary, pre);

      card.append(heading, metadata, actions, preview, sourceDetails);
      target.append(card);
    }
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
    renderTeamArtifacts(session.artifacts);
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
      "concorrência adaptativa: " + (parallel.effective || 1),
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
      empty.textContent = "As conversas compartilhadas concluídas aparecerão aqui.";
      list.append(empty);
      return;
    }
    for (const session of sessions) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "agents-team-history-item";
      button.dataset.teamSessionId = session.id || "";
      const heading = document.createElement("strong");
      heading.textContent = String(session.message || "Conversa da equipe").slice(0, 120);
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
          $("agentTeamStatus").textContent = "Sessão parcial recuperada do histórico compartilhado.";
          setNotice("Os relatórios concluídos e a revisão foram recuperados do histórico local.", "warn");
        }
      }
    } catch (error) {
      renderTeamHistory([]);
      setNotice(error.message || errorMessage("agent_team_sessions_read_failed"), "warn");
    }
  }

  async function openTeamSession(sessionId) {
    if (!sessionId || state.busy) return;
    try {
      const data = await request("/v1/agents/team/sessions/" + encodeURIComponent(sessionId));
      const session = data.session || {};
      renderTeamSession(session);
      setNotice(
        session.status === "partial"
          ? "Conversa anterior carregada com resultados parciais."
          : "Conversa compartilhada carregada do histórico local.",
        session.status === "partial" ? "warn" : "ok"
      );
    } catch (error) {
      setNotice(error.message || "Não foi possível abrir esta conversa.", "error");
    }
  }

  async function runTeam(event) {
    event.preventDefault();
    if (state.busy || !state.ready) return;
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
      const data = await request("/v1/agents/team/run", {
        method: "POST",
        body: JSON.stringify({ message })
      });
      const session = data.session || {};
      renderTeamSession(session);
      const usedFallback = session.finalization_mode === "fallback_reports";
      if (status) status.textContent = usedFallback
        ? "Síntese do Coordenador indisponível · resultados e relatórios dos especialistas preservados."
        : (session.status === "partial"
          ? "Concluída com falhas parciais · consulte a revisão e os especialistas."
          : "Equipe concluída · relatórios, revisão e síntese persistidos.");
      $("agentTeamTask").value = "";
      await loadTeamHistory();
      const containsArtifact = session.finalization_mode === "coordinator_model_with_artifact";
      setNotice(
        usedFallback
          ? "O Coordenador não concluiu a síntese. Os relatórios dos especialistas foram preservados."
          : (containsArtifact
            ? "Conversa concluída. A síntese e o artefato completo do Engenheiro foram preservados."
            : (session.status === "partial"
              ? "A equipe concluiu parcialmente. Consulte a revisão e as falhas registradas."
              : "Conversa compartilhada concluída e salva no histórico local.")),
        usedFallback || session.status === "partial" ? "warn" : "ok"
      );
    } catch (error) {
      if (status) status.textContent = "A execução encontrou uma falha. Verificando resultados parciais salvos…";
      if (output) output.textContent = error.message || "Falha na execução da equipe.";
      await loadTeamHistory({ openLatest: true });
      if (state.teamSessions[0]?.status !== "partial") {
        setNotice(error.message || errorMessage("agent_team_execution_failed"), "error");
      }
    } finally {
      setBusy(false);
    }
  }

  async function initialize() {
    const heading = $("pageHeading");
    if (heading) heading.textContent = "Conversa compartilhada";
    const description = $("pageDescription");
    if (description) description.textContent = "Envie uma solicitação; a equipe organiza o trabalho, compartilha relatórios, faz revisão cruzada e consolida a resposta.";
    const eyebrow = $("pageEyebrow");
    if (eyebrow) eyebrow.textContent = "COLABORAÇÃO / AGENTES LOCAIS";
    document.title = "IAlocal — Conversa compartilhada";

    const form = $("agentTeamRunForm");
    if (!form) return;
    form.addEventListener("submit", runTeam);
    $("agentTeamHistory").addEventListener("click", event => {
      const item = event.target.closest("button[data-team-session-id]");
      if (item) void openTeamSession(item.dataset.teamSessionId);
    });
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
      setNotice("Conexão confirmada · preparando a equipe interna…");
      const bootstrap = await request("/v1/agents/team/bootstrap", {
        method: "POST",
        body: JSON.stringify({})
      });
      const models = await request("/v1/chat/models");
      const readyModels = Array.isArray(models.models)
        ? models.models.filter(item => item && item.ready === true && item.backend !== "llama.cpp")
        : [];
      if (!models.online || !readyModels.length) {
        $("agentTeamAvailability").textContent = "Equipe preparada. Inicie ou instale um modelo no Ollama para conversar.";
        $("agentTeamStatus").textContent = "Aguardando um modelo local pronto.";
        setNotice("Papéis internos prontos. Nenhum modelo Ollama está pronto para inferência.", "warn");
      } else {
        state.ready = true;
        $("agentTeamAvailability").textContent = "Equipe pronta · concorrência adaptativa conforme CPU, RAM e VRAM.";
        $("agentTeamStatus").textContent = "A equipe está pronta para receber sua solicitação.";
        const removed = Number(bootstrap.removed_legacy_count) || 0;
        const cleanup = removed ? " " + removed + " perfil(is) legado(s) removido(s)." : "";
        setNotice("Conversa compartilhada pronta · cinco papéis internos sincronizados." + cleanup, "ok");
        await loadTeamHistory({ openLatest: true });
      }
      setBusy(false);
    } catch (error) {
      state.ready = false;
      $("agentTeamAvailability").textContent = "A equipe ainda não está disponível.";
      $("agentTeamStatus").textContent = "Não foi possível preparar a conversa compartilhada.";
      setNotice(error.message || errorMessage(error.code, "Não foi possível preparar os agentes locais."), "error");
      setBusy(false);
    }
  }

  window.IAlocalAgents = { initialize };
})();
