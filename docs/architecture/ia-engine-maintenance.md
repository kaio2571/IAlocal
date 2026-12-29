# IA Engine — guia técnico e manutenção

Este guia descreve o **código existente** e as fronteiras operacionais da IA Engine. Complementa a [especificação do Core v1](ia-engine-core-v1.md), que também contém arquitetura alvo e serviços futuros. Base auditada: `a1272b5666602ab84e55cf26ac51a9fe2ffd655f`; esta revisão endurece a ponte de datasets e o ledger de leases sem alterar a API de contratos v1, modelos, pesos ou configurações de runtime.

## 1. Mapa de implementação

| Arquivo | Responsabilidade | Estado |
|---|---|---|
| [pages/engine.html](../../pages/engine.html) | Start, workspace, inventário, grafo, inspector e Model Studio | Interface operacional de inspeção |
| [assets/engine.js](../../assets/engine.js) | Consulta com timeout, seleção/inspeção de modelo, estado de workspace, grafo estrutural, atualização de recursos | Consome APIs existentes; não agenda jobs |
| [assets/engine.css](../../assets/engine.css) | Apresentação da Engine, componentes e layout do workbench | Estilo dedicado, integrado aos tokens compartilhados |
| [assets/model-studio.js](../../assets/model-studio.js) | Estado e ações do Model Studio (readiness e importação/remoção de datasets) | Interface do pipeline local |
| [agent/model_studio.py](../../agent/model_studio.py) | Normalização, limites, deduplicação, persistência SQLite, sondagem de compatibilidade e rotas HTTP | Implementado; treinamento desabilitado |
| [agent/model_studio_engine_bridge.py](../../agent/model_studio_engine_bridge.py) | Validação de hash/metadados e projeção para DatasetRevisionRef/CanonicalSample | Implementado |
| [agent/engine_contracts.py](../../agent/engine_contracts.py) | Records imutáveis, codecs, invariantes, estados e protocols de serviços | Biblioteca sem dependências ML |
| [agent/engine-contracts-v1.schema.json](../../agent/engine-contracts-v1.schema.json) | JSON Schema Draft 2020-12 para intercâmbio | Complementar às invariantes Python |
| [agent/resource_lease_ledger.py](../../agent/resource_lease_ledger.py) | Exclusividade lógica persistente por escopo, fencing e autorização | Implementação de referência; não integrada aos consumidores físicos |
| [agent/ialocal_agent.py](../../agent/ialocal_agent.py) e [agent/http_router.py](../../agent/http_router.py) | Servidor e registro de rotas; integração com inventário e runtimes existentes | Fachada existente do Agent |

## 2. Fluxos reais e contratos

```mermaid
flowchart TD
  UI[Engine Workbench] --> API[Agent HTTP]
  API --> H[Inventário / telemetria / runtimes]
  UI --> MS[Model Studio]
  MS --> N[Validação e normalização JSONL]
  N --> DB[(SQLite local)]
  DB --> B[Ponte de datasets]
  B --> C[DatasetRevisionRef / CanonicalSample]
  L[Ledger SQLite de leases] --> F[Fencing via run_guarded]
```

O ledger não aparece conectado aos runtimes físicos porque essa integração ainda não existe. A topologia do grafo na UI não representa um trace de execução de kernels.

### Biblioteca de contratos

- **Identidade e dados:** ArtifactRef, ModelIdentity, CanonicalProvenance, CanonicalSegment, CanonicalSample, AssetDescriptor, AssetRevisionRecord, DatasetRevisionRef.
- **Capacidades e segurança:** LifecycleSnapshot, SecurityPolicy, CapabilityDescriptor, ComponentManifest, WorkerManifest, ProviderDescriptor, CompatibilityReport e ProviderPreflight.
- **Planejamento e execução:** ResourceProfile, HardwareBudget, ResourceReservation, ResourceLeaseGrant, ExecutionRequest, JobHandle, JobSnapshot, TrainingRecipe, TrainingPlan, TrainingCheckpointManifest, ExperimentSpec.
- **Reprodutibilidade e evidência:** ExecutionEnvironmentSnapshot, ArchitectureManifest, ModelManifest, WorkflowManifest, ToolContract, TelemetrySample, EngineEvent, AdapterManifest, EvaluationMetric, EvaluationReport.

