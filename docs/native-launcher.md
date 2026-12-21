# IAlocal Native Launcher

**Estado:** Onboarding, empacotamento Arch e canal de atualização integrado  
**Tecnologia:** Rust + GTK4  
**Licença do componente Launcher:** GPL-3.0-only (`launcher/LICENSE`)

## Objetivo

O Launcher é a aplicação desktop de entrada do IAlocal. Ele apresenta o estado do Agent, a saúde do endpoint local e um resumo de hardware/recursos por meio da Bridge Unix; quando pronto, abre a WebUI no navegador padrão.

## Primeiro acesso

O onboarding acompanha os estados observáveis, sem executar operações de gerenciamento:

| Estado observado | Orientação exibida |
|---|---|
| Agent não instalado | Abrir o guia oficial e instalar o Agent pelo procedimento do IAlocal |
| Serviço inativo | Concluir ou reparar a instalação oficial e atualizar o status |
| Serviço falhou | Consultar o diagnóstico e os logs do Agent |
| Serviço ativo, sem resposta HTTP | Consultar `journalctl --user -u ialocal-agent.service -n 50 --no-pager` |
| Estado systemd desconhecido | Verificar se a sessão `systemd --user` está acessível |
| Health HTTP rejeitado por versão antiga | Atualizar o Agent para 0.31.58 ou superior |
| Agent pronto, Bridge indisponível | Verificar socket e versão do Agent |
| Agent e Bridge conectados | Executar **Diagnosticar ambiente**, revisar requisitos obrigatórios/opcionais e a raiz de armazenamento; depois abrir a interface web |

O botão de instalação abre esta documentação. Enquanto a implementação ainda está nesta branch e `main` continua distribuindo Agent 0.31.56, instale a revisão compatível (Agent 0.31.58) após revisar o script:

```bash
curl -fsSLo ialocal-install.sh https://raw.githubusercontent.com/kaio2571/IAlocal/feat/native-gtk4-launcher/agent/install.sh
less ialocal-install.sh
IALOCAL_AGENT_SOURCE_REF=feat/native-gtk4-launcher bash ialocal-install.sh
```

O instalador valida o Agent contra a versão esperada e fixa a revisão do repositório. Leia também as mensagens sobre pré-requisitos e a instalação oficial do Ollama, que pode solicitar autorização administrativa quando esse runtime não estiver instalado.

O Launcher **não** executa scripts, não invoca `sudo`, não habilita ou inicia unidades systemd e não altera runtimes ou modelos. Se o serviço estiver apenas inativo e a instalação já estiver completa, o usuário pode iniciá-lo manualmente com `systemctl --user start ialocal-agent.service`; o Launcher permanece somente observador.

## Empacotamento Arch Linux

O PKGBUILD está em `packaging/arch/PKGBUILD`. O pacote `ialocal-launcher`:

- é compilado para `x86_64`;
- instala `/usr/bin/ialocal-launcher`;
- instala o arquivo desktop, o ícone do aplicativo, a marca compartilhada da splash/sidebar e os SVGs Lucide na família simbólica Hicolor;
- instala a licença e a documentação do Launcher;
- declara GTK4/GLib como dependências de execução e Rust/Cargo, Git e pkgconf como dependências de build;
- não contém nem instala o Agent, Ollama, modelos ou runtimes;
- declara curl para consultar e baixar releases do atualizador;
- oferece polkit como dependência opcional para autenticar a atualização integrada;
- não cria unidades systemd e não executa scripts de pós-instalação.

### Build e instalação local

Instale primeiro o conjunto de ferramentas de empacotamento e o Git:

```bash
sudo pacman -S --needed base-devel git
```

O clone abaixo fornece a receita de empacotamento. O `PKGBUILD` fixa o código-fonte compilado por commit imutável no campo `source`; execute `makepkg` como usuário normal, nunca como root:

```bash
git clone --depth 1 https://github.com/kaio2571/IAlocal.git
cd IAlocal/packaging/arch
makepkg -si
```

A criação do pacote usa uma revisão de origem fixada por commit no PKGBUILD, não a branch móvel. Ao atualizar o componente, é necessário atualizar o commit pinado e incrementar `pkgrel` ou `pkgver`, conforme a natureza da alteração.

### Arquivos instalados

| Destino | Conteúdo |
|---|---|
| `/usr/bin/ialocal-launcher` | Binário GTK4 |
| `/usr/share/ialocal-launcher/brand-mark.svg` | Marca geométrica compartilhada pela sidebar e tela de abertura |
| `/usr/share/icons/hicolor/scalable/actions/*-symbolic.svg` | Ícones Lucide simbólicos; GTK aplica currentColor por estado |
| `/usr/share/applications/io.github.kaio2571.IAlocalLauncher.desktop` | Entrada do menu |
| `/usr/share/icons/hicolor/scalable/apps/io.github.kaio2571.IAlocalLauncher.svg` | Ícone |
| `/usr/share/licenses/ialocal-launcher/LICENSE` | GPL-3.0-only do Launcher |
| `/usr/share/doc/ialocal-launcher/native-launcher.md` | Guia de primeiro acesso e arquitetura |
| `/usr/share/doc/ialocal-launcher/launcher-zyphon-validation.md` | Checklist de validação no Zyphon |

Desinstalar o pacote com pacman remove somente esses arquivos. Os dados e serviços do Agent não pertencem ao pacote.

## Fronteiras e arquitetura

