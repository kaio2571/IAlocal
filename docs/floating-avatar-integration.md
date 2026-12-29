# Avatar facial compacto — IAlocal

## Objetivo

Substituir a integração anterior baseada em iframe pelo renderizador WebGL do rosto MetaHuman V9. Somente a cabeça, os dois olhos, os dentes, os materiais faciais e os Morph Targets são extraídos do FBX incorporado.

## Extração e armazenamento

- O usuário importa o HTML V9 ou um GLB facial preconvertido em Configurações → Avatar facial. A importação de GLB evita repetir a extração do FBX de 37 MB.
- O processo lê apenas o bloco fbx-payload e os mapas faciais incorporados. Não executa scripts do HTML importado.
- Depois do FBXLoader, as malhas expandidas por canto de triângulo são reindexadas comparando posição, normal, UVs e todos os deltas Morph Target. Costuras UV e vértices com deformações diferentes não são fundidos; grupos de materiais permanecem válidos. No FBX V9, a cabeça tem 48.004 triângulos e 51 Morph Targets; a expansão intermediária para 144.012 cantos consumiria cerca de 84,05 MiB somente em deltas de posição float32. A reindexação evita essa expansão no GLB final.
- O extrator mantém as malhas head_lod0_ORIGINAL, eyeLeft_ORIGINAL, eyeRight_ORIGINAL e teeth_ORIGINAL, além dos ancestrais estruturais indispensáveis.
- Os mapas de pele, íris, dentes e tecido oral são convertidos em texturas compatíveis com o GLB.
- O ativo facial pode ser extraído do HTML com topologia indexada (evitando a expansão de Morph Targets sobre cada canto de triângulo) e exportado como GLB ou importado diretamente como GLB preconvertido; em ambos os casos, o armazenamento valida o contêiner e salva o ativo no IndexedDB local. Antes de descartar a chave legada `metahuman-v9`, o armazenamento valida o cabeçalho GLB 2.0, os chunks JSON/BIN, a presença das quatro malhas faciais e de Morph Targets. Uma migração inválida ou interrompida preserva o HTML original para nova tentativa.
- O Chat carrega somente o GLB compacto, nunca o laboratório ou os painéis de edição do HTML V9.

## Renderização e interação

- Canvas WebGL com fundo alfa, iluminação facial e orçamento de renderização ajustável.
- No painel lateral do Chat, o canvas permanece desfocado e coberto por um estado de carregamento até o OpenANI entregar uma amostra com pelo menos uma rotação humanoide efetivamente aplicada pelo renderizador. A confirmação do endpoint `/start` isoladamente não libera a imagem. Se o fluxo falhar antes da primeira pose corporal válida, o painel exibe um estado de erro e mantém a pose de referência oculta; após uma falha posterior, conserva a última pose corporal válida em vez de retornar à T-pose.
- O enquadramento VRM usa a posição horizontal do osso humanoide `hips` como ponto de foco da câmera. Isso impede que acessórios ou malhas deslocadas alterem o centro visual do corpo. Modelos GLB sem rig VRM continuam usando o centro de seus limites geométricos.
- O renderizador usa Three.js 0.180.0 (MIT), com versão fixa no import map do Chat e das Configurações. O navegador baixa apenas os módulos estáticos da biblioteca; o HTML/FBX importado e o GLB permanecem no dispositivo e não são enviados ao CDN. A primeira carga dos módulos requer conectividade com o CDN.
- O avatar usa uma posição flutuante calculada dentro da coluna do Chat e evita cabeçalho, barra de estado, toolbar, compositor, rodapé e informações de execução. A posição é recalculada em resize/scroll; se não houver canto totalmente livre, o algoritmo minimiza a sobreposição ponderada, dando prioridade ao compositor.
- O acompanhamento do cursor é opcional e inicia desligado. Mesmo quando ativado, é suspenso sobre campos/botões e durante análise, geração ou fala, evitando que o avatar cubra o local de digitação.
- Durante `thinking`, `generating` ou fala, o olhar fica alinhado ao eixo frontal da câmera, simulando contato visual com o usuário. Fora desses estados, o olhar pode acompanhar o cursor quando a opção está ativa; foco em controles ou opção desativada mantém o olhar neutro.
- Configurações persistentes: ativação, acompanhamento do cursor, escala, sensibilidade do olhar, ganho da mandíbula e limite de FPS.
- O preview 3D maior e a galeria de estágios ficam em Configurações. A galeria oferece nove estados faciais e onze combinações com fala, derivados de `AVATAR_PREVIEW_STAGES` e compostos por `composeAvatarFacePose`, o mesmo núcleo usado no Chat. Os botões permanecem desabilitados sem um GLB válido. A simulação de fala usa um envelope visual sintético; não reproduz áudio nem ativa microfone.
- A prévia usa diretamente `FACE_STATE_POSES`, valida cada resultado com `inspectAvatarFacePose` e aplica apenas Morph Targets presentes no GLB carregado. A expressão de surpresa não injeta `jawOpen` artificialmente.
- Ao reabrir a tela, a contagem de malhas e Morph Targets é lida do GLB efetivamente carregado; falhas deixam o ativo preservado e exibem estado de recuperação.

