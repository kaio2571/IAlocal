# Auditoria: orçamento de 40% da RAM disponível e contexto adaptativo

**Data da auditoria:** 16 de dezembro de 2026  
**Revisão auditada:** `main` em `bb0ee58f3de8689ef1bafc6c2431cce8d67611bb`  
**Escopo:** Agent, llama.cpp/GGUF, perfil Qwen3-Next, RustingStrata, Ollama, admissão de contexto e histórico de artefatos.  
**Resultado:** auditoria de código e testes concluída; desenho técnico documentado. **A integração universal e a expansão automática do contexto ainda não estão implementadas.** Nenhum ensaio físico novo foi executado no Zyphon durante esta auditoria.

---

## 1. Resumo executivo

A política de 40% já existe no runtime llama.cpp, mas sua função atual é menor do que o objetivo arquitetural: ela calcula um **teto de orçamento de RAM para o KV cache depois que o tamanho do contexto já foi informado**. O cálculo verifica pressão de memória; ele não resolve automaticamente a maior janela que a máquina pode sustentar.

A política também não é compartilhada entre todos os backends:

| Caminho | Leitura dinâmica de RAM | Regra de KV/contexto encontrada | Contexto atual |
|---|---|---|---|
| llama.cpp GGUF genérico | `MemAvailable` em pré-flight | alvo de 40%, limitado por reserva, working set e MemoryMax | parâmetro explícito; 512–8.192 |
| llama.cpp Qwen3-Next | `MemAvailable` em pré-flight | alvo de 40%, com estimativa de atenção + estado recorrente + page cache | vem do perfil; recomendação parte de 2.048 e só reduz |
| RustingStrata | não integrada à política de 40% | janela fixa no launcher e no planejador | 4.096; KV configurado como Q8 |
| Ollama | `MemAvailable` e metadados do modelo | estimativa de KV usando 20% da RAM disponível | até o limite do modelo e do planejador |
| Admissão compartilhada do Chat | não calcula capacidade física | prompt estimado + saída + margem | teto global de software de 16.384 |

**Diagnóstico central:** a variável de 40% é um limite de capacidade, não um seletor de contexto. Para atingir o objetivo, o IAlocal precisa inverter o planejamento: estimar o custo de KV por token para o modelo e o backend ativos, calcular um orçamento seguro com a RAM disponível naquele momento e escolher a maior janela que passe por todos os limites. O contexto selecionado deve então ser aplicado ao iniciar o runtime e persistido como parte da identidade da configuração.

Os 40% devem ser calculados sobre **RAM disponível no momento (`MemAvailable`)**, não sobre RAM física total, nem sobre `MemFree`. O alvo não é uma ordem para ocupar 40% da máquina e não substitui reservas do sistema, limites cgroup, memória de pesos, estado recorrente, page cache ou VRAM.

## 2. Definição da política de 40%

### 2.1 Fonte da medição

O Linux expõe `MemAvailable` em `/proc/meminfo`. O código atual de llama.cpp lê esse valor junto com `MemTotal`, `SwapFree` e `SwapTotal` em `LlamaCppRuntimeManager._memory_snapshot()`.

`MemAvailable` é a estimativa do kernel de quanto pode ser disponibilizado para novos usos sem recorrer a swap. Ela é dinâmica: muda conforme processos, page cache recuperável, buffers e pressão de memória mudam.

Portanto:

- **Não** usar 40% de `MemTotal` como sinônimo de memória livre.
- **Não** usar somente `MemFree`; isso ignora memória recuperável.
- **Não** somar swap livre à RAM disponível.
- Fazer uma nova leitura no pré-flight imediatamente antes de selecionar/iniciar o contexto.
- Distinguir a memória do host da capacidade restante dentro do cgroup do runtime.

Referência: [`_memory_snapshot()` e `_kv_cache_ram_budget()`](../../agent/llama_cpp_runtime.py).

### 2.2 Fórmula já implementada

O código atual define:

```python
KV_CACHE_RAM_SHARE = 0.40

target = int(memory_available_bytes * KV_CACHE_RAM_SHARE)
host_headroom = max(
    0,
    memory_available_bytes - reserve_bytes - non_kv_working_set_bytes,
)
cgroup_headroom = max(
    0,
    runtime_memory_max_bytes - non_kv_working_set_bytes,
)
budget = min(target, host_headroom, cgroup_headroom)
budget = (budget // (1024 * 1024)) * (1024 * 1024)
```

