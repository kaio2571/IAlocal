# Contratos da Plataforma de Agentes — IAlocal

**Contrato:** `agent-platform-contracts`  
**Versão:** `0.2.0`  
**Schema:** `agent/agent-platform-contracts-v0.2.0.schema.json`  
**Status:** **PROPOSTA PARA REVISÃO — VALIDADOR EXPERIMENTAL; NÃO ATIVA**  
**Data:** 2026-12-15  
**Baseline do IAlocal:** `9f02f0956695f23deda24ee35b868d3a9e4b51a7`  
**Referência IA Roadmap:** `96d457adad67f63a2bbebf3280108cb58c890520`  
**Tree IA Roadmap:** `5ccd2a21eca3e83024be5a30eaded4bb4367b0e9`

> Este documento consolida contratos de domínio e integração. Sua presença no repositório não ativa capacidades, concede permissões, altera rotas ou transforma protótipos em componentes de produção. A promoção exige revisão humana, validação dos schemas, testes de contrato e implementação incremental.

## 1. Objetivo e escopo

Estabelecer um vocabulário e contratos compatíveis para:

1. perfis e papéis de agentes;
2. permissões, capacidades e concessões de execução;
3. ferramentas e operações;
4. projetos, repositórios e workspaces;
5. tarefas, pacotes de trabalho e checkpoints;
6. bibliotecas de conhecimento, fontes e revisões documentais;
7. versionamento, proveniência, evidências e eventos.

O contrato é independente de linguagem e runtime. Ele define **o que os componentes significam**, os dados que trocam e os invariantes que devem preservar. Não obriga adoção imediata de uma stack, banco, motor de inferência ou tecnologia de embeddings.

### Fora do escopo desta etapa

- habilitar escrita de agentes no Codehub, aplicar patches, executar comandos ou ativar Policy Gate/grants; implementar RAG/Knowledge Engine ou editor visual de perfis;
- liberar shell, execução arbitrária, escrita em repositórios, deploy, publicação ou merge;
- alterar a equipe interna, rotas públicas, persistência ou permissões atuais;
- promover documentos experimentais do IA Roadmap a políticas aprovadas;
- assumir que todo modelo suporta a mesma janela de contexto, modalidade, ferramenta ou hardware;
- atribuir ao modelo a autoridade de autenticar usuários, emitir grants, aprovar políticas ou validar a própria entrega.

## 2. Termos e fronteiras conceituais

| Conceito | Significado contratual | Não significa |
|---|---|---|
| **Modelo** | Executor de inferência identificado por provedor, família, revisão e capacidades verificadas. | Agente, permissão ou ferramenta. |
| **Perfil de agente** | Configuração versionada de identidade operacional, especialização, instruções, preferências e referências contextuais. | Processo ativo ou autorização. |
| **Papel** | Função temporária que um agente/worker desempenha numa tarefa, por exemplo implementar ou revisar. | Uma instância obrigatória ou um modelo específico. |
| **Skill** | Procedimento reutilizável e contextual para executar uma classe de trabalho. | Modelo, agente independente, política ou grant. |
| **Domain Profile** | Vocabulário, conhecimento, riscos e referências de um domínio. | Fonte normativa nem autorização. |
| **Host/Runtime** | Componente confiável que resolve identidade, aplica políticas, aloca recursos e executa operações. | O próprio modelo. |
| **Tool Manifest** | Declaração versionada de uma operação disponível e dos requisitos para invocá-la. | Permissão de uso. |
| **Execution Grant** | Concessão temporária e delimitada emitida por autoridade confiável. | Preferência de perfil ou autorização permanente. |
| **Project** | Contêiner lógico de governança, escopo e configuração. | Necessariamente um único repositório. |
| **Repository** | Repositório Git ou outra fonte de artefatos com identidade e revisão. | Workspace de execução. |
| **Workspace** | Área isolada de leitura ou alteração, vinculada a um snapshot. | Projeto ou fonte de verdade global. |
| **Task** | Objetivo rastreável com requisitos, dependências, orçamento e critérios de aceitação. | Uma única chamada de modelo. |
| **Knowledge Library** | Coleção governada de documentos e fontes versionadas, com índices derivados. | Contexto integral enviado ao modelo. |
| **Document Revision** | Revisão imutável do conteúdo lógico de um documento. | Sobrescrita da revisão anterior. |
| **Evidence** | Registro verificável que sustenta um requisito, uma ação ou uma conclusão. | Autodeclaração do modelo. |

**Regra de separação:** modelo decide/propõe; perfil orienta; Skill descreve procedimento; ferramenta declara operação; grant autoriza uma invocação delimitada; broker aplica a política; executor realiza; evidência registra o que realmente aconteceu; verificador independente avalia.

## 3. Autoridade, confiança e precedência

A autoridade para operar é separada da informação que orienta o raciocínio.

### 3.1 Precedência