## Voz e Agent

- O TTS atual (Piper/Kokoro) continua sendo o único produtor de áudio.
- O pipeline de fala já recebe amostras PCM float32. A sessão calcula envelopes RMS em janelas de 20 ms e informa o instante de reprodução previsto ao avatar.
- O renderizador usa esse envelope para modular jawOpen e mouthFunnel. Nenhum microfone é ativado, nenhum áudio é transmitido e não há inferência adicional por quadro.
- O envelope de amplitude não equivale a sincronização fonética por visemas. Para articulação fonética precisa, o TTS precisaria fornecer alinhamento de fonemas ou visemas com timestamps.
- O avatar acompanha os estados reais do stream do Agent (thinking, delta, metrics e error).
- Com a opção "Permitir seleção de expressões pelo Agent" ativada, o Chat envia somente `avatar_control=true`; não envia nomes de Morph Targets nem aceita pesos faciais do Agent.
- Depois de cada resposta textual, o Agent faz uma classificação local, com JSON Schema restrito a seis modos já definidos no preview: `neutral`, `joy`, `curiosity`, `surprise`, `sadness` e `anger`. O único evento permitido é `avatar_expression`, contendo o identificador do modo. Valores inválidos ou falhas retornam a `neutral`.
- O Chat resolve a combinação do modo selecionado com os estados reais de análise, geração, preparação e fala para um dos 20 estágios de `AVATAR_PREVIEW_STAGES`. A pose facial vem exclusivamente de `FACE_STATE_POSES`; portanto, o Agent seleciona um preset, mas nunca gera feições, pesos ou combinações livres. Estados de análise/geração/erro têm precedência operacional; durante a fala, o modo selecionado usa o estágio correspondente, como `joy_speaking`.
- A seleção usa uma única chamada local por resposta, com temperatura zero, orçamento de 24 tokens e timeout de 8 segundos; não existe inferência facial por quadro. O classificador recebe somente o texto da resposta do assistente, não o texto privado do usuário. Respostas técnicas ou ambíguas ficam em `neutral`. Falhas de classificação não alteram a resposta principal.
- Mandíbula e funil continuam exclusivamente sob controle do envelope RMS PCM do TTS; o olhar permanece sob o resolvedor de atenção/cursor. A articulação não é gerada pelo Agent e não pode ser sobrescrita por sua seleção de expressão.

## Segurança e privacidade

- O HTML importado é tratado como dados: somente o FBX Base64 e mapas de imagem declarados são extraídos.
- Não há iframe, execução dos scripts do laboratório, acesso à câmera ou captura do microfone.
- O arquivo-fonte não é enviado ao Agent, GitHub ou serviço externo.
- O GLB e as preferências são armazenados no IndexedDB deste navegador. O GLB preconvertido não precisa ser enviado ao Agent nem ao GitHub.
- Se existir um HTML MetaHuman salvo pela versão antiga sob a chave metahuman-v9, o primeiro acesso tenta extrair e gravar GLB + metadados antes de excluir a chave antiga. Se a extração falhar, o Blob original permanece intacto para nova tentativa.