Em termos conceituais:

```text
alvo_40 = 0,40 × MemAvailable

orçamento_KV_seguro = arredondar_para_baixo(
    mínimo(
        alvo_40,
        MemAvailable - reserva_sistema - working_set_não_KV,
        MemoryMax_runtime - working_set_não_KV
    )
)
```

O teste existente usa 8 GiB de `MemAvailable` e 15 GiB de RAM total. O alvo esperado é 3,2 GiB, e o orçamento final não pode ultrapassar esse alvo. Outro teste força um KV estimado maior que o orçamento e espera `status=pressure`.

Referências: [implementação do orçamento](../../agent/llama_cpp_runtime.py) e [testes de capacidade de RAM/KV](../../agent/tests/test_llama_cpp_runtime.py).

### 2.3 O que essa fórmula ainda não representa

O cálculo existente não é uma alocação física. O relatório atual declara explicitamente `kv_cache_ram_preallocated=False` e `estimate_only=True`.

Além disso, a margem de cgroup atual é calculada a partir do `MemoryMax` planejado e do working set não-KV estimado. A auditoria não encontrou uma integração desse cálculo com uma leitura contínua de `memory.current`, `memory.events` ou PSI de memória do cgroup. Esses dados devem ser acrescentados ao monitoramento para que a folga real do serviço também seja observada.

A fórmula atual é um **limite conservador de planejamento**. Ela não prova que o backend alocou o KV indicado, que o kernel manteve todas as páginas residentes ou que a estimativa de bytes/token coincide com o layout real da implementação.

## 3. Achados por backend

### 3.1 llama.cpp — GGUF genérico

**Implementado:**

- O pré-flight consulta `MemAvailable` e metadados do GGUF.
- O custo de KV é estimado por token a partir de camadas, cabeças KV e dimensão da cabeça.
- A estimativa usa `layers × kv_heads × head_dim × 4 bytes`, com margem de 15%. Os 4 bytes representam K e V em 2 bytes cada na hipótese FP16.
- O runtime é iniciado com `--no-kv-offload`; a política atual considera o KV no host RAM, separado dos pesos enviados à GPU.
- O limite de memória do processo é aplicado por systemd com `MemoryHigh`, `MemoryMax` e `MemorySwapMax`.

**Limitação encontrada:**

- `preflight()` recebe `context_size` do chamador; o cálculo de 40% verifica esse valor, mas não calcula o maior contexto permitido.
- O valor padrão de `start()` é 4.096 e os limites de validação atuais são 512–8.192.
- `recommend_profile()` começa em 2.048 por padrão e seus candidatos automáticos são apenas o contexto atual e valores menores (2.048 → 1.024 → 512). Não existe busca ascendente para 4K, 8K ou mais.
- O servidor recebe o tamanho escolhido em `--ctx-size`; logo, a janela efetiva é definida na inicialização, não por uma alteração livre em cada mensagem.

**Conclusão:** o orçamento de 40% já protege parcialmente o pré-flight do llama.cpp, mas não é usado para maximizar automaticamente a janela. O teto de 8K do caminho genérico também precisa de uma revisão separada antes de qualquer ampliação.

Referências: [pré-flight, estimativa de KV e limites](../../agent/llama_cpp_runtime.py), [recomendação de perfil](../../agent/llama_cpp_runtime.py) e [argumentos do servidor](../../agent/llama_cpp_runtime.py).

### 3.2 llama.cpp — Qwen3-Next

O perfil especial não deve ser tratado como um Transformer convencional. O planejador atual separa:

- volume de pesos ativos por passagem;
- aproximação de pesos ativos por camada;
- KV das camadas de atenção convencional;
- estado recorrente;
- overhead do runtime;
- meta de page cache;
- reserva do sistema;
- RAM e VRAM disponíveis.

Para a configuração Qwen3-Next reconhecida pelo código, o estimador usa 12 camadas de atenção convencional como aproximação, 2 cabeças KV, dimensão 256 e uma reserva estimada de estado recorrente de 128 MiB. O KV é dimensionado em função do `context_size` recebido.

**Limitação encontrada:** o planejador usa o alvo de 40%, mas o contexto continua vindo do chamador. O perfil automático documentado parte de 2.048 tokens e reduz para 1.024 ou 512 quando encontra pressão. Ele não aumenta a janela em máquinas com mais `MemAvailable`.

