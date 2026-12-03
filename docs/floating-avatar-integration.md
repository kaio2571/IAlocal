# Avatar facial compacto — IAlocal

## Objetivo

Substituir a integração anterior baseada em iframe pelo renderizador WebGL do rosto MetaHuman V9. Somente a cabeça, os dois olhos, os dentes, os materiais faciais e os Morph Targets são extraídos do FBX incorporado.

## Extração e armazenamento

- O usuário importa o HTML V9 em Configurações → Avatar facial.
- O processo lê apenas o bloco fbx-payload e os mapas faciais incorporados. Não executa scripts do HTML importado.
- O extrator mantém as malhas head_lod0_ORIGINAL, eyeLeft_ORIGINAL, eyeRight_ORIGINAL e teeth_ORIGINAL, além dos ancestrais estruturais indispensáveis.
- Os mapas de pele, íris, dentes e tecido oral são convertidos em texturas compatíveis com o GLB.
- O ativo facial é exportado como GLB e salvo no IndexedDB local. Antes de descartar a chave legada `metahuman-v9`, o armazenamento valida o cabeçalho GLB 2.0, os chunks JSON/BIN, a presença das quatro malhas faciais e de Morph Targets. Uma migração inválida ou interrompida preserva o HTML original para nova tentativa.
- O Chat carrega somente o GLB compacto, nunca o laboratório ou os painéis de edição do HTML V9.

## Renderização e interação

- Canvas WebGL com fundo alfa, iluminação facial e orçamento de renderização ajustável.
- O renderizador usa Three.js 0.180.0 (MIT), com versão fixa no import map do Chat e das Configurações. O navegador baixa apenas os módulos estáticos da biblioteca; o HTML/FBX importado e o GLB permanecem no dispositivo e não são enviados ao CDN. A primeira carga dos módulos requer conectividade com o CDN.
- O avatar flutua sobre a interface e acompanha o cursor; os olhos também acompanham a posição do ponteiro.
- Configurações persistentes: ativação, acompanhamento do cursor, escala, sensibilidade do olhar, ganho da mandíbula e limite de FPS.
- O preview 3D maior e os testes de expressão ficam em Configurações. Ao reabrir a tela, a contagem de malhas e Morph Targets é lida do GLB efetivamente carregado; falhas deixam o ativo preservado e exibem estado de recuperação.

## Voz e Agent

- O TTS atual (Piper/Kokoro) continua sendo o único produtor de áudio.
- O pipeline de fala já recebe amostras PCM float32. A sessão calcula envelopes RMS em janelas de 20 ms e informa o instante de reprodução previsto ao avatar.
- O renderizador usa esse envelope para modular jawOpen e mouthFunnel. Nenhum microfone é ativado, nenhum áudio é transmitido e não há inferência adicional por quadro.
- O envelope de amplitude não equivale a sincronização fonética por visemas. Para articulação fonética precisa, o TTS precisaria fornecer alinhamento de fonemas ou visemas com timestamps.
- O avatar acompanha os estados reais do stream do Agent (thinking, delta, metrics e error).
- Com a opção "Permitir decisões faciais do Agent" ativada, o Chat envia avatar_control=true no pedido local. Depois de concluir a resposta textual, o Agent faz uma única classificação local e estruturada (JSON Schema) do tom comunicativo da própria resposta, considerando também o último pedido como contexto. O Agent emite avatar_emotion com neutral, joy, sadness, surprise ou curiosity. Erros de classificação não afetam a resposta principal e retornam ao estado neutro.
- A classificação é opcional, limitada a uma chamada local por resposta, com temperatura zero e orçamento pequeno de saída; nunca é executada por quadro. O prompt não tenta inferir estado psicológico, saúde ou emoções do usuário.
- O bridge também aceita poses explícitas avatar_pose, com canais validados contra os Morph Targets existentes. O renderizador apenas executa as poses recebidas.

## Segurança e privacidade

- O HTML importado é tratado como dados: somente o FBX Base64 e mapas de imagem declarados são extraídos.
- Não há iframe, execução dos scripts do laboratório, acesso à câmera ou captura do microfone.
- O arquivo-fonte não é enviado ao Agent, GitHub ou serviço externo.
- O GLB e as preferências são armazenados no IndexedDB deste navegador.
- Se existir um HTML MetaHuman salvo pela versão antiga sob a chave metahuman-v9, o primeiro acesso tenta extrair e gravar GLB + metadados antes de excluir a chave antiga. Se a extração falhar, o Blob original permanece intacto para nova tentativa.

## Validação

CI:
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

Código de integração distribuído sob GPL-3.0-or-later. A licença do projeto não concede licença adicional sobre marcas, modelos, checkpoints ou ativos de terceiros.
