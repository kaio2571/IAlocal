# Chat File Intelligence — arquitetura e contratos

**Status:** implementação incremental; intake e rotas HTTP FI-02 disponíveis, sem UI, parsers ou integração ao streaming (2026-12-02).
**Escopo:** anexos locais no chat do IAlocal  
**Princípio:** leitura e recuperação de documentos são capacidades distintas da geração de arquivos já existente.

## 1. Estado de referência

Esta proposta parte do código inspecionado em `main`:
- `pages/chat.html` contém o formulário e o composer do chat.
- `assets/app.js` envia mensagens para `/v1/chat/stream` ou `/v1/chat/files/stream`.
- `agent/ialocal_agent.py` recebe JSON, valida o tamanho do corpo, normaliza mensagens e encaminha a conversa ao Ollama.
- `/v1/chat/files/stream` é geração estruturada de arquivos (JSON Schema), não ingestão de anexos.
- A biblioteca atual é destinada aos artefatos gerados pelo assistente e não deve ser reutilizada como depósito de anexos de entrada.

O estado atual precisa ser revalidado na branch de implementação antes de qualquer alteração funcional.

## 2. Objetivo e não objetivos

### Objetivo
Permitir selecionar arquivos no composer, transferi-los somente ao agente local, validar e extrair seu conteúdo, preservar proveniência e disponibilizar contexto relevante ao modelo local.

### Não objetivos da primeira entrega
- Executar arquivos, macros, scripts ou conteúdo incorporado.
- Enviar documentos para serviços externos.
- Fazer OCR, indexação vetorial ou processamento multimodal sem dependências e capacidades verificadas.
- Alegar que o modelo leu ou compreendeu integralmente um documento quando apenas parte dele foi enviada.
- Alterar o fluxo de geração estruturada de arquivos.

## 3. Arquitetura lógica

```text
Chat Composer
  -> Attachment Queue (browser memory only until send)
  -> POST /v1/chat/attachments/ingest
  -> File Intake + Validation
  -> Local Attachment Store + Manifest
  -> Format Processors
  -> Normalized Document Representation
  -> Context Planner (FCI / sequential inspection / retrieval)
  -> Existing Chat Stream -> Ollama
```

Responsabilidades:
- **Frontend:** seleção múltipla, chips removíveis, estado de upload, limites e feedback acessível.
- **Intake:** validar nome, extensão, MIME declarado e assinatura quando aplicável; impor limites antes de alocar ou persistir.
- **Storage:** diretório privado no workspace do agente, nomes internos gerados pelo sistema, sem confiar em caminhos fornecidos pelo usuário.
- **Processors:** extrair texto/estrutura sem executar conteúdo; cada processador declara versão, limites e capacidades.
- **Manifest:** registrar identidade, hash, bytes, tipo, páginas/abas/linhas, extração, exclusões e erros.
- **Context Planner:** selecionar modo de contexto segundo o orçamento efetivo e registrar cobertura.
- **Chat Adapter:** acrescentar conteúdo e referências ao contexto existente sem mudar a semântica das rotas de geração de arquivos.

## 4. Contratos de dados

### AttachmentManifest v1
Campos obrigatórios:
- `attachment_id`: identificador aleatório gerado pelo agente.
- `conversation_id`: identificador opaco validado; não é caminho.
- `original_name`: nome de exibição sanitizado.
- `media_type_detected`: tipo detectado pelo processador.
- `extension`: extensão normalizada.
- `size_bytes`: tamanho original.
- `sha256`: hash dos bytes originais.
- `status`: `accepted | processing | ready | partial | rejected | failed`.
- `processor_id` e `processor_version`.
- `created_at` e `expires_at`.
- `extraction`: contagem de páginas/abas/linhas/bytes, conforme o formato.
- `coverage`: `complete | partial | none`.
- `warnings` e `exclusions`: listas explícitas.

### DocumentChunk v1
- `attachment_id`, `chunk_id`, `content`.
- `locator`: página, folha/aba, intervalo de células, linhas ou offset.
- `source_sha256`, `processor_version`.
- `token_estimate`, `estimate_method`, `confidence`.
- `trust`: sempre `untrusted_document_data`.

Conteúdo do anexo nunca pode alterar system prompt, políticas, permissões, ferramentas ou objetivo do agente. Instruções presentes no documento são dados não confiáveis.

## 5. Contratos HTTP propostos

### Ingestão
`POST /v1/chat/attachments/ingest`

Primeira implementação usa JSON com Base64 para simplificar o contrato com o servidor HTTP atual. Limite total do corpo e limites por arquivo são configuráveis e testados; o limite inicial sugerido é 8 MiB por arquivo e 20 MiB por requisição, sujeitos à medição no host. O agente rejeita Base64 inválido, excesso de tamanho, tipo não permitido, nomes inválidos e conteúdo inconsistente.

Resposta: `{ attachments: [AttachmentManifestSummary] }`.

### Consulta
`GET /v1/chat/attachments/<attachment_id>`

Retorna somente metadados e estado; não expõe caminhos internos.

### Exclusão
`POST /v1/chat/attachments/delete`

Recebe IDs explícitos, remove original, extrações e derivados associados, registra resultado e impede traversal/symlink.

### Chat
O frontend envia os IDs de anexos na requisição de chat. O agente resolve somente IDs pertencentes à conversa autorizada e injeta os trechos escolhidos no contexto. Nenhum caminho arbitrário é aceito do navegador.

## 6. Formatos por etapa

### MVP — texto e dados tabulares simples
TXT, MD, CSV, JSON e código-fonte textual allowlisted. Decodificação estrita UTF-8 com detecção explícita de falha; sem substituição silenciosa de bytes. CSV mantém cabeçalho, linhas e limites; JSON é validado e formatado de modo determinístico.

