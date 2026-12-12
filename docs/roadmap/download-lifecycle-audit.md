# Auditoria do ciclo de downloads

**Data:** 2026-12-02  
**Escopo:** download de modelos Ollama, downloads especializados Hugging Face (TTS/imagem), download direto de arquivos individuais e integração visual.  
**Estado:** correções implementadas; CI #752 aprovada no HEAD `f09843bb3b30f9fb42208101b46805162b1087ef`; transferência real/E2E no host não executados.

## 1. Resumo executivo

A inspeção encontrou falhas concretas na experiência de download Ollama e lacunas de integridade do armazenamento dos downloads especializados.

1. A página de detalhes tentava ler como JSON único um endpoint que responde NDJSON. O erro de parsing era engolido, e a interface podia anunciar que a instalação havia começado sem consumir o stream. Foi substituída pelo leitor NDJSON compartilhado com a Loja.
2. A API Ollama reporta `completed` e `total` por digest/blob, não como progresso agregado do modelo. O adaptador local preservava os contadores entre digests e a UI apresentava o resultado como se fosse uma barra única. Agora os contadores são reiniciados quando o digest muda, e a interface identifica a porcentagem como pertencente à camada atual.
3. A Loja e a página de detalhes não ofereciam cancelamento explícito do pull Ollama. Ambas agora permitem abortar o request de streaming e indicam que a tentativa pode ser retomada posteriormente.
4. A pré-checagem do downloader especializado não rejeitava links simbólicos preexistentes nos diretórios de destino/cache antes de começar a gravar.
5. A reserva de espaço em disco considerava o novo download, mas não o restante dos downloads ativos. Agora a soma de bytes restantes em tarefas ativas entra no cálculo de espaço disponível antes de aceitar uma nova tarefa.

## 2. Fluxo Ollama

### Contrato observado

