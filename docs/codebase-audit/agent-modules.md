# Inventário módulo por módulo — Agent Python

Base: main em b8f1bcc10a462bb1fda921e304cfc5f076e7dfb5. Foram encontrados 99 arquivos Python de produção sob agent/: 83 no primeiro nível e 16 em backend/. Testes e benchmarks são inventariados separadamente em tests-and-ci.md.

As descrições resumem a responsabilidade atual observada por docstrings, símbolos, imports e consumidores. Módulos sem contrato explícito foram descritos por leitura estática da implementação, não por inferência a partir apenas do nome.

## Entry point, contexto e memória

| Módulo | Responsabilidade observada |
|---|---|
| adaptive_context_resolver.py | Resolve um workspace CodeHub seguro a partir de evidências da conversa e menções de projeto. |
| adaptive_memory_controller.py | Planeja capacidade de memória do host e orçamento de contexto/KV. Calcula limites; o executor deve aplicar e verificar as opções. |
| adaptive_token_manager.py | Resolve perfis Think e produz opções de geração/contexto para o adaptador Ollama sem inferir janela apenas pelo nome do modelo. |
| adaptive_tool_router.py | Encaminha ferramentas locais de RAG e CodeHub ao turno original do Chat; constrói router e contexto de principal. |
| chat_context_budget.py | Estima tokens de prompt e planeja admissão de contexto de forma conservadora e independente do backend. Não é tokenizer. |
| chat_streaming.py | Agrupa deltas de texto para transporte, preservando ordem e fragmentos; também agrega métricas de geração. |
| context_association_graph.py | Guarda associações ponderadas entre conversas e workspaces, sem salvar transcrições ou conteúdo de repositório. |
| conversation_memory.py | Persistência por conversa, transcript SQLite, FTS5 e retrieval híbrido seletivo; o transcript é autoritativo e índices podem ser reconstruídos. |
| task_context_manager.py | Liga conversas a workspaces e guarda recibos duráveis de tarefas. |

## Runtime principal e equipes

| Módulo | Responsabilidade observada |
|---|---|
| agents_runtime.py | Fachada/compatibilidade do runtime de agentes, workspaces persistentes, perfis, tarefas e integração do fluxo legado. Continua sendo um dos módulos mais concentrados. |
| team_execution_runtime.py | Runtime e controller de execução de equipe: lifecycle da sessão, chamadas Ollama, telemetria, admissão e descarregamento final. |
| development_agent_pack.py | Executa cinco especialistas locais sequencialmente como um modelo virtual; valida entradas, handoffs e arquivos/artefatos. |
| backend/agents/team_planning.py | Serviço de planejamento: classifica pedido, prepara atribuições, valida plano e constrói o DAG de dependências. Recebe contratos do runtime por injeção. |
| backend/agents/team_parallelism.py | TeamParallelismPolicy: resolve concorrência segura a partir de limites, tarefas, RAM, KV, GPU/VRAM e margem do runtime; não executa inferência. |
| backend/agents/team_orchestrator.py | Coordena scheduling, especialistas, revisão, artefatos, checkpoints, recuperação e síntese. Ainda tem dependência residual de helpers de agents_runtime.py. |

## CodeHub, workspace e artefatos

| Módulo | Responsabilidade observada |
|---|---|
| codehub.py | Gerencia repositórios/workspaces CodeHub, caminhos seguros, snapshot Git, branches/worktrees e alterações/checkpoints controlados. |
| codehub_approval.py | Autoridade de aprovações e escopos para ações do CodeHub. |
| codehub_broker.py | Registro/validação de ferramentas, grants de execução e despacho de chamadas de ferramenta. |
| codehub_orchestrator.py | Coordena tarefas de CodeHub e o ciclo de ferramentas do projeto. |
| codehub_tool_adapter.py | Adapta ferramentas de provedores para a superfície de ferramentas CodeHub autorizada. |
| artifact_editing.py | Aplica edições exatas em memória a artefatos já gerados, exigindo substituições únicas e não sobrepostas; não grava arquivos nem executa código. |
| artifact_integrity.py | Calcula/verifica hashes de arquivos e manifests de diretório, com leitura limitada e verificações de integridade. |
| artifact_runtime_verifier.py | Executa verificações funcionais de bundles HTML em navegador isolado, diretório temporário e rede externa bloqueada. |
| artifact_validator.py | Validação estática determinística de HTML, CSS, JavaScript e bundles; não executa o programa gerado. |
| artifact_workspace.py | Fachada do workspace persistente de artefatos, agregando os módulos base, objetos, operações e recuperação. |
| artifact_workspace_base.py | Tipos, limites, locking, validação de caminho, canonicalização e primitivas de hash do workspace. |
| artifact_workspace_objects.py | Operações e representação dos objetos/snapshots do workspace. |
| artifact_workspace_operations.py | Operações de branch, snapshot, arquivos e alterações persistidas no workspace. |
| artifact_workspace_recovery.py | Recupera e valida estado persistido do workspace após interrupções. |

