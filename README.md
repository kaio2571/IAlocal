<div align="center">
  <img src="Minimalist%20iA%20Geometric%20Logo.png" alt="Logotipo geométrico do IAlocal" width="112" />
  <h1>IAlocal</h1>
  <p><strong>IA no seu computador. Sob seu controle.</strong></p>
  <p>Uma plataforma open source para descobrir, organizar e executar modelos locais — com chat, agentes especializados, ferramentas multimodais, diagnóstico do hardware e um Launcher desktop nativo GTK4 para Arch Linux.</p>
  <p>
    <a href="https://kaio2571.github.io/IAlocal/"><strong>Explorar o IAlocal</strong></a>
    ·
    <a href="https://github.com/kaio2571/IAlocal">Código-fonte</a>
    ·
    <a href="#launcher-nativo-gtk4-arch-linux">Launcher desktop</a>
    ·
    <a href="#como-instalar">Instalação</a>
    ·
    <a href="#documentacao">Documentação</a>
  </p>
</div>

<p align="center">
  <a href="https://github.com/kaio2571/IAlocal/actions/workflows/agent-tests.yml"><img src="https://github.com/kaio2571/IAlocal/actions/workflows/agent-tests.yml/badge.svg?branch=main" alt="Testes do Agent" /></a>
  <a href="https://github.com/kaio2571/IAlocal/actions/workflows/chat-composer-web-quality.yml"><img src="https://github.com/kaio2571/IAlocal/actions/workflows/chat-composer-web-quality.yml/badge.svg?branch=main" alt="Qualidade web" /></a>
  <a href="https://github.com/kaio2571/IAlocal/actions/workflows/avatar-integration.yml"><img src="https://github.com/kaio2571/IAlocal/actions/workflows/avatar-integration.yml/badge.svg?branch=main" alt="Integração de avatar" /></a>
</p>

---

## Conheça o IAlocal

O IAlocal conecta uma interface web a um **Agent executado no próprio computador**. A interface organiza os recursos; o Agent inventaria o ambiente, gerencia os runtimes e encaminha tarefas para os executores locais disponíveis.

Não é apenas uma janela de chat. O projeto reúne gerenciamento de modelos, conversas locais, equipes de agentes, geração de arquivos, ferramentas de imagem e voz e diagnóstico dos recursos da máquina.

**A inferência do Chat é local:** nesta versão, as conversas usam modelos servidos pelo Ollama ou modelos GGUF preparados e aprovados pelo runtime llama.cpp. A disponibilidade de cada recurso depende do modelo, do hardware, dos drivers e dos executores instalados.

### Explore a interface

