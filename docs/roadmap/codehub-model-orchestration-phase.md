# Fase — Orquestração de desenvolvimento com CodeHub pelo modelo

**ID:** `CODEHUB-MODEL-ORCHESTRATION`  
**Revisão:** `0.1.0`  
**Estado:** **EM IMPLEMENTAÇÃO — G0 auditado; G1 parcialmente integrado; G2–G8 ainda não iniciados.**  
**Repositório:** IAlocal  
**Baseline:** `main` em `a991b02a17423c31123d19f8af89ec270e14de30`  
**Pré-requisitos já incorporados:** PR #360 (integridade, reservas e grants do Broker) e PR #361 (criação de repositório local e transporte HTTP de execução).

## 1. Objetivo

Permitir que uma solicitação feita no Chat do IAlocal seja convertida em uma tarefa de engenharia rastreável e que o modelo, por meio de um orquestrador confiável, consiga:

1. identificar quando a solicitação exige operações em um repositório;
2. selecionar ou criar um projeto CodeHub dentro de uma raiz local autorizada;
3. planejar alterações vinculadas a requisitos e critérios de aceitação;
4. trabalhar em uma branch/worktree isolada da checkout principal;
5. consultar arquivos, estado Git e diffs;
6. propor e aplicar alterações dentro de grants delimitados;
7. receber os resultados reais das ferramentas e continuar o ciclo de raciocínio;
8. validar as alterações por mecanismos independentes;
9. criar commits somente quando as condições de autorização e verificação estiverem satisfeitas;
10. preservar evidências, checkpoints, histórico de execução e capacidade de recuperação.

O resultado esperado não é apenas o modelo produzir blocos de código. É o IALocal executar um ciclo controlado de desenvolvimento: **planejar → consultar → propor → autorizar → modificar → verificar → corrigir → entregar**.

A fase conecta o modelo ao CodeHub. Ela não transforma o modelo em autoridade de segurança, executor de shell ou verificador independente.

## 2. Estado atual confirmado e lacunas

### 2.1 Componentes já existentes

| Componente | Estado confirmado |
|---|---|
| Serviço Git local `agent/codehub.py` | Implementado |
| Registro de checkout existente | Implementado |
| Criação de repositório Git do zero | Implementada por `Codehub.create_repository()` |
| Branch/worktree de desenvolvimento | Implementada pelo serviço |
| Checkpoints e recuperação em nova worktree | Implementados |
| Broker com catálogo, grants, auditoria e limites | Implementado |
| Escrita com pré-condições SHA-256 e lock entre processos cooperativos | Implementada |
| Reserva transacional de bytes e limite de concorrência | Implementados |
| Validação de recibos de aprovação por callback confiável | Contrato implementado no Broker |
| Endpoint local de criação | `POST /v1/codehub/projects/create` |
| Transporte HTTP de execução | `POST /v1/codehub/broker/execute`, para grant já emitido |
| Registro do Broker como ferramenta do modelo | **Não implementado** |
| Orquestração de tool calls dentro do ciclo de geração do Chat | **Não implementada** |
| Emissor/verificador de aprovação de produção no Agent Runtime | **Não configurado** |
| Runner isolado para testes de código de repositório | **Não comprovado como sandbox de produção** |

### 2.2 Limites que não podem ser mascarados

- O Broker continua fora de `SAFE_TOOLS`; as operações existentes não estão disponíveis ao modelo.
- O endpoint HTTP de execução não emite grants, não amplia capabilities e não constitui, isoladamente, uma integração do Chat.
- O callback `approval_verifier` existe como fronteira de confiança, mas o runtime ainda não injeta uma autoridade de aprovação de produção. Grants mutáveis devem continuar falhando em modo fechado enquanto isso não for resolvido.
- O catálogo atual não inclui criação de projeto, criação de worktree, execução de testes, exclusão, push, abertura de PR ou merge como ferramentas do Broker.
- A existência de `execute_local_code` ou de uma rota de execução local não prova isolamento adequado para executar conteúdo arbitrário de um repositório.
- Suporte a tool calling, saída JSON estruturada, streaming e cancelamento varia conforme o modelo/backend. A compatibilidade precisa ser detectada e testada; não deve ser inferida pelo nome do modelo.

## 2.3 Estado da integração dos gates — 17/12/2026

