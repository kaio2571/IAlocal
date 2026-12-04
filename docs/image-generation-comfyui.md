# Geração local de imagens via ComfyUI

> Este documento descreve especificamente o adaptador ComfyUI. O IAlocal também oferece o executor alternativo `stable-diffusion.cpp` com Vulkan; consulte [a documentação do backend Vulkan](image-generation-stable-diffusion-cpp.md).

**Estado da integração:** o adaptador, o Estúdio de imagens e o encaminhamento de pedidos do Chat usam o mesmo backend local. A validação funcional contra uma instância real do ComfyUI e a compatibilidade de GPU permanecem dependentes da máquina-alvo.

## Arquitetura

- O IAlocal Agent continua vinculado a \`127.0.0.1:47653\`.
- O adaptador conversa apenas com uma instância HTTP local do ComfyUI, por padrão em \`127.0.0.1:8188\`.
- \`IALOCAL_COMFYUI_URL\` aceita somente HTTP em \`localhost\` ou endereço IP loopback. Endpoints remotos, credenciais embutidas, caminhos, query strings e fragmentos são rejeitados.
- As requisições do adaptador ignoram variáveis de proxy e não seguem redirecionamentos HTTP.
- O adaptador usa somente a biblioteca padrão Python; ele não instala PyTorch, Diffusers nem ComfyUI no ambiente do Agent.
- O ComfyUI Runtime Manager descobre instalações locais existentes em caminhos conhecidos do workspace e do usuário. A inicialização é autorizada por ação explícita no Chat ou no Estúdio.
- Na primeira inicialização, o Agent valida o interpretador e a importação de PyTorch, cria uma unidade exclusiva `ialocal-comfyui.service` em `systemd --user`, limita o servidor a `127.0.0.1:8188`, habilita o serviço para os próximos logins e supervisiona reinicializações após falha.
- A unidade só é criada se o nome ainda não estiver ocupado por um serviço de terceiros. O IAlocal nunca substitui uma unidade não gerenciada.
- O serviço ComfyUI não recebe sandbox de GPU restritivo: PyTorch precisa acessar os dispositivos do host. O processo permanece sem privilégios elevados e escuta somente em loopback.
- O Agent não executa `pip install`, não clona o ComfyUI, não baixa PyTorch e não escolhe automaticamente uma wheel ROCm/CUDA. Se a instalação ou o PyTorch não forem encontrados, o diagnóstico informa o bloqueio sem alterar o ambiente.
- Quando modelos do catálogo são ativados, a unidade gerenciada carrega o `extra_model_paths.yaml` do IAlocal, compartilhando os pesos por symlink em vez de copiá-los.
- O Chat identifica pedidos explícitos de criação visual e os encaminha ao mesmo adaptador. Perguntas sobre a capacidade de gerar imagens e perguntas explicativas continuam no modelo conversacional.
- O seletor de modelo de conversa (Ollama) e o seletor de modelo visual (ComfyUI) são independentes. O modelo visual pode ser escolhido manualmente ou deixado em Automático.
- O modo Automático prioriza checkpoints que o ComfyUI anuncia como disponíveis. Snapshots Diffusers ativados são exibidos como experimentais porque a implementação upstream \`DiffusersLoader\` está deprecated.
- A página \`pages/image-studio.html\` continua disponível para configurações avançadas de prompt, dimensões, steps, CFG e seed.

## Fluxo no Chat

1. O usuário envia um pedido explícito como "crie a imagem de um gato".
2. O Chat consulta o seletor visual e resolve o modelo selecionado (ou escolhe automaticamente um checkpoint disponível).
3. O Agent enfileira o workflow no ComfyUI local.
4. O Chat consulta o histórico do job até a conclusão ou falha.
5. O Agent entrega a imagem por uma rota local restrita; o navegador valida o MIME e o tamanho antes de exibir o arquivo.
6. A mensagem salva uma referência ao artefato de saída para que o histórico tente recuperá-lo ao reabrir a conversa.

O fluxo inicial do Chat usa configuração conservadora de 512×512, 20 steps e CFG 7. Para resolução, seed e parâmetros avançados, use o Estúdio de imagens. Pedidos de edição de imagem (image-to-image) e pedidos com anexos visuais não são convertidos em geração texto-para-imagem nesta integração.

## API local

- \`GET /v1/images/status\` — disponibilidade do ComfyUI.
- \`GET /v1/images/models\` — checkpoints anunciados pelo próprio ComfyUI.
- \`GET /v1/images/library\` — modelos de imagem baixados e elegíveis no workspace.
- \`POST /v1/images/activate\` — ativa um modelo registrado por meio de symlink gerenciado.
- \`POST /v1/images/generate\` — enfileira um workflow limitado.
- \`GET /v1/images/history/{prompt_id}\` — estado e imagens de uma geração.
- \`GET /v1/images/view?filename=...\` — proxy restrito para imagem de saída.

Todas as rotas usam as verificações de Host, Origin e \`X-IAlocal-Client\` do Agent. As respostas de imagem são limitadas a 20 MiB e aos tipos PNG, JPEG ou WebP.

## Workflow inicial suportado

\`CheckpointLoaderSimple → CLIPTextEncode (positivo/negativo) → EmptyLatentImage → KSampler → VAEDecode → SaveImage\`.

O adaptador valida prompt, checkpoint, dimensões múltiplas de 64 (256–1536), steps (1–50), CFG (1–20), seed e nomes de arquivo. Só aceita checkpoints anunciados por \`/models/checkpoints\`. O adaptador ainda oferece a rota Diffusers legada/experimental, sujeita à presença do nó upstream correspondente.

O catálogo também contém modelos com arquiteturas e componentes que exigem workflows próprios. O fato de um modelo estar baixado não significa que o executor atual consegue carregá-lo.

## Instalação e operação do runtime

O gerenciador procura `main.py` em `$IALOCAL_AI_ROOT/Executors/ComfyUI`, `$HOME/ComfyUI`, `$HOME/comfyui`, `$XDG_DATA_HOME/ComfyUI` e `/opt/ComfyUI`. Para cada checkout, procura o Python em `.venv/bin/python`, `venv/bin/python`, `python_env/bin/python`, `python/bin/python` ou no Python disponível no PATH. A instalação precisa expor `--listen` e `--port` em `comfy/cli_args.py`; o argumento `--extra-model-paths-config` é usado quando suportado.

Depois de iniciar, o serviço fica habilitado no `default.target` da sessão systemd do usuário, portanto volta a iniciar no próximo login. Para inspecionar o serviço e seus logs:

```bash
systemctl --user status ialocal-comfyui.service
journalctl --user -u ialocal-comfyui.service -f
```

Se não houver instalação em um dos caminhos reconhecidos, instale primeiro o ComfyUI pelo procedimento oficial e mantenha o Python/PyTorch específico do backend escolhido. O gerenciador não tenta corrigir uma instalação de GPU automaticamente. Se o serviço não responder, consulte também o estado em Configuração/Estúdio de imagens.

## Segurança, privacidade e licenças

O serviço ComfyUI não é exposto pelo IAlocal. O endereço do backend permanece loopback-only; o adaptador desabilita proxies e redirecionamentos, valida referências de saída e restringe symlinks/configuração ao workspace. Prompts e imagens não são enviados a serviços externos pelo fluxo documentado do IAlocal; o backend configurado é local.

O código do projeto segue GPL-3.0. Licenças dos pesos, checkpoints, workflows de terceiros e recursos fornecidos pelo ComfyUI precisam ser verificadas individualmente. A licença do IAlocal não transfere direitos sobre esses itens.

## Validação

- Testes unitários do adaptador e do bridge: existentes na suíte Python.
- Contratos HTTP de geração: existentes na suíte do Agent.
- Detecção da intenção, seleção do modelo visual e validação de referências de saída do Chat: cobertos por \`tests/chat-image-generation.test.cjs\`.
- Sintaxe JavaScript do Chat e do helper: validada no CI.
- Execução real no ComfyUI, compatibilidade AMD/ROCm/Vulkan, consumo de VRAM/RAM e renderização no equipamento-alvo: **NOT_RUN** até validação física.

Referências upstream:
- [ComfyUI extra_model_paths.yaml.example](https://github.com/Comfy-Org/ComfyUI/blob/master/extra_model_paths.yaml.example)
- [ComfyUI nodes.py](https://github.com/Comfy-Org/ComfyUI/blob/master/nodes.py)
