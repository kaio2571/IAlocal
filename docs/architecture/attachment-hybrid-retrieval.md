# Recuperação híbrida local para anexos

**Status:** protótipo integrado em PR #364; sem ativação automática. Testes de integração local e benchmark de qualidade permanecem pendentes.

## Fluxo

1. O Deep Inspection existente constrói o índice lexical em SQLite, com Bloom filters, offsets, hashes e retomada.
2. Com a opção semântica habilitada, o IAlocal divide cada chunk lexical em janelas-filhas com sobreposição limitada.
3. O Ollama local gera embeddings pela rota `POST /api/embed`. Nenhum endpoint remoto é aceito; o cliente permite somente loopback.
4. Para `embeddinggemma`/`embeddinggemma-2`, as consultas usam `task: search result | query: ...`; os documentos usam `title: <nome do arquivo> | text: ...`. Outros modelos não recebem prefixos automaticamente. `IALOCAL_EMBEDDING_QUERY_PREFIX` e `IALOCAL_EMBEDDING_DOCUMENT_PREFIX` permitem ajustar o perfil.
5. Os vetores são persistidos em `semantic.sqlite3` por anexo, modelo, SHA-256 da fonte e hash do perfil de prompts.
6. A consulta semântica calcula similaridade cosseno e valida os bytes do trecho e do chunk pai antes de devolver a evidência.
7. O RRF combina as listas lexical e semântica por identidade do chunk pai. A fórmula usa rank de base 1 e `k=60`; scores brutos de BM25/cosseno não são somados.
8. A lógica existente de seleção e orçamento de contexto escolhe evidências que cabem na janela do modelo. Os metadados registram rotas, ranks e hashes.

## Ativação controlada

O recurso permanece desabilitado por padrão. Para uma sessão de teste, configure o serviço do Agent com:

```ini
IALOCAL_SEMANTIC_RETRIEVAL=1
IALOCAL_EMBEDDING_MODEL=embeddinggemma:latest
IALOCAL_OLLAMA_EMBEDDING_URL=http://127.0.0.1:11434
```

O modelo precisa estar instalado no Ollama. O IAlocal não baixa nem substitui modelos automaticamente. Reinicie o serviço do Agent depois de alterar as variáveis. Para outros modelos, os prefixos padrão ficam vazios; pode ajustar os dois prefixos via ambiente (use string vazia para desativar).

O modelo padrão coincide com a referência de modelo de embeddings utilizada no ambiente de desenvolvimento; confirme com `ollama list` antes da ativação. Outro modelo local pode ser configurado por `IALOCAL_EMBEDDING_MODEL`.

## Limites e segurança

- Sem dependências Python adicionais: cliente HTTP usa a biblioteca padrão.
- Embeddings são opcionais e só são calculados para anexos que já entraram em Deep Inspection.
- O sidecar é privado, fica junto ao anexo e é invalidado quando muda o SHA da fonte, a versão do processador, o modelo, os prefixos de tarefa ou o título do documento.
- O cliente HTTP usa apenas loopback, desabilita proxies de ambiente e recusa redirects para outros endpoints.
- Vetores são armazenados como float32. A implementação limita lotes e quantidade de segmentos; documentos acima do limite semântico continuam acessíveis pela rota lexical.
- Se Ollama, modelo, endpoint ou índice semântico falharem, a conversa continua pela rota lexical e a causa fica registrada em `retrieval_fallback`.
- Nenhum conteúdo do anexo é enviado para um servidor externo; o endpoint de embeddings é restringido a loopback.
- A expansão de contexto continua subordinada ao orçamento atual do Agent; o índice semântico não autoriza inserir o documento inteiro no prompt.

## O que os testes cobrem

- RRF: fórmula, pesos, deduplicação, empates, limites e entradas inválidas.
- Semantic index: persistência, reutilização, invalidação por modelo, verificação de byte locator e rejeição de endpoint remoto.
- Integração: modo opt-in, combinação das duas rotas e fallback lexical em caso de indisponibilidade.

Esses testes automatizados verificam contratos e encadeamento com embeddings determinísticos falsos. Eles não substituem o benchmark com `embeddinggemma` real, nem medem Recall@K/MRR/nDCG, latência ou RAM/VRAM no Zyphon.

## Próximas medições

1. Reproduzir as consultas de referência com `embeddinggemma:latest` no Zyphon.
2. Comparar baseline lexical, semântico isolado e lexical + semântico/RRF.
3. Medir P50/P95, pico RSS/VRAM, tempo de indexação e tamanho do sidecar.
4. Avaliar arquivos de código com símbolos exatos, stack traces, consultas sem termos coincidentes e perguntas multi-hop.
5. Só então ajustar `k`, limites de prefetch, janelas e políticas de expansão hierárquica.
