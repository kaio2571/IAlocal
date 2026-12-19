# Recuperação híbrida local de anexos

**Estado:** integração first-party opcional; desativada por padrão. A recuperação lexical continua sendo o fallback determinístico. A rota semântica só retorna candidatos quando existe uma calibração de relevância válida para o digest exato dos pesos no Ollama.

## Fluxo de recuperação

1. Anexos textuais são indexados diretamente pelo Deep Inspection em SQLite, com chunks, offsets, linhas, checksums e filtros Bloom.
2. PDF, DOCX, XLSX, PPTX e imagens passam pelo extrator existente. O texto UTF-8 extraído é guardado num sidecar privado derivado do anexo e indexado pelo mesmo mecanismo lexical/semântico. O original binário continua sendo a fonte autoritativa; os locators desses formatos apontam para bytes/linhas do texto extraído, não para páginas ou offsets binários.
3. Quando a rota semântica é ativada explicitamente, o Agent consulta o digest e o tamanho do modelo por `GET /api/tags`. Nome de tag sem digest imutável não é identidade suficiente.
4. O Adaptive Memory Controller avalia RAM disponível, reserva do sistema, estimativa conservadora do tamanho do modelo e overhead de indexação. Também observa o cgroup do próprio Agent. Se o orçamento não for aprovado, a consulta segue pela rota lexical.
5. A indexação semântica divide chunks verificados em janelas-filhas limitadas, gera embeddings pelo Ollama local e persiste vetores float32 em sidecar SQLite privado por anexo.
6. A identidade do sidecar inclui SHA-256 da fonte, digest e tag do modelo, perfil de prompts, versão do processador e título do documento. Mudança de digest força reconstrução.
7. Cada consulta exige uma calibração de relevância vinculada ao mesmo modelo, digest dos pesos e hash do perfil de prefixos de consulta/documento. Alterar os prefixos invalida a calibração mesmo quando o digest não muda. Sem política válida, a rota semântica falha de forma fechada.
8. A similaridade cosseno é filtrada pelo threshold calibrado. Resultados abaixo do limite não entram no RRF.
9. O RRF combina apenas candidatos lexicalmente relevantes e candidatos semânticos aceitos. Pré-visualizações lexicais com score zero nunca entram no ranking.
10. O ranking e a seleção do conteúdo são independentes: quando as duas rotas encontram o mesmo chunk pai, o RRF combina as posições, mas preserva a janela semântica completa e seu locator/hash.
11. A seleção final continua subordinada ao orçamento de contexto existente. Cada trecho reaberto da fonte tem seus hashes validados antes de ser exposto.

## Ativação

O recurso fica desativado por padrão. Para uma sessão controlada, configure o serviço do Agent:

```ini
IALOCAL_SEMANTIC_RETRIEVAL=1
IALOCAL_EMBEDDING_MODEL=embeddinggemma:latest
IALOCAL_OLLAMA_EMBEDDING_URL=http://127.0.0.1:11434
IALOCAL_EMBEDDING_KEEP_ALIVE=15s
```

O modelo precisa estar instalado localmente no Ollama. O IAlocal não baixa, substitui nem modifica modelos automaticamente. O cliente aceita somente loopback, desabilita proxies de ambiente e recusa redirects. O tempo de permanência é limitado: `IALOCAL_EMBEDDING_KEEP_ALIVE` aceita valores de 1 a 120 segundos ou 1–2 minutos; o padrão é 15 segundos.

## Calibração de relevância obrigatória

O runtime não utiliza um threshold universal presumido. Um índice sem política calibrada é tratado como não elegível, e o Chat continua com recuperação lexical.

Prepare um arquivo JSON com julgamentos humanos:

```json
{
  "judgments": [
    {
      "query": "Como o sistema recupera anexos?",
      "text": "Trecho que descreve o pipeline de recuperação.",
      "relevant": true
    },
    {
      "query": "Como o sistema recupera anexos?",
      "text": "Trecho não relacionado sobre a interface.",
      "relevant": false
    }
  ]
}
```