## Validação

CI:
- node --check assets/avatar/avatar-geometry-optimizer.mjs
- node tests/avatar-geometry-optimizer.test.cjs
- node --check assets/avatar/avatar-store.mjs
- node --check assets/avatar/avatar-extractor.mjs
- node --check assets/avatar/avatar-renderer.mjs
- node --check assets/avatar/avatar-settings.mjs
- node --check assets/avatar/avatar-chat.mjs
- node tests/avatar-integration.test.cjs
- node tests/avatar-storage.test.cjs
- node tests/live-speech.test.cjs

A validação do HTML/FBX original e dos contratos estáticos é coberta pelos testes do repositório. Continuam como gate físico no Zyphon: fidelidade visual dos materiais no GLB real, estabilidade de WebGL, enquadramento desktop/mobile, carga de GPU/CPU e sincronismo perceptual durante a reprodução Piper/Kokoro.

## Licença

Código de integração distribuído sob GPL-2.0-only, conforme a licença raiz do projeto. A licença do projeto não concede licença adicional sobre marcas, modelos, checkpoints ou ativos de terceiros.


### glTF mesh identity and persistence

- O validador aceita os dois layouts válidos usados na integração: nome diretamente em `meshes[].name` (GLBs pré-convertidos) ou nome do objeto em `nodes[].name` referenciando `nodes[].mesh` (formato emitido pelo Three.js GLTFExporter).
- Os quatro nomes faciais devem resolver para quatro índices de mesh distintos, cada um contendo primitivas e Morph Targets. Isso evita rejeitar GLBs corretos por exigir o nome no objeto glTF errado.
- `tests/avatar-storage.test.cjs` cobre explicitamente o formato do Three.js, nomes ausentes, referências duplicadas e o GLB pré-convertido.


### Normalização da fala e coordenação do estado facial

- A fala automática segmenta a resposta e remove emojis por grafema antes de solicitar TTS. A remoção cobre pictogramas, modificadores de tom de pele, sequências ZWJ (famílias/profissões), bandeiras e keycaps. O texto visível no Chat permanece inalterado.
- O endpoint local `/v1/speech` repete a normalização antes de encaminhar texto ao Piper/Kokoro, cobrindo chamadas diretas e fallback. Conteúdo que consistir apenas em emojis é recusado como texto não narrável.
- A expressão do Agent é uma camada independente. Mandíbula/funil são reservados ao envelope de áudio PCM; olhar continua reservado ao cursor. Uma pose do Agent não pode sobrescrever esses controles.
- A ordem de composição é única: estado de geração → expressão autorizada do Agent → mandíbula/funil derivados do envelope RMS → direção do olhar. `sanitizeAgentFacePose` remove canais reservados antes da composição; `composeAvatarFacePose` filtra Morph Targets indisponíveis e limita valores a 0–1; `inspectAvatarFacePose` verifica o resultado antes da aplicação.
- O Chat e o preview carregam o mesmo GLB de `AvatarStore.getModel()`, instanciam a mesma classe `AvatarRenderer` e usam a mesma função `composeAvatarFacePose`. O Chat entrega ao compositor todo o conjunto `renderer.availableMorphChannels`; o limite de 128 canais é aplicado somente ao pedido de controle do Agent, não à renderização local.
- O preview usa `resolveAvatarGazeTarget`, assim como o Chat: cursor só influencia o olhar quando a opção está ativa e a interação não está sobre controles; durante análise, geração, preparação e fala o olhar permanece frontal. Ambos aplicam `settings.scale` ao zoom da câmera.
- A simulação da galeria é sintética, não áudio real: os níveis são valores de teste, mas usam a mesma cadência de quadros de aproximadamente 20 ms do envelope RMS PCM real e passam pelo mesmo compositor e ganho oral. Portanto valida o contrato de articulação, não a precisão temporal de uma voz específica.
- A sessão de fala publica `ready`, `first_audio`, `draining`, `complete`, `cancelled` e `error`. O avatar mantém o estado durante a drenagem do áudio e limpa envelopes ao concluir, cancelar ou falhar. `thinking_and_speaking` é distinto de `generating_and_speaking`.
- Estados coordenados: `thinking`, `generating`, `preparing_speech`, `speaking`, `generating_and_speaking`, `error` e `idle`. Durante os estados ativos, a camada de olhar é independente da expressão e mantém os olhos voltados à câmera. A fala só entra em `speaking` após o primeiro chunk de áudio ser efetivamente agendado; a geração textual pode continuar em paralelo.
- O renderizador expõe diagnósticos dos canais Morph Target carregados, canais solicitados, alvos desconhecidos, influências não finitas/fora de intervalo, canais ativos e divergência entre a pose solicitada e a influência efetivamente aplicada. O avatar verifica esse estado a cada 500 ms enquanto está visível; divergência transitória é indicada como `settling`, não como falha, e o evento local `ialocal-avatar-state` publica o diagnóstico.
- A sincronização oral é dirigida por RMS de PCM para chunks programados, tanto no TTS simultâneo como no botão de reprodução manual/fallback. Isso não é sincronização fonética por visemas.
- Testes: `node tests/avatar-state.test.cjs`, `node tests/live-speech.test.cjs`, `node tests/avatar-integration.test.cjs` e a suíte Python do Agent (3.10/3.12). Os testes cobrem as 20 prévias, combinações de emoção + fala, propriedade dos canais de mandíbula/funil e transição `draining`.

