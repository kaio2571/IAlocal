# Geração local de imagens via ComfyUI

**Estado nesta integração:** adaptador e interface portados para a branch de consolidação. A validação funcional contra uma instância real do ComfyUI e a compatibilidade de GPU continuam pendentes.

## Arquitetura

- O IAlocal Agent continua vinculado a `127.0.0.1:47653`.
- O adaptador conversa apenas com uma instância HTTP local do ComfyUI, por padrão em `127.0.0.1:8188`.
- `IALOCAL_COMFYUI_URL` aceita somente HTTP em `localhost` ou endereço IP loopback. Endpoints remotos, credenciais embutidas, caminhos, query strings e fragmentos são rejeitados.
- As requisições do adaptador ignoram variáveis de proxy e não seguem redirecionamentos HTTP. Isso impede que uma alteração do backend local transforme a integração em um cliente para serviços externos.
- O adaptador usa somente a biblioteca padrão Python; ele não instala PyTorch, Diffusers nem ComfyUI no ambiente do Agent.
- O fluxo opcional para snapshots Diffusers usa o nó upstream `DiffusersLoader`, marcado como deprecated na implementação atual do ComfyUI; não é a rota de compatibilidade principal. O workflow padrão e recomendado desta fase continua sendo `CheckpointLoaderSimple`.
- A interface `pages/image-studio.html` permite selecionar checkpoints listados pelo próprio ComfyUI e configurar prompt, dimensões, steps, CFG e seed.
- Os resultados passam pelo Agent; o navegador não recebe um URL arbitrário do backend.
- O bridge cria symlinks gerenciados sem copiar pesos e rejeita componentes de caminho simbólicos que escapem ou redirecionem o workspace.

## API local

- `GET /v1/images/status` — disponibilidade do ComfyUI.
- `GET /v1/images/models` — checkpoints anunciados pelo ComfyUI.
- `GET /v1/images/library` — modelos de imagem baixados e elegíveis no workspace.
- `POST /v1/images/activate` — ativa um modelo registrado por meio de symlink gerenciado.
- `POST /v1/images/generate` — enfileira um workflow limitado.
- `GET /v1/images/history/{prompt_id}` — estado e imagens de uma geração.
- `GET /v1/images/view?filename=...` — proxy restrito para imagem de saída.

Todas as rotas usam as verificações de Host, Origin e `X-IAlocal-Client` do Agent. O corpo das solicitações de geração/ativação é limitado a 8 KiB; respostas de imagem são limitadas a 20 MiB e aos tipos PNG, JPEG ou WebP.

## Workflow inicial suportado

`CheckpointLoaderSimple → CLIPTextEncode (positivo/negativo) → EmptyLatentImage → KSampler → VAEDecode → SaveImage`.

O adaptador valida prompt, checkpoint, dimensões múltiplas de 64 (256–1536), steps (1–50), CFG (1–20), seed e nomes de arquivo. Só aceita checkpoints anunciados por `/models/checkpoints`. A biblioteca de modelos é derivada de recibos de download do IAlocal. O bridge não copia pesos.

A integração não instala ou inicia ComfyUI automaticamente, não promete compatibilidade com ROCm/Vulkan, e não declara que FLUX, PixArt ou pipelines Diffusers arbitrários já possuem workflow. Modelos com componentes separados exigem adaptadores próprios.

## Segurança, privacidade e licenças

O serviço ComfyUI não é exposto pelo IAlocal. O endereço do backend permanece loopback-only; o adaptador desabilita proxies e redirecionamentos, valida referências de saída e restringe symlinks/configuração ao workspace. Conversas, prompts e imagens não são enviados para serviços externos pelo IAlocal; o backend configurado é local.

O código do projeto segue a licença GPL-3.0 do repositório. Licenças dos pesos, checkpoints, workflows de terceiros e recursos fornecidos pelo ComfyUI precisam ser verificadas individualmente. A licença do IAlocal não transfere direitos sobre esses itens.

## Validação

- Testes unitários do adaptador e do bridge: adicionados à suíte Python.
- Contratos das rotas HTTP: adicionados à suíte do Agent.
- Sintaxe de `assets/image-studio.js` e compilação dos novos módulos: adicionadas ao workflow de CI.
- Execução real no ComfyUI, compatibilidade AMD/ROCm/Vulkan, consumo de VRAM/RAM e renderização no navegador: **NOT_RUN** até validação na máquina-alvo.

Referências upstream:
- [ComfyUI extra_model_paths.yaml.example](https://github.com/Comfy-Org/ComfyUI/blob/master/extra_model_paths.yaml.example)
- [ComfyUI nodes.py](https://github.com/Comfy-Org/ComfyUI/blob/master/nodes.py)
