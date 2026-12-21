# IAlocal — Pacote de Desenvolvimento com Cinco Especialistas

## Objetivo
Uma entrada virtual no seletor do Chat representa cinco modelos Ollama independentes, coordenados pelo Agent. Não é um checkpoint agregado.

## Especialistas
| Modelo | Responsabilidade |
|---|---|
| Gemma 4 E4B IT | HTML, CSS e avaliação de interface |
| Granite 4.2 8B | Implementação e correção de JavaScript |
| Nemotron Nano 9B v2 Q4_K_M comunitário | Revisão e auditoria independente |
| Qwen3.5 4B | Lógica, implementação e apoio |
| Nanbeige4.3-3B Q6_K | Raciocínio, planejamento e tarefas agênticas |

O ID Nemotron usado é uma conversão comunitária Ollama, não uma quantização oficial da NVIDIA. Seu preset público mira GPU de 16 GB; por isso, o auditor será executado em CPU até existir um perfil de offload medido na RX 5700 XT.

## Pipeline
1. Nanbeige planeja e decompõe o pedido.
2. Qwen define lógica, dados, estados e contratos.
3. Gemma produz HTML/CSS quando aplicável.
4. Granite implementa JavaScript e integração.
5. Nemotron audita e consolida a resposta final.

A ordem visual do seletor segue a lista de especialistas; a execução segue as dependências acima.

## Recursos e ciclo de vida
- Execução serial: uma geração de especialista por vez.
- Uma única licença do `model_runtime_lifecycle` protege as cinco etapas inteiras, impedindo troca de runtime entre especialistas; as chamadas internas reutilizam a licença.
- Contexto inicial de 4K para cada chamada.
- keep_alive=0 solicita descarga após cada etapa.
- Nemotron usa num_gpu=0 até validação do backend AMD/Vulkan.
- O pacote só fica disponível quando os cinco IDs exatos estão instalados e o Ollama está online.
- A troca reaproveita o ciclo de vida atual do IAlocal para descarregar runners anteriores.
- Não há download automático.
- Anexos e geração estruturada de arquivos estão fora desta primeira versão; código é retornado pelo fluxo normal de Chat.

## IDs Ollama
- gemma4:e4b-it-q4_K_M
- granite4.2:8b
- oamazonasgabriel/nemotron-nano-9b-v2:q4-km-16gbGPU
- qwen3.5:4b
- nanbeige/Nanbeige4.3-3B:q6_k

## Limitações
- Estimativas da Loja não são benchmarks físicos do Zyphon.
- Velocidades, memória e compatibilidade AMD/Vulkan exigem validação local após instalação.
- O Nemotron é comunitário e executa conservadoramente em CPU.
- O auditor revisa os resultados, mas não executa testes automatizados de projeto nesta primeira versão.
- A equipe não é habilitada parcialmente: se faltar um modelo, a opção aparece desabilitada e lista as tags ausentes.

## Fontes e procedência
- Gemma 4: https://ollama.com/library/gemma4
- IBM Granite 4.2: https://ollama.com/library/granite4.2
- NVIDIA Nemotron Nano 9B v2: https://huggingface.co/nvidia/NVIDIA-Nemotron-Nano-9B-v2
- Conversão comunitária Nemotron: https://ollama.com/oamazonasgabriel/nemotron-nano-9b-v2
- Qwen3.5: https://ollama.com/library/qwen3.5
- Nanbeige4.3-3B: https://ollama.com/nanbeige/Nanbeige4.3-3B

As licenças individuais dos pesos permanecem aplicáveis; a licença do projeto não as substitui.
