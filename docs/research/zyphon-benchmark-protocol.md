# Protocolo de benchmark reproduzível — Zyphon

## A. Princípios
- Uma variável independente por comparação.
- Fixar modelo, dataset, prompt, commit, driver e flags.
- Separar cold-start de warm-run.
- Executar no mínimo cinco repetições por célula, quando o tempo permitir.
- Registrar erros e execuções abortadas; não omitir outliers sem justificativa.
- Reportar mediana e percentis, não apenas o melhor resultado.
- Não modificar limites de energia, cgroups, driver ou serviço durante uma série sem criar nova série identificada.

## B. llama.cpp
Capturar:
- Git commit/tag e SHA do binário;
- GGUF SHA256, modelo/quantização e dimensões;
- `vulkaninfo --summary`, versão RADV/Mesa e GPU física;
- linha de comando completa e `llama-bench --help` da build;
- prompt tokens, generation tokens, pp tok/s, tg tok/s;
- TTFT, duração, total tokens/s;
- GPU layers realmente offloaded e backend de cada buffer quando log expuser;
- GPU busy, VRAM used/total, RAM available, RSS/PSS, PSI, cgroup current/peak/events;
- temperatura edge/junction, clock e power quando disponíveis.

Séries:
1. CPU baseline, ngl 0.
2. Vulkan com número máximo de camadas validado.
3. Vulkan e KV F16.
4. Vulkan e KV Q8.
5. Vulkan e KV Q4, apenas quando suportado.
6. Flash Attention off/on isoladamente.
7. 4K vs 8K vs 16K, se a memória permitir.

Não usar a matriz de recurso como prova de que o caminho executou no GPU. Conferir log/placement e comparar contra CPU.

## C. Qdrant versus baseline
Usar o mesmo snapshot de documentos, o mesmo chunker, o mesmo embedding model/digest e os mesmos julgamentos para todos:
1. BM25 SQLite.
2. BM25 + dense + RRF atual.
3. HNSW atual.
4. Qdrant dense.
5. Qdrant BM25/text.
6. Qdrant dense+sparse+RRF.
7. Qdrant dense+sparse+DBSF.
8. ColBERT apenas depois da validação do híbrido simples.

Relatar:
- Recall@5/10/20; Precision@K; MRR@10; nDCG@10;
- acerto de path/linha/locator e proporção de falsos positivos em queries sem resposta;
- P50/P95/P99;
- ingestão/rebuild em docs/s e tempo total;
- RSS peak, page cache, CPU time, disco e tamanho de índice;
- ganho por query e intervalo de confiança bootstrap no holdout.

## D. Gates de aceitação
- Nunca iniciar Qdrant sem orçamento explícito de RAM/cgroup e storage.
- Sem exposição em rede: loopback por padrão.
- Sem migração de fonte de verdade na primeira experiência.
- Ganhos de retrieval devem sobreviver ao holdout.
- Sem regressão material de estabilidade, qualidade, provenance ou memória.
- Publicar JSON bruto e CSV resumido, versão de ferramentas e checksum do corpus.