## Anexos e extração documental

| Módulo | Responsabilidade observada |
|---|---|
| attachment_document_processors.py | Extrai texto/estrutura de documentos Office, incluindo DOCX e XLSX. |
| attachment_intelligence.py | Índice de inteligência lexical para anexos, com armazenamento SQLite e estruturas de recuperação. |
| attachment_media_processors.py | Processa mídia/documentos como PDF, imagens e PPTX, usando ferramentas locais de extração/OCR quando disponíveis. |
| attachment_processor.py | Valida anexos, extrai conteúdo, armazena texto e prepara contexto completo/deep inspection. É um módulo grande de pipeline. |
| attachment_semantic.py | Retrieval semântico opcional para anexos grandes; gera embeddings via Ollama local e armazena índices laterais SQLite por hash/modelo. |
| attachment_store.py | Armazena anexos por conversa, valida identificadores/nomes e decodifica conteúdo binário, mídia e texto. |
| attachment_stream_validation.py | Validação limitada de dados estruturados em stream, sobretudo JSON/CSV, com scanners e limites de complexidade. |
| attachment_uploads.py | Gerencia upload binário em fragmentos, valida integridade e publica arquivos atomicamente. |

## Catálogo e ciclo de vida de modelos

| Módulo | Responsabilidade observada |
|---|---|
| architecture_resolver.py | Identifica arquitetura/capacidades do modelo por metadados e planeja rota de execução; não executa código do modelo. |
| universal_model_catalog.py | Consulta fontes oficiais de metadados, normaliza informações de modelos e estima requisitos de hardware com base nas evidências disponíveis. |
| model_organization.py | Organiza layout local, registra modelos/instalações, proveniência e reconciliação com modelos Ollama. |
| model_runtime_lifecycle.py | Coordena leases de geração e troca de runtime; fecha novas admissões e aguarda inferências em curso antes de trocar. |
| ollama_download_manager.py | Gerencia downloads/pulls Ollama, estado, cancelamento e histórico de downloads. |
| media_model_manager.py | Orquestra download e preparação de modelos de mídia, workers/processos, workspace e layout. Módulo amplo com muitas responsabilidades de ciclo de vida. |
| experimental_runtime_manager.py | Gerencia instalação local de RustingStrata/Qwen MoE a partir de artefatos pinados, verificando hashes e publicação atômica. |
| rustingstrata_runtime.py | Adaptador OpenAI-compatible para o runtime RustingStrata local gerenciado. |
| self_update.py | Consulta versão/manifesto, compara release instalada e programa atualização do Agent. |
| settings_store.py | Armazena configurações persistentes com validação de campos e patches permitidos. |
| environment_provisioner.py | Valida manifesto, módulos, dependências, toolchains e pacote instalável do Agent; executa diagnósticos de ambiente. |
| dependency_manager.py | Inspeciona imports e instala dependências Python aprovadas em ambiente privado separado do interpretador do sistema. |
| install_release.py | Ativa release do Agent de forma atômica, após verificação de digest e publicação segura. |
| platform_contracts.py | Valida registros/envelopes JSON contra schemas versionados e resolve referências/constraints. |

## Runtimes de texto e API

| Módulo | Responsabilidade observada |
|---|---|
| llama_cpp_runtime.py | Gerencia build pinado de llama.cpp, runtime GGUF, processos e serviço local com limites de recursos. |
| openai_compat.py | Gateway OpenAI-compatible local para chat textual e SSE; tool calls têm suporte explicitamente limitado a requests não-streaming Ollama. |
| mcp_server.py | Servidor MCP local com transporte HTTP Streamable e stdio, além de compatibilidade legada explicitamente selecionada. |
| http_router.py | Registry declarativo de rotas e OpenAPI para endpoints adicionais; rotas antigas continuam no AgentHandler. |