Use `to_dict()` / `to_json()` para serialização, `from_dict()` para reconstrução tipada. Invariantes semânticas (por exemplo, sequência de segmentos, identidade, transições e hashes) são verificadas também no Python; validar apenas o schema não é suficiente. A verificação da cadeia de eventos precisa de âncora confiável para detectar truncamento terminal. Não acrescente ML frameworks ou IO a esta biblioteca.

### Dataset: entrada → revisão

1. Normalizar ChatML, Alpaca ou ShareGPT em mensagens canônicas JSONL; rejeitar entrada inválida, aplicar limites e deduplicar exemplos.
2. Persistir bytes normalizados e metadados no registry local. A leitura verifica tamanho e SHA-256; a ponte verifica o digest de novo antes de projetar a revisão.
3. Construir revisão `sha256:<digest>`, split único `train` (não existe particionamento automático), tipo de tarefa `chat_sft`.
4. Produzir segmentos ordenados e amostras com IDs derivados do dataset, linha e hash; preservar origem, licença e proveniência quando informadas.
5. `validate_dataset_record` percorre todas as amostras e confirma a contagem. `iter_canonical_samples` é lazy: falhas no fim do arquivo só aparecem ao consumir o iterador integralmente. Para operações com efeitos persistentes, validar integralmente antes de executar.

Limites atuais: entrada 16 MiB, linha 512 KiB, 10.000 exemplos, 64 mensagens por exemplo, 32.768 caracteres por mensagem, 65.536 caracteres por exemplo, até 50 datasets e orçamento de armazenamento de 128 MiB. Origem/licença são metadados informados, não verificação jurídica automática.

### Ledger de recursos: reserva → validação → liberação

- `reserve`: verifica autorização, adquire `BEGIN IMMEDIATE`, consulta o relógio, verifica conflito, incrementa epoch do escopo e persiste lease.
- `renew`: valida lease corrente (inclusive prazo e autorização) na transação e estende a expiração sem alterar epoch.
- `run_guarded`: valida grant e executa callback síncrono sob lock de escrita. Não encaminhe execução assíncrona nem faça chamadas reentrantes ao ledger dentro do callback.
- `release`: invalida lease corrente; grants anteriores não podem operar sobre a nova epoch.
- `get_reservation`: retorna registro persistido, não autorização para executar; o estado antigo pode continuar `active` até uma operação de takeover marcar `expired`.

A TTL é de 1–86.400 segundos. O clock é de parede (UTC), não um relógio monotônico entre processos; alterações de relógio do host afetam a validade temporal. O lock SQLite serializa escritores, inclusive de escopos distintos. Um callback longo pode ultrapassar o TTL e o lock não cancela o callback em andamento; use operações síncronas curtas e revalide a lease na próxima fronteira. A transação não desfaz efeitos externos no hardware/filesystem. A exclusividade física exige que **todos** os consumidores participem do protocolo e que os escopos correspondam aos recursos reais.

## 3. API e observabilidade

| Método e caminho | Uso |
|---|---|
| GET `/health` | Disponibilidade do Agent |
| GET `/v1/telemetry/resources`, `/v1/hardware` | Telemetria e inventário, não admissão física |
| GET `/v1/chat/models`, `/v1/chat/models/inspect?model=...` | Inventário e inspeção de arquitetura disponível |
| GET `/v1/models/gguf/runtime`, `/v1/experimental/models/status`, `/v1/catalog/status` | Estado e capacidades expostas pelas integrações existentes |
| GET `/v1/engine/model-studio/status` | Limites, hardware, sondagem, readiness e guardrails |
| GET `/v1/engine/model-studio/datasets` | Lista de metadados sem conteúdo |
| POST `/v1/engine/model-studio/datasets` | Importa JSON com name, format, content, source, license; sucesso 201 com revisão e contagem |
| POST `/v1/engine/model-studio/datasets/delete` | Exclui por dataset_id, JSON, sucesso 200 |

