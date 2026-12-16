# IAlocal Launcher (GTK4)

Aplicativo desktop nativo para Linux, escrito em Rust + GTK4. Esta primeira fatia implementa somente observabilidade e abertura da interface web.

## Escopo desta versão

- single instance por GApplication;
- consulta read-only de `ialocal-agent.service` via `systemctl --user show`;
- verificação independente de `GET http://127.0.0.1:47653/health`;
- abertura de `https://kaio2571.github.io/IAlocal/` no navegador padrão;
- probes executados fora da thread principal do GTK;
- nenhum comando de start/stop/restart;
- nenhum controle de runtimes, modelos, instalação ou atualização.

Fechar a janela não encerra o Agent, Ollama, llama.cpp, ComfyUI, nem qualquer geração em andamento.

## Requisitos no Arch Linux

```bash
sudo pacman -S --needed base-devel rust gtk4 pkgconf
```

## Desenvolvimento

Na raiz do repositório:

```bash
cargo fmt --manifest-path launcher/Cargo.toml --all -- --check
cargo test --manifest-path launcher/Cargo.toml
cargo run --manifest-path launcher/Cargo.toml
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
```

Verifique se `$HOME/.local/bin` está no `PATH` do ambiente gráfico. O pacote Arch/PKGBUILD será definido em uma etapa de empacotamento própria.

## Bridge nativa

O Agent publica um socket Unix em `$XDG_RUNTIME_DIR/ialocal-agent/launcher.sock`. O diretório é privado (`0700`) e o socket é restrito ao usuário (`0600`). O servidor valida o peer com Linux `SO_PEERCRED` e aceita somente conexões do mesmo UID.

O protocolo usa uma linha JSON versionada (`protocol_version: 1`), identificador de requisição e nomes de operação allowlisted. A Bridge atual oferece apenas:

- `health.snapshot`
- `hardware.snapshot`
- `resources.snapshot`
- `storage.overview`
- `executors.snapshot`
- `runtimes.snapshot`
- `logs.recent`
- `dashboard.snapshot` (agregação parcial das seções anteriores)

Não existem operações para shell, iniciar/parar serviços, alterar configurações, instalar modelos ou executar código. Uma seção pode falhar sem invalidar as demais. Logs são limitados ao serviço `ialocal-agent.service`, limitados em quantidade e têm padrões comuns de segredos redigidos.

A consulta HTTP nativa `X-IAlocal-Client: native-v1` continua restrita a `GET /health`; inventário e telemetria detalhada passam pelo socket privado. O Agent usa `RuntimeDirectory=ialocal-agent` já declarado na unidade systemd.

## Atualizar o Agent

A Bridge exige Agent `0.31.57` ou superior. A atualização deve ocorrer pelo instalador oficial do IAlocal; o Launcher não instala nem reinicia o Agent automaticamente.
