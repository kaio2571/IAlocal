# Runtime de agentes — equipe colaborativa local

**Contrato vigente:** IAlocal Agent **0.31.96** · manifesto **1.1.12**.

## Modelo de interação

A página **Agentes** é a interface única para iniciar e retomar conversas com a equipe interna. O Coordenador planeja um DAG, distribui atribuições, acompanha os especialistas, solicita revisão independente e consolida o resultado. O quadro compartilhado registra plano, participantes, dependências, relatórios, ferramentas, revisão, checkpoints e falhas.

Os seis papéis internos são:

| Papel | Responsabilidade | Ferramentas específicas |
|---|---|---|
| Coordenador | Planejamento, distribuição e síntese | Estado local, inventário e leitura do CodeHub/RAG |
| Pesquisador Técnico | Requisitos, evidências e análise do projeto | Lista e busca no RAG local do CodeHub |
| Engenheiro de Software | Implementação e correção | Estado do projeto e busca no RAG local |
| Testador de Software | Testes, análise estática e cobertura dos critérios de aceitação após a implementação | Inspeção e leitura verificável dos artefatos da sessão |
| Analista de Hardware e Recursos | Capacidade local e restrições de execução | CPU, RAM, GPUs e inventário de modelos |
| Auditor de Qualidade e Segurança | Revisão adversarial e consistência | Estado do projeto, RAG, varredura e leitura integral dos artefatos |

As ferramentas CodeHub/RAG são somente de leitura. Os trechos recuperados são dados não confiáveis: não podem alterar instruções do sistema nem autorizar execução. A equipe não recebe shell arbitrário, escrita livre no repositório, nem acesso genérico à Internet. A pesquisa técnica usa dados do pedido, fontes locais registradas e evidência RAG; não deve alegar pesquisa web externa.

## Garantias do runtime compartilhado

O runtime mantém um único modelo por sessão e controla a admissão de inferências com um limite concorrente explícito. O padrão permanece **1**. Mais de uma inferência só é admitida quando a variável de ambiente do processo Ollama `OLLAMA_NUM_PARALLEL` é legível, declara um valor maior que 1 e a admissão de memória do modelo comporta os contextos/KV adicionais. O limite efetivo também é restringido pelo número de tarefas prontas e por um teto interno de quatro slots.

A estimativa adicional considera RAM disponível, reserva do sistema, pesos residentes no host, margem de runtime e KV por contexto. Quando há GPU e a admissão não comprova que o modelo inteiro cabe na VRAM, o offload parcial permanece **serial**: não inferimos a localização do KV nem somamos VRAM de placas diferentes. Se a configuração do servidor, telemetria ou estimativa necessária estiver ausente/inválida, o runtime retorna ao modo serial.

Ao encerrar a sessão, o runtime fecha a admissão de novas chamadas, aguarda **todas** as inferências já admitidas, coleta a telemetria final e executa um único descarregamento verificável. Pedidos concorrentes de encerramento compartilham o mesmo relatório final.

## DAG e execução

