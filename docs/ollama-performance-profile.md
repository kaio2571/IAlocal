# Perfil de desempenho Ollama · Vulkan/RADV

Este perfil otimiza o caminho padrão do Chat, que usa Ollama, sem presumir que a otimização específica do servidor llama.cpp também configure o Ollama.

## O que o perfil aplica

| Variável | Valor proposto | Motivo |
|---|---:|---|
| `OLLAMA_VULKAN` | `1`, somente com dispositivo RADV confirmado | Solicitar o backend Vulkan compatível. |
| `OLLAMA_FLASH_ATTENTION` | `1` | Habilitar Flash Attention; requisito para usar KV Cache quantizado no Ollama. |
| `OLLAMA_KV_CACHE_TYPE` | `q8_0` | Reduzir o consumo do KV Cache em relação a F16, com pequena alteração numérica possível. |
| `OLLAMA_NUM_PARALLEL` | `1` | Priorizar latência e margem de memória para uma conversa por vez. |
| `OLLAMA_MAX_LOADED_MODELS` | `1` | Evitar acumular modelos simultaneamente na GPU/RAM limitada. |
| `OLLAMA_GPU_OVERHEAD` | `536870912` bytes | Solicitar ao scheduler/backend uma margem de 512 MiB; não representa reserva física garantida. |
| `RADV_PERFTEST` | Preservar flags atuais e anexar `nogttspill` quando elegível | Só ativar a opção Mesa em RADV com Mesa >= 25.2. |

O perfil **não** define `OLLAMA_CONTEXT_LENGTH`: o Agent já escolhe `num_ctx` por requisição a partir do prompt, metadados do modelo e orçamento de memória. Um limite global fixo substituiria essa decisão adaptativa.

Também não define `GGML_VK_VISIBLE_DEVICES`: não há identificação confiável de que a primeira GPU Vulkan deva ser escolhida em todos os hosts. O Ollama mantém a seleção normal de dispositivo.

## Controles avançados

A página Configuração permite ajustar, com validação do Agent:
- KV Cache: `f16`, `q8_0` ou `q4_0`;
- paralelismo: 1 (padrão recomendado) ou 2 solicitações;
- valor configurado de `OLLAMA_GPU_OVERHEAD`: 256, 384, 512, 768 ou 1024 MiB.

Flash Attention permanece habilitado para dar suporte à quantização do KV Cache. `OLLAMA_MAX_LOADED_MODELS=1` continua fixo no perfil recomendado para evitar residência concorrente de pesos nesta classe de hardware.

Q8_0 usa aproximadamente metade da memória de F16 e costuma preservar qualidade com pequena perda; Q4_0 reduz mais a memória, mas pode introduzir perda numérica mais perceptível. O paralelismo 2 aumenta concorrência e potencial throughput total, mas pode multiplicar o KV Cache simultâneo e reduzir tokens/s individuais ou pressionar RAM/VRAM. Alterar `OLLAMA_GPU_OVERHEAD` solicita uma margem ao scheduler/backend, mas não garante que exatamente essa quantidade permaneça livre na VRAM: a eficácia depende da integração entre a versão do Ollama e o backend de inferência. O IAlocal exibe o valor efetivo do processo, sem tratá-lo como reserva física comprovada. `LLAMA_ARG_FIT_TARGET` é uma configuração distinta do llama.cpp, expressa em MiB; o IAlocal apenas a lê e apresenta, sem sobrescrevê-la. Não existe um valor universalmente mais rápido.

As escolhas avançadas são validadas por allowlist e limites discretos no Agent. A interface não aceita comandos, nomes de variáveis arbitrários nem valores livres de ambiente.

## Aplicação e reversão

A página Configuração consulta `/proc` para exibir, quando permitido, o ambiente real do processo `ollama serve` e detecta Vulkan usando `vulkaninfo --summary`.

A ação **Aplicar perfil recomendado**:
1. Exige uma unidade `ollama.service` do usuário reconhecida pelo systemd.
2. Aguarda o fim de gerações em andamento usando a barreira de ciclo de vida do runtime.
3. Cria somente o drop-in gerenciado `~/.config/systemd/user/ollama.service.d/90-ialocal-performance.conf`.
4. Executa `systemctl --user daemon-reload` e reinicia a unidade do usuário se ela já estiver ativa.

A ação **Remover perfil do IAlocal** apaga somente o drop-in que começa com o marcador de propriedade do IAlocal e restaura a configuração herdada. Arquivos com o mesmo nome sem esse marcador são tratados como conflito e nunca são sobrescritos.

Serviços systemd globais (`system`) e processos manuais/externos não são alterados automaticamente. Para eles, a interface informa que a administração deve ser feita fora do Agent. Isso evita executar operações privilegiadas ou sobrescrever configuração que não pertence ao IAlocal.

## Limitações

- `OLLAMA_KV_CACHE_TYPE` é configuração global do servidor, não por modelo. O perfil afeta todos os modelos atendidos por essa instância Ollama.
- Q8_0 reduz a memória, não garante aumento de tokens/s; velocidade depende de GPU placement, kernel, driver, modelo, contexto e quantização.
- `OLLAMA_NUM_PARALLEL=1` favorece uma resposta individual e reduz concorrência; pode diminuir throughput total com várias requisições simultâneas.
- `OLLAMA_GPU_OVERHEAD` é um parâmetro de margem do scheduler/backend, não uma reserva física garantida nem memória adicional. Não confundir com `LLAMA_ARG_FIT_TARGET`, que controla o alvo de memória do mecanismo de fitting do llama.cpp e é apenas observado pelo IAlocal.
- `nogttspill` é uma opção de driver; não é uma otimização de inferência garantida.
- A leitura de `/proc/<pid>/environ` pode não estar disponível conforme permissões locais. Nesse caso o estado é reportado como desconhecido, não presumido.
- A confirmação da escrita do drop-in e do pedido de reinício não substitui a verificação posterior do ambiente do novo processo.

## Validação necessária no host

Antes de afirmar ganho, compare perfil original e perfil IAlocal com mesmo GGUF, prompt e contexto, pelo menos cinco execuções por cenário. Registre:
- prompt processing (PP tok/s);
- token generation (TG tok/s);
- time-to-first-token (TTFT);
- VRAM livre/ocupada e RAM disponível/ocupada;
- temperatura edge/junction/memória;
- taxa de falha, OOM e qualidade da resposta.

Não há percentual de aceleração prometido pelo perfil. O resultado físico precisa ser medido no Zyphon.

## Base técnica

- Ollama: variáveis de ambiente do servidor e configuração de Flash Attention/KV Cache.
- Mesa RADV: `RADV_PERFTEST=nogttspill` desativa GTT spilling durante alocações; o IAlocal só o propõe a partir da versão Mesa 25.2 confirmada no driver.
- O drop-in respeita o modelo de permissões e a licença do repositório; não instala pacotes, não usa sudo e não modifica unidades systemd globais.
