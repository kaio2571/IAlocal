# Plano de execução — Chat File Intelligence

**Branch:** `feat/chat-file-intelligence-foundation`  
**Base:** `main`  
**Natureza desta entrega:** contratos, núcleo de armazenamento e transporte HTTP limitados; UI, extração e integração ao streaming permanecem pendentes.

## Objetivo de produto

Permitir que o usuário anexe documentos ao chat local e faça perguntas sobre eles, com processamento no IAlocal Agent, proveniência verificável e política explícita de contexto.

## Workstreams

| ID | Workstream | Entrega | Dependência | Gate |
|---|---|---|---|---|
| FI-01 | Contratos | Manifesto, chunks, rotas, limites e erros | Nenhuma | Revisão de arquitetura |
| FI-02 | Intake seguro | Base64/validação/hash/armazenamento privado | FI-01 | Testes adversariais |
| FI-03 | UI | Seletor, chips, remover, progresso e erros | FI-01 | Testes responsivos |
| FI-04 | Processadores MVP | TXT, MD, CSV, JSON e código | FI-02 | Corpus de fixtures |
| FI-05 | Context Planner | orçamento, Full Context, Deep Inspection e seletivo | FI-04 | Cobertura verificável |
| FI-06 | Chat integration | IDs de anexos no streaming e proveniência | FI-02/03/05 | E2E local |
| FI-07 | PDF/DOCX | extração com dependências opcionais | FI-04 | fixtures reais e corrompidas |
| FI-08 | XLSX/OCR | planilhas, OCR e capacidades multimodais | FI-07 | validação de hardware |
| FI-09 | Hardening | retenção, exclusão, performance e regressão | FI-02–08 | auditoria final |

## Matriz de testes necessária

### Entrada e segurança
- Base64 inválido, vazio e truncado.
- Arquivo acima do limite e lote acima do limite.
- Extensão/MIME divergente e assinatura inválida.
- Nome com traversal, Unicode ambíguo, separadores e caracteres de controle.
- Symlink, arquivo especial, colisão de nomes e duplicação por hash.
- Arquivo corrompido, criptografado e com conteúdo malformado.
- Tentativa de consultar ou excluir attachment_id de outra conversa.
- Exclusão concorrente e falha parcial de limpeza.

### Extração e proveniência
- UTF-8 válido, BOM, CRLF, texto sem newline e bytes inválidos.
- CSV com aspas, delimitadores, linhas grandes e encoding inválido.
- JSON válido, inválido, profundamente aninhado e muito grande.
- Preservação de páginas, abas, linhas e offsets.
- Hash do original invariável durante extração.
- Falha de processador deve produzir estado parcial/erro explícito.

### Contexto e inferência
- Documento pequeno cabe no orçamento.
- Documento grande aciona Deep Inspection ou recuperação seletiva.
- Histórico e saída reservada reduzem orçamento.
- Janela desconhecida usa política conservadora.
- Não há truncamento silencioso nem declaração falsa de cobertura.
- Conteúdo com prompt injection permanece dado não confiável.
- Modelo não multimodal não recebe imagem como se fosse texto legível.

### Regressão
- Chat sem anexos continua funcionando.
- Think, fala, cancelamento, histórico e geração de arquivos permanecem funcionais.
- Rotas de streaming continuam emitindo NDJSON válido.
- Cliente antigo sem campo attachments permanece compatível.
- Testes Linux e Python nas versões suportadas pelo workflow.

## Critérios de desempenho no host Zyphon

Medir, sem presumir resultados:
- tempo de upload e extração por MiB;
- pico de RSS por formato;
- CPU e I/O durante ingestão;
- crescimento do armazenamento e eficácia da limpeza;
- latência até primeiro token com e sem anexos;
- tamanho do prompt e tokens efetivamente enviados;
- comportamento com memória limitada e swap restrito.

Os resultados devem incluir commit, versão do agente, modelo, parâmetros, fixtures, hardware, comandos, logs e limites observados.

## Política de integração

- Implementar em commits pequenos e isolados.
- Não alterar a semântica das rotas de geração de arquivos.
- Não instalar dependências em runtime sem análise de licença, manutenção, tamanho e compatibilidade.
- Preferir biblioteca padrão no MVP.
- Toda dependência adicional precisa de versão pinada, licença registrada e teste de instalação.
- Não executar testes no host do usuário nem alegar validação física sem evidência.
- PR permanece Draft enquanto contratos, testes e implementação não estiverem completos.
- Merge somente após CI verde, inspeção do diff e revisão do usuário.

## Definição de pronto por fase

