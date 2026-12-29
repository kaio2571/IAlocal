# Testes, benchmarks e CI

Base do inventário: main em b8f1bcc10a462bb1fda921e304cfc5f076e7dfb5.

## Visão de cobertura

| Área | Arquivos |
|---|---:|
| Testes Python do Agent em agent/tests/ | 97 |
| Testes de repositório em tests/ | 54 |
| Benchmarks em agent/benchmarks/ | 4 |
| Workflows | 6 |

Os nomes abaixo são inventariados individualmente. A descrição do escopo deriva do nome, imports e workflow em que o teste é chamado; não significa que o arquivo seja uma prova completa de todos os cenários daquele domínio.

## Testes Python do Agent — agent/tests/

### Runtime principal, API e agente
- test_agent.py — entrypoint, servidor HTTP e contratos integrados do Agent.
- test_agent_routes.py — rotas e regras de autorização/dispatch.
- test_agents_runtime.py — runtime, workspace e compatibilidade de agentes.
- test_http_router.py — registry HTTP e contrato OpenAPI.
- test_openai_compat.py — gateway OpenAI-compatible.
- test_mcp_server.py — protocolos MCP HTTP/stdio e compatibilidade.
- test_platform_contracts.py — validação de contratos/plataforma.
- test_environment_provisioner.py — manifesto, empacotamento e diagnóstico do ambiente.
- test_install_release.py — ativação segura de release.
- test_installer_source_resolution.py — resolução/fixação da origem do instalador.
- test_launcher_bridge.py — bridge local entre Agent e Launcher.

### Contexto, memória e retrieval
- test_adaptive_context_orchestration.py — composição adaptativa de contexto e ferramentas.
- test_adaptive_memory_controller.py — orçamento e planejamento de memória/contexto.
- test_chat_context_budget.py — orçamento de contexto do Chat.
- test_conversation_memory.py — persistência e recuperação de memória.
- test_conversation_memory_eval.py — avaliação de retrieval da memória.
- test_embedding_threshold_calibration.py — calibração dos limiares de similaridade.
- test_project_rag.py — indexação/retrieval do CodeHub e workspace.
- test_project_semantic.py — índice e retrieval semântico de projeto.
- test_rag_chunking.py — chunking estrutural de documentos/código.
- test_rag_reranker.py — reranking e seleção de resultados.
- test_rag_upgrades.py — contratos de evolução/integração RAG.
- test_retrieval_fusion.py — fusão RRF.
- test_semantic_admission.py — admissão para retrieval semântico.
- test_qwen3next_ttft_probe.py — probe/benchmark TTFT Qwen3-Next.
- test_team_context_compaction.py — compactação de contexto e fast paths de equipe.

### Anexos
- test_attachment_document_processors.py — extração de documentos Office.
- test_attachment_intelligence.py — índice lexical/inteligência de anexos.
- test_attachment_media_processors.py — PDF, imagens, mídia e OCR.
- test_attachment_processor.py — pipeline geral de anexos.
- test_attachment_processor_deep_inspection.py — deep inspection de anexos.
- test_attachment_processor_hybrid.py — retrieval híbrido de anexos.
- test_attachment_semantic.py — índice semântico de anexos.
- test_attachment_store.py — armazenamento, IDs e ownership.
- test_attachment_stream_validation.py — validação de conteúdo estruturado.
- test_attachment_uploads.py — upload binário em fragmentos.

### CodeHub e artefatos
- test_codehub.py — workspaces e operações de repositório.
- test_codehub_approval.py — autoridade de aprovação e escopos.
- test_codehub_broker.py — broker, grants e despacho de ferramentas.
- test_codehub_routes.py — handlers HTTP do CodeHub.
- test_codehub_tool_adapter.py — adaptadores de ferramentas.
- test_artifact_bundle_validator.py — validação de bundle.
- test_artifact_editing.py — edição cirúrgica de artefatos.
- test_artifact_integrity.py — hashes e integridade.
- test_artifact_runtime_verifier.py — verificação runtime isolada.
- test_artifact_workspace.py — persistência/recuperação de workspace.
- test_development_agent_pack.py — execução do pacote de especialistas.
- test_development_agent_pack_files.py — geração e contratos de arquivos pelo pacote.

### Planejamento e execução de equipes
- test_team_execution_runtime.py — lifecycle, admissão e execução compartilhada.
- test_team_orchestrator_module.py — fronteira do módulo de orquestração.
- test_team_parallelism_policy.py — política de concorrência RAM/KV/VRAM.
- test_team_planning_service.py — plano, validação e DAG.
  
