# Auditoria do frontend, páginas, recursos e Launcher

Base: main em b8f1bcc10a462bb1fda921e304cfc5f076e7dfb5. O inventário inclui 15 páginas HTML, 20 módulos JS/MJS, 12 folhas CSS e nove fontes Rust.

> Atualização: o `app.js` monolítico e o `app.css` descritos abaixo foram divididos em módulos. A estrutura atual está em [docs/architecture/frontend.md](../architecture/frontend.md); o restante deste inventário retrata o commit base.

## Páginas HTML — pages/

| Arquivo | Objetivo e composição observada |
|---|---|
| agents.html | Interface de equipes; usa agents-runtime.js, app.js, agents-responsive.css e chat-file-cards.css. |
| chat.html | Chat principal: histórico, composer, anexos, streaming, matemática, código, voz, avatar e geração de imagem. Usa app.js, live-speech.js, chat-image-generation.js, chat-stream-buffer.js e avatar-chat.mjs. |
| codehub.html | UI do CodeHub; usa codehub.js e shell app.js, mais codehub.css. |
| engine.html | Dashboard da IA Engine e Model Studio; usa engine.js, model-studio.js e app.js. |
| executors.html | Página de executores e status; usa shell global. |
| hardware.html | Página de inventário/telemetria; usa shell global. |
| image-studio.html | UI dedicada a geração/edição de imagem; usa image-studio.js e chat-image-generation.js. |
| library.html | Biblioteca e visualização de arquivos gerados; depende do shell e da integração de biblioteca. |
| model.html | Detalhe e compatibilidade de modelo; usa media-model-compatibility.js, app.js e model-brand-icons.js. |
| models.html | Inventário de modelos locais e runtimes; usa shell global. |
| overview.html | Visão geral; usa shell global. |
| setup.html | Configuração, diagnósticos, Think profiles, perfil Ollama e configurações de avatar. |
| software.html | Inventário de software; usa shell global. |
| storage.html | Navegação e visualização de armazenamento; usa storage.css e shell. |
| store.html | Loja/catálogos e downloads; usa media-model-compatibility.js, model-brand-icons.js e app.js. |

As páginas são documentos individuais, mas compartilham navegação, estado e estilos globais. Os arquivos HTML são predominantemente declarativos; grande parte do comportamento está nos módulos JS carregados por cada página.

## JavaScript e módulos ES — assets/

| Módulo | Responsabilidade observada |
|---|---|
| app.js | Shell principal do navegador: navegação, ícones locais, utilitários e comportamento compartilhado entre páginas. Aproximadamente 11 mil linhas; é o maior ponto de acoplamento frontend. |
| agents-runtime.js | Estado e interação do workspace de agentes: modelo compartilhado, conversas, polling, cancelamento, progresso e artefatos. |
| chat-image-generation.js | Contrato compartilhado de intenção/configuração e chamadas de geração/edição de imagem no Chat e Image Studio. |
| chat-stream-buffer.js | Buffer de deltas para renderização em frames, preservando conteúdo. |
| codehub.js | Interação com CodeHub: sessão, ferramentas, workspace, estado e respostas da API local. |
| engine.js | Estado e interação do dashboard IA Engine, incluindo recursos, modelos, datasets e visualizações. |
| image-studio.js | Estado, configuração e chamadas da interface Image Studio. |
| live-speech.js | Segmentação de texto, fila, estado e sincronização de segmentos enviados para síntese de voz. |
| media-model-compatibility.js | Cálculos/labels de compatibilidade com base em capacidades de hardware observadas e reservas de memória. |
| model-brand-icons.js | Registro/renderização local de marcas e ícones de provedores/modelos, usando assets do próprio repositório. |
| model-studio.js | UI do pipeline de preparação/listagem de datasets e diagnósticos do Model Studio. |

### Avatar — assets/avatar/

| Módulo | Responsabilidade observada |
|---|---|
| avatar-chat.mjs | Integra avatar com Chat, store, sessão e resolução de pose/expressão. |
| avatar-extractor.mjs | Extrai face e texturas de ativos de origem, constrói materiais e exporta GLB. |
| avatar-geometry-optimizer.mjs | Otimiza indexação de geometria expandida, preservando seams UV e morph targets. |
| avatar-live-motion.mjs | Normaliza dados faciais OpenANI/ARKit e os mapeia para canais VRM. |
| avatar-renderer.mjs | Renderiza o modelo VRM com Three.js/VRMLoaderPlugin e adapta estado facial. |
| avatar-session.mjs | Coordena uma sessão Chat + TTS + OpenANI e relógio compartilhado. |
| avatar-settings.mjs | Interface de configuração, importação/exportação e preview do avatar. |
| avatar-state.mjs | Regras determinísticas de expressão, foco, estado facial, pose e sanitização de canais. |
| avatar-store.mjs | Persistência local no navegador, validação de contêineres GLB/VRM e modelo padrão. |

Os módulos do avatar são mais separados que o shell geral. Dependem de Three.js e Three-VRM para renderização/extração; a sessão coordena dados de pose, áudio e estado sem fundir todas as responsabilidades em um único arquivo.

## CSS — assets/

