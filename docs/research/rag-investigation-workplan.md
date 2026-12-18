# Plano de investigação e validação de RAG para o Context Engine

**Branch:** `research/rag-upstream-code-library-2026-12`  
**PR:** [#364](https://github.com/kaio2571/IAlocal/pull/364)  
**Escopo:** evidência técnica, reprodução de benchmarks e protocolo de seleção. Nenhuma integração no runtime nesta etapa.

## Ordem de investigação

1. **Qdrant:** RRF, BM25 e medições de recuperação/latência.
2. **txtai:** reprodução BEIR e ganho líquido da busca híbrida.
3. **Haystack:** fusão e recuperação hierárquica.
4. **RAGFlow:** integração agentic e orçamento de contexto.
5. **Microsoft GraphRAG:** relações, dependências e análises globais.
6. **LlamaIndex:** chunking semântico/hierárquico, com ônus de prova maior.
7. **IAlocal:** benchmark comparativo próprio antes de qualquer adaptação à BA.

## 1. Qdrant — RRF, BM25 e latência

### Código/testes arquivados

- `reciprocal_rank_fusion.rs`: fusão por ranks, pesos e testes de score/ordenação.
- `score_fusion.rs`: fusão de score com normalização.
- `bm25.rs` e fluxo `segments_searcher/search.rs`.
- `bm25_compare.rs`: harness de medição de variantes do índice BM25.

O harness BM25 é explicitamente `ignored` porque é uma medição, não uma asserção de CI. Registra P50/P95/média por consulta, recall contra a referência BM25 e tempo de construção. Ele compara implementações internas de índice textual do Qdrant; não prova, por si só, que Qdrant supera Haystack, txtai ou outra plataforma.

### Cuidado com a constante RRF

A documentação atual do Qdrant usa rank zero-based e default `k=2`. O RRF clássico costuma ser referido com constante 60; na convenção apresentada pelo Qdrant, isso corresponde a `k=61`. A implementação e a configuração exatas devem sempre ser registradas. Não comparar “RRF k=60” entre bibliotecas sem primeiro normalizar a fórmula e o índice inicial do rank.

RRF usa posição, não a magnitude do score original. Isso evita somar diretamente BM25 e similaridade vetorial em escalas incompatíveis, mas descarta a distância entre resultados. A etapa de fusão só reordena candidatos presentes nas listas de prefetch; candidatos ausentes de todas as listas não podem ser recuperados nela. Portanto, medir também o recall do pool de candidatos e o limite de prefetch.

### Evidência de benchmark publicada na documentação Qdrant

A configuração documentada compara dense, sparse e RRF em cinco datasets, com 200 candidatos por prefetch e RRF default `k=2`:

| Dataset | Dense nDCG@10 | Sparse nDCG@10 | RRF nDCG@10 | Δ vs. melhor individual | Custo mediano do segundo prefetch |
|---|---:|---:|---:|---:|---:|
| SciFact | 0,6239 | 0,6886 | **0,7175** | +0,0289 | +0,73 ms |
| ArguAna | 0,4905 | 0,4224 | **0,5216** | +0,0311 | +1,47 ms |
| WANDS | 0,6921 | 0,7098 | **0,7254** | +0,0156 | +0,60 ms |
| CodeSearchNet | 0,6299 | 0,5126 | **0,6555** | +0,0256 | +0,68 ms |
| DBPedia-entity | 0,4677 | 0,3857 | 0,4638 | -0,0039 | +0,64 ms |

Segundo a mesma documentação, o RRF supera o melhor retriever individual em quatro de cinco conjuntos; nesses quatro casos o IC de 95% exclui zero. DBPedia-entity é exceção. O setup usa uma shard, container ocioso, uma consulta por vez, sem quantização ou filtros, e os tempos são medianas naquele ambiente. Isso não é uma promessa de latência para o Zyphon: concorrência, shard fan-out, CPU, armazenamento e topologia mudam o resultado.

**Conclusão:** Qdrant é a principal referência inicial para implementação algorítmica em Rust e instrumentação de BM25/RRF. Não transplantar os internals do banco para o IAlocal; primeiro reproduzir e medir com corpus e carga próprios.

### Reprodução

Executar o teste de medição no checkout exato do Qdrant, em release, habilitando o teste `ignored` conforme o cabeçalho de `bm25_compare.rs`. Registrar número de documentos, seed, ambiente, variante, latência, recall e build time. O harness dessa referência mede BM25 interno, não a qualidade global do RAG.

## 2. txtai — reprodução BEIR

### Artefatos

- Notebook `examples/48_Benefits_of_hybrid_search.ipynb`.
- Helper `examples/benchmarks.py`.
- Teste `test/python/testscoring/testhybrid.py`.

O notebook seleciona NFCorpus, FiQA, ArguAna, SciDocs e SciFact e compara BM25, embeddings e hybrid. Mede nDCG@10, MAP@10, Recall@10, Precision@10, indexação, busca e RSS do processo. RSS é RAM residente em MB, não VRAM.

### Resultados que já estavam salvos no notebook upstream

| Dataset | BM25 nDCG@10 | Embeddings nDCG@10 | Hybrid nDCG@10 | Busca BM25 / Embeddings / Hybrid (s) |
|---|---:|---:|---:|---:|
| NFCorpus | 0,30639 | 0,30917 | **0,34531** | 0,96 / 3,33 / 3,57 |
| FiQA | 0,23559 | 0,36071 | **0,36642** | 12,84 / 58,83 / 68,42 |
| ArguAna | 0,45713 | 0,47781 | **0,48467** | 10,95 / 10,21 / 21,22 |
| SciDocs | 0,15063 | **0,21718** | 0,21104 | 1,42 / 4,41 / 6,43 |
| SciFact | 0,66324 | 0,65149 | **0,71305** | 0,93 / 1,48 / 2,35 |

Média macro simples, dando peso igual a cada dataset: Hybrid 0,42410; embeddings 0,40327; BM25 0,36260. Isso é um resumo descritivo desses cinco outputs, não um score oficial agregado/ponderado do BEIR.

**Leitura:** hybrid lidera nDCG@10 em quatro de cinco datasets e perde em SciDocs. Em ArguAna, por exemplo, o tempo de busca registrado é 21,22 s para hybrid contra 10,21 s para embeddings. Melhorar ranking pode custar latência e RAM. O notebook upstream tem outputs gravados, mas eles **não foram reproduzidos nesta execução** e não são medições do Zyphon. O metadata registra ambiente GPU T4; dependências e configuração precisam ser fixadas antes de comparar tempos.

O experimento utiliza cinco datasets; BEIR tem 18 datasets heterogêneos. Portanto, não chamar esse recorte de cobertura completa BEIR.

### Protocolo de reprodução

- Checkout do commit pinado e ambiente virtual isolado.
- Fixar versões de Python, txtai, dependências, modelo e backend.
- Reutilizar exatamente os cinco datasets e comandos do notebook na primeira reprodução.
- Separar saídas novas em JSON/CSV, sem sobrescrever resultados originais do notebook.
- Rodar ao menos três repetições por método; informar mediana e dispersão.
- Registrar versão do corpus, CPU, RAM, GPU/VRAM, sistema, indexação, busca e nDCG/MAP/Recall/P@10.
- Em seguida, acrescentar consultas representativas de código e documentação do IAlocal.

## 3. Haystack — fusão e hierarquia

Os três testes preservados cobrem:

- BM25: parâmetros, top_k, filtros, sync/async, serialização e erros.
- Auto-merging: pai/filho, metadados ausentes, pai não encontrado, múltiplos níveis, thresholds e folhas duplicadas.
- DocumentJoiner: modos de fusão, RRF, DBSF, duplicatas, scores nulos/não finitos, pesos e top_k.

Esses testes são fortes como especificação de comportamento e casos-limite dos componentes escolhidos, mas não são benchmark de relevância. Direção de adaptação: manter os locators do IAlocal; fazer busca nos chunks pequenos e expandir para o pai sob demanda, limitando expansão pelo orçamento do AMCS.

## 4. RAGFlow — integração agentic e orçamento

Os testes preservados incluem retrieval text/dense/hybrid, pesos, thresholds, paginação e agregações; reranking com serviço externo; orçamento AnySearch preservando evidências/imagens e rejeitando conteúdo multimodal excessivo; e ajuste de mensagens dentro do limite de contexto, mantendo system prompt.

O teste de reranking depende de `SILICONFLOW_API_KEY` e endpoint; retrieval integration usa TEI configurado. Isso precisa ser declarado na reprodução, sem tratar um teste não executável por falta de serviço como aprovação.

Direção para BA: estudar o controlador de recuperação e a política de encaixe de contexto como complemento ao AMCS/adaptive memory controller existente; não substituir a política atual nem permitir ciclos agentic sem limite explícito de chamadas, tokens e tempo.

## 5. Microsoft GraphRAG — grafo, dependências e análise global

Os testes arquivados cobrem merge de entidades e relações, remoção de arestas órfãs, comunidades, deduplicação/normalização de arestas, determinismo por seed, cobertura de nós e não mutação da entrada.

O paper original GraphRAG relata ganhos de abrangência e diversidade em tarefas de síntese global sobre corpus grandes. Essa prova é específica à classe de perguntas globais/sensemaking; não significa que GraphRAG seja melhor para localizar função, símbolo ou linha de código.

Para o IAlocal, iniciar o grafo de dependências de forma determinística via AST, imports, chamadas, referências a classes/rotas/eventos e manifests. Cada aresta deve reter origem, caminho, intervalo, commit/hash e validade. Extração por modelo deve ser enriquecimento de relações ambíguas, nunca fonte única de verdade.

## 6. LlamaIndex — chunking semântico e hierarquia

Os testes selecionados demonstram (1) que a geração de consultas usa a via assíncrona do LLM no método assíncrono e (2) o agrupamento/segmentação semântica com embeddings controlados.

O teste de fusion selecionado não avalia a qualidade do ranking; os testes escolhidos também não demonstram ganho de auto-merging ou hierarquia em corpus real. Por isso, a evidência deste projeto continua abaixo da dos demais para decisão de qualidade.

Critérios adicionais antes de qualquer adaptação: limites de função/classe não podem ser cortados arbitrariamente; verificar chunk overlap, contexto pai recuperado, estabilidade de IDs, custo de remontagem, duplicação e impacto em Recall/MRR/nDCG.

## 7. Benchmark unificado do IAlocal

### Dataset inicial

Montar 120 consultas rotuladas em seis classes:
1. símbolo, API, função e identificador exato;
2. erro, stack trace, bug e configuração;
3. dependências entre arquivos e módulos;
4. integração de runtime, agentes e orçamento de contexto;
5. commits, PRs e mudanças entre versões;
6. perguntas globais, decisões de arquitetura e síntese de subsistemas.

Cada consulta tem evidências esperadas (arquivo/intervalo), grau de relevância 0–3 e regra de resposta/abstenção. Separar conjunto de tuning do conjunto retido; nunca ajustar pesos no conjunto final.

### Variantes

| ID | Configuração |
|---|---|
| B0 | Deep Inspection atual — baseline lexical |
| B1 | Embeddings isolados |
| B2 | Lexical + semântico, RRF com pesos iguais |
| B3 | RRF ponderado, pesos calibrados só no tuning set |
| B4 | DBSF |
| B5 | Melhor híbrido + reranker em pool limitado |
| B6 | Recuperação hierárquica com expansão pai sob demanda |
| B7 | Grafo determinístico para perguntas relacionais |
| B8 | Controlador agentic limitado combinando rotas vencedoras |

### Métricas

- Relevância: Recall@5/10, MRR@10, nDCG@10, candidate recall antes de fusão.
- Evidência: cobertura, precisão de arquivo/linha, proveniência, integridade do hash.
- Custo: P50/P95/P99, CPU, pico RSS, VRAM, tamanho do índice, tempo de atualização.
- Robustez: arquivos modificados/removidos/renomeados, stale results, identificadores exatos, consultas sem resposta e abstenção.
- Agentic: iterações, chamadas, tokens, latência total e paragem por orçamento.

### Gates propostos

- **R0 — proveniência/licença:** verificar fonte, commit, licença, NOTICE e dependências por arquivo. Apache-2.0 permanece isolado enquanto o IAlocal tiver GPL-2.0-only.
- **R1 — baseline:** congelar commit do corpus, dataset, perguntas e resultados B0.
- **R2 — qualidade:** exigir melhoria na classe-alvo no conjunto retido, com bootstrap pareado e IC 95%. Meta de engenharia inicial: +3% relativo em nDCG@10; sem regressão relevante em classes críticas. Resultado inconclusivo não ativa componente por padrão.
- **R3 — custo:** P95, RAM/VRAM e indexação devem caber no orçamento real do Zyphon/AMCS, sem OOM, swap storm ou degradação sustentada.
- **R4 — validade:** toda evidência mantém path, linhas, commit/hash e data do índice; alteração/remoção invalida registros antigos.
- **R5 — agentic/graph:** limites explícitos de chamadas, iterações, tokens e tempo; só habilitar grafo nas classes em que provar ganho.

## Estado real desta fase

Foram inspecionados e arquivados testes/harnesses upstream e os outputs históricos do notebook txtai. **Nenhum teste upstream foi executado aqui e nenhum benchmark foi reproduzido nesta sessão.** Os resultados numéricos acima são dados publicados pelos projetos, não medições novas do IAlocal. Não temos controle do processo local do Zyphon nesta sessão.

A próxima execução prática exige checkouts upstream isolados, datasets, ambientes/dependências fixados e serviços externos para alguns testes do RAGFlow; depois, reproduzir B0–B8 no snapshot versionado do IAlocal. Publicar artefatos CSV/JSON com hardware, configuração e commit.

## Licença e isolamento

O LICENSE raiz do IAlocal declara GNU GPL versão 2 sem cláusula visível “or later”. Haystack, Qdrant, RAGFlow e txtai usam Apache-2.0; seus snapshots permanecem agregados e isolados. LlamaIndex e GraphRAG têm MIT. Revisar copyright, NOTICE, arquivos individuais e dependências antes de qualquer reutilização. Os snapshots upstream permanecem isolados e não são importados. O protótipo first-party desta PR adiciona somente módulos próprios ao runtime, sem novas dependências.


## 8. Protótipo integrado ao IAlocal — 18/12/2026

A investigação já avançou para uma primeira implementação própria, isolada no mesmo PR #364:

- `agent/retrieval_fusion.py`: RRF puro em Python, sem dependência externa, rank de base 1 e `k=60`; valida pesos, IDs, duplicatas, limites e empates.
- `agent/attachment_semantic.py`: índice vetorial sidecar em SQLite, com janelas-filhas de 1.200 caracteres, sobreposição de 120 caracteres, vetores float32 e validação de hash nos trechos recuperados.
- `agent/attachment_processor.py`: a rota semântica é combinada com Deep Inspection lexical por RRF, usando o chunk pai como identidade de candidato. A evidência vencedora preserva byte range, linhas e SHA.
- O AMCS e o seletor de contexto já existentes continuam controlando o orçamento do prompt; não foi criado outro controlador de memória.

### Ativação e fallback

A busca semântica fica **desativada por padrão**. A ativação explícita usa `IALOCAL_SEMANTIC_RETRIEVAL=1`; o modelo padrão é `embeddinggemma:latest`, sem download automático. A URL padrão é loopback `http://127.0.0.1:11434`, e o cliente rejeita endpoints não locais.

Se o Ollama, o modelo ou o sidecar falharem, o chat continua pelo Deep Inspection lexical e registra `semantic_unavailable:<código>` em `retrieval_fallback`. O sidecar é vinculado ao SHA do anexo, versão do índice, modelo, prefixos de embedding e título do arquivo; vetores não substituem a fonte original. Para EmbeddingGemma, consultas recebem `task: search result | query: ...` e documentos recebem `title: <nome do arquivo> | text: ...`. O cliente desabilita proxies do ambiente e não segue redirects para impedir que o conteúdo local seja encaminhado a outro host.

### Limites explícitos

- O índice semântico limita o trabalho a 8.192 segmentos-filhos por anexo; além desse limite, a rota lexical continua disponível.
- A busca semântica é executada somente para anexos grandes que já passam pelo caminho Deep Inspection.
- O RRF combina ranks e não soma scores incompatíveis. A identidade fusionada é o chunk pai; o conteúdo entregue continua sendo a janela-filho com locator verificado.
- Esta é uma primeira fatia híbrida em Python; o RRF ainda não foi portado para Rust. Não é uma implementação completa de GraphRAG nem de expansão automática de pais do Haystack.
- Os testes adicionados usam um embedder determinístico falso para testar persistência, hashes, RRF, ativação e fallback. Eles não medem a qualidade do embedding real.

### Próximos gates de implementação/validação

1. Executar CI Python 3.10/3.12 e corrigir eventuais regressões.
2. Ativar opt-in no Zyphon com o modelo local já instalado; medir tempo de indexação, RSS/VRAM, latência e tamanho do sidecar.
3. Comparar lexical, semântico e híbrido usando consultas rotuladas do IAlocal.
4. Somente após os resultados, calibrar janela, overlap, pesos e constante RRF.
5. Implementar expansão de contexto pai sob demanda e grafo determinístico como fatias seguintes, cada uma com testes próprios.

**Estado desta sessão:** código e testes adicionados à branch; CI ainda precisa executar. Não declarar ganho de qualidade antes do benchmark no corpus real.
