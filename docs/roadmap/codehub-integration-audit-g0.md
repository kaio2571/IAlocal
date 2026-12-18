# CodeHub — G0: auditoria de baseline e contratos

**Fase:** CODEHUB-MODEL-ORCHESTRATION  
**Gate:** G0 — contratos e baseline  
**Estado:** **PASS — auditoria estática do baseline concluída para o fluxo Agent/Chat/CodeHub.**  
**Baseline auditado:** `main` em `a991b02a17423c31123d19f8af89ec270e14de30`  
**PR de especificação:** #362 (a fase documentada foi usada como entrada desta implementação).  
**Escopo:** runtime Python do Agent, execução de agentes, ciclo do Chat, CodeHub, Broker, HTTP local, persistência e workflows.

## 1. Resultado executivo

O IALocal já contém um protocolo interno de ações JSON em `AgentWorkspace.run_agent()`, mas esse protocolo não está integrado ao Chat comum e seu conjunto de ferramentas é intencionalmente pequeno. O Broker CodeHub é uma fronteira de autorização independente, porém não é chamado pelo catálogo de ferramentas do modelo. A rota HTTP de execução aceita somente um grant preexistente; não há emissão de grant por HTTP.

A sessão CodeHub atual é temporária, mantida em memória e vinculada ao Origin do navegador. Ela protege as rotas locais contra chamadas sem sessão/origem correspondente, mas **não é, por si só, uma identidade autenticada de aprovação humana nem uma assinatura de decisão**. Por isso, o callback `approval_verifier` de G1 precisa de uma autoridade host separada.

Esta auditoria é estática, vinculada ao SHA acima. Ela não equivale a pentest, validação física no Zyphon ou demonstração de tool calling em um modelo local.

## 2. Mapa de componentes e consumidores

| Componente | Responsabilidade observada | Consumidor/entrada |
|---|---|---|
| `agent/ialocal_agent.py` — `ollama_chat()` | Chamadas locais a Ollama; aceita `format_schema` e `options`; fluxo de streaming é encaminhado por callback. | Chat e Agent Runtime. |
| `agent/ialocal_agent.py` — `POST /v1/chat/stream` | Roteia inferência normal para Ollama, llama.cpp ou RustingStrata; encaminha texto/stream e conclui resposta. | Chat web. |
| `agent/agents_runtime.py` — `AgentWorkspace.run_agent()` | Monta contexto, pede JSON de ação, interpreta `action=tool`, chama handler local e devolve resultado ao modelo. | `run_team()` e tarefas do workspace de agentes. |
| `agent/agents_runtime.py` — `SAFE_TOOLS` | Allowlist atual: `system_status`, `model_inventory`, `memory_search`, `remember`. | Validação do perfil e do despacho em `run_agent()`. |
| `agent/ialocal_agent.py` — `POST /v1/agents/team/run` | Monta handlers de hardware/inventário e chama `AgentWorkspace.run_team()` com `ollama_chat`. | Página de Agentes/equipe, não o Chat comum. |
| `agent/codehub.py` | Registro de checkout, criação de repositório, branches/worktrees, status, stage, commits e checkpoints. | Rotas locais e Broker. |
| `agent/codehub_broker.py` | Catálogo versionado, Task anchor, Execution Grant, validação de escopo/HEAD, orçamento, execução e eventos de auditoria. | Somente callers host confiáveis. |
| `agent/ialocal_agent.py` — `/v1/codehub/*` | Rotas locais fixas, com cabeçalho de cliente, Origin e sessão temporária. | UI CodeHub e host local. |

## 3. Descoberta do fluxo de geração

### 3.1 Chat comum

O Chat comum usa o handler `/v1/chat/stream`. O caminho seleciona o backend e chama diretamente `ollama_chat()`, `LlamaCppRuntimeManager.chat_completion()` ou `rustingstrata_runtime.chat_completion()`. O resultado é emitido ao navegador como resposta/conclusão. **Esse caminho não cria uma Task CodeHub, não descobre manifests e não despacha resultados de ferramentas para uma segunda chamada do modelo.**

O adaptador Ollama aceita `format_schema`, o que permite saída JSON estruturada, mas o Chat comum ainda não usa esse formato como protocolo de ferramentas. RustingStrata rejeita `format_schema`/opções no adaptador atual. O relatório do llama.cpp declara suporte a chamadas estruturadas como UNKNOWN; portanto nenhum backend deve ser considerado compatível sem Capability Report e teste.

### 3.2 Agent Runtime

`AgentWorkspace.run_agent()` implementa um ciclo próprio:
1. carrega o perfil e resolve um modelo Ollama pronto;
2. calcula o conjunto `tools = list(profile["tools"])`;
3. constrói o prompt com as ferramentas selecionadas;
4. chama `generate(..., format_schema=schema)`;
5. interpreta a ação JSON `tool`;
6. exige que o nome esteja tanto em `profile["tools"]` quanto em `SAFE_TOOLS`;
7. valida o limite `MAX_TOOL_CALLS`;
8. executa memória internamente ou invoca um callable em `tool_handlers`;
9. adiciona o resultado ao contexto como dado e chama o modelo novamente.

O runtime tem uma base real de loop de ferramentas, mas não conhece projeto CodeHub, worktree, snapshot ou Execution Grant. Os handlers CodeHub ainda não são fornecidos.

### 3.3 Chamador de equipe

A rota `POST /v1/agents/team/run` configura somente handlers para `system_status` e `model_inventory` e passa-os a `run_team()`. O conjunto de ferramentas permitido continua sendo filtrado pela allowlist `SAFE_TOOLS` no Agent Runtime.

### 3.4 Broker CodeHub

