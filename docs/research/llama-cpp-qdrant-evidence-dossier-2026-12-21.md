# Dossiê técnico e científico: llama.cpp + Qdrant no IAlocal

**Data da pesquisa:** 2026-12-21  
**Escopo:** evidências científicas, documentação upstream, estado atual do IAlocal, compatibilidade com Zyphon (Arch Linux, RX 5700 XT / RDNA1 gfx1010, 8 GiB VRAM, 15 GiB RAM, i5-12400F), critérios de reprodução e decisões técnicas.  
**Estado:** pesquisa consolidada; nenhuma alteração de runtime, instalação de dependências ou inferência física foi executada por este documento.

## Sumário executivo

O IAlocal já tem duas bases relevantes:
- llama.cpp: runtime GGUF com build upstream fixado, pré-flight, validação de inferência, execução Vulkan condicional, sistema de serviço do usuário e perfil experimental de cache MoE para Qwen3-Next.
- Recuperação: BM25/lexical, embeddings locais opcionais, fusão RRF, calibração por digest de modelo e benchmarks de retrieval.

Portanto, a recomendação não é substituir essas bases. É:
1. Fortalecer a matriz de benchmark e compatibilidade do llama.cpp no alvo gfx1010.
2. Testar as capacidades Vulkan por recurso e por versão (não deduzir desempenho pela matriz genérica).
3. Avaliar Qdrant como backend opcional de retrieval frente ao SQLite/BM25/HNSW atual, com dataset e julgamentos comuns.
4. Manter SQLite e os snapshots Git como fonte de verdade até existir evidência de que Qdrant oferece ganho proporcional à memória, CPU, disco e complexidade adicionados.

## 1. Ambiente de validação de referência

| Recurso | Ambiente conhecido | Consequência |
|---|---|---|
| GPU | AMD Radeon RX 5700 XT, RDNA1, gfx1010, 8 GiB | Vulkan é o caminho local primário; suporte tem de ser medido no driver/build reais |
| RAM | 15 GiB | Qdrant local precisa de orçamento e medição; não iniciar sem cgroup/memory admission |
| CPU | Intel Core i5-12400F, 6C/12T | CPU auxilia ingestão/indexação, mas não deve roubar recursos do runtime de inferência sem coordenação |
| Sistema | Arch Linux | fixar pacotes, driver Mesa/RADV, Vulkan loader/SDK e versões dos executores |
| Backend | Vulkan/llama.cpp e Ollama | separar resultados por executor, versão, backend e GPU |
| Persistência | armazenamento local AI root | dados, índices e artefatos derivados devem ser recuperáveis e reconstruíveis |

## 2. Auditoria do estado atual do IAlocal

### 2.1 llama.cpp — já implementado
Arquivos principais:
- `agent/llama_cpp_runtime.py`
- `docs/llama-cpp-runtime.md`
- `agent/tests/test_llama_cpp_runtime.py`
- `agent/gguf_inspector.py`
- `agent/adaptive_memory_controller.py`
- `agent/model_runtime_lifecycle.py`

O documento `docs/llama-cpp-runtime.md` registra:
- clone e build de uma versão upstream fixada (tag b13024, commit 2ed8d0971bdc7b488dd58d21fd6ce1a0dc2b5737, conforme o estado lido);
- build restrito a `llama-cli` e `llama-server`;
- pré-flight de RAM/VRAM, contexto, toolchain e identidade GGUF;
- serviço de usuário, bind local e smoke test antes de declarar inferência pronta;
- patch próprio, restrito, auditado e versionado para leitura lazy de especialistas Qwen3-Next;
- baseline Qwen3-Next CPU-MoE/demand-paged; Vulkan/cache MoE são etapas experimentais condicionadas a pré-flight;
- contexto e batch adaptados com gates conservadores;
- perfil experimental de 4 camadas GPU e 256 MiB de cache MoE, sujeito a aprovação de VRAM.

Importante: o documento declara validação física no Zyphon pendente. A existência do código ou a aprovação CI não demonstra desempenho físico.

### 2.2 Retrieval atual — já implementado
Arquivos:
- `agent/project_rag.py`
- `agent/project_semantic.py`
- `agent/attachment_semantic.py`
- `agent/retrieval_fusion.py`
- `agent/embedding_threshold_calibration.py`
- `agent/benchmarks/attachment_hybrid_retrieval_benchmark.py`
- `docs/architecture/attachment-hybrid-retrieval.md`

