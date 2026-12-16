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

## Bridge local — implementada nesta etapa

O Agent `0.31.57` publica `$XDG_RUNTIME_DIR/ialocal-agent/launcher.sock` na mesma unidade `systemd --user`. O runtime directory já é criado pelo systemd com modo `0700`; o socket recebe modo `0600`.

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

A Bridge não registra handlers de shell, execução de código, start/stop/restart, instalação, download, alteração de configurações ou mutação de modelos. Os status dos runtimes são consultas; os ciclos de vida permanecem nos gerenciadores existentes.

A UI consulta a Bridge em thread de trabalho e mostra as seções disponíveis sem bloquear o loop principal do GTK. Se o socket não existir ou uma seção falhar, os outros indicadores continuam operacionais. O Agent HTTP segue disponível mesmo que a Bridge não consiga iniciar.

### Validação adicionada

- UID igual ao usuário esperado e recusa de credenciais ausentes/divergentes;
- permissões do socket e diretório;
- protocolo/versionamento, campos extras e requisições malformadas;
- rejeição de operações desconhecidas ou mutáveis;
- dashboard parcial quando um sensor ou serviço falha;
- ausência de parâmetros arbitrários nos handlers read-only.

## Próximas fases

### Onboarding e integração

- empacotamento Arch (PKGBUILD) e instalação gráfica;
- exportação de diagnóstico sanitizado;
- tray opcional e cache de telemetria com idade explícita.

### Atualização e recuperação

- atualização do Launcher separada do Agent e executores;
- checksum/assinatura e rollback;
- diagnóstico causal e ações explícitas/reversíveis.

Não duplicar o ciclo de vida de modelos, o controlador de recursos, o instalador de releases do Agent ou os runtime managers.