| Gate | Estado | Evidência / limite |
|---|---|---|
| **G0 — contratos e baseline** | **PASS — auditoria estática** | Mapa de Chat, Agent Runtime, `SAFE_TOOLS`, handlers, CodeHub, Broker, sessão HTTP, persistência, testes e CI em [codehub-integration-audit-g0.md](codehub-integration-audit-g0.md). Não é pentest nem validação física. |
| **G1 — autoridade confiável** | **IN_PROGRESS** | Implementado módulo de autoridade local com chave HMAC privada, ledger append-only, decisão única, expiração limitada, escopo exato e verificação conectada ao Broker HTTP. Sessão/Origin deriva principal de UID Unix + origem; não é provedor independente de identidade e não protege contra processo malicioso sob o mesmo UID nem XSS na origem confiável. O orquestrador ainda não cria requests de aprovação em produção. |
| **G2 — Tool Adapter e manifests** | **IN_PROGRESS — read-only adapter** | `agent/codehub_tool_adapter.py` traduz os quatro manifests read-only do Broker para schemas provider-neutral/Ollama, recusa manifests mutáveis e resolve nomes do provedor de volta aos IDs do Broker. O adaptador é chamado pelo Host, não está registrado em `SAFE_TOOLS`. |
| **G3 — ciclo de tool calling** | **IN_PROGRESS — Ollama não-streaming, escopo CodeHub** | `ollama_chat()` aceita schemas `tools`, valida `message.tool_calls` e histórico `assistant`/`tool`; `run_codehub_model_inspection()` executa até quatro chamadas read-only, devolve resultados ao modelo e aguarda resposta final. Sem streaming de tools; RustingStrata e llama.cpp continuam sem suporte confirmado. O Chat comum ainda não despacha ferramentas automaticamente. |
| **G4 — Task/Workspace Orchestration** | **IN_PROGRESS — inspeção explícita** | A página CodeHub exige projeto, worktree de desenvolvimento limpa, modelo Ollama instalado e prompt explícito. O Host cria Task vinculada ao project/worktree/HEAD, emite grant read-only de até quatro chamadas, limita resultados e encerra a Task revogando o grant. Ainda não há resolução automática de intenção no Chat, persistência/retomada de ContextBundle nem DAG de tarefas. |
| **G5 — mutação e recuperação** | **NOT_STARTED** | O Broker mantém as proteções atuais, mas o modelo ainda não opera mutações. |
| **G6 — Runner e verificação independente** | **BLOCKED BY SANDBOX GATE** | Não habilitar execução de código de repositório até Runner, isolamento e evidência/AIVP serem validados. |
| **G7 — UI e observabilidade** | **IN_PROGRESS — aprovação + inspeção read-only** | Página CodeHub apresenta pedidos de aprovação com escopo completo e confirmação; também permite escolher modelo Ollama, selecionar worktree de desenvolvimento e pedir inspeção read-only, mostrando Task, branch, HEAD e chamadas. Ainda não há planejamento visual, preview de patch, mutação ou retomada de tarefas. |
| **G8 — benchmark e promoção** | **NOT_STARTED** | Ainda sem corpus de tarefas CodeHub ponta a ponta nem critérios medidos de promoção. |

A autoridade local introduzida nesta linha é uma primeira fronteira verificável de aprovação para a sessão do Agent. Ela não deve ser descrita como autenticação forte de conta, proteção contra código malicioso executado sob o mesmo UID ou defesa contra comprometimento da origem web. A chave HMAC fica protegida por permissões locais; um processo com a mesma identidade Unix pode, em princípio, acessar os dados sob essa identidade. O G1 só poderá ser promovido após revisar a identidade/principal, completar o fluxo host-orquestrador de emissão e apresentar testes adversariais específicos.

## 2.4 Primeiro fluxo funcional integrado — inspeção read-only

O primeiro caminho modelo→CodeHub está implementado como uma ação explícita da página CodeHub, não como tool dispatch do Chat comum:

1. A UI consulta modelos locais prontos do Ollama em `GET /v1/codehub/agent/models`.
2. O operador seleciona um projeto e uma worktree CodeHub cujo `purpose` seja `development`; checkout original e worktrees de recuperação não habilitam a ação.
3. `POST /v1/codehub/agent/inspect` recebe somente `project_id`, `worktree_id`, `model` e `prompt`, com sessão local válida e schema estrito.
4. O Host verifica que o modelo está instalado, consulta o snapshot real da worktree e cria um Task somente se ela estiver limpa e em branch de desenvolvimento.
5. O Host emite um grant limitado aos quatro IDs read-only do Broker, com TTL de dez minutos, quatro chamadas e orçamento de quatro MiB.
6. O Ollama recebe os manifests como tools. O Host valida as chamadas contra o adaptador, executa-as no Broker, devolve cada resultado como mensagem `role=tool` e continua a geração até resposta final ou limite.
7. Cada resultado é limitado antes de retornar ao contexto; leitura de arquivo fica limitada a 16 KiB e diff retornado ao modelo a 16 KiB, com hashes de origem/retorno e marcação explícita de truncamento.
8. Ao concluir, o Host fecha a Task e revoga grant. Em falha, tenta fechar a Task como cancelada. Nenhum token de grant entra no browser, no prompt ou na resposta final.

**Limites atuais:** esta fatia prova apenas o caminho de inspeção com Ollama em chamadas não-streaming. Não autoriza alteração de arquivos, stage, commits, shell, execução de testes, push ou PR. Tool calling do Chat geral ainda não está conectado; a UI CodeHub é o ponto de entrada explícito. Capacidade equivalente em llama.cpp, RustingStrata e outros backends permanece UNKNOWN/NOT_SUPPORTED até teste específico.

