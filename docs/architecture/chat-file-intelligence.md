# Chat File Intelligence — arquitetura e contratos

**Status:** primeira fatia vertical integrada com intake local, API HTTP, composer, processadores textuais, orçamento Full Context, evento de cobertura/proveniência e limites básicos de complexidade de parser. Deep Inspection, parsers binários e hardening de produção permanecem pendentes (2026-12-02).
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

**Implementado na primeira fatia vertical:**
- Armazenamento local privado em `agent/attachment_store.py`, IDs opacos, SHA-256, manifesto versionado, TTL de 7 dias, validação UTF-8/Base64, allowlist e proteção contra symlinks.
- API dedicada: `POST /v1/chat/attachments/ingest`, `GET /v1/chat/attachments/{id}` (somente metadados) e `POST /v1/chat/attachments/delete`. Limite de 12 MiB apenas na ingestão; limite global de 512 KiB do chat preservado.
- Composer com seleção múltipla, chips, remoção, validação prévia de extensão/tamanho, fila em memória até o envio e persistência local somente de IDs/metadados.
- Histórico associa os anexos ao ID da conversa. O fluxo envia IDs, não bytes nem caminhos; o Agent rejeita referência pertencente a outra conversa.
- Processamento sem bibliotecas externas: texto UTF-8 para formatos allowlisted, validação sintática de JSON e CSV e provenance por arquivo/hash/locator.
- Context Planner Full Context: inclui o conteúdo integral de todos os anexos da requisição ou rejeita a solicitação. A estimativa considera mensagens normalizadas e a instrução de segurança adicionada ao system prompt; usa heurística `utf8_bytes_x_2_over_3_v1`, contexto configurado de 4096 tokens, reserva de 768 tokens para saída e margem de 256. Não é tokenizer exato nem garantia de que o modelo processe uniformemente o contexto.
- Conteúdo literal inserido entre marcadores de início/fim únicos por anexo; metadados JSON separados registram hash, localizador, contagem de caracteres e bytes UTF-8. O conteúdo não é escapado em JSON e não recebe newline artificial no final. Todo conteúdo permanece dado não confiável. Não há execução de macros, scripts ou conteúdo.
- Geração estruturada de arquivos com anexos permanece bloqueada explicitamente; o fluxo `/v1/chat/files*` continua separado.
- O stream emite `attachment_context` antes da geração, com `coverage`, modo, bytes, estimativa, hash SHA-256, processador e locator; a UI grava o resumo completo na atividade da resposta.
- JSON é pré-verificado com profundidade máxima 64 e 20.000 separadores antes de `json.loads`. CSV tem limites de 100.000 linhas, 100.000 células e 128 KiB por campo antes da materialização; são limites de segurança, não validação semântica do dataset.
- UTF-8 é estrito; BOM é preservado no texto encaminhado e removido apenas da cópia usada para validar JSON/CSV. Mensagens com surrogate Unicode isolado são rejeitadas.
- Exclusão HTTP é idempotente para IDs já ausentes ou expirados; referências de outra conversa continuam sem acesso e sem exclusão.

**Limitações conhecidas:**
- Arquivos que excedem o orçamento Full Context são rejeitados sem truncamento; Deep Inspection com lotes/offsets/checkpoints ainda não foi implementado.
- PDF, DOCX, XLSX, OCR, multimodalidade, recuperação seletiva e extração avançada não estão habilitados.
- Limpeza de TTL é oportunista, não periódica.
- Há progresso de contexto/proveniência agregado, mas ainda não há progresso granular por arquivo, E2E em navegador ou validação física no Zyphon nesta revisão.

**Validação:** o workflow #717 executou o SHA `8a18b209760327ce8f4426e8dc8854203e3d4c5e` e encontrou duas falhas de newline. Foram adicionados comprimentos explícitos para conteúdo, testes de BOM/newline, limites adversariais de JSON/CSV, exclusão idempotente e testes do evento de proveniência. Esses novos testes ainda não têm CI vinculado ao HEAD atual; não declarar a fase aprovada. E2E em navegador e validação física no Zyphon: NOT_RUN.
