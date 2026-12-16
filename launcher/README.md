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

## Contrato de saúde nativo

O Agent mantém o contrato web atual (`Origin` permitido + `X-IAlocal-Client: web-v1`). Para evitar que o Launcher falsifique um Origin de navegador, o Agent passa a aceitar `X-IAlocal-Client: native-v1` sem `Origin` **somente** em `GET /health`. Esse marcador não concede acesso a hardware, armazenamento, modelos, configurações ou operações de gerenciamento.

O Launcher conecta diretamente a `127.0.0.1`, usa timeouts e limita a resposta a 8 KiB. Se o Agent instalado ainda não reconhecer o marcador nativo, a interface informa que ele precisa ser atualizado.

A Bridge autenticada por socket Unix para inventário detalhado e operações allowlisted continua fora do escopo desta primeira versão.
