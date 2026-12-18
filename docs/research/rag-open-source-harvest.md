# Coleta técnica: código open-source para RAG, GraphRAG e Agentic RAG

**Status:** pesquisa e snapshots salvos em branch isolado; nenhuma integração ao runtime.
**Branch:** `research/rag-upstream-code-library-2026-12`
**Base:** `main` em `a991b02a17423c31123d19f8af89ec270e14de30`
**Data:** 17/12/2026

## Objetivo

Selecionar implementações maduras que possam acelerar a evolução do Context Engine do IAlocal. A coleta prioriza código de recuperação lexical e semântica, fusão de resultados, reranking, chunking hierárquico, grafos, controle de contexto e recuperação agentic.

Não é uma cópia integral dos projetos. É uma biblioteca curada de código-fonte original, preservado sem alterações e acompanhado por licença, commit e hash de origem.

## Resultado da coleta

Foram salvos **32 arquivos de implementação e 6 arquivos LICENSE**, distribuídos em seis projetos. O manifesto `third_party/research/rag-reference/MANIFEST.json` registra cada caminho, commit, URL e Git blob SHA. Nos arquivos copiados, o blob SHA registrado coincide com o SHA do arquivo original, confirmando que o conteúdo foi preservado sem modificação.

### Haystack — Apache-2.0

Referências salvas:
- `bm25_retriever.py`: busca lexical BM25.
- `embedding_retriever.py`: recuperação por embeddings.
- `auto_merging_retriever.py`: expansão de chunks filhos para contexto pai.
- `document_joiner.py`: união/fusão de resultados de retrievers.
- `llm_ranker.py`: reranking com modelo.

**Aplicação possível:** estudar a composição modular de retrievers, a fusão de resultados e a recuperação pai-filho. Para IAlocal, manter BM25/Deep Inspection como rota determinística e chamar semântica/reranking quando a intenção exigir.

### LlamaIndex — MIT

Referências salvas:
- `fusion_retriever.py`: fusão de resultados e variantes de query fusion.
- `auto_merging_retriever.py`: recuperação hierárquica.
- `hierarchical.py`: construção de nós pai-filho.
- `semantic_splitter.py`: divisão por mudanças semânticas.
- `sbert_rerank.py`: reranking com Sentence Transformers.
- `document_summary/retrievers.py`: recuperação por resumo de documento.

**Aplicação possível:** estudar a representação parent-child, chunking semântico, expansão de contexto e ranking de candidatos.

### Qdrant — Apache-2.0

Referências salvas:
- `reciprocal_rank_fusion.rs`: Reciprocal Rank Fusion em Rust.
- `score_fusion.rs`: fusão e normalização de scores.
- `bm25.rs`: busca BM25 nos segmentos.
- `segments_searcher/search.rs`: fluxo de busca em segmentos.

**Aplicação possível:** estudar uma implementação Rust de fusão lexical/vetorial, com atenção a custo, ordenação, filtros e interfaces. O código depende da arquitetura interna do Qdrant; deve ser usado como referência algorítmica, não transplantado diretamente.

### RAGFlow — Apache-2.0

Referências salvas:
- `runtime/retrieval.go`: serviço de recuperação para agentes.
- `chat/message_fit.go`: ajuste do contexto ao orçamento.
- `agent_anysearch_budget.go`: limites de orçamento para busca agentic.
- `serenedb/search.go`: busca híbrida no backend.
- `serenedb/chunk.go`: chunking.

**Aplicação possível:** estudar separação entre retrieval e runtime do agente, limites por busca e encaixe de evidências dentro da janela de contexto.

### Microsoft GraphRAG — MIT

Referências salvas:
- `graph_extractor.py`: extração de entidades e relações.
- `cluster_graph.py`: formação de comunidades.
- `build_mixed_context.py`: construção de contexto de comunidade.
- `local_search/search.py`: pesquisa local.
- `global_search/search.py`: pesquisa global.
- `drift_search/search.py`: expansão DRIFT.

**Aplicação possível:** grafo opcional para perguntas multi-hop e análise de impacto. A extração estrutural do código do IAlocal deve começar por parsers determinísticos; LLM fica para relações documentais ambíguas ou enriquecimento.

### txtai — Apache-2.0

Referências salvas:
- `embeddings/search/base.py`: abstração de busca semântica.
- `embeddings/search/hybrid.py`: recuperação híbrida.
- `graph/base.py` e `graph/query.py`: estrutura e consultas de grafo.
- `agent/base.py`: abstração de agente.
- `pipeline/data/segmentation.py`: segmentação.