| Folha | Responsabilidade |
|---|---|
| agents-responsive.css | Layout responsivo e dock da página Agentes. |
| app.css | Estilos globais, shell, componentes e diversas áreas compartilhadas; alta área de impacto. |
| avatar/avatar-conversation.css | Modo de conversa e apresentação do avatar durante Chat. |
| avatar/avatar.css | Preview e controles visuais do avatar. |
| chat-file-cards.css | Cards de arquivos e anexos do Chat/Agentes. |
| codehub.css | Interface específica do CodeHub. |
| design-tokens.css | Tokens compartilhados do sistema visual. |
| engine.css | Painéis, gráficos e componentes IA Engine. |
| home.css | Landing/home. |
| image-studio.css | Interface específica de geração e edição de imagem. |
| settings.css | Configurações, layout de controles e perfis. |
| storage.css | Navegação e visualização de armazenamento. |

## Outros recursos em assets/

| Pasta/arquivo | Papel |
|---|---|
| avatar/avatars/Seed-san.vrm | Modelo VRM versionado (aprox. 10,9 MB). |
| fonts/Orbitron-SemiBold.woff2 | Fonte local usada pela identidade visual. |
| fonts/OFL-Orbitron.txt | Aviso/licença da fonte. |
| model-brands/ | Logotipos raster/vetoriais e documentação de origem/atribuição. |
| provider-icons/manifest.json | Manifesto de ícones de provedores. |
| provider-icons/README.md | Regras de uso e atribuição da coleção de ícones. |
| provider-icons/icons/ | Coleção SVG de provedores/modelos. |
| ialocal-home-hero.webp | Imagem de destaque para home. |
| chat-file-cards.css etc. | Recursos CSS específicos da interface. |

A raiz também contém recursos de marca e background. A coleção provider-icons é uma biblioteca de ativos versionada e deve ser tratada como fonte canônica de ícones, em vez de buscar SVGs aleatórios.

## Dependências externas do navegador

pages/chat.html referencia por jsDelivr:
- markdown-it 14.3.3;
- Highlight.js 11.12.0;
- KaTeX 0.19.1 e sua folha CSS.

As referências são versionadas, mas a disponibilidade dos recursos depende do CDN. Isso significa que a aplicação faz inferência local, porém a interface de Chat não é totalmente autossuficiente/offline. Essa observação não implica falha atual; apenas define o limite de conectividade e supply chain.

## Launcher GTK4 — launcher/

O Launcher é um aplicativo separado do Agent, escrito em Rust com GTK4. Cargo.toml e Cargo.lock definem o build; os módulos-fonte possuem licença GPL-3.0-only e o Launcher tem LICENSE própria. O repositório principal contém LICENSE GPL-2.0-only. A diferença deve ser entendida como escopo/licença por componente, não unificada sem análise jurídica.

| Módulo Rust | Responsabilidade |
|---|---|
| main.rs | Entry point GTK; declara módulos e compõe clients/core/UI. |
| core.rs | Tipos de estado de serviço, snapshots, traits de observação e core do Launcher. |
| ui.rs | Composição da UI GTK, navegação, cartões, estados, interação e atualização. Aproximadamente 2.371 linhas; candidato a extração gradual de widgets. |
| agent.rs | Cliente HTTP para health/status do Agent e compatibilidade de versão. |
| bridge.rs | Cliente Unix socket para operações limitadas da Launcher Bridge. |
| systemd.rs | Consulta status/propriedades de ialocal-agent.service no systemd do usuário. |
| updater.rs | Verifica release, valida origem/versão/SHA-256/metadados do pacote e pede instalação. |
| splash.rs | Sequência de inicialização e efeito sonoro opcional. |
| visual.rs | Marca canônica e composição de elementos visuais compartilhados. |

### Launcher/data/

- io.github.kaio2571.IAlocalLauncher.desktop: integração no menu desktop.
- io.github.kaio2571.IAlocalLauncher.svg e ialocal-brand-mark.svg: ícones e marca.
- icons/: SVGs simbólicos Lucide empacotados para GTK, com licença de terceiros.

### Packaging Arch

packaging/arch/PKGBUILD e .SRCINFO descrevem o pacote ialocal-launcher. O workflow nativo fixa a revisão do source, verifica alinhamento, constrói como usuário não privilegiado e inspeciona o payload. A automação demonstra build e integridade do pacote no runner CI; não demonstra que o Launcher foi instalado e aberto na máquina Zyphon.

## Entry point e shell global

index.html é a entrada/landing da aplicação. app.js fornece a navegação e a maior parte das funções compartilhadas. Páginas específicas também incluem módulos próprios; a manutenção deve preservar a separação entre shell global e funcionalidade de domínio.

## Recomendações frontend

1. Evitar ampliar app.js para comportamento específico de uma só página; extrair módulo quando houver contrato claro e teste próprio.
2. Manter CSS específico da página fora de app.css sempre que possível e preservar design tokens compartilhados.
3. Manter versões fixadas e decidir se dependências CDN devem ser self-hosted para operação offline.
4. Para o Launcher, dividir ui.rs em widgets por domínio apenas com testes de estado/eventos e sem mudar fluxo de onboarding, bridge ou systemd.
5. Continuar testando cada página em Chromium; a aprovação estática HTML/CSS não substitui regressão visual e funcional.