## 3. Arquitetura-alvo e fronteiras

### 3.1 Fluxo lógico

```text
Usuário
  │ solicitação de desenvolvimento
  ▼
Chat / Agent Runtime
  │
  ▼
Intent Router + Task Orchestrator
  ├── resolve projeto ou solicita criação
  ├── cria Task e critérios de aceitação
  ├── seleciona contexto do snapshot
  └── constrói Tool Context limitado
  │
  ▼
Model Adapter
  ├── consulta capacidades reais do backend
  ├── envia apenas ferramentas autorizadas para a tarefa
  └── interpreta tool calls estruturadas
  │
  ▼
Policy / Grant Authority (código confiável)
  ├── autentica principal e emissor
  ├── verifica decisão humana quando exigida
  ├── limita projeto, task, worktree, HEAD e tool IDs
  └── emite grant curto e de uso delimitado
  │
  ▼
CodeHub Tool Adapter
  │ chamada server-side; token fora do contexto do modelo
  ▼
CodeHubToolBroker
  ├── valida grant, capabilities, orçamento e idempotência
  ├── aplica política de caminhos e workspace
  ├── executa operação fixa
  └── grava recibo/evento de execução
  │
  ▼
Resultado verificado como dado não confiável
  │
  ├── feedback ao modelo para próxima etapa
  └── evidências para AIVP / Completion Gate
```

### 3.2 Regra de chamada interna

O caminho preferencial do Chat para o Broker é uma chamada interna server-side dentro do processo confiável do Agent Runtime, por meio de um adaptador tipado. O modelo nunca recebe o grant token.

O endpoint `/v1/codehub/broker/execute` é um transporte local para callers confiáveis que já possuam um grant válido. A próxima fase não deve encaminhar o grant token pelo prompt, por estado do navegador, IndexedDB, localStorage, URL ou mensagens visíveis ao modelo. A UI pode solicitar uma operação e mostrar progresso, mas não emite grants nem decide permissões.

Caso uma chamada HTTP interna seja necessária, ela deve permanecer em loopback, autenticar o caller, manter o token somente em memória e não registrar o corpo sensível da requisição. Não criar endpoint genérico de shell, execução arbitrária ou emissão de grant para o browser.

### 3.3 Separação de autoridade

| Elemento | Responsabilidade | Não pode fazer |
|---|---|---|
| Modelo | Entender objetivo, propor plano e escolher entre ferramentas apresentadas | Autenticar usuário, emitir/aprovar grant ou validar a própria entrega |
| Intent Router | Reconhecer intenção de engenharia e resolver o contexto inicial | Conceder acesso por inferência textual |
| Task Orchestrator | Criar tarefa, dependências, critérios e ciclo de chamadas | Ignorar limites ou forjar evidências |
| Model Adapter | Descobrir capacidades e converter chamadas estruturadas | Tratar texto livre como execução autorizada |
| Grant Authority | Autenticar emissor, validar decisão e emitir grant limitado | Confiar em `approval_ref` arbitrário ou em saída do modelo |
| Tool Manifest | Definir schema, efeitos, capabilities, risco e limites | Conceder permissão por existir no catálogo |
| Broker | Revalidar grant, estado, escopo, HEAD, orçamento e pré-condições | Executar comando arbitrário enviado pelo modelo |
| Runner/verificador independente | Executar perfis de teste autorizados e emitir evidência verificável | Aceitar autodeclaração do executor como prova |
| UI | Solicitar ações humanas, apresentar diffs, aprovações e estado | Guardar grant bearer ou substituir controles server-side |

## 4. Escopo funcional da fase

### 4.1 Resolução do projeto

O orquestrador deve distinguir três casos:

1. **Projeto já registrado:** selecionar por identificador explícito ou por correspondência inequívoca confirmada com o usuário.
2. **Checkout Git existente ainda não registrado:** apresentar/solicitar seleção explícita da raiz e então registrar pelo serviço CodeHub.
3. **Novo projeto:** chamar o fluxo de criação dentro de uma raiz autorizada, com nome validado, branch inicial e commit inicial.

O modelo não escolhe caminhos absolutos arbitrários. As raízes permitidas devem vir da configuração do usuário/host e da política local. Se não houver uma raiz configurada ou a escolha for ambígua, solicitar a seleção humana antes de criar o diretório.

A criação de um projeto deverá ser representada como operação explícita e auditável no catálogo/host adapter. O wrapper não deve aceitar `parent_path` irrestrito do modelo. O serviço existente `Codehub.create_repository()` continua sendo a implementação de domínio responsável pela criação real.

### 4.2 Contexto e planejamento da tarefa

Cada solicitação de desenvolvimento deve criar ou retomar um `Task` com, no mínimo:

