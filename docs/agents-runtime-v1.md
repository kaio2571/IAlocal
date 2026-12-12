# IAlocal Agent Runtime — primeira base funcional

## Escopo

Esta versão habilita perfis de agentes locais executáveis. Um perfil possui identidade, função, instruções permanentes, modelo Ollama, contexto, orçamento de saída e temperatura. Cada perfil tem memória e histórico de tarefas próprios.

O mesmo modelo instalado pode ser referenciado por muitos agentes. Criar um perfil não copia nem baixa pesos.

## Ciclo operacional

1. O navegador consulta `GET /v1/agents` para carregar perfis, modelos Ollama instalados e estado do scheduler.
2. `POST /v1/agents` com `action=create` persiste o perfil em `AI/Agents/Registry/<id>.json`.
3. `POST /v1/agents` com `action=run` persiste uma tarefa com estado `queued` antes de enfileirá-la.
4. O worker carrega o snapshot do perfil, recupera somente a memória daquele agente e chama o adaptador local `ollama_chat`.
5. A resposta é persistida na tarefa e a conversa é anexada à memória isolada em `AI/Agents/Memory/<id>.jsonl`.
6. A interface consulta `GET /v1/agents/runs/<run_id>` e lista tarefas em `GET /v1/agents/runs?agent_id=<id>`.

O armazenamento fica fora do diretório versionado do Agent e é preservado nas atualizações normais. Os diretórios são privados (0700) e os arquivos são gravados atomicamente com permissão 0600.

## API local

- `GET /v1/agents`: lista perfis, modelos instalados e estado do scheduler.
- `GET /v1/agents/runs`: histórico recente, opcionalmente filtrado por `agent_id`.
- `GET /v1/agents/runs/<id>`: estado e resultado integral de uma tarefa.
- `POST /v1/agents`: ações `create`, `update`, `delete` e `run`.

As rotas permanecem protegidas pelas verificações locais de Host, Origin e `X-IAlocal-Client` do Agent. O POST usa um contrato de ação explícito, em vez de expor endpoints arbitrários.

## Capacidade e concorrência

Não existe máximo artificial de perfis ou de tarefas pendentes. A quantidade real depende do espaço persistente e da capacidade do sistema.

A primeira implementação usa um único worker de inferência compartilhado. Isso mantém várias identidades e memórias independentes sem iniciar simultaneamente vários carregamentos de modelos no mesmo computador. As tarefas ficam em fila persistente, e a ordem é preservada. Se o Agent reiniciar, tarefas ainda enfileiradas são recuperadas; uma tarefa que estava em execução é marcada como interrompida, sem ser repetida automaticamente.

O contexto configurado em cada perfil é um teto desejado. Antes da execução, o Agent consulta os metadados do modelo e a estimativa conservadora de RAM disponível, aplica o menor contexto seguro e ajusta a reserva de saída. A memória antiga é reduzida para caber no contrato compartilhado de admissão de contexto; o arquivo completo continua salvo.

A concorrência adaptativa por RAM/VRAM e carga do runtime é uma evolução posterior. O serializador inicial é uma proteção operacional, não um limite de quantidade de agentes.

## Limites explícitos da primeira base

- O executor inicial é Ollama e cada execução é uma tarefa de texto.
- Ferramentas de sistema, execução de shell, escrita arbitrária de arquivos, navegação externa e chamadas a plugins não são concedidas nesta versão.
- O conteúdo das tarefas e as respostas são armazenados localmente para histórico e memória. A exclusão do perfil remove sua definição e memória; o histórico de execuções é preservado.
- Se o modelo for removido do Ollama, novas tarefas desse perfil são recusadas até que ele seja instalado novamente ou o perfil seja atualizado.
- A memória usada no contexto é uma janela recente e isolada por agente; o arquivo persistente mantém as entradas anteriores.

## Próximos blocos

A base deixa pontos de extensão claros para ferramentas com permissões declarativas, comunicação entre agentes, encaminhamento e delegação de subtarefas, memória semântica, streaming de eventos e scheduler adaptativo. Esses componentes devem ser introduzidos por gates próprios, mantendo o isolamento de perfil e a trilha de execução.
