# Consolidação do processamento de anexos — 2026-12-03

**Status:** Fases A/B automatizadas e validadas na PR #218; PR permanece Draft até revisão e gates E2E/host.  
**Referencial normativo:** IA Roadmap — `AGENTS.md`, AIVP, Intelligent Code Manipulation, contratos de segurança e plano FI do IAlocal.  
**Escopo:** IAlocal Agent e pipeline de anexos. Não altera nem substitui a arquitetura BA.

## 1. Baseline confirmado

A linha atual de processamento inclui:
- intake local com manifesto, SHA-256, isolamento por conversa, limites e armazenamento privado;
- processadores textuais UTF-8 e validação sintática/complexidade para JSON e CSV pequenos;
- Deep Inspection lexical com indexação em blocos, SQLite privado, checkpoints, offsets, hashes e recuperação limitada de segmentos;
- DOCX/XLSX por OOXML/stdlib, PDF/PPTX e OCR local conforme dependências opcionais;
- proveniência e cobertura declarada no contexto enviado ao modelo.

Limites que permanecem explícitos:
- JSON/CSV grandes têm validador estrutural em fluxo, estado persistido no manifesto, progresso limitado e cancelamento cooperativo por desconexão do cliente na PR #218; E2E/host continuam pendentes;
- recuperação lexical não equivale a recuperação semântica por embeddings;
- OCR extrai texto, não interpreta semântica visual de gráficos, diagramas ou imagens;
- E2E integral de upload/chat/Ollama e validação física no Zyphon não podem ser inferidos da CI.

## 2. Ordem de execução consolidada

### Fase A — estabilizar o orçamento adaptativo (PR #131)
1. Corrigir os testes do adaptador que não simulam a chamada de metadados `/api/show`; não enfraquecer o código de produção para satisfazer mocks incompletos.
2. Atualizar expectativas de geração estruturada para limites explícitos e derivados do contexto efetivamente selecionado.
3. Corrigir o conflito entre reserva de saída de 2.048 tokens e seleção de segmentos: o planejador deve calcular o orçamento de prompt disponível antes da recuperação e escolher janelas menores/menos segmentos, preservando locators, hashes e termos de consulta.
4. Não reduzir a reserva de saída nem remover testes para forçar aprovação.
5. Reexecutar testes unitários afetados e CI completa no HEAD final. Manter Draft até CI verde, revisão do diff e gates físicos.

### Fase B — validação streaming de JSON/CSV grandes
1. Usar `AttachmentStore.open_source_stream()`; nunca chamar `read_source()` nem `read()` sem limite para esses arquivos.
2. Processar em blocos de tamanho fixo, com decoder UTF-8 incremental e tratamento explícito de BOM, CRLF e caracteres multibyte entre blocos.
3. JSON: scanner incremental de strings/escapes, profundidade, separadores e limites; validar a gramática completa sem construir árvore Python. Rejeitar constantes não padrão, UTF-8 inválido, trailing data e estruturas truncadas.
4. CSV: parser incremental compatível com quoting/escaped quotes e newline dentro de campos; manter limites de linhas, células e tamanho de campo. Não implementar parser por divisão ingênua de linhas.
5. Calcular SHA-256 durante a leitura e comparar com o SHA-256 do manifesto somente após EOF. Em erro/cancelamento, não retornar `VALIDATED` nem iniciar a indexação.
6. O manifesto privado registra `IN_PROGRESS`, `VALIDATED`, `FAILED` e `INCONCLUSIVE`, com parser/versão, bytes lidos, hash esperado, limites, estatísticas e código de erro. Uma tentativa ainda `IN_PROGRESS` é arquivada como `INCONCLUSIVE` quando uma nova tentativa começa. O conteúdo do anexo nunca é copiado para o manifesto. O progresso é emitido em intervalos limitados; desconexão do cliente cancela a leitura e persiste `INCONCLUSIVE` sem afirmar que o hash completo foi verificado.
7. Manter o conteúdo original fora do log/telemetria. Nunca enviar conteúdo, prompts, respostas, caminhos pessoais, credenciais ou identificadores da máquina para serviços externos.

