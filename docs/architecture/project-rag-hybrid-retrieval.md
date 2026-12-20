# Project RAG: recuperação híbrida, cobertura e worktree

## Arquitetura de recuperação

O Project RAG preserva BM25 como caminho lexical determinístico e fallback. A recuperação semântica de código/documentação usa o módulo `project_semantic.py`, embeddings locais via Ollama e Reciprocal Rank Fusion (RRF). A rota é opt-in:

```ini
IALOCAL_PROJECT_SEMANTIC_RETRIEVAL=1
```

A rota vetorial depende de uma política de relevância calibrada e validada em conjuntos independentes. Sem política válida, sem admissão de memória, sem serviço de embeddings ou sem backend vetorial seguro para o tamanho da coleção, o sistema retorna ao BM25 e informa o fallback. A calibração v2 é vinculada ao digest do modelo e ao perfil de embeddings; políticas antigas sem validação independente precisam ser refeitas.

SQLite permanece a fonte persistente dos vetores. Para coleções pequenas, a busca exata é mantida. A partir de 64 vetores, o runtime pode usar HNSW com `hnswlib` e reranking cosseno exato dos candidatos. A dependência é opcional e não é instalada globalmente. Sem HNSW, a busca exata fica limitada a 1.024 vetores; acima disso a rota semântica recua para BM25, evitando uma varredura vetorial ilimitada.

## Snapshot Git e alterações locais

O índice captura o SHA do Git uma vez e usa o mesmo SHA em `git ls-tree`; a leitura dos blobs não volta a resolver a referência móvel `HEAD`. Sobre esse snapshot, aplica um overlay limitado das alterações locais:

- arquivos rastreados modificados ou staged são lidos do worktree;
- arquivos não rastreados e não ignorados são incluídos;
- arquivos removidos deixam de reaparecer pela versão antiga do commit;
- symlinks, caminhos inseguros, arquivos especiais e arquivos acima dos limites são excluídos;
- leituras usam descritores com `O_NOFOLLOW` e verificam a estabilidade do arquivo.

Limites do overlay: 1.200 caminhos, 8 MiB agregados e 256 KiB por arquivo. O snapshot divulga truncamento e quantidade de alterações locais. Trechos do worktree recebem `WORKTREE:<sha256>`, não um blob OID de commit.

O cache lexical é invalidado pelo SHA do Git e por um fingerprint SHA-256 determinístico das alterações locais. O índice vetorial também compara esse fingerprint, além do SHA, digest do modelo e perfil de embeddings. Assim, uma edição local sem commit invalida tanto o BM25 quanto os embeddings correspondentes.

## Cobertura e transparência

A cobertura contabiliza todos os caminhos rastreados no Git antes dos filtros e classifica exclusões por motivo: diretórios ignorados, arquivos sensíveis, extensões não suportadas, tamanho individual, limites de snapshot, entradas inválidas e conteúdo vazio/não indexável. A cobertura é medida por arquivos e bytes e persistida no cache. Arquivos sensíveis permanecem excluídos intencionalmente.

Quando a cobertura é parcial, o contexto do modelo inclui um aviso explícito: ausência de resultado não demonstra que uma implementação inexiste. O contexto também identifica quando os trechos vêm de alterações locais e preserva caminho, intervalo de linhas e hash do conteúdo.

## Compatibilidade e validação

BM25 continua ativo por padrão; embeddings e ANN não são habilitados automaticamente. Nenhuma mudança instala pesos, baixa modelos ou altera limites de RAM/VRAM ou concorrência global. Testes determinísticos validam os contratos de indexação, cache, fallback e segurança. Eles não substituem a calibração humana nem o benchmark real com EmbeddingGemma e a validação física no Zyphon.