As rotas Model Studio usam a autorização existente (bearer ou loopback conforme configuração), checam origem/Host e retornam códigos estáveis de erro. POST exige application/json; falhas de armazenamento/contratos podem retornar 503. Não exponha conteúdo, caminhos arbitrários ou credenciais em logs. A UI atual consulta recursos a cada 5 segundos quando visível; as amostras são observações e podem estar indisponíveis.

## 4. Estado de maturidade

| Capacidade | Evidência | Limite |
|---|---|---|
| Inspeção de modelos e recursos | Endpoints existentes e workbench | Não é execução de grafo |
| Dataset local | Registry, ponte e testes | Sem split automático, treinamento ou publicação |
| Recursos/fencing | Ledger SQLite e testes de concorrência | Não reserva VRAM/RAM física nem integra scheduler |
| Inferência | Runtimes existentes do Agent | Ainda sem migração para InferenceProvider |
| Train/Compose/Evaluate | Protocols, records e schema | Sem worker de produção conectado |
| Registry/Object Store geral | Contratos | Sem serviço geral implementado |

No Zyphon (RX 5700 XT, gfx1010), a sondagem do Model Studio considera treinamento não homologado. A presença de ROCm, bitsandbytes, PyTorch ou Unsloth não é uma validação de kernels, estabilidade ou precisão. A configuração atual de inferência e a política de memória permanecem intactas.

## 5. Endurecimento desta revisão

| Achado reproduzido | Correção | Regressão |
|---|---|---|
| Relógio consultado antes de aguardar o lock SQLite; lease pode nascer expirada ou permitir mutação/renovação/liberação após expirar durante espera | Reserva mede TTL depois de adquirir o lock; validação de grant consulta relógio depois da autorização e consultas transacionais | Relógio injetado avança quando BEGIN IMMEDIATE retorna, com SQLite real; teste de reserva e de três operações |
| `int(example_count)` aceitava True, 1.5 e "1" | Exigir int positivo, não bool | Valores inválidos são rejeitados |
| Role JSON não hashable causava TypeError; segmentos inválidos escapavam como ContractError | Validar tipo e conteúdo e traduzir ContractError para DatasetBridgeError estável; JSON recursivo/inválido também é rejeitado | Role lista, whitespace e surrogate inválido |

Nenhum schema público, formato persistido, runtime, modelo ou dependência de produção foi alterado.

## 6. Validação e manutenção

Na raiz do repositório:

```bash
python -m unittest discover -s agent/tests -p 'test_engine_contracts.py' -v
python -m unittest discover -s agent/tests -p 'test_resource_lease_ledger.py' -v
python -m unittest discover -s agent/tests -p 'test_model_studio_engine_bridge.py' -v
python -m unittest discover -s agent/tests -p 'test_model_studio.py' -v
node tests/engine-page.test.cjs
```

As quatro suítes Python passaram localmente (80 + 8 + 4 + 28 = 120 testes). Os casos de regressão falharam antes da correção. A validação do restante do projeto, lint e browser deve ser confirmada no CI em `.github/workflows/agent-tests.yml` e demais workflows. Não houve benchmark de GPU nem homologação de treinamento; os testes locais não substituem a validação no Zyphon.

### Próximas etapas, em ordem

1. Revisar concorrência de polling da telemetria na UI: evitar consultas sobrepostas e definir explicitamente expiração/amostra antiga quando uma leitura falha; testar offline e respostas fora de ordem.
2. Completar leitura atômica da revisão de dataset e traduzir erros de iteração na fronteira de integração. Preservar o contrato v1.
3. Integrar fencing a um consumidor real controlado por vez e testar cancelamento, restart, pressão de recursos e autorização; não confundir exclusividade de escopo com admissão de memória.
4. Implementar um fluxo vertical de inferência com provider real, eventos rastreáveis, recuperação e avaliação; somente depois expandir treinamento, composição e promoção com evidência.

Cada evolução deve ter regressão automatizada, revisão de compatibilidade e critérios de aceitação. Não criar abstrações ou novos serviços antes de existir um consumidor validável.
