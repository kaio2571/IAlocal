# Avatar flutuante no Chat — IAlocal

## Escopo

Esta entrega integra somente o avatar MetaHuman ao Chat. Não instala nem substitui o runtime TTS atual.

## Comportamento

- O usuário importa manualmente um arquivo HTML do MetaHuman V9.
- O arquivo permanece no IndexedDB do perfil do navegador; não é enviado ao Agent nem ao Git.
- O avatar é renderizado em um iframe sandboxed com `allow-scripts`, sem `allow-same-origin`.
- Como o HTML importado pode conter JavaScript e dependências CDN, a importação exige confiança explícita na origem do arquivo; o iframe não recebe acesso same-origin ao Chat, mas scripts importados ainda podem fazer requisições de rede.
- O painel permite acompanhar o cursor, fixar a posição, recarregar, ocultar e remover o avatar.
- O script observa uma cópia do stream NDJSON de `/v1/chat/stream`; não consome o stream usado pelo chat.
- Expressões textuais e movimentos de olhar são heurísticos. A abertura da mandíbula pode receber o evento local `ialocal-avatar-jaw`, mas esta PR não declara sincronização labial de áudio.

## Segurança e limitações

- Importe somente HTML em que você confia. Scripts do documento importado executam dentro do iframe e não recebem acesso same-origin ao Chat.
- O iframe não recebe permissões de câmera, microfone ou formulários.
- O renderizador original pode depender de recursos de terceiros, incluindo Three.js via CDN. A disponibilidade desses recursos depende da rede e do navegador.
- A integração não incorpora o HTML/FBX original ao repositório e não envia a imagem/arquivo para servidores.
- A CI valida sintaxe e contratos estáticos. Renderização WebGL, fluidez e comportamento real no navegador continuam sendo gates de E2E no host.

## Validação

- `node --check assets/avatar/avatar-integration.js`
- `node tests/avatar-integration.test.cjs`
- Inspeção visual no navegador desktop e mobile.