## Importação de avatares VRM 0.0 e 1.0

- A Configuração aceita `.vrm` (VRM 0.0 e 1.0), GLB facial compatível e o HTML MetaHuman V9 legado. O limite de armazenamento de um ativo é 80 MiB.
- `avatar-store.mjs` valida o contêiner GLB 2.0, o chunk BIN interno, o esqueleto humanoide (hips/spine/head), os índices de nós e pelo menos um bind de expressão ligado a um Morph Target válido. A validação não executa scripts nem busca recursos remotos contidos no arquivo.
- A inspeção persiste o formato, título, autor, URL de licença declarada, número de ossos humanoides, malhas, juntas, expressões, Morph Targets e tamanho. O ativo binário original é mantido sem conversão no IndexedDB local.
- `avatar-renderer.mjs` registra `VRMLoaderPlugin` de `@pixiv/three-vrm` 3.5.0 sobre Three.js 0.180.0. O plugin suporta VRM 0.0 e VRM 1.0; o loop chama `vrm.update(delta)` para humanoide, olhar, expressões, constraints, materiais e Spring Bones suportados pelo arquivo.
- O renderizador mantém a interface semântica existente do IAlocal. Estados `joy`, `anger`, `sadness`, `surprise` e fala são traduzidos para expressões VRM disponíveis (`happy`, `angry`, `sad`, `surprised`, `relaxed`, `aa`, `ou`). Expressões que o avatar não possui são ignoradas; nenhum canal facial arbitrário do Agent é executado.
- O olhar usa o recurso VRM `lookAt` quando presente. A piscada automática é executada apenas quando há expressão `blink`. O áudio usa envelope RMS para abertura oral; não equivale a sincronização fonética/visemas.
- O arquivo fornecido `AvatarSample_C.vrm` foi inspecionado como VRM 0.0: 20.015.220 bytes, 3 malhas, 3 skins, 54 ossos humanoides mapeados, 14 grupos de blend shape, 228 alvos morph, 13 texturas e nenhuma animação glTF incorporada. O modelo declara dados VRM 0.0 de `secondaryAnimation` (incluindo grupos de cabelo) e metadados de primeira pessoa/olhar. A movimentação de cabelo depende da importação bem-sucedida desses dados pelo Spring Bone runtime; não existem clipes de locomoção incluídos no arquivo.
- O arquivo declara autor `VRoid Project` e uma licença `Other`. Os metadados incorporados autorizam redistribuição e uso comercial corporativo, indicam crédito desnecessário e apontam para as condições específicas do VRoid Hub: `https://hub.vroid.com/license?allowed_to_use_user=everyone&characterization_allowed_user=everyone&corporate_commercial_use=allow&credit=unnecessary&modification=allow&personal_commercial_use=profit&redistribution=allow&sexual_expression=allow&version=1&violent_expression=allow`. Esta é uma inspeção histórica do modelo de amostra, não a identificação do avatar predefinido atual. Preserve os arquivos originais e seus metadados ao redistribuí-los.
- A tela de Configuração permite exportar o ativo armazenado como backup original `.vrm`/`.glb`. A restauração é feita pelo mesmo fluxo de importação. Isso evita depender exclusivamente do IndexedDB associado ao perfil do navegador.
- O runtime VRM é carregado de um CDN estático com versões fixas; o arquivo de avatar e os dados de conversa permanecem no dispositivo. A primeira carga do módulo VRM requer conectividade com esse CDN.