O Agent envia `POST http://127.0.0.1:11434/api/pull` em loopback, com `stream: true`, e transmite NDJSON para o navegador pelo endpoint local `/v1/models/pull`. O stream contém eventos de estado, eventos de transferência por digest e um evento terminal de sucesso. A documentação Ollama descreve `digest`, `total` e `completed` para cada blob; pulls cancelados podem retomar o trabalho e chamadas simultâneas compartilham o progresso. Referência: [Ollama API — Pull a Model](https://docs.ollama.com/api/pull).

### Correções

- Um único leitor NDJSON (`consumeOllamaPullStream`) trata respostas HTTP não-2xx, eventos NDJSON fragmentados entre chunks, erros de protocolo, cancelamento do reader e ausência de evento terminal.
- A Loja e a página de detalhes usam esse mesmo leitor; nenhuma delas tenta fazer `response.json()` no stream.
- O Agent identifica o digest ativo, zera os contadores na troca de blob e nos estágios sem transferência, limita `completed` a `total` e envia `progress_scope` explícito.
- A interface apresenta bytes e percentual como progresso da camada/digest atual, sem afirmar que o valor representa o total do modelo.
- A Loja e a página de detalhes mostram ação explícita de cancelamento ligada ao `AbortSignal` do request. O estado apresentado é “interrompido/retomável”, não “instalado”.

### Limites

- O endpoint Ollama é request-scoped; não há um ledger persistente de jobs Ollama equivalente ao sistema especializado Hugging Face.
- A interrupção via desconexão do stream depende do comportamento do servidor Ollama no host. A documentação descreve retomada de pulls cancelados, mas a integração com uma transferência real não foi executada nesta auditoria.
- O percentual é por digest; o protocolo não fornece, nesses eventos, um percentual global confiável do modelo inteiro.

## 3. Downloads especializados Hugging Face

### Controles observados

- Catálogo local allowlisted: categoria/model_id selecionam repositórios conhecidos; o navegador não envia URLs ou caminhos de repositório arbitrários.
- Inspeção de metadados antes de iniciar: revisão remota fixada, allow-patterns, caminhos relativos seguros, tamanhos conhecidos e limite de tamanho do modelo.
- Token opcional validado e encaminhado apenas pelo ambiente do worker; não é colocado na linha de comando nem no estado JSON persistido.
- Ambiente isolado `MediaDownloader`; paralelismo limitado no worker e máximo de duas tarefas simultâneas.
- Estado local durável, log por job, polling após reload, cancelamento do grupo de processos e estados distintos para download, preparação, falha e cancelamento.
- Para modelos de voz, os pesos baixados não são tratados como runtime pronto: preparação/benchmark/ativação são estágios separados e só adaptadores verificados podem prosseguir.

### Correções

- Caminhos de jobs, registry, cache, destino e arquivos planejados são verificados antes de escrita; links simbólicos preexistentes ou componentes que não sejam diretórios são rejeitados.
- O worker repete a verificação do destino, subdiretório, cache Hugging Face e caminhos dos arquivos imediatamente antes de invocar `snapshot_download`, reduzindo a janela entre preflight e gravação.
- O cálculo de espaço exigido soma os bytes restantes reservados por tarefas ativas, além do novo plano e da reserva operacional fixa. Progresso corrompido não libera a reserva: o cálculo falha de forma conservadora.

### Limites e riscos residuais

- A verificação local de conclusão compara os arquivos esperados e seus tamanhos; este fluxo não grava um SHA-256 local próprio para cada peso no recibo final. O mecanismo de cache/verificação de integridade de `huggingface_hub` continua responsável pela transferência subjacente. A documentação do cliente descreve `revision` fixada, `allow_patterns`, `local_dir` e `max_workers`: [snapshot_download](https://huggingface.co/docs/huggingface_hub/en/package_reference/file_download#huggingface_hub.snapshot_download).
- A defesa por `lstat` e revalidação do worker protege contra links simbólicos que já existam nas verificações. Ela não equivale a operações filesystem baseadas em `openat/O_NOFOLLOW` transacionais para cada criação; uma corrida deliberada por outro processo sob a mesma conta local continua sendo um limite.
- Retomada real, consumo máximo de disco em tarefas simultâneas, cancelamento real, integridade dos arquivos resultantes e preparação de TTS precisam de validação no host, com modelo/revisão, logs e métricas registrados.

## 4. Downloads diretos do catálogo universal

O detalhe de catálogo só abre diretamente um arquivo quando a URL é HTTPS, pertence a `huggingface.co` e contém `/resolve/`. Esse caminho usa o gerenciador de download do navegador e representa **um arquivo individual**, não um snapshot completo de modelo. A UI informa que modelos fragmentados podem exigir artefatos adicionais. Não é contabilizado como instalação gerenciada nem marcado como modelo pronto.

## 5. Matriz de validação

| Verificação | Estado nesta branch |
|---|---|
| Leitor NDJSON compartilhado, fragmentação de chunks, evento terminal e erros | Implementado com teste automatizado |
| Troca de digest e reinício correto dos contadores | Implementado com teste Python |
| Cancelamento explícito nas duas superfícies Ollama | Implementado com regressão estática |
| Rejeição de symlink no destino e nos subdiretórios do worker | Implementado com testes Python |
| Reserva agregada de espaço de downloads ativos | Implementado com testes Python |
| Mapeamento HTTP do erro de destino inseguro | Implementado com teste da rota |
| CI Python 3.10/3.12 no HEAD `f09843bb3b30f9fb42208101b46805162b1087ef` | **PASS — execução #752**, os dois jobs concluídos com sucesso |
| Navegador real (fluxo, console, requests, cancelamento e screenshots) | **NOT_RUN** |
| Download real Hugging Face de tamanho representativo | **NOT_RUN** |
| Download real Ollama com múltiplos digests e cancelamento/retomada | **NOT_RUN** |
| Validação física, I/O, espaço livre e recuperação no Zyphon | **NOT_RUN** |

## 6. Contrato de mensagens de compatibilidade e instalação da Loja

A Loja e a página de detalhes usam o contrato compartilhado `IAlocalMediaCompatibility.formatCompatibilityGuidance` e os auxiliares de apresentação do catálogo. O objetivo é manter semântica idêntica para Ollama, TTS, modelos de imagem e registros do catálogo universal.

Cada cartão comunica, quando houver evidência:
- classificação estimada (compatível, limitado, incompatível ou não verificado);
- motivo técnico calculado pela capacidade física instalada, separando pressão momentânea de memória;
- modo de processamento e estado de validação do backend, sem assumir que RAM/VRAM suficiente comprova execução;
- origem/confiança dos requisitos (metadados publicados, estimativa calculada, referência do catálogo ou desconhecida);
- estado do ciclo de instalação/runtime (não verificado, offline, baixando, interrompido, falhou, baixado ainda não preparado ou pronto).

Regras específicas:
- A indicação de Vulkan não validado só é aplicada ao hardware AMD quando o cadastro do modelo marca essa incerteza. Outros fornecedores recebem uma mensagem genérica de backend não validado ou a estimativa adequada ao seu caminho de execução.
- Para Ollama, a interface distingue Agent não consultado/indisponível, Ollama offline e modelo instalado. “Instalado” não é apresentado como prova de inferência.
- Para TTS, “baixado” e “runtime pronto” são estados diferentes. A preparação e validação do executor são explícitas.
- Para modelos de imagem, o download de pesos em staging não significa que o executor esteja integrado, preparado ou apto a gerar.
- Para catálogo universal, o link direto representa um arquivo individual; não equivale a snapshot completo ou instalação de runtime.
- A página de detalhes recalcula a avaliação com o mesmo objeto de requisitos normalizado do cartão a cada novo snapshot de hardware.
- Mensagens são criadas com `textContent`; dados externos do catálogo não são interpretados como HTML.

A estimativa de hardware continua sendo uma referência de elegibilidade, não uma garantia de carregamento, qualidade, velocidade ou inferência. A validação física por backend e modelo permanece um gate separado.

## 7. Critério de conclusão

CI verde valida apenas os testes executados no commit. Não comprova uma transferência real, a interação de cancelamento no navegador ou o comportamento físico do armazenamento do host. Esses gates permanecem explícitos para a próxima validação operacional.


## 8. Supervisão de processos e concorrência entre instâncias

**Hardening adicional:** o gerenciador agora usa `flock` em um arquivo de controle privado dentro de `Catalog/media-downloads`, além do lock de threads já existente. A admissão de novos jobs — incluindo deduplicação e reserva de espaço — passa a ser serializada também entre processos Agent independentes que compartilham o mesmo diretório de estado. O arquivo é aberto sem seguir symlinks, validado como arquivo regular e mantido com permissão `0600`.

Os downloads são iniciados em uma sessão/grupo próprio (`start_new_session=True`). O estado persistido registra explicitamente PGID e SID; a reconciliação verifica o grupo completo e a sessão esperada, não apenas o PID líder. Isso evita declarar um job interrompido quando o processo líder terminou, mas um descendente do mesmo grupo ainda está ativo, e reduz o risco de confundir um grupo não relacionado que reutilizou um identificador.

A compatibilidade com registros antigos foi preservada: jobs sem PGID/SID continuam usando a verificação legada pelo PID. A suíte adiciona testes para exclusão entre instâncias do manager, sobrevivência do grupo após saída do líder e validação da sessão.

**Limite:** o lock coordena instâncias do Agent no mesmo host e que compartilham o mesmo diretório; não coordena máquinas diferentes nem transforma o filesystem em um banco transacional distribuído.


## 9. Reconciliação e fila persistente Ollama — 2026-12-10

**Escopo da atualização:** ciclo de vida de downloads iniciados pelo IAlocal Store e reconciliação de instalações especializadas Hugging Face com os arquivos efetivamente presentes.

### Fonte de verdade

- Quando GET /api/tags responde, seu inventário é a autoridade para saber quais modelos Ollama estão instalados. Uma resposta online com lista vazia é válida e não deve ser substituída por manifests antigos encontrados no disco.
- Os manifests locais do Ollama permanecem um fallback de descoberta somente quando o runtime está offline; nesse caso, o inventário precisa preservar a incerteza e não afirmar que o modelo está disponível no executor.
- Registros de proveniência do IAlocal são reconciliados com o inventário online. Modelos removidos manualmente deixam de manter uma atribuição obsoleta de origem gerenciada pelo IAlocal. O catálogo de metadados do provedor não é confundido com inventário de pesos instalados.

### Ledger persistente de pulls

O novo OllamaDownloadManager mantém tentativas em Catalog/ollama-downloads/, com um JSON privado por job, gravação atômica, fsync, permissões 0600, validação de caminho e exclusão mútua por flock.

Estados persistidos: running, cancelling, completed, failed, cancelled, interrupted e uninstalled.

Interfaces locais adicionadas:
- GET /v1/models/pulls — jobs ativos e histórico recente.
- GET /v1/models/pulls/{job_id} — reconciliação de um job.
- POST /v1/models/pulls/cancel — solicitação de cancelamento por job id.
- POST /v1/models/pull — inicia ou acompanha o job persistente e continua entregando NDJSON para a interface.

Desconexão do navegador não cancela a transferência: ela apenas desliga o assinante do stream. O worker do Agent mantém o estado e pode ser acompanhado após recarregar a página. O cancelamento explícito atua no worker e interrompe a conexão com o Ollama; as transições do ledger são serializadas com locks de thread e flock para impedir que um evento de progresso tardio ressuscite um job cancelado.

A recuperação após reinício do Agent classifica jobs cujo processo anterior não existe mais como interrupted. A ação Retomar abre uma nova tentativa para o mesmo modelo e deixa a retomada dos blobs ao Ollama.

**Contrato upstream:** a documentação do Ollama declara que pulls cancelados retomam de onde pararam, chamadas múltiplas compartilham progresso e os campos digest, completed e total representam a camada em transferência, não o percentual global do modelo: https://docs.ollama.com/api/pull.

### Reconciliação de Hugging Face

Um recibo JSON deixa de ser prova suficiente de instalação. Para jobs com manifesto:
- cada arquivo planejado precisa existir com o tamanho validado antes de manter estados downloaded, ready ou downloaded_unprepared;
- arquivos ausentes convertem o registro em uninstalled;
- conjuntos parcialmente presentes ou com tamanho diferente são marcados como falha de verificação (media_download_artifacts_incomplete);
- o recibo de Registry é atualizado para não continuar afirmando ready depois da remoção dos pesos.

Para recibos legados sem manifesto, a compatibilidade é mantida apenas quando ainda existe ao menos um arquivo regular no diretório; essa checagem não equivale à validação criptográfica ou à prova de completude de um snapshot antigo. A busca para no primeiro arquivo regular para evitar varreduras completas de diretórios grandes durante polling.

O inventário de vozes usa a mesma validação de manifesto quando disponível. Diretórios vazios e recibos órfãos não aparecem como modelos instalados.

### Interface

A Central de Downloads da Loja e a ficha individual do modelo:
- recuperam a fila e o histórico persistente ao abrir/recarregar a página;
- mostram jobs ativos e estados terminais sem misturar porcentagem de digest com progresso global;
- cancelam por job_id, não por aborto local do fetch;
- permitem retomar tentativas falhadas, interrompidas ou canceladas;
- consultam periodicamente o estado do Agent e atualizam os cartões do catálogo;
- usam cache-busting próprio para evitar que HTML antigo continue entregando a lógica anterior.



### Limites de recuperação Ollama

- Tentativas Ollama canceladas antes da instalação do ledger não possuem job_id histórico recuperável pelo IAlocal. Após atualizar o Agent, uma nova tentativa do mesmo modelo passa a gerar registro persistente e consulta novamente /api/pull; os blobs parciais existentes são reaproveitados conforme o comportamento do Ollama.
- A documentação upstream afirma que pulls cancelados podem ser retomados e que chamadas simultâneas compartilham o progresso: https://github.com/ollama/ollama/blob/main/docs/api.md#pull-a-model.
- Isso não garante a preservação de partes após reinício do próprio servidor Ollama. Há um relato upstream recente de partes parciais removidas pela limpeza de inicialização após reinício do servidor (issue #19337, aberta em 27/10/2026): https://github.com/ollama/ollama/issues/19337.
- O Agent não ativa OLLAMA_NOPRUNE automaticamente: essa variável muda a política de limpeza de blobs não utilizados. A escolha deve ser validada no Zyphon, considerando espaço livre e comportamento de manutenção do volume. Até essa validação, uma retomada após reinício do Ollama pode exigir novo download de partes já recebidas.
- O ledger do Agent preserva o histórico e distingue interrupted de cancelled; ele não promete controlar o ciclo de vida interno dos arquivos temporários mantidos pelo processo Ollama.


### Validação e limites

Novos testes cobrem:
- persistência e histórico de pulls;
- disconnect do stream sem cancelamento do worker;
- cancelamento durável e observação no worker;
- deduplicação de tentativas simultâneas do mesmo modelo;
- bloqueio de modelos já instalados;
- recuperação de estado ativo após encerramento do Agent;
- fonte de verdade online vazia versus fallback offline de manifests;
- limpeza de proveniência obsoleta;
- recibo persistente com pesos ausentes e manifestos incompletos;
- interrupção de leitura de socket após solicitação explícita de cancelamento.

A execução de CI e os gates de navegador devem ser registrados no commit/PR desta alteração. Download real em hardware local, cancelamento físico contra a instância Ollama do Zyphon, retomada de blobs e inspeção do espaço livre no armazenamento do usuário continuam exigindo validação operacional no host; não são inferidos de testes simulados.

## 10. Limpeza unificada do histórico — 2026-12-11

A Central de Downloads oferece uma única ação para limpar o histórico Ollama e os registros dos downloads especializados.

- O Agent expõe `POST /v1/models/downloads/clear-history`, protegido pela allowlist de rotas POST e pelo cabeçalho local do cliente.
- O ledger Ollama remove somente registros terminais; jobs `running`/`cancelling` são preservados. A remoção ocorre sob o mesmo lock global e `flock` usado pelo worker.
- O gerenciador Hugging Face remove somente JSONs/logs de tentativas terminais. Downloads ativos e tarefas `downloaded_unprepared` permanecem disponíveis para acompanhamento/preparação.
- A limpeza não remove modelos, pesos, blobs Ollama, diretórios de staging, caches, recibos do Registry ou proveniência de instalação.
- Arquivos inválidos, caminhos não regulares e registros não reconhecidos são ignorados de forma conservadora; falhas de remoção são contabilizadas como ignoradas.
- O botão pede confirmação, mostra o total removido e atualiza a fila/histórico sem recarregar a página.

### Validação

Testes de regressão cobrem remoção de estados terminais, preservação de tarefas ativas, preservação de preparação pendente e integridade dos pesos/recibos. O gate Chromium deve confirmar a ação pela interface e que o inventário de modelos permanece intacto. Nenhum modelo real é removido por esta operação.