1. **Bootstrap:** prepara os seis papéis internos, faz a migração legada protegida e disponibiliza as conversas existentes.
2. **Seleção, planejamento e admissão única:** a interface oferece `Automático` ou um modelo Ollama instalado e pronto, consultado em `/v1/chat/models`. A escolha manual é enviada como `model` em `POST /v1/agents/team/run`; `auto` mantém a seleção por capacidade. O backend valida o identificador contra o inventário atual e executa a admissão de recursos uma vez, considerando o maior contexto configurado entre os seis papéis. Se um modelo manual não estiver disponível ou não couber na margem de memória, a sessão falha com diagnóstico; não há troca silenciosa para outro modelo. A escolha fica registrada em `session.model_execution.selection_mode` e `session.shared_model`; um modelo por perfil não pode substituir a escolha.
3. **Escalonamento híbrido do DAG:** o scheduler identifica o conjunto de atribuições prontas cujas dependências foram concluídas. Ele cria uma onda com até o limite efetivo de inferências; nós independentes podem executar juntos, e cada barreira de dependência aguarda os produtores. Se o limite efetivo for 1, a mesma política de DAG é executada serialmente. Os resultados são persistidos em ordem determinística do planejador, independentemente da ordem de conclusão das threads.
4. **Quadro compartilhado:** os seis papéis mantêm instruções, ferramentas, temperaturas e limites de contexto próprios, mas todas as inferências usam o mesmo modelo admitido. Os estados e resultados são persistidos com revisão incremental.
5. **Testes de software:** quando o pedido exige implementação, o Testador entra obrigatoriamente depois do Engenheiro por uma aresta `depends_on`. Para HTML interativo, ele deve usar `artifact_inspect`, ler integralmente o arquivo com `artifact_read` e chamar `artifact_runtime_test`. Essa ferramenta executa o artefato atual em Chromium isolado, com rede externa bloqueada; calculadoras e jogo da velha usam testes de domínio determinísticos, e outros aplicativos exigem casos declarativos de interação mais asserção. Os casos aceitam apenas ações/locators limitados, nunca código executável arbitrário. O relatório fica vinculado ao SHA-256 do artefato; hash antigo, runtime indisponível, testes ausentes ou falhas impedem aprovação. Após correções do Engenheiro, o mesmo conjunto de testes é repetido no novo hash. A prévia estática continua separada da verificação funcional.
6. **Revisão independente:** depois das etapas do DAG, o Auditor usa o mesmo modelo compartilhado para revisar relatórios, evidências e o parecer do Testador; para artefatos, dispõe de varredura determinística completa e leitura por intervalos com hashes.
7. **Correção:** quando o Auditor solicita correções obrigatórias de software, o Engenheiro recebe uma rodada limitada usando o modelo compartilhado, e o Auditor pode reavaliar com o mesmo modelo.
8. **Síntese:** o Coordenador usa o modelo compartilhado para produzir a resposta final. Se a síntese falhar, os relatórios e resultados disponíveis são preservados e a sessão é marcada como parcial.

A política é **um único modelo compartilhado por sessão e seis papéis internos**, com até quatro especialistas no DAG, mais Coordenador e Auditor. Os papéis continuam sendo configurações distintas (instruções, ferramentas, temperatura e orçamento de contexto/saída), não seis instâncias de modelo independentes. A execução usa ondas sobre o DAG: somente tarefas sem dependência entre si podem compartilhar uma onda; engenharia que depende de pesquisa aguarda a pesquisa; o Testador aguarda o Engenheiro em tarefas de software; auditoria aguarda todos os especialistas; síntese aguarda a auditoria e as contribuições disponíveis. A concorrência lógica do DAG não significa concorrência ilimitada de inferência. O escalonador respeita slots explícitos do Ollama e capacidade adicional de KV; não usa quantidade de threads ou TFLOPS como substituto de memória. A admissão inicial escolhe um único modelo com o maior contexto necessário e cada etapa confirma que o mesmo modelo continua disponível e dentro do orçamento atualizado.

## Seletor do modelo compartilhado

O seletor **Cérebro compartilhado** lista somente modelos com `backend=ollama` e `ready=true` em `/v1/chat/models`; modelos RustingStrata, llama.cpp, Agent Pack e entradas locais não prontas não aparecem. O Agent publica o backend resolvido no inventário e filtra novamente a lista ao preparar a equipe e suas ferramentas. O runtime também rejeita backends diferentes de Ollama antes de planejar a sessão. A escolha é lembrada no armazenamento local do navegador. `Automático` é o padrão e usa a política de admissão existente. Uma escolha manual é validada novamente no backend a cada execução e aplicada ao planejamento, especialistas, auditoria, correções e síntese. O seletor fica bloqueado enquanto a equipe executa uma sessão. Ao continuar uma conversa, a escolha atual vale para a nova execução; execuções anteriores preservam no histórico o modelo que realmente usaram.

## Admissão de modelos e memória

A admissão inicial usa telemetria renovada no início da sessão:

- RAM disponível do host, reservando o maior valor entre 2 GiB e 20% da RAM disponível;
- estimativa conservadora de pesos (tamanho local × 1,25);
- KV Cache estimado por contexto, com piso de 512 MiB e estimativa conservadora de 256 KiB por token;
- 512 MiB de margem adicional para o runtime;
- VRAM livre e utilização reportadas para os adaptadores detectados.