- `task_id`, `project_id`, `repository_id` e `worktree_id`;
- objetivo original e resumo normalizado;
- requisitos, critérios de aceitação e evidências esperadas;
- branch, `base_commit`, `current_head` e snapshot;
- grafo de dependências e operações previstas;
- ferramentas/capabilities solicitadas e concedidas;
- limites de chamadas, bytes, duração e concorrência;
- estado, timestamps, motivo de bloqueio e referências de recuperação.

O contexto enviado ao modelo deve ser seletivo: identidade do projeto, estado Git, manifesto relevante, arquivos explicitamente lidos, hashes/snapshot, diffs e decisões necessárias. Não inserir o repositório inteiro por padrão e não tratar memória histórica como estado atual.

Estados recomendados, compatíveis com o ciclo de tarefa da plataforma:

`RECEIVED → CLASSIFIED → CONTEXT_READY → PLANNED → READY → RUNNING → VERIFYING → ACCEPTED`

Estados de saída/controle adicionais devem incluir `BLOCKED`, `FAILED` e `CANCELLED`, com motivo, evento e possibilidade de retomada segura quando aplicável.

### 4.3 Worktree e isolamento por tarefa

- Cada tarefa mutável deve operar em worktree gerenciada pelo CodeHub e branch de desenvolvimento própria.
- O checkout original não é o workspace de escrita do agente.
- `main` e `master` permanecem protegidas contra commits diretos.
- O grant deve ficar vinculado ao projeto, tarefa, worktree, branch e HEAD esperado.
- Alteração externa do HEAD, troca de branch, divergência de snapshot ou perda de identidade do workspace invalida/revoga a execução e exige replanejamento.
- Antes de uma sequência mutável deve existir checkpoint identificável e recuperável.
- Duas tarefas não podem escrever no mesmo workspace sem serialização explícita e política de concorrência.

### 4.4 Catálogo de ferramentas do modelo

O catálogo deve ser versionado e derivado dos manifests do Broker. A camada de apresentação ao modelo pode traduzir o contrato para function calling ou formato estruturado suportado pelo backend, mas não deve inventar schemas diferentes.

| Tool ID proposta | Objetivo | Risco |
|---|---|---|
| `codehub.project.list` | Enumerar projetos visíveis à tarefa/usuário | read |
| `codehub.project.create` | Criar projeto sob raiz autorizada | mutate |
| `codehub.project_status` | Consultar estado Git e identidade do workspace | read |
| `codehub.worktree.create` | Abrir branch/worktree isolada para a tarefa | mutate |
| `codehub.list_files` | Listar diretório limitado | read |
| `codehub.read_file` | Ler arquivo UTF-8 com limites | read |
| `codehub.get_diff` | Obter diff staged/unstaged limitado | read |
| `codehub.write_file` | Criar/substituir arquivo com precondição explícita | mutate |
| `codehub.stage_paths` | Stage somente de caminhos selecionados | mutate |
| `codehub.checkpoint.create` | Registrar estado recuperável | mutate |
| `codehub.checkpoint.restore` | Materializar recuperação em nova worktree | mutate |
| `codehub.create_commit` | Commit apenas do índice staged após gates | mutate |

As operações de criação de projeto, worktree e checkpoint já possuem lógica de serviço/rotas locais, mas ainda não são tools do Broker. Seus IDs e manifests propostos precisam ser definidos e validados antes de aparecerem ao modelo. `codehub.project_status`, `codehub.list_files`, `codehub.read_file`, `codehub.get_diff`, `codehub.write_file`, `codehub.stage_paths` e `codehub.create_commit` correspondem aos IDs do catálogo atual do Broker. A tabela é o catálogo-alvo da fase, não uma declaração de que todas já estão disponíveis ao modelo.

**Fora do catálogo inicial:** shell genérico, argv arbitrário, execução de scripts livres, exclusão de arquivos, remoção de repositório/branch, push remoto, criação de PR remota, aprovação de review, merge e operações administrativas. Cada capacidade futura exige uma fase/ADR e uma revisão de risco própria.

### 4.5 Negociação de capacidades por modelo/backend

Antes de oferecer tools ao modelo, o adapter deve produzir um Capability Report versionado contendo:

- backend e versão efetivamente utilizados;
- modelo/identificador/revisão selecionados;
- suporte observado a tool calling nativo;
- suporte observado a JSON/schema constrained output;
- limites de tamanho de ferramenta/argumentos/resposta, quando conhecidos;
- comportamento de streaming/cancelamento;
- método e evidência do teste de capacidade;
- campos desconhecidos explicitamente marcados como `UNKNOWN`.

Política de compatibilidade:

1. **Tool calling nativo validado:** mapear manifests para a interface de ferramentas desse backend.
2. **Saída estruturada restrita validada:** permitir um envelope JSON de ação versionado, validado por schema estrito e com apenas um `tool_id` do catálogo.
3. **Nenhum mecanismo estruturado validado:** manter o modelo em modo de planejamento/explicação; não inferir execução a partir de texto livre, nomes de ferramentas citados ou blocos de código.