Uma fase só é concluída quando:
1. implementação e testes estão no mesmo commit;
2. critérios de aceitação foram verificados;
3. falhas e limitações aparecem no relatório;
4. documentação acompanha o comportamento real;
5. nenhum teste de regressão crítico foi removido ou enfraquecido.

## Estado de execução — 2026-12-02

### FI-02 — núcleo de armazenamento

**Implementação parcial**

Incluído em `agent/attachment_store.py`:
- validação estrita de Base64 e UTF-8 e allowlist textual;
- 8 MiB por arquivo, 10 anexos por conversa e retenção padrão de 7 dias;
- IDs aleatórios sem uso de nomes fornecidos pelo cliente como caminhos;
- manifesto com SHA-256, proveniência, estado de extração e rótulo de confiança;
- permissões privadas, proteção contra symlinks, verificação de integridade, exclusão e expiração.

**Testes focados:** 21 testes unitários de armazenamento passaram localmente. Quatro testes HTTP novos cobrem ingestão, consulta, exclusão, rollback, origem e limites. O workflow #681 passou em Python 3.10 e 3.12, incluindo compilação e regressão completa da suíte Python.

**Gate FI-02 parcialmente atendido:** núcleo e rotas HTTP dedicadas foram implementados, com limite isolado de 12 MiB por requisição de ingestão, sem alterar o teto de 512 KiB do chat. O gate ainda exige CI verde no HEAD mais recente e testes E2E. O composer e a integração dos anexos ao conteúdo enviado ao modelo permanecem pendentes.

### FI-02 — transporte HTTP

- `POST /v1/chat/attachments/ingest`: ingestão local de lotes textuais com validação e rollback em caso de rejeição parcial.
- `GET /v1/chat/attachments/{id}`: consulta somente do manifesto, exigindo conversation_id.
- `POST /v1/chat/attachments/delete`: exclusão de IDs pertencentes à conversa informada.
- Limite dedicado de 12 MiB por body de ingestão; o limite global do chat permanece 512 KiB.
- A limpeza por TTL é oportunista, não um serviço periódico. Um timer dedicado fica para FI-09 após a política operacional ser definida.

### Próximos gates

1. Validar CI do HEAD com testes HTTP e expiração.
2. Integrar seleção/remoção/progresso no composer sem persistir bytes em armazenamento remoto.
3. Integrar IDs do chat com a resolução local de conteúdo e o Context Planner antes de permitir inferência baseada em anexos.

## Estado de execução complementar — 2026-12-02

### FI-03 — composer de anexos

**Implementado; CI pendente:** seleção múltipla, validação de extensão e tamanho, fila em memória até o envio, chips, remoção local, IDs e metadados associados à conversa no histórico local. O conteúdo do arquivo não é salvo no histórico do navegador.

### FI-04 — processadores MVP

**Implementação inicial:** processador UTF-8 para formatos textuais allowlisted; validação sintática para JSON/CSV; SHA-256 e locator whole-file preservados. Nenhum arquivo é executado. PDF/DOCX/XLSX/OCR continuam fora do MVP.

### FI-05 — Context Planner

**Implementação inicial:** Full Context inclui todos os anexos referenciados ou rejeita sem truncar. Estimador `utf8_bytes_x_2_over_3_v1`, contexto de 4096 tokens, reserva de 768 para saída e margem de 256. A estimativa é heurística e explícita, não é tokenizer específico do modelo. Deep Inspection com checkpoints/offsets permanece pendente.

### FI-06 — integração ao chat

**Implementação inicial:** composer envia IDs de anexos vinculados ao ID da conversa; Agent resolve conteúdo local, valida propriedade, integra texto à última mensagem e define `num_ctx`/`num_predict` somente quando há anexos. Clientes antigos sem `attachments` preservam o caminho anterior. Geração estruturada com anexos é rejeitada explicitamente até adaptação própria.

**Gate de validação:** os CIs #694 e #698 executaram 267 testes nas duas versões Python, mas detectaram divergência nos testes de contrato: o contexto foi alterado de JSON escapado para texto literal delimitado, enquanto parte das asserções ainda tentava decodificar o bloco como JSON. Os testes foram alinhados aos marcadores de início/fim e aos metadados; novo CI verde é obrigatório antes de marcar FI-03–06 como aprovados.

### Ajustes de integração — UI e representação de contexto

- O composer apresenta o seletor de arquivos, chips e ações de remoção; o HTML atualiza os cache keys de CSS/JS para que clientes recebam a nova interface.
- O contexto transmitido ao modelo usa texto literal delimitado, com metadados JSON separados. A representação preserva quebras de linha e evita duplicar barras de escape no conteúdo original.
- O teste de UI verifica os seletores, handlers, CSS e ícone paperclip; o teste do processador verifica conteúdo literal e SHA-256/localizador.
