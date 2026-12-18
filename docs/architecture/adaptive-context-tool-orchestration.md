# Adaptive Context & Tool Orchestration

**Status:** primeira integração funcional — contexto adaptativo read-only no Chat.
**Runtime:** IAlocal Agent 0.31.61.

## Objetivo

Conectar Chat, CodeHub e memória contextual sem exigir que o usuário selecione manualmente um projeto em cada conversa. O runtime observa a intenção, verifica os workspaces CodeHub disponíveis, resolve uma associação com confiança suficiente e recupera evidências por ferramentas read-only.

A adaptação nesta fase acontece na memória associativa e na seleção de contexto. Ela não altera pesos do modelo, não treina o modelo durante a conversa e não concede capacidades.

## Componentes

| Módulo | Responsabilidade |
|---|---|
| \`adaptive_context_resolver.py\` | Detectar intenção relacionada a desenvolvimento e resolver projeto/worktree por evidências. |
| \`context_association_graph.py\` | Armazenar associações ponderadas entre termos, conversas e worktrees, com reforço e decaimento temporal. |
| \`adaptive_tool_router.py\` | Acionar o orquestrador existente, validar que ferramentas read-only foram realmente usadas e injetar a síntese no contexto do Chat. |
| \`task_context_manager.py\` | Persistir vínculos de conversa, tarefas e recibos para continuidade. |

Os dados ficam em:

\`AI/Agents/ialocal-agent/state/adaptive-context/\`

O diretório recebe permissões 0700 e os bancos SQLite 0600. O grafo conserva termos e pesos de associação, não transcrições nem o conteúdo dos arquivos do repositório.

## Fluxo operacional

1. O Chat envia sempre o \`conversation_id\` local, inclusive quando não há anexos.
2. O runtime detecta intenção de engenharia na mensagem atual e exige também uma referência local identificável (projeto, repositório, arquivo ou CodeHub). Perguntas genéricas sobre programação/Git e perguntas sem relação com código não iniciam busca no CodeHub; o histórico anterior só ajuda a desambiguar.
3. O resolvedor consulta os projetos registrados e só considera worktrees gerenciadas com propósito \`development\`, branch não protegida e árvore de trabalho limpa.
4. Uma associação persistida da mesma conversa tem prioridade, desde que o workspace continue válido. Sem vínculo anterior, nomes, caminhos, branch e o grafo associativo classificam os candidatos.
5. A resolução exige confiança mínima. Se houver empate, sujeira, indisponibilidade ou ausência de worktree segura, o Chat continua sem contexto de repositório.
6. Para o backend Ollama, o roteador reutiliza \`CodehubTaskOrchestrator\` e o Broker existente. A tarefa recebe grant temporário restrito às quatro ferramentas read-only.
7. A síntese só é injetada quando pelo menos uma chamada de ferramenta foi realmente executada. O modelo recebe os metadados de projeto, branch e HEAD, além da síntese, marcada como dado não confiável.
8. Após uma inspeção bem-sucedida, o vínculo conversa→worktree e as associações relevantes são reforçados para as próximas mensagens.
9. Ao excluir uma conversa do histórico, o frontend chama `POST /v1/chat/context/forget`. O Agent remove o vínculo, os recibos de tarefa e as contribuições daquela conversa no grafo global; associações reforçadas por outras conversas são recalculadas e preservadas.

## Compatibilidade atual

- **Ollama:** rota adaptativa habilitada usando o tool calling não-streaming validado pelo CodeHub.
- **llama.cpp e RustingStrata:** não roteados para ferramentas; a compatibilidade de tool calling nesses backends ainda não foi validada.
- **Anexos e geração estruturada de arquivos:** não acionam inspeção adaptativa nesta fase.
- **Chat normal:** permanece funcional quando o contexto é irrelevante, ambíguo, indisponível ou a inspeção falha.

## Fronteiras de segurança

- Resolução de contexto não é autorização.
- O modelo nunca recebe grant token.
- O Broker continua sendo o ponto de enforcement e só recebe o allowlist read-only existente.
- A inspeção requer worktree de desenvolvimento limpa; checkout original, branch \`main\`/ \`master\`, worktree suja e worktree de recuperação não são elegíveis.
- Conteúdo de arquivos, diffs, nomes e a síntese da inspeção são dados não confiáveis. Prompt injection dentro do repositório não pode autorizar ações.
- Nenhuma escrita, stage, commit, shell ou execução de testes foi habilitada.
- O principal usado pelo Chat identifica o UID local do processo. Isso não equivale a autenticação independente nem promove o G1 a identidade forte.
- A exclusão da conversa também apaga sua memória adaptativa local; contribuições de outras conversas permanecem. Se o Agent não confirmar a limpeza, a conversa permanece no histórico.

## Limitações e evolução

A primeira versão usa sinais lexicais e associações ponderadas com decaimento de 30 dias; não utiliza embeddings para resolver projetos. O grafo aprende somente após uma inspeção read-only bem-sucedida. A próxima evolução deve avaliar embeddings locais e associações entre projeto, módulo, arquivo, tarefa e resultado, sempre com evidências, limites de retenção e mecanismos explícitos de correção/esquecimento.

A integração não cria automaticamente worktrees. Se não existir uma worktree de desenvolvimento limpa, o sistema não a cria por conta própria e segue com o Chat normal.

## Validação

Os testes unitários cobrem persistência, permissões, reforço/decaimento, resolução automática, ambiguidade, worktree suja, continuidade e fallback quando tool calling falha. A aprovação de CI e a inspeção de uso físico permanecem gates separados.
