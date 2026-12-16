# IAlocal Native Launcher — arquitetura inicial

**Estado:** Fase 1, primeira fatia de observabilidade  
**Tecnologia:** Rust + GTK4  
**Licença:** GPL-3.0-only

## Fronteiras

```text
GTK4 UI
  │ intents locais / snapshots
  ▼
LauncherCore
  ├── SystemdClient ──► systemd --user
  ├── AgentHealthClient ──► 127.0.0.1:47653/health
  └── Browser adapter ──► navegador padrão via GIO
```

A UI não executa comandos, não acessa arquivos do Agent e não administra runtimes. `LauncherCore` combina duas observações independentes e expõe um snapshot à interface.

## Estado do Agent

`ialocal-agent.service` é consultado com `systemctl --user show` e propriedades fixas. O nome da unidade não vem da UI; nenhum shell é iniciado.

A prontidão HTTP é consultada separadamente. `ActiveState=active` não equivale a `Agent Ready`; falha no HTTP não muda nem invalida o estado de systemd.

## Canal nativo de health

A API web existente exige `Origin` e `X-IAlocal-Client: web-v1`. A aplicação GTK não é um navegador e não deve falsificar esse Origin.

O Agent aceita um marcador alternativo (`X-IAlocal-Client: native-v1`) apenas quando todas as condições abaixo são verdadeiras:

- método HTTP `GET`;
- rota exata `/health`;
- cabeçalho `Origin` ausente;
- `Host` local validado pelo próprio Agent.

Nenhum outro endpoint aceita o marcador nativo. O retorno contém apenas estado, nome do Agent e versão, sem inventário, caminhos, tokens ou configuração.

## Invariantes da primeira versão

1. A janela é independente do processo do Agent.
2. Fechar o Launcher não envia sinais nem comandos para serviços.
3. Não há alteração automática de serviço, ambiente, configurações ou modelos.
4. `systemd active` e `HTTP ready` são exibidos separadamente.
5. Falha de sensor é `unknown`/indisponível; nunca é convertida em zero.
6. Endpoints são fixos, limitados e conectados somente a loopback.
7. A UI não aceita shell command, PID, caminho ou nome de unidade.
8. Uma instância do Launcher é permitida por sessão de aplicação.

## Próximas fases

### Fase 1 — continuidade

- acrescentar os snapshots de hardware, recursos, executores e armazenamento por contrato local seguro;
- logs com limite e redação;
- exportação de diagnóstico sanitizado;
- integração do single-instance e .desktop no pacote Arch.

### Fase 2 — Bridge e onboarding

- socket Unix sob `$XDG_RUNTIME_DIR/ialocal-agent/`;
- modo privado e autenticação do peer por UID/credenciais;
- operações allowlisted com contratos tipados;
- jobs com ID, progresso, logs sanitizados e resultados;
- descoberta preservadora de volumes e modelos existentes.

### Fase 3 — atualização e recuperação

- atualização do Launcher separada do Agent e executores;
- checksum/assinatura e rollback;
- diagnóstico causal e ações explícitas/reversíveis;
- tray opcional e cache de telemetria.

Não duplicar o ciclo de vida de modelos, o controlador de recursos, o instalador de releases do Agent ou os runtime managers.