```text
GTK4 UI
  │ intents locais / snapshots
  ▼
LauncherCore
  ├── SystemdClient ──► systemd --user (consulta)
  ├── AgentHealthClient ──► 127.0.0.1:47653/health
  ├── UnixBridgeClient ──► $XDG_RUNTIME_DIR/ialocal-agent/launcher.sock
  └── Browser adapter ──► navegador padrão via GIO
```

A UI não executa comandos arbitrários, não acessa arquivos internos do Agent e não administra runtimes. `LauncherCore` combina as observações de systemd, health HTTP e Bridge; o diagnóstico ambiental é uma operação separada, solicitada pelo usuário e executada fora da thread GTK.


## Atualização integrada do Launcher

A UI GTK4 expõe **Atualizar Launcher**. O backend consulta exclusivamente a release estável do repositório kaio2571/IAlocal e reconhece o formato de versão do pacote Arch MAJOR.MINOR.PATCH-PKGREL. O fluxo não utiliza a API do Agent nem a Bridge, pois a atualização pertence ao pacote desktop.

O backend aplica as seguintes verificações antes da instalação:

- versão publicada estritamente superior à instalada; downgrade não é permitido;
- tag launcher-vMAJOR.MINOR.PATCH-PKGREL e nomes de assets exatos para x86_64;
- URLs exatas do endpoint de releases deste repositório, sem URL fornecida pela UI;
- download HTTPS com limite de tamanho, redirects limitados e timeout;
- SHA-256 do arquivo comparado com o asset .sha256;
- identidade e versão internas do pacote conferidas por pacman -Qp;
- instalação por pkexec /usr/bin/pacman -U, com autorização explícita do usuário.

O pacote baixado é mantido em diretório temporário privado e removido ao terminar a transação. Todos os subprocessos recebem argumentos fixos; não há shell, execução de comandos recebidos do GitHub ou elevação silenciosa. A UI comunica o resultado e orienta reabrir o Launcher para carregar o binário novo.

A publicação é feita por .github/workflows/launcher-release.yml, acionado por tags launcher-v*. O workflow valida a correspondência entre tag e pkgver-pkgrel, reconstrói o pacote Arch usando o commit imutável do PKGBUILD e publica o pacote junto do checksum. A primeira release desse canal precisa ser publicada após o merge da implementação. Até existir uma release estável, o botão informa que não há pacote publicado.

**Limite de integridade:** SHA-256 verifica que o download corresponde ao checksum publicado, mas ambos vêm da mesma release do GitHub. Isso detecta corrupção e inconsistência, mas não é uma assinatura independente do mantenedor. Uma etapa posterior pode adicionar assinatura GPG e política de rollback.

## Bridge local

O Agent `0.31.58` publica `$XDG_RUNTIME_DIR/ialocal-agent/launcher.sock` na mesma unidade `systemd --user`. O runtime directory já é criado pelo systemd com modo `0700`; o socket recebe modo `0600`.

A conexão é autenticada por `SO_PEERCRED`: PID/UID/GID são lidos pelo kernel e somente o UID efetivo do Agent é autorizado. Plataformas sem `SO_PEERCRED` falham fechadas. O protocolo é JSON em uma linha, versão 1, request ID obrigatório, limite de 8 KiB para requisições e 512 KiB para respostas.

### Operações permitidas

| Operação | Fonte |
|---|---|
| `health.snapshot` | versão e saúde do Agent |
| `hardware.snapshot` | CPU, RAM e GPUs |
| `resources.snapshot` | utilização de CPU/RAM/GPU e sensores |
| `storage.overview` | discos, partições e volumes montados |
| `executors.snapshot` | executores detectados sem varredura dos arquivos de modelos |
| `runtimes.snapshot` | estados resumidos de ComfyUI, stable-diffusion.cpp e llama.cpp |
| `logs.recent` | últimas linhas do journal apenas do serviço Agent, com limite e redação |
| `dashboard.snapshot` | agregação das seções, preservando resultados parciais |
| `environment.snapshot` | diagnóstico somente leitura do Environment Provisioner: grupos, dependências, versão, distribuição e raiz `IALOCAL_AI_ROOT` |

A Bridge não registra handlers de shell, execução de código, start/stop/restart, instalação, download, alteração de configurações ou mutação de modelos. O diagnóstico ambiental é acionado sob demanda, desativa a varredura redundante de executores, não devolve comandos de instalação e informa recomendações de pacotes apenas para revisão manual. Os status dos runtimes são consultas; os ciclos de vida permanecem nos gerenciadores existentes.

## Licenciamento

Há duas fronteiras de distribuição distintas. O binário desktop Rust/GTK4 (`launcher/`) é um aplicativo separado, declara GPL-3.0-only em `launcher/Cargo.toml` e leva sua própria `launcher/LICENSE`. A Bridge Python (`agent/launcher_bridge.py`) é importada pelo Agent no mesmo processo; por isso, ela e seus testes seguem a licença GNU GPL v2 do repositório (`GPL-2.0-only`), não a licença do executável GTK. A comunicação entre os dois componentes ocorre pelo protocolo JSON versionado em socket Unix. Não se deve presumir que todo o repositório tenha sido relicenciado para GPL-3.0-only.

## Próximos passos

1. Executar o primeiro build e a instalação reais em Arch Linux/GTK4 (checklist: `docs/launcher-zyphon-validation.md`).
2. Validar desktop entry, resolução de ícone e onboarding em sessão gráfica.
3. Adicionar exportação de diagnóstico sanitizado.
4. Adicionar assinatura GPG independente ao pacote e política de rollback ao atualizador.

Não duplicar o ciclo de vida de modelos, o controlador de recursos, o instalador de releases do Agent ou os runtime managers.