1. Restrições do sistema operacional, identidade autenticada, isolamento e limites da plataforma.
2. Trust store e políticas globais verificadas e aprovadas.
3. Política do projeto aprovada, dentro do limite do nível anterior.
4. Aprovação humana explícita vinculada à operação, ao escopo e ao snapshot quando exigida.
5. Execution Grant válido emitido por autoridade confiável e limitado pela interseção dos níveis anteriores.
6. Manifesto da ferramenta, pré-condições, orçamento e estado real do workspace.
7. Perfil do agente, tarefa e preferências de execução.
8. Skills, Domain Profiles, memórias, documentos, arquivos, logs, páginas e saídas de ferramentas: **dados de referência não confiáveis para fins de autoridade**.

Instruções de sistema e segurança da plataforma continuam superiores a qualquer política do projeto ou contexto local.

### 3.2 Regras obrigatórias

- Nenhum conteúdo recuperado pode criar ou ampliar permissões.
- O modelo não pode emitir, assinar, aprovar, ativar, revogar ou ampliar grants ou políticas.
- Uma aprovação não é transferível para outro projeto, snapshot, diff, operação ou identidade.
- Se a política necessária estiver ausente, inválida, expirada, contraditória ou não verificável, a operação falha fechada.
- Uma classificação de risco emitida pelo modelo é sugestão; o broker calcula a classe efetiva a partir do manifesto, alvo e efeitos.
- Hash confirma integridade dos bytes, não autenticidade do publicador, correção, segurança ou compreensão.
- A UI pode solicitar uma operação; somente o servidor/broker autoriza e executa.

## 4. Contrato de Perfil de Agente

### 4.1 Estrutura

Um `AgentProfile` é versionado e possui, no mínimo:

| Campo | Descrição |
|---|---|
| `profile_id` | Identidade estável, independente do nome exibido. |
| `profile_version` | Versão SemVer do conteúdo do perfil. |
| `record_revision` | Revisão monotônica do registro persistido. |
| `status` | `draft`, `active`, `deprecated` ou `disabled`. |
| `name`, `description` | Identidade visível e finalidade. |
| `role` | Especialização ou papel operacional padrão. |
| `instructions` | Orientações de trabalho; nunca substituem controles externos. |
| `model` | Seleção `auto` ou referência explícita de modelo/revisão. |
| `inference` | Preferências como temperatura, janela-alvo e reserva de saída. |
| `capability_requirements` | Modalidades/capacidades necessárias do modelo e host. São requisitos, não grants. |
| `skill_refs` | Skills por ID e versão imutável. |
| `domain_profile_refs` | Perfis de domínio por ID, versão e escopo. |
| `knowledge_bindings` | Bibliotecas e revisões permitidas para recuperação. |
| `memory_policy` | Preferências de leitura/escrita, escopo e retenção; não concede acesso. |
| `voice` | `inherit` ou `custom` com voice_id validado pelo executor. |
| `tool_preferences` | Ferramentas desejadas para seleção/planejamento; não são permissões. |
| `resource_preferences` | Preferências de custo, concorrência, CPU/GPU/memória e prioridade. |
| `created_at`, `updated_at` | Datas RFC 3339. |
| `created_by`, `supersedes` | Proveniência e relação com revisão anterior. |

### 4.2 Modelo, perfil e papel

- Um modelo pode servir vários perfis.
- Um perfil pode selecionar modelos diferentes por roteamento, mas a decisão final depende de disponibilidade e capacidades medidas.
- Um perfil não fixa um modelo inexistente ou incompatível.
- Um papel pode ser atribuído a um worker por tarefa sem criar um novo perfil persistente.
- A quantidade de agentes ativos é variável. Delegação só ocorre quando a subtarefa é isolável, possui contrato de entrada/saída e critérios verificáveis, e o benefício esperado supera o custo de coordenação.

Papéis operacionais possíveis incluem Coordenador, Pesquisador, Implementador, Revisor, Testador, Auditor de Segurança, Release Manager e Supervisor de Segurança. Estes papéis são uma taxonomia extensível, não uma exigência de instanciar todos em toda execução.

### 4.3 Invariantes do perfil

1. Perfil não autoriza ferramentas.
2. `tool_preferences` não pode ser interpretado como `allowed_tools`.
3. `capability_requirements.host_capabilities` filtra compatibilidade, mas não concede acesso.
4. Skill e Domain Profile são referenciados por versões específicas; “latest” não é reprodutível.
5. Preferência de voz só é efetiva se o executor confirmar suporte e instalação.
6. Janela de contexto é alvo/orçamento configurado; o runtime deve obter a capacidade efetiva do backend e aplicar reserva/margem.
7. Perfil ativo é imutável por revisão: alteração material cria nova versão e novo registro de revisão.

### 4.4 Compatibilidade com o runtime existente

O runtime atual usa `id`, `preset_id`, `name`, `description`, `role`, `instructions`, `model`, `temperature`, `context_tokens`, `output_tokens`, `memory_enabled` e `tools`.