### Avatar padrão e precedência do armazenamento

- `assets/avatar/avatars/Seed-san.vrm` é o avatar predefinido atual (VRM 1.0, 10.917.800 bytes conforme o teste de armazenamento). Consulte [origem e licença](../assets/avatar/avatars/README.md).
- `AvatarStore.getModel()` prioriza um avatar importado pelo usuário. Quando não há uma escolha personalizada, carrega o VRM empacotado, valida o contêiner e o salva em uma chave própria do IndexedDB. Essa cópia local evita baixar novamente o ativo a cada inicialização. As chaves do cache identificam Seed-san, portanto um VRM válido armazenado como padrão em uma revisão anterior não o substitui silenciosamente. As chaves de importação do usuário permanecem intactas.
- Importar outro avatar substitui somente a escolha personalizada. A ação de remover o avatar personalizado restaura o predefinido; o arquivo distribuído no repositório nunca é apagado pelo armazenamento local.
- A prévia de Configurações e o modo facial do Chat usam o mesmo `AvatarStore`, portanto recebem a mesma seleção e a mesma precedência.

## Movimento corporal OpenANI-1

- O IAlocal não distribui nem oferece clipes corporais VRMA. O movimento do corpo é gerado em tempo real pelo OpenANI-1; expressões faciais, olhar e sincronização labial continuam sob controle do compositor facial independente.
- O OpenANI-1 produz fluxo de rotações humanoides contínuas (meta de 30 FPS) condicionado ao PCM do TTS, estado da conversa, estilo de movimento e gestos comandados. Quando o checkpoint facial está disponível, o produtor também emite 52 canais ARKit.
- O runtime IAlocal procura `openani_producer.py` e `rig.py` em `$AI_ROOT/Environments/Avatar/OpenANI/OpenANImates/models/openani-1` ou `~/AI-Experiments/OpenANImates/models/openani-1`. O Python gerenciado é procurado em `$AI_ROOT/Environments/Avatar/OpenANI/venv/bin/python` ou `~/.venvs/openani1/bin/python`. `IALOCAL_OPENANI_CODE_ROOT` e `IALOCAL_OPENANI_PYTHON` permitem caminhos explícitos. O projeto não instala automaticamente o código upstream nem o ambiente Python; eles precisam existir nesses locais.
- O runtime inicia o produtor com `--leash 0.45` em vez do padrão upstream `0.03`, reforçando o retorno progressivo à pose relaxada entre janelas sem fala/gesto. Durante fala/gestos, o próprio produtor reduz esse efeito para 20% do valor configurado. A referência T-pose do VRM não é alterada.
- O endpoint local `GET /v1/avatar/openani/status` inclui `rig_diagnostics`: valida estaticamente o mapa de 61 articulações, a lateralidade de ombros/braços/mãos, a conversão de quaterniões Unity→mundo destro, a base de VRM 0.x, a referência ereta e a calibração para T-pose. Retorna SHA-256 do `rig.py` efetivamente localizado pelo runtime. `contract_verified` confirma apenas o contrato do código-fonte; não substitui teste de movimento real no avatar. Arquivos externos modificados continuam sendo responsabilidade da instalação local.
- O produtor seleciona dispositivo automaticamente com `torch.cuda.is_available()`: usa CUDA/ROCm se o PyTorch local reconhecer o acelerador; caso contrário, CPU. A seleção automática é uma política, não uma garantia de aceleração efetiva.
- Quando ausentes, os pesos são baixados pelo produtor de `OPENANI_HF_REPO` (padrão `howdeploy/OpenANI-1`). O primeiro início pode exigir conectividade e baixar checkpoints. Se o runtime não estiver instalado ou não entregar a primeira pose válida, a interface mostra o erro e mantém o canvas oculto. Se perder o stream após uma pose válida, preserva o último corpo válido e libera as expressões faciais do produtor para a composição local.
- As permissões de expressão facial (`aiControl`) e gesto corporal (`gestureControl`) são independentes. O detector de gesto lê somente o texto da última mensagem do usuário; uma saudação genérica do assistente não dispara `wave`. Gestos são acionados por saudação/despedida ou pedido explícito, passam por uma lista permitida e respeitam a capacidade anunciada pelo checkpoint; não aceitam rotações nem poses livres.
- Gestos automáticos permitidos: `wave`, `wave-high`, `wave-left`, `wave-both`, `heart`, `heart-cheek` e `heart-send`. `hem` fica fora da seleção automática porque depende do perfil de roupa. O coordenador limita duração, buffer durante inicialização e cooldown.
- As emoções canônicas `joy`, `curiosity`, `surprise`, `sadness` e `anger` são convertidas em reações e estilos `lively`, `weight-shift` ou `calm`. Ollama usa JSON Schema restrito; llama.cpp e RustingStrata usam detecção textual conservadora sem inferência auxiliar.

