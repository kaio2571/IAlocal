# IA Engine Core — arquitetura, contratos e plano de integração

**Versão-base da especificação:** 1.0  
**Revisão arquitetural integrada:** 1.1 (2026-12-27)  
**Contrato programático:** \`agent/engine_contracts.py\` · API \`1\`  
**Schema:** \`agent/engine-contracts-v1.schema.json\`  
**Base de implementação:** IAlocal Agent / IA Engine  
**Estado:** contratos fundamentais v1 implementados; revisão 1.1 acrescenta contratos tipados e decisões normativas. Asset Registry, workers, scheduler, trainer, composition runtime e evaluation workers continuam planejados.

---

## 1. Decisão arquitetural

A IA Engine será um ambiente local-first para **construir, transformar, compor, executar, avaliar e evoluir modelos**. Fine-tuning é uma operação, não a definição do produto.

A unidade principal de trabalho é o **experimento reproduzível**. Um experimento liga uma identidade imutável do modelo-base, uma revisão imutável dos dados, uma receita, um provedor, um orçamento de recursos e um perfil de avaliação. O resultado é um conjunto de assets derivados, métricas, evidências e relações de proveniência.

A Engine será implementada como serviços internos com contratos versionados. A interface e as rotas HTTP serão fachadas desses serviços, não a fonte da lógica. Não haverá um segundo catálogo de modelos, segundo runtime de inferência ou segundo gerenciador de GPU.

### Princípios normativos

1. **Contrato antes de implementação:** módulos comunicam-se por tipos e schemas versionados; não por acesso às tabelas internas uns dos outros.
2. **Local-first:** SQLite e armazenamento local por hash formam a instalação mínima. Serviços externos são integrações opcionais.
3. **Imutabilidade de assets:** uma revisão nunca sobrescreve outra. Transformações criam novas revisões.
4. **Proveniência completa:** cada saída deve apontar para suas entradas, transformações, configuração, provedor e experimento.
5. **Base protegida:** adapters e modelos derivados nunca substituem o modelo-base.
6. **Falha fechada:** compatibilidade ausente ou evidência insuficiente resulta em \`unknown\`, não em aprovação presumida.
7. **Backend intercambiável:** a Engine depende de protocolos próprios, não de Unsloth, PEFT, TRL, llama.cpp, vLLM ou MLflow diretamente.
8. **Avaliação independente:** o treinamento não aprova o próprio resultado.
9. **Orçamento compartilhado:** treinamento, inferência, KV cache, desktop e Agents disputam um orçamento coordenado.
10. **Nenhuma execução implícita:** importar um dataset ou instalar um plugin não executa código oriundo do dataset ou do plugin.

## 2. Planos e fronteiras

\`\`\`text
CONTROL PLANE
  IA Engine Orchestrator
    Projects / Experiments / Jobs / Provider Registry
    Data Studio / Training Studio / Composition / Evaluation
                       |
                       v
EXECUTION PLANE
  Data Workers | Training Providers | Composition Providers
  Inference Providers | Evaluation Providers | Export Providers
                       |
                       v
PERSISTENCE PLANE
  Asset & Experiment Registry
  SQLite metadata + append-only events
  Content-addressed Object Store
  Provenance / Lineage Graph
                       |
                       v
SHARED PLATFORM SERVICES
  Hardware Capability Manager
  Resource Coordinator
  Existing IAlocal runtimes, lifecycle and telemetry
\`\`\`

### 2.1 Control plane

O control plane valida contratos, constrói planos, agenda jobs, aplica políticas e acompanha estados. Ele não carrega pesos nem executa kernels no processo HTTP. Uma operação longa cria um job persistente e delega a um worker.

Responsabilidades:
- manter projetos, experimentos e receitas;
- descobrir provedores declarados e resolver capabilities;
- construir DAGs de dados, treino, composição, avaliação e exportação;
- executar preflight e política de admissão;
- emitir eventos e estados duráveis;
- aprovar ou rejeitar a promoção de variantes.

### 2.2 Execution plane

Cada backend é um provider que implementa um contrato versionado. Os workers executam em processos isolados, com ambiente e dependências fixados. O provider reporta capabilities e evidências; ele não pode declarar compatibilidade do próprio hardware sem passar pelos probes da Engine.

Categorias de providers:
- \`data_transform\`
- \`training\`
- \`composition\`
- \`inference\`
- \`evaluation\`
- \`export\`

### 2.3 Persistence plane

O plano persistente não é um único depósito. Ele contém stores com garantias diferentes:

- **Metadata Store (SQLite inicialmente):** identidades, revisões, projetos, configurações, permissões, estados desejados, relações e índices transacionais.
- **Artifact Store:** bytes imutáveis endereçados por conteúdo (SHA-256), com escrita atômica, verificação e política de retenção.
- **Execution History:** jobs, tentativas, transições, checkpoints, eventos de domínio e dados necessários à recuperação após reinício.
- **Telemetry Store:** amostras de alta frequência, séries temporais, traces e métricas operacionais; não deve transformar cada leitura de sensor em evento transacional do Registry.
- **Lineage Graph:** relações direcionadas entre origens, revisões, splits, experimentos, checkpoints, adapters, composições e relatórios.

O Registry guarda identidade e metadados; o Object Store guarda bytes; Execution History permite recuperar operações; Telemetry permite observar comportamento. Observability atravessa os três planos: correlation IDs ligam API, jobs, workers, artefatos e traces.

Não gravar grandes pesos, datasets e checkpoints como blobs SQLite na arquitetura final. A implementação do Dataset Manager da PR #450 é uma primeira etapa, não o destino do armazenamento.


### 2.4 Sete subsistemas lógicos

A organização de produto e domínio terá sete subsistemas. Eles são fronteiras lógicas, não sete processos, sete serviços obrigatórios ou sete abas de interface.

| Subsistema | Responsabilidade primária | Inclui |
|---|---|---|
| **01 — Core & Component Infrastructure** | Identidade, contratos, capability discovery, dependências, permissões, ciclo de vida, registries e extensibilidade | Component Registry, manifests, policy engine, API/SDK contracts |
| **02 — Computational Systems** | Objetos computacionais que serão desenvolvidos ou executados | Model System, weights, tokenizers, adapters, quantized models, architecture definitions e runtime adapters |
| **03 — Execution Infrastructure** | Onde, quando e sob quais limites as operações acontecem | Worker Runtime, scheduler, resource estimator/admission/monitor, inference e training execution |
| **04 — Composition Systems** | Sistemas executáveis compostos por componentes, assets e decisões | Tool System, Workflow Engine, Agent Runtime, multimodal systems e Composition Engine |
| **05 — Context & Knowledge** | Contexto persistente e recuperação de conhecimento | Memory, retrieval, RAG, knowledge graph e Context Compiler |
| **06 — Experiment & Evolution** | Preparar dados, produzir variantes, medir resultados e preservar evolução | Data Engine, Training Engine, Experiment Registry, Evaluation Engine e Promotion |
| **07 — Architecture & Compiler Lab** | Definir, transformar, otimizar e implementar estruturas computacionais | Architecture Graph, IR adapters, MLIR integration, PyTorch Export, custom operators e kernels |

Data Engine é um domínio do subsistema Experiment & Evolution, mas seus assets e revisões usam os contratos comuns do Core. Architecture Lab publica definições como Computational Assets; Execution Infrastructure executa essas definições por providers. A separação não duplica registries nem runtimes.

### 2.5 Quatro categorias de objetos — sem UniversalComponent

O Core reconhece categorias com semânticas diferentes:

1. **Executable Component:** código ou implementação carregável, como runtime adapter, tool, operator, transformer, evaluator ou connector. Pode ter instalação, ativação, sandbox e execução.
2. **Computational Asset:** bytes ou estrutura imutável, como pesos, tokenizer, dataset, checkpoint, adapter, quantized model e model bundle. Não é carregado nem executado por um ciclo de vida genérico.
3. **Executable System:** composição que possui comportamento e estado próprio, como agente, workflow, aplicação multimodal ou sistema multiagente.
4. **Architecture Definition:** definição estrutural de operações tensoriais/computacionais, tipos, conexões e constraints. É um artefato de projeto/compilação, não uma tarefa em execução.

Todos podem compartilhar identidade, revisão, proveniência e eventos. Apenas os objetos que precisam executar implementam interfaces executáveis específicas. O Core não criará um UniversalComponent com métodos obrigatórios como install/start/load/run para entidades incompatíveis.

### 2.6 Ciclos de vida ortogonais

O estado de um objeto não será representado por uma enumeração monolítica. O contrato LifecycleSnapshot mantém cinco dimensões independentes:

| Dimensão | Estados |
|---|---|
| Validation | draft, validating, validated, rejected |
| Installation | absent, installing, installed, uninstalling, failed |
| Availability | enabled, disabled, quarantined |
| Execution | stopped, starting, ready, running, stopping |
| Health | unknown, healthy, degraded, unhealthy |

Cada dimensão possui seu próprio grafo de transições. JobState permanece separado: a falha de uma tentativa de execução não implica que o componente esteja defeituoso. Um objeto pode estar validado, instalado, desabilitado, em processo de drenagem e degradado sem que esses fatos sejam comprimidos em um status contraditório. Regras de admissão podem proibir novas execuções em estados específicos, sem apagar o estado observado.

Quarantined é uma decisão de disponibilidade, não uma categoria de validação. Sair da quarentena exige revisão explícita, nova evidência e evento auditável; falha de health não deve reabilitar automaticamente um componente.

### 2.7 Três grafos, três semânticas

A infraestrutura pode compartilhar renderer, transporte, versionamento e mecanismos de diff, mas os grafos permanecem separados:

- **WorkflowGraph:** fluxo externo de operações, dependências, branches, retries, compensações e pontos de checkpoint. A execução pode compilar um plano DAG, mas a definição de workflow não precisa ser reduzida a um DAG sem controle de fluxo.
- **AgentGraph:** ciclos de decisão, estado conversacional, planejamento, delegação, aprovação e uso de ferramentas. Um agente pode solicitar ou criar workflows e subtarefas sob suas permissões e quotas.
- **ArchitectureGraph:** operações tensoriais/computacionais, valores, tipos, shapes, regiões e constraints. É consumido por exporters/compilers e providers de execução.

Não compartilhar um único schema semântico entre eles. As arestas de WorkflowGraph não são operações de tensor; arestas de AgentGraph não são dependências determinísticas de workflow.

### 2.8 Orquestração: Workflow, Agent e Coordinator

- **Workflow Engine:** garante estado durável de operações externas, retries, timeouts, cancelamento, checkpoint, compensação e retomada.
- **Agent Runtime:** mantém o loop de decisão e pode planejar, decompor, pedir ferramentas ou solicitar workflows. Não deve ficar restrito a uma sequência estática desenhada previamente.
- **Orchestration Coordinator:** aplica políticas e recursos entre os dois: converte pedidos de agentes em ExecutionRequests, valida capacidades/permissões, correlaciona jobs e registra resultados.

O Agent pode propor uma operação, mas não concede suas próprias permissões, não escolhe paths arbitrários nem contorna o scheduler. A autonomia é limitada pelo contrato e pela policy efetiva.

### 2.9 API, SDK, eventos e observabilidade são transversais

API/SDK, storage adapters, security, provenance, versioning, event delivery e observability atravessam os sete subsistemas. Não são subsistemas isolados nem serviços que precisam ser implantados separadamente.

EngineEvent representa um fato de domínio durável e ordenado. TelemetrySample representa uma observação de alta frequência (por exemplo, VRAM, temperatura, token throughput ou utilização). Logs/traces correlacionam atividades. Misturar telemetria de sensores no Event Store aumenta o volume transacional e prejudica a semântica do histórico.

## 3. Mapeamento com o IAlocal existente

A Engine deve integrar-se aos componentes abaixo. Esta tabela distingue capacidades existentes de lacunas; não atribui a um módulo uma função que ele ainda não oferece.

| Componente existente | Responsabilidade que permanece | Lacuna que a IA Engine passa a cobrir |
|---|---|---|
| \`universal_model_catalog.py\` | Descoberta e metadados de modelos de fontes externas | Não é o registry de artefatos produzidos localmente; a Engine mantém identidade/revisão e derivações |
| \`architecture_resolver.py\` | Resolver família, arquitetura e caminhos candidatos a partir de metadados | Capability real de adapter/runtime precisa de verificação adicional |
| \`adaptive_memory_controller.py\` | Planejar KV cache, contexto e admissão de inferência | Não representa memória de treino nem reservas multi-job |
| \`gpu_resource_manager.py\` | Telemetria AMDGPU, VRAM, atividade, temperaturas e parâmetros conservadores de inferência | É read-only e não reserva VRAM; não pode ser tratado como scheduler |
| \`model_runtime_lifecycle.py\` | Serializar gerações em andamento contra troca/descarga de runtime | Não arbitra treinamento, composição ou múltiplos workers |
| \`ollama_runtime_tuning.py\`, \`llama_cpp_runtime.py\`, \`rustingstrata_runtime.py\` | Adaptadores e lifecycle dos runtimes atuais | Devem ser expostos por um contrato InferenceProvider estável |
| \`team_execution_runtime.py\` | Orquestração da equipe de Agents | Reutilizar padrões de DAG/estado quando apropriado, sem acoplar a Engine ao domínio de agentes |
| \`http_router.py\`, \`openai_compat.py\`, \`ialocal_agent.py\` | Entrada HTTP, roteamento e autorização existentes | A Engine expõe serviços internos; o Agent continua como fachada |
| \`model_studio.py\` (PR #450) | Importação JSONL textual, normalização e registry local inicial | Evoluir para dados universais versionados, Object Store, proveniência e splits |
| \`pages/engine.html\`, \`assets/model-studio.js\` (PR #450) | Superfície inicial de observabilidade/importação | UI futura será consumidora dos contratos; novos fluxos visuais aguardam o núcleo |

### Limites atuais que afetam o desenho

- \`gpu_resource_manager.read_snapshot()\` coleta telemetria e calcula margens de VRAM; o módulo declara que não reserva VRAM.
- \`adaptive_memory_controller\` calcula orçamento de KV/contexto para inferência; não conhece ativações, optimizer states ou checkpoints de treinamento.
- \`model_runtime_lifecycle\` controla leases de geração e troca de runtime, não leases de treino.
- \`universal_model_catalog\` descobre modelos externos, mas não governa adapters, datasets e experimentos produzidos pelo usuário.
- O Dataset Manager atual aceita ChatML, Alpaca e ShareGPT e normaliza para mensagens textuais. Ele ainda não preserva o arquivo original, não oferece splits versionados e não tem envelope universal multimodal.

Essas lacunas devem ser preenchidas por serviços novos que reutilizam os componentes atuais, sem duplicar as suas responsabilidades.

## 4. Módulos lógicos do núcleo

Os módulos são fronteiras de domínio; nem todos precisam virar um arquivo próprio imediatamente. A primeira implementação usa \`engine_contracts.py\` como contrato comum para impedir APIs divergentes.

| Módulo lógico | Dono dos dados | API principal | Dependências permitidas |
|---|---|---|---|
| Engine Contracts | Schemas e tipos versionados | records, protocols, state transitions | Standard Library |
| Project Service | Project IDs e configuração | create/get/list project | Registry |
| Asset Registry | Asset identity, revisions e relações | register/get/list/lineage | SQLite + Object Store |
| Object Store | Blobs imutáveis | put/read/verify/delete-by-policy | Filesystem local |
| Data Engine | Sample records, splits, transforms e quality reports | ingest/transform/validate/split/export | Registry + Object Store + Data Providers |
| Provider Registry | Manifestos e capability evidence | discover/validate/enable/disable | Contracts + allowlist |
| Hardware Capability Manager | Hardware fingerprint e probes | inspect/probe/capabilities | Telemetria existente + probes isolados |
| Resource Coordinator | Admissões e leases | snapshot/plan/admit/renew/release | GPU manager + AMCS + lifecycle |
| Experiment Orchestrator | DAG, job state e event log | plan/submit/poll/cancel/recover | Todos os serviços |
| Training Engine | Training runs e checkpoints | preflight/start/status/cancel | Training Providers + Resource Coordinator |
| Composition Engine | Composition plans e derivados | compatibility/compose/export | Adapter Registry + Composition Providers |
| Inference Bridge | Preview sessions | preflight/load/preview/unload | Runtime Providers + lifecycle |
| Evaluation Engine | Suites, baselines e reports | compare/evaluate/approve | Evaluation Providers + Registry |
| Promotion Service | Estados de aprovação de assets | promote/reject/rollback | Evaluation + Registry |

### O que não fazer

- Não criar \`EngineGpuManager\` paralelo ao \`gpu_resource_manager\`.
- Não criar um segundo catálogo para os modelos publicados nos hubs.
- Não acoplar \`TrainingRecipe\` a um objeto \`SFTConfig\` do TRL.
- Não permitir que providers escrevam diretamente nas tabelas do Registry.
- Não usar chamadas HTTP internas para comunicação entre módulos no mesmo processo.
- Não deixar o frontend decidir compatibilidade, orçamento ou promoção.

## 5. Contratos de dados

Os contratos de referência estão em:
- \`agent/engine_contracts.py\`
- \`agent/engine-contracts-v1.schema.json\`

A versão do schema deve ser gravada em todos os assets e jobs. Alterações incompatíveis exigem novo major ou migração explícita. Campos desconhecidos devem ser rejeitados nos payloads de escrita, para impedir perda silenciosa de significado.

### 5.1 Canonical Data Engine

Alpaca, ShareGPT, ChatML, documentos, código e futuros formatos multimodais são **formatos de entrada**, não formatos permanentes de armazenamento.

O envelope canônico v1 contém:

\`\`\`text
CanonicalSample
  sample_id
  schema_version
  kind
  segments[]
    segment_id
    sequence_index
    speaker?
    modality
    content | artifact_ref | structured_data
    label? (chosen / rejected / context / reference)
  provenance
    source_asset_id
    source_record_id
    source_sha256
    importer_provider_id
    transform_ids[]
    generated_by_model?
    generation_prompt_sha256?
  metadata
\`\`\`

Tipos iniciais de sample: \`conversation\`, \`instruction\`, \`completion\`, \`preference_pair\`, \`code\`, \`document\`, \`classification\` e \`multimodal\`.

Modalidades de segmento: \`text\`, \`code\`, \`image\`, \`audio\`, \`video\`, \`structured\` e \`tool_call\`. Payloads binários referenciam blobs do Object Store; não devem ser copiados para JSONL como grandes strings base64.

Regras:
- A origem bruta é um asset imutável separado da revisão normalizada.
- Cada transformação produz uma nova revisão e um novo hash; nunca altera a origem.
- O exemplo mantém identificador lógico de origem e cadeia ordenada de transformações.
- Preference pairs precisam preservar a distinção \`chosen\` / \`rejected\`.
- Tool calls são dados estruturados, não texto arbitrário tratado como execução.
- Media assets são referências a blobs validados; leitura do conteúdo não executa código.
- Metadados não substituem a proveniência e não podem sobrepor hashes calculados pela Engine.

**Qualidade não significa descarte automático.** Cada regra deve classificar como aprovado, suspeito ou rejeitado, com reason codes, métrica, versão do detector e evidência. O usuário pode revisar exemplos suspeitos e reverter uma decisão.

Deduplicação:
- exata: hash dos segmentos canônicos;
- aproximada: fingerprint versionado, limiar configurável e indicação de possível duplicata;
- contradição: relação de conflito/revisão humana, não exclusão automática.

Splits:
- train/validation/test são assets derivados com hashes próprios;
- o split ocorre antes de geração sintética ou ajuste de hiperparâmetros;
- agrupamento por conversa, origem, documento ou entidade impede vazamento;
- o test set congelado não pode alimentar treino, geração sintética ou seleção de checkpoint.

A proveniência da licença é declaratória: origem/licença informadas não são validação jurídica, consentimento ou prova de titularidade.

### 5.2 AssetRef e content-addressed storage

Um Asset tem identidade lógica e múltiplas revisões. Cada revisão resolve para um ou mais \`ArtifactRef\`:

- \`asset_id\`: identidade estável do asset;
- \`revision\`: revisão imutável;
- \`sha256\`: hash dos bytes;
- \`size_bytes\` e \`media_type\`;
- \`object_key\`: \`sha256/ab/<digest>\`.

O Object Store deve:
1. criar diretórios privados;
2. escrever em arquivo temporário e fazer rename atômico;
3. calcular hash durante a gravação;
4. recusar symlink traversal e colisão de conteúdo divergente;
5. verificar digest e tamanho em leitura/exportação;
6. nunca executar nem importar conteúdo;
7. aplicar retenção explícita e auditada a checkpoints/logs temporários.

O SQLite armazena metadados e referências, não o payload dos modelos e datasets.

### 5.3 AdapterManifest

Todo adapter deve registrar:
- adapter id e revisão;
- método (LoRA, QLoRA, DoRA, IA3 etc.);
- quantização e precision efetivamente usadas;
- task type do adapter;
- formato do artefato;
- identidade completa do modelo-base;
- hash de config, tokenizer e pesos-base quando disponível;
- target modules;
- rank/alpha e parâmetros específicos do método;
- dataset revision e split hashes;
- recipe hash;
- versões de frameworks, kernels e provider;
- hashes de todos os arquivos de saída.

Adapter sem fingerprint completo do modelo-base pode ser armazenado, mas sua compatibilidade será \`unknown\`. Não pode ser promovido para um fluxo automático de composição.

### 5.4 ExperimentSpec

O experimento é um snapshot imutável de entradas:
- Project ID;
- ModelIdentity;
- DatasetRevisionRef;
- TrainingRecipe;
- Training Provider ID;
- HardwareBudget;
- Evaluation Profile ID;
- seed.

Alterar recipe, dataset, base model, provider ou budget cria outra tentativa/experimento ou uma nova revisão explícita. O job não deve consultar “a versão mais recente” de um asset depois de iniciado.

## 6. Provider / plugin contract

Provider é uma implementação confiável de um contrato versionado, não um script arbitrário anexado ao modelo.

### Manifesto obrigatório

\`ProviderDescriptor\` declara:
- provider id, versão e API contract version;
- tipo do provider;
- capabilities e métodos;
- famílias de arquitetura suportadas;
- hardware targets;
- readiness;
- trust level;
- evidence IDs;
- entrypoint opcional.

Readiness:
- \`unavailable\`: dependência/ambiente ausente;
- \`candidate\`: caminho tecnicamente plausível, ainda não homologado;
- \`validated\`: testes de operação e versão aprovados, com evidências;
- \`disabled\`: administrativamente desativado.

Um provider marcado \`validated\` sem evidence IDs é inválido. Provider untrusted nunca pode declarar-se validado.

### Interfaces de domínio

- \`TrainingProvider\`: \`descriptor\`, \`preflight(ExperimentSpec)\`, \`start(ExperimentSpec, ProviderJobContext)\`, \`poll(job_id)\`, \`cancel(job_id)\`.
- \`InferenceProvider\`: \`descriptor\`, \`preflight(base, adapters)\`, \`preview(base, adapters, prompt)\`.
- \`CompositionProvider\`: \`descriptor\`, \`validate(adapters)\`, \`compose(adapters, composition_recipe)\`.
- \`EvaluationProvider\`: \`descriptor\`, \`evaluate(baseline, candidate, evaluation_profile)\`.
- \`DatasetTransformer\`: \`descriptor\`, \`transform(source_artifact, transform_spec)\`.
- \`ArtifactStore\`: \`put\`, \`read\`, \`verify\`.
- \`ResourceCoordinator\`: \`snapshot\`, \`admit\`, \`release\` (futuro: \`renew\`).

Os protocolos iniciais estão tipados em \`engine_contracts.py\`. O provider recebe artefatos já resolvidos e um workspace criado pela Engine. Não recebe SQL connection, segredo do Agent, acesso arbitrário ao filesystem ou um shell command escolhido pelo modelo.

### Descoberta e confiança

- Não importar entrypoints apenas porque aparecem num manifesto encontrado no disco.
- Providers built-in são allowlisted no pacote do Agent.
- Providers locais requerem habilitação explícita, versão e hashes registrados.
- Código de provider roda em worker isolado, com permissões mínimas e diretório de saída controlado.
- Dados de dataset, model cards, tokenizer files e pesos não são plugins executáveis.
- Download de provider exige origem, hash e licença registrados; instalação nunca ocorre silenciosamente durante um preflight.

## 7. Compatibility & Composition Engine

Compatibilidade possui três eixos separados:

1. **Estrutural:** adapter e base correspondem?
2. **Runtime:** o provider e a versão conseguem carregar/combinar esse formato no hardware escolhido?
3. **Qualidade:** a combinação realmente melhora ou preserva o comportamento?

Status único, com checks anexados:
- \`compatible\`: todos os fingerprints e verificações estruturais/runtime necessários passaram;
- \`conversion_required\`: uma conversão declarada e testável é necessária;
- \`incompatible\`: existe conflito impeditivo (base, arquitetura, forma de tensor, módulos ou formato);
- \`unknown\`: faltam hashes, metadados, probe ou evidência.

### Ordem de verificação

1. Identidade do modelo-base: model id, revision, architecture, config hash, tokenizer hash e weights hash.
2. Método do adapter e tipo/tuner compatível.
3. Target modules presentes no modelo e nomes resolvidos sem inferir por display name.
4. Shape/dimensão de tensores, rank, alpha, bias e embedding/tokenizer vocabulary.
5. Quantização, dtype, kernels e versão do provider.
6. Formato do adapter e suporte de conversão.
7. Capacidade do runtime selecionado.
8. Estimativa de memória e número de adapters residentes.

Um base model com nomes iguais mas hashes ausentes é \`unknown\`, não \`compatible\`. Modelos com arquitetura igual, mas pesos ou tokenizer diferentes, são incompatíveis para composição direta.

### Evidência atual do ecossistema

- PEFT \`PeftMixedModel\` permite misturar tipos de adapter somente quando eles pertencem ao conjunto de tipos compatíveis. O uso principal é inferência; treinamento de mixed adapters não é recomendado e o modelo misto não oferece salvar/carregar diretamente como artefato único. <https://huggingface.co/docs/peft/developer_guides/mixed_models>
- PEFT oferece fusão ponderada e métodos como TIES, DARE e SVD. \`cat\` soma ranks e pode elevar o consumo de memória; uma fusão não é evidência de ganho de qualidade. <https://huggingface.co/docs/peft/main/developer_guides/model_merging>
- llama.cpp pode carregar vários adapters LoRA e aplicar escalas por requisição. Requisições com combinações diferentes de LoRA deixam de ser agrupadas no mesmo batch, com possível perda de desempenho. <https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md>
- vLLM limita o número/rank dos adapters residentes conforme configuração. O carregamento dinâmico em runtime é desabilitado por padrão e a documentação o classifica como operação insegura para clientes não confiáveis. <https://docs.vllm.ai/en/latest/features/lora/> · <https://docs.vllm.ai/en/stable/usage/security/>

### Dois modos distintos de composição

**Runtime mix:** ativa adapters separados em tempo de inferência, com escalas individuais. Mantém reversibilidade, mas ocupa memória/slots e depende do provider.

**Materialized merge:** produz um novo adapter ou modelo derivado. Requer identidade da base, método e hiperparâmetros do merge, hash do resultado e nova avaliação. Nunca altera os inputs.

O grafo visual é uma projeção da proveniência e do composition plan, não uma operação em si. Cada aresta de proveniência referencia revisões exatas de origem/destino e o hash do manifesto correspondente; não aponta apenas para IDs lógicos de assets.

O Registry emitirá eventos append-only por aggregate, com sequência, payload, timestamp com timezone, SHA-256 do evento e hash do evento anterior. A cadeia permite detectar alteração de payload ou remoção intermediária; o serviço de Registry deverá validar também a continuidade das sequências durante leitura e recuperação.

## 8. Training Engine

O primeiro executor será SFT + LoRA; QLoRA é segundo caminho após homologação do stack; métodos avançados entram como providers adicionais.

### Contrato do job

\`\`\`text
TrainingJob
  job_id
  experiment_spec_snapshot
  provider_descriptor_snapshot
  preflight_report
  resource_admission
  state + append-only events
  checkpoint policy
  cancellation state
  output artifact refs
  metrics / logs / hardware telemetry
\`\`\`

Estados:
\`draft → queued → preflight → running ↔ checkpointing → succeeded\`

Transições laterais:
- \`queued/preflight → cancelled | rejected | failed\`
- \`running/checkpointing → cancelling → cancelled | failed\`
- estados terminais não podem voltar a executar; retry cria nova tentativa vinculada ao experimento pai.

O contrato em Python impede transições ilegais. O manifesto de adapter registra quantização/precision, e o gate de promoção recusa métricas sem hashes de evidência.

### Isolamento de execução

- Um worker por job ou pool explicitamente controlado.
- Ambiente virtual/container específico e packages versionados.
- Sem instalar packages no Python principal do Agent.
- Shell genérico e código vindo do dataset não são executados.
- Sem rede por padrão; downloads precisam passar pelo Model/Asset Manager.
- Diretórios e checkpoints privados, hashes verificados.
- Cancelamento cooperativo, timeout, captura de sinais, cleanup e retomada a partir de checkpoint validado.
- Logs estruturados, sem despejar segredos, prompts sensíveis ou dados pessoais.
- GPU fallback para CPU nunca é silencioso.

## 9. Hardware Capability Manager & Resource Coordinator

O Hardware Capability Manager não deve responder apenas “a GPU existe”. Ele produz uma matriz de capabilities com evidência:

| Nível | Significado |
|---|---|
| Detected | hardware/driver identificado |
| Backend present | runtime/framework instalado e enumerando o device |
| Candidate | matriz upstream ou versão declara o alvo, mas faltam provas locais |
| Kernel validated | operações usadas passaram por testes funcionais e numéricos |
| Training validated | forward, backward, optimizer, checkpoints e inferência de retorno passaram |
| Runtime validated | provider e fluxo final passaram no hardware e versão exatos |

A evidência deve registrar hardware fingerprint, PCI IDs, target reportado pelo runtime, driver, ROCm/CUDA/Vulkan, versões de framework/kernels, data, resultado, stdout/metrics relevantes e hashes do teste.

### Testes mínimos antes de homologar treinamento

1. GPU correta enumerada no processo e sem fallback CPU.
2. Tensores e kernels com saídas numéricas comparadas, não apenas exit code.
3. Operações de quantização/dequantização quando aplicável.
4. Forward, backward, gradients, grad norm e loss finitos.
5. optimizer step realmente altera parâmetros treináveis.
6. checkpoint grava, valida, recarrega em novo processo e faz inferência.
7. OOM/timeout/cancelamento deixam runtime e registry consistentes.
8. Temperatura, VRAM e RAM respeitam limites do computador.

### Resource Coordinator

O coordenador unifica:
- RAM disponível/pressão de memória;
- VRAM livre/ocupada e margem de segurança;
- CPU threads;
- device targets e kernels;
- inferências ativas, modelos residentes e KV cache;
- temperatura/telemetria;
- prioridade e política de interrupção.

A primeira fase usa admissão **consultiva** baseada no snapshot atual. Ela não promete reserva física. Para oferecer reserva efetiva, o mesmo ledger/lease precisa ser consultado por treinamento, inferência, descarga de modelos e outros consumidores. Antes disso, reservas simultâneas seriam apenas estimativas sujeitas a race conditions.

Políticas:
- \`never_disrupt\`: não desalocar inferência em execução;
- \`share_if_safe\`: admitir apenas com margem suficiente e capacidade validada;
- \`pause_inference\`: transição explícita e auditável antes de tomar recursos;
- sem margem ou evidência: rejeitar ou agendar, nunca consumir tudo por otimismo.

### Situação do Zyphon

A RX 5700 XT é RDNA1 \`gfx1010\`. A arquitetura permanece candidata para experimentos específicos, mas não há homologação local de treinamento Linux nesta fase. Wheels ROCm mais recentes para gfx1010 e a matriz TheRock justificam investigar QLoRA; não provam a operação integral do stack. Unsloth documenta GPUs Radeon mais novas nas faixas oficiais e mantém a RX 5700 XT fora da matriz de suporte de produção; o issue específico de RDNA1 demonstra um caminho Windows, não uma validação Linux bare-metal.

Fontes:
- <https://github.com/ROCm/TheRock/blob/main/SUPPORTED_GPUS.md>
- <https://huggingface.co/docs/bitsandbytes/main/installation>
- <https://unsloth.ai/docs/get-started/install/amd>
- <https://github.com/unslothai/unsloth/issues/11614>

## 10. Evaluation Engine e promoção

Avaliação acontece fora do provider de treino. Cada avaliação salva:
- identidade do baseline e do candidato;
- hashes de prompts, datasets e suites;
- template/tokenizer e parâmetros de geração;
- versões do evaluator e hardware;
- métricas, amostras, evidências e regressões;
- decisão e reviewer quando houver gate humano.

Três camadas:
1. **Automática:** schemas, parsers, testes de código, execução de ferramentas em sandbox, métricas objetivas.
2. **Comparativa:** baseline vs candidate nos mesmos prompts, settings e holdout congelado.
3. **Humana:** rubrica cega e revisão estratificada.

LLM-as-a-judge é evidência auxiliar, nunca autoridade única de promoção. Loss menor não garante qualidade superior. Teste de regressão obrigatório para capacidades que o usuário quer preservar.

Decisões:
- \`promote\`: métricas e gates obrigatórios passaram, cada métrica possui hash de evidência, sem regressões bloqueantes;
- \`reject\`: regressão ou integridade violada;
- \`human_review\`: evidência insuficiente para decisão automática;
- \`inconclusive\`: amostra/variância não permitem decisão.

Promotion cria uma nova revisão no Registry; não altera o modelo-base ou o adapter de origem. Rollback aponta para a revisão anterior.

## 11. Asset & Experiment Registry

Entidades essenciais:

| Entidade | Identidade | Conteúdo imutável |
|---|---|---|
| Project | project_id | configuração e membros |
| Asset | asset_id | tipo, dono e tags |
| AssetRevision | asset_id + revision | manifest + ArtifactRefs |
| DatasetRevision | dataset_id + revision | canonical samples, splits e lineage |
| ProviderSnapshot | provider_id + version | descriptor + evidence hashes |
| Experiment | experiment_id | spec e relação com tentativas |
| JobAttempt | job_id | inputs e configuração resolvida |
| Checkpoint | asset_id + revision | pesos e training state |
| Adapter | asset_id + revision | adapter manifest + weights |
| Composition | asset_id + revision | inputs, scales, method e output |
| EvaluationReport | report_id | baseline, candidate, metrics e decisão |
| EngineEvent | event_id | evento append-only |

SQLite mantém índices e metadados. Os objetos são conteúdo endereçado por hash. Toda relação de lineage deve ser navegável em ambas as direções: origem → derivados e derivado → origens.

Eventos não são editados: correções geram eventos compensatórios. Reabrir um experimento não sobrescreve a tentativa anterior.

### Integrações opcionais

- **MLflow:** adaptador opcional para exportar runs, parâmetros, métricas e artefatos. Seu Tracking Server suporta SQLite e artifact stores separados; a Engine não precisa executá-lo como serviço obrigatório. <https://mlflow.org/docs/latest/tracking/server/> · <https://mlflow.org/docs/latest/ml/tracking/artifact-stores/>
- **DVC:** adaptador opcional para pipelines e versionamento content-addressed, experimentos e cache reprodutível. A Engine mantém seu formato interno e não exige DVC CLI para importar ou treinar. <https://doc.dvc.org/user-guide/pipelines/defining-pipelines> · <https://doc.dvc.org/user-guide/experiment-management/running-experiments>

## 12. Internal APIs e fachada HTTP

Os contratos Python são internos e síncronos no limite de serviço; trabalho longo sempre retorna job handle. Não criar microserviços locais para módulos do mesmo processo.

| Serviço | Operações internas |
|---|---|
| Projects | \`create_project\`, \`get_project\`, \`list_projects\` |
| Assets | \`register_asset\`, \`get_asset\`, \`list_revisions\`, \`verify_artifact\`, \`get_lineage\` |
| Data | \`ingest\`, \`transform\`, \`validate\`, \`create_splits\`, \`export_projection\` |
| Providers | \`discover\`, \`describe\`, \`preflight\`, \`enable\`, \`disable\` |
| Compatibility | \`compare_base\`, \`validate_adapter\`, \`validate_composition\`, \`plan_conversion\` |
| Resources | \`snapshot\`, \`plan_admission\`, \`admit\`, \`renew\`, \`release\` |
| Experiments | \`create\`, \`plan\`, \`submit\`, \`status\`, \`cancel\`, \`compare\` |
| Composition | \`plan\`, \`compose\`, \`preview\`, \`export\` |
| Evaluation | \`run_suite\`, \`compare_baseline\`, \`report\`, \`approve\`, \`reject\` |

Quando os serviços internos estiverem estáveis, a fachada HTTP usa rotas versionadas sob \`/v1/engine\`:
- \`/projects\`, \`/assets\`, \`/datasets\`, \`/providers\`, \`/compatibility\`;
- \`/experiments\` e \`/experiments/{id}/jobs\`;
- \`/adapters\`, \`/compositions\`, \`/previews\`;
- \`/evaluations\` e \`/promotions\`.

As rotas usam autorização do Agent e schemas estritos. Uploads usam streaming e limites; jamais aceitar path local arbitrário como input. A API pública não expõe load/unload arbitrário de adapters ou shell.

## 13. Primeiro fluxo vertical, com gates entre etapas

\`\`\`text
Source File
   |
   v
Data Engine: ingest -> validate -> canonical revision -> split
   |
   v
Asset Registry: raw + normalized + split hashes + lineage
   |
   v
Experiment Orchestrator: immutable spec + provider snapshot
   |
   v
Hardware preflight + resource admission
   |
   v
Training Provider: adapter + checkpoints + job events
   |
   v
Adapter Registry: manifest + base identity + dataset lineage
   |
   v
Inference Preview: base + adapter, isolated from base runtime
   |
   v
Evaluation Engine: frozen holdout + baseline/candidate + review
   |
   v
Promotion Gate: new revision OR reject + preserve evidence
\`\`\`

Uma etapa só termina quando a próxima consegue consumir o artefato com hash validado. Nenhuma etapa pode “simular” sucesso com estado escrito manualmente.

## 14. Fases de implementação

| Fase | Entrega | Gate obrigatório |
|---|---|---|
| 0 — Architecture Foundation | Contratos, entidades, lifecycle dimensions, segurança, capabilities, resource profiles, pesquisa de IR e arquitetura de integração | Python 3.10/3.12, schemas, migração/aditividade, invariantes e testes de contrato |
| 1 — Persistence Foundation | Metadata Store, Artifact Store, Asset Registry, Execution History e lineage | escrita atômica, hashes, permissões, symlink protection, crash recovery e consultas reversas |
| 2 — Execution Vertical | Worker mínimo, provider real, Resource Estimator/Admission/Monitor e percurso Import Model → Validate → Schedule → Load → Infer → Observe → Evaluate → Preserve | execução real por worker, health check, evidence IDs, medição prevista vs real e restart/recovery |
| 3 — Experiment & Observability | suites de baseline, métricas, repetição, traces, ambiente reproduzível e relatório de regressão | inputs e settings congelados, evidências hashadas, análise de variância e nenhum self-approval |
| 4 — Composition Systems | Tool Contracts, Workflow Engine durável, Agent Runtime bridge e Composition Plan | retries/idempotency, cancelamento, aprovação humana, permissões e graph semantics distintos |
| 5 — Context & Knowledge | Context Compiler, memória/RAG e proveniência do contexto | isolamento por projeto/conversa, source references e orçamento de contexto auditável |
| 6 — Data & Training Studio | Data Engine universal; primeiro LoRA SFT em provider isolado; QLoRA só após homologação | splits protegidos, checkpoint retomável, probes reais, inferência de retorno e comparação com base |
| 7 — Architecture & Compiler Lab | ArchitectureGraph, adapters para MLIR/PyTorch Export, operadores e kernels próprios | round-trip de IR, verificação de tipos/shapes, opcheck/gradcheck e execução numérica validada |
| 8 — Distributed & Ecosystem | workers multi-host, storage remoto opcional, SDK público e providers externos | node loss, network partition, data locality, sharded checkpoint recovery e security boundary por host |

### Congelamento de escopo visual

A aba atual do Model Studio permanece como superfície inicial de datasets/diagnóstico. Novos editores, visualizadores de grafo e controles de treino aguardam:
1. schemas e serviços concluídos;
2. endpoints com teste de contrato;
3. primeiro fluxo vertical que prove transferência real de assets entre serviços.

## 15. Critérios de aceitação do núcleo

### Contracts
- [ ] Python 3.10 e 3.12 importam os contratos sem dependências de ML.
- [ ] JSON Schema valida a estrutura interoperável; validadores Python aplicam também as invariantes semânticas/cross-field que Draft 2020-12 não expressa de forma portátil (ex.: índices de sequência contínuos, chosen/rejected e consistência entre estado e artefatos).
- [ ] O JSON Schema é a camada de forma e interoperabilidade; regras de domínio que dependem da relação entre itens ou do estado do experimento permanecem obrigatórias nos validadores tipados. Uma validação de schema isolada não substitui `CanonicalSample`, `CompatibilityReport`, `JobState` ou os gates do Orchestrator. Campos desconhecidos em operações de escrita são rejeitados.
- [ ] Mudança incompatível exige versão de schema nova.
- [ ] Transições inválidas de jobs falham de forma determinística.

### Assets e Data
- [ ] Source original e revisões derivadas têm hashes independentes.
- [ ] Dataset revision aponta para cada split e transform.
- [ ] Origem → derivado e derivado → origem são navegáveis.
- [ ] Quality report preserva suspeitos/rejeitados e razão.
- [ ] Split evita leakage por grupo de origem e é congelado.
- [ ] Reimportar os mesmos bytes produz identidade/revisão deduplicada sem sobrescrever metadados.

### Providers e Hardware
- [ ] Provider discovery não importa código.
- [ ] Provider não confiável não pode executar ou declarar-se validado.
- [ ] Capability evidence registra versões e hashes do probe.
- [ ] Hardware candidato não é tratado como validado.
- [ ] Budget não se apresenta como reserva rígida se só existe snapshot.
- [ ] Inferência ativa não é interrompida sem política e transição explícitas.

### Training e Orchestration
- [ ] ExperimentSpec resolve versões exatas de modelo, dataset, recipe e provider.
- [ ] Job tem state transitions, cancelamento, retries e checkpoints duráveis.
- [ ] Worker não recebe shell arbitrário ou path fornecido por modelo/dataset.
- [ ] CPU fallback fica explícito.
- [ ] Checkpoint é validado e recarregado em processo novo.

### Composition e Evaluation
- [ ] Base identity divergente resulta em incompatível; hash ausente resulta em unknown.
- [ ] Runtime capability é verificada separadamente da compatibilidade estrutural.
- [ ] Merge cria novo asset, preservando inputs.
- [ ] Baseline e candidato usam os mesmos prompts, template e settings.
- [ ] Promoção exige avaliação e preserva relatório/artefatos.
- [ ] LLM judge nunca é o único aprovador.

### Integração e regressão
- [ ] Sem segunda implementação de catálogo, runtime ou GPU manager.
- [ ] HTTP routes delegam a serviços internos.
- [ ] Todos os serviços novos têm testes de contrato e segurança.
- [ ] CI mantém testes Agent/web existentes sem regressão.
- [ ] Nenhuma dependência externa (MLflow, DVC, vLLM, Unsloth) é obrigatória para o núcleo local.

## 16. Decisões consolidadas (ADR)

- **ADR-001 — Contracts first:** implementar tipos, schemas e critérios antes de ampliar UI e execução.
- **ADR-002 — Universal canonical samples:** ChatML/Alpaca/ShareGPT são adapters de import/export; o registro interno guarda segmentos, modalidades, metadata e provenance.
- **ADR-003 — Source immutable + derived revisions:** nunca destruir a fonte original durante normalização ou limpeza.
- **ADR-004 — SQLite metadata + object store by hash:** preservar a instalação local sem serviço obrigatório e evitar blobs grandes no banco.
- **ADR-005 — Provider APIs owned by IAlocal:** backends externos são intercambiáveis e opcionais.
- **ADR-006 — Three compatibility axes:** estrutura, runtime e qualidade não são a mesma verificação.
- **ADR-007 — Promotion by independent evaluation:** nenhum provider de treino promove seu próprio output.
- **ADR-008 — Resource reservations are honest:** snapshots são consultivos até haver leases comuns em todos os consumidores.
- **ADR-009 — External tracking integrations are optional:** MLflow/DVC podem sincronizar/exportar, não governam o núcleo.
- **ADR-010 — No dynamic untrusted provider loading:** providers são código local confiável, allowlisted e executado fora do processo HTTP.

## 17. Pesquisa técnica consultada

- PEFT mixed adapters: <https://huggingface.co/docs/peft/developer_guides/mixed_models>
- PEFT model merging (TIES/DARE/SVD): <https://huggingface.co/docs/peft/main/developer_guides/model_merging>
- llama.cpp server LoRA adapters e request-level scales: <https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md>
- vLLM LoRA serving: <https://docs.vllm.ai/en/latest/features/lora/>
- vLLM security and dynamic LoRA warning: <https://docs.vllm.ai/en/stable/usage/security/>
- TRL SFT conversational data / assistant-only loss / PEFT: <https://huggingface.co/docs/trl/sft_trainer>
- MLflow Tracking Server e stores: <https://mlflow.org/docs/latest/tracking/server/> · <https://mlflow.org/docs/latest/ml/tracking/artifact-stores/>
- DVC pipeline, cache e experiment reproducibility: <https://doc.dvc.org/user-guide/pipelines/defining-pipelines> · <https://doc.dvc.org/user-guide/experiment-management/running-experiments>
- TheRock GPU matrix: <https://github.com/ROCm/TheRock/blob/main/SUPPORTED_GPUS.md>
- bitsandbytes ROCm installation targets: <https://huggingface.co/docs/bitsandbytes/main/installation>
- Unsloth AMD support: <https://unsloth.ai/docs/get-started/install/amd>
- Unsloth RDNA1 tracking issue: <https://github.com/unslothai/unsloth/issues/11614>

---


## 18. Revisão arquitetural integrada — revisão 1.1

Esta seção é normativa para decisões ainda não implementadas. Ela refina as seções anteriores sem invalidar os contratos v1 existentes. Quando uma frase resumida das seções 1–17 for mais ampla que as regras abaixo, prevalecem as regras específicas desta revisão.

### 18.1 Contratos: novo contrato por capacidade, não um contrato universal

| Contrato conceitual | Forma canônica nesta revisão | Decisão |
|---|---|---|
| ComponentManifest | Tipo Python/schema novo | Descreve apenas extensões executáveis, trust, entrypoint, capabilities, dependências e policy |
| CapabilityDescriptor | Tipo Python/schema novo | Declara capacidade versionada, schemas de entrada/saída, targets, constraints e evidências |
| ArtifactManifest | AssetRevisionRecord + ArtifactRef | Não criar segundo manifesto de bytes |
| ModelManifest | Tipo Python/schema novo | Liga ModelIdentity à revisão e aos artefatos de pesos/config/tokenizer/arquitetura |
| ArchitectureManifest | Tipo Python/schema novo | Liga definição computacional versionada ao artefato, schemas I/O, operator set e targets |
| RuntimeAdapter | InferenceProvider e protocolos de provider especializados | Adapter implementa capabilities; não é outra camada de execução paralela |
| WorkerManifest | Tipo Python/schema novo | Registra identidade do worker, capacidade observada, runtimes, devices, trust e policy |
| ExecutionRequest | Tipo Python/schema novo | Pedido imutável com provider, inputs exatos, perfil de recurso, policy, timeout e idempotency key |
| ResourceProfile / ResourceReservation / ResourceLeaseCoordinator | Tipos/protocol Python/schema novos | Separam estimativa de demanda, admission consultiva e lease efetivo renovável |
| ToolContract | Tipo Python/schema novo | Liga schemas I/O, efeitos colaterais, idempotência, cancelamento e SecurityPolicy |
| WorkflowManifest | Tipo Python/schema novo | Artefato versionado de WorkflowGraph; AgentGraph permanece no Agent Runtime |
| ExperimentManifest | ExperimentSpec + snapshots imutáveis de provider, environment e inputs | Manifest é a visão resolvida do experimento; não cópia mutável da configuração |
| TelemetryEvent | TelemetrySample + traces | Amostra de telemetria separada de EngineEvent, que permanece no histórico de domínio |
| SecurityPolicy | Tipo Python/schema novo | Grants mínimos, limites, cancellation policy e referência de assinatura/proveniência |

Os contratos novos são aditivos sob Engine Contract API v1. Eles não afirmam que o serviço correspondente esteja implementado. Um contrato só é operacional quando um serviço o persiste, valida e entrega ao próximo estágio real.

### 18.2 Architecture Lab: usar IR existente através de adapters

A Engine não deve criar um compilador geral próprio como pré-requisito do produto. Deve possuir uma representação de alto nível para desenho/versionamento e integrar IR/compilers maduros por adapters.

- **MLIR:** candidato principal para extensibilidade de dialetos, transformações entre níveis, abstrações de operações/valores/blocos/regiões e lowering para arquiteturas heterogêneas. A Engine deve consumir e produzir dialetos por adapters, não reimplementar parser, verifier, pass manager e backend. <https://mlir.llvm.org/> · <https://mlir.llvm.org/docs/LangRef/>
- **PyTorch Export:** caminho de captura/interop para módulos PyTorch, gerando grafo tensorial AOT com constraints de shapes. Não é uma IR universal de todo código Python: export pode exigir informações ou refatoração quando encontra controle/operadores não capturáveis. <https://docs.pytorch.org/docs/stable/export>
- **PyTorch Custom Operators:** mecanismo de integração de operadores específicos, com schema de mutação/aliasing, opcheck, fake kernels e registros de autograd/vmap quando necessários. Operador customizado só é aceito quando contratos e testes de gradiente/dispatch são satisfeitos. <https://docs.pytorch.org/docs/main/library.html> · <https://docs.pytorch.org/tutorials/advanced/custom_ops_landing_page.html>

O editor produz ArchitectureManifest, salva fonte e IRs como assets e registra pipeline de lowering. torch.export não substitui MLIR e MLIR não substitui o código-fonte do modelo. A Engine mantém a relação source → graph → lowered IR → native artifacts → runtime evidence.

Critérios mínimos para operador customizado: schema explícito de entradas/saídas, dtypes, shapes, aliasing e mutações; implementação de referência; opcheck e gradcheck se participa de treinamento; fake/meta implementation quando exigida pelo backend; testes numéricos/performance no target real; assinatura/proveniência; execução isolada.

### 18.3 Resource Model: estimar, admitir e monitorar são responsabilidades diferentes

- **Resource Estimator:** estima pico de recursos por host e dispositivo; fornece faixa/intervalo, confiança, versão do estimador e evidência.
- **Resource Admission Controller:** decide aceitar, rejeitar ou agendar com base em capacidade validada, reservas vigentes, política de inferência e margem de segurança.
- **Resource Monitor:** compara estimativa e consumo real, observa OOM/throttling/temperatura/latência e retroalimenta o estimador com métricas verificadas.

O orçamento de memória para inferência discrimina no mínimo:

model_weights + KV_cache + activations + kernel_workspaces + runtime_reserve + allocator_fragmentation + batching_overhead.

A fórmula de KV cache de Transformer é só um termo:

M_KV ≈ 2 × layers × kv_heads × head_dim × sequence_tokens × batch_sequences × bytes_per_element.

A estimativa é feita por dispositivo quando há tensor/layer parallelism e registra se o valor é por sequência, batch ou worker. Para treinamento acrescentar gradients, optimizer states, saved activations, temporary tensors, communication buffers, checkpoint staging, pinned host memory e data-loader/cache. Recompute/activation checkpointing muda o trade-off memória/tempo e precisa estar no recipe/provider.

**Memória livre não é capacidade transferível automaticamente.** VRAM só pode ser offloaded para RAM quando backend e plano de execução suportam explicitamente esse offload. A Engine registra transferência, banda/latência esperadas e impacto medido; não trata RAM como equivalente a VRAM.

A normalização usa adapters, não um denominador comum fictício:
- NVIDIA NVML consulta utilization, memória, temperatura, potência, clocks, topologia, processos e eventos suportados pela GPU/driver.
- AMD SMI expõe inventário e métricas AMD como memória por bloco, utilização, potência, clocks, temperaturas, fan e PCIe, com disponibilidade dependente do dispositivo/driver.
- Sensor ausente, sem permissão ou sem suporte é unknown/unavailable, nunca zero.

Referências: <https://developer.nvidia.com/management-library-nvml> · <https://docs.nvidia.com/deploy/nvml-api/latest/> · <https://rocm.docs.amd.com/projects/amdsmi/en/latest/how-to/amdsmi-cli-tool.html> · <https://rocm.docs.amd.com/projects/amdsmi/en/latest/reference/amdsmi-py-api.html>

**Lease efetivo** exige ledger compartilhado e enforcement comum. `ResourceCoordinator` permanece como interface de admissão consultiva; `ResourceLeaseCoordinator` é a fronteira explícita para reserve/renew/get/release e validação no momento da mutação protegida. Na revisão 1.2, `ResourceReservation` persiste `resource_scope`, `owner_id`, `consumer_id`, `expires_at` e `lease_epoch`; o bearer token opaco anterior foi removido. `ResourceLeaseGrant` é somente uma referência imutável à reserva, não um segredo nem prova de autorização. `SQLiteResourceLeaseLedger` emite epochs monotônicos por escopo sob transação `BEGIN IMMEDIATE`, revalida proprietário, consumidor, estado e expiração, e expõe `run_guarded()` para executar mutações síncronas enquanto mantém o lock de escrita do ledger. Autorização continua sendo uma política explícita injetada pelo host; fencing não a substitui. A implementação de referência está testada em concorrência entre processos, mas ainda não foi conectada aos consumidores de GPU/runtime existentes. Treino, inferência, KV cache, model unload, media runtimes e qualquer outro consumidor precisam passar pela mesma fronteira antes que a engine possa alegar proteção física contra concorrência. O monitor AMDGPU permanece read-only e não reserva VRAM.

A admissão considera ainda device placement por GPU, concorrência/modelos residentes, prioridade/preempção explícita, pressão de memória do host, swap, armazenamento, temperatura, potência, fan, throttling, qualidade/idade de sensores, data locality, PCIe/NVLink/XGMI e rede distribuída.

### 18.4 Treinamento: seis dimensões que não devem ser confundidas

TrainingRecipe.method permanece, por compatibilidade, como metadado específico do método de adapter. TrainingPlan separa dimensões:

| Dimensão | Exemplos | O que descreve |
|---|---|---|
| Objetivo | SFT, continued pretraining, preference optimization, RL, distillation | Qual comportamento/tarefa otimizar |
| Atualização de parâmetros | full fine-tuning, LoRA, QLoRA, DoRA, IA3, prefix/prompt tuning, frozen | Quais parâmetros/caminhos são treinados |
| Otimizador | AdamW, paged AdamW, Adafactor, SGD | Como parâmetros são atualizados |
| Precisão/quantização | fp32, bf16, fp16, FP8, NF4, FP4, int8 | Representação numérica |
| Estratégia de execução | single device, DDP, FSDP, ZeRO, tensor/pipeline parallel | Como o trabalho é distribuído |
| Seleção/avaliação | holdout, métricas, guardrails, human review | Como o resultado é comparado e escolhido |

Fine-tuning é a categoria ampla; SFT, DPO/preference optimization, RL e distillation são objetivos/métodos, não sinônimos de LoRA. LoRA/DoRA/IA3 são estratégias de atualização; QLoRA combina adaptação LoRA com base quantizada e requer caminho de quantização e operações backward validados. Prompt engineering muda entrada/configuração de inferência, não pesos; deve ser registrado como experimento de configuração/composição, não como treinamento de pesos.

A separação permite composições como objective=SFT, parameter_update=LoRA, optimizer=AdamW, precision=bf16, execution_strategy=single_device. Compatibilidade entre dimensões é validada pelo provider. Novos métodos entram como identifiers/capabilities versionados, sem reinterpretar method.

### 18.5 Checkpoints: pesos para inferência não equivalem a estado de retomada

Tipos de assets:
- **Model Weights:** parâmetros necessários para carregar/inferir.
- **Training Checkpoint:** estado que permite retomar uma tentativa de treino.
- **Adapter Artifact:** delta/adapter e manifesto técnico.
- **Quantized Model:** derivação de pesos com formato e quantizador registrados.
- **Model Bundle:** conjunto autocontido de pesos, configuração, tokenizer e dependências necessárias.
- **Architecture Definition:** estrutura computacional versionada.

Um checkpoint de retomada pode preservar pesos, optimizer state, scheduler state, precision/scaler state, RNG CPU/GPU, sampler/dataloader position, provider-specific state, step/epoch, world-size e shards/rank metadata. O que é obrigatório depende do trainer/algoritmo; required_state é explícito e o validador rejeita checkpoint que se declare retomável sem os estados requeridos.

A gravação é consistente: shard temporário → flush/fsync apropriado → manifest/hash → commit atômico; no restore, verificar hashes, serializer version e compatibilidade de environment/provider. A restauração é testada em processo novo, sem depender da memória do worker anterior. weights_only não deve ser apresentado como resume_training.

PyTorch Distributed Checkpoint trabalha com arquivos por rank e oferece load-time resharding; Ray Train pode recuperar workers/processos/nós quando a função de treino salva e carrega checkpoints. A Engine usa esses recursos por provider e não presume portabilidade entre topologias. <https://docs.pytorch.org/docs/main/distributed/checkpoint.html> · <https://docs.ray.io/en/latest/train/user-guides/fault-tolerance.html> · <https://docs.ray.io/en/latest/train/user-guides/checkpoints.html>

### 18.6 Segurança de componentes e ferramentas

SecurityPolicy é deny-by-default e expressa grants lógicos, não caminhos livres de host. A policy limita filesystem read/write por namespace de projeto/workspace/artifact; endpoints de rede permitidos (nenhum por padrão); device scopes; secret scopes concedidos por broker; RAM, VRAM, CPU threads, bytes em disco, número máximo de processos, timeout e cancellation; side effects, idempotency; origem, signature/hash, provenance e versões de dependências.

ToolContract liga schema input/output à SecurityPolicy e declara efeitos colaterais, idempotência, timeout e cancelamento. Ferramentas não recebem SQL connection, segredo global, shell genérico ou path arbitrário do modelo. O worker grava apenas em output namespace criado pelo Engine.

WASM/WASI é sandbox útil para extensões portáveis que cabem no modelo de capabilities; não é substituto universal para isolamento de Python, C/C++, drivers, CUDA/HIP ou runtimes nativos. Código nativo/Python precisa de processo isolado e limites do SO (user identity, namespaces, cgroups, syscall policy, filesystem mounts, network policy e process-group supervision). A superfície de GPU é capability explícita e não é concedida a extensões não confiáveis por padrão. A sandbox precisa ser testada contra escapes/exaustão de recursos, não inferida apenas pelo formato binário.

Referências: <https://github.com/WebAssembly/WASI/blob/main/docs/Capabilities.md> · <https://www.w3.org/TR/wasm-core/>

### 18.7 Compatibilidade dinâmica, workers e execução distribuída

Tabelas runtime × formato × hardware são documentação, não fonte de verdade operacional. Capability depende de provider/version, runtime build flags/backend, driver/firmware/arquitetura, formato/quantização/model architecture, operação concreta (load, forward, backward, optimizer, adapter mix, export), shape/dtype/batch/context e evidências do probe no host/worker específico.

CapabilityDescriptor declara schema e constraints. WorkerManifest registra ambiente observado. candidate significa plausível; validated exige evidence IDs vinculados a versão/fingerprint e probe reproduzível. O resultado não se propaga automaticamente de uma GPU/driver para outra.

Execução distribuída começa depois do fluxo single-host estar recuperável. Ela modela localização de dados e custo de cópia; transferência/cache de pesos; topologia e banda; worker/node/driver failure, network partition e retries; distributed/sharded checkpoints e elasticidade de world-size; compatibilidade/trust por host; credenciais e storage remoto através de broker/policy.

A API de projeto pode manter a mesma forma, mas semântica operacional expõe placement, topologia, data locality e falhas parciais. “Mais computadores” não significa automaticamente maior desempenho ou execução transparente. Ray Train é referência de fault tolerance; sua documentação exige lógica explícita de save/load para retomar de checkpoint. <https://docs.ray.io/en/latest/train/user-guides/fault-tolerance.html>

### 18.8 Avaliação estatística e evolução sem falso ganho

A comparação baseline/candidate controla mesmos prompts, templates, tokenizer, parâmetros de geração, ordem/counterbalancing e versão do evaluator; holdout congelado e separado de treino, geração sintética e seleção de hiperparâmetros; seeds/repetições; sample count e strata; intervalos de confiança, tamanho de efeito e variância; regressões por capacidade e guardrails não compensáveis; revisão humana cega para casos ambíguos; leakage/duplicatas entre splits.

O contrato EvaluationReport registra a AssetRevisionRef exata do adapter candidato, hashes da suite, holdout, prompt template, geração e environment, versão do evaluator, número de repetições e seeds. Cada EvaluationMetric registra o valor do candidato, baseline, delta pareado, intervalo de confiança, nível de confiança, erro padrão, quantidade de réplicas e papel da métrica: objective, guardrail ou informational.

Promoção exige ao menos uma métrica objective cujo intervalo de confiança do delta indique melhoria na direção correta; guardrails precisam passar uma margem explícita de não inferioridade; todas as métricas possuem evidência hashada e o relatório não apresenta regressões bloqueantes. Um intervalo que cruza zero não demonstra melhoria: o resultado fica inconclusive ou vai para human_review. Campos estatísticos adicionais são opcionais na leitura de registros históricos não promovidos, mas uma nova decisão PROMOTE sob a revisão 1.1 exige o conjunto completo de evidências. LLM judge pode ajudar a rotular, mas não é autoridade única.

Quando muitas variantes/testes são avaliados, a seleção controla múltiplas comparações e evita escolher o máximo do ruído. Fronteira de Pareto é útil para qualidade/custo/latência/VRAM, mas guardrails de capacidades críticas prevalecem.

### 18.9 Reprodutibilidade: registrar ambiente sem prometer determinismo impossível

Cada job vincula ExecutionEnvironmentSnapshot com commit do código Engine/provider; Python/frameworks/bibliotecas/runtime/compiladores/kernel/driver versions; OS, device fingerprints, arquitetura, topologia e firmware quando disponível; model/config/tokenizer/dataset/splits/transform hashes; recipe, precisão, quantização, batch, sequence length, parallelism; seeds, RNG state, deterministic flags e serializer version; variáveis operacionais que afetam execução, sem persistir segredos.

A Engine distingue:
- **bitwise reproducible:** provider testou e garante os mesmos bytes sob condições registradas;
- **numerically reproducible:** tolerâncias numéricas definidas passam, embora bytes possam diferir;
- **statistically reproducible:** distribuição/métricas permanecem dentro dos intervalos especificados;
- **best-effort / nondeterministic:** variáveis fora de controle impedem garantia forte.

Seed não é garantia de determinismo. GPU kernels, operações atômicas, versões de driver, distributed scheduling e topologia podem alterar a ordem numérica. O sistema registra o grau alegado e evidências, nunca anuncia bitwise reproduction por padrão.

### 18.10 Posição de mercado e integração, não reimplementação

A oportunidade deve ser posicionada como **integração de engenharia computacional**, não como alegação de que treinamento, componentes, grafos ou execução distribuída são conceitos inéditos. Os ecossistemas pesquisados cobrem domínios relevantes, mas foram concebidos com objetivos e fronteiras diferentes. A tabela é uma matriz de referência técnica, não um ranking de qualidade ou uma promessa de integração já implementada.

| Ecossistema | O que já resolve bem | O que a IA Engine deve reutilizar/adaptar | O que não deve delegar a ele |
|---|---|---|---|
| **Hugging Face Transformers / Hub / Datasets** | Catálogo e formatos de modelos, tokenizers, datasets, configs e integrações | Import/export, carregamento de modelos, tokenizers, estruturas conhecidas, adapters e compatibilidade | Estado canônico local, autoridade de identidade/linhagem, scheduler global, política de hardware e lifecycle do IAlocal |
| **PEFT / TRL / NeMo** | Métodos de adaptação, treinamento supervisionado/preferência e caminhos de treino especializados | Providers para SFT, LoRA/QLoRA, DPO e treinamento distribuído quando houver suporte real | Contrato global de experimento, Registry canônico, política de recursos, aprovação/promoção e controle de execução do Agent |
| **Ray Core / Train / Tune / Serve** | Workers, task/actor scheduling, execução distribuída, tuning, serving e recuperação de workers | Provider para filas, treino distribuído, placement e fault tolerance quando a máquina/cluster justificar | Semântica de workflow/agent/architecture graphs, identidade de assets e formatos canônicos da Engine |
| **ComfyUI** | Grafo visual de nós, composição de pipelines e ecossistema de extensões multimodais | Inspiração e adapters para pipelines visuais, nodes e execução gráfica multimodal | IR tensorial universal, estado de treinamento, permissões globais, gestão de recursos e linhagem transversal |
| **ClearML / MLflow / DVC** | Tracking, métricas, artefatos, registry, datasets e execução de pipelines | Integrações opcionais para experiment tracking, observabilidade, modelos e versionamento externo | Obrigatoriedade de serviços adicionais no baseline local; Registry/Object Store canônico e políticas de retenção da Engine |
| **LangGraph** | Agent loops, estado, persistência, retomada e human-in-the-loop | Adapter de Agent Runtime/Workflow para execução durável e interação de ferramentas | Execução de kernels, treinamento, runtime de modelo, gestão de hardware ou definição de arquitetura neural |
| **MLIR / PyTorch Export / torch.library** | IR extensível, captura de graphs tensorial, lowering e operadores customizados | Backends/adapters do Architecture Lab, representação/transformação e verificação de operadores | Identidade e versionamento de Architecture Definitions, editor/workspace, proveniência de artefatos, capabilities por host e promoção experimental |

Referências oficiais para a matriz:
- Hugging Face Transformers: <https://huggingface.co/docs/transformers/>
- NeMo: <https://docs.nvidia.com/nemo/>
- TRL e PEFT: <https://huggingface.co/docs/trl/> · <https://huggingface.co/docs/peft/>
- Ray: <https://docs.ray.io/en/latest/>
- ComfyUI: <https://docs.comfy.org/>
- ClearML e MLflow: <https://clear.ml/docs/latest/> · <https://mlflow.org/docs/latest/>
- LangGraph: <https://docs.langchain.com/oss/python/langgraph/overview>
- MLIR, PyTorch Export e custom operators: <https://mlir.llvm.org/> · <https://docs.pytorch.org/docs/stable/export> · <https://docs.pytorch.org/docs/main/library.html>

O levantamento não constitui um censo exaustivo do mercado nem prova que nenhuma plataforma possa cobrir combinações semelhantes. A conclusão técnica defensável é mais restrita: cada referência resolve um subconjunto valioso, mas a IA Engine precisa preservar uma camada de integração comum para estado, proveniência, segurança, capabilities, recursos, avaliação e composição de sistemas completos.

A diferenciação será a **composição local-first, governada por contratos e evidências**: usar providers externos sem entregar a eles a autoridade sobre os assets, a identidade de revisão, a segurança, a admissão de hardware ou a decisão de evolução. NeMo/Ray/MLflow/ComfyUI/LangGraph não são dependências obrigatórias; a Engine deve manter um caminho de execução local mínimo e instalar integrações somente quando necessárias.

### 18.11 Primeiro protótipo funcional e gates

O primeiro protótipo não precisa treinar. Precisa provar o ciclo operacional:

**Import Model → Validate → Schedule → Load → Infer → Observe → Evaluate → Preserve**

Critérios de sucesso:
1. importar modelo local sem copiar/alterar pesos originais;
2. construir ModelManifest e verificar hashes/arquitetura;
3. resolver capability/runtime/device com evidência e dizer unknown quando faltar prova;
4. construir ResourceProfile com faixa/confiança e política de admissão;
5. criar ExecutionRequest com inputs exatos, idempotency key e SecurityPolicy;
6. worker iniciar/carregar, executar inferência real e registrar métricas;
7. reiniciar Agent/UI sem perder job/history; recuperar/mostrar execução;
8. avaliação objetiva/comparativa salva baseline, candidate e evidências;
9. preservar artefatos/lineage, sem promoção automática se gates não passarem.

O segundo percurso será Data Engine → DatasetRevision → TrainingPlan → TrainingCheckpoint → AdapterManifest → Preview → Evaluation → Promotion. Só começa após o primeiro fluxo passar em máquina real.

### 18.12 Decisões adicionais (ADR)

- **ADR-011 — No UniversalComponent:** categorias e interfaces operacionais específicas; identity/provenance são compartilhadas.
- **ADR-012 — Orthogonal lifecycle dimensions:** validation, installation, availability, execution e health têm estados/transições próprios.
- **ADR-013 — Distinct graph semantics:** WorkflowGraph, AgentGraph e ArchitectureGraph compartilham infraestrutura, não semântica.
- **ADR-014 — Reuse IR/compiler ecosystems:** adapters para MLIR/PyTorch Export; sem novo compilador geral como pré-requisito.
- **ADR-015 — Resource estimate/admission/monitor split:** previsão não é reserva; hard lease exige ledger compartilhado/fencing.
- **ADR-016 — Training taxonomy is orthogonal:** objective, parameter update, optimizer, precision/quantization e execution strategy são dimensões independentes.
- **ADR-017 — Checkpoint kind explicit:** weights-only não implica capacidade de retomar treino.
- **ADR-018 — Security policy is executable:** grants, resource limits, side effects e cancellation policy são enforced pelo worker.
- **ADR-019 — Dynamic capabilities require host evidence:** suporte upstream ou presença de biblioteca não é homologação local.
- **ADR-020 — Reproducibility level is declared:** não prometer bitwise determinism sem evidência.
- **ADR-021 — Evaluation requires uncertainty-aware evidence:** promoção precisa superar variância e guardrails, não apenas uma nota agregada.


**Estado após revisão 1.1:** contratos v1 existentes e novos tipos aditivos estão definidos e cobertos por testes em andamento. A presença de um tipo/schema não significa que Registry, Scheduler, Worker Runtime, Trainer, Composition ou Evaluation services já existam. Cada serviço só será declarado concluído quando consumir esses contratos em fluxo real, com persistência, isolamento, evidência e recovery.


## Revisão 1.2 — codecs, integridade e ponte do Model Studio

A revisão 1.2 adiciona codec JSON determinístico para records tipados, validação real do schema Draft 2020-12 no CI, normalização UTC e verificação da cadeia SHA-256 de `EngineEvent`. A verificação valida sequência, aggregate, unicidade, timestamps monotônicos e referências de hash; para identificar truncamento terminal, o consumidor precisa fornecer o head ou a sequência esperada como âncora confiável.

O Model Studio adapta o conteúdo JSONL já normalizado para `CanonicalSample` e `DatasetRevisionRef`. A revisão de dataset usa o SHA-256 do conteúdo persistido e declara exclusivamente o split `train`, porque o importador atual não executa particionamento.

O bearer string anterior de `ResourceLeaseGrant` foi substituído por uma referência de lease associada a `resource_scope`, `consumer_id` e `lease_epoch`. A implementação `SQLiteResourceLeaseLedger` persiste epochs monotônicos por escopo, adquire o lock transacional compartilhado e verifica a lease na fronteira `run_guarded`. Esta proteção só vale para mutações encaminhadas por essa fronteira; o monitor de GPU não faz reservas físicas e os runtimes ainda não delegam operações de hardware ao ledger.

O Execution Workbench consome inventário, datasets e telemetria existentes. O Execution Graph é uma topologia estrutural; sem instrumentação de trace por requisição, os eventos de kernel não são animados nem apresentados como medições. Console e Profiler permanecem conectores preparados, não executores de inferência implementados.


### Interfaces de provider: implementação versus extensão deliberada

A existência de um `Protocol` define uma fronteira tipada; não autoriza um no-op que aparente operação. Na revisão 1.2, as fronteiras são classificadas explicitamente:

| Protocol | Estado nesta revisão |
|---|---|
| `ResourceLeaseCoordinator` | Implementação de referência: `SQLiteResourceLeaseLedger`, com epochs duráveis e validação em `run_guarded`. |
| `InferenceProvider` | Extensão para adapters de inferência. Os fluxos atuais Ollama/llama.cpp ainda não foram migrados para esse contrato. |
| `TrainingProvider` | Extensão para trainers homologados; não implementado porque treinamento está fora do escopo. |
| `CompositionProvider` | Extensão para Composition Runtime, ainda fora do escopo. |
| `EvaluationProvider` | Extensão para workers de avaliação, ainda fora do escopo. |
| `DatasetTransformer` | Extensão para transformações de dataset versionadas; a normalização existente do Model Studio não é duplicada nem apresentada como esse worker. |
| `ArtifactStore` | Extensão para armazenamento de assets imutáveis; Asset Store/Registry não fazem parte desta entrega. |
| `ResourceCoordinator` | Fronteira consultiva/admission futura. O monitor físico atual é read-only; não há implementação de scheduler ou reserva de VRAM nesta entrega. |

Os Protocols de extensão são mantidos sem implementação no-op, e suas assinaturas permanecem verificadas pelos testes dos contratos. A implementação concreta do ledger é testada contra `ResourceLeaseCoordinator` em runtime e por concorrência entre processos.