### Modelos, runtimes e catálogo
- test_architecture_resolver.py — identificação de arquitetura e rota de execução.
- test_comfyui_runtime.py — descoberta/lifecycle de ComfyUI.
- test_experimental_runtime_manager.py — runtime experimental RustingStrata/Qwen.
- test_gguf_inspector.py — inspeção de cabeçalho/shards GGUF.
- test_gguf_integrity.py — snapshots de integridade GGUF.
- test_llama_cpp_agent_integration.py — integração Agent/llama.cpp.
- test_llama_cpp_runtime.py — lifecycle/build/runtime llama.cpp.
- test_media_model_manager.py — download e lifecycle de modelos de mídia.
- test_media_process_groups.py — supervisão de processos de mídia.
- test_media_workspace_layout.py — layout seguro de workspace de mídia.
- test_model_runtime_lifecycle.py — troca de runtime e leases de geração.
- test_model_studio.py — ingestão, normalização e registros de datasets.
- test_model_studio_engine_bridge.py — validação da ponte Model Studio/Engine.
- test_ollama_download_manager.py — gerenciamento de pulls Ollama.
- test_ollama_download_routes.py — rotas de download Ollama.
- test_ollama_runtime_tuning.py — perfil reversível de serviço Ollama.
- test_rustingstrata_runtime.py — adaptador RustingStrata.
- test_universal_model_catalog.py — metadados do catálogo e estimativas de requisitos.

### Hardware e estado
- test_gpu_fan.py — política e limites de ventoinha.
- test_gpu_power_service_policy.py — política de power cap.
- test_gpu_resource_manager.py — telemetria e decisão GPU-first.
- test_hardware_routes.py — rota de hardware.
- test_resource_lease_ledger.py — ledger de leases e fencing multiprocesso.
- test_settings_store.py — validação e persistência de settings.
- test_storage_routes.py — rotas de armazenamento.
- test_storage_systemd_policy.py — políticas de acesso/serviço systemd.
- test_system_routes.py — rotas de ambiente/sistema.

### Imagem, avatar, voz e instalação
- test_image_generation.py — adaptador de geração de imagem.
- test_image_model_bridge.py — ligação dos modelos aos executores.
- test_image_model_compatibility.py — análise de compatibilidade de checkpoint.
- test_image_routes.py — rotas de imagem.
- test_image_runtime_post_routes.py — rotas POST de runtime de imagem.
- test_openani_runtime.py — runtime OpenANI.
- test_voice_install_manager.py — instalação/preparação de voz.
- test_voice_lifecycle.py — lifecycle do runtime de voz.
- test_voice_runtime_server.py — servidor de síntese.
- test_voice_runtime_supervision.py — supervisão do processo de voz.
- kokoro_install_smoke.py — smoke test real de download, build C++ pinado e síntese pt-BR.

## Testes de repositório — tests/

### Equipes, artefatos e histórico
- agents-team-artifacts.test.cjs
- agents-team-conversations.test.cjs
- agents-team-live-progress.test.cjs
- agents-team-run-resilience.test.cjs
- artifact-runtime-verifier.browser.py

### Avatar, estado facial e fala
- avatar-geometry-optimizer.test.cjs
- avatar-integration.test.cjs
- avatar-live-motion.test.cjs
- avatar-openani-only.test.cjs
- avatar-session.test.cjs
- avatar-state.test.cjs
- avatar-storage.test.cjs
- chat-avatar-mode.test.cjs
- live-speech.test.cjs

### Chat, composer, stream e arquivos
- chat-code-artifacts.test.cjs
- chat-composer.browser.py
- chat-history.test.cjs
- chat-image-generation.test.cjs
- chat-math-normalization.test.cjs
- chat-stream-buffer.test.cjs
- chat-structured-files.test.cjs
- chat-ui.test.cjs
- deep-inspection-ui.test.cjs
- validate-attachments-host-e2e.py

### CodeHub, design system e navegação
- codehub-css.browser.py
- codehub-ui.test.cjs
- design-system-visual.browser.py
- design-system.test.cjs
- home-presentation.test.cjs
- ia-roadmap-integration.browser.py
- settings-layout.test.cjs
- sidebar-hover.test.cjs

### Engine, modelos e loja
- engine-page.browser.py
- engine-page.test.cjs
- experimental-models-store.test.cjs
- llama-cpp-runtime-ui.test.cjs
- media-model-compatibility.test.cjs
- media-model-download-readiness.test.cjs
- model-brand-icons.test.cjs
- model-download-queue.browser.py
- model-download-stream.test.cjs
- model-inventory-units.test.cjs
- model-location-uninstall.test.cjs
- model-store-library.test.cjs
- store-card-layout.test.cjs
- test_adaptive_token_manager.py

### Armazenamento, runtime e toolchain
- llama-runtime-adaptive.browser.py
- local-settings-persistence.test.cjs
- media-download-progress.test.cjs
- storage-explorer.browser.py
- storage-treemap.test.cjs
- toolchain-smoke.c
- toolchain-smoke.cpp