## Requisitos de integração VRM

- Import map: `@pixiv/three-vrm` 3.5.0, Three.js 0.180.0 e addons da mesma versão.
- `VRMLoaderPlugin` registrado no `GLTFLoader`; `gltf.userData.vrm` é a instância usada para renderização.
- Os canais semânticos do compositor facial são adaptados às expressões VRM, sem substituir os contratos existentes de TTS, estados do Agent, histórico ou conversa.
- CI cobre os schemas VRM 0.0/1.0, expressões com binds inválidos, rig humanoide incompleto, renderer e backup. O gate físico no Zyphon continua necessário para confirmar materiais, enquadramento, olhar, qualidade do Spring Bone, consumo de VRAM e sincronização durante fala real.

## Manutenção operacional e diagnóstico

### Responsabilidades por módulo

| Módulo | Responsabilidade |
|---|---|
| [avatar-store.mjs](../assets/avatar/avatar-store.mjs) | Validação de contêiner, IndexedDB, precedência de importação, backup e cache do padrão |
| [avatar-extractor.mjs](../assets/avatar/avatar-extractor.mjs) / [avatar-geometry-optimizer.mjs](../assets/avatar/avatar-geometry-optimizer.mjs) | Conversão do HTML/FBX legado em GLB facial e indexação preservando Morph Targets |
| [avatar-settings.mjs](../assets/avatar/avatar-settings.mjs) | Importação, prévia e preferências locais |
| [avatar-state.mjs](../assets/avatar/avatar-state.mjs) | Composição de expressões, olhar, estados de conversa e envelope oral |
| [avatar-renderer.mjs](../assets/avatar/avatar-renderer.mjs) | Three.js, VRM, câmera, WebGL, Morph Targets e aplicação de quaterniões |
| [avatar-live-motion.mjs](../assets/avatar/avatar-live-motion.mjs) | Normalização das rotações e tradução ARKit → expressões VRM |
| [avatar-chat.mjs](../assets/avatar/avatar-chat.mjs) | Painel não modal, integração com Chat/TTS, propriedade do ciclo de abertura/fechamento |
| [avatar-session.mjs](../assets/avatar/avatar-session.mjs) | Coordenador de sessão, relógio, fila de áudio, gestos, NDJSON e deadlines |
| [live-speech.js](../assets/live-speech.js) | TTS em streaming e envelope PCM/RMS |
| [openani_runtime.py](../agent/openani_runtime.py) | Runtime local, inspeção de rig, subprocesso, estado, amostras e encerramento |

### Contrato do ciclo de vida