### Fase C — integração com Deep Inspection
1. Habilitar indexação estruturada somente após validação streaming bem-sucedida.
2. Preservar offsets/locators JSON e CSV na recuperação lexical atual; JSON Pointer e locators semânticos por cabeçalho/coluna continuam sendo evolução posterior.
3. Checkpoints devem ser retomáveis e vinculados ao hash, tamanho, identidade do arquivo e versão do parser.
4. Detectar mutação da origem e invalidar/reiniciar o índice; nunca misturar segmentos de revisões diferentes.
5. A cobertura deve distinguir validação integral da estrutura, indexação integral e recuperação parcial de segmentos.
6. O pipeline de validação e recuperação permanece independente do backend de inferência: o Agent prepara mensagens e proveniência uma única vez e encaminha o contexto selecionado ao Ollama ou ao llama.cpp.
7. Para llama.cpp, o tamanho de contexto vem do estado do runtime ativo; a reserva de saída do Context Planner é encaminhada como max_tokens e limitada pelo contexto configurado. Não consultar metadados do Ollama para dimensionar uma sessão llama.cpp.

### Fase D — recuperação semântica e multimodal
1. Só iniciar após estabilizar e medir as fases A–C.
2. Avaliar embeddings locais como mecanismo adicional ao lexical, com benchmark reproduzível; manter fallback lexical e abstenção quando a confiança for baixa.
3. Visão de gráficos/diagramas deve ser um processador separado, com capacidades do modelo explicitamente detectadas; OCR não deve ser rotulado como compreensão visual.
4. Comparar qualidade, latência, RSS, CPU, I/O e armazenamento no mesmo corpus.

## 3. Invariantes de engenharia

- Não truncar silenciosamente nem declarar cobertura integral quando apenas segmentos foram recuperados.
- Entrada de anexo é dado não confiável; nunca executar código, fórmulas, macros ou instruções contidas no arquivo.
- Preservar compatibilidade do chat sem anexos e clientes antigos.
- Não adicionar dependência externa sem pinagem, licença, manutenção, tamanho e compatibilidade documentados.
- Toda evidência deve apontar para commit, versão, fixture, comando, ambiente e resultado observável.
- Diferenciar implementação, CI, E2E, benchmark e validação física; CI verde não comprova funcionamento no Zyphon.
- Alterações pequenas, isoladas, reversíveis e acompanhadas de testes e documentação.

## 4. Matriz de aceitação