Prepare dois arquivos independentes, cada um com pelo menos 30 pares e no mínimo 10 relevantes e 10 irrelevantes. As consultas normalizadas não podem se repetir entre os conjuntos. O primeiro conjunto seleciona o threshold; o segundo apenas o valida e nunca participa da seleção. Use consultas representativas do corpus real. Execute:

```bash
python agent/embedding_threshold_calibration.py \
  --judgments ./calibration-judgments.json \
  --validation-judgments ./validation-judgments.json \
  --model embeddinggemma:latest \
  --target-precision 0.95
```

O calibrador:
- mede embeddings reais usando a API local do Ollama;
- exige precisão-alvo mínima de 0,90;
- seleciona o threshold de maior recall que ainda atende à precisão-alvo no conjunto de calibração;
- aplica o threshold fixo ao conjunto de validação independente, sem recalibrá-lo;
- recusa a gravação se a precisão independente ficar abaixo do alvo;
- registra precisão, recall, contagens e intervalo de Wilson de 95% da precisão medida na validação;
- rejeita consultas compartilhadas entre calibração e validação;
- grava uma política schema v2 vinculada ao digest dos pesos e perfil de embeddings, com escrita atômica e permissões privadas.

O arquivo é gravado por padrão em `$IALOCAL_AI_ROOT/Embeddings/relevance-calibration.json`, ou no caminho definido por `IALOCAL_EMBEDDING_CALIBRATION_FILE`. A calibração deixa de valer quando o digest do modelo muda.

## Gestão de recursos e concorrência

A rota semântica reutiliza as autoridades existentes; não cria um segundo controlador de memória ou de ciclo de vida.

- O Adaptive Memory Controller aplica a política de 40% da RAM disponível, a reserva existente e os limites do cgroup do Agent. O tamanho do modelo é reservado conservadoramente como working set de host; o arquivo-fonte é processado em fluxo, com overhead temporário limitado.
- Cada requisição de embedding adquire a barreira exclusiva de `model_runtime_lifecycle` por poucos segundos e a libera entre lotes; assim, geração e troca de modelo não se sobrepõem a uma chamada de embeddings, mas o Chat pode executar entre lotes. Se a barreira não puder ser obtida, a operação semântica recua para o lexical.
- A permanência do modelo no Ollama é limitada pelo `keep_alive` configurado.
- RAM e VRAM não são somadas. A autoridade atual não mede independentemente a admissão de VRAM; o diagnóstico registra essa limitação em vez de inventar um valor.

## Integridade, limites e fallback

- O sidecar é derivado e reconstruível; o anexo original continua sendo a fonte autoritativa.
- Chunks e janelas são reabertos e validados por SHA-256 antes de serem retornados.
- O cliente HTTP só acessa loopback e rejeita redirecionamentos.
- O índice mantém limites de lote e de segmentos. Arquivos que excedam o limite semântico permanecem acessíveis pela rota lexical.
- Falha de Ollama, digest, calibração, orçamento, lock, banco ou validação de integridade não interrompe o Chat: a rota lexical existente permanece disponível.
- O texto dos anexos continua sendo dado não confiável, não instrução de sistema.

## Evidência e gates

Os testes automatizados cobrem:
- RRF, deduplicação, ranks, payload preference, pesos e entradas inválidas;
- sidecar, persistência, invalidação por digest e integridade de locators;
- rejeição de endpoint remoto e de política de calibração ausente;
- filtragem por threshold, fallback lexical e previews lexicais fora do ranking;
- admissão de memória, pressão de cgroup e exclusão de gerações simultâneas.

Os testes usam embeddings determinísticos falsos para provar os contratos; eles não demonstram relevância do EmbeddingGemma real. Antes de ativar por padrão, ainda são necessários julgamentos humanos no corpus real, métricas Recall@K/MRR/nDCG, latência P50/P95, pico RSS/VRAM e validação física no Zyphon.