| Área | O que você encontra |
|---|---|
| [Loja de modelos](https://kaio2571.github.io/IAlocal/pages/store.html) | Catálogos de modelos de texto, imagem e voz, requisitos estimados e gerenciamento de downloads. |
| [Chat local](https://kaio2571.github.io/IAlocal/pages/chat.html) | Conversas com modelos locais, streaming, histórico e geração de arquivos. |
| [Equipes de agentes](https://kaio2571.github.io/IAlocal/pages/agents.html) | Coordenação de tarefas e colaboração entre especialistas. |
| [Estúdio de imagens](https://kaio2571.github.io/IAlocal/pages/image-studio.html) | Acesso aos executores locais de geração e edição de imagens. |
| [Hardware](https://kaio2571.github.io/IAlocal/pages/hardware.html) | Inventário e diagnóstico dos recursos detectados. |
| [Launcher nativo GTK4](#launcher-nativo-gtk4-arch-linux) | Aplicativo desktop para Arch Linux: onboarding, status do Agent, diagnóstico local e acesso à interface web. |
| [Biblioteca](https://kaio2571.github.io/IAlocal/pages/library.html) | Arquivos produzidos pelo Chat, com visualização e download. |

## O que você pode fazer

### Descobrir e administrar modelos

- Consultar modelos Ollama e modelos locais encontrados pelo inventário.
- Explorar catálogos de texto, imagem e voz, incluindo modelos especializados em programação, Python, SQL e frontend.
- Consultar formato, origem, licença e estimativas de requisitos quando esses dados estão disponíveis.
- Pesquisar modelos, acompanhar downloads, verificar instalações e remover itens reconhecidos pelo Agent.
- Preparar e testar o runtime llama.cpp para modelos GGUF compatíveis.

A presença de um modelo no catálogo não significa que seus pesos já estejam instalados. A compatibilidade apresentada é uma estimativa ou resultado de verificações específicas — não uma garantia de desempenho em qualquer máquina.

### Conversar com modelos locais

O Chat oferece respostas em streaming, seleção de modelos instalados, histórico local por navegador e geração de arquivos a partir das respostas. Também inclui recursos como modo Think quando suportado pelo caminho de execução, fala automática e integração com geração de imagens.

O ambiente de execução permite executar código Python após uma ação explícita do usuário. No Linux, cada execução é isolada por uma unidade transitória do systemd, com rede privada e limites de recursos. Isso não equivale a um terminal geral nem dá ao código acesso irrestrito aos arquivos pessoais.

### Orquestrar equipes de agentes

A página **Agentes** apresenta uma equipe coordenada: um Coordenador organiza a tarefa, distribui subtarefas para até quatro especialistas disponíveis, acompanha o progresso e consolida os relatórios.

O runtime inclui papéis especializados em pesquisa técnica, engenharia de software, auditoria de qualidade e segurança e análise de hardware. As equipes têm histórico de conversas, acompanhamento de etapas e cancelamento cooperativo.

Para trabalhos que geram HTML, o Artifact Workspace mantém snapshots e revisões verificáveis e permite abrir uma prévia estática isolada. Essa estrutura **não substitui Git** e não representa, por si só, um fluxo de branches, commits Git ou pull requests.

### Gerar e editar imagens localmente

O Estúdio de imagens pode trabalhar com dois caminhos:

- **ComfyUI**, quando já está instalado e configurado no computador.
- **stable-diffusion.cpp com Vulkan**, que pode ser compilado sob demanda após a verificação dos pré-requisitos.

No fluxo Vulkan documentado, a geração e a edição image-to-image abrangem checkpoints simples de Stable Diffusion 1.x, 2.x e SDXL. Arquiteturas e recursos mais avançados — como FLUX, Qwen Image, ControlNet e IP-Adapter — não fazem parte desse fluxo nativo nesta versão. No ComfyUI, a compatibilidade depende da instalação, dos nós e do workflow configurados pelo usuário.

A compilação do executor e a geração real na GPU ainda dependem de validação física no hardware de destino. Consulte a [documentação do backend Vulkan](docs/image-generation-stable-diffusion-cpp.md) antes de considerar essa rota validada na sua máquina.

### Usar síntese de voz e avatar

O Agent possui adaptadores de voz para modelos preparados com **Piper** e **Kokoro.cpp**. Uma voz só pode ser ativada depois de passar pela preparação e pelas verificações do runtime; aparecer em um catálogo ou estar baixada não significa que já esteja pronta para sintetizar.

A interface também inclui integração de avatar facial 3D, com extração de componentes faciais e sincronização visual com áudio produzido. A disponibilidade depende de um modelo facial compatível e da configuração no navegador. Consulte o [guia técnico do Avatar e OpenANI](docs/floating-avatar-integration.md) para arquitetura, diagnóstico e validação.

### Entender os recursos do computador

O inventário reúne informações reconhecidas sobre CPU, RAM, GPUs, VRAM, armazenamento, executores e modelos encontrados em locais conhecidos. As páginas de Hardware, Armazenamento, Executores e Software ajudam a entender o ambiente antes de escolher o que executar.

Leituras de temperatura, utilização, VRAM e controles específicos de GPU dependem do driver e das interfaces expostas pelo Linux. O IAlocal não deve simular sensores ou recursos que o sistema não disponibiliza.

### Organizar arquivos gerados

Arquivos estruturados produzidos no Chat ficam reunidos na **Biblioteca**, onde podem ser pesquisados, visualizados e baixados pelo navegador. O histórico e a biblioteca do Chat são armazenados localmente no navegador; os anexos enviados para análise são mantidos na área privada do Agent.

## Como funciona

```mermaid
flowchart LR
    UI[Interface web no navegador] <-->|HTTP local / loopback| AGENT[IAlocal Agent<br/>Linux + systemd]
    AGENT <--> OLLAMA[Ollama<br/>modelos de chat]
    AGENT <--> LLAMA[llama.cpp<br/>modelos GGUF]
    AGENT <--> IMAGE[Executores de imagem<br/>ComfyUI / Vulkan]
    AGENT <--> VOICE[Executores de voz<br/>Piper / Kokoro]
    AGENT --> HOST[Inventário do computador<br/>hardware / discos / modelos]
```

A interface publicada no GitHub Pages é a camada visual. O Agent é instalado no computador onde os modelos e executores serão utilizados e escuta somente em `127.0.0.1:47653`, não como um servidor aberto para a rede local.

## Como instalar

### Requisitos

- **Linux** com `systemd` e gerenciador `systemd --user` funcional.
- **Python 3.10 ou superior**, com `venv` e `ensurepip` disponíveis.
- `bash`, `curl`, `systemctl` e `systemd-run`.
- Conexão com a internet durante a instalação inicial e ao baixar atualizações, catálogos ou modelos.
- Navegador moderno. Chrome/Chromium é recomendado; dependendo do navegador, pode aparecer uma solicitação de permissão para acessar serviços locais.

> **Plataforma:** o Agent incluído neste repositório oferece suporte a Linux. Windows e macOS não são plataformas suportadas por este instalador.

### 1. Abra a interface

Acesse [IAlocal](https://kaio2571.github.io/IAlocal/) no computador Linux em que deseja executar os modelos.

### 2. Revise e instale o Agent

O instalador oficial está em [`agent/install.sh`](agent/install.sh). Uma forma recomendada de executá-lo é baixar o arquivo, revisá-lo e só então iniciar:

```bash
curl -fsSLo ialocal-install.sh https://raw.githubusercontent.com/kaio2571/IAlocal/main/agent/install.sh
less ialocal-install.sh
bash ialocal-install.sh
```

O instalador:

- valida os requisitos básicos do Linux e do systemd do usuário;
- fixa a revisão do repositório usada para instalar o pacote do Agent;
- prepara o workspace e a unidade `ialocal-agent.service`;
- detecta instalações existentes do Ollama e procura preservá-las;
- instala o Ollama a partir do instalador oficial quando o binário não existe.

**Atenção:** quando o Ollama não está instalado, seu instalador oficial é executado e pode solicitar autorização administrativa. Leia o script antes de executá-lo e confira as mensagens apresentadas no terminal.

### 3. Verifique a conexão

Abra [Configuração do IAlocal](https://kaio2571.github.io/IAlocal/pages/setup.html) e confira o estado do ambiente e do Agent. O navegador pode solicitar permissão para a página acessar a rede local; essa permissão é necessária para a interface conversar com o serviço em loopback.

Para verificar o serviço pelo terminal:

```bash
systemctl --user status ialocal-agent.service --no-pager
journalctl --user -u ialocal-agent.service -n 50 --no-pager
```

Por padrão, os dados do IAlocal ficam em `/mnt/AILocal/AI` quando esse volume está disponível e gravável; caso contrário, o instalador usa normalmente `~/.local/share/ialocal/AI`. O caminho pode ser personalizado com `IALOCAL_AI_ROOT` antes da instalação.

### Launcher nativo GTK4 (Arch Linux)

O IAlocal inclui um aplicativo desktop nativo em **Rust + GTK4**. Ele oferece onboarding, consulta do estado do Agent e da Bridge, diagnóstico do ambiente local e um atalho para abrir a interface web no navegador padrão.

**O Launcher não substitui o Agent:** ele apenas observa o serviço e os runtimes. Instalar ou remover o Launcher não instala, inicia, interrompe ou remove o Agent, Ollama, modelos ou processos de inferência.

Para instalar no **Arch Linux x86_64**, abra um terminal e execute:

```bash
sudo pacman -S --needed base-devel git
git clone --depth 1 https://github.com/kaio2571/IAlocal.git
cd IAlocal/packaging/arch
makepkg -si
```

Execute `makepkg -si` como usuário normal, não como root. O processo compila e instala o pacote `ialocal-launcher`, incluindo o executável, a entrada no menu de aplicativos, o ícone e a documentação. As dependências de compilação e execução são declaradas no PKGBUILD.

Depois, procure **IAlocal Launcher** no menu do ambiente gráfico ou inicie pelo terminal:

```bash
ialocal-launcher
```

O Agent deve estar instalado separadamente pelo procedimento oficial e atualizado para a versão **0.31.58 ou superior** para habilitar a Bridge nativa. O Launcher não instala nem atualiza esses componentes por conta própria.

Para remover somente o aplicativo desktop:

```bash
sudo pacman -Rns ialocal-launcher
```

A remoção não desinstala o Agent, Ollama, modelos, runtimes ou dados do usuário. Consulte o [guia do Launcher](docs/native-launcher.md) para detalhes técnicos e validação.

## Compatibilidade e limites da versão atual

Não existe um requisito único de GPU para todo o IAlocal. Modelos de texto podem ser executados em CPU ou GPU conforme o backend e o tamanho do modelo. Geração de imagem e síntese de voz têm requisitos próprios. Consulte as informações de cada modelo e o diagnóstico do ambiente antes de baixar arquivos grandes ou compilar um executor.

O IAlocal está em desenvolvimento ativo. Para que as capacidades fiquem claras, estes limites fazem parte da descrição do produto:

- **Plataforma:** o Agent atual é Linux + systemd; não é multiplataforma.
- **Execução:** o Chat usa Ollama ou llama.cpp com GGUF aprovado pelo fluxo de verificação. A presença de um arquivo de modelo não significa que ele esteja pronto para executar.
- **Imagens:** o backend Vulkan nativo cobre atualmente SD 1.x, SD 2.x e SDXL simples. Recursos avançados e arquiteturas adicionais exigem outros adaptadores ou workflows compatíveis. A execução real depende de validação no hardware de destino.
- **Voz:** somente adaptadores preparados e aprovados podem ser ativados. Outros modelos podem permanecer apenas baixados/inativos.
- **Anexos:** há extração de texto para arquivos de texto/código, DOCX, XLSX, PPTX e PDF, além de OCR em imagens rasterizadas. A extração de imagens é **OCR de texto**, não compreensão visual geral. PDF e imagens dependem de ferramentas locais como Poppler e Tesseract; os formatos de escritório e mídia têm limites próprios de tamanho e complexidade.
- **Arquivos grandes:** quando um documento textual excede o orçamento de contexto, o Deep Inspection usa indexação e recuperação **lexical** de trechos. O índice não usa embeddings nesta implementação; indexar o arquivo inteiro não significa que o modelo recebeu o conteúdo inteiro.
- **Agentes e artefatos:** o Artifact Workspace é um armazenamento interno de snapshots para artefatos de sessões; não é Git e não executa JavaScript da prévia HTML.
- **Hardware:** detecção e aceleração dependem de drivers, permissões, bibliotecas e suporte do dispositivo. Diagnóstico aprovado não substitui um teste de inferência no hardware de destino.

## Privacidade e conectividade

O Agent atende somente em loopback (`127.0.0.1`). As mensagens do Chat são encaminhadas para o runtime local selecionado; os anexos ficam na área privada do Agent e são processados localmente pelos extratores disponíveis.

Isso **não significa que toda a aplicação seja air-gapped**: a interface é servida pelo GitHub Pages, algumas bibliotecas de navegador são carregadas de CDNs versionadas, e a instalação, a consulta de catálogos, as atualizações e os downloads de modelos utilizam seus respectivos serviços de origem. O envio de prompts para inferência, por sua vez, segue o backend local configurado no IAlocal.

O serviço local não foi projetado para ser exposto diretamente à LAN ou à internet. A checagem de origem do navegador e o bind em loopback não são uma fronteira de segurança contra processos maliciosos que já executem sob a mesma conta do usuário.

## Desenvolvimento e testes

O repositório contém testes para o Agent, os runtimes, a interface, os anexos, os agentes colaborativos e a integração de avatar. Com Python e Node.js instalados, os testes principais podem ser executados assim:

```bash
# Testes Python do Agent
python3 -m unittest discover -s agent/tests -v

# Testes Python adicionais
PYTHONPATH=. python3 -m unittest discover -s tests -p 'test_adaptive_token_manager.py' -v

# Testes da interface e dos contratos JavaScript
for file in tests/*.test.cjs; do node "$file" || exit 1; done
```

Os workflows do GitHub Actions também verificam sintaxe de Python, JavaScript e Bash, manifests JSON, o pacote do Agent e toolchains C11/C++17. Os testes de navegador usam Playwright/Chromium e os benchmarks do runtime são executados em jobs separados. Testes automatizados não substituem validação em uma máquina real com a GPU, os drivers e os modelos que serão utilizados.

## Documentação

- [IA Engine — guia técnico e manutenção](docs/architecture/ia-engine-maintenance.md) — implementação atual, contratos, fluxos, APIs, limites e testes.

- [Auditoria estrutural, mapa de pastas e módulos](docs/codebase-audit/README.md) — inventário técnico baseado em um commit explícito da main.

- [Runtime de agentes](docs/agents-runtime-v1.md)
- [Fase de orquestração de desenvolvimento com CodeHub pelo modelo](docs/roadmap/codehub-model-orchestration-phase.md) — especificação e estado atual dos gates G0–G8.
- [Auditoria G0 da integração CodeHub](docs/roadmap/codehub-integration-audit-g0.md) — mapa de Chat, Agent Runtime, Broker, sessões, contratos e dependências.
- [Artifact Workspace](docs/architecture/artifact-workspace.md)
- [Geração de artefatos pela equipe de desenvolvimento](docs/architecture/development-agent-pack-artifact-generation.md) — pipeline estruturado, validação cruzada e reparo limitado.
- [Inteligência de anexos e arquivos do Chat](docs/architecture/chat-file-intelligence.md)
- [Recuperação híbrida de anexos](docs/architecture/attachment-hybrid-retrieval.md) — busca lexical, semântica calibrada e fusão RRF com fallback seguro.
- [Provisionamento do ambiente](docs/environment-provisioning.md)
- [Runtime llama.cpp](docs/llama-cpp-runtime.md)
- [Geração de imagens com stable-diffusion.cpp](docs/image-generation-stable-diffusion-cpp.md)
- [Integração com ComfyUI](docs/image-generation-comfyui.md)
- [Instalação e preparação de vozes](docs/voice-installation.md)
- [Avisos de componentes de terceiros](THIRD_PARTY_NOTICES.md)

## Como contribuir

Contribuições, relatos de bugs e sugestões são bem-vindos. Ao abrir uma issue ou pull request, inclua, quando relevante:

- distribuição Linux e versão do Python;
- versão do IAlocal Agent;
- modelo, runtime e backend envolvidos;
- GPU, driver e memória disponível;
- passos para reproduzir, logs relevantes e resultado esperado.

Remova tokens, caminhos privados e outros dados sensíveis antes de publicar logs. Para mudanças no código, inclua testes de regressão e descreva o que foi realmente executado — não apenas o que foi revisado estaticamente.

## Licença

O repositório inclui a licença **GNU GPL v2** em [`LICENSE`](LICENSE). Componentes de terceiros e modelos podem ter termos próprios; consulte [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) e a licença de cada modelo antes de utilizá-los ou redistribuí-los.

---

<p align="center"><strong>IAlocal — Sob seu controle.</strong></p>
