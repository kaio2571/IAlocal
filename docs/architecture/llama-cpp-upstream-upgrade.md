# Decisão arquitetural — atualização do llama.cpp b13024 → b13792

**Status da implementação:** integrada na \`main\` pela PR [#507](https://github.com/kaio2571/IAlocal/pull/507).  
**Commit de integração:** \`2818b36cdd2daac617fa4e2d418e7da9ece4deb7\`.  
**Pin upstream de produção:** \`b13792\` / \`4ce0974e706b419540b3b3e94d08210963761654\`.  
**Status de validação:** CI e compilação Vulkan aprovados; ensaio físico na RX 5700 XT continua pendente.

Este documento registra a decisão, os limites técnicos, o que foi incorporado, o que foi deliberadamente adiado e como validar a execução no Zyphon. Não transforma resultados de outras GPUs em resultados da RX 5700 XT.

## 1. Contexto e problema

O runtime nativo do IAlocal estava fixado em b13024, enquanto o upstream já havia acumulado centenas de commits posteriores. Manter a base antiga e transplantar melhorias isoladas aumentaria o custo de manutenção e criaria risco de incompatibilidade entre alterações de backend, cache MoE, loader e alocação.

A decisão foi atualizar a base inteira para um commit upstream imutável, reaplicar os patches locais com âncoras estritas e manter o runtime anterior como referência recuperável durante a migração.

A atualização diz respeito ao executor nativo \`llama.cpp\` do IAlocal. O runtime Ollama é independente e não é atualizado nem reconfigurado por esta alteração.

## 2. Decisão

Adotar:

- upstream \`ggml-org/llama.cpp\`, tag \`b13792\`;
- commit exato \`4ce0974e706b419540b3b3e94d08210963761654\`;
- build de \`llama-server\` e \`llama-cli\`;
- backend Vulkan quando pré-requisitos e GPU física forem confirmados, com CPU como fallback de build;
- patch local Qwen3-Next v4, incluindo carregamento lazy dos especialistas e staging Direct I/O seguro para Vulkan;
- cache MoE no host como opção manual, restrita e desligada por padrão;
- gate de identidade do binário: build, start e descoberta do modelo exigem o marcador do commit atualmente fixado.

A atualização foi integrada na [PR #507](https://github.com/kaio2571/IAlocal/pull/507). O commit de integração contém o pin upstream, a adaptação do patch, o planejamento de RAM, a interface/API, testes e workflow específico de compatibilidade Vulkan.

## 3. Modelo de execução e fronteiras de memória

O objetivo é manter a leitura de especialistas sob demanda sem confundir memória do sistema, staging do backend e VRAM. O caminho conceitual é:

\`\`\`text
GGUF / armazenamento
        |
        v
Loader Qwen3-Next sob demanda
        |
        v
Staging CPU alinhado para Direct I/O
        |
        v
Buffer host pertencente ao backend Vulkan
        |
        +---- camada host MoE opcional
        |
        v
Upload assíncrono / cache MoE da GPU
        |
        v
Execução dos especialistas
\`\`\`

As caixas representam fronteiras funcionais, não uma afirmação de que todo acesso percorre sempre a mesma sequência. O upstream controla a política do cache MoE; o patch local protege a fronteira de memória usada pelo Direct I/O e pelo backend.

### 3.1 Staging Direct I/O

O kernel deve escrever em memória CPU ordinária, alinhada para Direct I/O. O patch copia os dados para o buffer pinned/host administrado pelo backend Vulkan antes do upload assíncrono. Não se deve passar um endereço mapeado pelo Vulkan diretamente como destino de \`pread\`/\`O_DIRECT\`.

Essa separação preserva a propriedade de que os buffers de origem de upload pertencem ao backend, evita a falha \`EFAULT\` observada no caminho anterior e mantém a sincronização dos slots. A preparação precisa validar âncoras conhecidas e rejeitar o patch quando o upstream mudar de forma inesperada. Não se deve enfraquecer o patcher para fazer uma versão desconhecida compilar.

### 3.2 Cache MoE na GPU

O cache de dispositivo continua sendo opcional. O perfil atual aceita \`0\` (desligado) ou 64–4096 MiB e inclui uma margem adicional de VRAM no pré-flight. A configuração exige pelo menos uma camada GPU e telemetria confiável de VRAM livre. Uma estimativa aprovada não garante que a alocação real terá sucesso.

### 3.3 Cache MoE no host

A camada host upstream da [PR #33248](https://github.com/ggml-org/llama.cpp/pull/33248) foi exposta por \`--moe-cache-host-mib\`.

Contrato no IAlocal:

| Parâmetro | Regra |
|---|---|
| \`moe_cache_host_mib=0\` | desligado; default |
| Cache host positivo | 64–2048 MiB |
| Cache GPU | obrigatório, \`moe_cache_mib > 0\` |
| Camadas GPU | obrigatório, \`gpu_layers > 0\` |
| Modelo | perfil Qwen3-Next validado pelo inventário |
| Seleção automática | não; somente configuração manual |

O runtime identifica o perfil MoE por seus metadados: 48 blocos, 512 especialistas e 10 especialistas selecionados por token. A combinação de cache host/cache GPU é recusada para outros GGUFs.

O cache host é tratado pelo planejador como memória pinned/não recuperável. O tamanho inteiro configurado entra no working set não-KV antes da conta do KV cache e da aprovação dos limites de memória/cgroup. Portanto, habilitar 512 MiB de cache host consome 512 MiB de orçamento de RAM do plano mesmo antes de qualquer alegação de ganho de desempenho. O pré-flight não promete que a máquina tenha memória livre suficiente no momento da execução.

O cache host começa em zero. O recomendador adaptativo não escolhe esse valor; o endpoint de recomendação também não aceita uma configuração não zero. O usuário precisa abrir o ajuste manual, executar o pré-flight e somente então iniciar o modelo. O teste com 2 GiB que resulta em pressão valida a proteção do planejador, não recomenda usar o teto.

## 4. Segurança da migração e identidade da revisão

O runtime mantém o pin centralizado em \`UPSTREAM_TAG\` e \`UPSTREAM_COMMIT\`. Revisões antigas são reconhecidas apenas como legado para permitir a migração/arquivamento da árvore anterior; não são consideradas binários compatíveis com o pin atual.

A integridade operacional é protegida por estes gates:

1. o checkout novo precisa estar no commit upstream exato;
2. o patch Qwen3-Next/Direct I/O precisa reconhecer todas as âncoras esperadas;
3. o resultado do patch precisa modificar exatamente os arquivos autorizados;
4. \`git diff --check\` não pode reportar problemas;
5. o marcador do binário precisa corresponder ao commit fixado;
6. start e descoberta do modelo no Chat ficam bloqueados quando a revisão não corresponde;
7. o modelo só é anunciado como validado após serviço saudável e smoke test aprovado.

O checkout legado deve ser preservado durante a migração. Não usar \`git reset --hard\` para forçar a transição nem apagar a única fonte anterior antes de validar a nova árvore e os novos binários.

## 5. Melhorias consideradas e decisão de integração

| Mudança | Decisão | Justificativa |
|---|---|---|
| PR #33248 — cache MoE host | Incorporada via b13792 e exposta com limites | Benefício arquitetural direto; exige orçamento integral de RAM e opt-in |
| Patch Qwen3-Next + Direct I/O | Adaptado como patch local v4 | Preserva carregamento lazy e staging seguro do Vulkan |
| PR #35586 — loads Q4_K/Q5_K no Vulkan | Não transplantada; benchmark independente | Resultados em RX 580 não demonstram ganho na Navi 10/RX 5700 XT |
| PR #35007 — MoE prefetch | Adiada | Caminho experimental separado; precisa validar compatibilidade com host tier e custo de buffer de memória antes de qualquer combinação |
| PRs #34721 e #35705 — ajustes GCN/Polaris | Não aplicadas | Otimizações seletivas para GCN/Polaris não devem ser presumidas válidas em RDNA1/Navi 10 |
| PRs #35400 e #36153 — HIP/ROCm | Não aplicadas | Outro backend e/ou gerações de GPU; o runtime integrado compila Vulkan/CPU, não HIP |
| PRs #35933 e #36149 | Não aplicadas | Sem comprovação de compatibilidade/ganho no hardware e backend alvo |
| PRs #36157, #36158, #35455 e #35421 | Mantidas como itens separados de compatibilidade/correção | Não foram necessárias para a migração b13792; devem ser avaliadas e testadas individualmente antes de backport |
| PR #30683 — reutilização de checkpoints | Fora do escopo | O fluxo atual do runtime não possui a persistência/reutilização de checkpoints necessária para aproveitar diretamente a proposta |

### Regras para experimentos futuros

- Não afirmar que o ganho relatado em RX 580 representa ganho na RX 5700 XT.
- Não aplicar seletores GCN/Polaris à Navi 10 sem verificar a classificação e o caminho de shader correspondente.
- Não importar mudanças HIP/ROCm para o caminho Vulkan por semelhança de fabricante.
- Não combinar MoE prefetch e cache host sem revalidar a compatibilidade na revisão upstream alvo e recalcular o custo total de memória.
- Não misturar uma otimização Q4_K/Q5_K com alterações de cache, batch ou contexto no mesmo A/B.
- Tratar cada PR externa como código não confiável até revisar diff, dependências, CI, arquitetura de seleção e efeito sobre o hardware alvo.

## 6. Validação automatizada registrada

A PR #507 foi integrada no commit \`2818b36cdd2daac617fa4e2d418e7da9ece4deb7\`. Os quatro workflows associados ao commit de integração foram consultados após o merge e apresentaram conclusão \`success\`:

- IAlocal Agent tests;
- Native GTK4 Launcher;
- llama.cpp pinned upstream compatibility;
- IAlocal web quality · IA Roadmap V1–V2.

O workflow nativo clona o commit b13792, aplica o patch de produção do IAlocal, verifica os arquivos modificados e compila \`llama-server\` e \`llama-cli\` em Release com \`GGML_VULKAN=ON\`. O gate comprova compatibilidade de fonte e compilação Vulkan no runner Linux.

As matrizes de teste Python, os testes de integração Agent/UI, os benchmarks de regressão e os gates do Launcher/Rust/Arch fazem parte da validação da PR. A conclusão verde desses workflows não deve ser reinterpretada como benchmark físico.

## 7. O que ainda não foi comprovado

A seguinte validação continua pendente no Zyphon:

- inicialização real do novo binário no RADV/Navi 10;
- inferência real com GGUF Qwen3-Next no runtime nativo;
- estabilidade do leitor Direct I/O e dos uploads Vulkan sob pressão de memória;
- alocação e efeito do cache MoE host em RAM e cgroup;
- uso real de VRAM, RAM, CPU, I/O, temperatura e potência;
- TTFT, prefill tok/s, decode tok/s e qualidade de saída;
- benefício líquido do cache host contra o baseline com cache host desligado.

O equipamento de referência é uma RX 5700 XT de 8 GB, com backend RADV/Vulkan e host de 16 GB de RAM. A disponibilidade de memória precisa ser medida imediatamente antes de cada execução; não usar a capacidade nominal como memória livre.

A compilação em runner Linux não valida o driver físico do Zyphon. O fato de o executável reconhecer Vulkan não basta para afirmar que o modelo foi carregado ou que a inferência funcionou.

## 8. Protocolo A/B no Zyphon

### 8.1 Pré-condições

1. Confirmar que o runtime informa tag b13792 e commit \`4ce0974e706b419540b3b3e94d08210963761654\`.
2. Confirmar que \`llama-server\` e \`llama-cli\` foram reconstruídos e que o marcador do binário corresponde ao pin.
3. Confirmar Vulkan/RADV e VRAM livre por telemetria real.
4. Confirmar que Ollama e outros executores não estão disputando GPU/RAM durante o ensaio.
5. Inspecionar o GGUF e confirmar a identidade/arquitetura Qwen3-Next suportada pelo perfil.
6. Executar pré-flight e registrar o plano de memória antes de iniciar o serviço.

### 8.2 Sequência controlada

| Fase | Configuração | Objetivo |
|---|---|---|
| A — baseline | Cache host 0; cache GPU e camadas GPU fixos | Medir o comportamento sem a nova camada host |
| B — mínimo | Cache host 64 MiB | Confirmar caminho e custo mínimo |
| C — progressivo | 128 MiB e depois 256 MiB, apenas se o pré-flight passar | Medir o efeito do aumento gradual |
| D — teto | Não executar por padrão | 2048 MiB é limite de validação, não alvo recomendado |

Não alterar contexto, batch, ubatch, precisão KV, camadas GPU, sampler, prompt e número de solicitações entre A e B/C. Separar cache frio e cache quente. Fazer pelo menos três repetições por cenário e comparar mediana e dispersão.

### 8.3 Telemetria mínima

Registrar por execução:

- SHA-256 do GGUF, revisão do runtime e parâmetros exatos;
- RAM disponível, RSS/PSS, \`memory.current\`, \`memory.peak\`, \`memory.high\`, \`memory.max\` e eventos de pressão;
- VRAM antes/durante/depois, camadas GPU e cache MoE GPU;
- bytes lidos do armazenamento, major faults, \`workingset_refault_file\` e I/O PSI;
- TTFT, prefill tok/s, decode tok/s, duração e tokens emitidos;
- temperatura e potência da GPU;
- integridade da resposta e qualidade em um conjunto fixo de prompts.

Não confundir a taxa observada do stream com throughput isolado do kernel. Sempre separar prefill e decode quando o backend disponibilizar essas medidas.

### 8.4 Critérios de aceitação

A configuração só pode ser considerada candidata a uso regular se:

- não ocorrer OOM nem pressão persistente de cgroup;
- o serviço permanecer saudável e o smoke test passar;
- Direct I/O/Vulkan não apresentarem falhas nem corrupção;
- a qualidade não regredir;
- a latência/throughput melhorarem de forma repetível e material;
- temperatura e potência permanecerem dentro dos limites operacionais definidos para o Zyphon.

Se o pré-flight reprovar, não iniciar. Se a execução apresentar regressão ou falha, voltar ao cache host zero. Não aumentar o teto de memória para fazer um teste passar.

## 9. Operação e manutenção

- O cache host permanece desligado por padrão e exige ação manual.
- O perfil de Ollama permanece separado; recompilar o runtime nativo não recompila nem atualiza modelos/processos Ollama.
- Alterações de pin upstream exigem nova branch experimental, revisão das âncoras do patch, testes de integração e build Vulkan no commit exato.
- Não atualizar o pin diretamente para a última tag sem auditoria de breaking changes, backend, API, modelos e memória.
- Não declarar uma capacidade como disponível com base apenas em um parâmetro reconhecido: exigir pré-flight, start, health check e smoke test.
- Documentar toda nova PR incorporada com a evidência, o hardware testado e as limitações correspondentes.

## 10. Referências

- [IAlocal PR #507 — update to b13792 and bounded MoE host cache](https://github.com/kaio2571/IAlocal/pull/507)
- [IAlocal merge commit 2818b36](https://github.com/kaio2571/IAlocal/commit/2818b36cdd2daac617fa4e2d418e7da9ece4deb7)
- [llama.cpp b13792](https://github.com/ggml-org/llama.cpp/releases/tag/b13792)
- [llama.cpp commit 4ce0974e](https://github.com/ggml-org/llama.cpp/commit/4ce0974e706b419540b3b3e94d08210963761654)
- [llama.cpp PR #33248 — MoE disk-backed host cache](https://github.com/ggml-org/llama.cpp/pull/33248)
- [llama.cpp PR #35586 — Q4_K/Q5_K Vulkan loads](https://github.com/ggml-org/llama.cpp/pull/35586)
- [llama.cpp PR #35007 — MoE expert prefetch](https://github.com/ggml-org/llama.cpp/pull/35007)
- [Workflow de compatibilidade upstream do IAlocal](https://github.com/kaio2571/IAlocal/blob/main/.github/workflows/llama-cpp-upstream-compatibility.yml)
- [Documentação operacional do runtime](../llama-cpp-runtime.md)