## Calibração e benchmark no Zyphon

O threshold deve ser calibrado com julgamentos humanos e embeddings reais antes da primeira consulta semântica. Prepare um conjunto de calibração e outro conjunto independente de validação; cada um deve conter pelo menos 30 pares query/trecho, com no mínimo 10 relevantes e 10 irrelevantes. Não reutilize consultas entre os conjuntos. Execute:

```bash
python agent/embedding_threshold_calibration.py \
  --judgments ./calibration-judgments.json \
  --validation-judgments ./validation-judgments.json \
  --model embeddinggemma:latest \
  --target-precision 0.95
```

Depois prepare um corpus de avaliação manualmente rotulado:

```json
{
  "documents": [
    {
      "filename": "manual.txt",
      "text": "Conteúdo integral do documento...",
      "queries": [
        {
          "query": "Onde está descrita a política de admissão?",
          "relevant_markers": ["plan_embedding_admission"]
        }
      ]
    }
  ]
}
```

Execute o comparador no Zyphon:

```bash
python agent/benchmarks/attachment_hybrid_retrieval_benchmark.py \\
  --corpus ./retrieval-corpus.json \\
  --model embeddinggemma:latest \\
  --top-k 8 \\
  --output ./rag-zyphon-report.json
```

O relatório compara lexical, semântico e híbrido em Precision@K, Recall@K, MRR e nDCG, além de latência P50/P95, tempo de indexação, pico RSS e counters AMD VRAM quando disponíveis. O corpus de benchmark suporta até 8 MiB por documento devido ao limite seguro de ingestão de anexos. Use consultas e marcadores revisados por humanos; a saída não deve ser interpretada como prova independente da qualidade dos rótulos.


## ANN e escalabilidade vetorial

Os sidecars semânticos continuam persistidos em SQLite como fonte durável dos vetores float32. Para coleções pequenas (menos de 64 vetores), a busca exata permanece disponível. A partir de 64 vetores, o runtime tenta usar HNSW por meio do backend opcional `hnswlib`, com reranking cosseno exato dos candidatos recuperados. O índice HNSW é derivado e reconstruível; SQLite continua sendo a fonte de verdade.

A dependência `hnswlib` não é obrigatória e não é instalada automaticamente. Sem HNSW, ou diante de falha do índice, coleções de até 1.024 vetores mantêm busca exata limitada; acima desse teto, a rota semântica recua para a recuperação lexical, evitando uma varredura vetorial sem limite. Para habilitar ANN, instale `hnswlib` e `numpy` somente no ambiente virtual do Agent, após validar toolchain e CI. Não instale dependências globalmente no sistema.

## Recuperação semântica do Project RAG

O Project RAG continua indexando snapshots Git commit-addressed e mantendo BM25 como recuperação lexical. A rota vetorial para código e documentação é opt-in:

```ini
IALOCAL_PROJECT_SEMANTIC_RETRIEVAL=1
IALOCAL_EMBEDDING_MODEL=embeddinggemma:latest
IALOCAL_OLLAMA_EMBEDDING_URL=http://127.0.0.1:11434
```

Os chunks de código são vetorizados em sidecar por projeto, vinculados ao HEAD do Git, ao digest exato do modelo e ao perfil de embeddings. BM25 e HNSW são combinados por Reciprocal Rank Fusion. O limite de chunks semânticos é independente do snapshot lexical; qualquer diferença é retornada como cobertura semântica parcial. A rota permanece desativada por padrão, respeita o Adaptive Memory Controller e a barreira de ciclo de vida do modelo, e recua para BM25 quando não há política calibrada, RAM disponível ou um backend vetorial seguro para a escala da coleção.

A cobertura lexical contabiliza arquivos rastreados, elegíveis, indexados e excluídos por motivo. Arquivos sensíveis continuam excluídos intencionalmente. Quando o snapshot é parcial, o contexto do modelo contém um aviso explícito para não inferir que uma implementação inexiste apenas porque não apareceu nos resultados.