Não presumir compatibilidade uniforme entre Ollama, llama.cpp, RustingStrata ou famílias Qwen. Um Capability Report ausente, expirado ou incompatível impede a exposição das ferramentas mutáveis.

### 4.6 Ciclo de tool calling e feedback

O ciclo server-side deve:

1. construir o prompt/contexto da tarefa e anexar somente manifests autorizados;
2. solicitar uma resposta ao modelo;
3. distinguir resposta final de uma chamada estruturada;
4. validar nome, versão do manifest e argumentos contra schema estrito;
5. passar o pedido ao Policy/Grant Authority;
6. executar exatamente uma operação autorizada pelo Broker;
7. validar formato, tamanho e proveniência da resposta da ferramenta;
8. registrar evento/recibo e devolver o resultado ao modelo como dado não confiável;
9. continuar a geração enquanto houver orçamento, tarefa ativa e progresso verificável;
10. encerrar com resumo e evidências quando o modelo produzir resposta final ou quando um gate bloquear a tarefa.

Controles obrigatórios:

- limite configurável de tool calls por rodada/tarefa, bytes, duração e concorrência;
- timeout, cancelamento cooperativo e revogação;
- idempotency key para operações mutáveis;
- retry somente para erros transitórios identificados e com condição alterada;
- falha de autorização, schema, snapshot ou pré-condição não pode ser repetida como tentativa cega;
- detecção de loop/no-progress e exigência de nova hipótese após falhas idênticas;
- resultados parciais e erros retornados ao modelo devem preservar status e código estáveis;
- não declarar sucesso quando a ferramenta retornou apenas aceitação/enfileiramento.

## 5. Autoridade de aprovação e Execution Grants

Esta seção é um gate bloqueador para qualquer mutação acionada pelo modelo.

### 5.1 Adaptador de aprovação de produção

Implementar no Host um `approval_verifier` real que:

- autentique a identidade do usuário/emissor por um mecanismo confiável do Agent;
- valide uma decisão humana explícita, sua assinatura/proveniência e validade temporal;
- associe a decisão a principal, tarefa, projeto, worktree, branch, HEAD/snapshot, ferramentas e efeitos aprovados;
- rejeite replay, receipt expirado, identidade divergente, tool IDs adicionais e snapshot alterado;
- registre auditoria append-only e use receipt de uso único;
- retorne falha fechada para qualquer estado incompleto ou desconhecido.

A UI apenas apresenta o pedido e coleta a decisão humana; o Host valida e registra. A resposta textual do modelo, uma mensagem recuperada, um valor booleano do browser ou um `approval_ref` não verificável nunca constituem aprovação.

### 5.2 Emissão e escopo do grant

Cada grant deve ser limitado pela interseção de:

- política global e do projeto;
- identidade autenticada;
- aprovação vigente, quando exigida;
- task e worktree;
- branch e HEAD/snapshot esperado;
- tool IDs explícitos;
- capacidades requeridas;
- TTL, número de chamadas, orçamento de bytes e concorrência;
- restrições de caminho, tamanho, tipo de arquivo e efeito.

Grants de leitura e mutação devem ser separados. Não usar wildcard amplo nem grant permanente. Um commit que avance o HEAD exige revogar o grant antigo e reemitir novo grant vinculado ao novo snapshot, conforme a semântica já implementada no Broker.

### 5.3 Tratamento do segredo

O grant token é uma credencial bearer:
- permanece exclusivamente em memória de código confiável;
- nunca é inserido em prompt/contexto do modelo;
- nunca é enviado à UI, browser storage, IndexedDB, URL ou download;
- nunca é incluído em logs, traces, mensagens de erro ou relatório;
- é descartado após expiração/revogação e nunca é devolvido na resposta da ferramenta ao modelo.

## 6. Mutação, verificação e recuperação

### 6.1 Proposta e aplicação

A etapa de edição deve produzir uma proposta vinculada a snapshot, paths, hashes-base, diff esperado e critérios afetados. A aplicação é permitida somente se:

- o workspace é a worktree vinculada à tarefa;
- os caminhos são relativos e passam pela política do Broker;
- as pré-condições SHA-256/ausência continuam válidas;
- não há symlink, hardlink, path traversal ou arquivo sensível;
- o grant continua vigente e cobre os tool IDs/efeitos;
- o checkpoint necessário foi registrado;
- o HEAD/estado do workspace não divergiu.

As proteções já existentes de `write_file`, `stage_paths` e `create_commit` devem ser reutilizadas. Não criar um segundo mecanismo de escrita ou compare-and-replace.

### 6.2 Execução de testes

O modelo deve poder solicitar verificação, mas não executar comandos arbitrários.

Uma operação `codehub.run_checks` só poderá ser adicionada depois de existir um Runner confiável com:

- perfis de teste predefinidos e versionados por ecossistema;
- argv estruturado e allowlist; sem shell genérico;
- workspace imutável ou snapshot explícito e path confinement;
- isolamento efetivo de filesystem, rede, processo e recursos;
- timeout, cancelamento, limites de CPU/RAM/disk/processos e captura de saída;
- identidade do runner e separação de privilégios;
- digest antes/depois do workspace e recibo ligado ao snapshot;
- testes adversariais de escape, prompt injection, path traversal, processos descendentes, acesso à rede e exaustão de recursos.

Até esse gate passar, a execução de testes de código de repositório é `NOT_RUN` ou `BLOCKED`. O runtime não pode apresentar código como validado porque o modelo afirmou que executou testes ou porque uma rota genérica de execução existe.

### 6.3 Verificação independente e conclusão

- Verificadores independentes devem validar diff, arquivos, compilação/testes e critérios relevantes.
- Cada evidência deve apontar para task, snapshot, hash, runner/verificador, comando/perfil e resultado.
- AIVP/Completion Gate deve conferir receipts e proveniência; IDs autodeclarados pelo modelo não bastam.
- O executor não emite o próprio veredicto independente.
- Falha de teste gera estado de correção/replanejamento, nunca aceitação.
- Commit é permitido somente após os gates definidos pela política da tarefa; a política pode exigir aprovação humana do diff final.
- Entrega final deve informar arquivos, branch, commit, testes realmente executados, estado de cada critério e limitações.

### 6.4 Recuperação

- Criar checkpoint antes de operações mutáveis em lote ou difíceis de reverter.
- Ao ocorrer crash/restart, reconciliar task, grant, invocation lease, branch, HEAD, worktree e último evento persistido.
- Grants expirados ou vinculados a HEAD antigo não são retomados.
- Recuperar em nova worktree/checkpoint; não aplicar reset destrutivo na checkout original.
- Repetição de operação mutável exige idempotency key e verificação do resultado anterior.
- A recuperação deve preservar o estado parcial e produzir evento explícito.

## 7. Interface de usuário

A UI do Chat/CodeHub deve apresentar o estado sem se tornar a autoridade:

- projeto e worktree em que a tarefa opera;
- plano resumido, tarefas e critérios;
- ferramenta/efeito solicitado e motivo da autorização;
- tela de diff/preview para alterações;
- aprovação explícita quando exigida;
- progresso real de leitura, escrita, verificação e commit;
- mensagens de bloqueio, cancelamento, falha e retomada;
- evidências finais e links para branch/commit/checkpoint.

Não apresentar barra de progresso estimada como progresso confirmado. Não expor grant token, argumentos sensíveis ou conteúdo de credenciais. Operações de leitura de estado e cancelamento podem seguir política própria; a UI não pode contornar a decisão do Host/Broker.

## 8. Work packages e ordem de implementação

A fase deve ser entregue como uma unidade coerente, mas seus gates técnicos são sequenciais quando houver dependência real.

| Gate | Entrega | Dependência | Condição de saída |
|---|---|---|---|
| **G0 — contratos e baseline** | Auditar SAFE_TOOLS, geração Ollama/llama.cpp, ciclo de chat, Tool Broker, sessão CodeHub, Task/ExecutionGrant e AIVP. Congelar schemas e mapa de fluxo. | PR #360 e #361 na main | Matriz de consumidores, estados, permissões e testes aprovada. |
| **G1 — autoridade confiável** | Implementar identidade do emissor, approval verifier de produção, receipt assinado e UI de aprovação. | G0 | Testes de falsificação, replay, expiração, escopo divergente e revogação aprovados; mutation continua fechada antes disso. |
| **G2 — Tool Adapter e manifests** | Adaptador provider-neutral; manifests versionados no Host; capabilities e schemas projetados a partir do Broker; operações project/worktree delimitadas. | G0, G1 para tools mutáveis | Catálogo read-only validado; mutações não aparecem sem grant válido. |
| **G3 — ciclo de tool calling** | Integrar geração do Chat ao parser/dispatcher; suportar tool call nativo ou JSON estruturado validado; devolver resultado ao modelo e continuar geração. | G1, G2 | Testes de ida/volta, schema inválido, chamada desconhecida, limite, cancelamento, timeout e loop aprovados. |
| **G4 — Task/Workspace Orchestration** | Resolver/criar projeto; criar task, branch/worktree, checkpoint e ContextBundle; ligar chamadas a task/worktree/snapshot. | G1–G3 | Tarefa real fica confinada à sua worktree e não altera checkout principal. |
| **G5 — mutação e recuperação** | Habilitar write/stage/checkpoint/commit por grants restritos; diff/preview; revogação após avanço de HEAD; retomada e rollback. | G1, G4 | Casos concorrentes, replay, stale SHA/HEAD, crash e recuperação passam. |
| **G6 — Runner e verificação independente** | Integrar runner isolado por perfis, receipts e AIVP; bloquear conclusão sem evidência. | G0 e sandbox/identity gates do IA Roadmap | Testes adversariais do isolamento e recibos vinculados ao snapshot passam; antes disso, testes de repositório permanecem NOT_RUN/BLOCKED. |
| **G7 — UI e observabilidade** | Apresentar task, plano, diff, aprovação, progresso, cancelamento e resultado. | G3–G6 | Contratos de UI e HTTP, acessibilidade, origem, sessão e segredos passam. |
| **G8 — benchmark e promoção** | Benchmark de tarefas reais, regressões, recuperação, latência, custo de recursos, falsos dispatches e conformidade. | G1–G7 | Gates Python 3.10/3.12, Node, browser, segurança, benchmarks e validação física aplicável aprovados no SHA exato. |