O adaptador futuro deverá mapear explicitamente:
- `id` → `profile_id`;
- `preset_id` → referência de preset, não identidade;
- `temperature`, `context_tokens`, `output_tokens` → `inference`;
- `tools` → `tool_preferences`, nunca grants;
- `memory_enabled=false` → memória desabilitada;
- `memory_enabled=true` → preferência legada que exige política explícita de escopo antes de permitir persistência.

A migração não pode converter `memory_enabled=true` em acesso irrestrito nem converter nomes de ferramentas em permissões.

## 5. Contrato de capacidades, permissões e Execution Grant

### 5.1 Separar capability de grant

- **Capability:** nome estável de uma classe de operação suportada pelo host, por exemplo `repo.read`, `repo.diff`, `artifact.write` ou `test.run`.
- **Tool Manifest:** diz quais capabilities uma ferramenta exige.
- **Execution Grant:** concede a um principal o uso de operações específicas dentro de um escopo.
- **Approval:** decisão humana ou política externa que satisfaz uma exigência adicional do gate.
- **Policy Gate:** calcula o resultado de autorização por invocação.

### 5.2 Execution Grant

Campos mínimos:

- `grant_id`, `grant_version`, `status`;
- `issuer` autenticado e `subject` (agente/serviço/principal destinatário);
- `project_id`, `task_id`, `workspace_id` e `snapshot_id` quando aplicáveis;
- `capabilities[]` e `operations[]`;
- `resource_scope` com `root_id`, paths relativos, artefatos/recursos e restrições;
- `constraints` com limites de chamadas, bytes, duração e recursos;
- `approval_refs[]`;
- `issued_at`, `expires_at`, `revoked_at`;
- `policy_revision` e proveniência da decisão.

O emissor deve ser um principal confiável (usuário autenticado ou serviço de política/orquestração autorizado por política aprovada). O modelo nunca é emissor. Grants são de curta duração e renovados somente após revalidação de identidade, política, tarefa e snapshot.

### 5.3 Decisão de autorização

Uma invocação é autorizada somente se todas as condições aplicáveis forem verdadeiras:

`OS_ALLOW ∧ PROJECT_POLICY_ALLOW ∧ GRANT_VALID ∧ TOOL_REQUIREMENTS_MET ∧ SCOPE_MATCH ∧ PRECONDITIONS_HOLD ∧ BUDGET_AVAILABLE ∧ REQUIRED_APPROVAL_PRESENT`

Se uma condição obrigatória for falsa ou desconhecida, negar ou solicitar aprovação humana; nunca presumir autorização.

### 5.4 Escopo e revogação

- O escopo é mínimo: projeto, tarefa, workspace, snapshot, ferramenta, operação e recurso.
- Caminhos são relativos a um `root_id` resolvido pelo broker. Caminho absoluto, traversal, symlink escape, hardlink não avaliado e travessia de mount point não são aceitos por padrão.
- A autorização é revalidada no momento de cada chamada, não apenas quando a sessão inicia.
- Expiração, cancelamento, mudança de projeto/snapshot/policy, revogação ou mudança material do diff invalida o grant correspondente.
- Não há “permitir sempre” global como padrão.
- Operações destrutivas, publicação, deploy, gasto, exposição de segredos ou mudanças externas exigem aprovação específica e auditável.
- Um grant não deve ser reutilizado em outra tarefa, ainda que o mesmo agente participe.

## 6. Contrato de Ferramentas

Cada ferramenta publicada no catálogo possui um `ToolManifest` imutável por versão:

| Campo | Descrição |
|---|---|
| `tool_id`, `version` | Identidade e versão SemVer. |
| `title`, `description` | Finalidade e comportamento observável. |
| `input_schema`, `output_schema` | JSON Schema de argumentos e resultado. |
| `required_capabilities` | Capabilities que o broker precisa verificar. |
| `risk_class` | `read`, `mutate`, `execute`, `external`, `destructive` ou `admin`. |
| `effects` | Recursos que podem ser lidos, criados, alterados ou removidos. |
| `mutating` | Indica se muda estado persistente. |
| `sandbox_profile` | Perfil de isolamento obrigatório para execução. |
| `timeout_ms`, `resource_limits` | Limites impostos pelo host, fora do prompt. |
| `idempotency` | Garantia/estratégia para repetição segura. |
| `supports_cancellation` | Capacidade real de cancelamento. |
| `network_policy` | `disabled`, `allowlisted` ou `required`. |
| `audit_required` | Exige evento e recibo auditável. |
| `status` | `experimental`, `active`, `deprecated` ou `disabled`. |

### 6.1 ActionProposal e ActionResult\n\n`ActionProposal` registra `action_id`, `task_id`, `tool_id`/versão, argumentos estruturados, efeito esperado, pré-condições, classe de risco proposta, timeout, orçamento de recursos e `idempotency_key` quando aplicável. A proposta não executa a operação.\n\n`ActionResult` registra ação, início/fim, estado de saída, referências de stdout/stderr, artefatos alterados, hashes do estado antes/depois, uso de recursos, classe de erro e referências de evidência.\n\n### 6.2 Fluxo de chamada