O estado consultado indica:
- BM25/lexical continua disponível como baseline e fallback.
- Recuperação semântica local é opcional e usa embeddings do Ollama.
- Os embeddings são vinculados a digest dos pesos, perfil e proveniência do conteúdo.
- RRF combina rotas semântica e lexical.
- O Project RAG captura um Git HEAD e um overlay limitado do worktree.
- SQLite mantém armazenamento durável; HNSW via hnswlib é opcional para coleções maiores.
- O benchmark atual mede Recall@K, Precision@K, MRR, nDCG, latência P50/P95, tempo de indexação, RSS e contadores VRAM quando disponíveis.

Há uma salvaguarda relevante: a rota semântica exige calibração com julgamentos humanos vinculada ao digest e perfil exatos; sem calibração, o sistema recua para lexical.

### 2.3 Implicação
Qdrant não é uma funcionalidade ausente em absoluto. Ele é uma opção de motor externo/local para testar contra a implementação própria. Evitar duplicar indexação, armazenamento ou políticas de relevância antes da avaliação comparativa.

## 3. llama.cpp: evidências oficiais e científicas

### 3.1 Documentação upstream — matriz de recursos por backend
Fonte: llama.cpp Wiki, Feature Matrix  
https://github.com/ggml-org/llama.cpp/wiki/Feature-matrix

A matriz consultada marca Vulkan como suportando K-quants, K-cache quants, MoE e Flash Attention; I-quants são marcados como suportados com lentidão relativa. A própria página avisa que CUDA/ROCm geralmente são mais rápidos que Vulkan em muitos casos.

Interpretação para IAlocal:
- Matriz de funcionalidades indica disponibilidade genérica, não validação da RX 5700 XT com uma versão específica.
- Cada recurso precisa de smoke test e benchmark próprios.
- Não ativar Flash Attention ou KV quantizado por padrão só porque aparece como suportado.
- Registrar build, commit, driver, ICD Vulkan, device name, parâmetros e logs.

### 3.2 Evidência histórica RX 5700 XT em Vulkan — resultado comunitário reproduzível
Fonte: llama.cpp Discussion #10879  
https://github.com/ggml-org/llama.cpp/discussions/10879

Um colaborador publicou medições em RX 5700 XT/RADV NAVI10 no Arch com build antigo, por exemplo:
- Llama 7B Q4_0, Vulkan, 100 GPU layers: prompt processing 439.42 tokens/s e generation 70.13 tokens/s.
- No mesmo post, resultados de outros backends e Flash Attention foram discutidos.
- A discussão mostra também que uma alegação de Flash Attention no Vulkan foi contestada por outro participante como fallback CPU naquele build/ambiente.

Uso correto desta fonte:
- Referência histórica de que gfx1010 já executou Vulkan com offload de camadas.
- Não usar os números como previsão atual: hardware, driver, build, modelo e flags mudaram.
- Não usar a linha de Flash Attention citada como prova de que aquela execução era GPU kernel.
- Reproduzir com medições atuais e monitorar backend placement.

### 3.3 Sinal de regressão RDNA1 em builds recentes
Fonte: issue llama.cpp #34640, aberta em 2026-12-14  
https://github.com/ggml-org/llama.cpp/issues/34640

Relato de usuário em Windows 11 descreve queda grande de throughput de decode em várias builds para RX 5700 XT/gfx1010, incluindo comparação b10000 com b12966/b13171. O autor reporta também queda de prefill; a discussão ainda é um issue, não uma causa-raiz comprovada nem um benchmark independente controlado.

Fonte adicional: issue llama.cpp #30039  
https://github.com/ggml-org/llama.cpp/issues/30039

Relato de regressão de prompt processing dependente do comprimento de contexto em RX 5700 XT/gfx1010, no período b10455–b11429; comparação relatada é específica de um setup Windows e deve ser reproduzida no Linux antes de generalizar.

Ação indicada:
- Criar matriz de benchmark versionada e detectar regressões em prefill e decode separadamente.
- Incluir 4K e 16K (quando o modelo e a memória permitirem); não usar somente prompts curtos.
- Para regressão, bisectar build/commit e preservar logs completos.