As estimativas de working set do Qwen3-Next têm confiança limitada e permanecem `estimate_only`. Elas precisam ser calibradas com RSS/PSS, `memory.current`, page faults e I/O real no host. O número de parâmetros ativos por passagem não pode ser interpretado como RAM residente simultânea.

**Conclusão:** manter o estimador arquitetural específico do Qwen3-Next, mas fazê-lo participar de uma seleção ascendente de contexto. Não substituir seu cálculo de atenção + estado recorrente por uma fórmula genérica.

Referência: [`_qwen3next_capacity_plan()`](../../agent/llama_cpp_runtime.py) e [documentação do runtime GGUF](../llama-cpp-runtime.md).

### 3.3 RustingStrata

**Configuração atualmente observada:**

- `DEFAULT_CONTEXT_TOKENS = 4096`.
- `DEFAULT_OUTPUT_TOKENS = 1024`.
- O planejador compartilhado valida a solicitação usando janela de 4.096 tokens.
- O servidor experimental é iniciado com `--ctx 4096` e `--kv q8`.

**Limitação encontrada:** a configuração de 40% não chega ao gerenciador do RustingStrata nem altera o argumento `--ctx`. O backend usa contexto fixo mesmo quando a RAM disponível aumenta. O KV Q8 reduz o custo em relação a uma cache FP16, mas a documentação e o código ainda precisam de uma estimativa validada que corresponda ao layout e aos metadados reais do executor.

**Conclusão:** integrar a política ao momento de preparação/inicialização do servidor. O valor calculado deve ser passado ao launcher e confirmado pelo estado/endpoint do runtime. Não basta aumentar apenas `DEFAULT_CONTEXT_TOKENS`: o processo servidor precisa ter sido iniciado com a mesma janela.

Referências: [planejamento e payload do RustingStrata](../../agent/rustingstrata_runtime.py) e [comando de inicialização](../../agent/experimental_runtime_manager.py).

### 3.4 Ollama

O caminho Ollama já consulta `/api/show` para obter a arquitetura, o `context_length` nativo e metadados das camadas/cabeças. A função `ollama_attachment_context_window()` limita a janela pela capacidade declarada pelo modelo e pela estimativa de KV.

**Diferença encontrada:** esse caminho usa atualmente **20% de `MemAvailable`**, não 40%. Se os metadados de KV não forem suficientes, usa um fallback conservador. A política de 40% não é aplicada diretamente ao Ollama.

O Agent também registra que o controle de posicionamento do KV em RAM do host não é exposto pela API de Chat do Ollama. A API recebe opções de contexto/geração, mas o executor gerencia a localização da cache.

**Conclusão:** compartilhar a política de decisão de contexto com o Ollama, não presumir que o Agent possa forçar o KV a uma região física específica. A estimativa deve respeitar o `context_length` nativo e os limites configurados no servidor Ollama.

Referências: [`ollama_attachment_context_window()`](../../agent/ialocal_agent.py) e [política de cache por backend](../../agent/ialocal_agent.py).

### 3.5 Admissão compartilhada e histórico do Chat

O módulo `agent/chat_context_budget.py` calcula uma estimativa de prompt por bytes UTF-8, acrescenta enquadramento de mensagens, reserva a saída e uma margem. O teto de software atual é 16.384 tokens. O próprio plano declara que a estimativa não é uma contagem exata do tokenizer.

Essa camada decide se um prompt cabe na janela já selecionada. Ela não mede RAM e não seleciona a janela física do servidor.

Foi encontrado também um fator de consumo evitável: ao preparar a próxima mensagem, o frontend pode inserir o conteúdo completo dos arquivos anteriores no texto do histórico. Isso faz um HTML/CSS/JS gerado voltar a ocupar contexto em conversas seguintes, mesmo quando o pedido atual não exige reexaminar todo o fonte.

**Correção complementar necessária:** os artefatos devem permanecer no Artifact Workspace e ser referenciados por ID/versão e resumo. O conteúdo integral só deve ser recuperado quando a solicitação pedir edição ou inspeção daquele artefato.

Referências: [planejador de contexto](../../agent/chat_context_budget.py), [montagem do histórico de conversa](../../assets/app.js) e [Artifact Workspace](./artifact-workspace.md).

## 4. Arquitetura-alvo

A política deve ser dividida em quatro decisões independentes.

### A. Medir a capacidade disponível agora