1. Abrir o painel: carregar o VRM selecionado e manter o canvas oculto até a primeira rotação humanoide válida aplicada pelo renderer.
2. Coordenador: status (5 s), upload de VRM (30 s), handshake start (240 s), envio do estado inicial (5 s), conexão NDJSON. O timeout HTTP do start não equivale ao timeout de primeira pose; o watchdog de 30 s começa antes de solicitar o stream. A partir da primeira pose aceita, a ausência de uma nova pose válida por 8 s encerra a sessão.
3. Cada abertura recebe uma geração lógica. Fechar invalida imediatamente a geração, cancela a espera da pose, oculta o painel e interrompe o coordenador. A próxima abertura aguarda a conclusão do startup/stop anterior, pois o Agent possui um produtor compartilhado. Estado e callbacks de geração antiga não podem modificar a nova UI. O Chat permanece utilizável enquanto aguarda.
4. Fechar durante status/upload evita prosseguir para o start. Se o start já tiver sido enviado, a resposta com o ID é necessária para solicitar stop; não iniciar outro produtor antes de concluir a transição. Se o estado inicial terminar após o fechamento, não abrir stream. Stop mantém a mesma limpeza em andamento para não emitir pedidos duplicados.
5. Uma amostra face-only ou com rotações inválidas não satisfaz readiness ou renova o watchdog; mantém a última pose corporal válida. Em perda de stream após readiness, descartar apenas os pesos faciais do produtor para não congelar mandíbula/piscada. O fallback de voz local continua pelo RMS enquanto o corpo mantém a última pose. Limpeza explícita do painel ainda reseta o rig.
6. O cache do ativo padrão usa identidade específica de Seed-san; importações, preferências e backups não são migrados nem excluídos. O cache anterior fica intacto, mas não é selecionado como padrão atual.

### Rotas locais do OpenANI

Base: `http://127.0.0.1:47653/v1/avatar/openani`, cliente web envia `X-IAlocal-Client: web-v1`.

| Rota | Finalidade |
|---|---|
| GET /status | Disponibilidade, diagnóstico de rig e evidência de dispositivo |
| POST /avatar | Upload binário do VRM local, com validação |
| POST /start | Inicializa produtor, retorna session_id e capacidades |
| POST /state | Estado semântico e tempo relativo em ms |
| GET /stream | NDJSON de poses por session_id |
| POST /speech | PCM16 e parâmetros temporais via query |
| POST /gesture | Gesto permitido, duração e tempo inicial |
| POST /stop | Encerramento da sessão identificada |

O coordenador não troca o modelo, os checkpoints ou a seleção de dispositivo. O encerramento HTTP é best-effort; se a rede falhar antes de o cliente receber o ID ou confirmar stop, o watchdog de ociosidade do Agent é a recuperação de última instância. A serialização vale para o painel de Chat atual, não é um mecanismo de exclusividade entre abas distintas.

### Regressões e evidências

- `tests/avatar-session.test.cjs`: cancelamento durante status, upload, start e estado; deadline antes dos headers; descarte de resposta tardia; reabertura aguardando teardown e isolamento de callbacks de uma geração anterior.
- `tests/avatar-live-motion.test.cjs`: métodos reais do renderer com humanoide simulado, quadro inválido preserva corpo, separação de limpeza facial, reset explícito.
- `tests/avatar-storage.test.cjs`: cache de VRM padrão anterior não mascara Seed-san, precedência de importação e restauração do padrão.
- Verificação local: oito suítes JavaScript (motion, session, state, geometry, integration, openani-only, chat-avatar-mode e live-speech), além de 14 testes Python de OpenANI Runtime. O teste de armazenamento com o binário real Seed-san e os testes de navegador são gates do CI; não foram executados no checkout parcial local.

### Gate físico no Zyphon

Para homologação, repetir abrir → fechar → reabrir durante inicialização, fala e perda de conexão; verificar o estado no painel e ausência de T-pose visível. Validar avatar padrão e VRM importado, backup/restauração, gestos e sincronização perceptual de TTS; medir GPU/VRAM, CPU, memória e cadência das poses. Confirmar o dispositivo realmente selecionado pelo runtime e o diagnóstico do rig. Não confundir testes simulados com execução do checkpoint real ou validação da RX 5700 XT.