### 3.4 Fundamentos científicos: FlashAttention
Dao et al., “FlashAttention: Fast and Memory-Efficient Exact Attention with IO-Awareness”, NeurIPS 2022.  
https://arxiv.org/abs/2205.14135  
https://proceedings.neurips.cc/paper/2022/hash/67d57c32e20fd0a7a302cb81d36e40d5-Abstract.html

Contribuição:
- Atenção exata com tiling e consciência de movimentação de dados entre HBM e SRAM.
- Reduz leituras/escritas intermediárias e a necessidade de materializar a matriz completa de atenção.
- Resultados reportados no paper não podem ser transplantados diretamente para Vulkan/RDNA1.

FlashAttention-2, Dao, 2023  
https://arxiv.org/abs/2307.08691

Contribuição:
- Melhor particionamento do trabalho entre blocos/warps para melhorar ocupação e reduzir comunicação.
- Paper reporta ganhos em GPUs estudadas pelos autores; não é evidência de kernel compatível/rápido em RX 5700 XT.
- Deve ser tratado como fundamento e hipótese de engenharia, não como integração direta.

### 3.5 Fundamentos científicos: KV cache quantization
KIVI: A Tuning-Free Asymmetric 2bit Quantization for KV Cache, ICML 2024 / PMLR 235.  
https://proceedings.mlr.press/v235/liu24bz.html  
https://arxiv.org/abs/2402.02750

Contribuição:
- Quantização assimétrica de 2 bits: chaves por canal e valores por token.
- O paper relata, em seus experimentos e workloads, redução de pico de memória até 2.6x incluindo pesos, e ganhos de throughput com batch maior.
- Não significa que o K-cache/V-cache Q2 de llama.cpp seja implementação equivalente ao KIVI.
- O paper não prova compatibilidade nem qualidade aceitável para os modelos e o backend Vulkan do Zyphon.

Ação indicada:
- Comparar K-cache/V-cache F16, Q8 e formatos disponíveis no llama.cpp Vulkan.
- Testar perplexidade ou benchmark de qualidade e tarefa downstream, além de velocidade.
- Não copiar automaticamente a alegação 2.6x do KIVI para nossos resultados.

### 3.6 PagedAttention como inspiração arquitetural
Kwon et al., “Efficient Memory Management for Large Language Model Serving with PagedAttention”, SOSP 2023.  
https://arxiv.org/abs/2309.06180

Contribuição:
- Gerenciamento de KV cache em blocos, inspirado em paginação virtual.
- O paper identifica fragmentação e duplicação de KV como custos para batching.
- É base conceitual para admission control e scheduler de contextos; não é componente para integrar diretamente ao llama.cpp Vulkan sem estudar compatibilidade upstream.

## 4. Plano de benchmark llama.cpp no Zyphon

### 4.1 Baseline imutável
Registrar:
- commit e tag upstream;
- SHA256 do binário, GGUF e patch local;
- versão de kernel, Mesa/RADV, Vulkan loader, ICD, SPIR-V tools e glslc;
- device Vulkan identificado (confirmar RADV NAVI10, não software renderer);
- clocks/temperatura/energia quando disponíveis;
- RAM e VRAM antes/durante/depois;
- cgroup memory.current, memory.peak, memory.events e PSI;
- modelo, quantização, contexto, batch, ubatch, GPU layers, split mode, cache tipo e Flash Attention;
- tokens/s de prompt (pp) e geração (tg), TTFT e tempo total.

### 4.2 Matriz experimental mínima
Manter o mesmo modelo GGUF e prompt para todas as variantes. Fazer processo frio por configuração e também repetição aquecida.

| Experimento | Backend | GPU layers | KV K/V | Flash Attention | Contextos |
|---|---|---:|---|---|---|
| A | CPU | 0 | F16 | off | 2K, 4K |
| B | Vulkan | máximo que couber | F16 | off | 2K, 4K |
| C | Vulkan | igual a B | Q8_0 / Q8_0 (se suportado) | off | 2K, 4K |
| D | Vulkan | igual a B | Q4_0 / Q4_0 (se suportado) | off | 2K, 4K |
| E | Vulkan | igual a B | F16 | on (se suportado) | 2K, 4K |
| F | Vulkan | igual a B | melhor combinação aprovada | melhor estado aprovado | 4K, 8K e 16K se viável |

