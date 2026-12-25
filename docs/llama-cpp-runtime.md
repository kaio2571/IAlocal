# Runtime local llama.cpp / GGUF

**Estado:** integração de software em desenvolvimento; validação física no Zyphon permanece pendente.  
**Escopo:** IAlocal Agent, inventário GGUF, serviço systemd do usuário e Chat local.

## Objetivo e fronteiras

O runtime fecha o caminho entre o arquivo reconhecido no inventário e o uso real no Chat:

1. O inventário identifica o GGUF e seus shards.
2. O usuário solicita a pré-validação de contexto, RAM, VRAM e toolchain.
3. O usuário solicita a compilação do llama.cpp fixado.
4. O usuário carrega explicitamente um arquivo GGUF elegível.
5. O Agent verifica a saúde do servidor e executa um smoke-test de inferência.
6. O Chat só lista o modelo enquanto a prova de inferência permanece válida e os metadados dos shards não mudam. A identidade também inclui uma chave derivada da raiz de armazenamento, evitando colisões entre caminhos relativos idênticos.

Reconhecimento, SHA-256, proveniência, capacidade e inferência são provas distintas. Um hash não autentica fornecedor; um binário compilado não prova que o modelo carregou; um servidor saudável não prova que a inferência gerou resposta.

## Perfil adaptativo Vulkan para GGUFs densos

Para GGUFs densos compatíveis, o recomendador agora mantém um pré-flight CPU como baseline e, quando Vulkan físico e VRAM livre são mensuráveis, procura por busca binária a maior quantidade de camadas GPU aprovada pelo orçamento estimado. Cada tentativa usa o mesmo contexto e o mesmo modelo; uma falha de VRAM ou RAM reduz a quantidade testada, sem ignorar a reserva do sistema. Se nenhuma quantidade passar, permanece CPU.