### Voz
- voice-settings.test.cjs

## Benchmarks — agent/benchmarks/

| Arquivo | Finalidade |
|---|---|
| agents_runtime_benchmark.py | Campanha longa de estabilidade/desempenho do runtime de agentes. |
| attachment_hybrid_retrieval_benchmark.py | Qualidade/custo de retrieval híbrido de anexos. |
| context_reliability_benchmark.py | Confiabilidade do planejamento e recuperação de contexto. |
| team_scenario_benchmark.py | Campanhas de cenários compartilhados de equipes. |

Benchmark mede comportamento em um conjunto e ambiente definidos; não deve ser apresentado como garantia universal de throughput ou qualidade.

## Workflows — .github/workflows/

| Workflow | Gatilhos/escopo | O que valida |
|---|---|---|
| agent-tests.yml | push e pull_request em main | Python 3.10/3.12, sintaxe Bash/JS, JSON, compileall Python, smoke C/C++, Ruff/Mypy focalizados, pacote Agent, testes Python e contratos JS. |
| chat-composer-web-quality.yml | push/PR com alterações nos caminhos web/arquivos listados | IA Roadmap V1 estático e testes Chromium/Playwright para páginas, composer, CodeHub, storage, Engine, artefatos e runtimes. |
| avatar-integration.yml | PR com alterações de avatar/chat/voz relacionadas | Sintaxe e contratos dos módulos de avatar, estado, geometria, sessão, OpenANI e integração de fala. |
| kokoro-install-smoke.yml | push/PR nos arquivos de voz listados e workflow_dispatch | Download real, build C++ pinado e síntese em português brasileiro. |
| native-launcher.yml | push/PR em Launcher, packaging e bridge | rustfmt, testes Rust, Clippy, build release, source pin e build/verificação do pacote Arch. |
| launcher-release.yml | push main em metadados do pacote, PR do workflow e workflow_dispatch | Build da release, validação de source pin, metadados, checksums e publicação do pacote. |

## Configuração de análise estática

pyproject.toml define Ruff para Python 3.10, linha de 120 caracteres e regras E4/E7/E9/F. Mypy está configurado para Python 3.10, mas limita a análise a http_router.py, openai_compat.py, mcp_server.py e artifact_integrity.py; também ignora imports e não os segue. O workflow compila todas as fontes Python, mas não executa Ruff ou mypy sobre todos os módulos.

## Evidência de CI no momento da auditoria

A PR #504, que precede o snapshot, teve CI pré-merge aprovado e foi integrada no SHA desta auditoria. O workflow de Agent disparado por push do commit b8f1bcc10a462bb1fda921e304cfc5f076e7dfb5 estava parcialmente em execução na última consulta:
- Python 3.10 e 3.12: concluídos com sucesso.
- Benchmark de admissão de contexto e recuperação de resposta vazia: sucesso.
- Benchmark de runtime de 10 mil passos: sucesso.
- Campanha de cenários de equipe de mil passos: ainda em execução.
O workflow Native GTK4 Launcher também estava em execução:
- verificação do source pin: sucesso.
- rust-linux e build do pacote Arch: em execução.

Esse registro é uma observação temporal, não o resultado final dessas execuções. Antes de considerar a auditoria documental concluída em CI, os estados finais devem ser consultados nos runs do commit correspondente.

## Lacunas de cobertura a acompanhar

- A compilação de Python e o parse JSON são gates amplos; lint/type-check são parciais.
- Testes unitários de adapters não substituem instalação real e execução com drivers, GPU, modelo e filesystem do computador de destino.
- Testes browser cobrem páginas selecionadas e fluxos definidos; não provam acessibilidade/usabilidade de todos os estados.
- O workflow Launcher verifica o build do pacote e payload no runner Arch; validação visual e integração com systemd em uma máquina real são etapas distintas.
- Benchmarks devem registrar hardware, versão de runtime, modelo, parâmetros e repetição para comparações reproduzíveis.


## Testes adicionais identificados na conferência de cobertura

| Arquivo | Escopo |
|---|---|
| test_catalog_routes.py | Contrato da rota HTTP de catálogo. |
| test_chat_model_routes.py | Rota HTTP de modelos disponíveis para Chat. |
| test_chat_model_switch.py | Troca de modelo e lifecycle associado ao Chat. |
| test_chat_streaming.py | Transporte e comportamento de streaming do Chat. |
| test_engine_contracts.py | Tipos, schemas e invariantes dos contratos da IA Engine. |
| test_self_update.py | Consulta, comparação e agendamento de atualização do Agent. |
| test_stable_diffusion_cpp_runtime.py | Build, estado e lifecycle de stable-diffusion.cpp. |