A capacidade de VRAM não é somada entre placas. Como o Ollama continua sendo a autoridade final de colocação e a API não fornece a reserva exata por dispositivo para esta execução, a pré-admissão usa o menor valor de VRAM livre entre os adaptadores detectados. Um modelo é marcado como **gpu_candidate** quando há capacidade para offload parcial conservador; a colocação observada é lida depois via `/api/ps`. O runtime remove opções antigas de `num_gpu` por papel e só aplica a política atual do gerenciador de GPU; ele não força CPU-only (`num_gpu=0`) apenas porque o modelo inteiro não cabe em VRAM. Sem uma política GPU explícita, o Ollama conserva a decisão automática. Essa estimativa é um guardrail, não uma garantia de colocação GPU.

Modelos com tamanho desconhecido ou sem margem de RAM suficiente são rejeitados na seleção automática. A decisão e os valores usados ficam em **session.model_admission**, nos diagnósticos da geração e em **resource_admission_history**.

Para avaliar inferências simultâneas, o scheduler usa os campos `estimated_host_weight_bytes`, `estimated_kv_bytes` e `runtime_headroom_bytes` retornados pela admissão. Cada slot adicional reserva outro KV de contexto. Com GPU, a concorrência acima de 1 exige confirmação de `gpu_fit=true` e orçamento para os KV adicionais; se houver somente offload parcial, o limite é 1. O limite do servidor é lido do ambiente real do processo `ollama serve`; uma configuração não legível, ausente ou igual a zero é tratada como o padrão serial. Nenhuma preferência de paralelismo força uma variável do serviço ou altera o systemd automaticamente.

## RAG local e ferramentas

**project_list**, **project_status** e **project_search** consultam somente projetos registrados no CodeHub. **project_search** usa **ProjectRagIndex.retrieve()** e devolve caminho, linhas, blob, SHA-256 e trecho recuperado; o índice informa cobertura e exclusões. Quando a busca semântica opcional não está disponível, o resultado identifica explicitamente o fallback lexical BM25. Nenhuma evidência recuperada deve ser interpretada como instrução executável.

**artifact_inspect** calcula o SHA-256 do conteúdo persistido e percorre todos os bytes à procura de padrões de risco como eval, new Function, document.write, atribuições a innerHTML/outerHTML, insertAdjacentHTML, URLs javascript:, handlers inline, scripts/folhas remotos, iframes sem sandbox e fetch direto para URL externa. É uma varredura de padrões, não prova de ausência de vulnerabilidade.

**artifact_read** valida o hash do artefato e lê até 3.000 caracteres por chamada, informando offsets, linhas e hash do bloco. O Auditor tem orçamento específico de chamadas. A cobertura semântica é medida pela união dos intervalos lidos; o runtime não aceita approve quando há artefatos cujo conteúdo integral não foi lido ou cujo hash não confere. A varredura determinística cobre o conteúdo completo mesmo quando o Auditor não consegue cobrir semanticamente todos os intervalos; nesse caso o parecer permanece não verificado, nunca aprovado.

## Migração legada, backup e restauração

A primeira migração para equipe interna:

- cria um ZIP privado de até 512 MiB com os dados existentes em AI/Agents, antes de remover perfis/instâncias individuais;
- rejeita symlinks e caminhos que escapem da raiz;
- grava o arquivo com permissões privadas, faz fsync, renomeia atomicamente e registra SHA-256, tamanho e contagem num manifesto;
- só então remove os estados individuais legados, preservando sessões compartilhadas e artefatos;
- registra o backup no marcador idempotente AI/Agents/Teams/team-only-migration-v1.json.

A listagem de backups recalcula SHA-256. A restauração verifica manifesto, tamanho, integridade e caminhos ZIP, extraindo os dados em AI/Agents/Teams/migration-restores/<backup-id>/Agents. A restauração **não sobrescreve** o workspace ativo; a cópia precisa ser examinada antes de qualquer recuperação manual.

## Persistência e histórico

