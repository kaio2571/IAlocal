# Chat File Intelligence — arquitetura e contratos

**Status:** primeira fatia vertical integrada com intake local, API HTTP, composer, processadores textuais, indexação lexical/Deep Inspection, orçamento Full Context e proveniência. Esta revisão acrescenta extração local e limitada de DOCX/XLSX por OOXML/stdlib; PDF, OCR, embeddings e hardening de produção permanecem pendentes (2026-12-02).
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

### Segunda etapa — documentos (DOCX habilitado; PDF pendente)
DOCX é extraído por parser OOXML baseado na biblioteca padrão, com limites de ZIP/XML, rejeição de traversal, symlinks, entradas criptografadas, expansão excessiva, DTD/ENTITY e relações externas. Parágrafos, títulos e tabelas preservam marcadores de origem. Cabeçalhos, rodapés, comentários e objetos incorporados são explicitamente excluídos. PDF textual permanece pendente até seleção e validação de um parser local seguro; PDF escaneado exige OCR e nunca é presumido legível.

### Terceira etapa — planilhas e imagens avançadas (XLSX habilitado parcialmente)
XLSX é extraído por OOXML/stdlib, preservando nome da aba, linha, coordenada da célula, valor e fórmula como dados; fórmulas não são executadas e formatação numérica/datas ainda não é interpretada. Gráficos, imagens, objetos incorporados e links externos são excluídos/rejeitados conforme o caso. OCR/visão somente quando o executor local e o modelo suportarem a operação.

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
- PDF, OCR, multimodalidade, embeddings/hybrid retrieval e interpretação de estilos/formatos de células XLSX não estão habilitados.
- Limpeza de TTL é oportunista, não periódica.
- Há progresso de contexto/proveniência agregado, mas ainda não há progresso granular por arquivo, E2E em navegador ou validação física no Zyphon nesta revisão.

**Validação anterior à revisão DOCX/XLSX:** GitHub Actions #740 passou no HEAD `5bdebbc54d571038986e2aee9126508edf2375c7`, em Python 3.10 e 3.12. Cada job compilou os módulos, validou o instalador e o JavaScript, executou as verificações de UI e concluiu `282` testes unitários/security (`OK`). O run anterior #717 registrou duas falhas de newline, corrigidas antes do #740. E2E real em navegador e validação física no Zyphon: NOT_RUN.


## Incremento DOCX/XLSX — branch feat/chat-document-intelligence-v2

**Implementado e validado por CI no HEAD `b99bec6d8688e378e4eb9b3c74c0b243806829f8`:**
- Intake Base64 e upload retomável aceitam bytes binários somente para `.docx` e `.xlsx`; os formatos textuais continuam sujeitos a UTF-8 estrito.
- `agent/attachment_document_processors.py` extrai DOCX/XLSX sem dependências externas, sem executar macros/fórmulas, com limites de entradas ZIP, expansão, tamanho de membro, razão de compressão, profundidade XML e quantidade de células.
- A extração conserva localizadores legíveis (parágrafo/tabela/linha/aba/célula) no texto enviado ao modelo e declara exclusões conhecidas.
- O picker do chat expõe DOCX/XLSX; upload inválido recebe mensagem específica.
- Testes cobrem extração, proveniência, relações externas, traversal, DTD/ENTITY, limite de compressão, ingestão binária e integração com Full Context.

**Limites desta revisão:** arquivos Office acima de 16 MiB são armazenados dentro dos limites gerais, mas a extração é rejeitada com erro explícito; PDF, OCR, extração de imagens, embeddings e validação física no Zyphon permanecem NOT_RUN. O repositório mantém sua licença existente GPL-2.0; a licença não foi alterada.


