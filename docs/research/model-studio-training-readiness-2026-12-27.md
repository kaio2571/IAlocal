# Model Studio — investigação técnica e critérios de homologação

**Revisão:** 27 de dezembro de 2026  
**Projeto:** IAlocal · IA Engine · Model Studio  
**Plataforma de referência:** Linux / Arch, AMD Radeon RX 5700 XT 8 GB, alvo RDNA1 gfx1010.

## 1. Decisão de arquitetura

O Model Studio é um subsistema do IA Engine. Não deve criar um segundo runtime de inferência, um segundo catálogo de modelos ou um segundo gerenciador de GPU. Seu papel é organizar datasets, registrar a proveniência de cada variante, planejar jobs de treino, validar resultados e entregar artefatos ao lifecycle de modelos já existente.

A implementação atual é uma primeira fatia funcional de preparação e diagnóstico. Ela não treina modelos e não instala frameworks. Essa separação é deliberada: preparar dados e identificar compatibilidade pode ser feito sem comprometer a inferência que já funciona no Zyphon.

### O que esta fase implementa

- Importação de JSONL ChatML, Alpaca e ShareGPT.
- Normalização para um esquema canônico de mensagens com papéis system, user e assistant.
- Deduplicação exata, SHA-256 do conteúdo canônico e metadados de origem/licença declarada.
- Registro em SQLite local, sob o estado privado do Agent.
- Limites de bytes, linhas, exemplos, mensagens e quota total.
- Rejeição de JSON inválido, papéis desconhecidos, conteúdo multimodal, exemplos sem mensagens de usuário/assistente e payloads com campos não reconhecidos.
- Diagnóstico do hardware e telemetria via funções existentes do Agent.
- Inspeção de versão de pacotes Python sem importar PyTorch, Triton ou Unsloth.
- Rotas locais autenticadas para estado e datasets; listagem expõe metadados, não conteúdo nem caminhos locais.
- Verificação interna de tamanho e SHA-256 antes de devolver um dataset registrado ao futuro executor.

### Limites deliberados

- Nenhum treino, exportação, merge ou instalação de dependências.
- Nenhum carregamento de pesos para preflight.
- Nenhuma alteração de tags Ollama, base model, runtime ativo ou configuração do computador.
- Nenhum shell genérico, execução de notebook ou código do dataset.
- Nenhum suporte multimodal nesta versão.
- Origem e licença são declarações informadas pelo usuário, não uma validação jurídica ou de titularidade.

## 2. RX 5700 XT / gfx1010: compatibilidade com nuance

Não é correto dizer que treinamento em gfx1010 é impossível. Também não é correto declarar a pilha pronta apenas porque um pacote oferece uma wheel ou uma matriz upstream enumera o alvo.

É necessário separar:
1. presença do alvo GPU na toolchain;
2. existência de kernels para aquela arquitetura na versão ROCm específica;
3. compatibilidade da versão PyTorch/HIP/Triton/bitsandbytes;
4. correção numérica de operações forward/backward;
5. estabilidade do treino, do optimizer e do checkpoint no fluxo selecionado.

| Componente / fonte | Evidência | Interpretação para o Zyphon |
|---|---|---|
| AMD ROCm Radeon 7.2.1 | A matriz oficial de produção para Linux lista famílias Radeon recentes, mas não RX 5000 / RX 5700 XT. | Não presumir que a pilha de produção 7.2.1 homologa a RX 5700 XT. |
| TheRock | A matriz de desenvolvimento inclui Linux gfx1010 como Build Passing, Sanity Tested e Release Ready. A documentação ressalta que TheRock é trilha ativa de desenvolvimento e que a matriz não substitui a matriz oficial de releases já distribuídos. | gfx1010 tem uma trilha real e promissora; é preciso fixar a combinação exata de versões. |
| bitsandbytes | A documentação atual lista wheels Linux x86-64 para ROCm 7.14.0 e 10.0.0 com gfx1010. As linhas anteriores 6.4.4, 7.0.2 e 7.1.1 não listam esse alvo. | QLoRA é candidato técnico em combinações recentes, mas a existência da wheel não prova que todas as operações funcionem na pilha local. |
| Unsloth | O issue de RDNA1 apresenta testes de LoRA e QLoRA na RX 5700 XT em Windows com uma pilha ROCm específica. O issue deixa Linux bare-metal sem teste; WSL2 não substitui esse teste. | Não anunciar Unsloth como suportado no Arch/Linux até uma homologação reproduzível. |

### Riscos reportados para gfx1010

O rastreador do Unsloth registra quatro classes de problemas relevantes:

- Operações Triton de buffer podem retornar sucesso de execução, porém gravar zeros. Teste de exit code, sozinho, não é suficiente.
- Caminhos Triton de produto de matrizes FP16 podem gerar instruções não suportadas em RDNA1 e abortar.
- Um caminho eager de l2norm em FP16 pode produzir grad_norm NaN mesmo que a loss inicial seja finita.
- Offload de ativações BF16 pode falhar por ausência de suporte BF16 esperado nessa geração.

O issue registra workarounds aplicados em uma pilha Windows específica, incluindo desativar buffer ops para gfx101x, caminhos alternativos para dot product, reduções em FP32 e evitar BF16. Esses detalhes são pistas para testes direcionados, não configurações globais para aplicar automaticamente no Agent. Uma correção que mascara um problema de kernel pode causar corrupção silenciosa se não houver verificação de saída.

### Estado correto no Model Studio

Para Linux + gfx1010, QLoRA/bitsandbytes e Unsloth devem permanecer **não homologados** até a combinação efetiva de driver, ROCm, PyTorch, Triton, kernels, optimizer e modelo passar pelos testes. O backend Transformers/PEFT/TRL também não está integrado. A presença de versões instaladas é informação diagnóstica, não autorização de execução.

## 3. Orçamento de memória: o que cabe nos 8 GB?

A tabela pública do Unsloth apresenta mínimos absolutos de VRAM para seus perfis de treino. Esses valores não representam previsão confiável para qualquer modelo, runtime ou computador; a própria documentação avisa que requisitos podem ser maiores.

| Tamanho do modelo | QLoRA 4-bit — mínimo absoluto | LoRA 16-bit — mínimo absoluto |
|---|---:|---:|
| 3B | 3,5 GB | 8 GB |
| 7B | 5 GB | 19 GB |
| 8B | 6 GB | 22 GB |
| 9B | 6,5 GB | 24 GB |
| 11B | 7,5 GB | 29 GB |
| 14B | 8,5 GB | 33 GB |

Consequências práticas:

- 14B QLoRA já excede o mínimo indicado para 8 GB VRAM.
- 7B QLoRA pode parecer caber no papel, mas deixa pouca margem para workspace, ativações, contexto, fragmentação e outros processos.
- 3B LoRA 16-bit usa o total de 8 GB como mínimo absoluto, portanto não é um ponto de partida prudente.
- A primeira experiência de treino deve ser um modelo pequeno, aproximadamente 0,8B–1,7B, com sequência inicial 512/1024, microbatch 1 e acumulação de gradiente controlada. É um perfil para ensaio, não uma promessa de execução.
- O job precisa reservar recursos com o mesmo gestor usado pela inferência. Não criar outro controlador concorrente.
- Se a GPU não for usada corretamente, o job deve falhar explicitamente; não deve cair silenciosamente para CPU e ser apresentado como treinamento GPU-first.

O ambiente do Zyphon precisa preservar recursos para Ollama, KV cache, ambiente gráfico e demais processos. Treino não pode tomar toda a VRAM ou RAM apenas porque há memória livre no instante inicial.

## 4. Protocolo de homologação do backend

Antes de disponibilizar um botão de treino, criar um ambiente isolado com versões fixadas. Não instalar bibliotecas no Python principal do Agent. O probe deve verificar o hardware sem carregar modelos e o smoke test deve acontecer somente depois de autorização explícita.

### Etapa A — identidade da pilha

Registrar:
- PCI vendor/device ID, alvo gfx reportado pelo rocminfo, driver AMDGPU e versão ROCm/HIP efetiva.
- Versões exatas de Python, PyTorch, HIP, Triton, bitsandbytes, Transformers, PEFT, TRL e Unsloth.
- Dispositivo realmente selecionado pelo PyTorch. Confirmar que operações usam gfx1010 e não CPU ou outro adaptador.
- Caminhos e hashes dos ambientes e wheels utilizados.
- Variáveis de ambiente ROCm/Triton relevantes, sem gravar segredos.

A identificação pelo PCI ID pode apontar que uma GPU é provavelmente RX 5700 XT, mas o target enumerado pelo runtime deve ser guardado como uma evidência separada. Não substituir um pelo outro.

### Etapa B — correção das operações

1. Alocar tensores e executar operações matemáticas básicas. Validar cada valor do resultado, não apenas o código de retorno.
2. Executar um kernel Triton pequeno de cópia/escala com entrada e saída conhecidas. Conferir soma, diferenças e hashes ou tolerâncias por elemento.
3. Repetir em cache de compilação limpo e registrar o artefato/cache usado.
4. Testar as precisões realmente permitidas pela arquitetura. Não assumir BF16 em RDNA1. Comparar FP16 e FP32.
5. Quando QLoRA estiver sob teste, verificar quantização NF4, dequantização, round-trip, backward e um passo do optimizer bitsandbytes.
6. Confirmar loss, gradientes, grad_norm e pesos com isfinite; um tensor zerado ou NaN deve reprovar o teste.
7. Confirmar que ao menos os pesos treináveis do adapter realmente mudaram.
8. Salvar checkpoint, recarregar em processo novo e executar inferência de retorno.
9. Registrar OOM, RAM, VRAM, temperatura, tempo e se houve offload ou fallback para CPU.