No pré-flight de inicialização, obter um snapshot coerente de:

- `MemAvailable` e `MemTotal` no host;
- swap livre, apenas para diagnóstico e para o limite próprio de swap;
- `memory.current`, `memory.high`, `memory.max` e `memory.events` do cgroup que executará o modelo;
- pressão de memória do host/cgroup (PSI), quando disponível;
- VRAM livre por dispositivo, sem somá-la à RAM do host.

A leitura deve ser recente e vinculada ao mesmo processo/serviço que será iniciado. Falha na medição necessária deve produzir fallback conservador ou bloqueio explícito, não um orçamento presumido.

### B. Estimar o custo de memória específico do modelo

Para Transformer convencional, uma primeira aproximação é:

```text
KV_bytes_per_token ≈
    2 × layers × kv_heads × head_dimension × bytes_per_element
```

O fator 2 representa as matrizes K e V. O resultado precisa incluir o overhead observado pelo backend e a precisão real da cache (F16, Q8 ou outra). Cache Q8 não deve ser estimada como F16 sem declarar que a estimativa é deliberadamente conservadora.

Para arquiteturas híbridas/recurrentes, como Qwen3-Next, o custo deve ser decomposto em KV de atenção, estado recorrente e quaisquer estruturas específicas. O número de camadas/head layout deve vir de metadados validados ou de um perfil de arquitetura identificado; valores presumidos não podem ser tratados como universais.

O cálculo precisa ainda separar:

- pesos residentes ou working set de pesos;
- buffers/batch/ubatch e overhead do executor;
- cache de arquivos/page cache;
- KV e estados recorrentes;
- alocações GPU/VRAM;
- reserva mínima do sistema.

### C. Resolver o maior contexto seguro

Proposta de orçamento:

```text
target_kv = 0.40 × MemAvailable

safe_kv_budget = floor_MiB(min(
    target_kv,
    MemAvailable - host_reserve - projected_non_kv_host,
    cgroup_MemoryMax - projected_cgroup_non_kv - cgroup_reserve
))
```

No monitoramento de um runtime já carregado, usar também o headroom real (`memory.max - memory.current`) e evitar subtrair duas vezes a memória não-KV que já está contabilizada em `memory.current`.

A estimativa do maior contexto segue:

```text
context_capacity ≈
    floor((safe_kv_budget - fixed_kv_state_overhead)
          / calibrated_kv_bytes_per_token)

selected_context = min(
    context_capacity,
    model_native_context,
    backend_supported_context,
    application_policy_ceiling
)
```

O valor precisa ser arredondado para um tamanho suportado pelo backend e validado novamente no pré-flight. O orçamento de 40% não autoriza exceder o contexto nativo do modelo, os limites reais do executor ou o teto de segurança da aplicação.

**Importante:** o teto global de 16K em `chat_context_budget.py` é um limite adicional do software atual. Aumentá-lo exige validação independente do estimador de tokens e dos backends. A existência de RAM livre não prova que o modelo tenha sido treinado/configurado para uma janela maior.

### D. Fixar a janela no runtime e admitir cada conversa

O contexto normalmente é configurado quando o servidor/modelo é inicializado e determina sua alocação de KV. Por isso:

1. o Agent mede RAM e cgroup;
2. seleciona o contexto máximo aprovado;
3. inicia o executor com esse contexto;
4. consulta novamente o estado e confirma a configuração efetiva;
5. a camada compartilhada admite cada prompt dentro dessa janela, reservando saída e margem.

Uma alteração pequena de `MemAvailable` durante a conversa não deve provocar reinicializações contínuas. O runtime precisa de política de estabilidade/histerese. Se for necessário trocar a janela, a mudança deve ocorrer após encerrar a inferência, liberar o modelo/KV e reiniciar o executor com nova configuração.

Durante a execução, monitorar a pressão de RAM e cgroup. Se a folga cair abaixo do nível seguro, bloquear novas admissões ou solicitar reconfiguração controlada; não presumir que seja possível diminuir uma cache já alocada no meio da geração.

## 5. Regras de segurança e desempenho