**Evidência de CI DOCX/XLSX:** GitHub Actions #873 passou nos jobs Python 3.10 e 3.12, com `350 tests` aprovados em cada ambiente, compilação dos módulos do Agent, validação do instalador Linux, `node --check` e testes estáticos de UI. O gate canônico IA Roadmap V1 e o Chromium V2 também passaram; Chromium validou 11 larguras (1440 a 320 px), Think toggle, model picker/teclado, carregamento de assets e ausência de erros de página. Evidências: [Agent tests #873](https://github.com/kaio2571/IAlocal/actions/runs/47020515419) · [Web quality #13](https://github.com/kaio2571/IAlocal/actions/runs/47020515449) · [artefato de evidências](https://github.com/kaio2571/IAlocal/actions/runs/47020515449/artifacts/15679311273).

**Não coberto por esses gates:** envio real de arquivos DOCX/XLSX pelo Firefox/Chromium com Agent local e inferência Ollama, nem validação física no Zyphon. Esses itens continuam NOT_RUN.


## Incremento de processamento local — PDF, PPTX e OCR (2026-12-03)

**Branch:** `feat/local-pdf-presentation-ocr-processing` · **Estado:** implementação em validação; não integrada.

### Rotas de processamento

- **PDF digital:** Poppler (`pdfinfo` + `pdftotext -layout`) extrai texto página a página, preservando marcadores `[PDF PAGE N]`. O parser não presume semântica de cabeçalhos, rodapés, tabelas ou figuras.
- **PDF misto/escaneado:** páginas com menos de 40 caracteres extraídos seguem para renderização local por `pdftoppm` e OCR Tesseract. Renderização usa escala máxima de 2.400 px; OCR limita threads a duas e timeout por página.
- **Imagens raster:** PNG, JPEG, TIFF e BMP passam por Tesseract local com idiomas `por+eng`. OCR retorna texto reconhecido, não interpretação visual da imagem.
- **PPTX:** extração OOXML/stdlib respeita a ordem declarada em `presentation.xml`; preserva slide e parágrafo. Relações externas são rejeitadas. Notas do apresentador, imagens, gráficos e objetos incorporados são exclusões explícitas.

### Limites e segurança

- Limite do processador: 16 MiB por fonte, 200 páginas PDF, 500 slides PPTX, 4 MiB de texto extraído e 256 KiB por página OCR.
- PDF e imagens exigem assinatura compatível com a extensão no intake e no upload retomável. PPTX usa o mesmo validador ZIP/XML limitado dos documentos Office.
- Processos externos são iniciados sem shell, com stdin fechado, ambiente reduzido, timeout e diretório temporário privado. Nenhum dado é enviado à rede.
- Poppler e Tesseract são dependências opcionais do sistema; sua ausência retorna erro explícito `attachment_processor_dependency_missing`. O instalador não instala pacotes do sistema automaticamente.
- Em Arch Linux, instale conforme a disponibilidade da distribuição: `poppler` e `tesseract`, além dos dados de idioma português e inglês. Em Debian/Ubuntu, os pacotes correspondentes são `poppler-utils`, `tesseract-ocr`, `tesseract-ocr-por` e `tesseract-ocr-eng`.
- Arquivos acima de 16 MiB podem ser recebidos pelo transporte retomável, mas a extração é recusada explicitamente. Não há truncamento silencioso.

### Limitações declaradas

- PDF: não valida assinaturas digitais, não executa JavaScript, não interpreta formulários interativos e não reconstrói tabelas complexas.
- OCR: reconhecimento pode confundir caracteres, não possui garantia de confiança semântica e não descreve gráficos, fotografias ou layout.
- PPTX: notas, conteúdo visual de gráficos, imagens e mídia incorporada ainda não são extraídos.
- Não há sandbox de processo dedicada nem validação física de RSS/CPU no Zyphon nesta revisão. Os limites e timeouts reduzem exposição, mas não equivalem a isolamento de kernel.
- Docling permanece uma opção futura para layout avançado, não uma dependência do caminho rápido.

### Evidência necessária antes de promoção

Testes positivos e negativos em PDF digital, PDF escaneado/misto, PDF criptografado/corrompido, PPTX com ordem não trivial e relação externa, imagens com assinatura incompatível, dependências ausentes e timeouts. CI deve passar em Python 3.10 e 3.12; upload real no Agent/Ollama e benchmark físico no Zyphon permanecem gates separados.