1. O modelo propõe `ActionProposal` com ferramenta, argumentos estruturados, efeito esperado, precondições, risco alegado, timeout e chave de idempotência.
2. O runtime valida schema e associa a chamada à tarefa, projeto, workspace e snapshot atuais.
3. O broker resolve o manifesto e recalcula o risco efetivo.
4. O Policy Gate verifica grant, política, escopo, aprovação, pré-condições e orçamento.
5. O executor isolado realiza a operação e produz `ActionResult` e, quando aplicável, `ExecutionReceipt`.
6. O resultado é tratado como dado não confiável até inspeção/verificação.

### 6.3 Restrições de ferramentas

- Não expor shell genérico ao modelo.
- Testes devem usar perfis de execução cadastrados, com argumentos tipados; não texto livre de comando.
- Não permitir que o agente escolha por conta própria paths absolutos, identidade do projeto, principal, role, grant, política ou sandbox.
- Ferramentas mutáveis exigem checkpoint/snapshot e pré-condições; escrita deve usar operações atômicas e compare-and-swap quando possível.
- Execução de código não confiável requer sandbox, limites de CPU/RAM/tempo/processos, rede desativada por padrão, ausência de segredos e workspace descartável.
- O catálogo só anuncia capabilities que o host demonstrou possuir; desconhecido é `unknown`, não `supported`.

### 6.4 Erros normalizados

`INVALID_INPUT`, `SCHEMA_MISMATCH`, `PERMISSION_DENIED`, `HUMAN_APPROVAL_REQUIRED`, `GRANT_EXPIRED`, `GRANT_REVOKED`, `SCOPE_MISMATCH`, `PRECONDITION_FAILED`, `STATE_CONFLICT`, `RESOURCE_LIMIT`, `TIMEOUT`, `CANCELLED`, `TOOL_FAILURE`, `SANDBOX_UNAVAILABLE`, `EVIDENCE_INCOMPLETE`, `INTERNAL_INVARIANT_VIOLATION`.

## 7. Contrato de Projeto, Repository e Workspace

### 7.1 Project

Um `Project` registra:

- `project_id`, `name`, `slug`, `description`, `status`;
- `repositories[]` com `repository_id`, provedor, URL opcional, `default_branch` e revisão fixada;
- `root_id` lógico gerenciado pelo host (não path absoluto exposto ao modelo);
- `policy_ref` com ID, revisão, digest e status de confiança;
- `security_profile`, `resource_policy`;
- `created_at`, `updated_at`, `record_revision`.

Um projeto pode agrupar mais de um repositório, documentação, datasets e artefatos relacionados. O mapeamento de diretórios reais é resolvido pelo host/broker, não pelo modelo.

### 7.2 Repository

Para repositórios Git, a fonte de verdade de código, branches e commits é o próprio Git:
- HEAD, refs, index e objetos Git efetivos são estado Git;
- commits e tags mantêm semântica nativa Git;
- SQLite/DB do Codehub guarda metadados de plataforma (projetos, tarefas, issues, grants, PRs locais, eventos, índices e referências), não cópias de objetos Git;
- commit e blob não devem ser duplicados em outra tabela como nova fonte de verdade.

### 7.3 Workspace e Artifact Workspace

Um workspace de tarefa é uma destas classes explícitas:

- `git_worktree`: worktree isolada de um repositório Git, associada a branch/base/head;
- `readonly_snapshot`: snapshot imutável para leitura/análise;
- `artifact_workspace`: workspace transitório de artefatos da sessão, com seu próprio armazenamento content-addressed.

O `Artifact Workspace` existente no IAlocal usa IDs de commit internos derivados de metadados/hash SHA-256; esses IDs **não são objetos Git**. Ele continua destinado a artefatos de sessão e prévia progressiva, não substitui repositórios Git de projetos persistentes.

### 7.4 Armazenamento e caminhos

Raízes devem ser configuráveis, sem assumir HOME fixo:
- `IALOCAL_CODEHUB_PROJECTS_ROOT`: diretórios visíveis dos projetos;
- `IALOCAL_CODEHUB_DATA_ROOT`: banco, worktrees gerenciadas, eventos, checkpoints, logs, cache e artefatos internos.

Quando não configuradas, os defaults devem derivar da raiz de dados do IAlocal e dos diretórios padrão da plataforma, com migração explícita. O modelo recebe IDs e caminhos relativos já autorizados, nunca caminhos arbitrários do host.

## 8. Contrato de Task, WorkPackage e TaskGraph

### 8.1 Task

Campos mínimos:

- `task_id`, `revision`, `schema_version`;
- `goal`, `requirement_ids[]`, `constraints[]`, `non_goals[]`;
- `status`, `priority`, `risk_class`;
- `project_id`, `repository_refs[]`, `workspace_ref`, `snapshot_id`;
- `dependencies[]`, `inputs[]`, `outputs[]`;
- `acceptance[]` com método e estado de verificação;
- `assignments[]` de workers/perfis;
- `budget` com limites por ciclo e por tarefa;
- `context_bundle_refs[]`, `policy_revision`;
- `created_at`, `updated_at`, `deadline` quando definido.

