# Adaptive Token & Context Manager

Status: o AMCS agora fornece um planejador compartilhado de RAM/KV/contexto para Ollama, llama.cpp e RustingStrata. A aplicação continua específica de cada executor; a admissão de prompt, reserva de saída e margem permanecem no planejador compartilhado. As estimativas ainda não substituem medição física nem tokenizer do modelo. Calibração física no Zyphon permanece NOT_RUN.\n\nArquitetura e limites: [Adaptive Memory & Context System](architecture/adaptive-memory-context-system.md).

**Escopo da política de 40%:** o planejador compartilhado de prompt não equivale a uma política universal de RAM. Na revisão auditada, 40% é um orçamento de KV do llama.cpp; RustingStrata ainda usa 4K fixos e Ollama estima capacidade com 20% de `MemAvailable`. A auditoria completa, os achados por backend e o desenho para seleção do maior contexto seguro estão em [Auditoria de RAM dinâmica, KV cache e contexto adaptativo](architecture/live-ram-kv-context-budget-40-percent-audit-2026-12-16.md). A integração universal permanece pendente.

## Behavior

- Normal chat explicitly sends `num_ctx` and `num_predict` rather than inheriting implicit Ollama defaults.
- The selected context is obtained from the existing `/api/show` metadata and conservative host-memory planner; unknown metadata falls back to the existing 4,096-token context.
- Context is bounded to 2,048–16,384 tokens. This release intentionally does not raise the 16K ceiling until GPU/VRAM telemetry and host validation are available.
- Default output reserve is 2,048 tokens; generated-file output is bounded to 4,096 tokens instead of unbounded `num_predict=-1`.
- Attachment planning reserves 2,048 output tokens and retains full-context/Deep Inspection behavior without silent truncation.
- Explicit caller options are preserved, but context/output bounds are enforced.

## Limits and follow-up

The byte-based attachment estimator is not a model tokenizer. The current resource planner primarily uses available host memory and model architecture metadata; it does not yet have a validated AMD VRAM/KV-cache measurement. The selected context is therefore a conservative planning value, not a guarantee that every model can allocate it. The next stage should add tokenizer-aware counting where available, GPU/VRAM telemetry, and empirical per-model calibration before increasing the ceiling.

## Verification

O CI executa `PYTHONPATH=. python -m unittest discover -s tests -p "test_adaptive_token_manager.py" -v` e a suíte completa do Agent em Python 3.10/3.12. Validação física permanece necessária antes de elevar limites de contexto ou declarar compatibilidade específica de hardware.


## Shared Chat Context Admission — 2026-12-10

O módulo `agent/chat_context_budget.py` aplica uma verificação final independente do backend antes de abrir a conexão de inferência:

- Conta bytes UTF-8 do conteúdo das mensagens com o estimador explícito `utf8_bytes_x_2_over_3_plus_message_framing_v1`, somando uma reserva de formatação por mensagem.
- Reserva a quantidade efetiva de saída (`num_predict` no Ollama ou `max_tokens` no llama.cpp) e uma margem operacional de 64–256 tokens ajustada ao tamanho da janela.
- Rejeita o envio com `chat_context_budget_exceeded` e detalhes numéricos quando a estimativa excede a janela configurada. Não remove mensagens, não corta conteúdo e não depende do servidor rejeitar a solicitação.
- Retorna `context_plan` com janela, estimativa, reserva de saída, margem, orçamento disponível e indicação explícita de que a contagem não é exata.

O planejador é aplicado tanto a mensagens normais quanto a mensagens enriquecidas com anexos. O Full Context/Deep Inspection continua responsável por selecionar e declarar a cobertura dos anexos; o planejador compartilhado verifica o prompt final já montado.

**Limites:** a estimativa UTF-8 não é tokenização real e pode diferir por arquitetura, tokenizer, template de chat e conteúdo multimodal. A margem reduz risco, mas não é prova de que o backend alocará o contexto. O limite de saída é o orçamento solicitado, não uma promessa de que a resposta terá esse tamanho. O calibrador físico por modelo continua pendente.

**Novos gates:** testes unitários do planejador, rejeição antes de abrir upstream em Ollama e llama.cpp, e confirmação de que o plano retornado identifica a reserva usada.


## Chat Generation Pipeline & User Feedback — 2026-12-10

A geração local agora registra separadamente os estágios que antes apareciam para o usuário como uma única espera:

- **Preparação do modelo:** consulta local a `/api/ps` para saber se o modelo já está residente em memória; o Agent informa um estado de inicialização fria ou modelo pronto. Falha da consulta é tratada como estado desconhecido, não como erro.
- **Planejamento / Think:** o primeiro evento do canal de pensamento gera um marcador de atividade com tempo até o início do trabalho interno. O conteúdo de pensamento não é confundido com a resposta final.
- **Primeiro conteúdo visível:** o tempo é medido separadamente desde o início da requisição até o primeiro fragmento textual.
- **Leitura do prompt e geração:** o Agent registra as durações e contagens fornecidas pelo Ollama para avaliação do prompt e geração, calculando velocidades observadas quando há dados válidos.
- **Geração estruturada de arquivos:** os mesmos eventos de atividade e métricas são encaminhados pela rota de arquivos; o navegador mostra planejamento, montagem e conferência. Os arquivos só aparecem após a conclusão e validação do JSON estruturado.

O chat comum escolhe a menor janela de contexto disponível entre 2K, 4K, 8K e 16K que comporte a estimativa do prompt, a reserva de saída e a margem operacional. Se nem a maior janela disponível comportar o pedido, a camada compartilhada rejeita antes do envio; mensagens não são cortadas. A geração estruturada mantém sua reserva de saída própria para evitar reduzir a integridade do código gerado.

**Limites de desempenho:** estes dados melhoram o diagnóstico e o uso de memória/KV cache; não são uma promessa de maior tokens/s. A velocidade de decodificação continua dependendo do modelo, quantização, CPU/GPU, memória, cache e contenção de I/O. A calibração física e a comparação antes/depois no Zyphon permanecem necessárias para afirmar ganho real.

**Experimento obrigatório:** comparar modelo residente vs. inicialização fria, Think ligado vs. desligado e prompts curtos vs. longos; registrar tempo de carregamento, tempo de avaliação do prompt, latência até o primeiro conteúdo e tokens/s de saída.