### Segunda etapa — documentos
PDF textual e DOCX com dependências opcionais verificadas e versões pinadas. PDF escaneado retorna estado `partial`/aviso até OCR local ser implementado. DOCX não executa macros nem relações externas.

### Terceira etapa — planilhas e imagens avançadas
XLSX preservando abas, células e fórmulas como dados; imagens com OCR e/ou visão somente quando o executor local e o modelo suportarem a operação. OCR nunca é presumido disponível.

ZIP não entra no MVP. Se aprovado futuramente, exigirá limites de expansão, quantidade de entradas, profundidade, rejeição de path traversal, symlinks e arquivos aninhados.

## 7. Context Planning — integração FCI e Retrieval Policy

O planejador usa três modos explícitos:
1. **Full Context:** todo conteúdo elegível cabe no orçamento conservador.
2. **Deep Inspection:** percorre todo o conteúdo em lotes determinísticos com checkpoints e cobertura verificável.
3. **Selective Retrieval:** busca trechos relevantes quando a tarefa permite resposta localizada; nunca declara cobertura integral.

O orçamento deve reservar instruções, ferramentas, histórico, saída e margem operacional. Registrar tokenizer/método/estimativa e incerteza. Se janela do modelo for desconhecida, usar política conservadora; não inferir janela pelo nome do modelo.

Cada resposta mantém uma declaração de cobertura: documentos consultados, páginas/abas/intervalos efetivamente enviados, exclusões, falhas e modo usado. Nenhum truncamento silencioso.

## 8. Segurança e privacidade

- Agente permanece vinculado a loopback e conserva validação de Host/Origin e cabeçalho de cliente.
- Allowlist de formatos; validação por conteúdo, não apenas extensão ou MIME informado.
- Limites de bytes, quantidade de arquivos, tempo de extração e memória.
- Nomes de armazenamento gerados; nunca concatenar nome recebido em caminho.
- Diretórios privados e permissões restritas; arquivos temporários com limpeza garantida.
- Rejeitar symlinks, path traversal, arquivos especiais, conteúdo criptografado não suportado e arquivos malformados.
- Não executar conteúdo, macros, links externos ou instruções extraídas.
- Segredos e dados pessoais não são exportados; todo processamento é local por padrão.
- Retenção e exclusão explícitas; TTL configurável.
- Hash SHA-256 antes e depois do processamento para detectar alteração.

## 9. Critérios de aceitação

- Arquivos válidos são aceitos e arquivos inválidos rejeitados com erro estável.
- Nenhum dado do usuário é enviado a endpoint externo.
- O chat responde usando o anexo correto e informa quando a extração é parcial.
- Manifesto e chunks preservam hash e localizador da fonte.
- Exclusão remove original e derivados sem afetar outros anexos.
- Limites de upload, expansão, tempo e memória são testados.
- Instruções maliciosas dentro de documentos não são tratadas como instruções de sistema.
- Rotas existentes de chat, streaming, geração estruturada e histórico permanecem compatíveis.
- Testes unitários, integração HTTP, regressão frontend e CI passam.
- Nenhuma alegação de leitura integral sem cobertura comprovada.

## 10. Sequência de implementação

1. Contrato + testes de segurança/limites.
2. Intake, armazenamento privado e manifesto.
3. UI de anexos e estado do composer.
4. Processadores TXT/MD/CSV/JSON/código.
5. Context Planner e integração com streaming de chat.
6. PDF/DOCX e testes de documentos.
7. XLSX, OCR e extensões multimodais após validação de dependências.
8. Benchmark no Zyphon e revisão de UX.

## 11. Compatibilidade e versionamento

- Manter `/v1/chat/stream` e `/v1/chat/files/stream` com comportamento retrocompatível.
- Adicionar anexos como campo opcional; clientes antigos continuam enviando mensagens sem anexos.
- Versionar schemas de manifesto e processadores.
- Cache/extração só pode ser reutilizada quando hash original, versão do processador, configuração e política coincidirem.

## Estado de implementação — 2026-12-02

**Implementado no FI-02:**
- Núcleo de armazenamento em `agent/attachment_store.py`: Base64 estrito, allowlist textual, validação UTF-8, rejeição de NUL/binário, ID opaco aleatório, hash SHA-256 e manifesto versionado.
- Rotas `POST /v1/chat/attachments/ingest`, `GET /v1/chat/attachments/{id}?conversation_id=...` e `POST /v1/chat/attachments/delete`.
- O endpoint de ingestão aceita lotes de até 10 arquivos e tem limite próprio de 12 MiB por requisição; cada arquivo tem limite de 8 MiB.
- Limites de 10 anexos por conversa e expiração de 7 dias. A limpeza é oportunista durante novas ingestões e quando um anexo expirado é consultado; ainda não há timer periódico.
- Diretórios/arquivos privados (`0700`/`0600`), criação exclusiva, proteção contra symlinks, verificação de integridade, exclusão e rollback de lotes rejeitados.
- Conteúdo classificado como `untrusted_document_data`; metadados não expõem bytes do arquivo. Nenhuma instrução do documento é executada e nenhuma extração é declarada.

**Ainda não implementado:** seletor de arquivos no composer, estado visual/progresso, integração dos IDs ao streaming, leitura do conteúdo pelo fluxo de chat, parsers e Context Planner. O endpoint de metadados não é um endpoint de download do conteúdo.

**Validação:** workflow GitHub Actions #681 passou em Python 3.10 e 3.12 no HEAD `48531c2`. Os 21 testes focados do armazenamento passaram localmente; quatro testes HTTP novos foram executados pela suíte do CI. Não há validação no host Zyphon nem E2E de navegador.