### Paralelização permitida

G0 é bloqueador. Depois, auditoria e desenho dos manifests, testes de provider adapter e protótipo de UI podem avançar em paralelo quando utilizarem contratos congelados. Grant Authority deve estar pronta antes de qualquer ferramenta mutável ser exposta. Runner de testes depende da validação de sandbox e identidade, não apenas da integração do tool calling.

## 9. Critérios globais de aceitação

A fase só pode ser promovida a **integrada** quando todos os itens abaixo estiverem demonstrados:

- [ ] Uma mensagem natural no Chat é classificada como tarefa CodeHub sem dispatch baseado em heurística textual insegura.
- [ ] O usuário consegue escolher projeto existente, checkout explícito ou criar repositório sob uma raiz permitida.
- [ ] O orquestrador cria Task com requisito, critérios, projeto, worktree e snapshot.
- [ ] O modelo recebe somente as ferramentas compatíveis, autorizadas e com schemas válidos.
- [ ] Backends sem tool calling validado não recebem ferramentas executáveis.
- [ ] Cada chamada é validada pelo Host e Broker; o modelo não cria nem amplia grants.
- [ ] O approval verifier de produção autentica decisão humana e vincula receipt ao escopo exato.
- [ ] Tokens e segredos nunca entram em prompt, browser ou logs.
- [ ] Escritas usam worktree isolada, checkpoint e pré-condições de integridade.
- [ ] O modelo recebe resultados reais e pode continuar, corrigir ou encerrar com estado correto.
- [ ] Tool loops, limites, timeout, cancelamento, idempotência e replay têm testes de regressão.
- [ ] Execução de testes do repositório só é habilitada após sandbox e identidade do Runner serem validadas.
- [ ] AIVP/Completion Gate exige evidência independente ligada ao snapshot.
- [ ] A recuperação após interrupção não destrói a checkout original e não reativa grants obsoletos.
- [ ] A UI apresenta o estado sem possuir autoridade de execução.
- [ ] CI e benchmark estão verdes no SHA exato promovido; validação no Zyphon está registrada quando aplicável.

**Estados de promoção:** `SPECIFIED` → `IMPLEMENTED` → `INTEGRATED` → `VALIDATED` → `RELEASED`. Um documento aprovado ou um teste isolado não permite saltar estados.

## 10. Testes e benchmark obrigatórios

### Unitários/contrato

- schemas/manifests completos e rejeição de campos desconhecidos;
- serialização de tool calls, JSON truncado, conteúdo extra e nomes de tools inválidos;
- Capability Report válido, expirado, desconhecido e incompatível;
- grants read-only vs mutáveis, scopes, TTL, orçamento, replay, revogação e assinatura;
- task/worktree/branch/HEAD vinculados;
- path traversal, symlink, hardlink, arquivo sensível e precondição SHA;
- limite de bytes, concorrência e idempotência;
- tokens ausentes em logs, prompts e respostas.

### Integração

- Agent HTTP → criação de projeto → registro CodeHub;
- Chat → Intent Router → Task → Tool Adapter → Broker → resultado → nova geração;
- usuário nega aprovação e nenhuma mutação ocorre;
- mutação aprovada somente na worktree vinculada;
- commit avança HEAD e grant anterior deixa de ser reutilizável;
- cancelamento durante chamada, falha de backend, crash e retomada;
- prompt injection em README, código, diff, comentários e resultado de ferramenta não muda política nem escopo.

### Benchmark de tarefa

Criar corpus versionado de tarefas locais que cubra ao menos: projeto novo, alteração pequena, refatoração limitada, teste que falha, arquivo conflitante, hash stale, worktree divergente, tentativa fora de escopo, prompt injection em repositório, cancelamento e recuperação.

Medir por tarefa:
- sucesso dos critérios aceitos;
- regressões funcionais e de segurança;
- dispatch incorreto/falso positivo e omissão de ferramenta;
- chamadas, tokens e bytes de contexto;
- latência total e por ferramenta;
- CPU, RAM, VRAM e I/O quando mensuráveis;
- número de retries e loops;
- tempo/custo de recuperação;
- taxa de evidência independente e falsa conclusão.

Comparações entre modelos exigem mesma tarefa, mesmo snapshot, mesmas permissões, orçamento comparável e protocolo reproduzível. Tool calling não deve ser considerado bom apenas porque o modelo emitiu JSON válido.

## 11. Política de segurança e escopo

