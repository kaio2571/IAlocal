# Mapa de pastas do IAlocal

Base: main em b8f1bcc10a462bb1fda921e304cfc5f076e7dfb5. A árvore contém 31 diretórios.

## Pastas de primeiro nível

| Pasta | Responsabilidade |
|---|---|
| .github | Automação de CI, smoke tests e release. |
| agent | Agent Linux, servidor HTTP, serviços Python, contratos, instaladores, testes e benchmarks. |
| assets | Código do navegador, estilos, avatar, ícones, fontes e mídia. |
| docs | Arquitetura, guias operacionais, pesquisa e roadmap. |
| launcher | Aplicativo desktop GTK4 escrito em Rust. |
| packaging | Receitas de empacotamento; atualmente pacote Arch Linux do Launcher. |
| pages | 15 documentos HTML que formam as páginas da aplicação web. |
| scripts | Ferramentas locais de benchmark e validação. |
| tests | Testes web, browser, integração e toolchain. |

## Todas as subpastas

| Caminho | Conteúdo |
|---|---|
| .github/workflows | Seis workflows GitHub Actions. |
| agent/backend | Pacote em consolidação para separar serviços de domínio e rotas. |
| agent/backend/agents | Planejamento, política de paralelismo e orquestração de equipes. |
| agent/backend/api | Pacote de API HTTP. |
| agent/backend/api/routes | Nove handlers de rota por domínio. |
| agent/benchmarks | Quatro campanhas/benchmarks de execução, contexto e retrieval. |
| agent/tests | 97 arquivos de testes Python e smoke test de Kokoro. |
| assets/avatar | Módulos JS do avatar facial 3D. |
| assets/avatar/avatars | Modelo VRM e README dos avatares. |
| assets/fonts | Fonte Orbitron e licença/atribuição. |
| assets/model-brands | Logotipos e atribuições de modelos/provedores. |
| assets/provider-icons | Biblioteca canônica de ícones de provedores, README e manifest. |
| assets/provider-icons/icons | SVGs individuais de provedores. |
| docs/architecture | Especificações e arquitetura de sistemas. |
| docs/architecture/schemas | Schemas JSON da plataforma. |
| docs/models | Notas técnicas de modelos específicos. |
| docs/research | Dossiês de pesquisa e prontidão experimental. |
| docs/roadmap | Fases, gaps, auditorias e propostas. |
| docs/codebase-audit | Documentação desta auditoria estrutural; diretório adicionado nesta PR e não pertencente ao snapshot-base auditado. |
| launcher/data | Desktop entry, marca e ícone do Launcher. |
| launcher/data/icons | SVGs simbólicos da interface GTK. |
| launcher/src | Nove módulos Rust do Launcher. |
| packaging/arch | PKGBUILD e SRCINFO do pacote Arch. |

## agent/

Os 83 módulos Python no primeiro nível são os serviços e adaptadores do Agent. O subdiretório backend tem 16 módulos Python, incluindo inicializadores de pacote, nove handlers HTTP e três serviços de equipe. O diretório benchmarks não é código de request path; os testes estão separados em agent/tests.

Arquivos relevantes de primeiro nível:
- README.md: funcionamento, capacidades, arquitetura e limites do Agent.
- DEPENDENCIES.md: ambientes Python isolados, dependências e runtimes de voz.
- environment-manifest.json: versão, módulos distribuídos, suporte e grupos de ambiente.
- agent-platform-contracts-v0.2.0.schema.json e engine-contracts-v1.schema.json: contratos e validação.
- install.sh e uninstall.sh: instalação e remoção do Agent.
- install-artifact-browser-runtime.sh: preparação do runtime isolado para verificação de artefatos.
- configure-gpu-power-permissions.sh: configuração de permissões necessárias para controle de energia.
- ialocal_agent.py: entrypoint e servidor HTTP local.
- install_release.py: ativação de uma release do Agent.

## assets/

A raiz contém o shell JS/CSS compartilhado e os módulos de página. A subpasta avatar separa estado, persistência, sessão, renderização, extração e otimização geométrica. model-brands e provider-icons são recursos de marca; fonts contém fonte e atribuição.

## docs/

Os arquivos diretamente em docs cobrem guias de operação (provisionamento, streaming, voz, imagem, llama.cpp e Launcher). architecture descreve contratos e componentes; research registra avaliações; roadmap descreve fases e trabalho ainda não necessariamente implementado.

## launcher e packaging

launcher contém Cargo.toml, Cargo.lock, licença e dados do aplicativo. launcher/src separa entrypoint, core, UI, comunicação HTTP com Agent, bridge Unix, systemd, splash, atualização e identidade visual. packaging/arch define build e instalação do pacote ialocal-launcher.

## pages/

- agents.html: equipe e execução de agentes.
- chat.html: conversas, anexos, streaming, voz, avatar e artefatos.
- codehub.html: workspace e ferramentas CodeHub.
- engine.html: IA Engine e Model Studio.
- executors.html: estado de executores.
- hardware.html: inventário e telemetria.
- image-studio.html: geração e edição de imagem.
- library.html: biblioteca de arquivos.
- model.html: detalhe de modelo.
- models.html: modelos instalados.
- overview.html: painel geral.
- setup.html: configuração e diagnóstico.
- software.html: ambiente e software.
- storage.html: armazenamento.
- store.html: catálogo e loja de modelos.

## scripts/

- benchmark_qwen3next_ttft_zyphon.py: benchmark TTFT voltado ao equipamento-alvo.
- validate-qwen3next-direct-io-zyphon.sh: validação do caminho de I/O direto para esse cenário.

## tests/

54 arquivos no nível raiz cobrem UI, browser, avatar, chat, CodeHub, Engine, modelos, downloads, armazenamento, voz, anexos e smoke tests C/C++. O inventário está em tests-and-ci.md.

## Arquivos da raiz do repositório

| Arquivo | Papel |
|---|---|
| README.md | Entrada do projeto, instalação, capacidades e limites. |
| LICENSE | Licença principal GPL-2.0-only. |
| THIRD_PARTY_NOTICES.md | Avisos e atribuições de terceiros. |
| index.html | Landing page e entrada da interface web. |
| favicon.svg | Ícone do site. |
| background.webp | Recurso visual global. |
| pyproject.toml | Configuração de Ruff e mypy. |
| Minimalist iA Geometric Logo.png | Logotipo do projeto. |
| Futuristic Neural Circuit Chip.png | Ativo gráfico versionado. |
| HeyGen Video_original.mp4 | Vídeo de mídia versionado. |

## Limite interpretativo

O mapa de pastas não significa que cada diretório seja um pacote isolado. A estrutura ainda mistura módulos Python legados no nível agent com uma camada backend em expansão, e mantém assets/app.js e assets/app.css compartilhados por várias páginas. Não mover arquivos apenas para obter simetria visual.