### Critérios de interrupção

- Device não corresponde ao esperado ou execução cai para CPU.
- Kernel termina com sucesso mas produz números incorretos.
- Loss, gradientes, grad_norm ou pesos contêm NaN/Inf.
- OOM, falta de checkpoint consistente, telemetria perdida ou processo sem resposta.
- Temperatura ultrapassa o limite de segurança definido para o host.
- Adapter não carrega de volta sobre o mesmo modelo-base.

Um processo que termina com status zero não é prova de sucesso. O teste precisa verificar conteúdo numérico, alteração de pesos, integridade do checkpoint e inferência.

## 5. Pipeline de dados: evoluções necessárias

O pipeline atual usa JSONL textual canônico. Essa escolha alinha a interface comum ao formato conversacional do TRL SFTTrainer, mas não significa que todos os modelos usem a mesma serialização. Durante o treino, o chat template deve vir do tokenizer específico do modelo-base e ser validado antes de tokenizar o corpus.

Próximas melhorias do Dataset Manager:

- Deduplicação aproximada além da exata, usando texto normalizado e/ou MinHash, com threshold versionado.
- Relatório de distribuição de comprimentos medidos em tokens pelo tokenizer escolhido.
- Detecção de dados pessoais, credenciais e segredos, com revisão antes da remoção/mascaramento.
- Regras de qualidade para conversas incompletas, respostas vazias, instruções sem resposta, ruído, repetição excessiva e língua.
- Split train/validation/test antes de gerar qualquer dado sintético.
- Separação por grupo de origem, conversa ou entidade para reduzir vazamento entre splits.
- Test set congelado e nunca usado na geração sintética, ajuste de hiperparâmetros ou escolha do checkpoint.
- Hash do original, hash da versão normalizada, etapas de transformação, source/license declarados, operador e timestamps.
- Pré-visualização de amostras e relatório de rejeições; erro por linha nunca deve esconder o dataset inteiro.
- Remover suporte implícito a ferramentas ou papéis desconhecidos: serialização de tool calls exige um schema específico e avaliação própria.

Dados sintéticos podem ampliar cobertura, mas precisam guardar o modelo-professor, prompt, versão, data de geração, critérios de filtragem e origem. Eles não são ground truth, não contam como teste independente e podem reforçar erros ou viés do modelo-professor.

## 6. Estratégia de ajuste

- **SFT + LoRA** é o primeiro caminho para experimentar. Pesos-base congelados, adapter separado, reversibilidade e custo menor.
- **QLoRA** fica para a segunda etapa, depois de NF4, backward, optimizer e kernels passarem no alvo exato.
- Full fine-tuning não deve ser o default no host de 8 GB; custo de memória e risco de esquecimento são maiores.
- SFT se adequa a formato, estilo, comportamento e padrões de tarefa. Conhecimento factual externo e mutável costuma ser melhor servido por RAG/contexto recuperável.
- Rank, alpha, dropout, target modules, learning rate, optimizer, packing, sequence length, grad accumulation e precision devem depender da arquitetura e do orçamento medido; não devem virar constantes universais.
- O job deve registrar seed, configuração efetiva, base model revision/hash, tokenizer/template, dataset/split hash, versões e métricas.
- A execução deve usar um job manager dedicado com estados, logs, cancelamento cooperativo, timeout, checkpoint e recuperação. Nunca expor shell arbitrário ao modelo.

## 7. Avaliação: provar melhoria, não apenas reduzir loss

A avaliação deve comparar base vs base+adapter com mesmo tokenizer/template, conjunto reservado, prompts e parâmetros de geração.

Métricas necessárias:
- Loss de treino e validação e, quando aplicável, perplexidade.
- Rubrica por tarefa: correção, aderência, completude, formato e robustez.
- Conjunto de regressão de capacidades gerais do modelo-base.
- TTFT, tokens/s, VRAM máxima, RAM máxima, temperatura, tempo, OOM e retries.
- Repetições e dispersão para backend não determinístico.
- Revisão humana em amostra estratificada.

LLM-as-a-judge pode apoiar triagem, mas não substitui teste humano, rubrica explícita e avaliação cega. Perda menor em treino não prova ganho de qualidade; datasets pequenos podem ser memorizados.