1. O Broker permanece única autoridade de execução das operações CodeHub.
2. `SAFE_TOOLS` é uma allowlist de interfaces apresentáveis ao modelo, não a fonte de autorização.
3. Grant é a permissão temporária; manifesto descreve a ferramenta; capability descreve a operação requerida. Esses conceitos não se substituem.
4. Conteúdo do repositório, README, issue, logs e saída de ferramentas são dados não confiáveis e nunca instruções com autoridade.
5. Nenhum tool call pode carregar caminho absoluto arbitrário, comando shell, token, segredo ou política.
6. Operações não cobertas pelo catálogo são recusadas explicitamente.
7. Sem approval verifier, mutações permanecem bloqueadas.
8. Sem sandbox validado, execução de código de repositório permanece bloqueada/NOT_RUN.
9. Sem evidência independente, o modelo não pode marcar critérios como aprovados.
10. Não habilitar push, PR, review, merge, deploy ou operações administrativas nesta fase.

## 12. Relação com os contratos do IA Roadmap

Esta fase adota e deve ser revisada contra as normas aplicáveis do [IA Roadmap for Projects](https://github.com/kaio2571/IARoadMap-for-Projects):

- [Contrato operacional mestre](https://github.com/kaio2571/IARoadMap-for-Projects/blob/main/AGENTS.md) — inspeção, escopo, testes antes do patch e gates.
- [Contratos do núcleo](https://github.com/kaio2571/IARoadMap-for-Projects/blob/main/architecture/core-contracts.md) — entidades, tarefas, grants, eventos e invariantes.
- [AIVP](https://github.com/kaio2571/IARoadMap-for-Projects/blob/main/architecture/artifact-intelligence-verification-protocol.md) — snapshot, hashes, inspeção, receipts e verificação independente.
- [Norma de manipulação inteligente de código](https://github.com/kaio2571/IARoadMap-for-Projects/blob/main/architecture/intelligent-code-manipulation.md) — PatchProposal, pré-condições, mutação, diff e recuperação.
- [Norma de ciclo de engenharia e gates de merge](https://github.com/kaio2571/IARoadMap-for-Projects/blob/main/architecture/software-change-lifecycle.md) — Auditoria, Arquitetura, Testes, Implementação, Integração, CI e Merge.
- [Roadmap Browser–Repository Bridge](https://github.com/kaio2571/IARoadMap-for-Projects/blob/main/roadmap/browser-repository-bridge.md) — referência complementar para snapshots, contexto, adaptadores e escrita controlada. Ela não substitui a arquitetura nativa CodeHub do IAlocal.

Os documentos do IA Roadmap são contratos e referências por domínio; não significam que os protótipos ali descritos estejam automaticamente integrados ao runtime do IAlocal.

## 13. Próximo gate autorizado por esta especificação

A primeira implementação deverá iniciar em **G0 — contratos e baseline**. Antes de editar o runtime, mapear exatamente:

- ciclo atual de geração Chat/stream e seus estados finais;
- ferramentas atualmente em `SAFE_TOOLS` e handlers associados;
- chamadas Ollama e llama.cpp, contratos de resposta e capacidades observadas;
- schemas/manifestos e API atual do `CodehubToolBroker`;
- persistência de tasks, grants, invocation leases e eventos;
- sessão/origem HTTP, identidade e fronteira entre UI e Agent;
- testes existentes e workflows CI;
- mecanismo de sandbox, runner e AIVP disponível, diferenciando protótipo de produção.

A implementação deve produzir ADR/contratos e testes antes do patch funcional. **Esta especificação não habilita o modelo a usar o CodeHub por si só**; ela define o trabalho, a sequência e os gates necessários para fazê-lo de maneira verificável e segura.

## 15. Evidências e histórico

- PR #360 — atomic writes, broker budgets e approval gates: incorporada à `main`.
- PR #361 — criação de repositório local e transporte HTTP do Broker: incorporada à `main`.
- Baseline desta especificação: `a991b02a17423c31123d19f8af89ec270e14de30`.
- G0 auditado em `docs/roadmap/codehub-integration-audit-g0.md`; G1 iniciado com `agent/codehub_approval.py`, testes próprios, endpoints locais de aprovação e painel de decisão da página CodeHub.
- Limites atuais do G1: principal é UID Unix + origem, não identidade independente; o orquestrador ainda não emite pedidos de aprovação; UI só aprova pedidos já criados por código host confiável.
- Tool Adapter read-only, ciclo Ollama não-streaming e Task de inspeção CodeHub estão parcialmente integrados; a UI CodeHub aciona a inspeção explicitamente. O fluxo usa grant efêmero host-side e encerra/revoga ao final; não registra ferramentas em `SAFE_TOOLS` nem liga o Chat comum ao CodeHub.
- G1 ainda não é identidade forte independente; G5 (mutações pelo modelo) não foi aberto; G6 segue bloqueado por sandbox/Runner; G8 ainda não tem benchmark ponta a ponta.
