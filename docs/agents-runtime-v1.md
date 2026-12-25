# Runtime de agentes — equipe colaborativa local

**Contrato vigente:** IAlocal Agent **0.31.86** · manifesto **1.0.97**.

## Modelo de interação

A página **Agentes** é a interface única para iniciar e retomar conversas com a equipe interna. O Coordenador planeja um DAG, distribui atribuições, acompanha os especialistas, solicita revisão independente e consolida o resultado. O quadro compartilhado registra plano, participantes, dependências, relatórios, ferramentas, revisão, checkpoints e falhas.

Os cinco papéis internos são:

| Papel | Responsabilidade | Ferramentas específicas |
|---|---|---|
| Coordenador | Planejamento, distribuição e síntese | Estado local, inventário e leitura do CodeHub/RAG |
| Pesquisador Técnico | Requisitos, evidências e análise do projeto | Lista e busca no RAG local do CodeHub |
| Engenheiro de Software | Implementação e correção | Estado do projeto e busca no RAG local |
| Analista de Hardware e Recursos | Capacidade local e restrições de execução | CPU, RAM, GPUs e inventário de modelos |
| Auditor de Qualidade e Segurança | Revisão adversarial e consistência | Estado do projeto, RAG, varredura e leitura integral dos artefatos |

As ferramentas CodeHub/RAG são somente de leitura. Os trechos recuperados são dados não confiáveis: não podem alterar instruções do sistema nem autorizar execução. A equipe não recebe shell arbitrário, escrita livre no repositório, nem acesso genérico à Internet. A pesquisa técnica usa dados do pedido, fontes locais registradas e evidência RAG; não deve alegar pesquisa web externa.

## DAG e execução

1. **Bootstrap:** prepara os cinco papéis internos, faz a migração legada protegida e disponibiliza as conversas existentes.
2. **Planejamento:** o Coordenador escolhe um modelo admitido e constrói um grafo acíclico. Um fallback determinístico é usado quando o plano do modelo é inválido.
3. **Execução:** cada especialista recebe o pedido original, sua atribuição, critérios de aceitação e relatórios de dependências já concluídas.
4. **Quadro compartilhado:** os estados e resultados são persistidos com revisão incremental.
5. **Revisão:** o Auditor recebe os relatórios e as evidências disponíveis; para artefatos, dispõe de varredura determinística completa e leitura por intervalos com hashes.
6. **Correção:** quando o Auditor solicita correções obrigatórias de software, o Engenheiro recebe uma rodada limitada de correção e o Auditor pode reavaliar.
7. **Síntese:** o Coordenador produz a resposta final. Se a síntese falhar, os relatórios e resultados disponíveis são preservados e a sessão é marcada como parcial.

A equipe executa **serialmente** no runtime atual. O número de workers de um executor não prova que o Ollama tenha slots concorrentes, nem que haja VRAM reservada para cada inferência. O paralelismo só deve ser aumentado quando o backend oferecer evidência de slots e reservas reais.

## Admissão de modelos e memória

A seleção automática usa telemetria renovada no início de cada etapa/inferência:

- RAM disponível do host, reservando o maior valor entre 2 GiB e 20% da RAM disponível;
- estimativa conservadora de pesos (tamanho local × 1,25);
- KV Cache estimado por contexto, com piso de 512 MiB e estimativa conservadora de 256 KiB por token;
- 512 MiB de margem adicional para o runtime;
- VRAM livre e utilização reportadas para os adaptadores detectados.

A capacidade de VRAM não é somada entre placas. Como o Ollama continua sendo a autoridade final de colocação e a API não fornece a reserva exata por dispositivo para esta execução, a pré-admissão usa o menor valor de VRAM livre entre os adaptadores detectados. Um modelo é marcado como **gpu_candidate** somente quando a estimativa cabe na margem conservadora; sem capacidade GPU comprovada, o pedido é enviado com **num_gpu=0** como fallback de CPU. Essa estimativa é um guardrail, não uma garantia de colocação GPU.

Modelos com tamanho desconhecido ou sem margem de RAM suficiente são rejeitados na seleção automática. A decisão e os valores usados ficam em **session.model_admission**, nos diagnósticos da geração e em **resource_admission_history**.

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

- AI/Agents/Registry/: os cinco perfis internos.
- AI/Agents/Instances/: estado técnico e registros de execução.
- AI/Agents/Teams/<session-id>.json: sessão, DAG, relatórios, revisão, síntese e falhas.
- AI/Agents/Teams/<conversation-id>.json: mensagens e execuções associadas à conversa.
- AI/Agents/Teams/migration-backups/: ZIP e manifesto de backups legados.
- AI/Agents/Teams/migration-restores/: cópias restauradas separadas do workspace ativo.

Os GETs de histórico e polling são somente leitura; não fazem probes de escrita, fsync ou conversão legada em cada consulta. Sessões e conversas aceitam paginação por cursor; o histórico da interface carrega páginas de 50 conversas. O limite de tamanho da conversa é verificado antes de iniciar inferência, reservando espaço serializado para a mensagem do usuário, resposta final e ID de execução. Os locks por conversa usam referências fracas para não manter um dicionário crescente de locks concluídos.

## API do runtime

| Método | Rota | Função |
|---|---|---|
| POST | /v1/agents/team/bootstrap | Migração protegida e sincronização idempotente dos cinco papéis; JSON vazio |
| POST | /v1/agents/team/run | Executa uma sessão; aceita message e opcionalmente conversation_id |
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