1. **40% é teto-alvo, não pré-alocação.** O backend precisa realmente reservar/usar o KV correspondente ao contexto selecionado.
2. **RAM e VRAM são recursos separados.** A política de RAM não pode justificar uma alocação GPU sem medição de VRAM livre.
3. **Swap não é RAM.** Não somar swap livre ao `MemAvailable` para autorizar contexto.
4. **Respeitar cgroups.** `MemoryHigh` é pressão/reclaim; `MemoryMax` é teto rígido. A estimativa do host nunca autoriza ultrapassar o limite do serviço.
5. **Respeitar o limite nativo do modelo.** Context extension/RoPE scaling exige suporte explícito do modelo e backend; não é consequência automática de RAM livre.
6. **Reserva de saída continua obrigatória.** O prompt, as instruções, os anexos e a saída prevista devem caber juntos na janela.
7. **Não truncar silenciosamente.** Se o prompt não couber, reduzir o histórico por resumo/recuperação de conteúdo ou apresentar um erro explicável.
8. **Separar memória de conversa e artefatos.** Histórico deve carregar referências/versionamento; arquivos inteiros apenas sob demanda.
9. **Não prometer mais tokens/s.** Janelas maiores podem aumentar prefill, latência, KV footprint e pressão de memória. Ganho principal esperado é suportar mais contexto útil, não necessariamente maior velocidade de decodificação.
10. **Estimar e medir separadamente.** Toda estimativa deve ser exibida como estimativa até haver medição física no host.

## 6. Plano de implementação recomendado

### Fase 1 — Contrato comum de capacidade

Criar um módulo compartilhado de capacidade que receba snapshot do host/cgroup, perfil de memória do modelo, tipo de cache, limites do backend e reserva operacional. Saída mínima:

- `mem_available_bytes`, `mem_total_bytes`;
- `kv_target_share=0.40`, `kv_target_bytes`;
- `kv_safe_budget_bytes`;
- `kv_estimated_bytes_per_token` e confiança da estimativa;
- working set não-KV, reserva e folga cgroup;
- contexto nativo, máximo permitido e contexto selecionado;
- motivo da seleção ou rejeição;
- timestamp e idade da leitura.

### Fase 2 — Llama.cpp

- Alterar a recomendação para procurar o maior contexto que passe, começando pelo teto permitido pelo modelo/backend e testando os candidatos em ordem decrescente ou por busca binária.
- Manter o estimador separado do Qwen3-Next para contemplar estado recorrente.
- Recalcular no início real do serviço e persistir o snapshot usado no `capacity_preflight`.
- Rever, com testes, os limites atuais de 8K antes de qualquer ampliação.
- Incluir `memory.current` e pressão cgroup no monitoramento do runtime.

### Fase 3 — RustingStrata

- Passar o contexto calculado para o gerenciador do RustingStrata.
- Remover o `--ctx 4096` fixo e gerar o argumento a partir do plano aprovado.
- Preservar `--kv q8` somente enquanto a capacidade Q8 do executor estiver confirmada; estimar o layout de Q8 com os metadados/implementação reais.
- Expor contexto efetivo, orçamento e estado de pressão no endpoint de status.
- Recarregar o runtime somente depois de liberar a sessão anterior.

### Fase 4 — Ollama

- Substituir o uso isolado de 20% por política compartilhada e parametrizada de capacidade, mantendo limites por modelo e servidor.
- Continuar passando `num_ctx` explicitamente.
- Não declarar controle de posicionamento host RAM quando a API do Ollama não o oferece.
- Medir o efeito real da configuração e diferenciar o orçamento estimado da alocação interna do Ollama.

### Fase 5 — Histórico, arquivos e admissão

- Não embutir o código completo dos arquivos gerados em toda mensagem posterior.
- Manter artefatos em storage com ID, versão, nome, resumo e hash.
- Buscar o fonte completo somente para editar/inspecionar o artefato correspondente.
- Melhorar a resposta `chat_context_budget_exceeded` com o contexto selecionado, estimativa do prompt, reserva, margem e excesso.
- Usar tokenizer real quando o backend expuser essa capacidade; conservar o estimador heurístico apenas como fallback identificado.

## 7. Matriz de testes necessária

### Unitários