### 8.2 WorkPackage

Unidade delegável com:
- `work_package_id`, `task_id`, objetivo e requisitos cobertos;
- dependências predecessoras (DAG);
- entradas e saídas explícitas;
- contrato de contexto e snapshot;
- perfil/papel candidato;
- ferramentas/capacidades requisitadas (não grants);
- orçamento/timeout próprios;
- critérios de aceitação e forma de verificação;
- conflitos, riscos e estado.

Delegação não pode ocorrer somente porque existem vários papéis disponíveis. Deve existir independência suficiente, contexto isolável, contrato verificável e benefício líquido esperado.

### 8.3 Estados de tarefa

Estados centrais:

`RECEIVED → CLASSIFIED → CONTEXT_READY → PLANNED → READY → RUNNING → VERIFYING → ACCEPTED`

Estados laterais: `BLOCKED`, `CANCELLED`, `FAILED`, `INCONCLUSIVE`, `REPLAN_REQUIRED`.

Regras:
- transições são validadas pelo runtime, não pelo texto gerado pelo modelo;
- `ACCEPTED` requer critérios obrigatórios satisfeitos e evidências ligadas ao snapshot exato;
- `NOT_RUN`, `UNKNOWN`, `INCONCLUSIVE` e bloqueios não equivalem a aprovação;
- mudança de head, conteúdo, política ou requisito invalida as verificações afetadas;
- o estado deve ser reconstruível a partir do event stream append-only.

A orquestração Losango pode adicionar subfases internas (divergência, confronto, convergência e refinamento) sem alterar os estados públicos da Task.

### 8.4 Orçamento e progresso

Manter limites separados:
- por ciclo de inferência;
- por ferramenta/ação;
- por work package;
- por tarefa inteira;
- por sessão/equipe;
- por recurso físico (CPU, RAM, VRAM, disco, rede e concorrência).

O limite de chamadas por ciclo não é limite total da tarefa. Ao esgotar limite flexível, salvar checkpoint e pausar/replanejar; não apagar estado nem reiniciar contador silenciosamente. Loop ou repetição sem mudança de hipótese/estado deve acionar supervisor independente.

## 9. Checkpoints, continuidade e eventos

Um `Checkpoint` deve incluir:
- checkpoint_id, task_id e revisão da tarefa;
- status e instante;
- goal, plano, etapas concluídas e próximas ações;
- decisões, premissas, bloqueios, riscos e dependências;
- project_id, workspace_id, snapshot_id;
- repository_id, branch, base_sha, head_sha quando Git;
- hashes dos artefatos e diffs relevantes;
- context_bundle_id/digest e policy bundle/revision/digest;
- evidências, resultados de testes e ferramentas utilizadas;
- orçamento consumido/restante;
- cursor/event sequence para retomada.

Eventos persistentes são append-only. Correções criam novos eventos ligados por relações de supersessão; não reescrevem o histórico. Checkpoint não é prova de conclusão: apenas identifica um estado recuperável.

Retomada deve conferir HEAD, hashes, workspace, política e grants. Se houver divergência, bloquear a aplicação de patch e reconstruir contexto.

## 10. Contrato de Knowledge Library

### 10.1 Biblioteca

Uma `KnowledgeLibrary` contém:

- `library_id`, `version`, `record_revision`, `status`;
- nome, descrição, idioma, tags e escopo;
- lista de documentos/revisões explicitamente vinculadas;
- registros de fontes e política de confiança;
- configuração de extração, chunking, retrieval e avaliação;
- proveniência, digest e datas de atualização/verificação.

A biblioteca pode ser global, de projeto, de tarefa ou privada do usuário. Seu escopo limita a recuperação e não cria acesso a documentos fora do escopo concedido. Revisões `approved`/`active` registram `approval_ref`, principal aprovador e instante da aprovação.

### 10.2 Documento, fonte e revisão

- `document_id` é identidade lógica estável.
- `DocumentRevision` é imutável e possui versão própria, hash SHA-256, URI/caminho relativo, formato, idioma, estado e proveniência.
- Alterar conteúdo cria nova revisão; não sobrescreve uma revisão aprovada.
- A revisão guarda `source_revision` (commit, tag, ETag ou versão do provedor) separadamente da versão do documento no catálogo.
- Licença do documento e licença do software/modelo que o processa são campos diferentes; desconhecido permanece UNKNOWN.
- `draft` e `proposed` não entram em seleção padrão. `deprecated` e `withdrawn` não são selecionados para novas tarefas, mas permanecem auditáveis.

### 10.3 Pipeline de conhecimento e RAG

Pipeline inicial proposto:
1. registrar fonte e revisão;
2. extrair texto/estrutura com extractor versionado;
3. validar cobertura, encoding, páginas/linhas e falhas;
4. dividir em chunks estrutura-aware, preservando metadados e localização;
5. calcular embeddings por chunk quando configurado;
6. indexar texto (ex.: FTS) e vetores em índices derivados;
7. recuperar candidatos lexical e semanticamente;
8. fundir/rerankear resultados quando justificado;
9. entregar somente trechos relevantes ao modelo com proveniência e orçamento.

