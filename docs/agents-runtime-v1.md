# Agentes locais — primeira base operacional

Este documento descreve a primeira implementação executável do workspace de agentes do IAlocal.

## O que já funciona

Cada agente possui um perfil próprio com nome, especialidade, descrição, instruções permanentes, modelo Ollama selecionado, temperatura, contexto, limite de saída, política de memória e ferramentas autorizadas.

O usuário pode criar, editar, excluir e executar perfis na página **Agentes**. Cada execução concluída registra entrada, saída, modelo, ferramentas utilizadas, métricas e timestamps. Os fatos e as últimas interações ficam isolados por agente. As últimas mensagens são limitadas em bytes para caber no orçamento de contexto; fatos relevantes são selecionados para cada tarefa em vez de inserir toda a memória no prompt. Limpar a memória não apaga o histórico de execuções concluídas.

O registro não impõe um número máximo configurado de agentes. A capacidade prática é determinada pelo armazenamento local. O tamanho de contexto/memória de cada agente é validado para evitar arquivos de estado descontrolados.

## Persistência

Os dados são escritos dentro do workspace de IA:

- `AI/Agents/Registry/<agent-id>.json`: definição do perfil.
- `AI/Agents/Instances/<agent-id>/memory.json`: fatos e contexto conversacional recente.
- `AI/Agents/Instances/<agent-id>/runs/<timestamp>-<run-id>.json`: histórico de execuções.

Diretórios são criados com permissão privada (0700) e arquivos com permissão 0600. O runtime verifica primeiro o modo efetivo do filesystem e só chama `chmod` quando o modo privado ainda não está aplicado; isso evita falhas desnecessárias em volumes montados que já apresentam as máscaras 0700/0600, mas não implementam `chmod`. Se o filesystem não conseguir garantir esses modos, a gravação é bloqueada com um erro específico. Escritas usam arquivo temporário, `fsync` e substituição atômica. Os dados ficam fora da pasta do aplicativo que é substituída durante atualizações regulares do Agent.

O serviço do Agent mantém `ProtectSystem=strict` e `ProtectHome=read-only`. O instalador cria `Agents/Registry` e `Agents/Instances` antes de iniciar o serviço e libera escrita apenas nesses dois diretórios para o workspace dos agentes via `ReadWritePaths`. O diretório pai `Agents` é preparado pelo instalador com modo privado `0700` antes da criação da unidade. Ele permanece fora de `ReadWritePaths`, evitando que o processo do Agent possa alterar a árvore que também contém seu próprio aplicativo. Isso é necessário porque o runtime valida e protege o modo do pai antes de acessar o registro; se o pai não estiver privado, uma tentativa de `chmod` dentro do sandbox seria bloqueada por `ProtectSystem=strict`. O instalador só chama `chmod` quando o modo não está correto, verifica o resultado e rejeita links simbólicos. A correção está no Agent **0.31.27**; a interface exige essa versão mínima.

## Cinco agentes predefinidos

Na primeira conexão compatível, se o registro estiver vazio, o IAlocal instala automaticamente cinco perfis locais:

| Perfil | Responsabilidade principal |
| --- | --- |
| Coordenador | Planejamento, decomposição de objetivos, dependências e critérios de conclusão. |
| Pesquisador Técnico | Investigação técnica, separação entre evidência e hipótese e experimentos verificáveis. |
| Engenheiro de Software | Arquitetura, contratos, código, testes, concorrência e persistência. |
| Auditor de Qualidade e Segurança | Revisão adversarial, análise de risco, severidade e regressões. |
| Analista de Hardware e Recursos | Compatibilidade de modelos, CPU, RAM, VRAM, armazenamento e concorrência. |

A instalação é idempotente: o identificador `preset_id` é persistido no perfil, e recarregar a página não cria cópias. O botão **Instalar 5 agentes** instala apenas os perfis predefinidos ausentes e preserva agentes personalizados. O endpoint local é `POST /v1/agents/presets/install`.

A versão mínima do Agent para esta interface é **0.31.24**. A página consulta `GET /health` antes de usar o workspace e informa a versão quando o Agent está desatualizado. Falhas de rede local, incompatibilidade de API e erros HTTP são apresentados separadamente.

## Execução e ferramentas

A versão inicial usa o caminho de inferência Ollama já existente no Agent. O modelo é selecionado a partir dos modelos locais marcados como prontos; o perfil pode escolher um modelo específico ou usar `auto`.

O protocolo de execução exige uma resposta estruturada do modelo: conclusão final ou solicitação de uma ferramenta. O servidor verifica novamente a permissão de cada chamada antes de executá-la. As ferramentas disponíveis são:

| Ferramenta | Capacidade |
| --- | --- |
| `system_status` | Leitura de CPU, memória e GPUs detectadas. |
| `model_inventory` | Consulta aos modelos locais prontos no Ollama. |
| `memory_search` | Busca nos fatos persistidos daquele agente. |
| `remember` | Salva um fato curto na memória daquele agente. |

Não existe executor de shell arbitrário, execução de código fornecido pelo modelo, acesso de rede ou escrita em caminhos livres. Ferramentas de memória só podem ser ativadas quando a memória do perfil estiver habilitada.

O mesmo modelo instalado pode servir a vários perfis; os pesos continuam sob gestão do Ollama e não são copiados por agente.

## API local

A interface usa as rotas loopback autenticadas pelo cabeçalho de cliente existente:

| Método | Rota | Operação |
| --- | --- | --- |
| GET | `/v1/agents` | Lista perfis, localização do registro e ferramentas conhecidas. |
| POST | `/v1/agents` | Cria um perfil. |
| GET | `/v1/agents/<id>` | Lê perfil, memória e execuções recentes. |
| POST | `/v1/agents/<id>/update` | Atualiza campos permitidos do perfil. |
| POST | `/v1/agents/<id>/run` | Executa uma tarefa com o modelo e as ferramentas permitidas. |
| GET | `/v1/agents/<id>/runs` | Lista execuções recentes. |
| POST | `/v1/agents/<id>/memory/clear` | Limpa fatos e contexto, preservando execuções. |
| POST | `/v1/agents/<id>/delete` | Exclui perfil, instância, memória e histórico. |

O identificador de agente é um UUID hexadecimal de 32 caracteres. O backend rejeita IDs fora do formato e nomes de ferramentas que não façam parte da lista permitida.

## Limites conhecidos da versão 1

- Execução de tarefa está integrada ao Ollama. O modelo selecionado pelo perfil precisa estar pronto no runtime.
- O adaptador `llama.cpp` ainda não foi ligado ao protocolo de agentes; a base não o apresenta como compatível.
- A execução é acionada pelo usuário. Agendamento, agentes sempre ativos, coordenação multiagente e delegação entre agentes ainda não fazem parte desta base.
- A interface apresenta o resultado após a conclusão da solicitação; streaming incremental específico para tarefas de agente será uma evolução posterior.
- O contexto conversacional recente é limitado por bytes e quantidade de mensagens. O histórico de execução é gravado em arquivos individuais.
- A capacidade de inferência e a concorrência continuam dependentes do runtime e dos recursos locais.

## Benchmark de 10.000 passos

O benchmark `agent/benchmarks/agents_runtime_benchmark.py` executa 10.000 operações no workspace persistente, distribuídas entre os cinco perfis, em 100 blocos de 100 passos. A cada checkpoint verifica:

- quantidade esperada de execuções e integridade do histórico;
- isolamento de memória por agente e limites de fatos/contexto;
- permissões privadas de diretórios e arquivos;
- recuperação de protocolo limitada a uma tentativa.

Cada bloco injeta uma resposta JSON malformada na primeira chamada de uma execução; o runtime deve solicitar uma correção de protocolo e concluir sem entrar em loop. O benchmark registra latência p50/p95, throughput, falhas injetadas/recuperadas e invariantes por checkpoint. O relatório JSON é guardado como artefato do workflow.

**Limite de interpretação:** o benchmark usa um callback determinístico de modelo simulado. Ele mede o runtime, persistência, memória, histórico e protocolo de ferramentas; não mede a qualidade semântica do Qwen nem o desempenho de inferência real de Ollama/GPU. Para medir inferência real é necessário um benchmark separado no Zyphon com modelo e parâmetros fixados.

Execução local:

```bash
python agent/benchmarks/agents_runtime_benchmark.py \
  --steps 10000 --checkpoint 100 \
  --report /tmp/agents-runtime-benchmark-10k.json
```

## Testes

`agent/tests/test_agents_runtime.py` cobre criação, atualização, exclusão, armazenamento privado, registro sem teto configurado, isolamento/limpeza de memória, ciclo de ferramentas simulado, bloqueio de ferramentas não autorizadas, validação do executor e rejeição de symlinks.

`agent/tests/test_environment_provisioner.py` confirma que `agents_runtime.py` faz parte do pacote do Agent distribuído pelo instalador e atualizador.

## Licença

O novo módulo integra o projeto e segue a licença declarada no arquivo raiz `LICENSE` do repositório (GNU GPL versão 2). Esta documentação não altera a licença do projeto.
