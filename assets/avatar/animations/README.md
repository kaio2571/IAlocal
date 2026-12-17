# Biblioteca de animações corporais do IAlocal

Esta pasta contém exclusivamente os sete clipes VRMA enviados pelo mantenedor do projeto.

Todos os arquivos foram inspecionados como contêineres GLB 2.0 com a extensão `VRMC_vrm_animation` na versão `1.0`. Cada arquivo contém um clipe humanoide com 53 canais ligados ao mapeamento humanoide de 52 ossos, sem tracks de expressão facial nem de olhar. O runtime oficial retargeta somente os tracks humanoides válidos para o VRM carregado.

| Arquivo | Ação exibida nas Configurações | Duração | Tamanho | Canais humanoides |
|---|---:|---:|---:|
| `VRMA_01.vrma` | Rodar | 11.80 s | 1316.8 KiB | 53 |
| `VRMA_02.vrma` | Sentar e dar um pulo surpreso | 7.27 s | 834.3 KiB | 53 |
| `VRMA_03.vrma` | Apresentação com V | 11.68 s | 1304.4 KiB | 53 |
| `VRMA_04.vrma` | Shot | 9.60 s | 1082.6 KiB | 53 |
| `VRMA_05.vrma` | Rodar e abrir os braços | 9.32 s | 617.5 KiB | 53 |
| `VRMA_06.vrma` | Espera | 7.52 s | 506.2 KiB | 53 |
| `VRMA_07.vrma` | Espera ansioso | 11.52 s | 753.9 KiB | 53 |

**Total:** 6.27 MiB.

Os arquivos mantêm seus nomes originais porque os dados internos usam o nome genérico `animation`. Os rótulos de ação abaixo foram associados manualmente pelo mantenedor e são os nomes apresentados na interface; não alteram nem reprocessam os dados binários dos clipes.

## Runtime

- `@pixiv/three-vrm-animation@3.5.0` (MIT), compatível com `@pixiv/three-vrm@3.5.0` e Three.js 0.180.0.
- Reprodução via `VRMAnimationLoaderPlugin`, `createVRMAnimationClip` e `THREE.AnimationMixer`.
- Tracks de corpo são independentes da composição facial do Chat: mandíbula/voz, expressões do Agent e olhar continuam sob os controles existentes.
- Nas Configurações, cada clipe continua disponível para reprodução manual.
- No Chat, as sete VRMA são o mecanismo de fallback corporal: `VRMA_06` para espera/preparação, `VRMA_07` durante geração, `VRMA_05` durante fala, `VRMA_02` para surpresa e `VRMA_03` para alegria. `VRMA_01` (Rodar) e `VRMA_04` (Shot) permanecem disponíveis para seleção manual.
- Quando o runtime OpenANI está ativo, suas rotações humanoides contínuas substituem o mixer VRMA; o renderer interrompe o clipe estático assim que aplica uma pose corporal viva. O OpenANI é um gerador em tempo real, não um oitavo arquivo VRMA.

Os arquivos binários são mantidos sem conversão. Consulte o histórico Git para a procedência de cada upload.

## Geração corporal OpenANI

- O OpenANI-1 é um produtor separado, instalado no ambiente local do usuário. O IAlocal procura `openani_producer.py` e `rig.py` em `$AI_ROOT/Environments/Avatar/OpenANI/OpenANImates/models/openani-1` ou `~/AI-Experiments/OpenANImates/models/openani-1`; o Python gerenciado correspondente fica em `$AI_ROOT/Environments/Avatar/OpenANI/venv/bin/python` ou `~/.venvs/openani1/bin/python`. As variáveis `IALOCAL_OPENANI_CODE_ROOT` e `IALOCAL_OPENANI_PYTHON` permitem caminhos explícitos.
- O produtor gera poses corporais em fluxo contínuo, condicionado ao áudio e ao estado de conversa, e pode emitir canais faciais ARKit. Ele não cria nem grava arquivos VRMA por resposta.
- O Chat solicita `device=auto`: o produtor upstream usa `torch.cuda.is_available()` para escolher CUDA/ROCm quando o PyTorch local reconhece o acelerador; caso contrário, usa CPU. A política automática não garante que o backend de GPU esteja funcional.
- Os checkpoints do OpenANI-1 são baixados pelo próprio produtor quando ausentes, conforme o repositório Hugging Face configurado por `OPENANI_HF_REPO` (padrão `howdeploy/OpenANI-1`). O primeiro início pode exigir conectividade e tempo adicional.
- O Agent pode solicitar somente os gestos predefinidos `wave`, `wave-high`, `wave-left`, `wave-both`, `heart`, `heart-cheek` e `heart-send`. O gesto `hem` fica fora da seleção automática por depender do contexto de roupa. O coordenador valida o nome contra a lista anunciada pelo checkpoint e aplica cooldown; nenhum peso, rotação, caminho ou pose arbitrária é recebido do Agent.
- Emoções do Agent são normalizadas para as reações OpenANI e estilos `calm`, `lively` ou `weight-shift`. Ollama usa seleção estruturada restrita; os backends llama.cpp e RustingStrata usam pistas textuais determinísticas conservadoras, sem inferência auxiliar.
- Se o runtime não estiver instalado, não carregar ou perder o fluxo de poses, o Chat mantém as sete VRMA como fallback. O status visível inclui o código de falha; estar no fallback significa que a geração corporal OpenANI não está ativa.
