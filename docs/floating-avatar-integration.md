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

## Limitações
- A mandíbula nesta versão reage aos fragmentos de texto. Isso **não é sincronização labial com áudio**.
- O TTS ainda não está conectado ao chat do IAlocal.
- O arquivo MetaHuman deve ser importado uma vez em cada perfil de navegador.
- O renderizador depende do Three.js 0.180.0 via CDN.
- O FBX permanece no HTML original e não é duplicado no repositório.
- O código-fonte original do usuário é executado isoladamente no iframe; importe somente arquivos confiáveis.

## Segurança e proveniência
O iframe não recebe `allow-same-origin`, câmera ou microfone. A comunicação é limitada a mensagens originadas pelo iframe registrado. O código de integração é novo; o artefato MetaHuman fornecido pelo usuário não foi incorporado ao Git. Esta documentação não altera a licença do projeto nem das dependências.
