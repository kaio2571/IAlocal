# IAlocal Launcher (GTK4)

Aplicativo desktop nativo para Linux, escrito em Rust + GTK4. O Launcher é a porta de entrada para observar o ambiente local e abrir a interface do IAlocal no navegador padrão.

## O que ele faz

- consulta o estado de `ialocal-agent.service` sem controlá-lo;
- verifica separadamente a saúde HTTP do Agent;
- conecta à Bridge local autenticada por socket Unix para ler hardware, recursos, executores, armazenamento, runtimes e logs;
- orienta o primeiro acesso de acordo com o estado real do Agent;
- verifica releases oficiais e atualiza o próprio pacote Arch com SHA-256 e autorização do sistema;
- consulta o Environment Provisioner por uma operação read-only sob demanda, mostrando requisitos, toolchains e estado da raiz de armazenamento;
- apresenta navegação lateral alinhada à WebUI: 76 px recolhida e 250 px expandida, com expansão por hover/foco de teclado e opção de fixação durante a sessão;
- reutiliza o mesmo recorte do logotipo geométrico do site na sidebar e na tela de abertura, além de usar a mesma marca no ícone do aplicativo;
- usa os mesmos nomes Lucide da navegação web como ícones simbólicos Hicolor, com currentColor para herdar as cores de estado do GTK/WebUI;
- abre a interface web externa no navegador padrão;
- executa probes fora da thread principal do GTK.

**O Launcher não instala, inicia, para ou reinicia serviços do Agent.** Também não baixa modelos, altera configurações nem encerra processos de inferência. A única operação administrativa integrada é atualizar o próprio pacote ialocal-launcher, após ação explícita do usuário e autenticação do sistema. Fechar a janela não interrompe o Agent, Ollama, llama.cpp, ComfyUI ou gerações em andamento.

## Navegação lateral

A navegação nativa segue o comportamento e o mapeamento da WebUI do IAlocal:

- começa recolhida com 76 px totais e expande suavemente para 250 px totais ao entrar com o ponteiro;
- também expande quando um descendente recebe foco de teclado, permanecendo aberta enquanto o foco estiver dentro da sidebar;
- o botão na barra superior fixa a expansão durante a sessão ou devolve o recolhimento automático;
- no estado compacto, os rótulos e grupos são retirados do layout, mantendo os ícones centralizados e tooltips acessíveis;
- usa os nomes e desenhos Lucide correspondentes ao mapa `NAV_ICONS` de `assets/app.js`, com SVGs da versão 1.85.0 fixada pelo IA Roadmap.

Os SVGs estão em `launcher/data/icons` e são instalados em `/usr/share/icons/hicolor/scalable/actions/*-symbolic.svg`. O GTK resolve os nomes Lucide pela família simbólica Hicolor e aplica `currentColor`: ícones inativos em cinza e o item ativo em branco, como na WebUI. O logotipo recortado é instalado em `/usr/share/ialocal-launcher/brand-mark.svg` e compartilhado pela sidebar e splash; o ícone desktop usa a mesma imagem-base. A licença dos ícones fica em `/usr/share/licenses/ialocal-launcher/LUCIDE-LICENSE`. A navegação abre as rotas oficiais no navegador padrão; a Bridge e os serviços locais permanecem somente leitura.
  
## Primeiro acesso