## Hardware, energia e recursos de execução

| Módulo | Responsabilidade observada |
|---|---|
| gpu_fan.py | Lê sensores e calcula/define controle de ventoinha AMDGPU, com limites de PWM/RPM. |
| gpu_power.py | Consulta/aplica limite de energia via interface hwmon do driver amdgpu. |
| gpu_resource_manager.py | Coleta telemetria AMDGPU e define política GPU-first/placement Ollama; a leitura não altera power cap nem reserva VRAM. |
| resource_lease_ledger.py | Ledger SQLite para leases de recursos com controle de concorrência e fencing entre processos. |

## Runtimes de imagem e avatar

| Módulo | Responsabilidade observada |
|---|---|
| comfyui_runtime.py | Descobre e supervisiona uma instalação ComfyUI já existente; não instala ComfyUI, pacotes Python ou pesos. |
| image_generation.py | Adaptador de geração local para ComfyUI em loopback, com workflow e parâmetros limitados. |
| image_model_bridge.py | Liga modelos locais verificados aos executores de imagem por links de workspace; não duplica pesos. |
| image_model_compatibility.py | Inspeciona metadados SafeTensors/GGUF para estimar compatibilidade sem carregar pickle ou payload de tensores. |
| stable_diffusion_cpp_runtime.py | Gerencia build pinado e runtime Vulkan de stable-diffusion.cpp em serviço de usuário. |
| openani_runtime.py | Inspeciona avatar/rig e supervisiona runtime OpenANI e mensagens de pose. |

## RAG, retrieval e avaliação

| Módulo | Responsabilidade observada |
|---|---|
| project_rag.py | Índice RAG híbrido persistente sobre commit Git pinado e overlay de alterações locais limitadas; BM25 permanece baseline determinístico. |
| project_semantic.py | Indexação e consulta semântica opcional para projetos. |
| rag_chunking.py | Divide código/documentos por estrutura, incluindo AST Python, Markdown e blocos de linhas. |
| rag_reranker.py | Ranking local e pós-processamento: similaridade, MMR e recuperação de informação relevante. |
| retrieval_fusion.py | Implementação determinística e sem dependência externa de Reciprocal Rank Fusion (RRF). |
| vector_ann.py | Interface opcional para construir/consultar índice ANN; não substitui o baseline lexical. |
| rag_benchmark.py | Corpus e métricas de benchmark para comparação de rankings lexical/denso/híbrido. |
| embedding_threshold_calibration.py | Calibra limiares de relevância de embeddings com conjuntos de julgamento e avaliação estatística. |
| evaluate_conversation_memory.py | Ferramenta de avaliação offline do retrieval da memória de conversa; não é servidor do Agent. |

## GGUF e integridade de modelos

| Módulo | Responsabilidade observada |
|---|---|
| gguf_inspector.py | Inspeção read-only e limitada de cabeçalhos GGUF e conjuntos de shards, sem leitura do payload dos tensores. |
| gguf_integrity.py | Calcula snapshots SHA-256 explícitos de shards GGUF e publica estado só após leitura estável do conjunto completo. |

## Voz e speech

| Módulo | Responsabilidade observada |
|---|---|
| voice_install_manager.py | Prepara/instala runtimes de voz, dependências e modelos em workspaces privados; valida readiness e ativa runtimes. |
| voice_piper_optimizer.py | Gera variante ONNX otimizada e compara tempo/duração de síntese com baseline; não altera o original se o candidato falhar. |
| voice_runtime_server.py | Servidor local de voz, adaptação de áudio e streaming NDJSON para síntese. |

## Módulo central: servidor e composição

| Módulo | Responsabilidade observada |
|---|---|
| ialocal_agent.py | Processo principal: HTTP em loopback, autorização Host/Origin/client, inventário de hardware/modelos, roteamento, integração com serviços e lifecycle. É o maior ponto de composição e deve ser tratado como fronteira crítica de mudanças. |
| launcher_bridge.py | Bridge via Unix domain socket para o Launcher, com verificação de credenciais do peer e operações de leitura controladas. |

## Pacote backend e fronteiras HTTP