**Aplicação possível:** estudar como unificar busca, grafo e agente sem perder interfaces substituíveis. Não adotar o framework completo sem benchmark de memória e latência.

## Mapeamento para o IAlocal atual

| Área existente | Referência no acervo | Direção de adaptação |
|---|---|---|
| `agent/attachment_intelligence.py` / Deep Inspection | Haystack BM25; txtai hybrid; Qdrant BM25/RRF | Manter lexical como baseline e combinar resultados com RRF. |
| `agent/attachment_store.py` e locators | LlamaIndex hierarchical; Haystack auto-merging | Preservar locators e recuperar contexto pai somente quando necessário. |
| `agent/adaptive_memory_controller.py` e chat context budget | RAGFlow message_fit e search budget | Reaproveitar princípios de orçamento, não substituir o AMCS. |
| Estrutura de módulos e agentes | GraphRAG extraction/local/global; txtai graph | Criar grafo incremental com origem e validade por aresta. |
| Coordenador e especialistas | Haystack tool/agent patterns; RAGFlow retrieval runtime | Um controlador agentic limitado, compartilhando o Context Engine. |

## Arquitetura recomendada após a pesquisa

1. **Lexical:** Deep Inspection permanece ativo e sempre disponível.
2. **Semantic:** embeddings locais e opcionais; indexação seletiva.
3. **Fusion:** combinar ranks lexicais, semânticos e estruturais com RRF ou fusão calibrada.
4. **Reranking:** reordenar apenas um conjunto pequeno de candidatos.
5. **Hierarchical:** buscar chunks pequenos e expandir para seção/documento pai sob demanda.
6. **Graph:** construir relações de código deterministicamente; extração semântica como enriquecimento.
7. **Agentic controller:** permitir nova busca com limites explícitos de iteração, tokens e tempo.
8. **Evidence gate:** validar hash, origem, atualidade, cobertura e abstenção antes de gerar.

## Licenciamento: bloqueio antes da integração

O arquivo `LICENSE` do repositório IAlocal contém a GNU General Public License versão 2, sem cláusula visível "or later". Os snapshots Apache-2.0 (Haystack, Qdrant, RAGFlow e txtai) **não devem ser incorporados como código derivado diretamente no runtime GPL-2-only**. Os snapshots MIT (LlamaIndex e Microsoft GraphRAG) são geralmente compatíveis com GPL-2, mas exigem preservação de avisos e revisão de dependências.

Por isso:
- os snapshots ficam em `third_party/research/rag-reference/<projeto>/`, separados e sem importação;
- nenhuma dependência foi adicionada;
- nenhum arquivo de `agent/` foi modificado;
- não houve mudança na licença raiz do IAlocal;
- qualquer uso futuro de código Apache-2.0 depende de revisão jurídica e decisão sobre licenciamento, arquitetura de processo separado ou permissão alternativa.

A existência dos arquivos nesta coleção não significa que estejam aprovados para integração.

## Critério de seleção e próximo gate

A próxima etapa não é importar os seis frameworks. É transformar as ideias em protótipos isolados e comparar:
- Recall@K, MRR e NDCG;
- cobertura de evidências e precisão da atribuição;
- latência P50/P95;
- pico de RAM/VRAM e CPU;
- comportamento com arquivos modificados/stale;
- qualidade da abstenção;
- limite e término do ciclo agentic.

Só entram no runtime os componentes que superarem o Deep Inspection atual em um conjunto de consultas reais, sem violar os limites do Zyphon.


## Evidências upstream — atualização de 18/12/2026

O acervo passou a preservar 15 artefatos de validação upstream adicionais: harness BM25 do Qdrant; notebook e helper BEIR e unit test híbrido do txtai; três suites de BM25/fusão/hierarquia do Haystack; dois testes selecionados do LlamaIndex; quatro testes de retrieval/reranking/orçamento de contexto do RAGFlow; dois testes de extração/comunidades do GraphRAG.

Consulte `docs/research/rag-investigation-workplan.md` para o que cada artefato realmente cobre, os resultados upstream registrados no notebook BEIR, limitações, protocolo de reprodução e gates de aceitação.

**Status:** artefatos preservados sem alteração e hash original conferido. Os testes e benchmarks não foram executados nesta sessão; não houve alterações no runtime nem adição de dependências.