- O alvo é exatamente 40% de `MemAvailable`, não de `MemTotal`.
- O orçamento final nunca ultrapassa alvo, headroom do host ou headroom do cgroup.
- A reserva mínima e o working set são descontados uma única vez.
- Mudanças de `MemAvailable` alteram o contexto recomendado na direção correta.
- Contexto selecionado nunca excede o limite nativo do modelo, backend ou aplicação.
- A busca escolhe o maior contexto aprovado, não apenas o primeiro contexto padrão.
- F16 e Q8 usam estimativas de KV distintas, documentadas e testadas.
- Qwen3-Next considera atenção e estado recorrente separadamente.
- Ausência de metadados resulta em fallback conservador, nunca KV igual a zero.
- `memory.current`, `memory.max` e pressão do cgroup limitam o crescimento.
- O planejador de prompt sempre reserva saída e margem e nunca trunca silenciosamente.
- A troca de contexto libera o runtime/KV antigo antes de iniciar o novo.
- Arquivos persistidos não são reinseridos integralmente em todo turno de conversa.

### Integração

- Ollama: enviar `num_ctx` aprovado e verificar a janela efetiva no servidor.
- llama.cpp: conferir `--ctx-size`, o estado persistido e a janela da API local.
- RustingStrata: conferir `--ctx`, `--kv` e o contexto informado pelo servidor.
- Simular crescimento e queda de `MemAvailable` entre pré-flight e start.
- Simular pressão cgroup e falha de alocação sem deixar runtime parcialmente ativo.
- Confirmar que o erro de orçamento apresenta os números que explicam a rejeição.

## 8. Validação física no Zyphon

A auditoria do repositório não tem acesso ao estado de memória ao vivo da máquina e não substitui medições físicas. Antes de ampliar o limite global ou declarar a política aprovada, executar uma matriz controlada por backend/modelo.

Registrar, antes, durante e depois de cada ensaio:

- `MemAvailable`, `MemTotal` e swap;
- `memory.current`, `memory.high`, `memory.max`, `memory.events` e PSI;
- RSS/PSS do runtime e page faults major/minor;
- RAM estimada para KV versus variação real de memória;
- VRAM usada/livre, quando houver offload;
- contexto carregado, tokens de prompt e de saída;
- prompt-eval, TTFT, tokens/s de prefill e decode, duração total;
- erros de alocação, OOM, reclaim excessivo e I/O.

Matriz sugerida: 2K, 4K, 8K e 16K, somente até o limite nativo e os limites atuais do backend. Manter constantes modelo, quantização, prompt, batch/ubatch, número de camadas GPU e concorrência. Fazer baseline antes/depois; não mudar simultaneamente contexto e outros parâmetros.

**Critério de aprovação:** inferência concluída e correta, sem OOM, sem violar `MemoryMax`, sem pressão sustentada que degrade o host, e com consumo real compatível com o orçamento. O contexto aprovado deve ser o maior testado que mantém essas condições, não o maior número que o pre-flight consegue calcular.

## 9. Estado final da auditoria

| Item | Estado |
|---|---|
| Política de 40% no llama.cpp | implementada como orçamento/estimativa |
| Seleção automática do maior contexto no llama.cpp | não implementada; recomendação atual reduz contexto |
| Contexto dinâmico no RustingStrata | não implementado; 4K fixo |
| Política universal de 40% no Ollama | não implementada; estimativa atual usa 20% |
| Monitoramento cgroup ao vivo integrado ao orçamento | incompleto |
| KV efetivamente pré-alocado pelo orçamento | não; relatório declara `preallocated=False` |
| Admissão prompt + saída + margem | implementada, com estimador heurístico |
| Separação do código-fonte dos artefatos no histórico | correção necessária |
| Teste físico de expansão de contexto no Zyphon | não executado nesta auditoria |

**Decisão técnica:** preservar os 40% como política de orçamento de KV baseada em `MemAvailable`, tornar o cálculo sensível a cgroup e arquitetura e usar o orçamento para selecionar o maior contexto realmente suportado. A política deve ser compartilhada no nível de planejamento, enquanto cada backend continua responsável por aplicar e comprovar sua própria configuração física.

---

## 10. Arquivos auditados

- `agent/llama_cpp_runtime.py`
- `agent/experimental_runtime_manager.py`
- `agent/rustingstrata_runtime.py`
- `agent/ialocal_agent.py`
- `agent/chat_context_budget.py`
- `agent/attachment_processor.py`
- `agent/tests/test_llama_cpp_runtime.py`
- `agent/tests/test_rustingstrata_runtime.py`
- `agent/tests/test_chat_context_budget.py`
- `docs/adaptive-token-context-manager.md`
- `docs/llama-cpp-runtime.md`
- `assets/app.js`

Este documento registra o estado observado na revisão indicada no cabeçalho. Alterações posteriores no código exigem nova conferência das linhas, testes e comportamento do runtime.