| Módulo | Responsabilidade observada |
|---|---|
| backend/__init__.py | Inicializador do pacote backend. |
| backend/api/__init__.py | Inicializador do pacote de API. |
| backend/api/routes/__init__.py | Inicializador do conjunto de handlers HTTP. |
| backend/api/routes/agents.py | Handlers GET/DELETE/POST da API de equipes e agentes. |
| backend/api/routes/catalog.py | Handler GET de catálogo. |
| backend/api/routes/chat_models.py | Handler GET de modelos disponíveis para Chat. |
| backend/api/routes/codehub.py | Handlers GET/POST para sessões e ferramentas CodeHub. |
| backend/api/routes/hardware.py | Handler GET de estado/telemetria de hardware. |
| backend/api/routes/images.py | Handler GET para inventário/estado de imagem. |
| backend/api/routes/ollama_downloads.py | Handler GET do estado de downloads Ollama. |
| backend/api/routes/storage.py | Handler GET do inventário de armazenamento. |
| backend/api/routes/system.py | Handler GET para ambiente e atualização do Agent. |
| backend/agents/__init__.py | Inicializador do pacote de domínio de agentes. |

## Interfaces e integração principais

| Fronteira | Interface/consumidor observado |
|---|---|
| UI → Agent | HTTP local, Host/Origin verificados e header de cliente first-party. |
| Agent → Ollama | API local para inventário, chat, downloads, metadados e telemetria de processos/modelos. |
| Agent → llama.cpp | runtime manager local para build, start/stop, contexto e execução GGUF. |
| Agent → ComfyUI | HTTP em loopback; o Agent administra integração com instalação já existente. |
| Agent → stable-diffusion.cpp | processo/serviço local com build pinado e backend Vulkan. |
| Agent → voz | runtime de usuário e stream NDJSON; instalação e ativação são fases separadas. |
| Agent → Launcher | Unix socket local autenticado por credenciais de processo. |
| Agent → CodeHub | ferramentas com escopo de leitura e autoridade de aprovação para ações explícitas. |

## Distribuição e observações de empacotamento

O manifesto do snapshot declara Agent 0.31.96 e environment manifest 1.1.18. A lista plana legada contém 80 nomes; a lista de módulos de pacote contém 96 caminhos e inclui os módulos backend. A comparação com os 99 arquivos Python de produção identificou três arquivos fora da lista de módulos distribuídos: ialocal_agent.py (entrypoint), install_release.py (ativador de release) e evaluate_conversation_memory.py (utilitário de avaliação). Os papéis de entrypoint/ativador são diferentes de módulos internos e não devem ser tratados automaticamente como módulos omitidos; a distribuição específica deve ser acompanhada pelo provisionador e workflow.

## Observações de arquitetura

- O backend está sendo extraído gradualmente dos módulos raiz de Agent.
- TeamPlanningService tem fronteira de injeção de dependências; TeamOrchestrator ainda importa símbolos da fachada agents_runtime.py.
- O router declarativo http_router.py é aditivo; não representa migração completa de todas as rotas existentes.
- Schemas/contratos da IA Engine definem linguagem e formatos, não provam que todos os serviços previstos estejam operacionais.
- A quantidade de linhas e a presença de muitos símbolos não comprovam defeito. Use os achados priorizados e os testes de regressão para orientar refatoração.


## Módulos adicionais explicitados na conferência de cobertura

| Módulo | Responsabilidade observada |
|---|---|
| engine_contracts.py | Tipos e contratos versionados da IA Engine: entidades, estados, capabilities, políticas, jobs, recursos e estruturas de execução. Contrato/schema não comprova serviço implementado. |
| generation_guard.py | Watchdog limitado para streams de geração, com detecção conservadora de repetição/loop e limites para interromper produção defeituosa. |
| model_studio.py | Pipeline de importação/normalização de datasets JSONL, validação de formatos ChatML/Alpaca/ShareGPT e persistência de metadados em SQLite; não é o motor de treinamento. |
| model_studio_engine_bridge.py | Traduz e valida registros canônicos do Model Studio para a interface de dados/contratos da IA Engine. |
| ollama_runtime_tuning.py | Recomenda/aplica/restaura perfil reversível de variáveis em drop-in user-scoped do serviço Ollama; não altera unidades de sistema globais. |
