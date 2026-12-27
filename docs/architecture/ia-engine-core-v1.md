# IA Engine Core — arquitetura, contratos e plano de integração

**Versão da especificação:** 1.0  
**Contrato programático:** \`agent/engine_contracts.py\` · API \`1\`  
**Schema:** \`agent/engine-contracts-v1.schema.json\`  
**Base de implementação:** IAlocal Agent / IA Engine  
**Estado:** contratos fundamentais implementados; serviços de execução ainda planejados.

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

O Registry guarda identidades e metadados; o Object Store guarda bytes. Eles têm responsabilidades separadas:

- **SQLite:** índices, projetos, assets, revisões, relações, experimentos, jobs, métricas e eventos.
- **Object Store:** blobs imutáveis endereçados por SHA-256.
- **Lineage Graph:** relações direcionadas entre origem, revisão transformada, split, experimento, checkpoint, adapter, composição e relatório.

Não gravar grandes pesos, datasets e checkpoints como blobs SQLite na arquitetura final. A implementação do Dataset Manager da PR #450 é uma primeira etapa, não o destino do armazenamento.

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
| 0 — Core contracts (esta PR) | Tipos, schema, provider protocols, decisões e acceptance criteria | Python 3.10/3.12, schema e testes de estado/compatibilidade |
| 1 — Asset/Object Store + Registry | Content-addressed blobs, SQLite metadata, lineage e event ledger | hash, atomicidade, symlink/permission, crash recovery |
| 2 — Data Engine | Original source, canonical samples, transform history, quality triage e splits | round-trip e provenance sem perda |
| 3 — Provider Registry + Hardware/Resource Coordinator | declarative manifests, probes, capability evidence e admission | provider desconhecido não executa; reserva consultiva sem falsos claims |
| 4 — Experiment Orchestrator | DAG, job attempts, cancellation, recovery, checkpoint policy | crash/restart/retry sem duplicar outputs ou perder eventos |
| 5 — LoRA SFT Provider | primeiro executor pequeno em ambiente isolado | hardware/kernel gate, checkpoint reload e inferência |
| 6 — Preview + Evaluation | preview sem substituir base, avaliação comparativa | holdout protegido e promoção independente |
| 7 — Composition/Export | runtime mix, weighted merge, conversões PEFT/GGUF e providers opcionais | compatibilidade explícita + avaliação do resultado |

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

**Estado:** esta especificação e seus contratos programáticos definem a fronteira do núcleo. Eles não afirmam que os Asset Registry, Scheduler, Trainer, Composition ou Evaluation services já estejam implementados. Cada serviço só será declarado concluído quando seus contratos forem consumidos pelo próximo estágio do fluxo vertical.