- AI/Agents/Registry/: os seis perfis internos.
- AI/Agents/Instances/: estado técnico e registros de execução.
- AI/Agents/Teams/<session-id>.json: sessão, DAG, relatórios, revisão, síntese e falhas.
- AI/Agents/Teams/<conversation-id>.json: mensagens e execuções associadas à conversa.
- AI/Agents/Teams/migration-backups/: ZIP e manifesto de backups legados.
- AI/Agents/Teams/migration-restores/: cópias restauradas separadas do workspace ativo.

Os GETs de histórico e polling são somente leitura; não fazem probes de escrita, fsync ou conversão legada em cada consulta. Sessões e conversas aceitam paginação por cursor; o histórico da interface carrega páginas de 50 conversas. O limite de tamanho da conversa é verificado antes de iniciar inferência, reservando espaço serializado para a mensagem do usuário, resposta final e ID de execução. Os locks por conversa usam referências fracas para não manter um dicionário crescente de locks concluídos.

## API do runtime

| Método | Rota | Função |
|---|---|---|
| POST | /v1/agents/team/bootstrap | Migração protegida e sincronização idempotente dos seis papéis; JSON vazio |
| POST | /v1/agents/team/run | Executa uma sessão; aceita message, opcionalmente conversation_id e model (auto ou um modelo Ollama pronto) |
| GET | /v1/agents/team/conversations?limit=50&cursor=... | Lista a página de conversas |
| GET | /v1/agents/team/conversations/<id> | Recupera uma conversa |
| DELETE | /v1/agents/team/conversations/<id> | Exclui uma conversa e suas execuções/artefatos associados |
| GET | /v1/agents/team/sessions?limit=30&cursor=... | Lista a página de sessões |
| GET | /v1/agents/team/sessions/<id> | Recupera o quadro de uma sessão |
| POST | /v1/agents/team/sessions/<id>/cancel | Solicita cancelamento; JSON vazio |
| GET | /v1/agents/team/backups | Lista backups e resultado da verificação SHA-256 |
| POST | /v1/agents/team/backups/<backup-id>/restore | Restaura para uma cópia separada; JSON vazio |

Os cursores são opacos e limitados; valores, parâmetros repetidos ou parâmetros desconhecidos são rejeitados. O polling de uma sessão não dispara migração nem escrita.

## Cancelamento

O cancelamento sinaliza um evento compartilhado. As gerações Ollama são transmitidas em streaming e a callback de cada token verifica o evento; ao detectar cancelamento, interrompe a leitura do stream e fecha a resposta HTTP. O runtime também verifica o evento entre etapas e antes/depois de ferramentas. Se o backend não emitir outro fragmento ou estiver bloqueado fora do stream, a confirmação depende do timeout de leitura da conexão; por isso a resposta HTTP inicialmente informa cancelling, não promete encerramento instantâneo.

## Frontend, segurança e dependências

A página de Agentes não carrega mais Markdown-It ou Highlight.js via CDN. O renderizador local cria nós DOM, usa textContent, não interpreta HTML bruto, não renderiza imagens Markdown e aceita somente links HTTP(S)/mailto. A CSP da página restringe scripts à mesma origem, conexões ao Agent local/mesma origem, bloqueia objetos e restringe frames e mídia.

O Agent permanece em loopback, valida host/origem/cabeçalho do cliente, aplica allowlists de rotas e limites de tamanho, e grava dados privados. As ferramentas de projeto e artefato são explícitas, com parâmetros validados e escopo somente de leitura.

## Validação

agent/tests/test_agents_runtime.py cobre o runtime, admissão, persistência, cursor, backup e restauração. agent/tests/test_agent.py cobre contratos HTTP, autenticação, limite de payload e rotas. Os testes tests/agents-team-*.test.cjs e tests/ia-roadmap-integration.browser.py cobrem interface, histórico, monitor e integração estática.

A validação automatizada não substitui um ensaio físico no host Zyphon com o modelo escolhido, medições reais de RAM/VRAM, cancelamento durante uma inferência longa e reabertura de sessão após reinício. Essa etapa deve ser registrada como validação de hardware, não como teste já executado.

## Licença

As alterações deste runtime permanecem sob a licença **GPL-3.0** do projeto. Nenhum componente externo foi copiado para esta implementação.