Não comparar simultaneamente várias variáveis. Primeiro determinar qual combinação executa efetivamente na GPU; depois comparar velocidade e qualidade.

### 4.3 Comandos a incluir no protocolo (adaptar a flags da build)
- `llama-bench --help` deve ser arquivado por build para não supor flags entre versões.
- Benchmark CLI: prompt processing e token generation com `llama-bench`, modelo e arquivo de parâmetros fixados.
- Servidor: medir TTFT e tokens/s via requisições idênticas ao endpoint local.
- Registrar placement no log do backend e comparar com telemetria DRM/sysfs.
- Executar ao menos 5 repetições por caso; reportar mediana, P10/P90 e dispersão.
- Rodar benchmark curto e longo para capturar regressões dependentes de contexto.

### 4.4 Critérios de aceitação
- Vulkan não pode ser confundido com lavapipe/llvmpipe.
- O modelo precisa mostrar camadas realmente offloaded; GPU Busy e VRAM isoladamente não provam placement de todos os pesos.
- Sem OOM, swap thrashing ou crescimento persistente de memória.
- Nenhuma otimização é aceita se reduzir a qualidade além do limite previamente definido.
- Manter o melhor baseline por versão e reverter automaticamente a seleção recomendada se a nova build regredir.
- A escolha final deve maximizar throughput/latência sob limites estáveis, não perseguir 80% de VRAM de forma cega.

## 5. Qdrant: documentação e arquitetura

### 5.1 Hybrid and Multi-Stage Queries
Documentação oficial:
https://qdrant.tech/documentation/search/hybrid-queries/

Qdrant implementa:
- busca densa semântica;
- busca esparsa (por exemplo, SPLADE++);
- full-text/BM25 em payload indexado;
- prefetch em múltiplas rotas e em etapas aninhadas;
- fusão RRF e DBSF;
- re-score com vetores maiores/mais precisos;
- late interaction/multi-vectors, incluindo padrões ColBERT demonstrados pela documentação.

Relevância para IAlocal:
- busca densa encontra paráfrases e proximidade semântica;
- BM25/text search encontra nomes de símbolo, IDs, paths e strings exatas;
- candidate retrieval + reranking permite limitar o custo do reranker;
- scores individuais de prefetch podem apoiar diagnóstico e avaliação de qualidade.

### 5.2 Como calibrar a busca híbrida sem overfitting
Guia oficial:
https://qdrant.tech/documentation/search-tuning/how-to-tune-hybrid-search/

A sequência recomendada na documentação:
1. Confirmar que fusão supera a melhor rota isolada.
2. Comparar RRF e DBSF nos julgamentos.
3. Ajustar o parâmetro k do RRF conforme a distribuição de relevantes.
4. Só então ajustar pesos.
5. Validar em consultas held-out.

A documentação também mostra que um ganho pode não ser estatisticamente confiável; em SciFact citado pelo guia, não houve intervalo de confiança de 95% excluindo zero nas configurações testadas, e manter o default pode ser a decisão correta. Isso reforça a necessidade de labels próprias.

### 5.3 Hybrid search + reranking / ColBERT
Documentação:
https://qdrant.tech/documentation/tutorials-basics/reranking-hybrid-search/

O tutorial demonstra:
- dense embeddings para semântica;
- sparse/text BM25 para matching lexical;
- late-interaction multi-vector (ColBERT) para reordenação precisa;
- candidate retrieval em uma primeira fase e reranking posterior.

Para o Zyphon, ColBERT deve ser opcional: medir custo CPU/RAM e latência antes de ativar. Re-rankers podem exigir embeddings multi-vetoriais e aumentar memória e armazenamento.

### 5.4 Recursos e instalação local
Documentação:
https://qdrant.tech/documentation/installation/

Qdrant suporta x86_64/amd64, persistência local POSIX e instalação por container; a exigência real de CPU/RAM depende de quantidade/dimensões de vetores, payloads e seus índices, storage, replicação e quantização. A documentação recomenda SSD/NVMe para vetores colocados em disco. Não existe um número de RAM universal válido sem dimensionar a coleção.

