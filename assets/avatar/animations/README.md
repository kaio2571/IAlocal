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
- Nas Configurações, cada clipe continua disponível para reprodução manual. No modo de conversa do Chat, os clipes são carregados sob demanda conforme o estado: `VRMA_06` para espera/preparação, `VRMA_07` durante geração, `VRMA_05` durante fala, `VRMA_02` para surpresa e `VRMA_03` para alegria. `VRMA_01` (Rodar) e `VRMA_04` (Shot) permanecem selecionáveis manualmente, sem gatilho automático presumido.

Os arquivos binários são mantidos sem conversão. Consulte o histórico Git para a procedência de cada upload.
