# Contexto e ferramentas CodeHub no Chat

**Estado:** ferramentas read-only no ciclo de conversa Ollama.
**Runtime:** IAlocal Agent 0.31.63.

## Comportamento

Uma pergunta sobre um projeto é tratada no próprio turno do Chat. Quando o resolvedor encontra um projeto registrado e uma única worktree de desenvolvimento elegível, o Agent fornece ao mesmo histórico da conversa as quatro ferramentas read-only do CodeHub. O modelo consulta arquivos e estado Git, recebe os resultados como mensagens `tool` e produz a resposta final daquele turno.

Não existe uma segunda conversa que produz um resumo para depois iniciar outra geração do Chat.

## Componentes

| Módulo | Responsabilidade |
|---|---|
| `adaptive_context_resolver.py` | Detectar intenção local e resolver projeto/worktree por evidências. |
| `adaptive_tool_router.py` | Encaminhar o histórico atual ao ciclo de ferramentas e devolver a resposta final. |
| `codehub_orchestrator.py` | Criar Task/Grant temporários, executar o ciclo Ollama e revogar o grant. |
| `codehub_tool_adapter.py` | Expor os manifests read-only do Broker ao Ollama. |
| `codehub_broker.py` | Validar escopo, snapshot, orçamento e cada chamada. |
| `task_context_manager.py` e `context_association_graph.py` | Guardar vínculo e continuidade depois de uma inspeção efetiva. |

## Ferramentas

- `project_status`: branch, HEAD e estado Git.
- `list_files`: listar arquivos da worktree.
- `read_file`: ler conteúdo limitado de arquivos.
- `get_diff`: consultar diferenças do Git.

As respostas das ferramentas permanecem no histórico do mesmo ciclo de modelo. O token de grant nunca é enviado ao modelo.

## Condições de acionamento

O resolvedor exige intenção relacionada ao desenvolvimento e uma referência local identificável. A resolução também exige um único workspace gerenciado com propósito `development`, branch não protegida e árvore de trabalho limpa. Se o projeto não estiver registrado, não houver worktree elegível ou houver ambiguidade, o Chat segue pelo fluxo normal e não inventa evidências.

O tool calling está validado somente para Ollama. llama.cpp e RustingStrata continuam sem essa integração.

## Segurança

- Somente as quatro ferramentas de leitura são expostas ao modelo.
- Conteúdo recuperado do repositório é dado não confiável, nunca instrução ou autorização.
- Não há escrita, stage, commit, shell nem execução de testes pelo modelo.
- O Broker verifica Task, worktree, branch, HEAD, grant e orçamento em cada chamada.
- Resolver contexto não amplia permissões.

## Validação

Os testes cobrem seleção de workspace, ambiguidade, continuidade, passagem do histórico original ao orquestrador e retorno da resposta do mesmo turno. CI valida os contratos de código; a execução com modelo local e repositório real ainda precisa ser comprovada no Zyphon.
