# Project RAG: busca híbrida e snapshot do worktree

## Recuperação lexical e semântica

O Project RAG mantém BM25 como caminho lexical determinístico. A recuperação semântica é uma segunda rota opcional, executada localmente pelo Ollama e combinada com BM25 por Reciprocal Rank Fusion (RRF).

A rota semântica é ativada pela mesma configuração já usada para a recuperação semântica de anexos:

```bash
IALOCAL_SEMANTIC_RETRIEVAL=1
```

O modelo padrão é `embeddinggemma:latest`. A indexação trabalha em lotes limitados (padrão: 8 trechos) e a busca mantém somente os vetores top-k em memória. Para selecionar outro modelo de embeddings instalado no Ollama:

```bash
IALOCAL_PROJECT_RAG_EMBEDDING_MODEL=nomic-embed-text:latest
```

O modelo deve estar disponível no Ollama local. As chamadas usam o cliente loopback já existente, verificam a identidade imutável (digest) do modelo e passam pelo Adaptive Memory Controller antes da indexação. O banco SQLite do projeto mantém os vetores associados ao SHA do commit, fingerprint do worktree, digest do modelo e perfil de embedding. Alterações nesses identificadores invalidam e reconstroem o índice semântico.

A busca semântica não substitui BM25: ambos os rankings são combinados por RRF, preservando proveniência de arquivo, linhas e hash do conteúdo. Se Ollama, embeddings ou admissão de memória falharem, o Project RAG mantém BM25 e informa `semantic_status=fallback`. Com a variável desativada ou ausente, o modo continua lexical.

**Limite conhecido:** RRF combina posições, não representa confiança calibrada. O índice semântico faz varredura linear dos vetores SQLite; não há ANN nem reranker nesta etapa. Os testes com embeddings falsos verificam o contrato de integração e não medem a qualidade real do EmbeddingGemma. A qualidade semântica precisa ser medida com consultas e relevâncias humanas no corpus real.

## Snapshot Git e alterações locais

O Project RAG captura o SHA do repositório uma vez e usa esse mesmo SHA em `git ls-tree`. Os objetos são lidos pelos blob OIDs retornados por essa árvore; uma movimentação posterior de `HEAD` não altera o snapshot em construção.

Sobre o commit capturado, o índice aplica um overlay das alterações locais:

- arquivos rastreados modificados ou staged são lidos do worktree;
- arquivos não rastreados e não ignorados são incluídos;
- arquivos apagados deixam de aparecer, em vez de ressurgirem pela versão antiga do commit;
- caminhos com symlinks, arquivos não regulares, tipos não suportados ou arquivos fora dos limites são excluídos;
- somente caminhos indexáveis e leituras regulares limitadas são admitidos.

O overlay tem limites de 1.200 arquivos, 8 MiB agregados e 256 KiB por arquivo. O resultado informa quando a captura local excede os limites. O cache é invalidado pelo SHA do commit **e** por um fingerprint SHA-256 determinístico dos arquivos locais alterados. Assim, uma edição não commitada no mesmo caminho gera rebuild mesmo que o SHA Git permaneça igual.

Trechos vindos do worktree recebem um identificador `WORKTREE:<sha256>`, diferente de um Git blob OID, para não sugerir falsamente que o conteúdo já existe em um commit. Os trechos continuam sendo contexto não confiável e devem ser citados pelo caminho e intervalo de linhas.

## Validação

Os testes de integração cobrem: edição rastreada sem commit, arquivo novo não rastreado, invalidação por mudança de conteúdo local, remoção de arquivo apagado, corrida em que `HEAD` avança entre a captura e a leitura da árvore e recuperação híbrida com um cliente de embeddings determinístico. Esses testes verificam comportamento estrutural; não substituem a validação de relevância com EmbeddingGemma no Zyphon.