1. **Instale o Agent:** siga o [guia de primeiro acesso](https://github.com/kaio2571/IAlocal/blob/main/docs/native-launcher.md#primeiro-acesso) e use o instalador oficial do Agent para obter uma versão compatível.
2. **Verifique a conexão:** volte ao Launcher e clique em **Atualizar status**. A aplicação diferencia serviço ausente/inativo, Agent sem resposta, versão incompatível e Bridge conectada.
3. **Diagnostique o ambiente:** clique em **Diagnosticar ambiente**. O Launcher consulta os grupos de requisitos, a distribuição Linux, o espaço disponível em `IALOCAL_AI_ROOT` e recomendações de pacotes. A consulta não instala nem altera nada.
4. **Abra o IAlocal:** quando Agent e Bridge estiverem conectados, clique em **Abrir IAlocal** para usar a interface no navegador. Requisitos opcionais ausentes não são tratados como falha do Agent.

O Launcher não substitui o instalador oficial do Agent. A Bridge requer Agent **0.31.58 ou superior**. Se a Bridge estiver indisponível, o status e o guia indicam a próxima verificação; não há tentativa automática de corrigir o sistema.

## Instalação no Arch Linux

O pacote nativo está em `packaging/arch`. Para instalar a versão atual:

```bash
git clone --depth 1 https://github.com/kaio2571/IAlocal.git
cd IAlocal/packaging/arch
makepkg -si
```

O `makepkg` compila o binário e instala o executável, o arquivo `.desktop`, o ícone e a licença do Launcher. As dependências de compilação são declaradas no PKGBUILD. O pacote inicial é destinado a **x86_64**. Antes de compilar, instale as ferramentas básicas do Arch:

```bash
sudo pacman -S --needed base-devel git
```

O `makepkg -si` resolve as dependências de build e de execução declaradas no PKGBUILD. Execute `makepkg` como usuário normal, nunca como root.

Após instalar, siga o checklist `/usr/share/doc/ialocal-launcher/launcher-zyphon-validation.md` para validar a integração física no Zyphon. Depois da instalação, procure **IAlocal Launcher** no menu de aplicativos do ambiente gráfico. A instalação do pacote não instala nem habilita o Agent.

Para remover somente o Launcher:

```bash
sudo pacman -Rns ialocal-launcher
```

Isso não remove o Agent, o Ollama, modelos, runtimes ou dados do usuário.


## Atualizar o Launcher

O botão **Atualizar Launcher** consulta a última release estável em https://github.com/kaio2571/IAlocal/releases. Quando houver uma versão mais recente, o botão passa para a etapa de instalação.

O fluxo é restrito ao pacote ialocal-launcher para Arch Linux x86_64:

1. consulta a versão instalada pelo pacman e a tag da release oficial;
2. aceita somente tags launcher-vMAJOR.MINOR.PATCH-PKGREL e o asset com nome exato do pacote x86_64;
3. baixa o pacote e o arquivo .sha256 por HTTPS, com limites de tamanho e tempo;
4. confere o SHA-256 e os metadados internos com pacman -Qp;
5. solicita autenticação via pkexec e instala com pacman -U.

A atualização não executa shell, não aceita URLs informadas pela interface, não permite downgrade e não modifica o Agent, serviços systemd, modelos, runtimes ou dados do usuário. Depois da instalação, feche e abra o Launcher novamente. É necessário que curl esteja disponível e que exista um agente polkit funcional; em ambientes sem polkit, a atualização manual pelo PKGBUILD continua disponível.

O hash detecta corrupção ou divergência do arquivo publicado; não substitui uma assinatura criptográfica do mantenedor. A distribuição futura pode acrescentar assinatura GPG e rollback dedicado.

A release só é publicada quando uma tag launcher-vMAJOR.MINOR.PATCH-PKGREL é enviada ao GitHub. A tag precisa corresponder a pkgver-pkgrel no packaging/arch/PKGBUILD; o workflow compila o pacote Arch e anexa o arquivo .sha256.

## Desenvolvimento

No Arch Linux:

```bash
sudo pacman -S --needed base-devel git rust gtk4 pkgconf
cargo fmt --manifest-path launcher/Cargo.toml --all -- --check
cargo test --manifest-path launcher/Cargo.toml
cargo run --manifest-path launcher/Cargo.toml
```

## Tela de abertura e áudio

Na inicialização, o Launcher apresenta uma tela curta com revelação luminosa do logotipo, pontos animados em ondas e uma transição suave para o painel. O estado do Agent e da Bridge é consultado em paralelo; a abertura não bloqueia a coleta nem controla serviços.

O som é sintetizado localmente pelo próprio Launcher e reproduzido, quando disponível, pelo primeiro utilitário encontrado nesta ordem: `pw-play`, `paplay`, `aplay` ou `ffplay`. Se nenhum estiver instalado ou o dispositivo de áudio não estiver acessível, a interface continua normalmente e permanece silenciosa.

Para iniciar sem som:

```bash
IALOCAL_LAUNCHER_MUTE=1 ialocal-launcher
```

Para ignorar toda a abertura:

```bash
IALOCAL_LAUNCHER_SKIP_INTRO=1 ialocal-launcher
```

## Instalação manual para teste

Depois de compilar:

```bash
cargo build --manifest-path launcher/Cargo.toml --release
install -Dm755 launcher/target/release/ialocal-launcher "$HOME/.local/bin/ialocal-launcher"
install -Dm644 launcher/data/io.github.kaio2571.IAlocalLauncher.desktop \
  "$HOME/.local/share/applications/io.github.kaio2571.IAlocalLauncher.desktop"
install -Dm644 launcher/data/io.github.kaio2571.IAlocalLauncher.svg \
  "$HOME/.local/share/icons/hicolor/scalable/apps/io.github.kaio2571.IAlocalLauncher.svg"
sudo install -Dm644 launcher/data/ialocal-brand-mark.svg \
  /usr/share/ialocal-launcher/brand-mark.svg
for icon in activity book-open brain code cpu file-code hard-drive house info layout-dashboard library message-circle monitor panel-left-close panel-left-open settings shopping-bag users; do
  install -Dm644 "launcher/data/icons/$icon.svg" \
    "$HOME/.local/share/icons/hicolor/scalable/actions/$icon-symbolic.svg"
done
```

Verifique se `$HOME/.local/bin` está no `PATH` do ambiente gráfico.

## Bridge nativa

O Agent publica um socket Unix em `$XDG_RUNTIME_DIR/ialocal-agent/launcher.sock`. O diretório é privado (`0700`) e o socket é restrito ao usuário (`0600`). O servidor valida o peer com Linux `SO_PEERCRED` e aceita somente conexões do mesmo UID.

O protocolo usa uma linha JSON versionada (`protocol_version: 1`), identificador de requisição e nomes de operação allowlisted. A Bridge oferece:

- `health.snapshot`
- `hardware.snapshot`
- `resources.snapshot`
- `storage.overview`
- `executors.snapshot`
- `runtimes.snapshot`
- `logs.recent`
- `dashboard.snapshot` (agregação parcial das seções anteriores)
- `environment.snapshot` (relatório read-only do Environment Provisioner, executado somente quando solicitado)

Não existem operações para shell, iniciar/parar serviços, alterar configurações, instalar modelos ou executar código. Uma seção pode falhar sem invalidar as demais. O relatório ambiental não inclui strings de comando e as sugestões de pacotes exigem ação manual fora do Launcher. Logs são limitados ao serviço `ialocal-agent.service`, limitados em quantidade e têm padrões comuns de segredos redigidos.

A consulta HTTP nativa `X-IAlocal-Client: native-v1` continua restrita a `GET /health`; inventário e telemetria detalhada passam pelo socket privado. O Agent usa `RuntimeDirectory=ialocal-agent` já declarado na unidade systemd.

## Licença

O componente Launcher declara **GPL-3.0-only** em `launcher/Cargo.toml` e inclui o texto correspondente em `launcher/LICENSE`. A licença raiz do restante do repositório é mantida separadamente; não se deve presumir que todos os componentes do IAlocal já tenham uma licença uniforme.