Quando camadas GPU são selecionadas:
- `--fit on` administra batch/ubatch não fixados pelo perfil, sem sobrescrever contexto escolhido;
- Flash Attention fica em `auto`, delegando a ativação à combinação de arquitetura e backend suportada;
- o KV Cache usa F16 até 2.048 tokens; em contextos de 4.096 tokens ou mais, o planner pode selecionar Q8_0 para K/V e incluir essa precisão na estimativa de RAM;
- KV Cache continua explicitamente na RAM (`--no-kv-offload)); quantizar o KV não altera os pesos do GGUF.

Em RADV, o runtime identifica driver e versão Mesa através de `vulkaninfo --summary`. Em Mesa 25.2 ou superior, pode adicionar `RADV_PERFTEST=nogttspill` apenas quando o plano realmente usa camadas GPU. Essa opção desabilita GTT spilling nas alocações do RADV; não significa que a VRAM foi aumentada nem garante ganho em todas as cargas. O usuário pode acrescentar outros flags no ambiente local; o IAlocal preserva esses valores.

A seleção de camadas e a precisão do KV são decisões de capacidade estimada, não resultados de benchmark. O primeiro carregamento ainda exige smoke test; TTFT, tokens/s, qualidade, pico de VRAM, GTT e estabilidade precisam de medição física no Zyphon. A RX 5700 XT é RDNA 1: recursos específicos de gerações RDNA posteriores não são ativados por inferência de nome ou vendor.

## Perfil experimental: Qwen3-Coder-Next F16

O perfil é específico da arquitetura `qwen3next` com 48 camadas, 512 especialistas e 10 especialistas ativados. O model card oficial descreve 80B parâmetros totais e aproximadamente 3B parâmetros ativados por passagem, com 36 camadas Gated DeltaNet e 12 camadas de atenção convencional.

O tamanho dos quatro shards F16 (~148,5 GiB) representa armazenamento e espaço virtual mapeado, não uma exigência de manter todos os bytes residentes em RAM. O perfil separa:
- tamanho total armazenado/mapeado;
- estimativa do conjunto ativo por passagem;
- cache de atenção e estado recorrente;
- memória disponível, margem do sistema e limite de swap;
- pressão prevista versus disponibilidade observada.

### Patch local do loader para especialistas sob demanda

A auditoria do commit fixado mostrou que `--load-mode mmap` por si só não impede a pré-busca dos pesos. No upstream, `init_mappings(true)` pode usar `MAP_POPULATE` quando não existem intervalos lazy. O modo `--lazy-mode auto` só seleciona tensores que já foram declarados com `TENSOR_READ_LAZY` e que superam 4 GiB; os tensores especialistas do Qwen3-Next não tinham essa marcação no commit fixado.

Por isso, o IAlocal aplica um patch próprio, versionado e restrito a dois pontos upstream: `src/models/qwen3next.cpp` e `src/llama-moe-cache.cpp`:
- o roteador `ffn_gate_inp` e os especialistas compartilhados continuam no caminho normal;
- os pesos roteados `ffn_down_exps`, `ffn_gate_exps`, `ffn_up_exps` (ou seu tensor combinado `ffn_gate_up_exps`) recebem `TENSOR_READ_LAZY`;
- o patch mantém o commit upstream original e só aceita o bloco de código esperado; diferenças inesperadas interrompem o build;
- o Agent registra versão e SHA-256 do arquivo-fonte alterado;
- a inicialização do Qwen é bloqueada até que os binários tenham sido recompilados com essa versão do patch.

O perfil usa:
- `--load-mode mmap` para mapear os arquivos GGUF;
- `MemoryHigh` baseado no headroom observado, `MemoryMax` hard separado e `MemorySwapMax` independente;
- `--lazy-mode on` para aplicar a leitura lazy às matrizes especialistas marcadas pelo patch, independentemente do limite de 4 GiB;
- `--cpu-moe` para manter os especialistas em buffers CPU;
- `--fit on` para ajustar parâmetros não fixados aos dispositivos detectados;
- contexto inicial de 2.048 tokens, batch 128, ubatch 32 e uma sequência concorrente;
- limite systemd de RAM derivado do headroom observado depois da reserva do sistema e limite de swap separado, limitado ao menor valor entre o swap livre e 2 GiB.

No loader upstream, os intervalos lazy são excluídos da pré-busca ampla e recebem orientação de acesso aleatório; os outros tensores continuam elegíveis para pré-busca. Isso é mais direcionado que simplesmente desligar o mmap ou reduzir a memória estimada: os especialistas não selecionados por um token podem permanecer no armazenamento/page cache e ser buscados quando os respectivos tensores forem acessados.

### Separação entre volume de computação, janela residente e orçamento

Os ~3B parâmetros ativados representam o volume de pesos que participa de uma passagem/token ao longo das 48 camadas. As camadas são processadas sequencialmente; portanto, não se deve multiplicar esse total por dois bytes e tratá-lo como RAM simultânea obrigatória.

O planner agora expõe três grandezas separadas:
- **Volume ativo por passagem:** ~3B parâmetros × bytes por parâmetro (F16: ~6 GB de pesos visitados ao longo da passagem). É volume de computação/acesso, não RSS.
- **Janela média ativa por camada:** média de parâmetros ativos por 48 camadas (F16: ~125 MB antes da margem). É uma aproximação média, não o maior layer medido; pode ocultar assimetrias.
- **Meta de page cache:** orçamento de política limitado, separado da janela por camada. O kernel pode conservar ou recuperar páginas file-backed conforme a pressão e o padrão de acesso.

O working set planejado soma a janela média por camada, KV/estado recorrente, overhead do runtime e a meta de page cache. É uma estimativa de baixa confiança e será calibrada por RSS/PSS, `memory.current`, `memory.stat`, page faults e I/O no host.

Os limites systemd também têm funções diferentes:
- `MemoryHigh`: limite soft baseado no headroom observado após a reserva do sistema, com teto de 5 GiB; ao cruzá-lo, o kernel aplica reclaim/throttling.
- `MemoryMax`: teto hard separado, limitado a 6 GiB e à memória física total menos a reserva sistêmica; permite expansão controlada se o host conseguir recuperar cache/páginas.
- `MemorySwapMax`: teto independente de até 2 GiB, nunca somado à RAM disponível.

Quando o volume ativo por passagem supera o orçamento de page cache, o plano sinaliza que paging/I/O pode dominar o tempo de geração. Isso não significa que os 6 GB precisam estar residentes ao mesmo tempo, nem garante que o NVMe consiga sustentar a taxa exigida. O desempenho pode degradar por major faults e releitura de páginas; só o ensaio no Zyphon determinará o limite útil.

A primeira execução permanece CPU-MoE, GPU layers zero. Vulkan, cache de especialistas na GPU e ajuste de camadas são etapas posteriores, condicionadas à toolchain AMD real e a medições de VRAM. Nenhuma quantização ou conversão dos pesos F16 está incluída.

**Evidência:** [Qwen3-Coder-Next model card](https://huggingface.co/Qwen/Qwen3-Coder-Next), [Qwen3-Next no commit llama.cpp fixado](https://github.com/ggml-org/llama.cpp/blob/1579b02545274244eb159d204218d8dfab37baf0/src/models/qwen3next.cpp), [lazy tensor flags e loader](https://github.com/ggml-org/llama.cpp/blob/1579b02545274244eb159d204218d8dfab37baf0/src/llama-model-loader.cpp) e [mmap/prefetch](https://github.com/ggml-org/llama.cpp/blob/1579b02545274244eb159d204218d8dfab37baf0/src/llama-mmap.cpp). A alteração do loader é específica do IAlocal; CI valida sua aplicação idempotente e os argumentos gerados, enquanto a eficácia física deve ser medida no Zyphon.

## Implementação upstream

O código fonte externo é clonado sob demanda, com tag e commit imutáveis:

- Repositório: `ggml-org/llama.cpp`
- Tag: `b13024` (pré-release upstream)
- Commit imutável: `2ed8d0971bdc7b488dd58d21fd6ce1a0dc2b5737`
- Atualização upstream: 6 de dezembro de 2026; introduz leitura MoE com I/O direto em pipeline.
- Alvos: `llama-cli` e `llama-server`
- Backend: Vulkan somente quando loader, headers, `glslc`, pacote CMake `SPIRV-Headers`, CMake >= 3.19 e GPU física compatível forem confirmados. Caso contrário, o build pode seguir em CPU.

A compilação é iniciada por ação explícita, com um único job, systemd --user, orçamento adaptado à RAM disponível e sem `sudo` ou instalação automática de pacotes do sistema. A árvore fonte externa preserva sua própria licença upstream.

## Recursos e adaptação automática

O painel **Modelos → Runtime llama.cpp** usa um fluxo explícito e adaptativo. Abrir a página ou atualizar o inventário nunca carrega um modelo automaticamente; a automação só começa após o usuário clicar em **Preparar e carregar modelo**.

O fluxo principal executa, nesta ordem:

1. Verifica o estado do serviço, o modelo selecionado, os binários, o patch local Qwen3-Next, Vulkan, memória e dependências.
2. Se os binários estiverem ausentes ou incompatíveis com o perfil Qwen3-Next, enfileira o build local fixado no systemd do usuário. O backend de compilação é escolhido pelo próprio pré-requisito: Vulkan quando toolchain e dispositivo físico estão prontos; CPU como fallback quando Vulkan não está disponível.
3. Solicita ao runtime uma recomendação baseada no pré-flight local. O baseline é CPU/demand-paged para Qwen3-Next ou CPU para GGUF genérico, com contexto inicial de 2.048 tokens.
4. Quando a estimativa acusa pressão, tenta contextos menores em degraus limitados (2.048 → 1.024 → 512 tokens). Se a estimativa ainda indicar pressão em 512 tokens, a automação bloqueia o carregamento; não reduz margem nem ignora o resultado.
5. Somente para Qwen3-Next, se o baseline CPU passar e Vulkan + VRAM livre estiverem mensuráveis, avalia o perfil experimental de 4 camadas GPU, cache MoE de 256 MiB e CPU share 0,0. Só o seleciona se o próprio pré-flight aprovar a memória da GPU e o estado do perfil. Se falhar, mantém o baseline CPU/demand-paged.
6. Encaminha o perfil aprovado ao endpoint de start, acompanha a inicialização do serviço e exige que a API local fique saudável.
7. Executa o smoke test e confere novamente o estado persistido. Só anuncia **inferência validada** quando `last_smoke_test.status == "passed"`.

O controle manual fica em **Mostrar detalhes → Ajustar parâmetros manualmente**. Ao ativá-lo, os valores são enviados ao pré-flight sem redução automática de contexto ou troca de perfil. A opção manual não ignora nenhum gate de memória, Vulkan, patch ou identidade do GGUF.

A automação não descarrega nem substitui outro modelo ativo. Se houver um servidor externo, um runtime não gerenciado ou outro GGUF em execução, o carregamento é bloqueado e a interface orienta o usuário a descarregá-lo explicitamente. Se a espera por build ou carregamento atingir o limite de acompanhamento do navegador, o processo local não é cancelado: o estado pode ser atualizado e a verificação retomada depois.

O pré-flight registra valores estimados separadamente dos valores medidos. O planejamento inclui:

- RAM disponível, pesos estimados, KV cache quando os metadados GGUF permitem calculá-lo e reserva mínima de 1,5 GiB para o sistema.
- VRAM livre medida em sysfs; offload é recusado quando a leitura não existe ou não comporta a estimativa.
- Contexto entre 512 e 8192 tokens, sem exceder o limite nativo declarado no GGUF.
- Build com um único job, limite de memória adaptado ao host e CPU quota limitada.
- Runtime com uma vaga ativa e fila limitada de até duas solicitações aguardando. As solicitações aguardam até 180 segundos; pedidos acima da capacidade ou após o prazo recebem `llama_runtime_busy`. Não há inferências simultâneas.

A estimativa não é garantia de memória nem benchmark. Pico real de RAM/VRAM, estabilidade, qualidade, latência, tokens/s, energia e temperatura continuam desconhecidos até medição durante uma execução no equipamento. A seleção do perfil GPU é apenas capacidade estimada aprovada, não prova de ganho de desempenho.

### Etapa experimental — cache GPU de especialistas MoE

O cache nativo do `llama.cpp` v1.1.1 foi exposto no IAlocal como opção **desligada por padrão**. Nesta primeira etapa, o recurso é restrito ao perfil Qwen3Next validado pelo inventário (48 camadas, 512 especialistas, 10 selecionados por token). Não é aplicado a outros GGUFs.

Controles disponíveis no painel Modelos e na API local:

- `moe_cache_mib`: tamanho do cache na GPU, em MiB. `0` desativa; valores positivos aceitos de 64 a 4096 MiB.
- `moe_cache_cpu_share`: proporção das faltas do cache que são calculadas pela CPU, entre `0.0` e `1.0`. `0.0` envia todas as faltas para o caminho de cópia/upload; `1.0` mantém todas as faltas no cálculo CPU. O parâmetro só é aceito quando o cache está habilitado.

O cache exige simultaneamente:
- build do llama.cpp com Vulkan e dispositivo físico identificado;
- leitura de VRAM livre em sysfs;
- pelo menos uma camada GPU (`gpu_layers > 0`);
- orçamento de VRAM suficiente para as camadas, o cache e uma margem adicional de 256 MiB;
- modelo compatível com o perfil Qwen3Next acima.

O gerenciador inclui o cache e a margem adicional na estimativa de VRAM antes de escrever ou iniciar a unit. A estimativa não garante a alocação real: o servidor ainda pode recusar buffers ao inicializar. Nessa situação, o runtime deve permanecer em falha, sem degradar silenciosamente para um perfil diferente.

A configuração não quantiza os pesos e não altera o GGUF F16. `mmap`, `--lazy-mode on` e `--cpu-moe` continuam ativos. O cache mantém cópias dos especialistas selecionados em memória de dispositivo; os pesos de origem continuam no host. Com `moe_cache_mib=0`, os argumentos de cache não são emitidos e o perfil CPU-only anterior permanece inalterado.

**Primeiro ensaio sugerido (não é uma garantia de capacidade):** depois de compilar com Vulkan e obter um pré-flight aprovado, testar `gpu_layers=4`, `moe_cache_mib=256` e `moe_cache_cpu_share=0.0`. O share zero mantém todos os misses no caminho de upload/cache GPU, necessário para medir o novo leitor direto. Não altere ao mesmo tempo o contexto, batch, ubatch ou limites de memória.

Protocolo A/B no mesmo host:
1. Executar baseline com `gpu_layers=0`, cache `0`, contexto 2048 e o prompt fixo do conjunto de testes.
2. Registrar tempo de carregamento, TTFT, tokens/s, VRAM livre/ocupada, RAM/cgroup, RSS, I/O PSI, major faults, `workingset_refault_file` e leituras do processo.
3. Parar o runtime, executar pré-flight da configuração experimental e só iniciar se a VRAM estimada passar.
4. Repetir exatamente os prompts e comparar tempo total, TTFT, tokens/s e qualidade das respostas. Separar prefill de decode quando a telemetria permitir.
5. Reverter para GPU layers/cache zero se houver OOM, queda de saúde, erro do Vulkan ou regressão material de qualidade.

A revisão upstream `b13024` acrescenta um caminho específico para o padrão medido no Zyphon: quando os especialistas mmap excedem aproximadamente 1,2× a memória efetiva disponível (menor entre RAM e orçamento do cgroup), as leituras dos especialistas destinados ao upload deixam de depender de major page faults sequenciais de 4 KiB. No Linux, o leitor usa `O_DIRECT` em 8 threads e um anel de buffers por GPU, sobrepondo leitura e upload. O patch local v3 mantém dois anéis separados: buffers CPU alinhados com `posix_memalign` (ou `_aligned_malloc` no Windows) recebem as leituras diretas do kernel; buffers host pertencentes ao backend Vulkan recebem os dados por `memcpy` e continuam alimentando o upload assíncrono. Os eventos do backend continuam protegendo a reutilização dos slots. Se a alocação do staging CPU ou uma leitura direta falhar, o caminho volta a usar mmap. Essa separação corrige a incompatibilidade observada quando `pread()` retornava `EFAULT` ao escrever diretamente em um endereço mapeado pelo Vulkan. O mecanismo exige cache MoE habilitado e backend GPU funcional.

**Primeiro ensaio A/B após o build Vulkan:** usar `gpu_layers=4`, `moe_cache_mib=256` e `moe_cache_cpu_share=0.0`. Começar com share zero para que todos os misses percorram o caminho de upload/cache GPU e exercitem o leitor direto. Testar CPU share diferente de zero somente depois.

A medição física no Zyphon continua necessária para confirmar o ganho no RX 5700 XT.

Contrato da API: `POST /v1/models/gguf/runtime/preflight` e `POST /v1/models/gguf/runtime/start` também aceitam `moe_cache_mib` e `moe_cache_cpu_share`. A omissão dos campos equivale a cache desligado e CPU share zero.

## Estados e gates

| Estado/prova | Significado |
|---|---|
| `not_built` | binários ainda não existem |
| `building` / `queued` | compilação supervisionada em andamento |
| `built` / `stopped` | binários compilados; nenhum modelo carregado |
| `starting` | unit iniciou; saúde ainda não confirmada |
| `running` | API loopback saudável |
| smoke-test `passed` | endpoint de inferência retornou conteúdo não vazio |
| modelo visível no Chat | smoke-test aprovado, servidor saudável e shards sem alteração estatística |

A aderência ao texto do prompt de teste é registrada separadamente; não é confundida com o fato de a inferência ter ocorrido.

Falhas ao enfileirar o build preservam a resposta original do systemd no estado local. O endpoint de status expõe esse diagnóstico e o painel o apresenta sem substituir o código de erro resumido.

## API local

- `GET /v1/models/gguf/runtime` — estado, dependências, recursos e Capability Report.
- `POST /v1/models/gguf/runtime/build` — enfileira build.
- `POST /v1/models/gguf/runtime/preflight` — valida arquivo, contexto e orçamento.
- `POST /v1/models/gguf/runtime/recommend` — recomenda perfil e contexto a partir de pré-flights locais CPU/Vulkan, sem iniciar o runtime.
- `POST /v1/models/gguf/runtime/start` — cria e inicia a unit para o GGUF escolhido.
- `POST /v1/models/gguf/runtime/smoke-test` — prova uma resposta local não vazia.
- `POST /v1/models/gguf/runtime/stop` — descarrega o servidor gerenciado.
- `GET /v1/chat/models` — inclui um modelo llama.cpp somente quando os gates forem aprovados.
- `POST /v1/chat/stream` — usa o adaptador local OpenAI-compatible quando o ID selecionado começa com `llama.cpp:`.

O servidor escuta apenas em `127.0.0.1`, porta `8085`. Por padrão, a unit permanece manual (`Restart=no`, sem seção `[Install]`). A opção **Manter modelo pré-carregado na sessão** envia `resident_mode=true` e habilita `Restart=on-failure`, `RestartSec=5` e `WantedBy=default.target` somente depois de health, smoke test e warm-up aprovados. O serviço inicia quando a sessão do usuário systemd é iniciada; não exige nem ativa `loginctl enable-linger`. Ele mantém o processo, o contexto e alocações do runtime, mas não bloqueia os pesos inteiros na RAM; o page cache do Linux continua recuperável sob pressão. O botão **Descarregar modelo** desabilita o alvo de inicialização automática.

## Capacidades e limitações declaradas

O Capability Report não presume recursos sem evidência. Streaming está implementado no adaptador, mas depende de validação física. Tool calling, structured output e cancelamento não são anunciados como disponíveis. Anexos textuais com validação estrutural/Deep Inspection estão integrados pelo pipeline compartilhado quando suportados pelo Agent; geração/edição estruturada de arquivos e modo de raciocínio permanecem não suportados pelo adapter llama.cpp desta versão.

## Procedimento de validação no host

1. Atualizar o IAlocal Agent para a versão que contém o recomendador adaptativo.
2. Abrir **Modelos**, selecionar o GGUF desejado e clicar em **Preparar e carregar modelo**.
3. Acompanhar o estado: preparação/build, pré-flight, perfil selecionado, carregamento e smoke test. A página não carrega o modelo por conta própria.
4. Confirmar que o modelo aparece no seletor do Chat somente após o smoke test passar.
5. Executar uma tarefa representativa e medir RSS/PSS, `memory.current`, CPU/GPU/VRAM, I/O, TTFT, tokens/s e qualidade no host.
6. Para ensaios manuais, abrir **Mostrar detalhes**, habilitar **Ajustar parâmetros manualmente** e alterar uma variável por execução.

O perfil Qwen3-Coder-Next F16 não declara compatibilidade física antecipada com o Zyphon. A validação automatizada prova apenas a seleção das estratégias e os limites configurados; a inicialização e a inferência precisam ser medidas no host. Uma falha de carregamento deve gerar evidência para ajustar o perfil, não remover ou desclassificar a identidade do modelo.

## Probe curto de desempenho no Zyphon

O script `scripts/benchmark_qwen3next_ttft_zyphon.py` executa uma única requisição streaming, com saída padrão limitada a 4 tokens, e registra em JSON o tempo até o primeiro fragmento, a janela observada de geração, tokens/s, bytes lidos pelo processo, page faults, refaults, eventos de `memory.high`, I/O PSI e limites do cgroup.

Execução:

```bash
python3 scripts/benchmark_qwen3next_ttft_zyphon.py --i-confirm-chat-idle
```

O Chat deve estar sem geração ativa antes de executar o probe. Ele não reinicia nem recompila o servidor, não lê previamente os arquivos do modelo e não salva prompt ou resposta. O relatório é gravado em `~/Downloads/qwen3next-ttft-probe-*.json` com permissão restrita. O timeout padrão é 30 minutos porque medições anteriores no host mostraram que o prefill pode ultrapassar vários minutos; não inicie outro chat durante esse ensaio. O probe é observacional e não promete melhora de desempenho.

## Licença

A integração do IAlocal segue a licença indicada no arquivo `LICENSE` deste repositório (atualmente GNU GPL v2). A fonte externa do llama.cpp mantém a licença declarada em seu próprio repositório/tag; esta documentação não altera nem substitui essa licença.

## Acompanhamento do build e diagnóstico de falhas

A página Modelos mantém um painel de saída de compilação separado dos diagnósticos do runtime. Enquanto o build está ativo, o navegador consulta o estado local a cada 1,8 segundo e atualiza o trecho mais recente do log disponibilizado pelo Agent. Se a página for recarregada durante um build ou uma inicialização do servidor, o acompanhamento é retomado automaticamente a cada 2,5 segundos até o estado estabilizar.

O endpoint de estado entrega somente uma janela limitada do log (até 8 KiB), evitando transferir o arquivo inteiro em cada consulta. A interface preserva a rolagem do usuário quando ele está lendo linhas anteriores e acompanha o fim do log quando já está no final.

A causa da automação interrompida é preservada depois da atualização final de estado. O painel de diagnósticos inclui o código retornado, o erro registrado pelo Agent e, quando disponível, o diagnóstico original do systemd. A saída da compilação permanece visível em painel próprio.

**Build concluído não significa inferência aprovada.** O runtime ainda exige pré-flight, carregamento gerenciado, saúde HTTP local e smoke test persistido para marcar o modelo como validado. O acompanhamento da saída não altera esses gates nem inicia inferência por conta própria.

## Telemetria de latência do chat

O stream distingue fila, primeiro conteúdo visível e duração observada da geração:

- `queue_wait_ms`: espera pela vaga única de inferência;
- `first_fragment_ms`: relógio monotônico do Agent, após adquirir a vaga, até o primeiro delta de conteúdo não vazio;
- `generation_duration_ms`: tempo observado entre o primeiro delta e o fim do stream;
- `observed_output_tokens_per_second`: tokens de saída informados pelo servidor divididos pela janela observada de geração;
- `request_duration_ms`: duração total observada, incluindo fila.

`first_fragment_ms` é a latência percebida pelo cliente até o primeiro conteúdo, não um contador interno de progresso do prefill. A taxa observada inclui transporte local e serialização; não é throughput de kernel. A telemetria não registra mensagens nem persiste o conteúdo do prompt. A prova de Direct I/O permanece separada e exige descritores `O_DIRECT` e leituras `pread64` correlacionadas à invocação atual.

## Seleção do adaptador no chat

Quando o Agent anuncia um GGUF ativo, saudável e validado pelo smoke test, esse modelo aparece no seletor de conversa com a identificação explícita `llama.cpp`. O chat envia seu identificador interno `llama.cpp:<raiz>:<caminho-relativo>` ao endpoint local, que despacha a requisição para `LlamaCppRuntimeManager.chat_completion()`; IDs de modelos Ollama continuam no adaptador Ollama.

Na primeira inicialização após a disponibilidade de um GGUF validado, `llama.cpp` é o backend preferido. Uma escolha explícita do usuário é persistida separadamente e prevalece enquanto existir um modelo pronto daquele backend. O seletor, a atividade cognitiva e o cronômetro até o primeiro fragmento identificam o executor efetivamente selecionado.

A indicação de espera pelo primeiro fragmento não é uma medição de progresso interno do modelo. Em Qwen3-Coder-Next demand-paged, o prefill e a leitura sob demanda podem prolongar o TTFT; é necessário correlacionar o tempo com page faults, pressão de memória e I/O do host.


## Residência opcional do modelo

O modo de residência é opt-in (`resident_mode=true` na API de start). Ele configura supervisão `Restart=on-failure` e um alvo de instalação na sessão systemd do usuário. O modo padrão continua manual e não habilita autostart. O processo persistente mantém o contexto e as alocações do runtime; ele não faz `mlock` de todo o GGUF e não garante que todas as páginas de arquivo permaneçam em RAM. O kernel ainda pode recuperar páginas frias sob pressão. O warm-up é uma requisição curta em streaming após o smoke test. São registrados TTFT observado, duração total e quantidade de tokens quando o servidor fornece usage; prompt e resposta não são persistidos. Na inicialização de cada sessão, `ExecStartPre` invalida a validação anterior; depois que `/health` responde, `ExecStartPost` executa smoke test e warm-up antes de o serviço concluir sua ativação. A habilitação do alvo `default.target` é realizada pelo Agent fora do sandbox do servidor, somente após os dois gates passarem. Isso não habilita `loginctl linger`: o serviço começa na sessão do usuário. Falhas de warm-up deixam a inferência diagnóstica disponível, mas não marcam o modelo como `resident_ready`.


## Speculative decoding N-gram (opt-in)

O runtime pode iniciar o servidor com `--spec-type ngram-mod` e os parâmetros do modo N-gram quando `speculative_mode="ngram-mod"` for selecionado na interface/API. O modo padrão é `off`; nenhum segundo modelo draft é baixado ou carregado.

Perfil atual:
- `--spec-ngram-mod-n-match 24`;
- `--spec-ngram-mod-n-min 48`;
- `--spec-ngram-mod-n-max 64`;
- reserva adicional de 32 MiB no limite de memória do serviço;
- o pré-flight rejeita a opção quando essa reserva deixaria menos que o piso de memória gerenciada.

A opção é repassada por `preflight`, `recommend_profile` e `start`, é persistida em estado e aparece nos diagnósticos. Alterar o modo de um modelo já carregado exige descarregar/recarregar para não apresentar um perfil desejado como se estivesse ativo.

N-gram speculation reutiliza sequências que aparecem no contexto; por isso pode ajudar em padrões repetitivos, mas pode não acelerar geração de texto novo. O modo não é tratado como melhoria garantida: PP tok/s, TG tok/s, TTFT, memória e qualidade precisam ser comparados com o mesmo prompt e modelo, usando várias execuções. Draft model e MTP permanecem fora desta implementação até que haja validação independente de compatibilidade, taxa de aceitação e orçamento simultâneo de memória.

A implementação usa a versão já fixada no repositório, sem atualizar a origem externa: [llama.cpp b13024, commit 2ed8d0971bdc7b488dd58d21fd6ce1a0dc2b5737 — server options](https://github.com/ggml-org/llama.cpp/blob/2ed8d0971bdc7b488dd58d21fd6ce1a0dc2b5737/tools/server/README.md).
