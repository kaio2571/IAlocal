# Conversation RAG — IAlocal

## Escopo

O Conversation RAG é um mecanismo do Chat normal do IAlocal, independente do
modelo de inferência selecionado. Nesta primeira entrega, a recuperação é
restrita à conversa atual; não há mistura automática entre conversas.

## Persistência

A fonte de verdade fica em:

`$IALOCAL_AI_ROOT/Agents/ialocal-agent/state/chat-memory/conversations.sqlite3`

O banco contém conversas, mensagens, fragmentos e vetores. O diretório é
criado com permissões privadas (0700) e o banco com 0600. A transcrição nunca
é substituída por resumo ou embedding. FTS5 e vetores podem ser reconstruídos
a partir das mensagens.

## Janela de contexto

O Conversation Memory Manager preserva todas as mensagens de sistema e a
mensagem atual do usuário. Das mensagens anteriores, mantém um sufixo contínuo
com orçamento máximo estimado de 2.048 tokens. A estimativa usa a mesma
heurística UTF-8 do planejador atual; portanto, não é uma contagem exata do
tokenizer de cada modelo. O planejador normal de contexto continua responsável
por validar janela total, saída e margem de segurança.

Quando a pergunta requer memória anterior, trechos recuperados são inseridos
como evidência não confiável em um orçamento separado limitado a 700 tokens.
A validação final do backend continua obrigatória.

## Recuperação seletiva

A busca só é executada quando a mensagem atual contém referências explícitas a
lembranças, decisões, valores ou tarefas anteriores. Se o histórico recente já
contém o contexto, os IDs dessas mensagens são excluídos dos resultados para
evitar duplicação. A recuperação usa FTS5/BM25 e, quando os vetores do modelo
de embedding estão disponíveis, similaridade vetorial exata com fusão por
reciprocidade de ranking. A pesquisa vetorial é limitada à conversa atual e
somente é habilitada quando existe um threshold validado por conjunto humano
independente, vinculado ao digest e ao perfil do modelo. Sem calibração válida,
a recuperação permanece lexical (BM25); os vizinhos vetoriais mais próximos
não são usados por padrão.

O arquivo de calibração é:
`$IALOCAL_AI_ROOT/Agents/ialocal-agent/state/chat-memory/conversation-relevance-calibration.json`.
Ele usa o schema 2 do calibrador semântico existente. Para criá-lo, prepare dois
arquivos JSON independentes com `{"judgments":[{"query":"...","text":"...","relevant":true}]}`,
cada um com pelo menos 30 exemplos, 10 positivos e 10 negativos; nenhuma consulta
pode aparecer nos dois conjuntos. Execute:

```bash
python agent/embedding_threshold_calibration.py \
  --judgments conversation-calibration.json \
  --validation-judgments conversation-validation.json \
  --model embeddinggemma:latest \
  --output "$IALOCAL_AI_ROOT/Agents/ialocal-agent/state/chat-memory/conversation-relevance-calibration.json"
```

O threshold só é aceito após atingir a precisão-alvo também no conjunto
independente. As linhas de embedding são cacheadas por modelo, digest e perfil;
uma atualização do modelo invalida o cache sem reaproveitar vetores antigos.

## Embeddings

O modelo padrão continua sendo `embeddinggemma:latest`, configurável por
`IALOCAL_CONVERSATION_EMBEDDING_MODEL` ou `IALOCAL_EMBEDDING_MODEL`.
Com calibração válida, um worker em segundo plano processa fragmentos pendentes
em lotes pequenos e adquire `exclusive_runtime_lease`. Sem calibração válida,
o worker não carrega o modelo de embedding nem constrói o índice vetorial. Se o
runtime estiver ocupado ou o serviço de embedding indisponível, o worker tenta
novamente; a recuperação lexical permanece disponível e o Chat não falha.

## Streaming e exclusão

Mensagens do usuário e histórico recebido são persistidos com IDs estáveis.
A resposta do assistente é gravada em lotes de 2.048 caracteres, sem uma
transação por token. Ao concluir, o conteúdo final é reconciliado e indexado;
se a geração for interrompida, o conteúdo parcial recebe estado `interrupted`.
Excluir a conversa também remove transcrições, fragmentos, embeddings,
vínculos de tarefa e associações atribuíveis.

## Limitações desta entrega

- A contagem de 2.048 tokens é uma estimativa conservadora, não contagem exata
  específica do modelo.
- O índice semântico usa busca exata em SQLite; HNSW poderá ser adicionado
  quando o número real de fragmentos justificar o custo de manutenção.
- A memória entre conversas permanece desativada por padrão.
- O histórico visual do frontend continua usando seu armazenamento local
  existente; este banco é a cópia persistente do backend usada pelo RAG.
