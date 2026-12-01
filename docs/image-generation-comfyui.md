# Geração local de imagens via ComfyUI

**Estado:** integração inicial implementada na branch `feat/comfyui-image-generation`. A validação no hardware do usuário permanece pendente.

## Arquitetura

- O IAlocal Agent continua vinculado exclusivamente a `127.0.0.1:47653`.
- O adaptador `agent/image_generation.py` conversa com a API HTTP do ComfyUI em `127.0.0.1:8188`.
- O endereço do backend pode ser configurado por `IALOCAL_COMFYUI_URL`, mas o adaptador rejeita hosts que não sejam loopback.
- O adaptador usa somente a biblioteca padrão Python; não instala PyTorch, Diffusers ou ComfyUI no ambiente do Agent.
- A interface `pages/image-studio.html` permite selecionar um checkpoint, configurar prompt, dimensões, steps, CFG e seed.
- Os resultados são servidos pelo Agent como bytes de imagem, sem expor diretamente o endpoint do ComfyUI ao navegador.

## API local

- `GET /v1/images/status` — disponibilidade do ComfyUI.
- `GET /v1/images/models` — checkpoints listados pelo ComfyUI.
- `POST /v1/images/generate` — enfileira um workflow padrão de checkpoint.
- `GET /v1/images/history/{prompt_id}` — estado e imagens de uma geração.
- `GET /v1/images/view?filename=...` — proxy restrito para imagens de saída.

Todas as rotas usam a validação de host, Origin e `X-IAlocal-Client` já aplicada pelo Agent.

## Workflow inicial suportado

`CheckpointLoaderSimple → CLIPTextEncode (positivo/negativo) → EmptyLatentImage → KSampler → VAEDecode → SaveImage`.

O adaptador valida prompt, checkpoint, dimensões múltiplas de 64 (256–1536), steps (1–50), CFG (1–20), seed e nomes de arquivos. Só aceita checkpoint que o próprio ComfyUI anuncia pela rota `/models/checkpoints`. Imagens retornadas são limitadas a 20 MiB e apenas ao tipo `output`.

## Contrato upstream e licenciamento

Esta primeira implementação usa a API HTTP nativa do servidor ComfyUI (`/prompt`, `/history`, `/models/{folder}`, `/system_stats` e `/view`). A documentação oficial esclarece que `/prompt` e `/history` são rotas usadas pela interface do servidor e não oferecem a mesma garantia de compatibilidade do Comfy API v2. O adaptador está isolado em um módulo para permitir a migração sem acoplar o restante do IAlocal a essas rotas.

- Rotas do servidor: https://docs.comfy.org/development/comfyui-server/comms_routes
- Decisão de API v2 e compatibilidade: https://docs.comfy.org/development/api-development/sdks-design
- Código upstream e licença GPL-3.0: https://github.com/Comfy-Org/ComfyUI

O IAlocal não incorpora código-fonte do ComfyUI nesta alteração; ele consome a API local. O ComfyUI deve ser instalado separadamente sob os termos de sua licença GPL-3.0. Os pesos, workflows e custom nodes mantêm licenças próprias, independentes da licença do ComfyUI.

**Evolução planejada:** avaliar o Comfy API v2 com o proxy local oficial e implementar a ponte de modelos entre `Models/Downloads/Image` e os diretórios configurados pelo ComfyUI. Essa ponte deverá preservar os snapshots originais, evitar sobrescritas e registrar a origem/hash de cada modelo. Não se deve declarar os downloads atuais como executáveis até essa integração ser testada.

## Limitações explícitas

1. O ComfyUI precisa ser instalado e iniciado separadamente pelo usuário. Esta alteração não baixa nem executa código do ComfyUI.
2. A integração inicial usa checkpoints reconhecidos pelo ComfyUI. Snapshots Diffusers do catálogo `Models/Downloads/Image` não são ativados nem convertidos automaticamente.
3. Workflows FLUX, SDXL Diffusers, PixArt e outros que exigem loaders especializados ainda precisam de templates específicos e validação por modelo.
4. Nenhuma compatibilidade de ROCm/Vulkan ou execução na Radeon RX 5700 XT é presumida. O resultado depende da instalação e do backend configurado no ComfyUI.
5. A API local não substitui os controles de segurança do ComfyUI; mantenha o serviço restrito a loopback.

## Validação necessária

- CI: sintaxe do Agent/instalador e testes unitários do adaptador.
- Host Arch Linux: confirmar descoberta de checkpoint, geração real, saída PNG, memória máxima, VRAM, tempo de geração e recuperação após falha.
- Testar ao menos um checkpoint SD 1.5 e um SDXL, separadamente; não extrapolar resultados entre famílias.


## Ponte do catálogo IAlocal para o ComfyUI

O módulo `agent/image_model_bridge.py` lê somente recibos `downloaded` de `Models/Registry/Image` e confere os diretórios em `Models/Downloads/Image`. Não considera um diretório sem recibo válido como modelo instalado.

- Snapshots Diffusers com `model_index.json` são disponibilizados como diretórios na categoria `diffusers`.
- Um download com exatamente um arquivo de checkpoint reconhecido é disponibilizado na categoria `checkpoints`, preservando a extensão exigida pelo ComfyUI.
- Layouts com múltiplos componentes que não correspondem a um Diffusers reconhecido ou checkpoint monolítico permanecem listados como não suportados; não são falsamente classificados como checkpoints.
- A ativação cria symlinks em `Models/ComfyUI`; os pesos não são copiados nem movidos.
- O endpoint `GET /v1/images/library` lista os downloads reconhecidos e o estado de ativação.
- O endpoint `POST /v1/images/activate` recebe `{"model_id":"..."}`, cria o link e gera `Models/ComfyUI/extra_model_paths.yaml`.

**Configuração do ComfyUI:** a configuração gerada é um arquivo adicional. Para usá-la, inicie o ComfyUI com `--extra-model-paths-config /caminho/para/Models/ComfyUI/extra_model_paths.yaml` ou incorpore o bloco `ialocal` ao `extra_model_paths.yaml` já utilizado pela instalação. O ComfyUI precisa ser reiniciado para carregar novos diretórios. O IAlocal não altera automaticamente uma instalação externa nem reinicia processos do usuário.

O ComfyUI mantém o loader `DiffusersLoader` no código upstream, mas ele é marcado como deprecated nas versões consultadas. A disponibilidade do nó e a compatibilidade de cada snapshot devem ser verificadas na versão instalada. Esta ponte registra os caminhos; não converte pesos nem garante que todo modelo do catálogo tenha workflow compatível. FLUX e PixArt com componentes separados continuam aguardando adaptadores de workflow e classificadores específicos.

Referências upstream:
- [ComfyUI extra_model_paths.yaml.example](https://github.com/Comfy-Org/ComfyUI/blob/master/extra_model_paths.yaml.example)
- [ComfyUI nodes.py — DiffusersLoader e CheckpointLoaderSimple](https://github.com/Comfy-Org/ComfyUI/blob/master/nodes.py)