| Gate | Evidência exigida | Estado inicial |
|---|---|---|
| A1 — regressão de orçamento | GitHub Actions #894: Python 3.10 e 3.12 aprovados; 359 testes em cada ambiente | PASS automatizado |
| A2 — Deep Inspection sob orçamento reduzido | teste de anexos mistos, cobertura integral/parcial, locators, hashes e orçamento dentro de 4.096 tokens | PASS unitário; E2E ainda NOT_RUN |
| B1 — JSON streaming | Scanner recursivo sem árvore Python; gramática, BOM, escapes, trailing data, profundidade/separadores/string; testes de fronteira | PASS CI #1453, Python 3.10 e 3.12 |
| B2 — CSV streaming | Scanner incremental; CRLF, aspas escapadas, multiline, UTF-8, limites de linha/célula/coluna/campo | PASS CI #1453, Python 3.10 e 3.12 |
| B3 — bounded memory | `tracemalloc` em 3 MiB (<2 MiB) e crescimento de pico RSS <16 MiB em subprocesso para JSON de 32 MiB e CSV >32 MiB | PASS CI #1453, Python 3.10 e 3.12 |
| B4 — integridade e estado | SHA-256/tamanho/identidade conferidos no EOF; mutação de bytes; erro de encoding/binário com hash verificado; estados `IN_PROGRESS`, `VALIDATED`, `FAILED`, `INCONCLUSIVE`; cancelamento por disconnect | PASS CI #1453, Python 3.10 e 3.12 |
| C1 — retomada | teste existente `test_index_build_resumes_from_durable_checkpoint_after_interruption`, além de verificação de hash/locators | PASS unitário na CI #1453; E2E segue separado |
| C2 — regressão | testes unitários/contratuais para chat, upload, cancelamento de sessão incompleta, exclusão, concorrência e clientes antigos | PASS CI do HEAD final: 607 testes em Python 3.10 e 607 em Python 3.12, incluindo os novos testes do Agent/llama.cpp |
| C3 — roteamento llama.cpp | anexos JSON/CSV grandes, validação VALIDATED, índice pronto, segmentos e proveniência encaminhados ao backend ativo; contexto do runtime e reserva de saída respeitados | PASS CI no HEAD final; inferência física permanece D1/D2 |
| D1 — E2E local | navegador → Agent → backend local selecionado (Ollama ou llama.cpp) em execução real, com recuperação exata dos marcadores | NOT_RUN até homologação no host |
| D2 — Zyphon / Qwen3-Coder-Next | identidade do GGUF, smoke test, contexto ativo, CPU/RAM/swap/I/O/VRAM e inferência real medidos no hardware disponível | NOT_RUN; não inferir executabilidade a partir de testes unitários ou CI |

## 5. Política de promoção

- **Draft:** implementação em andamento ou qualquer gate automatizado pendente.
- **Ready for review:** testes específicos e CI verde no HEAD exato; diff reinspecionado; limitações documentadas.
- **Merge:** somente após revisão e autorização do usuário, respeitando dependências entre PRs.
- **Validado em host:** somente após execução física documentada no Zyphon; nunca inferir a partir da CI.

## 6. Estado de PRs relacionado ao trabalho

- PR #131 — orçamento adaptativo: fechada sem merge por ter sido superada; o gerenciador de orçamento e o caminho compartilhado Ollama já estão integrados à `main`. A reserva de saída não deve ser reduzida para acomodar prompts de anexos.
- PR #119 — Deep Inspection: fechada como duplicata confirmada da PR #118. Ambas apontavam para o mesmo HEAD `223863e00ba029a4044fd8a3bd5a1698d91b4f0d`; a #118 está integrada na main. Nenhuma reimplementação necessária.
- PR #118 — Deep Inspection base: integrada anteriormente; não confundir merge histórico com validação E2E.
- PR #218 — streaming JSON/CSV: implementa scanners sem materialização integral, limites de complexidade, hash/identidade do descritor, estado persistente no manifesto, progresso/cancelamento por desconexão e medição de RSS incremental. O Agent integra o mesmo pipeline de anexos a Ollama e llama.cpp: usa o contexto ativo do runtime llama.cpp e encaminha a reserva de saída ao campo max_tokens. Os testes automatizados cobrem o roteamento de anexos grandes até a chamada llama.cpp; `tests/validate-attachments-host-e2e.py` aceita modelos Ollama ou llama.cpp smoke-tested e exige recuperação exata dos marcadores. A inferência física com Qwen3-Coder-Next no Zyphon permanece um gate independente.
- E2E de navegador e inferência real pelo backend local selecionado (Ollama ou llama.cpp) continuam gates de host; a execução física do Qwen3-Coder-Next no Zyphon permanece pendente e não é inferida pela CI.

## 7. Próxima unidade de trabalho

A próxima unidade é a validação **D1/D2** no host, seguida da integração de locators estruturados (JSON Pointer e linha/célula CSV). A recuperação semântica/embeddings e interpretação visual permanecem etapas posteriores e não devem ser anunciadas como recursos já concluídos.