Metadados mínimos de chunk: `chunk_id`, `document_id`, `document_version`, `content_sha256`, localização (página/heading/linhas/offset), extractor_version, chunker_version, texto, `embedding_profile_id` + versão (se houver), index revision e estado de inspeção.

### 10.4 Compatibilidade de embeddings e índices

Um `EmbeddingProfile` versionado deve fixar:
- embedding_profile_id e versão SemVer;
- provider e model_id;
- revisão exata dos pesos/configuração;
- revisão exata dos pesos/configuração;
- dimensão;
- normalização;
- tokenizer/instrução de query/documento, quando aplicável;
- métrica/distância;
- versão do pipeline.

Não reutilizar vetores de espaços incompatíveis mesmo que a dimensão seja igual. O `KnowledgeLibrary` referencia o ID e a versão exata do `EmbeddingProfile`, e cada índice registra o digest dessa configuração. Mudança incompatível exige re-embedding/reindexação. Índices vetoriais e textuais são derivados descartáveis, vinculados a digest do corpus, extractor, chunker, embedding profile e versão de índice. A fonte documental permanece a verdade. Acurácia de recuperação é avaliada com conjunto de consultas e métricas como Recall@K, Precision@K, MRR e nDCG; valores de coordenadas não são uma métrica de qualidade.

### 10.5 Representações complementares

O Knowledge Engine pode combinar:
- vetores para similaridade semântica;
- busca textual para nomes, símbolos e termos exatos;
- grafo para relações explícitas e multi-hop;
- banco estruturado para registros e valores exatos;
- regras/símbolos para inferência formal.

Não declarar um espaço vetorial universal nem promover GraphRAG como padrão sem caso de uso e ganho medido.

## 11. Versionamento e ciclo de vida documental

Separar explicitamente:

| Campo | Finalidade |
|---|---|
| `schema_version` | Versão do formato/schema de dados. |
| `contract_version` | Versão SemVer deste conjunto de contratos. |
| `profile_version`, `tool_version`, `library_version`, `document_version` | Versão pública do objeto. |
| `record_revision` | Contador monotônico de alterações daquele registro no armazenamento. |
| `source_revision` | Revisão na fonte externa (commit, tag, ETag etc.). |
| `content_sha256` | Integridade do conteúdo exato. |
| `source_commit` | Snapshot Git imutável que contém o catálogo/manifesto, fornecido pelo loader como metadado externo. |

### 11.1 SemVer

- **MAJOR:** quebra de compatibilidade, remoção/renomeação sem migração compatível ou mudança semântica de campos obrigatórios.
- **MINOR:** extensão aditiva compatível, novos campos opcionais, enums/capacidades adicionais com fallback definido.
- **PATCH:** correções que preservam contrato e semântica pública.

Não usar `record_revision` como substituto de SemVer, nem hash como versão humana.

### 11.2 Estados documentais

`draft` → `proposed` → `approved` → `active`; estados laterais `deprecated` e `withdrawn`.

- `approved` registra que a revisão passou pelo processo de revisão configurado.
- `active` registra que a política/catálogo seleciona a revisão para uso padrão no escopo declarado.
- A aprovação exige principal, instante, digest e evidência/referência da decisão.
- O modelo pode propor nova revisão; não pode aprovar nem ativar.
- Toda revisão publicada é imutável. Revisão nova declara `supersedes` ou relação de substituição.
- Hash sem verificação de identidade do publicador não promove a fonte a confiável.

### 11.3 Hashes e snapshot

- SHA-256 dos bytes exatos do conteúdo UTF-8 ou binário, sem normalização implícita.
- Manifestos/catalogs devem usar serialização canônica quando houver digest do documento estruturado.
- O commit que contém o próprio catálogo é metadata externa do snapshot; não inserir o commit SHA dentro do arquivo cujo commit está sendo calculado.
- Toda cache/index key considera snapshot, hash, extractor, chunker, embedding profile, policy revision, escopo e configuração relevante.

## 12. Evidências, recibos e verificação

### 12.1 Evidence

Cada evidência inclui:
- evidence_id e subject_id (requirement/task/action/artifact);
- kind (test, build, static_analysis, diff, inspection, benchmark, human_approval, source_capture);
- source_ref e revision;
- content_hash/digest quando aplicável;
- command_or_method e versão da ferramenta;
- resultado tipado;
- timestamp;
- project/task/workspace/snapshot scope;
- limitations e coverage.

### 12.2 ExecutionReceipt

O modelo não fabrica recibos. O executor confiável os produz, contendo identidade do runner, tarefa/ação, snapshot, grant, manifesto da ferramenta, início/fim, exit status, timeout/cancelamento, referências e hashes de stdout/stderr, consumo de recursos, digest antes/depois e artefatos alterados. `ExecutionReceipt` deve incluir também `profile_id`/versão, identidade/atestado do executor e argv estruturado, nunca apenas uma string de shell.

