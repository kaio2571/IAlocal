# Biblioteca de evidências — llama.cpp e Qdrant

Esta lista prioriza fontes primárias. A categoria “paper” indica publicação acadêmica; documentação oficial é referência de implementação, não evidência experimental independente.

## llama.cpp / inferência
- [llama.cpp upstream](https://github.com/ggml-org/llama.cpp) — implementação, releases e código.
- [Feature Matrix](https://github.com/ggml-org/llama.cpp/wiki/Feature-matrix) — capacidades por backend; verificar novamente no commit que será usado.
- [Discussion #10879](https://github.com/ggml-org/llama.cpp/discussions/10879) — benchmark comunitário RX 5700 XT / RADV NAVI10; antigo e não representativo de builds atuais.
- [Issue #34640](https://github.com/ggml-org/llama.cpp/issues/34640) — relato de regressão Vulkan em RDNA1 publicado em dezembro de 2026; não é diagnóstico confirmado.
- [Issue #30039](https://github.com/ggml-org/llama.cpp/issues/30039) — relato de regressão de prompt processing em contexto longo em gfx1010.

## Artigos científicos — inferência e memória
- [FlashAttention (NeurIPS 2022)](https://arxiv.org/abs/2205.14135) — atenção exata com otimização de I/O.
- [FlashAttention-2 (2023)](https://arxiv.org/abs/2307.08691) — particionamento e paralelismo de trabalho.
- [KIVI (ICML 2024, PMLR 235)](https://proceedings.mlr.press/v235/liu24bz.html) — quantização assimétrica de 2 bits do KV cache; resultados dependem do sistema avaliado.
- [PagedAttention (SOSP 2023)](https://arxiv.org/abs/2309.06180) — paginação e compartilhamento do KV cache em serving.

## Qdrant / retrieval
- [Hybrid and Multi-Stage Queries](https://qdrant.tech/documentation/search/hybrid-queries/) — dense, sparse, BM25, RRF/DBSF e multi-stage.
- [Hybrid Search Tuning](https://qdrant.tech/documentation/search-tuning/how-to-tune-hybrid-search/) — avaliação por labels, tuning e holdout.
- [Hybrid Search with Reranking](https://qdrant.tech/documentation/tutorials-basics/reranking-hybrid-search/) — dense + sparse + late interaction/ColBERT.
- [Installation and Requirements](https://qdrant.tech/documentation/installation/) — recursos, armazenamento e deployment local.
- [Qdrant source](https://github.com/qdrant/qdrant) — código e releases.

## Artefatos internos já existentes
- [docs/llama-cpp-runtime.md](../llama-cpp-runtime.md)
- [docs/architecture/attachment-hybrid-retrieval.md](../architecture/attachment-hybrid-retrieval.md)
- [agent/benchmarks/attachment_hybrid_retrieval_benchmark.py](../../agent/benchmarks/attachment_hybrid_retrieval_benchmark.py)
- [agent/retrieval_fusion.py](../../agent/retrieval_fusion.py)
- [agent/project_rag.py](../../agent/project_rag.py)

## Política de atualização
- Revalidar a Feature Matrix a cada bump de llama.cpp.
- Revalidar as APIs Qdrant e parâmetros antes de cada bump de versão.
- Atualizar regressões reportadas e confirmar se issues foram resolvidas.
- Não registrar benchmark comunitário como benchmark local.
