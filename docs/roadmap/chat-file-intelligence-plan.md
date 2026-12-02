# Plano de execução — Chat File Intelligence

**Branch:** `feat/chat-file-intelligence-foundation`  
**Base:** `main`  
**Natureza desta entrega:** fundação documental e critérios de implementação; não afirma que o upload já esteja funcional.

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

**Testes focados:** 20 testes unitários passaram localmente. O workflow foi atualizado para compilar o módulo e a instalação do Agent foi atualizada para distribuí-lo. A validação CI do novo commit ainda está pendente.

**Gate FI-02 ainda aberto:** falta integrar as rotas HTTP dedicadas com limite de corpo isolado, validar o contrato ponta a ponta e executar regressão completa. O composer não oferece anexos nesta entrega; não declarar upload funcional.
