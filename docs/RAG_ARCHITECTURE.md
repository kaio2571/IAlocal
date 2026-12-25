# Arquitetura RAG Profissional do IAlocal

O pipeline de **Retrieval-Augmented Generation (RAG)** do IAlocal combina busca lexical, busca vetorial híbrida, chunking estrutural por AST, enriquecimento contextual determinístico, reordenação em dois estágios com diversificação MMR e mitigação de *Lost-in-the-Middle* — mantendo a filosofia **100% local e stdlib-only (Python 3.10+)**.

---

## Fundamentos científicos implementados

| Técnica | Módulo no IAlocal | Referência científica | Papel no pipeline |
|---|---|---|---|
| **BM25 Lexical + FTS5** | `project_rag.py`, `conversation_memory.py` | Robertson & Zaragoza (2009), *The Probabilistic Relevance Framework: BM25 and Beyond* | Baseline determinístico de alta precisão para identificadores, códigos, versões e termos exatos |
| **Reciprocal Rank Fusion (RRF)** | `retrieval_fusion.py` | Cormack, Clarke & Buettcher (SIGIR 2009), *Reciprocal Rank Fusion Outperforms Condorcet and Individual Rank Learning Methods* | Combina rankings heterogêneos (lexical + vetorial HNSW) via `sum(w_i / (60 + rank_i))` sem sensibilidade a escala |
| **Structure-Aware / AST Chunking** | `rag_chunking.py` | *cAST / Structure-Aware Code RAG* | Divide código Python via `ast` por classes, funções e métodos (preservando decorators e linhas exatas), JS/TS/Rust/Go por declarações e Markdown pela hierarquia de títulos |
| **Contextual Retrieval** | `rag_chunking.py`, `project_rag.py` | Anthropic (2024), *Contextual Retrieval* | Anexa cabeçalho estrutural determinístico (`path`, `lang`, `symbol`, `lines`) a custo zero de LLM antes da indexação BM25/vetorial, desambiguando trechos curtos |
| **Cross-Encoder + MMR** | `rag_reranker.py` | Carbonell & Goldstein (SIGIR 1998), *The Use of MMR, Diversity-Based Reranking for Reordering Documents* | Suporte plugável a Cross-Encoder local (`/v1/rerank`) com timeout estrito (1,5 s) + seleção MMR para eliminar duplicatas mantendo relevância |
| **Lost-in-the-Middle Reordering** | `rag_reranker.py` | Liu et al. (TACL 2024), *Lost in the Middle: How Language Models Use Long Contexts* | Posiciona as evidências de maior relevância no **início e no fim** da janela de contexto (`[0, 2, 4, ..., 5, 3, 1]`), onde LLMs locais têm maior atenção |
| **Adaptive-RAG Gating** | `conversation_memory.py` | Jeong et al. (NAACL 2024), *Adaptive-RAG: Learning to Adapt Retrieval-Augmented Large Language Models through Question Complexity* | Aciona a memória em referências multilíngues (PT/EN/ES) e perguntas sobre o projeto/ambiente, abstendo-se em saudações/chitchat e perguntas genéricas |

---

## Benchmark reprodutível (offline)

Execute a qualquer momento sem depender de rede ou GPU:

```bash
python3 agent/rag_benchmark.py
```

### Resultados medidos (`24` documentos multilíngues PT/EN/código + distratores quase-duplicados, `12` consultas rotuladas)

| Configuração | Recall@3 | Recall@5 | MRR | nDCG@5 | Diversidade@5 | Edge-Hit (LITM) | Latência média |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1. BM25-only (baseline) | 0.6250 | 0.6250 | 0.5694 | 0.5781 | 0.8444 | 0.5833 | 0.514 ms |
| 2. Contextual BM25 (Anthropic 2024) | 0.7500 | 0.7500 | 0.6944 | 0.6937 | 0.8556 | 0.7500 | 0.851 ms |
| 3. Hybrid RRF (BM25 + Dense) | **0.8333** | **0.9167** | 0.6806 | 0.7486 | 0.9000 | 0.5000 | 0.805 ms |
| 4. Hybrid + Contextual + MMR + Lost-in-the-Middle | 0.7917 | **0.9167** | **0.7153** | **0.7588** | **0.9500** | **0.7500** | 1.204 ms |

**Principais conclusões medidas:**
- **Contextual Retrieval** sozinho elevou o `Recall@5` de `0.6250` para `0.7500` (**+20%**) e o `MRR` de `0.5694` para `0.6944` (**+22%**) ao desambiguar trechos curtos de código.
- **Hybrid RRF** elevou o `Recall@5` para `0.9167` (**+46,7%** sobre BM25 puro) ao recuperar consultas parafraseadas e bilíngues (PT ↔ EN).
- **MMR + Lost-in-the-Middle** levou a **Diversidade@5** ao maior patamar (`0.9500`, eliminando desperdício de janela com cópias quase idênticas) e elevou o **Edge-Hit** de `0.5000` para `0.7500` (**+33,3%**) mantendo latência de ~`1,1 ms` por consulta.

---

## Configuração e variáveis de ambiente

| Variável | Padrão | Descrição |
|---|---|---|
| `IALOCAL_SEMANTIC_RETRIEVAL` | `1` (ativo) | Busca híbrida em anexos e memória de conversa; defina `0` para forçar modo somente lexical |
| `IALOCAL_PROJECT_SEMANTIC_RETRIEVAL` | `1` (ativo) | Busca híbrida no RAG de repositório; defina `0` para somente BM25 |
| `IALOCAL_EMBEDDING_MODEL` | `embeddinggemma:latest` | Modelo de embeddings servido pelo Ollama local em loopback |
| `IALOCAL_DEFAULT_SEMANTIC_THRESHOLD` | `0.62` | Limiar padrão calibrado quando não há arquivo `conversation-relevance-calibration.json` customizado |
| `IALOCAL_RERANKER_URL` | *(vazio)* | URL loopback opcional de Cross-Encoder local (ex.: `http://127.0.0.1:8085/v1/rerank` do `llama-server --reranking`) |
| `IALOCAL_RERANKER_MODEL` | `bge-reranker-v2-m3` | Nome do modelo enviado ao endpoint de Cross-Encoder |

---

## Memória entre conversas e orçamento dinâmico por modelo

- **Memória cross-conversation:** `ConversationStore.search_cross_conversation()` pesquisa nas conversas recentes em SQLite com bônus de `+0.15` para a conversa ativa e decaimento por recência, mantendo isolamento quando `include_cross_conversation=False`.
- **Orçamento adaptativo (`compute_rag_token_budget`):** ajusta automaticamente histórico recente, orçamento de evidências e limite de trechos à janela do modelo ativo:
  - `<= 4K`: 1.024 tokens histórico / 512 tokens RAG (4 trechos)
  - `<= 8K`: 2.048 tokens histórico / 900 tokens RAG (6 trechos)
  - `<= 16K`: 4.096 tokens histórico / 1.800 tokens RAG (8 trechos)
  - `> 16K`: 6.144 tokens histórico / 3.072 tokens RAG (10 trechos)
