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

O serviço do Agent mantém `ProtectSystem=strict` e `ProtectHome=read-only`. O instalador cria `Agents/Registry`, `Agents/Instances` e `Agents/Teams` antes de iniciar o serviço e libera escrita apenas nesses diretórios privados via `ReadWritePaths`. O diretório pai `Agents` é preparado pelo instalador com modo privado `0700` antes da criação da unidade e permanece fora de `ReadWritePaths`, evitando que o processo do Agent possa alterar a árvore que também contém seu próprio aplicativo. O instalador só chama `chmod` quando o modo não está correto, verifica o resultado e rejeita links simbólicos. A correção do sandbox está no Agent **0.31.27**; a colaboração e as sessões de equipe são fornecidas pelo Agent **0.31.28**. A recuperação de síntese, maior orçamento de saída e roteamento de tarefas de software foram adicionados no Agent **0.31.29**. A validação/repetição automática de HTML completo e o diagnóstico detalhado de síntese foram adicionados no Agent **0.31.30**.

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

A versão mínima do Agent para esta interface é **0.31.30**. A página consulta `GET /health` antes de usar o workspace e informa a versão quando o Agent está desatualizado. Falhas de rede local, incompatibilidade de API e erros HTTP são apresentados separadamente.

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

## Conversa colaborativa de equipe

A versão 2 acrescenta uma caixa única de conversa em equipe à página **Agentes**. O usuário envia um único pedido; o runtime coordena o trabalho e devolve uma resposta consolidada com o histórico da colaboração.

Fluxo executado pelo runtime:

1. **Planejamento:** o Coordenador usa Ollama para transformar o pedido em subtarefas e selecionar especialistas presentes no registro. O plano só aceita IDs existentes e únicos. Se o JSON ou as atribuições forem inválidos, a equipe usa uma política determinística baseada nas especialidades.
2. **Execução especializada:** cada especialista recebe o pedido original completo como contexto comum mais sua atribuição específica. Tarefas independentes podem executar em paralelo, mas apenas dentro do limite calculado a partir de CPU lógica, RAM disponível, VRAM livre observada e utilização da GPU.
3. **Quadro compartilhado:** os relatórios concluídos são enviados ao Coordenador e persistidos na sessão. Falhas individuais são preservadas como falhas parciais; relatórios válidos não são descartados.
4. **Revisão cruzada:** o Auditor recebe os relatórios e as falhas, procura contradições, lacunas e afirmações sem evidência e envia a revisão ao Coordenador.
5. **Síntese:** o Coordenador recebe pedido, plano, relatórios, falhas e revisão e produz uma única resposta em português.

A comunicação entre agentes é mediada pelo quadro da sessão. Não é um chat livre, ilimitado ou sempre ativo entre modelos. As memórias individuais continuam isoladas; somente o pedido e os relatórios explicitamente registrados são compartilhados com os participantes autorizados.

### Recuperação da síntese e tarefas de software

A síntese do Coordenador recebe um orçamento de saída próprio e limitado, sem depender do valor reduzido configurado no perfil individual. Se a geração final ainda falhar, a API não descarta os resultados nem transforma a sessão em erro HTTP: persiste uma sessão `partial`, inclui uma resposta de contingência com os relatórios concluídos e marca `finalization_mode=fallback_reports`. A interface carrega a síntese de contingência, os relatórios e a revisão no quadro da colaboração.

Para pedidos que envolvem HTML, jogos, sites, scripts ou código, o planejador deve incluir o Engenheiro de Software; o runtime também aplica essa regra quando o plano do modelo o omite. O Auditor fica reservado à etapa de revisão e não compete como especialista executor. A tarefa de software recebe um orçamento de saída maior e o relatório do Engenheiro é preservado com limite ampliado para não perder o artefato gerado.


### Concorrência adaptativa

A opção **Automático · conforme hardware** calcula um teto a partir de CPU, RAM livre, VRAM livre observada e utilização da GPU. Quando a telemetria está incompleta ou não comprova VRAM livre, o modo automático usa uma execução por vez. O usuário pode escolher um teto menor; o runtime nunca executa mais de quatro especialistas simultaneamente. O teto escolhido é apenas um máximo e pode ser reduzido pelo hardware.

O mesmo modelo Ollama é reutilizado pelos perfis; os pesos não são copiados por agente. A concorrência é limitada porque várias inferências simultâneas aumentam a pressão sobre RAM, VRAM e contexto.

### Persistência da equipe

- `AI/Agents/Teams/<session-id>.json`: pedido original, plano, participantes, limite de concorrência efetivo, relatórios, mensagens mediadas, revisão, síntese e falhas.
- `AI/Agents/Instances/<agent-id>/runs/`: cada execução do especialista, auditor e Coordenador também permanece no histórico individual do perfil.
- A pasta privada `Agents/Teams` é criada pelo instalador e autorizada explicitamente em `ReadWritePaths`; as proteções systemd permanecem ativas.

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
| POST | `/v1/agents/team/run` | Executa planejamento, especialistas, revisão e síntese para um único pedido. |
| GET | `/v1/agents/team/sessions` | Lista conversas colaborativas recentes. |
| GET | `/v1/agents/team/sessions/<id>` | Recupera o quadro e a resposta de uma conversa. |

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

`agent/tests/test_agents_runtime.py` cobre criação, atualização, exclusão, armazenamento privado, registro sem teto configurado, isolamento/limpeza de memória, ciclo de ferramentas simulado, bloqueio de ferramentas não autorizadas, validação do executor, rejeição de symlinks e execução colaborativa completa (planejamento, especialistas, revisão, síntese, concorrência adaptativa e histórico persistente).

`agent/tests/test_environment_provisioner.py` confirma que `agents_runtime.py` faz parte do pacote do Agent distribuído pelo instalador e atualizador.

## Licença

O novo módulo integra o projeto e segue a licença declarada no arquivo raiz `LICENSE` do repositório (GNU GPL versão 2). Esta documentação não altera a licença do projeto.
