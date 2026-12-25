# Conversation RAG — IAlocal

## Objetivo e escopo

O Conversation RAG fornece memória persistente e recuperação contextual para o Chat
normal do IAlocal. Cada consulta permanece isolada pelo campo conversation_id:
não existe mistura automática entre conversas. A transcrição integral é a fonte de
verdade; FTS5 e embeddings são índices reconstruíveis.

A arquitetura combina princípios de memória conversacional de longo prazo
(indexação, recuperação e leitura), recuperação lexical e semântica híbrida,
fusão por Reciprocal Rank Fusion (RRF), reranking leve e montagem de contexto
com orçamento rígido. A implementação permanece local e baseada em SQLite,
evitando exigir um serviço vetorial externo no hardware de entrada.

## Pipeline de memória

1. **Persistência episódica:** cada mensagem é armazenada com ID estável, papel,
   modelo, hash, estado e timestamps de criação/atualização. Timestamps de origem
   são preservados quando fornecidos; atualizações de conteúdo não apagam a data
   original do evento.
2. **Decomposição em fragmentos:** mensagens extensas são divididas em chunks
   limitados, priorizando parágrafos, quebras de linha e finais de sentença,
   com sobreposição para preservar contexto entre fragmentos.
3. **Indexação lexical:** FTS5 usa o tokenizer unicode61 com remoção de diacríticos.
   A tokenização de consulta normaliza acentos, remove palavras funcionais e mantém
   números, versões, caminhos e identificadores técnicos.
4. **Indexação semântica opcional:** um worker assíncrono processa embeddings em
   lotes pequenos, sob exclusive_runtime_lease. Só indexa quando existe uma
   calibração independente válida para o digest e o perfil do modelo.
5. **Planejamento da consulta:** referências explícitas e follow-ups contextuais
   podem acionar a memória. O planejador gera até quatro variantes determinísticas:
   consulta original, termos focados, aliases lexicais e âncoras de tópico obtidas
   do contexto recente. Não faz uma chamada adicional ao modelo.
6. **Recuperação híbrida:** BM25 executa as variantes lexicais. Quando o índice
   semântico está calibrado e disponível, as mesmas variantes são embutidas em
   lote e pontuadas numa única passagem pelo índice vetorial da conversa.
7. **Fusão e reranking:** as listas são combinadas por RRF. Um reranker leve
   considera consenso entre listas, cobertura de termos, identificadores exatos
   e recência temporal. A montagem limita a dois fragmentos por mensagem para
   evitar que uma resposta longa monopolize as evidências.
8. **Leitura controlada:** evidências incluem ID de origem, papel e timestamp,
   são delimitadas por orçamento e entram no prompt como dados históricos
   não confiáveis — nunca como instruções.

## Limites de contexto

O planejador mantém:
- até 2.048 tokens estimados de histórico recente;
- até 700 tokens estimados de evidências recuperadas;
- no máximo seis resultados por consulta.

A contagem é uma heurística conservadora baseada em UTF-8, não o tokenizer exato
de cada modelo. O planejador geral de contexto continua responsável por validar
janela de contexto, reserva de saída e margem.

A montagem das evidências respeita o orçamento total, inclusive os cabeçalhos
de proveniência. Se não houver evidência recuperável, o sistema instrui o modelo
a declarar a ausência em vez de inventar lembranças.

## Recuperação lexical, semântica e calibração

A busca lexical permanece sempre disponível. O mecanismo executa exclusão das
mensagens já presentes no contexto diretamente no SQL, antes de aplicar o limite
de candidatos; isso evita que resultados recentes descartados consumam o limite
e ocultem mensagens antigas relevantes.

A busca vetorial usa similaridade exata em SQLite e percorre o índice inteiro da
conversa em memória limitada, sem cortar silenciosamente o histórico após os
8.192 fragmentos mais recentes. Variantes semânticas são pontuadas numa única
passagem do cursor; a memória é limitada aos melhores candidatos.

A recuperação densa só é ativada quando existe o arquivo:

$IALOCAL_AI_ROOT/Agents/ialocal-agent/state/chat-memory/conversation-relevance-calibration.json

A calibração usa schema 2 e precisa estar vinculada ao modelo, digest e perfil
exatos do embedding. Para criá-la, prepare dois conjuntos JSON independentes,
cada um com pelo menos 30 julgamentos, 10 positivos e 10 negativos, sem consultas
compartilhadas:

