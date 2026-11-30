# Avatar flutuante no Chat — IAlocal

## Implementação
- Importação manual do HTML V9 fornecido pelo usuário.
- Persistência local em IndexedDB (não envia o arquivo para servidores).
- Renderização em iframe com sandbox `allow-scripts`, sem `allow-same-origin`.
- Avatar flutuante que acompanha o ponteiro com interpolação; opção de fixar, recarregar, ocultar e remover.
- Olhar e poses faciais transmitidos por `postMessage`.
- Observação passiva do clone da resposta NDJSON em `/v1/chat/stream`; o consumidor original do chat mantém seu stream.
- Mapeamento heurístico de texto para expressões faciais.

## Composição de poses
As expressões emocionais permanecem ativas enquanto a mandíbula recebe valores transitórios do fluxo textual; os dois canais são combinados antes de serem enviados ao laboratório facial.

## TTS e movimento facial orientado por áudio
- O serviço Kokoro-82M LiteRT é residente em `127.0.0.1:47654`, com bundle CPU e vozes pt-BR `pf_dora`, `pm_alex` e `pm_santa`.
- O instalador cria um ambiente virtual separado, baixa o bundle para `Speech/Kokoro/models` e registra `ialocal-kokoro-tts.service`.
- O navegador observa uma cópia do NDJSON do chat, agrupa frases concluídas e envia cada trecho ao TTS; o áudio PCM mono float32 24 kHz é reproduzido por Web Audio.
- A energia do PCM controla a abertura mandibular no relógio de reprodução. Os timestamps por palavra são transportados pelo serviço, mas ainda não são fonemas nem visemas.
- O botão de voz permite ativar/desativar a fala e selecionar uma das três vozes. Uma nova resposta interrompe a entrega anterior no navegador.

## Limitações
- A movimentação mandibular é dirigida pelo envelope de amplitude do áudio, não por visemas fonéticos precisos.
- Ao interromper ou iniciar uma nova resposta, o navegador aborta a entrega e chama `/v1/cancel`, que delega o cancelamento ao MediaPipe. O tempo real de cancelamento ainda precisa ser medido no host.
- O serviço serializa sínteses; não há mistura simultânea de vozes nem fila prioritária implementada.
- A síntese e o benchmark real precisam ser validados em hosts Linux suportados. A aceleração GPU não está habilitada no baseline CPU.
- O arquivo MetaHuman deve ser importado uma vez em cada perfil de navegador.
- O renderizador depende do Three.js 0.180.0 via CDN.
- O FBX permanece no HTML original e não é duplicado no repositório.
- O código-fonte original do usuário é executado isoladamente no iframe; importe somente arquivos confiáveis.

## Segurança e proveniência
O iframe não recebe `allow-same-origin`, câmera ou microfone. A comunicação é limitada a mensagens originadas pelo iframe registrado. O código de integração é novo; o artefato MetaHuman fornecido pelo usuário não foi incorporado ao Git. Esta documentação não altera a licença do projeto nem das dependências.
