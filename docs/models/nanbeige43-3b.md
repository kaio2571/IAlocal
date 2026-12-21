# Nanbeige4.3-3B no IAlocal

## Identidade e fontes

- Publicador: Nanbeige LLM Lab.
- Modelo: Nanbeige4.3-3B, 3B de parâmetros não-embedding.
- Arquitetura: Looped Transformer.
- Licença declarada no repositório GGUF: Apache-2.0.
- Ollama: https://ollama.com/nanbeige/Nanbeige4.3-3B
- Pesos GGUF oficiais: https://huggingface.co/Nanbeige/Nanbeige4.3-3B-GGUF
- Cartão do modelo base: https://huggingface.co/Nanbeige/Nanbeige4.3-3B

O modelo é apresentado pelo publicador como modelo compacto para programação, uso de ferramentas, tarefas profissionais, pesquisa e raciocínio. O cartão declara suporte a Thinking e a um modo Non-Thinking de menor latência. Resultados de benchmark são resultados divulgados pelo publicador e não garantem o desempenho no hardware local.

## Variantes publicadas integradas na Loja

| Tag Ollama | Quantização | Tamanho do GGUF | Uso sugerido pelo publicador |
|---|---|---:|---|
| `nanbeige/Nanbeige4.3-3B:q6_k` | Q6_K | 3.47 GiB | Dispositivos com 8–16 GB; equilíbrio de qualidade e velocidade |
| `nanbeige/Nanbeige4.3-3B:q4_k_m` | Q4_K_M | 2.60 GiB | Dispositivos de 8 GB ou contextos maiores |

O Q6_K foi quantizado com QAD + Online RL-QAT e tem alvo de KV cache K=q8_0 / V=q5_1. O Q4_K_M utiliza mixed precision sensível às camadas + QAD, com alvo K=q5_1 / V=q5_1. O Ollama publica também variantes Q8_0 e BF16, mas elas não foram adicionadas nesta integração para manter o foco em perfis de memória mais limitados.

## Contexto e memória

- Janela máxima publicada: 524.288 tokens (512K).
- Contexto de referência no catálogo do IAlocal: 8.192 tokens.
- O valor de 8K é uma referência conservadora de compatibilidade; não é um limite forçado pelo pull do Ollama nem substitui o orçamento adaptativo do runtime.
- Requisitos RAM/VRAM mostrados na Loja são estimativas do IAlocal, não requisitos oficiais publicados pelo autor.
- O motor marca o caminho AMD/Vulkan como não validado. Compatibilidade de memória não comprova carregamento total na RX 5700 XT, offload correto ou inferência física.

Estimativas cadastradas:

| Variante | RAM estimada | VRAM-alvo estimada |
|---|---:|---:|
| Q6_K | 6.5 GiB | 4.8 GiB |
| Q4_K_M | 5.0 GiB | 3.5 GiB |

No Zyphon (15 GiB RAM, RX 5700 XT com 8 GiB VRAM), as duas variantes passam na avaliação de capacidade física do catálogo. A classificação deve permanecer como estimativa; a inferência real depende do estado atual da memória, da versão do Ollama e do backend AMD/Vulkan.

## Instalação

A Loja usa o fluxo Ollama existente, via IAlocal Agent. A instalação só começa quando o usuário seleciona **Baixar modelo** e só é confirmada após o evento final de sucesso do Ollama.

Comandos equivalentes no terminal:

```bash
ollama pull nanbeige/Nanbeige4.3-3B:q6_k
# Alternativa de menor memória:
ollama pull nanbeige/Nanbeige4.3-3B:q4_k_m
```

Não é criado um Modelfile customizado nem alterada a configuração global do Ollama nesta integração. O modelo é adicionado ao catálogo e usa o executor Ollama existente. Para llama.cpp fora do Ollama, o repositório GGUF declara necessidade de llama.cpp >= 0.4.0 com suporte à arquitetura `nanbeige`.

## Referências técnicas

1. Nanbeige LLM Lab, [cartão GGUF oficial](https://huggingface.co/Nanbeige/Nanbeige4.3-3B-GGUF).
2. Nanbeige LLM Lab, [cartão do modelo base](https://huggingface.co/Nanbeige/Nanbeige4.3-3B).
3. Ollama, [tags e tamanhos publicados](https://ollama.com/nanbeige/Nanbeige4.3-3B).

Última revisão da integração: 21/12/2026.