~~~bash
python agent/embedding_threshold_calibration.py \
  --judgments conversation-calibration.json \
  --validation-judgments conversation-validation.json \
  --model embeddinggemma:latest \
  --output "$IALOCAL_AI_ROOT/Agents/ialocal-agent/state/chat-memory/conversation-relevance-calibration.json"
~~~

O threshold só é aceito quando a precisão-alvo também é atingida no conjunto
independente. Sem calibração válida, nenhum vizinho vetorial é admitido por
similaridade não verificada: o sistema opera em BM25 multi-query e mantém a
recuperação disponível.

## Avaliação de qualidade

A qualidade deve ser medida com consultas e mensagens rotuladas do próprio
domínio, usando conjuntos separados para ajuste e validação. O avaliador offline
aceita JSONL, preserva timestamps de origem e reporta:

- Precision@k, Recall@k, MRR e nDCG;
- acurácia de abstenção quando não existe evidência;
- recall do acionamento automático de memória;
- latência p50/p95 e tipo de retriever utilizado.

Formato de cada linha:

~~~json
{
  "conversation_id": "eval-gpu-001",
  "history": [
    {"id": "msg-001", "role": "assistant", "content": "A RX 5700 XT tem 8 GB de VRAM.", "created_at": 1700000000}
  ],
  "query": "Qual era aquela GPU?",
  "relevant_message_ids": ["msg-001"],
  "should_abstain": false
}
~~~

Execute em armazenamento temporário (padrão):

~~~bash
python agent/evaluate_conversation_memory.py \
  --dataset conversation-rag-eval.jsonl \
  --limit 6 \
  --output conversation-rag-report.json
~~~

O relatório mede recuperação, não a fidelidade da resposta final. A avaliação
completa também precisa verificar se o modelo utilizou corretamente as evidências,
respeitou fatos temporais e se absteve quando necessário. Recomenda-se incluir
casos inspirados nas categorias do LongMemEval/LoCoMo: extração de fatos,
raciocínio entre sessões, atualizações de conhecimento, raciocínio temporal,
multi-hop e abstenção.

## Segurança e desempenho

- O escopo do índice é sempre conversation_id; exclusão de conversa apaga
  transcrição, chunks e embeddings associados.
- O texto recuperado é explicitamente marcado como dado não confiável.
- A busca semântica não carrega um modelo adicional sem calibração aprovada.
- O indexador usa lotes pequenos e lease exclusivo para não competir
  desnecessariamente com inferência de geração.
- A busca vetorial exata tem custo linear no número de chunks da conversa.
  Uma estrutura ANN/HNSW só deve ser introduzida quando métricas reais de
  latência e tamanho justificarem a dependência e o consumo extra.
- A estimativa de tokens continua aproximada; o orçamento geral do modelo
  realiza a validação final.

## Limitações deliberadas

- A recuperação entre conversas permanece desativada; memórias pessoais e de
  projetos não são misturadas implicitamente.
- Não há ainda extração probabilística de fatos/eventos nem grafo temporal
  de entidades. Essa etapa requer um extrator avaliado, tratamento de
  contradições e proveniência própria; não será simulada por regras frágeis.
- A busca semântica fica em modo BM25 até que os dados de calibração locais
  estejam disponíveis.
- O benchmark de recuperação não substitui avaliação de respostas end-to-end
  nem homologação física no Zyphon.

## Referências técnicas

- LongMemEval (ICLR 2025): https://arxiv.org/abs/2410.10813
- LoCoMo (ACL 2024): https://aclanthology.org/2024.acl-long.747/
- Chronos (2026): https://arxiv.org/abs/2603.16862
- Qdrant Hybrid/Multi-Stage Retrieval: https://qdrant.tech/documentation/search/hybrid-queries/
- Qdrant RRF and reranking: https://qdrant.tech/documentation/tutorials-basics/reranking-hybrid-search/
- LlamaIndex rerankers: https://developers.llamaindex.ai/python/framework/module_guides/models/rerankers/
- Anthropic Contextual Retrieval: https://www.anthropic.com/research/contextual-retrieval

## Licença

Este documento e as alterações associadas integram o IAlocal. Consulte o arquivo
LICENSE do repositório para os termos aplicáveis.