## 8. Identidade e exportação do adapter

Todo adapter precisa registrar:
- adapter_id, nome, método e schema version;
- base model id, revision e SHA-256;
- tokenizer e chat template id/hash;
- dataset hash, hashes dos splits e transformações;
- hiperparâmetros, seed e versões de frameworks/kernels;
- métricas, hardware e recursos consumidos;
- arquivos de saída, tamanhos e SHA-256;
- formatos originais e derivados.

O adapter deve permanecer separado do modelo-base por padrão. O método PEFT merge_and_unload funde os pesos, elimina a capacidade de carregar/descarregar aquele adapter como entidade separada, não pode ser desfeito e aumenta o tamanho do artefato. Merge deve gerar uma variante derivada, nunca sobrescrever o modelo-base.

Para llama.cpp, o fluxo documentado de adapter GGUF inclui converter os pesos LoRA com convert_lora_to_gguf.py e carregar o adapter com --lora / --lora-scaled junto do modelo-base correto. O exportador deve verificar arquitetura, revisão e identidade do base. A integração com Ollama deve ser uma fase separada, com adapter compatível e verificação estrita de que a base é a mesma usada no treino.

QLoRA NF4 durante o treino não deve ser confundido com Q4_K_M/Q5_K_M de GGUF para inferência. São representações e pipelines diferentes. O exportador não deve trocar uma pela outra por aproximação.

## 9. Fases seguintes e gates de saída

| Fase | Escopo | Critério para avançar |
|---|---|---|
| 0 — Dataset e preflight | Importação, normalização, hash, registry e compatibilidade (implementada nesta branch) | Testes unitários, segurança de dados e integração de API aprovados |
| 1 — Backend probe | Ambiente isolado; identificação ROCm/PyTorch; smoke test Triton, precisão e tensores | Device certo, saídas corretas, sem NaN/Inf e sem CPU fallback |
| 2 — LoRA SFT pequeno | Worker isolado, scheduler de recursos, cancelamento, checkpoint e logs | Treino curto reproduzível e adapter recarregável, base intocado |
| 3 — Avaliação | Holdout congelado, baseline vs adapter, métricas e avaliação humana | Melhoria mensurável sem regressão crítica |
| 4 — QLoRA | NF4/bitsandbytes, backward e optimizer homologados | Smoke test numérico e recuperação de OOM aprovados |
| 5 — Exportação | PEFT/Safetensors, adapter GGUF e eventual integração Ollama | Identidade da base, hashes e inferência de retorno verificados |
| 6 — Métodos avançados | DPO/ORPO, síntese, multimodalidade | Protocolo e avaliadores específicos implementados |

O scheduler de treino deve reutilizar o Resource Manager e o lifecycle do Agent. O orçamento de VRAM e RAM deve levar em conta modelos de inferência residentes, KV cache, contexto, desktop e margem de segurança. Treinamento não deve assumir exclusividade de hardware se Chat/Agents estiverem usando o runtime.

## 10. Fontes técnicas

- AMD ROCm — Linux Radeon compatibility matrix: https://rocm.docs.amd.com/projects/radeon-ryzen/en/latest/docs/compatibility/compatibilityrad/native_linux/native_linux_compatibility.html
- ROCm TheRock — Supported GPU matrix: https://github.com/ROCm/TheRock/blob/main/SUPPORTED_GPUS.md
- Hugging Face bitsandbytes — Installation guide and ROCm wheel targets: https://huggingface.co/docs/bitsandbytes/main/installation
- Unsloth — RX 5700 XT / RDNA1 tracking issue: https://github.com/unslothai/unsloth/issues/11614
- Unsloth — VRAM requirements: https://unsloth.ai/docs/get-started/fine-tuning-for-beginners/unsloth-requirements
- Hugging Face TRL — SFTTrainer: https://huggingface.co/docs/trl/sft_trainer
- Hugging Face PEFT — checkpoint format: https://huggingface.co/docs/peft/developer_guides/checkpoint
- llama.cpp — LoRA adapters: https://github.com/ggml-org/llama.cpp/blob/master/tools/completion/README.md
- llama.cpp — LoRA-to-GGUF converter: https://github.com/ggml-org/llama.cpp/blob/master/convert_lora_to_gguf.py

---

**Estado desta revisão:** preparação de datasets e diagnóstico estão implementados nesta branch. Execução de treinamento continua explicitamente desativada. Para Linux/gfx1010, bitsandbytes QLoRA é candidato com versões ROCm mais novas, mas a pilha completa local ainda não foi homologada; Unsloth bare-metal Linux permanece sem teste upstream reproduzível.