Implicações para o Zyphon:
- iniciar em ambiente isolado e limitado por cgroup;
- usar uma coleção de benchmark, nunca a única cópia dos documentos;
- medir RSS, page cache, espaço em disco, write amplification, index build time, P50/P95;
- manter o processo desligado por padrão até existir necessidade demonstrada;
- SQLite continua fonte de verdade e Qdrant é backend derivado/reconstruível no experimento inicial.

## 6. Qdrant versus retrieval atual — plano de experimento

### 6.1 Corpus
Criar datasets separados e representativos:
- repositório IAlocal (código + docs + commits);
- anexos PDF/DOCX/XLSX extraídos com locators para fonte;
- perguntas sobre arquitetura e decisões históricas;
- consultas exatas por símbolos, caminhos, IDs, nomes de modelos, mensagens de erro;
- paráfrases sem repetir palavras do documento;
- perguntas sem resposta no corpus para medir falsos positivos.

Toda unidade deve conter:
- ID estável;
- source SHA/commit ou checksum do anexo;
- path, linhas/offsets, tipo e data;
- texto do chunk e política de redaction;
- digest do embedding model e versão do chunker.

### 6.2 Julgamentos
- 100–300 consultas iniciais revisadas por humano (30 serve apenas para smoke/calibração inicial, não como prova robusta de generalização).
- Pelo menos duas anotações para consultas críticas e mecanismo para resolver divergências.
- Dividir por consulta em treino/seleção e holdout final, evitando documentos duplicados entre divisões.
- Adicionar consultas adversariais: identificadores exatos, texto multilíngue, paths, versões e perguntas sem resposta.

### 6.3 Comparadores
1. SQLite BM25 lexical baseline.
2. SQLite + embeddings semânticos + RRF (atual).
3. HNSW atual quando aplicável.
4. Qdrant dense only.
5. Qdrant BM25/text only.
6. Qdrant dense + sparse/text + RRF.
7. Qdrant dense + sparse/text + DBSF.
8. Qdrant híbrido + ColBERT rerank (somente após medir valor do retrieval híbrido).

### 6.4 Métricas
- Recall@5, Recall@10, Recall@20;
- Precision@K;
- MRR@10;
- nDCG@10;
- taxa de consulta sem resposta com falso positivo;
- source/locator correctness;
- p50/p95/p99 latency;
- ingestão em chunks/s e rebuild;
- CPU time e RSS peak;
- page cache, memória total do serviço, disco e tamanho do índice;
- custo de embeddings e tempo total de pipeline;
- ganho por consulta no holdout com intervalo bootstrap.

### 6.5 Critério para adoção
Adotar Qdrant apenas se:
- melhorar de forma estável Recall/nDCG ou qualidade de localização/proveniência sobre a implementação atual;
- ganho se mantiver no holdout;
- P95 e consumo RAM/CPU/disco forem aceitáveis sob o orçamento do Zyphon;
- recuperação e rebuild forem confiáveis;
- oferecer capacidade necessária que o atual não fornece com custo razoável.

Se não superar a base, permanecer com SQLite/HNSW. Não introduzir Qdrant apenas por popularidade ou por suportar mais funcionalidades.

## 7. Segurança, proveniência e governança dos dados

- Qdrant deve escutar apenas loopback no perfil single-user; não expor 6333/6334 à LAN sem autenticação, firewall e threat model.
- Usar diretório de dados privado, permissões restritas e snapshots/backup.
- Não enviar código privado, documentos ou embeddings a serviços externos.
- Manter payload mínimo; textos originais continuam nas fontes canônicas, não duplicar dados sensíveis sem necessidade.
- Fazer validação de paths, limites de tamanho, timeouts, checksum e prevenção de symlink nos adaptadores de ingestão.
- Embeddings são dados derivados, não fonte de verdade; reconstruir com modelo/digest/chunker registrados.
- Preservar licenças upstream: llama.cpp (MIT), Qdrant (Apache-2.0, confirmar versão/tag e notices distribuídos). Licença de modelos, pesos, datasets e corpora é independente.

## 8. Plano de integração incremental no IAlocal

### Etapa 0 — consolidar baseline
- Congelar commits e scripts atuais.
- Exportar baseline de retrieval e inference.
- Corrigir/documentar regressões do Vulkan gfx1010.
- Não alterar o comportamento padrão.

