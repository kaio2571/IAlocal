# Biblioteca de animações corporais do IAlocal

Esta pasta contém exclusivamente os sete clipes VRMA enviados pelo mantenedor do projeto.

Todos os arquivos foram inspecionados como contêineres GLB 2.0 com a extensão `VRMC_vrm_animation` na versão `1.0`. Cada arquivo contém um clipe humanoide com 53 canais ligados ao mapeamento humanoide de 52 ossos, sem tracks de expressão facial nem de olhar. O runtime oficial retargeta somente os tracks humanoides válidos para o VRM carregado.

| Arquivo | Duração | Tamanho | Canais humanoides |
|---|---:|---:|---:|
| `VRMA_01.vrma` | 11.80 s | 1316.8 KiB | 53 |
| `VRMA_02.vrma` | 7.27 s | 834.3 KiB | 53 |
| `VRMA_03.vrma` | 11.68 s | 1304.4 KiB | 53 |
| `VRMA_04.vrma` | 9.60 s | 1082.6 KiB | 53 |
| `VRMA_05.vrma` | 9.32 s | 617.5 KiB | 53 |
| `VRMA_06.vrma` | 7.52 s | 506.2 KiB | 53 |
| `VRMA_07.vrma` | 11.52 s | 753.9 KiB | 53 |

**Total:** 6.27 MiB.

Os arquivos mantêm seus nomes originais porque os dados internos usam o nome genérico `animation` e não fornecem rótulos semânticos que permitam identificar com segurança o gesto representado.

## Runtime

- `@pixiv/three-vrm-animation@3.5.0` (MIT), compatível com `@pixiv/three-vrm@3.5.0` e Three.js 0.180.0.
- Reprodução via `VRMAnimationLoaderPlugin`, `createVRMAnimationClip` e `THREE.AnimationMixer`.
- Tracks de corpo são independentes da composição facial do Chat: mandíbula/voz, expressões do Agent e olhar continuam sob os controles existentes.
- Os clipes são carregados sob demanda pelas Configurações; nenhum deles é carregado automaticamente no Chat.

Os arquivos binários são mantidos sem conversão. Consulte o histórico Git para a procedência de cada upload.
