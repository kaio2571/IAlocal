# Plano de execução — Chat File Intelligence

**Branch:** `feat/chat-file-intelligence-foundation`  
**Base:** `main`  
**Natureza desta entrega:** primeira fatia vertical implementada parcialmente: armazenamento privado, transporte HTTP, composer, processadores textuais, Full Context e integração inicial ao streaming. E2E real, Deep Inspection, formatos binários e validação operacional permanecem pendentes.

## Base normativa consultada

Este plano aplica o contrato operacional e os documentos especializados vigentes do [IARoadMap-for-Projects](https://github.com/kaio2571/IARoadMap-for-Projects):
- [AGENTS.md — contrato operacional mestre](https://github.com/kaio2571/IARoadMap-for-Projects/blob/main/AGENTS.md)
- [Full Context Ingestion](https://github.com/kaio2571/IARoadMap-for-Projects/blob/main/architecture/full-context-ingestion.md)
- [Política de verdade, contexto e recuperação](https://github.com/kaio2571/IARoadMap-for-Projects/blob/main/architecture/retrieval-policy.md)
- [Norma de eficiência de geração](https://github.com/kaio2571/IARoadMap-for-Projects/blob/main/architecture/generation-efficiency-standard.md)
- [AIVP — Artifact Intelligence & Verification Protocol](https://github.com/kaio2571/IARoadMap-for-Projects/blob/main/architecture/artifact-intelligence-verification-protocol.md)
- [Norma de manipulação inteligente de código](https://github.com/kaio2571/IARoadMap-for-Projects/blob/main/architecture/intelligent-code-manipulation.md)

Os documentos acima distinguem normas operacionais de propostas arquiteturais. A existência de uma especificação não é evidência de que o runtime já implemente todos os mecanismos nela descritos.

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

**Testes/evidências:** a suíte inclui 21 casos de armazenamento e testes HTTP de ingestão, consulta, exclusão, rollback, origem e limites. O workflow #681 passou em Python 3.10 e 3.12 para a revisão de FI-02 (armazenamento e transporte), antes da integração com composer/processadores. Isso não valida o HEAD atual.

**Gate FI-02 — CI validado:** núcleo e rotas HTTP dedicadas passaram na suíte do HEAD atual; continuam pendentes E2E em navegador e validação física no Zyphon. Limite de 12 MiB de ingestão segue isolado, preservando o teto de 512 KiB do chat.

### FI-02 — transporte HTTP

- `POST /v1/chat/attachments/ingest`: ingestão local de lotes textuais com validação e rollback em caso de rejeição parcial.
- `GET /v1/chat/attachments/{id}`: consulta somente do manifesto, exigindo conversation_id.
- `POST /v1/chat/attachments/delete`: exclusão de IDs pertencentes à conversa informada.
- Limite dedicado de 12 MiB por body de ingestão; o limite global do chat permanece 512 KiB.
- A limpeza por TTL é oportunista, não um serviço periódico. Um timer dedicado fica para FI-09 após a política operacional ser definida.

### Gates restantes desta fatia

1. Executar E2E real no navegador: seleção múltipla, upload, envio ao modelo, alternância de conversa, remoção individual, exclusão do histórico, orçamento excedido, cancelamento e chamadas concorrentes.
2. Validar instalação e ciclo de vida do armazenamento no Zyphon, registrando commit, ambiente, fixtures, logs, RSS, CPU e I/O. Não presumir sucesso sem execução física.
3. Revalidar o orçamento de contexto contra a configuração efetivamente enviada ao Ollama. O valor atual de 4096 é uma configuração explícita do adaptador, não uma descoberta da janela nativa de cada modelo; a estimativa continua heurística.
4. Após os gates anteriores, implementar Deep Inspection determinístico com lotes, offsets, hashes por intervalo e checkpoints persistentes. Não ampliar formatos antes disso.

## Estado de execução complementar — 2026-12-02

### FI-03 — composer de anexos

**Implementado parcialmente; CI #742 passou no HEAD `bf4659b4b9bef8dbba7ef5ac5881df6ba297eb5a`:** seleção múltipla, validação de extensão e tamanho, fila em memória até o envio, chips, remoção, IDs e metadados associados à conversa no histórico local. O conteúdo do arquivo não é salvo no histórico do navegador. O gate E2E de navegador continua NOT_RUN.

### FI-04 — processadores MVP

**Implementação inicial:** processador UTF-8 para formatos textuais allowlisted; validação sintática para JSON/CSV; SHA-256 e locator whole-file preservados. Nenhum arquivo é executado. PDF/DOCX/XLSX/OCR continuam fora do MVP.

### FI-05 — Context Planner

**Implementação inicial:** Full Context inclui todos os anexos referenciados ou rejeita sem truncar. Estimador `utf8_bytes_x_2_over_3_v1`, contexto de 4096 tokens, reserva de 768 para saída e margem de 256. A estimativa é heurística e explícita, não é tokenizer específico do modelo. Deep Inspection com checkpoints/offsets permanece pendente.

### FI-06 — integração ao chat

**Implementação inicial:** composer envia IDs de anexos vinculados ao ID da conversa; Agent resolve conteúdo local, valida propriedade, integra texto à última mensagem e define `num_ctx`/`num_predict` somente quando há anexos. Clientes antigos sem `attachments` preservam o caminho anterior. Geração estruturada com anexos é rejeitada explicitamente até adaptação própria.

**Gate de validação:** GitHub Actions #740 passou no HEAD `5bdebbc54d571038986e2aee9126508edf2375c7`, com dois jobs (Python 3.10/3.12), compilação, instalador, JavaScript/UI e 282 testes unitários/security em cada versão. #717 é evidência histórica de uma falha anterior de newline, já corrigida. E2E e validação no Zyphon seguem NOT_RUN.

### Ajustes de integração — UI e representação de contexto

- O composer apresenta o seletor de arquivos, chips e ações de remoção; o HTML atualiza os cache keys de CSS/JS para que clientes recebam a nova interface.
- O contexto transmitido ao modelo usa texto literal delimitado, com metadados JSON separados. O manifesto de contexto registra `content_chars` e `content_utf8_bytes`; nenhum newline artificial é inserido antes do marcador final.
- O teste de UI verifica os seletores, handlers, CSS e ícone paperclip; o teste do processador verifica conteúdo literal e SHA-256/localizador.

## Hardening FI-04/FI-06 — 2026-12-02 (implementação; CI #742 passou no HEAD de código)

- JSON: pré-verificação determinística de profundidade (`64`) e separadores (`20.000`) antes de `json.loads`, com erro explícito quando exceder o limite.
- CSV: scanner de complexidade antes de `csv.reader`, com limites de `100.000` linhas, `100.000` células e `128 KiB` por campo. O scanner não substitui a validação sintática/semântica do dataset.
- Conteúdo UTF-8 mantém BOM na passagem ao contexto; BOM só é removido na cópia usada para validar JSON/CSV. Mensagens com surrogate Unicode isolado são rejeitadas.
- O orçamento agora inclui também a instrução de segurança realmente anexada ao system prompt; a estimativa continua heurística e identificada como tal.
- Streaming emite `attachment_context` com cobertura, modo, bytes, estimativa, processador, SHA-256 e locator; a interface grava o resumo na atividade da resposta.
- Exclusão em lote trata IDs ausentes/expirados como já removidos e não permite excluir anexos de outra conversa. O commit `bf4659b4b9bef8dbba7ef5ac5881df6ba297eb5a` move validação de propriedade e remoção para dentro do mesmo `_STORE_LOCK`, e faz a rota HTTP distinguir remoção efetiva de item já ausente. Isso serializa threads no processo do Agent; não coordena múltiplos processos independentes.
- Testes adversariais adicionados para limites de JSON/CSV, BOM, newline, Unicode inválido, proveniência e exclusão.

**Estado de evidência:** CI #742 passou no HEAD de código `bf4659b4b9bef8dbba7ef5ac5881df6ba297eb5a`, em Python 3.10 e 3.12. O workflow validou instalador, JavaScript/UI, compilação e suíte unitária/de segurança. O #740 é evidência histórica de uma revisão anterior; não é usado como aprovação do HEAD atual. E2E real, inspeção visual e Zyphon permanecem NOT_RUN.


### FI-09 — idempotência concorrente da exclusão — 2026-12-02

**Implementado no commit `bf4659b4b9bef8dbba7ef5ac5881df6ba297eb5a`:**
- Validação da propriedade e exclusão do diretório ocorrem sob o mesmo lock de processo, evitando a janela de corrida entre duas threads.
- A operação retorna `true` quando remove o anexo e `false` quando ele já está ausente ou expirado.
- A rota HTTP usa esse resultado para preencher corretamente `deleted_attachment_ids` e `already_absent_attachment_ids`.
- A referência de outra conversa continua produzindo erro e nunca é convertida em sucesso idempotente.
- Teste concorrente com duas threads e teste HTTP de repetição após exclusão foram adicionados.

**Evidência:** GitHub Actions #742 passou no HEAD `bf4659b4b9bef8dbba7ef5ac5881df6ba297eb5a`, com jobs Python 3.10 e 3.12. Em ambos, passaram validação do instalador Linux, verificação JavaScript/UI, compilação dos módulos e suíte unitária/de segurança. [Execução #742](https://github.com/kaio2571/IAlocal/actions/runs/46975243391).

**Limite conhecido:** `threading.RLock` protege threads dentro de um processo. Se a arquitetura passar a executar múltiplos processos Agent apontando para o mesmo armazenamento, será necessário um mecanismo interprocesso (por exemplo, lock advisory no sistema operacional ou coordenação transacional). E2E real de navegador e validação física no Zyphon permanecem NOT_RUN.


### FI-09 — confirmação de exclusão na interface — 2026-12-02

**Correção implementada na branch desta PR:**
- A função `deleteConversationAttachments` agora exige uma resposta HTTP 2xx do Agent, interpreta o JSON e confirma que cada ID solicitado aparece em `deleted_attachment_ids` ou `already_absent_attachment_ids`.
- Uma resposta de erro, JSON inválido ou confirmação incompleta é tratada como falha; não é mais confundida com sucesso por `fetch`.
- O handler do histórico aguarda a confirmação antes de remover a conversa do armazenamento local. Em caso de falha, mantém a conversa, reabilita a ação para nova tentativa e mostra um aviso acessível no status da página.
- Testes de regressão verificam o tratamento de HTTP não-2xx, confirmação por ID, idempotência para anexos ausentes e ordem da operação local.

**Evidência:** GitHub Actions **#746** passou no HEAD `af76127d4983fe9f89299a36e4aa77f0882961e1`, com os dois jobs concluídos com sucesso (Python 3.10 e 3.12). Em ambos passaram o teste de regressão `tests/chat-ui.test.cjs`, `node --check assets/app.js`, compilação dos módulos e a suíte unitária/de segurança. O teste de UI é estático; não é E2E de navegador. E2E real em navegador e validação física no Zyphon continuam **NOT_RUN** e não são declarados como aprovados por CI headless.


### FI-03 — estado visual dos anexos salvos — 2026-12-02

- O chip de anexo persistido na conversa deixou de exibir `No contexto`, rótulo ambíguo que sugeria ausência de vínculo. Agora exibe `Pronto para enviar` com explicação acessível: o arquivo já está salvo no Agent e será incluído no contexto quando a próxima mensagem for enviada.
- O fluxo de envio permanece o mesmo: anexo recém-selecionado é mostrado como aguardando envio; depois de a ingestão ser confirmada, o chip passa para pronto para enviar; a mensagem subsequente encaminha `conversation_id` e os IDs dos anexos ao endpoint de streaming.
- O cache key do script da página Chat foi incrementado para `chat-file-intelligence-0.1.1`, evitando reutilizar uma cópia armazenada com o identificador anterior.
- A regressão estática verifica o rótulo, a explicação acessível e o encaminhamento dos IDs de anexo. O log compartilhado pelo usuário continha chamadas ao endpoint de streaming, mas não o corpo NDJSON; por isso não permite identificar qual resposta de processamento ocorreu. Validação de navegador e host continua dependendo de execução real.


### FI-10 — negociação de capacidades e recuperação de falhas de envio — 2026-12-02

- O endpoint local `/v1/chat/models` anuncia capacidades explícitas `chat_stream` e `chat_attachments`. A interface não presume que um Agent antigo suporte anexos apenas porque ele implementa streaming.
- Se a conversa tiver anexos pendentes ou armazenados e o Agent não anunciar `chat_attachments=true`, o botão Enviar é bloqueado antes de iniciar a geração e o status orienta a atualização do Agent pela página Configuração. Mensagens de texto sem anexos continuam disponíveis.
- O payload de streaming usa uma lista normalizada de referências de anexo, garantindo que apenas IDs válidos sejam encaminhados com o `conversation_id`.
- Em falha do processamento, o texto original ou a instrução implícita de análise de anexos permanece no composer para nova tentativa; a UI deixa uma mensagem de erro persistente no histórico visual em vez de apagar silenciosamente o estado de envio.
- O erro interno `chat_failed` agora inclui a classe da exceção (sem conteúdo do prompt) e registra traceback no log local do Agent para diagnóstico. O evento continua sanitizado, sem expor conteúdo do arquivo ou da conversa.
- A versão do Agent foi incrementada para `0.25.7`; a resposta do endpoint de modelos inclui as capacidades suportadas.

**Validação requerida:** a CI deve executar regressões de negociação de capacidades, preservação do rascunho e diagnóstico do erro genérico. Teste real no Firefox com Agent atualizado e desatualizado, envio de anexo válido, falha de runtime e retry permanecem necessários no host; não declarar esses cenários como executados por CI.


### FI-11 — orçamento adaptativo de contexto para anexos — 2026-12-02

**Falha observada:** o caminho de leitura de anexos fixava `num_ctx=4096` para todos os modelos, embora a janela nativa declarada pelo modelo selecionado pudesse ser maior. O erro era correto ao não truncar, mas o limite aplicado não refletia a capacidade efetiva do modelo.

**Correção:**
- O Agent consulta `POST /api/show` do Ollama para obter `general.architecture`, `<architecture>.context_length` e metadados de atenção/camadas.
- O orçamento selecionado é limitado pela janela nativa do modelo e por um teto operacional IAlocal de **16.384 tokens**.
- Quando os metadados arquiteturais de KV estão disponíveis, estima o cache K+V FP16 por token a partir de camadas, cabeças KV e dimensão da cabeça, aplica 25% de overhead e reserva no máximo 20% da RAM atualmente disponível para esse cálculo. O resultado é arredondado para baixo em múltiplos de 1.024 tokens.
- Se a consulta ou os metadados forem insuficientes, mantém fallback conservador de **4.096 tokens**; se o layout KV não puder ser calculado mas a janela nativa for conhecida, usa no máximo 8.192.
- O mesmo `num_ctx` é passado ao planejador Full Context e ao pedido de geração do Ollama. A reserva de saída continua em 768 tokens e a margem operacional em 256.
- Se o conjunto completo ainda exceder o orçamento, a requisição continua sendo rejeitada sem truncamento; o evento retorna estimativa, limite selecionado e excesso, e a interface apresenta esses valores.
- Agent e instalador foram alinhados em `0.25.8`; o cache da página Chat foi atualizado para `chat-file-intelligence-0.1.4`.

**Referências do modelo e API:** Qwen3-0.6B declara contexto nativo de 32.768 tokens ([model card](https://huggingface.co/Qwen/Qwen3-0.6B)); Ollama documenta `POST /api/show` e o campo `model_info` ([API](https://github.com/ollama/ollama/blob/main/docs/api.md#show-model-information)).

**Limites:** 16.384 é o teto conservador do IAlocal nesta implementação, não o máximo nativo do Qwen3. O cálculo de KV é uma estimativa de planejamento, não uma medição exata de VRAM/RAM do backend Ollama. A validação de comportamento real com o modelo e arquivo do usuário ainda requer execução no host Zyphon. Nenhum conteúdo é cortado ou descartado silenciosamente.


**Evidência automatizada FI-11:** GitHub Actions **#760** passou no HEAD `a851fd9479eb822d46f781c830b2af77e33e671c`, com os dois jobs Python 3.10 e 3.12 aprovados. Foram executados validação de JavaScript, compilação dos módulos Agent e testes unitários/de segurança, incluindo os testes de contexto adaptativo e de orçamento sem truncamento. O teste do navegador Firefox com o arquivo real e a medição física no Zyphon continuam **NOT_RUN**.


### FI-02 v2 — upload binário retomável — 2026-12-02

**Implementação na branch `feat/chat-resumable-binary-uploads`; validação CI ainda pendente.**

- Novo `agent/attachment_uploads.py` implementa sessões privadas de upload, fragmentos binários de 4 MiB, envio fora de ordem, SHA-256 individual, retomada por consulta de fragmentos recebidos/faltantes, cancelamento e expiração de sessões incompletas em 24 horas.
- O limite operacional é 100 MiB por arquivo e 250 MiB reservados por conversa, mantendo até 10 anexos. O preflight verifica espaço livre e reserva operacional do volume antes de aceitar uma nova sessão.
- O Agent recebe `application/octet-stream`, sem Base64, e só publica o anexo após reconstrução em fluxo, validação UTF-8, ausência de NUL, conferência dos hashes e troca atômica do diretório final.
- A publicação mantém ID estável e estado `finalizing` para que uma interrupção entre publicação do arquivo e confirmação da sessão possa ser recuperada sem duplicar o anexo.
- A interface negocia `chat_binary_uploads` com o Agent. Agents antigos continuam no transporte Base64 legado, limitado a 8 MiB por arquivo e 12 MiB por body. O novo caminho mantém dois fragmentos simultâneos por arquivo e persiste o ID da sessão em `localStorage` para retomada após reload.
- O `AttachmentStore` aceita origem binária em arquivo staged e calcula SHA-256 em fluxo, sem materializar o arquivo inteiro em RAM. O endpoint Base64 legado conserva seu limite antigo.
- O Context Planner faz preflight com tamanho/metadados antes de ler os bytes do documento; quando a estimativa já excede o orçamento Full Context, rejeita sem carregar o arquivo inteiro na memória.

**Limites intencionais desta fatia:**
- O formato aceito continua restrito às extensões textuais allowlisted e UTF-8. PDF, DOCX, XLSX, imagem, áudio, vídeo e binários não são habilitados por este transporte.
- Upload concluído significa arquivo armazenado e íntegro; não significa que 100 MiB caibam no contexto do modelo.
- Deep Inspection com lotes/offsets/checkpoints, indexação lexical/semântica e recuperação híbrida ainda não estão implementados. Para documentos acima do orçamento, a conversa continua retornando diagnóstico sem truncamento.
- E2E real no Firefox, transferência real de 100 MiB, interrupção/reinício do Agent, volume com pouco espaço e medição física de RAM/I/O no Zyphon continuam **NOT_RUN** até validação no host.

**Verificações automatizadas adicionadas nesta branch:** cobertura de fragmentos fora de ordem, faltantes, repetição idempotente, conflito, checksum inválido, arquivo parcial/manifesto inconsistente, propriedade por conversa, quota, cancelamento, retomada de finalização, UTF-8/NUL, rota HTTP e preflight de contexto sem materialização. Resultado final depende da CI executada no HEAD exato da PR.

### FI-05 — Deep Inspection e recuperação lexical por segmentos — 2026-12-02

**Implementação na branch `feat/chat-deep-inspection-hybrid-retrieval`; CI e revisão ainda pendentes.**

- Novo `agent/attachment_intelligence.py` indexa o arquivo original por blocos UTF-8 de 16 KiB; mantém sidecar SQLite privado dentro do diretório do anexo.
- Cada bloco registra `start_byte`, `end_byte`, `start_line`, `end_line`, SHA-256, quantidade de tokens e Bloom filter compacto. A indexação não duplica o corpo integral do documento.
- Checkpoints são confirmados a cada 32 blocos. O manifesto do índice guarda identidade do arquivo (SHA-256, tamanho, device, inode e mtime), versão do processador e posição confirmada. Após interrupção, os blocos confirmados são revalidados e a leitura continua do offset persistido.
- A recuperação usa Bloom filter como pré-filtro e re-ranking lexical exato por frequência/IDF aproximado. Retorna no máximo 8 segmentos por arquivo, com até 2.400 caracteres cada, `byte_range`, linhas, hash do bloco, hash do trecho e termos encontrados.
- O Context Planner chama Deep Inspection quando o Full Context excede o orçamento e existe anexo acima de 1 MiB. Anexos menores no mesmo pedido continuam com cobertura integral; anexos grandes recebem cobertura `selected_segments`. O contexto declara `source_bytes`, `indexed_bytes`, `retrieved_bytes`, número de blocos/segmentos e cobertura parcial, sem afirmar que o modelo leu o restante.
- O Agent transmite progresso de indexação pelo stream NDJSON; o composer apresenta status separado “Deep Inspection” e resume proveniência/locators.
- Acesso ao original é em fluxo, com memória limitada por bloco e verificação de SHA-256 antes de usar segmentos.

**Limites intencionais desta fatia:**
- Esta entrega é recuperação lexical em duas etapas (Bloom + re-ranking), não busca semântica. Embeddings e integração com o modelo de embeddings local ainda não estão ativos.
- Arquivos JSON/CSV acima de 1 MiB são rejeitados com `attachment_large_structured_file_requires_streaming_validator`, até implementar parser/validador estrutural em fluxo. Os validadores atuais não são ignorados.
- O fluxo aceita somente formatos textuais allowlisted UTF-8. PDF, DOCX, XLSX, imagens, áudio, vídeo e binários continuam fora desta cadeia.
- Os trechos retornados são evidência localizada, não cobertura integral do conteúdo. Não se usa truncamento silencioso nem se afirma leitura completa.
- E2E de browser, arquivo real de 100 MiB, restart do Agent no meio da indexação, pressão de disco e medição de RSS/I/O no Zyphon permanecem **NOT_RUN** até validação física.

**Testes adicionados:** integridade e cobertura contígua de offsets, UTF-8 atravessando fronteira de bloco, locators Unicode com casefold expansion, busca por referência rara, fallback sem correspondência, reutilização do índice pronto, retomada após checkpoint, mutação da origem, isolamento por conversa, Deep Inspection com anexos grandes e cobertura mista, progresso e bloqueio seguro de JSON grande.

### Configuração local — persistência do limite de potência AMDGPU — 2026-12-02

**Agent 0.26.1 — implementação e CI aprovadas na PR #120; validação física no Zyphon pendente.**

- A causa era uma separação incompleta de estado: `POST /v1/settings/gpu` escrevia diretamente no sysfs (`power1_cap`), mas não persistia o percentual desejado em `preferences.json`. A interface relia apenas o valor instantâneo do driver ao reabrir/recarregar.
- `settings_store.py` agora mantém `gpu_power_percent` no mesmo arquivo local `Agents/ialocal-agent/config/preferences.json`. O valor inicial é `null`, para não alterar silenciosamente um limite de driver existente quando o usuário nunca definiu uma política.
- O POST grava primeiro a preferência desejada e depois tenta aplicar ao hardware. A API distingue `saved` de `applied`; se não houver permissão, conserva a preferência e retorna `restore_pending` em vez de perder a intenção do usuário.
- O GET lê a preferência local e reconcilia o limite real do AMDGPU. Se o driver resetou o cap e o agente tem permissão, reaplica o valor salvo. Se o controle não estiver disponível ou gravável, expõe `saved_percent`, `restore_pending` e o motivo.
- A interface hidrata o slider pelo valor salvo, apresenta o valor real medido pelo driver separadamente e identifica configurações salvas ainda não aplicadas. A aplicação é tentada novamente ao abrir/atualizar a página.
- O estado de persistência da página Setup foi redesenhado como painel responsivo: título de estado, mensagem de conexão, diretório local truncado e botão para copiar o caminho.
- A página mantém o caminho do Agent como fonte principal. `localStorage` continua apenas como fallback/migração para preferências que ainda não foram gravadas no computador.

**Limite explícito:** o driver AMDGPU pode redefinir `power1_cap` durante o boot. Esta entrega reaplica o valor salvo quando a tela de configuração consulta o Agent; não instala um serviço privilegiado de boot nem promete restauração antes da primeira consulta da página.

**Testes adicionados:** leitura opcional de `gpu_power_percent`, persistência entre instâncias do store, atualizações parciais, validação de limites, POST que salva/aplica, simulação de reset do sysfs seguida de GET que restaura, e cenário de preferência salva com permissão pendente. Testes visuais verificam o painel de caminho local, estado de persistência e hidratação do slider.


**Auditoria de integração systemd/AMDGPU — 2026-12-03**

- A auditoria encontrou que a unidade de usuário do Agent declarava `ProtectKernelTunables=yes`. Essa opção tornava `/sys` somente leitura no namespace do serviço e anulava a permissão DAC limitada preparada pelo helper udev.
- A unidade agora declara `ProtectKernelTunables=no` para manter visíveis as permissões DAC normais do kernel. O Agent continua não privilegiado e mantém `NoNewPrivileges=yes`, `ProtectSystem=strict`, `ProtectHome=read-only`, `ProtectKernelModules=yes`, `ProtectControlGroups=yes`, `RestrictSUIDSGID=yes`, `LockPersonality=yes` e `UMask=0077`. Não foi adicionada capacidade Linux nem exceção ampla de escrita para `/sys`.
- A regra udev exige `SUBSYSTEM=hwmon`, nome `amdgpu` e vendor AMD `0x1002`, atribuindo `ialocal-gpu:power1_cap` com modo `0660`. Os atributos `power1_cap_min/max` não recebem permissão de escrita.
- Testes dedicados verificam o contrato efetivo declarado da unidade, a restrição da regra udev e a documentação da fronteira DAC. GitHub Actions #821 passou em Python 3.10 e 3.12; os três novos testes foram executados e aprovados em ambos os ambientes, junto com a suíte geral (`341 tests` por ambiente).
- **NOT_RUN:** escrita física em `/sys/class/drm/.../power1_cap` pela unidade systemd instalada no Zyphon; reinício real do Agent e conferência da restauração com a RX 5700 XT. CI confirma contrato e lógica automatizada, não substitui esse gate de hardware.


## Incremento FI-07/FI-08 — DOCX e XLSX sem dependências externas (2026-12-02)

**Branch:** `feat/chat-document-intelligence-v2` · **Estado:** implementação e CI aprovados no HEAD `b99bec6d8688e378e4eb9b3c74c0b243806829f8`.

Este adendo atualiza os itens de formato que ficaram obsoletos nas seções anteriores. O código atual da `main` já contém Deep Inspection lexical resumível e upload binário retomável; as descrições antigas de Deep Inspection como pendente são históricas e não devem ser usadas como fotografia do HEAD atual.

- FI-07: DOCX passou a ser aceito no intake Base64 e no transporte retomável. A extração OOXML usa apenas biblioteca padrão e preserva parágrafos, estilos de título e linhas/células de tabelas com marcadores de localização. Cabeçalhos, rodapés, comentários e objetos incorporados são excluídos explicitamente.
- FI-08: XLSX passou a ser aceito no intake Base64 e no transporte retomável. A extração preserva nome da aba, número da linha, referência de célula, valor armazenado e fórmula literal. Fórmulas não são calculadas; estilos, formatos de data, gráficos, imagens e objetos incorporados não são interpretados.
- Segurança ZIP/XML: limite de 2.048 entradas, 64 MiB de expansão total, 16 MiB por membro XML, razão de compressão máxima 200:1, 128 níveis XML, rejeição de traversal, symlink, entrada criptografada, caminhos duplicados, DTD/ENTITY e relações externas de workbook. O extrator nunca executa macros, fórmulas, scripts ou conteúdo incorporado.
- Context Planner: Office até 16 MiB pode entrar em Full Context após extração. Acima disso a extração falha de forma explícita; não usa indexador lexical UTF-8 sobre ZIP binário nem trunca conteúdo.
- Dependências: nenhuma dependência Python externa foi adicionada. O parser é marcado GPL-2.0-only para corresponder ao LICENSE atual do repositório; o LICENSE não foi alterado.
- Testes novos: extração DOCX/XLSX, locators, fórmula sem execução, relação externa, traversal, DTD/ENTITY, razão de compressão, upload binário Base64/retomável e integração DOCX com Full Context.

**Não incluído nesta revisão:** PDF, OCR, imagens, extração de comentários/headers/footers, estilos numéricos de XLSX, embeddings e recuperação híbrida semântica. O teste de CI e a inspeção independente do diff precisam passar antes de considerar a fase integrada. E2E real e validação física no Zyphon permanecem NOT_RUN.


**Evidência de validação:** GitHub Actions #873 aprovou 350 testes em Python 3.10 e 3.12. O gate canônico IA Roadmap V1 e o Chromium V2 passaram em 11 larguras; ver [Agent tests #873](https://github.com/kaio2571/IAlocal/actions/runs/47020515419) e [Web quality #13](https://github.com/kaio2571/IAlocal/actions/runs/47020515449). O Chromium smoke é de composer/model picker e não constitui E2E de upload de arquivos Office. Upload real pelo navegador/Agent/Ollama e Zyphon continuam NOT_RUN.


## Incremento FI-07/FI-08 — PDF, PPTX e OCR local (2026-12-03)

**Branch:** `feat/local-pdf-presentation-ocr-processing` · **Estado:** implementação aberta para validação.

| Formato | Caminho | Cobertura declarada |
|---|---|---|
| PDF digital | Poppler `pdfinfo` + `pdftotext -layout` | Texto por página |
| PDF escaneado/misto | Detecção de páginas com pouco texto + `pdftoppm` + Tesseract | Texto OCR por página |
| PNG/JPEG/TIFF/BMP | Tesseract local | Texto reconhecido; sem semântica visual |
| PPTX | OOXML/stdlib com ordem de slides | Texto de parágrafos por slide |

**Decisão de eficiência:** primeiro usar extração determinística de baixo custo; escalar para OCR somente nas páginas necessárias. OCR usa português + inglês, duas threads, timeout por página e rasterização PDF limitada a 2.400 px. Nenhuma dependência Python pesada ou serviço externo foi introduzido.

**Dependências de sistema opcionais:** Poppler e Tesseract. A ausência é comunicada como dependência indisponível; o instalador não altera o sistema operacional nem instala ferramentas implicitamente.

**Limites:** 16 MiB por arquivo no processador, 200 páginas PDF, 500 slides PPTX, 4 MiB de texto extraído, 256 KiB por página OCR. PDF criptografado é rejeitado. PPTX com relação externa é rejeitado. Imagens, gráficos e notas de apresentação não são descritos nem incluídos como conteúdo visual.

**Verificações adicionadas:** PPTX com locators e relação externa; PDF digital, PDF criptografado e dependência Poppler ausente; OCR de imagem e assinatura incompatível. O gate de CI ainda precisa confirmar a implementação no commit desta branch. Nenhum benchmark físico ou upload completo pelo navegador/Agent/Ollama foi executado nesta fase.
