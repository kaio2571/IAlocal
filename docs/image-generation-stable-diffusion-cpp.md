# Geração local de imagens com stable-diffusion.cpp e Vulkan

**Estado:** integração de código em validação de CI. A compilação do executor e a geração real na GPU permanecem pendentes de validação física no computador-alvo.

## Objetivo e arquitetura

O IAlocal passa a oferecer dois executores independentes para geração local de imagens:

- **ComfyUI:** mantido como alternativa compatível com workflows e modelos já configurados.
- **stable-diffusion.cpp:** executor nativo C/C++ com backend Vulkan, sem PyTorch/ROCm no caminho de inferência.

O Agent continua escutando em \`127.0.0.1:47653\`. O servidor \`sd-server\` é supervisionado por uma unidade do usuário e escuta somente em \`127.0.0.1:1234\`. O ComfyUI permanece em \`127.0.0.1:8188\`.

O código do backend não é incorporado ao repositório do IAlocal. Após o usuário solicitar a compilação no Estúdio, o build worker baixa o repositório upstream e faz checkout do commit fixo:

\`leejet/stable-diffusion.cpp@af441531e81534272184c2bc0a984f3b66fe563e\`

Antes do CMake, o worker confirma o SHA do checkout, exige uma árvore Git limpa e inicializa os submódulos. A compilação usa \`SD_VULKAN=ON\`, \`SD_BUILD_EXAMPLES=ON\` e \`SD_SERVER_BUILD_FRONTEND=OFF\`, produzindo \`sd-server\` em \`Executors/stable-diffusion.cpp/source/build/bin/\`.

O IAlocal não executa \`sudo\`, \`pacman\`, \`pip install\`, não instala drivers, não instala PyTorch e não baixa modelos de pesos durante esse processo.

## Pré-requisitos

O Estúdio verifica:

- Git, CMake (3.16 ou superior) e compilador C++;
- \`glslc\` e \`spirv-as\`;
- headers Vulkan, loader \`libvulkan\` e \`vulkaninfo\`;
- presença de pelo menos um dispositivo Vulkan de hardware.

Dispositivos de software como llvmpipe, lavapipe e SwiftShader não são aceitos como prova de aceleração GPU.

Em Arch Linux, quando o diagnóstico indicar pacotes ausentes, ele apresenta este comando para execução manual pelo usuário:

\`\`\`bash
sudo pacman -S --needed base-devel git cmake pkgconf vulkan-headers vulkan-icd-loader shaderc spirv-headers spirv-tools vulkan-tools
\`\`\`

A instalação de pacotes não é iniciada pelo Agent. Uma instalação de driver/Mesa que não exponha a RX 5700 XT pelo Vulkan não será contornada com uma compilação CPU-only.

## Política de recursos

As unidades são separadas:

| Processo | CPU | RAM |
| --- | --- | --- |
| Build | um job CMake; prioridade reduzida com `Nice=10` | MemoryHigh 6 GiB; MemoryMax 8 GiB |
| Inferência | executada sob demanda | MemoryHigh 6 GiB; MemoryMax 8 GiB |

O servidor usa `te=cpu`, `vae=cpu` e diffusion em Vulkan, `--offload-to-cpu`, `--params-backend cpu` e um teto inicial de 6 GiB de VRAM. O VAE permanece na CPU por padrão para evitar que sua etapa de preparação exija uma grande alocação contígua na VRAM; a difusão continua acelerada pela GPU. Em equipamentos com VRAM folgada, a execução do VAE pode ser explicitamente movida para Vulkan definindo `IALOCAL_SD_CPP_VAE_BACKEND=vulkan` no ambiente do Agent antes de regenerar/reiniciar a unidade. O TTL de residência dos pesos é de 60 segundos. Esses limites são conservadores para deixar espaço ao sistema, à interface e a outros serviços locais; não são uma promessa de desempenho ou compatibilidade para todo modelo.

A compilação não é habilitada no login. Depois que o usuário inicia o build, o estado e o log ficam no workspace:

- \`AI/Agents/ialocal-agent/state/sd-cpp-runtime.json\`
- \`AI/Logs/stable-diffusion-cpp-vulkan-build.log\`

O servidor de inferência pode ser habilitado para o próximo login depois que o executável e um dispositivo Vulkan forem detectados.

## Modelos e compartilhamento

O servidor recebe três raízes de modelos:

- AI/Models/ComfyUI — raiz convencional que mantém compatibilidade com arquivos locais já presentes no workspace;
- AI/Models/StableDiffusionCpp — espaço privado opcional para modelos adicionados diretamente ao executor Vulkan;
- AI/Models/Downloads/Image — raiz da biblioteca verificada do catálogo. Para checkpoints, o Agent cria checkpoints/<model-id>.<ext> por symlink relativo ao peso original, mantendo o destino canônico dentro dessa mesma raiz. O servidor enumera o arquivo sem relaxar a validação upstream contra links que escapem do --model-dir.

Os pesos ativados pelo catálogo são compartilhados por symlink; não são duplicados para uma segunda pasta do executor. Para o índice nativo do stable-diffusion.cpp, o Agent mantém também `Models/Downloads/Image/checkpoints/` como categoria dentro da raiz `Models/Downloads/Image`; esse índice contém symlinks relativos cujos destinos permanecem dentro da própria raiz, respeitando a validação de contenção do catálogo upstream. O serviço recebe essa biblioteca como terceiro `--model-dir`, mantendo os caminhos do ComfyUI e do runtime privado separados. O ImageModelBridge classifica um pacote como checkpoint de arquivo único quando existe exatamente um `.safetensors` ou `.ckpt` diretamente na raiz do modelo. Pesos de componentes dentro de subdiretórios como `text_encoder/` e `safety_checker/` não são contados como checkpoints alternativos. Dois ou mais checkpoints na raiz continuam ambíguos e não são ativados automaticamente. O endpoint \`/sdcpp/v1/model-files\` fornece os IDs reais de arquivo ao Agent.

Na primeira integração, o catálogo expõe somente receitas que exigem um único checkpoint no slot \`model\`:

- Stable Diffusion 1.x;
- Stable Diffusion 2.x (512 e 768);
- SD Turbo, quando a receita upstream corresponder ao formato simples;
- SDXL e SDXL Turbo, quando a receita upstream corresponder ao formato simples.

Receitas que precisam de múltiplos componentes obrigatórios ou grupos \`required_any\` não são anunciadas. FLUX, Qwen Image, ControlNet, IP-Adapter, LoRA avançada e vídeo ficam fora desse primeiro fluxo; não se deve inferir compatibilidade apenas porque um peso está presente no disco.

O fluxo nativo **image-to-image** é suportado para os checkpoints SD 1.x, SD 2.x e SDXL simples publicados por esse catálogo. O Agent usa a API assíncrona nativa \`POST /sdcpp/v1/img_gen\`, enviando \`init_image\`, \`strength\`, \`width\` e \`height\`; a imagem é transmitida como data URL PNG/JPEG, validada localmente e limitada a 20 MiB. Como essa rota não infere as dimensões a partir de \`init_image\`, o Agent lê largura e altura do cabeçalho da referência validada e exige dimensões entre 256 e 1536 pixels, múltiplas de 64. Assim, a edição usa a geometria original sem redimensionamento silencioso. O ComfyUI não é necessário para editar imagens originalmente geradas pelo executor Vulkan. Essa capacidade não amplia o catálogo para arquiteturas ou workflows que não estejam anunciados.

O Chat também oferece **edição localizada por máscara** para referências originadas no executor Vulkan. O usuário pinta em azul a região que deve ser regenerada; o navegador cria um PNG monocromático com a mesma largura/altura da imagem-base e envia somente essa máscara ao Agent. O Agent valida PNG, tamanho, cabeçalho e dimensões antes de encaminhá-la como `mask_image` para `POST /sdcpp/v1/img_gen`. O upstream transforma a máscara em uma máscara de denoise: pixels brancos (valor acima de 0,5) indicam a região editável, pixels pretos preservam o restante. O modo é opcional; sem máscara, a edição continua usando image-to-image global. A máscara limita espacialmente a regeneração, mas não garante que cada objeto/personagem solicitado seja semanticamente perfeito; isso ainda depende do checkpoint e do prompt.


### Identificação segura da arquitetura dos checkpoints

O catálogo de opções Vulkan não combina cada arquivo com todas as receitas disponíveis. O Agent inspeciona a compatibilidade antes de publicar uma escolha:

- SafeTensors: lê somente o cabeçalho JSON limitado e os metadados/tamanhos dos tensores; não lê nem carrega os pesos.
- GGUF: lê somente o cabeçalho e os metadados, com limites para strings, arrays e contagens.
- .ckpt, .pt e .pth: nunca são desserializados durante a descoberta porque podem conter pickle. Só recebem uma associação quando o nome corresponde a uma identificação curada; caso contrário ficam não verificados.
- O arquivo precisa pertencer a uma raiz de modelos conhecida, ter ID/root/relative_path coerentes e resolver dentro dessa raiz depois da canonicalização.
- A família e a variante identificadas determinam a receita: SD 1.x, SD 2.x 512/768, SD Turbo, SDXL ou SDXL Turbo. A variante Turbo exige identificação explícita de Turbo; SD 2.x sem resolução-base inequívoca não recebe receita.
- FLUX/Chroma não é anunciado como checkpoint SD de arquivo único. O Chroma1-HD GGUF exige workflow e componentes próprios; o download do transformer não o torna elegível nesta receita Vulkan.
- Arquivos desconhecidos, metadados ausentes, cabeçalhos inválidos e arquiteturas não suportadas ficam em unsupported_files, com motivo legível. Nenhuma combinação presumida é enviada ao executor.

A resposta local /v1/images/sd-cpp/models publica compatibility_schema_version: 1 e uma lista explícita choices. O Chat e o Estúdio consomem somente essas escolhas, revalidam recipe/family/variant no navegador e mantêm a validação final do Agent antes de enfileirar a geração. Agentes antigos sem esse contrato não geram opções Vulkan na interface.

A identificação de cabeçalho é uma verificação de compatibilidade estrutural, não prova que o modelo carregue ou produza uma imagem na GPU. A execução física continua sujeita aos gates pendentes no equipamento.

## API local e fluxo de geração

O Chat e o Estúdio reutilizam as rotas de saída já existentes:

- \`GET /v1/images/sd-cpp/runtime\` — pré-requisitos, GPU, build e unidade;
- \`GET /v1/images/sd-cpp/models\` — receitas e checkpoints elegíveis;
- \`POST /v1/images/sd-cpp/build\` — compila a revisão upstream fixada sob demanda;
- \`POST /v1/images/sd-cpp/start|stop|restart\` — controla somente a unidade gerenciada;
- \`POST /v1/images/generate\` com \`backend: "stable-diffusion.cpp"\` — envia geração texto-para-imagem ou image-to-image nativa assíncrona quando há \`source_image\`;
- \`GET /v1/images/history/{prompt_id}\` — acompanha o job;
- \`GET /v1/images/view\` — entrega o PNG salvo no workspace.

O adaptador envia \`POST /sdcpp/v1/img_gen\`, selecionando receita e IDs de componentes na requisição. Jobs usam IDs validados e a API nativa assíncrona de \`stable-diffusion.cpp\`. As imagens base64 são validadas como PNG, limitadas a 20 MiB e persistidas com permissões privadas antes da entrega ao navegador.

Para editar uma imagem, a rota recebe somente a referência local do artefato e a intensidade \`edit_strength\` (0,15–0,75). O Agent valida a referência e lê os bytes no executor de origem; quando a origem é ComfyUI, usa sua rota local de visualização, e quando é Vulkan, lê o arquivo privado em \`Agents/ialocal-agent/state/image-generation/sd-cpp\`. O adaptador encaminha esses bytes em \`init_image\` e traduz \`edit_strength\` para \`strength\`. Não envia caminhos do host ao upstream, não incorpora base64 vindo diretamente do navegador e não força uma instalação de ComfyUI.

O identificador de job do executor é prefixado com \`sdcpp_\` para não conflitar com IDs do ComfyUI. O histórico de conversas usa a mesma estrutura de referência de imagem e o mesmo endpoint local de visualização.

## Segurança e ciclo de vida

`WorkingDirectory=` das unidades geradas é escrito como caminho absoluto sem aspas. O parser `config_parse_path()` do systemd não remove aspas desse campo; elas passam a fazer parte do caminho e provocam `WorkingDirectory= path is not absolute`. Caminhos com espaços permanecem literais no valor da diretiva.

O build não exige delegação do controlador `cpu` no `systemd --user`: compila com um único job e usa `Nice=10` para reduzir a prioridade. Isso evita que uma configuração opcional de delegação de CPU impeça o início do serviço. Os limites `MemoryHigh`/`MemoryMax` permanecem ativos no cgroup de usuário.

As unidades `ialocal-sd-cpp.service` e `ialocal-sd-cpp-build.service` são unidades `systemd --user`. Por isso, não configuram `ProtectControlGroups=`, diretiva não suportada por gerenciadores por usuário. As demais restrições e limites de recursos são mantidos; falhas ao enfileirar o build preservam o diagnóstico de `systemctl` no estado local e no Estúdio.

- Os dois servidores ficam restritos ao loopback.
- O adaptador não usa proxy HTTP nem segue redirecionamentos.
- O build valida commit, origem Git e árvore limpa antes de compilar.
- Build e inferência usam unidades systemd separadas.
- A seleção de dispositivo do sd-server --list-devices também rejeita llvmpipe, lavapipe, SwiftShader e descrições de rasterização por software; quando há vários dispositivos, escolhe o primeiro dispositivo Vulkan que não corresponda a esses fallbacks.
- Um servidor que já responde em 127.0.0.1:1234 mas não está ativo sob a unidade gerenciada pelo IAlocal é tratado como externo: não é adotado, reiniciado, habilitado no login nem duplicado por uma segunda unidade. A ação de autostart só aparece para uma unidade IAlocal que já esteja ativa.
- Unidades com o mesmo nome que não tenham o marcador do IAlocal nunca são sobrescritas ou removidas.
- Diretórios de executores, estado, saída e unidades são verificados contra symlinks nos seus componentes de caminho.
- \`uninstall.sh\` para e remove somente unidades identificadas pelos marcadores do IAlocal; não apaga modelos, pesos, cache ou o checkout do executor.

A UI apresenta os dois backends em grupos separados. A escolha de modelo visual é independente do modelo conversacional do Ollama.

## Licenças

- O código do IAlocal permanece sob GPL-3.0, conforme a licença do repositório.
- O upstream \`stable-diffusion.cpp\` no commit fixado declara licença MIT; seu aviso de copyright e licença devem ser mantidos junto ao checkout.
- A licença do runtime não concede direitos sobre checkpoints, LoRAs, VAE, datasets ou outros pesos. Verifique as condições de cada modelo separadamente.

## Validação

### Automatizada

A suíte específica cobre descoberta de dependências e dispositivo Vulkan, rejeição de Vulkan por software, catálogo de receitas, validação de parâmetros, payload nativo, polling de jobs, validação/persistência PNG, permissões de arquivos, limites de recursos, unidades de terceiros e caminhos com symlinks. Também cobre a codificação de \`init_image\`, a extração e validação das dimensões do cabeçalho PNG/JPEG, o envio explícito de largura/altura, a intensidade, as máscaras PNG com dimensões correspondentes e a recuperação de referências entre os dois executores.

O teste Chromium simula os contratos HTTP do ComfyUI e do backend Vulkan, confirma a seleção dos dois e percorre a entrega de imagem pelo Agent. Isso valida a integração do navegador com contratos simulados; não substitui a execução do binário real.

### Pendente no equipamento

Até a validação física, estes itens permanecem **NOT_RUN**:

- instalar manualmente eventuais dependências do sistema;
- compilar o commit upstream fixado no Arch Linux;
- confirmar que \`sd-server --list-devices\` anuncia a RX 5700 XT/RADV;
- iniciar a unidade do usuário e confirmar que o servidor só escuta em loopback;
- gerar uma imagem de teste com um checkpoint real;
- medir VRAM, RAM, temperatura, energia e tempo de geração;
- verificar estabilidade com o Ollama e outros processos locais ativos.

Não declarar suporte efetivo da RX 5700 XT, desempenho ou qualidade de imagem antes desses testes.

## Referências upstream fixadas

- [stable-diffusion.cpp — commit af441531](https://github.com/leejet/stable-diffusion.cpp/tree/af441531e81534272184c2bc0a984f3b66fe563e)
- [Server API — commit af441531](https://github.com/leejet/stable-diffusion.cpp/blob/af441531e81534272184c2bc0a984f3b66fe563e/examples/server/api.md)
- [Server CMake — commit af441531](https://github.com/leejet/stable-diffusion.cpp/blob/af441531e81534272184c2bc0a984f3b66fe563e/examples/server/CMakeLists.txt)
- [Upstream LICENSE — MIT](https://github.com/leejet/stable-diffusion.cpp/blob/af441531e81534272184c2bc0a984f3b66fe563e/LICENSE)

## Correção do controle de ciclo de vida — Agent 0.29.3

As sete operações de controle do ComfyUI e do stable-diffusion.cpp possuem entradas explícitas na política de POST do Agent. A autorização é feita por correspondência exata de rota; endpoints desconhecidos, extensões por prefixo e caminhos adicionais continuam rejeitados. As verificações de Host, Origin e cabeçalho do cliente local permanecem obrigatórias.

A regressão é coberta por testes unitários que verificam as sete rotas permitidas, a rejeição de caminhos não reconhecidos e a preservação dos padrões limitados de upload de anexos. Essa correção valida a autorização e o roteamento HTTP; não substitui o build upstream, o teste de inicialização nem a geração física na GPU.

## Persistência das configurações de geração

As configurações do gerador visual são armazenadas pelo IAlocal Agent em:

`AI/Agents/ialocal-agent/config/preferences.json`

O arquivo fica fora da pasta `app/` substituída pelo instalador durante atualizações. O instalador troca o pacote em `AI/Agents/ialocal-agent/app` por uma nova release e preserva `config/`, `state/` e `logs/`. Assim, a seleção de modelo do Chat e do Estúdio, intensidade de edição, prompt e prompt negativo, largura, altura, steps, CFG e seed permanecem no workspace local.

O schema 2 migra os arquivos de preferências schema 1 sem descartar as configurações existentes. A escrita continua atômica, com diretório `0700`, arquivo `0600` e atualização parcial dos campos, evitando que uma alteração isolada apague as demais preferências. A interface mantém uma cópia pendente no navegador apenas como fallback quando o Agent estiver indisponível; ela é sincronizada quando a conexão retorna.