O catálogo atual contém operações de status/leitura/diff/escrita/stage/commit. O Broker valida grant, task, projeto, worktree, branch, HEAD, TTL, budgets, idempotência, pré-condições e risco mutável. Mutações exigem o callback `approval_verifier`; a ausência do callback bloqueia grants mutáveis. A revisão de código confirmou que nenhum adaptador de aprovação de produção é configurado em `main`.

A rota `POST /v1/codehub/broker/execute` instancia o Broker e encaminha um token já emitido. Não existe endpoint HTTP de emissão de grants. O transporte não conecta o Chat ao Broker.

## 4. Sessão, identidade e aprovação

- O token CodeHub é aleatório, temporário e armazenado em memória no Agent.
- A sessão registra Origin e validade; o handler confere esses atributos junto ao cabeçalho de cliente.
- A sessão não registra um principal autenticado persistente, decisão explícita nem recibo assinado.
- O contrato Agent Platform v0.2.0 permanece marcado como proposta para revisão/validador experimental; não deve ser tratado como política de produção automaticamente ativada.
- A autoridade de G1 deve ser independente do modelo e do browser: a solicitação pendente é criada por código host; a decisão exige uma sessão local válida; o recibo é assinado e persistido no host; o Broker o verifica por callback e mantém sua própria proteção contra replay/uso duplicado.

Limite de confiança: processos não confiáveis sob a mesma conta Unix que controla o serviço local estão fora da garantia de isolamento atual. A chave local precisa de permissões privadas e integridade verificável; isso não deve ser descrito como proteção contra administrador/root ou contra um processo malicioso com a mesma identidade do Agent.

## 5. Persistência, schemas e testes

| Área | Artefato | Estado do baseline |
|---|---|---|
| CodeHub | SQLite `Agents/ialocal-agent/state/codehub/codehub.sqlite3` | Projeto, worktree, events e estado Git. |
| Broker | Schema próprio em CodeHub SQLite | Grants, leases, invocations, approvals consumidas. |
| Sessões HTTP CodeHub | `_CODEHUB_SESSIONS` em memória | TTL e Origin; não duráveis após restart. |
| Perfil de agente | JSON em registry/instances | Campo `tools` limitado por `SAFE_TOOLS`. |
| Testes Broker | `agent/tests/test_codehub_broker.py` | Repositório Git/worktree real, scopes, approval fail-closed, concorrência e replay. |
| Testes HTTP | `agent/tests/test_agent.py` | Sessão, rotas, payload allowlist e execução read-only por grant. |
| Testes Agent Runtime | `agent/tests/test_agents_runtime.py` | Protocolo JSON, perfis, handlers, budgets e ciclo de ferramentas. |
| CI | `.github/workflows/agent-tests.yml` | Python 3.10/3.12, manifesto, Broker tests, suíte Agent, Node contracts e benchmarks. |
| CI complementar | `.github/workflows/native-launcher.yml`, `avatar-integration.yml` | Launcher Rust/Arch e contrato de avatar, respectivamente. |

## 6. Mapa de impacto para os gates seguintes

| Gate | Componentes alvo | Pré-condição |
|---|---|---|
| G1 — autoridade | Novo `codehub_approval.py`; sessão CodeHub; callback Broker; endpoints de pending/decision. | G0 PASS. |
| G2 — manifests/adaptador | `codehub_broker.py`, `agents_runtime.py`, `ialocal_agent.py`, validação de capacidades e perfis. | G1 para qualquer tool mutável; read-only pode ser testado separado. |
| G3 — loop de ferramentas | Chat streaming, Ollama JSON schema/tool calling, parsing estrito, feedback, budgets, cancelamento. | G2 e Capability Report por backend. |
| G4 — Task/worktree | Criação de Task, resolução de projeto, worktree, snapshot e ContextBundle; persistência/reconciliação. | G1–G3. |
| G5 — mutação/recuperação | write/stage/checkpoint/commit, diff/preview, grant/revogação, crash/retry/idempotência. | G1 e G4. |
| G6 — runner/verificação | Perfis de teste predefinidos, isolamento real, Evidence Authority/AIVP e verificador independente. | Sandbox/identity gates do IA Roadmap. |
| G7 — UI | Aprovação, plano, diff, progresso, cancelamento, resultado e evidências. | Contratos do fluxo G1–G6. |
| G8 — benchmark | Corpus de tarefas, ablação por modelo/backend, segurança, regressões, performance e recuperação. | Fluxo integrado G1–G7. |

## 7. Critérios de saída G0

- [x] Baseline e SHA identificados.
- [x] Chat comum separado do Agent Runtime.
- [x] Allowlist e protocolo JSON atual identificados.
- [x] Chamadores/handlers atuais do Agent Runtime identificados.
- [x] Broker, rotas, sessão e callback de aprovação mapeados.
- [x] Storage, schemas, testes e workflows identificados.
- [x] Dependências sequenciais entre G0–G8 registradas.

**Conclusão G0:** PASS para auditoria estática e mapa de impacto desta linha de integração. G0 não significa que o CodeHub está conectado ao modelo, nem aprova execução/segurança do sistema inteiro.

## 8. Limitações desta auditoria

- Não foi executado o Agent em hardware físico nesta fase de auditoria.
- Não foi realizado pentest nem fuzzing.
- Compatibilidade de tool calling nativo em llama.cpp e RustingStrata continua UNKNOWN/unsupported até prova.
- Os contratos IA Roadmap/AIVP e Agent Platform v0.2.0 são referências/especificações; protótipos não foram promovidos automaticamente a produção.
- CI verde comprova apenas jobs executados no SHA testado, nunca sandbox ou segurança integral.