### Etapa 1 — benchmark e observabilidade llama.cpp
- criar manifest de benchmark por dispositivo/build;
- adicionar runner isolado de llama-bench e HTTP serving;
- comparar CPU/Vulkan, offload, KV type e FA por uma variável por vez;
- produzir JSON/CSV reproduzível;
- detectar regressões entre commits.

### Etapa 2 — Qdrant como adapter opcional
- criar interface comum `RetrievalBackend` (search, upsert/rebuild, health, metrics);
- implementar adapter experimental;
- construir coleção derivada do mesmo snapshot e do mesmo corpus de julgamentos;
- comparar com SQLite/HNSW, sem migrar a fonte de verdade.

### Etapa 3 — híbrido avançado
- testar RRF/DBSF;
- avaliar dense + sparse;
- testar ColBERT apenas se híbrido simples superar o baseline e houver margem de recursos;
- calibrar com julgamentos e holdout.

### Etapa 4 — decisão
Emitir ADR de adotar/manter/rejeitar Qdrant no perfil local, com evidência numérica e limitações. Atualizar a versão e os metadados do manifest do Agent. Não instalar Qdrant automaticamente nem ativar serviço em background sem aprovação dos gates.

## 9. Referências primárias

### llama.cpp e Vulkan
1. llama.cpp upstream — https://github.com/ggml-org/llama.cpp
2. Feature Matrix — https://github.com/ggml-org/llama.cpp/wiki/Feature-matrix
3. Discussion #10879 (bench RX 5700 XT / RADV NAVI10) — https://github.com/ggml-org/llama.cpp/discussions/10879
4. Issue #34640 (regressão Vulkan/RDNA1 reportada em dez/2026) — https://github.com/ggml-org/llama.cpp/issues/34640
5. Issue #30039 (regressão de prefill em contexto longo reportada em gfx1010) — https://github.com/ggml-org/llama.cpp/issues/30039

### Fundamentos científicos de inferência
6. FlashAttention, NeurIPS 2022 — https://arxiv.org/abs/2205.14135
7. FlashAttention-2, 2023 — https://arxiv.org/abs/2307.08691
8. KIVI, ICML 2024 / PMLR 235 — https://proceedings.mlr.press/v235/liu24bz.html
9. PagedAttention, SOSP 2023 — https://arxiv.org/abs/2309.06180

### Qdrant
10. Hybrid & Multi-Stage Queries — https://qdrant.tech/documentation/search/hybrid-queries/
11. Hybrid Search Tuning — https://qdrant.tech/documentation/search-tuning/how-to-tune-hybrid-search/
12. Hybrid Search with Reranking — https://qdrant.tech/documentation/tutorials-basics/reranking-hybrid-search/
13. Installation & Requirements — https://qdrant.tech/documentation/installation/

## 10. Registro de evidência: força e limites

| Evidência | Classe | Força para decisão local |
|---|---|---|
| Papers FlashAttention/KIVI/PagedAttention | peer-reviewed proceedings/arXiv | Forte para o fundamento; não prova compatibilidade local |
| llama.cpp Feature Matrix | documentação upstream mutável | Forte para estado declarado do backend; não mede desempenho |
| Qdrant docs | documentação oficial mutável | Forte para semântica/API e método; não prova ganho no corpus do IAlocal |
| Discussion #10879 | benchmark comunitário antigo | Evidência histórica de operação Vulkan na RX 5700 XT; precisa repetir |
| Issues #34640/#30039 | relatos comunitários recentes | Sinal de risco/regressão; não é causa-raiz nem benchmark controlado do Zyphon |
| Benchmarks existentes do IAlocal | instrumentos próprios | Base boa; requer correr no Zyphon para resultado físico atual |

## Conclusão

O caminho de maior valor é **não substituir o que já funciona**:
- preservar llama.cpp como executor GGUF e endurecer testes por versão/driver no gfx1010;
- preservar o retrieval atual como baseline e fonte persistente;
- construir Qdrant como backend experimental comparável;
- usar resultados no Zyphon para decidir o que entra no perfil de produção.

Nenhuma alegação de 80% de GPU, ganho de velocidade, economia de memória ou superioridade de Qdrant deve ser publicada como resultado do IAlocal sem execução física e relatório reproduzível.

---
Documento de pesquisa do IAlocal. Código do projeto sob GPL-3.0; bibliografia, especificações e licenças de dependências permanecem pertencentes aos respectivos autores/projetos.
