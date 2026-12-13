# Runtime de agentes — conversa compartilhada

**Contrato vigente:** Agent 0.31.31 · manifesto 1.0.37.

## Modelo de interação

A página **Conversa compartilhada** é o único ponto de entrada para trabalhar com agentes no IAlocal. O usuário envia uma solicitação; o runtime prepara a equipe, divide o objetivo, executa as atribuições, compartilha relatórios no quadro da sessão, faz revisão cruzada e consolida uma resposta.

Não há interface nem API pública para criar, editar, selecionar, executar, limpar ou excluir agentes individuais. Os cinco papéis abaixo são componentes internos administrados pelo runtime:

| Papel interno | Responsabilidade |
|---|---|
| Coordenador | Planejamento, distribuição de tarefas e síntese final. |
| Pesquisador Técnico | Pesquisa, análise de evidências e validação de hipóteses. |
| Engenheiro de Software | Arquitetura, implementação, código e artefatos. |
| Analista de Hardware e Recursos | CPU, RAM, VRAM, modelos disponíveis e capacidade local. |
| Auditor de Qualidade e Segurança | Revisão adversarial, riscos, inconsistências e lacunas. |

O Coordenador escolhe as atribuições com base no pedido e nos especialistas disponíveis. A execução paralela é limitada automaticamente por CPU, RAM e VRAM conhecidas; na ausência de métricas confiáveis, o runtime adota execução serial conservadora.

## Fluxo de uma sessão

1. **Bootstrap:** a interface verifica o Agent e solicita a preparação idempotente da equipe interna.
2. **Planejamento:** o Coordenador transforma a solicitação em subtarefas. Uma política determinística cobre respostas de planejamento inválidas.
3. **Execução:** os especialistas recebem o pedido original e suas atribuições específicas. O runtime aplica concorrência adaptativa.
4. **Quadro compartilhado:** planos, relatórios, falhas e mensagens de cada etapa são registrados na sessão.
5. **Revisão cruzada:** o Auditor compara os relatórios, procura contradições, riscos e afirmações sem evidência.
6. **Síntese:** o Coordenador consolida a resposta. Se a síntese falhar, o runtime persiste os relatórios e gera uma saída de contingência; a sessão fica marcada como parcial.

A colaboração é mediada pelo quadro persistente da sessão, não por um canal livre e ilimitado entre todos os modelos. O pedido original é disponibilizado aos especialistas; os relatórios são compartilhados explicitamente com o Auditor e o Coordenador na etapa de revisão e síntese. O histórico permite abrir sessões anteriores no mesmo dispositivo.

## Migração para o modo exclusivo

O primeiro bootstrap após a atualização executa AgentWorkspace.migrate_to_team_only():

- garante os cinco papéis internos;
- remove perfis personalizados antigos, configurações manuais, memórias e execuções individuais;
- normaliza os cinco papéis aos presets do runtime, desativa memória privada e ferramentas de memória individual e remove seu estado técnico/execuções antigas;
- mantém intactos os arquivos de sessões compartilhadas em AI/Agents/Teams;
- registra a conclusão em AI/Agents/Teams/team-only-migration-v1.json para não repetir a limpeza.

A migração é idempotente. Se ocorrer uma falha antes da gravação do marcador, a operação poderá ser repetida. Os pesos, manifestos e blobs de modelos Ollama não são acessados nem removidos por essa migração. Os diretórios privados Registry, Instances e Teams continuam sob as proteções de permissões e sandbox do Agent.

## Persistência

- AI/Agents/Registry/<agent-id>.json: identidades internas dos cinco papéis.
- AI/Agents/Instances/<agent-id>/: estado técnico utilizado internamente durante a execução, incluindo registros de chamadas dos modelos.
- AI/Agents/Teams/<session-id>.json: pedido original, plano, participantes, concorrência efetiva, relatórios, mensagens mediadas, revisão, síntese e falhas. Este é o histórico persistente compartilhado entre os papéis.
- AI/Agents/Teams/team-only-migration-v1.json: marcador de migração, sem conteúdo de conversas.

As sessões compartilhadas não são apagadas pela migração nem pela atualização normal do Agent. Os papéis internos não mantêm memórias independentes: a conversa compartilhada é a fonte de contexto persistente.

## API pública do runtime de equipe

| Método | Rota | Função |
|---|---|---|
| POST | /v1/agents/team/bootstrap | Garante os papéis internos e executa a migração legada idempotente. Aceita apenas objeto JSON vazio. |
| POST | /v1/agents/team/run | Executa uma sessão para um único pedido. A interface não escolhe a concorrência; o runtime usa auto. |
| GET | /v1/agents/team/sessions | Lista as sessões compartilhadas recentes. |
| GET | /v1/agents/team/sessions/<id> | Recupera o quadro e a resposta de uma sessão. |

As antigas rotas públicas de registro, CRUD, memória e execução individual foram removidas da allowlist HTTP e da política de preflight CORS. Rotas com prefixo não são aceitas por conveniência: somente os caminhos explícitos acima estão autorizados.

## Segurança e limites

- O Agent permanece vinculado a loopback e exige origem e cabeçalho de cliente autorizados.
- As operações de escrita continuam dentro das raízes explicitamente liberadas no sandbox systemd.
- Arquivos são gravados com permissões privadas, escrita atômica e limites de tamanho.
- A API não fornece shell arbitrário, execução livre de código pelo modelo ou acesso genérico à rede.
- Uma falha de especialista não apaga relatórios já concluídos. A síntese de contingência deixa claro quando não houve consolidação completa.

## Validação

agent/tests/test_agents_runtime.py cobre o runtime e a migração idempotente, incluindo remoção do perfil legado, limpeza de memórias isoladas, preservação do histórico compartilhado e retenção de memória criada depois da migração.

agent/tests/test_agent.py cobre bootstrap, execução e recuperação de sessões, allowlist das rotas e rejeição das rotas antigas.

tests/ia-roadmap-integration.browser.py verifica que a página expõe somente a conversa compartilhada, executa uma sessão, recupera histórico, não chama a API de perfis e mantém o chat desabilitado quando o bootstrap falha.