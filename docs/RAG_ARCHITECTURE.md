# Arquitetura RAG — IAlocal

## Pipeline atual

A recuperação do projeto preserva o índice lexical BM25 e o caminho semântico HNSW já existente. Esta evolução acrescenta:

1. **Chunking estrutural:** Python por AST, Markdown pela hierarquia de títulos e linguagens compatíveis por limites de declaração; fallback por linhas em sintaxe inválida ou não reconhecida.
2. **Contextual headers:** metadados determinísticos de caminho, linguagem, símbolo e intervalo de linhas são usados no índice, enquanto o texto-fonte original permanece separado e é o que pode ser apresentado como evidência.
3. **Reranking local opcional:** Cross-Encoder via HTTP somente em loopback, sem proxy, sem seguir redirecionamentos e com timeout limitado. Quando ausente ou indisponível, usa fallback local.
4. **MMR e Lost-in-the-Middle:** diversifica candidatos semelhantes e posiciona evidências fortes nas bordas do contexto. Pode ser desativado com `IALOCAL_PROJECT_RERANKING=0`.
5. **Memória cross-conversation explícita:** continua desligada por padrão. Só é ativada quando o texto do usuário cita outra conversa; não transforma toda pergunta sobre o projeto em busca global de histórico.
6. **Orçamento adaptativo:** dimensiona histórico, evidências e limite de resultados para a janela de contexto conhecida do modelo. Se não houver janela confiável, mantém os limites conservadores atuais.

## Configuração

| Variável | Comportamento |
|---|---|
| `IALOCAL_PROJECT_SEMANTIC_RETRIEVAL=1` | Ativa a rota semântica de projeto já existente e sua fusão RRF. |
| `IALOCAL_PROJECT_RERANKING=0` | Desativa MMR/Lost-in-the-Middle no RAG do repositório. Padrão: ativo. |
| `IALOCAL_RERANKER_URL` | Endpoint opcional de Cross-Encoder. Aceita apenas HTTP em loopback. |
| `IALOCAL_RERANKER_MODEL` | Nome informado ao reranker local. Padrão: `bge-reranker-v2-m3`. |

A recuperação entre conversas só é habilitada por expressões explícitas como “em outra conversa” ou “previous conversation”. A API interna também permite solicitar esse modo explicitamente.

## Orçamento por janela

| Janela conhecida | Histórico recente | Evidências RAG | Resultados |
|---:|---:|---:|---:|
| Até 4.096 | 1.024 | 512 | 4 |
| Até 8.192 | 2.048 | 900 | 6 |
| Até 16.384 | 4.096 | 1.800 | 8 |
| Acima de 16.384 | 6.144 | 3.072 | 10 |

Esses valores são limites superiores de planejamento, não promessa de que toda janela estará livre para RAG. O orçamento real de geração continua sob controle do runtime adaptativo de memória.

## Validação

`python3 agent/rag_benchmark.py` executa um corpus sintético, determinístico e offline, com consultas rotuladas e distratores quase duplicados. Ele serve como **teste de regressão da implementação**, não como prova de qualidade em repositórios reais, nem substitui uma avaliação externa com conjunto representativo de consultas e julgamentos humanos.

Para avaliação de produção, medir Recall@k, MRR e nDCG em um conjunto separado e não usado no desenvolvimento, registrar latência p50/p95, testar consultas em português/inglês, e comparar BM25, híbrido e reranking com a mesma carga e os mesmos rótulos.