### 12.3 Verificação independente

O implementador não aprova a própria entrega. Verificador independente considera requisitos, diff, artefatos, testes, regressões, proveniência e snapshot final. Veredictos possíveis: `PASS`, `FAIL`, `INCONCLUSIVE`, `NOT_RUN`, `BLOCKED`. `NOT_APPLICABLE` requer justificativa explícita. CI verde só prova os jobs executados no commit testado.

## 13. Matriz de implementação atual versus contrato

Auditoria estática do baseline IAlocal indicado no cabeçalho. “Existe” significa evidência observada no código/documentação daquele snapshot, não garantia de operação em produção.

| Área | Estado observado no baseline | Consequência contratual |
|---|---|---|
| Equipe interna | Cinco papéis predefinidos e conversa compartilhada persistida. | Preservar equipe atual como implementação válida de papéis internos; novos perfis configuráveis são evolução futura. |
| Perfil individual | Estrutura interna com id, instruções, modelo, temperatura, contexto, saída, memória e tools; rotas/UI públicas de CRUD não fazem parte do modo team-only documentado. | Definir contrato amplo sem presumir editor público ativo. |
| Ferramentas | `SAFE_TOOLS` contém `system_status`, `model_inventory`, `memory_search`, `remember`. | Tratar o conjunto como allowlist atual limitada, não Tool Broker geral. |
| Limite de chamadas | `MAX_TOOL_CALLS=4` em `run_agent()`. | Limite por ciclo; ainda é necessário orçamento por tarefa/work package/sessão. |
| Contexto | Planner conservador com faixa 2K–16K e estimativa heurística; calibração física de Zyphon permanece pendente no documento. | Não converter alvo de contexto em capacidade garantida do modelo/host. |
| Artifact Workspace | Snapshots/blobs/branches/commits internos para artefatos colaborativos HTML; não substitui Git. | Manter classe `artifact_workspace` distinta de `git_worktree`. |
| Edição cirúrgica | Módulo dedicado de edição existente. | Reutilizar mecanismo existente; validar por hash/precondições na integração futura. |
| Supervisor de tarefa | `generation_guard` protege geração; não comprova supervisão completa de toda tarefa/tool loop. | Supervisor de ciclo/tarefa permanece requisito futuro separado. |
| Skills | Catálogo e runtime do IA Roadmap são referência experimental externa; não foi identificado runtime de Skill de produção neste baseline IAlocal. | Não declarar seleção/execução de Skills integrada. |
| Knowledge/RAG | Biblioteca/UI e anexos existem, mas não foi identificado no baseline um Knowledge Engine com ingestão/versionamento híbrido nos contratos aqui definidos. | Biblioteca documental/RAG governado é evolução, não capacidade afirmada. |
| Voz | UI de voz global; `/v1/speech` aceita `voice_id` por requisição em lista validada. Perfil por agente não está conectado. | Perfil poderá referenciar voz; configuração individual continua pendente de integração. |
| Codehub | Fundação Git integrada na `main` pela PR #309: registro, worktrees, stage/commit explícitos e checkpoints; SQLite v2 guarda metadados operacionais. | Os contratos v0.2.0 ainda são uma camada de validação de intercâmbio; não existe persistência de grants nem integração de escrita dos agentes. |

### 13.1 Estado de versão e baseline atual

No baseline deste ciclo, o Agent declara `0.31.48` e o manifesto de ambiente declara a mesma versão do Agent, com manifesto `1.0.54`. A fundação Codehub já está integrada no commit `9f02f0956695f23deda24ee35b868d3a9e4b51a7`. O validador de contratos desta entrega é um módulo isolado, empacotado como suporte, e não altera rotas ou comportamento do Agent Runtime.

## 14. Migração e compatibilidade

A evolução deve ocorrer por adaptadores e passos explícitos:

1. preservar o formato legado e o comportamento team-only até que o contrato novo seja implementado;
2. introduzir leitores/validadores versionados sem alterar permissões;
3. mapear perfis legados para o novo envelope, mantendo valores originais e proveniência;
4. tratar `tools` somente como preferências legadas e validar cada chamada no broker;
5. separar estado de projeto, tarefa, memória, workspace de artefato e repositório Git;
6. migrar registros de conhecimento com hashes e proveniência; índices derivados podem ser reconstruídos;
7. tornar migrações idempotentes, transacionais, auditadas e reversíveis;
8. nunca apagar histórico ou dados do usuário para “normalizar” uma migração.

Mudança incompatível exige plano de migração, cópia/checkpoint, relatório de cobertura, tratamento de erros e caminho de rollback.

## 15. Critérios de aceitação da consolidação

A etapa documental só poderá ser considerada pronta para revisão quando:

- [ ] termos Modelo, Perfil, Papel, Skill, Capability, Tool, Grant, Project, Repository, Workspace, Task e Library não forem usados como sinônimos;
- [x] schema versionado v0.2.0 cobre os objetos centrais, incluindo PatchProposal, PatchApplyReceipt e VerificationReport, e rejeita campos desconhecidos;
- [ ] perfil, Skill e biblioteca não puderem conceder permissões;
- [ ] grant estiver limitado por principal, operação, projeto, tarefa, workspace, snapshot, recurso e validade;
- [ ] Tool Manifest declarar entrada/saída, risco, efeitos e limites;
- [ ] Task/WorkPackage tiver dependências, acceptance criteria, estado e orçamento;
- [ ] Project/Repository/Workspace e Git/Artifact Workspace estiverem separados;
- [ ] biblioteca/documento/source/index tiverem identidade, revisão, hash e proveniência;
- [ ] embedding/index revision estiver vinculado à configuração exata de geração;
- [ ] aprovação/ativação de política e documentos depender de principal autorizado;
- [ ] divergências atuais de implementação e documentação estiverem registradas;
- [ ] a especificação distinguir explicitamente proposta, protótipo, implementação, integração e validação.

## 16. Plano de promoção após revisão

| Fase | Entrega | Gate |
|---|---|---|
| A — Contrato | Revisão humana do documento, schemas, enums, compatibilidade e decisões abertas. | Aprovação explícita da especificação. |
| B — Validador | Schema v0.2.0, validador Python sem dependências e testes negativos/fixtures implementados nesta entrega; adaptadores de versão e migração persistente ainda pendentes. | Revisão do contrato, testes de contrato e plano de migração antes de persistência. |
| C — Authority Core | Identity, Policy Gate, Tool Registry/Broker e grants auditáveis. | Testes de negação, escopo, expiração, replay e revogação. |
| D — Task/Project | Task store, checkpoints, worktree manager, event stream e orçamento por tarefa. | Recuperação após falha e isolamento Git. |
| E — Knowledge | Catalog loader, source registry, ingestion, retrieval híbrido e avaliação. | Proveniência, reindexação e benchmark de recuperação. |
| F — Agent Profiles | Registry/editor de perfis, associação de skills/voz/bibliotecas e roteamento. | Compatibilidade, isolamento e permissões server-side. |

Nenhuma fase posterior é autorizada automaticamente por esta tabela.

## 17. Estado da etapa 3.1 — validador de contratos

**Estado:** validador experimental implementado; contrato continua PROPOSTA e NÃO ATIVA.

- O schema v0.1.0 permanece preservado como revisão histórica.
- O schema v0.2.0 é o artefato versionado atual e é empacotado com o Agent.
- `agent/platform_contracts.py` valida envelopes e registros sem dependências externas, com fail-closed para keywords JSON Schema não suportadas.
- O validador cobre os contratos existentes e adiciona PatchProposal, PatchApplyReceipt e VerificationReport.
- Os testes de contrato verificam dados válidos, campos desconhecidos, entidade/registro incompatíveis, hashes, caminhos, precondições de criação/atualização e schemas incompatíveis.
- Não há persistência destes envelopes em SQLite, migração de dados, rota HTTP, execução de patch, emissão de grant ou capacidade nova para agentes.
- Validar um registro comprova apenas sua estrutura. Não autentica principal, não valida snapshot Git, não autoriza ação e não comprova que um recibo corresponde a uma execução real.

A revisão humana do documento e a promoção do contrato para estado aprovado/ativo permanecem pendentes. O validador é uma base técnica da etapa 3.1, não ativação da plataforma.

## 18. Referências canônicas

### IAlocal — baseline auditado
- `agent/agents_runtime.py`
- `agent/ialocal_agent.py`
- `agent/settings_store.py`
- `agent/artifact_workspace.py` e módulos auxiliares
- `agent/artifact_editing.py`
- `agent/chat_context_budget.py`
- `agent/adaptive_token_manager.py`
- `agent/generation_guard.py`
- `pages/agents.html`
- `pages/setup.html`
- `docs/agents-runtime-v1.md`
- `docs/architecture/artifact-workspace.md`
- `docs/adaptive-token-context-manager.md`

### IA Roadmap — snapshot imutável de referência
- `AGENTS.md`
- `architecture/core-contracts.md`
- `architecture/policy-core-and-prompt-assembler.md`
- `architecture/retrieval-policy.md`
- `architecture/diamond-agent-orchestration.md`
- `architecture/agent-skills-catalog.md`
- `architecture/agent-skills-runtime-integration.md`
- `architecture/knowledge-repository-prompt-injector.md`
- `architecture/artifact-intelligence-verification-protocol.md`
- `decisions/ADR-0003-readonly-security-gate.md`
- `knowledge/README.md`

**Proveniência de referência:** snapshot do IA Roadmap em `96d457adad67f63a2bbebf3280108cb58c890520`; digest técnico do pacote fornecido: `74b54b9f72c628a31846f83611203ff0186b1eab8d6dfb8e6737081f596382ba`.

---

**Licença:** este documento é distribuído dentro do repositório IAlocal e acompanha a licença declarada pelo próprio repositório. Licenças de documentos, fontes, modelos, pesos, embeddings e dependências externas permanecem independentes e precisam ser registradas por ativo.
