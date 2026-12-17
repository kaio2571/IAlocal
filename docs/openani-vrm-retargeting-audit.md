# Auditoria de retargeting OpenANI-1 → VRM

**Escopo:** verificar o contrato de coordenadas, o mapa anatômico e a adaptação da pose de referência sem reescrever rotações por tentativa.

## Referenciais verificados

- O OpenANI-1 gera 61 rotações de articulações em um esqueleto humanoide canônico derivado de Unity.
- O protocolo do produtor envia quaterniões `[x, y, z, w]` em base canônica: `+X` = esquerda anatômica do personagem, `+Y` = cima e `+Z` = frente do personagem.
- O glTF usa sistema destro, `+Y` para cima e `+Z` para frente. O VRM define uma T-pose normalizada para o rig humanoide.
- O produtor upstream converte handedness com o padrão de quaternião `[1, -1, -1, 1]`, aplica uma rotação de 180° sobre X para alinhar a base ereta do gerador e converte a orientação antiga de VRM 0.x por uma base específica. Essas transformações fazem parte do retargeting; não são evidência isolada de uma inversão incorreta.
- O produtor mede geometricamente o esqueleto do avatar e aplica `to_tpose` antes de emitir rotações relativas ao pai conduzido. O IAlocal aplica essas rotações via `getNormalizedBoneNode()` / `setNormalizedPose()`, sem adicionar uma segunda inversão manual dos eixos.

## Mapa anatômico essencial

| Articulação | Índice do esqueleto OpenANI-1 |
|---|---:|
| leftUpperArm | 10 |
| leftLowerArm | 11 |
| leftHand | 12 |
| rightUpperArm | 32 |
| rightLowerArm | 33 |
| rightHand | 34 |

A esquerda é sempre a esquerda anatômica do personagem. Quando ele encara o usuário, essa mão aparece no lado direito da imagem do observador. Não espelhar o mapa só para corresponder ao lado visual da tela.

## Diagnóstico do runtime

`GET /v1/avatar/openani/status` devolve:
- `runtime_root`: diretório local resolvido para o produtor;
- `rig_diagnostics.path` e `rig_diagnostics.sha256`: arquivo que foi realmente inspecionado;
- `rig_diagnostics.checks`: contratos estáticos de parent map, lateralidade, handedness, base VRM 0.x, base ereta e transformação rest→T-pose;
- `state`: `contract_verified`, `unverified` ou `missing`.

A validação é estática e segura: o código de `rig.py` é analisado como AST/texto, não executado. Uma falha produz diagnóstico; não reescreve eixos nem bloqueia a inicialização. O hash permite conferir qual instalação externa está em uso.

## Fixtures de avatar

- **Referência geométrica primária:** `Seed-san.vrm` (VRM 1.0), amostra oficial do VRM Consortium. Usar para calibração de proporções e validação da pose de referência.
- **Compatibilidade VRM 0.x:** permanece coberta por fixtures sintéticos em `tests/avatar-storage.test.cjs`; AvatarSample_C deixa de ser ativo empacotado.
- **Importante:** a escolha do Seed-san como referência técnica não prova que ele tenha sido usado no treinamento original do OpenANI-1.

## Testes de movimento necessários no Zyphon

1. Com o runtime parado, consultar o status e registrar `runtime_root` + SHA-256.
2. Reiniciar o IAlocal/Agent para a sessão OpenANI carregar o código que o status identificou.
3. Abrir o modo imersivo sem falar e observar a postura neutra.
4. Solicitar explicitamente “acene com a mão esquerda”. O braço anatômico esquerdo deve subir (no avatar voltado ao observador, aparece à direita da tela).
5. Repetir “acene com as duas mãos” e observar os dois braços.
6. Mandar “explique o código” ou “faça um poema”: nenhum gesto social deve ser disparado apenas pela frase padrão do assistente.

Se o contrato estático passar e o teste `wave-left` mover o braço oposto, aí há evidência de problema na lateralidade/retargeting em execução. Só então deve ser alterada a conversão, com um fixture VRM e comparação das rotações antes/depois.

## Fontes primárias

- [OpenANI-1 model card](https://huggingface.co/howdeploy/OpenANI-1)
- [OpenANImates — rig.py](https://github.com/howdeploy/OpenANImates/blob/main/models/openani-1/rig.py)
- [OpenANImates — OpenANI protocol](https://github.com/howdeploy/OpenANImates/blob/main/docs/openani.md)
- [Khronos glTF 2.0 specification](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html)
- [VRM specification](https://vrm.dev/en/)
